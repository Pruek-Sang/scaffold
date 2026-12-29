"""A document batch survives its server. The database is real and one server process is killed."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from app.models.drawing_export import Export, ExportBatch
from app.services import document_jobs, exports
from app.services.exports import DOCUMENT_GENERATORS, ExportService
from tests.test_export_service import _provision_design_run

SERVICE = ExportService()
CODES = ["BOQ-ARCH", "C3", "A3", "FLR-PLAN-DXF", "A-00"]
# A server of its own: it saves two documents and then stays in the third one.
WORKER = """
import asyncio, sys, time, uuid
from types import SimpleNamespace
from app.services import document_jobs, exports

def render(source, code, export_id):
    if code == "A3":
        print("RENDERING", flush=True)
        time.sleep(600)
    return (SimpleNamespace(file_format="pdf", document_name=code), b"%PDF" + b"0" * 200,
            {"document_code": code, "document_name": code})

exports._render_export = render
asyncio.run(document_jobs.run("export", uuid.UUID(sys.argv[1])))
"""


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """The run brings its own user."""


@pytest.fixture
async def batch(test_session, test_engine, monkeypatch):
    """Ask for a few documents of a real run. Rendering is a stand-in, storage is not."""
    from app.core import database

    monkeypatch.setattr(database, "_engine", test_engine)
    rendered: list[str] = []

    def render(source, code, _export_id):
        rendered.append(code)
        if code == "A-00":
            rendered.append(",".join(name for name, _ in source.drawing_index_files))
        return (SimpleNamespace(file_format="pdf", document_name=code), b"%PDF" + b"0" * 200,
                {"document_code": code, "document_name": code})

    monkeypatch.setattr(exports, "_render_export", render)
    run_id = await _provision_design_run(test_session)
    await test_session.commit()
    # Recovery looks at every batch, so batches that other tests left behind would be made here.
    await test_session.execute(text("DELETE FROM bim.export_batches"))
    batch_id, claimed = await SERVICE.claim_batch(test_session, run_id, CODES)
    assert claimed
    return SimpleNamespace(run=run_id, id=batch_id, rendered=rendered)


async def _state(session, batch) -> tuple[str, list[str], list[str]]:
    row = await session.get(ExportBatch, batch.run, populate_existing=True)
    await session.rollback()
    return row.status, row.pending_codes, row.failed_codes


async def _files(session, batch) -> Counter:
    codes = await session.scalars(select(Export.export_metadata["document_code"].astext).where(
        Export.design_run_id == batch.run))
    found = Counter(codes)
    await session.rollback()
    return found


async def _worker_stopped(session, batch) -> None:
    await session.execute(text(
        "UPDATE bim.export_batches SET expires_at = now() - interval '1 second' WHERE batch_id = :id"),
        {"id": batch.id})
    await session.commit()


async def _jobs_end() -> None:
    async with asyncio.timeout(60):
        while document_jobs._tasks:
            await asyncio.sleep(0.05)


@pytest.mark.asyncio
async def test_another_server_finishes_after_a_kill_without_a_reader(batch, test_session):
    backend = Path(__file__).resolve().parents[1]
    # The child runs in a pipe on every platform, so the test waits in a thread.
    child = subprocess.Popen(
        [sys.executable, "-c", WORKER, str(batch.id)], cwd=backend, stdout=subprocess.PIPE, text=True,
        env={**os.environ, "PYTHONPATH": str(backend)})
    try:
        async with asyncio.timeout(90):
            seen = await asyncio.to_thread(child.stdout.readline)
        assert seen.strip() == "RENDERING", seen
        assert await _state(test_session, batch) == ("processing", ["A3", "FLR-PLAN-DXF", "A-00"], [])
        # Nobody can take the batch from a living server.
        assert await SERVICE.open_batch(test_session, batch.id) is None
        assert await document_jobs.recover()
        assert batch.rendered == []
    finally:
        child.kill()
        child.wait()
        child.stdout.close()
    await _worker_stopped(test_session, batch)
    # The next server starts. No reader asks for anything.
    assert not await document_jobs.recover()
    await _jobs_end()
    assert await _state(test_session, batch) == ("completed", [], [])
    assert await _files(test_session, batch) == Counter(CODES)
    # Finished files were kept, and the index names them too.
    assert batch.rendered == ["A3", "FLR-PLAN-DXF", "A-00", "BOQ-ARCH,C3,A3,FLR-PLAN-DXF,A-00"]


@pytest.mark.asyncio
async def test_two_workers_and_repeated_requests_make_each_file_once(batch, test_session):
    again = await asyncio.gather(*(_claim(batch, codes) for codes in (["C3"], ["A3", "A7"], CODES)))
    assert again == [(batch.id, False)] * 3
    await asyncio.gather(*(document_jobs.run("export", batch.id) for _ in range(4)))
    assert await _files(test_session, batch) == Counter([*CODES, "A7"])
    assert (await _state(test_session, batch))[0] == "completed"
    # A repeated job request after the end does nothing.
    await document_jobs.run("export", batch.id)
    assert await _files(test_session, batch) == Counter([*CODES, "A7"])


async def _claim(batch, codes):
    from app.core import database

    async with database._get_session_factory()() as session:
        return await SERVICE.claim_batch(session, batch.run, codes)


@pytest.mark.asyncio
async def test_a_worker_that_lost_its_batch_saves_nothing(batch, test_session, monkeypatch):
    render, loop = exports._render_export, asyncio.get_running_loop()

    async def taken_over():
        await _worker_stopped(test_session, batch)
        assert await SERVICE.open_batch(test_session, batch.id) is not None

    def slow(source, code, export_id):
        # The CPU was off for longer than the claim, and another server continued.
        asyncio.run_coroutine_threadsafe(taken_over(), loop).result(20)
        return render(source, code, export_id)

    monkeypatch.setattr(exports, "_render_export", slow)
    await document_jobs.run("export", batch.id)
    assert batch.rendered == ["BOQ-ARCH"]
    assert await _files(test_session, batch) == Counter()
    assert await _state(test_session, batch) == ("processing", CODES, [])


@pytest.mark.asyncio
async def test_a_document_that_stops_the_server_three_times_fails_with_a_reason(batch, test_session):
    for _ in range(3):
        assert await SERVICE.open_batch(test_session, batch.id) is not None
        assert (await SERVICE.batch_status(test_session, batch.run, batch.id))["status"] == "processing"
        await _worker_stopped(test_session, batch)
    waiting = await SERVICE.batch_status(test_session, batch.run, batch.id)
    assert (waiting["status"], waiting["needs_worker"]) == ("processing", True)
    await document_jobs.run("export", batch.id)
    ended = await SERVICE.batch_status(test_session, batch.run, batch.id)
    assert (ended["status"], ended["failed_codes"], ended["needs_worker"]) == ("failed", ["BOQ-ARCH"], False)
    assert ended["reason"] == exports._STOPPED
    # The other documents were still made.
    assert await _files(test_session, batch) == Counter(CODES[1:])


@pytest.mark.asyncio
async def test_a_batch_that_never_gets_further_ends(batch, test_session):
    for _ in range(4):
        assert await SERVICE.open_batch(test_session, batch.id) is not None
        await _worker_stopped(test_session, batch)
    assert await SERVICE.open_batch(test_session, batch.id) is None
    ended = await SERVICE.batch_status(test_session, batch.run, batch.id)
    assert (ended["status"], ended["failed_codes"]) == ("failed", CODES)
    assert ended["reason"] == exports._STOPPED
    await document_jobs.recover()
    await _jobs_end()
    assert batch.rendered == [] and await _files(test_session, batch) == Counter()


@pytest.mark.asyncio
async def test_a_long_batch_moves_to_a_new_request_between_documents(batch, test_session):
    await document_jobs.run("export", batch.id, seconds=0)
    # The first request made one document, and the rest went on by itself.
    assert batch.rendered[0] == "BOQ-ARCH"
    await _jobs_end()
    assert await _state(test_session, batch) == ("completed", [], [])
    assert await _files(test_session, batch) == Counter(CODES)


@pytest.mark.asyncio
async def test_a_failure_reaches_the_reader(batch, test_session, monkeypatch):
    render = exports._render_export

    def broken(source, code, export_id):
        if code == "A3":
            raise RuntimeError("no door schedule source")
        return render(source, code, export_id)

    monkeypatch.setattr(exports, "_render_export", broken)
    await document_jobs.run("export", batch.id)
    ended = await SERVICE.batch_status(test_session, batch.run, batch.id)
    assert (ended["status"], ended["failed_codes"]) == ("failed", ["A3"])
    assert ended["reason"] == "A3: no door schedule source"
    # Asking again makes only that document, and issued files stay as they are.
    monkeypatch.setattr(exports, "_render_export", render)
    before = set(await test_session.scalars(select(Export.id).where(Export.design_run_id == batch.run)))
    await test_session.rollback()
    next_id, claimed = await SERVICE.claim_batch(test_session, batch.run, ["A3"])
    assert claimed and next_id != batch.id
    await document_jobs.run("export", next_id)
    after = set(await test_session.scalars(select(Export.id).where(Export.design_run_id == batch.run)))
    assert before < after and len(after - before) == 1


@pytest.mark.asyncio
async def test_a_stopped_batch_of_an_older_server_starts_again(batch, test_session):
    await test_session.execute(text(
        "UPDATE bim.export_batches SET pending_codes = '[]' WHERE batch_id = :id"), {"id": batch.id})
    await test_session.commit()
    await _worker_stopped(test_session, batch)
    assert (await SERVICE.batch_status(test_session, batch.run, batch.id))["status"] == "expired"
    next_id, claimed = await SERVICE.claim_batch(test_session, batch.run)
    assert claimed and next_id != batch.id
    assert set((await _state(test_session, batch))[1]) == set(DOCUMENT_GENERATORS)


async def _make_all(session, batch) -> object:
    batch_id, claimed = await SERVICE.claim_batch(session, batch.run)
    await document_jobs.run("export", batch_id)
    return batch_id, claimed


async def _gate(session, batch) -> list[str]:
    from app.services import layout_gates

    found = await layout_gates._CHECKERS["DOCUMENTS"](session, SimpleNamespace(run=SimpleNamespace(id=batch.run)))
    await session.rollback()
    return found


@pytest.mark.asyncio
async def test_an_earlier_file_never_passes_the_document_gate(batch, test_session, monkeypatch):
    await _make_all(test_session, batch)
    assert await _gate(test_session, batch) == []
    render = exports._render_export

    def broken(source, code, export_id):
        if code == "A3":
            raise RuntimeError("no door schedule source")
        return render(source, code, export_id)

    # The newest A3 failed. The run still has the earlier file.
    monkeypatch.setattr(exports, "_render_export", broken)
    await _make_all(test_session, batch)
    assert (await _files(test_session, batch))["A3"] == 1
    assert await _gate(test_session, batch) == ["A3 was not issued"]
    # A batch of one document says nothing about the others, whose files are older than it.
    monkeypatch.setattr(exports, "_render_export", render)
    one, claimed = await SERVICE.claim_batch(test_session, batch.run, ["A3"])
    assert claimed
    await document_jobs.run("export", one)
    found = await _gate(test_session, batch)
    assert "A3 was not issued" not in found and "C3 was not issued" in found


@pytest.mark.asyncio
@pytest.mark.parametrize("broken_code", [None, "A3"], ids=["issued", "failed"])
async def test_a_reader_cannot_replace_the_batch_under_review(broken_code, batch, test_session, monkeypatch):
    from app.models.layout_draft import LayoutDraft
    from app.models.run_results import DesignRun

    render = exports._render_export

    def partly(source, code, export_id):
        if code == broken_code:
            raise RuntimeError("no door schedule source")
        return render(source, code, export_id)

    run = await test_session.get(DesignRun, batch.run)
    draft = LayoutDraft(
        project_id=run.project_id, source_spec_id=run.spec_id, spec_id=run.spec_id, source_run_id=batch.run,
        design_run_id=batch.run, draft_id=uuid.uuid4(), source_fingerprint="0" * 64, source_state_sha256="0" * 64,
        geometry={}, status="checking", lease_expires_at=datetime.now(UTC) + timedelta(minutes=5))
    test_session.add(draft)
    await test_session.commit()
    monkeypatch.setattr(exports, "_render_export", partly)
    reviewed, _ = await _make_all(test_session, batch)
    expected = [f"{broken_code} was not issued"] if broken_code else []
    monkeypatch.setattr(exports, "_render_export", render)
    for codes in (["A3"], None):
        assert await SERVICE.claim_batch(test_session, batch.run, codes) == (reviewed, False)
        assert await _gate(test_session, batch) == expected
    # After the check a reader may make the document again.
    draft.status = "held"
    await test_session.commit()
    again, claimed = await SERVICE.claim_batch(test_session, batch.run, ["A3"])
    assert claimed and again != reviewed
