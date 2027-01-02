"""API-level state contract tests for Brief Mode turns.

These tests intentionally assert response body state deltas after each turn.
They do not treat HTTP 201, a non-empty mapping, or a boolean spec_generated
field as acceptance proof.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, select
from httpx import AsyncClient

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("auto_apply_migrations"),
]

YES_TH = "\u0e43\u0e0a\u0e48"
NO_TH = "\u0e44\u0e21\u0e48"
CONFLICTING_OWNER_BRIEF = (
    "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 12 m "
    "depth 16 m facing north north aligns with front budget 2.5 million "
    "4 people parking 1 car architecture electrical sanitary structural BOQ"
)
# 12 x 16 m is 192 square metres, or 48 square wah.
COMPLETE_OWNER_BRIEF = CONFLICTING_OWNER_BRIEF.replace("50 sq.wah", "48 sq.wah")
PARTIAL_OWNER_BRIEF = "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah"


@pytest.mark.parametrize("kind,field_path", [("roof", "roof"),
    ("opening", "catalog.opening_assemblies"), ("stair", "program.stair_design"),
    ("stair_reconfirmation", "program.stair_design")])
async def test_roof_validation_returns_engineer_input_without_persisting_partial_spec(
    async_client, auth_headers_fixture, project_factory, test_session, monkeypatch, kind, field_path,
) -> None:
    from app.models.bim_core import ProjectSpec
    from app.services import brief_materialization
    from app.services.calculators.roof_geometry import RoofGeometryInputError
    from app.services.calculators.opening_layout import OpeningAssemblyInputError
    from app.services.calculators.stair_geometry import StairGeometryInputError
    project = await project_factory(name="Brief Unsupported Roof Contract")
    first = await _post_brief_turn(async_client, auth_headers_fixture, project["id"],
        CONFLICTING_OWNER_BRIEF.replace("width 12 m depth 16 m", "width 10 m depth 20 m"))
    query = select(func.count(ProjectSpec.id)).where(ProjectSpec.project_id == UUID(project["id"]))
    before = (await test_session.execute(query)).scalar_one()
    message = "unsupported roof family" if kind == "roof" else (
        "invalid opening assembly" if kind == "opening" else "stair cannot fit locked layout")
    code = "NEEDS_ENGINEER_RECONFIRMATION" if kind == "stair_reconfirmation" else "NEEDS_ENGINEER_INPUT"
    async def reject_input(**kwargs):
        error = RoofGeometryInputError if kind == "roof" else (
            OpeningAssemblyInputError if kind == "opening" else StairGeometryInputError)
        raise error(f"{code}: {message}")
    monkeypatch.setattr(brief_materialization, "materialize_brief_to_rooms", reject_input)
    response = await async_client.post(f"/api/v1/brief/projects/{project['id']}/turns",
        json={"conversation_id": first["conversation_id"], "input": {"type": "text", "content": YES_TH}},
        headers=auth_headers_fixture)
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == {"code": code,
        "message": message, "field_path": field_path}
    assert (await test_session.execute(query)).scalar_one() == before


async def _post_brief_turn(
    async_client: AsyncClient,
    headers: dict[str, str],
    project_id: str,
    content: str,
    *,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    response = await async_client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json={
            "conversation_id": conversation_id,
            "input": {"type": "text", "content": content},
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text[:500]
    return response.json()


def _value(body: dict[str, Any], path: str) -> Any:
    current: Any = body["mapping"]
    for part in path.split("."):
        assert isinstance(current, dict), f"{path} walked into non-dict {current!r}"
        current = current.get(part)
    if isinstance(current, dict) and current.get("_missing") is True:
        return None
    if isinstance(current, dict) and set(current) == {"value"}:
        return current["value"]
    return current


async def test_driveway_choice_commits_the_same_brief_to_the_spec(async_client, auth_headers_fixture, project_factory):
    project = await project_factory(name="Driveway side follow-up")
    project_id = project["id"]
    first = await _post_brief_turn(async_client, auth_headers_fixture, project_id,
        COMPLETE_OWNER_BRIEF + " อยากให้รถเข้าข้างบ้านได้")
    question = "เมื่อมองจากถนนเข้าหาบ้าน ต้องเว้นทางรถเข้าฝั่งไหนคะ"
    assert not first["spec_generated"] and question in first["follow_up_questions"]
    answer, _ = first["follow_up_choices"][question]
    second = await _post_brief_turn(async_client, auth_headers_fixture, project_id,
                                    answer, conversation_id=first["conversation_id"])
    assert second["conversation_id"] == first["conversation_id"]
    assert second["mapping"]["site"]["vehicle_access_side"] == "left"
    assert "vehicle_access_side" not in second["unresolved"] and not second["follow_up_choices"]
    if not second["spec_generated"]:
        assert second["unresolved"] == ["engineer_default_confirmation"]
        second = await _post_brief_turn(async_client, auth_headers_fixture, project_id,
                                        YES_TH, conversation_id=first["conversation_id"])
    assert second["spec_generated"]
    stored = await async_client.get(f"/api/v1/projects/{project_id}/specs/{second['spec_id']}", headers=auth_headers_fixture)
    assert stored.status_code == 200
    selected = stored.json()["spec_json"]["site"]["vehicle_access_side"]
    assert selected["value"] == "left" and selected["source"] == "user"
    run = await async_client.post(f"/api/v1/projects/{project_id}/design-runs", headers=auth_headers_fixture,
                                  json={"spec_id":second["spec_id"]})
    assert run.status_code == 201, run.text
    geometry = run.json()["input_snapshot"]["architecture_geometry"]
    vertices = geometry["ancillary_geometry"]["site_boundary_vertices"]
    access, = [point for v in vertices for point in v["properties"].get("access_points", [])]
    assert (access["requested_side_from_road"], access["x_m"], access["y_m"]) == ("left", 3., 0.)
    from io import BytesIO

    import pymupdf
    from openpyxl import load_workbook


    run_id = run.json()["id"]
    report_export = await async_client.post(f"/api/v1/design-runs/{run_id}/exports/STR-CALC",
                                            headers=auth_headers_fixture)
    assert report_export.status_code == 200, report_export.text
    report_download = await async_client.get(
        f"/api/v1/exports/{report_export.json()['id']}/download", headers=auth_headers_fixture,
    )
    assert report_download.status_code == 200
    with pymupdf.open(stream=report_download.content, filetype="pdf") as report:
        text = "\n".join(page.get_text() for page in report)
        assert report.metadata["subject"] == f"Design run {run_id}"
        assert all(f"REF: {run_id[:8].upper()}" in page.get_text() for page in report)
    assert "Roof Parameter Register" in text and "Reference only" in text
    assert "0.6 kN/m2" in text and "Selected assumption" in text
    plan = await async_client.post(f"/api/v1/design-runs/{run_id}/exports/FLR-PLAN-PDF",
                                   headers=auth_headers_fixture)
    assert plan.status_code == 200, plan.text
    download = await async_client.get(f"/api/v1/exports/{plan.json()['id']}/download", headers=auth_headers_fixture)
    assert download.status_code == 200
    with pymupdf.open(stream=download.content, filetype="pdf") as pages:
        assert len(pages) > 0 and all(page.get_drawings() for page in pages)

    roof = await async_client.post(f"/api/v1/design-runs/{run_id}/exports/A7", headers=auth_headers_fixture)
    assert roof.status_code == 200, roof.text
    roof_download = await async_client.get(
        f"/api/v1/exports/{roof.json()['id']}/download", headers=auth_headers_fixture,
    )
    assert roof_download.status_code == 200
    with pymupdf.open(stream=roof_download.content, filetype="pdf") as document:
        assert f":run-{run_id}:exp-{roof.json()['id']}" in document.metadata["subject"]
        assert all(f"REF: {run_id[:8].upper()}" in page.get_text() for page in document)
        document[0].get_pixmap()

    boq = await async_client.post(f"/api/v1/design-runs/{run_id}/exports/BOQ-CONC", headers=auth_headers_fixture)
    assert boq.status_code == 200, boq.text
    boq_download = await async_client.get(
        f"/api/v1/exports/{boq.json()['id']}/download", headers=auth_headers_fixture,
    )
    assert boq_download.status_code == 200
    workbook = load_workbook(BytesIO(boq_download.content), read_only=True)
    try:
        assert "BOQ-CONC" in workbook.sheetnames
        metadata = {key: value for key, value in workbook["metadata"].iter_rows(min_col=1, max_col=2, values_only=True)
                    if key is not None}
        assert metadata["design_run_id"] == run_id
        priced = json.loads(metadata["boq_truth_payload_json"])
        assert metadata["boq_truth_status"] == ("PASS" if priced else "PRICE_PENDING")
    finally:
        workbook.close()


def _assert_not_fake_lot_correction(body: dict[str, Any]) -> None:
    response_text = str(body.get("response_text", ""))
    forbidden = ("lot dimension status", "needs_data", "ตรวจพบการแก้ไข")
    assert not any(token in response_text for token in forbidden), response_text
    assert body.get("unresolved") is not None
    assert "plot_width" not in body["unresolved"]
    assert "plot_depth" not in body["unresolved"]
    assert _value(body, "site.plot_width_m") == 12.0
    assert _value(body, "site.plot_depth_m") == 16.0
    assert _value(body, "site.lot_dimension_status") == "user_provided"


@pytest.mark.parametrize("brief,ready", [
    (COMPLETE_OWNER_BRIEF, True), (PARTIAL_OWNER_BRIEF, True), (CONFLICTING_OWNER_BRIEF, False),
    ("อยากได้บ้านชั้นเดียว 2 ห้องนอน 1 ห้องน้ำ อยู่ 3 คน จอดรถ 1 คัน ที่ดิน 60 ตารางวา "
     "กว้าง 12 เมตร ลึก 20 เมตร หันหน้าทิศใต้ งบ 1,800,000 บาท หลังคาจั่ว 25 องศา", True),
])
async def test_owner_draft_keeps_review_pending_and_rejects_conflicting_site(
    async_client, auth_headers_fixture, project_factory, brief, ready,
):
    project = await project_factory(name="Owner draft")
    response = await async_client.post(
        f"/api/v1/brief/projects/{project['id']}/turns", headers=auth_headers_fixture,
        json={"input": {"type": "text", "content": brief}, "preliminary": True},
    )
    assert response.status_code == 201, response.text[:500]
    turn = response.json()
    assert turn["spec_generated"] is ready and bool(turn["spec_id"]) is ready
    assert "engineer_default_confirmation" in turn["unresolved"]
    assert _value(turn, "engineering.engineer_ack") is not True
    if ready:
        if brief == PARTIAL_OWNER_BRIEF:
            # Optional dimensions may be estimated. They must stay visible as missing.
            assert {"plot_width", "plot_depth"}.issubset(turn["unresolved"])
            assert turn["follow_up_questions"] and not turn["follow_up_choices"]
            assert _value(turn, "site.plot_width_m") is None
        else:
            assert not turn["follow_up_questions"] and not turn["follow_up_choices"]
            assert "พร้อมคำนวณแบบร่าง" in turn["response_text"]
        saved = await async_client.get(
            f"/api/v1/projects/{project['id']}/specs/{turn['spec_id']}", headers=auth_headers_fixture,
        )
        assert saved.status_code == 200 and saved.json()["status"] == "draft"
    else:
        assert "site_area_consistency" in turn["unresolved"] and turn["follow_up_questions"]


async def test_complete_brief_then_bare_yes_converges_without_fake_lot_correction(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
) -> None:
    project = await project_factory(name="Brief State Yes Contract")

    turn1 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        COMPLETE_OWNER_BRIEF,
    )
    assert turn1["unresolved"] == ["engineer_default_confirmation"], turn1
    assert _value(turn1, "site.lot_dimension_status") == "user_provided"
    assert _value(turn1, "site.plot_width_m") == 12.0
    assert _value(turn1, "site.plot_depth_m") == 16.0

    turn2 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        YES_TH,
        conversation_id=turn1["conversation_id"],
    )

    _assert_not_fake_lot_correction(turn2)
    assert "engineer_default_confirmation" not in turn2["unresolved"], turn2
    assert _value(turn2, "engineering.engineer_ack") is True
    assert _value(turn2, "engineering.engineer_confirmation_status") == "accepted"
    assert turn2["spec_generated"] is True, turn2
    assert turn2["spec_id"], turn2
    spec_response = await async_client.get(
        f"/api/v1/projects/{project['id']}/specs/{turn2['spec_id']}",
        headers=auth_headers_fixture,
    )
    assert spec_response.status_code == 200, spec_response.text[:500]
    assert spec_response.json()["spec_json"]["program"]["layout_variant"] == {
        "value": "wet_core_left", "source": "system_default", "confidence": 0.6,
        "profile_id": "residential-layout-v1", "source_status": "derived_preliminary",
    }


@pytest.mark.parametrize("prior_layout", [
    None,
    {"value": "wet_core_right", "source": "user", "confidence": 0.97},
])
async def test_brief_revision_preserves_layout_and_historical_spec(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
    prior_layout: dict[str, Any] | None,
) -> None:
    project = await project_factory(name="Brief Layout Revision Contract")
    prior_json = {"program": {"floor_count": {"value": 2, "source": "user"}}}
    if prior_layout is not None:
        prior_json["program"]["layout_variant"] = prior_layout
    created = await async_client.post(
        f"/api/v1/projects/{project['id']}/specs",
        json={"spec_json": prior_json, "source_type": "manual"},
        headers=auth_headers_fixture,
    )
    assert created.status_code == 201, created.text[:500]
    prior = created.json()
    turn1 = await _post_brief_turn(
        async_client, auth_headers_fixture, project["id"], COMPLETE_OWNER_BRIEF
    )
    assert turn1["unresolved"] == ["engineer_default_confirmation"]
    assert not turn1["spec_generated"] and turn1["spec_id"] is None
    waiting = await async_client.get(
        f"/api/v1/projects/{project['id']}/specs/{prior['id']}", headers=auth_headers_fixture,
    )
    assert waiting.status_code == 200
    assert waiting.json()["is_latest"] is True
    assert waiting.json()["spec_json"] == prior["spec_json"]
    turn2 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        YES_TH,
        conversation_id=turn1["conversation_id"],
    )
    assert turn2["spec_generated"] is True, turn2
    latest = await async_client.get(
        f"/api/v1/projects/{project['id']}/specs/{turn2['spec_id']}",
        headers=auth_headers_fixture,
    )
    assert latest.status_code == 200, latest.text[:500]
    resolved = latest.json()["spec_json"]["program"]["layout_variant"]
    if prior_layout is not None:
        assert resolved == prior_layout
    else:
        expected = (
            "wet_core_left" if UUID(project["id"]).int % 2 == 0 else "wet_core_right"
        )
        assert resolved["value"] == expected
        assert resolved["profile_id"] == "residential-layout-legacy-v0"
        assert resolved["source_status"] == "derived_preliminary"
        assert resolved["source_ref"] == {"spec_id": prior["id"]}
    historical = await async_client.get(
        f"/api/v1/projects/{project['id']}/specs/{prior['id']}",
        headers=auth_headers_fixture,
    )
    assert historical.status_code == 200, historical.text[:500]
    assert historical.json()["spec_json"] == prior["spec_json"]
    assert historical.json()["is_latest"] is False
    assert latest.json()["version"] == prior["version"] + 1


async def test_complete_brief_then_bare_no_declines_engineer_confirmation_without_loop(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
) -> None:
    project = await project_factory(name="Brief State No Contract")

    turn1 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        COMPLETE_OWNER_BRIEF,
    )
    assert turn1["unresolved"] == ["engineer_default_confirmation"], turn1

    turn2 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        NO_TH,
        conversation_id=turn1["conversation_id"],
    )

    _assert_not_fake_lot_correction(turn2)
    assert "engineer_default_confirmation" not in turn2["unresolved"], turn2
    assert _value(turn2, "engineering.engineer_ack") is False
    assert _value(turn2, "engineering.engineer_confirmation_status") == "declined"


async def test_conflicting_owner_area_is_not_resolved_by_yes(
    async_client: AsyncClient, auth_headers_fixture: dict[str, str], project_factory: Any,
) -> None:
    project = await project_factory(name="Brief conflicting site dimensions")
    first = await _post_brief_turn(async_client, auth_headers_fixture, project["id"], CONFLICTING_OWNER_BRIEF)
    second = await _post_brief_turn(
        async_client, auth_headers_fixture, project["id"], YES_TH, conversation_id=first["conversation_id"],
    )
    for body in (first, second):
        assert "site_area_consistency" in body["unresolved"]
        assert not body["spec_generated"]
        assert _value(body, "site.land_area_sqw") == 50
        assert _value(body, "site.plot_width_m") == 12
        assert _value(body, "site.plot_depth_m") == 16


async def test_bare_yes_with_multiple_unresolved_fields_does_not_guess_target(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
) -> None:
    project = await project_factory(name="Brief Ambiguous Yes Contract")

    turn1 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        PARTIAL_OWNER_BRIEF,
    )
    assert "plot_width" in turn1["unresolved"], turn1
    assert "engineer_default_confirmation" in turn1["unresolved"], turn1

    turn2 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        YES_TH,
        conversation_id=turn1["conversation_id"],
    )

    assert "engineer_default_confirmation" in turn2["unresolved"], turn2
    assert "plot_width" in turn2["unresolved"], turn2
    assert _value(turn2, "engineering.engineer_ack") is not True
    assert _value(turn2, "engineering.engineer_confirmation_status") is None
    assert turn2["spec_generated"] is False, turn2
    assert "หลายข้อมูล" in turn2["response_text"], turn2["response_text"]


@pytest.mark.parametrize(("width", "depth"), [(12, 20), (20, 30)])
async def test_three_storeys_stack_their_stairs_and_name_what_the_frame_lacks(
    async_client, auth_headers_fixture, project_factory, test_session, width: int, depth: int,
) -> None:
    """The stair above starts where the lower one ends. A frame that cannot be solved names the floor."""
    from uuid import UUID

    from sqlalchemy import select

    from app.models.geometry_runtime import StairShaft

    project_id = (await project_factory())["id"]
    text = (f"บ้าน 3 ชั้น 4 ห้องนอน 3 ห้องน้ำ จอดรถ 1 คัน ที่ดินกว้าง {width} เมตร ลึก {depth} เมตร "
            "ถนนทิศใต้ งบ 5 ล้าน อยู่ 5 คน")
    turn = await async_client.post(f"/api/v1/brief/projects/{project_id}/turns", headers=auth_headers_fixture,
                                   json={"input": {"content": text}, "preliminary": True})
    assert turn.status_code == 201, turn.text
    rows = (await test_session.execute(select(StairShaft).where(StairShaft.project_id == UUID(project_id)))).scalars()
    lower, upper = sorted(rows, key=lambda row: row.bottom_floor_number)
    assert (lower.x_m, lower.y_m, lower.width_m, lower.length_m) == (upper.x_m, upper.y_m, upper.width_m, upper.length_m)
    turns = [row.properties["stair_geometry"]["rotation_deg"] for row in (lower, upper)]
    assert (turns[1] - turns[0]) % 360 == 180

    run = await async_client.post(f"/api/v1/projects/{project_id}/design-runs", headers=auth_headers_fixture,
                                  json={"spec_id": turn.json()["spec_id"]})
    if run.status_code != 201:
        detail = run.json()["detail"]
        assert (run.status_code, detail["code"]) == (409, "NEEDS_ENGINEER_INPUT") and "floor" in detail["message"], detail
