"""The platform and steps before an entry in the line elevations."""
from __future__ import annotations

import pytest
from app.services.generators.architectural_plan_geometry import elevation_facades
from app.services.generators.terrace_projection import elevation_span_policy, entry_elevation
from shapely.geometry import box

from tests.unit.test_elevation_materials import _floor

PORCH = [
    {"id": "porch-slab-entry", "style_key": "concrete", "floor_id": "F1", "center_m": [2.0, -0.6], "width_m": 2.0, "depth_m": 1.0,
     "angle_deg": 0.0, "z_bottom_m": 0.0, "height_m": 0.48},
    {"id": "porch-step-1-entry", "style_key": "stair", "floor_id": "F1", "center_m": [2.0, -1.25], "width_m": 2.0, "depth_m": 0.3,
     "angle_deg": 0.0, "z_bottom_m": 0.0, "height_m": 0.32},
    {"id": "porch-step-2-entry", "style_key": "stair", "floor_id": "F1", "center_m": [2.0, -1.55], "width_m": 2.0, "depth_m": 0.3,
     "angle_deg": 0.0, "z_bottom_m": 0.0, "height_m": 0.16},
]
SCENE = {"entry_porch": PORCH, "ground_level_m": 0.0, "storeys": [{"id": "F1", "elevation_m": 0.5}], "openings": []}


def test_front_shows_each_step_once_and_the_back_shows_none() -> None:
    seen = {f.direction: list(entry_elevation(SCENE, f)) for f in elevation_facades([_floor(500.0)])}
    assert seen["NORTH"] == []
    front = {code: region.bounds for code, _, region in seen["SOUTH"]}
    assert set(front) == {"EN1-PLATFORM", "EN1-STEP-1", "EN1-STEP-2"}
    # The nearer step covers the lower part of what stands behind it.
    assert [round(front[k][1]) for k in ("EN1-STEP-2", "EN1-STEP-1", "EN1-PLATFORM")] == [0, 160, 320]
    assert round(max(b[3] for b in front.values())) == 480
    for side in ("EAST", "WEST"):
        assert {code for code, _, _ in seen[side]} == set(front)
    assert list(entry_elevation(None, elevation_facades([_floor()])[0])) == []


@pytest.mark.parametrize(("bottom", "left", "policy"), [
    (0.0, 1000.0, "below_entry_steps"), (400.0, 1000.0, "readable_wall_span"), (0.0, 9000.0, "readable_wall_span")])
def test_overall_width_moves_below_steps_that_stand_in_its_way(bottom: float, left: float, policy: str) -> None:
    steps = [("EN1-STEP-1", "x", box(left, bottom, left + 500, 480))]
    assert elevation_span_policy(steps, 500.0, 6000.0) == policy
