"""
Integration tests for Project CRUD endpoints.

Endpoints:
  POST   /api/v1/projects          — create (201)
  GET    /api/v1/projects          — list (200, paginated)
  GET    /api/v1/projects/{id}     — get by id (200)
  PATCH  /api/v1/projects/{id}     — update (200)
  DELETE /api/v1/projects/{id}     — delete (204)

All tests use auth_headers_fixture for authentication.
project_factory fixture (in conftest) creates test data via API and cleans up.
"""
from __future__ import annotations

import uuid
from typing import Any

import pytest
from httpx import AsyncClient


pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


# ── Tests ────────────────────────────────────────────────────────────────


class TestCreateProject:
    """POST /api/v1/projects"""

    async def test_create_project_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        auth_user: dict[str, Any],
        project_factory,
    ) -> None:
        """Create a project with valid payload returns 201."""
        code = f"PRJ-C-{uuid.uuid4().hex[:4]}"
        proj = await project_factory(code=code, name="Test Project Alpha", status="draft")
        assert proj["code"] == code
        assert proj["name"] == "Test Project Alpha"
        assert proj["status"] == "draft"
        assert proj["owner_id"] == str(auth_user["id"])
        assert "id" in proj
        assert "created_at" in proj

    async def test_create_project_minimal(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        auth_user: dict[str, Any],
        project_factory,
    ) -> None:
        """Create with only required fields — status defaults to 'draft'."""
        code = f"PRJ-M-{uuid.uuid4().hex[:4]}"
        proj = await project_factory(code=code, name="Minimal Project")
        assert proj["status"] == "draft"
        assert proj["code"] == code


class TestListProjects:
    """GET /api/v1/projects"""

    async def test_list_projects_empty(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Listing returns paginated response (may be empty)."""
        resp = await async_client.get("/api/v1/projects", headers=auth_headers_fixture)
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] >= 0

    async def test_list_projects_paginated(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing returns created projects."""
        code1 = f"PRJ-L-{uuid.uuid4().hex[:4]}"
        code2 = f"PRJ-L-{uuid.uuid4().hex[:4]}"
        await project_factory(code=code1, name="List Test 0")
        await project_factory(code=code2, name="List Test 1")
        resp = await async_client.get("/api/v1/projects?limit=10", headers=auth_headers_fixture)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2
        assert len(data["items"]) >= 2


class TestGetProject:
    """GET /api/v1/projects/{project_id}"""

    async def test_get_project_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get existing project returns 200."""
        proj = await project_factory(code=f"PRJ-G-{uuid.uuid4().hex[:4]}", name="Get Test")
        resp = await async_client.get(f"/api/v1/projects/{proj['id']}", headers=auth_headers_fixture)
        assert resp.status_code == 200
        assert resp.json()["id"] == proj["id"]

    async def test_get_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Get non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.get(f"/api/v1/projects/{fake_id}", headers=auth_headers_fixture)
        assert resp.status_code == 404


class TestUpdateProject:
    """PATCH /api/v1/projects/{project_id}"""

    async def test_update_project_name_and_status(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Updating name and status returns the updated project."""
        proj = await project_factory(code=f"PRJ-U-{uuid.uuid4().hex[:4]}", name="Original Name", status="draft")
        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}",
            json={"name": "Updated Name", "status": "active"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Updated Name"
        assert data["status"] == "active"

    async def test_update_project_partial(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Partial update (only name) leaves other fields unchanged."""
        proj = await project_factory(code=f"PRJ-U2-{uuid.uuid4().hex[:4]}", name="Original", status="draft")
        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}",
            json={"name": "Only Name Changed"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Only Name Changed"
        assert resp.json()["status"] == "draft"

    async def test_update_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Updating non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.patch(
            f"/api/v1/projects/{fake_id}",
            json={"name": "Nope"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestDeleteProject:
    """DELETE /api/v1/projects/{project_id}"""

    async def test_delete_project_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Delete existing project returns 204, then 404 on GET."""
        proj = await project_factory(code=f"PRJ-D-{uuid.uuid4().hex[:4]}", name="To Delete")
        resp = await async_client.delete(f"/api/v1/projects/{proj['id']}", headers=auth_headers_fixture)
        assert resp.status_code in (200, 204)
        get_resp = await async_client.get(f"/api/v1/projects/{proj['id']}", headers=auth_headers_fixture)
        assert get_resp.status_code == 404

    async def test_delete_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Delete non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.delete(f"/api/v1/projects/{fake_id}", headers=auth_headers_fixture)
        assert resp.status_code == 404

    async def test_delete_project_with_design_run_cascades(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Deleting a project that has design_runs cascades without 500.

        Regression test: DesignRun.spec_id had ondelete="RESTRICT" which
        blocked cascade delete when project_specs were deleted before
        design_runs. Migration 022 changed it to CASCADE.
        """
        from sqlalchemy import select
        from sqlalchemy.ext.asyncio import AsyncSession

        from app.core.database import get_db
        from app.models.bim_core import Project, ProjectSpec
        from app.models.catalog import StandardProfile
        from app.models.run_results import DesignRun

        # 1. Create project via API
        proj = await project_factory(
            code=f"PRJ-CD-{uuid.uuid4().hex[:4]}",
            name="Cascade Delete Test",
        )
        proj_id = proj["id"]

        # 2. Create spec and design_run directly in DB for isolation
        async for db in get_db():
            # Get an existing standard_profile (seeded)
            sp = (await db.execute(
                select(StandardProfile).limit(1)
            )).scalar_one_or_none()
            if sp is None:
                pytest.skip("No standard_profile seeded — skip cascade test")

            # Create a spec
            spec = ProjectSpec(
                project_id=proj_id,
                version=1,
                spec_data={"test": True},
            )
            db.add(spec)
            await db.commit()
            await db.refresh(spec)

            # Create a design_run pointing to the spec
            run = DesignRun(
                project_id=proj_id,
                spec_id=spec.id,
                standard_profile_id=sp.id,
                status="completed",
                input_snapshot={"test": True},
            )
            db.add(run)
            await db.commit()
            break

        # 3. Delete project via API — must succeed (no 500)
        resp = await async_client.delete(
            f"/api/v1/projects/{proj_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 204), (
            f"Delete project with design_run should return 204, got {resp.status_code}: "
            f"{resp.text[:300]}"
        )

        # 4. Verify project is gone
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}",
            headers=auth_headers_fixture,
        )
        assert get_resp.status_code == 404
