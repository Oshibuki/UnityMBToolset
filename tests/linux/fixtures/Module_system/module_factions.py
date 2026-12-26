# Synthetic minimal module_factions
from header_factions import *
factions = [
    ("kingdom_1", "Kingdom One", ff_kingdom | max_player_rating(50), 5,
        [("kingdom_2", 0.5), ("commoners", -0.9)], ["King", "Lord"], 0xFF0000),
    ("commoners", "Commoners", ff_always_hide_label, 0, [], ["Elder"], 0x00FF00),
]
