#!/usr/bin/env bash
# Build the Linux-native TerrainGenerator from native/terraingen/.
# Source: Swyter/warband-terraingen core (see native/terraingen/LINUX-PORT.md)
# plus locally reconstructed CLI/export/flora layers (see PROVENANCE.md).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SRC_DIR="$PROJECT_ROOT/native/terraingen"
OUT_PATH="${1:-$PROJECT_ROOT/Assets/MBEditor/ExternalTools/linux/TerrainGenerator}"

if ! command -v g++ >/dev/null 2>&1; then
  echo "[build_terraingen] ERROR: g++ not found" >&2
  exit 1
fi

TMP_BASE="${TMPDIR:-/tmp}"
BUILD_DIR="$(mktemp -d "$TMP_BASE/umb-terraingen-build.XXXXXX")"
trap 'rm -rf "$BUILD_DIR"' EXIT

g++ -O2 -std=c++17 \
  "$SRC_DIR/main.cpp" \
  "$SRC_DIR/Exporter.cpp" \
  "$SRC_DIR/FloraGenerator.cpp" \
  "$SRC_DIR/TerrainGenerator.cpp" \
  "$SRC_DIR/Perlin.cpp" \
  "$SRC_DIR/Utils.cpp" \
  "$SRC_DIR/Vector2.cpp" \
  "$SRC_DIR/Vector4.cpp" \
  -o "$BUILD_DIR/TerrainGenerator"

install -m 755 "$BUILD_DIR/TerrainGenerator" "$OUT_PATH"
echo "[build_terraingen] Installed $OUT_PATH"
