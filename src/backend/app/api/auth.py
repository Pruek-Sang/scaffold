"""Auth API Routes — /api/v1/auth

Endpoints:
  POST   /auth/register     — Create a new user account
  POST   /auth/login        — Authenticate and receive tokens
  POST   /auth/refresh      — Rotate refresh token
  POST   /auth/logout       — Revoke session
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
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


# ── Routes ──────────────────────────────────────────────────────────


@router.post("/register", response_model=dict, status_code=201)
@limiter.limit("10/minute")
async def register(
    request: Request,
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Register a new user account.

    Rate limited: 10 requests per minute per IP.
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
@limiter.limit("5/minute")
async def login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Authenticate with email and password.

    Returns access_token in body; sets refresh_token as httpOnly cookie.
    For Design Engineer accounts with TOTP enabled, include totp_code.
    Rate limited: 5 requests per minute per IP.
    """
    ip_address = _extract_client_ip(request)
    user_agent = request.headers.get("User-Agent", "")

    service = AuthService(db)
    result = await service.login(
        schema=payload,
        ip_address=ip_address,
        user_agent=user_agent,
        response=response,
    )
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
