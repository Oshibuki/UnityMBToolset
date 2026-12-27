# Synthetic minimal header_factions
ff_always_hide_label = 0x00000001
ff_royal = 0x00000002
ff_kingdom = 0x00000004

def max_player_rating(rating):
    return (100 - rating) << 8
