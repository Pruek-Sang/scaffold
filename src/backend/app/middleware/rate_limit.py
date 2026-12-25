"""Rate limiting — slowapi with Redis storage (Redis Cloud free tier).

Provides a configured Limiter instance that extracts client IP from
X-Forwarded-For headers only when the direct peer is explicitly trusted
via TRUSTED_PROXY_IPS configuration.

Storage priority:
  1. REDIS_URL env var → Redis Cloud (shared across Cloud Run instances)
  2. Fallback → in-memory (single-instance only, rate limits reset on restart)

Strategy: moving-window — prevents boundary-burst attacks that fixed-window
allows (e.g. 30 requests in the last second of window + 30 in the first
second of the next window = 60 requests in 2 seconds).

Key prefix: "scaffold:rl" — namespaces all Redis keys so slowapi counters
don't collide with other SCAFFOLD Redis usage (auth throttle, session cache).

If REDIS_URL is set but Redis is unreachable at startup, the limiter
gracefully falls back to in-memory storage and logs a warning.
If Redis becomes unavailable AFTER startup (runtime failure), the
slowapi middleware will catch the storage error and allow the request
through (fail-open for rate limiting, never block on Redis outage).

Usage in routes:
    @router.post("/auth/login")
    @limiter.limit("20/minute")
    async def login(request: Request, ...):
        ...
"""

from __future__ import annotations

import logging
import math
import os
import time
from ipaddress import ip_address

from fastapi import Request
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.responses import JSONResponse

import slowapi as _slowapi_pkg

from app.core.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# SlowAPI version guard — FailOpenLimiter patches _check_request_limit
# which is a private API. If slowapi is upgraded, this patch must be
# re-validated. See RCA 2026-05-23 for the full root cause analysis.
# ---------------------------------------------------------------------------
_SUPPORTED_SLOWAPI = ("0.1.9",)
if hasattr(_slowapi_pkg, "__version__"):
    if _slowapi_pkg.__version__ not in _SUPPORTED_SLOWAPI:
        logger.warning(
            "SlowAPI version %s is outside the validated range %s — "
            "FailOpenLimiter patch may need re-validation. "
            "See rate_limit.py RCA 2026-05-23.",
            _slowapi_pkg.__version__,
            _SUPPORTED_SLOWAPI,
        )


# ---------------------------------------------------------------------------
# FailOpenLimiter — guarantees view_rate_limit state even on swallowed errors
# ---------------------------------------------------------------------------


class FailOpenLimiter(Limiter):
    """Limiter subclass that guarantees ``request.state.view_rate_limit``
    is always set, even when slowapi swallows storage/backend errors.

    Root Cause (RCA 2026-05-23):
        SlowAPI 0.1.9's ``_check_request_limit`` calls
        ``__evaluate_limits`` which sets ``request.state.view_rate_limit``
        at the END (after all ``limiter.hit()`` calls succeed). If a
        storage error occurs inside ``hit()``, the exception propagates
        out of ``__evaluate_limits`` before the assignment. When
        ``swallow_errors=True``, ``_check_request_limit`` catches and
        logs the error without re-raising — but ``view_rate_limit`` was
        never assigned. The decorator's ``async_wrapper`` / ``sync_wrapper``
        then reads ``request.state.view_rate_limit`` → ``AttributeError``.

    Fix:
        Override ``_check_request_limit`` to pre-initialise
        ``request.state.view_rate_limit = None`` BEFORE calling the
        parent method. This ensures the attribute exists in all code
        paths, even when slowapi swallows errors. If ``__evaluate_limits``
        completes normally, it overwrites ``None`` with the real tuple;
        if it throws and gets swallowed, ``None`` remains (and
        ``_inject_headers`` treats ``None`` as a no-op).

    This is the minimal, non-invasive fix — no monkey-patching of the
    installed slowapi package, no disabling of rate limiting, and no
    removal of ``swallow_errors=True`` (which is needed for fail-open
    behaviour during Redis outages).
    """

    def _check_request_limit(self, request, endpoint_func, in_middleware=True):
        # Pre-initialise to prevent AttributeError on swallowed errors.
        # If __evaluate_limits completes normally it overwrites this with
        # the real (limit, args) tuple.  If it throws and gets swallowed,
        # None remains — _inject_headers treats None as a no-op.
        request.state.view_rate_limit = None
        super()._check_request_limit(request, endpoint_func, in_middleware)


def client_ip(request: Request) -> str:
    """Use only the address appended by our directly connected, trusted proxy."""
    peer = get_remote_address(request)
    if not request.client or peer not in settings.TRUSTED_PROXY_IPS:
        return peer

    # Multiple header fields form one chain. Never trust a caller-supplied prefix.
    fields = request.headers.getlist("x-forwarded-for")
    if not fields:
        return peer
    nearest = fields[-1].rsplit(",", 1)[-1].strip()
    if "%" in nearest:
        return peer
    try:
        return str(ip_address(nearest))
    except ValueError:
        return peer


def _resolve_storage_uri() -> str:
    """Resolve rate limit storage URI with graceful fallback.

    Priority:
      1. REDIS_URL from environment (shared Redis Cloud)
      2. Validate Redis is reachable → use it
      3. If Redis unreachable → fall back to in-memory + log WARNING
      4. If REDIS_URL empty/missing → use in-memory silently (dev mode)

    Production deployment: REDIS_URL is set via GCP Secret Manager.
    If Redis is down, rate limiting degrades to in-memory per-instance.
    This is a deliberate trade-off: a Redis outage should NOT block
    the entire service (fail-open > total outage).
    """
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        logger.info(
            "Rate limiter: REDIS_URL not set — using in-memory storage "
            "(acceptable for dev, NOT recommended for production)"
        )
        return "memory://"

    # Validate Redis connectivity before committing to it
    try:
        import redis as redis_lib

        r = redis_lib.Redis.from_url(redis_url, socket_connect_timeout=3)
        r.ping()
        r.close()
        logger.info(
            "Rate limiter: Redis storage ACTIVE (%s) — "
            "shared rate limiting across instances",
            redis_url.split("@")[-1],
        )
        return redis_url
    except Exception as exc:
        logger.warning(
            "Rate limiter: REDIS URL is set but Redis is UNREACHABLE at %s — "
            "DEGRADING to in-memory storage. Rate limits will be per-instance "
            "only until Redis recovers. Error: %s",
            redis_url.split("@")[-1] if "@" in redis_url else redis_url,
            exc,
        )
        return "memory://"


# Global limiter singleton — Redis if available, in-memory fallback
#
# strategy="moving-window": uses a sliding window instead of fixed buckets.
#   Prevents boundary-burst attacks where a client sends 2x the limit by
#   splitting requests across the boundary of two adjacent windows.
#   This is critical for the register/login endpoints because the old
#   fixed-window strategy allowed slowapi hit() to saturate counters
#   at window boundaries, making retries consume fresh slots immediately.
#
# key_prefix="scaffold:rl": all Redis keys are prefixed so slowapi
#   counters don't collide with auth throttle keys (scaffold:auth:*)
#   or other application keys. Also makes Redis key inspection easier.
#
# storage_options: passed through to the underlying limits storage
#   backend (redis). socket_connect_timeout prevents slow Redis
#   connections from blocking request processing.

_storage_uri = _resolve_storage_uri()
_storage_options: dict[str, str] = {}
if _storage_uri != "memory://":
    _storage_options = {"socket_connect_timeout": "3"}

limiter = FailOpenLimiter(
    key_func=client_ip,
    default_limits=[],
    storage_uri=_storage_uri,
    strategy="moving-window",
    key_prefix="scaffold:rl",
    storage_options=_storage_options,
    # fail-open: if the storage backend (Redis) is unreachable at request
    # time, allow the request through instead of returning 500.
    # This prevents a Redis outage from blocking the entire service.
    enabled=True,
    swallow_errors=True,
)


async def rate_limit_exceeded_handler(
    request: Request, exc: RateLimitExceeded
) -> JSONResponse:
    """Custom rate-limit-exceeded handler with structured JSON + Retry-After.

    Returns a machine-readable 429 with:
    - Content-Type: application/json
    - Retry-After header: seconds until the oldest counted request leaves the window
    - Structured error body with the original detail string

    If the counter cannot be read, Retry-After is the whole window of the limit
    string (e.g., "20 per 1 hour"), or 60 seconds if that cannot be parsed.
    """
    logger.warning(
        "Rate limit exceeded: client=%s path=%s detail=%s",
        request.client.host if request.client else "unknown",
        request.url.path,
        exc.detail,
    )

    retry_seconds = _seconds_until_allowed(request)
    if retry_seconds is None:
        retry_seconds = _parse_retry_after_from_detail(str(exc.detail))

    return JSONResponse(
        status_code=429,
        content={"detail": str(exc.detail)},
        headers={"Retry-After": str(retry_seconds)},
    )


def _seconds_until_allowed(request: Request) -> int | None:
    """Read when the exceeded moving window frees its next slot. Reading does not count a request."""
    exceeded = getattr(request.state, "view_rate_limit", None)
    if not exceeded:
        return None
    try:
        item, identifiers = exceeded
        reset_time = request.app.state.limiter.limiter.get_window_stats(item, *identifiers).reset_time
        return min(max(1, math.ceil(reset_time - time.time())), item.get_expiry())
    except Exception as exc:
        logger.warning("Rate limiter: could not read the window reset time: %s", exc)
        return None


def _parse_retry_after_from_detail(detail: str) -> int:
    """Parse the rate limit window from slowapi's exception detail string.

    Examples:
        "5 per 1 minute" → 60
        "10 per 1 minute" → 60
        "20 per 1 hour" → 3600

    Fallback: 60 seconds.
    """
    import re

    # Match patterns like "X per N second/minute/hour"
    match = re.search(r"(\d+)\s+per\s+(\d+)\s+(second|minute|hour)", detail)
    if match:
        amount = int(match.group(2))
        unit = match.group(3)
        multipliers = {"second": 1, "minute": 60, "hour": 3600}
        return amount * multipliers.get(unit, 60)

    return 60  # safe default
