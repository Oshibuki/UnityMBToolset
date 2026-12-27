# convert_animations.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Animations Converter
Converts module_animations.py to JSON with flag decomposition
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
# ANIMATION FLAG CONSTANTS (from header_animations.py)
# ============================================================================

# -- Sequence flags (arf_*) --
# Blend-in is encoded in bits 0-7 as a counter value (not bitwise).
ARF_BLEND_IN_MASK         = 0x000000FF

arf_make_walk_sound       = 0x00000100
arf_make_custom_sound     = 0x00000200
arf_two_handed_blade      = 0x01000000
arf_lancer                = 0x02000000
arf_stick_item_to_left_hand = 0x04000000
arf_cyclic                = 0x10000000
arf_use_walk_progress     = 0x20000000
arf_use_stand_progress    = 0x40000000
arf_use_inv_walk_progress = 0x80000000

ARF_FLAGS = {
    arf_make_walk_sound:       'arf_make_walk_sound',
    arf_make_custom_sound:     'arf_make_custom_sound',
    arf_two_handed_blade:      'arf_two_handed_blade',
    arf_lancer:                'arf_lancer',
    arf_stick_item_to_left_hand: 'arf_stick_item_to_left_hand',
    arf_cyclic:                'arf_cyclic',
    arf_use_walk_progress:     'arf_use_walk_progress',
    arf_use_stand_progress:    'arf_use_stand_progress',
    arf_use_inv_walk_progress: 'arf_use_inv_walk_progress',
}

# -- Master flags (amf_*) --
amf_priority_mask                  = 0x00000FFF

amf_rider_rot_bow                  = 0x00001000
amf_rider_rot_throw                = 0x00002000
amf_rider_rot_crossbow             = 0x00003000
amf_rider_rot_pistol               = 0x00004000
amf_rider_rot_overswing            = 0x00005000
amf_rider_rot_thrust               = 0x00006000
amf_rider_rot_swing_right          = 0x00007000
amf_rider_rot_swing_left           = 0x00008000
amf_rider_rot_couched_lance        = 0x00009000
amf_rider_rot_shield               = 0x0000A000
amf_rider_rot_defend               = 0x0000B000

AMF_RIDER_ROT_MASK = 0x0000F000
AMF_RIDER_ROT = {
    0x00000000: None,
    amf_rider_rot_bow:           'amf_rider_rot_bow',
    amf_rider_rot_throw:         'amf_rider_rot_throw',
    amf_rider_rot_crossbow:      'amf_rider_rot_crossbow',
    amf_rider_rot_pistol:        'amf_rider_rot_pistol',
    amf_rider_rot_overswing:     'amf_rider_rot_overswing',
    amf_rider_rot_thrust:        'amf_rider_rot_thrust',
    amf_rider_rot_swing_right:   'amf_rider_rot_swing_right',
    amf_rider_rot_swing_left:    'amf_rider_rot_swing_left',
    amf_rider_rot_couched_lance: 'amf_rider_rot_couched_lance',
    amf_rider_rot_shield:        'amf_rider_rot_shield',
    amf_rider_rot_defend:        'amf_rider_rot_defend',
}

amf_start_instantly             = 0x00010000
amf_use_cycle_period            = 0x00100000
amf_use_weapon_speed            = 0x00200000
amf_use_defend_speed            = 0x00400000
amf_accurate_body               = 0x00800000
amf_client_prediction           = 0x01000000
amf_play                        = 0x02000000
amf_keep                        = 0x04000000
amf_restart                     = 0x08000000
amf_hide_weapon                 = 0x10000000
amf_client_owner_prediction     = 0x20000000
amf_use_inertia                 = 0x40000000
amf_continue_to_next            = 0x80000000

AMF_BITWISE_FLAGS = {
    amf_start_instantly:         'amf_start_instantly',
    amf_use_cycle_period:        'amf_use_cycle_period',
    amf_use_weapon_speed:        'amf_use_weapon_speed',
    amf_use_defend_speed:        'amf_use_defend_speed',
    amf_accurate_body:           'amf_accurate_body',
    amf_client_prediction:       'amf_client_prediction',
    amf_play:                    'amf_play',
    amf_keep:                    'amf_keep',
    amf_restart:                 'amf_restart',
    amf_hide_weapon:             'amf_hide_weapon',
    amf_client_owner_prediction: 'amf_client_owner_prediction',
    amf_use_inertia:             'amf_use_inertia',
    amf_continue_to_next:        'amf_continue_to_next',
}

# -- Animation flags (acf_*) --
acf_synch_with_horse         = 0x00000001
acf_align_with_ground        = 0x00000002
acf_enforce_lowerbody        = 0x00000100
acf_enforce_rightside        = 0x00000200
acf_enforce_all              = 0x00000400
acf_parallels_for_look_slope = 0x00001000
acf_lock_camera              = 0x00002000
acf_displace_position        = 0x00004000
acf_ignore_slope             = 0x00008000
acf_thrust                   = 0x00010000
acf_right_cut                = 0x00020000
acf_left_cut                 = 0x00040000
acf_overswing                = 0x00080000
acf_rot_vertical_mask        = 0x00300000
acf_rot_vertical_bow         = 0x00100000
acf_rot_vertical_sword       = 0x00200000
acf_anim_length_mask         = 0xFF000000
acf_anim_length_bits         = 24

ACF_BITWISE_FLAGS = {
    acf_synch_with_horse:         'acf_synch_with_horse',
    acf_align_with_ground:        'acf_align_with_ground',
    acf_enforce_lowerbody:        'acf_enforce_lowerbody',
    acf_enforce_rightside:        'acf_enforce_rightside',
    acf_enforce_all:              'acf_enforce_all',
    acf_parallels_for_look_slope: 'acf_parallels_for_look_slope',
    acf_lock_camera:              'acf_lock_camera',
    acf_displace_position:        'acf_displace_position',
    acf_ignore_slope:             'acf_ignore_slope',
    acf_thrust:                   'acf_thrust',
    acf_right_cut:                'acf_right_cut',
    acf_left_cut:                 'acf_left_cut',
    acf_overswing:                'acf_overswing',
}

ACF_ROT_VERTICAL = {
    0x00000000: None,
    acf_rot_vertical_bow:   'acf_rot_vertical_bow',
    acf_rot_vertical_sword: 'acf_rot_vertical_sword',
}


# ============================================================================
# PART 1: FLAG DECOMPOSITION
# ============================================================================

def decompose_arf_flags(flags_value):
    """Decompose sequence-level arf_* flags"""
    result = {
        'raw_value': flags_value,
        'hex': hex(flags_value),
    }

    # Blend-in value (bits 0-7, encoded counter not bitwise)
    blend_in = flags_value & ARF_BLEND_IN_MASK
    if blend_in > 0:
        # blend_in value of N means arf_blend_in_(N-1) constant
        result['blend_in'] = blend_in - 1
    else:
        result['blend_in'] = 0

    # Bitwise flags
    parts = []
    decomposed = []
    for bit_value, name in sorted(ARF_FLAGS.items()):
        if (flags_value & bit_value) == bit_value:
            decomposed.append({'name': name, 'value': bit_value, 'hex': hex(bit_value)})
            parts.append(name)

    if blend_in > 0:
        parts.insert(0, 'arf_blend_in_%d' % (blend_in - 1))

    result['decomposed'] = decomposed
    result['symbolic'] = '|'.join(parts) or '0'
    return result


def decompose_amf_flags(flags_value):
    """Decompose master-level amf_* flags"""
    result = {
        'raw_value': flags_value,
        'hex': hex(flags_value),
    }

    parts = []

    # Priority (bits 0-11, encoded value)
    priority = flags_value & amf_priority_mask
    result['priority'] = priority
    if priority > 0:
        parts.append('priority(%d)' % priority)

    # Rider rotation mode (bits 12-15, encoded value)
    rider_rot_value = flags_value & AMF_RIDER_ROT_MASK
    rider_rot_name = AMF_RIDER_ROT.get(rider_rot_value)
    if rider_rot_name:
        result['rider_rotation'] = {'name': rider_rot_name, 'value': rider_rot_value, 'hex': hex(rider_rot_value)}
        parts.append(rider_rot_name)

    # Bitwise flags (bits 16+)
    decomposed = []
    for bit_value, name in sorted(AMF_BITWISE_FLAGS.items()):
        if (flags_value & bit_value) == bit_value:
            decomposed.append({'name': name, 'value': bit_value, 'hex': hex(bit_value)})
            parts.append(name)

    result['decomposed'] = decomposed
    result['symbolic'] = '|'.join(parts) or '0'
    return result


def decompose_acf_flags(flags_value):
    """Decompose animation-level acf_* flags"""
    result = {
        'raw_value': flags_value,
        'hex': hex(flags_value),
    }

    parts = []

    # Bitwise flags
    decomposed = []
    for bit_value, name in sorted(ACF_BITWISE_FLAGS.items()):
        if (flags_value & bit_value) == bit_value:
            decomposed.append({'name': name, 'value': bit_value, 'hex': hex(bit_value)})
            parts.append(name)

    # Rotation vertical mode (bits 20-21, encoded value)
    rot_vert_value = flags_value & acf_rot_vertical_mask
    rot_vert_name = ACF_ROT_VERTICAL.get(rot_vert_value)
    if rot_vert_name:
        result['rot_vertical'] = {'name': rot_vert_name, 'value': rot_vert_value, 'hex': hex(rot_vert_value)}
        parts.append(rot_vert_name)

    # Anim length (bits 24-31, encoded value)
    anim_length = (flags_value & acf_anim_length_mask) >> acf_anim_length_bits
    if anim_length > 0:
        result['anim_length'] = anim_length
        parts.append('acf_anim_length(%d)' % anim_length)

    result['decomposed'] = decomposed
    result['symbolic'] = '|'.join(parts) or '0'
    return result


# ============================================================================
# PART 2: PACK2F DECODING
# ============================================================================

def decode_pack2f(packed_value):
    """Decode a pack2f(a, b) value back to its original floats"""
    if packed_value == 0:
        return None
    a_byte = packed_value & 0xFF
    b_byte = (packed_value >> 8) & 0xFF
    a = a_byte / 255.0
    b = b_byte / 255.0
    return {'a': round(a, 4), 'b': round(b, 4), 'raw': packed_value}


# ============================================================================
# PART 3: UNICODE SAFETY (Python 2.7)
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
# PART 4: MAIN CONVERSION
# ============================================================================

def convert_sequence(seq):
    """Convert a single animation sequence to a dict"""
    seq_dict = {}

    # Field 0: Duration (seconds)
    seq_dict['duration'] = float(seq[0])

    # Field 1: Resource name
    if len(seq) > 1:
        seq_dict['resource'] = seq[1]

    # Field 2: Begin frame
    if len(seq) > 2:
        seq_dict['begin_frame'] = int(seq[2])

    # Field 3: End frame
    if len(seq) > 3:
        seq_dict['end_frame'] = int(seq[3])

    # Field 4: Sequence flags (arf_*)
    if len(seq) > 4:
        seq_dict['flags'] = decompose_arf_flags(int(seq[4]))

    # Field 5: pack2f sound trigger points (optional)
    if len(seq) > 5:
        packed = int(seq[5])
        decoded = decode_pack2f(packed)
        if decoded:
            seq_dict['sound_triggers'] = decoded
        else:
            seq_dict['sound_triggers'] = None

    # Field 6: Displacement (x, y, z) tuple (optional)
    if len(seq) > 6:
        disp = seq[6]
        if disp and (isinstance(disp, tuple) or isinstance(disp, list)):
            seq_dict['displacement'] = {
                'x': float(disp[0]),
                'y': float(disp[1]),
                'z': float(disp[2]),
            }

    # Field 7: Progress ratio (optional)
    if len(seq) > 7:
        seq_dict['progress_ratio'] = float(seq[7])

    return seq_dict


def convert_animations_to_json(animations_list):
    """Convert animations list to structured JSON format"""
    result = []

    for index, anim in enumerate(animations_list):
        anim_dict = {}

        # Field 0: Animation ID
        anim_dict['id'] = anim[0]
        anim_dict['index'] = index

        # Field 1: Animation flags (acf_*)
        if len(anim) > 1:
            anim_dict['anim_flags'] = decompose_acf_flags(int(anim[1]))

        # Field 2: Master flags (amf_*)
        if len(anim) > 2:
            anim_dict['master_flags'] = decompose_amf_flags(int(anim[2]))

        # Fields 3+: Sequences
        sequences = []
        for seq in anim[3:]:
            if isinstance(seq, (list, tuple)) and len(seq) >= 4:
                sequences.append(convert_sequence(seq))
        anim_dict['sequences'] = sequences
        anim_dict['sequence_count'] = len(sequences)

        result.append(anim_dict)

    return result


# ============================================================================
# PART 5: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Animations Converter")
    print("=" * 60)

    try:
        # Import animations
        print("\nImporting animations...")

        try:
            from module_animations import animations
        except ImportError:
            print("ERROR: Cannot find module_animations.py in the current directory")
            print("Make sure you run this from the Module System directory")
            return 1

        print("Found %d animations to process" % len(animations))

        # Convert to JSON
        print("\nConverting animations to JSON...")
        json_anims = convert_animations_to_json(animations)
        json_anims = ensure_unicode_recursive(json_anims)

        # Save full data
        print("Saving animations_full.json...")
        with io.open('animations_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_anims, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d animations" % len(json_anims))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'animations_full.json')
        shutil.copy2('animations_full.json', dest)
        print("  COPIED:  %s" % dest)

        # Summary stats
        total_seqs = sum(a['sequence_count'] for a in json_anims)
        multi_seq = sum(1 for a in json_anims if a['sequence_count'] > 1)
        cyclic = sum(1 for a in json_anims
                     if any('arf_cyclic' in s.get('flags', {}).get('symbolic', '')
                            for s in a.get('sequences', [])))

        print("\nAnimation summary:")
        print("  - Total animations: %d" % len(json_anims))
        print("  - Total sequences: %d" % total_seqs)
        print("  - Multi-sequence animations: %d" % multi_seq)
        print("  - Cyclic animations: %d" % cyclic)

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - animations_full.json")
        print("  - converted/animations_full.json")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
