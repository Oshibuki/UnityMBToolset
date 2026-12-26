# convert_parties.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Parties Converter
Converts parties to JSON with full constant resolution
"""

import json
import sys
import re
import io  # For Python 2.7 UTF-8 compatibility

# Import all the constant definitions
from header_common import *
from header_parties import *
from ID_troops import *
from ID_factions import *
from ID_party_templates import *
from ID_map_icons import *

# ============================================================================
# PART 1: BUILD REVERSE LOOKUPS
# ============================================================================

def build_reverse_lookups():
    """Create name->value mappings for all constants"""
    
    lookups = {
        'party_flags': {},       # Party flags (pf_*)
        'ai_behaviors': {},      # AI behavior constants
        'factions': {},          # Faction IDs
        'troops': {},            # Troop IDs
        'party_templates': {},   # Party template IDs
        'map_icons': {},         # Map icon constants (bits 0-7)
        'member_flags': {},      # Party member flags (pmf_*)
        'courage': {},           # Courage levels
        'aggressiveness': {},    # Aggressiveness levels
    }
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        # Party flags
        if name.startswith('pf_') and not name.endswith('_mask') and not name.endswith('_bits') and not name.endswith('_multiplier'):
            lookups['party_flags'][value] = name
        
        # AI behaviors
        elif name.startswith('ai_bhvr_'):
            lookups['ai_behaviors'][value] = name
        
        # Factions
        elif name.startswith('fac_'):
            lookups['factions'][value] = name
        
        # Troops
        elif name.startswith('trp_'):
            lookups['troops'][value] = name
        
        # Party templates
        elif name.startswith('pt_'):
            lookups['party_templates'][value] = name
        
        # Map icons (these are encoded values in bits 0-7, not flags)
        elif name.startswith('icon_'):
            lookups['map_icons'][value] = name
        
        # Party member flags
        elif name.startswith('pmf_'):
            lookups['member_flags'][value] = name
        
        # Courage levels
        elif name.startswith('courage_'):
            lookups['courage'][value] = name
        
        # Aggressiveness levels
        elif name.startswith('aggressiveness_'):
            lookups['aggressiveness'][value] = name
    
    return lookups


# ============================================================================
# PART 2: FLAGS DECOMPOSITION
# ============================================================================

def extract_icon(flags_value):
    """Extract the map icon from bits 0-7 (ENCODED VALUE, not bitwise)"""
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


def decompose_personality(personality_value, lookups):
    """
    Decompose personality into courage and aggressiveness components
    
    Personality encoding:
    - Bits 0-3: Courage (values 0-15, where 8 is neutral)
    - Bits 4-7: Aggressiveness (values 0-15)
    - Bit 8: Banditness flag
    """
    courage_mask = 0x000F
    aggressiveness_mask = 0x00F0
    banditness_flag = 0x0100
    
    courage_value = personality_value & courage_mask
    aggressiveness_value = personality_value & aggressiveness_mask
    is_bandit = (personality_value & banditness_flag) != 0
    
    result = {
        'raw_value': personality_value,
        'hex': hex(personality_value),
        'courage': {
            'value': courage_value,
            'hex': hex(courage_value),
            'name': lookups['courage'].get(courage_value, 'unknown_courage'),
            'description': 'neutral' if courage_value == 8 else ('low' if courage_value < 8 else 'high')
        },
        'aggressiveness': {
            'value': aggressiveness_value,
            'hex': hex(aggressiveness_value),
            'name': lookups['aggressiveness'].get(aggressiveness_value, 'unknown_aggressiveness'),
            'level': aggressiveness_value >> 4  # Shift to get 0-15 value
        }
    }
    
    if is_bandit:
        result['banditness'] = {
            'value': banditness_flag,
            'hex': hex(banditness_flag),
            'name': 'banditness'
        }
    
    return result


def parse_stacks(stacks_list, lookups):
    """
    Parse party member stacks
    
    Each stack is a tuple: (troop_id, count, member_flags)
    """
    if not stacks_list:
        return []
    
    parsed_stacks = []
    
    for stack in stacks_list:
        if len(stack) < 2:
            continue
        
        troop_id = stack[0]
        count = stack[1]
        member_flags = stack[2] if len(stack) > 2 else 0
        
        stack_dict = {
            'troop_id': troop_id,
            'troop_name': lookups['troops'].get(troop_id, 'unknown_troop'),
            'count': count,
            'member_flags': {
                'raw_value': member_flags,
                'hex': hex(member_flags)
            }
        }
        
        # Decompose member flags
        if member_flags > 0:
            decomposed = decompose_bitwise_flags(member_flags, lookups['member_flags'])
            if decomposed:
                stack_dict['member_flags']['decomposed'] = decomposed
                # Add quick check for prisoner
                stack_dict['is_prisoner'] = any(f['name'] == 'pmf_is_prisoner' for f in decomposed)
        else:
            stack_dict['is_prisoner'] = False
        
        parsed_stacks.append(stack_dict)
    
    return parsed_stacks


def parse_coordinates(coord_tuple):
    """Parse coordinate tuple (x, y)"""
    if not coord_tuple or len(coord_tuple) < 2:
        return {'x': 0, 'y': 0}
    
    return {
        'x': float(coord_tuple[0]),
        'y': float(coord_tuple[1])
    }


# ============================================================================
# PART 3: PYTHON-TO-JSON CONVERTER
# ============================================================================

def convert_parties_to_json(parties_list, lookups, include_decomposed_flags=True):
    """Convert parties list to structured JSON format"""
    result = []
    
    for party in parties_list:
        party_dict = {}
        
        # Field 0: Party ID
        party_dict['id'] = party[0]
        
        # Field 1: Party Name
        if len(party) > 1:
            party_dict['name'] = party[1]
        
        # Field 2: Party flags (ICON + FLAGS)
        if len(party) > 2:
            flags_value = party[2]
            
            # Extract icon (bits 0-7)
            icon_value = extract_icon(flags_value)
            icon_name = lookups['map_icons'].get(icon_value, 'unknown_icon')
            
            party_dict['icon'] = {
                'value': icon_value,
                'hex': hex(icon_value),
                'name': icon_name
            }
            
            # Extract party flags (bits 8+)
            party_flags_only = flags_value & ~0xFF
            
            party_dict['flags'] = {
                'raw_flags_value': str(flags_value),
                'raw_flags_hex': hex(flags_value),
                'flag_bits_only_hex': hex(party_flags_only),
            }
            
            if include_decomposed_flags and party_flags_only > 0:
                decomposed = decompose_bitwise_flags(party_flags_only, lookups['party_flags'])
                if decomposed:
                    party_dict['flags']['decomposed'] = decomposed
        
        # Field 3: Menu
        if len(party) > 3:
            menu_value = party[3]
            party_dict['menu'] = {
                'value': menu_value,
                'name': 'no_menu' if menu_value == 0 else 'menu_' + str(menu_value)
            }
        
        # Field 4: Party Template
        if len(party) > 4:
            pt_value = party[4]
            party_dict['party_template'] = {
                'value': pt_value,
                'name': lookups['party_templates'].get(pt_value, 'unknown_template')
            }
        
        # Field 5: Faction
        if len(party) > 5:
            faction_value = party[5]
            party_dict['faction'] = {
                'value': faction_value,
                'name': lookups['factions'].get(faction_value, 'unknown_faction')
            }
        
        # Field 6: Personality (courage + aggressiveness + banditness)
        if len(party) > 6:
            personality_value = party[6]
            if personality_value > 0:
                party_dict['personality'] = decompose_personality(personality_value, lookups)
            else:
                party_dict['personality'] = {
                    'raw_value': 0,
                    'hex': '0x0'
                }
        
        # Field 7: AI Behavior
        if len(party) > 7:
            ai_bhvr_value = party[7]
            party_dict['ai_behavior'] = {
                'value': str(ai_bhvr_value),
                'name': lookups['ai_behaviors'].get(ai_bhvr_value, 'unknown_behavior')
            }
        
        # Field 8: AI Target Party
        if len(party) > 8:
            ai_target = party[8]
            party_dict['ai_target'] = ai_target
        
        # Field 9: Coordinates
        if len(party) > 9:
            coords = party[9]
            party_dict['coordinates'] = parse_coordinates(coords)
        
        # Field 10: Stacks (troop list)
        if len(party) > 10:
            stacks = party[10]
            party_dict['stacks'] = parse_stacks(stacks, lookups)
        
        # Field 11: Direction (optional)
        if len(party) > 11:
            party_dict['direction'] = party[11]
        
        result.append(party_dict)
    
    return result


# ============================================================================
# PART 4: CATEGORIZATION HELPERS
# ============================================================================

def categorize_parties(parties_json):
    """Categorize parties by type (towns, castles, villages, etc.)"""
    
    categories = {
        'towns': [],
        'castles': [],
        'villages': [],
        'training_grounds': [],
        'bridges': [],
        'spawn_points': [],
        'system_parties': [],
        'other': []
    }
    
    for party in parties_json:
        party_id = party.get('id', '')
        
        if party_id.startswith('town_'):
            categories['towns'].append(party)
        elif party_id.startswith('castle_'):
            categories['castles'].append(party)
        elif party_id.startswith('village_'):
            categories['villages'].append(party)
        elif 'training_ground' in party_id:
            categories['training_grounds'].append(party)
        elif party_id.startswith('Bridge_') or party_id.startswith('bridge_'):
            categories['bridges'].append(party)
        elif 'spawn_point' in party_id or 'spawn' in party_id:
            categories['spawn_points'].append(party)
        elif party_id in ['main_party', 'temp_party', 'camp_bandits', 'temp_party_2', 
                          'temp_casualties', 'temp_casualties_2', 'temp_casualties_3',
                          'temp_wounded', 'temp_killed', 'main_party_backup',
                          'encountered_party_backup', 'collective_friends_backup',
                          'player_casualties', 'enemy_casualties', 'ally_casualties',
                          'collective_enemy', 'collective_ally', 'collective_friends',
                          'total_enemy_casualties', 'routed_enemies']:
            categories['system_parties'].append(party)
        else:
            categories['other'].append(party)
    
    return categories


def create_simple_format(parties_json):
    """Create simplified format with just essential info"""
    simple = []
    
    for party in parties_json:
        simple_party = {
            'id': party.get('id'),
            'name': party.get('name'),
            'icon': party.get('icon', {}).get('name'),
            'faction': party.get('faction', {}).get('name'),
            'coordinates': party.get('coordinates'),
            'ai_behavior': party.get('ai_behavior', {}).get('name'),
            'num_stacks': len(party.get('stacks', []))
        }
        
        # Add flag names if available
        if 'flags' in party and 'decomposed' in party['flags']:
            simple_party['flags'] = [f['name'] for f in party['flags']['decomposed']]
        
        simple.append(simple_party)
    
    return simple


# ============================================================================
# PART 5: MAIN CONVERSION ROUTINES
# ============================================================================


def main():
    """Main conversion routine"""
    print("=" * 70)
    print("Mount & Blade Parties Converter")
    print("Full Party Data with Constant Resolution")
    print("=" * 70)
    
    try:
        # Build lookups
        print("\nBuilding constant lookups...")
        lookups = build_reverse_lookups()
        print("  - Found %d party flags" % len(lookups['party_flags']))
        print("  - Found %d AI behaviors" % len(lookups['ai_behaviors']))
        print("  - Found %d factions" % len(lookups['factions']))
        print("  - Found %d troops" % len(lookups['troops']))
        print("  - Found %d map icons" % len(lookups['map_icons']))
        
        # Import parties
        try:
            from module_parties import parties
        except ImportError:
            print("ERROR: Cannot import module_parties.py")
            print("Make sure this script is in your Module System folder")
            return 1
        
        print("\nFound %d parties to process" % len(parties))
        
        # Convert to JSON
        print("\n[1/3] Converting Python to JSON...")
        json_parties = convert_parties_to_json(parties, lookups)
        
        print("Saving parties_full.json...")
        with io.open('parties_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_parties, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported to parties_full.json")
        
        print("\n" + "=" * 70)
        print("Conversion complete!")
        print("=" * 70)
        print("\nFiles created:")
        print("  1. parties_full.json - Complete party data")
        print("=" * 70)
        print("\nNOTE: Party flags, personality, and member flags")
        print("      are decomposed into named constants")
        print("=" * 70)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())