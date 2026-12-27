# Synthetic minimal Ground_specs
ground_specs = [
    ("plain", 0x00000002, "ground_plain", 1.0, "none"),
    ("snow", 0x00000004, "ground_snow", 1.5, "multitex_snow", (1.4, 1.4, 1.4)),
]

# Legacy Python 2 syntax/features (matching real TaleWorlds Module System files).
def _py2_ground_probe():
    count = 0
    for i in xrange(len(ground_specs)):
        count += 1
    return count

_py2_probe = _py2_ground_probe()
print "Exporting ground spec data..."
