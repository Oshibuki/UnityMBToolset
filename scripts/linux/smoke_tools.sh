#!/usr/bin/env bash
# Iteration 2 CLI smoke: native Linux SCO tools (UMB-L10) and ms_converter (UMB-L11).
# Uses only synthetic fixtures under tests/linux/fixtures; no Windows/Wine dependency.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TOOLS_DIR="$PROJECT_ROOT/Assets/MBEditor/ExternalTools/linux"
FIXTURES="$PROJECT_ROOT/tests/linux/fixtures"
COMPARE_SCRIPT="$SCRIPT_DIR/compare_ms_json.py"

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

for tool in mab_sco_unpack mab_sco_repack ms_converter; do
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

cp -r "$FIXTURES/Module_system" "$TMP_ROOT/Module_system"
step "ms_converter: --all on synthetic Module_system"
"$TOOLS_DIR/ms_converter" --all --source "$TMP_ROOT/Module_system" \
  --output "$TMP_ROOT/json" --json --quiet > "$TMP_ROOT/convert_result.json" 2>"$TMP_ROOT/convert.err" \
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
if find "$TMP_ROOT/Module_system" -maxdepth 1 \( -name 'convert_*.py' -o -name '*_full.json' \) | grep -q .; then
  fail "ms_converter modified the source Module_system directory"
fi

step "ms_converter: single converter + --filename"
cp "$FIXTURES/Module_system/module_skills.py" "$TMP_ROOT/Module_system/custom_skills.py"
"$TOOLS_DIR/ms_converter" --converter skills --source "$TMP_ROOT/Module_system" \
  --filename custom_skills.py --output "$TMP_ROOT/single_json" --json --quiet \
  > "$TMP_ROOT/single_result.json" 2>"$TMP_ROOT/single.err" \
  || fail "ms_converter --converter skills failed: $(cat "$TMP_ROOT/single.err")"
[ -f "$TMP_ROOT/single_json/skills_full.json" ] || fail "custom --filename run did not produce skills_full.json"
cmp -s "$TMP_ROOT/single_json/skills_full.json" "$TMP_ROOT/json/skills_full.json" \
  || fail "custom --filename output differs from --all skills output"
step "ms_converter: PASS (20/20 success, JSON matches Windows baseline)"

echo "[smoke] PASS: SCO native roundtrip + baseline, ms_converter 20/20 baseline match"
exit 0
