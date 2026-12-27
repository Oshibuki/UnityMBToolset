#include "FloraGenerator.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <memory>
#include <sstream>

#include "Perlin.h"
#include "Utils.h"

// ---------------------------------------------------------------------------
// Minimal JSON parser (only what flora_full.json needs).
// ---------------------------------------------------------------------------
namespace
{
	struct JsonValue
	{
		enum Type { Null, Bool, Number, String, Array, Object } type = Null;
		bool boolValue = false;
		double numberValue = 0.0;
		std::string stringValue;
		std::vector<JsonValue> arrayValue;
		std::map<std::string, JsonValue> objectValue;

		const JsonValue* Find(const std::string& key) const
		{
			if (type != Object) return nullptr;
			auto it = objectValue.find(key);
			return it == objectValue.end() ? nullptr : &it->second;
		}
	};

	struct JsonParser
	{
		const std::string& text;
		size_t pos = 0;

		explicit JsonParser(const std::string& t) : text(t) {}

		void SkipWs()
		{
			while (pos < text.size() && (text[pos] == ' ' || text[pos] == '\t' || text[pos] == '\r' || text[pos] == '\n'))
				++pos;
		}

		bool ParseValue(JsonValue& out)
		{
			SkipWs();
			if (pos >= text.size()) return false;
			char c = text[pos];
			if (c == '{')
			{
				++pos;
				out.type = JsonValue::Object;
				SkipWs();
				if (pos < text.size() && text[pos] == '}') { ++pos; return true; }
				while (pos < text.size())
				{
					SkipWs();
					JsonValue key;
					if (!ParseString(key.stringValue)) return false;
					SkipWs();
					if (pos >= text.size() || text[pos] != ':') return false;
					++pos;
					JsonValue val;
					if (!ParseValue(val)) return false;
					out.objectValue[key.stringValue] = val;
					SkipWs();
					if (pos < text.size() && text[pos] == ',') { ++pos; continue; }
					if (pos < text.size() && text[pos] == '}') { ++pos; return true; }
					return false;
				}
				return false;
			}
			if (c == '[')
			{
				++pos;
				out.type = JsonValue::Array;
				SkipWs();
				if (pos < text.size() && text[pos] == ']') { ++pos; return true; }
				while (pos < text.size())
				{
					JsonValue val;
					if (!ParseValue(val)) return false;
					out.arrayValue.push_back(val);
					SkipWs();
					if (pos < text.size() && text[pos] == ',') { ++pos; continue; }
					if (pos < text.size() && text[pos] == ']') { ++pos; return true; }
					return false;
				}
				return false;
			}
			if (c == '"')
			{
				out.type = JsonValue::String;
				return ParseString(out.stringValue);
			}
			if (c == 't' && text.compare(pos, 4, "true") == 0) { pos += 4; out.type = JsonValue::Bool; out.boolValue = true; return true; }
			if (c == 'f' && text.compare(pos, 5, "false") == 0) { pos += 5; out.type = JsonValue::Bool; out.boolValue = false; return true; }
			if (c == 'n' && text.compare(pos, 4, "null") == 0) { pos += 4; out.type = JsonValue::Null; return true; }
			// Number
			size_t start = pos;
			if (text[pos] == '-' || text[pos] == '+') ++pos;
			while (pos < text.size() && (std::isdigit((unsigned char)text[pos]) || text[pos] == '.' || text[pos] == 'e' || text[pos] == 'E' || text[pos] == '+' || text[pos] == '-'))
				++pos;
			if (pos == start) return false;
			out.type = JsonValue::Number;
			out.numberValue = std::strtod(text.substr(start, pos - start).c_str(), nullptr);
			return true;
		}

		bool ParseString(std::string& out)
		{
			SkipWs();
			if (pos >= text.size() || text[pos] != '"') return false;
			++pos;
			out.clear();
			while (pos < text.size())
			{
				char c = text[pos++];
				if (c == '"') return true;
				if (c == '\\' && pos < text.size())
				{
					char e = text[pos++];
					switch (e)
					{
					case 'n': out.push_back('\n'); break;
					case 'r': out.push_back('\r'); break;
					case 't': out.push_back('\t'); break;
					default: out.push_back(e); break;
					}
				}
				else
				{
					out.push_back(c);
				}
			}
			return false;
		}
	};

	uint32_t FlagFromName(const std::string& name)
	{
		if (name == "fkf_point_up") return 0x00020000u;
		if (name == "fkf_align_with_ground") return 0x00040000u;
		if (name == "fkf_grass") return 0x00080000u;
		if (name == "fkf_on_green_ground") return 0x00100000u;
		if (name == "fkf_rock") return 0x00200000u;
		if (name == "fkf_tree") return 0x00400000u;
		if (name == "fkf_has_colony_props") return 0x00800000u;
		if (name == "fkf_guarantee") return 0x01000000u;
		if (name == "fkf_plain") return 0x00000004u;
		if (name == "fkf_steppe") return 0x00000008u;
		if (name == "fkf_snow") return 0x00000010u;
		if (name == "fkf_desert") return 0x00000020u;
		if (name == "fkf_plain_forest") return 0x00000400u;
		if (name == "fkf_steppe_forest") return 0x00000800u;
		if (name == "fkf_snow_forest") return 0x00001000u;
		if (name == "fkf_desert_forest") return 0x00002000u;
		return 0u;
	}

	void AddFlagNames(const JsonValue& flags, uint32_t& outFlags)
	{
		for (const char* listName : { "terrain_conditions", "type_flags" })
		{
			const JsonValue* list = flags.Find(listName);
			if (!list || list->type != JsonValue::Array) continue;
			for (const JsonValue& item : list->arrayValue)
			{
				if (item.type == JsonValue::Object)
				{
					const JsonValue* name = item.Find("name");
					if (name && name->type == JsonValue::String)
						outFlags |= FlagFromName(name->stringValue);
				}
				else if (item.type == JsonValue::String)
				{
					outFlags |= FlagFromName(item.stringValue);
				}
			}
		}
	}

	float ClampF(float v, float lo, float hi)
	{
		if (v < lo) return lo;
		if (v > hi) return hi;
		return v;
	}
}

void FloraGenerator::LoadKinds(const std::string& floraDbPath)
{
	kinds.clear();
	std::string loadedFrom;
	bool loaded = false;

	if (!floraDbPath.empty())
	{
		std::ifstream in(floraDbPath.c_str(), std::ios::binary);
		if (in.is_open())
		{
			std::stringstream ss;
			ss << in.rdbuf();
			std::string text = ss.str();
			JsonValue root;
			JsonParser parser(text);
			if (parser.ParseValue(root))
			{
				const JsonValue* arr = &root;
				if (root.type == JsonValue::Object)
				{
					arr = nullptr;
					for (const auto& kv : root.objectValue)
					{
						if (kv.second.type == JsonValue::Array) { arr = &kv.second; break; }
					}
				}
				if (arr && arr->type == JsonValue::Array)
				{
					for (const JsonValue& entry : arr->arrayValue)
					{
						if (entry.type != JsonValue::Object) continue;
						FloraKind kind;
						if (const JsonValue* id = entry.Find("id")) { if (id->type == JsonValue::String) kind.id = id->stringValue; }
						if (const JsonValue* flags = entry.Find("flags"))
						{
							if (flags->type == JsonValue::Object)
							{
								AddFlagNames(*flags, kind.flags);
								const JsonValue* dens = flags->Find("density");
								if (dens && dens->type == JsonValue::Object)
								{
									const JsonValue* val = dens->Find("value");
									if (val && val->type == JsonValue::Number) kind.density = (int)val->numberValue;
								}
							}
						}
						if (const JsonValue* meshes = entry.Find("meshes"))
						{
							if (meshes->type == JsonValue::Array)
							{
								for (const JsonValue& m : meshes->arrayValue)
								{
									if (m.type == JsonValue::Object)
									{
										const JsonValue* mn = m.Find("mesh_name");
										if (mn && mn->type == JsonValue::String)
											kind.meshes.push_back(mn->stringValue);
									}
									else if (m.type == JsonValue::String)
									{
										kind.meshes.push_back(m.stringValue);
									}
								}
							}
						}
						if (const JsonValue* mc = entry.Find("mesh_count"))
						{
							if (mc->type == JsonValue::Number) kind.meshCount = (int)mc->numberValue;
						}
						else
						{
							kind.meshCount = (int)kind.meshes.size();
						}
						kinds.push_back(kind);
					}
					loaded = true;
					loadedFrom = floraDbPath;
				}
			}
			else
			{
				std::cout << "Failed to open flora JSON: " << floraDbPath << std::endl;
			}
		}
		else
		{
			std::cout << "Failed to load flora database, using defaults" << std::endl;
		}
	}
	else
	{
		std::cout << "No --flora-db specified, using default flora kinds" << std::endl;
	}

	if (!loaded)
	{
		kinds.clear();
		FloraKind grass;
		grass.id = "grass";
		grass.flags = 0x01080404u;
		grass.density = 1500;
		grass.meshCount = 5;
		kinds.push_back(grass);

		FloraKind tree;
		tree.id = "tree_a";
		tree.flags = 0x00400c0cu;
		tree.density = 4;
		tree.meshCount = 3;
		kinds.push_back(tree);

		FloraKind rock;
		rock.id = "rock_a";
		rock.flags = 0x00200000u;
		rock.density = 5;
		rock.meshCount = 4;
		kinds.push_back(rock);

		std::cout << "Loaded " << kinds.size() << " default flora kinds" << std::endl;
		return;
	}

	bool hasPalm = false;
	for (const FloraKind& k : kinds)
	{
		std::string lower = k.id;
		std::transform(lower.begin(), lower.end(), lower.begin(), ::tolower);
		if (lower.find("palm") != std::string::npos) hasPalm = true;
	}
	if (!hasPalm)
		std::cout << "WARNING: Palm tree entry was NOT found in the JSON!" << std::endl;

	int treeKinds = 0, rockKinds = 0, grassKinds = 0, otherKinds = 0;
	for (const FloraKind& k : kinds)
	{
		if (k.flags & 0x00400000u) treeKinds++;
		else if (k.flags & 0x00080000u) grassKinds++;
		else rockKinds++;
	}
	std::cout << "Loaded " << kinds.size() << " flora kinds from " << loadedFrom << std::endl;
	std::cout << "  Trees: " << treeKinds << std::endl;
	std::cout << "  Rocks: " << rockKinds << std::endl;
	std::cout << "  Grass: " << grassKinds << std::endl;
	std::cout << "  Other: " << otherKinds << std::endl;
}

bool FloraGenerator::IsKindValid(int kindIndex, int region, int setType) const
{
	if (kindIndex < 0 || kindIndex >= (int)kinds.size()) return false;
	const uint32_t flags = kinds[kindIndex].flags;

	if (setType == 0)
	{
		if (!(flags & 0x00400000u)) return false;
	}
	else if (setType == 1)
	{
		if (flags & 0x00400000u) return false;
		if (flags & 0x00080000u) return false;
	}
	else if (setType == 2)
	{
		if (!(flags & 0x00080000u)) return false;
	}

	if (region == 2) return (flags & 0x8u) != 0;
	if (region == 10) return (flags & 0x800u) != 0;
	if (region == 4) return (flags & 0x10u) != 0;
	if (region == 12) return (flags & 0x1000u) != 0;
	if (region == 5) return (flags & 0x20u) != 0;
	if (region == 13) return (flags & 0x2000u) != 0;
	if (region == 3) return (flags & 0x4u) != 0;
	if (region == 11) return (flags & 0x400u) != 0;
	if ((region & 7) == 7) return (flags & 0x4u) != 0;
	return true;
}

void FloraGenerator::GenerateColonies(int setType, int passes, int region)
{
	FloraSet& set = sets[setType];
	set.colonies.clear();
	if (passes <= 0) return;

	int numKinds = (int)kinds.size();
	if (numKinds <= 0) return;

	int guaranteedCount = 0;
	int totalValid = 0;
	for (int k = 0; k < numKinds; ++k)
	{
		if (!IsKindValid(k, region, setType)) continue;
		totalValid++;
		if (kinds[k].flags & 0x01000000u) guaranteedCount++;
	}
	if (totalValid <= 0) return;

	bool useGuaranteed = guaranteedCount > 0;
	for (int pass = 0; pass < passes; ++pass)
	{
		int selected = 0;
		if (useGuaranteed)
		{
			useGuaranteed = false;
			int target = Rand(guaranteedCount);
			int count = 0;
			selected = 0;
			for (int k = 0; k < numKinds; ++k)
			{
				if (!IsKindValid(k, region, setType)) continue;
				if (!(kinds[k].flags & 0x01000000u)) continue;
				if (count > target) break;
				selected = k;
				count++;
			}
		}
		else
		{
			float target = Randf((float)totalValid);
			float accum = 0.0f;
			int k = 0;
			for (; k < numKinds; ++k)
			{
				if (target <= accum) break;
				if (IsKindValid(k, region, setType)) accum += 1.0f;
			}
			selected = k - 1;
			if (selected < 0) selected = 0;
		}

		FloraColony col;
		col.kindIndex = selected;

		float r1 = Randf(10000.0f);
		float r2 = Randf(10000.0f);
		float r3 = Randf(10000.0f);
		col.rz = r1;
		col.ry = r2;
		col.rx = r3;

		col.radius = Randf(50.0f, 100.0f);
		col.threshold = Randf(0.05f);

		const FloraKind& kind = kinds[selected];
		if ((kind.flags & 0x00800000u) && kind.colonyThreshold >= 0.0f && kind.colonyRadius >= 0.0f)
		{
			col.threshold = kind.colonyThreshold;
			col.radius = kind.colonyRadius;
		}

		col.density = (col.threshold + 0.4f) * Randf(1.0f, 2.0f)
			* ((float)kind.density / 1000.0f) * 15.0f
			* (3.0f / (passes + 2.0f));

		if (kind.flags & 0x00080000u)
		{
			col.threshold += -0.11f;
			col.radius *= 0.45f;
		}
		if (setType == 0 && (region == 10 || region == 11 || region == 12))
		{
			col.threshold += -0.07f;
		}

		set.colonies.push_back(col);
	}
}

void FloraGenerator::PopulateSet(TerrainGenerator& gen, int setType)
{
	FloraSet& set = sets[setType];
	set.instances.clear();
	if (set.colonies.empty()) return;

	float cellSize = gen.m_detail;
	float veg = vegetation;
	int disableGrassFlag = disableGrass;
	float vegetationDensity = powf(cellSize, 1.7f) * 0.3f;
	int maxPasses = (int)(cellSize * cellSize * 0.8f);
	if (maxPasses < 1) maxPasses = 1;
	int maxInstances = 1000000000;
	(void)maxInstances;

	int nx = gen.m_numFaces[0];
	int ny = gen.m_numFaces[1];
	for (int fy = 0; fy < ny; ++fy)
	{
		for (int fx = 0; fx < nx; ++fx)
		{
			TerrainVertex* v00 = &gen.m_vertices[fx][fy];
			TerrainVertex* v10 = &gen.m_vertices[fx + 1][fy];
			TerrainVertex* v01 = &gen.m_vertices[fx][fy + 1];
			TerrainVertex* v11 = &gen.m_vertices[fx + 1][fy + 1];
			if (!(v00->m_position.z > -0.3f && v10->m_position.z > -0.3f && v01->m_position.z > -0.3f && v11->m_position.z > -0.3f))
				continue;

			TerrainFace* face = &gen.m_faces[fx][fy];
			float faceGreen = face->m_layerIntensities[tlt_green];
			float faceEarth = face->m_layerIntensities[tlt_earth];

			for (int tri = 0; tri < 2; ++tri)
			{
				if (!(face->m_layerNos[tri] == 1 || face->m_layerNos[tri] == 2))
					continue;
				const Vector4& normal = face->m_normals[tri];
				for (size_t ci = 0; ci < set.colonies.size(); ++ci)
				{
					const FloraColony& col = set.colonies[ci];
					const FloraKind& kind = kinds[col.kindIndex];
					bool isGrass = (kind.flags & 0x00080000u) != 0;

					Vector4 noiseIn = Vector4((float)fx + col.rx, (float)fy + col.ry, col.rz, 0.0f);
					Vector4 noise = PerlinOctave(col.radius, 0.6f, 3, noiseIn);
					float sum = noise.x + noise.y + noise.z;
					float capped = sum < 0.5f ? sum : 0.5f;
					float threshold = (capped - col.threshold) * col.density * vegetationDensity;

					if (isGrass)
					{
						threshold *= 2.0f;
						if (disableGrassFlag != 0) threshold = 0.0f;
						if (!(faceEarth + faceGreen > 0.9f))
							continue;
					}
					else
					{
						threshold *= veg;
					}

					int attempts = 0;
					while (threshold > Randf())
					{
						if (attempts >= maxPasses) break;

						if (kind.flags & 0x00100000u)
						{
							if (Randf() >= faceGreen - 0.2f) break;
						}
						if (isGrass)
						{
							if (Randf() >= faceGreen + 0.3f) break;
						}

						if ((int)set.instances.size() >= maxInstances) break;

						FloraInstance inst;
						inst.kindIndex = col.kindIndex;
						int variantCount = kind.meshCount > 0 ? kind.meshCount : 1;
						inst.variant = Rand(variantCount);
						inst.faceX = fx;
						inst.faceY = fy;
						inst.tri = tri;

						int v0i[2], v1i[2], v2i[2];
						gen.getVerticesForFace(fx, fy, tri, v0i, v1i, v2i);
						Vector4 p0 = gen.m_vertices[v0i[0]][v0i[1]].m_position;
						Vector4 p1 = gen.m_vertices[v1i[0]][v1i[1]].m_position;
						Vector4 p2 = gen.m_vertices[v2i[0]][v2i[1]].m_position;

						// Three dummy rand() calls precede position calculation.
						mb_rand();
						mb_rand();
						mb_rand();

						float r0 = Randf();
						float r1 = Randf();
						float r2 = Randf();

						const float third = 0.3333f;
						Vector4 centroid = ((p0 * third) + (p1 * third)) + (p2 * third);
						Vector4 pos = centroid
							+ (p0 - centroid) * r0
							+ (p1 - centroid) * r1
							+ (p2 - centroid) * r2;

						if ((kind.flags & 0x00040000u) && (kind.flags & 0x00200000u))
						{
							float nz = normal.z;
							if (nz < 0.0f) nz = -nz;
							if (nz > 0.001f)
							{
								float dy = pos.y - p0.y;
								float dx = pos.x - p0.x;
								float proj = (dx * normal.x + dy * normal.y) / normal.z;
								pos.z = p0.z - proj + 0.015f;
							}
						}

						float angle = Randf(6.2831855f);
						if (kind.flags & 0x00040000u)
						{
							// Ground-aligned quaternion: align Z-up to the face normal,
							// then apply the random yaw around the up axis.
							Vector4 up(0.0f, 0.0f, 1.0f);
							Vector4 axis = up.cross(normal);
							float len = axis.length();
							Vector4 qAlign;
							if (len > 0.0001f)
							{
								axis = axis / len;
								float dotv = ClampF(up.dot(normal), -1.0f, 1.0f);
								float halfAngle = acosf(dotv) * 0.5f;
								float s = sinf(halfAngle);
								qAlign = Vector4(axis.x * s, axis.y * s, axis.z * s, cosf(halfAngle));
							}
							else
							{
								qAlign = Vector4(0.0f, 0.0f, 0.0f, 1.0f);
							}
							float halfYaw = angle * 0.5f;
							float sy = sinf(halfYaw);
							float cy = cosf(halfYaw);
							// q = qAlign * qYaw, qYaw = (0, 0, sy, cy)
							inst.rotX = qAlign.x * cy + qAlign.y * sy;
							inst.rotY = qAlign.y * cy - qAlign.x * sy;
							inst.rotZ = qAlign.z * cy + qAlign.w * sy;
							inst.rotW = qAlign.w * cy - qAlign.z * sy;
						}
						else
						{
							float half = angle * 0.5f;
							inst.rotX = 0.0f;
							inst.rotY = 0.0f;
							inst.rotZ = sinf(half);
							inst.rotW = cosf(half);
						}

						float baseScale = Randf(0.65f, 1.35f);
						float scaleZ = baseScale * Randf(0.85f, 1.15f);
						float scaleY = baseScale * Randf(0.9f, 1.1f);
						float scaleX = baseScale * Randf(0.9f, 1.1f);
						inst.sx = scaleX;
						inst.sy = scaleY;
						inst.sz = scaleZ;

						inst.px = pos.x;
						inst.py = pos.y;
						inst.pz = pos.z;
						set.instances.push_back(inst);

						threshold -= 1.0f;
						attempts++;
					}
				}
			}
		}
	}
}

void FloraGenerator::Generate(TerrainGenerator& gen)
{
	regionType = gen.getRegionType();
	disableGrass = gen.getDisableGrass();
	vegetation = gen.getVegetation();

	mb_srand(gen.getSeed(2));
	// Matches the exe's initial RNG consumption before pass selection.
	Randf(10000.0f);
	Randf(10000.0f);
	Randf(10000.0f);
	mb_rand();

	int treePassesLocal = 0;
	int rockPassesLocal = 2;
	int grassPassesLocal = 0;
	switch (regionType)
	{
	case 5:
		treePassesLocal = 0; rockPassesLocal = 2; grassPassesLocal = 0;
		break;
	case 10:
		treePassesLocal = Rand(4) + 2; rockPassesLocal = Rand(2) + 2; grassPassesLocal = 2;
		break;
	case 11:
		treePassesLocal = Rand(4) + 2; rockPassesLocal = Rand(2) + 2; grassPassesLocal = 4;
		break;
	case 12:
		treePassesLocal = 2; rockPassesLocal = Rand(2) + 2; grassPassesLocal = 0;
		break;
	case 13:
		treePassesLocal = Rand(2) + 3; rockPassesLocal = 2; grassPassesLocal = 0;
		break;
	default:
		treePassesLocal = Rand(4) + 3; rockPassesLocal = Rand(2) + 4; grassPassesLocal = 4;
		break;
	}
	if (disableGrass != 0) grassPassesLocal = 0;
	treePasses = treePassesLocal;
	rockPasses = rockPassesLocal;
	grassPasses = grassPassesLocal;

	for (int i = 0; i < 3; ++i)
	{
		sets[i].colonies.clear();
		sets[i].instances.clear();
	}

	GenerateColonies(1, rockPasses, regionType);
	GenerateColonies(2, grassPasses, regionType);
	GenerateColonies(0, treePasses, regionType);

	PopulateSet(gen, 0);
	PopulateSet(gen, 1);
	PopulateSet(gen, 2);
}

static void WriteInstanceJson(std::ostream& out, const FloraInstance& inst, const FloraGenerator& self, bool last)
{
	const FloraKind& kind = self.kinds[inst.kindIndex];
	std::string meshName;
	if (inst.variant >= 0 && inst.variant < (int)kind.meshes.size())
		meshName = kind.meshes[inst.variant];

	char buf[1024];
	out << "      {\n";
	out << "        \"kind\": " << inst.kindIndex << ",\n";
	out << "        \"kindId\": \"" << kind.id << "\",\n";
	out << "        \"variant\": " << inst.variant << ",\n";
	if (!meshName.empty())
		out << "        \"meshName\": \"" << meshName << "\",\n";
	std::snprintf(buf, sizeof(buf), "        \"face\": [%d, %d, %d],\n", inst.faceX, inst.faceY, inst.tri);
	out << buf;
	std::snprintf(buf, sizeof(buf), "        \"position\": [%.6f, %.6f, %.6f],\n", inst.px, inst.py, inst.pz);
	out << buf;
	std::snprintf(buf, sizeof(buf), "        \"rotation\": [%.6f, %.6f, %.6f, %.6f],\n", inst.rotX, inst.rotY, inst.rotZ, inst.rotW);
	out << buf;
	std::snprintf(buf, sizeof(buf), "        \"scale\": [%.6f, %.6f, %.6f]\n", inst.sx, inst.sy, inst.sz);
	out << buf;
	out << "      }" << (last ? "\n" : ",\n");
}

bool FloraGenerator::ExportJson(const std::string& path, TerrainGenerator& gen) const
{
	std::ofstream out(path.c_str(), std::ios::trunc);
	if (!out.is_open())
	{
		std::cout << "Failed to open " << path << " for writing" << std::endl;
		return false;
	}

	char buf[512];
	out << "{\n";
	out << "  \"version\": 1,\n";
	out << "  \"terrainCode\": \"" << gen.getTerrainCode() << "\",\n";
	out << "  \"regionType\": " << regionType << ",\n";
	std::snprintf(buf, sizeof(buf), "  \"vegetation\": %.6f,\n", vegetation);
	out << buf;
	out << "  \"disableGrass\": " << disableGrass << ",\n";
	std::snprintf(buf, sizeof(buf), "  \"terrainSize\": [%.6f, %.6f],\n", gen.m_size.x, gen.m_size.y);
	out << buf;
	out << "  \"numFaces\": [" << gen.m_numFaces[0] << ", " << gen.m_numFaces[1] << "],\n";
	std::snprintf(buf, sizeof(buf), "  \"cellSize\": %.6f,\n", gen.m_detail);
	out << buf;
	out << "\n";
	out << "  \"floraKinds\": [\n";
	for (size_t i = 0; i < kinds.size(); ++i)
	{
		const FloraKind& k = kinds[i];
		out << "    {\n";
		out << "      \"index\": " << i << ",\n";
		out << "      \"id\": \"" << k.id << "\",\n";
		out << "      \"flags\": " << k.flags << ",\n";
		out << "      \"density\": " << k.density << ",\n";
		out << "      \"meshCount\": " << k.meshCount << ",\n";
		out << "      \"meshes\": [";
		for (size_t m = 0; m < k.meshes.size(); ++m)
		{
			if (m) out << ", ";
			out << "\"" << k.meshes[m] << "\"";
		}
		out << "]\n";
		out << "    }" << (i + 1 < kinds.size() ? "," : "") << "\n";
	}
	out << "  ],\n";
	out << "\n";

	const char* sectionNames[3] = { "trees", "rocks", "grass" };
	for (int s = 0; s < 3; ++s)
	{
		const FloraInstance* dummy = nullptr;
		(void)dummy;
		const std::vector<FloraInstance>& list = sets[s].instances;
		out << "  \"" << sectionNames[s] << "\": {\n";
		out << "    \"count\": " << list.size() << ",\n";
		out << "    \"instances\": [\n";
		for (size_t i = 0; i < list.size(); ++i)
			WriteInstanceJson(out, list[i], *this, i + 1 == list.size());
		out << "    ]\n";
		out << "  }" << (s < 2 ? "," : "") << "\n";
	}
	out << "}\n";
	return true;
}

static void WriteCsvHeader(std::ofstream& out)
{
	out << "kindIndex,kindId,meshName,variant,faceX,faceY,tri,posX,posY,posZ,rotY,scaleX,scaleY,scaleZ\n";
}

bool FloraGenerator::ExportCsv(const std::string& outputDirectory) const
{
	const char* names[3] = { "flora_trees.csv", "flora_rocks.csv", "flora_grass_summary.txt" };
	for (int s = 0; s < 3; ++s)
	{
		std::string path = outputDirectory + "/" + names[s];
		if (s < 2)
		{
			std::ofstream out(path.c_str(), std::ios::trunc);
			if (!out.is_open()) return false;
			WriteCsvHeader(out);
			for (const FloraInstance& inst : sets[s].instances)
			{
				const FloraKind& kind = kinds[inst.kindIndex];
				std::string meshName;
				if (inst.variant >= 0 && inst.variant < (int)kind.meshes.size())
					meshName = kind.meshes[inst.variant];
				float csvRotY = 2.0f * asinf(inst.rotY);
				out << inst.kindIndex << "," << kind.id << "," << meshName << "," << inst.variant << ","
					<< inst.faceX << "," << inst.faceY << "," << inst.tri << ","
					<< inst.px << "," << inst.py << "," << inst.pz << "," << csvRotY << ","
					<< inst.sx << "," << inst.sy << "," << inst.sz << "\n";
			}
		}
		else
		{
			std::ofstream out(path.c_str(), std::ios::trunc);
			if (!out.is_open()) return false;
			const auto& grassList = sets[2].instances;
			out << "Total grass instances: " << grassList.size() << "\n\n";
			out << "Distribution by kind:\n";
			for (size_t k = 0; k < kinds.size(); ++k)
			{
				if (!(kinds[k].flags & 0x00080000u)) continue;
				int count = 0;
				for (const FloraInstance& inst : grassList)
					if (inst.kindIndex == (int)k) count++;
				if (count > 0)
					out << "  " << kinds[k].id << ": " << count << "\n";
			}
		}
	}
	return true;
}
