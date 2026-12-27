# convert_troops.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Troops Converter
Converts troops to JSON with full constant resolution
"""

import json
import sys
import re
import io  # For Python 2.7 UTF-8 compatibility

# Import all the constant definitions
from header_common import *
from header_troops import *
from header_skills import *
from ID_factions import *
from ID_items import *
from ID_scenes import *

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
        'troop_flags': {},
        'factions': {},
        'scenes': {},
        'items': {},
        'skills': {},
        'attributes': {},
        'proficiencies': {},
        'personality': {},
    }
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        # Troop flags
        if name.startswith('tf_'):
            lookups['troop_flags'][value] = name
        
        # Factions
        elif name.startswith('fac_'):
            lookups['factions'][value] = name
        
        # Scenes
        elif name.startswith('scn_'):
            lookups['scenes'][value] = name
        
        # Items
        elif name.startswith('itm_'):
            lookups['items'][value] = name
        
        # Skills
        elif name.startswith('knows_'):
            lookups['skills'][value] = name
        
        # Skills (alternative format)
        elif name.startswith('skl_'):
            lookups['skills'][value] = name
            
        # Personality traits
        elif name.startswith('courage_') or name.startswith('aggresiveness_'):
            lookups['personality'][value] = name
    
    return lookups

# ============================================================================
# PART 2: ATTRIBUTE PARSING
# ============================================================================

def parse_attributes(attr_value):
    """Parse attribute value into STR/AGI/INT/CHA/LEVEL components"""
    if attr_value == 0:
        return {
            'str': 0,
            'agi': 0,
            'int': 0,
            'cha': 0,
            'level': 0,
            'raw_value':  str(attr_value)
        }
    
    # Extract components using bit shifts
    str_val = (attr_value & 0x000000FF)
    agi_val = (attr_value & 0x0000FF00) >> 8
    int_val = (attr_value & 0x00FF0000) >> 16
    cha_val = (attr_value & 0xFF000000) >> 24
    
    # Extract level (stored in upper bits)
    level_val = (attr_value >> 32) & 0xFF if attr_value > 0xFFFFFFFF else 0
    
    return {
        'str': str_val,
        'agi': agi_val,
        'int': int_val,
        'cha': cha_val,
        'level': level_val,
        'raw_value': str(attr_value)
    }

def format_attributes_symbolic(attr_value):
    """Format attributes as symbolic string like: str_6|agi_6|int_4|cha_5|level(5)"""
    parsed = parse_attributes(attr_value)
    
    if parsed['raw_value'] == 0:
        return "0"
    
    parts = []
    if parsed['str'] > 0:
        parts.append("str_{0}".format(parsed['str']))
    if parsed['agi'] > 0:
        parts.append("agi_{0}".format(parsed['agi']))
    if parsed['int'] > 0:
        parts.append("int_{0}".format(parsed['int']))
    if parsed['cha'] > 0:
        parts.append("cha_{0}".format(parsed['cha']))
    if parsed['level'] > 0:
        parts.append("level({0})".format(parsed['level']))
    
    return "|".join(parts) if parts else str(parsed['raw_value'])

# ============================================================================
# PART 3: WEAPON PROFICIENCY PARSING
# ============================================================================

def parse_weapon_proficiencies(wp_value):
    """Parse weapon proficiency value into individual weapon types"""
    if wp_value == 0:
        return {
            'one_handed': 0,
            'two_handed': 0,
            'polearm': 0,
            'archery': 0,
            'crossbow': 0,
            'throwing': 0,
            'firearm': 0,
            'raw_value': wp_value
        }
    
    # Extract proficiencies using bit masks (10 bits each)
    one_handed = (wp_value >> 0) & 0x3FF
    two_handed = (wp_value >> 10) & 0x3FF
    polearm = (wp_value >> 20) & 0x3FF
    archery = (wp_value >> 30) & 0x3FF
    crossbow = (wp_value >> 40) & 0x3FF
    throwing = (wp_value >> 50) & 0x3FF
    firearm = (wp_value >> 60) & 0x3FF
    
    return {
        'one_handed': one_handed,
        'two_handed': two_handed,
        'polearm': polearm,
        'archery': archery,
        'crossbow': crossbow,
        'throwing': throwing,
        'firearm': firearm,
        'raw_value': wp_value
    }

def format_proficiencies_symbolic(wp_value):
    """Format proficiencies as symbolic string like: wp_one_handed(55)|wp_two_handed(90)|..."""
    parsed = parse_weapon_proficiencies(wp_value)
    
    if parsed['raw_value'] == 0:
        return "0"
    
    parts = []
    if parsed['one_handed'] > 0:
        parts.append("wp_one_handed({0})".format(parsed['one_handed']))
    if parsed['two_handed'] > 0:
        parts.append("wp_two_handed({0})".format(parsed['two_handed']))
    if parsed['polearm'] > 0:
        parts.append("wp_polearm({0})".format(parsed['polearm']))
    if parsed['archery'] > 0:
        parts.append("wp_archery({0})".format(parsed['archery']))
    if parsed['crossbow'] > 0:
        parts.append("wp_crossbow({0})".format(parsed['crossbow']))
    if parsed['throwing'] > 0:
        parts.append("wp_throwing({0})".format(parsed['throwing']))
    if parsed['firearm'] > 0:
        parts.append("wp_firearm({0})".format(parsed['firearm']))
    
    return "|".join(parts) if parts else str(parsed['raw_value'])

# ============================================================================
# PART 4: SKILLS PARSING
# ============================================================================

def parse_skills(skill_value):
    """Parse skills value into individual skill levels"""
    if skill_value == 0:
        return {'raw_value': skill_value, 'skills': {}}
    
    # Skills are encoded similar to attributes but with different bit positions
    # This is a simplified version - actual implementation would need header_skills.py structure
    skills_dict = {}
    
    # Note: In actual M&B, skills are bitwise encoded
    # For now, we'll store the raw value and symbolic representation
    skills_dict['raw_value'] = skill_value
    
    return skills_dict

def format_skills_symbolic(skill_value):
    """Format skills as symbolic string - complex, returns raw value for now"""
    if skill_value == 0:
        return "0"
    
    # This would require extensive parsing of header_skills.py
    # For now, return hex representation
    return "0x{0:X}".format(skill_value)

# ============================================================================
# PART 5: FLAGS DECOMPOSITION
# ============================================================================

def decompose_flags(value, lookups):
    """Decompose bitwise flags into named constants"""
    if value == 0:
        return []
    
    flags = []
    for flag_val, flag_name in sorted(lookups['troop_flags'].items()):
        if flag_val != 0 and (value & flag_val) == flag_val:
            flags.append(flag_name)
    
    return flags

# ============================================================================
# PART 6: SCENE AND ENTRY POINT PARSING
# ============================================================================

def parse_scene_and_entry(scene_value, lookups):
    """Parse scene value to extract scene ID and entry point"""
    if scene_value == 0:
        return {
            'scene': 'scn_none',
            'entry_point': -1,
            'raw_value': scene_value
        }
    
    # Entry points are typically encoded in upper 16 bits
    # scene_id | entry(entry_point) where entry(x) = x << 16
    scene_id = scene_value & 0xFFFF
    entry_point = (scene_value >> 16) & 0xFFFF
    
    # If no entry point was set, return -1
    if entry_point == 0:
        entry_point = -1
    
    scene_name = lookups['scenes'].get(scene_id, "scn_unknown_{0}".format(scene_id))
    
    return {
        'scene': scene_name,
        'entry_point': entry_point,
        'raw_value': scene_value
    }

# ============================================================================
# PART 7: FACE CODE HANDLING
# ============================================================================

def format_face_code(face_value):
    """Format face code as hex string"""
    if face_value == 0:
        return "0x0"
    return "0x{0:048X}".format(face_value)

# ============================================================================
# PART 8: INVENTORY PARSING
# ============================================================================

def parse_inventory(inventory_list, lookups):
    """Parse inventory items into symbolic names"""
    if not inventory_list:
        return []
    
    items = []
    for item in inventory_list:
        if isinstance(item, int):
            # Look up item name
            item_name = lookups['items'].get(item, "unknown_item_{0}".format(item))
            items.append(item_name)
        else:
            # Already a string or complex structure
            items.append(str(item))
    
    return items

# ============================================================================
# PART 9: UPGRADE PATH PARSING
# ============================================================================

def parse_upgrade_definitions(module_file_path='module_troops.py'):
    """
    Parse upgrade() and upgrade2() definitions from module_troops.py
    Returns a dictionary mapping troop_id -> [upgrade_path1, upgrade_path2, ...]
    """
    import os
    import io  # For Python 2 compatibility
    
    if not os.path.exists(module_file_path):
        print(("  WARNING: Could not find {0} to parse upgrades".format(module_file_path)))
        return {}
    
    upgrades_map = {}
    
    try:
        # Use io.open for Python 2/3 compatibility
        with io.open(module_file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        print("\n  Parsing upgrade definitions...")
        print(("  Total lines in file: {0}".format(len(lines))))
        
        # Find lines containing upgrade definitions
        upgrade_lines = []
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            # Skip comments and empty lines
            if not stripped or stripped.startswith('#'):
                continue
            if 'upgrade' in stripped and 'troops' in stripped:
                upgrade_lines.append((i, stripped))
        
        print(("  Found {0} upgrade definition lines".format(len(upgrade_lines))))
        
        # Parse upgrade definitions
        # Pattern for: upgrade(troops,"from","to")
        pattern1 = r'upgrade\s*\(\s*troops\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)'
        
        # Pattern for: upgrade2(troops,"from","to1","to2")
        pattern2 = r'upgrade2\s*\(\s*troops\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)'
        
        single_count = 0
        dual_count = 0
        
        for line_num, line in upgrade_lines:
            # Try upgrade2 first (it's more specific)
            match2 = re.match(pattern2, line)
            if match2:
                from_troop = match2.group(1).strip()
                to_troop1 = match2.group(2).strip()
                to_troop2 = match2.group(3).strip()
                
                if from_troop not in upgrades_map:
                    upgrades_map[from_troop] = []
                
                if to_troop1 not in upgrades_map[from_troop]:
                    upgrades_map[from_troop].append(to_troop1)
                if to_troop2 not in upgrades_map[from_troop]:
                    upgrades_map[from_troop].append(to_troop2)
                
                dual_count += 1
                continue
            
            # Try single upgrade
            match1 = re.match(pattern1, line)
            if match1:
                from_troop = match1.group(1).strip()
                to_troop = match1.group(2).strip()
                
                if from_troop not in upgrades_map:
                    upgrades_map[from_troop] = []
                
                if to_troop not in upgrades_map[from_troop]:
                    upgrades_map[from_troop].append(to_troop)
                
                single_count += 1
        
        print("  Successfully parsed:")
        print(("    - {0} single upgrade() definitions".format(single_count)))
        print(("    - {0} dual upgrade2() definitions".format(dual_count)))
        print(("    - Total troops with upgrades: {0}".format(len(upgrades_map))))
        
        if upgrades_map:
            print("\n  Sample upgrade paths (first 5):")
            for i, (from_id, to_ids) in enumerate(list(upgrades_map.items())[:5]):
                print(("    '{0}' -> {1}".format(from_id, to_ids)))
        
        return upgrades_map
        
    except Exception as e:
        print(("  ERROR parsing upgrade definitions: {0}".format(e)))
        import traceback
        traceback.print_exc()
        return {}

# ============================================================================
# PART 9: MAIN CONVERSION FUNCTIONS
# ============================================================================

def convert_troop_to_dict(troop_tuple, lookups, upgrades_map=None):
    """Convert a single troop tuple to dictionary with symbolic names"""
    
    troop_dict = {
        'id': troop_tuple[0],
        'name': troop_tuple[1],
        'name_plural': troop_tuple[2],
    }
    
    # Flags (field 3)
    flags_value = troop_tuple[3] if len(troop_tuple) > 3 else 0
    troop_dict['flags'] = {
        'raw_value': str(flags_value),
        'decomposed': decompose_flags(flags_value, lookups),
        'symbolic': "|".join(decompose_flags(flags_value, lookups)) if decompose_flags(flags_value, lookups) else "0"
    }
    
    # Scene and Entry Point (field 4)
    scene_value = troop_tuple[4] if len(troop_tuple) > 4 else 0
    scene_data = parse_scene_and_entry(scene_value, lookups)
    troop_dict['scene'] = scene_data['scene']
    troop_dict['entry_point'] = scene_data['entry_point']
    troop_dict['scene_raw_value'] = scene_data['raw_value']
    
    # Reserved (field 5)
    troop_dict['reserved'] = troop_tuple[5] if len(troop_tuple) > 5 else 0
    
    # Faction (field 6)
    faction_value = troop_tuple[6] if len(troop_tuple) > 6 else 0
    troop_dict['faction'] = {
        'raw_value': faction_value,
        'symbolic': lookups['factions'].get(faction_value, "unknown_faction_{0}".format(faction_value))
    }
    
    # Inventory (field 7)
    inventory = troop_tuple[7] if len(troop_tuple) > 7 else []
    troop_dict['inventory'] = parse_inventory(inventory, lookups)
    
    # Attributes (field 8)
    attr_value = troop_tuple[8] if len(troop_tuple) > 8 else 0
    troop_dict['attributes'] = {
        'parsed': parse_attributes(attr_value),
        'symbolic': format_attributes_symbolic(attr_value)
    }
    
    # Weapon Proficiencies (field 9)
    wp_value = troop_tuple[9] if len(troop_tuple) > 9 else 0
    troop_dict['proficiencies'] = {
        'parsed': parse_weapon_proficiencies(wp_value),
        'symbolic': format_proficiencies_symbolic(wp_value)
    }
    
    # Skills (field 10)
    skill_value = troop_tuple[10] if len(troop_tuple) > 10 else 0
    troop_dict['skills'] = {
        'raw_value': str(skill_value),
        'symbolic': format_skills_symbolic(skill_value)
    }
    
    # Face codes (fields 11 and 12)
    face1 = troop_tuple[11] if len(troop_tuple) > 11 else 0
    face2 = troop_tuple[12] if len(troop_tuple) > 12 else 0
    
    troop_dict['face_code_1'] = format_face_code(face1)
    troop_dict['face_code_2'] = format_face_code(face2)
    
    # Troop image mesh (field 13 - optional)
    if len(troop_tuple) > 13:
        troop_dict['troop_image'] = troop_tuple[13]
    else:
        troop_dict['troop_image'] = ""
    
    # Upgrade paths (from parsed upgrade definitions)
    troop_id = troop_tuple[0]
    if upgrades_map and troop_id in upgrades_map:
        troop_dict['upgrades'] = upgrades_map[troop_id]
    else:
        troop_dict['upgrades'] = []
    
    return troop_dict

def convert_all_troops():
    """Convert all troops from module_troops.py to JSON"""
    
    print("Building reverse lookup tables...")
    lookups = build_reverse_lookups()
    
    print("Loading troops from module_troops.py...")
    from module_troops import troops
    
    print(("Found {0} troops to convert".format(len(troops))))
    
    print("Parsing upgrade definitions...")
    upgrades_map = parse_upgrade_definitions('module_troops.py')
    
    all_troops = []
    for i, troop in enumerate(troops):
        if i % 100 == 0:
            print(("  Processing troop {0}/{1}...".format(i+1, len(troops))))
        
        try:
            troop_dict = convert_troop_to_dict(troop, lookups, upgrades_map)
            all_troops.append(troop_dict)
        except Exception as e:
            troop_id = troop[0] if len(troop) > 0 else 'unknown'
            print(("  WARNING: Error processing troop {0} ({1}): {2}".format(i, troop_id, e)))
            continue
    
    return all_troops

# ============================================================================
# PART 10: CATEGORIZATION
# ============================================================================

def categorize_troops(troops_list):
    """Organize troops by type/category"""
    
    categories = {
        'heroes': [],
        'merchants': [],
        'arena_fighters': [],
        'faction_troops': {},
        'other': []
    }
    
    for troop in troops_list:
        troop_id = troop['id']
        flags = troop['flags']['decomposed']
        
        # Categorize
        if 'tf_hero' in flags:
            categories['heroes'].append(troop)
        
        if 'tf_is_merchant' in flags:
            categories['merchants'].append(troop)
        
        if 'arena' in troop_id or 'tournament' in troop_id:
            categories['arena_fighters'].append(troop)
        
        # Try to categorize by faction
        faction_name = troop['faction']['symbolic']
        if faction_name.startswith('fac_') and faction_name != 'fac_commoners':
            if faction_name not in categories['faction_troops']:
                categories['faction_troops'][faction_name] = []
            categories['faction_troops'][faction_name].append(troop)
    
    return categories

# ============================================================================
# PART 11: SIMPLE FORMAT
# ============================================================================

def create_simple_format(troops_list):
    """Create simplified troop list for quick reference"""
    
    simple_troops = []
    for troop in troops_list:
        simple = {
            'id': troop['id'],
            'name': troop['name'],
            'flags': troop['flags']['symbolic'],
            'faction': troop['faction']['symbolic'],
            'scene': troop['scene'],
            'entry_point': troop['entry_point'],
            'attributes': troop['attributes']['symbolic'],
            'proficiencies': troop['proficiencies']['symbolic'],
            'inventory_count': len(troop['inventory']),
            'upgrades': troop.get('upgrades', [])
        }
        simple_troops.append(simple)
    
    return simple_troops

# ============================================================================
# PART 12: MAIN EXECUTION
# ============================================================================

def main():
    """Main execution function"""
    print(("=" * 60))
    print("Mount & Blade Troops Converter")
    print(("=" * 60))
    print("")
    
    try:
        # Convert all troops
        all_troops = convert_all_troops()
        
        # Save full data
        print("\nSaving troops_full.json...")
        with io.open('troops_full.json', 'w', encoding='utf-8') as f:
            # Ensure all strings are unicode before dumping to avoid mixed type errors
            safe_data = ensure_unicode_recursive(all_troops)
            out_str = json.dumps(safe_data, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print(("  Saved {0} troops".format(len(all_troops))))
        
        print(("\n" + "=" * 60))
        print("CONVERSION COMPLETE!")
        print(("=" * 60))
        print("\nFiles created:")
        print("  - troops_full.json (Complete troop data)")
        print("\nAll flags, attributes, and proficiencies have been")
        print("decomposed into symbolic constants.")
        print("Scene and entry points are now separated.")
        print("Upgrade paths have been parsed and included.")
        print(("=" * 60))
        
        return 0
        
    except Exception as e:
        print(("\nERROR: {0}".format(e)))
        import traceback
        traceback.print_exc()
        return 1

if __name__ == '__main__':
    sys.exit(main())