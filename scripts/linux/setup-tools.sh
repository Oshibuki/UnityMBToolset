#!/usr/bin/env bash
# UMB-L21 Linux tool setup / dependency check.
# - Ensures the native Linux tools under Assets/MBEditor/ExternalTools/linux are executable.
# - Checks Python 3 and native shared library dependencies.
# - Runs safe read-only tool probes.
# Usage:
#   bash scripts/linux/setup-tools.sh            # fix executable bits, then check
#   bash scripts/linux/setup-tools.sh --check    # verify only; never modifies files
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TOOLS_DIR="$PROJECT_ROOT/Assets/MBEditor/ExternalTools/linux"
CHECK_ONLY=0

for arg in "$@"; do
  case "$arg" in
    --check) CHECK_ONLY=1 ;;
    -h|--help)
      sed -n '1,10p' "${BASH_SOURCE[0]}" | sed 's/^# {0,1}//'
      exit 0
      ;;
    *) echo "[setup-tools] Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

FAIL=0
ok() { echo "[setup-tools] OK: $*"; }
warn() { echo "[setup-tools] WARN: $*"; }
fail() { echo "[setup-tools] FAIL: $*" >&2; FAIL=1; }

echo "[setup-tools] Project: $PROJECT_ROOT"
echo "[setup-tools] Tools:   $TOOLS_DIR"
if [ "$CHECK_ONLY" -eq 1 ]; then
  echo "[setup-tools] Mode:    check only (no files modified)"
else
  echo "[setup-tools] Mode:    setup (fix executable bits) + check"
fi

# 1) Python 3
if command -v python3 >/dev/null 2>&1; then
  PY_VERSION="$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:3])))' 2>/dev/null || echo unknown)"
  if python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>/dev/null; then
    ok "python3 $PY_VERSION"
  else
    fail "python3 >= 3.8 is required (found $PY_VERSION)"
  fi
else
  fail "python3 not found on PATH (required by ms_converter, mab_sco_unpack/repack)"
fi

for cmd in bash awk mktemp; do
  if command -v "$cmd" >/dev/null 2>&1; then
    ok "$cmd available"
  else
    fail "$cmd not found on PATH"
  fi
done

# 2) Required native Linux tools + executable bit
TOOLS=(texconv brf_sync ms_converter mab_sco_unpack mab_sco_repack TerrainGenerator)
for tool in "${TOOLS[@]}"; do
  tool_path="$TOOLS_DIR/$tool"
  if [ ! -f "$tool_path" ]; then
    fail "missing tool: $tool_path"
    continue
  fi

  if [ ! -x "$tool_path" ]; then
    if [ "$CHECK_ONLY" -eq 1 ]; then
      fail "tool is not executable (run scripts/linux/setup-tools.sh): $tool_path"
      continue
    fi
    if chmod +x "$tool_path"; then
      ok "chmod +x $tool"
    else
      fail "could not set executable bit: $tool_path"
      continue
    fi
  else
    ok "executable: $tool"
  fi
done

# 3) Shared library dependencies for compiled native tools
if command -v ldd >/dev/null 2>&1; then
  for bin in texconv brf_sync TerrainGenerator; do
    bin_path="$TOOLS_DIR/$bin"
    if [ -x "$bin_path" ]; then
      missing="$(ldd "$bin_path" 2>/dev/null | awk '/not found/ {print $1}' | tr '\n' ' ')"
      if [ -n "$missing" ]; then
        fail "$bin is missing shared libraries: $missing"
      else
        ok "$bin shared libraries resolved"
      fi
    fi
  done
else
  warn "ldd not available; skipped shared library dependency check"
fi

# 4) Python converter scripts shipped with ms_converter
CONVERTERS_DIR="$TOOLS_DIR/ms_converters"
if [ -d "$CONVERTERS_DIR" ]; then
  converter_count="$(find "$CONVERTERS_DIR" -maxdepth 1 -name 'convert_*.py' | wc -l | tr -d ' ')"
  if [ "$converter_count" -eq 20 ]; then
    ok "ms_converters has 20 converter scripts"
  else
    fail "ms_converters should contain 20 convert_*.py files (found $converter_count)"
  fi
  if [ -f "$CONVERTERS_DIR/_py2compat.py" ]; then
    ok "ms_converters has legacy Python 2 source compatibility helper"
  else
    fail "missing ms_converters/_py2compat.py (legacy Python 2 Module System support)"
  fi
else
  fail "missing ms_converters directory: $CONVERTERS_DIR"
fi

# 5) Safe functional probes
if [ -x "$TOOLS_DIR/brf_sync" ]; then
  brf_out="$("$TOOLS_DIR/brf_sync" --version 2>&1 || true)"
  if printf '%s' "$brf_out" | grep -q "BRF Synchronizer"; then
    ok "brf_sync --version: $(printf '%s' "$brf_out" | head -n 1)"
  else
    fail "brf_sync --version failed: $brf_out"
  fi
fi

if [ -x "$TOOLS_DIR/ms_converter" ]; then
  ms_out="$("$TOOLS_DIR/ms_converter" --list --json 2>&1 || true)"
  if printf '%s' "$ms_out" | python3 -c 'import json,sys; data=json.load(sys.stdin); sys.exit(0 if isinstance(data,list) and len(data)==20 else 1)' 2>/dev/null; then
    ok "ms_converter --list --json returns 20 converters"
  else
    fail "ms_converter --list --json failed: $ms_out"
  fi
fi

if [ -x "$TOOLS_DIR/texconv" ]; then
  if "$TOOLS_DIR/texconv" --help >/dev/null 2>&1; then
    ok "texconv --help"
  else
    fail "texconv --help failed"
  fi
fi

# 6) Unity editor availability (informational; tool setup can run on a machine without Unity)
PROJECT_VERSION=""
if [ -f "$PROJECT_ROOT/ProjectSettings/ProjectVersion.txt" ]; then
  PROJECT_VERSION="$(awk '/^m_EditorVersion:/ {print $2; exit}' "$PROJECT_ROOT/ProjectSettings/ProjectVersion.txt" 2>/dev/null || true)"
fi
UNITY_FOUND=""
for candidate in \
  "${UNITY_PATH:-}" \
  "${UNITY_EDITOR:-}" \
  "$HOME/Unity/Hub/Editor/$PROJECT_VERSION/Editor/Unity" \
  "/opt/Unity/Hub/Editor/$PROJECT_VERSION/Editor/Unity" \
  "/opt/unity/editors/$PROJECT_VERSION/Editor/Unity"; do
  if [ -n "$candidate" ] && [ -x "$candidate" ]; then
    UNITY_FOUND="$candidate"
    break
  fi
done
if [ -n "$UNITY_FOUND" ]; then
  ok "Unity $PROJECT_VERSION editor: $UNITY_FOUND"
else
  warn "Unity ${PROJECT_VERSION:-unknown} Linux Editor not found; install it from Unity Hub to run scripts/linux/verify.sh"
fi

if [ "$FAIL" -ne 0 ]; then
  echo "[setup-tools] FAILED: fix the issues above" >&2
  exit 1
fi

echo "[setup-tools] PASS: Linux native tools ready"
echo "[setup-tools] Next: bash scripts/linux/verify.sh   (compile + EditMode tests + smoke)"
exit 0
