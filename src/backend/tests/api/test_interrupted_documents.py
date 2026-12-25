"""A server that stops while it writes documents must not leave the reader waiting."""

import asyncio

import pytest
from sqlalchemy import text

from tests.api.test_layout_promotion import house  # noqa: F401 - the calculated MUJI house


@pytest.mark.asyncio
async def test_a_stopped_draft_says_so_and_can_be_finished(house, monkeypatch, test_session):  # noqa: F811
    from app.services import layout_drafts

    body, before = await house.draft(), await house.active()

    async def killed(*_args):
        """The server died before it wrote anything."""

    with monkeypatch.context() as patch:
        patch.setattr(layout_drafts, "finish_draft", killed)
        started = await house.commit(body)
    assert started.status_code == 201 and started.json()["promotion"]["status"] == "checking", started.text
    path = f"{house.base}/specs/{started.json()['spec_id']}/layout-promotion"
    # A live claim is never taken away.
    assert (await house.call("GET", path)).json()["status"] == "checking"
    drafts = f"{house.base}/specs/layout-drafts"
    assert [row["status"] for row in (await house.call("GET", drafts)).json()] == ["checking"]
    await test_session.execute(text(
        "UPDATE bim.layout_drafts SET lease_expires_at = now() - interval '1 second' "
        "WHERE spec_id = CAST(:spec AS uuid)"), {"spec": started.json()["spec_id"]})
    await test_session.commit()
    # The list says so before anyone reads the promotion.
    assert [(row["status"], row["gate_status"]) for row in (await house.call("GET", drafts)).json()] == [
        ("held", "GATE_FAILED")]
    state = (await house.call("GET", path)).json()
    assert (state["status"], state["gate_status"]) == ("held", "GATE_FAILED"), state
    assert [row["code"] for row in state["gates"]] == ["INTERRUPTED"]
    assert await house.active() == before
    finished = await house.commit(body)
    assert finished.status_code == 201 and finished.json()["spec_id"] == started.json()["spec_id"], finished.text
    assert finished.json()["promotion"]["status"] in {"checking", "promoted"}
    assert (await house.call("GET", path)).json()["status"] == "promoted"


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
