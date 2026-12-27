#!/usr/bin/env bash
# Build the Linux-native texconv subset (native/texconv/main.cpp) against
# DirectXTex (MIT) at the pinned oct2024 commit that matches the Windows
# texconv.exe baseline (FileVersion 2024.10.29.1).
#
# Build-time only: clones pinned upstream repositories into a temp directory.
# Runtime tool has no Wine/Windows dependency.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SRC_MAIN="$PROJECT_ROOT/native/texconv/main.cpp"
SAL_H="$PROJECT_ROOT/native/texconv/third_party/sal.h"
OUT_PATH="${1:-$PROJECT_ROOT/Assets/MBEditor/ExternalTools/linux/texconv}"

DIRECTXTEX_COMMIT="9260384a375e0b39e7b22c8c67fd0d060f0c948a"   # tag oct2024
DIRECTXMATH_COMMIT="d9639569f69b0c3557ccfeeccca0c84f251555ab"
DIRECTXHEADERS_COMMIT="364a2f4446b845e2046b3121a5d315e9e4e12f78"

for tool in git cmake g++ make; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "[build_texconv] ERROR: $tool not found" >&2
    exit 1
  fi
done

TMP_BASE="${TMPDIR:-/tmp}"
WORK_DIR="$(mktemp -d "$TMP_BASE/umb-texconv-build.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT

clone_pinned() {
  local url="$1" commit="$2" dest="$3"
  mkdir -p "$dest"
  git -C "$dest" init -q
  git -C "$dest" remote add origin "$url"
  git -C "$dest" fetch -q --depth 1 origin "$commit"
  git -C "$dest" checkout -q FETCH_HEAD
}

echo "[build_texconv] Fetching pinned DirectXMath / DirectX-Headers / DirectXTex..."
clone_pinned "https://github.com/microsoft/DirectXMath.git" "$DIRECTXMATH_COMMIT" "$WORK_DIR/DirectXMath"
clone_pinned "https://github.com/microsoft/DirectX-Headers.git" "$DIRECTXHEADERS_COMMIT" "$WORK_DIR/DirectX-Headers"
clone_pinned "https://github.com/microsoft/DirectXTex.git" "$DIRECTXTEX_COMMIT" "$WORK_DIR/DirectXTex"

DEPS="$WORK_DIR/deps"
mkdir -p "$DEPS/include" "$DEPS/lib"
cp "$SAL_H" "$DEPS/include/sal.h"

cmake -S "$WORK_DIR/DirectXMath" -B "$WORK_DIR/build-math" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$DEPS" -DBUILD_TESTING=OFF -DDIRECTXMATH_BUILD_TEST=OFF >/dev/null
cmake --build "$WORK_DIR/build-math" -j"$(nproc 2>/dev/null || echo 2)" >/dev/null
cmake --install "$WORK_DIR/build-math" >/dev/null

cmake -S "$WORK_DIR/DirectX-Headers" -B "$WORK_DIR/build-headers" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$DEPS" -DBUILD_TESTING=OFF >/dev/null
cmake --build "$WORK_DIR/build-headers" -j"$(nproc 2>/dev/null || echo 2)" >/dev/null
cmake --install "$WORK_DIR/build-headers" >/dev/null

echo "[build_texconv] Building DirectXTex library for Linux (no OpenMP)..."
cmake -S "$WORK_DIR/DirectXTex" -B "$WORK_DIR/build-dxtex" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_PREFIX_PATH="$DEPS" \
  -DBUILD_TOOLS=OFF -DBUILD_SAMPLE=OFF -DBUILD_DX11=OFF -DBUILD_DX12=OFF -DBC_USE_OPENMP=OFF >/dev/null
cmake --build "$WORK_DIR/build-dxtex" -j"$(nproc 2>/dev/null || echo 2)" >/dev/null

echo "[build_texconv] Compiling texconv CLI..."
STATIC_PNG=""
for dir in /usr/lib/x86_64-linux-gnu /usr/lib64 /usr/lib; do
  if [ -f "$dir/libpng16.a" ] && [ -f "$dir/libz.a" ]; then
    STATIC_PNG="$dir/libpng16.a $dir/libz.a"
    break
  fi
done

PNG_FLAGS=""
if [ -z "$STATIC_PNG" ]; then
  if ! command -v pkg-config >/dev/null 2>&1 || ! pkg-config --exists libpng; then
    echo "[build_texconv] ERROR: libpng development files not found" >&2
    exit 1
  fi
  PNG_FLAGS="$(pkg-config --cflags --libs libpng) -lz"
fi

# shellcheck disable=SC2086
g++ -std=c++17 -O2 -w \
  -I"$WORK_DIR/DirectXTex/DirectXTex" -I"$WORK_DIR/DirectXTex" \
  -I"$DEPS/include" -I"$DEPS/include/wsl/stubs" \
  "$SRC_MAIN" \
  -o "$WORK_DIR/texconv" \
  "$WORK_DIR/build-dxtex/lib/libDirectXTex.a" \
  $STATIC_PNG $PNG_FLAGS -lm -lpthread

install -m 755 "$WORK_DIR/texconv" "$OUT_PATH"
echo "[build_texconv] Installed $OUT_PATH"
