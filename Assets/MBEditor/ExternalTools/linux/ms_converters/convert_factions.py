# convert_factions.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Factions Converter
Converts factions to JSON with full constant resolution
"""

import json
import sys
import re
import io  # For Python 2.7 UTF-8 compatibility

# Import all the constant definitions
from header_common import *
from header_factions import *

try:
    from module_constants import *
except ImportError:
    pass  # module_constants might not exist in all mods


# ============================================================================
# PART 1: BUILD REVERSE LOOKUPS
# ============================================================================

def build_reverse_lookups():
    """Create name->value mappings for all faction constants"""
    
    lookups = {
        'faction_flags': {},
        'factions': {},  # faction_id -> index mapping
    }
    
    # Build reverse mappings from globals()
    for name, value in list(globals().items()):
        # Faction flags
        if name.startswith('ff_'):
            lookups['faction_flags'][value] = name
    
    return lookups


def build_faction_id_lookup(factions_list):
    """
    Build a mapping of faction string IDs to their names
    This is needed for resolving relations
    
    Returns: dict of {faction_id_string: faction_name}
    """
    faction_lookup = {}
    
    for faction in factions_list:
        faction_id = faction[0]  # String ID like "kingdom_1"
        faction_name = faction[1] if len(faction) > 1 else faction_id
        faction_lookup[faction_id] = faction_name
    
    return faction_lookup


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


def decompose_faction_flags(flags_value, lookups):
    """
    Decompose faction flags value into named constants
    
    Special handling for max_player_rating encoded flags:
    - bits 8-15 (0x0000ff00) contain max rating value
    - bit 0 (0x00000001) is ff_always_hide_label
    """
    result = {
        'raw_value': flags_value,
        'hex': hex(flags_value),
        'flags': []
    }
    
    # Check for max_player_rating encoding (bits 8-15)
    max_rating_mask = 0x0000ff00
    max_rating_bits = 8
    
    rating_value = (flags_value & max_rating_mask) >> max_rating_bits
    
    if rating_value > 0:
        # This was created using max_player_rating()
        # The actual rating passed was: 100 - rating_value
        original_rating = 100 - rating_value
        result['max_player_rating'] = {
            'encoded_value': rating_value,
            'original_rating': original_rating,
            'note': 'Created via max_player_rating(%d)' % original_rating
        }
    
    # Check other flags (excluding the rating bits)
    other_flags_value = flags_value & ~max_rating_mask
    
    if other_flags_value > 0:
        decomposed = decompose_bitwise_flags(other_flags_value, lookups['faction_flags'])
        if decomposed:
            result['flags'] = decomposed
    
    return result


# ============================================================================
# PART 3: RELATIONS PARSING
# ============================================================================

def parse_relations(relations_list, faction_id_lookup):
    """
    Parse faction relations list
    
    Each relation is a tuple: (faction_id_string, relation_value)
    relation_value ranges from -1.0 (hostile) to 1.0 (allied)
    """
    if not relations_list:
        return []
    
    parsed_relations = []
    
    for relation in relations_list:
        if len(relation) >= 2:
            target_faction_id = relation[0]
            relation_value = relation[1]
            
            # Look up the faction name
            target_faction_name = faction_id_lookup.get(target_faction_id, 'Unknown')
            
            parsed_relations.append({
                'faction_id': target_faction_id,
                'faction_name': target_faction_name,
                'relation_value': relation_value,
                'relation_description': describe_relation(relation_value)
            })
    
    return parsed_relations


def describe_relation(value):
    """Provide a human-readable description of relation value"""
    if value >= 0.9:
        return 'Allied (0.9+)'
    elif value >= 0.5:
        return 'Friendly (0.5-0.9)'
    elif value >= 0.1:
        return 'Positive (0.1-0.5)'
    elif value >= -0.1:
        return 'Neutral (-0.1 to 0.1)'
    elif value >= -0.5:
        return 'Unfriendly (-0.5 to -0.1)'
    elif value >= -0.9:
        return 'Hostile (-0.9 to -0.5)'
    else:
        return 'Enemy (-0.9 or worse)'


# ============================================================================
# PART 4: RANKS PARSING
# ============================================================================

def parse_ranks(ranks_list):
    """
    Parse faction ranks list
    Ranks define the hierarchy within a faction
    """
    if not ranks_list:
        return []
    
    parsed_ranks = []
    
    for i, rank in enumerate(ranks_list):
        parsed_ranks.append({
            'index': i,
            'name': rank if isinstance(rank, str) else str(rank)
        })
    
    return parsed_ranks


# ============================================================================
# PART 5: COLOR PARSING
# ============================================================================

def parse_color(color_value):
    """
    Parse faction color (RGB hex value)
    Format: 0xRRGGBB
    """
    if color_value is None or color_value == 0:
        return None
    
    # Extract RGB components
    r = (color_value >> 16) & 0xFF
    g = (color_value >> 8) & 0xFF
    b = color_value & 0xFF
    
    return {
        'hex': '0x%06X' % color_value,
        'rgb': [r, g, b],
        'html': '#%02X%02X%02X' % (r, g, b)
    }


# ============================================================================
# PART 6: MAIN CONVERSION
# ============================================================================

def convert_factions_to_json(factions_list, lookups, faction_id_lookup):
    """Convert factions list to structured JSON format"""
    result = []
    
    for faction in factions_list:
        faction_dict = {}
        
        # Field 0: Faction ID
        faction_dict['id'] = faction[0]
        
        # Field 1: Faction Name
        if len(faction) > 1:
            faction_dict['name'] = faction[1]
        
        # Field 2: Faction Flags
        if len(faction) > 2:
            flags_value = faction[2]
            faction_dict['flags'] = decompose_faction_flags(flags_value, lookups)
        
        # Field 3: Coherence
        if len(faction) > 3:
            faction_dict['coherence'] = faction[3]
        
        # Field 4: Relations
        if len(faction) > 4:
            relations = parse_relations(faction[4], faction_id_lookup)
            if relations:
                faction_dict['relations'] = relations
        
        # Field 5: Ranks
        if len(faction) > 5:
            ranks = parse_ranks(faction[5])
            if ranks:
                faction_dict['ranks'] = ranks
        
        # Field 6: Color (optional)
        if len(faction) > 6 and faction[6]:
            color = parse_color(faction[6])
            if color:
                faction_dict['color'] = color
        
        result.append(faction_dict)
    
    return result


# ============================================================================
# PART 7: CATEGORIZATION
# ============================================================================

def categorize_factions(factions_json):
    """
    Organize factions by type/purpose
    """
    categories = {
        'system': [],       # no_faction, commoners, etc.
        'kingdoms': [],     # kingdom_1, kingdom_2, etc.
        'bandits': [],      # outlaws, mountain_bandits, etc.
        'cultures': [],     # culture_1, culture_2, etc.
        'special': [],      # player_faction, merchants, etc.
        'other': []
    }
    
    for faction in factions_json:
        faction_id = faction['id']
        
        # Categorize by ID patterns
        if faction_id.startswith('kingdom_'):
            categories['kingdoms'].append(faction)
        elif faction_id.startswith('culture_'):
            categories['cultures'].append(faction)
        elif any(x in faction_id for x in ['bandit', 'outlaw', 'deserter', 'robber']):
            categories['bandits'].append(faction)
        elif faction_id in ['no_faction', 'commoners', 'neutral', 'innocents']:
            categories['system'].append(faction)
        elif faction_id in ['player_faction', 'player_supporters_faction', 'merchants', 'manhunters']:
            categories['special'].append(faction)
        else:
            categories['other'].append(faction)
    
    return categories


# ============================================================================
# PART 8: SIMPLIFIED OUTPUT
# ============================================================================

def create_simplified_output(factions_json):
    """
    Create a simplified version with just essential info
    """
    simplified = []
    
    for faction in factions_json:
        simple_faction = {
            'id': faction['id'],
            'name': faction['name'],
            'coherence': faction.get('coherence', 0),
        }
        
        # Add color if present
        if 'color' in faction:
            simple_faction['color_html'] = faction['color']['html']
        
        # Add count of relations
        if 'relations' in faction:
            simple_faction['relations_count'] = len(faction['relations'])
        
        simplified.append(simple_faction)
    
    return simplified


# ============================================================================
# PART 9: MAIN EXECUTION
# ============================================================================


def main():
    """Main conversion routine"""
    print("=" * 70)
    print("Mount & Blade Factions Converter")
    print("Full Faction Data with Constant Resolution")
    print("=" * 70)
    
    try:
        # Build lookups
        print("\nBuilding constant lookups...")
        lookups = build_reverse_lookups()
        print("  - Found %d faction flags" % len(lookups['faction_flags']))
        
        # Import factions
        try:
            from module_factions import factions
        except ImportError:
            print("ERROR: Cannot import module_factions.py")
            print("Make sure this script is in your Module System folder")
            return 1
        
        print("\nFound %d factions to process" % len(factions))
        
        # Build faction ID lookup for resolving relations
        print("\nBuilding faction ID lookup...")
        faction_id_lookup = build_faction_id_lookup(factions)
        
        # Convert to JSON
        print("\n[1/3] Converting to full JSON...")
        json_factions = convert_factions_to_json(factions, lookups, faction_id_lookup)
        
        print("Saving factions_full.json...")
        with io.open('factions_full.json', 'w', encoding='utf-8') as f:
            # json.dump can produce str objects if content is ASCII, which io.open rejects
            # So we generate the string first, ensure it's unicode, then write
            out_str = json.dumps(json_factions, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported to factions_full.json")
        
        # Summary
        print("\n" + "=" * 70)
        print("Conversion complete!")
        print("=" * 70)
        print("\nFiles created:")
        print("  1. factions_full.json       - Complete faction data")
        print("=" * 70)
        
        return 0  # Success
        
    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1  # Error


if __name__ == '__main__':
    sys.exit(main())