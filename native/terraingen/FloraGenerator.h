#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "TerrainGenerator.h"

struct FloraKind
{
	std::string id;
	uint32_t flags = 0;
	int density = 0;
	int meshCount = 0;
	std::vector<std::string> meshes;
	float colonyThreshold = -1.0f;
	float colonyRadius = -1.0f;
};

struct FloraColony
{
	int kindIndex = 0;
	float rx = 0.0f;
	float ry = 0.0f;
	float rz = 0.0f;
	float radius = 0.0f;
	float threshold = 0.0f;
	float density = 0.0f;
};

struct FloraInstance
{
	int kindIndex = 0;
	int variant = 0;
	int faceX = 0;
	int faceY = 0;
	int tri = 0;
	float px = 0.0f, py = 0.0f, pz = 0.0f;
	float rotX = 0.0f, rotY = 0.0f, rotZ = 0.0f, rotW = 1.0f;
	float sx = 1.0f, sy = 1.0f, sz = 1.0f;
};

struct FloraSet
{
	std::vector<FloraColony> colonies;
	std::vector<FloraInstance> instances;
};

class FloraGenerator
{
public:
	std::vector<FloraKind> kinds;
	FloraSet sets[3]; // 0 = trees, 1 = rocks, 2 = grass
	int regionType = 0;
	int disableGrass = 0;
	float vegetation = 0.0f;
	int treePasses = 0;
	int rockPasses = 0;
	int grassPasses = 0;

	void LoadKinds(const std::string& floraDbPath);
	void Generate(TerrainGenerator& gen);
	bool ExportJson(const std::string& path, TerrainGenerator& gen) const;
	bool ExportCsv(const std::string& outputDirectory) const;

private:
	bool IsKindValid(int kindIndex, int region, int setType) const;
	void GenerateColonies(int setType, int passes, int region);
	void PopulateSet(TerrainGenerator& gen, int setType);
};
