# Synthetic minimal Skyboxes
skyboxes = [
    ("skybox_day", 0x00000000 | 0x00000020 | 0x20000000, 45.0, 60.0, 1.0, 0,
        (1.0, 0.9, 0.8), (0.5, 0.6, 0.7), (0.1, 0.2, 0.3), (100.0, 0x80AABBCC)),
    ("skybox_night", 0x00000002 | 0x10000000, 0.0, 30.0, 0.0, 0,
        (0.2, 0.2, 0.3), (0.05, 0.05, 0.1), (0.01, 0.01, 0.02), (50.0, 0xFF000000)),
]

# Legacy Python 2 syntax/features (matching real TaleWorlds Module System files).
print "Exporting skyboxes..."
print "Finished."
