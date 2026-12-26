# convert_scene_props.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Scene Props Converter
Converts scene props to JSON with full constant resolution
"""

import json
import sys
import re
import io  # For Python 2.7 UTF-8 compatibility

# Import all the constant definitions
from header_common import *
from header_scene_props import *
from header_operations import *
from header_triggers import *

# ============================================================================
# PART 1: BUILD REVERSE LOOKUPS
# ============================================================================

def build_reverse_lookups():
    """Create name->value mappings for all scene prop constants"""
    
    lookups = {
        'type_flags': {},       # sokf_type_* (mutually exclusive types in bits 0-7)
        'property_flags': {},   # sokf_* (bitwise flags in bits 8+)
        'animation_modes': {},  # spanim_*
    }
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        # Type flags (sokf_type_*) - these are in the mask 0xFF
        if name.startswith('sokf_type_') and not name.endswith('_mask'):
            lookups['type_flags'][value] = name
        
        # Property flags (sokf_*) - bitwise flags
        elif (name.startswith('sokf_') and 
              not name.startswith('sokf_type_') and
              not name.endswith('_mask') and 
              not name.endswith('_bits')):
            lookups['property_flags'][value] = name
        
        # Animation modes (spanim_*)
        elif name.startswith('spanim_'):
            lookups['animation_modes'][value] = name
    
    return lookups


# ============================================================================
# PART 2: FLAGS DECOMPOSITION
# ============================================================================

def extract_scene_prop_type(flags_value):
    """Extract the scene prop type from bits 0-7 using sokf_type_mask"""
    return flags_value & sokf_type_mask


def extract_hit_points(flags_value):
    """Extract hit points using the get_spr_hit_points function"""
    return get_spr_hit_points(flags_value)


def extract_use_time(flags_value):
    """Extract use time using the get_spr_use_time function"""
    return get_spr_use_time(flags_value)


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
# PART 3: TRIGGER EXTRACTION FROM SOURCE
# ============================================================================

def extract_trigger_code_from_source(prop_id, source_file='module_scene_props.py'):
    """
    Extract raw trigger code directly from the source file.
    This preserves the exact Python code for perfect reconstruction,
    including ti_on_* identifiers and trigger variable references.
    
    Returns: String containing the trigger code or None
    """
    try:
        with io.open(source_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find the scene prop entry starting point
        # Look for ("prop_id"
        id_pattern = r'\("' + re.escape(prop_id) + r'"'
        match = re.search(id_pattern, content)
        
        if not match:
            return None
        
        # Start from the opening parenthesis
        entry_start = match.start()
        
        # Find the complete entry by matching parentheses
        entry_end = find_matching_parenthesis(content, entry_start)
        if entry_end == -1:
            return None
        
        full_entry = content[entry_start:entry_end+1]
        
        # Now we need to find the FIFTH field (triggers)
        # Split by top-level commas to get fields
        fields = split_scene_prop_fields(full_entry)
        
        # Field 4 (index 4) is the triggers field
        if len(fields) < 5:
            return None
        
        trigger_field = fields[4].strip()
        
        # Clean up empty triggers
        if trigger_field == '[]' or not trigger_field.strip('[]').strip():
            return None
        
        return trigger_field
        
    except Exception as e:
        print("WARNING: Could not extract trigger code for '%s': %s" % (prop_id, str(e)))
        return None


def parse_trigger_list(trigger_code):
    """
    Parse a trigger list to identify individual triggers and their types.
    
    Returns: List of dicts with trigger_type and has_operations
    """
    if not trigger_code or trigger_code.strip() == '[]':
        return []
    
    triggers = []
    
    # Remove outer brackets
    code = trigger_code.strip()
    if code.startswith('['):
        code = code[1:]
    if code.endswith(']'):
        code = code[:-1]
    
    # Find all trigger tuples and variable references
    pos = 0
    current_item = []
    depth = 0
    in_string = False
    string_char = None
    escape_next = False
    
    while pos < len(code):
        char = code[pos]
        
        if escape_next:
            current_item.append(char)
            escape_next = False
            pos += 1
            continue
        
        if char == '\\':
            current_item.append(char)
            escape_next = True
            pos += 1
            continue
        
        if char in ('"', "'"):
            current_item.append(char)
            if not in_string:
                in_string = True
                string_char = char
            elif char == string_char:
                in_string = False
                string_char = None
            pos += 1
            continue
        
        if not in_string:
            if char in ('(', '['):
                depth += 1
                current_item.append(char)
            elif char in (')', ']'):
                depth -= 1
                current_item.append(char)
            elif char == ',' and depth == 0:
                # Top-level comma - end of a trigger
                item_text = ''.join(current_item).strip()
                if item_text:
                    trigger_info = analyze_trigger_item(item_text)
                    triggers.append(trigger_info)
                current_item = []
            else:
                current_item.append(char)
        else:
            current_item.append(char)
        
        pos += 1
    
    # Add last item
    if current_item:
        item_text = ''.join(current_item).strip()
        if item_text:
            trigger_info = analyze_trigger_item(item_text)
            triggers.append(trigger_info)
    
    return triggers


def analyze_trigger_item(item_text):
    """
    Analyze a single trigger item to determine if it's a trigger tuple or variable reference.
    
    Returns: Dict with trigger type and structure info
    """
    item_text = item_text.strip()
    
    # Check if it's a trigger tuple: (ti_on_..., [...])
    if item_text.startswith('('):
        # Try to extract trigger type
        match = re.match(r'\(([^,\s]+)', item_text)
        if match:
            trigger_type = match.group(1)
            return {
                'type': 'inline_trigger',
                'trigger_type': trigger_type,
                'raw_code': item_text
            }
    else:
        # It's a variable reference
        return {
            'type': 'variable_reference',
            'variable_name': item_text,
            'raw_code': item_text
        }
    
    return {
        'type': 'unknown',
        'raw_code': item_text
    }


def extract_trigger_variable_definitions(trigger_code, source_file='module_scene_props.py'):
    """
    Find definitions of trigger variables referenced in the trigger code.
    For example, if trigger_code contains 'check_item_use_trigger',
    this will find its definition at the top of the file.
    
    Returns: Dict mapping variable names to their definitions
    """
    if not trigger_code:
        return {}
    
    try:
        with io.open(source_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find all potential trigger variable references
        # Look for identifiers that don't start with ti_on_
        trigger_refs = re.findall(r'\b([a-z_][a-z0-9_]*)\b', trigger_code)
        
        definitions = {}
        
        for var_name in trigger_refs:
            # Skip built-in trigger types
            if var_name.startswith('ti_on_'):
                continue
            
            # Skip common keywords
            if var_name in ['try_begin', 'try_end', 'else_try', 'store_trigger_param_1', 
                           'store_trigger_param_2', 'play_sound', 'assign', 'val_add', 
                           'val_sub', 'val_mul', 'val_div', 'eq', 'ge', 'neg', 'this_or_next']:
                continue
            
            # Look for variable definition: var_name = (ti_on_..., [...])
            var_pattern = r'\b' + re.escape(var_name) + r'\s*=\s*\('
            match = re.search(var_pattern, content)
            
            if match:
                # Find the complete definition
                def_start = match.start()
                equals_pos = content.find('=', def_start)
                paren_start = content.find('(', equals_pos)
                
                if paren_start != -1:
                    paren_end = find_matching_parenthesis(content, paren_start)
                    if paren_end != -1:
                        definition = content[paren_start:paren_end+1]
                        definitions[var_name] = definition
        
        return definitions
        
    except Exception as e:
        print("WARNING: Could not extract trigger variable definitions: %s" % str(e))
        return {}


def find_matching_parenthesis(text, start_pos):
    """
    Find the closing parenthesis that matches the opening parenthesis at start_pos.
    Handles strings, brackets, and nested structures.
    """
    if text[start_pos] != '(':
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
            if char == '(':
                depth += 1
            elif char == ')':
                depth -= 1
                if depth == 0:
                    return pos
        
        pos += 1
    
    return -1


def split_scene_prop_fields(prop_text):
    """
    Split a scene prop tuple into its top-level fields.
    Handles nested structures properly.
    
    Returns: List of field strings
    """
    # Remove outer parentheses
    prop_text = prop_text.strip()
    if prop_text.startswith('('):
        prop_text = prop_text[1:]
    if prop_text.endswith(')'):
        prop_text = prop_text[:-1]
    
    fields = []
    current_field = []
    depth = 0  # Track nesting depth (both () and [])
    in_string = False
    string_char = None
    escape_next = False
    
    for i, char in enumerate(prop_text):
        if escape_next:
            current_field.append(char)
            escape_next = False
            continue
        
        if char == '\\':
            current_field.append(char)
            escape_next = True
            continue
        
        if char in ('"', "'"):
            current_field.append(char)
            if not in_string:
                in_string = True
                string_char = char
            elif char == string_char:
                in_string = False
                string_char = None
            continue
        
        if not in_string:
            if char in ('(', '['):
                depth += 1
                current_field.append(char)
            elif char in (')', ']'):
                depth -= 1
                current_field.append(char)
            elif char == ',' and depth == 0:
                # Top-level comma - this separates fields
                fields.append(''.join(current_field))
                current_field = []
            else:
                current_field.append(char)
        else:
            current_field.append(char)
    
    # Add the last field
    if current_field:
        fields.append(''.join(current_field))
    
    return fields


def find_matching_bracket(text, start_pos):
    """
    Find the closing bracket that matches the opening bracket at start_pos.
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


# ============================================================================
# PART 4: PYTHON-TO-JSON CONVERTER
# ============================================================================

def convert_scene_props_to_json(scene_props_list, lookups, include_decomposed_flags=True):
    """Convert scene props list to structured JSON format"""
    result = []
    
    for prop in scene_props_list:
        prop_dict = {}
        
        # Field 0: Scene Prop ID
        prop_dict['id'] = prop[0]
        
        # Field 1: Scene Prop Flags
        if len(prop) > 1:
            flags_value = prop[1]
            
            # Extract type (bits 0-7)
            type_value = extract_scene_prop_type(flags_value)
            type_name = lookups['type_flags'].get(type_value, 'no_type' if type_value == 0 else 'unknown')
            
            prop_dict['scene_prop_type'] = {
                'value': type_value,
                'hex': hex(type_value),
                'name': type_name
            }
            
            # Extract hit points
            hit_points = extract_hit_points(flags_value)
            if hit_points > 0:
                prop_dict['hit_points'] = hit_points
            
            # Extract use time
            use_time = extract_use_time(flags_value)
            if use_time > 0:
                prop_dict['use_time'] = use_time
            
            # Extract property flags (everything except type bits)
            # Remove type mask, hit points bits, and use time bits
            property_flags_only = flags_value & ~sokf_type_mask
            property_flags_only = property_flags_only & ~(spbf_hit_points_mask << spbf_hit_points_bits)
            property_flags_only = property_flags_only & ~(spbf_init_use_time_mask << spbf_use_time_bits)
            
            prop_dict['property_flags'] = {
                'raw_flags_value': flags_value,
                'raw_flags_hex': hex(flags_value),
                'property_bits_only_hex': hex(property_flags_only),
            }
            
            if include_decomposed_flags and property_flags_only > 0:
                decomposed = decompose_bitwise_flags(property_flags_only, lookups['property_flags'])
                if decomposed:
                    prop_dict['property_flags']['decomposed'] = decomposed
        
        # Field 2: Mesh name
        if len(prop) > 2:
            prop_dict['mesh_name'] = prop[2]
        
        # Field 3: Physics object name
        if len(prop) > 3:
            prop_dict['physics_name'] = prop[3]
        
        # Field 4: Triggers
        if len(prop) > 4 and prop[4]:
            trigger_code = extract_trigger_code_from_source(prop[0])
            if trigger_code:
                # Parse trigger list structure
                parsed_triggers = parse_trigger_list(trigger_code)
                
                # Extract any trigger variable definitions
                trigger_vars = extract_trigger_variable_definitions(trigger_code)
                
                prop_dict['triggers'] = {
                    'raw_code': trigger_code,
                    'has_triggers': True,
                    'trigger_count': len(parsed_triggers),
                    'parsed_triggers': parsed_triggers
                }
                
                # Add variable definitions if any were found
                if trigger_vars:
                    prop_dict['triggers']['variable_definitions'] = trigger_vars
            else:
                prop_dict['triggers'] = {
                    'has_triggers': False
                }
        
        result.append(prop_dict)
    
    return result


# ============================================================================
# PART 5: CATEGORIZATION
# ============================================================================

def categorize_scene_props(scene_props_json):
    """Organize scene props by type for easier browsing"""
    
    categorized = {
        'containers': [],
        'barriers': [],
        'ai_limiters': [],
        'player_limiters': [],
        'ladders': [],
        'lights': [],
        'destructible': [],
        'moveable': [],
        'useable': [],
        'invisible': [],
        'other': []
    }
    
    for prop in scene_props_json:
        prop_type = prop.get('scene_prop_type', {}).get('name', 'unknown')
        flags = prop.get('property_flags', {}).get('decomposed', [])
        flag_names = [f['name'] for f in flags]
        
        # Categorize by type first
        if 'container' in prop_type:
            categorized['containers'].append(prop)
        elif 'barrier' in prop_type:
            categorized['barriers'].append(prop)
        elif 'ai_limiter' in prop_type:
            categorized['ai_limiters'].append(prop)
        elif 'player_limiter' in prop_type:
            categorized['player_limiters'].append(prop)
        elif 'ladder' in prop_type:
            categorized['ladders'].append(prop)
        # Then by property flags
        elif 'sokf_invisible' in flag_names:
            categorized['invisible'].append(prop)
        elif 'sokf_destructible' in flag_names:
            categorized['destructible'].append(prop)
        elif 'sokf_moveable' in flag_names:
            categorized['moveable'].append(prop)
        elif prop.get('use_time', 0) > 0:
            categorized['useable'].append(prop)
        elif 'light' in prop['id']:
            categorized['lights'].append(prop)
        else:
            categorized['other'].append(prop)
    
    return categorized


# ============================================================================
# PART 6: MAIN CONVERSION ROUTINE
# ============================================================================


def main():
    """Main conversion routine"""
    print("=" * 70)
    print("Mount & Blade Scene Props Converter")
    print("Full Data with Constant Resolution")
    print("=" * 70)
    
    try:
        # Build lookups
        print("\nBuilding constant lookups...")
        lookups = build_reverse_lookups()
        print("  - Found %d scene prop types" % len(lookups['type_flags']))
        print("  - Found %d property flags" % len(lookups['property_flags']))
        print("  - Found %d animation modes" % len(lookups['animation_modes']))
        
        # Import scene props
        try:
            from module_scene_props import scene_props
        except ImportError:
            print("ERROR: Cannot import module_scene_props.py")
            print("Make sure this script is in your Module System folder")
            return 1
        
        print("\nFound %d scene props to process" % len(scene_props))
        
        # Convert to JSON
        print("\n[1/3] Converting scene props to JSON...")
        json_props = convert_scene_props_to_json(scene_props, lookups)
        
        # Save full JSON
        print("Saving scene_props_full.json...")
        with io.open('scene_props_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_props, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported to scene_props_full.json")
        
        print("\n" + "=" * 70)
        print("Conversion complete!")
        print("=" * 70)
        print("\nFiles created:")
        print("  1. scene_props_full.json - Complete scene prop data")
        print("=" * 70)
        print("\nNOTE: Flags are decomposed into named constants")
        print("      Hit points and use time are extracted")
        print("      Triggers are stored as raw Python code")
        print("=" * 70)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())