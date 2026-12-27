# convert_items_complete.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Items Converter - COMPLETE BIDIRECTIONAL VERSION
Converts items to JSON AND back to Python source format
"""

import json
import sys
import re
import io  # For Python 2.7 UTF-8 compatibility

# Import all the constant definitions
from header_common import *
from header_items import *
from header_item_modifiers import *
from module_constants import *
from ID_sounds import *
from ID_meshes import *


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
# PART 1: BUILD REVERSE LOOKUPS
# ============================================================================

def build_reverse_lookups():
    """Create name->value mappings for all constants"""
    
    lookups = {
        'item_types': {},      # bits 0-7: ENCODED VALUES (not bitwise!)
        'property_flags': {},  # bits 8+: REAL BITWISE FLAGS
        'capabilities': {},
        'modifiers': {},
        'modbits': {},
        'ixmesh': {},
        'damage_types': {},
        'factions': {},  # ADD THIS
    }
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        # Item TYPE flags - ENCODED VALUES IN BITS 0-7
        if name.startswith('itp_type_'):
            lookups['item_types'][value] = name
        
        # Property FLAGS - actual bitwise flags (bits 8 and above)
        elif (name.startswith('itp_') and 
              not name.startswith('itp_type_') and
              not name.endswith('_mask') and 
              not name.endswith('_bits')):
            lookups['property_flags'][value] = name
        
        # Item capability flags
        elif name.startswith('itcf_') or (name.startswith('itc_') and not name.startswith('itc_kill')):
            lookups['capabilities'][value] = name
        
        # Item modifiers
        elif name.startswith('imod_') and not name.startswith('imodbit_'):
            lookups['modifiers'][value] = name
        
        # Item modifier bits
        elif name.startswith('imodbit_'):
            lookups['modbits'][value] = name
        
        # ixmesh types
        elif name.startswith('ixmesh_'):
            lookups['ixmesh'][value] = name
        
        # Damage types
        elif name in ['cut', 'pierce', 'blunt']:
            lookups['damage_types'][value] = name

        # Faction constants - ADD THIS
        elif name.startswith('fac_'):
            if isinstance(value, int):
                lookups['factions'][value] = name
    
    return lookups

# ============================================================================
# PART 2: STATS PARSING (DECODER) - FUNCTION CALL EXTRACTION
# ============================================================================

def parse_stats_from_source(item_id, source_file='module_items.py'):
    """
    Extract raw stats function calls directly from source file
    Preserves symbolic names like weight(5)|spd_rtng(100)
    
    Returns: String of stats expression or None
    """
    try:
        with io.open(source_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find the complete item entry
        item_pattern = r'\["' + re.escape(item_id) + r'".*?\](?:\s*,\s*\[.*?\])?\s*\]'
        match = re.search(item_pattern, content, re.DOTALL)
        
        if not match:
            return None
        
        full_entry = match.group(0)
        
        # Remove outer brackets
        full_entry = full_entry.lstrip('[').rstrip(']')
        
        # Split by top-level commas
        fields = split_top_level_commas(full_entry)
        
        # Field 6 is stats (0-indexed)
        if len(fields) > 6:
            stats_field = fields[6].strip()
            
            # If it's just a number or empty, return None
            if not stats_field or stats_field.isdigit() or stats_field == '0':
                return None
            
            return stats_field
        
        return None
        
    except Exception as e:
        print("WARNING: Could not extract stats for '%s': %s" % (item_id, str(e)))
        return None


def decompose_stats_expression(stats_str):
    """
    Parse a stats expression like "weight(5)|spd_rtng(100)|swing_damage(50,cut)"
    into structured function calls
    
    Returns: List of dicts with function name and arguments
    """
    if not stats_str or stats_str == '0':
        return []
    
    # Split by pipe (|) operator
    parts = stats_str.split('|')
    
    function_calls = []
    
    for part in parts:
        part = part.strip()
        
        # Match function_name(arg1, arg2, ...)
        match = re.match(r'(\w+)\((.*?)\)$', part)
        
        if match:
            func_name = match.group(1)
            args_str = match.group(2)
            
            # Parse arguments
            args = []
            if args_str:
                # Split by comma, handling potential nested expressions
                arg_parts = [a.strip() for a in args_str.split(',')]
                args = arg_parts
            
            function_calls.append({
                'function': func_name,
                'arguments': args,
                'raw': part
            })
        else:
            # If it doesn't match function pattern, store as raw value
            function_calls.append({
                'function': 'unknown',
                'arguments': [],
                'raw': part
            })
    
    return function_calls


def reconstruct_stats_expression(stats_list):
    """
    Reconstruct the stats field from parsed function calls.
    
    Input: List of dicts with 'function' and 'args' keys
    Output: String like "weight(0)|difficulty(0)|spd_rtng(85)"
    """
    if not stats_list:
        return '0'
    
    expressions = []
    for stat in stats_list:
        func_name = stat['function']
        args = stat['args']
        
        # Format arguments
        formatted_args = []
        for arg in args:
            if isinstance(arg, str):
                formatted_args.append(arg)
            else:
                formatted_args.append(str(arg))
        
        expr = "%s(%s)" % (func_name, ','.join(formatted_args))
        expressions.append(expr)
    
    return '|'.join(expressions)

# ============================================================================
# PART 3: FLAGS DECOMPOSITION
# ============================================================================

def extract_item_type(flags_value):
    """Extract the item type from bits 0-7 (ENCODED VALUE)"""
    return flags_value & 0xFF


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

def parse_mesh_value(value, lookups):
    """
    Parse a mesh modifier value into usage_type (ixmesh) and modifiers (imodbit)
    
    Returns: (usage_type_name, usage_type_value, modifiers_value)
    """
    if value == 0:
        return None, 0, 0
    
    # Extract ixmesh usage type (these are mutually exclusive, check from high to low)
    usage_type_name = None
    usage_type_value = 0
    remaining_value = value
    
    # Check each ixmesh type
    # lookups['ixmesh'] is {value: name}, so items() gives (ixmesh_val, ixmesh_name)
    for ixmesh_val, ixmesh_name in sorted(list(lookups['ixmesh'].items()), key=lambda x: -x[0]):
        if ixmesh_val != 0 and (value & ixmesh_val) == ixmesh_val:
            usage_type_name = ixmesh_name
            usage_type_value = ixmesh_val
            # Remove ixmesh bits to isolate imodbit flags
            remaining_value = value & ~ixmesh_val
            break
    
    return usage_type_name, usage_type_value, remaining_value


def parse_meshes(mesh_list, lookups):
    """Parse the mesh list with usage_type (ixmesh) and modifiers (imodbit) as simple values"""
    meshes = []
    
    for mesh_entry in mesh_list:
        if isinstance(mesh_entry, tuple) and len(mesh_entry) >= 2:
            mesh_dict = {
                'mesh_name': mesh_entry[0]
            }
            
            # Parse the value into usage_type and modifiers
            usage_type_name, usage_type_value, modifiers_value = parse_mesh_value(mesh_entry[1], lookups)
            
            # Add usage_type if present
            if usage_type_name:
                mesh_dict['usage_type_name'] = usage_type_name
                mesh_dict['usage_type'] = str(usage_type_value)
            else:
                mesh_dict['usage_type_name'] = "imodbit_plain"
                mesh_dict['usage_type'] = "0"
            
            # Add combined modifiers value
            mesh_dict['modifier'] = str(modifiers_value)
            
            meshes.append(mesh_dict)
    
    return meshes

# ============================================================================
# ITEM TRIGGER HANDLING - BIDIRECTIONAL CONVERSION
# ============================================================================
def extract_trigger_code_from_source(item_id, source_file='module_items.py'):
    """
    Extract raw trigger code directly from source file as complete string
    Preserves symbolic names and exact formatting
    
    Returns: String of trigger code or None
    """
    try:
        with io.open(source_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find the complete item entry
        # Items look like: ["id", "name", [...], flags, caps, value, stats, modbits, [triggers], [factions]]
        
        # Build pattern to match the entire item tuple
        # Start with the ID, then match everything until we hit the end of this item
        item_pattern = r'\["' + re.escape(item_id) + r'".*?\](?:\s*,\s*\[.*?\])?\s*\]'
        
        match = re.search(item_pattern, content, re.DOTALL)
        
        if not match:
            return None
        
        full_entry = match.group(0)
        
        # Now we need to find field 8 (triggers) within this entry
        # Strategy: Find the 8th top-level comma-separated field
        
        # Remove the opening bracket
        full_entry = full_entry.lstrip('[').rstrip(']')
        
        # Split by top-level commas (respecting brackets and strings)
        fields = split_top_level_commas(full_entry)
        
        # Field 8 is triggers (0-indexed)
        if len(fields) > 8:
            trigger_field = fields[8].strip()
            
            # If it's an empty list or just whitespace, return None
            if trigger_field == '[]' or not trigger_field.strip('[]').strip():
                return None
            
            # Return the trigger field as-is (it should already be formatted correctly)
            return trigger_field
        
        return None
        
    except Exception as e:
        print("WARNING: Could not extract trigger code for '%s': %s" % (item_id, str(e)))
        import traceback
        traceback.print_exc()
        return None


def split_top_level_commas(text):
    """
    Split text by commas that are at the top level (not inside brackets/parens/strings)
    
    This is similar to split_item_fields but starts without outer brackets already removed
    """
    fields = []
    current_field = ""
    bracket_depth = 0
    paren_depth = 0
    in_string = False
    string_char = None
    escape_next = False
    
    i = 0
    while i < len(text):
        char = text[i]
        
        # Handle escape sequences
        if escape_next:
            current_field += char
            escape_next = False
            i += 1
            continue
        
        if char == '\\':
            current_field += char
            escape_next = True
            i += 1
            continue
        
        # Handle string literals
        if char in ('"', "'"):
            if not in_string:
                in_string = True
                string_char = char
            elif char == string_char:
                in_string = False
                string_char = None
            current_field += char
            i += 1
            continue
        
        if in_string:
            current_field += char
            i += 1
            continue
        
        # Track bracket depth
        if char == '[':
            bracket_depth += 1
            current_field += char
        elif char == ']':
            bracket_depth -= 1
            current_field += char
        # Track parenthesis depth  
        elif char == '(':
            paren_depth += 1
            current_field += char
        elif char == ')':
            paren_depth -= 1
            current_field += char
        # Top-level comma = field separator
        elif char == ',' and bracket_depth == 0 and paren_depth == 0:
            fields.append(current_field.strip())
            current_field = ""
        else:
            current_field += char
        
        i += 1
    
    # Don't forget the last field
    if current_field.strip():
        fields.append(current_field.strip())
    
    return fields


# Alternative approach: More robust pattern matching
def extract_trigger_code_from_source_v2(item_id, source_file='module_items.py'):
    """
    Alternative implementation using bracket counting from the start
    More reliable for complex nested structures
    """
    try:
        with io.open(source_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find where this item starts
        id_pattern = r'\["' + re.escape(item_id) + r'"'
        match = re.search(id_pattern, content)
        
        if not match:
            return None
        
        # Find the opening bracket before the ID
        pos = match.start()
        while pos > 0 and content[pos] != '[':
            pos -= 1
        
        if content[pos] != '[':
            return None
        
        # Now extract the complete item by tracking brackets
        item_start = pos
        item_end = find_matching_bracket(content, item_start)
        
        if item_end == -1:
            return None
        
        item_text = content[item_start:item_end+1]
        
        # Split into fields
        fields = split_item_fields(item_text)
        
        # Extract field 8
        if len(fields) > 8:
            trigger_field = fields[8].strip()
            
            # Clean up empty lists
            if trigger_field == '[]' or not trigger_field.strip('[]').strip():
                return None
            
            return trigger_field
        
        return None
        
    except Exception as e:
        print("WARNING: Could not extract trigger code for '%s': %s" % (item_id, str(e)))
        return None


def find_matching_bracket(text, start_pos):
    """
    Find the closing bracket that matches the opening bracket at start_pos
    Handles strings, escapes, etc.
    """
    if text[start_pos] != '[':
        return -1
    
    depth = 0
    in_string = False
    string_char = None
    escape_next = False
    
    pos = start_pos
    while pos < len(text):
        char = text[pos]
        
        if escape_next:
            escape_next = False
            pos += 1
            continue
        
        if char == '\\':
            escape_next = True
            pos += 1
            continue
        
        if char in ('"', "'"):
            if not in_string:
                in_string = True
                string_char = char
            elif char == string_char:
                in_string = False
                string_char = None
            pos += 1
            continue
        
        if not in_string:
            if char == '[':
                depth += 1
            elif char == ']':
                depth -= 1
                if depth == 0:
                    return pos
        
        pos += 1
    
    return -1


def split_item_fields(item_text):
    """
    Split an item tuple into its top-level fields
    Now uses the more robust split_top_level_commas
    """
    # Remove outer brackets
    item_text = item_text.strip()
    if item_text.startswith('['):
        item_text = item_text[1:]
    if item_text.endswith(']'):
        item_text = item_text[:-1]
    
    return split_top_level_commas(item_text)

    
# ============================================================================
# PART 4: PYTHON-TO-JSON CONVERTER
# ============================================================================

def convert_items_to_json(items_list, lookups, include_decomposed_flags=True):
    """Convert items list to structured JSON format"""
    result = []
    
    for item in items_list:
        item_dict = {}
        
        # Field 0: Item ID
        item_dict['id'] = item[0]
        
        # Field 1: Item Name
        if len(item) > 1:
            item_dict['name'] = item[1]
        
        # Field 2: Meshes
        if len(item) > 2:
            item_dict['meshes'] = parse_meshes(item[2], lookups)
        
        # Field 3: Item flags (TYPE + PROPERTIES)
        if len(item) > 3:
            flags_value = item[3]
            
            item_type_value = extract_item_type(flags_value)
            type_name = lookups['item_types'].get(item_type_value, 'unknown')
            
            item_dict['item_type'] = {
                'value': item_type_value,
                'hex': hex(item_type_value),
                'name': type_name
            }
            
            property_flags_only = flags_value & ~0xFF
            
            item_dict['property_flags'] = {
                'raw_flags_value': flags_value,
                'raw_flags_hex': hex(flags_value),
                'property_bits_only_hex': hex(property_flags_only),
            }
            
            if include_decomposed_flags and property_flags_only > 0:
                decomposed = decompose_bitwise_flags(property_flags_only, lookups['property_flags'])
                if decomposed:
                    item_dict['property_flags']['decomposed'] = decomposed
        
        # Field 4: Capabilities
        if len(item) > 4:
            cap_value = item[4]
            item_dict['capabilities'] = {
                'raw_value': str(cap_value),
                'hex': hex(cap_value)
            }
            
            if include_decomposed_flags and cap_value > 0:
                decomposed = decompose_bitwise_flags(cap_value, lookups['capabilities'])
                if decomposed:
                    item_dict['capabilities']['decomposed'] = decomposed
        
        # Field 5: Value
        if len(item) > 5:
            item_dict['value'] = item[5]
        
        # Field 6: Stats - NOW PARSED AS FUNCTION CALLS
        if len(item) > 6:
            stats_value = item[6]
            item_dict['stats'] = {
            'raw_expression': str(stats_value),
            'functions': parse_stats_from_source(item[0])
            }
        
        # Field 7: Modifier bits
        if len(item) > 7:
            modbit_value = item[7]
            item_dict['modifier_bits'] = {
                'raw_value': str(modbit_value),
                'hex': hex(modbit_value) if modbit_value != 0 else '0x0'
            }
            
            if include_decomposed_flags and modbit_value > 0:
                decomposed = decompose_bitwise_flags(modbit_value, lookups['modbits'])
                if decomposed:
                    item_dict['modifier_bits']['decomposed'] = decomposed
        
        # Field 8: Triggers
        if len(item) > 8 and item[8]:
            item_dict['triggers'] = extract_trigger_code_from_source(item[0])
        
        # Field 9: Factions
        if len(item) > 9 and item[9]:
            factions = []
            for faction_id in item[9]:
                faction_dict = {
                    'faction_id': faction_id,
                    'faction_name': lookups['factions'].get(faction_id, 'unknown_faction')
                }
                factions.append(faction_dict)
            item_dict['factions'] = factions
        
        result.append(item_dict)
    
    return result
# ============================================================================
# PART 6: MAIN CONVERSION ROUTINES
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 70)
    print("Mount & Blade Items Converter (COMPLETE BIDIRECTIONAL VERSION)")
    print("=" * 70)
    
    try:
        # Build lookups
        print("\nBuilding constant lookups...")
        lookups = build_reverse_lookups()
        print("  - Found %d item types" % len(lookups['item_types']))
        print("  - Found %d property flags" % len(lookups['property_flags']))
        print("  - Found %d capabilities" % len(lookups['capabilities']))
        
        # Import items
        try:
            from module_items import items
        except ImportError:
            print("ERROR: Cannot import module_items.py")
            print("Make sure this script is in your Module System folder")
            return 1
        
        print("\nFound %d items to process" % len(items))
        
        # ===== STEP 1: PYTHON TO JSON =====
        print("\n[1/2] Converting Python to JSON...")
        json_items = convert_items_to_json(items, lookups)
        
        print("Saving items_full.json...")
        with io.open('items_full.json', 'w', encoding='utf-8') as f:
            safe_data = ensure_unicode_recursive(json_items)
            out_str = json.dumps(safe_data, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported to items_full.json")
        
        print("\n" + "=" * 70)
        print("Conversion complete!")
        print("=" * 70)
        print("\nFiles created:")
        print("  1. items_full.json - Full JSON export")
        print("=" * 70)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())