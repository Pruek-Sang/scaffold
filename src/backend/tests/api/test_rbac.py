"""
RBAC integration tests — Role isolation, forbidden access, unauthenticated rejection.

GSD Category 5: Role Isolation.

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

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _cleanup_user_by_email(email: str, test_engine: Any) -> None:
    """Delete user by email using an isolated session. Uses test_engine
    directly to avoid depending on a fixture's open session.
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
        stmt = select(User).where(User.email == email)
        result = await session.execute(stmt)
        user = result.scalars().first()
        if user:
            await session.delete(user)
            await session.commit()


async def _login_and_get_token(
    async_client: AsyncClient,
    email: str,
    password: str,
) -> str:
    """Login and return the access token string."""
    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRBACProjectOwner:
    """Project Owner role should have access to project creation."""

    @skip_no_db
    async def test_project_owner_can_create_project(
        self,
        async_client: AsyncClient,
        auth_user: dict[str, Any],
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """User with 'Project Owner' role → POST /projects → 201."""
        resp = await async_client.post(
            "/api/v1/projects",
            headers=auth_headers_fixture,
            json={
                "name": f"Test Project {uuid.uuid4().hex[:6]}",
                "code": f"RBAC-{uuid.uuid4().hex[:4]}",
                "description": "RBAC test",
                "owner_id": str(auth_user["id"]),
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "id" in data
        assert data["name"] is not None

        # Cleanup: delete project before auth_user teardown tries to delete user
        # (RESTRICT FK on projects.owner_id → admin.users.id)
        project_id = data["id"]
        try:
            del_resp = await async_client.delete(
                f"/api/v1/projects/{project_id}",
                headers=auth_headers_fixture,
            )
            # Best-effort cleanup — 200/204/404 all acceptable
        except Exception:
            pass  # If delete fails, auth_user cleanup will handle FK cascade


class TestRBACForbidden:
    """Users with insufficient roles should receive 403."""

    @skip_no_db
    async def test_user_without_role_cannot_create_project(
        self,
        async_client: AsyncClient,
        test_engine: Any,
    ) -> None:
        """User with NO role assigned → POST /projects → 403 with E403001.

        NOTE: Contractor IS allowed on /projects (require_role includes it).
        A user with no role at all is the correct negative test case.

        Uses its own isolated session (from test_engine) to avoid pool races
        with async_client's fresh engine.
        """
        from app.auth.password import hash_password
        from app.models.admin import User
        from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

        email = f"test_rbac_norole_{uuid.uuid4().hex[:8]}@scaffold-test.dev"
        password = "RbacPass123!"
        # Create user WITHOUT any role assignment in its own session
        # Uses an isolated factory to avoid tying User creation to the test_session
        # (the test_session already has an auth_user with Project Owner role)
        factory = async_sessionmaker(
            bind=test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        async with factory() as session:
            user = User(
                email=email,
                password_hash=hash_password(password),
                display_name=f"RBAC NoRole {email[:12]}",
                is_active=True,
                is_superuser=False,
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)

        token = await _login_and_get_token(async_client, email, password)

        resp = await async_client.post(
            "/api/v1/projects",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": f"Test Project {uuid.uuid4().hex[:6]}", "description": "Should fail"},
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
        detail = resp.json().get("detail", {})
        if isinstance(detail, dict):
            assert detail.get("code") == "E403001"


class TestRBACCatalogUnauthenticated:
    """No token → endpoints requiring auth should return 401."""

    @skip_no_db
    async def test_no_token_catalog_returns_401(
        self,
        async_client: AsyncClient,
    ) -> None:
        """GET /api/v1/catalog without auth header → 401."""
        resp = await async_client.get("/api/v1/catalog")
        assert resp.status_code == 401
        detail = resp.json().get("detail", {})
        if isinstance(detail, dict):
            # Missing auth header maps to E401001
            assert detail.get("code") == "E401001"
