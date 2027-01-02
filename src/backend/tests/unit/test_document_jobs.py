"""The request that a gateway sends to itself while it makes documents."""

from __future__ import annotations

import asyncio
import json
import secrets
import socket
import time
import uuid

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.api.internal_jobs import router
from app.core import service_auth
from app.core.config import settings
from app.services import document_jobs


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These cases need no database."""


@pytest.fixture
def jobs(monkeypatch):
    """Configure the runner, and record the work instead of doing it."""
    monkeypatch.setattr(settings, "JOB_RUNNER_URL", "https://gateway.example")
    monkeypatch.setattr(settings, "JOB_RUNNER_KEYS", SecretStr("one:" + secrets.token_urlsafe(48)))
    monkeypatch.setattr(document_jobs, "HEARTBEAT_SECONDS", 0.05)
    known, started = uuid.uuid4(), []

    async def exists(_kind, job_id):
        return job_id == known

    async def run(kind, job_id, *, seconds=None):
        started.append((kind, job_id, seconds))
        await asyncio.sleep(0.3)
        started.append("ended")

    monkeypatch.setattr(document_jobs, "exists", exists)
    monkeypatch.setattr(document_jobs, "run", run)
    return known, started


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    return app


async def _post(body: bytes, token: str | None, path: str = document_jobs.PATH) -> httpx.Response:
    headers = {} if token is None else {service_auth.HEADER: token}
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://test") as client:
        return await client.post(path, content=body, headers=headers)


def _body(job_id: uuid.UUID, kind: str = "export") -> bytes:
    return json.dumps({"kind": kind, "id": str(job_id)}).encode()


@pytest.mark.asyncio
async def test_a_signed_request_works_on_a_stored_job_until_it_ends(jobs):
    known, started = jobs
    body = _body(known)
    response = await _post(body, service_auth.sign_job("POST", document_jobs.PATH, body))
    assert response.status_code == 200, response.text
    assert started == [("export", known, settings.JOB_RUNNER_SECONDS), "ended"]
    assert response.content.strip() == b"" and len(response.content) > 2


@pytest.mark.asyncio
async def test_no_work_starts_without_a_valid_signature(jobs, monkeypatch):
    known, started = jobs
    body, now = _body(known), time.time()
    valid = service_auth.sign_job("POST", document_jobs.PATH, body)
    version, key_id, stamp, signature = valid.split(".")
    # The same key and body, but signed for a call to the RAG service.
    secret = service_auth.load_job_keys()[0][1]
    for_rag = service_auth._signature(secret, key_id, stamp, "POST", document_jobs.PATH, "", body, b"")
    refused = {
        "missing": None, "malformed": "v1.one.x", "other key": f"{version}.two.{stamp}.{signature}",
        "wrong": f"{version}.{key_id}.{stamp}.{'0' * 64}", "other purpose": f"{version}.{key_id}.{stamp}.{for_rag}",
    }
    for name, token in refused.items():
        assert (await _post(body, token)).status_code == 401, name
    assert (await _post(_body(uuid.uuid4()), valid)).status_code == 401
    assert (await _post(body, valid, document_jobs.PATH + "?url=https://other.example")).status_code == 401
    monkeypatch.setattr(service_auth.time, "time", lambda: now + service_auth.WINDOW_SECONDS + 5)
    assert (await _post(body, valid)).status_code == 401
    assert started == []


@pytest.mark.asyncio
async def test_only_a_stored_job_of_a_known_kind_is_accepted(jobs, monkeypatch):
    known, started = jobs
    for body, expected in (
        (_body(uuid.uuid4()), 404), (_body(known, "shell"), 422), (b"[]", 422),
        (json.dumps({"kind": "export", "id": str(known), "url": "https://other.example"}).encode(), 422),
        (b" " * 2000, 413),
    ):
        response = await _post(body, service_auth.sign_job("POST", document_jobs.PATH, body))
        assert response.status_code == expected, body[:80]
    body = _body(known)
    token = service_auth.sign_job("POST", document_jobs.PATH, body)
    monkeypatch.setattr(settings, "JOB_RUNNER_URL", "")
    assert (await _post(body, token)).status_code == 404
    assert started == []


@pytest.mark.asyncio
async def test_the_gateway_holds_its_own_request_while_the_work_runs(jobs, monkeypatch):
    """A real server and a real connection. The caller goes on as soon as the job was accepted."""
    known, started = jobs
    checked = asyncio.Event()

    async def run(kind, job_id, *, seconds=None):
        started.append((kind, job_id, seconds))
        # The work cannot end before the test has looked at it, however slow the machine is.
        await checked.wait()
        started.append("ended")

    monkeypatch.setattr(document_jobs, "run", run)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(_app(), host="127.0.0.1", port=port, log_level="error"))
    serving = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.02)
        monkeypatch.setattr(settings, "JOB_RUNNER_URL", f"http://127.0.0.1:{port}")
        assert await document_jobs.hand_off("draft", known)
        assert started == [("draft", known, settings.JOB_RUNNER_SECONDS)]
        # The open request is what keeps the CPU on.
        assert server.server_state.connections
        checked.set()
        async with asyncio.timeout(30):
            while document_jobs._tasks:
                await asyncio.sleep(0.02)
        assert started[-1] == "ended"
        # A refused or unreachable runner leaves the work to this process.
        assert not await document_jobs.hand_off("draft", uuid.uuid4())
    finally:
        server.should_exit = True
        await serving
    assert not await document_jobs.hand_off("draft", known)
    monkeypatch.setattr(settings, "JOB_RUNNER_URL", "")
    assert not await document_jobs.hand_off("draft", known)


@pytest.mark.parametrize("url, keys, seconds, problem", [
    ("", "one:" + "k" * 60, 480, "needs JOB_RUNNER_URL"),
    ("https://gateway.example", "", 480, "not valid"),
    ("https://gateway.example", "one:" + "a" * 60, 480, "not valid"),
    ("http://gateway.example", None, 480, "must use https"),
    ("https://gateway.example/other", None, 480, "plain http or https"),
    ("gateway.example", None, 480, "plain http or https"),
    ("https://gateway.example", None, 0, "between 1 and 3000"),
], ids=["keys-only", "no-keys", "weak-key", "public-http", "path", "no-scheme", "no-time"])
def test_a_half_configured_runner_stops_the_server_at_startup(monkeypatch, url, keys, seconds, problem):
    monkeypatch.setattr(settings, "JOB_RUNNER_URL", url)
    monkeypatch.setattr(settings, "JOB_RUNNER_KEYS", SecretStr(
        "one:" + secrets.token_urlsafe(48) if keys is None else keys))
    monkeypatch.setattr(settings, "JOB_RUNNER_SECONDS", seconds)
    with pytest.raises(service_auth.ServiceAuthError, match=problem):
        service_auth.check_job_runner(settings)


def test_no_runner_is_a_complete_configuration():
    assert settings.JOB_RUNNER_URL == ""
    service_auth.check_job_runner(settings)


def test_a_job_key_is_never_a_rag_key(monkeypatch):
    shared = secrets.token_urlsafe(48)
    monkeypatch.setattr(settings, "JOB_RUNNER_URL", "https://gateway.example")
    monkeypatch.setattr(settings, "JOB_RUNNER_KEYS", SecretStr("job:" + shared))
    monkeypatch.setattr(settings, "RAG_AUTH_MODE", service_auth.MODE)
    monkeypatch.setattr(settings, "RAG_SERVICE_KEYS_FILE", "")
    monkeypatch.setattr(settings, "RAG_SERVICE_KEYS", SecretStr("rag:" + secrets.token_urlsafe(48)))
    service_auth.check_job_runner(settings)
    monkeypatch.setattr(settings, "RAG_SERVICE_KEYS", SecretStr("rag:" + shared))
    with pytest.raises(service_auth.ServiceAuthError, match="must differ from the RAG"):
        service_auth.check_job_runner(settings)


@pytest.mark.asyncio
async def test_a_version_without_traffic_leaves_the_work_of_the_live_one(monkeypatch):
    started = []
    monkeypatch.setattr(document_jobs, "recover_after_start", lambda: started.append(1))
    app = FastAPI()
    app.add_middleware(document_jobs.RecoverOnTraffic)

    async def visit(host: str, path: str = "/api/v1/me") -> None:
        async with AsyncClient(transport=ASGITransport(app=app), base_url=f"https://{host}") as client:
            await client.get(path)

    monkeypatch.setenv("K_SERVICE", "scaffold-gateway")
    document_jobs.recover_at_startup()
    await visit("gh-1---gateway.example")
    await visit("gateway.example", "/health")
    assert started == []
    await visit("gateway.example")
    await visit("gateway.example")
    assert started == [1]
    # Another host starts a server only to use it.
    monkeypatch.delenv("K_SERVICE")
    document_jobs.recover_at_startup()
    assert started == [1, 1]


@pytest.mark.asyncio
async def test_recovery_waits_for_the_request_that_holds_a_job(jobs, monkeypatch):
    known, started = jobs

    async def held(_kind, _job_id, accepted):
        accepted.set_result(True)
        await asyncio.sleep(0.1)
        started.append("held")

    async def refused(_kind, _job_id, accepted):
        accepted.set_result(False)

    monkeypatch.setattr(document_jobs, "_hold_request", held)
    await document_jobs._resume("export", known)
    assert started == ["held"]
    # Without the request this process does the work, and still one job after the other.
    monkeypatch.setattr(document_jobs, "_hold_request", refused)
    await document_jobs._resume("export", known)
    assert started == ["held", ("export", known, None), "ended"]


@pytest.mark.asyncio
async def test_a_server_that_stops_looks_for_no_more_jobs(jobs, monkeypatch):
    known, started = jobs
    looked, waiting = [], asyncio.Event()

    async def recover():
        looked.append(1)
        waiting.set()
        return True

    monkeypatch.setattr(document_jobs, "recover", recover)
    search, job = document_jobs.recover_after_start(), document_jobs.start("export", known)
    async with asyncio.timeout(10):
        await waiting.wait()
    # The search now waits for the last claims of the server before this one.
    await document_jobs.stop_recovery()
    assert search.cancelled() and looked == [1] and not document_jobs._searches
    # A job that has started is not part of the search.
    await job
    assert started[-1] == "ended"
