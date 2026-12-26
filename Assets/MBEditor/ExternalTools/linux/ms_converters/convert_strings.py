# convert_strings.py
# -*- coding: utf-8 -*-
"""
Mount & Blade Strings Converter
Converts module_strings.py to JSON
"""

import json
import sys
import os
import shutil
import io  # For Python 2.7 UTF-8 compatibility
import re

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
# PART 1: UNICODE SAFETY (Python 2.7)
# ============================================================================

def ensure_unicode_recursive(obj):
    """Python 3 port: decode bytes, pass str through, recurse containers."""
    if isinstance(obj, bytes):
        try:
            return obj.decode('utf-8')
        except (UnicodeDecodeError, UnicodeEncodeError):
            return obj.decode('cp1254')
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
# PART 2: STRING ANALYSIS
# ============================================================================

# Pattern for M&B string references like {s0}, {reg1}, {s50}
MB_REF_PATTERN = re.compile(r'\{[!]?\}|\{(s\d+|reg\d+|[a-z_]+)\}')


def analyze_string(text):
    """Analyze a string for M&B variable references and special markers"""
    result = {}

    # Check for {!} prefix (non-translatable marker)
    if text.startswith('{!}'):
        result['no_translate'] = True

    # Find all variable references
    refs = []
    for match in MB_REF_PATTERN.finditer(text):
        group = match.group(1)
        if group:  # Skip bare {!}
            refs.append(group)

    if refs:
        result['references'] = refs

    return result


# ============================================================================
# PART 3: MAIN CONVERSION
# ============================================================================

def convert_strings_to_json(strings_list):
    """Convert strings list to structured JSON format"""
    result = []

    for index, string_entry in enumerate(strings_list):
        str_dict = {}

        # Field 0: String ID
        str_dict['id'] = string_entry[0]
        str_dict['index'] = index

        # Field 1: String value
        if len(string_entry) > 1:
            text = string_entry[1]
            str_dict['value'] = text

            # Analyze for references and markers
            analysis = analyze_string(text)
            if analysis.get('no_translate'):
                str_dict['no_translate'] = True
            if analysis.get('references'):
                str_dict['references'] = analysis['references']

            # String length (useful for UI sizing)
            str_dict['length'] = len(text)

        result.append(str_dict)

    return result


# ============================================================================
# PART 4: MAIN EXECUTION
# ============================================================================

def main():
    """Main conversion routine"""
    print("=" * 60)
    print("Mount & Blade Strings Converter")
    print("=" * 60)

    try:
        # Import strings
        print("\nImporting strings...")

        try:
            from module_strings import strings
        except ImportError:
            print("ERROR: Cannot find module_strings.py in the current directory")
            print("Make sure you run this from the Module System directory")
            return 1

        print("Found %d strings to process" % len(strings))

        # Convert to JSON
        print("\nConverting strings to JSON...")
        json_strings = convert_strings_to_json(strings)
        json_strings = ensure_unicode_recursive(json_strings)

        # Save full data
        print("Saving strings_full.json...")
        with io.open('strings_full.json', 'w', encoding='utf-8') as f:
            out_str = json.dumps(json_strings, indent=2, ensure_ascii=False)
            if not isinstance(out_str, str):
                out_str = str(out_str, 'utf-8')
            f.write(out_str)
        print("  SUCCESS: Exported %d strings" % len(json_strings))

        # Copy to converted folder
        if not os.path.exists(_CONVERTED_DIR):
            os.makedirs(_CONVERTED_DIR)
        dest = os.path.join(_CONVERTED_DIR, 'strings_full.json')
        shutil.copy2('strings_full.json', dest)
        print("  COPIED:  %s" % dest)

        # Summary
        no_translate = sum(1 for s in json_strings if s.get('no_translate'))
        with_refs = sum(1 for s in json_strings if s.get('references'))
        total_len = sum(s.get('length', 0) for s in json_strings)
        longest = max(json_strings, key=lambda s: s.get('length', 0))

        print("\nString summary:")
        print("  - Total strings: %d" % len(json_strings))
        print("  - Non-translatable ({!}): %d" % no_translate)
        print("  - With variable references: %d" % with_refs)
        print("  - Total character count: %d" % total_len)
        print("  - Longest string: '%s' (%d chars)" % (longest['id'], longest['length']))

        print("\n" + "=" * 60)
        print("Conversion complete!")
        print("=" * 60)
        print("\nFiles created:")
        print("  - strings_full.json")
        print("  - converted/strings_full.json")
        print("=" * 60)

        return 0

    except Exception as e:
        print("\nERROR: %s" % str(e))
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
