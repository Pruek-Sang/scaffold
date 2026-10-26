"""Real source/rendered stair surface approach, not bbox or room graph approval."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
from shapely.affinity import translate
from shapely.geometry import Polygon

from tests.helpers.report_architectural_cad import recorded_architecture_composition
from tests.helpers.report_stair_approach import (
    measure_landing_contact, render_actual_stair_approach, stair_approach_readback,
)


@pytest.fixture
def actual_composition():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return recorded_architecture_composition(json.loads(raw))


@pytest.mark.parametrize("floor_number", [1, 2])
@pytest.mark.parametrize("audit", ["stair_ink", "surface_contact"])
def test_actual_stair_plan_and_necessary_public_surface_contact(actual_composition, tmp_path: Path,
                                                               floor_number: int, audit: str):
    _document, record = render_actual_stair_approach(actual_composition, floor_number, tmp_path)
    (tmp_path / "stair-approach-readback.json").write_text(
        json.dumps({"audit": audit, **record}, indent=2), encoding="utf-8")
    assert record["stair_ink_errors"] == [], f"R16-STAIR_PLAN_INK: {record}"
    if audit == "surface_contact":
        missing = [row for row in record["approaches"] if not row["has_necessary_surface_contact"]]
        assert missing == [], f"R16-A201-1/R16-A202-1: no sourced public floor approach to actual landing: {missing}"


@pytest.mark.parametrize("floor_number", [1, 2])
def test_unsourced_bbox_cannot_manufacture_a_stair_approach(actual_composition, floor_number: int):
    original = deepcopy(actual_composition)
    altered = deepcopy(actual_composition)
    floor = next(row for row in altered.floors if row.floor_number == floor_number)
    before = stair_approach_readback(floor, altered.stair_sources)
    points = [point for room in floor.rooms for point in room["boundary_vertices"]]
    xs, ys = [point[0] for point in points], [point[1] for point in points]
    floor.footprint = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
    after = stair_approach_readback(floor, altered.stair_sources)
    assert before == after
    assert actual_composition == original


@pytest.mark.parametrize("floor_number", [1, 2])
def test_contact_metrology_is_invariant_to_rigid_translation(actual_composition, floor_number: int):
    floor = next(row for row in actual_composition.floors if row.floor_number == floor_number)
    source = actual_composition.stair_sources[0]["properties"]["stair_geometry"]
    landing_row = next(row for row in source["landings"] if row["role"] == "floor_access"
                       and abs(float(row["level_mm"]) - floor.level_z_mm) <= .01)
    landing = Polygon([point[:2] for point in landing_row["vertices_mm"]])
    rooms = {str(room["id"]): Polygon(room["boundary_vertices"]) for room in floor.rooms
             if room["room_type"] not in {"bedroom", "bathroom"}}
    width = float(source["profile"]["clear_width_mm"])
    before = measure_landing_contact(landing, rooms, width)
    after = measure_landing_contact(translate(landing, xoff=1377.25, yoff=-512.5),
        {key: translate(shape, xoff=1377.25, yoff=-512.5) for key, shape in rooms.items()}, width)
    assert before == after
