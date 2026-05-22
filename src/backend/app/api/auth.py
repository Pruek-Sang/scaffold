"""Auth API Routes — /api/v1/auth

Endpoints:
  POST   /auth/register     — Create a new user account
  POST   /auth/login        — Authenticate and receive tokens
  POST   /auth/refresh      — Rotate refresh token
  POST   /auth/logout       — Revoke session
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.middleware.rate_limit import limiter
from app.models.admin import User
from app.schemas.auth import (
    LoginRequest,
    MessageResponse,
    RefreshResponse,
    RegisterRequest,
    TokenResponse,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["Auth"])

logger = logging.getLogger("scaffold.auth.throttle")


# ── Shared Redis client pool for throttle operations ────────────────
# Reuse a single async Redis connection pool across all throttle
# checks/records/clears instead of creating a new client per call.
# The pool is lazily initialised on first use and never explicitly
# closed (the async Redis client manages its own lifecycle).

_redis_pool: Any = None


async def _get_redis() -> Any:
    """Return a shared async Redis client (lazily initialised)."""
    global _redis_pool
    if _redis_pool is None:
        import redis.asyncio as aioredis

        _redis_pool = aioredis.from_url(
            settings.REDIS_URL,
            socket_timeout=2,
            socket_connect_timeout=2,
            max_connections=4,
        )
    return _redis_pool


# ── Helpers ─────────────────────────────────────────────────────────


def _extract_client_ip(request: Request) -> str:
    """Extract client IP from request, respecting X-Forwarded-For."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    client = request.client
    if client is not None:
        return client.host
    return "unknown"


# ── Per-Email Failed Login Throttle (Redis-backed) ─────────────────


def _email_fail_key(email: str) -> str:
    """Return the Redis key for the failed-attempt counter.

    Key is scoped with a truncated SHA-256 hash to avoid embedding
    raw emails in Redis key names while still permitting
    prefix-scan admin operations.
    """
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()[:24]
    return f"scaffold:auth:fail:{digest}"


def _email_lock_key(email: str) -> str:
    """Return the Redis key for the lockout flag."""
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()[:24]
    return f"scaffold:auth:lock:{digest}"


def _compute_lockout(fail_count: int) -> int | None:
    """Compute lockout TTL in seconds based on failure count.

    Returns None if no lockout is warranted (< 5 failures).
    """
    if 5 <= fail_count <= 9:
        return 300  # 5 minutes
    if 10 <= fail_count <= 14:
        return 900  # 15 minutes
    if fail_count >= 15:
        return 3600  # 1 hour
    return None


async def _check_email_throttle(email: str) -> JSONResponse | None:
    """Check if *email* is currently locked out.

    Returns a JSONResponse (423 Locked) if locked, or None if the
    request may proceed.

    If Redis is unreachable the throttle degrades open (fail-open)
    — logs a warning and returns None.
    """
    normalized = email.strip().lower()
    lock_key = _email_lock_key(normalized)

    try:
        client = await _get_redis()
        ttl = await client.ttl(lock_key)
        if ttl is not None and ttl > 0:
            return JSONResponse(
                status_code=423,
                content={
                    "detail": (
                        f"Account temporarily locked. "
                        f"Try again in {ttl}s."
                    ),
                },
                headers={"Retry-After": str(ttl)},
            )
    except Exception as exc:
        logger.warning(
            "Redis unavailable for email throttle check — fail open: %s",
            exc,
        )

    return None


async def _record_failed_attempt(email: str) -> None:
    """Increment the failed-attempt counter for *email*.

    If the new count crosses a threshold, set a lockout key with
    the appropriate TTL.
    """
    normalized = email.strip().lower()
    fail_key = _email_fail_key(normalized)
    lock_key = _email_lock_key(normalized)

    try:
        client = await _get_redis()
        count = await client.incr(fail_key)
        if count == 1:
            await client.expire(fail_key, 900)  # initial TTL: 15 min

        lock_ttl = _compute_lockout(count)
        if lock_ttl is not None:
            await client.setex(lock_key, lock_ttl, "1")
    except Exception as exc:
        logger.warning(
            "Redis unavailable for fail-counter increment — skip: %s",
            exc,
        )


async def _clear_throttle(email: str) -> None:
    """Clear the fail counter and lockout key on successful login."""
    normalized = email.strip().lower()
    fail_key = _email_fail_key(normalized)
    lock_key = _email_lock_key(normalized)

    try:
        client = await _get_redis()
        await client.delete(fail_key, lock_key)
    except Exception as exc:
        logger.warning(
            "Redis unavailable for throttle clear — skip: %s",
            exc,
        )


# ── Routes ──────────────────────────────────────────────────────────


@router.post("/register", response_model=dict, status_code=201)
@limiter.limit("30/hour")
async def register(
    request: Request,
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Register a new user account.

    Rate limited: 30 requests per hour per IP.
    30/hour prevents automated spam while allowing legitimate users
    and E2E test flows (4-8 registrations per test suite) without
    hitting 429. Previous 10/minute was too tight for retry-heavy
    E2E scenarios where slowapi hit() consumes slots even on 429.
    """
    service = AuthService(db)
    user = await service.register(payload)
    return {
        "id": str(user.id),
        "email": user.email,
        "display_name": user.display_name,
        "message": "User registered successfully",
    }


@router.post("/login", response_model=TokenResponse)
@limiter.limit("20/minute")
async def login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any] | JSONResponse:
    """Authenticate with email and password.

    Returns access_token in body; sets refresh_token as httpOnly cookie.
    For Design Engineer accounts with TOTP enabled, include totp_code.
    Rate limited: 20 requests per minute per IP (moving-window).

    Implements per-email progressive lockout via Redis starting at
    5 failed attempts within a 15-minute window.
    """
    # ── Per-email throttle check (before password verification) ──
    throttle_response = await _check_email_throttle(payload.email)
    if throttle_response is not None:
        return throttle_response

    ip_address = _extract_client_ip(request)
    user_agent = request.headers.get("User-Agent", "")

    service = AuthService(db)

    # Wrap service.login to catch auth failures and record them
    # in the per-email throttle counter. Only clear the throttle
    # on genuinely successful authentication (including TOTP).
    from app.auth.constants import E401001, E401005

    try:
        result = await service.login(
            schema=payload,
            ip_address=ip_address,
            user_agent=user_agent,
            response=response,
        )
    except Exception as exc:
        # Determine if this was a credential failure vs. other error
        # by inspecting the exception detail code.
        is_auth_failure = False
        if hasattr(exc, "detail") and isinstance(exc.detail, dict):
            is_auth_failure = exc.detail.get("code") in (E401001, E401005)
        if is_auth_failure:
            await _record_failed_attempt(payload.email)
        raise

    # Full authentication (incl. TOTP) succeeded — clear throttle
    await _clear_throttle(payload.email)
    return result


@router.post("/refresh", response_model=RefreshResponse)
@limiter.limit("20/hour")
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Rotate the refresh token.

    Reads the refresh_token from the httpOnly cookie, validates it,
    revokes the old session, and issues a new access token + new
    refresh cookie.
    """
    raw_token = request.cookies.get(settings.COOKIE_REFRESH_NAME)
    if not raw_token:
        from app.auth.errors import raise_unauthorized
        from app.auth.constants import E401004
        raise_unauthorized(E401004, "Refresh token missing")

    ip_address = _extract_client_ip(request)
    user_agent = request.headers.get("User-Agent", "")

    service = AuthService(db)
    result = await service.refresh(
        raw_token=raw_token,
        ip_address=ip_address,
        user_agent=user_agent,
        response=response,
    )
    return result


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Revoke the current session and clear the refresh cookie.

    Requires a valid access token (Bearer) in the Authorization header.
    """
    raw_token = request.cookies.get(settings.COOKIE_REFRESH_NAME, "")

    service = AuthService(db)
    await service.logout(raw_token=raw_token, response=response)

    return {"message": "Logged out successfully"}
