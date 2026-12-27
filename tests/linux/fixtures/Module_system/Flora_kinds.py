# Synthetic minimal Flora_kinds
fauna_kinds = [
    ("flora_oak", (0x00000004 | 0x00400000 | 0x04000000 | (500 << 32)),
        [("mesh_oak", "bo_oak", ("0", "0"))], 3.0, 0.5),
    ("flora_grass", (0x00000008 | 0x00080000 | (100 << 32)),
        [("mesh_grass", "0")]),
]

# Legacy Python 2 syntax/features (matching real TaleWorlds Module System files).
def _py2_xrange_probe(n):
    total = 0
    for i in xrange(n):
        total += i
    return total

_py2_probe = _py2_xrange_probe(4)
print "Exporting flora data..."
