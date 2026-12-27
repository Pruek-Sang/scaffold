"""Real source/rendered stair surface approach, not bbox or room graph approval."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from math import hypot
import os
from pathlib import Path
from uuid import UUID

import pytest
from shapely.affinity import translate
from shapely.geometry import Polygon
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.calculators.stair_access import validate_stair_access_snapshot
from app.services.exports import ExportService, _build_generator_input
from tests.helpers.report_architectural_cad import recorded_architecture_composition
from tests.helpers.report_stair_approach import (
    measure_landing_contact, render_actual_stair_approach, stair_approach_readback,
)
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design, canonical_standard_profile as canonical_standard_profile,
)


@pytest.fixture
def recorded_input():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return json.loads(raw)


@pytest.fixture
def actual_composition(recorded_input):
    return recorded_architecture_composition(recorded_input)


@pytest.mark.parametrize("floor_number", [1, 2])
def test_archived_stair_plan_ink(actual_composition, tmp_path: Path, floor_number: int):
    _document, record = render_actual_stair_approach(actual_composition, floor_number, tmp_path)
    (tmp_path / "stair-approach-readback.json").write_text(
        json.dumps({"audit": "stair_ink", **record}, indent=2), encoding="utf-8")
    assert record["stair_ink_errors"] == [], f"R16-STAIR_PLAN_INK: {record}"


def test_archived_disconnected_landings_are_detected(actual_composition):
    """The 16 October snapshot predates the coupled layout solver. Never certify this replay."""
    # Independent nearest points in PHASE28I_STAIR_APPROACH_RED_20261018.md.
    gaps = {1: 2000., 2: hypot(3800, 2740)}
    assert {floor.floor_number for floor in actual_composition.floors} == gaps.keys()
    for floor in actual_composition.floors:
        row, = stair_approach_readback(floor, actual_composition.stair_sources)
        assert row["nearest_public_surface_gap_mm"] == pytest.approx(gaps[floor.floor_number], abs=.01)
        assert row["maximum_single_edge_contact_mm"] == 0
        assert row["required_width_from_stair_profile_mm"] == 1000
        assert not row["has_necessary_surface_contact"]


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations", "canonical_standard_profile")
async def test_actual_stair_plan_and_necessary_public_surface_contact(
    recorded_input, async_client, auth_headers_fixture, project_factory, test_engine, tmp_path: Path,
):
    """Replay only the original Brief. Measure both landings from the same newly persisted Run."""
    project = await project_factory(name="Q51 public stair approach")
    brief = await _create_brief_spec(async_client, auth_headers_fixture, project["id"],
                                     content=recorded_input["prompt"])
    run, _, _ = await _run_design(async_client, auth_headers_fixture, project["id"], brief["spec_id"])
    assert run["id"] != recorded_input["provenance"]["design_run_id"]
    async with async_sessionmaker(test_engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (
        project["id"], brief["spec_id"], run["id"])
    composition = source.dxf_composition
    assert composition is not None and len(composition.floors) == 2
    assert {f.floor_number for f in composition.floors} == {1, 2}
    geometry = run["input_snapshot"]["architecture_geometry"]
    assert geometry["design_run_id"] == run["id"]
    validate_stair_access_snapshot(geometry)
    passages = [o for o in geometry["openings"] if (o.get("properties") or {}).get("stair_access")]
    assert len(passages) == 2
    evidence = []
    for floor in composition.floors:
        _, record = render_actual_stair_approach(composition, floor.floor_number, tmp_path / str(floor.floor_number))
        assert record["stair_ink_errors"] == [], f"R16-STAIR_PLAN_INK: {record}"
        missing = [row for row in record["approaches"] if not row["has_necessary_surface_contact"]]
        assert missing == [], f"R16-A201-1/R16-A202-1: no sourced public floor approach to actual landing: {missing}"
        row, = record["approaches"]
        opening, = [o for o in passages if str(o["floor_id"]) == row["floor_id"]]
        access = opening["properties"]["stair_access"]
        assert (access["stair_shaft_id"], access["landing_id"]) == (row["shaft_id"], row["landing_id"])
        # Adjacent rooms together cannot supply the opening's required continuous approach.
        host, = [r for r in floor.rooms if str(r["id"]) == str(opening["room_id"])]
        landing = Polygon([p[:2] for p in row["landing_vertices_mm"]])
        contact = measure_landing_contact(landing, {str(host["id"]): Polygon(host["boundary_vertices"])},
                                          row["required_width_from_stair_profile_mm"])
        assert contact["has_necessary_surface_contact"], contact
        evidence.append({"floor": floor.floor_number, "floor_id": row["floor_id"], "landing_id": row["landing_id"],
                         "opening_id": opening["id"], "shaft_id": row["shaft_id"], **contact})
    if path := os.getenv("Q51_STAIR_REPORT"):
        Path(path).write_text(json.dumps({"run": run["id"], "spec": brief["spec_id"],
                                          "floors": evidence}, indent=2), encoding="utf-8")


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
