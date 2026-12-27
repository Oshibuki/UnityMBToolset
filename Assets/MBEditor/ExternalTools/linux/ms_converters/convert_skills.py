# convert_skills.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Skills Converter
Converts module_skills.py to JSON with flag decomposition
"""

import json
import sys
import os
import shutil
import io  # For Python 2.7 UTF-8 compatibility

# Resolve the MSJsonConverters root for the 'converted' output folder.
# Walk up from the script's location to find the project root (contains 'docs/').
def _find_project_root():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        if os.path.isdir(os.path.join(d, 'docs')):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.abspath(__file__))

_CONVERTED_DIR = os.path.join(_find_project_root(), 'converted')


# ============================================================================
# SKILL FLAG CONSTANTS (from header_skills.py)
# ============================================================================

# Base attribute (bits 0-3, encoded value)
sf_base_att_str = 0x000
sf_base_att_agi = 0x001
sf_base_att_int = 0x002
sf_base_att_cha = 0x003

BASE_ATT_MASK = 0x00F

BASE_ATTRIBUTES = {
    sf_base_att_str: 'Strength',
    sf_base_att_agi: 'Agility',
    sf_base_att_int: 'Intelligence',
    sf_base_att_cha: 'Charisma',
}

BASE_ATT_FLAGS = {
    sf_base_att_str: 'sf_base_att_str',
    sf_base_att_agi: 'sf_base_att_agi',
    sf_base_att_int: 'sf_base_att_int',
    sf_base_att_cha: 'sf_base_att_cha',
}

# Modifier flags (bitwise)
sf_effects_party = 0x010
sf_inactive      = 0x100

MODIFIER_FLAGS = {
    sf_effects_party: 'sf_effects_party',
    sf_inactive:      'sf_inactive',
}


# ============================================================================
# PART 1: FLAG DECOMPOSITION
# ============================================================================

def decompose_skill_flags(flags_value):
    """Decompose skill flags into base attribute, party effect, and inactive"""
    result = {
        'raw_value': flags_value,
        'hex': hex(flags_value),
    }

    parts = []

    # Base attribute (bits 0-3, encoded value)
    base_att = flags_value & BASE_ATT_MASK
    att_name = BASE_ATTRIBUTES.get(base_att, 'unknown_%d' % base_att)
    att_flag = BASE_ATT_FLAGS.get(base_att, 'sf_base_att_%d' % base_att)
    result['base_attribute'] = {
        'name': att_name,
        'flag': att_flag,
        'value': base_att,
    }
    parts.append(att_flag)

    # Modifier flags
    modifiers = []
    for bit_value, name in sorted(MODIFIER_FLAGS.items()):
        if flags_value & bit_value:
            modifiers.append({'name': name, 'value': bit_value, 'hex': hex(bit_value)})
            parts.append(name)
    if modifiers:
        result['modifiers'] = modifiers

    # Convenience booleans
    result['is_party_skill'] = bool(flags_value & sf_effects_party)
    result['is_inactive'] = bool(flags_value & sf_inactive)

    result['symbolic'] = '|'.join(parts)
    return result


# ============================================================================
# PART 2: UNICODE SAFETY (Python 2.7)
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
# PART 3: MAIN CONVERSION
# ============================================================================

def convert_skills_to_json(skills_list):
    """Convert skills list to structured JSON format"""
    result = []

    for index, skill in enumerate(skills_list):
        skill_dict = {}

        # Field 0: Skill ID
        skill_dict['id'] = skill[0]
        skill_dict['index'] = index

        # Field 1: Display name
        if len(skill) > 1:
            skill_dict['name'] = skill[1]

        # Field 2: Flags
        if len(skill) > 2:
            skill_dict['flags'] = decompose_skill_flags(int(skill[2]))

        # Field 3: Max level
        if len(skill) > 3:
            skill_dict['max_level'] = int(skill[3])

        # Field 4: Description
        if len(skill) > 4:
            skill_dict['description'] = skill[4]

        # Convenience: mark reserved skills
        skill_dict['is_reserved'] = skill[0].startswith('reserved')

        # Derive skill type from flags
        flags = skill_dict.get('flags', {})
        if flags.get('is_inactive'):
            skill_dict['skill_type'] = 'inactive'
        elif flags.get('is_party_skill'):
            skill_dict['skill_type'] = 'party'
        else:
            skill_dict['skill_type'] = 'personal'

        result.append(skill_dict)

    return result


# ============================================================================
# PART 4: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Skills Converter")
    print("=" * 60)

    try:
        # Import skills
        print("\nImporting skills...")

        try:
            from module_skills import skills
        except ImportError:
            print("ERROR: Cannot find module_skills.py in the current directory")
            print("Make sure you run this from the Module System directory")
            return 1

        print("Found %d skills to process" % len(skills))

        # Convert to JSON
        print("\nConverting skills to JSON...")
        json_skills = convert_skills_to_json(skills)
        json_skills = ensure_unicode_recursive(json_skills)

        # Save full data
        print("Saving skills_full.json...")
        with io.open('skills_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_skills, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d skills" % len(json_skills))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'skills_full.json')
        shutil.copy2('skills_full.json', dest)
        print("  COPIED:  %s" % dest)

        # Summary
        active = [s for s in json_skills if not s.get('flags', {}).get('is_inactive')]
        reserved = [s for s in json_skills if s.get('is_reserved')]
        party = [s for s in json_skills if s.get('skill_type') == 'party']
        personal = [s for s in json_skills if s.get('skill_type') == 'personal']

        # Count by attribute
        att_counts = {}
        for s in active:
            att = s.get('flags', {}).get('base_attribute', {}).get('name', '?')
            att_counts[att] = att_counts.get(att, 0) + 1

        print("\nSkill summary:")
        print("  - Total skills: %d" % len(json_skills))
        print("  - Active: %d" % len(active))
        print("  - Reserved/inactive: %d" % len(reserved))
        print("  - Party skills: %d" % len(party))
        print("  - Personal skills: %d" % len(personal))
        print("  - By attribute:")
        for att, count in sorted(att_counts.items()):
            print("      %-15s %d" % (att, count))

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - skills_full.json")
        print("  - converted/skills_full.json")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
