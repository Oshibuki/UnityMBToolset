# convert_flora.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Flora Converter - Full Data with Constant Resolution
Converts flora_kinds to JSON with flag decomposition and symbolic names
"""

import json
import sys
import io  # For Python 2.7 UTF-8 compatibility

# Import flora definitions with patched open() for Py3-style compatibility
try:
    # Monkeypatch open to create a safe import environment
    # Flora_kinds.py calls open(..., encoding='utf-8') which fails in Python 2.7
    # It also tries to write files on import, which we want to prevent.
    import builtins
    original_open = builtins.open
    
    class DummyFile(object):
        def write(self, s): pass
        def close(self): pass
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb): pass

    def safe_open(name, mode='r', buffering=-1, encoding=None, errors=None, newline=None, closefd=True):
        # Return a dummy file for any write operations to avoid side effects
        if 'w' in mode or 'a' in mode or '+' in mode:
            return DummyFile()
        # For reads, call original open (ignoring Py3 args like encoding)
        return original_open(name, mode, buffering)

    builtins.open = safe_open

    from Flora_kinds import fauna_kinds
    
except ImportError:
    print("ERROR: Cannot import Flora_kinds.py")
    print("This converter requires 'Flora_kinds.py' which is specific to some mods (like TLD).")
    print("If you are using a standard Native module system, flora definitions are not exposed in Python.")
    
    # List available files to help debugging
    import os
    print("\nFiles in current directory:")
    try:
        files = [f for f in os.listdir('.') if f.endswith('.py')]
        for f in sorted(files):
            print("  - " + f)
    except:
        print("  (Cannot list directory)")
        
    sys.exit(1)
finally:
    # Restore original open function immediately after import
    if 'original_open' in locals():
        builtins.open = original_open

# ============================================================================
# HELPER: UNICODE SAFETY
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
# PART 1: FLORA FLAG CONSTANTS (from Flora_kinds.py header)
# ============================================================================

# Density constants
density_bits = 32
fkf_density_mask = 0xFFFF

# Terrain condition flags
fkf_plain = 0x00000004
fkf_steppe = 0x00000008
fkf_snow = 0x00000010
fkf_desert = 0x00000020
fkf_plain_forest = 0x00000400
fkf_steppe_forest = 0x00000800
fkf_snow_forest = 0x00001000
fkf_desert_forest = 0x00002000
fkf_terrain_mask = 0x0000ffff

# Flora type flags
fkf_realtime_ligting = 0x00010000  # deprecated
fkf_point_up = 0x00020000
fkf_align_with_ground = 0x00040000
fkf_grass = 0x00080000
fkf_on_green_ground = 0x00100000
fkf_rock = 0x00200000
fkf_tree = 0x00400000
fkf_snowy = 0x00800000
fkf_guarantee = 0x01000000
fkf_speedtree = 0x02000000  # NOT FUNCTIONAL in Warband
fkf_has_colony_props = 0x04000000

# Constants for density extraction
dword = 0x8000000000000000
dword_mask = 0xffffffffffffffff

# ============================================================================
# PART 2: BUILD REVERSE LOOKUPS
# ============================================================================

def build_flora_flag_lookups():
    """Build name->value mappings for all flora flags"""
    
    terrain_flags = {
        fkf_plain: 'fkf_plain',
        fkf_steppe: 'fkf_steppe',
        fkf_snow: 'fkf_snow',
        fkf_desert: 'fkf_desert',
        fkf_plain_forest: 'fkf_plain_forest',
        fkf_steppe_forest: 'fkf_steppe_forest',
        fkf_snow_forest: 'fkf_snow_forest',
        fkf_desert_forest: 'fkf_desert_forest',
    }
    
    type_flags = {
        fkf_realtime_ligting: 'fkf_realtime_ligting',
        fkf_point_up: 'fkf_point_up',
        fkf_align_with_ground: 'fkf_align_with_ground',
        fkf_grass: 'fkf_grass',
        fkf_on_green_ground: 'fkf_on_green_ground',
        fkf_rock: 'fkf_rock',
        fkf_tree: 'fkf_tree',
        fkf_snowy: 'fkf_snowy',
        fkf_guarantee: 'fkf_guarantee',
        fkf_speedtree: 'fkf_speedtree',
        fkf_has_colony_props: 'fkf_has_colony_props',
    }
    
    return {
        'terrain': terrain_flags,
        'type': type_flags
    }

# ============================================================================
# PART 3: FLAG DECOMPOSITION
# ============================================================================

def extract_density(flags_value):
    """
    Extract density from the high bits of the flags value
    Density is stored in bits above density_bits (32)
    Returns the actual density value (0-65535)
    """
    # Shift right by density_bits to get the density portion
    density_portion = flags_value >> density_bits
    
    # Mask to get only the density value (16 bits)
    density_value = density_portion & fkf_density_mask
    
    return density_value


def decompose_bitwise_flags(flag_value, flag_dict):
    """Decompose bitwise flags into list of active flag names"""
    if flag_value == 0:
        return []
    
    active_flags = []
    sorted_flags = sorted(list(flag_dict.items()), key=lambda x: x[0])
    
    for bit_value, name in sorted_flags:
        if bit_value == 0:
            continue
        
        if (flag_value & bit_value) == bit_value:
            active_flags.append({
                'name': name,
                'value': bit_value,
                'hex': hex(bit_value)
            })
    
    return active_flags


def parse_flora_flags(flags_value, lookups):
    """
    Parse flora flags into terrain conditions, type flags, and density
    """
    result = {
        'raw_value': str(flags_value),
        'raw_hex': hex(flags_value & dword_mask)
    }
    
    # Extract density
    density_value = extract_density(flags_value)
    result['density'] = {
        'value': density_value,
        'description': 'Population density (higher = more flora instances)'
    }
    
    # Extract terrain flags (bits 0-15)
    terrain_bits = flags_value & fkf_terrain_mask
    if terrain_bits:
        result['terrain_conditions'] = decompose_bitwise_flags(terrain_bits, lookups['terrain'])
    
    # Extract type flags (bits 16+)
    type_bits = flags_value & ~fkf_terrain_mask
    # Remove density bits for type flag checking
    type_bits_only = type_bits & 0xFFFFFFFF
    
    if type_bits_only:
        result['type_flags'] = decompose_bitwise_flags(type_bits_only, lookups['type'])
    
    return result

# ============================================================================
# PART 4: MESH PARSING
# ============================================================================

def parse_mesh_entry(mesh_data, is_tree):
    """
    Parse a single mesh entry
    
    For regular flora: [mesh_name, collision_object]
    For trees: [mesh_name, collision_object, (alt_scene, alt_mesh)]
    """
    result = {}
    
    # Get mesh name (always present)
    if isinstance(mesh_data, (list, tuple)) and len(mesh_data) > 0:
        result['mesh_name'] = mesh_data[0]
    else:
        result['mesh_name'] = str(mesh_data)
    
    # Get collision object (field 1)
    if isinstance(mesh_data, (list, tuple)) and len(mesh_data) > 1:
        collision = mesh_data[1]
        result['collision_object'] = collision if collision != "0" else None
    
    # Get tree alternatives (field 2, only for trees)
    if is_tree and isinstance(mesh_data, (list, tuple)) and len(mesh_data) > 2:
        alt_data = mesh_data[2]
        if isinstance(alt_data, (list, tuple)) and len(alt_data) >= 2:
            result['tree_alternative'] = {
                'collision': alt_data[0] if alt_data[0] != "0" else None,
                'mesh': alt_data[1] if alt_data[1] != "0" else None,
                'note': 'Alternative representation for distant trees (NOT FUNCTIONAL in Warband)'
            }
    
    return result


def parse_meshes(meshes_list, is_tree):
    """Parse the complete meshes list for a flora kind"""
    result = []
    
    for mesh_data in meshes_list:
        parsed_mesh = parse_mesh_entry(mesh_data, is_tree)
        result.append(parsed_mesh)
    
    return result

# ============================================================================
# PART 5: MAIN CONVERSION
# ============================================================================

def convert_flora_to_json(flora_list, lookups):
    """Convert flora_kinds list to structured JSON format"""
    result = []
    
    for flora in flora_list:
        flora_dict = {}
        
        # Field 0: Flora ID
        flora_dict['id'] = flora[0]
        
        # Field 1: Flags (terrain conditions + type flags + density)
        if len(flora) > 1:
            flags_value = flora[1]
            flora_dict['flags'] = parse_flora_flags(flags_value, lookups)
            
            # Check if this is a tree
            is_tree = (flags_value & fkf_tree) == fkf_tree
            has_colony = (flags_value & fkf_has_colony_props) == fkf_has_colony_props
        else:
            is_tree = False
            has_colony = False
        
        # Field 2: Meshes
        if len(flora) > 2:
            flora_dict['meshes'] = parse_meshes(flora[2], is_tree)
            flora_dict['mesh_count'] = len(flora[2])
        
        # Field 3 & 4: Colony properties (optional, only if fkf_has_colony_props is set)
        if has_colony and len(flora) > 4:
            flora_dict['colony_properties'] = {
                'radius': flora[3],
                'threshold': flora[4],
                'description': 'Controls how flora clusters together'
            }
        
        result.append(flora_dict)
    
    return result


def categorize_flora(flora_list):
    """Organize flora by type for easier reference"""
    categories = {
        'grass': [],
        'trees': [],
        'rocks': [],
        'bushes': [],
        'flowers': [],
        'other': []
    }
    
    for flora in flora_list:
        flora_id = flora['id']
        flags = flora.get('flags', {})
        type_flags = flags.get('type_flags', [])
        
        # Check type flags
        has_tree = any(f['name'] == 'fkf_tree' for f in type_flags)
        has_grass = any(f['name'] == 'fkf_grass' for f in type_flags)
        has_rock = any(f['name'] == 'fkf_rock' for f in type_flags)
        
        # Categorize
        if has_tree:
            categories['trees'].append(flora)
        elif has_grass:
            categories['grass'].append(flora)
        elif has_rock:
            categories['rocks'].append(flora)
        elif 'bush' in flora_id:
            categories['bushes'].append(flora)
        elif 'flower' in flora_id or 'plant' in flora_id:
            categories['flowers'].append(flora)
        else:
            categories['other'].append(flora)
    
    return categories


def create_simple_reference(flora_list):
    """Create a simplified reference list with just IDs and types"""
    result = []
    
    for flora in flora_list:
        simple = {
            'id': flora['id'],
            'mesh_count': flora.get('mesh_count', 0),
        }
        
        # Add density
        flags = flora.get('flags', {})
        if 'density' in flags:
            simple['density'] = flags['density']['value']
        
        # Add primary type
        type_flags = flags.get('type_flags', [])
        types = []
        for flag_data in type_flags:
            flag_name = flag_data['name']
            if flag_name in ['fkf_tree', 'fkf_grass', 'fkf_rock']:
                types.append(flag_name.replace('fkf_', ''))
        
        if types:
            simple['type'] = types
        
        # Add terrain conditions
        terrain_flags = flags.get('terrain_conditions', [])
        if terrain_flags:
            simple['terrains'] = [t['name'].replace('fkf_', '') for t in terrain_flags]
        
        result.append(simple)
    
    return result

# ============================================================================
# PART 6: MAIN ROUTINE
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 70)
    print("Mount & Blade Flora Converter")
    print("Full Flora Data with Constant Resolution")
    print("=" * 70)
    
    try:
        # Build lookups
        print("\nBuilding flora flag lookups...")
        lookups = build_flora_flag_lookups()
        print("  - Found %d terrain condition flags" % len(lookups['terrain']))
        print("  - Found %d flora type flags" % len(lookups['type']))
        
        print("\nFound %d flora kinds to process" % len(fauna_kinds))
        
        # Convert to JSON
        print("\nConverting flora data to JSON...")
        json_flora = convert_flora_to_json(fauna_kinds, lookups)
        
        # Export full data
        print("Saving flora_full.json...")
        with io.open('flora_full.json', 'w', encoding='utf-8') as f:
            safe_data = ensure_unicode_recursive(json_flora)
            out_str = json.dumps(safe_data, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported flora_full.json")
        
        print("\n" + "=" * 70)
        print("Conversion complete!")
        print("=" * 70)
        print("\nFiles created:")
        print("  1. flora_full.json - Complete flora data with all flags decomposed")
        print("=" * 70)
        print("\nNOTE: Density values range from 0-65535")
        print("      Higher density = more instances on the map")
        print("      Tree alternatives are NOT FUNCTIONAL in Warband")
        print("=" * 70)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())