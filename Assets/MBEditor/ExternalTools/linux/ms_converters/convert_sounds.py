# convert_sounds.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Sounds Converter
Converts module_sounds.py to JSON with flag decomposition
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
# SOUND FLAG CONSTANTS (from header_sounds.py)
# ============================================================================

# Bitwise flags (bits 0-3 and bit 20)
sf_2d                      = 0x00000001
sf_looping                 = 0x00000002
sf_start_at_random_pos     = 0x00000004
sf_stream_from_hd          = 0x00000008
sf_always_send_via_network = 0x00100000

SOUND_BITWISE_FLAGS = {
    sf_2d:                      'sf_2d',
    sf_looping:                 'sf_looping',
    sf_start_at_random_pos:     'sf_start_at_random_pos',
    sf_stream_from_hd:          'sf_stream_from_hd',
    sf_always_send_via_network: 'sf_always_send_via_network',
}

# Priority is encoded in bits 4-7 (nibble), values 1-15
PRIORITY_MASK  = 0x000000F0
PRIORITY_SHIFT = 4

# Volume is encoded in bits 8-11 (nibble), values 1-15
VOLUME_MASK  = 0x00000F00
VOLUME_SHIFT = 8


# ============================================================================
# PART 1: FLAG DECOMPOSITION
# ============================================================================

def decompose_sound_flags(flags_value):
    """Decompose sound flags into bitwise flags, priority, and volume"""
    result = {
        'raw_value': flags_value,
        'hex': hex(flags_value),
    }

    parts = []

    # Bitwise flags
    decomposed = []
    for bit_value, name in sorted(SOUND_BITWISE_FLAGS.items()):
        if flags_value & bit_value:
            decomposed.append({'name': name, 'value': bit_value, 'hex': hex(bit_value)})
            parts.append(name)
    if decomposed:
        result['decomposed'] = decomposed

    # Priority (bits 4-7, encoded nibble)
    priority = (flags_value & PRIORITY_MASK) >> PRIORITY_SHIFT
    result['priority'] = priority
    if priority > 0:
        parts.append('sf_priority_%d' % priority)

    # Volume (bits 8-11, encoded nibble)
    volume = (flags_value & VOLUME_MASK) >> VOLUME_SHIFT
    result['volume'] = volume
    if volume > 0:
        parts.append('sf_vol_%d' % volume)

    # Convenience booleans
    result['is_2d'] = bool(flags_value & sf_2d)
    result['is_looping'] = bool(flags_value & sf_looping)

    result['symbolic'] = '|'.join(parts) or '0'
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

def convert_sounds_to_json(sounds_list):
    """Convert sounds list to structured JSON format"""
    result = []

    for index, sound in enumerate(sounds_list):
        snd_dict = {}

        # Field 0: Sound ID
        snd_dict['id'] = sound[0]
        snd_dict['index'] = index

        # Field 1: Flags
        if len(sound) > 1:
            snd_dict['flags'] = decompose_sound_flags(int(sound[1]))

        # Field 2: Sample files list
        if len(sound) > 2:
            samples = list(sound[2])
            snd_dict['samples'] = samples
            snd_dict['sample_count'] = len(samples)
            snd_dict['has_samples'] = len(samples) > 0

            # Detect file format
            formats = set()
            for s in samples:
                if '.' in s:
                    formats.add(s.rsplit('.', 1)[-1].lower())
            if formats:
                snd_dict['formats'] = sorted(formats)

        result.append(snd_dict)

    return result


# ============================================================================
# PART 4: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Sounds Converter")
    print("=" * 60)

    try:
        # Import sounds
        print("\nImporting sounds...")

        try:
            from module_sounds import sounds
        except ImportError:
            print("ERROR: Cannot find module_sounds.py in the current directory")
            print("Make sure you run this from the Module System directory")
            return 1

        print("Found %d sounds to process" % len(sounds))

        # Convert to JSON
        print("\nConverting sounds to JSON...")
        json_sounds = convert_sounds_to_json(sounds)
        json_sounds = ensure_unicode_recursive(json_sounds)

        # Save full data
        print("Saving sounds_full.json...")
        with io.open('sounds_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_sounds, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d sounds" % len(json_sounds))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'sounds_full.json')
        shutil.copy2('sounds_full.json', dest)
        print("  COPIED:  %s" % dest)

        # Summary
        total_samples = sum(s.get('sample_count', 0) for s in json_sounds)
        empty = sum(1 for s in json_sounds if not s.get('has_samples'))
        is_2d = sum(1 for s in json_sounds if s.get('flags', {}).get('is_2d'))
        is_3d = len(json_sounds) - is_2d
        looping = sum(1 for s in json_sounds if s.get('flags', {}).get('is_looping'))
        multi = sum(1 for s in json_sounds if s.get('sample_count', 0) > 1)

        # Unique sample files
        all_files = set()
        for s in json_sounds:
            for f in s.get('samples', []):
                all_files.add(f)

        print("\nSound summary:")
        print("  - Total sounds: %d" % len(json_sounds))
        print("  - Total sample refs: %d" % total_samples)
        print("  - Unique sample files: %d" % len(all_files))
        print("  - Multi-sample (randomized): %d" % multi)
        print("  - Empty (no samples): %d" % empty)
        print("  - 2D sounds: %d" % is_2d)
        print("  - 3D sounds: %d" % is_3d)
        print("  - Looping: %d" % looping)

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - sounds_full.json")
        print("  - converted/sounds_full.json")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
