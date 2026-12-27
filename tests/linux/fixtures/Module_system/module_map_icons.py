# Synthetic minimal module_map_icons
from header_map_icons import *
from ID_sounds import *

map_icons = [
    ("icon_town", mcn_no_shadow, "mesh_town_icon", 1.2, snd_swing, 0.1, 0.2, 0.0, [
        (ti_on_map_icon_init, [(play_sound, snd_swing)])
    ]),
    ("icon_village", 0, "mesh_village_icon", 1.0, 0),
]
