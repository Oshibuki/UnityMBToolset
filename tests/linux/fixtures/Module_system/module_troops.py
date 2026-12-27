# Synthetic minimal module_troops
from header_troops import *
from header_skills import *
from ID_factions import *
from ID_items import *
from ID_scenes import *

def upgrade(*args):
    pass

def upgrade2(*args):
    pass

troops = [
    ("trp_recruit", "Recruit", "Recruits", tf_hero | tf_mounted, scn_town_1 | (3 << 16), 0,
        fac_kingdom_1, [itm_sword, itm_dummy], 0x04030206, 0x0000000A, 0x00000003,
        1234567890123456789, 0, "mesh_troop"),
    ("trp_footman", "Footman", "Footmen", 0, 0, 0,
        fac_commoners, [], 0, 0, 0, 0, 0, ""),
    ("trp_veteran", "Veteran", "Veterans", tf_hero, 0, 0,
        fac_kingdom_1, [], 0x00000000, 400, 0, 0, 0, ""),
]

upgrade(troops, "trp_recruit", "trp_footman")
upgrade2(troops, "trp_footman", "trp_veteran", "trp_recruit")
