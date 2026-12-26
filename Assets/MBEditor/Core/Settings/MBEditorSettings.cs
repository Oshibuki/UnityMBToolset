using System.IO;
using System.Linq;
using MountAndBlade.Data;
using UnityEditor;
using UnityEngine;

[CreateAssetMenu(fileName = "MBEditorSettings", menuName = "MBEditor/Settings")]
[System.Serializable]
public class MBEditorSettings : ScriptableObject
{
    [SerializeField] private string _mbPath;
    [SerializeField] private MBModule _currentModule;

    public string MbPath => _mbPath;

    public MBModule CurrentModule
    {
        get => _currentModule;
        set
        {
            _currentModule = value;
            SaveDataHelper.SaveScriptableObject(this);
        }
    }

    public void SetMbPath(string path)
    {
        _mbPath = path;
    }

    // Path Validation

    public bool MBValidPath()
    {
        return ValidateWarbandPath(_mbPath, out _);
    }

    /// <summary>
    /// Validates a Mount &amp; Blade: Warband installation directory.
    /// Accepts native Linux (mb_warband_linux), Windows/Proton (mb_warband.exe) installs and
    /// resolves Modules/Textures case-insensitively.
    /// </summary>
    public static bool ValidateWarbandPath(string path, out string reason)
    {
        if (string.IsNullOrEmpty(path))
        {
            reason = "Path is empty.";
            return false;
        }

        if (!Directory.Exists(path))
        {
            reason = $"Directory not found: {path}";
            return false;
        }

        bool hasLinuxExecutable = MBFileSystemUtil.FileExistsCaseInsensitive(path, "mb_warband_linux");
        bool hasWindowsExecutable = MBFileSystemUtil.FileExistsCaseInsensitive(path, "mb_warband.exe");
        bool hasModules = MBFileSystemUtil.DirectoryExistsCaseInsensitive(path, "Modules");
        bool hasTextures = MBFileSystemUtil.DirectoryExistsCaseInsensitive(path, "Textures");

        if (!hasLinuxExecutable && !hasWindowsExecutable)
        {
            reason = "Expected mb_warband_linux or mb_warband.exe in the game folder.";
            return false;
        }

        if (!hasModules)
        {
            reason = "Modules directory not found.";
            return false;
        }

        if (!hasTextures)
        {
            reason = "Textures directory not found.";
            return false;
        }

        reason = hasLinuxExecutable
            ? "Valid (mb_warband_linux found)."
            : "Valid (mb_warband.exe found).";
        return true;
    }

    // Native Import Status - multi-level checks

    /// <summary>
    /// Import readiness level for the Native module.
    /// Each level includes everything before it.
    /// </summary>
    public enum NativeStatus
    {
        /// <summary>No MBModule asset exists.</summary>
        NotImported,

        /// <summary>Module asset exists but BRF resources not imported yet.</summary>
        ModuleCreated,

        /// <summary>BRF resources are imported (meshes, textures, materials in per-BRF folders).</summary>
        ResourcesImported,

        /// <summary>BRF database is populated with resolved references.</summary>
        DatabasePopulated,

        /// <summary>Full pipeline complete: module data + BRF database + model prefabs.</summary>
        FullyImported
    }

    /// <summary>
    /// Evaluate how far the Native import has progressed.
    /// </summary>
    public NativeStatus GetNativeStatus()
    {
        // 1. Module asset must exist
        string moduleAssetPath = MBPathHelpers.ModAssetPath("Native");
        if (!File.Exists(moduleAssetPath))
            return NativeStatus.NotImported;

        // 2. Resources folder must have BRF subfolders with data.json
        string resourcePath = MBPathHelpers.ModResourcePath("Native");
        if (!Directory.Exists(resourcePath) || !HasBrfFoldersWithData(resourcePath))
            return NativeStatus.ModuleCreated;

        // 3. BRF database must exist and be populated
        string dbPath = MBPathHelpers.ModBRFDataBasePath("Native");
        var brfDb = AssetDatabase.LoadAssetAtPath<ModBrfDataBase>(dbPath);
        if (brfDb == null || brfDb.BrfCount == 0)
            return NativeStatus.ResourcesImported;

        // Check if database has actual resolved data
        bool hasResolvedData = brfDb.BrfAssets.Any(b =>
            b != null && (b.Meshes.Count > 0 || b.Materials.Count > 0));

        if (!hasResolvedData)
            return NativeStatus.ResourcesImported;

        // 4. Model prefabs must exist
        if (!MBEditorUtility.ResourcesHasModels("Native"))
            return NativeStatus.DatabasePopulated;

        return NativeStatus.FullyImported;
    }

    /// <summary>
    /// Quick check: is Native fully imported and ready for other modules to depend on it?
    /// </summary>
    public bool IsNativeReady()
    {
        return GetNativeStatus() == NativeStatus.FullyImported;
    }

    /// <summary>
    /// Backwards compat - returns true if at least the module asset exists.
    /// Use IsNativeReady() for the full check.
    /// </summary>
    public bool NativeCoreDataImported()
    {
        return GetNativeStatus() >= NativeStatus.ModuleCreated;
    }

    // Helpers

    private static bool HasBrfFoldersWithData(string resourcePath)
    {
        if (!Directory.Exists(resourcePath)) return false;

        foreach (var dir in Directory.GetDirectories(resourcePath))
        {
            if (File.Exists(Path.Combine(dir, "data.json")))
                return true;
        }

        return false;
    }
}
