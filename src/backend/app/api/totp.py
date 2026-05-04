"""TOTP API Routes — /api/v1/auth/totp

Endpoints:
  POST  /auth/totp/enroll   — Generate TOTP secret + QR code
  POST  /auth/totp/verify   — Verify code and activate TOTP
  POST  /auth/totp/recover  — Use recovery code to reset TOTP
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.middleware.rate_limit import limiter
from app.models.admin import User
from app.schemas.totp import (
    TOTPEnrollResponse,
    TOTPRecoveryRequest,
    TOTPRecoveryResponse,
    TOTPVerifyRequest,
    TOTPVerifyResponse,
)
from app.services.totp_service import TOTPService

router = APIRouter(prefix="/auth/totp", tags=["TOTP"])


# ── Routes ──────────────────────────────────────────────────────────


@router.post("/enroll", response_model=TOTPEnrollResponse)
async def enroll(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TOTPEnrollResponse:
    """Generate a TOTP secret and QR code for enrollment.

    Requires authentication. The secret is encrypted and stored pending
    activation via POST /auth/totp/verify.
    """
    service = TOTPService(db)
    return await service.enroll(current_user)


@router.post("/verify", response_model=TOTPVerifyResponse)
async def verify(
    request: Request,
    payload: TOTPVerifyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TOTPVerifyResponse:
    """Verify a 6-digit TOTP code and activate 2FA.

    On success, returns recovery codes (shown ONCE). Requires
    authentication — call /auth/totp/enroll first.
    """
    service = TOTPService(db)
    return await service.verify_and_activate(current_user, payload.code)


@router.post("/recover", response_model=TOTPRecoveryResponse)
@limiter.limit("3/minute")
async def recover(
    request: Request,
    payload: TOTPRecoveryRequest,
    db: AsyncSession = Depends(get_db),
) -> TOTPRecoveryResponse:
    """Use a recovery code to reset TOTP when the authenticator device
    is unavailable.

    Rate limited: 3 requests per minute per IP.
    The user must re-enroll after recovery.
    """
    # Resolve user from recovery code (since they can't authenticate)
    from sqlalchemy import select
    from app.models.admin import TOTPRecoveryCode
    import hashlib

    code_hash = hashlib.sha256(payload.recovery_code.encode()).hexdigest()

    stmt = select(TOTPRecoveryCode).where(
        TOTPRecoveryCode.code_hash == code_hash,
        TOTPRecoveryCode.used_at.is_(None),
    )
    result = await db.execute(stmt)
    rc = result.scalars().first()

    if rc is None or rc.user_id is None:
        from app.auth.errors import raise_unauthorized
        from app.auth.constants import E401006
        raise_unauthorized(E401006, "Invalid or already used recovery code")

    # Fetch the user
    from app.repositories.auth import UserRepository
    user_repo = UserRepository(db)
    user = await user_repo.get_active_by_id(rc.user_id)
    if user is None:
        # Return uniform error to prevent user enumeration
        from app.auth.errors import raise_unauthorized
        from app.auth.constants import E401006
        raise_unauthorized(E401006, "Invalid or already used recovery code")

    service = TOTPService(db)
    return await service.recover(user, payload.recovery_code)
