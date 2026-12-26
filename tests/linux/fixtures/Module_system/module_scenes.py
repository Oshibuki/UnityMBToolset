# Synthetic minimal module_scenes
from header_scenes import *

scenes = [
    ("scene_town_1", sf_clouds | sf_water, "mesh_scene_town", "body_town",
        (0.0, 0.0), (100.0, 100.0), 0.5, 12345, [], ["trp_recruit"], "outer_plain"),
    ("scene_village_1", 0, "mesh_scene_village", "body_village",
        (-10.0, -20.0), (10.0, 20.0), 0.0, 0, [], [], ""),
]
