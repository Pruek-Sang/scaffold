"""A completed design run brings its own documents, without a request for them."""

from __future__ import annotations

import asyncio
import uuid
from collections import Counter
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, text

from app.models.drawing_export import Export, ExportBatch
from app.services import document_jobs, exports
from app.services.exports import DOCUMENT_GENERATORS, ExportService
from tests.test_export_service import _provision_design_run

SERVICE = ExportService()


@pytest.fixture
def rendered(test_engine, monkeypatch):
    """Rendering is a stand-in except for the stair sheets. The database and the queue are not."""
    from app.core import database

    monkeypatch.setattr(database, "_engine", test_engine)
    render, made = exports._render_export, []

    def stand_in(source, code, export_id):
        made.append(code)
        if code == "A-11" and (source.spec_json or {}).get("architecture_geometry"):
            return render(source, code, export_id)
        return (SimpleNamespace(file_format="pdf", document_name=code), b"%PDF" + b"0" * 200,
                {"document_code": code, "document_name": code})

    monkeypatch.setattr(exports, "_render_export", stand_in)
    return made


async def _batches(session, run_id) -> int:
    count = await session.scalar(select(func.count()).select_from(ExportBatch).where(
        ExportBatch.design_run_id == run_id))
    await session.rollback()
    return count


@pytest.mark.asyncio
@pytest.mark.usefixtures("rendered")
async def test_documents_are_queued_with_the_run_or_not_at_all(test_session):
    run_id = await _provision_design_run(test_session)
    await test_session.commit()
    await SERVICE.queue_documents(test_session, run_id)
    await test_session.rollback()
    assert await _batches(test_session, run_id) == 0
    await SERVICE.queue_documents(test_session, run_id)
    await SERVICE.queue_documents(test_session, run_id)
    await test_session.commit()
    assert await _batches(test_session, run_id) == 1
    waiting = await SERVICE.current_batch(test_session, run_id)
    assert (waiting["status"], waiting["document_count"]) == ("processing", len(DOCUMENT_GENERATORS))
    # The page asks for everything while the server already works on it.
    batch_id, claimed = await SERVICE.claim_batch(test_session, run_id)
    assert (str(batch_id), claimed) == (str(waiting["batch_id"]), False)


@pytest.mark.asyncio
async def test_a_server_that_stops_after_the_commit_loses_no_document(rendered, test_session):
    run_id = await _provision_design_run(test_session)
    await test_session.commit()
    await test_session.execute(text("DELETE FROM bim.export_batches"))
    await test_session.execute(text("DELETE FROM bim.layout_drafts"))
    await SERVICE.queue_documents(test_session, run_id)
    await test_session.commit()
    # Nobody started the work, and the time of its first worker ends.
    await test_session.execute(text(
        "UPDATE bim.export_batches SET expires_at = now() - interval '1 second' WHERE design_run_id = :id"),
        {"id": run_id})
    await test_session.commit()
    await document_jobs.recover()
    async with asyncio.timeout(60):
        while document_jobs._tasks:
            await asyncio.sleep(0.05)
    assert Counter(rendered) == Counter(DOCUMENT_GENERATORS.keys())
    assert (await SERVICE.current_batch(test_session, run_id))["status"] == "completed"


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_one_hip_confirmation_without_stair_input_issues_the_stair_sheets(
    rendered, async_client, auth_headers_fixture, project_factory, test_session, monkeypatch,
):
    from app.core.config import settings
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles
    from tests.integration.test_phase28h_design_run_roundtrip import _run_design

    reference = {"archetype_id": "SC-2F-HIP", "catalog_version": "1.0.1"}
    project = await project_factory(name="HIP without stair input")
    answer = await async_client.post(f"/api/v1/brief/projects/{project['id']}/turns", headers=auth_headers_fixture,
                                     json={
        "input": {"content": "2 floor house 4 bedrooms 3 bathrooms land 88 sq.wah width 16 m depth 22 m facing south "
                             "north aligns with front budget 5 million 6 people parking 2 cars architecture electrical "
                             "sanitary structural BOQ"},
        "configuration": {"fields": {"program.parking_count": 2}},
        "reference": reference,
        "pilot_layout": {**reference, "area_policy": "measured_preliminary", "mirror_x": False},
        "preliminary": True,
    })
    assert answer.status_code == 201, answer.text[:1600]
    await seed_standard_profiles(test_session)
    monkeypatch.setattr(settings, "AUTO_ISSUE_DOCUMENTS", True)
    run, _results, _boq = await _run_design(
        async_client, auth_headers_fixture, project["id"], answer.json()["spec_id"])
    assert run["input_snapshot"]["entry_stair"]["ground_source"] == "assumed_ground"
    assert run["input_snapshot"]["eave_board_rule"] == "roof_design/1"
    # No request named a document. Each one was made once.
    assert Counter(rendered) == Counter(DOCUMENT_GENERATORS.keys())
    listed = await async_client.get(f"/api/v1/design-runs/{run['id']}/exports/batches", headers=auth_headers_fixture)
    assert listed.status_code == 200, listed.text
    (batch,) = listed.json()
    assert (batch["status"], batch["failed_codes"], batch["document_count"]) == (
        "completed", [], len(DOCUMENT_GENERATORS))
    metadata = await test_session.scalar(select(Export.export_metadata).where(
        Export.design_run_id == uuid.UUID(run["id"]), Export.export_metadata["document_code"].astext == "A-11"))
    (stair,) = metadata["stair_details"]
    shaft = run["input_snapshot"]["architecture_geometry"]["ancillary_geometry"]["stair_shafts"][0]
    assert stair["shaft_id"] == shaft["id"] and stair["page"] >= 1
    assert (await async_client.get(f"/api/v1/design-runs/{run['id']}/exports/batches")).status_code == 401
