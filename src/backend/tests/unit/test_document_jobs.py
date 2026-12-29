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
        async with asyncio.timeout(5):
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
