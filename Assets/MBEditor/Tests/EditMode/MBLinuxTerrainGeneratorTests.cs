using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using MountAndBlade.Data;
using MountAndBlade.ModdingToolkit;
using Newtonsoft.Json.Linq;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;

#if UNITY_EDITOR_LINUX
/// <summary>
/// Iteration 4 native Linux terrain/scene pipeline tests (UMB-L14 TerrainGenerator,
/// UMB-L16 synthetic scene import/modify/repack/export).
/// Uses only synthetic fixtures under tests/linux/fixtures and the native tools under
/// Assets/MBEditor/ExternalTools/linux through MBToolResolver / MBProcessRunner.
/// </summary>
public class MBLinuxTerrainGeneratorTests
{
    private const string FixtureHash = "0x00000000364c8a1e80014050000060680001093200003039";
    private const string SceneId = "synthetic";

    private static string FixturesRoot =>
        Path.GetFullPath(Path.Combine(Application.dataPath, "..", "tests", "linux", "fixtures"));

    private static string TerrainFixture(params string[] parts)
    {
        string path = Path.Combine(FixturesRoot, "terraingen");
        foreach (string part in parts)
            path = Path.Combine(path, part);
        return path;
    }

    private static string ToolPath()
    {
        MBToolResolution resolution = MBToolResolver.Resolve(MBTool.TerrainGenerator);
        Assert.AreEqual(MBPlatform.Linux, resolution.Platform);
        Assert.AreEqual(MBToolStatus.Available, resolution.Status,
            $"TerrainGenerator resolution failed: {resolution.ErrorMessage}");
        StringAssert.Contains("/MBEditor/ExternalTools/linux/", resolution.Path.Replace('\\', '/'));
        Assert.IsFalse(resolution.Path.EndsWith(".exe", StringComparison.OrdinalIgnoreCase),
            $"TerrainGenerator must resolve to native Linux binary: {resolution.Path}");
        Assert.AreEqual(resolution.Path, MBPathHelpers.MBTerrainGeneratorToolPath());
        Assert.IsTrue(File.Exists(resolution.Path), $"Missing file: {resolution.Path}");
        Assert.IsTrue(MBFileSystemUtil.IsExecutable(resolution.Path),
            $"Missing executable bit: {resolution.Path}");
        return resolution.Path;
    }

    private static string NormalizeText(string path)
    {
        return File.ReadAllText(path).Replace("\r\n", "\n");
    }

    private static void AssertExactText(string expectedPath, string actualPath)
    {
        string expected = NormalizeText(expectedPath);
        string actual = NormalizeText(actualPath);
        Assert.AreEqual(expected, actual, $"Text differs: {Path.GetFileName(actualPath)}");
    }

    private static readonly Regex NumberRegex = new Regex(
        @"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", RegexOptions.CultureInvariant);

    private static void AssertNumericTextNear(string expectedPath, string actualPath, double tolerance = 2e-5)
    {
        string expected = NormalizeText(expectedPath);
        string actual = NormalizeText(actualPath);
        if (expected == actual)
            return;

        string structureExpected = NumberRegex.Replace(expected, "#");
        string structureActual = NumberRegex.Replace(actual, "#");
        Assert.AreEqual(structureExpected, structureActual,
            $"Non-numeric structure differs: {Path.GetFileName(actualPath)}");

        MatchCollection expectedNumbers = NumberRegex.Matches(expected);
        MatchCollection actualNumbers = NumberRegex.Matches(actual);
        Assert.AreEqual(expectedNumbers.Count, actualNumbers.Count,
            $"Numeric count differs: {Path.GetFileName(actualPath)}");

        double worst = 0;
        for (int i = 0; i < expectedNumbers.Count; i++)
        {
            double a = double.Parse(expectedNumbers[i].Value, CultureInfo.InvariantCulture);
            double b = double.Parse(actualNumbers[i].Value, CultureInfo.InvariantCulture);
            double diff = Math.Abs(a - b);
            worst = Math.Max(worst, diff);
            Assert.LessOrEqual(diff, tolerance * Math.Max(1.0, Math.Max(Math.Abs(a), Math.Abs(b))),
                $"Numeric value {i} differs in {Path.GetFileName(actualPath)}: {a} vs {b} (diff {diff})");
        }
        Assert.LessOrEqual(worst, tolerance * 10,
            $"Unexpectedly large numeric drift in {Path.GetFileName(actualPath)}: {worst}");
    }

    private static void AssertJsonNear(JToken expected, JToken actual, string path = "$", double tolerance = 1e-5)
    {
        if (expected == null || actual == null)
        {
            Assert.AreEqual(expected, actual, $"JSON null mismatch at {path}");
            return;
        }

        if (expected is JObject expectedObject)
        {
            Assert.IsInstanceOf<JObject>(actual, $"JSON object expected at {path}");
            var actualObject = (JObject)actual;
            var expectedKeys = expectedObject.Properties().Select(p => p.Name).OrderBy(k => k).ToList();
            var actualKeys = actualObject.Properties().Select(p => p.Name).OrderBy(k => k).ToList();
            CollectionAssert.AreEqual(expectedKeys, actualKeys, $"JSON keys differ at {path}");
            foreach (string key in expectedKeys)
                AssertJsonNear(expectedObject[key], actualObject[key], $"{path}.{key}", tolerance);
            return;
        }

        if (expected is JArray expectedArray)
        {
            Assert.IsInstanceOf<JArray>(actual, $"JSON array expected at {path}");
            var actualArray = (JArray)actual;
            Assert.AreEqual(expectedArray.Count, actualArray.Count, $"JSON array length differs at {path}");
            for (int i = 0; i < expectedArray.Count; i++)
                AssertJsonNear(expectedArray[i], actualArray[i], $"{path}[{i}]", tolerance);
            return;
        }

        var expectedValue = (JValue)expected;
        var actualValue = (JValue)actual;
        if (expectedValue.Type == JTokenType.Integer || expectedValue.Type == JTokenType.Float)
        {
            double a = Convert.ToDouble(expectedValue.Value, CultureInfo.InvariantCulture);
            double b = Convert.ToDouble(actualValue.Value, CultureInfo.InvariantCulture);
            double diff = Math.Abs(a - b);
            Assert.LessOrEqual(diff, tolerance * Math.Max(1.0, Math.Max(Math.Abs(a), Math.Abs(b))),
                $"JSON number differs at {path}: {a} vs {b} (diff {diff})");
            return;
        }

        Assert.AreEqual(expectedValue.Value, actualValue.Value, $"JSON value differs at {path}");
    }

    [Test]
    public void TerrainGenerator_IsResolvedAndExecutable()
    {
        string path = ToolPath();
        Assert.IsTrue(File.Exists(path));

        MBProcessResult usage = MBProcessRunner.Run(
            MBTool.TerrainGenerator, Array.Empty<string>(), null, 30000);
        Assert.IsTrue(usage.Success, usage.ErrorMessage);
        StringAssert.Contains("Usage:", usage.StandardOutput);
    }

    [Test]
    public void ExtractHashData_UsesNativeToolAndMatchesWindowsBaseline()
    {
        ToolPath();
        string baselineDir = TerrainFixture("baseline_r3");
        Assert.IsTrue(Directory.Exists(baselineDir), $"Missing baseline fixture: {baselineDir}");

        using var temp = new MBTestTempDir();
        string outputDir = temp.Combine("GeneratorData");
        Directory.CreateDirectory(outputDir);

        bool ok = MBTerrainGeneratorHelpers.ExtractHashData(
            FixtureHash, outputDir, TerrainFixture("flora_db.json"));
        Assert.IsTrue(ok, "ExtractHashData failed; see Unity log for TerrainGenerator output.");

        string[] baselineFiles = Directory.GetFiles(baselineDir).Select(Path.GetFileName).OrderBy(n => n).ToArray();
        string[] actualFiles = Directory.GetFiles(outputDir).Select(Path.GetFileName).OrderBy(n => n).ToArray();
        CollectionAssert.AreEqual(baselineFiles, actualFiles,
            "ExtractHashData output file set differs from Windows baseline");

        foreach (string fileName in baselineFiles)
        {
            string expectedPath = Path.Combine(baselineDir, fileName);
            string actualPath = Path.Combine(outputDir, fileName);
            if (fileName == "flora.json")
            {
                JToken expectedJson = JToken.Parse(File.ReadAllText(expectedPath));
                JToken actualJson = JToken.Parse(File.ReadAllText(actualPath));
                AssertJsonNear(expectedJson, actualJson, "flora.json");
            }
            else if (fileName == "layers_info.txt" || fileName == "region_config.txt")
            {
                AssertExactText(expectedPath, actualPath);
            }
            else
            {
                // heightmap.txt is compared numerically: real Native terrain hashes show
                // up to ~1e-5 relative drift from MSVC vs libstdc++/libm math/formatting.
                AssertNumericTextNear(expectedPath, actualPath);
            }
        }

        float[,] heightmap = MBTerrainGeneratorHelpers.ReadHeightmap(outputDir);
        Assert.IsNotNull(heightmap, "ReadHeightmap returned null");
        Assert.AreEqual(41, heightmap.GetLength(0));
        Assert.AreEqual(41, heightmap.GetLength(1));
        Assert.AreEqual(0.954625f, heightmap[0, 0], 1e-4f);

        float[,] green = MBTerrainGeneratorHelpers.ReadLayerFile(Path.Combine(outputDir, "tlt_green.txt"));
        Assert.IsNotNull(green, "ReadLayerFile returned null for tlt_green.txt");
        Assert.AreEqual(41, green.GetLength(0));
        Assert.AreEqual(41, green.GetLength(1));
    }

    [Test]
    public void CompareTerrainScript_UsesNumericToleranceForHeightmap()
    {
        string baselineDir = TerrainFixture("baseline_r3");
        string script = Path.GetFullPath(Path.Combine(
            Application.dataPath, "..", "scripts", "linux", "compare_terraingen.py"));
        Assert.IsTrue(File.Exists(script), "Missing compare_terraingen.py: " + script);

        using var temp = new MBTestTempDir();
        string copyDir = temp.Combine("actual");
        Directory.CreateDirectory(copyDir);
        foreach (string file in Directory.GetFiles(baselineDir))
            File.Copy(file, Path.Combine(copyDir, Path.GetFileName(file)));

        string heightmapPath = Path.Combine(copyDir, "heightmap.txt");
        string original = File.ReadAllText(heightmapPath);
        Match number = NumberRegex.Match(original);
        Assert.IsTrue(number.Success, "heightmap.txt has no numeric values");
        double value = double.Parse(number.Value, CultureInfo.InvariantCulture);

        string Perturb(double delta)
        {
            return original.Substring(0, number.Index) +
                   (value + delta).ToString("R", CultureInfo.InvariantCulture) +
                   original.Substring(number.Index + number.Length);
        }

        File.WriteAllText(heightmapPath, Perturb(5e-6));
        MBProcessResult within = MBProcessRunner.RunPath(
            "/usr/bin/env", new[] { "python3", script, baselineDir, copyDir }, null, 60000);
        Assert.IsTrue(within.Success,
            "compare_terraingen.py rejected drift within tolerance: " + within.ErrorMessage +
            "\n" + within.StandardError);

        File.WriteAllText(heightmapPath, Perturb(0.5));
        MBProcessResult beyond = MBProcessRunner.RunPath(
            "/usr/bin/env", new[] { "python3", script, baselineDir, copyDir }, null, 60000);
        Assert.IsFalse(beyond.Success, "compare_terraingen.py accepted drift outside tolerance");
    }

    [Test]
    public void ScenePipeline_UnpackModifyRepackSCO_AndExportPropsJson()
    {
        ToolPath();
        string scoFixture = Path.Combine(FixturesRoot, "scn_synthetic.sco");
        string baselineRepacked = Path.Combine(FixturesRoot, "sco_baseline", "scn_synthetic_repacked.sco");
        Assert.IsTrue(File.Exists(scoFixture), $"Missing fixture: {scoFixture}");
        Assert.IsTrue(File.Exists(baselineRepacked), $"Missing baseline: {baselineRepacked}");

        const string modulesRoot = "Assets/MBModules";
        bool modulesRootExistedBefore = Directory.Exists(modulesRoot) || File.Exists(modulesRoot + ".meta");
        string moduleId = "LinuxScene_" + Guid.NewGuid().ToString("N").Substring(0, 8);
        string moduleRoot = Path.Combine(modulesRoot, moduleId);
        string sceneDir = Path.Combine(moduleRoot, "MBScenes", SceneId);
        string scoDataDir = Path.Combine(sceneDir, "ScoData");
        string generatorDataDir = Path.Combine(sceneDir, "GeneratorData");

        MBEditorSettings settings = MBEditorManager.MbEditorSettings;
        Assert.IsNotNull(settings, "MBEditorSettings asset is missing");
        string originalMbPath = settings.MbPath;
        MBModule module = ScriptableObject.CreateInstance<MBModule>();
        module.ID = moduleId;
        module.name = moduleId;
        MBItemData itemData = null;
        GameObject managerGo = null;
        GameObject entryGo = null;
        GameObject itemGo = null;

        try
        {
            Directory.CreateDirectory(scoDataDir);
            Directory.CreateDirectory(generatorDataDir);

            // 1) Import: SCO unpack (ScoHelpers) + terrain data extraction (native TerrainGenerator).
            ScoHelpers.ExtractSco(scoFixture, scoDataDir);
            Assert.IsTrue(File.Exists(Path.Combine(scoDataDir, "mission_objects.json")),
                "ScoHelpers.ExtractSco did not produce mission_objects.json");
            Assert.IsTrue(MBTerrainGeneratorHelpers.ExtractHashData(
                    FixtureHash, generatorDataDir, TerrainFixture("flora_db.json")),
                "ExtractHashData failed during scene pipeline setup");
            float[,] heightmap = MBTerrainGeneratorHelpers.ReadHeightmap(generatorDataDir);
            Assert.IsNotNull(heightmap, "Generated heightmap could not be read");
            Assert.AreEqual(41, heightmap.GetLength(0));

            // Point MB paths at a temp warband layout so RepackSCO's copy step stays isolated.
            using var temp = new MBTestTempDir("umb-scene-");
            string tempWarband = temp.Combine("warband");
            string engineSceneDir = Path.Combine(tempWarband, "Modules", moduleId, "SceneObj");
            Directory.CreateDirectory(engineSceneDir);
            settings.SetMbPath(tempWarband);

            managerGo = new GameObject("SceneDataManager_Test");
            var manager = managerGo.AddComponent<MBSceneDataManager>();
            manager.Module = module;
            manager.SceneName = SceneId;

            // 2) Keep data -> RepackSCO through resolver/runner must match Windows baseline.
            var repack = manager.RepackSCO();
            Assert.IsTrue(repack.success, $"RepackSCO failed: {repack.message}\n{repack.standardError}");
            string expectedSco = Path.Combine(sceneDir, "scn_" + SceneId + ".sco");
            Assert.IsTrue(File.Exists(expectedSco), $"RepackSCO did not produce {expectedSco}");
            CollectionAssert.AreEqual(
                File.ReadAllBytes(baselineRepacked),
                File.ReadAllBytes(expectedSco),
                "RepackSCO output differs from the Windows mab_sco_repack baseline");
            string copiedSco = Path.Combine(engineSceneDir, "scn_" + SceneId + ".sco");
            Assert.IsTrue(File.Exists(copiedSco), "RepackSCO did not copy output to Engine SceneObj folder");
            CollectionAssert.AreEqual(
                File.ReadAllBytes(baselineRepacked),
                File.ReadAllBytes(copiedSco));

            // 3) Modify unpacked data -> RepackSCO -> unpack roundtrip reflects the change.
            string missionObjectsPath = Path.Combine(scoDataDir, "mission_objects.json");
            string originalMissionObjects = File.ReadAllText(missionObjectsPath);
            StringAssert.Contains("prop_barrel", originalMissionObjects);
            string modifiedMissionObjects = originalMissionObjects.Replace("prop_barrel", "prop_modified");
            Assert.AreNotEqual(originalMissionObjects, modifiedMissionObjects);
            File.WriteAllText(missionObjectsPath, modifiedMissionObjects);

            var repackModified = manager.RepackSCO();
            Assert.IsTrue(repackModified.success,
                $"RepackSCO (modified) failed: {repackModified.message}\n{repackModified.standardError}");
            CollectionAssert.AreNotEqual(
                File.ReadAllBytes(baselineRepacked),
                File.ReadAllBytes(expectedSco),
                "Modified repack should differ from the unmodified baseline");

            string modifiedUnpackDir = temp.Combine("modified_unpack");
            var unpackResult = MBSCOHelpers.Unpack(
                MBPathHelpers.MBScoUnpackToolPath(), Path.GetFullPath(expectedSco), modifiedUnpackDir);
            Assert.IsTrue(unpackResult.success, $"Unpack of modified SCO failed: {unpackResult.message}");
            StringAssert.Contains("prop_modified",
                File.ReadAllText(Path.Combine(modifiedUnpackDir, "mission_objects.json")));

            // 4) Export props/json from a minimal synthetic scene entity set.
            entryGo = new GameObject("entry");
            entryGo.transform.position = new Vector3(1f, 2f, 3f);
            var entry = entryGo.AddComponent<MBEntryPoint>();
            entry.EntryNumber = 7;

            itemData = ScriptableObject.CreateInstance<MBItemData>();
            itemData.ItemID = "linux_test_item";
            itemData.ItemName = "Linux Test Item";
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
            JObject exportedEntry = exported.Children<JObject>()
                .FirstOrDefault(o => (string)o["type"] == "entry");
            Assert.IsNotNull(exportedEntry, "Entry point missing from exported props JSON");
            Assert.AreEqual(7, (int)exportedEntry["entry_no"]);
            Assert.AreEqual(3, ((JArray)exportedEntry["pos"]).Count);
            Assert.AreEqual(3, ((JArray)exportedEntry["rotation_matrix"]).Count);

            JObject exportedItem = exported.Children<JObject>()
                .FirstOrDefault(o => (string)o["type"] == "item");
            Assert.IsNotNull(exportedItem, "Item missing from exported props JSON");
            Assert.AreEqual("itm_linux_test_item", (string)exportedItem["str"]);
        }
        finally
        {
            if (managerGo != null) UnityEngine.Object.DestroyImmediate(managerGo);
            if (entryGo != null) UnityEngine.Object.DestroyImmediate(entryGo);
            if (itemGo != null) UnityEngine.Object.DestroyImmediate(itemGo);
            if (itemData != null) UnityEngine.Object.DestroyImmediate(itemData);
            settings.SetMbPath(originalMbPath);
            UnityEngine.Object.DestroyImmediate(module);

            if (Directory.Exists(moduleRoot))
                Directory.Delete(moduleRoot, true);
            if (File.Exists(moduleRoot + ".meta"))
                File.Delete(moduleRoot + ".meta");

            if (!modulesRootExistedBefore)
            {
                if (Directory.Exists(modulesRoot) && Directory.GetFileSystemEntries(modulesRoot).Length == 0)
                    Directory.Delete(modulesRoot);
                if (File.Exists(modulesRoot + ".meta"))
                    File.Delete(modulesRoot + ".meta");
            }
        }
    }

    [Test]
    public void SceneDataManagerTabs_RegistryInitializesWithoutPlatformErrors()
    {
        Type registry = typeof(MBSceneDataManagerEditor).Assembly.GetType("SceneDataManagerTabRegistry");
        Assert.IsNotNull(registry, "SceneDataManagerTabRegistry type not found");

        MethodInfo reset = registry.GetMethod("Reset", BindingFlags.Public | BindingFlags.Static);
        MethodInfo initialize = registry.GetMethod("Initialize", BindingFlags.Public | BindingFlags.Static);
        PropertyInfo tabsProperty = registry.GetProperty("Tabs", BindingFlags.Public | BindingFlags.Static);
        Assert.IsNotNull(reset);
        Assert.IsNotNull(initialize);
        Assert.IsNotNull(tabsProperty);

        try
        {
            reset.Invoke(null, null);
            initialize.Invoke(null, null);

            var tabs = ((IEnumerable)tabsProperty.GetValue(null)).Cast<object>().ToList();
            var names = tabs.Select(t => (string)t.GetType().GetProperty("TabName")?.GetValue(t)).ToList();
            CollectionAssert.Contains(names, "General");
            CollectionAssert.Contains(names, "Heightmap");
            CollectionAssert.Contains(names, "Decorator");
            CollectionAssert.Contains(names, "Export");
            Assert.GreaterOrEqual(tabs.Count, 9, "Expected all default scene data manager tabs");
            foreach (object tab in tabs)
            {
                var isEnabled = tab.GetType().GetProperty("IsEnabled")?.GetValue(tab);
                Assert.IsNotNull(isEnabled, $"Tab {tab.GetType().Name} has no IsEnabled");
            }
        }
        finally
        {
            reset.Invoke(null, null);
        }
    }
}
#endif
