"""Straight, rectangular, planar access only. No swept-turn or vehicle approval."""
from copy import deepcopy

import pytest

from app.services.calculators.vehicle_opening_source import screen_straight_vehicle_access
from app.services.calculators.opening_layout import VEHICLE_OPEN_FRONT_RULE


def source():
    fid = "F1"
    room = {"id": "P1", "floor_id": fid, "room_type": "parking",
            "boundary_vertices": [[2000., 3000.], [5000., 3000.], [5000., 8500.], [2000., 8500.]]}
    walls = [
        {"id": f"W{i}", "floor_id": fid, "room_id": "P1", "segment_order": i,
         "start_x_mm": a[0], "start_y_mm": a[1], "end_x_mm": b[0], "end_y_mm": b[1],
         "thickness_mm": 150., "height_mm": 2800., "is_exterior": True}
        for i, (a,b) in enumerate(zip(room["boundary_vertices"],
              room["boundary_vertices"][1:]+room["boundary_vertices"][:1], strict=True),1)
    ]
    opening = {"id": "O1", "floor_id": fid, "room_id": "P1", "host_wall_segment_id": "W1",
               "opening_type": "opening", "opening_subtype": "vehicle_open_front",
               "width_mm": 2800., "height_mm": 2100., "sill_height_mm": 0.,
               "position_along_wall_mm": 100., "properties": {
                   "source_rule": VEHICLE_OPEN_FRONT_RULE, "source_status": "derived_preliminary"}}
    columns = [{"id": "C1", "floor_id": fid, "x_mm": 2100., "y_mm": 3100.,
                "width_mm": 200., "depth_mm": 200., "source_status": "preliminary"}]
    site = {"vertices": [[0.,0.],[10000.,0.],[10000.,20000.],[0.,20000.]],
            "road_frontage_edges": [[0,1]], "access_points": [{
                "feature_id": "ACCESS", "feature_type": "driveway_candidate",
                "x_mm": 2500., "y_mm": 0., "requested_side_from_road": "left"}]}
    return {"floors": [{"floor_id": fid, "floor_number": 1, "rooms": [room],
                        "wall_segments": walls, "openings": [opening]}], "columns": columns,
            "site_boundary": site}


def screen(composition, body=(2650.,4100.,4350.,7510.), clearance=100.):
    return screen_straight_vehicle_access(composition, "O1", body_bounds_mm=body,
                                          clearance_mm=clearance,
                                          envelope_basis_ref="Declared nominal geometry test only")


def test_source_bound_straight_path_and_inventory():
    c=source()
    before=deepcopy(c)
    r=screen(c)
    assert r["status"]=="clear_in_declared_plan"
    assert r["sweep_bounds_mm"]==[2550.,0.,4450.,7610.]
    assert r["road_entry_x_mm"]==3500.
    assert r["clearance_mm"]==100.
    assert r["scope"]=="planar_straight_translation_declared_walls_columns_and_rooms_only"
    assert not r["vehicle_access_approval"]
    assert c==before
    c["columns"][0]["x_mm"]=3500.
    assert screen(c)["blocking_source_ids"]==["C1"]
    assert screen(c)["status"]=="blocked"
    c=source()
    c["site_boundary"]["access_points"][0]["requested_side_from_road"]="right"
    assert screen(c)["status"]=="needs_data"  # Contradictory marker and side.
    c["site_boundary"]["access_points"][0]["x_mm"]=7500.
    assert screen(c)["status"]=="blocked"
    assert "outside_requested_frontage_half" in screen(c)["reasons"]


@pytest.mark.parametrize("defect",["missing_columns","nonrectangular_site","bad_opening","bad_body","overlap_room"])
def test_unsupported_and_obstruction_are_not_clear(defect):
    c=source()
    if defect=="missing_columns":
        c["columns"]=[]
    elif defect=="nonrectangular_site":
        c["site_boundary"]["vertices"][2][0]=9000.
    elif defect=="bad_opening":
        c["floors"][0]["openings"][0]["width_mm"]=3000.
    elif defect=="bad_body":
        assert screen(c,body=(2500.,4000.,2500.,5000.))["status"]=="needs_data"
        return
    else:
        c["floors"][0]["rooms"].append({"id":"R2","floor_id":"F1","room_type":"living_room",
            "boundary_vertices":[[3000.,1000.],[4000.,1000.],[4000.,2000.],[3000.,2000.]]})
        assert screen(c)["blocking_source_ids"]==["R2"]
        return
    assert screen(c)["status"]=="needs_data"
