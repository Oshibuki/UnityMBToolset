using System;
using System.IO;
using MountAndBlade.Data;
using MountAndBlade.Data.Editor;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;

public class MBClosedLoopTests
{
    private const string ItemsFixture = "Assets/MBEditor/Tests/EditMode/Fixtures/items_full.json";
    private const string FactionsFixture = "Assets/MBEditor/Tests/EditMode/Fixtures/factions_full.json";

    private static string ProjectPath(string relativePath)
    {
        return Path.Combine(MBPathHelpers.UnityProjectFolderPath(), relativePath);
    }

    [Test]
    public void ItemFixture_DecodesUsingExistingDecoder()
    {
        string json = File.ReadAllText(ProjectPath(ItemsFixture));
        var raw = JsonHelper.FromJson<MBItemJsonDecoder.ItemJsonData>(json);
        Assert.AreEqual(2, raw.Length);

        var decoded = MBItemJsonDecoder.DecodeItems(raw);
        Assert.AreEqual(2, decoded.Length);

        var sword = decoded[0];
        Assert.AreEqual("itm_linux_test_sword", sword.itemId);
        Assert.AreEqual("Linux Test Sword", sword.itemName);
        Assert.AreEqual(250, sword.price);
        Assert.AreEqual("131074", sword.flags);
        Assert.AreEqual("itp_type_one_handed_wpn", sword.itemType);
        Assert.AreEqual(2, sword.meshes.Count);
        Assert.AreEqual("linux_test_sword", sword.meshes[0].meshName);
        Assert.AreEqual("imodbit_balanced", sword.meshes[0].itemModifier);
        Assert.AreEqual(MBItemData.ItemMesh.MeshUsageType.Default, sword.meshes[0].usageType);
        Assert.AreEqual("linux_test_sword_scabbard", sword.meshes[1].meshName);
        Assert.AreEqual(MBItemData.ItemMesh.MeshUsageType.Inventory, sword.meshes[1].usageType);
        Assert.AreEqual(1, sword.factionIds.Count);
        Assert.AreEqual("player_faction", sword.factionIds[0]);
    }

    [Test]
    public void FactionFixture_DecodesUsingExistingDecoder()
    {
        string json = File.ReadAllText(ProjectPath(FactionsFixture));
        var raw = JsonFactionDeserializeHelper.FromJson<MBFactionJsonDecoder.FactionJsonData>(json);
        Assert.AreEqual(2, raw.Length);

        var decoded = MBFactionJsonDecoder.DecodeFactions(raw);
        Assert.AreEqual(2, decoded.Length);
        Assert.AreEqual("kingdom_linux_test", decoded[0].factionId);
        Assert.AreEqual("Linux Test Kingdom", decoded[0].factionName);
        Assert.AreEqual("fac_kingdom_1", decoded[0].flags);
        Assert.AreEqual(0.5f, decoded[0].coherence, 0.0001f);
        Assert.AreEqual("#102030", decoded[0].factionColor);
        Assert.AreEqual("Kingdoms", decoded[0].category);
        Assert.AreEqual(1, decoded[0].relations.Count);
        Assert.AreEqual("player_faction", decoded[0].relations[0].factionId);
        Assert.AreEqual("Cultures", decoded[1].category);
    }

    [Test]
    public void JsonFixtures_CreateScriptableObjectAssetsAndLoadBack()
    {
        string moduleId = "LinuxClosedLoop_" + Guid.NewGuid().ToString("N").Substring(0, 8);
        const string tempFolder = "Assets/MBEditor/Tests/EditMode/Temp";
        const string modulesRoot = "Assets/MBModules";
        bool modulesRootExistedBefore = Directory.Exists(modulesRoot) || File.Exists(modulesRoot + ".meta");
        string moduleAssetPath = tempFolder + "/" + moduleId + ".asset";
        string moduleDataRoot = modulesRoot + "/" + moduleId;
        string moduleDataFolder = moduleDataRoot + "/DataBase/Data";

        if (!Directory.Exists(tempFolder))
        {
            Directory.CreateDirectory(tempFolder);
            AssetDatabase.Refresh();
        }

        MBModule module = ScriptableObject.CreateInstance<MBModule>();
        module.ID = moduleId;
        module.name = moduleId;

        try
        {
            AssetDatabase.CreateAsset(module, moduleAssetPath);
            AssetDatabase.SaveAssets();

            int itemsImported = MBScritableObjectDataCreator.ImportJsonFileIntoModule(
                ProjectPath(ItemsFixture), module, clearExisting: true);
            Assert.AreEqual(2, itemsImported);

            int factionsImported = MBScritableObjectDataCreator.ImportJsonFileIntoModule(
                ProjectPath(FactionsFixture), module, clearExisting: false);
            Assert.AreEqual(2, factionsImported);

            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();

            MBItemData sword = AssetDatabase.LoadAssetAtPath<MBItemData>(
                moduleDataFolder + "/Items/itm_linux_test_sword.asset");
            Assert.IsNotNull(sword, "Expected item asset to be created and loadable.");
            Assert.AreEqual("itm_linux_test_sword", sword.ItemID);
            Assert.AreEqual("Linux Test Sword", sword.ItemName);
            Assert.AreEqual(250, sword.Price);
            Assert.AreEqual("131074", sword.Flags);
            Assert.AreEqual(2, sword.Meshes.Count);
            Assert.AreEqual("linux_test_sword_scabbard", sword.Meshes[1].MeshName);
            Assert.AreEqual(MBItemData.ItemMesh.MeshUsageType.Inventory, sword.Meshes[1].UsageType);
            Assert.AreEqual(1, sword.FactionIds.Count);
            Assert.AreEqual("player_faction", sword.FactionIds[0]);
            Assert.AreEqual("itp_type_one_handed_wpn", sword.ItemType);

            MBFactionData kingdom = AssetDatabase.LoadAssetAtPath<MBFactionData>(
                moduleDataFolder + "/Factions/kingdom_linux_test.asset");
            Assert.IsNotNull(kingdom, "Expected faction asset to be created and loadable.");
            Assert.AreEqual("kingdom_linux_test", kingdom.factionId);
            Assert.AreEqual("Linux Test Kingdom", kingdom.factionName);
            Assert.AreEqual("fac_kingdom_1", kingdom.flags);
            Assert.AreEqual("#102030", kingdom.factionColor);
            Assert.AreEqual(1, kingdom.relations.Count);

            Assert.AreEqual(2, module.items.Count);
            Assert.AreEqual(2, module.factions.Count);
        }
        finally
        {
            if (AssetDatabase.LoadAssetAtPath<UnityEngine.Object>(moduleAssetPath) != null)
                AssetDatabase.DeleteAsset(moduleAssetPath);

            if (AssetDatabase.IsValidFolder(moduleDataRoot))
                AssetDatabase.DeleteAsset(moduleDataRoot);
            else if (Directory.Exists(moduleDataRoot))
                Directory.Delete(moduleDataRoot, true);

            if (!modulesRootExistedBefore)
            {
                if (AssetDatabase.IsValidFolder(modulesRoot))
                    AssetDatabase.DeleteAsset(modulesRoot);
                else if (Directory.Exists(modulesRoot))
                    Directory.Delete(modulesRoot, true);

                if (File.Exists(modulesRoot + ".meta"))
                    File.Delete(modulesRoot + ".meta");
            }

            AssetDatabase.Refresh();
            UnityEngine.Object.DestroyImmediate(module);

            try
            {
                if (Directory.Exists(tempFolder) &&
                    Directory.GetFiles(tempFolder).Length == 0 &&
                    Directory.GetDirectories(tempFolder).Length == 0)
                {
                    AssetDatabase.DeleteAsset(tempFolder);
                    if (Directory.Exists(tempFolder))
                        Directory.Delete(tempFolder, true);
                }
            }
            catch (Exception)
            {
            }
        }
    }

    [Test]
    public void TerrainHash_GenerateParseRoundtrip_PreservesAllFields()
    {
        var original = new MBTerrainGeneratorData
        {
            TerrainSeed = 0x01234567u,
            RiverSeed = 0x07654321u,
            FloraSeed = 0x00112233u,
            DeepWater = true,
            ShadeOcclude = true,
            PlaceRiver = true,
            DisableGrass = true,
            SizeX = 1023,
            SizeY = 512,
            Valley = 100,
            HillHeight = 64,
            Ruggedness = 7,
            Vegetation = 120,
            TerrainType = 15,
            PolygonSize = 5
        };

        string hash = MBTerrainGeneratorHelpers.GenerateHash(original);
        Assert.IsNotNull(hash);
        Assert.AreEqual(50, hash.Length);
        StringAssert.StartsWith("0x", hash);
        Assert.IsTrue(MBTerrainGeneratorHelpers.ValidateHashCode(hash));

        MBTerrainGeneratorData parsed = MBTerrainGeneratorHelpers.ParseTerrainCode(hash);
        Assert.IsNotNull(parsed);
        Assert.AreEqual(original.TerrainSeed, parsed.TerrainSeed);
        Assert.AreEqual(original.RiverSeed, parsed.RiverSeed);
        Assert.AreEqual(original.FloraSeed, parsed.FloraSeed);
        Assert.AreEqual(original.DeepWater, parsed.DeepWater);
        Assert.AreEqual(original.ShadeOcclude, parsed.ShadeOcclude);
        Assert.AreEqual(original.PlaceRiver, parsed.PlaceRiver);
        Assert.AreEqual(original.DisableGrass, parsed.DisableGrass);
        Assert.AreEqual(original.SizeX, parsed.SizeX);
        Assert.AreEqual(original.SizeY, parsed.SizeY);
        Assert.AreEqual(original.Valley, parsed.Valley);
        Assert.AreEqual(original.HillHeight, parsed.HillHeight);
        Assert.AreEqual(original.Ruggedness, parsed.Ruggedness);
        Assert.AreEqual(original.Vegetation, parsed.Vegetation);
        Assert.AreEqual(original.TerrainType, parsed.TerrainType);
        Assert.AreEqual(original.PolygonSize, parsed.PolygonSize);

        Assert.AreEqual(hash, MBTerrainGeneratorHelpers.GenerateHash(parsed));
    }

    [Test]
    public void TerrainHash_DefaultSample_Roundtrips()
    {
        var original = new MBTerrainGeneratorData();
        string hash = MBTerrainGeneratorHelpers.GenerateHash(original);
        MBTerrainGeneratorData parsed = MBTerrainGeneratorHelpers.ParseTerrainCode(hash);

        Assert.IsNotNull(parsed);
        Assert.AreEqual(hash, MBTerrainGeneratorHelpers.GenerateHash(parsed));
    }

    [Test]
    public void TerrainHash_InvalidCodes_ReturnNull()
    {
        Assert.IsNull(MBTerrainGeneratorHelpers.ParseTerrainCode(null));
        Assert.IsNull(MBTerrainGeneratorHelpers.ParseTerrainCode(""));
        Assert.IsNull(MBTerrainGeneratorHelpers.ParseTerrainCode("not-a-hash"));
        Assert.IsNull(MBTerrainGeneratorHelpers.ParseTerrainCode("0xZZZZ"));
    }
}
