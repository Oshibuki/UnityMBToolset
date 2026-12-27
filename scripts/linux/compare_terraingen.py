#!/usr/bin/env python3
"""Compare TerrainGenerator output against the committed Windows (Wine) baseline.

Usage: compare_terraingen.py <baseline_dir> <actual_dir>

Comparison rules (documented in docs/linux/iteration-4-verification.md):
  - layers_info.txt, region_config.txt: exact match after CRLF -> LF.
  - heightmap.txt, normals.txt, tlt_*.txt: numeric values within relative tolerance
    2e-5 (structure and number count must match exactly). Real Native terrain hashes
    show max relative drift ~9.4e-6 in heightmap.txt from MSVC vs libstdc++/libm
    floating point formatting/math, so heightmap is compared numerically like the
    normals/layer files.
  - flora.json: structural equality with numeric tolerance 1e-5.
  - Any missing or extra file is a failure.
"""
import json
import os
import re
import sys

NUM_RE = re.compile(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?")


def norm_text(data):
    return data.replace(b"\r\n", b"\n").decode("utf-8", "replace")


def cmp_numeric_text(expected, actual, tol=2e-5):
    if expected == actual:
        return None
    ne = [float(x) for x in NUM_RE.findall(expected)]
    na = [float(x) for x in NUM_RE.findall(actual)]
    if NUM_RE.sub("#", expected) != NUM_RE.sub("#", actual):
        return "non-numeric structure differs"
    if len(ne) != len(na):
        return "number count %d vs %d" % (len(ne), len(na))
    worst = 0.0
    for i, (x, y) in enumerate(zip(ne, na)):
        d = abs(x - y)
        worst = max(worst, d)
        if d > tol * max(1.0, abs(x), abs(y)):
            return "number %d: %r vs %r (diff %g)" % (i, x, y, d)
    return None


def cmp_json_value(expected, actual, path, tol=1e-5):
    if isinstance(expected, dict) and isinstance(actual, dict):
        if set(expected.keys()) != set(actual.keys()):
            missing = sorted(set(expected.keys()) - set(actual.keys()))
            extra = sorted(set(actual.keys()) - set(expected.keys()))
            return "%s: keys missing=%r extra=%r" % (path, missing, extra)
        for key in expected:
            err = cmp_json_value(expected[key], actual[key], path + "." + str(key), tol)
            if err:
                return err
        return None
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return "%s: list length %d vs %d" % (path, len(expected), len(actual))
        for i, (x, y) in enumerate(zip(expected, actual)):
            err = cmp_json_value(x, y, "%s[%d]" % (path, i), tol)
            if err:
                return err
        return None
    if isinstance(expected, bool) or isinstance(actual, bool):
        return None if expected == actual else "%s: %r vs %r" % (path, expected, actual)
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if abs(expected - actual) > tol * max(1.0, abs(expected), abs(actual)):
            return "%s: %r vs %r" % (path, expected, actual)
        return None
    if expected != actual:
        return "%s: %r vs %r" % (path, expected, actual)
    return None


def compare_dirs(baseline_dir, actual_dir):
    if not os.path.isdir(baseline_dir):
        return ["baseline directory missing: " + baseline_dir]
    if not os.path.isdir(actual_dir):
        return ["actual directory missing: " + actual_dir]
    errors = []
    baseline_files = set(os.listdir(baseline_dir))
    actual_files = set(os.listdir(actual_dir))
    for name in sorted(baseline_files - actual_files):
        errors.append("missing file: " + name)
    for name in sorted(actual_files - baseline_files):
        errors.append("unexpected file: " + name)
    for name in sorted(baseline_files & actual_files):
        pb = os.path.join(baseline_dir, name)
        pa = os.path.join(actual_dir, name)
        if name == "flora.json":
            try:
                eb = json.load(open(pb, encoding="utf-8"))
                ea = json.load(open(pa, encoding="utf-8"))
            except Exception as exc:
                errors.append("%s: invalid JSON: %s" % (name, exc))
                continue
            err = cmp_json_value(eb, ea, name)
            if err:
                errors.append(err)
            continue
        tb = norm_text(open(pb, "rb").read())
        ta = norm_text(open(pa, "rb").read())
        if name in ("layers_info.txt", "region_config.txt"):
            if tb != ta:
                errors.append("%s: text differs from baseline" % name)
        else:
            err = cmp_numeric_text(tb, ta)
            if err:
                errors.append("%s: %s" % (name, err))
    return errors


def main():
    if len(sys.argv) != 3:
        print("usage: compare_terraingen.py <baseline_dir> <actual_dir>", file=sys.stderr)
        return 2
    errors = compare_dirs(sys.argv[1], sys.argv[2])
    if errors:
        for err in errors:
            print("[compare_terraingen] FAIL: " + err, file=sys.stderr)
        return 1
    print("[compare_terraingen] OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
