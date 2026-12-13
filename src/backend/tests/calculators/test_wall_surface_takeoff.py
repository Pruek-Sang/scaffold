"""Source geometry and aperture ownership controls for unpriced wall faces."""

from copy import deepcopy

import pytest

from app.services.calculators.wall_surface_takeoff import wall_surface_takeoff


LINEAGE = {"project_id": "p", "spec_id": "s", "design_run_id": "run"}


@pytest.mark.parametrize("mutation", ["valid", "door_at_overlap", "one_way", "other_material",
                                       "missing_destination", "not_parallel", "other_height", "user_wall"])
def test_unpierced_solid_intersection_does_not_snap_wall_axes(mutation):
    def wall(code, room, x0, x1, y, other):
        return dict(id=code, room_id=room, floor_id="f1", start_x_m=x0, end_x_m=x1,
                    start_y_m=y, end_y_m=y, height_m=3.2, thickness_m=.15, source="ai",
                    wall_type_code="wall_brick_150_nonbearing", is_structural=False,
                    status="preliminary", adjacent_wall_segment_id=other)
    a = wall("a", "parking", 7.775, 4.775, 8.575, "b")
    b = wall("b", "bedroom", 6.775, 9.775, 8.5751, "a")
    c = wall("c", "living", 3.575, 6.775, 8.575, "a")
    door = dict(id="D", room_id="parking", floor_id="f1", wall_segment_id="a",
                position_along_wall_m=1.55, width_m=.9, height_m=2.0, sill_height_m=0.,
                connects_to_room_id="living")
    if mutation == "door_at_overlap":
        door["position_along_wall_m"] = .1
    elif mutation == "one_way":
        b["adjacent_wall_segment_id"] = None
    elif mutation == "other_material":
        b["wall_type_code"] = "another"
    elif mutation == "missing_destination":
        del door["connects_to_room_id"]
    elif mutation == "not_parallel":
        b["end_y_m"] += .01
    elif mutation == "other_height":
        b["height_m"] = 2.8
    elif mutation == "user_wall":
        b["source"] = "user"
    geometry = {"schema": "scaffold.architecture_geometry_snapshot/2", **LINEAGE, "floors": [{"id": "f1", "floor_number": 1}],
                "rooms": [{"id": key, "floor_id": "f1"} for key in ("parking", "bedroom", "living")],
                "openings": [door], "walls": [a, b, c]}
    result = wall_surface_takeoff(geometry, lineage=LINEAGE)
    volume, = result["wall_assembly_volumes"]
    if mutation != "valid":
        assert volume["net_volume_m3"] is None
        return
    # The 1 m shared strip overlaps by 149.9 mm, not a snapped 150 mm.
    gross = ((4.2 + 3.) * .15 - 1. * .1499) * 3.2
    assert volume["net_volume_m3"] == pytest.approx(gross - .9 * 2 * .15)
    assert volume["opening_volume_m3"] == pytest.approx(.27)
    assert volume["opening_ids"] == ["D"]
    assert result["offset_wall_unions"][0]["axis_offset_m"] == .0001
    assert b["start_y_m"] == 8.5751


@pytest.fixture
def snapshot():
    return {
        "schema": "scaffold.architecture_geometry_snapshot/2",
        **LINEAGE,
        "floors": [{"id": "f", "floor_number": 1}],
        "rooms": [
            {"id": "a", "name": "Living", "floor_id": "f"},
            {"id": "b", "name": "Hall", "floor_id": "f"},
        ],
        "walls": [
            {"id": "a1", "room_id": "a", "floor_id": "f",
             "start_x_m": 0, "start_y_m": 0, "end_x_m": 10, "end_y_m": 0,
             "height_m": 3, "adjacent_wall_segment_id": "b1", "finish_interior": "PAINT"},
            {"id": "b1", "room_id": "b", "floor_id": "f",
             "start_x_m": 8, "start_y_m": 0, "end_x_m": 2, "end_y_m": 0,
             "height_m": 2.5},
            {"id": "a2", "room_id": "a", "floor_id": "f",
             "start_x_m": 0, "start_y_m": 5, "end_x_m": 3, "end_y_m": 5,
             "height_m": 3, "is_exterior": True, "finish_exterior": "RENDER"},
        ],
        "openings": [
            {"id": "o1", "wall_segment_id": "a1", "room_id": "a", "floor_id": "f",
             "position_along_wall_m": 1, "width_m": 3, "sill_height_m": .5, "height_m": 2},
            {"id": "o2", "wall_segment_id": "b1", "room_id": "b", "floor_id": "f",
             "position_along_wall_m": 4.5, "width_m": 1.5, "sill_height_m": .5, "height_m": 1.5},
        ],
    }


def test_one_way_overlap_projects_both_apertures_without_double_deduction(snapshot):
    before = deepcopy(snapshot)
    takeoff = wall_surface_takeoff(snapshot, lineage=LINEAGE)
    assert takeoff is not None and snapshot == before
    rows = {(row["wall_id"], row["face"]): row for row in takeoff["rows"]}
    assert len(rows) == 4 and takeoff["unbound_opening_ids"] == []
    assert rows["a1", "Room side"]["net_area_m2"] == 24
    assert rows["b1", "Room side"]["net_area_m2"] == 11
    assert rows["a1", "Room side"]["opening_ids"] == ["o1", "o2"]
    assert rows["b1", "Room side"]["opening_ids"] == ["o1", "o2"]
    assert rows["a2", "Room side"]["net_area_m2"] == 9
    assert rows["a2", "Exterior side"]["net_area_m2"] == 9
    assert rows["a2", "Exterior side"]["finish_code"] == "RENDER"
    assert all(row["price_status"] == "UNPRICED" for row in rows.values())


@pytest.mark.parametrize("change", ["bad_opening", "unaligned_adjacent", "unknown_host"])
def test_missing_or_conflicting_source_does_not_export_net_quantity(snapshot, change):
    if change == "bad_opening":
        snapshot["openings"][0]["position_along_wall_m"] = 9
    elif change == "unaligned_adjacent":
        snapshot["walls"][1].update(start_y_m=.1, end_y_m=.1)
    else:
        snapshot["openings"][0]["wall_segment_id"] = "missing"
    takeoff = wall_surface_takeoff(snapshot, lineage=LINEAGE)
    assert takeoff is not None
    for row in takeoff["rows"]:
        if row["wall_id"] in {"a1", "b1"} or change == "unknown_host":
            assert row["net_area_m2"] is None and row["price_status"] == "NEEDS_EVIDENCE"
        else:
            assert row["net_area_m2"] == 9


def test_takeoff_rejects_mismatched_run_and_duplicate_sources(snapshot):
    with pytest.raises(ValueError, match="design_run_id differs"):
        wall_surface_takeoff(snapshot, lineage={**LINEAGE, "design_run_id": "other"})
    snapshot["openings"].append(snapshot["openings"][0])
    with pytest.raises(ValueError, match="openings IDs"):
        wall_surface_takeoff(snapshot, lineage=LINEAGE)


def test_wall_volume_unions_shared_and_crossing_walls_before_counting_openings(snapshot):
    for wall in snapshot["walls"]:
        wall["thickness_m"] = .2
    cross = snapshot["walls"][2]
    cross.update(start_x_m=7, end_x_m=7, start_y_m=-1, end_y_m=2)
    snapshot["openings"][1]["position_along_wall_m"] = 3.0
    takeoff = wall_surface_takeoff(snapshot, lineage=LINEAGE)
    assert takeoff is not None
    row, = takeoff["wall_assembly_volumes"]
    assert row["wall_ids"] == ["a1", "a2", "b1"] and row["opening_ids"] == ["o1", "o2"]
    # The partial shared wall fits inside a1. The cross-wall intersection
    # covers 0.2 x 0.2 x 3 m. The two aperture rectangles overlap 0.5 x 1.5 m.
    gross = (10 + 3) * .2 * 3 - .2 * .2 * 3
    void = (3 * 2 + 1.5 * 1.5 - .5 * 1.5) * .2
    assert row["gross_volume_m3"] == pytest.approx(gross)
    assert row["opening_volume_m3"] == pytest.approx(void)
    assert row["net_volume_m3"] == pytest.approx(gross - void)
    assert row["price_status"] == "UNPRICED"


@pytest.mark.parametrize("condition", ["missing_thickness", "unknown_opening_host"])
def test_wall_volume_reports_incomplete_floor_sources(snapshot, condition):
    for wall in snapshot["walls"]:
        wall["thickness_m"] = .2
    if condition == "missing_thickness":
        snapshot["walls"][0].pop("thickness_m")
    else:
        snapshot["openings"][0]["wall_segment_id"] = "unassigned"
    takeoff = wall_surface_takeoff(snapshot, lineage=LINEAGE)
    assert takeoff is not None
    row, = takeoff["wall_assembly_volumes"]
    assert row["net_volume_m3"] is None and row["price_status"] == "NEEDS_EVIDENCE"
    assert row["findings"]


@pytest.mark.parametrize("condition", ["separate", "through_opening", "incomplete_route", "projected", "touching"])
def test_adjacent_rooms_can_have_separate_wall_faces(snapshot, condition):
    snapshot["rooms"].append({"id": "c", "name": "Dining", "floor_id": "f"})
    first, second, _exterior = snapshot["walls"]
    first["thickness_m"] = .15
    offset = .15 if condition == "touching" else .20
    second.update(thickness_m=.15, start_y_m=offset, end_y_m=offset)
    opening = snapshot["openings"][1]
    opening["connects_to_room_id"] = {"through_opening": "a", "incomplete_route": "unknown"}.get(condition, "c")
    snapshot["openings"] = [opening]
    if condition == "projected":
        second["adjacent_wall_segment_id"] = first["id"]

    takeoff = wall_surface_takeoff(snapshot, lineage=LINEAGE)
    assert takeoff is not None
    faces = [row for row in takeoff["rows"] if row["wall_id"] in {"a1", "b1"}]
    assert [row["opening_ids"] for row in faces] == [[], ["o2"]]
    if condition == "separate":
        assert takeoff["separate_wall_links"] == [{"wall_ids": ["a1", "b1"], "face_clearance_m": .05}]
        assert [row["net_area_m2"] for row in faces] == [30, 12.75]
        assert all(row["price_status"] == "UNPRICED" for row in faces)
    else:
        assert takeoff["separate_wall_links"] == []
        assert all(row["net_area_m2"] is None and row["price_status"] == "NEEDS_EVIDENCE" for row in faces)
