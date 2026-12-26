using System;
using System.IO;
using NUnit.Framework;
using UnityEngine;

public class MBFileSystemUtilTests
{
    [Test]
    public void CaseInsensitiveDirectoryLookup_FindsTexturesVariants()
    {
        using var temp = new MBTestTempDir();
        Directory.CreateDirectory(Path.Combine(temp.Root, "textures"));
        Directory.CreateDirectory(Path.Combine(temp.Root, "Resource", "brf_a", "TEXTURES"));

        Assert.IsTrue(MBFileSystemUtil.DirectoryExistsCaseInsensitive(temp.Root, "Textures"));
        string resolved = MBFileSystemUtil.ResolveDirectoryCaseInsensitive(temp.Root, "Textures");
        Assert.IsNotNull(resolved);
        Assert.AreEqual("textures", Path.GetFileName(resolved));

        string[] nested = MBFileSystemUtil.GetDirectoriesCaseInsensitive(
            Path.Combine(temp.Root, "Resource"), "Textures", SearchOption.AllDirectories);
        Assert.AreEqual(1, nested.Length);
        Assert.AreEqual("TEXTURES", Path.GetFileName(nested[0]));
    }

    [Test]
    public void CaseInsensitiveFileLookup_FindsModuleIniVariants()
    {
        using var temp = new MBTestTempDir();
        File.WriteAllText(Path.Combine(temp.Root, "Module.ini"), "module_name = test");

        Assert.IsTrue(MBFileSystemUtil.FileExistsCaseInsensitive(temp.Root, "module.ini"));
        string resolved = MBFileSystemUtil.FindFileInDirectory(temp.Root, "module.ini");
        Assert.IsNotNull(resolved);
        Assert.AreEqual("Module.ini", Path.GetFileName(resolved));
    }

    [Test]
    public void CaseInsensitiveGlob_FindsBrfAndDdsVariants()
    {
        using var temp = new MBTestTempDir();
        File.WriteAllText(Path.Combine(temp.Root, "alpha.BRF"), "");
        File.WriteAllText(Path.Combine(temp.Root, "beta.brf"), "");
        File.WriteAllText(Path.Combine(temp.Root, "gamma.Brf"), "");
        File.WriteAllText(Path.Combine(temp.Root, "texture.DDS"), "");
        File.WriteAllText(Path.Combine(temp.Root, "other.dds"), "");
        File.WriteAllText(Path.Combine(temp.Root, "notes.txt"), "");

        string[] brfFiles = MBFileSystemUtil.GetFilesCaseInsensitive(temp.Root, "*.brf");
        Assert.AreEqual(3, brfFiles.Length);

        string[] ddsFiles = MBFileSystemUtil.GetFilesCaseInsensitive(temp.Root, "*.dds");
        Assert.AreEqual(2, ddsFiles.Length);
    }

    [Test]
    public void WildcardMatch_IsCaseInsensitive()
    {
        Assert.IsTrue(MBFileSystemUtil.WildcardMatch("Module.INI", "module.ini"));
        Assert.IsTrue(MBFileSystemUtil.WildcardMatch("Armor.BRF", "*.brf"));
        Assert.IsTrue(MBFileSystemUtil.WildcardMatch("item_full.json", "item*.json"));
        Assert.IsFalse(MBFileSystemUtil.WildcardMatch("texture.dds", "*.brf"));
    }

    [Test]
    public void ConvertToUnityPath_HandlesMixedSeparatorsAndRelativePaths()
    {
        string expected = "Assets/MBEditor/Helpers/MBPathHelpers.cs";
        string unixPath = Application.dataPath + "/MBEditor/Helpers/MBPathHelpers.cs";
        string windowsStyleDataPath = Application.dataPath.Replace("/", "\\");
        string fullyMixed = windowsStyleDataPath + "\\MBEditor/Helpers/MBPathHelpers.cs";

        Assert.AreEqual(expected, MBPathHelpers.ConvertToUnityPath(unixPath));
        Assert.AreEqual(expected, MBPathHelpers.ConvertToUnityPath(fullyMixed));
        Assert.AreEqual(expected, MBPathHelpers.ConvertToUnityPath(expected));
        Assert.AreEqual(expected, MBPathHelpers.ConvertToUnityPath(Application.dataPath + "/MBEditor/../MBEditor/Helpers/MBPathHelpers.cs"));
    }

    [Test]
    public void FullToUnityPath_HandlesBoundaryAndMixedSeparators()
    {
        string expected = "Assets/MBEditor/Helpers/MBPathHelpers.cs";
        Assert.AreEqual(expected, MBPathHelpers.FullToUnityPath(
            Application.dataPath + "/MBEditor/Helpers/MBPathHelpers.cs"));
        Assert.AreEqual(expected, MBPathHelpers.FullToUnityPath(
            Application.dataPath.Replace("/", "\\") + "\\MBEditor/Helpers/MBPathHelpers.cs"));
        Assert.AreEqual("Assets", MBPathHelpers.FullToUnityPath(Application.dataPath));
    }

    [Test]
    public void ConvertToUnityPath_OutsideProject_DoesNotProduceAssetsPrefix()
    {
        string outside = Path.Combine(Path.GetTempPath(), "umb-not-in-assets", "file.txt");
        string result = MBPathHelpers.ConvertToUnityPath(outside);
        Assert.IsFalse(result.StartsWith("Assets", StringComparison.Ordinal));
    }

    [Test]
    public void TryDeleteFile_ClearsReadOnlyAndDeletes()
    {
        using var temp = new MBTestTempDir();
        string file = Path.Combine(temp.Root, "readonly.txt");
        File.WriteAllText(file, "data");
        try { File.SetAttributes(file, FileAttributes.ReadOnly); } catch (Exception) { }

        Assert.IsTrue(MBFileSystemUtil.TryDeleteFile(file, out string error), error);
        Assert.IsFalse(File.Exists(file));
    }

    [Test]
    public void ForceCopyFile_OverwritesReadOnlyDestination()
    {
        using var temp = new MBTestTempDir();
        string source = Path.Combine(temp.Root, "source.txt");
        string destination = Path.Combine(temp.Root, "destination.txt");
        File.WriteAllText(source, "new-content");
        File.WriteAllText(destination, "old-content");
        try { File.SetAttributes(destination, FileAttributes.ReadOnly); } catch (Exception) { }

        bool copied = MBSCOHelpers.ForceCopyFile(source, destination, out string error);
        Assert.IsTrue(copied, error);
        Assert.AreEqual("new-content", File.ReadAllText(destination));
    }
}
