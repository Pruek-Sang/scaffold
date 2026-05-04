"""
Session isolation integration tests — Multi-device session management.

GSD Category 1: Multi-Session Tests.

Verifies:
  - Different devices get different refresh cookies
  - Listing sessions shows all active sessions
  - Revoking a specific session blocks only that device
  - Other devices remain unaffected after revocation

All tests connect to REAL Neon DB (when DATABASE_URL is set).
Uses the existing @pytest.mark.skipif pattern.

CRITICAL: All test data uses unique prefixes/tags for cleanup.
Cleanup happens in finally blocks.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _cleanup_user(db: AsyncSession, email: str) -> None:
    """Delete user by email (cascades to sessions, roles, etc.)."""
    from app.models.admin import User
    from sqlalchemy import select

    stmt = select(User).where(User.email == email)
    result = await db.execute(stmt)
    user = result.scalars().first()
    if user:
        await db.delete(user)
        await db.commit()


def _unique_email(prefix: str = "test_session") -> str:
    """Generate a unique email for test isolation."""
    return f"{prefix}_{uuid.uuid4().hex[:8]}@scaffold-test.dev"


async def _register_user(
    async_client: AsyncClient,
    test_session: AsyncSession,
    email: str,
    password: str = "SessPass123!",
) -> dict[str, Any]:
    """Register a test user and return user info dict."""
    from app.services.auth import AuthService
    from app.schemas.auth import RegisterRequest

    service = AuthService(test_session)
    user = await service.register(
        RegisterRequest(email=email, password=password, display_name=f"Session {email[:8]}")
    )

    return {"id": user.id, "email": email, "password": password}


async def _device_login(
    async_client: AsyncClient,
    email: str,
    password: str,
    user_agent: str,
) -> dict[str, Any]:
    """Login as a specific device/user-agent and return token + cookies."""
    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
        headers={"User-Agent": user_agent},
    )
    assert resp.status_code == 200, f"Login failed for {user_agent}"
    body = resp.json()
    return {
        "access_token": body["access_token"],
        "cookies": dict(resp.cookies),
        "refresh_token": resp.cookies.get(settings.COOKIE_REFRESH_NAME, ""),
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestSessionIsolation:
    """Multi-device session isolation tests."""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-POOL-RACE: asyncpg connection pool race in test fixtures. Owner: @cipher. Ticket: TD-005. Closes when: conftest uses transaction-rollback fixture, passes 50x.",
    )
    async def test_multi_device_sessions(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """Devices A and B get different refresh cookies; revoking A leaves B valid."""
        email = _unique_email("test_session_multi")
        password = "SessMulti123!"
        user_data: dict[str, Any] | None = None

        try:
            # ── Setup: register a user ──────────────────────────────────
            user_data = await _register_user(async_client, test_session, email, password)

            # ── Step 1: Login on device A ───────────────────────────────
            device_a = await _device_login(
                async_client, email, password,
                user_agent="DeviceA/1.0",
            )

            # ── Step 2: Login on device B ───────────────────────────────
            device_b = await _device_login(
                async_client, email, password,
                user_agent="DeviceB/2.0",
            )

            # Verify different refresh tokens
            assert device_a["refresh_token"] != "", "Device A should have a refresh token"
            assert device_b["refresh_token"] != "", "Device B should have a refresh token"
            assert device_a["refresh_token"] != device_b["refresh_token"], (
                "Devices A and B should have different refresh tokens"
            )

            # ── Step 3: List sessions — expect at least 2 ───────────────
            list_resp = await async_client.get(
                "/api/v1/auth/sessions",
                headers={"Authorization": f"Bearer {device_a['access_token']}"},
            )
            assert list_resp.status_code == 200
            sessions_data = list_resp.json()
            assert sessions_data["total"] >= 2, (
                f"Expected at least 2 sessions, got {sessions_data['total']}"
            )
            assert len(sessions_data["items"]) >= 2

            # Find session IDs for A and B (identify by user-agent)
            session_a_id: str | None = None
            session_b_id: str | None = None
            for session in sessions_data["items"]:
                ua = (session.get("user_agent") or "").lower()
                if "devicea" in ua:
                    session_a_id = session["id"]
                elif "deviceb" in ua:
                    session_b_id = session["id"]

            assert session_a_id is not None, "Device A session not found in listing"
            assert session_b_id is not None, "Device B session not found in listing"

            # ── Step 4: Revoke session for device A ─────────────────────
            revoke_resp = await async_client.delete(
                f"/api/v1/auth/sessions/{session_a_id}",
                headers={"Authorization": f"Bearer {device_a['access_token']}"},
            )
            assert revoke_resp.status_code == 200

            # ── Step 5: Device A tries refresh — should be 401 ──────────
            refresh_a_resp = await async_client.post(
                "/api/v1/auth/refresh",
                cookies={settings.COOKIE_REFRESH_NAME: device_a["refresh_token"]},
            )
            assert refresh_a_resp.status_code == 401, (
                "Device A should be rejected after session revocation"
            )

            # ── Step 6: Device B tries refresh — should still be 200 ────
            refresh_b_resp = await async_client.post(
                "/api/v1/auth/refresh",
                cookies={settings.COOKIE_REFRESH_NAME: device_b["refresh_token"]},
            )
            assert refresh_b_resp.status_code == 200, (
                "Device B should still be able to refresh after A's session revocation"
            )
            refreshed_body = refresh_b_resp.json()
            assert "access_token" in refreshed_body

        finally:
            if user_data:
                await _cleanup_user(test_session, user_data["email"])
