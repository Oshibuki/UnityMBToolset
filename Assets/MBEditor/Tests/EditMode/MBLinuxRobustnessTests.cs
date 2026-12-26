using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using MountAndBlade.ModdingToolkit;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;
using UnityEngine.TestTools;

#if UNITY_EDITOR_LINUX
/// <summary>
/// Iteration 5 Linux release-quality tests (UMB-L23/L24):
/// batch cancellation, paths with spaces/Chinese/long components, read-only inputs,
/// tool failure logging and GPU-less graceful degradation.
/// </summary>
public class MBLinuxRobustnessTests
{
    private static string FixturesRoot =>
        Path.GetFullPath(Path.Combine(Application.dataPath, "..", "tests", "linux", "fixtures"));

    private static string Fixture(params string[] parts)
    {
        string path = Path.Combine(FixturesRoot, parts[0]);
        for (int i = 1; i < parts.Length; i++)
            path = Path.Combine(path, parts[i]);
        return path;
    }

    private static MBProcessResult Chmod(string mode, string path)
    {
        MBProcessResult result = MBProcessRunner.RunPath("/bin/chmod", new[] { mode, path });
        Assert.IsTrue(result.Success, result.ErrorMessage);
        return result;
    }

    [Test]
    public void ExportAllBRFs_RespectsCancellationAndCompletesWhenNotCancelled()
    {
        using var temp = new MBTestTempDir("umb-batch-");
        string sourceDir = temp.Combine("source 中文");
        string cancelledOutput = temp.Combine("out_cancelled");
        string normalOutput = temp.Combine("out_normal");
        Directory.CreateDirectory(sourceDir);
        string sampleBrf = Fixture("brf", "baseline", "imported", "synthetic.brf");
        File.Copy(sampleBrf, Path.Combine(sourceDir, "brf_one.brf"));
        File.Copy(sampleBrf, Path.Combine(sourceDir, "brf_two.brf"));

        using (var cts = new CancellationTokenSource())
        {
            cts.Cancel();
            int cancelledCount = BRFSyncHandler.ExportAllBRFs(sourceDir, cancelledOutput, null, cts.Token);
            Assert.AreEqual(0, cancelledCount, "Pre-cancelled batch export should not export any file");
        }

        Assert.IsFalse(Directory.Exists(cancelledOutput) &&
                       Directory.GetDirectories(cancelledOutput).Length > 0,
            "Cancelled batch export should not create output BRF folders");

        int exported = BRFSyncHandler.ExportAllBRFs(sourceDir, normalOutput);
        Assert.AreEqual(2, exported, "Batch export should process both synthetic BRF files");
        Assert.IsTrue(File.Exists(Path.Combine(normalOutput, "brf_one", "data.json")));
        Assert.IsTrue(File.Exists(Path.Combine(normalOutput, "brf_two", "data.json")));
    }

    [Test]
    public void ToolPipeline_HandlesLongChineseSpacePathsAndReadOnlyInputs()
    {
        using var temp = new MBTestTempDir("umb-long-");
        string segment = "长路径 目录 with spaces " + new string('y', 35);
        string deepDir = temp.Root;
        for (int i = 0; i < 4; i++)
            deepDir = Path.Combine(deepDir, segment + "_" + i);
        Directory.CreateDirectory(deepDir);
        Assert.Greater(deepDir.Length, 260, "Test path should exceed legacy Windows MAX_PATH length");

        // SCO unpack with read-only input in a long non-ASCII path.
        string scoPath = Path.Combine(deepDir, "scene 合成.sco");
        File.Copy(Fixture("scn_synthetic.sco"), scoPath);
        Chmod("444", scoPath);
        string scoOut = Path.Combine(deepDir, "sco out");
        ScoHelpers.ExtractSco(scoPath, scoOut);
        Assert.IsTrue(File.Exists(Path.Combine(scoOut, "mission_objects.json")),
            "SCO unpack failed for a long/Chinese/read-only path");
        string[] scoLines = File.ReadAllLines(scoPath);
        Assert.IsTrue(File.Exists(Path.Combine(scoOut, "layer_turf.pgm")), "Unpacked layer missing");

        // DDS mip fix (texconv) with read-only input in the same deep path.
        string ddsPath = Path.Combine(deepDir, "texture 合成.dds");
        File.Copy(Fixture("dds", "inputs", "mip_bc1.dds"), ddsPath);
        Chmod("444", ddsPath);

        DDSProccesHelpers.FixMipmaps(ddsPath, 5);

        byte[] outputBytes = File.ReadAllBytes(ddsPath);
        Assert.AreEqual(5, BitConverter.ToInt32(outputBytes, 28), "Mipmap count was not fixed");
        CollectionAssert.AreEqual(
            File.ReadAllBytes(Fixture("dds", "baseline", "mip_bc1", "mip_bc1.dds")),
            outputBytes,
            "texconv output differs from Windows baseline");

        // Chinese/space paths for ms_converter too.
        string moduleSystem = Path.Combine(deepDir, "Module system 测试");
        string jsonOut = Path.Combine(deepDir, "json 输出");
        CopyDirectory(Fixture("Module_system"), moduleSystem);
        MBProcessResult convert = MBProcessRunner.Run(
            MBTool.MsConverter,
            new[] { "--all", "--source", moduleSystem, "--output", jsonOut, "--json", "--quiet" },
            null,
            120000);
        Assert.IsTrue(convert.Success, convert.ErrorMessage);
        Assert.AreEqual(20, Directory.GetFiles(jsonOut, "*_full.json").Length);
    }

    [Test]
    public void ToolFailures_AreLoggedWithCommandExitCodeAndStderr()
    {
        using var temp = new MBTestTempDir();
        string missingSco = Path.Combine(temp.Root, "不存在 scene.sco");
        string outputDir = temp.Combine("out");

        var errorLogs = new List<string>();
        Application.LogCallback handler = (condition, stackTrace, type) =>
        {
            if (type == LogType.Error)
                errorLogs.Add(condition);
        };

        Application.logMessageReceived += handler;
        bool previousIgnore = LogAssert.ignoreFailingMessages;
        LogAssert.ignoreFailingMessages = true;
        try
        {
            var unpack = MBSCOHelpers.Unpack(MBPathHelpers.MBScoUnpackToolPath(), missingSco, outputDir);
            Assert.IsFalse(unpack.success);
        }
        finally
        {
            LogAssert.ignoreFailingMessages = previousIgnore;
            Application.logMessageReceived -= handler;
        }

        Assert.IsNotEmpty(errorLogs, "Unpack failure should log an error to the Unity console");
        Assert.IsTrue(errorLogs.Any(e => e.Contains("MBSCOHelpers") && e.Contains("Unpack failed")),
            "Unpack failure log should name the tool/helper: " + string.Join(" || ", errorLogs));

        using var temp2 = new MBTestTempDir();
        string fakeTool = temp2.Combine("failing tool");
        File.WriteAllText(fakeTool, "#!/bin/sh\nprintf 'stderr-detail-123\\n' >&2\nexit 9\n");
        Chmod("+x", fakeTool);
        MBProcessResult result = MBProcessRunner.RunPath(fakeTool, new[] { "arg with space" });
        Assert.IsFalse(result.Success);
        Assert.AreEqual(9, result.ExitCode);
        StringAssert.Contains("exited with code 9", result.ErrorMessage);
        StringAssert.Contains("stderr-detail-123", result.ErrorMessage);
    }

    [Test]
    public void ComputeShaders_WithoutGpu_DegradeGracefullyWithHint()
    {
        if (MBGpuSupport.SupportsComputeShaders)
        {
            // Running on a GPU-enabled editor session: degradation path is not applicable.
            Assert.Pass("Compute shaders available; headless degradation path not exercised.");
            return;
        }

        var heights = new float[8, 8];
        for (int y = 0; y < 8; y++)
            for (int x = 0; x < 8; x++)
                heights[y, x] = (x + y) / 14f;
        float[,] copy = (float[,])heights.Clone();

        var warnings = new List<string>();
        Application.LogCallback handler = (condition, stackTrace, type) =>
        {
            if (type == LogType.Warning || type == LogType.Error)
                warnings.Add(condition);
        };

        Application.logMessageReceived += handler;
        float[,] result;
        try
        {
            result = TerrainErosionProcessor.ProcessHeightmap(
                heights, TerrainErosionProcessor.ErosionSettings.Light, null);
        }
        finally
        {
            Application.logMessageReceived -= handler;
        }

        Assert.IsNotNull(result);
        CollectionAssert.AreEqual(copy, result, "Heights must be returned unchanged when GPU compute is unavailable");
        Assert.IsTrue(warnings.Any(w => w.Contains("GPU compute unavailable") && w.Contains("unchanged")),
            "Expected a GPU degradation hint in the Unity console: " + string.Join(" || ", warnings));
        Assert.IsFalse(string.IsNullOrEmpty(MBGpuSupport.GetUnavailableReason()));
    }

    [Test]
    public void GraphicsAssets_ShadersAndComputeShaders_LoadFromDisk()
    {
        string projectRoot = MBPathHelpers.UnityProjectFolderPath();
        string shaderRoot = Path.Combine(projectRoot, "Assets", "MBEditor", "Shaders");
        string[] shaderFiles = Directory.GetFiles(shaderRoot, "*.shader", SearchOption.AllDirectories);
        Assert.GreaterOrEqual(shaderFiles.Length, 10, "Expected built-in pipeline shaders under Assets/MBEditor/Shaders");
        foreach (string file in shaderFiles)
        {
            string assetPath = MBPathHelpers.FullToUnityPath(file);
            Shader shader = AssetDatabase.LoadAssetAtPath<Shader>(assetPath);
            Assert.IsNotNull(shader, "Shader failed to load: " + assetPath);
        }

        string tabRoot = "Assets/MBEditor/Tools/SceneEditor/SceneManager/SceneDataManagerTabSystem";
        foreach (string computeName in new[] { "HatchlingErosion.compute", "TintComposite.compute" })
        {
            string assetPath = tabRoot + "/" + computeName;
            ComputeShader compute = AssetDatabase.LoadAssetAtPath<ComputeShader>(assetPath);
            Assert.IsNotNull(compute, "Compute shader failed to load: " + assetPath);
        }
    }

    private static void CopyDirectory(string source, string destination)
    {
        Directory.CreateDirectory(destination);
        foreach (string file in Directory.GetFiles(source))
            File.Copy(file, Path.Combine(destination, Path.GetFileName(file)), true);
        foreach (string directory in Directory.GetDirectories(source))
            CopyDirectory(directory, Path.Combine(destination, Path.GetFileName(directory)));
    }
}
#endif
