"""TOTPService — TOTP enrollment, verification, and recovery.

TOTP secrets are encrypted at rest using Fernet (key derived from
SECRET_KEY). Recovery codes are stored as SHA-256 hashes.
"""

from __future__ import annotations

import base64
import hashlib
import io
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional

import pyotp
import qrcode
from cryptography.fernet import Fernet
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.constants import E401006
from app.auth.errors import raise_unauthorized
from app.core.config import settings
from app.models.admin import TOTPRecoveryCode, User, AuthSession
from app.repositories.auth import UserRepository
from app.schemas.totp import (
    TOTPEnrollResponse,
    TOTPRecoveryResponse,
    TOTPVerifyResponse,
)

logger = logging.getLogger("scaffold.services.totp")


def _get_fernet() -> Fernet:
    """Build a Fernet cipher from the configured encryption key.

    Falls back to a key derived from SECRET_KEY via SHA-256 if no
    explicit TOTP_SECRET_ENCRYPTION_KEY is set.
    """
    key = settings.TOTP_SECRET_ENCRYPTION_KEY
    if not key:
        key = base64.urlsafe_b64encode(
            hashlib.sha256(settings.SECRET_KEY.encode()).digest()
        ).decode()
    if isinstance(key, str):
        key = key.encode()
    return Fernet(key)


def _hash_recovery_code(raw: str) -> str:
    """Return SHA-256 hex digest of a recovery code."""
    return hashlib.sha256(raw.encode()).hexdigest()


class TOTPService:
    """TOTP two-factor authentication service."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.user_repo = UserRepository(db)

    # ------------------------------------------------------------------
    # Enroll
    # ------------------------------------------------------------------

    async def enroll(self, user: User) -> TOTPEnrollResponse:
        """Generate a new TOTP secret and return enrollment data.

        The secret is encrypted and stored on the user record (pending).
        The user must call verify_and_activate to complete enrollment.
        """
        secret = pyotp.random_base32()
        provisioning_uri = pyotp.totp.TOTP(secret).provisioning_uri(
            name=user.email,
            issuer_name=settings.TOTP_ISSUER_NAME,
        )

        # Encrypt and store
        fernet = _get_fernet()
        encrypted = fernet.encrypt(secret.encode()).decode()
        user.totp_secret = encrypted
        await self.db.commit()

        # Generate QR code as base64 data URI
        qr = qrcode.make(provisioning_uri)
        buf = io.BytesIO()
        qr.save(buf, format="PNG")
        qr_b64 = base64.b64encode(buf.getvalue()).decode()
        qr_data_uri = f"data:image/png;base64,{qr_b64}"

        return TOTPEnrollResponse(
            secret=secret,
            provisioning_uri=provisioning_uri,
            qr_code=qr_data_uri,
        )

    # ------------------------------------------------------------------
    # Verify code (general purpose)
    # ------------------------------------------------------------------

    def verify_code(self, user: User, code: str) -> bool:
        """Verify a 6-digit TOTP code against the user's stored secret.

        Returns True if valid. Does not modify any DB state.
        """
        if not user.totp_secret:
            return False

        fernet = _get_fernet()
        try:
            decrypted = fernet.decrypt(user.totp_secret.encode()).decode()
        except Exception:
            logger.error("Failed to decrypt TOTP secret for user %s", user.id)
            return False

        totp = pyotp.TOTP(decrypted)
        return totp.verify(code, valid_window=1)

    # ------------------------------------------------------------------
    # Verify & activate (complete enrollment)
    # ------------------------------------------------------------------

    async def verify_and_activate(
        self,
        user: User,
        code: str,
    ) -> TOTPVerifyResponse:
        """Verify the TOTP code and activate 2FA for the user.

        On success:
          - Sets user.totp_enabled = True
          - Generates 10 recovery codes (SHA-256 hashed)
          - Returns recovery codes in response (shown ONCE)

        Returns TOTPVerifyResponse with recovery_codes populated on
        first activation.
        """
        if not self.verify_code(user, code):
            raise_unauthorized(E401006, "Invalid TOTP code")

        user.totp_enabled = True
        user.totp_verified_at = datetime.now(tz=timezone.utc)

        # Invalidate all previous unused recovery codes for this user
        # so that only the new 10 codes are valid after re-enrollment.
        await self.db.execute(
            delete(TOTPRecoveryCode).where(
                TOTPRecoveryCode.user_id == user.id,
                TOTPRecoveryCode.used_at.is_(None),
            )
        )

        # Generate 10 recovery codes
        raw_codes: list[str] = []
        for _ in range(10):
            raw = secrets.token_urlsafe(6)
            raw_codes.append(raw)
            code_hash = _hash_recovery_code(raw)
            rc = TOTPRecoveryCode(
                user_id=user.id,
                code_hash=code_hash,
            )
            self.db.add(rc)

        await self.db.commit()

        return TOTPVerifyResponse(
            verified=True,
            recovery_codes=raw_codes,
        )

    # ------------------------------------------------------------------
    # Verify session (2FA check during login flow)
    # ------------------------------------------------------------------

    async def verify_session(
        self,
        session: AuthSession,
        user: User,
        code: str,
    ) -> bool:
        """Verify a TOTP code and mark an existing session as 2fa-verified.

        Must be called with a valid session (from an active login flow).
        """
        if not self.verify_code(user, code):
            return False

        session.is_2fa_verified = True
        session.twofactor_verified_at = datetime.now(tz=timezone.utc)
        await self.db.commit()
        return True

    # ------------------------------------------------------------------
    # Recover (reset TOTP via recovery code)
    # ------------------------------------------------------------------

    async def recover(
        self,
        user: User,
        recovery_code: str,
    ) -> TOTPRecoveryResponse:
        """Use a recovery code to disable TOTP.

        On success:
          - Marks the recovery code as used
          - Clears user.totp_secret
          - Sets user.totp_enabled = False
          - User must re-enroll to set up TOTP again

        Returns TOTPRecoveryResponse with success status.
        """
        code_hash = _hash_recovery_code(recovery_code)

        stmt = select(TOTPRecoveryCode).where(
            TOTPRecoveryCode.user_id == user.id,
            TOTPRecoveryCode.code_hash == code_hash,
            TOTPRecoveryCode.used_at.is_(None),
        )
        result = await self.db.execute(stmt)
        rc: Optional[TOTPRecoveryCode] = result.scalars().first()

        if rc is None:
            raise_unauthorized(
                E401006,
                "Invalid or already used recovery code",
            )

        rc.used_at = datetime.now(tz=timezone.utc)
        user.totp_secret = None
        user.totp_enabled = False
        await self.db.commit()

        return TOTPRecoveryResponse(
            success=True,
            message="TOTP has been reset. Please enroll again.",
        )
