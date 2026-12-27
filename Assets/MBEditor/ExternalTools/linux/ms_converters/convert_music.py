# convert_music.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Music Converter
Converts module_music.py to JSON with flag decomposition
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
# MUSIC FLAG CONSTANTS (from header_music.py)
# ============================================================================

# Culture flags (bits 0-5, bitwise combinable)
mtf_culture_1   = 0x00000001  # Swadian
mtf_culture_2   = 0x00000002  # Vaegir
mtf_culture_3   = 0x00000004  # Khergit
mtf_culture_4   = 0x00000008  # Nord
mtf_culture_5   = 0x00000010  # Rhodok
mtf_culture_6   = 0x00000020  # Sarranid
mtf_culture_all = 0x0000003F

# Playback flags
mtf_looping                = 0x00000040
mtf_start_immediately      = 0x00000080
mtf_persist_until_finished = 0x00000100

# Situation flags
mtf_sit_tavern             = 0x00000200
mtf_sit_fight              = 0x00000400
mtf_sit_multiplayer_fight  = 0x00000800
mtf_sit_ambushed           = 0x00001000
mtf_sit_town               = 0x00002000
mtf_sit_town_infiltrate    = 0x00004000
mtf_sit_killed             = 0x00008000
mtf_sit_travel             = 0x00010000
mtf_sit_arena              = 0x00020000
mtf_sit_siege              = 0x00040000
mtf_sit_night              = 0x00080000
mtf_sit_day                = 0x00100000
mtf_sit_encounter_hostile  = 0x00200000
mtf_sit_main_title         = 0x00400000
mtf_sit_victorious         = 0x00800000
mtf_sit_feast              = 0x01000000

# Module track flag
mtf_module_track           = 0x10000000

# Culture names for display
CULTURE_NAMES = {
    mtf_culture_1: 'Swadian',
    mtf_culture_2: 'Vaegir',
    mtf_culture_3: 'Khergit',
    mtf_culture_4: 'Nord',
    mtf_culture_5: 'Rhodok',
    mtf_culture_6: 'Sarranid',
}

CULTURE_FLAGS = {
    mtf_culture_1: 'mtf_culture_1',
    mtf_culture_2: 'mtf_culture_2',
    mtf_culture_3: 'mtf_culture_3',
    mtf_culture_4: 'mtf_culture_4',
    mtf_culture_5: 'mtf_culture_5',
    mtf_culture_6: 'mtf_culture_6',
}

PLAYBACK_FLAGS = {
    mtf_looping:                'mtf_looping',
    mtf_start_immediately:      'mtf_start_immediately',
    mtf_persist_until_finished: 'mtf_persist_until_finished',
}

SITUATION_FLAGS = {
    mtf_sit_tavern:            'mtf_sit_tavern',
    mtf_sit_fight:             'mtf_sit_fight',
    mtf_sit_multiplayer_fight: 'mtf_sit_multiplayer_fight',
    mtf_sit_ambushed:          'mtf_sit_ambushed',
    mtf_sit_town:              'mtf_sit_town',
    mtf_sit_town_infiltrate:   'mtf_sit_town_infiltrate',
    mtf_sit_killed:            'mtf_sit_killed',
    mtf_sit_travel:            'mtf_sit_travel',
    mtf_sit_arena:             'mtf_sit_arena',
    mtf_sit_siege:             'mtf_sit_siege',
    mtf_sit_night:             'mtf_sit_night',
    mtf_sit_day:               'mtf_sit_day',
    mtf_sit_encounter_hostile: 'mtf_sit_encounter_hostile',
    mtf_sit_main_title:        'mtf_sit_main_title',
    mtf_sit_victorious:        'mtf_sit_victorious',
    mtf_sit_feast:             'mtf_sit_feast',
}

OTHER_FLAGS = {
    mtf_module_track: 'mtf_module_track',
}


# ============================================================================
# PART 1: FLAG DECOMPOSITION
# ============================================================================

def decompose_music_flags(flags_value):
    """Decompose music track flags into cultures, playback, situations"""
    result = {
        'raw_value': flags_value,
        'hex': hex(flags_value),
    }

    all_parts = []

    # Cultures (bits 0-5)
    cultures = []
    culture_names = []
    for bit_value, name in sorted(CULTURE_FLAGS.items()):
        if flags_value & bit_value:
            cultures.append({'name': name, 'value': bit_value, 'hex': hex(bit_value)})
            all_parts.append(name)
            culture_names.append(CULTURE_NAMES.get(bit_value, '?'))

    if cultures:
        result['cultures'] = cultures
        result['culture_names'] = culture_names
        # Check if all cultures
        if (flags_value & mtf_culture_all) == mtf_culture_all:
            result['all_cultures'] = True

    # Playback flags
    playback = []
    for bit_value, name in sorted(PLAYBACK_FLAGS.items()):
        if flags_value & bit_value:
            playback.append({'name': name, 'value': bit_value, 'hex': hex(bit_value)})
            all_parts.append(name)
    if playback:
        result['playback'] = playback

    # Situation flags
    situations = []
    for bit_value, name in sorted(SITUATION_FLAGS.items()):
        if flags_value & bit_value:
            situations.append({'name': name, 'value': bit_value, 'hex': hex(bit_value)})
            all_parts.append(name)
    if situations:
        result['situations'] = situations

    # Module track flag
    if flags_value & mtf_module_track:
        result['is_module_track'] = True
        all_parts.append('mtf_module_track')

    result['symbolic'] = '|'.join(all_parts) or '0'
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

def convert_music_to_json(tracks_list):
    """Convert tracks list to structured JSON format"""
    result = []

    for index, track in enumerate(tracks_list):
        track_dict = {}

        # Field 0: Track ID
        track_dict['id'] = track[0]
        track_dict['index'] = index

        # Field 1: Filename
        if len(track) > 1:
            track_dict['filename'] = track[1]

        # Field 2: Track flags
        if len(track) > 2:
            track_dict['flags'] = decompose_music_flags(int(track[2]))

        # Field 3: Continue flags (situations where track can keep playing)
        if len(track) > 3:
            track_dict['continue_flags'] = decompose_music_flags(int(track[3]))

        result.append(track_dict)

    return result


# ============================================================================
# PART 4: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Music Converter")
    print("=" * 60)

    try:
        # Import tracks
        print("\nImporting music tracks...")

        try:
            from module_music import tracks
        except ImportError:
            print("ERROR: Cannot find module_music.py in the current directory")
            print("Make sure you run this from the Module System directory")
            return 1

        print("Found %d tracks to process" % len(tracks))

        # Convert to JSON
        print("\nConverting music to JSON...")
        json_tracks = convert_music_to_json(tracks)
        json_tracks = ensure_unicode_recursive(json_tracks)

        # Save full data
        print("Saving music_full.json...")
        with io.open('music_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_tracks, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d tracks" % len(json_tracks))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'music_full.json')
        shutil.copy2('music_full.json', dest)
        print("  COPIED:  %s" % dest)

        # Summary
        sit_counts = {}
        for t in json_tracks:
            for s in t.get('flags', {}).get('situations', []):
                name = s['name'].replace('mtf_sit_', '')
                sit_counts[name] = sit_counts.get(name, 0) + 1

        cultured = sum(1 for t in json_tracks if t.get('flags', {}).get('cultures'))
        module_tracks = sum(1 for t in json_tracks
                           if t.get('flags', {}).get('is_module_track'))

        print("\nTrack summary:")
        print("  - Total tracks: %d" % len(json_tracks))
        print("  - Culture-specific: %d" % cultured)
        print("  - Module tracks: %d" % module_tracks)
        print("  - By situation:")
        for sit, count in sorted(sit_counts.items()):
            print("      %-22s %d" % (sit, count))

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - music_full.json")
        print("  - converted/music_full.json")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
