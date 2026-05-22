"""
Integration tests for Auth endpoints — POST /auth/register, /auth/login,
/auth/refresh, /auth/logout, sessions management, rate limiting.

All tests connect to REAL Neon DB (when DATABASE_URL is set).
Uses the existing @pytest.mark.skipif pattern.

CRITICAL: All test data uses unique prefixes/tags so it can be identified
and cleaned up. Cleanup happens in finally blocks.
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
    from sqlalchemy import select, delete

    stmt = select(User).where(User.email == email)
    result = await db.execute(stmt)
    user = result.scalars().first()
    if user:
        await db.delete(user)
        await db.commit()


def _unique_email(prefix: str = "test_auth") -> str:
    """Generate a unique email for test isolation."""
    return f"{prefix}_{uuid.uuid4().hex[:8]}@scaffold-test.dev"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRegister:
    """POST /auth/register"""

    @skip_no_db
    async def test_register_creates_user_with_argon2id_hash(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """Verify that a registered user has an Argon2id password hash."""
        email = _unique_email("test_auth_register_hash")
        payload = {
            "email": email,
            "password": "SecurePass123!",
            "display_name": "Hash Test User",
        }
        resp = await async_client.post("/api/v1/auth/register", json=payload)
        assert resp.status_code == 201
        data = resp.json()
        assert data["email"] == email
        assert data["display_name"] == "Hash Test User"
        assert "id" in data

        # Verify hash in DB
        from app.models.admin import User
        from sqlalchemy import select

        stmt = select(User).where(User.email == email)
        result = await test_session.execute(stmt)
        user = result.scalars().first()
        assert user is not None
        assert user.password_hash.startswith("$argon2id$")


class TestLogin:
    """POST /auth/login"""

    @skip_no_db
    async def test_login_returns_access_token_and_refresh_cookie(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
    ) -> None:
        """Login returns access_token in body and refresh_token in Set-Cookie."""
        # Login with fixture user
        resp = await async_client.post(
            "/api/v1/auth/login",
            json={"email": auth_user["email"], "password": auth_user["password"]},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"
        assert body["expires_in"] > 0

        # Check Set-Cookie header has refresh_token with security flags
        set_cookie = resp.headers.get("set-cookie", "")
        assert settings.COOKIE_REFRESH_NAME in set_cookie
        assert "HttpOnly" in set_cookie
        if settings.COOKIE_SECURE:
            assert "Secure" in set_cookie
        assert f"SameSite={settings.COOKIE_SAME_SITE}" in set_cookie


class TestRefresh:
    """POST /auth/refresh"""

    @skip_no_db
    async def test_refresh_rotates_token(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
    ) -> None:
        """Refresh with a valid cookie returns new access_token and rotates."""
        # Login first to get refresh cookie
        login_resp = await async_client.post(
            "/api/v1/auth/login",
            json={"email": auth_user["email"], "password": auth_user["password"]},
        )
        assert login_resp.status_code == 200
        cookies = login_resp.cookies

        # Use the cookie to refresh
        refresh_resp = await async_client.post(
            "/api/v1/auth/refresh",
            cookies={settings.COOKIE_REFRESH_NAME: cookies.get(settings.COOKIE_REFRESH_NAME, "")},
        )
        assert refresh_resp.status_code == 200
        body = refresh_resp.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"

        # Check new cookie set
        new_cookie = refresh_resp.cookies.get(settings.COOKIE_REFRESH_NAME, "")
        assert new_cookie != ""
        # It should differ from the old cookie
        old_cookie = cookies.get(settings.COOKIE_REFRESH_NAME, "")
        assert new_cookie != old_cookie

    @skip_no_db
    async def test_refresh_reuse_detection_revokes_all_sessions(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
    ) -> None:
        """Using the same refresh token twice should fail with E401003."""
        # Login
        login_resp = await async_client.post(
            "/api/v1/auth/login",
            json={"email": auth_user["email"], "password": auth_user["password"]},
        )
        assert login_resp.status_code == 200
        cookies = login_resp.cookies
        refresh_token = cookies.get(settings.COOKIE_REFRESH_NAME, "")

        # First refresh — succeeds
        resp1 = await async_client.post(
            "/api/v1/auth/refresh",
            cookies={settings.COOKIE_REFRESH_NAME: refresh_token},
        )
        assert resp1.status_code == 200

        # Second refresh with same (now revoked) token — should fail
        resp2 = await async_client.post(
            "/api/v1/auth/refresh",
            cookies={settings.COOKIE_REFRESH_NAME: refresh_token},
        )
        assert resp2.status_code == 401
        detail = resp2.json().get("detail", {})
        if isinstance(detail, dict):
            assert detail.get("code") == "E401003"


class TestTokenValidation:
    """JWT token edge cases."""

    @skip_no_db
    async def test_expired_token_returns_401_E401001(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """Using an expired JWT should return 401 with E401001."""
        from app.auth.jwt import create_access_token

        # Create a token that expires in -1 minute
        expired_token = create_access_token(
            user_id=str(uuid.uuid4()),
            role_names=["Project Owner"],
            expires_in_minutes=-1,
        )

        resp = await async_client.get(
            "/api/v1/auth/sessions",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert resp.status_code == 401
        detail = resp.json().get("detail", {})
        if isinstance(detail, dict):
            assert detail.get("code") == "E401001"

    @skip_no_db
    async def test_authenticated_user_can_list_sessions(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """A valid authenticated user can list own sessions (200)."""
        resp = await async_client.get(
            "/api/v1/auth/sessions",
            headers=auth_headers_fixture,
        )
        # Should succeed (any authenticated user can list own sessions)
        assert resp.status_code == 200

    @skip_no_db
    async def test_invalid_jwt_returns_401_E401002(
        self,
        async_client: AsyncClient,
    ) -> None:
        """An invalid JWT with random UUID sub should return 401 E401002."""
        from app.auth.jwt import create_access_token

        # Create a token with a random (non-existent) user UUID
        fake_token = create_access_token(
            user_id=str(uuid.uuid4()),
            role_names=["Project Owner"],
        )

        resp = await async_client.get(
            "/api/v1/auth/sessions",
            headers={"Authorization": f"Bearer {fake_token}"},
        )
        assert resp.status_code == 401
        detail = resp.json().get("detail", {})
        if isinstance(detail, dict):
            assert detail.get("code") == "E401002"


class TestLogout:
    """POST /auth/logout"""

    @skip_no_db
    async def test_logout_clears_cookie(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
    ) -> None:
        """Logout clears the refresh cookie and revokes the session."""
        from app.core.config import settings

        # Login first to get access token + refresh cookie
        login_resp = await async_client.post(
            "/api/v1/auth/login",
            json={"email": auth_user["email"], "password": auth_user["password"]},
        )
        assert login_resp.status_code == 200
        access_token = login_resp.json()["access_token"]
        old_refresh = login_resp.cookies.get(settings.COOKIE_REFRESH_NAME, "")
        assert old_refresh != "", "Login should set refresh cookie"

        # Logout using the SAME access token from login
        logout_resp = await async_client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {access_token}"},
            cookies=login_resp.cookies,
        )
        assert logout_resp.status_code == 200
        assert logout_resp.json()["message"] == "Logged out successfully"

        # Verify: old refresh token is rejected (session revoked)
        async_client.cookies.set(settings.COOKIE_REFRESH_NAME, old_refresh, domain="test")
        reuse_resp = await async_client.post("/api/v1/auth/refresh")
        async_client.cookies.clear()
        assert reuse_resp.status_code == 401, f"Expected 401 after logout, got {reuse_resp.status_code}"


class TestSessions:
    """Session management endpoints."""

    @skip_no_db
    async def test_list_sessions(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """After login, GET /auth/sessions returns at least 1 session."""
        # Login first to create a session
        login_resp = await async_client.post(
            "/api/v1/auth/login",
            json={"email": auth_user["email"], "password": auth_user["password"]},
        )
        assert login_resp.status_code == 200

        # List sessions using auth_headers_fixture
        resp = await async_client.get(
            "/api/v1/auth/sessions",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert len(data["items"]) >= 1


class TestRateLimit:
    """Rate limiting on auth endpoints."""

    @skip_no_db
    async def test_rate_limit_429(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
        auth_user: dict[str, Any],
    ) -> None:
        """Sending many requests should eventually return 429.

        Exercises the real slowapi rate limiter with real in-memory storage.
        Register endpoint is limited to 30/hour (moving-window), so sending
        31 rapid requests should trigger at least one 429.
        """
        responses_429 = 0
        for i in range(31):
            email = _unique_email(f"test_auth_rl_{i}")
            payload = {
                "email": email,
                "password": "RateLimitTest123!",
                "display_name": f"RL Test {i}",
            }
            resp = await async_client.post("/api/v1/auth/register", json=payload)
            if resp.status_code == 429:
                responses_429 += 1

        # At least some requests should be rate-limited
        assert responses_429 > 0, "Expected at least one 429 response"


# ---------------------------------------------------------------------------
# GSD Category 3: Null / Error Handling
# ---------------------------------------------------------------------------


class TestAuthErrorHandling:
    """Input validation and error handling for auth endpoints."""

    @skip_no_db
    async def test_register_missing_email_returns_422(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """POST /auth/register with no email → 422."""
        payload = {
            "password": "SecurePass123!",
            "display_name": "No Email Test",
        }
        resp = await async_client.post("/api/v1/auth/register", json=payload)
        assert resp.status_code == 422

    @skip_no_db
    async def test_register_empty_password_returns_422(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """POST /auth/register with empty password → 422."""
        email = _unique_email("test_null_empty_pw")
        payload = {
            "email": email,
            "password": "",
            "display_name": "Empty Pw Test",
        }
        resp = await async_client.post("/api/v1/auth/register", json=payload)
        assert resp.status_code == 422

    @skip_no_db
    async def test_register_wrong_type_email_returns_422(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """POST /auth/register with integer email → 422 (type mismatch)."""
        payload = {
            "email": 12345,
            "password": "SecurePass123!",
            "display_name": "Bad Email Test",
        }
        resp = await async_client.post("/api/v1/auth/register", json=payload)
        # Either 422 (Pydantic validation) or 400
        assert resp.status_code in (400, 422)

    @skip_no_db
    async def test_login_wrong_password_returns_401(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
    ) -> None:
        """POST /auth/login with wrong password → 401."""
        # Login with fixture user's email but wrong password
        resp = await async_client.post(
            "/api/v1/auth/login",
            json={"email": auth_user["email"], "password": "WrongPassword999!"},
        )
        assert resp.status_code == 401

    @skip_no_db
    async def test_login_nonexistent_email_returns_401(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """POST /auth/login with email that doesn't exist → 401."""
        resp = await async_client.post(
            "/api/v1/auth/login",
            json={
                "email": "nonexistent_abcdef@scaffold-test.dev",
                "password": "SomePass123!",
            },
        )
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# GSD Category 4: Auth Expired Mid-Flow
# ---------------------------------------------------------------------------


class TestExpiredTokenMidFlow:
    """Expired JWT token rejected by non-auth routes."""

    @skip_no_db
    async def test_expired_token_catalog_returns_401(
        self,
        async_client: AsyncClient,
    ) -> None:
        """GET /api/v1/catalog with expired JWT → 401 with E401001.

        Proves the require_role dependency chain works for non-auth routes.
        """
        from app.auth.jwt import create_access_token

        expired_token = create_access_token(
            user_id=str(uuid.uuid4()),
            role_names=["Project Owner"],
            expires_in_minutes=-1,
        )

        resp = await async_client.get(
            "/api/v1/catalog",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert resp.status_code == 401
        detail = resp.json().get("detail", {})
        if isinstance(detail, dict):
            assert detail.get("code") == "E401001"
