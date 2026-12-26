# Synthetic minimal module_animations
animations = [
    ("anim_swing", 0x10000001, 0x00010000 | 0x02000000,
        (0.5, "anim_swing", 0, 10, 0x00000100 | 0x10000000, 0, (0.0, 0.0, 0.0), 1.0),
        (0.25, "anim_swing_2", 10, 20, 0, 0, (0.5, 0.25, 0.0))),
    ("anim_idle", 0, 0,
        (1.0, "anim_idle", 0, 30, 0x00000002)),
]
