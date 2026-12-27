using System.IO;
using NUnit.Framework;
using UnityEngine;

public class MBEditorSettingsTests
{
    private static MBEditorSettings CreateSettings(string path)
    {
        MBEditorSettings settings = ScriptableObject.CreateInstance<MBEditorSettings>();
        settings.SetMbPath(path);
        return settings;
    }

    private static void CreateWarbandLayout(string root, string executableName,
        bool createModules = true, bool createTextures = true)
    {
        Directory.CreateDirectory(root);
        if (!string.IsNullOrEmpty(executableName))
            File.WriteAllText(Path.Combine(root, executableName), "");

        if (createModules)
            Directory.CreateDirectory(Path.Combine(root, "Modules"));

        if (createTextures)
            Directory.CreateDirectory(Path.Combine(root, "Textures"));
    }

    [Test]
    public void AcceptsLinuxNativeDirectory()
    {
        using var temp = new MBTestTempDir();
        CreateWarbandLayout(temp.Root, "mb_warband_linux");

        MBEditorSettings settings = CreateSettings(temp.Root);
        try
        {
            Assert.IsTrue(settings.MBValidPath());
            Assert.IsTrue(MBEditorSettings.ValidateWarbandPath(temp.Root, out string reason));
            StringAssert.Contains("mb_warband_linux", reason);
        }
        finally
        {
            UnityEngine.Object.DestroyImmediate(settings);
        }
    }

    [Test]
    public void AcceptsWindowsExecutableDirectory()
    {
        using var temp = new MBTestTempDir();
        CreateWarbandLayout(temp.Root, "mb_warband.exe");

        MBEditorSettings settings = CreateSettings(temp.Root);
        try
        {
            Assert.IsTrue(settings.MBValidPath());
        }
        finally
        {
            UnityEngine.Object.DestroyImmediate(settings);
        }
    }

    [Test]
    public void AcceptsCaseVariantDirectoryAndExecutableNames()
    {
        using var temp = new MBTestTempDir();
        Directory.CreateDirectory(temp.Root);
        File.WriteAllText(temp.Root + "/MB_WARBAND_LINUX", "");
        Directory.CreateDirectory(temp.Root + "/modules");
        Directory.CreateDirectory(temp.Root + "/textures");

        MBEditorSettings settings = CreateSettings(temp.Root);
        try
        {
            Assert.IsTrue(settings.MBValidPath());
        }
        finally
        {
            UnityEngine.Object.DestroyImmediate(settings);
        }
    }

    [Test]
    public void RejectsMissingExecutable()
    {
        using var temp = new MBTestTempDir();
        CreateWarbandLayout(temp.Root, null);

        Assert.IsFalse(MBEditorSettings.ValidateWarbandPath(temp.Root, out string reason));
        StringAssert.Contains("mb_warband", reason);
    }

    [Test]
    public void RejectsMissingModules()
    {
        using var temp = new MBTestTempDir();
        CreateWarbandLayout(temp.Root, "mb_warband_linux", createModules: false);

        Assert.IsFalse(MBEditorSettings.ValidateWarbandPath(temp.Root, out string reason));
        StringAssert.Contains("Modules", reason);
    }

    [Test]
    public void RejectsMissingTextures()
    {
        using var temp = new MBTestTempDir();
        CreateWarbandLayout(temp.Root, "mb_warband_linux", createTextures: false);

        Assert.IsFalse(MBEditorSettings.ValidateWarbandPath(temp.Root, out string reason));
        StringAssert.Contains("Textures", reason);
    }

    [Test]
    public void RejectsMissingDirectoryAndEmptyPath()
    {
        using var temp = new MBTestTempDir();
        string missing = Path.Combine(temp.Root, "does-not-exist");

        MBEditorSettings settings = CreateSettings(missing);
        try
        {
            Assert.IsFalse(settings.MBValidPath());
            Assert.IsFalse(MBEditorSettings.ValidateWarbandPath(null, out _));
            Assert.IsFalse(MBEditorSettings.ValidateWarbandPath("", out _));
        }
        finally
        {
            UnityEngine.Object.DestroyImmediate(settings);
        }
    }
}
