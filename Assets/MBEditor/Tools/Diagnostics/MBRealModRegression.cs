using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using MountAndBlade.Data;
using MountAndBlade.ModdingToolkit;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEngine;

/// <summary>
/// Real Steam Warband module regression entry points (no game assets are copied into the repo).
/// Driven by environment variables; run headlessly through Unity -executeMethod:
///   UMB_REAL_WARBAND_ROOT  path to the Warband install root (read-only)
///   UMB_REAL_WORK_DIR      directory for JSON reports and temporary scene artifacts
///   UMB_REAL_MODULE        module id for the import batch (default Native)
///   UMB_REAL_SCENES        comma separated scene names for the scene batch
///   UMB_REAL_COMPUTE_SCENES comma separated scene names for the GPU compute batch
/// </summary>
public static class MBRealModRegression
{
    private const string DefaultScenes = "scn_village_1,scn_town_1_center,scn_four_ways_inn,scn_castle_3_exterior";
    private const string DefaultComputeScenes = "scn_village_1,scn_four_ways_inn";

    public static void RunNativeImportBatch()
    {
        int exitCode = 0;
        try
        {
            exitCode = RunNativeImport() ? 0 : 1;
        }
        catch (Exception ex)
        {
            UnityEngine.Debug.LogError("[MBRealModRegression] Native import batch failed: " + ex);
            exitCode = 1;
        }
        if (Application.isBatchMode)
            EditorApplication.Exit(exitCode);
    }

    public static void RunSceneBatch()
    {
        int exitCode = 0;
        try
        {
            exitCode = RunScenePipeline() ? 0 : 1;
        }
        catch (Exception ex)
        {
            UnityEngine.Debug.LogError("[MBRealModRegression] Scene batch failed: " + ex);
            exitCode = 1;
        }
        if (Application.isBatchMode)
            EditorApplication.Exit(exitCode);
    }

    public static void RunComputeBatch()
    {
        int exitCode = 0;
        try
        {
            exitCode = RunCompute() ? 0 : 1;
        }
        catch (Exception ex)
        {
            UnityEngine.Debug.LogError("[MBRealModRegression] Compute batch failed: " + ex);
            exitCode = 1;
        }
        if (Application.isBatchMode)
            EditorApplication.Exit(exitCode);
    }

    private static string RequiredEnv(string name)
    {
        string value = Environment.GetEnvironmentVariable(name);
        if (string.IsNullOrEmpty(value))
            throw new InvalidOperationException("Missing required environment variable: " + name);
        return value;
    }

    private static string OptionalEnv(string name, string fallback)
    {
        string value = Environment.GetEnvironmentVariable(name);
        return string.IsNullOrEmpty(value) ? fallback : value;
    }

    private static void WriteReport(string path, object report)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        File.WriteAllText(path, JsonConvert.SerializeObject(report, Formatting.Indented));
        UnityEngine.Debug.Log("[MBRealModRegression] Report written: " + path);
    }

    // ---------------------------------------------------------------------
    // Batch 1: real module asset pipeline import (wizard Phase 1)
    // ---------------------------------------------------------------------
    private static bool RunNativeImport()
    {
        string root = RequiredEnv("UMB_REAL_WARBAND_ROOT");
        string workDir = RequiredEnv("UMB_REAL_WORK_DIR");
        string moduleId = OptionalEnv("UMB_REAL_MODULE", "Native");
        string reportPath = Path.Combine(workDir, "native-import.json");

        if (!Directory.Exists(Path.Combine(root, "Modules", moduleId)))
            throw new DirectoryNotFoundException("Module not found: " + Path.Combine(root, "Modules", moduleId));

        MBEditorSettings settings = MBEditorManager.MbEditorSettings;
        string projectRoot = MBPathHelpers.UnityProjectFolderPath();
        string modAssetDir = Path.Combine(projectRoot, MBPathHelpers.ModPath(moduleId));
        if (Directory.Exists(modAssetDir) || File.Exists(modAssetDir + ".meta") ||
            File.Exists(Path.Combine(projectRoot, MBPathHelpers.ModAssetPath(moduleId))))
        {
            throw new InvalidOperationException(
                "Existing Unity module assets found at " + modAssetDir + "; refusing to overwrite.");
        }

        var totalErrors = 0;
        var totalWarnings = 0;
        var errors = new List<string>();
        var warnings = new List<string>();
        var unsupportedDdsErrors = 0;
        var unityUnsupportedDdsErrors = 0;
        Application.LogCallback logHandler = (condition, stackTrace, type) =>
        {
            if (type == LogType.Error || type == LogType.Exception || type == LogType.Assert)
            {
                totalErrors++;
                if (errors.Count < 80) errors.Add(condition);
                if (condition.IndexOf("Unsupported DDS format", StringComparison.OrdinalIgnoreCase) >= 0)
                    unsupportedDdsErrors++;
                if (condition.IndexOf("Unknown format", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    (condition.IndexOf("Unsupported ", StringComparison.OrdinalIgnoreCase) >= 0 &&
                     condition.IndexOf(".dds file.", StringComparison.OrdinalIgnoreCase) >= 0))
                    unityUnsupportedDdsErrors++;
            }
            else if (type == LogType.Warning)
            {
                totalWarnings++;
                if (warnings.Count < 80) warnings.Add(condition);
            }
        };

        string originalMbPath = settings != null ? settings.MbPath : null;
        var report = new Dictionary<string, object>();
        bool passed = false;
        try
        {
            if (settings == null)
                throw new InvalidOperationException("MBEditorSettings asset is missing.");
            settings.SetMbPath(root);

            MBEditorUtility.CreateEditorModuleData(moduleId);
            MBModule module = AssetDatabase.LoadAssetAtPath<MBModule>(MBPathHelpers.ModAssetPath(moduleId));
            if (module == null)
                throw new InvalidOperationException("Failed to create/load module asset: " + moduleId);

            Application.logMessageReceived += logHandler;
            var sw = Stopwatch.StartNew();
            var wizard = new MBModuleImportWizard();
            MBImportAutomationResult result = wizard.RunAutomatedImport(
                module, includeModelPipeline: false, includePrefabs: false, includeDataConversion: false);
            sw.Stop();

            string resourceAbs = Path.Combine(projectRoot, MBPathHelpers.ModResourcePath(moduleId));
            int brfFolders = 0;
            int ddsFiles = 0;
            var uniqueDds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            int matFiles = 0;
            int objFiles = 0;
            int assetFiles = 0;
            if (Directory.Exists(resourceAbs))
            {
                foreach (string dir in Directory.GetDirectories(resourceAbs))
                {
                    if (File.Exists(Path.Combine(dir, "data.json")))
                        brfFolders++;
                }
                foreach (string file in Directory.GetFiles(resourceAbs, "*", SearchOption.AllDirectories))
                {
                    string ext = Path.GetExtension(file).ToLowerInvariant();
                    if (ext == ".dds") { ddsFiles++; uniqueDds.Add(Path.GetFileName(file)); }
                    else if (ext == ".mat") matFiles++;
                    else if (ext == ".obj") objFiles++;
                    else if (ext == ".asset") assetFiles++;
                }
            }

            var steps = result.Steps.Select(s => new Dictionary<string, object>
            {
                ["step"] = s.Step.ToString(),
                ["name"] = s.Name,
                ["success"] = s.Success,
                ["message"] = s.Message
            }).ToList();
            bool stepsOk = result.Success && result.Steps.Count == 4 && result.Steps.All(s => s.Success);

            report["module"] = moduleId;
            report["warbandRoot"] = root;
            report["moduleSystemPresent"] = Directory.Exists(Path.Combine(root, "Modules", moduleId, "Module_system"));
            report["moduleSystemPath"] = module.ModuleSystemPath ?? "";
            report["durationSeconds"] = Math.Round(sw.Elapsed.TotalSeconds, 2);
            report["steps"] = steps;
            report["importResultSuccess"] = result.Success;
            report["importResultError"] = result.Error ?? "";
            report["brfFoldersWithDataJson"] = brfFolders;
            report["textureCopyCount"] = ddsFiles;
            report["uniqueTextureCount"] = uniqueDds.Count;
            report["materialCount"] = matFiles;
            report["meshObjCount"] = objFiles;
            report["brfAssetCount"] = assetFiles;
            report["logErrors"] = totalErrors;
            report["logWarnings"] = totalWarnings;
            report["unsupportedDdsErrors"] = unsupportedDdsErrors;
            report["unityUnsupportedDdsErrors"] = unityUnsupportedDdsErrors;
            report["errorSamples"] = errors;
            report["warningSamples"] = warnings;

            passed = stepsOk && brfFolders >= 200 && matFiles > 0 && ddsFiles > 0 &&
                     unsupportedDdsErrors == 0 && unityUnsupportedDdsErrors == 0;
        }
        finally
        {
            Application.logMessageReceived -= logHandler;
            if (settings != null)
                settings.SetMbPath(originalMbPath);

            try
            {
                if (Directory.Exists(modAssetDir))
                    Directory.Delete(modAssetDir, true);
                if (File.Exists(modAssetDir + ".meta"))
                    File.Delete(modAssetDir + ".meta");
                string modulesDir = Path.Combine(projectRoot, MBPathHelpers.MBModulesFolder);
                if (Directory.Exists(modulesDir) && Directory.GetFileSystemEntries(modulesDir).Length == 0)
                    Directory.Delete(modulesDir);
                if (File.Exists(modulesDir + ".meta"))
                    File.Delete(modulesDir + ".meta");
                AssetDatabase.Refresh();
            }
            catch (Exception ex)
            {
                UnityEngine.Debug.LogWarning("[MBRealModRegression] Cleanup warning: " + ex.Message);
            }
        }

        report["passed"] = passed;
        WriteReport(reportPath, report);
        return passed;
    }

    public static void RunModuleSystemImportBatch()
    {
        int exitCode = 0;
        try
        {
            exitCode = RunModuleSystemImport() ? 0 : 1;
        }
        catch (Exception ex)
        {
            UnityEngine.Debug.LogError("[MBRealModRegression] Module system import batch failed: " + ex);
            exitCode = 1;
        }
        if (Application.isBatchMode)
            EditorApplication.Exit(exitCode);
    }

    private static int CountFiles(string directory, string pattern)
    {
        if (string.IsNullOrEmpty(directory) || !Directory.Exists(directory))
            return 0;
        return Directory.GetFiles(directory, pattern, SearchOption.AllDirectories).Length;
    }

    // ---------------------------------------------------------------------
    // Batch 1b: full wizard import with a real Module System (Phase 2)
    //   ConfigurePaths -> ConvertToJson -> ScriptableObjects -> Models/Prefabs
    // ---------------------------------------------------------------------
    private static bool RunModuleSystemImport()
    {
        string root = RequiredEnv("UMB_REAL_WARBAND_ROOT");
        string workDir = RequiredEnv("UMB_REAL_WORK_DIR");
        string moduleSystemPath = RequiredEnv("UMB_REAL_MODULE_SYSTEM");
        string moduleId = OptionalEnv("UMB_REAL_MODULE", "Native");
        string reportPath = Path.Combine(workDir, "module-system-import.json");

        if (!Directory.Exists(Path.Combine(root, "Modules", moduleId)))
            throw new DirectoryNotFoundException("Module not found: " + Path.Combine(root, "Modules", moduleId));
        if (!Directory.Exists(moduleSystemPath))
            throw new DirectoryNotFoundException("Module System path not found: " + moduleSystemPath);

        var expectedConverters = MBDataJsonImporter.ConverterConfigs;
        var missingModuleFiles = expectedConverters
            .Where(c => MBFileSystemUtil.GetFilesCaseInsensitive(
                moduleSystemPath, c.RequiredModuleFile, SearchOption.AllDirectories).Length == 0)
            .Select(c => c.RequiredModuleFile)
            .ToList();

        MBEditorSettings settings = MBEditorManager.MbEditorSettings;
        string projectRoot = MBPathHelpers.UnityProjectFolderPath();
        string modAssetDir = Path.Combine(projectRoot, MBPathHelpers.ModPath(moduleId));
        if (Directory.Exists(modAssetDir) || File.Exists(modAssetDir + ".meta") ||
            File.Exists(Path.Combine(projectRoot, MBPathHelpers.ModAssetPath(moduleId))))
        {
            throw new InvalidOperationException(
                "Existing Unity module assets found at " + modAssetDir + "; refusing to overwrite.");
        }

        var totalErrors = 0;
        var totalWarnings = 0;
        var errors = new List<string>();
        var warnings = new List<string>();
        var unsupportedDdsErrors = 0;
        var unityUnsupportedDdsErrors = 0;
        Application.LogCallback logHandler = (condition, stackTrace, type) =>
        {
            if (type == LogType.Error || type == LogType.Exception || type == LogType.Assert)
            {
                totalErrors++;
                if (errors.Count < 120) errors.Add(condition);
                if (condition.IndexOf("Unsupported DDS format", StringComparison.OrdinalIgnoreCase) >= 0)
                    unsupportedDdsErrors++;
                if (condition.IndexOf("Unknown format", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    (condition.IndexOf("Unsupported ", StringComparison.OrdinalIgnoreCase) >= 0 &&
                     condition.IndexOf(".dds file.", StringComparison.OrdinalIgnoreCase) >= 0))
                    unityUnsupportedDdsErrors++;
            }
            else if (type == LogType.Warning)
            {
                totalWarnings++;
                if (warnings.Count < 120) warnings.Add(condition);
            }
        };

        string originalMbPath = settings != null ? settings.MbPath : null;
        var report = new Dictionary<string, object>();
        bool passed = false;
        try
        {
            if (missingModuleFiles.Count > 0)
            {
                throw new InvalidOperationException(
                    "Missing Module System source files under " + moduleSystemPath + ": " +
                    string.Join(", ", missingModuleFiles));
            }

            if (settings == null)
                throw new InvalidOperationException("MBEditorSettings asset is missing.");
            settings.SetMbPath(root);

            MBEditorUtility.CreateEditorModuleData(moduleId);
            MBModule module = AssetDatabase.LoadAssetAtPath<MBModule>(MBPathHelpers.ModAssetPath(moduleId));
            if (module == null)
                throw new InvalidOperationException("Failed to create/load module asset: " + moduleId);

            module.ModuleSystemPath = moduleSystemPath;
            EditorUtility.SetDirty(module);
            AssetDatabase.SaveAssets();

            Application.logMessageReceived += logHandler;
            var sw = Stopwatch.StartNew();
            var wizard = new MBModuleImportWizard();
            MBImportAutomationResult result = wizard.RunAutomatedImport(
                module, includeModelPipeline: true, includePrefabs: true, includeDataConversion: true);
            sw.Stop();

            string jsonAbs = Path.Combine(projectRoot, MBPathHelpers.ModDataBaseJsonDirectoryPath(moduleId));
            string dataAbs = Path.Combine(projectRoot, MBPathHelpers.ModDataBaseDirectoryPath(moduleId));
            string prefabsAbs = Path.Combine(projectRoot, MBPathHelpers.ModPrefabsPath(moduleId));
            string resourceAbs = Path.Combine(projectRoot, MBPathHelpers.ModResourcePath(moduleId));

            int jsonFiles = CountFiles(jsonAbs, "*_full.json");
            int scriptableAssets = CountFiles(dataAbs, "*.asset");
            int entityPrefabs = CountFiles(prefabsAbs, "*.prefab");
            int modelPrefabs = CountFiles(resourceAbs, "*.prefab");
            int brfFolders = Directory.Exists(resourceAbs)
                ? Directory.GetDirectories(resourceAbs)
                    .Count(d => File.Exists(Path.Combine(d, "data.json")))
                : 0;
            int materialCount = CountFiles(resourceAbs, "*.mat");
            int meshObjCount = CountFiles(resourceAbs, "*.obj");
            int brfAssetCount = CountFiles(resourceAbs, "*.asset");

            var steps = result.Steps.Select(s => new Dictionary<string, object>
            {
                ["step"] = s.Step.ToString(),
                ["name"] = s.Name,
                ["success"] = s.Success,
                ["message"] = s.Message
            }).ToList();
            bool stepsOk = result.Success && result.Steps.Count == 11 &&
                           result.Steps.All(s => s.Success);
            bool configurePathsOk = MBDataJsonImporter.ConverterConfigs.All(c => c.IsFound);

            var converterReports = MBDataJsonImporter.ConverterConfigs.Select(c => new Dictionary<string, object>
            {
                ["converter"] = c.ConverterFileName,
                ["requiredModuleFile"] = c.RequiredModuleFile,
                ["outputJsonName"] = c.OutputJsonName,
                ["found"] = c.IsFound,
                ["manualPath"] = c.ManualPath ?? ""
            }).ToList();

            report["module"] = moduleId;
            report["warbandRoot"] = root;
            report["moduleSystemPath"] = moduleSystemPath;
            report["moduleSystemPresentInGameModule"] = Directory.Exists(
                Path.Combine(root, "Modules", moduleId, "Module_system"));
            report["configurePathsComplete"] = configurePathsOk;
            report["expectedConverterCount"] = expectedConverters.Count;
            report["wizardFoundConverterCount"] = MBDataJsonImporter.ConverterConfigs.Count(c => c.IsFound);
            report["missingModuleFiles"] = missingModuleFiles;
            report["converters"] = converterReports;
            report["durationSeconds"] = Math.Round(sw.Elapsed.TotalSeconds, 2);
            report["steps"] = steps;
            report["importResultSuccess"] = result.Success;
            report["importResultError"] = result.Error ?? "";
            report["jsonFileCount"] = jsonFiles;
            report["scriptableObjectAssetCount"] = scriptableAssets;
            report["entityPrefabCount"] = entityPrefabs;
            report["modelPrefabCount"] = modelPrefabs;
            report["brfFoldersWithDataJson"] = brfFolders;
            report["materialCount"] = materialCount;
            report["meshObjCount"] = meshObjCount;
            report["brfAssetCount"] = brfAssetCount;
            report["logErrors"] = totalErrors;
            report["logWarnings"] = totalWarnings;
            report["unsupportedDdsErrors"] = unsupportedDdsErrors;
            report["unityUnsupportedDdsErrors"] = unityUnsupportedDdsErrors;
            report["errorSamples"] = errors;
            report["warningSamples"] = warnings;

            passed = stepsOk && configurePathsOk && jsonFiles == expectedConverters.Count &&
                     scriptableAssets > 0 && entityPrefabs > 0 && modelPrefabs > 0 &&
                     brfFolders >= 200 && unsupportedDdsErrors == 0 && unityUnsupportedDdsErrors == 0;
        }
        finally
        {
            Application.logMessageReceived -= logHandler;
            if (settings != null)
                settings.SetMbPath(originalMbPath);

            try
            {
                if (Directory.Exists(modAssetDir))
                    Directory.Delete(modAssetDir, true);
                if (File.Exists(modAssetDir + ".meta"))
                    File.Delete(modAssetDir + ".meta");
                string modulesDir = Path.Combine(projectRoot, MBPathHelpers.MBModulesFolder);
                if (Directory.Exists(modulesDir) && Directory.GetFileSystemEntries(modulesDir).Length == 0)
                    Directory.Delete(modulesDir);
                if (File.Exists(modulesDir + ".meta"))
                    File.Delete(modulesDir + ".meta");
                AssetDatabase.Refresh();
            }
            catch (Exception ex)
            {
                UnityEngine.Debug.LogWarning("[MBRealModRegression] Cleanup warning: " + ex.Message);
            }
        }

        report["passed"] = passed;
        WriteReport(reportPath, report);
        return passed;
    }

    // ---------------------------------------------------------------------
    // Batch 2: real scene unpack / terrain hash / repack / props export
    // ---------------------------------------------------------------------
    private static Dictionary<string, string> ParseSceneHashes(string scenesTxt)
    {
        var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        if (!File.Exists(scenesTxt))
            throw new FileNotFoundException("scenes.txt not found", scenesTxt);
        foreach (string line in File.ReadAllLines(scenesTxt))
        {
            if (!line.StartsWith("scn_", StringComparison.OrdinalIgnoreCase))
                continue;
            string[] parts = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length >= 11)
                result[parts[0]] = parts[10];
        }
        return result;
    }

    private static void CopyDirectory(string source, string destination)
    {
        Directory.CreateDirectory(destination);
        foreach (string file in Directory.GetFiles(source))
            File.Copy(file, Path.Combine(destination, Path.GetFileName(file)), true);
        foreach (string dir in Directory.GetDirectories(source))
            CopyDirectory(dir, Path.Combine(destination, Path.GetFileName(dir)));
    }

    private static string ObjectKey(string type, string str, int entryNo)
    {
        if (type == "entry") return "entry|entry_no=" + entryNo;
        if (type == "plant") return "plant|str=" + (str ?? "");
        if (type == "item") return "item|str=" + (str ?? "");
        if (type == "prop") return "prop|str=" + (str ?? "");
        if (type == "passage") return "passage|id=" + entryNo;
        return type + "|" + (str ?? "");
    }

    private static bool RunScenePipeline()
    {
        string root = RequiredEnv("UMB_REAL_WARBAND_ROOT");
        string workDir = RequiredEnv("UMB_REAL_WORK_DIR");
        string moduleId = OptionalEnv("UMB_REAL_MODULE", "Native");
        string[] scenes = OptionalEnv("UMB_REAL_SCENES", DefaultScenes)
            .Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries)
            .Select(s => s.Trim())
            .Where(s => s.Length > 0)
            .ToArray();

        string scenesTxt = Path.Combine(root, "Modules", moduleId, "scenes.txt");
        Dictionary<string, string> hashes = ParseSceneHashes(scenesTxt);
        string sbScoDir = Path.Combine(root, "Modules", moduleId, "SceneObj");
        string reportPath = Path.Combine(workDir, "scene-pipeline.json");

        string sceneModuleId = "RealRegression_" + Guid.NewGuid().ToString("N").Substring(0, 8);
        string modulesRoot = Path.Combine(Application.dataPath, "MBModules");
        string moduleRoot = Path.Combine(modulesRoot, sceneModuleId);
        string fakeWarband = Path.Combine(workDir, "fake-warband");
        string outputScenesRoot = Path.Combine(workDir, "scenes");

        MBEditorSettings settings = MBEditorManager.MbEditorSettings;
        string originalMbPath = settings != null ? settings.MbPath : null;
        MBModule module = ScriptableObject.CreateInstance<MBModule>();
        module.ID = sceneModuleId;
        module.name = sceneModuleId;

        var sceneReports = new List<Dictionary<string, object>>();
        bool allPassed = true;
        try
        {
            if (settings == null)
                throw new InvalidOperationException("MBEditorSettings asset is missing.");
            settings.SetMbPath(fakeWarband);
            Directory.CreateDirectory(Path.Combine(fakeWarband, "Modules", sceneModuleId, "SceneObj"));

            foreach (string scene in scenes)
            {
                var info = new Dictionary<string, object>();
                var sceneSw = Stopwatch.StartNew();
                bool scenePassed = true;
                GameObject managerGo = null;
                var createdObjects = new List<GameObject>();
                var createdData = new List<UnityEngine.Object>();
                try
                {
                    if (!hashes.TryGetValue(scene, out string hash))
                        throw new InvalidOperationException("Scene hash not found in scenes.txt: " + scene);
                    string scoPath = Path.Combine(sbScoDir, scene + ".sco");
                    if (!File.Exists(scoPath))
                        throw new FileNotFoundException("Real SCO not found", scoPath);

                    string sceneDir = Path.Combine(moduleRoot, "MBScenes", scene);
                    string scoDataDir = Path.Combine(sceneDir, "ScoData");
                    string genDataDir = Path.Combine(sceneDir, "GeneratorData");
                    Directory.CreateDirectory(scoDataDir);
                    Directory.CreateDirectory(genDataDir);
                    string exportRoot = Path.Combine(outputScenesRoot, scene);
                    Directory.CreateDirectory(exportRoot);

                    // 1) SCO unpack through ScoHelpers -> native mab_sco_unpack
                    ScoHelpers.ExtractSco(scoPath, scoDataDir);
                    bool scoOk = File.Exists(Path.Combine(scoDataDir, "mission_objects.json"));
                    if (scoOk)
                        CopyDirectory(scoDataDir, Path.Combine(exportRoot, "ScoData"));

                    // 2) Real terrain hash extraction through MBTerrainGeneratorHelpers -> native TerrainGenerator
                    string missingFloraDb = Path.Combine(genDataDir, "flora_db.json");
                    bool terrainOk = MBTerrainGeneratorHelpers.ExtractHashData(hash, genDataDir, missingFloraDb);
                    float[,] heightmap = terrainOk ? MBTerrainGeneratorHelpers.ReadHeightmap(genDataDir) : null;
                    int hmW = heightmap != null ? heightmap.GetLength(0) : 0;
                    int hmH = heightmap != null ? heightmap.GetLength(1) : 0;
                    float minH = float.MaxValue, maxH = float.MinValue;
                    bool hmFinite = heightmap != null;
                    if (heightmap != null)
                    {
                        for (int y = 0; y < hmH; y++)
                        for (int x = 0; x < hmW; x++)
                        {
                            float v = heightmap[x, y];
                            if (float.IsNaN(v) || float.IsInfinity(v)) hmFinite = false;
                            if (v < minH) minH = v;
                            if (v > maxH) maxH = v;
                        }
                    }
                    if (terrainOk)
                        CopyDirectory(genDataDir, Path.Combine(exportRoot, "GeneratorData"));

                    // 3) Repack through MBSceneDataManager.RepackSCO -> native mab_sco_repack
                    managerGo = new GameObject("RealSceneDataManager_" + scene);
                    var manager = managerGo.AddComponent<MBSceneDataManager>();
                    manager.Module = module;
                    manager.SceneName = scene;
                    var repack = manager.RepackSCO();
                    string repackedPath = Path.Combine(sceneDir, "scn_" + scene + ".sco");
                    bool repackOk = repack.success && File.Exists(repackedPath);
                    long repackBytes = repackOk ? new FileInfo(repackedPath).Length : 0;
                    if (repackOk)
                        File.Copy(repackedPath, Path.Combine(exportRoot, "scn_" + scene + "_repacked.sco"), true);
                    string copiedPath = Path.Combine(fakeWarband, "Modules", sceneModuleId, "SceneObj", "scn_" + scene + ".sco");
                    bool copiedOk = repackOk && File.Exists(copiedPath) &&
                                    new FileInfo(copiedPath).Length == repackBytes;

                    // 4) Export props from entities reconstructed from the real mission_objects.json
                    string missionObjectsPath = Path.Combine(scoDataDir, "mission_objects.json");
                    JArray missionObjects = scoOk ? JArray.Parse(File.ReadAllText(missionObjectsPath)) : new JArray();
                    var expectedKeys = new Dictionary<string, int>();
                    int createdEntityCount = 0;
                    int skippedEntityCount = 0;
                    foreach (JObject obj in missionObjects.OfType<JObject>())
                    {
                        string type = (string)obj["type"] ?? "";
                        string str = (string)obj["str"] ?? "";
                        int entryNo = obj["entry_no"] != null ? (int)obj["entry_no"] : 0;
                        string key = ObjectKey(type, str, entryNo);
                        expectedKeys[key] = expectedKeys.TryGetValue(key, out int c) ? c + 1 : 1;

                        var go = new GameObject("RealEntity_" + type);
                        createdObjects.Add(go);
                        JArray pos = obj["pos"] as JArray;
                        if (pos != null && pos.Count >= 3)
                            go.transform.position = new Vector3((float)pos[0], (float)pos[1], (float)pos[2]);
                        switch (type)
                        {
                            case "entry":
                                var entry = go.AddComponent<MBEntryPoint>();
                                entry.EntryNumber = entryNo;
                                createdEntityCount++;
                                break;
                            case "prop":
                                var prop = go.AddComponent<MBSceneProp>();
                                var propData = ScriptableObject.CreateInstance<MBScenePropData>();
                                createdData.Add(propData);
                                propData.PropID = str.StartsWith("spr_", StringComparison.Ordinal) ? str.Substring(4) : str;
                                prop.ScenePropData = propData;
                                createdEntityCount++;
                                break;
                            case "item":
                                var item = go.AddComponent<MBItem>();
                                var itemData = ScriptableObject.CreateInstance<MBItemData>();
                                createdData.Add(itemData);
                                itemData.ItemID = str.StartsWith("itm_", StringComparison.Ordinal) ? str.Substring(4) : str;
                                item.ItemData = itemData;
                                createdEntityCount++;
                                break;
                            case "plant":
                                var flora = go.AddComponent<MBFlora>();
                                var floraData = ScriptableObject.CreateInstance<MBFloraData>();
                                createdData.Add(floraData);
                                floraData.FloraID = str;
                                flora.FloraData = floraData;
                                flora.FloraVariantID = entryNo;
                                createdEntityCount++;
                                break;
                            case "passage":
                                var passage = go.AddComponent<MBPassage>();
                                passage.PassageId = obj["id"] != null ? (long)obj["id"] : 0;
                                passage.EntryNumber = entryNo;
                                passage.MenuNumber = obj["menu_entry_no"] != null ? (int)obj["menu_entry_no"] : 0;
                                createdEntityCount++;
                                break;
                            default:
                                skippedEntityCount++;
                                break;
                        }
                    }

                    string exportPath = Path.Combine(exportRoot, "mission_objects_export.json");
                    var exportResult = manager.ExportProps(exportPath);
                    var actualKeys = new Dictionary<string, int>();
                    int exportedCount = 0;
                    if (exportResult.success && File.Exists(exportPath))
                    {
                        JArray exported = JArray.Parse(File.ReadAllText(exportPath));
                        exportedCount = exported.Count;
                        foreach (JObject obj in exported.OfType<JObject>())
                        {
                            string type = (string)obj["type"] ?? "";
                            string str = (string)obj["str"] ?? "";
                            int entryNo = obj["entry_no"] != null ? (int)obj["entry_no"] : 0;
                            string key = ObjectKey(type, str, entryNo);
                            actualKeys[key] = actualKeys.TryGetValue(key, out int c) ? c + 1 : 1;
                        }
                    }
                    bool exportKeysMatch = expectedKeys.Count == actualKeys.Count &&
                        expectedKeys.All(kv => actualKeys.TryGetValue(kv.Key, out int ac) && ac == kv.Value);
                    bool exportOk = exportResult.success && File.Exists(exportPath) &&
                                    exportedCount == missionObjects.Count && exportKeysMatch &&
                                    skippedEntityCount == 0;

                    sceneSw.Stop();
                    info["scene"] = scene;
                    info["hash"] = hash;
                    info["heightmapWidth"] = hmW;
                    info["heightmapHeight"] = hmH;
                    info["heightmapFinite"] = hmFinite;
                    info["heightmapMin"] = hmFinite && heightmap != null ? Math.Round(minH, 6) : 0;
                    info["heightmapMax"] = hmFinite && heightmap != null ? Math.Round(maxH, 6) : 0;
                    info["scoUnpacked"] = scoOk;
                    info["terrainExtracted"] = terrainOk && heightmap != null && hmFinite;
                    info["repackSuccess"] = repackOk;
                    info["repackBytes"] = repackBytes;
                    info["copiedToEngineSceneObj"] = copiedOk;
                    info["missionObjectCount"] = missionObjects.Count;
                    info["createdEntityCount"] = createdEntityCount;
                    info["exportedPropCount"] = exportedCount;
                    info["exportKeysMatch"] = exportKeysMatch;
                    info["exportSkippedTypes"] = skippedEntityCount;
                    info["durationSeconds"] = Math.Round(sceneSw.Elapsed.TotalSeconds, 2);
                    scenePassed = scoOk && terrainOk && heightmap != null && hmFinite &&
                                  repackOk && copiedOk && exportOk;
                }
                catch (Exception ex)
                {
                    info["error"] = ex.GetType().Name + ": " + ex.Message;
                    scenePassed = false;
                }
                finally
                {
                    foreach (GameObject go in createdObjects)
                        if (go != null) UnityEngine.Object.DestroyImmediate(go);
                    foreach (UnityEngine.Object data in createdData)
                        if (data != null) UnityEngine.Object.DestroyImmediate(data);
                    if (managerGo != null) UnityEngine.Object.DestroyImmediate(managerGo);
                }
                info["passed"] = scenePassed;
                sceneReports.Add(info);
                allPassed &= scenePassed;
            }
        }
        finally
        {
            if (settings != null)
                settings.SetMbPath(originalMbPath);
            if (module != null) UnityEngine.Object.DestroyImmediate(module);
            try
            {
                if (Directory.Exists(moduleRoot))
                    Directory.Delete(moduleRoot, true);
                if (File.Exists(moduleRoot + ".meta"))
                    File.Delete(moduleRoot + ".meta");
                if (Directory.Exists(modulesRoot) && Directory.GetFileSystemEntries(modulesRoot).Length == 0)
                    Directory.Delete(modulesRoot);
                if (File.Exists(modulesRoot + ".meta"))
                    File.Delete(modulesRoot + ".meta");
                AssetDatabase.Refresh();
            }
            catch (Exception ex)
            {
                UnityEngine.Debug.LogWarning("[MBRealModRegression] Scene cleanup warning: " + ex.Message);
            }
        }

        WriteReport(reportPath, new Dictionary<string, object>
        {
            ["module"] = moduleId,
            ["warbandRoot"] = root,
            ["scenes"] = sceneReports,
            ["passed"] = allPassed
        });
        return allPassed;
    }

    // ---------------------------------------------------------------------
    // Batch 3: real heightmap / real layer data GPU compute verification
    // ---------------------------------------------------------------------
    private static Color QuantizeColor(Color c)
    {
        return new Color(
            Mathf.Clamp01(Mathf.Round(c.r * 255f) / 255f),
            Mathf.Clamp01(Mathf.Round(c.g * 255f) / 255f),
            Mathf.Clamp01(Mathf.Round(c.b * 255f) / 255f),
            Mathf.Clamp01(Mathf.Round(c.a * 255f) / 255f));
    }

    private static Color SampleBilinear(Color[] tex, int width, int height, float u, float v)
    {
        float fx = u * width - 0.5f;
        float fy = v * height - 0.5f;
        int x0 = Mathf.FloorToInt(fx);
        int y0 = Mathf.FloorToInt(fy);
        float tx = fx - x0;
        float ty = fy - y0;
        int ix0 = Mathf.Clamp(x0, 0, width - 1);
        int ix1 = Mathf.Clamp(x0 + 1, 0, width - 1);
        int iy0 = Mathf.Clamp(y0, 0, height - 1);
        int iy1 = Mathf.Clamp(y0 + 1, 0, height - 1);
        Color c00 = tex[iy0 * width + ix0];
        Color c10 = tex[iy0 * width + ix1];
        Color c01 = tex[iy1 * width + ix0];
        Color c11 = tex[iy1 * width + ix1];
        Color top = Color.Lerp(c00, c10, tx);
        Color bottom = Color.Lerp(c01, c11, tx);
        return Color.Lerp(top, bottom, ty);
    }
    private static bool RunCompute()
    {
        string workDir = RequiredEnv("UMB_REAL_WORK_DIR");
        string[] scenes = OptionalEnv("UMB_REAL_COMPUTE_SCENES", DefaultComputeScenes)
            .Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries)
            .Select(s => s.Trim())
            .Where(s => s.Length > 0)
            .ToArray();
        string reportPath = Path.Combine(workDir, "compute.json");

        string erosionPath = "Assets/MBEditor/Tools/SceneEditor/SceneManager/SceneDataManagerTabSystem/HatchlingErosion.compute";
        string tintPath = "Assets/MBEditor/Tools/SceneEditor/SceneManager/SceneDataManagerTabSystem/TintComposite.compute";
        ComputeShader erosion = AssetDatabase.LoadAssetAtPath<ComputeShader>(erosionPath);
        ComputeShader tint = AssetDatabase.LoadAssetAtPath<ComputeShader>(tintPath);

        var sceneReports = new List<Dictionary<string, object>>();
        bool allPassed = MBGpuSupport.SupportsComputeShaders && erosion != null && tint != null;

        foreach (string scene in scenes)
        {
            var info = new Dictionary<string, object>();
            bool scenePassed = true;
            RenderTexture tintRt = null;
            Texture2D layer0 = null, layer1 = null;
            try
            {
                string genDir = Path.Combine(workDir, "scenes", scene, "GeneratorData");
                float[,] heights = MBTerrainGeneratorHelpers.ReadHeightmap(genDir);
                if (heights == null)
                    throw new FileNotFoundException("Heightmap missing for scene: " + genDir);
                int width = heights.GetLength(0);
                int height = heights.GetLength(1);
                if (width != height)
                    throw new InvalidOperationException($"Non-square heightmap {width}x{height} is not supported by TerrainErosionProcessor.ProcessHeightmap");

                // --- Erosion on the real Native terrain heightmap ---
                var settings = TerrainErosionProcessor.ErosionSettings.Light;
                settings.kernelSize = 2;
                settings.layersCount = 8;
                settings.erosionStrength = 0.5f;
                settings.passes = 1;
                settings.useAdaptiveKernel = false;
                var sw = Stopwatch.StartNew();
                float[,] eroded = TerrainErosionProcessor.ProcessHeightmap(heights, settings, erosion);
                sw.Stop();
                bool erosionDims = eroded != null &&
                                   eroded.GetLength(0) == width && eroded.GetLength(1) == height;
                bool erosionFinite = erosionDims;
                float maxDelta = 0f;
                double sumDelta = 0.0;
                int changed = 0;
                if (erosionDims)
                {
                    for (int y = 0; y < height; y++)
                    for (int x = 0; x < width; x++)
                    {
                        float v = eroded[x, y];
                        if (float.IsNaN(v) || float.IsInfinity(v)) erosionFinite = false;
                        float d = Mathf.Abs(v - heights[x, y]);
                        maxDelta = Mathf.Max(maxDelta, d);
                        sumDelta += d;
                        if (d > 1e-5f) changed++;
                    }
                }
                double changedFraction = width * height > 0 ? (double)changed / (width * height) : 0;
                bool erosionOk = erosionDims && erosionFinite && maxDelta > 1e-4f && changedFraction > 0.01;

                // --- TintComposite on real terrain layer files ---
                float[,] green = MBTerrainGeneratorHelpers.ReadLayerFile(Path.Combine(genDir, "tlt_green.txt"));
                float[,] rock = MBTerrainGeneratorHelpers.ReadLayerFile(Path.Combine(genDir, "tlt_rock.txt"));
                if (green == null || rock == null)
                    throw new InvalidOperationException("Missing real layer files (tlt_green/tlt_rock) for " + scene);

                layer0 = new Texture2D(width, height, TextureFormat.RGBA32, false, true);
                layer1 = new Texture2D(width, height, TextureFormat.RGBA32, false, true);
                layer0.filterMode = FilterMode.Point;
                layer1.filterMode = FilterMode.Point;
                layer0.wrapMode = TextureWrapMode.Clamp;
                layer1.wrapMode = TextureWrapMode.Clamp;
                var pixels0 = new Color[width * height];
                var pixels1 = new Color[width * height];
                for (int y = 0; y < height; y++)
                for (int x = 0; x < width; x++)
                {
                    float w0 = Mathf.Clamp01(green[x, y]);
                    float w1 = Mathf.Clamp01(rock[x, y]);
                    pixels0[y * width + x] = QuantizeColor(
                        new Color(1f - 0.5f * w0, 1f - 0.25f * w0, 1f - 0.75f * w0, 1f));
                    pixels1[y * width + x] = QuantizeColor(
                        new Color(1f - 0.8f * w1, 1f - 0.4f * w1, 1f - 0.2f * w1, 1f));
                }
                layer0.SetPixels(pixels0);
                layer0.Apply(false, false);
                layer1.SetPixels(pixels1);
                layer1.Apply(false, false);

                tintRt = new RenderTexture(width, height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
                tintRt.enableRandomWrite = true;
                tintRt.filterMode = FilterMode.Point;
                tintRt.wrapMode = TextureWrapMode.Clamp;
                if (!tintRt.Create())
                    throw new InvalidOperationException("RenderTexture.Create() failed for " + width + "x" + height);

                int kernel = tint.FindKernel("CompositeAll");
                tint.SetTexture(kernel, "_Output", tintRt);
                tint.SetInts("_OutputSize", width, height);
                tint.SetInt("_LayerCount", 2);
                for (int i = 0; i < 8; i++)
                    tint.SetTexture(kernel, "_Layer" + i, i == 0 ? layer0 : layer1);
                var layerSettings = new Vector4[8];
                for (int i = 0; i < 8; i++)
                    layerSettings[i] = Vector4.zero;
                layerSettings[0] = new Vector4(1f, 0f, 1f, 0f); // opacity 1, MULTIPLY, active
                layerSettings[1] = new Vector4(1f, 0f, 1f, 0f);
                tint.SetVectorArray("_LayerSettings", layerSettings);
                tint.Dispatch(kernel, Mathf.CeilToInt(width / 8f), Mathf.CeilToInt(height / 8f), 1);

                RenderTexture previous = RenderTexture.active;
                RenderTexture.active = tintRt;
                var readback = new Texture2D(width, height, TextureFormat.RGBA32, false, true);
                readback.ReadPixels(new Rect(0, 0, width, height), 0, 0);
                readback.Apply();
                RenderTexture.active = previous;

                float maxDiff = 0f;
                double sumDiff = 0.0;
                int outside = 0;
                int nonWhite = 0;
                var mismatchSamples = new List<string>();
                Color[] actual = readback.GetPixels();
                for (int i = 0; i < actual.Length; i++)
                {
                    int px = i % width, py = i / width;
                    float u = px / (float)(width - 1);
                    float v = py / (float)(height - 1);
                    // CompositeAll samples with the shader's linear_clamp_sampler and the
                    // uv = pixel / (OutputSize - 1) mapping; emulate bilinear sampling on
                    // the quantized 8-bit layer textures for the CPU reference.
                    Color s0 = SampleBilinear(pixels0, width, height, u, v);
                    Color s1 = SampleBilinear(pixels1, width, height, u, v);
                    float r = 1f, g = 1f, b = 1f;
                    if (!(s0.r >= 0.999f && s0.g >= 0.999f && s0.b >= 0.999f))
                    {
                        r *= s0.r; g *= s0.g; b *= s0.b;
                    }
                    if (!(s1.r >= 0.999f && s1.g >= 0.999f && s1.b >= 0.999f))
                    {
                        r *= s1.r; g *= s1.g; b *= s1.b;
                    }
                    var e = new Color(Mathf.Clamp01(r), Mathf.Clamp01(g), Mathf.Clamp01(b), 1f);
                    Color a = actual[i];
                    float d = Mathf.Max(Mathf.Abs(a.r - e.r), Mathf.Abs(a.g - e.g), Mathf.Abs(a.b - e.b));
                    maxDiff = Mathf.Max(maxDiff, d);
                    sumDiff += d;
                    if (d > 0.02f)
                    {
                        outside++;
                        if (mismatchSamples.Count < 6)
                        {
                            mismatchSamples.Add(
                                $"({px},{py}) actual=({a.r:F3},{a.g:F3},{a.b:F3}) expected=({e.r:F3},{e.g:F3},{e.b:F3}) " +
                                $"green={green[px, py]:F3} rock={rock[px, py]:F3}");
                        }
                    }
                    if (e.r < 0.999f || e.g < 0.999f || e.b < 0.999f) nonWhite++;
                }
                UnityEngine.Object.DestroyImmediate(readback);
                info["tintMismatchSamples"] = mismatchSamples;
                bool tintOk = outside == 0 && nonWhite > width * height / 10;

                info["scene"] = scene;
                info["heightmapWidth"] = width;
                info["heightmapHeight"] = height;
                info["erosionPassed"] = erosionOk;
                info["erosionMilliseconds"] = Math.Round(sw.Elapsed.TotalMilliseconds, 1);
                info["erosionFinite"] = erosionFinite;
                info["erosionMaxAbsDelta"] = Math.Round(maxDelta, 6);
                info["erosionMeanAbsDelta"] = Math.Round(width * height > 0 ? sumDelta / (width * height) : 0, 6);
                info["erosionChangedFraction"] = Math.Round(changedFraction, 4);
                info["tintPassed"] = tintOk;
                info["tintMaxDiff"] = Math.Round(maxDiff, 5);
                info["tintMeanDiff"] = Math.Round(actual.Length > 0 ? sumDiff / actual.Length : 0, 6);
                info["tintPixelsOutsideTolerance"] = outside;
                info["tintNonWhitePixels"] = nonWhite;
                scenePassed = erosionOk && tintOk;
            }
            catch (Exception ex)
            {
                info["error"] = ex.GetType().Name + ": " + ex.Message;
                scenePassed = false;
            }
            finally
            {
                if (layer0 != null) UnityEngine.Object.DestroyImmediate(layer0);
                if (layer1 != null) UnityEngine.Object.DestroyImmediate(layer1);
                if (tintRt != null)
                {
                    tintRt.Release();
                    UnityEngine.Object.DestroyImmediate(tintRt);
                }
            }
            info["passed"] = scenePassed;
            sceneReports.Add(info);
            allPassed &= scenePassed;
        }

        WriteReport(reportPath, new Dictionary<string, object>
        {
            ["graphicsDeviceType"] = SystemInfo.graphicsDeviceType.ToString(),
            ["graphicsDeviceName"] = SystemInfo.graphicsDeviceName,
            ["supportsComputeShaders"] = MBGpuSupport.SupportsComputeShaders,
            ["erosionShaderLoaded"] = erosion != null,
            ["tintShaderLoaded"] = tint != null,
            ["scenes"] = sceneReports,
            ["passed"] = allPassed
        });
        return allPassed;
    }
}
