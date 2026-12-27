using System;
using System.IO;
using System.Linq;
using MountAndBlade.ModdingToolkit;
using NUnit.Framework;
using UnityEngine;

#if UNITY_EDITOR_LINUX
/// <summary>
/// Iteration 2 native Linux tool integration tests (UMB-L10 SCO, UMB-L11 ms_converter).
/// Exercises the real scripts under ExternalTools/linux through MBToolResolver and
/// MBProcessRunner using only synthetic fixtures under tests/linux/fixtures.
/// </summary>
public class MBLinuxToolsTests
{
    private static string FixturesRoot =>
        Path.GetFullPath(Path.Combine(Application.dataPath, "..", "tests", "linux", "fixtures"));

    private static string ModuleFixturePath => Path.Combine(FixturesRoot, "Module_system");

    private static string ConvertersToolPath(MBTool tool)
    {
        MBToolResolution resolution = MBToolResolver.Resolve(tool);
        Assert.AreEqual(MBPlatform.Linux, resolution.Platform);
        Assert.AreEqual(MBToolStatus.Available, resolution.Status,
            $"{tool} resolution failed: {resolution.ErrorMessage}");
        StringAssert.Contains("/MBEditor/ExternalTools/linux/", resolution.Path.Replace('\\', '/'));
        return resolution.Path;
    }

    private static void CopyDirectory(string source, string destination)
    {
        Directory.CreateDirectory(destination);
        foreach (string file in Directory.GetFiles(source))
        {
            File.Copy(file, Path.Combine(destination, Path.GetFileName(file)), true);
        }
        foreach (string directory in Directory.GetDirectories(source))
        {
            CopyDirectory(directory, Path.Combine(destination, Path.GetFileName(directory)));
        }
    }

    [Test]
    public void NativeLinuxTools_AreResolvedAndExecutable()
    {
        MBTool[] tools =
        {
            MBTool.MsConverter,
            MBTool.MBScoUnpack,
            MBTool.MBScoRepack
        };

        foreach (MBTool tool in tools)
        {
            string path = ConvertersToolPath(tool);
            Assert.IsTrue(File.Exists(path), $"Missing file: {path}");
            Assert.IsTrue(MBFileSystemUtil.IsExecutable(path), $"Missing executable bit: {path}");
            MBProcessResult probe = MBProcessRunner.Run(tool, new[] { "--help" }, null, 30000);
            Assert.IsTrue(probe.Success, probe.ErrorMessage);
            Assert.AreEqual(path, probe.FileName);
        }
    }

    [Test]
    public void MsConverter_ListJson_ContainsEveryWizardConverterName()
    {
        ConvertersToolPath(MBTool.MsConverter);

        MBProcessResult result = MBProcessRunner.Run(
            MBTool.MsConverter, new[] { "--list", "--json" }, null, 60000);

        Assert.IsTrue(result.Success, result.ErrorMessage);
        foreach (var config in MBDataJsonImporter.ConverterConfigs)
        {
            string converterName = config.ConverterFileName.Replace("convert_", "").Replace(".py", "");
            StringAssert.Contains($"\"{converterName}\"", result.StandardOutput,
                $"Converter '{converterName}' missing from --list --json");
        }
    }

    [Test]
    public void MsConverter_ConvertsSyntheticModuleSystem_WithResolverAndRunner()
    {
        ConvertersToolPath(MBTool.MsConverter);
        Assert.IsTrue(Directory.Exists(ModuleFixturePath), $"Fixture missing: {ModuleFixturePath}");

        using var temp = new MBTestTempDir();
        string sourceDir = temp.Combine("Module_system");
        string outputDir = temp.Combine("json");
        CopyDirectory(ModuleFixturePath, sourceDir);

        MBProcessResult result = MBProcessRunner.Run(
            MBTool.MsConverter,
            new[]
            {
                "--all", "--source", sourceDir, "--output", outputDir, "--json", "--quiet"
            },
            null,
            120000);

        Assert.IsTrue(result.Success, result.ErrorMessage);
        Assert.AreEqual(20, Directory.GetFiles(outputDir, "*_full.json").Length);
        Assert.IsTrue(File.Exists(Path.Combine(outputDir, "skills_full.json")));
        StringAssert.Contains("skl_leadership",
            File.ReadAllText(Path.Combine(outputDir, "skills_full.json")));
        StringAssert.Contains("prop_barrel",
            File.ReadAllText(Path.Combine(outputDir, "scene_props_full.json")));
        CollectionAssert.IsEmpty(Directory.GetFiles(sourceDir, "convert_*.py"));
        CollectionAssert.IsEmpty(Directory.GetFiles(sourceDir, "*_full.json"));
    }

    [Test]
    public void MsConverter_ConvertsLegacyPython2Sources_WithCleanStdoutAndSource()
    {
        ConvertersToolPath(MBTool.MsConverter);
        Assert.IsTrue(Directory.Exists(ModuleFixturePath), $"Fixture missing: {ModuleFixturePath}");

        // The synthetic fixture carries real Module System style Python 2 syntax
        // (print statements in Flora_kinds/Ground_specs/Skyboxes/header_troops and xrange).
        StringAssert.Contains("print \"Exporting flora data...\"",
            File.ReadAllText(Path.Combine(ModuleFixturePath, "Flora_kinds.py")));
        StringAssert.Contains("for i in xrange(n):",
            File.ReadAllText(Path.Combine(ModuleFixturePath, "Flora_kinds.py")));
        StringAssert.Contains("print \"Error with upgrade def",
            File.ReadAllText(Path.Combine(ModuleFixturePath, "header_troops.py")));

        using var temp = new MBTestTempDir();
        string sourceDir = temp.Combine("Module_system_py2");
        string outputDir = temp.Combine("json_py2");
        CopyDirectory(ModuleFixturePath, sourceDir);

        MBProcessResult result = MBProcessRunner.Run(
            MBTool.MsConverter,
            new[]
            {
                "--all", "--source", sourceDir, "--output", outputDir, "--json", "--quiet"
            },
            null,
            120000);

        Assert.IsTrue(result.Success, result.ErrorMessage);
        // Legacy source top-level prints must not leak into the --json stdout contract.
        Assert.IsTrue(result.StandardOutput.TrimStart().StartsWith("{"),
            "ms_converter --json stdout is not clean JSON: " + result.StandardOutput.Substring(0, Math.Min(120, result.StandardOutput.Length)));
        Assert.IsFalse(result.StandardOutput.Contains("Exporting flora data"));
        Assert.AreEqual(20, Directory.GetFiles(outputDir, "*_full.json").Length);
        StringAssert.Contains("flora_oak", File.ReadAllText(Path.Combine(outputDir, "flora_full.json")));
        StringAssert.Contains("ground_plain", File.ReadAllText(Path.Combine(outputDir, "ground_specs_full.json")));
        StringAssert.Contains("skybox_day", File.ReadAllText(Path.Combine(outputDir, "skyboxes_full.json")));
        StringAssert.Contains("trp_recruit", File.ReadAllText(Path.Combine(outputDir, "troops_full.json")));
        // Source directory stays untouched (no bytecode cache or generated JSON).
        CollectionAssert.IsEmpty(Directory.GetDirectories(sourceDir, "__pycache__", SearchOption.AllDirectories));
        CollectionAssert.IsEmpty(Directory.GetFiles(sourceDir, "*_full.json", SearchOption.AllDirectories));
    }

    [Test]
    public void ScoTools_UnpackRepackRoundtrip_WithResolverAndRunner()
    {
        string unpackPath = ConvertersToolPath(MBTool.MBScoUnpack);
        string repackPath = ConvertersToolPath(MBTool.MBScoRepack);
        string fixtureSco = Path.Combine(FixturesRoot, "scn_synthetic.sco");
        Assert.IsTrue(File.Exists(fixtureSco), $"Fixture missing: {fixtureSco}");

        using var temp = new MBTestTempDir();
        string scoPath = temp.Combine("scn_synthetic.sco");
        File.Copy(fixtureSco, scoPath);

        string unpackDirA = temp.Combine("unpack_a");
        var unpackA = MBSCOHelpers.Unpack(unpackPath, scoPath, unpackDirA);
        Assert.IsTrue(unpackA.success, $"{unpackA.message}\n{unpackA.standardError}");
        Assert.IsTrue(File.Exists(Path.Combine(unpackDirA, "mission_objects.json")));

        // ScoHelpers.ExtractSco uses the "-o" argument form, MBSCOHelpers.Unpack the legacy positional form.
        string unpackDirB = temp.Combine("unpack_b");
        ScoHelpers.ExtractSco(scoPath, unpackDirB);
        Assert.IsTrue(File.Exists(Path.Combine(unpackDirB, "mission_objects.json")));
        Assert.AreEqual(
            File.ReadAllText(Path.Combine(unpackDirA, "mission_objects.json")),
            File.ReadAllText(Path.Combine(unpackDirB, "mission_objects.json")));

        string repackedPath = temp.Combine("repacked.sco");
        var settings = new MBSCOHelpers.SCORepackSettings
        {
            repackExePath = repackPath,
            inputFolder = unpackDirA,
            outputSCOPath = repackedPath,
            missionObjectsMode = MBSCOHelpers.SectionMode.Repack,
            aiMeshMode = MBSCOHelpers.SectionMode.Repack,
            terrainMode = MBSCOHelpers.SectionMode.Repack
        };
        var repack = MBSCOHelpers.Repack(settings);
        Assert.IsTrue(repack.success, $"{repack.message}\n{repack.standardError}");
        Assert.IsTrue(File.Exists(repackedPath));

        string unpackDirC = temp.Combine("unpack_c");
        var unpackC = MBSCOHelpers.Unpack(unpackPath, repackedPath, unpackDirC);
        Assert.IsTrue(unpackC.success, $"{unpackC.message}\n{unpackC.standardError}");
        Assert.AreEqual(
            File.ReadAllText(Path.Combine(unpackDirA, "mission_objects.json")),
            File.ReadAllText(Path.Combine(unpackDirC, "mission_objects.json")));
        CollectionAssert.AreEqual(
            File.ReadAllBytes(Path.Combine(unpackDirA, "layer_turf.pgm")),
            File.ReadAllBytes(Path.Combine(unpackDirC, "layer_turf.pgm")));
        CollectionAssert.AreEqual(
            File.ReadAllBytes(Path.Combine(unpackDirA, "layer_ground_elevation.pfm")),
            File.ReadAllBytes(Path.Combine(unpackDirC, "layer_ground_elevation.pfm")));
    }
}
#endif
