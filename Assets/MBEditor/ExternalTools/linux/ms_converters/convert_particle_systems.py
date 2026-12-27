# convert_particle_systems.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Particle Systems Converter
Converts particle systems to JSON with full constant resolution
"""

import json
import sys
import re
import io  # For Python 2.7 UTF-8 compatibility

# Import all the constant definitions
from header_particle_systems import *


# ============================================================================
# PART 1: BUILD REVERSE LOOKUPS
# ============================================================================

def build_reverse_lookups():
    """Create name->value mappings for all particle system constants"""
    
    lookups = {
        'psys_flags': {},          # psf_* flags
        'billboard_modes': {},     # psf_billboard_* (mutually exclusive in bits 8-11)
    }
    
    # Billboard mode mask (bits 8-11, values 0x100, 0x200, 0x300, 0x400)
    billboard_mask = 0x00000F00
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        if not name.startswith('psf_'):
            continue
        
        # Billboard/orientation modes (mutually exclusive in bits 8-11)
        if name in ('psf_billboard_2d', 'psf_billboard_3d', 'psf_billboard_drop', 'psf_turn_to_velocity'):
            lookups['billboard_modes'][value] = name
        
        # All other bitwise flags
        else:
            lookups['psys_flags'][value] = name
    
    return lookups


# ============================================================================
# PART 2: FLAGS DECOMPOSITION
# ============================================================================

# Billboard mode mask (bits 8-11)
BILLBOARD_MASK = 0x00000F00

def extract_billboard_mode(flags_value):
    """Extract the billboard/orientation mode from bits 8-11 (mutually exclusive)"""
    return flags_value & BILLBOARD_MASK


def decompose_bitwise_flags(flag_value, flag_dict):
    """Generic function to decompose ANY bitwise flags"""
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


def parse_key(key_tuple):
    """Parse a (time, magnitude) key tuple"""
    if not key_tuple or len(key_tuple) < 2:
        return {'time': 0.0, 'magnitude': 0.0}
    
    return {
        'time': float(key_tuple[0]),
        'magnitude': float(key_tuple[1])
    }


def parse_vector3(vec_tuple):
    """Parse a (x, y, z) vector tuple"""
    if not vec_tuple or len(vec_tuple) < 3:
        return {'x': 0.0, 'y': 0.0, 'z': 0.0}
    
    return {
        'x': float(vec_tuple[0]),
        'y': float(vec_tuple[1]),
        'z': float(vec_tuple[2])
    }


# ============================================================================
# PART 3: PYTHON-TO-JSON CONVERTER
# ============================================================================

def convert_particle_systems_to_json(psys_list, lookups, include_decomposed_flags=True):
    """Convert particle systems list to structured JSON format"""
    result = []
    
    for psys in psys_list:
        psys_dict = {}
        
        # Field 0: Particle System ID
        psys_dict['id'] = psys[0]
        
        # Field 1: Flags
        if len(psys) > 1:
            flags_value = psys[1]
            
            # Extract billboard mode (bits 8-11, mutually exclusive)
            billboard_value = extract_billboard_mode(flags_value)
            billboard_name = lookups['billboard_modes'].get(billboard_value, 'none' if billboard_value == 0 else 'unknown')
            
            psys_dict['billboard_mode'] = {
                'value': billboard_value,
                'hex': hex(billboard_value),
                'name': billboard_name
            }
            
            # Extract remaining bitwise flags (everything except billboard bits)
            other_flags = flags_value & ~BILLBOARD_MASK
            
            psys_dict['flags'] = {
                'raw_flags_value': flags_value,
                'raw_flags_hex': hex(flags_value),
                'flag_bits_only_hex': hex(other_flags),
            }
            
            if include_decomposed_flags and other_flags > 0:
                decomposed = decompose_bitwise_flags(other_flags, lookups['psys_flags'])
                if decomposed:
                    psys_dict['flags']['decomposed'] = decomposed
        
        # Field 2: Mesh Name
        if len(psys) > 2:
            psys_dict['mesh_name'] = psys[2]
        
        # Field 3: Num Particles Per Second
        if len(psys) > 3:
            psys_dict['num_particles_per_second'] = psys[3]
        
        # Field 4: Particle Life (seconds)
        if len(psys) > 4:
            psys_dict['particle_life'] = float(psys[4])
        
        # Field 5: Damping
        if len(psys) > 5:
            psys_dict['damping'] = float(psys[5])
        
        # Field 6: Gravity Strength
        if len(psys) > 6:
            psys_dict['gravity_strength'] = float(psys[6])
        
        # Field 7: Turbulence Size
        if len(psys) > 7:
            psys_dict['turbulence_size'] = float(psys[7])
        
        # Field 8: Turbulence Strength
        if len(psys) > 8:
            psys_dict['turbulence_strength'] = float(psys[8])
        
        # Fields 9-18: Attribute Keys (alpha, red, green, blue, scale) x 2 keys each
        if len(psys) > 18:
            psys_dict['keys'] = {
                'alpha': {
                    'key_1': parse_key(psys[9]),
                    'key_2': parse_key(psys[10])
                },
                'red': {
                    'key_1': parse_key(psys[11]),
                    'key_2': parse_key(psys[12])
                },
                'green': {
                    'key_1': parse_key(psys[13]),
                    'key_2': parse_key(psys[14])
                },
                'blue': {
                    'key_1': parse_key(psys[15]),
                    'key_2': parse_key(psys[16])
                },
                'scale': {
                    'key_1': parse_key(psys[17]),
                    'key_2': parse_key(psys[18])
                }
            }
        
        # Field 19: Emit Box Size (x, y, z)
        if len(psys) > 19:
            psys_dict['emit_box_size'] = parse_vector3(psys[19])
        
        # Field 20: Emit Velocity (x, y, z)
        if len(psys) > 20:
            psys_dict['emit_velocity'] = parse_vector3(psys[20])
        
        # Field 21: Emit Dir Randomness
        if len(psys) > 21:
            psys_dict['emit_dir_randomness'] = float(psys[21])
        
        # Field 22: Particle Rotation Speed (degrees per second)
        if len(psys) > 22:
            psys_dict['rotation_speed'] = float(psys[22])
        
        # Field 23: Particle Rotation Damping
        if len(psys) > 23:
            psys_dict['rotation_damping'] = float(psys[23])
        
        result.append(psys_dict)
    
    return result


# ============================================================================
# PART 4: CATEGORIZATION HELPERS
# ============================================================================

def categorize_particle_systems(psys_json):
    """Categorize particle systems by type for easier browsing"""
    
    categories = {
        'weather': [],
        'blood': [],
        'dust': [],
        'fire': [],
        'smoke': [],
        'water': [],
        'arrows': [],
        'sparks': [],
        'nature': [],
        'other': []
    }
    
    for psys in psys_json:
        psys_id = psys.get('id', '').lower()
        
        if any(w in psys_id for w in ['rain', 'snow', 'game_rain', 'game_snow']):
            categories['weather'].append(psys)
        elif 'blood' in psys_id:
            categories['blood'].append(psys)
        elif 'dust' in psys_id or 'hoof' in psys_id:
            categories['dust'].append(psys)
        elif 'fire' in psys_id or 'torch' in psys_id or 'candle' in psys_id or 'flame' in psys_id:
            categories['fire'].append(psys)
        elif 'smoke' in psys_id or 'chimney' in psys_id:
            categories['smoke'].append(psys)
        elif any(w in psys_id for w in ['water', 'splash', 'foam', 'dungeon_water']):
            categories['water'].append(psys)
        elif 'arrow' in psys_id:
            categories['arrows'].append(psys)
        elif 'spark' in psys_id:
            categories['sparks'].append(psys)
        elif any(w in psys_id for w in ['leaf', 'rose', 'fall_']):
            categories['nature'].append(psys)
        else:
            categories['other'].append(psys)
    
    return categories


def create_simple_format(psys_json):
    """Create simplified format with just essential info"""
    simple = []
    
    for psys in psys_json:
        simple_psys = {
            'id': psys.get('id'),
            'mesh_name': psys.get('mesh_name'),
            'billboard_mode': psys.get('billboard_mode', {}).get('name'),
            'num_particles_per_second': psys.get('num_particles_per_second'),
            'particle_life': psys.get('particle_life'),
            'damping': psys.get('damping'),
            'gravity_strength': psys.get('gravity_strength'),
        }
        
        # Add flag names if available
        if 'flags' in psys and 'decomposed' in psys['flags']:
            simple_psys['flags'] = [f['name'] for f in psys['flags']['decomposed']]
        
        simple.append(simple_psys)
    
    return simple


# ============================================================================
# PART 5: MAIN CONVERSION ROUTINE
# ============================================================================


def main():
    """Main conversion routine"""
    print("=" * 70)
    print("Mount & Blade Particle Systems Converter")
    print("Full Data with Constant Resolution")
    print("=" * 70)
    
    try:
        # Build lookups
        print("\nBuilding constant lookups...")
        lookups = build_reverse_lookups()
        print("  - Found %d particle system flags" % len(lookups['psys_flags']))
        print("  - Found %d billboard modes" % len(lookups['billboard_modes']))
        
        # Import particle systems
        try:
            from module_particle_systems import particle_systems
        except ImportError:
            print("ERROR: Cannot import module_particle_systems.py")
            print("Make sure this script is in your Module System folder")
            return 1
        
        print("\nFound %d particle systems to process" % len(particle_systems))
        
        # Convert to JSON
        print("\n[1/3] Converting particle systems to JSON...")
        json_psys = convert_particle_systems_to_json(particle_systems, lookups)
        
        # Save full JSON
        print("Saving particle_systems_full.json...")
        with io.open('particle_systems_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_psys, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported to particle_systems_full.json")
        
        print("\n" + "=" * 70)
        print("Conversion complete!")
        print("=" * 70)
        print("\nFiles created:")
        print("  1. particle_systems_full.json - Complete particle system data")
        print("=" * 70)
        print("\nNOTE: Flags are decomposed into named constants")
        print("      Billboard modes extracted separately")
        print("      Attribute keys parsed as (time, magnitude) pairs")
        print("=" * 70)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())
