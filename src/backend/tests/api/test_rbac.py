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


@skip_no_db
async def test_sales_member_can_preview_layout_but_cannot_revise_and_non_member_gets_404(
    async_client: AsyncClient,
    auth_user: dict[str, Any],
    auth_headers_fixture: dict[str, str],
    test_engine: Any,
) -> None:
    """CP2 (#139) server-side RBAC + read-only layout-preview + stale revision 409."""
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from app.models.bim_core import ProjectMember
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    sales_email = f"test_sales_{uuid.uuid4().hex[:8]}@scaffold-test.dev"
    outsider_email = f"test_outsider_{uuid.uuid4().hex[:8]}@scaffold-test.dev"
    pw = "SalesPass123!"
    project_id: str | None = None

    try:
        # 1. Owner creates a MUJI project + spec v1 + spec v2
        proj_resp = await async_client.post(
            "/api/v1/projects",
            headers=auth_headers_fixture,
            json={
                "name": f"CP2 Sales RBAC {uuid.uuid4().hex[:6]}",
                "code": f"CP2-{uuid.uuid4().hex[:4]}",
                "owner_id": str(auth_user["id"]),
            },
        )
        assert proj_resp.status_code == 201, proj_resp.text
        project_id = proj_resp.json()["id"]

        spec_payload = {
            "spec_json": {
                "brief_configuration": {
                    "pilot_layout": {
                        "archetype_id": "SC-1F-MUJI",
                        "catalog_version": "1.0.1",
                        "area_policy": "measured_preliminary",
                        "mirror_x": False,
                        "frame_study": "fixed-frame-1217-v1",
                    }
                }
            },
            "source_type": "manual",
        }
        s1_resp = await async_client.post(
            f"/api/v1/projects/{project_id}/specs",
            headers=auth_headers_fixture,
            json=spec_payload,
        )
        assert s1_resp.status_code == 201, s1_resp.text
        spec_v1_id = s1_resp.json()["id"]

        s2_resp = await async_client.post(
            f"/api/v1/projects/{project_id}/specs",
            headers=auth_headers_fixture,
            json=spec_payload,
        )
        assert s2_resp.status_code == 201, s2_resp.text
        spec_v2_id = s2_resp.json()["id"]

        # 2. Seed a Contractor user who is a `sales` ProjectMember and an outsider user
        async with factory() as session:
            contractor_role = (
                await session.execute(select(Role).where(Role.name == "Contractor"))
            ).scalars().first()
            sales_u = User(
                email=sales_email,
                password_hash=hash_password(pw),
                display_name="Sales Member",
                is_active=True,
                is_superuser=False,
            )
            outsider_u = User(
                email=outsider_email,
                password_hash=hash_password(pw),
                display_name="Outsider User",
                is_active=True,
                is_superuser=False,
            )
            session.add_all([sales_u, outsider_u])
            await session.flush()
            if contractor_role is not None:
                session.add_all([
                    UserRole(user_id=sales_u.id, role_id=contractor_role.id),
                    UserRole(user_id=outsider_u.id, role_id=contractor_role.id),
                ])
            session.add(
                ProjectMember(
                    project_id=uuid.UUID(project_id),
                    user_id=sales_u.id,
                    role="sales",
                )
            )
            await session.commit()

        sales_token = await _login_and_get_token(async_client, sales_email, pw)
        outsider_token = await _login_and_get_token(async_client, outsider_email, pw)
        sales_hdr = {"Authorization": f"Bearer {sales_token}"}
        outsider_hdr = {"Authorization": f"Bearer {outsider_token}"}

        # 3. Sales member CAN call read-only layout-preview (200) without mutating DB
        prev = await async_client.post(
            f"/api/v1/projects/{project_id}/specs/{spec_v2_id}/layout-preview",
            headers=sales_hdr,
            json={"target_bedrooms": 2, "target_bathrooms": 2, "target_parking_count": 1},
        )
        assert prev.status_code == 200, prev.text
        body = prev.json()
        assert body["status"] == "FEASIBLE"
        assert body["area_summary"]["bedroom_count"] == 2
        assert body["pricing_status"] == "DRAFT_UNPRICED_REQUIRES_DESIGN_RUN"
        assert body["scope"] == "ROOM_RECTANGLES_ONLY"
        assert body["constraint_checks"]["independent_circulation"] is None
        for version, edits, expected in (
            (spec_v1_id, {}, 409),
            (spec_v2_id, {"source_run_id": "bad-id"}, 422),
            (spec_v2_id, {"source_run_id": str(uuid.uuid4())}, 404),
            (spec_v2_id, {"mirror_x": True}, 409),
            (spec_v2_id, {"swap": ["LIV-01", "DIN-01"]}, 409),
        ):
            denied = await async_client.post(
                f"/api/v1/projects/{project_id}/specs/{version}/layout-preview",
                headers=sales_hdr, json={"target_bedrooms": 2, **edits},
            )
            assert denied.status_code == expected, denied.text

        # 4. Sales member is FORBIDDEN (403) from revising or patching specs / company policies
        rev_denied = await async_client.post(
            f"/api/v1/projects/{project_id}/specs/{spec_v2_id}/revise",
            headers=sales_hdr,
            json={"edits": {"brief_configuration.layout_policy.max_bedrooms": 6}},
        )
        assert rev_denied.status_code == 403, rev_denied.text
        commit_denied = await async_client.post(
            f"/api/v1/projects/{project_id}/specs/{spec_v2_id}/layout-commit",
            headers=sales_hdr,
            json={"swap": ["LIV-01", "DIN-01"], "source_run_id": str(uuid.uuid4()),
                  "draft_id": body["draft_id"], "source_fingerprint": body["source_fingerprint"]},
        )
        assert commit_denied.status_code == 403, commit_denied.text

        patch_denied = await async_client.patch(
            f"/api/v1/projects/{project_id}/specs/{spec_v2_id}",
            headers=sales_hdr,
            json={"status": "approved"},
        )
        assert patch_denied.status_code == 403, patch_denied.text

        # 5. Outsider non-member receives 404 (no project existence leak)
        outsider_resp = await async_client.post(
            f"/api/v1/projects/{project_id}/specs/{spec_v2_id}/layout-preview",
            headers=outsider_hdr,
            json={"target_bedrooms": 2},
        )
        assert outsider_resp.status_code == 404, outsider_resp.text

        # 6. Owner attempting to revise stale spec v1 receives 409 Conflict
        stale_resp = await async_client.post(
            f"/api/v1/projects/{project_id}/specs/{spec_v1_id}/revise",
            headers=auth_headers_fixture,
            json={"edits": {"program.bedroom_count": 3}},
        )
        assert stale_resp.status_code == 409, stale_resp.text
        assert stale_resp.json()["detail"]["code"] == "E409002"
    finally:
        if project_id is not None:
            await async_client.delete(
                f"/api/v1/projects/{project_id}",
                headers=auth_headers_fixture,
            )
        await _cleanup_user_by_email(sales_email, test_engine)
        await _cleanup_user_by_email(outsider_email, test_engine)
