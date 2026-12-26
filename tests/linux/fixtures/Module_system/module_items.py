# Synthetic minimal module_items
from header_items import *
from header_item_modifiers import *
from module_constants import *
from ID_sounds import *
from ID_meshes import *

items = [
    ["itm_dummy", "Dummy Sword", [("mesh_sword", 0)], itp_type_one_handed_wpn | itp_merchandise | itp_primary, itc_parry_onehanded, 100, weight(2)|spd_rtng(100)|swing_damage(20,cut), imodbit_balanced, [(ti_on_item_use, [(play_sound, snd_click)])], [fac_kingdom_1]],
    ("itm_axe", "Axe", [("mesh_axe", ixmesh_carry)], itp_type_two_handed_wpn, 0, 50, 0, 0, [], []),
]
