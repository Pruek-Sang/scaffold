"""
Integration tests for TOTP endpoints — /auth/totp/enroll, /auth/totp/verify,
/auth/totp/recover.

All tests connect to REAL Neon DB (when DATABASE_URL is set).
Uses the existing @pytest.mark.skipif pattern.

CRITICAL: All test data uses unique prefixes/tags for cleanup.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _create_user_and_get_token(
    test_session: AsyncSession,
    email: str,
    password: str = "TestPassTOTP123!",
    role_name: str = "Project Owner",
) -> tuple[dict[str, Any], str]:
    """Create a user, return (user_data, access_token)."""
    from app.services.auth import AuthService
    from app.schemas.auth import RegisterRequest

    service = AuthService(test_session)
    user = await service.register(
        RegisterRequest(email=email, password=password, display_name=f"TOTP Test {email[:8]}")
    )

    from app.auth.jwt import create_access_token
    from app.models.admin import UserRole, Role
    from sqlalchemy import select

    stmt = select(UserRole).where(UserRole.user_id == user.id)
    result = await test_session.execute(stmt)
    roles = result.scalars().all()
    role_names = []
    for ur in roles:
        r_stmt = select(Role).where(Role.id == ur.role_id)
        r_result = await test_session.execute(r_stmt)
        role = r_result.scalars().first()
        if role:
            role_names.append(role.name)

    token = create_access_token(
        user_id=str(user.id),
        role_names=role_names,
    )
    return {"id": user.id, "email": email, "password": password}, token


async def _cleanup_user(db: AsyncSession, email: str) -> None:
    """Delete user by email."""
    from app.models.admin import User
    from sqlalchemy import select

    stmt = select(User).where(User.email == email)
    result = await db.execute(stmt)
    user = result.scalars().first()
    if user:
        await db.delete(user)
        await db.commit()


def _unique_email(prefix: str = "test_totp") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@scaffold-test.dev"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestTOTPEnroll:
    """POST /auth/totp/enroll"""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-POOL-RACE: asyncpg connection pool race in test fixtures. Owner: @cipher. Ticket: TD-005. Closes when: conftest uses transaction-rollback fixture, passes 50x.",
    )
    async def test_totp_enroll_returns_qr_code(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """Enrolling in TOTP returns secret, provisioning_uri, and qr_code."""
        email = _unique_email("test_totp_enroll_qr")
        user_data: dict[str, Any] | None = None
        token: str | None = None

        try:
            user_data, token = await _create_user_and_get_token(test_session, email)
            resp = await async_client.post(
                "/api/v1/auth/totp/enroll",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert "secret" in data
            assert len(data["secret"]) > 10
            assert "provisioning_uri" in data
            assert email in data["provisioning_uri"]
            assert "qr_code" in data
            assert data["qr_code"].startswith("data:image/png;base64,")
        finally:
            if user_data:
                await _cleanup_user(test_session, user_data["email"])


class TestTOTPVerify:
    """POST /auth/totp/verify"""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-POOL-RACE: asyncpg connection pool race in test fixtures. Owner: @cipher. Ticket: TD-005. Closes when: conftest uses transaction-rollback fixture, passes 50x.",
    )
    async def test_totp_verify_activates_and_returns_recovery_codes(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """Verifying TOTP activates 2FA and returns recovery codes."""
        email = _unique_email("test_totp_verify_active")
        user_data: dict[str, Any] | None = None
        token: str | None = None

        try:
            user_data, token = await _create_user_and_get_token(test_session, email)

            # Enroll first
            enroll_resp = await async_client.post(
                "/api/v1/auth/totp/enroll",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert enroll_resp.status_code == 200
            secret = enroll_resp.json()["secret"]

            # Generate valid TOTP code
            import pyotp
            totp = pyotp.TOTP(secret)
            valid_code = totp.now()

            # Verify
            verify_resp = await async_client.post(
                "/api/v1/auth/totp/verify",
                headers={"Authorization": f"Bearer {token}"},
                json={"code": valid_code},
            )
            assert verify_resp.status_code == 200
            data = verify_resp.json()
            assert data["verified"] is True
            assert data["recovery_codes"] is not None
            assert len(data["recovery_codes"]) == 10

            # Verify DB state
            from app.models.admin import User
            from sqlalchemy import select

            stmt = select(User).where(User.email == email)
            result = await test_session.execute(stmt)
            user = result.scalars().first()
            assert user is not None
            assert user.totp_enabled is True
        finally:
            if user_data:
                await _cleanup_user(test_session, user_data["email"])


class TestTOTPRecovery:
    """POST /auth/totp/recover"""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-POOL-RACE: asyncpg connection pool race in test fixtures. Owner: @cipher. Ticket: TD-005. Closes when: conftest uses transaction-rollback fixture, passes 50x.",
    )
    async def test_totp_recovery_resets_totp(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """Using a recovery code resets TOTP (enabled → disabled)."""
        email = _unique_email("test_totp_recovery_reset")
        user_data: dict[str, Any] | None = None
        token: str | None = None

        try:
            user_data, token = await _create_user_and_get_token(test_session, email)

            # Enroll
            enroll_resp = await async_client.post(
                "/api/v1/auth/totp/enroll",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert enroll_resp.status_code == 200
            secret = enroll_resp.json()["secret"]

            # Verify with valid code to get recovery codes
            import pyotp
            totp = pyotp.TOTP(secret)
            valid_code = totp.now()

            verify_resp = await async_client.post(
                "/api/v1/auth/totp/verify",
                headers={"Authorization": f"Bearer {token}"},
                json={"code": valid_code},
            )
            assert verify_resp.status_code == 200
            recovery_codes = verify_resp.json()["recovery_codes"]
            assert len(recovery_codes) == 10

            # Use the first recovery code
            recover_resp = await async_client.post(
                "/api/v1/auth/totp/recover",
                json={"recovery_code": recovery_codes[0]},
            )
            assert recover_resp.status_code == 200
            recover_data = recover_resp.json()
            assert recover_data["success"] is True

            # Verify DB state — TOTP should be disabled
            from app.models.admin import User
            from sqlalchemy import select

            stmt = select(User).where(User.email == email)
            result = await test_session.execute(stmt)
            user = result.scalars().first()
            assert user is not None
            assert user.totp_enabled is False
            assert user.totp_secret is None
        finally:
            if user_data:
                await _cleanup_user(test_session, user_data["email"])
