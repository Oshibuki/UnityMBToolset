#!/usr/bin/env python3
"""Deep-compare ms_converter JSON outputs against the Windows baseline.

Usage: compare_ms_json.py <baseline_dir> <actual_dir>

Known, explainable Python 2 -> 3 difference: hex(long) in Python 2 carries a
trailing 'L' (e.g. flora flags.raw_hex, items capabilities.hex, animation /
party / scene-prop flag hex fields); Python 3 hex() does not. Those fields are
display-only, so the comparator normalizes hex strings ending in 'L' anywhere
in the document and reports the count.
"""
import glob
import json
import os
import re
import sys

_LONG_HEX = re.compile(r'^0x[0-9a-fA-F]+L$')


def normalize(obj, path=()):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(v, str) and _LONG_HEX.match(v):
                out[k] = v[:-1]
                normalized.append((path, k, v, v[:-1]))
            else:
                out[k] = normalize(v, path + (k,))
        return out
    if isinstance(obj, list):
        return [normalize(v, path + (i,)) for i, v in enumerate(obj)]
    return obj


normalized = []


def main():
    if len(sys.argv) != 3:
        print('usage: compare_ms_json.py <baseline_dir> <actual_dir>', file=sys.stderr)
        return 2
    baseline_dir, actual_dir = sys.argv[1], sys.argv[2]
    baseline_files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(baseline_dir, '*.json')))
    actual_files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(actual_dir, '*.json')))
    if baseline_files != actual_files:
        print('[compare] FAIL: file set differs')
        print('  missing:', sorted(set(baseline_files) - set(actual_files)))
        print('  extra:  ', sorted(set(actual_files) - set(baseline_files)))
        return 1

    failed = 0
    for name in baseline_files:
        with open(os.path.join(baseline_dir, name), encoding='utf-8') as f:
            baseline = normalize(json.load(f))
        with open(os.path.join(actual_dir, name), encoding='utf-8') as f:
            actual = normalize(json.load(f))
        if baseline == actual:
            entries = len(baseline) if isinstance(baseline, list) else 1
            print('[compare] OK   %-32s entries=%d' % (name, entries))
        else:
            failed += 1
            print('[compare] DIFF %s' % name)

    if normalized:
        first_path = '.'.join(str(x) for x in normalized[0][0]) + '.' + normalized[0][1]
        print('[compare] NOTE: normalized %d Python 2 long-hex value(s) (trailing L), e.g. %s'
              % (len(normalized), first_path))

    if failed:
        print('[compare] FAIL: %d/%d files differ' % (failed, len(baseline_files)))
        return 1
    print('[compare] PASS: %d JSON files match Windows baseline' % len(baseline_files))
    return 0


if __name__ == '__main__':
    sys.exit(main())
