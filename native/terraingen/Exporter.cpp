#include "Exporter.h"

#include <fstream>
#include <iostream>
#include <string>

const char* TerrainExporter::GetGroundSpecName(int groundSpecNo)
{
	switch (groundSpecNo)
	{
	case 0: return "gray_stone";
	case 1: return "brown_stone";
	case 2: return "turf";
	case 3: return "steppe";
	case 4: return "snow";
	case 5: return "earth";
	case 6: return "desert";
	case 7: return "forest";
	case 8: return "pebbles";
	case 9: return "village";
	case 10: return "path";
	default: return "none";
	}
}

const char* TerrainExporter::GetCoreLayerName(int layerNo)
{
	switch (layerNo)
	{
	case 0: return "tlt_rock";
	case 1: return "tlt_earth";
	case 2: return "tlt_green";
	case 3: return "tlt_riverbed";
	default: return "paint";
	}
}

static bool WriteGridFile(const std::string& path, TerrainGenerator& gen, int kind, int layerNo)
{
	std::ofstream out(path.c_str(), std::ios::trunc);
	if (!out.is_open())
	{
		std::cout << "Failed to create file: " << path << std::endl;
		return false;
	}

	int nx = gen.m_numFaces[0];
	int ny = gen.m_numFaces[1];
	out << "Width: " << (nx + 1) << ", Height: " << (ny + 1) << std::endl;

	// Effective layer visibility uses the painter's algorithm over all layers.
	// Compute the per-vertex alpha values once for layer files.
	if (kind == 2)
	{
		for (int y = 0; y <= ny; ++y)
		{
			for (int x = 0; x <= nx; ++x)
			{
				TerrainVertex* v = &gen.m_vertices[x][y];
				float transparency = 1.0f;
				float value = 0.0f;
				for (int l = NUM_TERRAIN_LAYERS - 1; l >= 0; --l)
				{
					float a = v->m_layerIntensities[l] * transparency;
					if (l == layerNo)
						value = a;
					transparency -= a;
				}
				if (x) out << ",";
				out << value;
			}
			out << std::endl;
		}
	}
	else if (kind == 0)
	{
		for (int y = 0; y <= ny; ++y)
		{
			for (int x = 0; x <= nx; ++x)
			{
				if (x) out << ",";
				out << gen.m_vertices[x][y].m_position.z;
			}
			out << std::endl;
		}
	}
	else if (kind == 1)
	{
		for (int y = 0; y <= ny; ++y)
		{
			for (int x = 0; x <= nx; ++x)
			{
				if (x) out << ";";
				const Vector4& n = gen.m_vertices[x][y].m_normal;
				out << n.x << "," << n.y << "," << n.z;
			}
			out << std::endl;
		}
	}
	return true;
}

bool TerrainExporter::ExportAll(TerrainGenerator& gen, const std::string& outputDirectory)
{
	int nx = gen.m_numFaces[0];
	int ny = gen.m_numFaces[1];

	if (!WriteGridFile(outputDirectory + "/heightmap.txt", gen, 0, -1))
		return false;
	std::cout << "Heightmap saved" << std::endl;

	if (!WriteGridFile(outputDirectory + "/normals.txt", gen, 1, -1))
		return false;
	std::cout << "Normals saved" << std::endl;

	std::cout << std::endl;

	{
		std::ofstream out((outputDirectory + "/layers_info.txt").c_str(), std::ios::trunc);
		if (!out.is_open())
		{
			std::cout << "Failed to create layers info file" << std::endl;
			return false;
		}
		out << "Terrain Layers Configuration" << std::endl;
		out << "=============================" << std::endl;
		out << "Region Type: " << gen.getRegionType() << std::endl;
		out << "Barrenness: " << gen.m_barrenness << std::endl;
		out << "Vegetation: " << gen.getVegetation() << std::endl;
		out << std::endl;
		for (int i = 0; i < NUM_TERRAIN_LAYERS; ++i)
		{
			int gs = gen.m_layers[i].m_groundSpecNo;
			const char* layerName = (i < 4) ? GetCoreLayerName(i) : "paint";
			out << "Layer " << i << " (" << layerName << "): "
				<< GetGroundSpecName(gs) << " (groundSpecNo=" << gs << ")" << std::endl;
		}
		std::cout << "Layers info saved" << std::endl;
	}

	{
		std::ofstream out((outputDirectory + "/region_config.txt").c_str(), std::ios::trunc);
		if (!out.is_open())
		{
			std::cout << "Failed to create region config file" << std::endl;
			return false;
		}
		out << "RegionType=" << gen.getRegionType() << std::endl;
		out << "Barrenness=" << gen.m_barrenness << std::endl;
		out << "RockGroundSpec=" << gen.m_layers[tlt_rock].m_groundSpecNo << std::endl;
		out << "EarthGroundSpec=" << gen.m_layers[tlt_earth].m_groundSpecNo << std::endl;
		out << "GreenGroundSpec=" << gen.m_layers[tlt_green].m_groundSpecNo << std::endl;
		out << "RiverbedGroundSpec=" << gen.m_layers[tlt_riverbed].m_groundSpecNo << std::endl;
		out << "Vegetation=" << gen.getVegetation() << std::endl;
		out << "DisableGrass=" << gen.getDisableGrass() << std::endl;
		std::cout << "Region config saved" << std::endl;
	}

	std::cout << "Exporting effective layer visibility..." << std::endl;
	for (int l = 0; l < 4; ++l)
	{
		const char* layerName = GetCoreLayerName(l);
		std::string file = std::string(layerName) + ".txt";
		if (!WriteGridFile(outputDirectory + "/" + file, gen, 2, l))
			return false;
		std::cout << "  " << file << " -> "
			<< GetGroundSpecName(gen.m_layers[l].m_groundSpecNo) << std::endl;
	}
	return true;
}
