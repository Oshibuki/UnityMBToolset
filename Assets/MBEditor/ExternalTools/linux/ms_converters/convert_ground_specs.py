# convert_ground_specs.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Ground Specs Converter
Converts Ground_specs.py / module_ground_specs.py to JSON with flag decomposition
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
# GROUND SPEC FLAG CONSTANTS
# ============================================================================

gtf_overlay    = 0x00000001  # deprecated
gtf_dusty      = 0x00000002  # controls dustiness for foot dust particle systems
gtf_has_color  = 0x00000004  # overwrite ambient color (default: 0.61, 0.72, 0.15)


# ============================================================================
# PART 1: FLAG DECOMPOSITION
# ============================================================================

GROUND_FLAGS = {
    gtf_overlay:   'gtf_overlay',
    gtf_dusty:     'gtf_dusty',
    gtf_has_color: 'gtf_has_color',
}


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
                'hex': hex(bit_value)
            })

    return active_flags


# ============================================================================
# PART 2: COLOR PARSING
# ============================================================================

def parse_color_tuple(color_tuple):
    """
    Parse an (R, G, B) float color tuple.

    Values can exceed 1.0 (e.g. snow at 1.4, 1.4, 1.4) as the engine uses
    these as multipliers against the base ambient, not clamped RGB.
    """
    if not color_tuple or len(color_tuple) < 3:
        return None

    r, g, b = float(color_tuple[0]), float(color_tuple[1]), float(color_tuple[2])

    result = {
        'r': r,
        'g': g,
        'b': b,
    }

    # Provide a clamped HTML hex for preview (clamp to 0-255)
    r_byte = max(0, min(255, int(min(r, 1.0) * 255)))
    g_byte = max(0, min(255, int(min(g, 1.0) * 255)))
    b_byte = max(0, min(255, int(min(b, 1.0) * 255)))
    result['html_clamped'] = '#%02X%02X%02X' % (r_byte, g_byte, b_byte)

    return result


# ============================================================================
# PART 3: MAIN CONVERSION
# ============================================================================

def convert_ground_specs_to_json(ground_specs_list):
    """Convert ground_specs list to structured JSON format"""
    result = []

    for index, spec in enumerate(ground_specs_list):
        spec_dict = {}

        # Field 0: Ground spec name
        spec_dict['id'] = spec[0]
        spec_dict['index'] = index
        spec_dict['ground_constant'] = 'ground_%s' % spec[0]

        # Field 1: Flags
        if len(spec) > 1:
            flags_value = spec[1]
            spec_dict['flags'] = {
                'raw_value': flags_value,
                'hex': hex(flags_value),
                'decomposed': decompose_bitwise_flags(flags_value, GROUND_FLAGS),
                'symbolic': '|'.join(
                    f['name'] for f in decompose_bitwise_flags(flags_value, GROUND_FLAGS)
                ) or '0'
            }

        # Field 2: Material name
        if len(spec) > 2:
            spec_dict['material'] = spec[2]

        # Field 3: UV scale
        if len(spec) > 3:
            spec_dict['uv_scale'] = float(spec[3])

        # Field 4: Multitex material name
        if len(spec) > 4:
            multitex = spec[4]
            spec_dict['multitex_material'] = multitex if multitex != 'none' else None

        # Field 5: Color (only when gtf_has_color is set)
        if len(spec) > 5 and (spec[1] & gtf_has_color):
            spec_dict['color'] = parse_color_tuple(spec[5])

        result.append(spec_dict)

    return result


# ============================================================================
# PART 4: IMPORT GROUND SPECS
# ============================================================================

def import_ground_specs():
    """
    Import ground_specs from the source file.

    Ground_specs.py executes save_ground_specs(), save_c_header(), and
    save_python_header() at module level on import, so we monkeypatch
    open() to suppress all file writes during import.
    """
    import os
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

    # Monkeypatch open for safe import
    builtins.open = safe_open

    try:
        # Approach 1: Direct import from Ground_specs.py
        try:
            from Ground_specs import ground_specs
            return ground_specs
        except ImportError:
            pass

        # Approach 2: Import from module_ground_specs.py (some mods)
        try:
            from module_ground_specs import ground_specs
            return ground_specs
        except ImportError:
            pass

        # Approach 3: Python 2 compatible exec fallback
        try:
            from _py2compat import exec_source_file
        except ImportError:
            exec_source_file = None
        for candidate in ['Ground_specs.py', 'module_ground_specs.py']:
            if os.path.exists(candidate):
                try:
                    namespace = {}
                    if exec_source_file is not None:
                        exec_source_file(candidate, namespace)
                    else:
                        exec(compile(open(candidate, "rb").read(), candidate, 'exec'), namespace)
                    if 'ground_specs' in namespace:
                        return namespace['ground_specs']
                except Exception as e:
                    print("  WARNING: Failed to exec %s: %s" % (candidate, e))

        return None

    finally:
        # Always restore original open
        builtins.open = original_open


# ============================================================================
# PART 5: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Ground Specs Converter")
    print("=" * 60)

    try:
        # Import ground specs
        print("\nImporting ground specs...")
        ground_specs = import_ground_specs()

        if ground_specs is None:
            print("ERROR: Cannot find ground_specs data")
            print("Make sure Ground_specs.py or module_ground_specs.py is in the current directory")
            return 1

        print("Found %d ground specs to process" % len(ground_specs))

        # Convert to JSON
        print("\nConverting ground specs to JSON...")
        json_specs = convert_ground_specs_to_json(ground_specs)

        # Save full data
        print("Saving ground_specs_full.json...")
        with io.open('ground_specs_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_specs, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d ground specs" % len(json_specs))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'ground_specs_full.json')
        shutil.copy2('ground_specs_full.json', dest)
        print("  COPIED:  %s" % dest)

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - ground_specs_full.json")
        print("  - converted/ground_specs_full.json")
        print("\nNOTE: Ground types are hardcoded in the engine.")
        print("      You cannot add new types, only modify existing ones.")
        print("      Color values can exceed 1.0 (used as ambient multipliers).")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
