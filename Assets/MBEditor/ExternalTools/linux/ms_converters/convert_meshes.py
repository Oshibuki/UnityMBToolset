# convert_meshes.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Meshes Converter
Converts module_meshes.py to JSON with transform decomposition
"""

import json
import sys
import os
import shutil
import io  # For Python 2.7 UTF-8 compatibility

# Resolve the MSJsonConverters root for the 'converted' output folder.
# Walk up from the script's location to find the project root (contains 'docs/').
def _find_project_root():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        if os.path.isdir(os.path.join(d, 'docs')):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.abspath(__file__))

_CONVERTED_DIR = os.path.join(_find_project_root(), 'converted')


# ============================================================================
# MESH FLAG CONSTANTS (from header_meshes.py)
# ============================================================================

render_order_plus_1 = 0x00000001


# ============================================================================
# PART 1: FLAG DECOMPOSITION
# ============================================================================

MESH_FLAGS = {
    render_order_plus_1: 'render_order_plus_1',
}


def decompose_bitwise_flags(flag_value, flag_dict):
    """Decompose bitwise flags into named constants"""
    if flag_value == 0:
        return []

    active_flags = []
    for bit_value, name in sorted(flag_dict.items()):
        if bit_value == 0:
            continue
        if (flag_value & bit_value) == bit_value:
            active_flags.append({
                'name': name,
                'value': bit_value,
                'hex': hex(bit_value)
            })

    return active_flags


# ============================================================================
# PART 2: UNICODE SAFETY (Python 2.7)
# ============================================================================

def ensure_unicode_recursive(obj):
    """Python 3 port: decode bytes, pass str through, recurse containers."""
    if isinstance(obj, bytes):
        try:
            return obj.decode('utf-8')
        except (UnicodeDecodeError, UnicodeEncodeError):
            return obj.decode('latin-1')
    elif isinstance(obj, str):
        return obj
    elif isinstance(obj, list):
        return [ensure_unicode_recursive(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(ensure_unicode_recursive(item) for item in obj)
    elif isinstance(obj, dict):
        return {ensure_unicode_recursive(k): ensure_unicode_recursive(v) for k, v in obj.items()}
    return obj

# ============================================================================
# PART 3: MAIN CONVERSION
# ============================================================================

def convert_meshes_to_json(meshes_list):
    """Convert meshes list to structured JSON format"""
    result = []

    for index, mesh in enumerate(meshes_list):
        mesh_dict = {}

        # Field 0: Mesh ID
        mesh_dict['id'] = mesh[0]
        mesh_dict['index'] = index

        # Field 1: Flags
        if len(mesh) > 1:
            flags_value = mesh[1]
            decomposed = decompose_bitwise_flags(flags_value, MESH_FLAGS)
            mesh_dict['flags'] = {
                'raw_value': flags_value,
                'hex': hex(flags_value),
                'decomposed': decomposed,
                'symbolic': '|'.join(
                    f['name'] for f in decomposed
                ) or '0'
            }

        # Field 2: Resource mesh name
        if len(mesh) > 2:
            mesh_dict['resource_name'] = mesh[2]

        # Fields 3-5: Translation (x, y, z)
        if len(mesh) > 5:
            tx, ty, tz = float(mesh[3]), float(mesh[4]), float(mesh[5])
            mesh_dict['translation'] = {
                'x': tx,
                'y': ty,
                'z': tz,
            }
            # Flag if this mesh has non-zero translation
            mesh_dict['has_translation'] = (tx != 0.0 or ty != 0.0 or tz != 0.0)

        # Fields 6-8: Rotation (x, y, z) in degrees
        if len(mesh) > 8:
            rx, ry, rz = float(mesh[6]), float(mesh[7]), float(mesh[8])
            mesh_dict['rotation'] = {
                'x': rx,
                'y': ry,
                'z': rz,
            }
            mesh_dict['has_rotation'] = (rx != 0.0 or ry != 0.0 or rz != 0.0)

        # Fields 9-11: Scale (x, y, z)
        if len(mesh) > 11:
            sx, sy, sz = float(mesh[9]), float(mesh[10]), float(mesh[11])
            mesh_dict['scale'] = {
                'x': sx,
                'y': sy,
                'z': sz,
            }
            # Check for uniform vs non-uniform scale
            if sx == sy == sz:
                mesh_dict['uniform_scale'] = sx
            mesh_dict['has_custom_scale'] = not (sx == 1.0 and sy == 1.0 and sz == 1.0)

        # Convenience: flag if ID differs from resource name (aliased mesh)
        if len(mesh) > 2:
            mesh_dict['is_aliased'] = (mesh[0] != mesh[2])

        result.append(mesh_dict)

    return result


# ============================================================================
# PART 4: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Meshes Converter")
    print("=" * 60)

    try:
        # Import meshes
        print("\nImporting meshes...")

        try:
            from module_meshes import meshes
        except ImportError:
            print("ERROR: Cannot find module_meshes.py in the current directory")
            print("Make sure you run this from the Module System directory")
            return 1

        print("Found %d meshes to process" % len(meshes))

        # Convert to JSON
        print("\nConverting meshes to JSON...")
        json_meshes = convert_meshes_to_json(meshes)
        json_meshes = ensure_unicode_recursive(json_meshes)

        # Save full data
        print("Saving meshes_full.json...")
        with io.open('meshes_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_meshes, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d meshes" % len(json_meshes))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'meshes_full.json')
        shutil.copy2('meshes_full.json', dest)
        print("  COPIED:  %s" % dest)

        # Print summary statistics
        aliased = sum(1 for m in json_meshes if m.get('is_aliased'))
        transformed = sum(1 for m in json_meshes
                          if m.get('has_translation') or m.get('has_rotation') or m.get('has_custom_scale'))
        flagged = sum(1 for m in json_meshes
                      if m.get('flags', {}).get('raw_value', 0) != 0)

        print("\nMesh summary:")
        print("  - Total meshes: %d" % len(json_meshes))
        print("  - Aliased (id != resource): %d" % aliased)
        print("  - With transforms: %d" % transformed)
        print("  - With flags: %d" % flagged)

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - meshes_full.json")
        print("  - converted/meshes_full.json")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
