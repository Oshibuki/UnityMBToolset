using System.IO;
using NUnit.Framework;

public class MBPreflightTests
{
    private static string ReadProjectEditorVersion()
    {
        string versionPath = Path.Combine(MBPathHelpers.UnityProjectFolderPath(), "ProjectSettings/ProjectVersion.txt");
        foreach (string line in File.ReadAllLines(versionPath))
        {
            if (line.StartsWith("m_EditorVersion:"))
                return line.Substring("m_EditorVersion:".Length).Trim();
        }

        return "";
    }

    [Test]
    public void Collect_ListsAllToolsAndKnownLimitations()
    {
        using var temp = new MBTestTempDir();
        MBPreflightReport report = MBPreflightDiagnostics.Collect(temp.Root, null, MBPlatform.Linux);

        Assert.AreEqual(MBPlatform.Linux, report.Platform);
        Assert.IsFalse(string.IsNullOrEmpty(report.UnityVersion));
        string expectedProjectVersion = ReadProjectEditorVersion();
        Assert.IsFalse(string.IsNullOrEmpty(expectedProjectVersion), "ProjectVersion.txt has no m_EditorVersion line.");
        StringAssert.Contains(expectedProjectVersion, report.ProjectUnityVersion);
        Assert.AreEqual(MBToolResolver.AllTools.Length, report.Tools.Count);

        foreach (var tool in report.Tools)
        {
            Assert.AreEqual(MBPlatform.Linux, tool.Platform);
            Assert.AreEqual(MBToolStatus.Missing, tool.Status);
            StringAssert.StartsWith(temp.Root.Replace("\\", "/") + "/linux/", tool.Path);
        }

        Assert.IsFalse(report.WarbandPathValid);
        Assert.IsFalse(string.IsNullOrEmpty(report.WarbandPathMessage));
        Assert.GreaterOrEqual(report.KnownLimitations.Count, 3);

        string text = MBPreflightDiagnostics.FormatText(report);
        StringAssert.Contains("Linux Preflight", text);
        StringAssert.Contains("TerrainGenerator", text);
        StringAssert.Contains("Known Limitations", text);
    }

    [Test]
    public void Collect_AcceptsLinuxWarbandFixtureWithoutThrowing()
    {
        using var temp = new MBTestTempDir();
        File.WriteAllText(Path.Combine(temp.Root, "mb_warband_linux"), "");
        Directory.CreateDirectory(Path.Combine(temp.Root, "Modules"));
        Directory.CreateDirectory(Path.Combine(temp.Root, "Textures"));

        MBPreflightReport report = MBPreflightDiagnostics.Collect(temp.Root, temp.Root, MBPlatform.Linux);

        Assert.IsTrue(report.WarbandPathValid, report.WarbandPathMessage);
        StringAssert.Contains("mb_warband_linux", report.WarbandPathMessage);
        StringAssert.Contains("Warband Valid: True", MBPreflightDiagnostics.FormatText(report));
    }

#if UNITY_EDITOR_LINUX
    [Test]
    public void Collect_ReportsAvailableLinuxToolAfterChmod()
    {
        using var temp = new MBTestTempDir();
        string linuxDirectory = Path.Combine(temp.Root, "linux");
        Directory.CreateDirectory(linuxDirectory);
        string toolPath = Path.Combine(linuxDirectory, "brf_sync");
        File.WriteAllText(toolPath, "#!/bin/sh\nexit 0\n");
        MBProcessResult chmod = MBProcessRunner.RunPath("/bin/chmod", new[] { "+x", toolPath });
        Assert.IsTrue(chmod.Success, chmod.ErrorMessage);

        MBPreflightReport report = MBPreflightDiagnostics.Collect(temp.Root, null, MBPlatform.Linux);
        MBToolResolution brfSync = report.Tools.Find(t => t.Tool == MBTool.BrfSync);
        Assert.IsNotNull(brfSync);
        Assert.AreEqual(MBToolStatus.Available, brfSync.Status);
        Assert.IsTrue(brfSync.IsAvailable);
    }
#endif
}
