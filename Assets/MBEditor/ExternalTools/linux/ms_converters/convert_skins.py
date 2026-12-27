#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
convert_skins.py
Mount & Blade Skins to JSON Converter
Exports module_skins.py data to JSON format with constant resolution
"""

import json
import sys
import os
import io  # For Python 2.7 UTF-8 compatibility

# Import the module files
try:
    from header_skins import *
    from module_skins import *
except ImportError as e:
    print("ERROR: Could not import required modules")
    print("Make sure header_skins.py and module_skins.py are in the same directory")
    print(("Details: {0}".format(e)))
    sys.exit(1)

# Try to import particle systems if available
try:
    from ID_particle_systems import *
    HAS_PARTICLE_SYSTEMS = True
except ImportError:
    HAS_PARTICLE_SYSTEMS = False
    print("Warning: ID_particle_systems.py not found. Particle system IDs will be shown as numbers.")

class SkinConverter:
    """Converts Mount & Blade skin data to JSON format"""
    
    def __init__(self):
        self.voice_constants = self._build_voice_constants()
        self.flag_constants = self._build_flag_constants()
        self.particle_constants = self._build_particle_constants() if HAS_PARTICLE_SYSTEMS else {}
        
    def _build_voice_constants(self):
        """Build mapping of voice constant values to names"""
        return {
            0: "voice_die",
            1: "voice_hit",
            2: "voice_grunt",
            3: "voice_grunt_long",
            4: "voice_yell",
            5: "voice_warcry",
            6: "voice_victory",
            7: "voice_stun"
        }
    
    def _build_flag_constants(self):
        """Build mapping of skin flag values to names"""
        return {
            0x00000000: "skf_none",
            0x00000001: "skf_use_morph_key_10",
            0x00000002: "skf_use_morph_key_20",
            0x00000003: "skf_use_morph_key_30",
            0x00000004: "skf_use_morph_key_40",
            0x00000005: "skf_use_morph_key_50",
            0x00000006: "skf_use_morph_key_60",
            0x00000007: "skf_use_morph_key_70"
        }
    
    def _build_particle_constants(self):
        """Build mapping of particle system IDs to names"""
        particle_map = {}
        # Try to get all psys_ constants from the module
        if HAS_PARTICLE_SYSTEMS:
            import ID_particle_systems
            for name in dir(ID_particle_systems):
                if name.startswith('psys_'):
                    particle_map[getattr(ID_particle_systems, name)] = name
        return particle_map
    
    def _resolve_voice_constant(self, value):
        """Resolve voice constant to name"""
        return self.voice_constants.get(value, "voice_unknown_{0}".format(value))
    
    def _resolve_flag_constant(self, value):
        """Resolve skin flag to name"""
        return self.flag_constants.get(value, "skf_custom_0x{0:08x}".format(value))
    
    def _resolve_particle_constant(self, value):
        """Resolve particle system ID to name"""
        if isinstance(value, str):
            return value
        return self.particle_constants.get(value, "psys_id_{0}".format(value))
    
    def _parse_face_key(self, face_key_tuple):
        """Parse a single face key tuple"""
        if len(face_key_tuple) >= 5:
            return {
                "morph_key": face_key_tuple[0],
                "unknown_1": face_key_tuple[1],
                "min_value": face_key_tuple[2],
                "max_value": face_key_tuple[3],
                "name": face_key_tuple[4]
            }
        return {
            "morph_key": face_key_tuple[0] if len(face_key_tuple) > 0 else 0,
            "unknown_1": face_key_tuple[1] if len(face_key_tuple) > 1 else 0,
            "min_value": face_key_tuple[2] if len(face_key_tuple) > 2 else 0,
            "max_value": face_key_tuple[3] if len(face_key_tuple) > 3 else 0,
            "name": face_key_tuple[4] if len(face_key_tuple) > 4 else "Unknown"
        }
    
    def _parse_face_texture(self, texture_tuple):
        """Parse a face texture tuple"""
        result = {
            "texture_name": texture_tuple[0] if len(texture_tuple) > 0 else "",
            "base_color": "0x{0:08x}".format(texture_tuple[1]) if len(texture_tuple) > 1 else "0x00000000",
            "hair_colors": [],
            "skin_colors": []
        }
        
        if len(texture_tuple) > 2:
            result["hair_colors"] = texture_tuple[2]
        
        if len(texture_tuple) > 3:
            result["skin_colors"] = ["0x{0:08x}".format(color) for color in texture_tuple[3]]
        
        return result
    
    def _parse_voice_entry(self, voice_tuple):
        """Parse a voice sound entry"""
        return {
            "type": self._resolve_voice_constant(voice_tuple[0]),
            "type_id": voice_tuple[0],
            "sound_id": voice_tuple[1]
        }
    
    def _parse_constraint(self, constraint):
        """Parse a face key constraint"""
        if len(constraint) < 3:
            return None
        
        result = {
            "threshold": constraint[0],
            "comparison": "greater_than" if constraint[1] > 0 else "less_than",
            "comparison_value": constraint[1],
            "terms": []
        }
        
        # Parse the terms (coefficient, face_key_index pairs)
        for i in range(2, len(constraint)):
            term = constraint[i]
            if isinstance(term, tuple) and len(term) == 2:
                result["terms"].append({
                    "coefficient": term[0],
                    "face_key_index": term[1]
                })
        
        return result
    
    def _parse_skin(self, skin_tuple, index):
        """Parse a single skin entry"""
        skin_data = {
            "index": index,
            "id": skin_tuple[0] if len(skin_tuple) > 0 else "",
            "flags": self._resolve_flag_constant(skin_tuple[1]) if len(skin_tuple) > 1 else "skf_none",
            "flags_raw": skin_tuple[1] if len(skin_tuple) > 1 else 0,
            "body_mesh": skin_tuple[2] if len(skin_tuple) > 2 else "",
            "calf_mesh": skin_tuple[3] if len(skin_tuple) > 3 else "",
            "hand_mesh": skin_tuple[4] if len(skin_tuple) > 4 else "",
            "head_mesh": skin_tuple[5] if len(skin_tuple) > 5 else "",
            "face_keys": [],
            "hair_meshes": [],
            "beard_meshes": [],
            "hair_textures": [],
            "beard_textures": [],
            "face_textures": [],
            "voices": [],
            "skeleton": skin_tuple[13] if len(skin_tuple) > 13 else "skel_human",
            "scale": skin_tuple[14] if len(skin_tuple) > 14 else 1.0
        }
        
        # Parse face keys
        if len(skin_tuple) > 6 and skin_tuple[6]:
            skin_data["face_keys"] = [self._parse_face_key(fk) for fk in skin_tuple[6]]
        
        # Parse hair meshes
        if len(skin_tuple) > 7:
            skin_data["hair_meshes"] = skin_tuple[7]
        
        # Parse beard meshes
        if len(skin_tuple) > 8:
            skin_data["beard_meshes"] = skin_tuple[8]
        
        # Parse hair textures
        if len(skin_tuple) > 9:
            skin_data["hair_textures"] = skin_tuple[9]
        
        # Parse beard textures
        if len(skin_tuple) > 10:
            skin_data["beard_textures"] = skin_tuple[10]
        
        # Parse face textures
        if len(skin_tuple) > 11 and skin_tuple[11]:
            skin_data["face_textures"] = [self._parse_face_texture(ft) for ft in skin_tuple[11]]
        
        # Parse voice sounds
        if len(skin_tuple) > 12 and skin_tuple[12]:
            skin_data["voices"] = [self._parse_voice_entry(v) for v in skin_tuple[12]]
        
        # Parse blood particles
        if len(skin_tuple) > 15:
            skin_data["blood_particles_1"] = self._resolve_particle_constant(skin_tuple[15])
        
        if len(skin_tuple) > 16:
            skin_data["blood_particles_2"] = self._resolve_particle_constant(skin_tuple[16])
        
        # Parse face key constraints
        if len(skin_tuple) > 17 and skin_tuple[17]:
            skin_data["face_key_constraints"] = [
                self._parse_constraint(c) for c in skin_tuple[17] if c
            ]
            # Remove None entries
            skin_data["face_key_constraints"] = [c for c in skin_data["face_key_constraints"] if c]
        
        return skin_data
    
    def convert_all_skins(self):
        """Convert all skins to structured data"""
        result = []
        
        for index, skin in enumerate(skins):
            try:
                skin_data = self._parse_skin(skin, index)
                result.append(skin_data)
            except Exception as e:
                print(("Warning: Error parsing skin at index {0}: {1}".format(index, e)))
                print(("Skin data: {0}".format(skin)))
                continue
        
        return result
    
    def create_simple_format(self, full_data):
        """Create simplified format for quick reference"""
        simple = []
        
        for skin in full_data:
            simple.append({
                "index": skin["index"],
                "id": skin["id"],
                "flags": skin["flags"],
                "skeleton": skin["skeleton"],
                "scale": skin["scale"],
                "face_key_count": len(skin["face_keys"]),
                "hair_mesh_count": len(skin["hair_meshes"]),
                "beard_mesh_count": len(skin["beard_meshes"]),
                "face_texture_count": len(skin["face_textures"]),
                "voice_count": len(skin["voices"])
            })
        
        return simple
    
    def create_categorized_format(self, full_data):
        """Create categorized format grouped by type"""
        categorized = {
            "male_skins": [],
            "female_skins": [],
            "creature_skins": [],
            "custom_skins": []
        }
        
        for skin in full_data:
            skin_id = skin["id"].lower()
            
            if "man" in skin_id and "woman" not in skin_id:
                categorized["male_skins"].append(skin)
            elif "woman" in skin_id or "female" in skin_id:
                categorized["female_skins"].append(skin)
            elif any(creature in skin_id for creature in ["undead", "orc", "troll", "goblin", "dwarf"]):
                categorized["creature_skins"].append(skin)
            else:
                categorized["custom_skins"].append(skin)
        
        return categorized

def main():
    """Main conversion function"""
    print(("=" * 60))
    print("Mount & Blade Skins to JSON Converter")
    print(("=" * 60))
    print()
    
    converter = SkinConverter()
    
    print(("Found {0} skin(s) to convert...".format(len(skins))))
    print()
    
    # Convert all skins
    print("Converting skins...")
    full_data = converter.convert_all_skins()
    
    # Write output files
    output_files = [
        ("skins_full.json", full_data, "Complete skin data with all details"),
    ]
    
    print()
    print("Writing output files...")
    for filename, data, description in output_files:
        try:
            with io.open(filename, 'w', encoding='utf-8') as f:
                out_str = json.dumps(data, indent=2, ensure_ascii=False)
                if not isinstance(out_str, str):
                    out_str = str(out_str, 'utf-8')
                f.write(out_str)
            print(("  * {0} - {1}".format(filename, description)))
        except Exception as e:
            print(("  x Error writing {0}: {1}".format(filename, e)))
            return 1
    
    print()
    print(("=" * 60))
    print("Conversion completed successfully!")
    print(("=" * 60))
    print()
    print(("Total skins converted: {0}".format(len(full_data))))
    print()
    return 0
    

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print()
        print(("FATAL ERROR: {0}".format(e)))
        import traceback
        traceback.print_exc()
        sys.exit(1)