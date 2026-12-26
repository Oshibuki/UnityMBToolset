#!/usr/bin/env bash
# Build the Linux-native brf_sync from the vendored OpenBRF-derived source.
# Source: native/brf_sync/ (pinned upstream + local uninitialized-flags patch).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SRC_DIR="$PROJECT_ROOT/native/brf_sync"
OUT_PATH="${1:-$PROJECT_ROOT/Assets/MBEditor/ExternalTools/linux/brf_sync}"

if ! command -v cmake >/dev/null 2>&1; then
  echo "[build_brf_sync] ERROR: cmake not found" >&2
  exit 1
fi
if ! command -v g++ >/dev/null 2>&1; then
  echo "[build_brf_sync] ERROR: g++ not found" >&2
  exit 1
fi

TMP_BASE="${TMPDIR:-/tmp}"
BUILD_DIR="$(mktemp -d "$TMP_BASE/umb-brfsync-build.XXXXXX")"
trap 'rm -rf "$BUILD_DIR"' EXIT

cmake -S "$SRC_DIR" -B "$BUILD_DIR" -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD_DIR" -j"$(nproc 2>/dev/null || echo 2)"

install -m 755 "$BUILD_DIR/Release/brf_sync" "$OUT_PATH"
echo "[build_brf_sync] Installed $OUT_PATH"
