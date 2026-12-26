using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// UMB-L23 GPU / shader verification entry point.
/// Run from MBToolset/Diagnostics/Run GPU / Shader Verification in a desktop/GPU session, or
/// headlessly with scripts/linux/verify_gpu.sh (Unity without -nographics under xvfb + software GL/Vulkan).
/// Writes Logs/gpu-verification.json and exits non-zero on failure in batch mode.
/// </summary>
public static class MBGraphicsVerification
{
    public const string ReportRelativePath = "Logs/gpu-verification.json";

    private sealed class Check
    {
        public string Name;
        public bool Passed;
        public string Detail;
    }

    [MenuItem("MBToolset/Diagnostics/Run GPU / Shader Verification", false, 81)]
    public static void RunFromMenu()
    {
        bool ok = Run(out string reportPath);
        EditorUtility.DisplayDialog("GPU / Shader Verification",
            (ok ? "PASS" : "FAIL") + "\n\nReport: " + reportPath, "OK");
    }

    public static void RunBatch()
    {
        int exitCode = 0;
        try
        {
            exitCode = Run(out _) ? 0 : 1;
        }
        catch (Exception ex)
        {
            Debug.LogError("[MBGraphicsVerification] Unhandled exception: " + ex);
            exitCode = 1;
        }

        if (Application.isBatchMode)
            EditorApplication.Exit(exitCode);
    }

    public static bool Run(out string reportPath)
    {
        var checks = new List<Check>();
        bool allPassed = true;

        void AddCheck(string name, bool passed, string detail)
        {
            checks.Add(new Check { Name = name, Passed = passed, Detail = detail ?? "" });
            allPassed &= passed;
            if (passed)
                Debug.Log($"[MBGraphicsVerification] PASS {name}: {detail}");
            else
                Debug.LogError($"[MBGraphicsVerification] FAIL {name}: {detail}");
        }

        string graphicsType = SystemInfo.graphicsDeviceType.ToString();
        bool nullDevice = MBGpuSupport.IsNullGraphicsDevice;
        bool computeSupported = MBGpuSupport.SupportsComputeShaders;

        AddCheck("graphics-device-not-null", !nullDevice,
            nullDevice
                ? "Unity is using the Null graphics device. Run without -nographics (see scripts/linux/verify_gpu.sh)."
                : MBGpuSupport.FormatDeviceSummary());
        AddCheck("compute-shaders-supported", computeSupported,
            MBGpuSupport.GetUnavailableReason() ?? "Compute shaders available");

        // --- Built-in pipeline shaders: asset loads + compile without errors for the active API ---
        string projectRoot = MBPathHelpers.UnityProjectFolderPath();
        string shaderRoot = Path.Combine(projectRoot, "Assets", "MBEditor", "Shaders");
        string[] shaderFiles = Directory.Exists(shaderRoot)
            ? Directory.GetFiles(shaderRoot, "*.shader", SearchOption.AllDirectories)
            : Array.Empty<string>();

        AddCheck("shader-assets-found", shaderFiles.Length > 0,
            $"{shaderFiles.Length} shader files under Assets/MBEditor/Shaders");

        foreach (string file in shaderFiles.OrderBy(p => p, StringComparer.Ordinal))
        {
            string assetPath = MBPathHelpers.FullToUnityPath(file);
            Shader shader = AssetDatabase.LoadAssetAtPath<Shader>(assetPath);
            if (shader == null)
            {
                AddCheck("shader:" + assetPath, false, "AssetDatabase.LoadAssetAtPath<Shader> returned null");
                continue;
            }

            string detail;
            bool ok;
            if (nullDevice)
            {
                ok = false;
                detail = "Cannot compile shader on Null graphics device (-nographics)";
            }
            else
            {
                bool hasError = ShaderUtil.ShaderHasError(shader);
                ShaderMessage[] messages = ShaderUtil.GetShaderMessages(shader) ?? Array.Empty<ShaderMessage>();
                string[] errors = messages
                    .Where(m => m.severity.ToString() == "Error" || m.severity.ToString() == "0")
                    .Select(m => $"line {m.line}: {m.message} ({m.platform})")
                    .ToArray();
                string[] warnings = messages
                    .Where(m => m.severity.ToString() == "Warning" || m.severity.ToString() == "1")
                    .Select(m => $"line {m.line}: {m.message}")
                    .Take(5)
                    .ToArray();

                ok = !hasError && errors.Length == 0;
                detail = ok
                    ? shader.name + " compiled for " + graphicsType +
                      (warnings.Length > 0 ? "; warnings: " + string.Join("; ", warnings) : "")
                    : $"hasError={hasError}; errors: {string.Join("; ", errors)}";
            }

            AddCheck("shader:" + assetPath, ok, detail);
        }

        // --- Compute shader: HatchlingErosion, kernel + real dispatch on a synthetic heightmap ---
        string erosionPath = "Assets/MBEditor/Tools/SceneEditor/SceneManager/SceneDataManagerTabSystem/HatchlingErosion.compute";
        ComputeShader erosion = AssetDatabase.LoadAssetAtPath<ComputeShader>(erosionPath);
        AddCheck("compute:HatchlingErosion-load", erosion != null,
            erosion == null ? "Missing compute shader asset: " + erosionPath : erosion.name);

        if (erosion != null && computeSupported)
        {
            bool hasKernel = erosion.HasKernel("CSErosion");
            AddCheck("compute:HatchlingErosion:CSErosion-kernel", hasKernel,
                hasKernel ? "Kernel found" : "Kernel CSErosion missing");

            if (hasKernel)
            {
                try
                {
                    const int res = 32;
                    var heights = new float[res, res];
                    for (int y = 0; y < res; y++)
                    {
                        for (int x = 0; x < res; x++)
                        {
                            float dx = (x - res * 0.5f) / res;
                            float dy = (y - res * 0.5f) / res;
                            heights[y, x] = Mathf.Clamp01(0.8f - (dx * dx + dy * dy) * 2.0f);
                        }
                    }

                    var settings = TerrainErosionProcessor.ErosionSettings.Light;
                    settings.kernelSize = 2;
                    settings.layersCount = 4;
                    settings.erosionStrength = 0.5f;
                    settings.passes = 1;
                    settings.useAdaptiveKernel = false;

                    float[,] result = TerrainErosionProcessor.ProcessHeightmap(heights, settings, erosion);
                    bool dimensionsOk = result != null && result.GetLength(0) == res && result.GetLength(1) == res;
                    bool finite = false;
                    float maxDelta = 0f;
                    if (dimensionsOk)
                    {
                        finite = true;
                        for (int y = 0; y < res; y++)
                        {
                            for (int x = 0; x < res; x++)
                            {
                                float v = result[y, x];
                                if (float.IsNaN(v) || float.IsInfinity(v))
                                    finite = false;
                                maxDelta = Mathf.Max(maxDelta, Mathf.Abs(v - heights[y, x]));
                            }
                        }
                    }

                    AddCheck("compute:HatchlingErosion:dispatch",
                        dimensionsOk && finite && maxDelta > 1e-4f,
                        $"32x32 synthetic heightmap dispatch: dimensionsOk={dimensionsOk}, finite={finite}, maxDelta={maxDelta:F6}");
                }
                catch (Exception ex)
                {
                    AddCheck("compute:HatchlingErosion:dispatch", false,
                        "Dispatch threw: " + ex.GetType().Name + ": " + ex.Message);
                }
            }
        }
        else if (erosion != null)
        {
            AddCheck("compute:HatchlingErosion:dispatch", false,
                "Compute shaders unavailable: " + (MBGpuSupport.GetUnavailableReason() ?? "unknown"));
        }

        // --- Compute shader: TintComposite, kernels + real dispatch on a synthetic layer ---
        const string tintPath = "Assets/MBEditor/Tools/SceneEditor/SceneManager/SceneDataManagerTabSystem/TintComposite.compute";
        ComputeShader tint = AssetDatabase.LoadAssetAtPath<ComputeShader>(tintPath);
        AddCheck("compute:TintComposite-load", tint != null,
            tint == null ? "Missing compute shader asset: " + tintPath : tint.name);

        RenderTexture outputRt = null;
        Texture2D layerTex = null;
        if (tint != null && computeSupported)
        {
            bool hasAll = tint.HasKernel("CompositeAll");
            bool hasRegion = tint.HasKernel("CompositeRegion");
            AddCheck("compute:TintComposite:kernels", hasAll && hasRegion,
                $"CompositeAll={hasAll}, CompositeRegion={hasRegion}");

            if (hasAll)
            {
                try
                {
                    const int size = 8;
                    outputRt = new RenderTexture(size, size, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
                    outputRt.enableRandomWrite = true;
                    outputRt.filterMode = FilterMode.Point;
                    outputRt.wrapMode = TextureWrapMode.Clamp;
                    bool created = outputRt.Create();
                    AddCheck("compute:TintComposite:rendertexture", created,
                        created ? "8x8 ARGB32 linear RenderTexture created" : "RenderTexture.Create() returned false");

                    if (created)
                    {
                        layerTex = new Texture2D(size, size, TextureFormat.RGBA32, false, true);
                        var pixels = new Color[size * size];
                        var layerColor = new Color(0.5f, 0.25f, 0.75f, 1f);
                        for (int i = 0; i < pixels.Length; i++)
                            pixels[i] = layerColor;
                        layerTex.SetPixels(pixels);
                        layerTex.Apply();

                        int kernel = tint.FindKernel("CompositeAll");
                        tint.SetTexture(kernel, "_Output", outputRt);
                        tint.SetInts("_OutputSize", size, size);
                        tint.SetInt("_LayerCount", 1);
                        tint.SetTexture(kernel, "_Layer0", layerTex);
                        for (int i = 1; i < 8; i++)
                            tint.SetTexture(kernel, $"_Layer{i}", layerTex);

                        var settings = new Vector4[8];
                        for (int i = 0; i < 8; i++)
                            settings[i] = new Vector4(0f, 0f, 0f, 0f);
                        // One active layer, opacity 1, blend mode 4 (NORMAL -> direct replacement).
                        settings[0] = new Vector4(1f, 4f, 1f, 0f);
                        tint.SetVectorArray("_LayerSettings", settings);

                        tint.Dispatch(kernel, Mathf.CeilToInt(size / 8f), Mathf.CeilToInt(size / 8f), 1);

                        RenderTexture previous = RenderTexture.active;
                        RenderTexture.active = outputRt;
                        var readback = new Texture2D(size, size, TextureFormat.RGBA32, false, true);
                        readback.ReadPixels(new Rect(0, 0, size, size), 0, 0);
                        readback.Apply();
                        RenderTexture.active = previous;

                        Color center = readback.GetPixel(size / 2, size / 2);
                        Color expected = layerColor;
                        float diff = Mathf.Max(
                            Mathf.Abs(center.r - expected.r),
                            Mathf.Abs(center.g - expected.g),
                            Mathf.Abs(center.b - expected.b));
                        AddCheck("compute:TintComposite:dispatch", diff < 0.05f,
                            $"8x8 CompositeAll readback=({center.r:F3},{center.g:F3},{center.b:F3}) expected=({expected.r:F3},{expected.g:F3},{expected.b:F3}) maxDiff={diff:F4}");
                        UnityEngine.Object.DestroyImmediate(readback);
                    }
                }
                catch (Exception ex)
                {
                    AddCheck("compute:TintComposite:dispatch", false,
                        "Dispatch threw: " + ex.GetType().Name + ": " + ex.Message);
                }
            }
        }
        else if (tint != null)
        {
            AddCheck("compute:TintComposite:dispatch", false,
                "Compute shaders unavailable: " + (MBGpuSupport.GetUnavailableReason() ?? "unknown"));
        }

        if (layerTex != null)
            UnityEngine.Object.DestroyImmediate(layerTex);
        if (outputRt != null)
        {
            outputRt.Release();
            UnityEngine.Object.DestroyImmediate(outputRt);
        }

        reportPath = Path.Combine(projectRoot, ReportRelativePath);
        WriteReport(reportPath, checks, allPassed);
        Debug.Log($"[MBGraphicsVerification] {(allPassed ? "PASS" : "FAIL")} report: {reportPath}");
        return allPassed;
    }

    private static string EscapeJson(string value)
    {
        if (value == null) return "";
        return value.Replace("\\", "\\\\").Replace("\"", "\\\"")
            .Replace("\n", "\\n").Replace("\r", "").Replace("\t", " ");
    }

    private static void WriteReport(string path, List<Check> checks, bool passed)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        var builder = new StringBuilder();
        builder.AppendLine("{");
        builder.AppendLine($"  \"passed\": {(passed ? "true" : "false")},");
        builder.AppendLine($"  \"graphicsDeviceType\": \"{EscapeJson(SystemInfo.graphicsDeviceType.ToString())}\",");
        builder.AppendLine($"  \"graphicsDeviceName\": \"{EscapeJson(SystemInfo.graphicsDeviceName)}\",");
        builder.AppendLine($"  \"graphicsDeviceVersion\": \"{EscapeJson(SystemInfo.graphicsDeviceVersion)}\",");
        builder.AppendLine($"  \"supportsComputeShaders\": {(SystemInfo.supportsComputeShaders ? "true" : "false")},");
        builder.AppendLine($"  \"unityVersion\": \"{EscapeJson(Application.unityVersion)}\",");
        builder.AppendLine("  \"checks\": [");
        for (int i = 0; i < checks.Count; i++)
        {
            Check check = checks[i];
            builder.Append("    { \"name\": \"").Append(EscapeJson(check.Name))
                .Append("\", \"passed\": ").Append(check.Passed ? "true" : "false")
                .Append(", \"detail\": \"").Append(EscapeJson(check.Detail)).Append("\" }");
            builder.AppendLine(i < checks.Count - 1 ? "," : "");
        }
        builder.AppendLine("  ]");
        builder.AppendLine("}");
        File.WriteAllText(path, builder.ToString(), new UTF8Encoding(false));
    }
}
