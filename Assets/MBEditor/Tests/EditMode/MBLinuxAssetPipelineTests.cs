using System;
using System.IO;
using System.Reflection;
using MountAndBlade.Data;
using MountAndBlade.ModdingToolkit;
using Newtonsoft.Json;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;

#if UNITY_EDITOR_LINUX
/// <summary>
/// Iteration 3 native Linux asset pipeline tests (UMB-L12 brf_sync, UMB-L13 texconv/DDS).
/// Exercises the real binaries under ExternalTools/linux through MBToolResolver and
/// MBProcessRunner using only synthetic fixtures under tests/linux/fixtures.
/// </summary>
public class MBLinuxAssetPipelineTests
{
    private static string FixturesRoot =>
        Path.GetFullPath(Path.Combine(Application.dataPath, "..", "tests", "linux", "fixtures"));

    private static string DdsFixture(string name) =>
        Path.Combine(FixturesRoot, "dds", "inputs", name);

    private static string DdsBaseline(string caseName, string fileName) =>
        Path.Combine(FixturesRoot, "dds", "baseline", caseName, fileName);

    private static string BrfBaseline(params string[] parts)
    {
        string path = Path.Combine(FixturesRoot, "brf", "baseline");
        foreach (string part in parts)
            path = Path.Combine(path, part);
        return path;
    }

    private static string ToolPath(MBTool tool)
    {
        MBToolResolution resolution = MBToolResolver.Resolve(tool);
        Assert.AreEqual(MBPlatform.Linux, resolution.Platform);
        Assert.AreEqual(MBToolStatus.Available, resolution.Status,
            $"{tool} resolution failed: {resolution.ErrorMessage}");
        StringAssert.Contains("/MBEditor/ExternalTools/linux/", resolution.Path.Replace('\\', '/'));
        Assert.IsFalse(resolution.Path.EndsWith(".exe", StringComparison.OrdinalIgnoreCase),
            $"{tool} must resolve to a native Linux tool: {resolution.Path}");
        return resolution.Path;
    }

    private static void AssertDdsHeader(string path, int width, int height, int mipCount)
    {
        byte[] data = File.ReadAllBytes(path);
        Assert.GreaterOrEqual(data.Length, 128, "DDS file is too small");
        Assert.AreEqual((byte)'D', data[0]);
        Assert.AreEqual((byte)'D', data[1]);
        Assert.AreEqual((byte)'S', data[2]);
        Assert.AreEqual((byte)' ', data[3]);
        Assert.AreEqual(124, BitConverter.ToInt32(data, 4), "DDS header size");
        Assert.AreEqual(height, BitConverter.ToInt32(data, 12), "DDS height");
        Assert.AreEqual(width, BitConverter.ToInt32(data, 16), "DDS width");
        Assert.AreEqual(mipCount, BitConverter.ToInt32(data, 28), "DDS mip count");
    }

    private static void AssertPngRgba8Header(string path, int width, int height)
    {
        byte[] data = File.ReadAllBytes(path);
        Assert.GreaterOrEqual(data.Length, 33, "PNG file is too small");
        byte[] signature = { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A };
        for (int i = 0; i < signature.Length; i++)
            Assert.AreEqual(signature[i], data[i], $"PNG signature byte {i}");
        Assert.AreEqual((byte)'I', data[12]);
        Assert.AreEqual((byte)'H', data[13]);
        Assert.AreEqual((byte)'D', data[14]);
        Assert.AreEqual((byte)'R', data[15]);
        int actualWidth = (data[16] << 24) | (data[17] << 16) | (data[18] << 8) | data[19];
        int actualHeight = (data[20] << 24) | (data[21] << 16) | (data[22] << 8) | data[23];
        Assert.AreEqual(width, actualWidth, "PNG width");
        Assert.AreEqual(height, actualHeight, "PNG height");
        Assert.AreEqual(8, data[24], "PNG bit depth");
        Assert.AreEqual(6, data[25], "PNG color type (RGBA)");
    }

    private static void AssertTextEqualNormalized(string expectedPath, string actualPath)
    {
        string expected = File.ReadAllText(expectedPath).Replace("\r\n", "\n");
        string actual = File.ReadAllText(actualPath).Replace("\r\n", "\n");
        Assert.AreEqual(expected, actual, $"Text differs: {Path.GetFileName(actualPath)}");
    }

    [Test]
    public void NativeAssetPipelineTools_AreResolvedAndExecutable()
    {
        string texConvPath = ToolPath(MBTool.TexConv);
        string brfSyncPath = ToolPath(MBTool.BrfSync);

        Assert.AreEqual(texConvPath, MBPathHelpers.TexConvPath());
        Assert.AreEqual(brfSyncPath, MBPathHelpers.BRFSyncToolPath());
        Assert.IsTrue(File.Exists(texConvPath), $"Missing file: {texConvPath}");
        Assert.IsTrue(File.Exists(brfSyncPath), $"Missing file: {brfSyncPath}");
        Assert.IsTrue(MBFileSystemUtil.IsExecutable(texConvPath));
        Assert.IsTrue(MBFileSystemUtil.IsExecutable(brfSyncPath));

        MBProcessResult texHelp = MBProcessRunner.Run(MBTool.TexConv, new[] { "--help" }, null, 30000);
        Assert.IsTrue(texHelp.Success, texHelp.ErrorMessage);
        StringAssert.Contains("Usage:", texHelp.StandardOutput);

        MBProcessResult brfVersion = MBProcessRunner.Run(MBTool.BrfSync, new[] { "--version" }, null, 30000);
        Assert.IsTrue(brfVersion.Success, brfVersion.ErrorMessage);
        StringAssert.Contains("BRF Synchronizer v2.0", brfVersion.StandardOutput);
    }

    [Test]
    public void TexConv_FixMipmaps_UsesResolverAndMatchesWindowsBaseline()
    {
        ToolPath(MBTool.TexConv);
        using var temp = new MBTestTempDir();
        string target = temp.Combine("mip_bc1.dds");
        File.Copy(DdsFixture("mip_bc1.dds"), target);

        DDSProccesHelpers.FixMipmaps(target, 5);

        AssertDdsHeader(target, 16, 16, 5);
        CollectionAssert.AreEqual(
            File.ReadAllBytes(DdsBaseline("mip_bc1", "mip_bc1.dds")),
            File.ReadAllBytes(target),
            "Fixed mip chain differs from the Windows texconv baseline");
    }

    [Test]
    public void TexConv_FixDimensions_UsesResolverAndMatchesWindowsBaseline()
    {
        ToolPath(MBTool.TexConv);
        using var temp = new MBTestTempDir();
        string target = temp.Combine("dim6x5_bc1.dds");
        File.Copy(DdsFixture("dim6x5_bc1.dds"), target);

        DDSProccesHelpers.FixDimensions(target, 6, 5);

        AssertDdsHeader(target, 8, 8, 4);
        CollectionAssert.AreEqual(
            File.ReadAllBytes(DdsBaseline("dim6x5_bc1", "dim6x5_bc1.dds")),
            File.ReadAllBytes(target),
            "Resized DDS differs from the Windows texconv baseline");
    }

    [Test]
    public void DDSPostprocessor_ProcessesFolderWithNativeTexConv()
    {
        ToolPath(MBTool.TexConv);
        using var temp = new MBTestTempDir();
        string texturesDir = temp.Combine("Textures");
        Directory.CreateDirectory(texturesDir);
        string target = Path.Combine(texturesDir, "mip_bc1.dds");
        File.Copy(DdsFixture("mip_bc1.dds"), target);

        DDSPostprocessor.Procces(texturesDir);

        AssertDdsHeader(target, 16, 16, 5);
        CollectionAssert.AreEqual(
            File.ReadAllBytes(DdsBaseline("mip_bc1", "mip_bc1.dds")),
            File.ReadAllBytes(target),
            "DDSPostprocessor output differs from the Windows texconv baseline");
    }

    [Test]
    public void DDSFormat_RecognizesLegacyUncompressedFormats()
    {
        byte[] bgra8 = File.ReadAllBytes(DdsFixture("uncompressed_bgra8.dds"));
        Assert.AreEqual("A8R8G8B8", DDSPostprocessor.GetDDSFormat(bgra8));
        Assert.IsFalse(DDSPostprocessor.NeedsUncompressedConversion(bgra8),
            "32-bit BGRA8 DDS is importable by Unity and must not be converted");

        byte[] l16 = (byte[])bgra8.Clone();
        BitConverter.GetBytes(0x20000).CopyTo(l16, 80); // DDPF_LUMINANCE
        BitConverter.GetBytes(0).CopyTo(l16, 84);
        BitConverter.GetBytes(16).CopyTo(l16, 88);
        BitConverter.GetBytes(0xFFFFu).CopyTo(l16, 92);
        BitConverter.GetBytes(0u).CopyTo(l16, 96);
        BitConverter.GetBytes(0u).CopyTo(l16, 100);
        BitConverter.GetBytes(0u).CopyTo(l16, 104);
        Assert.AreEqual("L16", DDSPostprocessor.GetDDSFormat(l16));
        Assert.IsTrue(DDSPostprocessor.NeedsUncompressedConversion(l16),
            "Legacy 16-bit L16/R16 DDS must be converted for Unity import");

        byte[] converted = File.ReadAllBytes(DdsBaseline("convert_l16", "uncompressed_l16.dds"));
        Assert.AreEqual("A8R8G8B8", DDSPostprocessor.GetDDSFormat(converted));
        Assert.IsFalse(DDSPostprocessor.NeedsUncompressedConversion(converted),
            "B8G8R8A8_UNORM DDS must be treated as already importable");

        byte[] rgbaMasked = (byte[])converted.Clone();
        BitConverter.GetBytes(0x000000FFu).CopyTo(rgbaMasked, 92);
        BitConverter.GetBytes(0x00FF0000u).CopyTo(rgbaMasked, 100);
        Assert.IsTrue(DDSPostprocessor.NeedsUncompressedConversion(rgbaMasked),
            "RGBA8-masked DDS is rejected by Unity and must be converted to BGRA8");

        byte[] dxt1 = File.ReadAllBytes(DdsFixture("mip_bc1.dds"));
        Assert.AreEqual("DXT1", DDSPostprocessor.GetDDSFormat(dxt1));
    }

    [Test]
    public void DDSPostprocessor_ProcessesUncompressedDdsWithoutFormatError()
    {
        ToolPath(MBTool.TexConv);
        using var temp = new MBTestTempDir();
        string target = temp.Combine("uncompressed_bgra8.dds");
        File.Copy(DdsFixture("uncompressed_bgra8.dds"), target);

        var errors = new System.Collections.Generic.List<string>();
        Application.LogCallback handler = (condition, stackTrace, type) =>
        {
            if (type == LogType.Error && condition.Contains("Unsupported DDS format"))
                errors.Add(condition);
        };
        Application.logMessageReceived += handler;
        try
        {
            DDSPostprocessor.ProcessDDSTexture(target);
        }
        finally
        {
            Application.logMessageReceived -= handler;
        }

        Assert.IsEmpty(errors, "Valid uncompressed DDS reported as unsupported: " + string.Join(" || ", errors));
        AssertDdsHeader(target, 8, 8, 4);
        CollectionAssert.AreEqual(
            File.ReadAllBytes(DdsBaseline("uncompressed_bgra8", "uncompressed_bgra8.dds")),
            File.ReadAllBytes(target),
            "Uncompressed DDS mip fix differs from the Windows texconv baseline");
    }

    [Test]
    public void DDSPostprocessor_ConvertsLegacyL16ToRgba8()
    {
        ToolPath(MBTool.TexConv);
        using var temp = new MBTestTempDir();
        string target = temp.Combine("uncompressed_l16.dds");
        File.Copy(DdsFixture("uncompressed_l16.dds"), target);

        DDSPostprocessor.ProcessDDSTexture(target);

        AssertDdsHeader(target, 8, 8, 4);
        CollectionAssert.AreEqual(
            File.ReadAllBytes(DdsBaseline("convert_l16", "uncompressed_l16.dds")),
            File.ReadAllBytes(target),
            "Converted L16 DDS differs from the Windows texconv -f B8G8R8A8_UNORM baseline");
    }

    [Test]
    public void TexConv_UncompressedDdsToPng_ProducesRgbaPng()
    {
        ToolPath(MBTool.TexConv);
        using var temp = new MBTestTempDir();
        string outputDir = temp.Combine("png");
        Directory.CreateDirectory(outputDir);

        MBProcessResult result = MBProcessRunner.Run(
            MBTool.TexConv,
            new[]
            {
                DdsFixture("uncompressed_bgra8.dds"),
                "-ft", "png", "-srgb", "-y", "-o", outputDir, "-nologo"
            },
            null,
            60000);

        Assert.IsTrue(result.Success, result.ErrorMessage);
        string pngPath = Path.Combine(outputDir, "uncompressed_bgra8.png");
        Assert.IsTrue(File.Exists(pngPath), $"PNG not produced: {pngPath}");
        AssertPngRgba8Header(pngPath, 8, 8);
    }

    [Test]
    public void TexConv_DdsToPng_UsesResolverAndRunner()
    {
        ToolPath(MBTool.TexConv);
        using var temp = new MBTestTempDir();
        string outputDir = temp.Combine("png");
        Directory.CreateDirectory(outputDir);

        MBProcessResult result = MBProcessRunner.Run(
            MBTool.TexConv,
            new[]
            {
                DdsFixture("normal_bc3.dds"),
                "-ft", "png", "-srgb", "-y", "-o", outputDir, "-nologo"
            },
            null,
            60000);

        Assert.IsTrue(result.Success, result.ErrorMessage);
        string pngPath = Path.Combine(outputDir, "normal_bc3.png");
        Assert.IsTrue(File.Exists(pngPath), $"PNG not produced: {pngPath}");
        AssertPngRgba8Header(pngPath, 8, 8);
    }

    [Test]
    public void TerrainPalette_DDSToPNG_AppliesNormalMapImporter()
    {
        ToolPath(MBTool.TexConv);
        const string tempAssetFolder = "Assets/MBEditor/Tests/EditMode/Temp";
        string assetFileName = "iter3_normal_" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".png";
        string outputAssetPath = tempAssetFolder + "/" + assetFileName;

        if (!Directory.Exists(tempAssetFolder))
        {
            Directory.CreateDirectory(tempAssetFolder);
            AssetDatabase.Refresh();
        }

        try
        {
            MethodInfo method = typeof(TerrainPaletteHelpers).GetMethod(
                "DDSToPNG", BindingFlags.NonPublic | BindingFlags.Static);
            Assert.IsNotNull(method, "TerrainPaletteHelpers.DDSToPNG not found");

            method.Invoke(null, new object[]
            {
                DdsFixture("normal_bc3.dds"),
                outputAssetPath,
                true
            });

            Assert.IsTrue(File.Exists(outputAssetPath), "DDSToPNG did not produce the PNG asset");
            AssertPngRgba8Header(outputAssetPath, 8, 8);

            var importer = AssetImporter.GetAtPath(outputAssetPath) as TextureImporter;
            Assert.IsNotNull(importer, "TextureImporter not available for the generated PNG");
            Assert.AreEqual(TextureImporterType.NormalMap, importer.textureType);
        }
        finally
        {
            if (File.Exists(outputAssetPath))
                AssetDatabase.DeleteAsset(outputAssetPath);

            try
            {
                if (Directory.Exists(tempAssetFolder) &&
                    Directory.GetFiles(tempAssetFolder).Length == 0 &&
                    Directory.GetDirectories(tempAssetFolder).Length == 0)
                {
                    AssetDatabase.DeleteAsset(tempAssetFolder);
                    if (Directory.Exists(tempAssetFolder))
                        Directory.Delete(tempAssetFolder, true);
                    if (File.Exists(tempAssetFolder + ".meta"))
                        File.Delete(tempAssetFolder + ".meta");
                }
            }
            catch (Exception)
            {
            }

            AssetDatabase.Refresh();
        }
    }

    [Test]
    public void BrfSyncHandler_InfoExportImport_MatchWindowsBaseline()
    {
        ToolPath(MBTool.BrfSync);
        string sampleBrf = BrfBaseline("imported", "synthetic.brf");
        string sourceFolder = Path.Combine(FixturesRoot, "brf", "source");

        using var temp = new MBTestTempDir();
        string infoDir = temp.Combine("info");
        string exportDir = temp.Combine("export");

        var infoResult = BRFSyncHandler.InfoBRF(sampleBrf, infoDir);
        Assert.IsTrue(infoResult.Success, infoResult.Message);
        string infoJsonPath = Path.Combine(infoDir, "data.json");
        Assert.IsTrue(File.Exists(infoJsonPath), "InfoBRF did not produce data.json");

        BrfData baselineData = JsonConvert.DeserializeObject<BrfData>(
            File.ReadAllText(BrfBaseline("info", "data.json")));
        BrfData infoData = JsonConvert.DeserializeObject<BrfData>(File.ReadAllText(infoJsonPath));

        Assert.AreEqual(1, infoData.meshes.Count);
        Assert.AreEqual("synthetic_quad", infoData.meshes[0].Name);
        Assert.AreEqual("mat_synthetic", infoData.meshes[0].Material);
        Assert.AreEqual(1, infoData.materials.Count);
        Assert.AreEqual("tex_diffuse", infoData.materials[0].diffuseA);
        Assert.AreEqual("tex_normal", infoData.materials[0].bump);
        Assert.AreEqual(2, infoData.textures.Count);
        Assert.AreEqual(1, infoData.shaders.Count);
        Assert.AreEqual(2, infoData.shaders[0].options.Count);
        Assert.AreEqual(1, infoData.skeletons.Count);
        Assert.AreEqual(1, infoData.animations.Count);
        Assert.AreEqual(2, infoData.bodies.Count);

        BrfDiffResult infoDiff = BrfDiffEngine.Compare(baselineData, infoData, "synthetic");
        Assert.IsFalse(infoDiff.HasChanges, $"Info data differs from baseline: {infoDiff.GetSummary()}");

        var exportResult = BRFSyncHandler.ExportBRF(sampleBrf, exportDir);
        Assert.IsTrue(exportResult.Success, exportResult.Message);
        Assert.IsTrue(File.Exists(exportResult.DataJsonPath), "ExportBRF did not produce data.json");

        string[] exportedFiles =
        {
            "data.json",
            "Meshes/synthetic_quad.obj",
            "Skeletons/skel_root.smd",
            "Animations/anim_idle.smd",
            "Collisions/body_box.obj"
        };
        foreach (string relative in exportedFiles)
            Assert.IsTrue(File.Exists(Path.Combine(exportDir, relative)), $"Missing exported file: {relative}");

        BrfData exportData = JsonConvert.DeserializeObject<BrfData>(File.ReadAllText(exportResult.DataJsonPath));
        BrfDiffResult exportDiff = BrfDiffEngine.Compare(baselineData, exportData, "synthetic");
        Assert.IsFalse(exportDiff.HasChanges, $"Export data differs from baseline: {exportDiff.GetSummary()}");
        AssertTextEqualNormalized(
            Path.Combine(BrfBaseline("export"), "Meshes", "synthetic_quad.obj"),
            Path.Combine(exportDir, "Meshes", "synthetic_quad.obj"));
        AssertTextEqualNormalized(
            Path.Combine(BrfBaseline("export"), "Skeletons", "skel_root.smd"),
            Path.Combine(exportDir, "Skeletons", "skel_root.smd"));
        AssertTextEqualNormalized(
            Path.Combine(BrfBaseline("export"), "Animations", "anim_idle.smd"),
            Path.Combine(exportDir, "Animations", "anim_idle.smd"));
        AssertTextEqualNormalized(
            Path.Combine(BrfBaseline("export"), "Collisions", "body_box.obj"),
            Path.Combine(exportDir, "Collisions", "body_box.obj"));

        string rebuiltBrf = temp.Combine("rebuilt/synthetic.brf");
        var importResult = BRFSyncHandler.ImportToBRF(exportDir, rebuiltBrf);
        Assert.IsTrue(importResult.Success, importResult.Message);
        CollectionAssert.AreEqual(
            File.ReadAllBytes(BrfBaseline("reimport", "synthetic.brf")),
            File.ReadAllBytes(rebuiltBrf),
            "Imported BRF from exported folder differs from Windows baseline");

        string importedFromSource = temp.Combine("source-import/synthetic.brf");
        var importSourceResult = BRFSyncHandler.ImportToBRF(sourceFolder, importedFromSource);
        Assert.IsTrue(importSourceResult.Success, importSourceResult.Message);
        CollectionAssert.AreEqual(
            File.ReadAllBytes(sampleBrf),
            File.ReadAllBytes(importedFromSource),
            "Imported BRF from source folder differs from Windows baseline");
    }
}
#endif
