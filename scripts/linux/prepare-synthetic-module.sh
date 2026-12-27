#!/usr/bin/env bash
# Builds a synthetic minimal Warband-like directory for manual desktop GUI acceptance
# (UMB-L15 / UMB-L23). Uses only synthetic fixtures under tests/linux/fixtures; no game assets.
# Usage: bash scripts/linux/prepare-synthetic-module.sh <output-warband-dir>
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
FIXTURES="$PROJECT_ROOT/tests/linux/fixtures"

if [ $# -lt 1 ] || [ -z "${1:-}" ]; then
  echo "Usage: bash scripts/linux/prepare-synthetic-module.sh <output-warband-dir>" >&2
  exit 2
fi

DEST="$1"
if [ -e "$DEST" ] && [ -n "$(ls -A "$DEST" 2>/dev/null || true)" ]; then
  echo "[prepare-synthetic] ERROR: destination exists and is not empty: $DEST" >&2
  exit 3
fi

MODULE="SyntheticLinuxModule"
mkdir -p "$DEST/Textures" "$DEST/CommonRes" "$DEST/Modules/Native/Module_system" "$DEST/Modules/$MODULE/Module_system" \
         "$DEST/Modules/$MODULE/Resource" "$DEST/Modules/$MODULE/Textures"

: > "$DEST/mb_warband_linux"

# Synthetic Native module layout (CommonRes + Textures + module.ini + Module_system).
cp -R "$FIXTURES/Module_system/." "$DEST/Modules/Native/Module_system/"
cp -R "$FIXTURES/Module_system/." "$DEST/Modules/$MODULE/Module_system/"
cat > "$DEST/Modules/Native/module.ini" <<'INI'
# Synthetic Native module.ini (no copyrighted content)
module_name = Native
module_version = 1
compatible_with_warband = 1
load_resource = synthetic
INI
cp "$FIXTURES/module_e2e/module.ini" "$DEST/Modules/$MODULE/module.ini"

cp "$FIXTURES/brf/baseline/imported/synthetic.brf" "$DEST/CommonRes/synthetic.brf"
cp "$FIXTURES/brf/baseline/imported/synthetic.brf" "$DEST/Modules/$MODULE/Resource/synthetic.brf"
cp "$FIXTURES/dds/inputs/convert_bc1.dds" "$DEST/Textures/tex_diffuse.dds"
cp "$FIXTURES/dds/inputs/normal_bc3.dds" "$DEST/Textures/tex_normal.dds"
cp "$FIXTURES/dds/inputs/convert_bc1.dds" "$DEST/Modules/$MODULE/Textures/tex_diffuse.dds"
cp "$FIXTURES/dds/inputs/normal_bc3.dds" "$DEST/Modules/$MODULE/Textures/tex_normal.dds"

echo "[prepare-synthetic] Synthetic Warband directory created: $DEST"
echo "[prepare-synthetic] Modules: Native, $MODULE"
echo "[prepare-synthetic] ModuleSystem paths:"
echo "[prepare-synthetic]   $DEST/Modules/Native/Module_system"
echo "[prepare-synthetic]   $DEST/Modules/$MODULE/Module_system"
echo "[prepare-synthetic] See docs/linux/desktop-gui-acceptance.md for the GUI acceptance steps."
