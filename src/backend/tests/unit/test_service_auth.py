"""Gateway-to-RAG authentication on a host without Cloud Run IAM."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core import service_auth
from app.core.config import Settings, settings
from app.core.service_auth import HEADER, ServiceAuthError, check_gateway, check_rag, load_keys, sign
from app.services.rag import RagClient, RagClientError
from src.ai.main import create_application

OLD, NEW = f"old:{secrets.token_urlsafe(32)}", f"new:{secrets.token_urlsafe(32)}"
SEARCH = "/api/v1/rag/search"


@pytest.fixture
def use_keys(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setattr(settings, "RAG_AUTH_MODE", "service-key")
    monkeypatch.setattr(settings, "RAG_SERVICE_KEYS_FILE", "")

    def use(value: str) -> None:
        monkeypatch.setattr(settings, "RAG_SERVICE_KEYS", SecretStr(value))

    use(OLD)
    return use


def _http(app: Any) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://rag")


async def _echo(scope: Any, receive: Any, send: Any) -> None:
    message = await receive()
    headers = {key.decode(): value.decode() for key, value in scope["headers"]}
    answer = json.dumps({"body": message["body"].decode(), "user": headers.get("authorization")}).encode()
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": answer})


def _signed(body: bytes = b"{}", user: str = "Bearer user", path: str = SEARCH, method: str = "POST") -> dict[str, str]:
    return {HEADER: sign(method, path, body, user), "Authorization": user}


async def _status(headers: Any, body: bytes = b"{}", path: str = SEARCH, method: str = "POST") -> int:
    async with _http(service_auth.ServiceAuthMiddleware(_echo)) as http:
        return (await http.request(method, path, content=body, headers=headers)).status_code


async def test_every_rag_route_except_health_refuses_an_unsigned_call(use_keys: Any) -> None:
    app = create_application()
    calls = [(method, path) for path, methods in app.openapi()["paths"].items() for method in methods]
    assert ("post", SEARCH) in calls and any("/brief/" in path for _, path in calls)
    calls += [("get", "/docs"), ("get", "/openapi.json"), ("options", SEARCH), ("get", "/unknown"),
              ("get", "/health/"), ("post", "/health")]
    async with _http(app) as http:
        for method, path in calls:
            if (method, path) == ("get", "/health"):
                continue
            for headers in ({}, {"Authorization": "Bearer user"}, {HEADER: "v1.old.1.x"}):
                answer = await http.request(method, path, headers=headers)
                assert (answer.status_code, answer.json()) == (
                    401, {"detail": "Service authentication required"}), (method, path)
        assert (await http.get("/health")).status_code == 200


async def test_signed_call_still_needs_a_user(use_keys: Any) -> None:
    async with _http(create_application()) as http:
        answer = await http.post(SEARCH, content=b"{}", headers={HEADER: sign("POST", SEARCH, b"{}", "")})
    assert answer.status_code in (401, 403)
    assert "Service authentication required" not in answer.text


async def test_client_and_service_agree_on_body_and_user(use_keys: Any) -> None:
    app = service_auth.ServiceAuthMiddleware(_echo)
    client = RagClient("http://rag", "service-key", client=_http(app))
    answer = await client.search("ระยะหุ้มคอนกรีต", user_jwt="user")
    assert json.loads(answer["body"])["query"] == "ระยะหุ้มคอนกรีต"
    assert answer["user"] == "Bearer user"
    assert (await client.status(user_jwt="user"))["body"] == ""
    await client.close()


async def test_a_signature_fits_one_request_only(use_keys: Any) -> None:
    headers = _signed()
    assert await _status(headers) == 200
    assert await _status(headers, body=b'{"a":1}') == 401
    assert await _status(headers, path="/api/v1/rag/ingest") == 401
    assert await _status(headers, path=SEARCH + "?a=1") == 401
    assert await _status(headers, method="PUT") == 401
    assert await _status({**headers, "Authorization": "Bearer other"}) == 401
    assert await _status([*headers.items(), ("Authorization", "Bearer other")]) == 401
    assert await _status([*headers.items(), (HEADER, headers[HEADER])]) == 401


@pytest.mark.parametrize("offset, status", [(-61, 401), (-59, 200), (59, 200), (62, 401)],
                         ids=["old", "recent", "fast-clock", "future"])
async def test_time_window(use_keys: Any, offset: int, status: int) -> None:
    with patch.object(service_auth.time, "time", return_value=1_000_000 + offset):
        headers = _signed()
    with patch.object(service_auth.time, "time", return_value=1_000_000):
        assert await _status(headers) == status


async def test_large_body_is_refused(use_keys: Any) -> None:
    body = b"x" * (service_auth.MAX_BODY_BYTES + 1)
    assert await _status(_signed(body), body=body) == 401


async def test_key_file_rotates_without_a_restart(
    use_keys: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    file = tmp_path / "keys"
    use_keys("")
    monkeypatch.setattr(settings, "RAG_SERVICE_KEYS_FILE", str(file))
    file.write_text(OLD)
    before = _signed()
    file.write_text(f"{NEW}\n{OLD}\n")
    during = _signed()
    assert ".new." in during[HEADER]
    assert await _status(before) == await _status(during) == 200
    file.write_text(NEW)
    assert await _status(before) == 401
    assert await _status(during) == 200
    file.unlink()
    assert await _status(during) == 401
    client = RagClient("http://rag", "service-key")
    with pytest.raises(RagClientError, match="keys are not available"):
        await client.status()
    await client.close()


@pytest.mark.parametrize("value", [
    "", "no-id", "id:short", "id:" + "a" * 43, f"{OLD},{OLD}", f"{OLD},again:{OLD[4:]}", f"{OLD},broken",
], ids=["empty", "no-id", "short", "repeated-letter", "same-id", "same-secret", "second-broken"])
def test_incomplete_keys_stop_both_services_without_showing_them(value: str) -> None:
    config = Settings(RAG_AUTH_MODE="service-key", RAG_SERVICE_URL="http://rag:8080", RAG_SERVICE_KEYS=value)
    for check in (check_rag, check_gateway):
        with pytest.raises(ServiceAuthError) as error:
            check(config)
        assert OLD[4:] not in str(error.value)
    assert OLD[4:] not in repr(config)


def test_key_must_not_reuse_the_user_token_secret_or_have_two_sources() -> None:
    with pytest.raises(ServiceAuthError, match="SECRET_KEY"):
        load_keys(Settings(RAG_SERVICE_KEYS=OLD, SECRET_KEY=OLD[4:]))
    with pytest.raises(ServiceAuthError, match="exactly one"):
        load_keys(Settings(RAG_SERVICE_KEYS=OLD, RAG_SERVICE_KEYS_FILE="keys"))


@pytest.mark.parametrize("url, accepted", [
    ("http://rag:8080", True), ("http://10.0.0.5:8080", True), ("https://rag.example.com", True),
    ("http://rag.example.com", False), ("http://8.8.8.8", False), ("rag:8080", False), ("", False),
], ids=["container", "private-ip", "https", "public-http", "public-ip", "no-scheme", "empty"])
def test_gateway_address(url: str, accepted: bool) -> None:
    config = Settings(RAG_AUTH_MODE="service-key", RAG_SERVICE_URL=url, RAG_SERVICE_KEYS=OLD)
    if accepted:
        check_gateway(config)
        return
    with pytest.raises(ServiceAuthError):
        check_gateway(config)


def test_production_gateway_needs_a_url_in_service_key_mode() -> None:
    with pytest.raises(ValidationError, match="RAG_SERVICE_URL must be set"):
        Settings(ENVIRONMENT="production", RAG_AUTH_MODE="service-key")


async def test_rag_starts_unprotected_only_on_cloud_run_or_a_declared_development_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("RAG_AUTH_MODE", raising=False)
    production = Settings(ENVIRONMENT="production", APP_RUNTIME_ROLE="rag")
    for config in (
        production, Settings(APP_RUNTIME_ROLE="rag"), Settings(RAG_AUTH_MODE="google-id-token"),
        Settings(ENVIRONMENT="production", APP_RUNTIME_ROLE="rag", RAG_AUTH_MODE="local-bypass"),
    ):
        with pytest.raises(ServiceAuthError, match="service-key"):
            check_rag(config)
    check_rag(Settings(ENVIRONMENT="development", RAG_AUTH_MODE="local-bypass"))
    monkeypatch.setenv("K_SERVICE", "scaffold-rag")
    check_rag(production)


async def test_cloud_run_mode_adds_no_check_inside_rag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "RAG_AUTH_MODE", "local-bypass")
    async with _http(create_application()) as http:
        answer = await http.post(SEARCH, json={})
    assert "Service authentication required" not in answer.text


async def test_both_apps_run_the_startup_check(use_keys: Any) -> None:
    from main import app as gateway

    use_keys("")
    for app in (create_application(), gateway):
        with pytest.raises(ServiceAuthError):
            async with app.router.lifespan_context(app):
                pass
