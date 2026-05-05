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
from typing import Any

import pytest
from httpx import AsyncClient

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

# This test uses the auth_user fixture (which creates a user in an isolated
# session with try/finally cleanup) instead of calling AuthService.register()
# directly. This avoids asyncpg pool races caused by mixing direct DB sessions
# with httpx HTTP requests against async_client.


class TestSessionIsolation:
    """Multi-device session isolation tests."""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-POOL-RACE: asyncpg pool race on ephemeral CI PG. Owner: @cipher. Ticket: TD-005. Closes when: conftest fixture isolation resolved.",
    )
    async def test_multi_device_sessions(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
    ) -> None:
        """Devices A and B get different refresh cookies; revoking A leaves B valid."""
        email = auth_user["email"]
        password = auth_user["password"]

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
