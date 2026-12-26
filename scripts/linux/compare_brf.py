#!/usr/bin/env python3
"""Compare native brf_sync outputs with the committed Windows baseline.

Modes:
  compare_brf.py json <baseline.json> <native.json>
      Compare data.json semantically. Windows writes CRLF (text mode), Linux LF;
      JSON parsing removes that difference. Upstream brf_sync leaves
      BrfBodyPart::flags uninitialized for manifold primitives, so the Windows
      baseline contains nondeterministic garbage there; both sides normalize
      manifold primitive flags to 0 (the Linux build initializes them to 0).
  compare_brf.py tree <baseline_dir> <native_dir>
      Compare every exported file. JSON files use the json comparison above,
      text files (OBJ/SMD) compare after CRLF -> LF normalization, other files
      compare as bytes.
"""
import json
import os
import sys


def normalize_json(data):
    for body in data.get('bodies', []) or []:
        for prim in body.get('primitives', []) or []:
            if prim.get('type') == 'manifold':
                prim['flags'] = 0
    return data


def load_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return normalize_json(json.load(f))


def compare_json(base, new):
    a = load_json(base)
    b = load_json(new)
    if a == b:
        return []
    diffs = []

    def walk(pa, pb, path):
        if type(pa) is not type(pb):
            diffs.append(f'{path}: type {type(pa).__name__} != {type(pb).__name__}')
            return
        if isinstance(pa, dict):
            for key in sorted(set(pa) | set(pb)):
                if key not in pa:
                    diffs.append(f'{path}.{key}: missing in baseline')
                elif key not in pb:
                    diffs.append(f'{path}.{key}: missing in native')
                else:
                    walk(pa[key], pb[key], f'{path}.{key}')
        elif isinstance(pa, list):
            if len(pa) != len(pb):
                diffs.append(f'{path}: length {len(pa)} != {len(pb)}')
                return
            for i, (va, vb) in enumerate(zip(pa, pb)):
                walk(va, vb, f'{path}[{i}]')
        elif pa != pb:
            diffs.append(f'{path}: baseline={pa!r} native={pb!r}')

    walk(a, b, '$')
    return diffs[:10]


def normalize_text(path):
    with open(path, 'r', encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def compare_tree(base_dir, new_dir):
    diffs = []
    base_files = set()
    new_files = set()
    for root_dir, files, names in [(base_dir, base_files, None), (new_dir, new_files, None)]:
        for cur, _, fnames in os.walk(root_dir):
            for fn in fnames:
                full = os.path.join(cur, fn)
                (base_files if root_dir == base_dir else new_files).add(
                    os.path.relpath(full, root_dir).replace(os.sep, '/'))
    for missing in sorted(base_files - new_files):
        diffs.append(f'missing in native: {missing}')
    for extra in sorted(new_files - base_files):
        diffs.append(f'extra in native: {extra}')
    for rel in sorted(base_files & new_files):
        bp, np_ = os.path.join(base_dir, rel), os.path.join(new_dir, rel)
        if rel.endswith('.json'):
            for d in compare_json(bp, np_):
                diffs.append(f'{rel}: {d}')
        elif rel.endswith(('.obj', '.smd')):
            if normalize_text(bp) != normalize_text(np_):
                diffs.append(f'{rel}: text content differs after CRLF normalization')
        else:
            if open(bp, 'rb').read() != open(np_, 'rb').read():
                diffs.append(f'{rel}: binary content differs')
    return diffs


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ('json', 'tree'):
        print('usage: compare_brf.py json|tree <baseline> <native>', file=sys.stderr)
        return 2
    mode, base, new = sys.argv[1], sys.argv[2], sys.argv[3]
    diffs = compare_json(base, new) if mode == 'json' else compare_tree(base, new)
    if diffs:
        for d in diffs:
            print(f'FAIL: {d}')
        return 1
    print(f'PASS: {mode} {os.path.basename(base)} matches Windows baseline')
    return 0


if __name__ == '__main__':
    sys.exit(main())
