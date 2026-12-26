using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using MountAndBlade.Data;
using MountAndBlade.ModdingToolkit;
using Newtonsoft.Json.Linq;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;

#if UNITY_EDITOR_LINUX
/// <summary>
/// Iteration 5 end-to-end Linux module import test (UMB-L15).
/// Builds a synthetic minimal Warband module layout under a temp folder (module.ini,
/// Module_system, synthetic BRF, synthetic DDS textures), runs the module import wizard's
/// data pipeline headlessly through the native Linux external tools, then exercises the
/// scene/terrain (SCO unpack, TerrainGenerator, RepackSCO, ExportProps) and save/export path.
/// GUI clicks (folder pickers, dialogs, editor window rendering, editor restart) are covered
/// separately by docs/linux/desktop-gui-acceptance.md.
/// </summary>
public class MBLinuxEndToEndTests
{
    private const string FixtureHash = "0x00000000364c8a1e80014050000060680001093200003039";
    private const string SceneId = "synthetic_e2e";
    private const string ModulesRoot = "Assets/MBModules";

    private static string FixturesRoot =>
        Path.GetFullPath(Path.Combine(Application.dataPath, "..", "tests", "linux", "fixtures"));

    private static void CopyDirectory(string source, string destination)
    {
        Directory.CreateDirectory(destination);
        foreach (string file in Directory.GetFiles(source))
            File.Copy(file, Path.Combine(destination, Path.GetFileName(file)), true);
        foreach (string directory in Directory.GetDirectories(source))
            CopyDirectory(directory, Path.Combine(destination, Path.GetFileName(directory)));
    }

    private static void AssertAssetLoads<T>(string assetPath) where T : UnityEngine.Object
    {
        Assert.IsTrue(File.Exists(Path.Combine(MBPathHelpers.UnityProjectFolderPath(), assetPath)),
            $"Asset file missing on disk: {assetPath}");
        T asset = AssetDatabase.LoadAssetAtPath<T>(assetPath);
        Assert.IsNotNull(asset, $"Asset failed to load after import/refresh: {assetPath}");
    }

    [Test]
    public void SyntheticModule_EndToEndImport_WizardToSceneTerrainAndExport()
    {
        // Verify native Linux tool resolution (no .exe fallback).
        foreach (MBTool tool in MBToolResolver.RuntimeToolGroups)
        {
            MBToolResolution resolution = MBToolResolver.Resolve(tool);
            Assert.AreEqual(MBToolStatus.Available, resolution.Status,
                $"{tool} resolution failed: {resolution.ErrorMessage}");
            Assert.IsFalse(resolution.Path.EndsWith(".exe", StringComparison.OrdinalIgnoreCase),
                $"{tool} resolved to a Windows executable on Linux: {resolution.Path}");
        }

        using var temp = new MBTestTempDir("umb-e2e-");
        // Spaces + non-ASCII characters in the module root exercise UMB-L24 path robustness.
        string warbandRoot = Path.Combine(temp.Root, "Warband 测试 路径");
        string moduleId = "LinuxE2E_" + Guid.NewGuid().ToString("N").Substring(0, 8);
        string moduleSourceDir = Path.Combine(warbandRoot, "Modules", moduleId);
        string moduleSystemDir = Path.Combine(moduleSourceDir, "Module_system");
        string moduleTexturesDir = Path.Combine(moduleSourceDir, "Textures");
        string moduleResourceDir = Path.Combine(moduleSourceDir, "Resource");
        string engineSceneDir = Path.Combine(moduleSourceDir, "SceneObj");
        string moduleAssetRoot = Path.Combine(ModulesRoot, moduleId);
        string sceneDir = Path.Combine(moduleAssetRoot, "MBScenes", SceneId);
        string scoDataDir = Path.Combine(sceneDir, "ScoData");
        string generatorDataDir = Path.Combine(sceneDir, "GeneratorData");
        string sceneObjCopyDir = Path.Combine(moduleAssetRoot, "SceneObj");

        bool modulesRootExistedBefore = Directory.Exists(ModulesRoot) || File.Exists(ModulesRoot + ".meta");
        MBEditorSettings settings = MBEditorManager.MbEditorSettings;
        Assert.IsNotNull(settings, "MBEditorSettings asset is missing");
        string originalMbPath = settings.MbPath;

        GameObject managerGo = null;
        GameObject entryGo = null;
        GameObject itemGo = null;
        MBItemData itemData = null;

        var importErrors = new List<string>();
        Application.LogCallback logHandler = (condition, stackTrace, type) =>
        {
            if (type == LogType.Error || type == LogType.Exception || type == LogType.Assert)
                importErrors.Add(condition);
        };

        try
        {
            // -----------------------------------------------------------------
            // 1) Build synthetic minimal module layout
            // -----------------------------------------------------------------
            Directory.CreateDirectory(warbandRoot);
            File.WriteAllText(Path.Combine(warbandRoot, "mb_warband_linux"), "");
            Directory.CreateDirectory(Path.Combine(warbandRoot, "Modules"));
            Directory.CreateDirectory(ContentTexturesRoot(warbandRoot));
            CopyDirectory(Path.Combine(FixturesRoot, "Module_system"), moduleSystemDir);
            Directory.CreateDirectory(moduleTexturesDir);
            Directory.CreateDirectory(moduleResourceDir);
            Directory.CreateDirectory(engineSceneDir);
            File.Copy(Path.Combine(FixturesRoot, "module_e2e", "module.ini"),
                Path.Combine(moduleSourceDir, "module.ini"));
            File.Copy(Path.Combine(FixturesRoot, "brf", "baseline", "imported", "synthetic.brf"),
                Path.Combine(moduleResourceDir, "synthetic.brf"));
            File.Copy(Path.Combine(FixturesRoot, "dds", "inputs", "convert_bc1.dds"),
                Path.Combine(moduleTexturesDir, "tex_diffuse.dds"));
            File.Copy(Path.Combine(FixturesRoot, "dds", "inputs", "normal_bc3.dds"),
                Path.Combine(moduleTexturesDir, "tex_normal.dds"));

            settings.SetMbPath(warbandRoot);

            // -----------------------------------------------------------------
            // 2) Wizard headless import (same steps as GUI wizard)
            // -----------------------------------------------------------------
            if (Directory.Exists(moduleAssetRoot))
                MBEditorUtility.RemoveModuleData(moduleId);
            if (File.Exists(MBPathHelpers.ModAssetPath(moduleId)))
                AssetDatabase.DeleteAsset(MBPathHelpers.ModAssetPath(moduleId));

            MBEditorUtility.CreateEditorModuleData(moduleId);
            MBModule module = AssetDatabase.LoadAssetAtPath<MBModule>(MBPathHelpers.ModAssetPath(moduleId));
            Assert.IsNotNull(module, "CreateEditorModuleData did not create the MBModule asset");
            module.ModuleSystemPath = moduleSystemDir;
            EditorUtility.SetDirty(module);
            AssetDatabase.SaveAssets();

            Application.logMessageReceived += logHandler;

            var wizard = new MBModuleImportWizard();
            MBImportAutomationResult importResult = wizard.RunAutomatedImport(
                module, includeModelPipeline: true, includePrefabs: true);

            string stepSummary = string.Join(" | ",
                importResult.Steps.Select(s => $"{s.Name}={(s.Success ? "OK" : "FAIL")}"));
            Assert.IsTrue(importResult.Success,
                $"Automated wizard import failed: {importResult.Error}\nSteps: {stepSummary}\nErrors: {string.Join(" || ", importErrors)}");

            // No .exe / tool-not-found failures during Linux import.
            string[] toolErrors = importErrors
                .Where(e => e.IndexOf(".exe not found", StringComparison.OrdinalIgnoreCase) >= 0 ||
                            e.IndexOf("not found at", StringComparison.OrdinalIgnoreCase) >= 0 ||
                            e.IndexOf("tool not found", StringComparison.OrdinalIgnoreCase) >= 0 ||
                            e.IndexOf("tool is not executable", StringComparison.OrdinalIgnoreCase) >= 0)
                .ToArray();
            Assert.IsEmpty(toolErrors, "Import log contains tool resolution errors: " + string.Join(" || ", toolErrors));

            // -----------------------------------------------------------------
            // 3) Verify imported/exported assets & data
            // -----------------------------------------------------------------
            string jsonDir = MBPathHelpers.ModDataBaseJsonDirectoryPath(moduleId);
            Assert.IsTrue(Directory.Exists(jsonDir), "JSON output directory was not created");
            Assert.AreEqual(20, Directory.GetFiles(jsonDir, "*_full.json").Length,
                "Expected all 20 converter JSON files");
            JArray itemsJson = JArray.Parse(File.ReadAllText(Path.Combine(jsonDir, "items_full.json")));
            Assert.AreEqual("itm_dummy", (string)itemsJson[0]["id"]);

            string resourceFolder = Path.Combine(MBPathHelpers.ModResourcePath(moduleId), "synthetic");
            AssertAssetLoads<MBBrfData>(resourceFolder + "/synthetic.asset");
            Assert.AreEqual(2, Directory.GetFiles(Path.Combine(resourceFolder, "Textures"), "*.dds").Length,
                "Expected both referenced DDS textures copied into the BRF Textures folder");

            string diffusePath = Path.Combine(MBPathHelpers.UnityProjectFolderPath(),
                resourceFolder, "Textures", "tex_diffuse.dds");
            Assert.IsTrue(File.Exists(diffusePath), "tex_diffuse.dds was not copied");
            byte[] ddsBytes = File.ReadAllBytes(diffusePath);
            Assert.GreaterOrEqual(ddsBytes.Length, 128);
            Assert.AreEqual(4, BitConverter.ToInt32(ddsBytes, 28),
                "DDSPostprocessor should have fixed mipmap count to 4 for 8x8 DDS");

            string materialPath = resourceFolder + "/Materials/mat_synthetic.mat";
            AssertAssetLoads<Material>(materialPath);
            Material material = AssetDatabase.LoadAssetAtPath<Material>(materialPath);
            Assert.IsNotNull(material.shader, "Imported material has no shader");
            Assert.IsNotNull(material.GetTexture("_MainTex"), "Imported material did not resolve diffuse texture");

            string brfDbPath = MBPathHelpers.ModBRFDataBasePath(moduleId);
            AssertAssetLoads<ModBrfDataBase>(brfDbPath);
            ModBrfDataBase brfDb = AssetDatabase.LoadAssetAtPath<ModBrfDataBase>(brfDbPath);
            Assert.AreEqual(1, brfDb.BrfCount, "BRF DataBase should contain the synthetic BRF");
            brfDb.BuildLookups();
            Assert.IsTrue(brfDb.BrfAssets[0].Meshes.Count > 0, "Populated BRF data has no meshes");
            Assert.IsTrue(brfDb.BrfAssets[0].Materials.Any(m => m.UnityMaterial != null),
                "AssignMaterials did not link the synthetic material");

            AssertAssetLoads<MBItemData>(Path.Combine(MBPathHelpers.ModDataBaseDirectoryPath(moduleId), "Items", "itm_dummy.asset"));
            AssertAssetLoads<MBFactionData>(Path.Combine(MBPathHelpers.ModDataBaseDirectoryPath(moduleId), "Factions", "kingdom_1.asset"));
            Assert.IsTrue(MBEditorUtility.ResourcesHasModels(moduleId), "Model prefabs were not created");
            Assert.IsTrue(MBEditorUtility.DirectoryExistsWithFiles(MBPathHelpers.ModPrefabsPath(moduleId), "*.prefab*"),
                "Entity prefabs were not created");

            // Persist, then reload from disk to simulate reopening the project (editor restart is desktop-verified).
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            MBModule reloaded = AssetDatabase.LoadAssetAtPath<MBModule>(MBPathHelpers.ModAssetPath(moduleId));
            Assert.IsNotNull(reloaded, "MBModule asset failed to reload");
            Assert.Greater(reloaded.items.Count, 0, "Reloaded module lost item ScriptableObject references");
            Assert.Greater(reloaded.factions.Count, 0, "Reloaded module lost faction references");
            Assert.IsTrue(File.Exists(Path.Combine(Path.Combine(MBPathHelpers.UnityProjectFolderPath(), moduleAssetRoot),
                "Configs", "BRFDataBase.asset")), "Persisted BRFDataBase asset missing");

            // -----------------------------------------------------------------
            // 4) Scene / terrain pipeline using the imported module
            // -----------------------------------------------------------------
            Directory.CreateDirectory(scoDataDir);
            Directory.CreateDirectory(generatorDataDir);
            Directory.CreateDirectory(sceneObjCopyDir);
            string scoFixture = Path.Combine(FixturesRoot, "scn_synthetic.sco");
            string baselineRepacked = Path.Combine(FixturesRoot, "sco_baseline", "scn_synthetic_repacked.sco");

            ScoHelpers.ExtractSco(scoFixture, scoDataDir);
            Assert.IsTrue(File.Exists(Path.Combine(scoDataDir, "mission_objects.json")),
                "SCO unpack did not produce mission_objects.json");

            Assert.IsTrue(MBTerrainGeneratorHelpers.ExtractHashData(
                    FixtureHash, generatorDataDir, Path.Combine(FixturesRoot, "terraingen", "flora_db.json")),
                "TerrainGenerator ExtractHashData failed");
            float[,] heightmap = MBTerrainGeneratorHelpers.ReadHeightmap(generatorDataDir);
            Assert.IsNotNull(heightmap, "Generated heightmap could not be read");
            Assert.AreEqual(41, heightmap.GetLength(0));
            Assert.IsTrue(File.Exists(Path.Combine(generatorDataDir, "flora.json")), "flora.json missing");

            managerGo = new GameObject("SceneDataManager_E2E");
            var manager = managerGo.AddComponent<MBSceneDataManager>();
            manager.Module = module;
            manager.SceneName = SceneId;

            var repack = manager.RepackSCO();
            Assert.IsTrue(repack.success, $"RepackSCO failed: {repack.message}\n{repack.standardError}");
            string expectedSco = Path.Combine(sceneDir, "scn_" + SceneId + ".sco");
            Assert.IsTrue(File.Exists(expectedSco), "RepackSCO did not write the scene SCO");
            CollectionAssert.AreEqual(
                File.ReadAllBytes(baselineRepacked),
                File.ReadAllBytes(expectedSco),
                "Repacked SCO differs from the Windows mab_sco_repack baseline");
            string copiedSco = Path.Combine(engineSceneDir, "scn_" + SceneId + ".sco");
            Assert.IsTrue(File.Exists(copiedSco), "RepackSCO did not copy SCO to Engine SceneObj folder");

            entryGo = new GameObject("entry");
            entryGo.transform.position = new Vector3(1f, 2f, 3f);
            var entry = entryGo.AddComponent<MBEntryPoint>();
            entry.EntryNumber = 7;

            itemData = ScriptableObject.CreateInstance<MBItemData>();
            itemData.ItemID = "linux_e2e_item";
            itemData.ItemName = "Linux E2E Item";
            itemGo = new GameObject("item");
            itemGo.transform.position = new Vector3(-2f, 0.5f, 4f);
            var item = itemGo.AddComponent<MBItem>();
            item.ItemData = itemData;

            string exportPath = Path.Combine(sceneDir, "mission_objects_export.json");
            var exportResult = manager.ExportProps(exportPath);
            Assert.IsTrue(exportResult.success, $"ExportProps failed: {exportResult.message}");
            Assert.IsTrue(File.Exists(exportPath), "ExportProps did not write JSON");
            JArray exported = JArray.Parse(File.ReadAllText(exportPath));
            Assert.AreEqual(2, exported.Count, "Unexpected exported prop count");
            Assert.IsTrue(exported.Children<JObject>().Any(o => (string)o["type"] == "entry"));
            Assert.IsTrue(exported.Children<JObject>().Any(o => (string)o["type"] == "item"));
        }
        finally
        {
            Application.logMessageReceived -= logHandler;

            if (managerGo != null) UnityEngine.Object.DestroyImmediate(managerGo);
            if (entryGo != null) UnityEngine.Object.DestroyImmediate(entryGo);
            if (itemGo != null) UnityEngine.Object.DestroyImmediate(itemGo);
            if (itemData != null) UnityEngine.Object.DestroyImmediate(itemData);

            settings.SetMbPath(originalMbPath);
            try
            {
                if (Directory.Exists(moduleAssetRoot))
                    Directory.Delete(moduleAssetRoot, true);
                if (File.Exists(moduleAssetRoot + ".meta"))
                    File.Delete(moduleAssetRoot + ".meta");
                if (File.Exists(MBPathHelpers.ModAssetPath(moduleId)))
                    File.Delete(MBPathHelpers.ModAssetPath(moduleId));
                AssetDatabase.Refresh();
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"E2E cleanup warning: {ex.Message}");
            }

            if (!modulesRootExistedBefore)
            {
                try
                {
                    if (Directory.Exists(ModulesRoot) && Directory.GetFileSystemEntries(ModulesRoot).Length == 0)
                        Directory.Delete(ModulesRoot);
                    if (File.Exists(ModulesRoot + ".meta"))
                        File.Delete(ModulesRoot + ".meta");
                }
                catch (Exception)
                {
                }
            }
        }
    }

    private static string ContentTexturesRoot(string warbandRoot)
    {
        return Path.Combine(warbandRoot, "Textures");
    }
}
#endif
