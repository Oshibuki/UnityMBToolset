#!/usr/bin/env python3
"""Compare native Linux texconv outputs with the committed Windows baseline.

DDS: checks dimensions, format and mip count, then decodes every mip level
     (BC1/BC2/BC3 and legacy uncompressed RGB formats) and requires exact RGBA
     pixel equality.
PNG: checks RGBA8 dimensions and requires exact RGBA pixel equality (PNG
     container bytes may differ because libpng vs WIC encode differently).
"""
import glob
import os
import struct
import sys
import zlib


def rgb565_expand(c):
    r = (c >> 11) & 31
    g = (c >> 5) & 63
    b = c & 31
    return ((r * 255 + 15) // 31, (g * 255 + 31) // 63, (b * 255 + 15) // 31)


def decode_bc1_block(data, off, allow_alpha):
    c0, c1, bits = struct.unpack_from('<HHI', data, off)
    p0 = rgb565_expand(c0)
    p1 = rgb565_expand(c1)
    pal = [p0 + (255,), p1 + (255,)]
    if c0 > c1 or not allow_alpha:
        pal.append(tuple((2 * a + b) // 3 for a, b in zip(p0, p1)) + (255,))
        pal.append(tuple((a + 2 * b) // 3 for a, b in zip(p0, p1)) + (255,))
    else:
        pal.append(tuple((a + b) // 2 for a, b in zip(p0, p1)) + (255,))
        pal.append((0, 0, 0, 0))
    return [pal[(bits >> (2 * i)) & 3] for i in range(16)]


def decode_bc2_block(data, off):
    alpha_bits = struct.unpack_from('<Q', data, off)[0]
    rgb = decode_bc1_block(data, off + 8, allow_alpha=False)
    out = []
    for i in range(16):
        a = ((alpha_bits >> (4 * i)) & 0xF) * 17
        r, g, b, _ = rgb[i]
        out.append((r, g, b, a))
    return out


def decode_bc3_block(data, off):
    a0, a1 = data[off], data[off + 1]
    abits = int.from_bytes(data[off + 2:off + 8], 'little')
    if a0 > a1:
        pal = [a0, a1] + [((7 - k) * a0 + k * a1) // 7 for k in range(1, 7)]
    else:
        pal = [a0, a1] + [((5 - k) * a0 + k * a1) // 5 for k in range(1, 5)] + [0, 255]
    rgb = decode_bc1_block(data, off + 8, allow_alpha=False)
    out = []
    for i in range(16):
        a = pal[(abits >> (3 * i)) & 7]
        r, g, b, _ = rgb[i]
        out.append((r, g, b, a))
    return out


def mask_channel(value, mask):
    if mask == 0:
        return None
    shift = (mask & -mask).bit_length() - 1
    maxval = mask >> shift
    channel = (value & mask) >> shift
    return (channel * 255 + maxval // 2) // maxval if maxval else 0


def decode_dds(path):
    d = open(path, 'rb').read()
    assert d[:4] == b'DDS ', path
    h, w = struct.unpack_from('<II', d, 12)
    mips = struct.unpack_from('<I', d, 28)[0] or 1
    pf_flags, = struct.unpack_from('<I', d, 80)
    fourcc = d[84:88].decode('ascii', 'replace').rstrip('\x00') if (pf_flags & 0x4) else ''
    bits, rmask, gmask, bmask, amask = struct.unpack_from('<5I', d, 88)
    fmt = (bool(pf_flags & 0x4), fourcc, bits, rmask, gmask, bmask, amask)
    off = 128
    levels = []
    if fourcc:
        blocksize = {'DXT1': 8, 'DXT3': 16, 'DXT5': 16}[fourcc]
        for level in range(mips):
            mw, mh = max(1, w >> level), max(1, h >> level)
            bw, bh = (mw + 3) // 4, (mh + 3) // 4
            pixels = [[None] * mw for _ in range(mh)]
            for by in range(bh):
                for bx in range(bw):
                    if fourcc == 'DXT1':
                        blk = decode_bc1_block(d, off, allow_alpha=True)
                    elif fourcc == 'DXT3':
                        blk = decode_bc2_block(d, off)
                    else:
                        blk = decode_bc3_block(d, off)
                    off += blocksize
                    for y in range(4):
                        for x in range(4):
                            gx, gy = bx * 4 + x, by * 4 + y
                            if gx < mw and gy < mh:
                                pixels[gy][gx] = blk[y * 4 + x]
            levels.append((mw, mh, pixels))
    else:
        assert bits in (16, 24, 32), ('unsupported uncompressed DDS bit depth', bits)
        step = bits // 8
        for level in range(mips):
            mw, mh = max(1, w >> level), max(1, h >> level)
            pixels = [[None] * mw for _ in range(mh)]
            for y in range(mh):
                for x in range(mw):
                    pos = off + (y * mw + x) * step
                    if step == 2:
                        value = struct.unpack_from('<H', d, pos)[0]
                    elif step == 3:
                        value = d[pos] | (d[pos + 1] << 8) | (d[pos + 2] << 16)
                    else:
                        value = struct.unpack_from('<I', d, pos)[0]
                    r = mask_channel(value, rmask)
                    g = mask_channel(value, gmask)
                    b = mask_channel(value, bmask)
                    a = mask_channel(value, amask)
                    pixels[y][x] = (r, g, b, 255 if a is None else a)
            off += mw * mh * step
            levels.append((mw, mh, pixels))
    return {'w': w, 'h': h, 'mips': mips, 'fourcc': fourcc, 'fmt': fmt,
            'levels': levels, 'raw': d}


def decode_png(path):
    d = open(path, 'rb').read()
    assert d[:8] == b'\x89PNG\r\n\x1a\n', path
    pos, idat = 8, bytearray()
    ihdr = None
    while pos < len(d):
        ln = struct.unpack('>I', d[pos:pos + 4])[0]
        typ = d[pos + 4:pos + 8]
        data = d[pos + 8:pos + 8 + ln]
        if typ == b'IHDR':
            ihdr = struct.unpack('>IIBBBBB', data)
        elif typ == b'IDAT':
            idat += data
        pos += 12 + ln
    w, h, bd, ct, cm, fm, im = ihdr
    assert bd == 8 and ct == 6 and im == 0, (bd, ct, im)
    raw = zlib.decompress(bytes(idat))
    stride = w * 4
    rows, prev, p = [], bytearray(stride), 0
    for _ in range(h):
        ft = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        for i in range(stride):
            a = line[i - 4] if i >= 4 else 0
            b = prev[i]
            c = prev[i - 4] if i >= 4 else 0
            if ft == 0:
                val = line[i]
            elif ft == 1:
                val = (line[i] + a) & 0xFF
            elif ft == 2:
                val = (line[i] + b) & 0xFF
            elif ft == 3:
                val = (line[i] + ((a + b) // 2)) & 0xFF
            elif ft == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                val = (line[i] + pr) & 0xFF
            else:
                raise ValueError(f'unsupported PNG filter {ft}')
            line[i] = val
        prev = line
        rows.append([tuple(line[x * 4:x * 4 + 4]) for x in range(w)])
    return {'w': w, 'h': h, 'rows': rows}


def compare_dds(base, new):
    a, b = decode_dds(base), decode_dds(new)
    diffs = []
    for key in ('w', 'h', 'mips', 'fourcc', 'fmt'):
        if a[key] != b[key]:
            diffs.append(f'{key}: baseline={a[key]} native={b[key]}')
    if a['mips'] == b['mips'] and a['w'] == b['w'] and a['h'] == b['h']:
        for li, (la, lb) in enumerate(zip(a['levels'], b['levels'])):
            for y in range(la[1]):
                for x in range(la[0]):
                    pa, pb = la[2][y][x], lb[2][y][x]
                    if pa != pb:
                        diffs.append(f'mip{li} px({x},{y}) baseline={pa} native={pb}')
                        if len(diffs) > 6:
                            break
                if len(diffs) > 6:
                    break
    return diffs, {'levels': a['mips'], 'byte_identical': a['raw'] == b['raw']}


def compare_png(base, new):
    a, b = decode_png(base), decode_png(new)
    diffs = []
    if (a['w'], a['h']) != (b['w'], b['h']):
        return [f"dims baseline={(a['w'], a['h'])} native={(b['w'], b['h'])}"], {}
    for y in range(a['h']):
        for x in range(a['w']):
            pa, pb = a['rows'][y][x], b['rows'][y][x]
            if pa != pb:
                diffs.append(f'px({x},{y}) baseline={pa} native={pb}')
                if len(diffs) > 6:
                    break
        if len(diffs) > 6:
            break
    return diffs, {'byte_identical': open(base, 'rb').read() == open(new, 'rb').read()}


def main():
    if len(sys.argv) != 3:
        print('usage: compare_dds.py <baseline_root> <native_root>', file=sys.stderr)
        return 2
    base_root, new_root = sys.argv[1], sys.argv[2]
    ok = True
    checked = 0
    for case_dir in sorted(glob.glob(os.path.join(base_root, '*'))):
        if not os.path.isdir(case_dir):
            continue
        case = os.path.basename(case_dir)
        for base_file in sorted(glob.glob(os.path.join(case_dir, '*'))):
            name = os.path.basename(base_file)
            native_file = os.path.join(new_root, case, name)
            if not os.path.exists(native_file):
                print(f'FAIL {case}/{name}: native output missing')
                ok = False
                continue
            if name.endswith('.dds'):
                diffs, stats = compare_dds(base_file, native_file)
            elif name.endswith('.png'):
                diffs, stats = compare_png(base_file, native_file)
            else:
                print(f'FAIL {case}/{name}: unexpected baseline file')
                ok = False
                continue
            checked += 1
            if diffs:
                ok = False
                print(f'FAIL {case}/{name}: {diffs[:5]}')
            else:
                print(f'PASS {case}/{name}: {stats}')
    if checked == 0:
        print('FAIL: no baseline outputs found', file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
