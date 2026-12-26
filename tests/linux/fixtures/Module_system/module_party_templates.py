# Synthetic minimal module_party_templates
from header_parties import *
from ID_troops import *
from ID_factions import *
from ID_map_icons import *

party_templates = [
    ("pt_village", "Village", icon_village | pf_is_ship, 0, fac_commoners,
        merchant_personality, [(trp_recruit, 2, 5, pmf_follow_player), (trp_footman, 1, 2, 0)]),
]
