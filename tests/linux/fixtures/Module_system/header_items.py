# Synthetic minimal header_items
itp_type_one_handed_wpn = 0x00000001
itp_type_two_handed_wpn = 0x00000002
itp_type_bow = 0x00000006
itp_merchandise = 0x00001000
itp_primary = 0x00002000
itp_wooden_attack = 0x00004000
itp_type_mask = 0x000000FF

itc_parry_onehanded = 0x00000001
itc_thrust_onehanded = 0x00000002
itcf_force_65 = 0x00000010

cut = 0
pierce = 1
blunt = 2

def weight(v): return int(v)
def spd_rtng(v): return int(v)
def swing_damage(v, t): return int(v)
def thrust_damage(v, t): return int(v)
def weapon_length(v): return int(v)

ti_on_item_use = 0
play_sound = 0
