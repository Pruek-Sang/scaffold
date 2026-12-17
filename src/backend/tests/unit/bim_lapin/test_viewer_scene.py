"""HTTP scope and source separation for the Canvas model."""
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.api.bim_lapin import _viewer_response, get_bim_scene


@pytest.mark.asyncio
async def test_viewer_refuses_foreign_project_before_loading_model():
    run = SimpleNamespace(id=UUID(int=1), project_id=UUID(int=2), status="pending")
    with pytest.raises(HTTPException) as err:
        await get_bim_scene(UUID(int=3), run, None)
    assert err.value.status_code == 404
    with pytest.raises(HTTPException) as err:
        await get_bim_scene(run.project_id, run, None)
    assert err.value.status_code == 409


def test_viewer_rejects_empty_geometry():
    with pytest.raises(ValueError, match="No renderable"):
        _viewer_response({}, UUID(int=1))


def test_viewer_does_not_publish_unrelated_snapshot_or_invent_axes():
    import json

    scene = {
        "schema": "scaffold.bim_3d_scene/1", "units": "m", "coordinate_system": "WCS",
        "lineage": {"design_run_id": "r"}, "storeys": [], "walls": [],
        "foundations": [], "pedestals": [], "input_snapshot": {"price": "private"},
        "slabs": [{"exterior_m": [[0, 0], [1, 0], [1, 1], [0, 1]], "thickness_m": 0.1, "z_top_m": 0}],
        "sanitary": {"missing_z": 1, "pipes": [
            {"basis": "plan_projection_only", "points": [[0, 1, None], [2, 1, 0]]}
        ]},
    }
    result = _viewer_response(scene, UUID(int=2))
    data = json.loads(bytes(result.body))
    assert result.headers["Cache-Control"] == "private, no-store"
    assert "input_snapshot" not in data
    assert data["surfaces"]["slab_interior"] and data["project_id"] == str(UUID(int=2))
    assert data["layers"]["xyz"] == []
    assert data["layers"]["xy"][0]["points"][0][2] is None


def test_cp1_muji_architectural_geometry_left_and_right() -> None:
    import json
    import math
    from functools import partial

    from app.services.bim_lapin import compile_bim_3d_scene, render_ifc4_step
    from app.services.bim_lapin.preview_renderer import render_scene_preview_png
    from app.services.calculators.roof_geometry import (
        build_roof_edge_trim,
        solve_declared_mono_roof,
        solve_rectangular_roof,
    )

    for mirror_x in (False, True):
        fid = "00000000-0000-0000-0000-000000000101"
        park_id = "00000000-0000-0000-0000-000000000201"
        liv_id = "00000000-0000-0000-0000-000000000202"
        # House envelope X in [3.3, 10.35] (left carport) or [0.0, 7.05] (right carport)
        hx0, hx1 = (0.0, 7.05) if mirror_x else (3.3, 10.35)
        px0, px1 = (7.05, 10.35) if mirror_x else (0.0, 3.3)
        liv_x0, liv_x1 = (3.3, 7.05) if mirror_x else (3.3, 7.05)
        hy0, hy1 = 0.0, 10.35
        py0, py1 = 0.0, 6.0
        wall_m = 0.15
        wall_top_mm = 3350.0
        attachment_x = hx1 if mirror_x else hx0
        verge = attachment_x + (1 if mirror_x else -1) * (wall_m / 2.0)

        r1_fp = [(hx0 * 1000, hy0 * 1000), (hx1 * 1000, hy0 * 1000), (hx1 * 1000, hy1 * 1000), (hx0 * 1000, hy1 * 1000)]
        r1_solved = partial(solve_rectangular_roof, gable_ridge_axis="X", attached_verge_x_mm=verge * 1000.0)(
            footprint_mm=r1_fp,
            roof_type="gable_roof",
            slope_deg=30.0,
            eave_elevation_mm=wall_top_mm - 800.0 * math.tan(math.radians(30.0)),
            overhang_mm=800.0,
            slope_direction_deg=0.0,
        )
        r1_trim = build_roof_edge_trim(r1_solved, fascia_drop_mm=200.0, source_status="profile_default")

        face_x = attachment_x + (wall_m / 2.0 if mirror_x else -wall_m / 2.0)
        low_x = face_x if mirror_x else px0 - 0.3
        high_x = px1 + 0.3 if mirror_x else face_x
        cp_roof_fp = [
            (low_x * 1000, (py0 - 0.3) * 1000),
            (high_x * 1000, (py0 - 0.3) * 1000),
            (high_x * 1000, (py1 + 0.3) * 1000),
            (low_x * 1000, (py1 + 0.3) * 1000),
        ]
        cp_fp = [(px0 * 1000, py0 * 1000), (px1 * 1000, py0 * 1000), (px1 * 1000, py1 * 1000), (px0 * 1000, py1 * 1000)]
        cp_solved = solve_declared_mono_roof(
            footprint_mm=cp_roof_fp,
            roof_type="mono_pitch_roof",
            slope_deg=5.0,
            eave_elevation_mm=wall_top_mm - 225.0 * math.tan(math.radians(5.0)),
            overhang_mm=0.0,
            slope_direction_deg=0.0 if mirror_x else 180.0,
        )
        cp_trim = build_roof_edge_trim(cp_solved, fascia_drop_mm=200.0, source_status="profile_default")

        # Entry door offset so it sits toward the bedroom side (away from carport)
        door_pos = 0.41 if mirror_x else 2.44
        cols_xy = [
            (0.0, 0.0), (0.0, 6.0), (3.3, 0.0), (3.3, 6.0), (3.3, 10.35),
            (7.05, 0.0), (7.05, 6.0), (7.05, 10.35), (10.35, 0.0), (10.35, 10.35),
        ]
        snapshot = {
            "brief_configuration": {
                "pilot_layout": {
                    "archetype_id": "SC-1F-MUJI",
                    "catalog_version": "1.0.1",
                    "area_policy": "measured_preliminary",
                    "mirror_x": mirror_x,
                    "frame_study": "fixed-frame-1217-v1",
                }
            },
            "architecture_geometry": {
                "floors": [{"id": fid, "floor_number": 1, "name": "Ground Floor", "level_z_m": 0.4, "floor_to_floor_m": 3.0}],
                "rooms": [
                    {"id": park_id, "floor_id": fid, "room_code": "PARK-01", "name": "Parking", "room_type": "parking"},
                    {"id": liv_id, "floor_id": fid, "room_code": "LIV-01", "name": "Living", "room_type": "living_room"},
                ],
                "boundaries": [
                    {"room_id": park_id, "floor_id": fid, "vertex_order": 1, "x_m": px0, "y_m": py0},
                    {"room_id": park_id, "floor_id": fid, "vertex_order": 2, "x_m": px1, "y_m": py0},
                    {"room_id": park_id, "floor_id": fid, "vertex_order": 3, "x_m": px1, "y_m": py1},
                    {"room_id": park_id, "floor_id": fid, "vertex_order": 4, "x_m": px0, "y_m": py1},
                    {"room_id": liv_id, "floor_id": fid, "vertex_order": 1, "x_m": liv_x0, "y_m": 0.6},
                    {"room_id": liv_id, "floor_id": fid, "vertex_order": 2, "x_m": liv_x1, "y_m": 0.6},
                    {"room_id": liv_id, "floor_id": fid, "vertex_order": 3, "x_m": liv_x1, "y_m": 10.35},
                    {"room_id": liv_id, "floor_id": fid, "vertex_order": 4, "x_m": liv_x0, "y_m": 10.35},
                ],
                "walls": [
                    {"id": "w-front", "floor_id": fid, "start_x_m": liv_x0, "start_y_m": 0.6, "end_x_m": liv_x1, "end_y_m": 0.6, "thickness_m": wall_m, "height_m": 2.95, "is_exterior": True},
                    {"id": "w-right", "floor_id": fid, "start_x_m": hx1, "start_y_m": hy0, "end_x_m": hx1, "end_y_m": hy1, "thickness_m": wall_m, "height_m": 2.95, "is_exterior": True},
                    {"id": "w-back", "floor_id": fid, "start_x_m": hx1, "start_y_m": hy1, "end_x_m": hx0, "end_y_m": hy1, "thickness_m": wall_m, "height_m": 2.95, "is_exterior": True},
                    {"id": "w-left", "floor_id": fid, "start_x_m": hx0, "start_y_m": hy1, "end_x_m": hx0, "end_y_m": hy0, "thickness_m": wall_m, "height_m": 2.95, "is_exterior": True},
                ],
                "openings": [
                    {
                        "id": "op-entry",
                        "wall_segment_id": "w-front",
                        "floor_id": fid,
                        "opening_type": "door",
                        "opening_subtype": "entry_single_swing",
                        "width_m": 0.9,
                        "height_m": 2.1,
                        "sill_height_m": 0.0,
                        "position_along_wall_m": door_pos,
                    },
                ],
                "ancillary_geometry": {
                    "columns_v2": [
                        {
                            "id": f"col-{i}", "label": f"C{i}", "grid_ref": f"G{i}", "floor_id": fid,
                            "floor_number": 1, "x_m": cx, "y_m": cy, "width_m": 0.2, "depth_m": 0.2,
                            "z_bottom_m": 0.4, "height_m": 2.95,
                        }
                        for i, (cx, cy) in enumerate(cols_xy, start=1)
                    ],
                    "roof_planes": [
                        {
                            "id": "r1-main", "plane_label": "R1", "floor_id": fid, "roof_type_code": "gable_roof",
                            "slope_deg": 30.0, "eave_elevation_m": round(r1_solved["eave_elevation_mm"] / 1000.0, 4),
                            "properties": {
                                "solved_geometry": r1_solved,
                                "edge_trim": r1_trim,
                                "input_provenance": {"eave_elevation_mm": {"wall_top_mm": wall_top_mm}},
                            },
                        },
                        {
                            "id": "r2-cp", "plane_label": "R2-CARPORT", "floor_id": fid, "roof_type_code": "mono_pitch_roof",
                            "slope_deg": 5.0, "eave_elevation_m": round(cp_solved["eave_elevation_mm"] / 1000.0, 4),
                            "properties": {
                                "solved_geometry": cp_solved,
                                "edge_trim": cp_trim,
                                "attachment_geometry": {
                                    "exterior_face_x_mm": face_x * 1000.0,
                                    "free_edge_overhang_mm": 300.0,
                                    "parking_outline_mm": cp_fp,
                                },
                            },
                        },
                    ],
                },
            },
        }
        scene = compile_bim_3d_scene(
            design_run_id="00000000-0000-0000-0000-000000000999",
            project_name="MUJI CP1 Test",
            project_code="MUJI",
            spec_id="00000000-0000-0000-0000-000000000888",
            input_snapshot=snapshot,
        )
        # 1. Exact 10 structural columns preserved (porch post lives in entry_porch)
        assert len(scene["columns"]) == 10
        # 2. Carport portal emits 3-sided plastered parapet beam with matching coping style
        portals = [pw for pw in scene["parapet_walls"] if pw["id"].startswith("carport-portal-")]
        assert len(portals) == 3
        assert all(pw["style_key"] == "wall_ext" and pw["coping_style_key"] == "wall_ext" for pw in portals)
        # 3. Gable eave soffits stay within house X bounds (no protruding gable-end shelf)
        gable_soffits = [sf for sf in scene["roof_soffit"] if sf["id"].startswith("soffit-1-")]
        assert len(gable_soffits) == 2
        for sf in gable_soffits:
            xs = [pt[0] for pt in sf["exterior_m"]]
            assert min(xs) >= hx0 - 0.01 and max(xs) <= hx1 + 0.01
        # 4. Recessed porch emits grounded slab, 2 steps, porch post on far side of door, zero floating canopy
        porch_ids = {p["id"] for p in scene["entry_porch"]}
        assert not any(pid.startswith("porch-canopy-") for pid in porch_ids)
        post = next(p for p in scene["entry_porch"] if p["id"].startswith("porch-post-"))
        entry = next(o for o in scene["openings"] if o["opening_subtype"] == "entry_single_swing")
        if mirror_x:
            assert post["center_m"][0] < entry["center_m"][0]
        else:
            assert post["center_m"][0] > entry["center_m"][0]
        # 5. Clay solid geometry preview, IFC4 STEP, and single Viewer3D JSON all consume the same scene
        clay = render_scene_preview_png(scene, mode="clay_solid", width=320, height=200, supersample=1, show_site=False)
        assert clay.startswith(b"\x89PNG\r\n\x1a\n")
        ifc = render_ifc4_step(scene)
        assert "IFCROOF" in ifc and "IFCWALL" in ifc
        viewer_body = json.loads(bytes(_viewer_response(scene, UUID(int=7)).body))
        assert "wall_ext" in viewer_body["surfaces"] and "roof/soffit" in viewer_body["surfaces"]


def test_cp6_viewer_response_emits_per_element_triangle_ranges_for_merged_surfaces() -> None:
    import json

    scene = {
        "schema": "scaffold.bim_3d_scene/1",
        "units": "m",
        "coordinate_system": "WCS",
        "lineage": {"design_run_id": "run-cp6", "spec_id": "spec-cp6"},
        "storeys": [{"id": "f1", "floor_number": 1, "elevation_m": 0.0}],
        "walls": [
            {
                "id": "wall-south", "floor_id": "f1", "start_m": [0.0, 0.0], "end_m": [4.0, 0.0],
                "length_m": 4.0, "thickness_m": 0.15, "height_m": 2.95, "is_exterior": True,
            },
            {
                "id": "wall-north", "floor_id": "f1", "start_m": [0.0, 4.0], "end_m": [4.0, 4.0],
                "length_m": 4.0, "thickness_m": 0.15, "height_m": 2.95, "is_exterior": True,
            },
        ],
        "openings": [],
        "slabs": [],
        "foundations": [],
        "pedestals": [],
        "sanitary": {"missing_z": 0, "pipes": []},
    }
    body = json.loads(bytes(_viewer_response(scene, UUID(int=9)).body))
    wall_coords = body["surfaces"]["wall_ext"]
    wall_ranges = body["element_ranges"]["wall_ext"]
    assert [r["id"] for r in wall_ranges] == ["wall-south", "wall-north"]
    assert all(r["category"] == "wall" and r["floor_id"] == "f1" for r in wall_ranges)
    assert wall_ranges[0]["start"] == 0
    assert wall_ranges[1]["start"] == wall_ranges[0]["count"]
    assert sum(r["count"] for r in wall_ranges) == len(wall_coords) // 9
