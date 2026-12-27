#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
FALLBACK_UNITY_VERSION="6000.6.12f1"
FALLBACK_UNITY_REVISION="ab2f669eaf9f"

if [ ! -f "$PROJECT_ROOT/ProjectSettings/ProjectVersion.txt" ]; then
  echo "[verify] ERROR: ProjectSettings/ProjectVersion.txt not found under $PROJECT_ROOT" >&2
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
    "/opt/unity/editors/${FALLBACK_UNITY_VERSION}/Editor/Unity"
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
  cat >&2 <<EOF
[verify] ERROR: Unity Linux Editor not found (project version: ${PROJECT_UNITY_VERSION:-unknown}, fallback: $FALLBACK_UNITY_VERSION / $FALLBACK_UNITY_REVISION).
[verify] Checked:
[verify]   \$UNITY_PATH and \$UNITY_EDITOR (if set)
[verify]   $HOME/Unity/Hub/Editor/${PROJECT_UNITY_VERSION:-<project-version>}/Editor/Unity
[verify]   /opt/Unity/Hub/Editor/${PROJECT_UNITY_VERSION:-<project-version>}/Editor/Unity
[verify]   /opt/unity/editors/${PROJECT_UNITY_VERSION:-<project-version>}/Editor/Unity
[verify]   $HOME/Unity/Hub/Editor/$FALLBACK_UNITY_VERSION/Editor/Unity (fallback)
[verify] Install the matching Unity Linux Editor and activate a license (Unity Hub), then rerun:
[verify]   bash scripts/linux/verify.sh
[verify] or: UNITY_PATH=/path/to/Editor/Unity bash scripts/linux/verify.sh
EOF
  exit 2
fi

cd "$PROJECT_ROOT" || exit 1
mkdir -p "$PROJECT_ROOT/Logs" "$PROJECT_ROOT/TestResults"

echo "[verify] Unity:   $UNITY"
echo "[verify] Project: $PROJECT_ROOT"
echo "[verify] Project Version: ${PROJECT_UNITY_VERSION:-unknown}"
echo "[verify] Step 1/4: Linux tool setup check + release checks (Logs/linux-release.log)"

release_check_status=0
{
  echo "===== scripts/linux/setup-tools.sh --check ====="
  bash "$PROJECT_ROOT/scripts/linux/setup-tools.sh" --check
  setup_status=$?
  echo "setup-tools exit=$setup_status"
  echo "===== scripts/linux/check_release.py ====="
  python3 "$PROJECT_ROOT/scripts/linux/check_release.py"
  release_status=$?
  echo "check_release exit=$release_status"
  if [ "$setup_status" -ne 0 ] || [ "$release_status" -ne 0 ]; then
    release_check_status=1
  fi
} >"$PROJECT_ROOT/Logs/linux-release.log" 2>&1

if [ "$release_check_status" -ne 0 ]; then
  cat "$PROJECT_ROOT/Logs/linux-release.log" >&2
  echo "[verify] ERROR: Linux setup/release checks failed. See Logs/linux-release.log" >&2
  exit 9
fi

echo "[verify] Release checks OK"

echo "[verify] Step 2/4: Linux tool smoke (Logs/linux-smoke.log)"

if ! bash "$PROJECT_ROOT/scripts/linux/smoke_tools.sh" >"$PROJECT_ROOT/Logs/linux-smoke.log" 2>&1; then
  cat "$PROJECT_ROOT/Logs/linux-smoke.log" >&2
  echo "[verify] ERROR: Linux tool smoke failed. See Logs/linux-smoke.log" >&2
  exit 8
fi

echo "[verify] Smoke OK"

echo "[verify] Step 3/4: batchmode compile (Logs/linux-compile.log)"

"$UNITY" -batchmode -nographics -quit \
  -projectPath "$PROJECT_ROOT" \
  -logFile "$PROJECT_ROOT/Logs/linux-compile.log"
compile_status=$?

if [ "$compile_status" -ne 0 ]; then
  echo "[verify] ERROR: Unity compile exited with $compile_status. See Logs/linux-compile.log" >&2
  exit 3
fi

if grep -nE "error CS|Scripts have compiler errors" "$PROJECT_ROOT/Logs/linux-compile.log" >&2; then
  echo "[verify] ERROR: compiler errors found in Logs/linux-compile.log" >&2
  exit 4
fi

echo "[verify] Compile OK"

echo "[verify] Step 4/4: EditMode tests (Logs/linux-tests.log, TestResults/editmode.xml)"

"$UNITY" -batchmode -nographics \
  -projectPath "$PROJECT_ROOT" \
  -runTests -testPlatform EditMode \
  -testResults "$PROJECT_ROOT/TestResults/editmode.xml" \
  -logFile "$PROJECT_ROOT/Logs/linux-tests.log"
test_status=$?

if [ ! -f "$PROJECT_ROOT/TestResults/editmode.xml" ]; then
  echo "[verify] ERROR: Test result XML was not produced (Unity exit $test_status). See Logs/linux-tests.log" >&2
  exit 5
fi

test_run_tag="$(grep -m1 -o '<test-run[^>]*>' "$PROJECT_ROOT/TestResults/editmode.xml" || true)"
if ! printf '%s' "$test_run_tag" | grep -q 'failed="0"'; then
  echo "[verify] ERROR: EditMode tests failed: ${test_run_tag:-unable to parse test-run summary}" >&2
  exit 6
fi

if [ "$test_status" -ne 0 ]; then
  echo "[verify] ERROR: Unity test run exited with $test_status despite failed=\"0\". Check Logs/linux-tests.log" >&2
  exit 7
fi

echo "[verify] PASS: release checks OK, smoke OK, compile 0 errors, EditMode tests failed=\"0\""
echo "[verify] Logs: Logs/linux-release.log Logs/linux-smoke.log Logs/linux-compile.log Logs/linux-tests.log"
echo "[verify] Results: TestResults/editmode.xml"
echo "[verify] GPU/shader checks (separate, non-nographics): bash scripts/linux/verify_gpu.sh"
exit 0
