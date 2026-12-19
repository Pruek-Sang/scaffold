"""Verify retries through ASGI, with independent PostgreSQL sessions per request."""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import design_runs
from app.models.bim_core import Message, ProjectSpec
from app.models.run_results import DesignRun

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("auto_apply_migrations")]


async def test_two_tabs_timeout_and_explicit_new_run(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
    test_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = await project_factory(name="RF01 run intent")
    project_id = UUID(project["id"])
    spec = ProjectSpec(project_id=project_id, version=3, spec_json={})
    test_session.add(spec)
    await test_session.commit()
    await test_session.refresh(spec)
    path = f"/api/v1/projects/{project_id}/design-runs"
    intent = {"spec_id": str(spec.id), "request_id": str(uuid4())}
    pending = asyncio.Event()
    resume = asyncio.Event()
    executed: list[UUID] = []

    async def calculate(db: AsyncSession, run_id: UUID) -> DesignRun:
        # Pause only calculation. Authentication, locks and both commits are real.
        executed.append(run_id)
        row = await db.get(DesignRun, run_id)
        assert row and row.status == "pending"
        pending.set()
        await asyncio.wait_for(resume.wait(), timeout=20)
        row.status = "completed"
        await db.commit()
        await db.refresh(row)
        return row

    monkeypatch.setattr(design_runs, "execute_design_run", calculate)
    first = asyncio.create_task(
        async_client.post(path, headers=auth_headers_fixture, json=intent)
    )
    try:
        await asyncio.wait_for(pending.wait(), timeout=15)
        racing = await async_client.post(
            path, headers=auth_headers_fixture, json=intent
        )
        assert racing.status_code == 409, racing.text
        assert racing.json()["detail"]["code"] == "RUN_IN_PROGRESS"
    finally:
        resume.set()
        response = await first
        assert response.status_code == 201, response.text
    # Treat the first response as lost. Replay must not enter calculate().
    retry = await async_client.post(path, headers=auth_headers_fixture, json=intent)
    assert retry.status_code == 201 and retry.json()["id"] == response.json()["id"]
    count = select(func.count(DesignRun.id)).where(DesignRun.project_id == project_id)
    assert len(executed) == await test_session.scalar(count) == 1
    expired = await async_client.post(
        path, headers={"Authorization": "Bearer expired"}, json=intent
    )
    assert expired.status_code == 401
    other = await project_factory(name="RF01 different project")
    wrong = await async_client.post(
        f"/api/v1/projects/{other['id']}/design-runs",
        headers=auth_headers_fixture,
        json=intent,
    )
    assert wrong.status_code == 404
    new = await async_client.post(
        path,
        headers=auth_headers_fixture,
        json={**intent, "request_id": retry.json()["id"]},
    )
    assert new.status_code == 201 and new.json()["id"] != retry.json()["id"]
    assert len(executed) == await test_session.scalar(count) == 2


async def test_two_tabs_cannot_append_to_one_brief_head(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
    test_session: AsyncSession,
) -> None:
    project = await project_factory(name="RF01 conversation race")
    path = f"/api/v1/brief/projects/{project['id']}/turns"
    opener = await async_client.post(
        path,
        headers=auth_headers_fixture,
        json={
            "input": {"content": "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah"}
        },
    )
    assert opener.status_code == 201, opener.text
    original = opener.json()
    payload = {
        "conversation_id": original["conversation_id"],
        "previous_assistant_id": original["assistant_message_id"],
    }
    responses = await asyncio.gather(
        *(
            async_client.post(
                path,
                headers=auth_headers_fixture,
                json={**payload, "input": {"content": text}},
            )
            for text in ("ใช่", "ใช่")
        )
    )
    assert sorted(r.status_code for r in responses) == [201, 409], [
        r.text[:200] for r in responses
    ]
    conflict = next(r for r in responses if r.status_code == 409)
    assert conflict.json()["detail"]["code"] == "STALE_BRIEF"
    assert (
        await test_session.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == UUID(original["conversation_id"]),
                Message.role == "user",
            )
        )
        == 2
    )


async def test_public_book_sql_round_trip_isolated_in_rollback(test_session: AsyncSession) -> None:
    from datetime import date
    from decimal import Decimal
    from sqlalchemy import update
    from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem
    from app.services.calculators.public_price_reference import BOOK_ID, _edition, public_rates, resolve_public_snapshot

    # The API normally sees the bundled copy in a clean CI database. Use a transaction
    # on the same schema to exercise the SQL join and JSONB/NUMERIC conversions as well.
    bind = test_session.get_bind().engine.url
    assert bind.host in {"127.0.0.1", "localhost"} and bind.database in {"scaffold_ci", "scaffold_test"}
    expected = _edition()
    if await test_session.get(PriceBook, BOOK_ID) is None:
        book = PriceBook(id=BOOK_ID, name="FY2570 reference readback", version=expected["version"],
                         effective_from=date.fromisoformat(expected["effective_from"]), is_active=False)
        test_session.add(book)
        for code, row in expected["items"].items():
            rate = row["rate"]
            entry = CatalogEntry(code=code, kind="preliminary", name=row["name_th"], data={},
                                 discipline="architecture", unit=rate["unit"], is_active=False)
            test_session.add(PriceBookItem(price_book=book, catalog_entry=entry, source_meta=row,
                                           unit_price=Decimal(str(rate["unit_price_thb"])), currency="THB"))
        await test_session.flush()
    saved = await resolve_public_snapshot(test_session)
    assert saved["origin"] == "database" and len(saved["rates"]) == len(expected["items"])
    assert saved["rates"]["TH70-ALRO-16"] == 1966.50
    assert saved["rates"]["TH70-RMUTT-PU"] == 1000

    frozen = public_rates(saved)
    await test_session.execute(
        update(PriceBookItem).where(PriceBookItem.price_book_id == BOOK_ID)
        .values(unit_price=PriceBookItem.unit_price + Decimal("0.01"))
    )
    with pytest.raises(ValueError, match="Invalid public reference rate"):
        await resolve_public_snapshot(test_session)
    assert public_rates(saved) == frozen
