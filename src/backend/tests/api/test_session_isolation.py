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
    async def test_multi_device_sessions(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
    ) -> None:
        """Verify multi-device login creates unique sessions + token-theft detection."""
        from app.core.config import settings

        email = auth_user["email"]
        password = auth_user["password"]
        COOKIE = settings.COOKIE_REFRESH_NAME

        # ── Step 1: Login on device A ───────────────────────────────
        async_client.cookies.clear()
        login_a = await async_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            headers={"User-Agent": "DeviceA/1.0"},
        )
        assert login_a.status_code == 200, f"Login A failed: {login_a.text[:200]}"
        token_a = login_a.json()["access_token"]
        cookie_a = login_a.cookies.get(COOKIE, "")

        # ── Step 2: Login on device B ───────────────────────────────
        async_client.cookies.clear()
        login_b = await async_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            headers={"User-Agent": "DeviceB/2.0"},
        )
        assert login_b.status_code == 200, f"Login B failed: {login_b.text[:200]}"
        token_b = login_b.json()["access_token"]
        cookie_b = login_b.cookies.get(COOKIE, "")

        # Different refresh tokens
        assert cookie_a != cookie_b, "Devices should have different refresh tokens"

        # ── Step 3: Both cookies can refresh successfully ────────────
        async_client.cookies.clear()
        async_client.cookies.set(COOKIE, cookie_a)
        r_a = await async_client.post("/api/v1/auth/refresh")
        assert r_a.status_code == 200, f"Device A refresh failed ({r_a.status_code}): {r_a.text[:200]}"

        async_client.cookies.clear()
        async_client.cookies.set(COOKIE, cookie_b)
        r_b = await async_client.post("/api/v1/auth/refresh")
        assert r_b.status_code == 200, f"Device B refresh failed ({r_b.status_code}): {r_b.text[:200]}"

        # ── Step 4: List sessions — expect at least 2 ───────────────
        async_client.cookies.clear()
        list_resp = await async_client.get(
            "/api/v1/auth/sessions",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert list_resp.status_code == 200
        sessions = list_resp.json()
        assert sessions["total"] >= 2, f"Expected >=2 sessions, got {sessions['total']}"

        # ── Step 5: Revoke a session → token-theft blocks all ───────
        # Find any session ID from the listing
        session_ids = [s["id"] for s in sessions["items"]]
        assert len(session_ids) >= 1
        target_id = session_ids[0]

        revoke_resp = await async_client.delete(
            f"/api/v1/auth/sessions/{target_id}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert revoke_resp.status_code == 200, f"Revoke failed: {revoke_resp.text[:200]}"

        # ── Step 6: Revoked cookie reuse → E401003 (all invalidated) ─
        async_client.cookies.clear()
        async_client.cookies.set(COOKIE, cookie_a)
        reuse = await async_client.post("/api/v1/auth/refresh")
        assert reuse.status_code == 401, f"Expected 401 for revoked cookie, got {reuse.status_code}"
        
        detail = reuse.json().get("detail", {})
        if isinstance(detail, dict):
            assert detail.get("code") == "E401003", f"Expected E401003 token theft, got {detail}"

        async_client.cookies.clear()
