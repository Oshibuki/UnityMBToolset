using System;
using System.IO;
using NUnit.Framework;

public class MBToolResolverTests
{
    private const string FakeRoot = "/fake/ExternalTools";

    [Test]
    public void WindowsPaths_MatchLegacyLayout()
    {
        Assert.AreEqual(FakeRoot + "/texconv.exe",
            MBToolResolver.ResolvePath(MBTool.TexConv, MBPlatform.Windows, FakeRoot));
        Assert.AreEqual(FakeRoot + "/mb_data_to_json.exe",
            MBToolResolver.ResolvePath(MBTool.MBDataJsonConverter, MBPlatform.Windows, FakeRoot));
        Assert.AreEqual(FakeRoot + "/Converters/ms_converter.exe",
            MBToolResolver.ResolvePath(MBTool.MsConverter, MBPlatform.Windows, FakeRoot));
        Assert.AreEqual(FakeRoot + "/MabScoTools/mab_sco_unpack.exe",
            MBToolResolver.ResolvePath(MBTool.MBScoUnpack, MBPlatform.Windows, FakeRoot));
        Assert.AreEqual(FakeRoot + "/MabScoTools/mab_sco_repack.exe",
            MBToolResolver.ResolvePath(MBTool.MBScoRepack, MBPlatform.Windows, FakeRoot));
        Assert.AreEqual(FakeRoot + "/TerrainGenerator/TerrainGenerator.exe",
            MBToolResolver.ResolvePath(MBTool.TerrainGenerator, MBPlatform.Windows, FakeRoot));
        Assert.AreEqual(FakeRoot + "/BrfSync/brf_sync.exe",
            MBToolResolver.ResolvePath(MBTool.BrfSync, MBPlatform.Windows, FakeRoot));
    }

    [Test]
    public void LinuxPaths_UseExternalToolsLinuxDirectory()
    {
        Assert.AreEqual(FakeRoot + "/linux/texconv",
            MBToolResolver.ResolvePath(MBTool.TexConv, MBPlatform.Linux, FakeRoot));
        Assert.AreEqual(FakeRoot + "/linux/ms_converter",
            MBToolResolver.ResolvePath(MBTool.MsConverter, MBPlatform.Linux, FakeRoot));
        Assert.AreEqual(FakeRoot + "/linux/mab_sco_unpack",
            MBToolResolver.ResolvePath(MBTool.MBScoUnpack, MBPlatform.Linux, FakeRoot));
        Assert.AreEqual(FakeRoot + "/linux/mab_sco_repack",
            MBToolResolver.ResolvePath(MBTool.MBScoRepack, MBPlatform.Linux, FakeRoot));
        Assert.AreEqual(FakeRoot + "/linux/TerrainGenerator",
            MBToolResolver.ResolvePath(MBTool.TerrainGenerator, MBPlatform.Linux, FakeRoot));
        Assert.AreEqual(FakeRoot + "/linux/brf_sync",
            MBToolResolver.ResolvePath(MBTool.BrfSync, MBPlatform.Linux, FakeRoot));
    }

    [Test]
    public void DefaultToolsRoot_UsesApplicationDataPath()
    {
        Assert.AreEqual(UnityEngine.Application.dataPath + "/MBEditor/ExternalTools", MBToolResolver.DefaultToolsRoot);
    }

    [Test]
    public void ToolsRoot_EnvironmentVariableOverridesDefault()
    {
        string variable = MBToolResolver.ToolsRootEnvironmentVariable;
        string previous = Environment.GetEnvironmentVariable(variable);
        using var temp = new MBTestTempDir();
        try
        {
            Environment.SetEnvironmentVariable(variable, temp.Root);
            Assert.AreEqual(temp.Root, MBToolResolver.ToolsRoot);
            MBToolResolution resolution = MBToolResolver.Resolve(MBTool.BrfSync, MBPlatform.Linux);
            Assert.AreEqual(temp.Root + "/linux/brf_sync", resolution.Path);
        }
        finally
        {
            Environment.SetEnvironmentVariable(variable, previous);
        }
    }

    [Test]
    public void Resolve_MissingTool_ReturnsStructuredError()
    {
        using var temp = new MBTestTempDir();
        MBToolResolution resolution = MBToolResolver.Resolve(MBTool.TerrainGenerator, MBPlatform.Linux, temp.Root);
        Assert.AreEqual(MBToolStatus.Missing, resolution.Status);
        Assert.IsFalse(resolution.IsAvailable);
        Assert.AreEqual("TerrainGenerator", resolution.DisplayName);
        Assert.AreEqual(Path.Combine(temp.Root, "linux", "TerrainGenerator").Replace("\\", "/"), resolution.Path);
        StringAssert.Contains("not found", resolution.ErrorMessage);
    }

    [Test]
    public void Resolve_ExistingWindowsExecutable_IsAvailable()
    {
        using var temp = new MBTestTempDir();
        File.WriteAllText(Path.Combine(temp.Root, "texconv.exe"), "stub");
        MBToolResolution resolution = MBToolResolver.Resolve(MBTool.TexConv, MBPlatform.Windows, temp.Root);
        Assert.AreEqual(MBToolStatus.Available, resolution.Status);
        Assert.IsTrue(resolution.IsAvailable);
        Assert.IsNull(resolution.ErrorMessage);
    }

    [Test]
    public void ResolveAll_ReturnsEveryTool()
    {
        using var temp = new MBTestTempDir();
        var all = MBToolResolver.ResolveAll(MBPlatform.Linux, temp.Root);
        Assert.AreEqual(MBToolResolver.AllTools.Length, all.Count);
        foreach (var resolution in all)
        {
            Assert.AreEqual(MBPlatform.Linux, resolution.Platform);
            Assert.AreEqual(MBToolStatus.Missing, resolution.Status);
        }
    }

#if UNITY_EDITOR_LINUX
    [Test]
    public void Resolve_LinuxTool_RequiresExecutableBit()
    {
        using var temp = new MBTestTempDir();
        string linuxDirectory = Path.Combine(temp.Root, "linux");
        Directory.CreateDirectory(linuxDirectory);
        string toolPath = Path.Combine(linuxDirectory, "texconv");
        File.WriteAllText(toolPath, "#!/bin/sh\nexit 0\n");

        MBToolResolution notExecutable = MBToolResolver.Resolve(MBTool.TexConv, MBPlatform.Linux, temp.Root);
        Assert.AreEqual(MBToolStatus.NotExecutable, notExecutable.Status);
        StringAssert.Contains("not executable", notExecutable.ErrorMessage);
        StringAssert.Contains("chmod +x", notExecutable.ErrorMessage);

        MBProcessResult chmod = MBProcessRunner.RunPath("/bin/chmod", new[] { "+x", toolPath });
        Assert.IsTrue(chmod.Success, chmod.ErrorMessage);

        MBToolResolution executable = MBToolResolver.Resolve(MBTool.TexConv, MBPlatform.Linux, temp.Root);
        Assert.AreEqual(MBToolStatus.Available, executable.Status);
        Assert.IsTrue(executable.IsAvailable);
    }
#endif
}
