import json
import os

def generate_cases():
    os.makedirs("src/backend/tests/fixtures/geometry_cases", exist_ok=True)
    
    # ----------------------------------------------------
    # Case A: Canonical Detached House
    # ----------------------------------------------------
    case_a = {
        "_metadata": {
            "description": "Case A: Canonical Detached House (Rectangular lot, 2-story, gable roof, isolated footing)",
            "scenario": "Case A - Canonical Detached House",
            "version": "v1.1",
            "date": "2026-05-24",
            "notes": "Units in meters and degrees. Local coordinate system. Standard isolated footing on normal soil.",
            "units": {
                "length": "meter",
                "angle": "degree",
                "coordinate_system": "local_project_origin"
            },
            "valid_for_construction": False
        },
        "project": {
            "id": "aaaaaaaa-0001-0001-0001-00000000000a",
            "code": "GEOM-CASE-A",
            "name": "Case A: Canonical Detached House",
            "status": "draft",
            "properties": {
                "setback_rules": {
                    "front_m": 4.0,
                    "rear_m": 4.0,
                    "left_m": 4.0,
                    "right_m": 4.0
                },
                "road_frontage": [
                    {
                        "start_vertex_index": 0,
                        "end_vertex_index": 1,
                        "road_name": "Public Road (Front)",
                        "road_width_m": 8.0
                    }
                ],
                "utility_connections": {
                    "water_meter": {"x_m": 11.5, "y_m": -3.5, "type": "cold_supply"},
                    "electric_meter": {"x_m": 11.8, "y_m": -3.5, "type": "overhead_electric"},
                    "sewer_discharge": {"x_m": 2.0, "y_m": -4.0, "type": "public_drain"}
                }
            }
        },
        "floors": [
            {
                "id": "bbbbbbbb-0001-0001-0001-0000000000a1",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_number": 1,
                "name": "Ground Floor",
                "area_sqm": 96.0,
                "status": "preliminary",
                "properties": {
                    "z_top_mm": 0,
                    "z_bottom_mm": -150,
                    "slab_thickness_mm": 150
                }
            },
            {
                "id": "bbbbbbbb-0001-0001-0001-0000000000a2",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_number": 2,
                "name": "Floor 2",
                "area_sqm": 96.0,
                "status": "preliminary",
                "properties": {
                    "z_top_mm": 3200,
                    "z_bottom_mm": 3050,
                    "slab_thickness_mm": 150
                }
            }
        ],
        "rooms": [
            {
                "id": "cccccccc-0001-0001-0001-000000000a01",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "room_code": "R101",
                "name": "Living Room",
                "name_th": "ห้องนั่งเล่น",
                "room_type": "living",
                "area_sqm": 24.0,
                "width_m": 4.0,
                "length_m": 6.0,
                "status": "preliminary",
                "source": "ai"
            },
            {
                "id": "cccccccc-0001-0001-0001-000000000a02",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "room_code": "R102",
                "name": "Kitchen",
                "name_th": "ห้องครัว",
                "room_type": "kitchen",
                "area_sqm": 24.0,
                "width_m": 4.0,
                "length_m": 6.0,
                "status": "preliminary",
                "source": "ai"
            }
        ],
        "room_boundary_vertices": [
            {
                "id": "dddddddd-0001-0001-0001-000000000a01",
                "vertex_order": 0,
                "x_m": 0.0,
                "y_m": 0.0,
                "room_id": "cccccccc-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000a02",
                "vertex_order": 1,
                "x_m": 4.0,
                "y_m": 0.0,
                "room_id": "cccccccc-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000a03",
                "vertex_order": 2,
                "x_m": 4.0,
                "y_m": 6.0,
                "room_id": "cccccccc-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000a04",
                "vertex_order": 3,
                "x_m": 0.0,
                "y_m": 6.0,
                "room_id": "cccccccc-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            }
        ],
        "wall_segments": [
            {
                "id": "eeeeeeee-0001-0001-0001-000000000a01",
                "segment_order": 0,
                "start_x_m": 0.0,
                "start_y_m": 0.0,
                "end_x_m": 4.0,
                "end_y_m": 0.0,
                "thickness_m": 0.15,
                "height_m": 2.8,
                "wall_type_code": "wall_brick_150",
                "is_exterior": True,
                "is_structural": True,
                "adjacent_wall_segment_id": None,
                "room_id": "cccccccc-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85
            },
            {
                "id": "eeeeeeee-0001-0001-0001-000000000a02",
                "segment_order": 1,
                "start_x_m": 4.0,
                "start_y_m": 0.0,
                "end_x_m": 4.0,
                "end_y_m": 6.0,
                "thickness_m": 0.1,
                "height_m": 2.8,
                "wall_type_code": "wall_brick_100",
                "is_exterior": False,
                "is_structural": False,
                "adjacent_wall_segment_id": None,
                "room_id": "cccccccc-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85
            }
        ],
        "openings": [
            {
                "id": "ffffffff-0001-0001-0001-000000000a01",
                "wall_segment_id": "eeeeeeee-0001-0001-0001-000000000a01",
                "room_id": "cccccccc-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "opening_type": "door",
                "opening_subtype": "hinged",
                "width_m": 0.9,
                "height_m": 2.1,
                "sill_height_m": 0.0,
                "position_along_wall_m": 1.5,
                "swing_direction": "right",
                "swing_side": "interior",
                "catalog_ref": "door_wood_0900x2100",
                "connects_to_room_id": None,
                "fire_rating": "none",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            }
        ],
        "electrical_device_placements": [],
        "plumbing_fixture_placements": [],
        "roof_planes": [
            {
                "id": "33333333-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a22",
                "roof_type_code": "roof_metal_sheet_gable",
                "plane_label": "R1",
                "slope_deg": 25.0,
                "slope_direction_deg": 180.0,
                "ridge_elevation_m": 7.55,
                "eave_elevation_m": 6.4,
                "overhang_m": 0.6,
                "material": "metal_sheet",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {
                    "drainage_type": "gutter_downspout",
                    "downspout_positions": [
                        {"x_m": -0.6, "y_m": -0.6},
                        {"x_m": 8.6, "y_m": -0.6}
                    ]
                }
            },
            {
                "id": "33333333-0001-0001-0001-000000000a02",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a22",
                "roof_type_code": "roof_metal_sheet_gable",
                "plane_label": "R2",
                "slope_deg": 25.0,
                "slope_direction_deg": 0.0,
                "ridge_elevation_m": 7.55,
                "eave_elevation_m": 6.4,
                "overhang_m": 0.6,
                "material": "metal_sheet",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {
                    "drainage_type": "gutter_downspout",
                    "downspout_positions": [
                        {"x_m": -0.6, "y_m": 12.6},
                        {"x_m": 8.6, "y_m": 12.6}
                    ]
                }
            }
        ],
        "roof_plane_boundary_vertices": [
            # Plane 1 vertices (South slope)
            {
                "id": "88888888-0001-0001-0001-0000000a0001",
                "roof_plane_id": "33333333-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "vertex_order": 0,
                "x_m": -0.6,
                "y_m": -0.6,
                "z_m": 6.4,
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "88888888-0001-0001-0001-0000000a0002",
                "roof_plane_id": "33333333-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "vertex_order": 1,
                "x_m": 8.6,
                "y_m": -0.6,
                "z_m": 6.4,
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "88888888-0001-0001-0001-0000000a0003",
                "roof_plane_id": "33333333-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "vertex_order": 2,
                "x_m": 8.6,
                "y_m": 6.0,
                "z_m": 7.55,
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "88888888-0001-0001-0001-0000000a0004",
                "roof_plane_id": "33333333-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "vertex_order": 3,
                "x_m": -0.6,
                "y_m": 6.0,
                "z_m": 7.55,
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            }
        ],
        "site_boundary_vertices": [
            {
                "id": "44444444-0001-0001-0001-000000000a01",
                "vertex_order": 0,
                "x_m": -4.0,
                "y_m": -4.0,
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {
                    "is_road_frontage": True
                }
            },
            {
                "id": "44444444-0001-0001-0001-000000000a02",
                "vertex_order": 1,
                "x_m": 12.0,
                "y_m": -4.0,
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            },
            {
                "id": "44444444-0001-0001-0001-000000000a03",
                "vertex_order": 2,
                "x_m": 12.0,
                "y_m": 16.0,
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            },
            {
                "id": "44444444-0001-0001-0001-000000000a04",
                "vertex_order": 3,
                "x_m": -4.0,
                "y_m": 16.0,
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            }
        ],
        "structural_grids": [
            {
                "id": "55555555-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "axis_label": "A",
                "axis_direction": "Y",
                "position_m": 0.0,
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            },
            {
                "id": "55555555-0001-0001-0001-000000000a02",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "axis_label": "1",
                "axis_direction": "X",
                "position_m": 0.0,
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            }
        ],
        "columns": [
            {
                "id": "66666666-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000a11",
                "grid_x_id": "55555555-0001-0001-0001-000000000a01",
                "grid_y_id": "55555555-0001-0001-0001-000000000a02",
                "x_m": 0.0,
                "y_m": 0.0,
                "column_label": "C1",
                "section_width_m": 0.2,
                "section_depth_m": 0.2,
                "section_type": "rectangular",
                "height_m": 2.8,
                "material": "reinforced_concrete",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            }
        ],
        "footings": [
            {
                "id": "77777777-0001-0001-0001-000000000a01",
                "project_id": "aaaaaaaa-0001-0001-0001-0000000000aa",
                "column_id": "66666666-0001-0001-0001-000000000a01",
                "footing_type": "isolated",
                "footing_type_code": "F1",
                "x_m": 0.0,
                "y_m": 0.0,
                "depth_m": 0.3,
                "width_m": 1.2,
                "length_m": 1.2,
                "bearing_capacity_kpa": 150.0,
                "material": "reinforced_concrete",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {
                    "soil_type": "stiff_clay",
                    "foundation_depth_m": 1.5
                }
            }
        ],
        "grade_beams": [], # GAP: Grade beams not supported in DB schema
        "section_lines": [
            {
                "section_id": "A-A",
                "start_point": {"x_m": 2.0, "y_m": -1.0},
                "end_point": {"x_m": 2.0, "y_m": 13.0},
                "view_direction": "looking_east"
            }
        ]
    }

    # ----------------------------------------------------
    # Case B: Narrow Urban Townhouse Lot
    # ----------------------------------------------------
    case_b = {
        "_metadata": {
            "description": "Case B: Narrow Urban Townhouse Lot (Narrow lot, constrained setbacks, party wall, mono-slope roof)",
            "scenario": "Case B - Narrow Urban Townhouse Lot",
            "version": "v1.1",
            "date": "2026-05-24",
            "notes": "Units in meters and degrees. Local coordinate system. Party wall with side setback of 0m.",
            "units": {
                "length": "meter",
                "angle": "degree",
                "coordinate_system": "local_project_origin"
            },
            "valid_for_construction": False
        },
        "project": {
            "id": "aaaaaaaa-0001-0001-0001-00000000000b",
            "code": "GEOM-CASE-B",
            "name": "Case B: Narrow Urban Townhouse Lot",
            "status": "draft",
            "properties": {
                "setback_rules": {
                    "front_m": 4.0,
                    "rear_m": 2.0,
                    "left_m": 0.0,
                    "right_m": 2.0
                },
                "road_frontage": [
                    {
                        "start_vertex_index": 0,
                        "end_vertex_index": 1,
                        "road_name": "Soi Charoenkrung (Front)",
                        "road_width_m": 6.0
                    }
                ],
                "utility_connections": {
                    "water_meter": {"x_m": 4.5, "y_m": -3.5, "type": "cold_supply"},
                    "electric_meter": {"x_m": 4.8, "y_m": -3.5, "type": "overhead_electric"},
                    "sewer_discharge": {"x_m": 1.5, "y_m": -4.0, "type": "public_drain"}
                }
            }
        },
        "floors": [
            {
                "id": "bbbbbbbb-0001-0001-0001-000000000b11",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_number": 1,
                "name": "Ground Floor",
                "area_sqm": 54.0,
                "status": "preliminary",
                "properties": {
                    "z_top_mm": 0,
                    "z_bottom_mm": -120,
                    "slab_thickness_mm": 120
                }
            },
            {
                "id": "bbbbbbbb-0001-0001-0001-000000000b22",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_number": 2,
                "name": "Floor 2",
                "area_sqm": 54.0,
                "status": "preliminary",
                "properties": {
                    "z_top_mm": 3000,
                    "z_bottom_mm": 2880,
                    "slab_thickness_mm": 120
                }
            }
        ],
        "rooms": [
            {
                "id": "cccccccc-0001-0001-0001-000000000b01",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000b11",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "room_code": "R101",
                "name": "Townhouse Living Room",
                "name_th": "ห้องโถงทาวน์เฮ้าส์",
                "room_type": "living",
                "area_sqm": 54.0,
                "width_m": 3.0,
                "length_m": 18.0,
                "status": "preliminary",
                "source": "ai"
            }
        ],
        "room_boundary_vertices": [
            {
                "id": "dddddddd-0001-0001-0001-000000000b01",
                "vertex_order": 0,
                "x_m": 0.0,
                "y_m": 0.0,
                "room_id": "cccccccc-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000b11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000b02",
                "vertex_order": 1,
                "x_m": 3.0,
                "y_m": 0.0,
                "room_id": "cccccccc-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000b11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000b03",
                "vertex_order": 2,
                "x_m": 3.0,
                "y_m": 18.0,
                "room_id": "cccccccc-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000b11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000b04",
                "vertex_order": 3,
                "x_m": 0.0,
                "y_m": 18.0,
                "room_id": "cccccccc-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000b11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8
            }
        ],
        "wall_segments": [
            {
                "id": "eeeeeeee-0001-0001-0001-000000000b01",
                "segment_order": 0,
                "start_x_m": 0.0,
                "start_y_m": 0.0,
                "end_x_m": 3.0,
                "end_y_m": 0.0,
                "thickness_m": 0.15,
                "height_m": 2.8,
                "wall_type_code": "wall_brick_150",
                "is_exterior": True,
                "is_structural": True,
                "adjacent_wall_segment_id": None,
                "room_id": "cccccccc-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000b11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8
            },
            {
                "id": "eeeeeeee-0001-0001-0001-000000000b02",
                "segment_order": 1,
                "start_x_m": 0.0,
                "start_y_m": 0.0,
                "end_x_m": 0.0,
                "end_y_m": 18.0,
                "thickness_m": 0.20,
                "height_m": 2.8,
                "wall_type_code": "wall_party_concrete_200",
                "is_exterior": False,
                "is_structural": True,
                "adjacent_wall_segment_id": None,
                "room_id": "cccccccc-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000b11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85
            }
        ],
        "openings": [],
        "electrical_device_placements": [],
        "plumbing_fixture_placements": [],
        "roof_planes": [
            {
                "id": "33333333-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000b22",
                "roof_type_code": "roof_metal_sheet_mono",
                "plane_label": "R1",
                "slope_deg": 15.0,
                "slope_direction_deg": 270.0,
                "ridge_elevation_m": 6.8,
                "eave_elevation_m": 5.8,
                "overhang_m": 0.6,
                "material": "metal_sheet",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8,
                "properties": {
                    "drainage_type": "gutter_downspout",
                    "downspout_positions": [
                        {"x_m": -0.6, "y_m": 18.6}
                    ]
                }
            }
        ],
        "roof_plane_boundary_vertices": [
            {
                "id": "88888888-0001-0001-0001-0000000b0001",
                "roof_plane_id": "33333333-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "vertex_order": 0,
                "x_m": 0.0,  # party wall alignment
                "y_m": -0.6,
                "z_m": 5.8,
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8
            },
            {
                "id": "88888888-0001-0001-0001-0000000b0002",
                "roof_plane_id": "33333333-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "vertex_order": 1,
                "x_m": 3.6,
                "y_m": -0.6,
                "z_m": 6.8,
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8
            }
        ],
        "site_boundary_vertices": [
            {
                "id": "44444444-0001-0001-0001-000000000b01",
                "vertex_order": 0,
                "x_m": -1.0,
                "y_m": -4.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85,
                "properties": {
                    "is_road_frontage": True
                }
            },
            {
                "id": "44444444-0001-0001-0001-000000000b02",
                "vertex_order": 1,
                "x_m": 5.0,
                "y_m": -4.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85,
                "properties": {}
            },
            {
                "id": "44444444-0001-0001-0001-000000000b03",
                "vertex_order": 2,
                "x_m": 5.0,
                "y_m": 20.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85,
                "properties": {}
            },
            {
                "id": "44444444-0001-0001-0001-000000000b04",
                "vertex_order": 3,
                "x_m": -1.0,
                "y_m": 20.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85,
                "properties": {}
            }
        ],
        "structural_grids": [],
        "columns": [],
        "footings": [
            {
                "id": "77777777-0001-0001-0001-000000000b01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000b",
                "column_id": None,
                "footing_type": "combined",
                "footing_type_code": "FC1",
                "x_m": 0.0,
                "y_m": 0.0,
                "depth_m": 0.4,
                "width_m": 0.8,
                "length_m": 1.6,
                "bearing_capacity_kpa": 120.0,
                "material": "reinforced_concrete",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.8,
                "properties": {
                    "soil_type": "medium_clay",
                    "foundation_depth_m": 1.5,
                    "party_wall_strap": True
                }
            }
        ],
        "grade_beams": [],
        "section_lines": [
            {
                "section_id": "A-A",
                "start_point": {"x_m": -2.0, "y_m": 9.0},
                "end_point": {"x_m": 6.0, "y_m": 9.0},
                "view_direction": "looking_north"
            }
        ]
    }

    # ----------------------------------------------------
    # Case C: Corner Lot / L-Shaped House
    # ----------------------------------------------------
    case_c = {
        "_metadata": {
            "description": "Case C: Corner Lot / L-Shaped House (Corner lot with 2 road frontages, L-shaped footprint, hip roof, multi-downspout)",
            "scenario": "Case C - Corner Lot L-Shaped House",
            "version": "v1.1",
            "date": "2026-05-24",
            "notes": "Units in meters and degrees. L-shaped floor layout. Multi-slope hip roof drainage structure.",
            "units": {
                "length": "meter",
                "angle": "degree",
                "coordinate_system": "local_project_origin"
            },
            "valid_for_construction": False
        },
        "project": {
            "id": "aaaaaaaa-0001-0001-0001-00000000000c",
            "code": "GEOM-CASE-C",
            "name": "Case B: Corner Lot / L-Shaped House",
            "status": "draft",
            "properties": {
                "setback_rules": {
                    "front_m": 4.0,
                    "rear_m": 2.0,
                    "left_m": 4.0,
                    "right_m": 2.0
                },
                "road_frontage": [
                    {
                        "start_vertex_index": 0,
                        "end_vertex_index": 1,
                        "road_name": "Main Street (Front)",
                        "road_width_m": 10.0
                    },
                    {
                        "start_vertex_index": 3,
                        "end_vertex_index": 0,
                        "road_name": "Side Lane (Left)",
                        "road_width_m": 6.0
                    }
                ],
                "utility_connections": {
                    "water_meter": {"x_m": -4.5, "y_m": -4.5, "type": "cold_supply"},
                    "electric_meter": {"x_m": -4.5, "y_m": 14.5, "type": "overhead_electric"},
                    "sewer_discharge": {"x_m": 10.0, "y_m": -5.0, "type": "public_drain"}
                }
            }
        },
        "floors": [
            {
                "id": "bbbbbbbb-0001-0001-0001-000000000c11",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "floor_number": 1,
                "name": "Ground Floor",
                "area_sqm": 72.0,
                "status": "preliminary",
                "properties": {
                    "z_top_mm": 300,
                    "z_bottom_mm": 150,
                    "slab_thickness_mm": 150
                }
            }
        ],
        "rooms": [
            {
                "id": "cccccccc-0001-0001-0001-000000000c01",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000c11",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "room_code": "R101",
                "name": "L-Wing 1",
                "name_th": "ห้องโถงฝั่งยาว",
                "room_type": "living",
                "area_sqm": 48.0,
                "width_m": 8.0,
                "length_m": 6.0,
                "status": "preliminary",
                "source": "ai"
            },
            {
                "id": "cccccccc-0001-0001-0001-000000000c02",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000c11",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "room_code": "R102",
                "name": "L-Wing 2",
                "name_th": "ห้องโถงฝั่งกว้าง",
                "room_type": "bedroom",
                "area_sqm": 24.0,
                "width_m": 4.0,
                "length_m": 6.0,
                "status": "preliminary",
                "source": "ai"
            }
        ],
        "room_boundary_vertices": [
            {
                "id": "dddddddd-0001-0001-0001-000000000c01",
                "vertex_order": 0,
                "x_m": 0.0,
                "y_m": 0.0,
                "room_id": "cccccccc-0001-0001-0001-000000000c01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000c11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000c02",
                "vertex_order": 1,
                "x_m": 8.0,
                "y_m": 0.0,
                "room_id": "cccccccc-0001-0001-0001-000000000c01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000c11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000c03",
                "vertex_order": 2,
                "x_m": 8.0,
                "y_m": 6.0,
                "room_id": "cccccccc-0001-0001-0001-000000000c01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000c11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000c04",
                "vertex_order": 3,
                "x_m": 0.0,
                "y_m": 6.0,
                "room_id": "cccccccc-0001-0001-0001-000000000c01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000c11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85
            }
        ],
        "wall_segments": [],
        "openings": [],
        "electrical_device_placements": [],
        "plumbing_fixture_placements": [],
        "roof_planes": [
            {
                "id": "33333333-0001-0001-0001-000000000c01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000c11",
                "roof_type_code": "roof_concrete_tile_hip",
                "plane_label": "RP1",
                "slope_deg": 30.0,
                "slope_direction_deg": 180.0,
                "ridge_elevation_m": 4.8,
                "eave_elevation_m": 3.2,
                "overhang_m": 0.8,
                "material": "concrete_tile",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.85,
                "properties": {
                    "drainage_type": "gutter_downspout",
                    "downspout_positions": [
                        {"x_m": -0.8, "y_m": -0.8},
                        {"x_m": 8.8, "y_m": -0.8}
                    ]
                }
            }
        ],
        "roof_plane_boundary_vertices": [],
        "site_boundary_vertices": [
            {
                "id": "44444444-0001-0001-0001-000000000c01",
                "vertex_order": 0,
                "x_m": -5.0,
                "y_m": -5.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {
                    "is_road_frontage": True
                }
            },
            {
                "id": "44444444-0001-0001-0001-000000000c02",
                "vertex_order": 1,
                "x_m": 15.0,
                "y_m": -5.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            },
            {
                "id": "44444444-0001-0001-0001-000000000c03",
                "vertex_order": 2,
                "x_m": 15.0,
                "y_m": 15.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            },
            {
                "id": "44444444-0001-0001-0001-000000000c04",
                "vertex_order": 3,
                "x_m": -5.0,
                "y_m": 15.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000c",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {
                    "is_road_frontage": True
                }
            }
        ],
        "structural_grids": [],
        "columns": [],
        "footings": [],
        "grade_beams": [],
        "section_lines": [
            {
                "section_id": "A-A",
                "start_point": {"x_m": 2.0, "y_m": -1.0},
                "end_point": {"x_m": 2.0, "y_m": 13.0},
                "view_direction": "looking_east"
            }
        ]
    }

    # ----------------------------------------------------
    # Case D: Soft Soil / Flood or Raised Floor Case
    # ----------------------------------------------------
    case_d = {
        "_metadata": {
            "description": "Case D: Soft Soil / Raised Floor (Bangkok clay soft soil, micro-piles, plinth floor raised at +1.2m)",
            "scenario": "Case D - Soft Soil Raised Floor",
            "version": "v1.1",
            "date": "2026-05-24",
            "notes": "Units in meters and degrees. Plinth floor level at +1.20 m. Foundation uses micro-piles on soft clay.",
            "units": {
                "length": "meter",
                "angle": "degree",
                "coordinate_system": "local_project_origin"
            },
            "valid_for_construction": False
        },
        "project": {
            "id": "aaaaaaaa-0001-0001-0001-00000000000d",
            "code": "GEOM-CASE-D",
            "name": "Case D: Soft Soil / Raised Floor",
            "status": "draft",
            "properties": {
                "setback_rules": {
                    "front_m": 4.0,
                    "rear_m": 2.0,
                    "left_m": 2.0,
                    "right_m": 2.0
                },
                "road_frontage": [
                    {
                        "start_vertex_index": 0,
                        "end_vertex_index": 1,
                        "road_name": "Bangkok Road (Front)",
                        "road_width_m": 8.0
                    }
                ],
                "utility_connections": {
                    "water_meter": {"x_m": 10.5, "y_m": -3.5, "type": "cold_supply"},
                    "electric_meter": {"x_m": 10.8, "y_m": -3.5, "type": "overhead_electric"},
                    "sewer_discharge": {"x_m": 1.5, "y_m": -4.0, "type": "public_drain"}
                }
            }
        },
        "floors": [
            {
                "id": "bbbbbbbb-0001-0001-0001-000000000d11",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "floor_number": 1,
                "name": "Ground Floor",
                "area_sqm": 64.0,
                "status": "preliminary",
                "properties": {
                    "z_top_mm": 1200,
                    "z_bottom_mm": 1050,
                    "slab_thickness_mm": 150,
                    "plinth_beam_height_mm": 400
                }
            }
        ],
        "rooms": [
            {
                "id": "cccccccc-0001-0001-0001-000000000d01",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000d11",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "room_code": "R101",
                "name": "Raised Living Room",
                "name_th": "ห้องโถงยกระดับ",
                "room_type": "living",
                "area_sqm": 64.0,
                "width_m": 8.0,
                "length_m": 8.0,
                "status": "preliminary",
                "source": "ai"
            }
        ],
        "room_boundary_vertices": [
            {
                "id": "dddddddd-0001-0001-0001-000000000d01",
                "vertex_order": 0,
                "x_m": 0.0,
                "y_m": 0.0,
                "room_id": "cccccccc-0001-0001-0001-000000000d01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000d11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000d02",
                "vertex_order": 1,
                "x_m": 8.0,
                "y_m": 0.0,
                "room_id": "cccccccc-0001-0001-0001-000000000d01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000d11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000d03",
                "vertex_order": 2,
                "x_m": 8.0,
                "y_m": 8.0,
                "room_id": "cccccccc-0001-0001-0001-000000000d01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000d11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            },
            {
                "id": "dddddddd-0001-0001-0001-000000000d04",
                "vertex_order": 3,
                "x_m": 0.0,
                "y_m": 8.0,
                "room_id": "cccccccc-0001-0001-0001-000000000d01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "floor_id": "bbbbbbbb-0001-0001-0001-000000000d11",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9
            }
        ],
        "wall_segments": [],
        "openings": [],
        "electrical_device_placements": [],
        "plumbing_fixture_placements": [],
        "roof_planes": [],
        "roof_plane_boundary_vertices": [],
        "site_boundary_vertices": [
            {
                "id": "44444444-0001-0001-0001-000000000d01",
                "vertex_order": 0,
                "x_m": -3.0,
                "y_m": -4.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {
                    "is_road_frontage": True
                }
            },
            {
                "id": "44444444-0001-0001-0001-000000000d02",
                "vertex_order": 1,
                "x_m": 11.0,
                "y_m": -4.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            },
            {
                "id": "44444444-0001-0001-0001-000000000d03",
                "vertex_order": 2,
                "x_m": 11.0,
                "y_m": 11.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            },
            {
                "id": "44444444-0001-0001-0001-000000000d04",
                "vertex_order": 3,
                "x_m": -3.0,
                "y_m": 11.0,
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {}
            }
        ],
        "structural_grids": [],
        "columns": [],
        "footings": [
            {
                "id": "77777777-0001-0001-0001-000000000d01",
                "project_id": "aaaaaaaa-0001-0001-0001-00000000000d",
                "column_id": None,
                "footing_type": "pile_cap",
                "footing_type_code": "F1_PILE",
                "x_m": 0.0,
                "y_m": 0.0,
                "depth_m": 0.5,
                "width_m": 0.8,
                "length_m": 0.8,
                "bearing_capacity_kpa": 80.0,
                "material": "reinforced_concrete",
                "status": "preliminary",
                "source": "ai",
                "confidence": 0.9,
                "properties": {
                    "soil_type": "Bangkok_soft_clay",
                    "foundation_depth_m": 1.8,
                    "pile_type": "spinned_concrete_pile",
                    "pile_length_m": 18.0,
                    "pile_capacity_tons": 15.0
                }
            }
        ],
        "grade_beams": [],
        "section_lines": [
            {
                "section_id": "A-A",
                "start_point": {"x_m": 4.0, "y_m": -1.0},
                "end_point": {"x_m": 4.0, "y_m": 9.0},
                "view_direction": "looking_east"
            }
        ]
    }

    with open("src/backend/tests/fixtures/geometry_cases/geometry_case_a_canonical.json", "w", encoding="utf-8") as f:
        json.dump(case_a, f, indent=2, ensure_ascii=False)
        
    with open("src/backend/tests/fixtures/geometry_cases/geometry_case_b_narrow_lot.json", "w", encoding="utf-8") as f:
        json.dump(case_b, f, indent=2, ensure_ascii=False)

    with open("src/backend/tests/fixtures/geometry_cases/geometry_case_c_corner_lot.json", "w", encoding="utf-8") as f:
        json.dump(case_c, f, indent=2, ensure_ascii=False)

    with open("src/backend/tests/fixtures/geometry_cases/geometry_case_d_soft_soil.json", "w", encoding="utf-8") as f:
        json.dump(case_d, f, indent=2, ensure_ascii=False)

    print("Success: Generated 4 geometry source-data cases.")

if __name__ == "__main__":
    generate_cases()
