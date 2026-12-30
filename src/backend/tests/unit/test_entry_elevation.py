"""The platform and steps before an entry in the line elevations."""
from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

import pytest
from app.services.generators import elevation_generator, elevation_material_sheets
from app.services.generators.architectural_plan_geometry import elevation_facades
from app.services.generators.cad_truth_gate import verify_elevation_pdf_against_cad
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.terrace_projection import elevation_span_policy, entry_elevation
from shapely.geometry import box

from tests.services.test_phase28_architectural_dxf_views import _architectural_input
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


@pytest.mark.asyncio
async def test_pdf_steps_must_match_the_cad_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    source = _architectural_input()
    lower, upper = source.dxf_composition.floors
    for wall in lower.wall_segments:
        wall["height_mm"] = upper.level_z_mm - upper.slab_thickness_mm
    lowered = [{**part, "z_bottom_m": part["z_bottom_m"] - 0.5} for part in PORCH]
    scene = {**SCENE, "entry_porch": lowered, "ground_level_m": -0.5, "storeys": [{"id": "F1", "elevation_m": 0.0}]}
    monkeypatch.setattr(elevation_material_sheets, "entry_scene", lambda *_args: scene)
    monkeypatch.setattr(elevation_generator, "entry_scene", lambda *_args: scene)
    cad = (await DXFGenerator().generate(source)).content

    async def errors(parts: list[dict]) -> list[str]:
        drawn = {**scene, "entry_porch": parts}
        monkeypatch.setattr(elevation_generator, "entry_scene", lambda *_args: drawn)
        pdf = await elevation_generator.ElevationGenerator().generate(replace(source, export_id=uuid4()))
        return verify_elevation_pdf_against_cad(pdf.content, cad)["errors"]

    assert await errors(lowered) == []
    assert "A2:SOUTH:contour_inventory" in await errors(lowered[:-1])
    moved = [*lowered[:-1], {**lowered[-1], "center_m": [2.05, -1.55]}]
    assert "A2:SOUTH:geometry" in await errors(moved)
