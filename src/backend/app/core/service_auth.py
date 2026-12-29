"""Gateway-to-RAG authentication that works on any host.

On Cloud Run, IAM rejects callers of the RAG service before a request reaches the app. No other
host does that, so in ``service-key`` mode the gateway signs each request and the RAG app checks it.

Keys are ``id:secret`` pairs, separated by commas or new lines. The first key signs. Every listed
key is accepted, so a key can be replaced in steps without rejecting a request. A key file is read
again for every request, so a replaced file takes effect without a restart.

The signature covers the time, method, path, query, body and user token. Inside the time window an
identical request can be sent again, so traffic between hosts still needs TLS.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import time
from collections.abc import Iterable
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings, settings

logger = logging.getLogger("scaffold.service_auth")

MODE = "service-key"
HEADER = "X-Scaffold-Service-Auth"
WINDOW_SECONDS = 60
MAX_BODY_BYTES = 1024 * 1024
_KEY = re.compile(r"([A-Za-z0-9_-]{1,32}):([A-Za-z0-9_-]{43,256})")
_TOKEN = re.compile(r"v1\.([A-Za-z0-9_-]{1,32})\.([0-9]{1,12})\.([0-9a-f]{64})")


class ServiceAuthError(RuntimeError):
    """The service authentication settings are incomplete. The message never holds a key."""


def load_keys(config: Settings = settings) -> list[tuple[str, bytes]]:
    """Return the configured keys, the signing key first."""
    raw = config.RAG_SERVICE_KEYS.get_secret_value()
    if bool(raw.strip()) == bool(config.RAG_SERVICE_KEYS_FILE):
        raise ServiceAuthError("Set exactly one of RAG_SERVICE_KEYS and RAG_SERVICE_KEYS_FILE.")
    if config.RAG_SERVICE_KEYS_FILE:
        try:
            raw = Path(config.RAG_SERVICE_KEYS_FILE).read_text(encoding="ascii")
        except (OSError, UnicodeError):
            raise ServiceAuthError("RAG_SERVICE_KEYS_FILE cannot be read.") from None
    return _parse_keys(raw, "RAG service", config)


def _parse_keys(raw: str, name: str, config: Settings) -> list[tuple[str, bytes]]:
    keys: list[tuple[str, bytes]] = []
    for position, item in enumerate(re.split(r"[\s,]+", raw.strip()), start=1):
        match = _KEY.fullmatch(item)
        # A placeholder such as a repeated letter has the right length but no randomness.
        if match is None or len(set(match[2])) < 10:
            raise ServiceAuthError(
                f"{name} key {position} is not valid. Use id:secret with a random secret of 43 or "
                "more letters, digits, '-' or '_', such as Python secrets.token_urlsafe(32).")
        if match[2] == config.SECRET_KEY:
            raise ServiceAuthError(f"A {name} key must differ from SECRET_KEY.")
        keys.append((match[1], match[2].encode("ascii")))
    if len({key_id for key_id, _ in keys}) != len(keys) or len({secret for _, secret in keys}) != len(keys):
        raise ServiceAuthError(f"{name} key ids and secrets must each be unique.")
    return keys


def _is_private_host(host: str) -> bool:
    if "." not in host and ":" not in host:
        return True  # localhost or a container name
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return address.is_private or address.is_loopback


def check_gateway(config: Settings = settings) -> None:
    """Stop the gateway at startup when service-key mode is not fully configured."""
    if config.RAG_AUTH_MODE != MODE:
        return
    url = urlsplit(config.RAG_SERVICE_URL)
    if url.scheme not in ("http", "https") or not url.hostname:
        raise ServiceAuthError("RAG_SERVICE_URL must be an http or https address in service-key mode.")
    if url.scheme == "http" and not _is_private_host(url.hostname):
        raise ServiceAuthError("RAG_SERVICE_URL must use https unless RAG is on a private network.")
    load_keys(config)


def check_rag(config: Settings = settings) -> None:
    """Stop the RAG service at startup when nothing would check its callers."""
    if config.RAG_AUTH_MODE == MODE:
        load_keys(config)
        return
    if os.getenv("K_SERVICE"):
        return  # Set by Cloud Run, where IAM checks every caller before this app.
    if (config.ENVIRONMENT == "development" and config.RAG_AUTH_MODE == "local-bypass"
            and "RAG_AUTH_MODE" in config.model_fields_set):
        return
    raise ServiceAuthError(
        "Outside Cloud Run the RAG service needs RAG_AUTH_MODE=service-key. "
        "Only a development server may set RAG_AUTH_MODE=local-bypass.")


def _signature(secret: bytes, key_id: str, timestamp: str, method: str, path: str, query: str,
               body: bytes, authorization: bytes, purpose: str = "scaffold-rag-v1") -> str:
    message = json.dumps([
        purpose, key_id, timestamp, method.upper(), path, query,
        hashlib.sha256(body).hexdigest(), hashlib.sha256(authorization).hexdigest(),
    ])
    return hmac.new(secret, message.encode("ascii"), hashlib.sha256).hexdigest()


def sign(method: str, path: str, body: bytes, authorization: str) -> str:
    """Return the header value for one request with the first configured key."""
    key_id, secret = load_keys()[0]
    timestamp = str(int(time.time()))
    target = urlsplit(path)
    signature = _signature(
        secret, key_id, timestamp, method, target.path, target.query, body, authorization.encode("latin-1"))
    return f"v1.{key_id}.{timestamp}.{signature}"


_JOB_PURPOSE = "scaffold-job-v1"


def load_job_keys(config: Settings = settings) -> list[tuple[str, bytes]]:
    """Return the keys of the requests that the gateway sends to itself, the signing key first."""
    return _parse_keys(config.JOB_RUNNER_KEYS.get_secret_value(), "job runner", config)


def check_job_runner(config: Settings = settings) -> None:
    """Stop the gateway at startup when its job requests are only half configured."""
    if not config.JOB_RUNNER_URL:
        if config.JOB_RUNNER_KEYS.get_secret_value().strip():
            raise ServiceAuthError("JOB_RUNNER_KEYS needs JOB_RUNNER_URL.")
        return
    url = urlsplit(config.JOB_RUNNER_URL)
    if url.scheme not in ("http", "https") or not url.hostname or url.path.strip("/") or url.query or url.username:
        raise ServiceAuthError("JOB_RUNNER_URL must be the plain http or https address of this gateway.")
    if url.scheme == "http" and not _is_private_host(url.hostname):
        raise ServiceAuthError("JOB_RUNNER_URL must use https unless it is on a private network.")
    if not 0 < config.JOB_RUNNER_SECONDS <= 3000:
        raise ServiceAuthError("JOB_RUNNER_SECONDS must be between 1 and 3000.")
    secrets = {secret for _, secret in load_job_keys(config)}
    if config.RAG_AUTH_MODE == MODE and secrets & {secret for _, secret in load_keys(config)}:
        raise ServiceAuthError("A job runner key must differ from the RAG service keys.")


def sign_job(method: str, path: str, body: bytes) -> str:
    key_id, secret = load_job_keys()[0]
    timestamp = str(int(time.time()))
    return f"v1.{key_id}.{timestamp}." + _signature(
        secret, key_id, timestamp, method, path, "", body, b"", _JOB_PURPOSE)


def verify_job(token: str, method: str, path: str, query: str, body: bytes) -> bool:
    """Accept only a recent request that this gateway signed for its own job address."""
    match = _TOKEN.fullmatch(token)
    if match is None:
        return False
    key_id, timestamp, signature = match.groups()
    secret = dict(load_job_keys()).get(key_id)
    if secret is None or abs(time.time() - int(timestamp)) > WINDOW_SECONDS:
        return False
    expected = _signature(secret, key_id, timestamp, method, path, query, body, b"", _JOB_PURPOSE)
    return hmac.compare_digest(expected, signature)


def _values(headers: Iterable[tuple[bytes, bytes]], name: str) -> list[bytes]:
    wanted = name.lower().encode("ascii")
    return [value for key, value in headers if key.lower() == wanted]


class ServiceAuthMiddleware:
    """Reject every request except ``GET /health`` that the gateway did not sign.

    It must stay the outermost middleware, so that no route, document page or CORS answer comes first.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan" or (
                scope["type"] == "http" and scope["path"] == "/health" and scope["method"] in ("GET", "HEAD")):
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            await send({"type": "websocket.close", "code": 1008})
            return
        try:
            body, reason = await self._check(scope, receive)
        except ServiceAuthError as exc:
            body, reason = None, str(exc)
        if body is None:
            # The reason is for the operator. The caller learns only that it was refused.
            logger.warning("Rejected a RAG service call: %s", reason)
            await JSONResponse({"detail": "Service authentication required"}, status_code=401)(scope, receive, send)
            return

        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)

    @staticmethod
    async def _check(scope: Scope, receive: Receive) -> tuple[bytes | None, str]:
        """Return the request body when the signature is valid, or None and the reason."""
        tokens = _values(scope["headers"], HEADER)
        authorizations = _values(scope["headers"], "Authorization")
        if len(tokens) != 1 or len(authorizations) > 1:
            return None, "missing or repeated header"
        match = _TOKEN.fullmatch(tokens[0].decode("latin-1"))
        if match is None:
            return None, "malformed signature"
        key_id, timestamp, signature = match.groups()
        secret = dict(load_keys()).get(key_id)
        if secret is None:
            return None, "unknown key id"
        if abs(time.time() - int(timestamp)) > WINDOW_SECONDS:
            return None, "outside the time window, check both clocks"
        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                return None, "caller disconnected"
            body += message.get("body", b"")
            if len(body) > MAX_BODY_BYTES:
                return None, "body too large"
            more = message.get("more_body", False)
        expected = _signature(
            secret, key_id, timestamp, scope["method"], scope["path"], scope["query_string"].decode("latin-1"),
            bytes(body), authorizations[0] if authorizations else b"")
        if not hmac.compare_digest(expected, signature):
            return None, "wrong signature"
        return bytes(body), ""
