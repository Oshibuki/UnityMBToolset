# convert_skyboxes.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Skyboxes Converter
Converts Skyboxes.py to JSON with flag decomposition and color resolution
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
# SKYBOX FLAG CONSTANTS
# ============================================================================

# Time-of-day (mutually exclusive, bits 0-3)
sf_day        = 0x00000000
sf_dawn       = 0x00000001
sf_night      = 0x00000002

# Cloud density (mutually exclusive, bits 4-7)
sf_clouds_0   = 0x00000000
sf_clouds_1   = 0x00000010
sf_clouds_2   = 0x00000020
sf_clouds_3   = 0x00000030

# Rendering flags
sf_no_shadows = 0x10000000
sf_HDR        = 0x20000000

# Masks for extraction
TIME_OF_DAY_MASK = 0x0000000F
CLOUD_DENSITY_MASK = 0x000000F0


# ============================================================================
# PART 1: FLAG DECOMPOSITION
# ============================================================================

TIME_OF_DAY = {
    sf_day:   'sf_day',
    sf_dawn:  'sf_dawn',
    sf_night: 'sf_night',
}

CLOUD_DENSITY = {
    sf_clouds_0: 'sf_clouds_0',
    sf_clouds_1: 'sf_clouds_1',
    sf_clouds_2: 'sf_clouds_2',
    sf_clouds_3: 'sf_clouds_3',
}

RENDER_FLAGS = {
    sf_no_shadows: 'sf_no_shadows',
    sf_HDR:        'sf_HDR',
}


def decompose_skybox_flags(flags_value):
    """
    Decompose skybox flags into time-of-day, cloud density, and render flags.

    Time-of-day and cloud density are encoded values (not bitwise),
    while sf_no_shadows and sf_HDR are true bitwise flags.
    """
    result = {
        'raw_value': flags_value,
        'hex': hex(flags_value),
    }

    # Extract time of day (bits 0-3, encoded value)
    tod_value = flags_value & TIME_OF_DAY_MASK
    tod_name = TIME_OF_DAY.get(tod_value, 'sf_unknown_tod_%d' % tod_value)
    result['time_of_day'] = {
        'value': tod_value,
        'name': tod_name,
    }

    # Extract cloud density (bits 4-7, encoded value)
    cloud_value = flags_value & CLOUD_DENSITY_MASK
    cloud_name = CLOUD_DENSITY.get(cloud_value, 'sf_unknown_clouds_%d' % cloud_value)
    result['cloud_density'] = {
        'value': cloud_value,
        'name': cloud_name,
        'level': (cloud_value >> 4),
    }

    # Extract render flags (bitwise, bits 28+)
    render_flags = []
    if flags_value & sf_no_shadows:
        render_flags.append({
            'name': 'sf_no_shadows',
            'value': sf_no_shadows,
            'hex': hex(sf_no_shadows)
        })
    if flags_value & sf_HDR:
        render_flags.append({
            'name': 'sf_HDR',
            'value': sf_HDR,
            'hex': hex(sf_HDR)
        })

    if render_flags:
        result['render_flags'] = render_flags

    # Build symbolic string
    parts = [tod_name]
    if cloud_value != 0:
        parts.append(cloud_name)
    for f in render_flags:
        parts.append(f['name'])
    result['symbolic'] = '|'.join(parts)

    return result


# ============================================================================
# PART 2: COLOR PARSING
# ============================================================================

def parse_color_rgb(color_tuple):
    """
    Parse an (R, G, B) float color tuple.

    Skybox colors are linear float values. Sun color can exceed 1.0 (HDR).
    Ambient colors are typically small fractions (e.g. 16.0/255).
    """
    if not color_tuple or len(color_tuple) < 3:
        return None

    r, g, b = float(color_tuple[0]), float(color_tuple[1]), float(color_tuple[2])

    result = {
        'r': round(r, 6),
        'g': round(g, 6),
        'b': round(b, 6),
    }

    # Provide clamped HTML hex for preview
    r_byte = max(0, min(255, int(min(r, 1.0) * 255)))
    g_byte = max(0, min(255, int(min(g, 1.0) * 255)))
    b_byte = max(0, min(255, int(min(b, 1.0) * 255)))
    result['html_clamped'] = '#%02X%02X%02X' % (r_byte, g_byte, b_byte)

    return result


def parse_fog(fog_tuple):
    """
    Parse the fog tuple: (fog_start_distance, fog_color_argb)

    fog_color is a 32-bit ARGB value (0xAARRGGBB).
    """
    if not fog_tuple or len(fog_tuple) < 2:
        return None

    fog_start = float(fog_tuple[0])
    fog_color_raw = int(fog_tuple[1])

    # Extract ARGB components
    a = (fog_color_raw >> 24) & 0xFF
    r = (fog_color_raw >> 16) & 0xFF
    g = (fog_color_raw >> 8) & 0xFF
    b = fog_color_raw & 0xFF

    return {
        'start_distance': fog_start,
        'color': {
            'raw_value': fog_color_raw,
            'hex': '0x%08X' % fog_color_raw,
            'argb': [a, r, g, b],
            'html': '#%02X%02X%02X' % (r, g, b),
        }
    }


# ============================================================================
# PART 3: MAIN CONVERSION
# ============================================================================

def convert_skyboxes_to_json(skyboxes_list):
    """Convert skyboxes list to structured JSON format"""
    result = []

    for index, skybox in enumerate(skyboxes_list):
        sky_dict = {}

        # Field 0: Mesh name
        sky_dict['mesh_name'] = skybox[0]
        sky_dict['index'] = index

        # Field 1: Flags
        if len(skybox) > 1:
            sky_dict['flags'] = decompose_skybox_flags(skybox[1])

        # Field 2: Sun heading (degrees)
        if len(skybox) > 2:
            sky_dict['sun_heading'] = float(skybox[2])

        # Field 3: Sun altitude (degrees)
        if len(skybox) > 3:
            sky_dict['sun_altitude'] = float(skybox[3])

        # Field 4: Flare strength
        if len(skybox) > 4:
            sky_dict['flare_strength'] = float(skybox[4])

        # Field 5: Post-effects preset
        if len(skybox) > 5:
            sky_dict['postfx'] = skybox[5]

        # Field 6: Sun color (R, G, B)
        if len(skybox) > 6:
            sky_dict['sun_color'] = parse_color_rgb(skybox[6])

        # Field 7: Hemisphere color (R, G, B)
        if len(skybox) > 7:
            sky_dict['hemi_color'] = parse_color_rgb(skybox[7])

        # Field 8: Ambient color (R, G, B)
        if len(skybox) > 8:
            sky_dict['ambient_color'] = parse_color_rgb(skybox[8])

        # Field 9: Fog (start_distance, color_argb)
        if len(skybox) > 9:
            sky_dict['fog'] = parse_fog(skybox[9])

        result.append(sky_dict)

    return result


# ============================================================================
# PART 4: CATEGORIZATION
# ============================================================================

def categorize_skyboxes(skyboxes_json):
    """Organize skyboxes by time-of-day and HDR status"""

    categories = {
        'day': [],
        'dawn': [],
        'night': [],
    }

    for skybox in skyboxes_json:
        tod = skybox.get('flags', {}).get('time_of_day', {}).get('name', '')

        if tod == 'sf_day':
            categories['day'].append(skybox)
        elif tod == 'sf_dawn':
            categories['dawn'].append(skybox)
        elif tod == 'sf_night':
            categories['night'].append(skybox)

    return categories


# ============================================================================
# PART 5: IMPORT SKYBOXES
# ============================================================================

def import_skyboxes():
    """
    Import skyboxes from the source file.

    The original Skyboxes.py runs save_skyboxes() and print statements on import,
    so we use execfile with a patched environment to suppress side effects.
    """
    import os

    # Prefer a module already loaded through ms_converter's Python 2 compatibility preload.
    for module_name in ('Skyboxes', 'module_skyboxes', 'skyboxes'):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, 'skyboxes'):
            return module.skyboxes

    try:
        from _py2compat import exec_source_file
    except ImportError:
        exec_source_file = None

    for candidate in ['Skyboxes.py', 'module_skyboxes.py']:
        if os.path.exists(candidate):
            try:
                # Build a namespace with patched builtins to suppress writes
                import builtins
                original_open = builtins.open

                class DummyFile(object):
                    def write(self, s): pass
                    def close(self): pass
                    def __enter__(self): return self
                    def __exit__(self, exc_type, exc_val, exc_tb): pass

                def safe_open(name, mode='r', *args, **kwargs):
                    if 'w' in mode or 'a' in mode:
                        return DummyFile()
                    return original_open(name, mode)

                builtins.open = safe_open

                namespace = {}
                if exec_source_file is not None:
                    exec_source_file(candidate, namespace)
                else:
                    exec(compile(open(candidate, "rb").read(), candidate, 'exec'), namespace)

                builtins.open = original_open

                if 'skyboxes' in namespace:
                    return namespace['skyboxes']

            except Exception as e:
                # Restore open in case of error
                if 'original_open' in locals():
                    builtins.open = original_open
                print("  WARNING: Failed to load %s: %s" % (candidate, e))

    return None


# ============================================================================
# PART 6: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Skyboxes Converter")
    print("=" * 60)

    try:
        # Import skyboxes
        print("\nImporting skyboxes...")
        skyboxes = import_skyboxes()

        if skyboxes is None:
            print("ERROR: Cannot find skyboxes data")
            print("Make sure Skyboxes.py or module_skyboxes.py is in the current directory")
            return 1

        print("Found %d skybox entries to process" % len(skyboxes))

        # Convert to JSON
        print("\nConverting skyboxes to JSON...")
        json_skyboxes = convert_skyboxes_to_json(skyboxes)

        # Save full data
        print("Saving skyboxes_full.json...")
        with io.open('skyboxes_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_skyboxes, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d skybox entries" % len(json_skyboxes))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'skyboxes_full.json')
        shutil.copy2('skyboxes_full.json', dest)
        print("  COPIED:  %s" % dest)

        # Print summary by category
        categories = categorize_skyboxes(json_skyboxes)
        print("\nSkybox summary:")
        for cat_name, entries in sorted(categories.items()):
            if entries:
                hdr_count = sum(
                    1 for e in entries
                    if any(
                        f.get('name') == 'sf_HDR'
                        for f in e.get('flags', {}).get('render_flags', [])
                    )
                )
                ldr_count = len(entries) - hdr_count
                print("  - %s: %d entries (%d LDR, %d HDR)" % (
                    cat_name, len(entries), ldr_count, hdr_count
                ))

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - skyboxes_full.json")
        print("  - converted/skyboxes_full.json")
        print("\nNOTE: Sun/ambient colors are linear float values.")
        print("      Fog color is 32-bit ARGB (0xAARRGGBB).")
        print("      HDR entries duplicate LDR entries with sf_HDR flag.")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
