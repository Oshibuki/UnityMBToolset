#pragma once

#include "TerrainGenerator.h"

// Writes the heightmap, normals, layers info, region config and core layer
// effective-visibility files in the same format as the Windows
// TerrainGenerator.exe baseline.
class TerrainExporter
{
public:
	static const char* GetGroundSpecName(int groundSpecNo);
	static const char* GetCoreLayerName(int layerNo);
	static bool ExportAll(TerrainGenerator& gen, const std::string& outputDirectory);
};
