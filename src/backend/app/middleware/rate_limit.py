"""Rate limiting — slowapi with in-memory storage (Redis deferred to TD-004).

Provides a configured Limiter instance that extracts client IP from
X-Forwarded-For headers only when the direct peer is explicitly trusted
via TRUSTED_PROXY_IPS configuration.

Usage in routes:
    @router.post("/auth/login")
    @limiter.limit("5/minute")
    async def login(request: Request, ...):
        ...
"""

from __future__ import annotations

from typing import Any

from fastapi import Request, Response
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings


def _keyfunc(request: Request) -> str:
    """Extract client IP for rate limiting.

    Only respects X-Forwarded-For when the direct peer (request.client.host)
    is in the configured TRUSTED_PROXY_IPS list. Otherwise falls back to
    request.client.host directly to prevent IP spoofing.

    NOTE: Cloud Run's load balancer strips/replaces X-Forwarded-For before
    it reaches the container, so trusting it when behind Cloud Run is safe
    ONLY if TRUSTED_PROXY_IPS includes the Cloud Run internal proxy IP.
    For single-instance Cloud Run deployments (current state), the default
    direct IP is sufficient.
    """
    client_host = request.client.host if request.client else ""

    if client_host in settings.TRUSTED_PROXY_IPS:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            # Take the first IP in the chain (the original client)
            return forwarded.split(",")[0].strip()

    return get_remote_address(request)


# Global limiter singleton — uses InMemoryStorage (no Redis dependency)
limiter = Limiter(
    key_func=_keyfunc,
    default_limits=[],
    storage_uri="memory://",
)
