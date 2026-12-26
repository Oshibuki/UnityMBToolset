#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

#include "Exporter.h"
#include "FloraGenerator.h"
#include "TerrainGenerator.h"

int main(int argc, char** argv)
{
	if (argc < 3)
	{
		const char* exe = (argc > 0) ? argv[0] : "TerrainGenerator";
		std::cout << "Usage: " << exe << " output_directory hex_terrain_code [options]" << std::endl;
		std::cout << std::endl;
		std::cout << "Options:" << std::endl;
		std::cout << "  --flora-db <path>   Path to flora_full.json database" << std::endl;
		std::cout << "  --flora             Generate flora/vegetation data" << std::endl;
		std::cout << "  --flora-json        Export flora as JSON file" << std::endl;
		std::cout << "  --flora-csv         Export flora as CSV files" << std::endl;
		std::cout << "  --all               Export everything (terrain + flora)" << std::endl;
		std::cout << std::endl;
		std::cout << "Example:" << std::endl;
		std::cout << "  " << exe << " ./output 0x00000003000d0500000500000371c828 --flora-db flora_full.json --all" << std::endl;
		return 0;
	}

	std::string outputDirectory = argv[1];
	std::string terrainCode = argv[2];

	std::string floraDbPath;
	bool generateFlora = false;
	bool exportFloraJson = false;
	bool exportFloraCsv = false;
	bool exportAll = false;

	for (int i = 3; i < argc; ++i)
	{
		std::string arg = argv[i];
		if (arg == "--flora")
			generateFlora = true;
		else if (arg == "--flora-json")
			exportFloraJson = true;
		else if (arg == "--flora-csv")
			exportFloraCsv = true;
		else if (arg == "--all")
		{
			generateFlora = true;
			exportFloraJson = true;
			exportFloraCsv = true;
			exportAll = true;
		}
		else if (arg == "--flora-db" && i + 1 < argc)
		{
			floraDbPath = argv[++i];
		}
	}
	(void)exportAll;

	TerrainGenerator* gen = new TerrainGenerator();
	try
	{
		gen->setTerrainCode(terrainCode);
		gen->generate();
	}
	catch (...)
	{
		std::cout << "Exception while generating terrain." << std::endl;
		delete gen;
		return 0;
	}

	std::cout << std::endl;
	std::cout << "========================================" << std::endl;
	std::cout << "Terrain Code: " << gen->getTerrainCode() << std::endl;
	std::cout << "Terrain size: " << (gen->m_numFaces[0] + 1) << " x " << (gen->m_numFaces[1] + 1) << std::endl;
	std::cout << "World size: " << gen->m_size.x << " x " << gen->m_size.y << std::endl;
	std::cout << "Region type: " << gen->getRegionType() << std::endl;
	std::cout << "Vegetation: " << gen->getVegetation() << std::endl;
	std::cout << "Barrenness: " << gen->m_barrenness << std::endl;
	std::cout << "========================================" << std::endl;
	std::cout << std::endl;

	if (!TerrainExporter::ExportAll(*gen, outputDirectory))
	{
		delete gen;
		return 1;
	}

	if (generateFlora)
	{
		std::cout << std::endl;
		std::cout << "Generating Flora..." << std::endl;
		std::cout << "========================================" << std::endl;

		FloraGenerator flora;
		flora.LoadKinds(floraDbPath);
		std::cout << "Generating flora for region type " << gen->getRegionType() << std::endl;
		flora.Generate(*gen);
		std::cout << "  Tree passes: " << flora.treePasses << std::endl;
		std::cout << "  Rock passes: " << flora.rockPasses << std::endl;
		std::cout << "  Grass passes: " << flora.grassPasses << std::endl;
		std::cout << "Generated flora:" << std::endl;
		std::cout << "  Trees: " << flora.sets[0].instances.size() << std::endl;
		std::cout << "  Rocks: " << flora.sets[1].instances.size() << std::endl;
		std::cout << "  Grass: " << flora.sets[2].instances.size() << std::endl;

		if (exportFloraJson)
		{
			std::string floraJsonPath = outputDirectory + "/flora.json";
			if (flora.ExportJson(floraJsonPath, *gen))
				std::cout << "Exported flora data to " << floraJsonPath << std::endl;
		}
		if (exportFloraCsv)
		{
			if (flora.ExportCsv(outputDirectory))
				std::cout << "Exported flora CSVs to " << outputDirectory << std::endl;
		}
	}

	std::cout << std::endl;
	std::cout << "========================================" << std::endl;
	std::cout << "Export complete!" << std::endl;
	std::cout << "========================================" << std::endl;

	delete gen;
	return 0;
}
