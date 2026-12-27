# convert_party_templates.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Party Templates Converter
Converts party templates to JSON with full constant resolution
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
from ID_map_icons import *

# ============================================================================
# PART 1: BUILD REVERSE LOOKUPS
# ============================================================================

def build_reverse_lookups():
    """Create name->value mappings for all constants"""
    
    lookups = {
        'party_flags': {},       # Party flags (pf_*)
        'factions': {},          # Faction IDs
        'troops': {},            # Troop IDs
        'map_icons': {},         # Map icon constants (bits 0-7)
        'member_flags': {},      # Party member flags (pmf_*)
        'courage': {},           # Courage levels
        'aggressiveness': {},    # Aggressiveness levels
        'personalities': {},     # Preset personalities
    }
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        # Party flags
        if name.startswith('pf_') and not name.endswith('_mask') and not name.endswith('_bits') and not name.endswith('_multiplier'):
            lookups['party_flags'][value] = name
        
        # Factions
        elif name.startswith('fac_'):
            lookups['factions'][value] = name
        
        # Troops
        elif name.startswith('trp_'):
            lookups['troops'][value] = name
        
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
    
    # Personality presets (manually add these)
    if 'soldier_personality' in globals():
        lookups['personalities'][globals()['soldier_personality']] = 'soldier_personality'
    if 'merchant_personality' in globals():
        lookups['personalities'][globals()['merchant_personality']] = 'merchant_personality'
    if 'escorted_merchant_personality' in globals():
        lookups['personalities'][globals()['escorted_merchant_personality']] = 'escorted_merchant_personality'
    if 'bandit_personality' in globals():
        lookups['personalities'][globals()['bandit_personality']] = 'bandit_personality'
    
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
    # Check if it's a preset personality first
    preset_name = lookups['personalities'].get(personality_value)
    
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
    
    if preset_name:
        result['preset'] = preset_name
    
    if is_bandit:
        result['banditness'] = {
            'value': banditness_flag,
            'hex': hex(banditness_flag),
            'name': 'banditness'
        }
    
    return result


def parse_template_stacks(stacks_list, lookups):
    """
    Parse party template member stacks
    
    Each stack is a tuple: (troop_id, min_count, max_count, member_flags)
    Templates use MIN/MAX ranges, not fixed counts!
    """
    if not stacks_list:
        return []
    
    parsed_stacks = []
    
    for stack in stacks_list:
        if len(stack) < 3:
            continue
        
        troop_id = stack[0]
        min_count = stack[1]
        max_count = stack[2]
        member_flags = stack[3] if len(stack) > 3 else 0
        
        stack_dict = {
            'troop_id': troop_id,
            'troop_name': lookups['troops'].get(troop_id, 'unknown_troop'),
            'min_count': min_count,
            'max_count': max_count,
            'range': '%d-%d' % (min_count, max_count),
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


# ============================================================================
# PART 3: PYTHON-TO-JSON CONVERTER
# ============================================================================

def convert_templates_to_json(templates_list, lookups, include_decomposed_flags=True):
    """Convert party templates list to structured JSON format"""
    result = []
    
    for template in templates_list:
        template_dict = {}
        
        # Field 0: Template ID
        template_dict['id'] = template[0]
        
        # Field 1: Template Name
        if len(template) > 1:
            template_dict['name'] = template[1]
        
        # Field 2: Party flags (ICON + FLAGS)
        if len(template) > 2:
            flags_value = template[2]
            
            # Extract icon (bits 0-7, ENCODED)
            icon_id = extract_icon(flags_value)
            icon_name = lookups['map_icons'].get(icon_id, 'unknown_icon')
            
            # Extract party flags only (bits 8+, BITWISE)
            party_flags_only = flags_value & ~0xFF  # Remove icon bits
            
            template_dict['icon'] = {
                'id': icon_id,
                'name': icon_name,
                'hex': hex(icon_id)
            }
            
            template_dict['flags'] = {
                'raw_value': flags_value,
                'raw_flags_hex': hex(flags_value),
                'flag_bits_only_hex': hex(party_flags_only),
            }
            
            if include_decomposed_flags and party_flags_only > 0:
                decomposed = decompose_bitwise_flags(party_flags_only, lookups['party_flags'])
                if decomposed:
                    template_dict['flags']['decomposed'] = decomposed
        
        # Field 3: Menu
        if len(template) > 3:
            menu_value = template[3]
            template_dict['menu'] = {
                'value': menu_value,
                'name': 'no_menu' if menu_value == 0 else 'menu_' + str(menu_value)
            }
        
        # Field 4: Faction
        if len(template) > 4:
            faction_value = template[4]
            template_dict['faction'] = {
                'value': faction_value,
                'name': lookups['factions'].get(faction_value, 'unknown_faction')
            }
        
        # Field 5: Personality (courage + aggressiveness + banditness)
        if len(template) > 5:
            personality_value = template[5]
            if personality_value > 0:
                template_dict['personality'] = decompose_personality(personality_value, lookups)
            else:
                template_dict['personality'] = {
                    'raw_value': 0,
                    'hex': '0x0'
                }
        
        # Field 6: Stacks (troop list with MIN/MAX ranges)
        if len(template) > 6:
            stacks = template[6]
            template_dict['stacks'] = parse_template_stacks(stacks, lookups)
            template_dict['num_stacks'] = len(template_dict['stacks'])
            
            # Calculate troop range totals
            if template_dict['stacks']:
                min_total = sum(s['min_count'] for s in template_dict['stacks'])
                max_total = sum(s['max_count'] for s in template_dict['stacks'])
                template_dict['total_troops'] = {
                    'min': min_total,
                    'max': max_total,
                    'range': '%d-%d' % (min_total, max_total)
                }
        
        result.append(template_dict)
    
    return result


# ============================================================================
# PART 4: CATEGORIZATION HELPERS
# ============================================================================

def categorize_templates(templates_json):
    """Categorize templates by type"""
    
    categories = {
        'bandits': [],
        'merchants': [],
        'military': [],
        'civilians': [],
        'quest': [],
        'reinforcements': [],
        'prisoners': [],
        'deserters': [],
        'other': []
    }
    
    for template in templates_json:
        template_id = template.get('id', '')
        template_name = template.get('name', '').lower()
        
        # Check personality
        personality = template.get('personality', {})
        preset = personality.get('preset', '')
        has_banditness = 'banditness' in personality
        
        # Check flags
        flags = template.get('flags', {})
        decomposed_flags = flags.get('decomposed', [])
        flag_names = [f['name'] for f in decomposed_flags]
        is_civilian = 'pf_civilian' in flag_names
        is_quest = 'pf_quest_party' in flag_names
        
        # Categorize based on ID, name, personality, and flags
        if has_banditness or 'bandit' in template_id or 'bandit' in template_name:
            categories['bandits'].append(template)
        elif is_quest or 'quest' in template_id:
            categories['quest'].append(template)
        elif 'merchant' in template_id or 'caravan' in template_id or preset == 'merchant_personality':
            categories['merchants'].append(template)
        elif 'reinforcement' in template_id or 'reinforce' in template_id:
            categories['reinforcements'].append(template)
        elif 'prisoner' in template_id or 'prison' in template_id:
            categories['prisoners'].append(template)
        elif 'deserter' in template_id:
            categories['deserters'].append(template)
        elif is_civilian or 'village' in template_id or 'farmer' in template_id:
            categories['civilians'].append(template)
        elif 'patrol' in template_id or 'kingdom' in template_id or 'garrison' in template_id:
            categories['military'].append(template)
        else:
            categories['other'].append(template)
    
    return categories


def create_simple_format(templates_json):
    """Create simplified format with just essential info"""
    simple = []
    
    for template in templates_json:
        simple_template = {
            'id': template.get('id'),
            'name': template.get('name'),
            'icon': template.get('icon', {}).get('name'),
            'faction': template.get('faction', {}).get('name'),
            'num_stacks': template.get('num_stacks', 0)
        }
        
        # Add personality preset if available
        personality = template.get('personality', {})
        if 'preset' in personality:
            simple_template['personality'] = personality['preset']
        else:
            # Build personality string from components
            parts = []
            if 'courage' in personality:
                parts.append(personality['courage']['name'])
            if 'aggressiveness' in personality:
                parts.append(personality['aggressiveness']['name'])
            if 'banditness' in personality:
                parts.append('banditness')
            if parts:
                simple_template['personality'] = '|'.join(parts)
        
        # Add flag names if available
        if 'flags' in template and 'decomposed' in template['flags']:
            simple_template['flags'] = [f['name'] for f in template['flags']['decomposed']]
        
        # Add troop range
        if 'total_troops' in template:
            simple_template['troop_range'] = template['total_troops']['range']
        
        # Add stack summary
        if 'stacks' in template:
            simple_template['troops'] = [
                {
                    'troop': s['troop_name'],
                    'range': s['range']
                }
                for s in template['stacks']
            ]
        
        simple.append(simple_template)
    
    return simple


# ============================================================================
# PART 5: MAIN CONVERSION ROUTINES
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 70)
    print("Mount & Blade Party Templates Converter")
    print("Full Template Data with Constant Resolution")
    print("=" * 70)
    
    try:
        # Build lookups
        print("\nBuilding constant lookups...")
        lookups = build_reverse_lookups()
        print("  - Found %d party flags" % len(lookups['party_flags']))
        print("  - Found %d factions" % len(lookups['factions']))
        print("  - Found %d troops" % len(lookups['troops']))
        print("  - Found %d map icons" % len(lookups['map_icons']))
        print("  - Found %d personality presets" % len(lookups['personalities']))
        
        # Import party templates
        try:
            from module_party_templates import party_templates
        except ImportError:
            print("ERROR: Cannot import module_party_templates.py")
            print("Make sure this script is in your Module System folder")
            return 1
        
        print("\nFound %d party templates to process" % len(party_templates))
        
        # Convert to JSON
        print("\n[1/3] Converting Python to JSON...")
        json_templates = convert_templates_to_json(party_templates, lookups)
        
        print("Saving party_templates_full.json...")
        with io.open('party_templates_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_templates, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported to party_templates_full.json")
        
        print("\n" + "=" * 70)
        print("Conversion complete!")
        print("=" * 70)
        print("\nFiles created:")
        print("  1. party_templates_full.json - Complete template data")
        print("=" * 70)
        print("\nNOTE: Templates define MIN/MAX troop ranges (not fixed counts)")
        print("      Party flags and personality are decomposed into constants")
        print("=" * 70)
        
        # Print some statistics
        print("\nTemplate Statistics:")
        total_stacks = sum(len(t.get('stacks', [])) for t in json_templates)
        avg_stacks = float(total_stacks) / len(json_templates) if json_templates else 0
        print("  - Total templates: %d" % len(json_templates))
        print("  - Total troop stacks: %d" % total_stacks)
        print("  - Average stacks per template: %.1f" % avg_stacks)
        
        # Find templates with max stacks (6 is the limit)
        max_stack_templates = [t for t in json_templates if len(t.get('stacks', [])) == 6]
        if max_stack_templates:
            print("  - Templates at max stacks (6): %d" % len(max_stack_templates))
        
        print("=" * 70)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())