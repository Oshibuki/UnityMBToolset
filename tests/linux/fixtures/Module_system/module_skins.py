# Synthetic minimal module_skins
from ID_particle_systems import *

skins = [
    ("skel_man", 1, "body_mesh", "calf_mesh", "hand_mesh", "head_mesh",
        [(0, 0, 0, 100, "face_key_1")],
        ["hair_a"], ["beard_a"], ["hair_tex"], ["beard_tex"],
        [("face_tex", 0x00FFCCAA, ["0x111111"], [0xFFFFFF, 0xEEEEEE])],
        [(0, 0)],
        "skel_human", 1.0, psys_fire, psys_smoke,
        [(0.5, 1, (1, 0), (2, 1))]),
]
