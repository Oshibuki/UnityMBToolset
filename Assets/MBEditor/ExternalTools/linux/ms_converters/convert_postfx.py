# convert_postfx.py
# -*- coding: utf-8 -*-
"""
Mount & Blade PostFX Converter
Converts module_postfx.py to JSON with shader parameter naming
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
# POSTFX FLAG CONSTANTS (from header_postfx.py)
# ============================================================================

fxf_highhdr = 0x00000001

POSTFX_FLAGS = {
    fxf_highhdr: 'fxf_highhdr',
}

# Tonemap operator names
TONEMAP_OPERATORS = {
    0: 'linear',
    1: 'reinhard',
    2: 'filmic',
    3: 'aces',
}


# ============================================================================
# PART 1: FLAG DECOMPOSITION
# ============================================================================

def decompose_bitwise_flags(flag_value, flag_dict):
    """Decompose bitwise flags into named constants"""
    if flag_value == 0:
        return []
    active_flags = []
    for bit_value, name in sorted(flag_dict.items()):
        if bit_value == 0:
            continue
        if (flag_value & bit_value) == bit_value:
            active_flags.append({
                'name': name,
                'value': bit_value,
                'hex': hex(bit_value),
            })
    return active_flags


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

def convert_postfx_to_json(postfx_list):
    """Convert postfx_params list to structured JSON format"""
    result = []

    for index, pfx in enumerate(postfx_list):
        pfx_dict = {}

        # Field 0: ID
        pfx_dict['id'] = pfx[0]
        pfx_dict['index'] = index

        # Field 1: Flags
        if len(pfx) > 1:
            flags_value = int(pfx[1])
            decomposed = decompose_bitwise_flags(flags_value, POSTFX_FLAGS)
            pfx_dict['flags'] = {
                'raw_value': flags_value,
                'hex': hex(flags_value),
                'decomposed': decomposed,
                'symbolic': '|'.join(f['name'] for f in decomposed) or '0',
            }

        # Field 2: Tonemap operator type
        if len(pfx) > 2:
            tonemap_value = int(pfx[2])
            pfx_dict['tonemap_operator'] = {
                'value': tonemap_value,
                'name': TONEMAP_OPERATORS.get(tonemap_value, 'unknown_%d' % tonemap_value),
            }

        # Field 3: Shader parameters 1 (PFX1)
        # [HDRRange, HDRExposureScaler, LuminanceAverageScaler, LuminanceMaxScaler]
        if len(pfx) > 3:
            p1 = pfx[3]
            pfx_dict['params1'] = {
                'hdr_range': float(p1[0]),
                'hdr_exposure_scaler': float(p1[1]),
                'luminance_average_scaler': float(p1[2]),
                'luminance_max_scaler': float(p1[3]),
                'raw': [float(v) for v in p1],
            }

        # Field 4: Shader parameters 2 (PFX2)
        # [BrightpassThreshold, BrightpassPostPower, BlurStrength, BlurAmount]
        if len(pfx) > 4:
            p2 = pfx[4]
            pfx_dict['params2'] = {
                'brightpass_threshold': float(p2[0]),
                'brightpass_post_power': float(p2[1]),
                'blur_strength': float(p2[2]),
                'blur_amount': float(p2[3]),
                'raw': [float(v) for v in p2],
            }

        # Field 5: Shader parameters 3 (PFX3)
        # [AmbientColorCoef, SunColorCoef, SpecularCoef, Reserved]
        if len(pfx) > 5:
            p3 = pfx[5]
            pfx_dict['params3'] = {
                'ambient_color_coef': float(p3[0]),
                'sun_color_coef': float(p3[1]),
                'specular_coef': float(p3[2]),
                'reserved': float(p3[3]),
                'raw': [float(v) for v in p3],
            }

        result.append(pfx_dict)

    return result


# ============================================================================
# PART 4: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade PostFX Converter")
    print("=" * 60)

    try:
        # Import postfx params
        print("\nImporting postfx params...")

        try:
            from module_postfx import postfx_params
        except ImportError:
            print("ERROR: Cannot find module_postfx.py in the current directory")
            print("Make sure you run this from the Module System directory")
            return 1

        print("Found %d postfx presets to process" % len(postfx_params))

        # Convert to JSON
        print("\nConverting postfx to JSON...")
        json_pfx = convert_postfx_to_json(postfx_params)
        json_pfx = ensure_unicode_recursive(json_pfx)

        # Save full data
        print("Saving postfx_full.json...")
        with io.open('postfx_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_pfx, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d postfx presets" % len(json_pfx))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'postfx_full.json')
        shutil.copy2('postfx_full.json', dest)
        print("  COPIED:  %s" % dest)

        # Summary
        print("\nPostFX presets:")
        for p in json_pfx:
            tonemap = p.get('tonemap_operator', {}).get('name', '?')
            print("  - %-20s  tonemap: %s" % (p['id'], tonemap))

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - postfx_full.json")
        print("  - converted/postfx_full.json")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
