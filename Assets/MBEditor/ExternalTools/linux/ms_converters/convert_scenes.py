# convert_scenes.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Scenes Converter
Converts scenes to JSON with constant resolution
"""

import json
import sys
import io  # For Python 2.7 UTF-8 compatibility

# Import all the constant definitions
from header_common import *
from header_scenes import *

# ============================================================================
# PART 1: BUILD REVERSE LOOKUPS
# ============================================================================

def build_reverse_lookups():
    """Create name->value mappings for all constants"""
    
    lookups = {
        'scene_flags': {},
    }
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        # Scene flags (sf_*)
        if name.startswith('sf_'):
            lookups['scene_flags'][value] = name
    
    return lookups


# ============================================================================
# PART 2: FLAGS DECOMPOSITION
# ============================================================================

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


# ============================================================================
# PART 3: SCENE PARSING
# ============================================================================

def parse_position_tuple(pos_tuple):
    """Parse a position tuple (x, y) into a dict"""
    if isinstance(pos_tuple, tuple) and len(pos_tuple) == 2:
        return {
            'x': pos_tuple[0],
            'y': pos_tuple[1]
        }
    return {'x': 0, 'y': 0}


def convert_scenes_to_json(scenes_list, lookups, include_decomposed_flags=True):
    """Convert scenes list to structured JSON format"""
    result = []
    
    for scene in scenes_list:
        scene_dict = {}
        
        # Field 0: Scene ID
        scene_dict['id'] = scene[0]
        
        # Field 1: Scene Flags
        if len(scene) > 1:
            flags_value = scene[1]
            
            scene_dict['flags'] = {
                'raw_value': flags_value,
                'hex': hex(flags_value)
            }
            
            if include_decomposed_flags and flags_value > 0:
                decomposed = decompose_bitwise_flags(flags_value, lookups['scene_flags'])
                if decomposed:
                    scene_dict['flags']['decomposed'] = decomposed
        
        # Field 2: Mesh Name
        if len(scene) > 2:
            scene_dict['mesh_name'] = scene[2]
        
        # Field 3: Body Name
        if len(scene) > 3:
            scene_dict['body_name'] = scene[3]
        
        # Field 4: Min Position
        if len(scene) > 4:
            scene_dict['min_pos'] = parse_position_tuple(scene[4])
        
        # Field 5: Max Position
        if len(scene) > 5:
            scene_dict['max_pos'] = parse_position_tuple(scene[5])
        
        # Field 6: Water Level
        if len(scene) > 6:
            scene_dict['water_level'] = scene[6]
        
        # Field 7: Terrain Code
        if len(scene) > 7:
            scene_dict['terrain_code'] = scene[7]
        
        # Field 8: List of Other Scenes (deprecated)
        if len(scene) > 8:
            other_scenes = scene[8]
            if other_scenes and len(other_scenes) > 0:
                scene_dict['other_scenes'] = list(other_scenes)
        
        # Field 9: List of Chest Troops
        if len(scene) > 9:
            chest_troops = scene[9]
            if chest_troops and len(chest_troops) > 0:
                scene_dict['chest_troops'] = list(chest_troops)
        
        # Field 10: Outer Terrain Border (OPTIONAL)
        if len(scene) > 10:
            outer_terrain = scene[10]
            if outer_terrain and outer_terrain != "":
                scene_dict['outer_terrain_border'] = outer_terrain
        
        result.append(scene_dict)
    
    return result


# ============================================================================
# PART 4: CATEGORIZATION
# ============================================================================

def categorize_scenes(scenes_json):
    """Organize scenes into categories based on their properties"""
    
    categories = {
        'indoor': [],
        'outdoor_generated': [],
        'random_scenes': [],
        'town_scenes': [],
        'castle_scenes': [],
        'village_scenes': [],
        'multiplayer': [],
        'quick_battle': [],
        'special': [],
        'other': []
    }
    
    for scene in scenes_json:
        scene_id = scene.get('id', '')
        flags = scene.get('flags', {})
        decomposed = flags.get('decomposed', [])
        
        # Check if indoor
        is_indoor = any(f['name'] == 'sf_indoors' for f in decomposed)
        
        # Check if generated
        is_generated = any(f['name'] == 'sf_generate' for f in decomposed)
        
        # Categorize
        if is_indoor:
            categories['indoor'].append(scene)
        elif 'random_scene' in scene_id or 'random_multi' in scene_id:
            categories['random_scenes'].append(scene)
        elif 'town_' in scene_id:
            categories['town_scenes'].append(scene)
        elif 'castle_' in scene_id:
            categories['castle_scenes'].append(scene)
        elif 'village_' in scene_id:
            categories['village_scenes'].append(scene)
        elif 'multi_scene' in scene_id or scene_id.startswith('multi_'):
            categories['multiplayer'].append(scene)
        elif 'quick_battle' in scene_id:
            categories['quick_battle'].append(scene)
        elif scene_id in ['conversation_scene', 'water', 'meeting_scene', 'training_ground', 
                          'wedding', 'novice_ground']:
            categories['special'].append(scene)
        elif is_generated:
            categories['outdoor_generated'].append(scene)
        else:
            categories['other'].append(scene)
    
    # Remove empty categories
    return {k: v for k, v in list(categories.items()) if len(v) > 0}


# ============================================================================
# PART 5: MAIN CONVERSION ROUTINE
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 70)
    print("Mount & Blade Scenes Converter")
    print("Scene Data with Flag Resolution")
    print("=" * 70)
    
    try:
        # Build lookups
        print("\nBuilding constant lookups...")
        lookups = build_reverse_lookups()
        print("  - Found %d scene flags" % len(lookups['scene_flags']))
        
        # Import scenes
        try:
            from module_scenes import scenes
        except ImportError:
            print("ERROR: Cannot import module_scenes.py")
            print("Make sure this script is in your Module System folder")
            return 1
        
        print("\nFound %d scenes to process" % len(scenes))
        
        # Convert to JSON
        print("\nConverting scenes to JSON...")
        json_scenes = convert_scenes_to_json(scenes, lookups)
        
        # Export full data
        print("Saving scenes_full.json...")
        with io.open('scenes_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_scenes, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported to scenes_full.json")
        
        print("\n" + "=" * 70)
        print("Conversion complete!")
        print("=" * 70)
        print("\nFiles created:")
        print("  1. scenes_full.json - Complete scene data with decomposed flags")
        print("=" * 70)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())