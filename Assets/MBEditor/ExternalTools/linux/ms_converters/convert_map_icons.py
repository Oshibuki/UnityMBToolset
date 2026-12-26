# convert_map_icons.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Map Icons Converter - Python 2.7 Compatible
Converts module_map_icons.py to JSON format
"""

import json
import sys
import io  # For Python 2.7 UTF-8 compatibility

# Import all the constant definitions
from header_common import *
from header_map_icons import *
from module_constants import *
from ID_sounds import *

import re

def build_reverse_lookups():
    """Create name->value mappings for all constants"""
    
    lookups = {
        'flags': {},
        'sounds': {},
        'triggers': {},
        'operations': {}
    }
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        if name.startswith('mcn_'):
            lookups['flags'][value] = name
        elif name.startswith('snd_'):
            lookups['sounds'][value] = name
        elif name.startswith('ti_'):
            lookups['triggers'][value] = name
    
    return lookups

def decompose_flags(flag_value, lookups):
    """
    Decompose bitwise OR'd flags into named components
    """
    if flag_value == 0:
        return []
    
    active_flags = []
    
    known_flags = {
        mcn_no_shadow: 'mcn_no_shadow',
    }
    
    for bit, name in list(known_flags.items()):
        if flag_value & bit:
            active_flags.append(name)
    
    return active_flags

def resolve_constant(value, lookups, const_type):
    """Convert numeric value back to constant name"""
    if const_type in lookups and value in lookups[const_type]:
        return lookups[const_type][value]
    return value


def extract_trigger_code_from_source(icon_id, source_file='module_map_icons.py'):
    """
    Extract raw trigger code directly from source file as string
    Preserves symbolic names and exact formatting
    """
    try:
        with io.open(source_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find the icon entry by ID - match the tuple start
        pattern = r'\("' + re.escape(icon_id) + r'"[^)]*?\),\s*(\d+(?:\.\d+)?),\s*(\d+|snd_\w+)'
        
        # Look for trigger block after the basic fields
        # Pattern: after sound/offset fields, find a list starting with [
        icon_pattern = r'\("' + re.escape(icon_id) + r'".*?\[.*?\n\s*\(ti_.*?\]\s*\)'
        
        match = re.search(icon_pattern, content, re.DOTALL)
        
        if match:
            full_entry = match.group(0)
            
            # Extract just the trigger list part
            trigger_start = full_entry.find('[')
            if trigger_start != -1:
                trigger_block = full_entry[trigger_start:]
                
                # Clean up: remove the final ), and extra whitespace
                trigger_block = trigger_block.rstrip().rstrip('),').rstrip()
                
                return trigger_block
        
        return None
        
    except Exception as e:
        print("WARNING: Could not extract trigger code for '%s': %s" % (icon_id, str(e)))
        return None

def extract_triggers(trigger_list, lookups):
    """
    Extract and format trigger information from map icon triggers
    """
    if not trigger_list or not isinstance(trigger_list, list):
        return None
    
    triggers = []
    for trigger in trigger_list:
        if len(trigger) >= 2:
            trigger_dict = {
                'trigger_type': trigger[0],
                'trigger_name': resolve_constant(trigger[0], lookups, 'triggers'),
                'operations': []
            }
            
            # Try to extract operation details if available
            if len(trigger) > 1 and isinstance(trigger[1], list):
                for op in trigger[1]:
                    if isinstance(op, tuple) and len(op) > 0:
                        trigger_dict['operations'].append({
                            'op_code': op[0] if len(op) > 0 else None,
                            'params': list(op[1:]) if len(op) > 1 else []
                        })
            
            triggers.append(trigger_dict)
    
    return triggers if triggers else None

def convert_map_icons_to_json(icons_list, include_decomposed_flags=True):
    """
    Convert M&B map icons to clean JSON with resolved constants
    Handles both short (5 fields) and full (8 fields) formats
    """
    lookups = build_reverse_lookups()
    result = []
    
    for icon in icons_list:
        icon_dict = {}
        
        # ID (always present)
        icon_dict['id'] = icon[0]
        
        flags_value = icon[1]
        icon_dict['flags'] = {
            'raw': flags_value,
            'hex': hex(flags_value)
        }
        
        if include_decomposed_flags:
            icon_dict['flags']['decomposed'] = decompose_flags(flags_value, lookups)
        
        icon_dict['mesh_name'] = icon[2]
        icon_dict['scale'] = icon[3]
        
        sound_value = icon[4]
        if sound_value != 0:
            icon_dict['sound'] = {
                'value': sound_value,
                'name': resolve_constant(sound_value, lookups, 'sounds')
            }
        else:
            icon_dict['sound'] = None
        
        # Detect format and handle offsets
        has_offsets = False
        triggers_index = -1
        
        if len(icon) >= 6:
            if isinstance(icon[5], (int, float)):
                has_offsets = True
                icon_dict['offset_x'] = icon[5]
                if len(icon) >= 7:
                    icon_dict['offset_y'] = icon[6]
                if len(icon) >= 8:
                    icon_dict['offset_z'] = icon[7]
                
                if len(icon) >= 9:
                    triggers_index = 8
            else:
                triggers_index = 5
        
        # NEW: Extract raw trigger code if triggers exist
        if triggers_index >= 0 and len(icon) > triggers_index and icon[triggers_index]:
            # Store the raw Python code as a string
            trigger_code = extract_trigger_code_from_source(icon[0])
            
            if trigger_code:
                icon_dict['triggers_raw'] = trigger_code
            else:
                # Fallback: mark that triggers exist but couldn't extract code
                icon_dict['triggers_raw'] = "# Could not extract trigger code"
        
        result.append(icon_dict)
    
    return result

def categorize_map_icons(icons_list):
    """
    Group map icons by type for easier navigation
    """
    categorized = {
        'players': [],
        'units': [],
        'settlements': [],
        'villages': [],
        'castles': [],
        'bridges': [],
        'ships': [],
        'animals': [],
        'banners': [],
        'custom_banners': [],
        'misc': []
    }
    
    for icon in icons_list:
        icon_id = icon[0]
        
        if icon_id.startswith('player'):
            categorized['players'].append(icon)
        elif icon_id.startswith('banner_'):
            categorized['banners'].append(icon)
        elif icon_id.startswith('custom_banner_'):
            categorized['custom_banners'].append(icon)
        elif icon_id.startswith('town'):
            categorized['settlements'].append(icon)
        elif icon_id.startswith('castle'):
            categorized['castles'].append(icon)
        elif icon_id.startswith('village'):
            categorized['villages'].append(icon)
        elif icon_id.startswith('bridge') or icon_id.startswith('Bridge'):
            categorized['bridges'].append(icon)
        elif icon_id.startswith('ship'):
            categorized['ships'].append(icon)
        elif icon_id in ['mule', 'cattle']:
            categorized['animals'].append(icon)
        elif icon_id in ['gray_knight', 'vaegir_knight', 'flagbearer_a', 'flagbearer_b', 
                         'peasant', 'khergit', 'khergit_horseman_b', 'axeman', 'woman', 'woman_b']:
            categorized['units'].append(icon)
        else:
            categorized['misc'].append(icon)
    
    return categorized

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Map Icons Converter")
    print("=" * 60)
    
    try:
        # Import the map icons list
        try:
            from module_map_icons import map_icons
        except ImportError:
            print("ERROR: Cannot import module_map_icons.py")
            print("Make sure this script is in the same folder as module_map_icons.py")
            return 1
        
        print("\nFound %d map icons to convert" % len(map_icons))
        
        # Option 1: Full JSON with all icons
        print("\n[1/3] Converting all map icons to JSON...")
        converted = convert_map_icons_to_json(map_icons)
        
        print("Saving map_icons_full.json...")
        with io.open('map_icons_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(converted, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("      SUCCESS: Exported %d icons to map_icons_full.json" % len(converted))
        
        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())