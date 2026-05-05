"""
Integration tests for TOTP endpoints — /auth/totp/enroll, /auth/totp/verify,
/auth/totp/recover.

All tests connect to REAL Neon DB (when DATABASE_URL is set).
Uses the existing @pytest.mark.skipif pattern.

CRITICAL: All test data uses unique prefixes/tags for cleanup.
"""

from __future__ import annotations

import os
from typing import Any

import pytest
from httpx import AsyncClient

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _login_get_token(
    async_client: AsyncClient,
    email: str,
    password: str,
) -> str:
    """Login and return the access token string."""
    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    return resp.json()["access_token"]


async def _get_user_totp_enabled(
    test_engine: Any,
    user_id: Any,
) -> bool:
    """Query the user's totp_enabled flag using an isolated session.
    
    Uses test_engine directly to avoid pool races with async_client.
    """
    from app.models.admin import User
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as session:
        stmt = select(User).where(User.id == user_id)
        result = await session.execute(stmt)
        user = result.scalars().first()
        if user is None:
            return False
        return bool(user.totp_enabled)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

# All TOTP tests use the auth_user fixture (which creates a user in an
# isolated session with try/finally cleanup) instead of directly calling
# AuthService.register(). This avoids asyncpg pool races caused by mixing
# direct DB sessions with httpx HTTP requests against async_client.


class TestTOTPEnroll:
    """POST /auth/totp/enroll"""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-POOL-RACE: asyncpg pool race on ephemeral CI PG. Owner: @cipher. Ticket: TD-005. Closes when: conftest fixture isolation resolved.",
    )
    async def test_totp_enroll_returns_qr_code(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
    ) -> None:
        """Enrolling in TOTP returns secret, provisioning_uri, and qr_code."""
        token = await _login_get_token(
            async_client, auth_user["email"], auth_user["password"],
        )
        resp = await async_client.post(
            "/api/v1/auth/totp/enroll",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "secret" in data
        assert len(data["secret"]) > 10
        assert "provisioning_uri" in data
        assert auth_user["email"] in data["provisioning_uri"]
        assert "qr_code" in data
        assert data["qr_code"].startswith("data:image/png;base64,")


class TestTOTPVerify:
    """POST /auth/totp/verify"""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-POOL-RACE: asyncpg pool race on ephemeral CI PG. Owner: @cipher. Ticket: TD-005. Closes when: conftest fixture isolation resolved.",
    )
    async def test_totp_verify_activates_and_returns_recovery_codes(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
        test_engine: Any,
    ) -> None:
        """Verifying TOTP activates 2FA and returns recovery codes."""
        token = await _login_get_token(
            async_client, auth_user["email"], auth_user["password"],
        )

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

        # Verify DB state using isolated session to avoid pool races
        totp_enabled = await _get_user_totp_enabled(test_engine, auth_user["id"])
        assert totp_enabled is True, "TOTP should be enabled after verify"


class TestTOTPRecovery:
    """POST /auth/totp/recover"""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-POOL-RACE: asyncpg pool race on ephemeral CI PG. Owner: @cipher. Ticket: TD-005. Closes when: conftest fixture isolation resolved.",
    )
    async def test_totp_recovery_resets_totp(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
        test_engine: Any,
    ) -> None:
        """Using a recovery code resets TOTP (enabled → disabled)."""
        token = await _login_get_token(
            async_client, auth_user["email"], auth_user["password"],
        )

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

        # Confirm TOTP is enabled before recovery
        totp_enabled_before = await _get_user_totp_enabled(test_engine, auth_user["id"])
        assert totp_enabled_before is True

        # Use the first recovery code
        recover_resp = await async_client.post(
            "/api/v1/auth/totp/recover",
            json={"recovery_code": recovery_codes[0]},
        )
        assert recover_resp.status_code == 200
        recover_data = recover_resp.json()
        assert recover_data["success"] is True

        # Verify DB state using isolated session — TOTP should be disabled
        totp_enabled = await _get_user_totp_enabled(test_engine, auth_user["id"])
        assert totp_enabled is False, "TOTP should be disabled after recovery"
