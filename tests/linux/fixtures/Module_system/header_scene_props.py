# Synthetic minimal header_scene_props
sokf_type_none = 0
sokf_type_container = 1
sokf_type_flora = 2
sokf_type_mask = 0x000000FF
sokf_destructible = 0x00001000
sokf_show_hit_points = 0x00002000
sokf_display_only = 0x00004000
spbf_hit_points_mask = 0xFF
spbf_hit_points_bits = 8
spbf_init_use_time_mask = 0xFF
spbf_use_time_bits = 16
spanim_static = 0
spanim_loop = 1

def get_spr_hit_points(flags):
    return (flags >> spbf_hit_points_bits) & spbf_hit_points_mask

def get_spr_use_time(flags):
    return (flags >> spbf_use_time_bits) & spbf_init_use_time_mask
