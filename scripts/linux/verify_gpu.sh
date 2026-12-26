#!/usr/bin/env bash
# UMB-L23 GPU / shader verification on Linux.
# Runs Unity WITHOUT -nographics (under Xvfb + Mesa software GL when no display is used)
# and executes MBGraphicsVerification.RunBatch: built-in pipeline shader compile check,
# HatchlingErosion compute dispatch on a synthetic heightmap and TintComposite compute dispatch.
# Writes Logs/gpu-verification.json and Logs/linux-gpu.log.
# Not part of the headless verify.sh because -nographics cannot compile/execute shaders or compute.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
FALLBACK_UNITY_VERSION="6000.6.12f1"
FALLBACK_UNITY_REVISION="ab2f669eaf9f"

if [ ! -f "$PROJECT_ROOT/ProjectSettings/ProjectVersion.txt" ]; then
  echo "[verify-gpu] ERROR: ProjectSettings/ProjectVersion.txt not found under $PROJECT_ROOT" >&2
  exit 1
fi

PROJECT_UNITY_VERSION="$(awk '/^m_EditorVersion:/ {print $2; exit}' "$PROJECT_ROOT/ProjectSettings/ProjectVersion.txt" 2>/dev/null || true)"

find_unity() {
  local candidates=()
  if [ -n "${UNITY_PATH:-}" ]; then candidates+=("${UNITY_PATH}"); fi
  if [ -n "${UNITY_EDITOR:-}" ]; then candidates+=("${UNITY_EDITOR}"); fi
  if [ -n "$PROJECT_UNITY_VERSION" ]; then
    candidates+=(
      "$HOME/Unity/Hub/Editor/${PROJECT_UNITY_VERSION}/Editor/Unity"
      "/opt/Unity/Hub/Editor/${PROJECT_UNITY_VERSION}/Editor/Unity"
      "/opt/unity/editors/${PROJECT_UNITY_VERSION}/Editor/Unity"
    )
  fi
  candidates+=(
    "$HOME/Unity/Hub/Editor/${FALLBACK_UNITY_VERSION}/Editor/Unity"
    "/opt/Unity/Hub/Editor/${FALLBACK_UNITY_VERSION}/Editor/Unity"
  )
  local candidate
  for candidate in "${candidates[@]}"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

UNITY="$(find_unity || true)"
if [ -z "$UNITY" ]; then
  echo "[verify-gpu] ERROR: Unity Linux Editor not found (project version: ${PROJECT_UNITY_VERSION:-unknown}). Set UNITY_PATH." >&2
  exit 2
fi

cd "$PROJECT_ROOT" || exit 1
mkdir -p "$PROJECT_ROOT/Logs"
rm -f "$PROJECT_ROOT/Logs/gpu-verification.json"

RUN_PREFIX=()
if [ "${MB_USE_EXISTING_DISPLAY:-0}" != "1" ]; then
  if ! command -v xvfb-run >/dev/null 2>&1; then
    echo "[verify-gpu] ERROR: xvfb-run not found (install xvfb) or set MB_USE_EXISTING_DISPLAY=1 with an active display." >&2
    exit 3
  fi
  RUN_PREFIX=(xvfb-run -a -s "-screen 0 1280x1024x24")
fi

# Force Mesa software rasterizer by default so the check is reproducible on machines without a physical GPU.
if [ "${MB_GPU_USE_HARDWARE:-0}" != "1" ]; then
  export LIBGL_ALWAYS_SOFTWARE=1
  export GALLIUM_DRIVER="${GALLIUM_DRIVER:-llvmpipe}"
fi

echo "[verify-gpu] Unity:   $UNITY"
echo "[verify-gpu] Project: $PROJECT_ROOT"
echo "[verify-gpu] Mode:    non-nographics, ${LIBGL_ALWAYS_SOFTWARE:+software GL} ${RUN_PREFIX[0]:-existing display}"
echo "[verify-gpu] Log:     Logs/linux-gpu.log"

"${RUN_PREFIX[@]}" "$UNITY" -batchmode -force-glcore \
  -projectPath "$PROJECT_ROOT" \
  -executeMethod MBGraphicsVerification.RunBatch \
  -logFile "$PROJECT_ROOT/Logs/linux-gpu.log"
status=$?

if [ ! -f "$PROJECT_ROOT/Logs/gpu-verification.json" ]; then
  echo "[verify-gpu] ERROR: report was not produced (Unity exit $status). See Logs/linux-gpu.log" >&2
  exit 4
fi

python3 - "$PROJECT_ROOT/Logs/gpu-verification.json" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    report = json.load(f)
print("[verify-gpu] Device: %s | %s | compute=%s" % (
    report.get("graphicsDeviceType"), report.get("graphicsDeviceName"),
    report.get("supportsComputeShaders")))
for check in report.get("checks", []):
    print("[verify-gpu] %s %s: %s" % (
        "PASS" if check.get("passed") else "FAIL", check.get("name"), check.get("detail")))
sys.exit(0 if report.get("passed") else 1)
PY
report_status=$?

if [ "$status" -ne 0 ] || [ "$report_status" -ne 0 ]; then
  echo "[verify-gpu] FAIL: see Logs/gpu-verification.json and Logs/linux-gpu.log" >&2
  exit 5
fi

echo "[verify-gpu] PASS: shaders compiled, compute shaders dispatched"
exit 0
