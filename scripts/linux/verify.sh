#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
UNITY_VERSION="6000.4.0f1"
UNITY_REVISION="8cf496087c8f"

find_unity() {
  local candidates=()
  if [ -n "${UNITY_PATH:-}" ]; then candidates+=("${UNITY_PATH}"); fi
  if [ -n "${UNITY_EDITOR:-}" ]; then candidates+=("${UNITY_EDITOR}"); fi
  candidates+=(
    "$HOME/Unity/Hub/Editor/${UNITY_VERSION}/Editor/Unity"
    "/opt/Unity/Hub/Editor/${UNITY_VERSION}/Editor/Unity"
    "/opt/unity/editors/${UNITY_VERSION}/Editor/Unity"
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

if [ ! -f "$PROJECT_ROOT/ProjectSettings/ProjectVersion.txt" ]; then
  echo "[verify] ERROR: ProjectSettings/ProjectVersion.txt not found under $PROJECT_ROOT" >&2
  exit 1
fi

UNITY="$(find_unity || true)"
if [ -z "$UNITY" ]; then
  cat >&2 <<EOF
[verify] ERROR: Unity $UNITY_VERSION Linux Editor (revision $UNITY_REVISION) not found.
[verify] Checked:
[verify]   \$UNITY_PATH and \$UNITY_EDITOR (if set)
[verify]   $HOME/Unity/Hub/Editor/$UNITY_VERSION/Editor/Unity
[verify]   /opt/Unity/Hub/Editor/$UNITY_VERSION/Editor/Unity
[verify]   /opt/unity/editors/$UNITY_VERSION/Editor/Unity
[verify] Install Unity $UNITY_VERSION Linux Editor and activate a license (Unity Hub), then rerun:
[verify]   bash scripts/linux/verify.sh
[verify] or: UNITY_PATH=/path/to/Editor/Unity bash scripts/linux/verify.sh
EOF
  exit 2
fi

cd "$PROJECT_ROOT" || exit 1
mkdir -p "$PROJECT_ROOT/Logs" "$PROJECT_ROOT/TestResults"

echo "[verify] Unity:   $UNITY"
echo "[verify] Project: $PROJECT_ROOT"
echo "[verify] Step 1/2: batchmode compile (Logs/linux-compile.log)"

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

echo "[verify] Step 2/2: EditMode tests (Logs/linux-tests.log, TestResults/editmode.xml)"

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

if ! grep -q 'failed="0"' "$PROJECT_ROOT/TestResults/editmode.xml"; then
  echo "[verify] ERROR: EditMode tests failed. See TestResults/editmode.xml" >&2
  exit 6
fi

if [ "$test_status" -ne 0 ]; then
  echo "[verify] ERROR: Unity test run exited with $test_status despite failed=\"0\". Check Logs/linux-tests.log" >&2
  exit 7
fi

echo "[verify] PASS: compile 0 errors, EditMode tests failed=\"0\""
echo "[verify] Logs: Logs/linux-compile.log Logs/linux-tests.log"
echo "[verify] Results: TestResults/editmode.xml"
exit 0
