#!/usr/bin/env bash
# Iteration 2/3/4 CLI smoke: native Linux SCO tools (UMB-L10), ms_converter (UMB-L11),
# texconv DDS processing (UMB-L13), brf_sync (UMB-L12) and TerrainGenerator (UMB-L14).
# Uses only synthetic fixtures under tests/linux/fixtures; no Windows/Wine dependency.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TOOLS_DIR="$PROJECT_ROOT/Assets/MBEditor/ExternalTools/linux"
FIXTURES="$PROJECT_ROOT/tests/linux/fixtures"
COMPARE_SCRIPT="$SCRIPT_DIR/compare_ms_json.py"
COMPARE_DDS_SCRIPT="$SCRIPT_DIR/compare_dds.py"
COMPARE_BRF_SCRIPT="$SCRIPT_DIR/compare_brf.py"
COMPARE_TERRAINGEN_SCRIPT="$SCRIPT_DIR/compare_terraingen.py"

fail() {
  echo "[smoke] FAIL: $*" >&2
  exit 1
}

step() {
  echo "[smoke] $*"
}

if ! command -v python3 >/dev/null 2>&1; then
  fail "python3 not found on PATH"
fi

for tool in mab_sco_unpack mab_sco_repack ms_converter texconv brf_sync TerrainGenerator; do
  [ -f "$TOOLS_DIR/$tool" ] || fail "missing tool: $TOOLS_DIR/$tool"
  [ -x "$TOOLS_DIR/$tool" ] || fail "tool is not executable (chmod +x required): $TOOLS_DIR/$tool"
done

TMP_BASE="$(printenv TMPDIR 2>/dev/null || true)"
if [ -z "$TMP_BASE" ]; then TMP_BASE=/tmp; fi
TMP_ROOT="$(mktemp -d "$TMP_BASE/umb-smoke.XXXXXX")" || fail "cannot create temp dir"
trap 'rm -rf "$TMP_ROOT"' EXIT

# ---------------------------------------------------------------------------
# 1) SCO unpack / repack / unpack roundtrip + Windows baseline check
# ---------------------------------------------------------------------------
step "SCO: unpack (-o and legacy positional form), repack, unpack roundtrip"
cp "$FIXTURES/scn_synthetic.sco" "$TMP_ROOT/scn_synthetic.sco"

"$TOOLS_DIR/mab_sco_unpack" "$TMP_ROOT/scn_synthetic.sco" -o "$TMP_ROOT/unpack_a" \
  >"$TMP_ROOT/unpack_a.log" 2>&1 || fail "mab_sco_unpack -o failed (see log below)
$(cat "$TMP_ROOT/unpack_a.log")"

"$TOOLS_DIR/mab_sco_unpack" "$TMP_ROOT/scn_synthetic.sco" "$TMP_ROOT/unpack_pos" \
  >"$TMP_ROOT/unpack_pos.log" 2>&1 || fail "mab_sco_unpack positional form failed (see log below)
$(cat "$TMP_ROOT/unpack_pos.log")"

cmp -s "$TMP_ROOT/unpack_a/mission_objects.json" "$TMP_ROOT/unpack_pos/mission_objects.json" \
  || fail "positional output form produced different mission_objects.json"

# Compare unpacked data with the Windows baseline (text newlines normalized to LF).
cmp -s "$TMP_ROOT/unpack_a/mission_objects.json" "$FIXTURES/sco_baseline/mission_objects.json" \
  || fail "mission_objects.json differs from Windows baseline"
cmp -s "$TMP_ROOT/unpack_a/layer_turf.pgm" "$FIXTURES/sco_baseline/layer_turf.pgm" \
  || fail "layer_turf.pgm differs from Windows baseline"
cmp -s "$TMP_ROOT/unpack_a/layer_ground_elevation.pfm" "$FIXTURES/sco_baseline/layer_ground_elevation.pfm" \
  || fail "layer_ground_elevation.pfm differs from Windows baseline"
diff -q <(tail -n +3 "$TMP_ROOT/unpack_a/ai_mesh.obj") <(tail -n +3 "$FIXTURES/sco_baseline/ai_mesh.obj") >/dev/null \
  || fail "ai_mesh.obj (excluding timestamp header) differs from Windows baseline"

"$TOOLS_DIR/mab_sco_repack" "$TMP_ROOT/unpack_a" -o "$TMP_ROOT/repacked.sco" \
  -mo repack -ai repack -te repack >"$TMP_ROOT/repack.log" 2>&1 || fail "mab_sco_repack failed (see log below)
$(cat "$TMP_ROOT/repack.log")"

cmp -s "$TMP_ROOT/repacked.sco" "$FIXTURES/sco_baseline/scn_synthetic_repacked.sco" \
  || fail "repacked SCO differs from Windows baseline byte stream"

"$TOOLS_DIR/mab_sco_unpack" "$TMP_ROOT/repacked.sco" -o "$TMP_ROOT/unpack_c" \
  >"$TMP_ROOT/unpack_c.log" 2>&1 || fail "mab_sco_unpack on repacked SCO failed"

cmp -s "$TMP_ROOT/unpack_a/mission_objects.json" "$TMP_ROOT/unpack_c/mission_objects.json" \
  || fail "SCO roundtrip: mission_objects.json changed"
cmp -s "$TMP_ROOT/unpack_a/layer_turf.pgm" "$TMP_ROOT/unpack_c/layer_turf.pgm" \
  || fail "SCO roundtrip: layer_turf.pgm changed"
cmp -s "$TMP_ROOT/unpack_a/layer_ground_elevation.pfm" "$TMP_ROOT/unpack_c/layer_ground_elevation.pfm" \
  || fail "SCO roundtrip: layer_ground_elevation.pfm changed"
diff -q <(tail -n +3 "$TMP_ROOT/unpack_a/ai_mesh.obj") <(tail -n +3 "$TMP_ROOT/unpack_c/ai_mesh.obj") >/dev/null \
  || fail "SCO roundtrip: ai_mesh.obj (excluding timestamp) changed"

if "$TOOLS_DIR/mab_sco_unpack" "$TMP_ROOT/does-not-exist.sco" -o "$TMP_ROOT/bad_out" \
  >"$TMP_ROOT/unpack_bad.log" 2>&1; then
  fail "mab_sco_unpack returned exit code 0 for a missing input file"
fi
step "SCO: PASS (roundtrip + Windows baseline match)"

# ---------------------------------------------------------------------------
# 2) ms_converter: list, all 20 converters, baseline compare, source untouched
# ---------------------------------------------------------------------------
step "ms_converter: --list --json"
"$TOOLS_DIR/ms_converter" --list --json > "$TMP_ROOT/list.json" 2>"$TMP_ROOT/list.err" \
  || fail "ms_converter --list --json failed: $(cat "$TMP_ROOT/list.err")"
python3 - "$TMP_ROOT/list.json" <<'PY' || exit 1
import json, sys
expected = [
    "animations", "factions", "flora", "ground_specs", "items", "map_icons",
    "meshes", "music", "particle_systems", "parties", "party_templates",
    "postfx", "scene_props", "scenes", "skills", "skins", "skyboxes",
    "sounds", "strings", "troops",
]
data = json.load(open(sys.argv[1], encoding="utf-8"))
if data != sorted(expected):
    print("[smoke] FAIL: --list --json mismatch: %r" % (data,), file=sys.stderr)
    sys.exit(1)
PY

# The fixture intentionally carries legacy Python 2 syntax (print statements,
# xrange) like the real TaleWorlds Module System sources.
grep -q '^print "' "$FIXTURES/Module_system/Flora_kinds.py"   || fail "Module_system fixture lost its legacy Python 2 print probe"

cp -r "$FIXTURES/Module_system" "$TMP_ROOT/Module_system"
step "ms_converter: --all on synthetic Module_system (legacy Python 2 sources)"
"$TOOLS_DIR/ms_converter" --all --source "$TMP_ROOT/Module_system" \
  --output "$TMP_ROOT/json" --json --quiet > "$TMP_ROOT/convert_result.json" 2> "$TMP_ROOT/convert.err" \
  || fail "ms_converter --all failed (exit nonzero)
$(cat "$TMP_ROOT/convert.err")
$(head -60 "$TMP_ROOT/convert_result.json")"

python3 - "$TMP_ROOT/convert_result.json" <<'PY' || exit 1
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
if (d.get("total"), d.get("success"), d.get("skipped"), d.get("errors")) != (20, 20, 0, 0):
    print("[smoke] FAIL: converter summary unexpected:", {k: d.get(k) for k in ("total", "success", "skipped", "errors")}, file=sys.stderr)
    sys.exit(1)
bad = [r for r in d.get("results", []) if r.get("status") != "success"]
if bad:
    print("[smoke] FAIL: non-success results:", bad[:3], file=sys.stderr)
    sys.exit(1)
PY

python3 "$COMPARE_SCRIPT" "$FIXTURES/ms_converter_baseline" "$TMP_ROOT/json" || fail "JSON baseline comparison failed"

# Source module directory must stay clean (no converter scripts or generated json left behind).
if find "$TMP_ROOT/Module_system" -maxdepth 1 \( -name 'convert_*.py' -o -name '*_full.json' -o -name '__pycache__' \) | grep -q .; then
  fail "ms_converter modified the source Module_system directory"
fi

step "ms_converter: single converter + --filename"
cp "$FIXTURES/Module_system/module_skills.py" "$TMP_ROOT/Module_system/custom_skills.py"
"$TOOLS_DIR/ms_converter" --converter skills --source "$TMP_ROOT/Module_system" \
  --filename custom_skills.py --output "$TMP_ROOT/single_json" --json --quiet \
  > "$TMP_ROOT/single_result.json" 2> "$TMP_ROOT/single.err" \
  || fail "ms_converter --converter skills failed: $(cat "$TMP_ROOT/single.err")"
[ -f "$TMP_ROOT/single_json/skills_full.json" ] || fail "custom --filename run did not produce skills_full.json"
cmp -s "$TMP_ROOT/single_json/skills_full.json" "$TMP_ROOT/json/skills_full.json" \
  || fail "custom --filename output differs from --all skills output"
step "ms_converter: PASS (20/20 success on legacy Python 2 sources, JSON matches Windows baseline)"

# ---------------------------------------------------------------------------
# 3) texconv: DDS mip fix, dimension fix, BC1/BC2/BC3 -> PNG (UMB-L13)
#    Argument forms match DDSProccesHelpers.cs and TerrainPalleteHelpers.cs.
# ---------------------------------------------------------------------------
step "texconv: DDS mipmap fix, dimension fix, PNG conversion"
mkdir -p "$TMP_ROOT/dds/mip_bc1" "$TMP_ROOT/dds/mip2_bc3" "$TMP_ROOT/dds/dim6x5_bc1" \
  "$TMP_ROOT/dds/convert_bc1" "$TMP_ROOT/dds/convert_bc2" "$TMP_ROOT/dds/normal_bc3" \
  "$TMP_ROOT/dds/uncompressed_bgra8" "$TMP_ROOT/dds/convert_bgra8" "$TMP_ROOT/dds/convert_l16"

"$TOOLS_DIR/texconv" -m 5 -keepcoverage 1.0 -y \
  -o "$TMP_ROOT/dds/mip_bc1" "$FIXTURES/dds/inputs/mip_bc1.dds" \
  >"$TMP_ROOT/dds/mip_bc1.log" 2>&1 || fail "texconv mip_bc1 failed: $(cat "$TMP_ROOT/dds/mip_bc1.log")"
"$TOOLS_DIR/texconv" -m 5 -keepcoverage 1.0 -y \
  -o "$TMP_ROOT/dds/mip2_bc3" "$FIXTURES/dds/inputs/mip2_bc3.dds" \
  >"$TMP_ROOT/dds/mip2_bc3.log" 2>&1 || fail "texconv mip2_bc3 failed: $(cat "$TMP_ROOT/dds/mip2_bc3.log")"
"$TOOLS_DIR/texconv" -w 8 -h 8 -keepcoverage 1.0 -y \
  -o "$TMP_ROOT/dds/dim6x5_bc1" "$FIXTURES/dds/inputs/dim6x5_bc1.dds" \
  >"$TMP_ROOT/dds/dim6x5_bc1.log" 2>&1 || fail "texconv dim6x5_bc1 failed: $(cat "$TMP_ROOT/dds/dim6x5_bc1.log")"
"$TOOLS_DIR/texconv" "$FIXTURES/dds/inputs/convert_bc1.dds" -ft png -srgb -y \
  -o "$TMP_ROOT/dds/convert_bc1" -nologo \
  >"$TMP_ROOT/dds/convert_bc1.log" 2>&1 || fail "texconv convert_bc1 failed: $(cat "$TMP_ROOT/dds/convert_bc1.log")"
"$TOOLS_DIR/texconv" "$FIXTURES/dds/inputs/convert_bc2.dds" -ft png -srgb -y \
  -o "$TMP_ROOT/dds/convert_bc2" -nologo \
  >"$TMP_ROOT/dds/convert_bc2.log" 2>&1 || fail "texconv convert_bc2 failed: $(cat "$TMP_ROOT/dds/convert_bc2.log")"
"$TOOLS_DIR/texconv" "$FIXTURES/dds/inputs/normal_bc3.dds" -ft png -srgb -y \
  -o "$TMP_ROOT/dds/normal_bc3" -nologo \
  >"$TMP_ROOT/dds/normal_bc3.log" 2>&1 || fail "texconv normal_bc3 failed: $(cat "$TMP_ROOT/dds/normal_bc3.log")"
# Legacy uncompressed B8G8R8A8 (real Warband UI icons use this format):
# mip regeneration must be byte-identical to the Wine baseline and PNG output works.
"$TOOLS_DIR/texconv" -m 4 -keepcoverage 1.0 -y \
  -o "$TMP_ROOT/dds/uncompressed_bgra8" "$FIXTURES/dds/inputs/uncompressed_bgra8.dds" \
  >"$TMP_ROOT/dds/uncompressed_bgra8.log" 2>&1 || fail "texconv uncompressed_bgra8 failed: $(cat "$TMP_ROOT/dds/uncompressed_bgra8.log")"
"$TOOLS_DIR/texconv" "$FIXTURES/dds/inputs/uncompressed_bgra8.dds" -ft png -srgb -y \
  -o "$TMP_ROOT/dds/convert_bgra8" -nologo \
  >"$TMP_ROOT/dds/convert_bgra8.log" 2>&1 || fail "texconv convert_bgra8 failed: $(cat "$TMP_ROOT/dds/convert_bgra8.log")"
# Legacy L16/R16 uncompressed DDS -> B8G8R8A8_UNORM (Unity-compatible) conversion.
"$TOOLS_DIR/texconv" "$FIXTURES/dds/inputs/uncompressed_l16.dds" -f B8G8R8A8_UNORM -y \
  -o "$TMP_ROOT/dds/convert_l16" \
  >"$TMP_ROOT/dds/convert_l16.log" 2>&1 || fail "texconv convert_l16 failed: $(cat "$TMP_ROOT/dds/convert_l16.log")"

python3 "$COMPARE_DDS_SCRIPT" "$FIXTURES/dds/baseline" "$TMP_ROOT/dds" \
  || fail "DDS output differs from Windows texconv baseline"

if "$TOOLS_DIR/texconv" -y -o "$TMP_ROOT/dds/bad" "$TMP_ROOT/does-not-exist.dds" \
  >"$TMP_ROOT/dds/bad.log" 2>&1; then
  fail "texconv returned exit code 0 for a missing input file"
fi
step "texconv: PASS (DDS byte-identical to Windows baseline, PNG pixels identical)"

# ---------------------------------------------------------------------------
# 4) brf_sync: info / export / import (UMB-L12)
# ---------------------------------------------------------------------------
step "brf_sync: info / export / import against Windows baseline"
BRF_BASE="$FIXTURES/brf/baseline"
BRF_SAMPLE="$BRF_BASE/imported/synthetic.brf"
mkdir -p "$TMP_ROOT/brf/info" "$TMP_ROOT/brf/export" "$TMP_ROOT/brf/imported" "$TMP_ROOT/brf/reimport"

"$TOOLS_DIR/brf_sync" info "$BRF_SAMPLE" "$TMP_ROOT/brf/info" \
  >"$TMP_ROOT/brf/info.log" 2>&1 || fail "brf_sync info failed: $(cat "$TMP_ROOT/brf/info.log")"
python3 "$COMPARE_BRF_SCRIPT" json "$BRF_BASE/info/data.json" "$TMP_ROOT/brf/info/data.json" \
  || fail "brf_sync info data.json differs from Windows baseline"

"$TOOLS_DIR/brf_sync" export "$BRF_SAMPLE" "$TMP_ROOT/brf/export" \
  >"$TMP_ROOT/brf/export.log" 2>&1 || fail "brf_sync export failed: $(cat "$TMP_ROOT/brf/export.log")"
python3 "$COMPARE_BRF_SCRIPT" tree "$BRF_BASE/export" "$TMP_ROOT/brf/export" \
  || fail "brf_sync export output differs from Windows baseline"

"$TOOLS_DIR/brf_sync" import "$FIXTURES/brf/source" "$TMP_ROOT/brf/imported/synthetic.brf" \
  >"$TMP_ROOT/brf/import.log" 2>&1 || fail "brf_sync import failed: $(cat "$TMP_ROOT/brf/import.log")"
cmp -s "$BRF_BASE/imported/synthetic.brf" "$TMP_ROOT/brf/imported/synthetic.brf" \
  || fail "brf_sync import output differs from Windows baseline byte stream"

"$TOOLS_DIR/brf_sync" import "$TMP_ROOT/brf/export" "$TMP_ROOT/brf/reimport/synthetic.brf" \
  >"$TMP_ROOT/brf/reimport.log" 2>&1 || fail "brf_sync re-import failed: $(cat "$TMP_ROOT/brf/reimport.log")"
cmp -s "$BRF_BASE/reimport/synthetic.brf" "$TMP_ROOT/brf/reimport/synthetic.brf" \
  || fail "brf_sync re-import output differs from Windows baseline byte stream"

if "$TOOLS_DIR/brf_sync" info "$TMP_ROOT/does-not-exist.brf" "$TMP_ROOT/brf/bad" \
  >"$TMP_ROOT/brf/bad.log" 2>&1; then
  fail "brf_sync returned exit code 0 for a missing input file"
fi
step "brf_sync: PASS (import BRF byte-identical, info/export match Windows baseline)"

# ---------------------------------------------------------------------------
# 5) TerrainGenerator: ExtractHashData + flora JSON (UMB-L14)
# ---------------------------------------------------------------------------
step "TerrainGenerator: terrain hash extract + flora JSON against Windows baseline"
TERRAINGEN_CASE="$FIXTURES/terraingen"
TERRAINGEN_HASH="0x00000000364c8a1e80014050000060680001093200003039"
mkdir -p "$TMP_ROOT/terraingen"
"$TOOLS_DIR/TerrainGenerator" "$TMP_ROOT/terraingen" "$TERRAINGEN_HASH" \
  --flora --flora-json --flora-db "$TERRAINGEN_CASE/flora_db.json" \
  >"$TMP_ROOT/terraingen.log" 2>&1 \
  || fail "TerrainGenerator failed (see log below)\n$(cat "$TMP_ROOT/terraingen.log")"

python3 "$COMPARE_TERRAINGEN_SCRIPT" "$TERRAINGEN_CASE/baseline_r3" "$TMP_ROOT/terraingen" \
  || fail "TerrainGenerator output differs from Windows baseline"

# Heightmap comparison must use numeric tolerance (real Native hashes show ~1e-5 drift).
cp -r "$TERRAINGEN_CASE/baseline_r3" "$TMP_ROOT/terraingen_tol"
python3 - "$TMP_ROOT/terraingen_tol/heightmap.txt" <<'PY'
import re, sys
path = sys.argv[1]
text = open(path, encoding='utf-8').read()
m = re.search(r'-?\d+\.\d+(?:[eE][-+]?\d+)?', text)
val = float(m.group(0))
open(path, 'w', encoding='utf-8').write(
    text[:m.start()] + format(val + 5e-6, '.6f') + text[m.end():])
PY
python3 "$COMPARE_TERRAINGEN_SCRIPT" "$TERRAINGEN_CASE/baseline_r3" "$TMP_ROOT/terraingen_tol" \
  >/dev/null || fail "compare_terraingen.py rejected a heightmap drift within tolerance"
python3 - "$TMP_ROOT/terraingen_tol/heightmap.txt" <<'PY'
import re, sys
path = sys.argv[1]
text = open(path, encoding='utf-8').read()
m = re.search(r'-?\d+\.\d+(?:[eE][-+]?\d+)?', text)
val = float(m.group(0))
open(path, 'w', encoding='utf-8').write(
    text[:m.start()] + format(val + 0.5, '.6f') + text[m.end():])
PY
if python3 "$COMPARE_TERRAINGEN_SCRIPT" "$TERRAINGEN_CASE/baseline_r3" "$TMP_ROOT/terraingen_tol" >/dev/null 2>&1; then
  fail "compare_terraingen.py accepted a heightmap drift outside tolerance"
fi

if "$TOOLS_DIR/TerrainGenerator" "$TMP_ROOT/does-not-exist/out" "$TERRAINGEN_HASH" --flora \
  >"$TMP_ROOT/terraingen_bad.log" 2>&1; then
  fail "TerrainGenerator returned exit code 0 for a missing output directory"
fi
step "TerrainGenerator: PASS (heightmap/normals/layers/flora match Windows baseline)"

echo "[smoke] PASS: SCO, ms_converter, texconv (DDS), brf_sync, TerrainGenerator native smoke + Windows baseline match"
exit 0
