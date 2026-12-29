"""Finish document batches and layout drafts after the response that started them.

The database row is the job. Whoever opens it owns it, so a job may be offered more than once.

A host that stops the CPU after a response needs an open request while work runs. With
``JOB_RUNNER_URL`` set, the gateway sends a signed request to itself and holds it until the work
ends. Without it, the work runs in this process after the response, as on an always-on host.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from collections.abc import Coroutine
from typing import Any, Literal

import httpx
from sqlalchemy import func, select
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core import database, service_auth
from app.core.config import settings
from app.models.drawing_export import ExportBatch
from app.models.layout_draft import LayoutDraft
from app.services import layout_drafts
from app.services.exports import BatchSupersededError, ExportService, unfinished_batch
from app.services.worker_lease import WORKER_LEASE

logger = logging.getLogger("scaffold.document_jobs")

Kind = Literal["export", "draft"]
PATH = "/api/v1/internal/jobs"
HEARTBEAT_SECONDS = 10.0
# A cold start may answer later than this. The request stays open, so the job still starts.
ACCEPT_SECONDS = 10.0

_service = ExportService()
_tasks: set[asyncio.Task[None]] = set()
# Tasks that only look for stopped jobs. The jobs themselves are in ``_tasks``.
_searches: set[asyncio.Task[None]] = set()


def _keep(task: asyncio.Task[None]) -> asyncio.Task[None]:
    """The event loop holds tasks weakly. A lost reference could end a job early."""
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


def _search(work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
    task = _keep(asyncio.create_task(work))
    _searches.add(task)
    task.add_done_callback(_searches.discard)
    return task


async def run(kind: Kind, job_id: uuid.UUID, *, seconds: float | None = None) -> None:
    """Work on one job, for at most about ``seconds``, and offer whatever is left to a new request."""
    deadline = None if seconds is None else asyncio.get_running_loop().time() + seconds
    if kind == "export":
        unfinished = await _run_batch(job_id, deadline)
    else:
        unfinished = await _run_draft(job_id, deadline)
    if unfinished:
        await offer(kind, job_id)


async def _run_batch(batch_id: uuid.UUID, deadline: float | None) -> bool:
    async with database._get_session_factory()() as db:
        opened = await _service.open_batch(db, batch_id)
        if opened is None:
            return False
        run_id, worker_id = opened
        try:
            await _service.generate_all(
                db, run_id, batch_id=batch_id, release_read_transaction=True,
                worker_id=worker_id, deadline=deadline)
        except BatchSupersededError:
            logger.warning("Export batch %s continues with another worker", batch_id)
            await db.rollback()
            return False
        except Exception as exc:
            logger.exception("Background export generation failed for batch %s", batch_id)
            await db.rollback()
            await _service.fail_batch(
                db, run_id, batch_id, worker_id=worker_id, reason=str(exc) or type(exc).__name__)
            return False
        return await _service.hand_over(db, batch_id, worker_id)


async def _run_draft(draft_row_id: uuid.UUID, deadline: float | None) -> bool:
    async with database._get_session_factory()() as db:
        run_id = await db.scalar(select(LayoutDraft.design_run_id).where(
            LayoutDraft.id == draft_row_id, LayoutDraft.status == "checking"))
    if run_id is None:
        return False
    return await layout_drafts.finish_draft(draft_row_id, run_id, deadline=deadline)


async def exists(kind: Kind, job_id: uuid.UUID) -> bool:
    column = ExportBatch.batch_id if kind == "export" else LayoutDraft.id
    async with database._get_session_factory()() as db:
        return await db.scalar(select(column).where(column == job_id)) is not None


def start(kind: Kind, job_id: uuid.UUID, *, seconds: float | None = None) -> asyncio.Task[None]:
    async def guarded() -> None:
        try:
            await run(kind, job_id, seconds=seconds)
        except Exception:
            logger.exception("Job %s %s stopped", kind, job_id)

    return _keep(asyncio.create_task(guarded()))


async def _hold_request(kind: Kind, job_id: uuid.UUID, accepted: asyncio.Future[bool]) -> None:
    body = json.dumps({"kind": kind, "id": str(job_id)}).encode("ascii")
    try:
        headers = {
            service_auth.HEADER: service_auth.sign_job("POST", PATH, body), "Content-Type": "application/json"}
        timeout = httpx.Timeout(HEARTBEAT_SECONDS * 6, connect=ACCEPT_SECONDS)
        # The address comes from the settings only, and a redirect could lead elsewhere.
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client, client.stream(
                "POST", settings.JOB_RUNNER_URL.rstrip("/") + PATH, content=body, headers=headers) as response:
            if not accepted.done():
                accepted.set_result(response.status_code == 200)
            if response.status_code != 200:
                logger.error("The job request was refused: %s", response.status_code)
                return
            async for _ in response.aiter_raw():
                pass
    except Exception as exc:
        logger.warning("The job request ended early: %s", type(exc).__name__)
        if accepted.done() and accepted.result():
            # The server that did the work is gone, and this one is not. Continue after its claim.
            _search(_recover_later())
    finally:
        if not accepted.done():
            accepted.set_result(False)


async def hand_off(kind: Kind, job_id: uuid.UUID) -> bool:
    """Open the request that keeps the CPU on. Return False when this process must do the work."""
    if not settings.JOB_RUNNER_URL:
        return False
    accepted: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
    _keep(asyncio.create_task(_hold_request(kind, job_id, accepted)))
    done, _ = await asyncio.wait({accepted}, timeout=ACCEPT_SECONDS)
    return accepted.result() if done else True


async def offer(kind: Kind, job_id: uuid.UUID) -> None:
    if not await hand_off(kind, job_id):
        start(kind, job_id)


async def _resume(kind: Kind, job_id: uuid.UUID) -> None:
    """Continue one job and return when its worker ends. A cancelled caller does not stop the work."""
    if settings.JOB_RUNNER_URL:
        accepted: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        await asyncio.wait({_keep(asyncio.create_task(_hold_request(kind, job_id, accepted)))})
        if accepted.result():
            return
    await asyncio.wait({start(kind, job_id)})


async def recover() -> bool:
    """Continue every job whose worker stopped. Return whether other jobs still have a live worker.

    One job runs at a time. Each one loads a whole design, and only one document is drawn at a time.
    """
    async with database._get_session_factory()() as db:
        batches = (await db.execute(select(
            ExportBatch.batch_id, ExportBatch.expires_at <= func.now(),
        ).where(unfinished_batch()).order_by(ExportBatch.expires_at))).all()
        drafts = (await db.execute(select(
            LayoutDraft.id, layout_drafts.resumable(),
        ).where(
            LayoutDraft.status == "checking", LayoutDraft.design_run_id.is_not(None),
            ~layout_drafts.interrupted(),
        ).order_by(LayoutDraft.lease_expires_at))).all()
    jobs: list[tuple[Kind, uuid.UUID, bool]] = [
        *(("export", key, stopped) for key, stopped in batches), *(("draft", key, stopped) for key, stopped in drafts)]
    for kind, job_id, stopped in jobs:
        if stopped:
            logger.warning("Continuing the %s job %s of a stopped worker", kind, job_id)
            await _resume(kind, job_id)
    return any(not stopped for _, _, stopped in jobs)


async def _recover_later() -> None:
    await asyncio.sleep(WORKER_LEASE.total_seconds() + 5)
    try:
        await recover()
    except Exception as exc:
        logger.warning("Stopped jobs were not looked up: %s", type(exc).__name__)


def recover_after_start() -> asyncio.Task[None]:
    """Continue the work of the server before this one. Its last claims end a few minutes after it."""

    async def look() -> None:
        try:
            # The server answers its own requests only after startup has ended.
            await asyncio.sleep(1)
            if await recover():
                await _recover_later()
        except Exception as exc:
            logger.warning("Stopped jobs were not looked up: %s", type(exc).__name__)

    return _search(look())


async def stop_recovery() -> None:
    """Look for no more jobs. Without this a waiting search would go on after the database is closed."""
    searches = list(_searches)
    for task in searches:
        task.cancel()
    await asyncio.gather(*searches, return_exceptions=True)


class RecoverOnTraffic:
    """Start the recovery with the first request to the public address of the service.

    A release starts the new version without traffic and checks it at ``tag---service``. Until traffic
    moves, that version must not continue the work of the live one. Outside Cloud Run a server that
    runs is in use, so the recovery starts with it.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.waiting = True

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.waiting and os.getenv("K_SERVICE") and scope["type"] == "http":
            host = next((value for name, value in scope["headers"] if name == b"host"), b"")
            # A probe of the platform says nothing about traffic.
            if host and b"---" not in host and not scope["path"].startswith("/health"):
                self.waiting = False
                recover_after_start()
        await self.app(scope, receive, send)


def recover_at_startup() -> None:
    if not os.getenv("K_SERVICE"):
        recover_after_start()
