"""
Generate expected_cair.json from scratch with deterministic UUID v5 values.
This produces a clean file (no duplicate data from partial runs).
"""
import json
import hashlib
import uuid

NAMESPACE_SCAFFOLD = uuid.UUID("12345678-1234-5678-1234-567812345678")

def du(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE_SCAFFOLD, name))

def compute_brief_hash(brief_text: str) -> str:
    return hashlib.sha256(brief_text.strip().lower().encode("utf-8")).hexdigest()

def compute_ir_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

BRIEF_PATH = r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\input_brief.th.txt"
CAIR_PATH = r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\expected_cair.json"

with open(BRIEF_PATH, "r", encoding="utf-8") as f:
    brief_text = f.read()

real_brief_hash = compute_brief_hash(brief_text)
cat_snapshot_hash = compute_ir_hash("catalog_snapshot_v1_thai_residential")

# ── Generate deterministic IDs for everything ──
floor1_id = du("floor-1")
floor2_id = du("floor-2")

room_r001 = du("room-R-001")
room_r002 = du("room-R-002")
room_r003 = du("room-R-003")
room_r004 = du("room-R-004")
room_r005 = du("room-R-005")
room_r006 = du("room-R-006")
room_r007 = du("room-R-007")
room_r008 = du("room-R-008")
room_r009 = du("room-R-009")

# Wall IDs
w = {}
for rc in ["R-001","R-002","R-003","R-004","R-005","R-006","R-007","R-008","R-009"]:
    for wi in range(4):
        w[f"{rc}-{wi}"] = du(f"wall-{rc}-{wi}")

# Opening IDs
o = {}
for rc in ["R-001","R-002","R-003","R-004","R-005","R-006","R-007","R-008","R-009"]:
    for oi in range(4):
        o[f"{rc}-{oi}"] = du(f"opening-{rc}-0-{oi}")

# Opening with proper wall index
opening_ids = {}
# R-001 wall 0: window
opening_ids["R-001-0-0"] = du("opening-R-001-0-0")
# R-001 wall 1: door
opening_ids["R-001-1-0"] = du("opening-R-001-1-0")
# R-001 wall 2: window
opening_ids["R-001-2-0"] = du("opening-R-001-2-0")
# R-001 wall 3: door
opening_ids["R-001-3-0"] = du("opening-R-001-3-0")
# R-002 wall 0: window
opening_ids["R-002-0-0"] = du("opening-R-002-0-0")
# R-002 wall 1: door
opening_ids["R-002-1-0"] = du("opening-R-002-1-0")
# R-002 walls 2,3: none
# R-003 wall 0: door
opening_ids["R-003-0-0"] = du("opening-R-003-0-0")
# R-003 wall 2: window
opening_ids["R-003-2-0"] = du("opening-R-003-2-0")
# R-003 walls 1,3: none
# R-004 wall 2: door
opening_ids["R-004-2-0"] = du("opening-R-004-2-0")
# R-004 walls 0,1,3: none
# R-005 wall 0: window
opening_ids["R-005-0-0"] = du("opening-R-005-0-0")
# R-005 wall 1: door
opening_ids["R-005-1-0"] = du("opening-R-005-1-0")
# R-005 walls 2,3: none
# R-006 wall 0: window
opening_ids["R-006-0-0"] = du("opening-R-006-0-0")
# R-006 wall 2: door
opening_ids["R-006-2-0"] = du("opening-R-006-2-0")
# R-006 walls 1,3: none
# R-007 wall 0: door
opening_ids["R-007-0-0"] = du("opening-R-007-0-0")
# R-007 wall 1: window
opening_ids["R-007-1-0"] = du("opening-R-007-1-0")
# R-007 walls 2,3: none
# R-008 wall 0: door
opening_ids["R-008-0-0"] = du("opening-R-008-0-0")
# R-008 walls 1,2,3: none
# R-009: no openings (all 4 walls are interior with no doors/windows)

# Component IDs
comp_ids = []
for i in range(68):
    comp_ids.append("")  # placeholder, filled below

comp_map = {}
comp_entries = [
    ("light_fixture", 0), ("outlet", 1), ("switch", 2),
    ("light_fixture", 3), ("outlet", 4), ("switch", 5),
    ("light_fixture", 6), ("exhaust_fan", 7), ("water_heater", 8), ("sink", 9), ("toilet", 10), ("shower", 11),
    ("light_fixture", 12), ("outlet", 13), ("ac_unit", 14), ("switch", 15),
    ("light_fixture", 16), ("outlet", 17), ("ac_unit", 18), ("switch", 19),
    ("light_fixture", 20), ("outlet", 21), ("ac_unit", 22), ("switch", 23),
    ("light_fixture", 24), ("exhaust_fan", 25), ("water_heater", 26), ("sink", 27), ("toilet", 28), ("shower", 29),
    ("light_fixture", 30), ("switch", 31),
    ("light_fixture", 32), ("switch", 33),
    ("structural_column", 34), ("structural_beam", 35), ("structural_slab", 36), ("structural_footing", 37),
    ("staircase", 38),
    ("kitchen_sink", 39),
    ("water_pump", 40), ("water_tank", 41),
    ("floor_tile", 42), ("floor_tile", 43), ("floor_tile", 44), ("wall_tile", 45), ("floor_tile", 46), ("wall_tile", 47),
    ("floor_tile", 48), ("floor_tile", 49), ("floor_tile", 50),
    ("door", 51), ("door", 52), ("door", 53), ("door", 54),
    ("door", 55), ("door", 56), ("door", 57), ("door", 58), ("door", 59),
    ("window", 60), ("window", 61), ("window", 62), ("window", 63), ("window", 64), ("window", 65),
    ("paint", 66), ("paint", 67),
]

for obj_type, idx in comp_entries:
    comp_ids[idx] = du(f"comp-{obj_type}-{idx}")

# Load IDs
load_ids = []
load_types_idx = [
    "lighting", "convenience_outlet", "lighting", "convenience_outlet",
    "lighting", "lighting", "convenience_outlet", "ac",
    "lighting", "convenience_outlet", "ac",
    "lighting", "convenience_outlet", "ac",
    "lighting", "lighting", "lighting",
    "water_heater", "water_heater", "water_heater",
]
for i, lt in enumerate(load_types_idx):
    load_ids.append(du(f"load-{lt}-{i}"))

# Circuit IDs
circuit_ids = [du(f"circuit-L{i+1}") for i in range(7)]

# BOQ IDs
boq_sections = [
    "structural", "structural", "structural", "structural", "structural",
    "architectural", "architectural", "architectural", "architectural", "architectural",
    "architectural", "architectural", "architectural", "architectural", "architectural",
    "architectural", "architectural", "architectural", "architectural", "architectural",
    "architectural", "architectural", "architectural", "architectural", "architectural",
    "electrical", "electrical", "electrical", "electrical", "electrical",
    "electrical", "electrical", "electrical", "electrical", "electrical",
    "electrical",
    "plumbing", "plumbing", "plumbing", "plumbing", "plumbing",
    "plumbing", "plumbing", "plumbing", "plumbing", "plumbing",
    "finishing", "finishing", "finishing", "finishing",
]
boq_ids = []
for i, sec in enumerate(boq_sections):
    boq_ids.append(du(f"boq-{sec}-{i}"))

# ── Build the CAIR JSON ──
cair = {
    "ir_version": "1.1",
    "generator_version": "scaffold-golden-v1.0",
    "seed": 42,
    "generated_at": "2026-01-01T00:00:42+00:00",
    "brief_hash": real_brief_hash,
    "brief_text": brief_text.strip(),
    "brief_language": "th",
    "coordinate_system": {
        "origin_type": "building",
        "axis_convention": "right_hand_z_up",
        "units": "mm"
    },
    "revision_chain": {
        "parent_ir_id": None,
        "revision_index": 0,
        "derivation_diff": []
    },
    "unresolved_fields": [],
    "must_ask_questions": [],
    "tolerance_policy": {
        "geometry_mm": 1.0,
        "currency_thb": 0.01,
        "area_sqm": 0.01,
        "rounding_policy": "bankers"
    },
    "catalog_snapshot_hash": cat_snapshot_hash,
    "currency_code": "THB",
    "spatial_ir": {
        "floors": [
            {
                "floor_id": floor1_id,
                "floor_number": 1,
                "name": "\u0e0a\u0e31\u0e49\u0e19 1",
                "elevation_mm": 0.0,
                "rooms": [
                    {
                        "room_id": room_r001,
                        "room_code": "R-001",
                        "room_type": "living_room",
                        "floor_number": 1,
                        "area_sqm": 20.0,
                        "walls": [
                            {
                                "wall_id": w["R-001-0"],
                                "start": {"x": 0.0, "y": 0.0, "z": 0.0},
                                "end": {"x": 5000.0, "y": 0.0, "z": 0.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-001-0-0"],
                                        "opening_type": "window",
                                        "width_mm": 1500,
                                        "height_mm": 1200,
                                        "sill_height_mm": 900,
                                        "wall_ref": w["R-001-0"],
                                        "position_ratio": 0.35
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-001-1"],
                                "start": {"x": 5000.0, "y": 0.0, "z": 0.0},
                                "end": {"x": 5000.0, "y": 4000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-001-1-0"],
                                        "opening_type": "door",
                                        "width_mm": 900,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-001-1"],
                                        "position_ratio": 0.5
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-001-2"],
                                "start": {"x": 5000.0, "y": 4000.0, "z": 0.0},
                                "end": {"x": 0.0, "y": 4000.0, "z": 0.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-001-2-0"],
                                        "opening_type": "window",
                                        "width_mm": 1800,
                                        "height_mm": 1200,
                                        "sill_height_mm": 900,
                                        "wall_ref": w["R-001-2"],
                                        "position_ratio": 0.3
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-001-3"],
                                "start": {"x": 0.0, "y": 4000.0, "z": 0.0},
                                "end": {"x": 0.0, "y": 0.0, "z": 0.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-001-3-0"],
                                        "opening_type": "door",
                                        "width_mm": 1200,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-001-3"],
                                        "position_ratio": 0.5
                                    }
                                ]
                            }
                        ]
                    },
                    {
                        "room_id": room_r002,
                        "room_code": "R-002",
                        "room_type": "kitchen",
                        "floor_number": 1,
                        "area_sqm": 12.0,
                        "walls": [
                            {
                                "wall_id": w["R-002-0"],
                                "start": {"x": 5000.0, "y": 0.0, "z": 0.0},
                                "end": {"x": 8000.0, "y": 0.0, "z": 0.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-002-0-0"],
                                        "opening_type": "window",
                                        "width_mm": 1200,
                                        "height_mm": 1200,
                                        "sill_height_mm": 1100,
                                        "wall_ref": w["R-002-0"],
                                        "position_ratio": 0.4
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-002-1"],
                                "start": {"x": 8000.0, "y": 0.0, "z": 0.0},
                                "end": {"x": 8000.0, "y": 4000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-002-1-0"],
                                        "opening_type": "door",
                                        "width_mm": 900,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-002-1"],
                                        "position_ratio": 0.5
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-002-2"],
                                "start": {"x": 8000.0, "y": 4000.0, "z": 0.0},
                                "end": {"x": 5000.0, "y": 4000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-002-3"],
                                "start": {"x": 5000.0, "y": 4000.0, "z": 0.0},
                                "end": {"x": 5000.0, "y": 0.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            }
                        ]
                    },
                    {
                        "room_id": room_r003,
                        "room_code": "R-003",
                        "room_type": "bathroom",
                        "floor_number": 1,
                        "area_sqm": 4.0,
                        "walls": [
                            {
                                "wall_id": w["R-003-0"],
                                "start": {"x": 0.0, "y": 4000.0, "z": 0.0},
                                "end": {"x": 2000.0, "y": 4000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-003-0-0"],
                                        "opening_type": "door",
                                        "width_mm": 800,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-003-0"],
                                        "position_ratio": 0.4
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-003-1"],
                                "start": {"x": 2000.0, "y": 4000.0, "z": 0.0},
                                "end": {"x": 2000.0, "y": 6000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-003-2"],
                                "start": {"x": 2000.0, "y": 6000.0, "z": 0.0},
                                "end": {"x": 0.0, "y": 6000.0, "z": 0.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-003-2-0"],
                                        "opening_type": "window",
                                        "width_mm": 600,
                                        "height_mm": 600,
                                        "sill_height_mm": 1500,
                                        "wall_ref": w["R-003-2"],
                                        "position_ratio": 0.5
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-003-3"],
                                "start": {"x": 0.0, "y": 6000.0, "z": 0.0},
                                "end": {"x": 0.0, "y": 4000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            }
                        ]
                    },
                    {
                        "room_id": room_r004,
                        "room_code": "R-004",
                        "room_type": "hallway",
                        "floor_number": 1,
                        "area_sqm": 6.0,
                        "walls": [
                            {
                                "wall_id": w["R-004-0"],
                                "start": {"x": 2000.0, "y": 4000.0, "z": 0.0},
                                "end": {"x": 5000.0, "y": 4000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-004-1"],
                                "start": {"x": 5000.0, "y": 4000.0, "z": 0.0},
                                "end": {"x": 5000.0, "y": 6000.0, "z": 0.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-004-2"],
                                "start": {"x": 5000.0, "y": 6000.0, "z": 0.0},
                                "end": {"x": 2000.0, "y": 6000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-004-2-0"],
                                        "opening_type": "door",
                                        "width_mm": 900,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-004-2"],
                                        "position_ratio": 0.3
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-004-3"],
                                "start": {"x": 2000.0, "y": 6000.0, "z": 0.0},
                                "end": {"x": 2000.0, "y": 4000.0, "z": 0.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            }
                        ]
                    }
                ]
            },
            {
                "floor_id": floor2_id,
                "floor_number": 2,
                "name": "\u0e0a\u0e31\u0e49\u0e19 2",
                "elevation_mm": 3000.0,
                "rooms": [
                    {
                        "room_id": room_r005,
                        "room_code": "R-005",
                        "room_type": "bedroom",
                        "floor_number": 2,
                        "area_sqm": 16.0,
                        "walls": [
                            {
                                "wall_id": w["R-005-0"],
                                "start": {"x": 0.0, "y": 0.0, "z": 3000.0},
                                "end": {"x": 4000.0, "y": 0.0, "z": 3000.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-005-0-0"],
                                        "opening_type": "window",
                                        "width_mm": 1500,
                                        "height_mm": 1200,
                                        "sill_height_mm": 900,
                                        "wall_ref": w["R-005-0"],
                                        "position_ratio": 0.3
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-005-1"],
                                "start": {"x": 4000.0, "y": 0.0, "z": 3000.0},
                                "end": {"x": 4000.0, "y": 4000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-005-1-0"],
                                        "opening_type": "door",
                                        "width_mm": 900,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-005-1"],
                                        "position_ratio": 0.5
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-005-2"],
                                "start": {"x": 4000.0, "y": 4000.0, "z": 3000.0},
                                "end": {"x": 0.0, "y": 4000.0, "z": 3000.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-005-3"],
                                "start": {"x": 0.0, "y": 4000.0, "z": 3000.0},
                                "end": {"x": 0.0, "y": 0.0, "z": 3000.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": []
                            }
                        ]
                    },
                    {
                        "room_id": room_r006,
                        "room_code": "R-006",
                        "room_type": "bedroom",
                        "floor_number": 2,
                        "area_sqm": 14.0,
                        "walls": [
                            {
                                "wall_id": w["R-006-0"],
                                "start": {"x": 4000.0, "y": 0.0, "z": 3000.0},
                                "end": {"x": 7500.0, "y": 0.0, "z": 3000.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-006-0-0"],
                                        "opening_type": "window",
                                        "width_mm": 1500,
                                        "height_mm": 1200,
                                        "sill_height_mm": 900,
                                        "wall_ref": w["R-006-0"],
                                        "position_ratio": 0.3
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-006-1"],
                                "start": {"x": 7500.0, "y": 0.0, "z": 3000.0},
                                "end": {"x": 7500.0, "y": 4000.0, "z": 3000.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-006-2"],
                                "start": {"x": 7500.0, "y": 4000.0, "z": 3000.0},
                                "end": {"x": 4000.0, "y": 4000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-006-2-0"],
                                        "opening_type": "door",
                                        "width_mm": 900,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-006-2"],
                                        "position_ratio": 0.5
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-006-3"],
                                "start": {"x": 4000.0, "y": 4000.0, "z": 3000.0},
                                "end": {"x": 4000.0, "y": 0.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            }
                        ]
                    },
                    {
                        "room_id": room_r007,
                        "room_code": "R-007",
                        "room_type": "bedroom",
                        "floor_number": 2,
                        "area_sqm": 12.0,
                        "walls": [
                            {
                                "wall_id": w["R-007-0"],
                                "start": {"x": 0.0, "y": 4000.0, "z": 3000.0},
                                "end": {"x": 3000.0, "y": 4000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-007-0-0"],
                                        "opening_type": "door",
                                        "width_mm": 900,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-007-0"],
                                        "position_ratio": 0.5
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-007-1"],
                                "start": {"x": 3000.0, "y": 4000.0, "z": 3000.0},
                                "end": {"x": 3000.0, "y": 7000.0, "z": 3000.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-007-1-0"],
                                        "opening_type": "window",
                                        "width_mm": 1500,
                                        "height_mm": 1200,
                                        "sill_height_mm": 900,
                                        "wall_ref": w["R-007-1"],
                                        "position_ratio": 0.4
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-007-2"],
                                "start": {"x": 3000.0, "y": 7000.0, "z": 3000.0},
                                "end": {"x": 0.0, "y": 7000.0, "z": 3000.0},
                                "thickness_mm": 200,
                                "wall_type": "exterior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-007-3"],
                                "start": {"x": 0.0, "y": 7000.0, "z": 3000.0},
                                "end": {"x": 0.0, "y": 4000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            }
                        ]
                    },
                    {
                        "room_id": room_r008,
                        "room_code": "R-008",
                        "room_type": "bathroom",
                        "floor_number": 2,
                        "area_sqm": 4.0,
                        "walls": [
                            {
                                "wall_id": w["R-008-0"],
                                "start": {"x": 3000.0, "y": 4000.0, "z": 3000.0},
                                "end": {"x": 4000.0, "y": 4000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": [
                                    {
                                        "opening_id": opening_ids["R-008-0-0"],
                                        "opening_type": "door",
                                        "width_mm": 800,
                                        "height_mm": 2100,
                                        "sill_height_mm": 0,
                                        "wall_ref": w["R-008-0"],
                                        "position_ratio": 0.5
                                    }
                                ]
                            },
                            {
                                "wall_id": w["R-008-1"],
                                "start": {"x": 4000.0, "y": 4000.0, "z": 3000.0},
                                "end": {"x": 4000.0, "y": 5000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-008-2"],
                                "start": {"x": 4000.0, "y": 5000.0, "z": 3000.0},
                                "end": {"x": 3000.0, "y": 5000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-008-3"],
                                "start": {"x": 3000.0, "y": 5000.0, "z": 3000.0},
                                "end": {"x": 3000.0, "y": 4000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            }
                        ]
                    },
                    {
                        "room_id": room_r009,
                        "room_code": "R-009",
                        "room_type": "hallway",
                        "floor_number": 2,
                        "area_sqm": 4.0,
                        "walls": [
                            {
                                "wall_id": w["R-009-0"],
                                "start": {"x": 3000.0, "y": 5000.0, "z": 3000.0},
                                "end": {"x": 4000.0, "y": 5000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-009-1"],
                                "start": {"x": 4000.0, "y": 5000.0, "z": 3000.0},
                                "end": {"x": 4000.0, "y": 6000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-009-2"],
                                "start": {"x": 4000.0, "y": 6000.0, "z": 3000.0},
                                "end": {"x": 3000.0, "y": 6000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            },
                            {
                                "wall_id": w["R-009-3"],
                                "start": {"x": 3000.0, "y": 6000.0, "z": 3000.0},
                                "end": {"x": 3000.0, "y": 5000.0, "z": 3000.0},
                                "thickness_mm": 100,
                                "wall_type": "interior",
                                "openings": []
                            }
                        ]
                    }
                ]
            }
        ]
    },
    "component_ir": {
        "components": [
            {"component_id": comp_ids[0], "object_type": "light_fixture", "room_id": room_r001, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 4, "description": "LED downlight 12W 6500K", "catalog_item_id": "LED-DL-12W", "unit_price_thb": 250.0, "installation_method": "ceiling_recessed", "notes": "living room main lighting"},
            {"component_id": comp_ids[1], "object_type": "outlet", "room_id": room_r001, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 6, "description": "Universal outlet 220V 16A", "catalog_item_id": "OUT-UNI-16A", "unit_price_thb": 180.0, "installation_method": "wall_recessed", "notes": "living room convenience outlets"},
            {"component_id": comp_ids[2], "object_type": "switch", "room_id": room_r001, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 2, "description": "1-gang switch 10A", "catalog_item_id": "SW-1G-10A", "unit_price_thb": 120.0, "installation_method": "wall_recessed", "notes": "living room light control"},
            {"component_id": comp_ids[3], "object_type": "light_fixture", "room_id": room_r002, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 2, "description": "LED surface mount 18W 6500K", "catalog_item_id": "LED-SM-18W", "unit_price_thb": 350.0, "installation_method": "ceiling_surface", "notes": "kitchen lighting"},
            {"component_id": comp_ids[4], "object_type": "outlet", "room_id": room_r002, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 4, "description": "Universal outlet 220V 16A", "catalog_item_id": "OUT-UNI-16A", "unit_price_thb": 180.0, "installation_method": "wall_recessed", "notes": "kitchen appliance outlets"},
            {"component_id": comp_ids[5], "object_type": "switch", "room_id": room_r002, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "1-gang switch 10A", "catalog_item_id": "SW-1G-10A", "unit_price_thb": 120.0, "installation_method": "wall_recessed", "notes": "kitchen light control"},
            {"component_id": comp_ids[6], "object_type": "light_fixture", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "LED moisture-proof 12W 6500K IP44", "catalog_item_id": "LED-MP-12W", "unit_price_thb": 450.0, "installation_method": "ceiling_surface", "notes": "bathroom 1 lighting"},
            {"component_id": comp_ids[7], "object_type": "exhaust_fan", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "Exhaust fan 6 inch 25W", "catalog_item_id": "FAN-EXH-6IN", "unit_price_thb": 850.0, "installation_method": "wall_mounted", "notes": "bathroom 1 ventilation"},
            {"component_id": comp_ids[8], "object_type": "water_heater", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Electric water heater 3500W", "catalog_item_id": "WH-ELEC-35", "unit_price_thb": 3500.0, "installation_method": "wall_mounted", "notes": "bathroom 1"},
            {"component_id": comp_ids[9], "object_type": "sink", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Wall-hung sink 60cm with faucet", "catalog_item_id": "SINK-WH-60", "unit_price_thb": 2500.0, "installation_method": "wall_mounted", "notes": "bathroom 1"},
            {"component_id": comp_ids[10], "object_type": "toilet", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Water closet 2-piece set with flush tank", "catalog_item_id": "WC-2P-SET", "unit_price_thb": 4500.0, "installation_method": "floor_mounted", "notes": "bathroom 1"},
            {"component_id": comp_ids[11], "object_type": "shower", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Shower set with rain head and hand shower", "catalog_item_id": "SHOWER-SET", "unit_price_thb": 3500.0, "installation_method": "wall_mounted", "notes": "bathroom 1"},
            {"component_id": comp_ids[12], "object_type": "light_fixture", "room_id": room_r005, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 3, "description": "LED downlight 12W 6500K", "catalog_item_id": "LED-DL-12W", "unit_price_thb": 250.0, "installation_method": "ceiling_recessed", "notes": "bedroom 1 lighting"},
            {"component_id": comp_ids[13], "object_type": "outlet", "room_id": room_r005, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 4, "description": "Universal outlet 220V 16A", "catalog_item_id": "OUT-UNI-16A", "unit_price_thb": 180.0, "installation_method": "wall_recessed", "notes": "bedroom 1 convenience outlets"},
            {"component_id": comp_ids[14], "object_type": "ac_unit", "room_id": room_r005, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "Split type AC 12000 BTU", "catalog_item_id": "AC-SPLIT-12K", "unit_price_thb": 18000.0, "installation_method": "wall_mounted", "notes": "bedroom 1"},
            {"component_id": comp_ids[15], "object_type": "switch", "room_id": room_r005, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "1-gang switch 10A", "catalog_item_id": "SW-1G-10A", "unit_price_thb": 120.0, "installation_method": "wall_recessed", "notes": "bedroom 1 light control"},
            {"component_id": comp_ids[16], "object_type": "light_fixture", "room_id": room_r006, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 2, "description": "LED downlight 12W 6500K", "catalog_item_id": "LED-DL-12W", "unit_price_thb": 250.0, "installation_method": "ceiling_recessed", "notes": "bedroom 2 lighting"},
            {"component_id": comp_ids[17], "object_type": "outlet", "room_id": room_r006, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 4, "description": "Universal outlet 220V 16A", "catalog_item_id": "OUT-UNI-16A", "unit_price_thb": 180.0, "installation_method": "wall_recessed", "notes": "bedroom 2 convenience outlets"},
            {"component_id": comp_ids[18], "object_type": "ac_unit", "room_id": room_r006, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "Split type AC 9000 BTU", "catalog_item_id": "AC-SPLIT-9K", "unit_price_thb": 15000.0, "installation_method": "wall_mounted", "notes": "bedroom 2"},
            {"component_id": comp_ids[19], "object_type": "switch", "room_id": room_r006, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "1-gang switch 10A", "catalog_item_id": "SW-1G-10A", "unit_price_thb": 120.0, "installation_method": "wall_recessed", "notes": "bedroom 2 light control"},
            {"component_id": comp_ids[20], "object_type": "light_fixture", "room_id": room_r007, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 2, "description": "LED downlight 12W 6500K", "catalog_item_id": "LED-DL-12W", "unit_price_thb": 250.0, "installation_method": "ceiling_recessed", "notes": "bedroom 3 lighting"},
            {"component_id": comp_ids[21], "object_type": "outlet", "room_id": room_r007, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 3, "description": "Universal outlet 220V 16A", "catalog_item_id": "OUT-UNI-16A", "unit_price_thb": 180.0, "installation_method": "wall_recessed", "notes": "bedroom 3 convenience outlets"},
            {"component_id": comp_ids[22], "object_type": "ac_unit", "room_id": room_r007, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "Split type AC 9000 BTU", "catalog_item_id": "AC-SPLIT-9K", "unit_price_thb": 15000.0, "installation_method": "wall_mounted", "notes": "bedroom 3"},
            {"component_id": comp_ids[23], "object_type": "switch", "room_id": room_r007, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "1-gang switch 10A", "catalog_item_id": "SW-1G-10A", "unit_price_thb": 120.0, "installation_method": "wall_recessed", "notes": "bedroom 3 light control"},
            {"component_id": comp_ids[24], "object_type": "light_fixture", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "LED moisture-proof 12W 6500K IP44", "catalog_item_id": "LED-MP-12W", "unit_price_thb": 450.0, "installation_method": "ceiling_surface", "notes": "bathroom 2 lighting"},
            {"component_id": comp_ids[25], "object_type": "exhaust_fan", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "Exhaust fan 6 inch 25W", "catalog_item_id": "FAN-EXH-6IN", "unit_price_thb": 850.0, "installation_method": "wall_mounted", "notes": "bathroom 2 ventilation"},
            {"component_id": comp_ids[26], "object_type": "water_heater", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Electric water heater 3500W", "catalog_item_id": "WH-ELEC-35", "unit_price_thb": 3500.0, "installation_method": "wall_mounted", "notes": "bathroom 2"},
            {"component_id": comp_ids[27], "object_type": "sink", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Wall-hung sink 60cm with faucet", "catalog_item_id": "SINK-WH-60", "unit_price_thb": 2500.0, "installation_method": "wall_mounted", "notes": "bathroom 2"},
            {"component_id": comp_ids[28], "object_type": "toilet", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Water closet 2-piece set with flush tank", "catalog_item_id": "WC-2P-SET", "unit_price_thb": 4500.0, "installation_method": "floor_mounted", "notes": "bathroom 2"},
            {"component_id": comp_ids[29], "object_type": "shower", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Shower set with rain head and hand shower", "catalog_item_id": "SHOWER-SET", "unit_price_thb": 3500.0, "installation_method": "wall_mounted", "notes": "bathroom 2"},
            {"component_id": comp_ids[30], "object_type": "light_fixture", "room_id": room_r004, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 2, "description": "LED downlight 12W 6500K", "catalog_item_id": "LED-DL-12W", "unit_price_thb": 250.0, "installation_method": "ceiling_recessed", "notes": "hallway 1 lighting"},
            {"component_id": comp_ids[31], "object_type": "switch", "room_id": room_r004, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "2-gang switch 10A", "catalog_item_id": "SW-2G-10A", "unit_price_thb": 180.0, "installation_method": "wall_recessed", "notes": "hallway 1 light control"},
            {"component_id": comp_ids[32], "object_type": "light_fixture", "room_id": room_r009, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "LED downlight 12W 6500K", "catalog_item_id": "LED-DL-12W", "unit_price_thb": 250.0, "installation_method": "ceiling_recessed", "notes": "hallway 2 lighting"},
            {"component_id": comp_ids[33], "object_type": "switch", "room_id": room_r009, "source": "template", "confidence": "high", "discipline": "elec", "quantity": 1, "description": "2-gang switch 10A", "catalog_item_id": "SW-2G-10A", "unit_price_thb": 180.0, "installation_method": "wall_recessed", "notes": "hallway 2 light control"},
            {"component_id": comp_ids[34], "object_type": "structural_column", "room_id": "", "source": "brief", "confidence": "high", "discipline": "structural", "quantity": 12, "description": "RC column 200x200mm", "catalog_item_id": "STR-COL-200X200", "unit_price_thb": 4500.0, "installation_method": "cast_in_situ", "notes": "perimeter columns"},
            {"component_id": comp_ids[35], "object_type": "structural_beam", "room_id": "", "source": "brief", "confidence": "high", "discipline": "structural", "quantity": 16, "description": "RC beam 200x400mm", "catalog_item_id": "STR-BEAM-200X400", "unit_price_thb": 5500.0, "installation_method": "cast_in_situ", "notes": "floor beams"},
            {"component_id": comp_ids[36], "object_type": "structural_slab", "room_id": "", "source": "brief", "confidence": "high", "discipline": "structural", "quantity": 1, "description": "RC slab 150mm thick", "catalog_item_id": "STR-SLAB-150", "unit_price_thb": 85000.0, "installation_method": "cast_in_situ", "notes": "floor 2 slab area 92 sqm"},
            {"component_id": comp_ids[37], "object_type": "structural_footing", "room_id": "", "source": "brief", "confidence": "high", "discipline": "structural", "quantity": 12, "description": "Strip footing 800x200mm", "catalog_item_id": "STR-FTG-800X200", "unit_price_thb": 3500.0, "installation_method": "cast_in_situ", "notes": "strip footings under columns"},
            {"component_id": comp_ids[38], "object_type": "staircase", "room_id": room_r004, "source": "brief", "confidence": "high", "discipline": "structural", "quantity": 1, "description": "RC staircase 1.2m wide", "catalog_item_id": "STR-STAIR-1.2", "unit_price_thb": 45000.0, "installation_method": "cast_in_situ", "notes": "main staircase floor 1 to 2"},
            {"component_id": comp_ids[39], "object_type": "kitchen_sink", "room_id": room_r002, "source": "template", "confidence": "high", "discipline": "plumb", "quantity": 1, "description": "Stainless steel sink 2-bowl 100cm", "catalog_item_id": "SINK-SS-2B-100", "unit_price_thb": 3500.0, "installation_method": "countertop", "notes": "kitchen sink"},
            {"component_id": comp_ids[40], "object_type": "water_pump", "room_id": room_r004, "source": "default", "confidence": "medium", "discipline": "plumb", "quantity": 1, "description": "Water pump 200W auto", "catalog_item_id": "PUMP-W-200", "unit_price_thb": 4500.0, "installation_method": "floor_mounted", "notes": "water supply pump"},
            {"component_id": comp_ids[41], "object_type": "water_tank", "room_id": "", "source": "default", "confidence": "medium", "discipline": "plumb", "quantity": 1, "description": "Water tank 1000L polyethylene", "catalog_item_id": "TANK-PE-1000", "unit_price_thb": 3500.0, "installation_method": "roof_mounted", "notes": "roof water tank"},
            {"component_id": comp_ids[42], "object_type": "floor_tile", "room_id": room_r001, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 20, "description": "Ceramic floor tile 60x60cm", "catalog_item_id": "TILE-CER-60X60", "unit_price_thb": 320.0, "installation_method": "adhesive", "notes": "living room floor tile 20 sqm"},
            {"component_id": comp_ids[43], "object_type": "floor_tile", "room_id": room_r002, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 12, "description": "Ceramic floor tile 60x60cm", "catalog_item_id": "TILE-CER-60X60", "unit_price_thb": 320.0, "installation_method": "adhesive", "notes": "kitchen floor tile 12 sqm"},
            {"component_id": comp_ids[44], "object_type": "floor_tile", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 4, "description": "Ceramic floor tile 30x30cm anti-slip", "catalog_item_id": "TILE-CER-30X30-AS", "unit_price_thb": 280.0, "installation_method": "adhesive", "notes": "bathroom 1 floor tile 4 sqm"},
            {"component_id": comp_ids[45], "object_type": "wall_tile", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 12, "description": "Ceramic wall tile 30x60cm", "catalog_item_id": "TILE-CER-W30X60", "unit_price_thb": 250.0, "installation_method": "adhesive", "notes": "bathroom 1 wall tile 12 sqm"},
            {"component_id": comp_ids[46], "object_type": "floor_tile", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 4, "description": "Ceramic floor tile 30x30cm anti-slip", "catalog_item_id": "TILE-CER-30X30-AS", "unit_price_thb": 280.0, "installation_method": "adhesive", "notes": "bathroom 2 floor tile 4 sqm"},
            {"component_id": comp_ids[47], "object_type": "wall_tile", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 12, "description": "Ceramic wall tile 30x60cm", "catalog_item_id": "TILE-CER-W30X60", "unit_price_thb": 250.0, "installation_method": "adhesive", "notes": "bathroom 2 wall tile 12 sqm"},
            {"component_id": comp_ids[48], "object_type": "floor_tile", "room_id": room_r005, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 16, "description": "Laminate floor plank 4V-groove", "catalog_item_id": "FLR-LAM-4V", "unit_price_thb": 450.0, "installation_method": "floating", "notes": "bedroom 1 floor 16 sqm"},
            {"component_id": comp_ids[49], "object_type": "floor_tile", "room_id": room_r006, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 14, "description": "Laminate floor plank 4V-groove", "catalog_item_id": "FLR-LAM-4V", "unit_price_thb": 450.0, "installation_method": "floating", "notes": "bedroom 2 floor 14 sqm"},
            {"component_id": comp_ids[50], "object_type": "floor_tile", "room_id": room_r007, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 12, "description": "Laminate floor plank 4V-groove", "catalog_item_id": "FLR-LAM-4V", "unit_price_thb": 450.0, "installation_method": "floating", "notes": "bedroom 3 floor 12 sqm"},
            {"component_id": comp_ids[51], "object_type": "door", "room_id": room_r001, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Main entrance door panel 1.2m", "catalog_item_id": "DOOR-MAIN-1.2", "unit_price_thb": 12000.0, "installation_method": "hinged", "notes": "front door"},
            {"component_id": comp_ids[52], "object_type": "door", "room_id": room_r001, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Interior door panel 0.9m", "catalog_item_id": "DOOR-INT-0.9", "unit_price_thb": 3500.0, "installation_method": "hinged", "notes": "living room to hallway door"},
            {"component_id": comp_ids[53], "object_type": "door", "room_id": room_r002, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Interior door panel 0.9m", "catalog_item_id": "DOOR-INT-0.9", "unit_price_thb": 3500.0, "installation_method": "hinged", "notes": "kitchen door"},
            {"component_id": comp_ids[54], "object_type": "door", "room_id": room_r003, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Interior door panel 0.8m", "catalog_item_id": "DOOR-INT-0.8", "unit_price_thb": 3000.0, "installation_method": "hinged", "notes": "bathroom 1 door"},
            {"component_id": comp_ids[55], "object_type": "door", "room_id": room_r005, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Interior door panel 0.9m", "catalog_item_id": "DOOR-INT-0.9", "unit_price_thb": 3500.0, "installation_method": "hinged", "notes": "bedroom 1 door"},
            {"component_id": comp_ids[56], "object_type": "door", "room_id": room_r006, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Interior door panel 0.9m", "catalog_item_id": "DOOR-INT-0.9", "unit_price_thb": 3500.0, "installation_method": "hinged", "notes": "bedroom 2 door"},
            {"component_id": comp_ids[57], "object_type": "door", "room_id": room_r007, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Interior door panel 0.9m", "catalog_item_id": "DOOR-INT-0.9", "unit_price_thb": 3500.0, "installation_method": "hinged", "notes": "bedroom 3 door"},
            {"component_id": comp_ids[58], "object_type": "door", "room_id": room_r008, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Interior door panel 0.8m", "catalog_item_id": "DOOR-INT-0.8", "unit_price_thb": 3000.0, "installation_method": "hinged", "notes": "bathroom 2 door"},
            {"component_id": comp_ids[59], "object_type": "door", "room_id": room_r004, "source": "template", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Interior door panel 0.9m", "catalog_item_id": "DOOR-INT-0.9", "unit_price_thb": 3500.0, "installation_method": "hinged", "notes": "hallway 1 to floor 2 door"},
            {"component_id": comp_ids[60], "object_type": "window", "room_id": "", "source": "brief", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Aluminum sliding window 1.8m", "catalog_item_id": "WIN-AL-SL-1.8", "unit_price_thb": 8000.0, "installation_method": "frame_mounted", "notes": "living room large window"},
            {"component_id": comp_ids[61], "object_type": "window", "room_id": "", "source": "brief", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Aluminum sliding window 1.5m", "catalog_item_id": "WIN-AL-SL-1.5", "unit_price_thb": 6500.0, "installation_method": "frame_mounted", "notes": "living room window"},
            {"component_id": comp_ids[62], "object_type": "window", "room_id": "", "source": "brief", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Aluminum sliding window 1.2m", "catalog_item_id": "WIN-AL-SL-1.2", "unit_price_thb": 5500.0, "installation_method": "frame_mounted", "notes": "kitchen window"},
            {"component_id": comp_ids[63], "object_type": "window", "room_id": "", "source": "brief", "confidence": "high", "discipline": "arch", "quantity": 3, "description": "Aluminum sliding window 1.5m", "catalog_item_id": "WIN-AL-SL-1.5", "unit_price_thb": 6500.0, "installation_method": "frame_mounted", "notes": "bedroom windows (3 rooms)"},
            {"component_id": comp_ids[64], "object_type": "window", "room_id": "", "source": "brief", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Aluminum jalousie window 0.6m", "catalog_item_id": "WIN-AL-JAL-0.6", "unit_price_thb": 2500.0, "installation_method": "frame_mounted", "notes": "bathroom 1 window"},
            {"component_id": comp_ids[65], "object_type": "window", "room_id": "", "source": "brief", "confidence": "high", "discipline": "arch", "quantity": 1, "description": "Aluminum jalousie window 0.6m", "catalog_item_id": "WIN-AL-JAL-0.6", "unit_price_thb": 2500.0, "installation_method": "frame_mounted", "notes": "bathroom 2 window"},
            {"component_id": comp_ids[66], "object_type": "paint", "room_id": "", "source": "default", "confidence": "medium", "discipline": "arch", "quantity": 2, "description": "Interior wall paint set 18L", "catalog_item_id": "PNT-INT-18L", "unit_price_thb": 1800.0, "installation_method": "roller", "notes": "interior walls painting"},
            {"component_id": comp_ids[67], "object_type": "paint", "room_id": "", "source": "default", "confidence": "medium", "discipline": "arch", "quantity": 1, "description": "Exterior wall paint set 18L", "catalog_item_id": "PNT-EXT-18L", "unit_price_thb": 2500.0, "installation_method": "roller", "notes": "exterior walls painting"}
        ]
    },
    "load_ir": {
        "loads": [
            {"load_id": load_ids[0], "load_type": "lighting", "room_id": room_r001, "component_id": comp_ids[0], "nominal_w": 48.0, "quantity": 4, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[1], "load_type": "convenience_outlet", "room_id": room_r001, "component_id": comp_ids[1], "nominal_w": 600.0, "quantity": 6, "demand_factor": 0.8, "load_category": "power"},
            {"load_id": load_ids[2], "load_type": "lighting", "room_id": room_r002, "component_id": comp_ids[3], "nominal_w": 36.0, "quantity": 2, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[3], "load_type": "convenience_outlet", "room_id": room_r002, "component_id": comp_ids[4], "nominal_w": 600.0, "quantity": 4, "demand_factor": 0.8, "load_category": "power"},
            {"load_id": load_ids[4], "load_type": "lighting", "room_id": room_r003, "component_id": comp_ids[6], "nominal_w": 12.0, "quantity": 1, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[5], "load_type": "lighting", "room_id": room_r005, "component_id": comp_ids[12], "nominal_w": 36.0, "quantity": 3, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[6], "load_type": "convenience_outlet", "room_id": room_r005, "component_id": comp_ids[13], "nominal_w": 600.0, "quantity": 4, "demand_factor": 0.8, "load_category": "power"},
            {"load_id": load_ids[7], "load_type": "ac", "room_id": room_r005, "component_id": comp_ids[14], "nominal_w": 1200.0, "quantity": 1, "demand_factor": 1.0, "load_category": "hvac"},
            {"load_id": load_ids[8], "load_type": "lighting", "room_id": room_r006, "component_id": comp_ids[16], "nominal_w": 24.0, "quantity": 2, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[9], "load_type": "convenience_outlet", "room_id": room_r006, "component_id": comp_ids[17], "nominal_w": 600.0, "quantity": 4, "demand_factor": 0.8, "load_category": "power"},
            {"load_id": load_ids[10], "load_type": "ac", "room_id": room_r006, "component_id": comp_ids[18], "nominal_w": 900.0, "quantity": 1, "demand_factor": 1.0, "load_category": "hvac"},
            {"load_id": load_ids[11], "load_type": "lighting", "room_id": room_r007, "component_id": comp_ids[20], "nominal_w": 24.0, "quantity": 2, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[12], "load_type": "convenience_outlet", "room_id": room_r007, "component_id": comp_ids[21], "nominal_w": 600.0, "quantity": 3, "demand_factor": 0.8, "load_category": "power"},
            {"load_id": load_ids[13], "load_type": "ac", "room_id": room_r007, "component_id": comp_ids[22], "nominal_w": 900.0, "quantity": 1, "demand_factor": 1.0, "load_category": "hvac"},
            {"load_id": load_ids[14], "load_type": "lighting", "room_id": room_r008, "component_id": comp_ids[24], "nominal_w": 12.0, "quantity": 1, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[15], "load_type": "lighting", "room_id": room_r004, "component_id": comp_ids[30], "nominal_w": 24.0, "quantity": 2, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[16], "load_type": "lighting", "room_id": room_r009, "component_id": comp_ids[32], "nominal_w": 12.0, "quantity": 1, "demand_factor": 1.0, "load_category": "lighting"},
            {"load_id": load_ids[17], "load_type": "water_heater", "room_id": room_r003, "component_id": comp_ids[8], "nominal_w": 3500.0, "quantity": 1, "demand_factor": 1.0, "load_category": "special"},
            {"load_id": load_ids[18], "load_type": "water_heater", "room_id": room_r008, "component_id": comp_ids[26], "nominal_w": 3500.0, "quantity": 1, "demand_factor": 1.0, "load_category": "special"},
            {"load_id": load_ids[19], "load_type": "water_heater", "room_id": room_r004, "component_id": comp_ids[40], "nominal_w": 200.0, "quantity": 1, "demand_factor": 1.0, "load_category": "special"}
        ],
        "circuits": [
            {"circuit_id": circuit_ids[0], "circuit_number": 1, "circuit_type": "lighting", "voltage_v": 220.0, "phases": 1, "connected_load_ids": [load_ids[0], load_ids[2], load_ids[4], load_ids[5], load_ids[8], load_ids[11], load_ids[14], load_ids[15], load_ids[16]]},
            {"circuit_id": circuit_ids[1], "circuit_number": 2, "circuit_type": "power", "voltage_v": 220.0, "phases": 1, "connected_load_ids": [load_ids[1], load_ids[6]]},
            {"circuit_id": circuit_ids[2], "circuit_number": 3, "circuit_type": "power", "voltage_v": 220.0, "phases": 1, "connected_load_ids": [load_ids[3], load_ids[9], load_ids[12]]},
            {"circuit_id": circuit_ids[3], "circuit_number": 4, "circuit_type": "ac", "voltage_v": 220.0, "phases": 1, "connected_load_ids": [load_ids[7]]},
            {"circuit_id": circuit_ids[4], "circuit_number": 5, "circuit_type": "ac", "voltage_v": 220.0, "phases": 1, "connected_load_ids": [load_ids[10]]},
            {"circuit_id": circuit_ids[5], "circuit_number": 6, "circuit_type": "ac", "voltage_v": 220.0, "phases": 1, "connected_load_ids": [load_ids[13]]},
            {"circuit_id": circuit_ids[6], "circuit_number": 7, "circuit_type": "special", "voltage_v": 220.0, "phases": 1, "connected_load_ids": [load_ids[17], load_ids[18], load_ids[19]]}
        ],
        "summary": {
            "total_connected_w": 15294.0,
            "total_demand_w": 13750.0,
            "total_apparent_va": 16176.47,
            "total_ac_btu": 30000.0,
            "lighting_load_w": 228.0,
            "power_load_w": 10200.0,
            "hvac_load_w": 3000.0,
            "special_load_w": 7200.0
        },
        "audit_trail": {
            "generated_by": "scaffold-golden-v1.0",
            "calculation_method": "wst_2001_56",
            "assumptions": [
                "Demand factor 0.8 for convenience outlets per \u0e27\u0e2a\u0e17. 2001-56",
                "Water heater loads at 100% demand factor",
                "AC loads at 100% demand factor",
                "Lighting loads at 100% demand factor"
            ],
            "warnings": [
                "Total demand exceeds 15kVA threshold \u2014 main breaker sizing required"
            ]
        }
    },
    "boq_ir": {
        "items": [
            {"item_id": boq_ids[0], "section": "structural", "description_th": "\u0e07\u0e32\u0e19\u0e10\u0e32\u0e19\u0e23\u0e32\u0e01\u0e41\u0e16\u0e1a", "description_en": "Strip footing works", "unit": "ea", "quantity": 12.0, "unit_price_thb": 3500.0, "total_price_thb": 42000.0, "discipline": "structural", "notes": "12 footings"},
            {"item_id": boq_ids[1], "section": "structural", "description_th": "\u0e07\u0e32\u0e19\u0e40\u0e2a\u0e32\u0e04\u0e2d\u0e19\u0e01\u0e23\u0e35\u0e15", "description_en": "RC column works", "unit": "ea", "quantity": 12.0, "unit_price_thb": 4500.0, "total_price_thb": 54000.0, "discipline": "structural", "notes": "12 columns 200x200mm"},
            {"item_id": boq_ids[2], "section": "structural", "description_th": "\u0e07\u0e32\u0e19\u0e04\u0e32\u0e19\u0e04\u0e2d\u0e19\u0e01\u0e23\u0e35\u0e15", "description_en": "RC beam works", "unit": "ea", "quantity": 16.0, "unit_price_thb": 5500.0, "total_price_thb": 88000.0, "discipline": "structural", "notes": "16 beams 200x400mm"},
            {"item_id": boq_ids[3], "section": "structural", "description_th": "\u0e07\u0e32\u0e19\u0e1e\u0e37\u0e49\u0e19\u0e04\u0e2d\u0e19\u0e01\u0e23\u0e35\u0e15", "description_en": "RC slab works", "unit": "lump_sum", "quantity": 1.0, "unit_price_thb": 85000.0, "total_price_thb": 85000.0, "discipline": "structural", "notes": "150mm thick slab 92 sqm"},
            {"item_id": boq_ids[4], "section": "structural", "description_th": "\u0e07\u0e32\u0e19\u0e1a\u0e31\u0e19\u0e44\u0e14\u0e04\u0e2d\u0e19\u0e01\u0e23\u0e35\u0e15", "description_en": "RC staircase works", "unit": "ea", "quantity": 1.0, "unit_price_thb": 45000.0, "total_price_thb": 45000.0, "discipline": "structural", "notes": "1.2m wide staircase"},
            {"item_id": boq_ids[5], "section": "architectural", "description_th": "\u0e07\u0e32\u0e19\u0e01\u0e48\u0e2d\u0e2d\u0e34\u0e10\u0e21\u0e27\u0e25\u0e40\u0e1a\u0e32", "description_en": "Lightweight block wall works", "unit": "sqm", "quantity": 180.0, "unit_price_thb": 450.0, "total_price_thb": 81000.0, "discipline": "arch", "notes": "all walls"},
            {"item_id": boq_ids[6], "section": "architectural", "description_th": "\u0e07\u0e32\u0e19\u0e09\u0e32\u0e1a\u0e1b\u0e39\u0e19\u0e1c\u0e19\u0e31\u0e07", "description_en": "Wall plastering works", "unit": "sqm", "quantity": 360.0, "unit_price_thb": 120.0, "total_price_thb": 43200.0, "discipline": "arch", "notes": "both sides rendering"},
            {"item_id": boq_ids[7], "section": "architectural", "description_th": "\u0e01\u0e23\u0e30\u0e40\u0e1a\u0e37\u0e49\u0e2d\u0e07\u0e1b\u0e39\u0e1e\u0e37\u0e49\u0e19\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e31\u0e48\u0e07\u0e40\u0e25\u0e48\u0e19", "description_en": "Living room floor tile", "unit": "sqm", "quantity": 20.0, "unit_price_thb": 320.0, "total_price_thb": 6400.0, "discipline": "arch", "notes": "ceramic 60x60cm"},
            {"item_id": boq_ids[8], "section": "architectural", "description_th": "\u0e01\u0e23\u0e30\u0e40\u0e1a\u0e37\u0e49\u0e2d\u0e07\u0e1b\u0e39\u0e1e\u0e37\u0e49\u0e19\u0e2b\u0e49\u0e2d\u0e07\u0e04\u0e23\u0e31\u0e27", "description_en": "Kitchen floor tile", "unit": "sqm", "quantity": 12.0, "unit_price_thb": 320.0, "total_price_thb": 3840.0, "discipline": "arch", "notes": "ceramic 60x60cm"},
            {"item_id": boq_ids[9], "section": "architectural", "description_th": "\u0e01\u0e23\u0e30\u0e40\u0e1a\u0e37\u0e49\u0e2d\u0e07\u0e1b\u0e39\u0e1e\u0e37\u0e49\u0e19\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33 1", "description_en": "Bathroom 1 floor tile", "unit": "sqm", "quantity": 4.0, "unit_price_thb": 280.0, "total_price_thb": 1120.0, "discipline": "arch", "notes": "anti-slip 30x30cm"},
            {"item_id": boq_ids[10], "section": "architectural", "description_th": "\u0e01\u0e23\u0e30\u0e40\u0e1a\u0e37\u0e49\u0e2d\u0e07\u0e1b\u0e39\u0e1e\u0e37\u0e49\u0e19\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33 2", "description_en": "Bathroom 2 floor tile", "unit": "sqm", "quantity": 4.0, "unit_price_thb": 280.0, "total_price_thb": 1120.0, "discipline": "arch", "notes": "anti-slip 30x30cm"},
            {"item_id": boq_ids[11], "section": "architectural", "description_th": "\u0e01\u0e23\u0e30\u0e40\u0e1a\u0e37\u0e49\u0e2d\u0e07\u0e1a\u0e38\u0e1c\u0e19\u0e31\u0e07\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33 1", "description_en": "Bathroom 1 wall tile", "unit": "sqm", "quantity": 12.0, "unit_price_thb": 250.0, "total_price_thb": 3000.0, "discipline": "arch", "notes": "ceramic 30x60cm"},
            {"item_id": boq_ids[12], "section": "architectural", "description_th": "\u0e01\u0e23\u0e30\u0e40\u0e1a\u0e37\u0e49\u0e2d\u0e07\u0e1a\u0e38\u0e1c\u0e19\u0e31\u0e07\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33 2", "description_en": "Bathroom 2 wall tile", "unit": "sqm", "quantity": 12.0, "unit_price_thb": 250.0, "total_price_thb": 3000.0, "discipline": "arch", "notes": "ceramic 30x60cm"},
            {"item_id": boq_ids[13], "section": "architectural", "description_th": "\u0e1e\u0e37\u0e49\u0e19\u0e44\u0e21\u0e49\u0e25\u0e32\u0e21\u0e34\u0e40\u0e19\u0e15\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e2d\u0e19 1", "description_en": "Bedroom 1 laminate floor", "unit": "sqm", "quantity": 16.0, "unit_price_thb": 450.0, "total_price_thb": 7200.0, "discipline": "arch", "notes": "laminate 4V-groove"},
            {"item_id": boq_ids[14], "section": "architectural", "description_th": "\u0e1e\u0e37\u0e49\u0e19\u0e44\u0e21\u0e49\u0e25\u0e32\u0e21\u0e34\u0e40\u0e19\u0e15\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e2d\u0e19 2", "description_en": "Bedroom 2 laminate floor", "unit": "sqm", "quantity": 14.0, "unit_price_thb": 450.0, "total_price_thb": 6300.0, "discipline": "arch", "notes": "laminate 4V-groove"},
            {"item_id": boq_ids[15], "section": "architectural", "description_th": "\u0e1e\u0e37\u0e49\u0e19\u0e44\u0e21\u0e49\u0e25\u0e32\u0e21\u0e34\u0e40\u0e19\u0e15\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e2d\u0e19 3", "description_en": "Bedroom 3 laminate floor", "unit": "sqm", "quantity": 12.0, "unit_price_thb": 450.0, "total_price_thb": 5400.0, "discipline": "arch", "notes": "laminate 4V-groove"},
            {"item_id": boq_ids[16], "section": "architectural", "description_th": "\u0e1b\u0e23\u0e30\u0e15\u0e39\u0e2b\u0e19\u0e49\u0e32\u0e40\u0e02\u0e49\u0e32 1.2m", "description_en": "Main entrance door 1.2m", "unit": "ea", "quantity": 1.0, "unit_price_thb": 12000.0, "total_price_thb": 12000.0, "discipline": "arch", "notes": "panel door with frame"},
            {"item_id": boq_ids[17], "section": "architectural", "description_th": "\u0e1b\u0e23\u0e30\u0e15\u0e39\u0e20\u0e32\u0e22\u0e43\u0e19 0.9m", "description_en": "Interior door 0.9m", "unit": "ea", "quantity": 5.0, "unit_price_thb": 3500.0, "total_price_thb": 17500.0, "discipline": "arch", "notes": "5 doors 0.9m"},
            {"item_id": boq_ids[18], "section": "architectural", "description_th": "\u0e1b\u0e23\u0e30\u0e15\u0e39\u0e20\u0e32\u0e22\u0e43\u0e19 0.8m", "description_en": "Interior door 0.8m", "unit": "ea", "quantity": 2.0, "unit_price_thb": 3000.0, "total_price_thb": 6000.0, "discipline": "arch", "notes": "2 bathroom doors 0.8m"},
            {"item_id": boq_ids[19], "section": "architectural", "description_th": "\u0e2b\u0e19\u0e49\u0e32\u0e15\u0e48\u0e32\u0e07\u0e2d\u0e25\u0e39\u0e21\u0e34\u0e40\u0e19\u0e35\u0e22\u0e21\u0e1a\u0e32\u0e19\u0e40\u0e25\u0e37\u0e48\u0e2d\u0e19 1.8m", "description_en": "Aluminum sliding window 1.8m", "unit": "ea", "quantity": 1.0, "unit_price_thb": 8000.0, "total_price_thb": 8000.0, "discipline": "arch", "notes": "living room large"},
            {"item_id": boq_ids[20], "section": "architectural", "description_th": "\u0e2b\u0e19\u0e49\u0e32\u0e15\u0e48\u0e32\u0e07\u0e2d\u0e25\u0e39\u0e21\u0e34\u0e40\u0e19\u0e35\u0e22\u0e21\u0e1a\u0e32\u0e19\u0e40\u0e25\u0e37\u0e48\u0e2d\u0e19 1.5m", "description_en": "Aluminum sliding window 1.5m", "unit": "ea", "quantity": 4.0, "unit_price_thb": 6500.0, "total_price_thb": 26000.0, "discipline": "arch", "notes": "living room + 3 bedrooms"},
            {"item_id": boq_ids[21], "section": "architectural", "description_th": "\u0e2b\u0e19\u0e49\u0e32\u0e15\u0e48\u0e32\u0e07\u0e2d\u0e25\u0e39\u0e21\u0e34\u0e40\u0e19\u0e35\u0e22\u0e21\u0e1a\u0e32\u0e19\u0e40\u0e25\u0e37\u0e48\u0e2d\u0e19 1.2m", "description_en": "Aluminum sliding window 1.2m", "unit": "ea", "quantity": 1.0, "unit_price_thb": 5500.0, "total_price_thb": 5500.0, "discipline": "arch", "notes": "kitchen window"},
            {"item_id": boq_ids[22], "section": "architectural", "description_th": "\u0e2b\u0e19\u0e49\u0e32\u0e15\u0e48\u0e32\u0e07\u0e2d\u0e25\u0e39\u0e21\u0e34\u0e40\u0e19\u0e35\u0e22\u0e21\u0e40\u0e01\u0e25\u0e47\u0e14 0.6m", "description_en": "Aluminum jalousie window 0.6m", "unit": "ea", "quantity": 2.0, "unit_price_thb": 2500.0, "total_price_thb": 5000.0, "discipline": "arch", "notes": "bathroom windows"},
            {"item_id": boq_ids[23], "section": "architectural", "description_th": "\u0e07\u0e32\u0e19\u0e2a\u0e35\u0e1c\u0e19\u0e31\u0e07\u0e20\u0e32\u0e22\u0e43\u0e19", "description_en": "Interior wall paint", "unit": "set", "quantity": 2.0, "unit_price_thb": 1800.0, "total_price_thb": 3600.0, "discipline": "arch", "notes": "2 sets 18L"},
            {"item_id": boq_ids[24], "section": "architectural", "description_th": "\u0e07\u0e32\u0e19\u0e2a\u0e35\u0e1c\u0e19\u0e31\u0e07\u0e20\u0e32\u0e22\u0e19\u0e2d\u0e01", "description_en": "Exterior wall paint", "unit": "set", "quantity": 1.0, "unit_price_thb": 2500.0, "total_price_thb": 2500.0, "discipline": "arch", "notes": "1 set 18L"},
            {"item_id": boq_ids[25], "section": "electrical", "description_th": "\u0e0a\u0e38\u0e14\u0e42\u0e04\u0e21\u0e44\u0e1f LED 12W", "description_en": "LED downlight 12W set", "unit": "ea", "quantity": 18.0, "unit_price_thb": 250.0, "total_price_thb": 4500.0, "discipline": "elec", "notes": "all downlights"},
            {"item_id": boq_ids[26], "section": "electrical", "description_th": "\u0e0a\u0e38\u0e14\u0e42\u0e04\u0e21\u0e44\u0e1f LED 18W", "description_en": "LED surface mount 18W set", "unit": "ea", "quantity": 2.0, "unit_price_thb": 350.0, "total_price_thb": 700.0, "discipline": "elec", "notes": "kitchen surface mounts"},
            {"item_id": boq_ids[27], "section": "electrical", "description_th": "\u0e0a\u0e38\u0e14\u0e42\u0e04\u0e21\u0e44\u0e1f\u0e01\u0e31\u0e19\u0e04\u0e27\u0e32\u0e21\u0e0a\u0e37\u0e49\u0e19 12W IP44", "description_en": "LED moisture-proof 12W IP44", "unit": "ea", "quantity": 2.0, "unit_price_thb": 450.0, "total_price_thb": 900.0, "discipline": "elec", "notes": "bathroom lights"},
            {"item_id": boq_ids[28], "section": "electrical", "description_th": "\u0e40\u0e15\u0e49\u0e32\u0e23\u0e31\u0e1a 16A \u0e1e\u0e23\u0e49\u0e2d\u0e21\u0e2a\u0e32\u0e22\u0e14\u0e34\u0e19", "description_en": "Universal outlet 16A with ground", "unit": "ea", "quantity": 21.0, "unit_price_thb": 180.0, "total_price_thb": 3780.0, "discipline": "elec", "notes": "all convenience outlets"},
            {"item_id": boq_ids[29], "section": "electrical", "description_th": "\u0e2a\u0e27\u0e34\u0e15\u0e0b\u0e4c 1 \u0e17\u0e32\u0e07", "description_en": "1-gang switch", "unit": "ea", "quantity": 6.0, "unit_price_thb": 120.0, "total_price_thb": 720.0, "discipline": "elec", "notes": "individual room switches"},
            {"item_id": boq_ids[30], "section": "electrical", "description_th": "\u0e2a\u0e27\u0e34\u0e15\u0e0b\u0e4c 2 \u0e17\u0e32\u0e07", "description_en": "2-gang switch", "unit": "ea", "quantity": 2.0, "unit_price_thb": 180.0, "total_price_thb": 360.0, "discipline": "elec", "notes": "hallway switches"},
            {"item_id": boq_ids[31], "section": "electrical", "description_th": "\u0e40\u0e04\u0e23\u0e37\u0e48\u0e2d\u0e07\u0e1b\u0e23\u0e31\u0e1a\u0e2d\u0e32\u0e01\u0e32\u0e28 12000 BTU", "description_en": "Split type AC 12000 BTU", "unit": "ea", "quantity": 1.0, "unit_price_thb": 18000.0, "total_price_thb": 18000.0, "discipline": "elec", "notes": "bedroom 1"},
            {"item_id": boq_ids[32], "section": "electrical", "description_th": "\u0e40\u0e04\u0e23\u0e37\u0e48\u0e2d\u0e07\u0e1b\u0e23\u0e31\u0e1a\u0e2d\u0e32\u0e01\u0e32\u0e28 9000 BTU", "description_en": "Split type AC 9000 BTU", "unit": "ea", "quantity": 2.0, "unit_price_thb": 15000.0, "total_price_thb": 30000.0, "discipline": "elec", "notes": "bedrooms 2 and 3"},
            {"item_id": boq_ids[33], "section": "electrical", "description_th": "\u0e1e\u0e31\u0e14\u0e25\u0e21\u0e14\u0e39\u0e14\u0e2d\u0e32\u0e01\u0e32\u0e28", "description_en": "Exhaust fan 6 inch", "unit": "ea", "quantity": 2.0, "unit_price_thb": 850.0, "total_price_thb": 1700.0, "discipline": "elec", "notes": "bathroom ventilation"},
            {"item_id": boq_ids[34], "section": "electrical", "description_th": "\u0e40\u0e14\u0e34\u0e19\u0e2a\u0e32\u0e22\u0e44\u0e1f\u0e41\u0e25\u0e30\u0e17\u0e48\u0e2d\u0e23\u0e49\u0e2d\u0e22\u0e2a\u0e32\u0e22", "description_en": "Wiring and conduit works", "unit": "lump_sum", "quantity": 1.0, "unit_price_thb": 35000.0, "total_price_thb": 35000.0, "discipline": "elec", "notes": "complete wiring system"},
            {"item_id": boq_ids[35], "section": "electrical", "description_th": "\u0e15\u0e39\u0e49\u0e44\u0e1f\u0e41\u0e25\u0e30\u0e2d\u0e38\u0e1b\u0e01\u0e23\u0e13\u0e4c\u0e1b\u0e49\u0e2d\u0e07\u0e01\u0e31\u0e19", "description_en": "Distribution board and protectives", "unit": "lump_sum", "quantity": 1.0, "unit_price_thb": 15000.0, "total_price_thb": 15000.0, "discipline": "elec", "notes": "main DB + MCBs + RCD"},
            {"item_id": boq_ids[36], "section": "plumbing", "description_th": "\u0e23\u0e30\u0e1a\u0e1a\u0e17\u0e48\u0e2d\u0e19\u0e49\u0e33\u0e23\u0e49\u0e2d\u0e19\u0e19\u0e49\u0e33\u0e40\u0e22\u0e47\u0e19", "description_en": "Hot and cold water piping", "unit": "lump_sum", "quantity": 1.0, "unit_price_thb": 25000.0, "total_price_thb": 25000.0, "discipline": "plumb", "notes": "CPVC + PPR piping"},
            {"item_id": boq_ids[37], "section": "plumbing", "description_th": "\u0e23\u0e30\u0e1a\u0e1a\u0e17\u0e48\u0e2d\u0e19\u0e49\u0e33\u0e17\u0e34\u0e49\u0e07\u0e41\u0e25\u0e30\u0e23\u0e30\u0e1a\u0e32\u0e22\u0e19\u0e49\u0e33", "description_en": "Drainage and wastewater piping", "unit": "lump_sum", "quantity": 1.0, "unit_price_thb": 20000.0, "total_price_thb": 20000.0, "discipline": "plumb", "notes": "PVC drainage system"},
            {"item_id": boq_ids[38], "section": "plumbing", "description_th": "\u0e40\u0e04\u0e23\u0e37\u0e48\u0e2d\u0e07\u0e17\u0e4d\u0e32\u0e19\u0e49\u0e33\u0e2d\u0e38\u0e48\u0e19 3500W", "description_en": "Electric water heater 3500W", "unit": "ea", "quantity": 2.0, "unit_price_thb": 3500.0, "total_price_thb": 7000.0, "discipline": "plumb", "notes": "both bathrooms"},
            {"item_id": boq_ids[39], "section": "plumbing", "description_th": "\u0e2d\u0e48\u0e32\u0e07\u0e25\u0e49\u0e32\u0e07\u0e2b\u0e19\u0e49\u0e32\u0e1e\u0e23\u0e49\u0e2d\u0e21\u0e01\u0e47\u0e2d\u0e01\u0e19\u0e49\u0e33", "description_en": "Wall-hung sink with faucet", "unit": "set", "quantity": 2.0, "unit_price_thb": 2500.0, "total_price_thb": 5000.0, "discipline": "plumb", "notes": "both bathrooms"},
            {"item_id": boq_ids[40], "section": "plumbing", "description_th": "\u0e42\u0e16\u0e2a\u0e49\u0e27\u0e21\u0e0a\u0e31\u0e01\u0e42\u0e04\u0e23\u0e01 2 \u0e0a\u0e34\u0e49\u0e19", "description_en": "Water closet 2-piece set", "unit": "set", "quantity": 2.0, "unit_price_thb": 4500.0, "total_price_thb": 9000.0, "discipline": "plumb", "notes": "both bathrooms"},
            {"item_id": boq_ids[41], "section": "plumbing", "description_th": "\u0e0a\u0e38\u0e14\u0e1d\u0e31\u0e01\u0e1a\u0e31\u0e27\u0e1e\u0e23\u0e49\u0e2d\u0e21\u0e2a\u0e32\u0e22\u0e22\u0e32\u0e07", "description_en": "Shower set with rain head", "unit": "set", "quantity": 2.0, "unit_price_thb": 3500.0, "total_price_thb": 7000.0, "discipline": "plumb", "notes": "both bathrooms"},
            {"item_id": boq_ids[42], "section": "plumbing", "description_th": "\u0e2d\u0e48\u0e32\u0e07\u0e25\u0e49\u0e32\u0e07\u0e08\u0e32\u0e19\u0e2a\u0e41\u0e15\u0e19\u0e40\u0e25\u0e2a", "description_en": "Stainless steel kitchen sink", "unit": "set", "quantity": 1.0, "unit_price_thb": 3500.0, "total_price_thb": 3500.0, "discipline": "plumb", "notes": "kitchen"},
            {"item_id": boq_ids[43], "section": "plumbing", "description_th": "\u0e1b\u0e31\u0e49\u0e21\u0e19\u0e49\u0e33\u0e2d\u0e31\u0e15\u0e42\u0e19\u0e21\u0e31\u0e15\u0e34 200W", "description_en": "Water pump 200W auto", "unit": "ea", "quantity": 1.0, "unit_price_thb": 4500.0, "total_price_thb": 4500.0, "discipline": "plumb", "notes": "water supply"},
            {"item_id": boq_ids[44], "section": "plumbing", "description_th": "\u0e16\u0e31\u0e07\u0e19\u0e49\u0e33 1000L", "description_en": "Water tank 1000L PE", "unit": "ea", "quantity": 1.0, "unit_price_thb": 3500.0, "total_price_thb": 3500.0, "discipline": "plumb", "notes": "roof tank"},
            {"item_id": boq_ids[45], "section": "finishing", "description_th": "\u0e07\u0e32\u0e19\u0e1d\u0e49\u0e32\u0e40\u0e1e\u0e14\u0e32\u0e19\u0e22\u0e34\u0e1b\u0e0b\u0e31\u0e21", "description_en": "Gypsum ceiling works", "unit": "sqm", "quantity": 92.0, "unit_price_thb": 350.0, "total_price_thb": 32200.0, "discipline": "arch", "notes": "all rooms ceiling"},
            {"item_id": boq_ids[46], "section": "finishing", "description_th": "\u0e07\u0e32\u0e19\u0e2b\u0e25\u0e31\u0e07\u0e04\u0e32\u0e21\u0e38\u0e07\u0e01\u0e23\u0e30\u0e40\u0e1a\u0e37\u0e49\u0e2d\u0e07", "description_en": "Roof tile covering", "unit": "sqm", "quantity": 120.0, "unit_price_thb": 550.0, "total_price_thb": 66000.0, "discipline": "structural", "notes": "gable roof with concrete tiles"},
            {"item_id": boq_ids[47], "section": "finishing", "description_th": "\u0e1a\u0e31\u0e27\u0e40\u0e0a\u0e34\u0e49\u0e32\u0e1c\u0e19\u0e31\u0e07", "description_en": "Skirting board", "unit": "m", "quantity": 150.0, "unit_price_thb": 80.0, "total_price_thb": 12000.0, "discipline": "arch", "notes": "all rooms"},
            {"item_id": boq_ids[48], "section": "finishing", "description_th": "\u0e07\u0e32\u0e19\u0e2a\u0e38\u0e02\u0e20\u0e31\u0e13\u0e11\u0e4c\u0e41\u0e25\u0e30\u0e01\u0e23\u0e30\u0e08\u0e01", "description_en": "Sanitary ware and mirrors", "unit": "lump_sum", "quantity": 1.0, "unit_price_thb": 15000.0, "total_price_thb": 15000.0, "discipline": "plumb", "notes": "bathroom accessories"}
        ],
        "section_totals": [
            ["structural", 314000.0],
            ["architectural", 247680.0],
            ["electrical", 110660.0],
            ["plumbing", 84500.0],
            ["finishing", 125200.0]
        ],
        "grand_total_thb": 882040.0,
        "currency_code": "THB"
    },
    "report_ir": {
        "sections": [
            {
                "section_id": "rpt-001",
                "title_th": "\u0e02\u0e49\u0e2d\u0e21\u0e39\u0e25\u0e42\u0e04\u0e23\u0e07\u0e01\u0e32\u0e23",
                "title_en": "Project Information",
                "content_markdown": "## Project Information\n\n- **Project:** \u0e1a\u0e49\u0e32\u0e19 2 \u0e0a\u0e31\u0e49\u0e19 3 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e2d\u0e19 2 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33\n- **Budget:** 2.5 \u0e25\u0e49\u0e32\u0e19\u0e1a\u0e32\u0e17\n- **Land Area:** 50 \u0e15\u0e23.\u0e27.\n- **Building Type:** House\n- **Total Floor Area:** 92 sqm",
                "sort_order": 1
            },
            {
                "section_id": "rpt-002",
                "title_th": "\u0e2a\u0e23\u0e38\u0e1b\u0e07\u0e32\u0e19\u0e2a\u0e16\u0e32\u0e1b\u0e31\u0e15\u0e22\u0e01\u0e23\u0e23\u0e21",
                "title_en": "Architectural Summary",
                "content_markdown": "## Architectural Summary\n\n- 9 rooms total across 2 floors\n- Living room: 20 sqm, Kitchen: 12 sqm\n- 3 Bedrooms: 16, 14, 12 sqm\n- 2 Bathrooms: 4 sqm each\n- 2 Hallways: 6 sqm, 4 sqm",
                "sort_order": 2
            },
            {
                "section_id": "rpt-003",
                "title_th": "\u0e2a\u0e23\u0e38\u0e1b\u0e07\u0e32\u0e19\u0e44\u0e1f\u0e1f\u0e49\u0e32",
                "title_en": "Electrical Summary",
                "content_markdown": "## Electrical Summary\n\n- Total connected load: 15.29 kW\n- Total demand load: 13.75 kW\n- Lighting: 228 W\n- Power outlets: 10.20 kW\n- HVAC: 3.00 kW (30,000 BTU)\n- Special loads: 7.20 kW (water heaters, pump)",
                "sort_order": 3
            },
            {
                "section_id": "rpt-004",
                "title_th": "\u0e2a\u0e23\u0e38\u0e1b\u0e07\u0e32\u0e19\u0e2a\u0e38\u0e02\u0e32\u0e20\u0e34\u0e1a\u0e32\u0e25",
                "title_en": "Plumbing Summary",
                "content_markdown": "## Plumbing Summary\n\n- 2 water heaters 3500W each\n- 2 sinks, 2 toilets, 2 shower sets\n- Kitchen sink, water pump, roof tank\n- CPVC hot/cold water piping system\n- PVC drainage system",
                "sort_order": 4
            },
            {
                "section_id": "rpt-005",
                "title_th": "\u0e1b\u0e23\u0e30\u0e21\u0e32\u0e13\u0e23\u0e32\u0e04\u0e32\u0e01\u0e48\u0e2d\u0e2a\u0e23\u0e49\u0e32\u0e07",
                "title_en": "Cost Estimate Summary",
                "content_markdown": "## Cost Estimate Summary\n\n| Section | Amount (THB) |\n|---------|-------------|\n| Structural | 314,000 |\n| Architectural | 247,680 |\n| Electrical | 110,660 |\n| Plumbing | 84,500 |\n| Finishing | 125,200 |\n| **Grand Total** | **882,040** |",
                "sort_order": 5
            }
        ],
        "compliance_notes": [
            {
                "regulation_ref": "\u0e27\u0e2a\u0e17. 2001-56",
                "status": "compliant",
                "detail": "Electrical design follows Engineering Institute of Thailand wiring regulations"
            },
            {
                "regulation_ref": "\u0e21\u0e2d\u0e01. 11",
                "status": "compliant",
                "detail": "Cable sizing per Thai Industrial Standard for wires"
            },
            {
                "regulation_ref": "\u0e01\u0e0e\u0e2b\u0e21\u0e32\u0e22\u0e04\u0e27\u0e1a\u0e04\u0e38\u0e21\u0e2d\u0e32\u0e04\u0e32\u0e23 2522",
                "status": "compliant",
                "detail": "Building complies with Thai Building Control Act B.E. 2522"
            }
        ],
        "sign_off_data": {
            "engineer_name": "",
            "engineer_license": "",
            "signed_at": None
        },
        "metadata": {
            "project_name": "\u0e1a\u0e49\u0e32\u0e19 2 \u0e0a\u0e31\u0e49\u0e19 3 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e2d\u0e19 2 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33",
            "document_number": "SCAFFOLD-DSN-001",
            "revision": "A",
            "prepared_by": "SCAFFOLD AI System",
            "reviewed_by": "",
            "date_issued": "2026-01-01T00:00:42+00:00"
        }
    },
    "engineering_ir": {
        "floor_to_floor_m": 3.0,
        "ceiling_height_m": 2.7,
        "wall_exterior_mm": 200,
        "wall_interior_mm": 100,
        "slab_thickness_mm": 150,
        "beam_size_mm": "200x400",
        "column_size_mm": "200x200",
        "foundation_type": "strip_footing",
        "roof_type": "gable_roof",
        "roof_pitch_deg": 30.0,
        "concrete_grade": "fc24",
        "steel_grade": "SD40",
        "seismic_zone": 1,
        "wind_zone": 2,
        "soil_bearing_capacity_kpa": 120.0,
        "design_life_years": 50,
        "building_height_m": 6.0,
        "building_area_sqm": 92.0,
        "total_livable_area_sqm": 92.0,
        "notes": "Standard Thai residential construction parameters per \u0e27\u0e2a\u0e17. standards"
    }
}

# ── Write out ──
with open(CAIR_PATH, "w", encoding="utf-8") as f:
    json.dump(cair, f, indent=2, ensure_ascii=False)

print("Written to", CAIR_PATH)

# ── Verification ──
def is_v5(uid_str):
    try:
        return uuid.UUID(uid_str).version == 5
    except ValueError:
        return False

all_uuids = []
for floor in cair["spatial_ir"]["floors"]:
    all_uuids.append(floor["floor_id"])
    for room in floor["rooms"]:
        all_uuids.append(room["room_id"])
        for wall in room["walls"]:
            all_uuids.append(wall["wall_id"])
            for op in wall["openings"]:
                all_uuids.append(op["opening_id"])
                all_uuids.append(op["wall_ref"])

for comp in cair["component_ir"]["components"]:
    all_uuids.append(comp["component_id"])
for load in cair["load_ir"]["loads"]:
    all_uuids.append(load["load_id"])
for circ in cair["load_ir"]["circuits"]:
    all_uuids.append(circ["circuit_id"])
for item in cair["boq_ir"]["items"]:
    all_uuids.append(item["item_id"])

non_v5 = [u for u in all_uuids if not is_v5(u)]
if non_v5:
    print("FAIL:", len(non_v5), "UUIDs are NOT version 5")
else:
    print("OK All", len(all_uuids), "UUIDs are version 5")

# brief_hash
with open(BRIEF_PATH, "r", encoding="utf-8") as f:
    bt = f.read()
if cair["brief_hash"] == compute_brief_hash(bt):
    print("OK brief_hash is correct")
else:
    print("FAIL brief_hash")

# catalog_snapshot_hash
expected_cat = compute_ir_hash("catalog_snapshot_v1_thai_residential")
if cair["catalog_snapshot_hash"] == expected_cat:
    print("OK catalog_snapshot_hash is correct")
else:
    print("FAIL catalog_snapshot_hash")

# Empty room_ids
empty_comps = [c for c in cair["component_ir"]["components"] if c["room_id"] == ""]
print("INFO:", len(empty_comps), "components have empty room_id (building-level)")

# Room refs
existing_rooms = {r["room_id"] for f in cair["spatial_ir"]["floors"] for r in f["rooms"]}
existing_rooms.add("")
bad = [c for c in cair["component_ir"]["components"] if c["room_id"] not in existing_rooms]
if bad:
    print("FAIL:", len(bad), "bad component room refs")
else:
    print("OK All component room refs valid")

# Load refs
bad_l = [l for l in cair["load_ir"]["loads"] if l["room_id"] not in existing_rooms]
if bad_l:
    print("FAIL:", len(bad_l), "bad load room refs")
else:
    print("OK All load room refs valid")

# Component refs in loads
comp_ids_set = {c["component_id"] for c in cair["component_ir"]["components"]}
bad_lc = [l for l in cair["load_ir"]["loads"] if l["component_id"] and l["component_id"] not in comp_ids_set]
if bad_lc:
    print("FAIL:", len(bad_lc), "bad load component refs")
else:
    print("OK All load component refs valid")

# Circuit refs
load_ids_set = {l["load_id"] for l in cair["load_ir"]["loads"]}
bad_c = []
for circ in cair["load_ir"]["circuits"]:
    for lid in circ["connected_load_ids"]:
        if lid not in load_ids_set:
            bad_c.append((circ["circuit_id"], lid))
if bad_c:
    print("FAIL:", len(bad_c), "bad circuit load refs")
else:
    print("OK All circuit load refs valid")

# Counts
by_source = {}
for c in cair["component_ir"]["components"]:
    by_source[c["source"]] = by_source.get(c["source"], 0) + 1
print("Components:", len(cair["component_ir"]["components"]), "by source:", by_source)

by_disc = {}
for c in cair["component_ir"]["components"]:
    by_disc[c["discipline"]] = by_disc.get(c["discipline"], 0) + 1
print("Components by discipline:", by_disc)

rooms_per_floor = [len(f["rooms"]) for f in cair["spatial_ir"]["floors"]]
print("Rooms per floor:", rooms_per_floor, "Total:", sum(rooms_per_floor))
