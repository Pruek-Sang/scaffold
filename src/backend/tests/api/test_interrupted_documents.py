"""A server that stops while it writes documents must not leave the reader waiting."""

import asyncio
from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import text

from tests.api.test_layout_promotion import _raise, house  # noqa: F401 - the calculated MUJI house

SEVEN = [f"Sheet VIEW-{number} waits for source data" for number in range(1, 8)]


@pytest.mark.asyncio
@pytest.mark.parametrize("reader", [False, True], ids=["no-reader", "reader"])
async def test_a_stopped_check_continues_by_itself(reader, house, monkeypatch, test_session):  # noqa: F811
    from app.services import document_jobs, layout_drafts

    body, before = await house.draft(), await house.active()

    async def killed(*_args, **_kwargs):
        """The server died before it wrote anything."""

    async def lease(seconds):
        await test_session.execute(text(
            "UPDATE bim.layout_drafts SET lease_expires_at = now() + make_interval(secs => :seconds) "
            "WHERE spec_id = CAST(:spec AS uuid)"), {"spec": started.json()["spec_id"], "seconds": seconds})
        await test_session.commit()

    with monkeypatch.context() as patch:
        patch.setattr(layout_drafts, "finish_draft", killed)
        started = await house.commit(body)
    assert started.status_code == 201 and started.json()["promotion"]["status"] == "checking", started.text
    path = f"{house.base}/specs/{started.json()['spec_id']}/layout-promotion"
    drafts = f"{house.base}/specs/layout-drafts"
    # A live claim is never taken away.
    await lease(300)
    assert (await house.call("GET", path)).json()["status"] == "checking"
    assert await document_jobs.recover()
    await lease(-1)
    # The calculation is stored, so nobody has to start again.
    assert [row["status"] for row in (await house.call("GET", drafts)).json()] == ["checking"]
    assert await house.active() == before
    if reader:
        # The answer is the present state. The work goes on behind it.
        assert (await house.call("GET", path)).json()["status"] == "checking"
    else:
        await document_jobs.recover()
        async with asyncio.timeout(600):
            while document_jobs._tasks:
                await asyncio.sleep(0.2)
    state = (await house.call("GET", path)).json()
    assert (state["status"], state["design_run_id"]) == ("promoted", started.json()["design_run_id"]), state
    assert await house.revisions() == {1: (house.spec_id, False), 2: (started.json()["spec_id"], True)}


@pytest.mark.asyncio
async def test_a_check_that_always_stops_the_server_is_held(house, monkeypatch):  # noqa: F811
    """The documents are stand-ins. Each worker dies in the check, after its batch has ended."""
    from app.services import document_jobs, layout_drafts
    from app.services.exports import MAX_BATCH_ATTEMPTS

    body, before, checks = await house.draft(), await house.active(), []

    async def issued(*_args, **_kwargs):
        return True

    async def dies(*_args, **_kwargs):
        checks.append(1)
        raise asyncio.CancelledError

    async def count(*_args):
        return len(checks) + 1

    monkeypatch.setattr(layout_drafts, "_issue_documents", issued)
    monkeypatch.setattr(layout_drafts, "_count_check", count)
    monkeypatch.setattr(layout_drafts, "promote", dies)
    monkeypatch.setattr(layout_drafts, "LEASE", timedelta(seconds=-1))
    finish = layout_drafts.finish_draft

    async def one_server(*args, **kwargs):
        try:
            return await finish(*args, **kwargs)
        except asyncio.CancelledError:
            return False

    monkeypatch.setattr(layout_drafts, "finish_draft", one_server)
    started = await house.commit(body)
    assert started.status_code == 201, started.text
    for _ in range(MAX_BATCH_ATTEMPTS + 1):
        await document_jobs.recover()
        async with asyncio.timeout(60):
            while document_jobs._tasks:
                await asyncio.sleep(0.05)
    path = f"{house.base}/specs/{started.json()['spec_id']}/layout-promotion"
    state = (await house.call("GET", path)).json()
    assert (state["status"], [row["code"] for row in state["gates"]]) == ("held", ["INTERRUPTED"]), state
    assert len(checks) == MAX_BATCH_ATTEMPTS
    assert await house.active() == before


@pytest.mark.asyncio
async def test_a_new_attempt_never_describes_the_run_before_it(house, monkeypatch, test_session):  # noqa: F811
    """The documents and the review are stand-ins. The API, the calculation and the stored draft are real."""
    from app.api import specs
    from app.core.config import settings
    from app.services import layout_drafts
    from app.services.calculators import orchestrator
    from app.services.exports import ExportService
    from app.services.layout_gates import REQUIRED_GATES, gate

    body, before = await house.draft(), await house.active()
    calculate, finish, reviewed = orchestrator.calculate_house, layout_drafts.finish_draft, []
    seen, spec, normal = [], None, layout_drafts.LEASE

    async def no_documents(*_args, **_kwargs):
        """The sheets are not under test here."""

    def stand_in(patch):
        async def seven_open_sheets(_db, _context):
            rows = [gate(code, []) for code in REQUIRED_GATES]
            next(row for row in rows if row["code"] == "DRAWINGS").update(
                status="OPEN", problems=SEVEN, inherited=False)
            # Only development accepts a gap without the proof that its source run had it too.
            patch.setattr(settings, "ENVIRONMENT", "production")
            return rows

        patch.setattr(ExportService, "generate_all", no_documents)
        patch.setattr(layout_drafts, "evaluate_gates", seven_open_sheets)

    async def killed(*args):
        """The server died before it wrote anything."""
        reviewed.append(args)

    async def no_worker(*_args):
        """Keep a stopped check as it is, so each attempt can be read."""
        return False

    monkeypatch.setattr(layout_drafts, "waits_for_worker", no_worker)

    async def stored():
        """What the promotion says, and what the list of drafts offers to open."""
        state = (await house.call("GET", f"{house.base}/specs/{spec}/layout-promotion")).json()
        listed, = (await house.call("GET", house.base + "/specs/layout-drafts")).json()
        assert (listed["status"], listed["design_run_id"]) == (state["status"], state["design_run_id"])
        return (state["status"], state["gate_status"], state["design_run_id"],
                [(row["code"], row["problems"]) for row in state["gates"] if row["status"] != "PASS"])

    async def commit(**calculation):
        with monkeypatch.context() as patch:
            if calculation:
                patch.setattr(*calculation.get("at", (orchestrator, "calculate_house")), calculation["by"])
                patch.setattr(layout_drafts, "finish_draft", killed)
            stand_in(patch)
            response = await house.commit(body)
        assert response.status_code == 201, response.text
        return response.json()

    async def row():
        """The draft and its lease. Time passing never changes the stored lease, only a new owner does."""
        return (await test_session.execute(text(
            "SELECT id, lease_expires_at FROM bim.layout_drafts WHERE spec_id = CAST(:spec AS uuid)"),
            {"spec": spec})).one()

    def lease(duration):
        monkeypatch.setattr(layout_drafts, "LEASE", duration)

    first = await commit()
    spec, run = first["spec_id"], first["design_run_id"]
    assert await stored() == ("held", "GATE_INCOMPLETE", run, [("DRAWINGS", SEVEN)])

    # The same request calculates again and fails. Its result says nothing about the first run.
    async def fails(*_args, **_kwargs):
        seen.append(await stored())
        await _raise()

    second = await commit(by=fails)
    assert seen == [("calculating", None, None, [])]
    assert (second["spec_id"], second["run_status"]) == (spec, "failed") and second["design_run_id"] != run
    status, gates, owner, problems = await stored()
    assert (status, gates, owner, [code for code, _ in problems]) == ("held", "GATE_FAILED", None, ["CALCULATION"])
    # The first run still opens as the draft it was, and the active design never moved.
    canvas = await house.call("GET", house.base + "/canvas-data", params={"run_id": run})
    assert canvas.status_code == 200 and canvas.json()["run_id"] == run, canvas.text[:300]
    history = (await house.call("GET", house.base + "/run-history")).json()["runs"]
    assert {row["id"]: (row["status"], row["draft_status"]) for row in history}[run] == ("completed", "held")
    assert await house.active() == before

    # A reader finds this attempt past its lease, but its server is only slow and still finishes.
    async def slow(*args, **kwargs):
        lease(normal)
        seen.append(await stored())
        return await calculate(*args, **kwargs)

    lease(timedelta(seconds=-1))
    third = await commit(by=slow)
    status, gates, owner, problems = seen[-1]
    assert (status, gates, owner, [code for code, _ in problems]) == ("held", "GATE_FAILED", None, ["INTERRUPTED"])
    newest = third["design_run_id"]
    assert third["run_status"] == "completed" and newest not in {run, second["design_run_id"]}
    checking = ("checking", None, newest, [])
    assert await stored() == checking

    assert reviewed == [((await row()).id, UUID(newest))]

    # The calculation has ended, so it cannot end again, not even with the present lease.
    key, present = await row()
    late = [gate("CALCULATION", ["late"])]
    assert not await layout_drafts.hold(test_session, key, late, lease=present)
    assert not await layout_drafts.start_checking(test_session, key, UUID(run), lease=present)
    assert await stored() == checking

    # The review of the newest run is stored with that run.
    with monkeypatch.context() as patch:
        stand_in(patch)
        await finish(key, UUID(run))
        assert await stored() == checking
        await finish(key, UUID(newest))
    assert await stored() == ("held", "GATE_INCOMPLETE", newest, [("DRAWINGS", SEVEN)])

    # Attempt A outlives its lease and B claims the draft. A then reports a result, or a failure.
    for outcome in ((UUID(run), None), (None, "late")):
        owners = []

        async def overtaken(_db, draft_row_id, *_args):
            owners.append((await row()).lease_expires_at)
            lease(normal)
            owners.append(await layout_drafts.claim(test_session, draft_row_id))
            return outcome

        lease(timedelta(seconds=-1))
        answer = await commit(by=overtaken, at=(specs, "_calculate_draft"))
        old, new = owners
        assert new is not None and new > old
        # The draft still belongs to B, and the answer to A names no run or error of A.
        assert await stored() == ("calculating", None, None, [])
        assert (answer["design_run_id"], answer["run_status"], answer["run_error"]) == (None, "not_created", None)
        assert answer["promotion"]["status"] == "calculating" and len(reviewed) == 1
        assert await layout_drafts.claim(test_session, key) is None
        # B ends its own attempt. A stays without a claim on the held draft too.
        assert await layout_drafts.hold(test_session, key, [gate("CALCULATION", ["own"])], lease=new)
        assert not await layout_drafts.hold(test_session, key, late, lease=old)
        assert not await layout_drafts.start_checking(test_session, key, UUID(run), lease=old)
        assert await stored() == ("held", "GATE_FAILED", None, [("CALCULATION", ["own"])])
    assert await house.active() == before


@pytest.mark.asyncio
async def test_a_living_server_keeps_both_claims(house, monkeypatch, test_session):  # noqa: F811
    from app.services import worker_lease
    from app.services.exports import ExportService

    body, left = await house.draft(), []

    async def slow(self, db, run_id, **_kwargs):
        run = {"run": str(run_id)}
        for table, column in (("layout_drafts", "lease_expires_at"), ("export_batches", "expires_at")):
            await test_session.execute(text(
                f"UPDATE bim.{table} SET {column} = now() + interval '5 seconds' "
                "WHERE design_run_id = CAST(:run AS uuid)"), run)
        await test_session.commit()
        await asyncio.sleep(1.5)
        for table, column in (("layout_drafts", "lease_expires_at"), ("export_batches", "expires_at")):
            left.append(await test_session.scalar(text(
                f"SELECT extract(epoch FROM {column} - now()) FROM bim.{table} "
                "WHERE design_run_id = CAST(:run AS uuid)"), run))
        await test_session.rollback()
        raise RuntimeError("Stop after the claims were read")

    monkeypatch.setattr(worker_lease, "RENEW_SECONDS", 0.2)
    monkeypatch.setattr(ExportService, "_render_batch", slow)
    response = await house.commit(body)
    assert response.status_code == 201, response.text
    assert len(left) == 2 and all(seconds > 60 for seconds in left), left
