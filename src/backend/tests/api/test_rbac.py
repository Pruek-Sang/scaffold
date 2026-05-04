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


def _unique_email(prefix: str = "test_rbac") -> str:
    """Generate a unique email for test isolation."""
    return f"{prefix}_{uuid.uuid4().hex[:8]}@scaffold-test.dev"


async def _create_user_with_role(
    db: AsyncSession,
    email: str,
    password: str,
    role_name: str,
) -> dict[str, Any]:
    """Create a user with a specific role and return user info."""
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from sqlalchemy import select

    password_hash = hash_password(password)
    user = User(
        email=email,
        password_hash=password_hash,
        display_name=f"RBAC {email.split('@')[0]}",
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    await db.flush()

    # Look up role
    stmt = select(Role).where(Role.name == role_name)
    result = await db.execute(stmt)
    role = result.scalars().first()
    if role:
        user_role = UserRole(user_id=user.id, role_id=role.id)
        db.add(user_role)

    await db.commit()
    await db.refresh(user)

    return {"id": user.id, "email": user.email, "password": password, "role": role_name}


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
    @pytest.mark.xfail(
        strict=True,
        reason="XF-AUTH-STATE: Auth test assumes seeded DB state not present in CI ephemeral PG. Owner: @cipher. Ticket: TD-007. Closes when: tests seed own state via fixtures.",
    )
    async def test_project_owner_can_create_project(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """User with 'Project Owner' role → POST /projects → 201."""
        email = _unique_email("test_rbac_po_create")
        password = "RbacPass123!"
        user_data: dict[str, Any] | None = None

        try:
            user_data = await _create_user_with_role(
                test_session, email, password, "Project Owner"
            )
            token = await _login_and_get_token(async_client, email, password)

            resp = await async_client.post(
                "/api/v1/projects",
                headers={"Authorization": f"Bearer {token}"},
                json={"name": f"Test Project {uuid.uuid4().hex[:6]}", "description": "RBAC test"},
            )
            assert resp.status_code == 201
            data = resp.json()
            assert "id" in data
            assert data["name"] is not None
        finally:
            if user_data:
                await _cleanup_user(test_session, user_data["email"])


class TestRBACForbidden:
    """Users with insufficient roles should receive 403."""

    @skip_no_db
    @pytest.mark.xfail(
        strict=True,
        reason="XF-AUTH-STATE: Auth test assumes seeded DB state not present in CI ephemeral PG. Owner: @cipher. Ticket: TD-007. Closes when: tests seed own state via fixtures.",
    )
    async def test_user_without_role_cannot_create_project(
        self,
        async_client: AsyncClient,
        test_session: AsyncSession,
    ) -> None:
        """User with NO role assigned → POST /projects → 403 with E403001.

        NOTE: Contractor IS allowed on /projects (require_role includes it).
        A user with no role at all is the correct negative test case.
        """
        from app.auth.password import hash_password
        from app.models.admin import User

        email = _unique_email("test_rbac_norole")
        password = "RbacPass123!"

        # Create user WITHOUT any role assignment
        user = User(
            email=email,
            password_hash=hash_password(password),
            display_name=f"RBAC NoRole {email[:12]}",
            is_active=True,
            is_superuser=False,
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)

        try:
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
        finally:
            await _cleanup_user(test_session, email)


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
