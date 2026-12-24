"""F-154-01 (#154): a sloped pipe is a finite cylinder with flat ends square to its axis.

Its lowest generator lies r / cos(theta) below the axis; near the lower end the end
face governs. Expected values below are measured on that solid before any rounding.
"""
from __future__ import annotations

import math

import pytest

from app.services.calculators.clearance_geometry import (
    _obstacle_shape,
    check_vehicle_route,
    room_obstructions,
    stair_headroom,
)


def test_upper_branch_clearance_uses_finished_floor_and_pipe_od(monkeypatch):
    from app.services.calculators import pipe_ceiling_review as review

    room = {"run_id": "R", "room_id": "K", "floor_id": "G", "regions": [{
        "id": "main", "polygon_mm": [[0, 0], [4000, 0], [4000, 6000], [0, 6000]],
        "holes_mm": [], "floor_z_mm": 500, "ceiling_z_mm": 3100,
    }]}
    monkeypatch.setattr(review, "ceiling_room_geometry", lambda geometry, finish: room)
    geometry = {"design_run_id": "R", "rooms": [{"id": "K", "name": "Kitchen"}],
                "walls": [{"floor_id": "G", "thickness_m": t, "start_x_m": 0, "start_y_m": y, "end_x_m": 4, "end_y_m": y}
                          for y, t in ((0, .3), (6, .1))],
                "floors": [{"id": "G", "floor_number": 1, "level_z_m": .5}]}
    pipe = {"id": "P", "dn_mm": 100, "material": "PVC",
            "points": [[-1, 2, 3.0], [5, 2, 3.0], [5, 2, 2.9], [-1, 2, 2.9]]}
    axes = [pipe, {**pipe, "id": "edge", "points": [[0, 0, 2.9], [4, 0, 2.9]]},
            {**pipe, "id": "riser", "points": [[2, 2, 3.4], [2, 2, 2.7]]},
            {**pipe, "id": "other"}, {**pipe, "id": "unknown", "points": [[0, 2, None], [4, 2, 2.9]]}]
    # 150 mm from the axis is inside the thick wall, but in the open room beside the thin one.
    beside = [{**pipe, "id": f"beside-{y}", "points": [[1, y, 2.9], [3, y, 2.9]]} for y in (.15, 5.85)]
    assert [h["pipe_id"] for h in review.pipe_ceiling_review(
        geometry, [{"floor_id": "G"}], beside, {"beside-0.15", "beside-5.85"})] == ["beside-5.85"]
    assert review.pipe_ceiling_review(geometry, [{"floor_id": "G"}], axes, {"P"}, floor_number=2) == []
    found, = review.pipe_ceiling_review(geometry, [{"floor_id": "G"}], axes, {"P", "edge", "riser", "unknown"})
    assert (found["room_id"], found["pipe_id"], found["leg_index"]) == ("K", "P", 2)
    assert found["underside_mm"] == pytest.approx(2900 - 500 - 57)
    assert found["below_ceiling_mm"] == pytest.approx(257)


def _route():
    def patch(kind, y1, y2):
        return {"id": kind, "kind": kind, "polygon_mm": [[0, y1], [4000, y1], [4000, y2], [0, y2]],
                "surface_mm": [[0, y1, 0], [4000, y1, 0], [0, y2, 0], [4000, y2, 0]]}

    return {"run_id": "R", "segments": [patch("approach", -1200, -200), patch("portal", -200, 0),
                                       patch("bay", 0, 6000)]}


_HEAD = {"id": "door", "run_id": "R", "kind": "opening_head",
         "polygon_mm": [[0, -200], [4000, -200], [4000, 0], [0, 0]], "bottom_z_mm": 2700}


def _pipe(start, end, od=100, run_id="R"):
    return {"id": "P", "run_id": run_id, "kind": "pipe", "outer_diameter_mm": od, "axis_mm": [start, end]}


def _vehicle(pipe):
    return check_vehicle_route(_route(), [_HEAD, pipe])


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "reversed"])
def test_mid_length_45_degree_pipe_hangs_r_over_cos_below_its_axis(reverse):
    # Axis 2,650 mm at the bay edge x = 4,000, OD 100, 45 deg; the lower end is 1 m beyond the bay.
    ends = [[3000, 3000, 3650], [5000, 3000, 1650]]
    result = _vehicle(_pipe(*(ends[::-1] if reverse else ends)))
    expected = 2650 - 50 * math.sqrt(2)  # 2,579.29 mm; the old plane reported 2,600.0
    assert result["status"] == "FAIL"
    fault, = result["failures"]
    assert fault["obstacle_id"] == "P" and fault["segment_id"] == "bay"
    assert fault["clear_mm"] == pytest.approx(expected, abs=1e-9)
    assert fault["xyz_mm"][0] == pytest.approx(4000)
    assert fault["missing_mm"] == pytest.approx(2600 - expected, abs=1e-9)


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "reversed"])
def test_lower_end_face_limits_the_underside_near_the_pipe_end(reverse):
    # Same pipe ending at x = 4,000 on axis z 2,650. The real lowest point is the rim of
    # the end face: x = 4,000 - r sin45, z = 2,650 - r cos45. r / cos(theta) alone would
    # report 2,579.29 at x = 4,000 (false FAIL); the old plane reported 2,600.0.
    ends = [[3000, 3000, 3650], [4000, 3000, 2650]]
    result = _vehicle(_pipe(*(ends[::-1] if reverse else ends)))
    rim = 50 * math.sqrt(0.5)
    assert result["status"] == "PASS"
    assert result["minimum_mm"] == pytest.approx(2650 - rim, abs=1e-9)  # 2,614.64 mm
    assert result["lowest"]["xyz_mm"][0] == pytest.approx(4000 - rim, abs=1e-9)
    # Rotate the same slope in plan. The crease now cuts two oblique edges.
    diagonal = [[2600, 2700, 3650], [3200, 3500, 2650]]
    rotated = _vehicle(_pipe(*(diagonal[::-1] if reverse else diagonal)))
    assert rotated["minimum_mm"] == pytest.approx(2650 - rim, abs=1e-9)


@pytest.mark.parametrize("axis_z,status", [(3400, "PASS"), (3399, "FAIL"), (3399.999, "FAIL")],
                         ids=["2600-at-limit", "2599", "2599.999-before-rounding"])
def test_sloped_pipe_limit_is_measured_before_rounding(axis_z, status):
    # 3-4-5 slope, OD 80: r / cos(theta) = 40 * 5 / 4 = 50 mm exactly.
    pipe = _pipe([3000, 3000, axis_z], [7000, 3000, axis_z - 3000], od=80)
    result = _vehicle(pipe)
    clear = axis_z - 750 - 50
    assert result["status"] == status
    assert result["minimum_mm"] == pytest.approx(clear, abs=1e-9)
    if status == "PASS":
        assert result["minimum_mm"] >= 2600
    else:
        assert result["failures"][0]["missing_mm"] == pytest.approx(2600 - clear, abs=1e-9)


@pytest.mark.parametrize("bottom,status", [(2600, "PASS"), (2599, "FAIL"), (2599.999, "FAIL")])
def test_horizontal_pipe_keeps_its_radius_underside(bottom, status):
    result = _vehicle(_pipe([3950, 2500, bottom + 50], [3950, 4500, bottom + 50]))
    assert result["status"] == status
    assert result["minimum_mm"] == pytest.approx(bottom, abs=1e-9)


def test_vertical_riser_keeps_its_lower_end():
    result = _vehicle(_pipe([2000, 3000, 5000], [2000, 3000, 2650]))
    assert result["status"] == "PASS" and result["minimum_mm"] == 2650


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "reversed"])
def test_near_vertical_leg_is_governed_by_its_lower_end_not_an_extrapolated_plane(reverse):
    # 2 mm plan offset over 2,350 mm of fall. The old plane ran about 56 m below the floor.
    ends = [[2000, 3000, 5000], [2002, 3000, 2650]]
    result = _vehicle(_pipe(*(ends[::-1] if reverse else ends)))
    cos_theta = 2 / math.hypot(2, 2350)
    assert result["status"] == "PASS"
    assert result["minimum_mm"] == pytest.approx(2650 - 50 * cos_theta, abs=1e-7)
    # A 1 mm offset still lowers the rim below a 2,600 mm axis endpoint.
    ends = [[2000, 3000, 4950], [2000, 3001, 2600]]
    result = _vehicle(_pipe(*(ends[::-1] if reverse else ends)))
    assert result["status"] == "FAIL"
    assert result["minimum_mm"] == pytest.approx(2600 - 50 / math.hypot(1, 2350), abs=1e-7)


def test_obstacle_shape_returns_the_two_bounds_for_a_sloped_pipe():
    _shape, underside = _obstacle_shape({"id": "S", "axis_mm": [[0, 0, 3000], [1000, 0, 2000]],
                                         "outer_diameter_mm": 100})
    side, face = underside
    assert side[0] + side[1] * 500 == pytest.approx(2500 - 50 * math.sqrt(2))
    assert face[0] + face[1] * 1000 == pytest.approx(2000)
    _shape, level = _obstacle_shape({"id": "H", "axis_mm": [[0, 0, 3000], [1000, 0, 3000]],
                                     "outer_diameter_mm": 100})
    assert level == (2950, 0.0, 0.0)


@pytest.mark.parametrize("ends,below", [
    ([[3000, 3000, 3650], [5000, 3000, 1650]], 2700 - (2650 - 50 * math.sqrt(2))),
    ([[3000, 3000, 3650], [4000, 3000, 2650]], 2700 - (2650 - 50 * math.sqrt(0.5))),
    ([[3950, 2500, 2650], [3950, 4500, 2650]], 100.0),
], ids=["sloped-middle", "sloped-end", "horizontal"])
def test_room_ceiling_obstruction_uses_the_same_underside(ends, below):
    room = {"run_id": "R", "room_id": "room", "floor_id": "F", "regions": [
        {"id": "main", "polygon_mm": [[0, 0], [4000, 0], [4000, 6000], [0, 6000]], "holes_mm": [],
         "floor_z_mm": 0.0, "ceiling_z_mm": 2700.0}]}
    found, = room_obstructions(room, [_pipe(*ends)])
    assert found["below_ceiling_mm"] == pytest.approx(below, abs=1e-9)


@pytest.mark.parametrize("axis_z,status", [(3550, "PASS"), (3549, "FAIL"), (3549.999, "FAIL")])
def test_stair_headroom_over_a_sloped_pipe(axis_z, status):
    from app.services.calculators.stair_geometry import solve_u_stair

    stair = solve_u_stair(bottom_level_mm=0, top_level_mm=3200)
    roof = {"id": "roof", "kind": "roof", "run_id": "r",
            "polygon_mm": [[-500, -500], [3000, -500], [3000, 5000], [-500, 5000]], "bottom_z_mm": 6200}
    # 3-4-5 slope across the turn landing (z 1,600), rising toward +x, OD 80 -> 50 mm drop.
    pipe = _pipe([-4000, 3950, axis_z - 3000], [4000, 3950, axis_z + 3000], od=80, run_id="r")
    result = stair_headroom(stair, [roof, pipe], run_id="r", shaft_id="s")
    assert result["status"] == status
    assert result["lowest"]["surface_id"] == "LANDING-TURN" and result["lowest"]["obstacle_id"] == "P"
    assert result["measured_mm"] == pytest.approx(axis_z - 50 - 1600, abs=1e-9)
