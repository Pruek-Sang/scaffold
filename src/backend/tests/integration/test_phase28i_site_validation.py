"""Actual Brief/revision constraints and rollback through isolated real PostgreSQL."""
from __future__ import annotations

import json
import math
from pathlib import Path
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.bim_core import Floor, ProjectSpec, Room
from app.models.geometry_runtime import (Opening, RoofPlane, RoomBoundaryVertex,
    SiteBoundaryVertex, StairShaft, WallSegment)
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]
VALID_BRIEF = ("two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
               "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
               "architecture electrical sanitary structural BOQ gable roof solar-ready")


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
    brief = await _create_brief_spec(client, headers, project["id"], content=VALID_BRIEF)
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
    run, calculations, _boq = await _run_design(client, headers, project["id"], final["spec_id"])
    save(tmp_path, "corrected-source.json", {"project_id": project["id"], "run": run, "calculations": calculations,
        "scene": await scene(engine, project["id"])})
    assert run["input_snapshot"]["land_area_sqw"]["value"] == 48.
    assert final["mapping"]["site"]["lot_width"] == 12. and final["mapping"]["site"]["lot_depth"] == 16.
    assert final["mapping"]["site"]["lot_area"] == final["mapping"]["site"]["land_area_sqw"] == 48.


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
