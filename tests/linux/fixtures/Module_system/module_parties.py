# Synthetic minimal module_parties
from header_parties import *
from ID_troops import *
from ID_factions import *
from ID_party_templates import *
from ID_map_icons import *

parties = [
    ("town_1", "Town One", icon_town | pf_besieging, 0, pt_village, fac_kingdom_1,
        soldier_personality, ai_bhvr_hold, "town_2", (10.5, 20.25),
        [(trp_recruit, 10, pmf_is_prisoner), (trp_footman, 5, 0)], 1.5),
    ("village_1", "Village One", icon_village, 0, pt_village, fac_commoners,
        0, ai_bhvr_travel_to_point, "town_1", (1.0, 2.0), [], 0.0),
]
