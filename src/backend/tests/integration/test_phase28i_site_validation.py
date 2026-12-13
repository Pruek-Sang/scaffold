"""Actual Brief/revision constraints and rollback through isolated real PostgreSQL."""
from __future__ import annotations

import json
import math
from decimal import Decimal
from pathlib import Path
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.bim_core import Assumption, Floor, ProjectSpec, Room
from app.models.geometry_runtime import (Opening, RoofPlane, RoomBoundaryVertex,
    SiteBoundaryVertex, StairShaft, WallSegment)
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _revise_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]
VALID_BRIEF = ("two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
               "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
               "architecture electrical sanitary structural BOQ gable roof solar-ready")
SETBACK_POSITIVE_BRIEF = VALID_BRIEF.replace("land 50 sq.wah width 10 m depth 20 m",
                                            "land 60 sq.wah width 10 m depth 24 m")


def save(path: Path, name: str, value):
    (path / name).write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")


async def scene(engine, project_id):
    result = {}
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        for model in (ProjectSpec, Floor, Room, WallSegment, Opening, RoomBoundaryVertex,
                      SiteBoundaryVertex, StairShaft, RoofPlane):
            table = model.__table__
            rows = await session.execute(select(table).where(table.c.project_id == uuid.UUID(project_id)).order_by(table.c.id))
            result[table.name] = [dict(row) for row in rows.mappings()]
    return json.loads(json.dumps(result, default=str))


@pytest.mark.parametrize("case", ["area_conflict", "area_overflow", "setback_envelope", "feasible_setback"])
async def test_actual_site_validation_revision(request: pytest.FixtureRequest, tmp_path: Path, case: str):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    engine = request.getfixturevalue("test_engine")
    project = await request.getfixturevalue("project_factory")(name=f"P28I SITE VALIDATION {case}")
    save(tmp_path, "owned-project.json", {"project_id": project["id"], "scope": "LOCAL_REAL_API_SITE_VALIDATION"})
    prompt = SETBACK_POSITIVE_BRIEF if case == "feasible_setback" else VALID_BRIEF
    brief = await _create_brief_spec(client, headers, project["id"], content=prompt)
    before = await scene(engine, project["id"])
    edits = {"site.front_setback_m": 7.}
    if case == "area_conflict":
        edits = {"site.plot_width_m": 12., "site.plot_depth_m": 16.}
    elif case == "area_overflow":
        edits = {"site.land_area_sqw": 1e308}
    elif case == "setback_envelope":
        edits = {"site.front_setback_m": 18., "site.back_setback_m": 3.}
    response = await client.post(f"/api/v1/projects/{project['id']}/specs/{brief['spec_id']}/revise",
                                 headers=headers, json={"edits": edits})
    after = await scene(engine, project["id"])
    save(tmp_path, "validation-readback.json", {"project_id": project["id"], "case": case,
        "spec_id": brief["spec_id"], "edits": edits, "before": before, "after": after,
        "response": {"status": response.status_code, "body": response.json()}})
    if case != "feasible_setback":
        assert response.status_code == 422, ("R16-A101-1 invalid site must not publish geometry or500", response.text)
        detail = response.json()["detail"]
        assert detail["code"] == "NEEDS_CLARIFICATION" and detail["field_path"].startswith("site")
        assert detail["message"] and detail["values"], detail
        assert all(not isinstance(value, float) or math.isfinite(value) for value in detail["values"].values())
        assert before == after, "R16-A101-1 rejected revision mutated prior latest/spec/geometry"
        return
    assert response.status_code == 200, response.text
    revised = response.json()
    run, calculations, _boq = await _run_design(client, headers, project["id"], revised["id"])
    architecture = run["input_snapshot"]["architecture_geometry"]
    site = sorted(architecture["ancillary_geometry"]["site_boundary_vertices"], key=lambda row: row["vertex_order"])
    save(tmp_path, "feasible-source.json", {"project_id": project["id"], "revised": revised,
        "run": run, "calculations": calculations, "site": site})
    assert run["input_snapshot"]["front_setback_m"]["value"] == 7.
    assert site[0]["properties"]["setback_rules"]["front_m"] == 7., "R16-A101-1 explicit7m clamped"
    original = next(row for row in after["project_specs"] if row["id"] == brief["spec_id"])
    prior = next(row for row in before["project_specs"] if row["id"] == brief["spec_id"])
    assert original["spec_json"] == prior["spec_json"]


async def test_actual_original_seven_metre_setback_is_infeasible_and_rolls_back(request: pytest.FixtureRequest, tmp_path: Path):
    from app.services.calculators.room_program import build_residential_room_program
    from tests.helpers.room_program_source_readback import minimum_approved_room_rectangles, room_strip_infeasibility

    client, headers, engine = (request.getfixturevalue(key) for key in ("async_client", "auth_headers_fixture", "test_engine"))
    project = await request.getfixturevalue("project_factory")(name="P28I original7m infeasible source")
    save(tmp_path, "owned-project.json", {"project_id": project["id"]})
    brief = await _create_brief_spec(client, headers, project["id"], content=VALID_BRIEF)
    before = await scene(engine, project["id"])
    assert len(before["stair_shafts"]) == 1
    stair = before["stair_shafts"][0]["properties"]["stair_geometry"]["reservation_mm"]
    response = await client.post(f"/api/v1/projects/{project['id']}/specs/{brief['spec_id']}/revise", headers=headers,
                                 json={"edits": {"site.front_setback_m": 7.}})
    after = await scene(engine, project["id"])
    save(tmp_path, "original-setback-rejection.json", {"prompt": VALID_BRIEF, "before": before, "after": after,
         "status": response.status_code, "body": response.json()})
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "NEEDS_CLARIFICATION" and detail["field_path"] == "site.layout"
    values = detail["values"]
    assert tuple(values[key] for key in ("lot_width_m", "lot_depth_m", "front_m", "usable_width_m", "usable_depth_m")) == (
        10., 20., 7., 5.85, 10.85)
    definitions = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)[0]
    rows = minimum_approved_room_rectangles(definitions)
    rows.append({"room_code": "SOURCE_STAIR", "width_m": Decimal(str(stair["width"]))/1000,
                 "length_m": Decimal(str(stair["length"]))/1000})
    certificate = room_strip_infeasibility(rows, values["usable_width_m"], values["usable_depth_m"])
    save(tmp_path, "independent-setback-infeasibility.json", certificate)
    assert certificate is not None, "Do not relabel a solver timeout as proven infeasibility"
    assert Decimal(certificate["demand_weighted_m"]) > Decimal(certificate["available_weighted_m"])
    for mask in range(1, 1 << len(rows)):
        selected = [row for index, row in enumerate(rows) if mask & (1 << index)]
        if sum(Decimal(str(row["width_m"])) for row in selected) <= Decimal(str(values["usable_width_m"])):
            assert sum(certificate["weights"][row["room_code"]] for row in selected) <= certificate["slice_capacity"]
    assert before == after, "Rejected7m setback changed prior spec or any actual geometry"


@pytest.mark.parametrize("revision_layout", [None, "area_rows"], ids=["electrical-only", "explicit-relayout"])
async def test_actual_initial_draft_hallway_is_disclosed_and_replayed(request: pytest.FixtureRequest, tmp_path: Path,
        revision_layout):
    from tests.helpers.room_program_source_readback import verify_disclosed_room_profile

    client, headers, engine = (request.getfixturevalue(key) for key in ("async_client", "auth_headers_fixture", "test_engine"))
    project = await request.getfixturevalue("project_factory")(name="P28I initial draft hallway")
    save(tmp_path, "owned-project.json", {"project_id": project["id"]})
    before = await scene(engine, project["id"])
    assert all(rows == [] for rows in before.values())
    prompt = VALID_BRIEF.replace("3 bedrooms 2 bathrooms", "4 bedrooms 3 bathrooms").replace("facing north", "facing west")
    brief = await _create_brief_spec(client, headers, project["id"], content=prompt)
    first, _first_calc, _first_boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    save(tmp_path, "actual-initial-hallway-source.json", {"scope": "ACTUAL_API_FIRST_RUN_BEFORE_NON_GEOMETRY_REVISION", "first": first})
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        old_assumptions = (await session.execute(select(Assumption).where(
            Assumption.project_spec_id == uuid.UUID(brief["spec_id"])))).scalars().all()
        old_records = {row.field_path: row.assumption_text for row in old_assumptions}
    edits = {"electrical.phases": 3, "electrical.voltage": 230., "electrical.voltage_ll": 400.}
    if revision_layout is not None:
        edits["program.layout_variant"] = revision_layout
    revised = await _revise_spec(client, headers, project["id"], brief["spec_id"], edits)
    repeat, _repeat_calc, _repeat_boq = await _run_design(client, headers, project["id"], revised["id"])
    readings = []
    for run, spec_id in ((first, brief["spec_id"]), (repeat, revised["id"])):
        architecture = run["input_snapshot"]["architecture_geometry"]
        assert architecture["spec_id"] == spec_id
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            assumptions = (await session.execute(select(Assumption).where(
                Assumption.project_spec_id == uuid.UUID(spec_id)))).scalars().all()
        disclosures = {row.field_path: row.assumption_text for row in assumptions}
        if spec_id == brief["spec_id"]:
            assert disclosures == old_records, "Revision changed immutable prior hallway records"
        profile = verify_disclosed_room_profile(architecture, disclosures)
        design = json.loads(disclosures["program.hallway_design"])
        assert design["source_spec_id"] == spec_id and design["profile_id"] == profile
        hall, = design["rooms"]
        assert hall["room_code"] == "HALL-02" and hall["width_m"] == 1.2
        assert hall["initial_length_m"] == 4. and 4. < hall["length_m"] <= 14.85
        assert hall["length_m"]*100 == pytest.approx(round(hall["length_m"]*100), abs=1e-9)
        assert sum(row["room_type"] == "bedroom" for row in architecture["rooms"]) == 4
        assert sum(row["room_type"] == "bathroom" for row in architecture["rooms"]) == 3
        readings.append({"run": run, "profile": profile, "hallway_design": design})
    save(tmp_path, "actual-initial-hallway-source.json", {"scope": "ACTUAL_API_DB_INITIAL_AND_REVISED_SOURCE_NOT_CAD_OR_CLOUD", "readings": readings})
    assert readings[1]["hallway_design"] == {**readings[0]["hallway_design"], "source_spec_id": revised["id"]}
    for collection, fields in (("rooms", ("id", "floor_id", "width_m", "length_m", "area_sqm")),
                               ("boundaries", ("id", "room_id", "vertex_order", "x_m", "y_m")),
                               ("walls", ("id", "room_id", "start_x_m", "start_y_m", "end_x_m", "end_y_m", "thickness_m", "height_m"))):
        expected = [{key: row[key] for key in fields} for row in first["input_snapshot"]["architecture_geometry"][collection]]
        actual = [{key: row[key] for key in fields} for row in repeat["input_snapshot"]["architecture_geometry"][collection]]
        if revision_layout is None or collection == "rooms":
            assert actual == expected, ("Recorded draft geometry changed on electrical-only revision", collection)


async def test_actual_conflicting_brief_correction_and_confirmation(request: pytest.FixtureRequest, tmp_path: Path):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    engine = request.getfixturevalue("test_engine")
    project = await request.getfixturevalue("project_factory")(name="P28I AREA BRIEF CORRECTION")
    save(tmp_path, "owned-project.json", {"project_id": project["id"], "scope": "LOCAL_REAL_API_SITE_VALIDATION"})
    prompt = VALID_BRIEF.replace("width 10 m depth 20 m", "width 12 m depth 16 m")
    response = await client.post(f"/api/v1/brief/projects/{project['id']}/turns", headers=headers,
                                 json={"input": {"type": "text", "content": prompt}})
    assert response.status_code == 201, response.text
    first = response.json()
    first_scene = await scene(engine, project["id"])
    save(tmp_path, "conflict-first.json", {"response": first, "scene": first_scene})
    assert first["spec_generated"] is False and first["spec_id"] is None
    assert "site_area_consistency" in first["unresolved"]
    assert all(first["source_status"][f"site.{key}"] == "needs_data"
               for key in ("land_area_sqw", "plot_width_m", "plot_depth_m"))
    assert any("พื้นที่" in question for question in first["follow_up_questions"])
    assert all(rows == [] for rows in first_scene.values())
    replies = []
    for text in ("land 48 sq.wah", "confirm"):
        reply = await client.post(f"/api/v1/brief/projects/{project['id']}/turns", headers=headers,
            json={"conversation_id": first["conversation_id"], "input": {"type": "text", "content": text}})
        assert reply.status_code == 201, reply.text
        replies.append(reply.json())
    save(tmp_path, "correction-replies.json", replies)
    assert replies[0]["spec_generated"] is False
    final = replies[1]
    assert final["spec_generated"] is True and "site_area_consistency" not in final["unresolved"]
    assert final["unresolved"] == ["engineer_default_confirmation"]
    assert final["source_status"]["engineering.engineer_ack"] == "needs_data"
    assert final["source_status"]["engineering.engineer_confirmation_status"] == "needs_data"
    assert final["mapping"]["engineering"]["engineer_ack"] is not True
    assert final["mapping"]["engineering"]["engineer_confirmation_status"] != "accepted"
    stored = await client.get(f"/api/v1/projects/{project['id']}/specs/{final['spec_id']}", headers=headers)
    assert stored.status_code == 200 and stored.json()["status"] == "draft"
    run, calculations, _boq = await _run_design(client, headers, project["id"], final["spec_id"])
    save(tmp_path, "corrected-source.json", {"project_id": project["id"], "run": run, "calculations": calculations,
        "scene": await scene(engine, project["id"])})
    assert run["input_snapshot"]["land_area_sqw"]["value"] == 48.
    assert final["mapping"]["site"]["lot_width"] == 12. and final["mapping"]["site"]["lot_depth"] == 16.
    assert final["mapping"]["site"]["lot_area"] == final["mapping"]["site"]["land_area_sqw"] == 48.


@pytest.mark.parametrize(("original", "correction", "width", "depth"), [
    ("width 12 m depth 16 m", "กว้าง 12.5 เมตร", 12.5, 16.0),
    ("width 10 m depth 19 m", "ลึก 20 เมตร", 10.0, 20.0),
])
async def test_confirming_one_lot_dimension_preserves_area_and_engineer_review(
        request: pytest.FixtureRequest, original: str, correction: str, width: float, depth: float):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I correct a lot dimension")
    url = f"/api/v1/brief/projects/{project['id']}/turns"
    conversation = {}
    for message in (VALID_BRIEF.replace("width 10 m depth 20 m", original), correction):
        response = await client.post(url, headers=headers,
                                     json={**conversation, "input": {"type": "text", "content": message}})
        assert response.status_code == 201, response.text
        body = response.json()
        conversation = {"conversation_id": body["conversation_id"]}
        assert "site_area_consistency" in body["unresolved"]
        assert body["spec_id"] is None and not body["spec_generated"]
    response = await client.post(url, headers=headers,
                                 json={**conversation, "input": {"type": "text", "content": "ใช่"}})
    assert response.status_code == 201, response.text
    final = response.json()
    assert final["spec_generated"] is True and final["unresolved"] == ["engineer_default_confirmation"]
    assert final["source_status"]["engineering.engineer_ack"] == "needs_data"
    site = final["mapping"]["site"]
    assert site["plot_width_m"] == site["lot_width"] == width
    assert site["plot_depth_m"] == site["lot_depth"] == depth
    assert site["land_area_sqw"] == site["lot_area"] == width * depth / 4 == 50.0


@pytest.mark.parametrize(("area", "reply", "kept"), [(48, "ไม่", 50), (49, "ใช่", 49)])
async def test_area_correction_cannot_publish_a_still_conflicting_site(
        request: pytest.FixtureRequest, area: int, reply: str, kept: int):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I site correction negative")
    url = f"/api/v1/brief/projects/{project['id']}/turns"
    prompt = VALID_BRIEF.replace("width 10 m depth 20 m", "width 12 m depth 16 m")
    conversation = {}
    for message in (prompt, f"land {area} sq.wah", reply):
        response = await client.post(url, headers=headers,
                                     json={**conversation, "input": {"type": "text", "content": message}})
        assert response.status_code == 201, response.text
        body = response.json()
        conversation = {"conversation_id": body["conversation_id"]}
        assert "site_area_consistency" in body["unresolved"]
        assert body["spec_id"] is None and body["spec_generated"] is False
    assert body["mapping"]["site"]["land_area_sqw"] == kept
    after = await scene(request.getfixturevalue("test_engine"), project["id"])
    assert all(rows == [] for rows in after.values())


@pytest.mark.parametrize("bedrooms,bathrooms,area,width,depth", [(2, 1, 48, 12, 16), (3, 2, 50, 10, 20)])
async def test_actual_impossible_program_preserves_original_site_and_empty_scene(
        request: pytest.FixtureRequest, tmp_path: Path, bedrooms, bathrooms, area, width, depth):
    from app.services.calculators.room_program import build_residential_room_program
    from tests.helpers.room_program_source_readback import minimum_approved_room_rectangles, room_strip_infeasibility

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    engine = request.getfixturevalue("test_engine")
    project = await request.getfixturevalue("project_factory")(name="P28I original impossible site")
    save(tmp_path, "owned-project.json", {"project_id": project["id"]})
    before = await scene(engine, project["id"])
    prompt = (f"one floor house {bedrooms} bedrooms {bathrooms} bathrooms land {area} sq.wah "
              f"width {width} m depth {depth} m facing north budget 2.5 million "
              "4 people parking 1 car architecture electrical sanitary structural BOQ")
    response = await client.post(f"/api/v1/brief/projects/{project['id']}/turns", headers=headers,
                                 json={"input": {"type": "text", "content": prompt}})
    after = await scene(engine, project["id"])
    save(tmp_path, "actual-rejected-source.json", {"prompt": prompt, "status": response.status_code,
         "response": response.json(), "before": before, "after": after})
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "NEEDS_CLARIFICATION" and detail["field_path"] == "site.layout"
    values = detail["values"]
    assert (values["lot_width_m"], values["lot_depth_m"]) == (width, depth)
    assert "all finite preliminary profiles infeasible" in values["reason"]
    program = build_residential_room_program(floor_count=1, bedroom_count=bedrooms,
                                            bathroom_count=bathrooms, car_count=1)[0]
    assert [(row["code"], row["width_m"], row["length_m"], row["dimension_source"])
            for row in values["room_program"]] == [
                (row["room_code"], row["width_m"], row["length_m"], row["dimension_source"]) for row in program]
    certificate = room_strip_infeasibility(minimum_approved_room_rectangles(program),
                                         values["usable_width_m"], values["usable_depth_m"])
    save(tmp_path, "independent-infeasibility.json", certificate)
    assert certificate is not None, "Original source must be independently impossible, not a timeout waiver"
    assert before == after and all(rows == [] for rows in after.values()), "Rejected Brief published/mutated source"


async def test_actual_pending_correction_does_not_publish_an_old_spec(request: pytest.FixtureRequest, tmp_path: Path):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    engine = request.getfixturevalue("test_engine")
    project = await request.getfixturevalue("project_factory")(name="P28I PENDING AREA CORRECTION")
    save(tmp_path, "owned-project.json", {"project_id": project["id"], "scope": "LOCAL_REAL_API_SITE_VALIDATION"})
    first = await _create_brief_spec(client, headers, project["id"], content=VALID_BRIEF)
    before = await scene(engine, project["id"])
    response = await client.post(f"/api/v1/brief/projects/{project['id']}/turns", headers=headers,
        json={"conversation_id": first["conversation_id"], "input": {"type": "text", "content": "land 55 sq.wah"}})
    assert response.status_code == 201, response.text
    body = response.json()
    after = await scene(engine, project["id"])
    save(tmp_path, "pending-readback.json", {"project_id": project["id"], "before": before, "after": after, "body": body})
    assert body["spec_generated"] is False and body["spec_id"] is None
    assert before == after, "R16-A101-1 pending correction published old values as a new spec"
