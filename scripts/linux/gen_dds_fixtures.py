#!/usr/bin/env python3
"""Generate deterministic synthetic DDS fixtures (DXT1/BC1, DXT3/BC2, DXT5/BC3).

No game assets are used: every block is derived from a simple mathematical pattern.
"""
import struct, os, sys

def rgb565(c):
    r, g, b = c
    return (((r * 31 + 127) // 255) << 11) | (((g * 63 + 127) // 255) << 5) | ((b * 31 + 127) // 255)

def expand565(c):
    r = (c >> 11) & 31
    g = (c >> 5) & 63
    b = c & 31
    return ((r * 255 + 15) // 31, (g * 255 + 31) // 63, (b * 255 + 15) // 31)

def bc1_endpoints(px, allow_three_color=True):
    rs = [p[0] for p in px]
    gs = [p[1] for p in px]
    bs = [p[2] for p in px]
    lo = (min(rs), min(gs), min(bs))
    hi = (max(rs), max(gs), max(bs))
    c0 = rgb565(hi)
    c1 = rgb565(lo)
    if not allow_three_color and c0 == c1:
        c1 = max(0, c0 - 1)
    if c0 < c1:
        c0, c1 = c1, c0
    p0 = expand565(c0)
    p1 = expand565(c1)
    if c0 > c1:
        pal = [p0, p1,
               tuple((2 * a + b) // 3 for a, b in zip(p0, p1)),
               tuple((a + 2 * b) // 3 for a, b in zip(p0, p1))]
        limit = 4
    else:
        pal = [p0, p1,
               tuple((a + b) // 2 for a, b in zip(p0, p1)),
               (0, 0, 0)]
        limit = 3
    bits = 0
    for i, p in enumerate(px):
        best = min(range(limit), key=lambda k: sum((pal[k][j] - p[j]) ** 2 for j in range(3)))
        bits |= best << (2 * i)
    return c0, c1, bits

def bc1_block(px):
    c0, c1, bits = bc1_endpoints(px)
    return struct.pack('<HHI', c0, c1, bits)

def bc1_block_mixed(px):
    c0, c1, bits = bc1_endpoints(px, allow_three_color=False)
    return struct.pack('<HHI', c0, c1, bits)

def bc2_block(px):
    a = 0
    for i, p in enumerate(px):
        a |= (p[3] >> 4) << (4 * i)
    return struct.pack('<Q', a) + bc1_block_mixed([(p[0], p[1], p[2]) for p in px])

def bc3_alpha_block(px):
    alphas = [p[3] for p in px]
    a0 = max(alphas)
    a1 = min(alphas)
    if a0 == a1:
        a1 = max(0, a0 - 1)
    if a0 > a1:
        pal = [a0, a1] + [((7 - k) * a0 + k * a1) // 7 for k in range(1, 7)]
    else:
        pal = [a0, a1] + [((5 - k) * a0 + k * a1) // 5 for k in range(1, 5)] + [0, 255]
    bits = 0
    for i, a in enumerate(alphas):
        idx = min(range(8), key=lambda k: abs(pal[k] - a))
        bits |= idx << (3 * i)
    return struct.pack('<BB', a0, a1) + bits.to_bytes(6, 'little')

def bc3_block(px):
    return bc3_alpha_block(px) + bc1_block_mixed([(p[0], p[1], p[2]) for p in px])

def encode_image(w, h, fmt, pixel_fn):
    blocks_x = (w + 3) // 4
    blocks_y = (h + 3) // 4
    out = bytearray()
    for by in range(blocks_y):
        for bx in range(blocks_x):
            px = []
            for y in range(4):
                for x in range(4):
                    gx = min(w - 1, bx * 4 + x)
                    gy = min(h - 1, by * 4 + y)
                    px.append(pixel_fn(gx, gy, w, h))
            if fmt == 'DXT1':
                out += bc1_block([(p[0], p[1], p[2]) for p in px])
            elif fmt == 'DXT3':
                out += bc2_block(px)
            elif fmt == 'DXT5':
                out += bc3_block(px)
            else:
                raise ValueError(fmt)
    return bytes(out)

def dds_header(w, h, mipcount, fourcc, data_len):
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000
    if mipcount > 1:
        flags |= 0x20000
    caps = 0x1000
    if mipcount > 1:
        caps |= 0x8 | 0x400000
    hdr = bytearray()
    hdr += b'DDS '
    hdr += struct.pack('<I', 124)
    hdr += struct.pack('<I', flags)
    hdr += struct.pack('<I', h)
    hdr += struct.pack('<I', w)
    hdr += struct.pack('<I', data_len)
    hdr += struct.pack('<I', 0)
    hdr += struct.pack('<I', mipcount)
    hdr += b'\x00' * 44
    hdr += struct.pack('<I', 32)
    hdr += struct.pack('<I', 0x4)
    hdr += fourcc.encode('ascii')
    hdr += b'\x00' * 20
    hdr += struct.pack('<I', caps)
    hdr += b'\x00' * 16
    assert len(hdr) == 128, len(hdr)
    return bytes(hdr)

def write_dds(path, w, h, fmt, mips, pixel_fn):
    base = encode_image(w, h, fmt, pixel_fn)
    data = bytearray(base)
    for (mw, mh) in mips[1:]:
        data += encode_image(mw, mh, fmt, pixel_fn)
    hdr = dds_header(w, h, len(mips), fmt, len(base))
    with open(path, 'wb') as f:
        f.write(hdr + data)

def c_grad(x, y, w, h):
    return (((x * 255) // max(1, w - 1)) if w > 1 else 0,
            ((y * 255) // max(1, h - 1)) if h > 1 else 0,
            ((x * 7 + y * 13) % 256),
            255)

def c_alpha(x, y, w, h):
    r = (x * 255) // max(1, w - 1) if w > 1 else 0
    g = (y * 255) // max(1, h - 1) if h > 1 else 0
    b = 255 - ((x + y) * 255) // max(1, (w - 1) + (h - 1)) if (w > 1 or h > 1) else 128
    a = (x * 17 + y * 29) % 256
    return (r, g, b, a)

def c_normal(x, y, w, h):
    r = 100 + (x * 80) // max(1, w - 1) if w > 1 else 128
    g = 90 + (y * 90) // max(1, h - 1) if h > 1 else 128
    b = 200 + ((x + y) % 40)
    a = 255
    return (r, g, b, a)

def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    write_dds(os.path.join(outdir, 'mip_bc1.dds'), 16, 16, 'DXT1', [(16, 16)], c_grad)
    write_dds(os.path.join(outdir, 'mip2_bc3.dds'), 16, 16, 'DXT5', [(16, 16), (8, 8)], c_alpha)
    write_dds(os.path.join(outdir, 'dim6x5_bc1.dds'), 6, 5, 'DXT1', [(6, 5)], c_grad)
    write_dds(os.path.join(outdir, 'convert_bc1.dds'), 8, 8, 'DXT1', [(8, 8)], c_grad)
    write_dds(os.path.join(outdir, 'convert_bc2.dds'), 8, 8, 'DXT3', [(8, 8)], c_alpha)
    write_dds(os.path.join(outdir, 'normal_bc3.dds'), 8, 8, 'DXT5', [(8, 8)], c_normal)

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
