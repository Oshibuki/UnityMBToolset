# Synthetic minimal module_scene_props
from header_scene_props import *
from header_operations import *
from header_triggers import *
from ID_sounds import *

scene_props = [
    ("prop_barrel", sokf_type_container | sokf_destructible | (50 << spbf_hit_points_bits) | (10 << spbf_use_time_bits),
        "mesh_barrel", "bo_barrel", [
        (ti_on_scene_prop_init, [(play_sound, snd_click)])
    ]),
    ("prop_bush", sokf_type_flora, "mesh_bush", "", []),
]
