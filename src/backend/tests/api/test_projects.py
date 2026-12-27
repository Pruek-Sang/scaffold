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
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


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
        test_session: AsyncSession,
    ) -> None:
        """A valid payload returns 201. A used code returns 409 and changes nothing."""
        from app.api.projects import create_project
        from app.models.admin import User
        from app.models.bim_core import Project
        from app.repositories.base import BaseRepository
        from app.schemas.project import ProjectCreate
        from app.services.base import BaseService

        code = f"PRJ-C-{uuid.uuid4().hex[:4]}"
        proj = await project_factory(code=code, name="Test Project Alpha", status="draft")
        assert proj["code"] == code
        assert proj["name"] == "Test Project Alpha"
        assert proj["status"] == "draft"
        assert proj["owner_id"] == str(auth_user["id"])
        assert "id" in proj
        assert "created_at" in proj

        for _ in range(2):
            duplicate = await async_client.post(
                "/api/v1/projects",
                json={"code": code, "name": "Second Project", "status": "active", "owner_id": str(uuid.uuid4())},
                headers=auth_headers_fixture,
            )
            assert duplicate.status_code == 409, duplicate.text
            # The exact body proves that no owner or project data is returned.
            assert duplicate.json() == {"detail": {
                "code": "E409001",
                "message": "This project code is already in use. Choose a different code.",
            }}

        # Each HTTP request gets a new session. This call proves that one session can still read after the 409.
        with pytest.raises(HTTPException) as conflict:
            await create_project(
                ProjectCreate(owner_id=uuid.uuid4(), code=code, name="Second Project"),
                BaseService(BaseRepository(Project, test_session)),
                User(id=uuid.UUID(str(auth_user["id"]))),
            )
        assert conflict.value.status_code == 409
        stored = (await test_session.execute(select(Project).where(Project.code == code))).scalar_one()
        assert (str(stored.id), str(stored.owner_id), stored.name, stored.status) == (
            proj["id"], proj["owner_id"], "Test Project Alpha", "draft")

        renamed = await project_factory(code=f"PRJ-C-{uuid.uuid4().hex[:8]}", name="Second Project")
        assert renamed["id"] != proj["id"]
        assert renamed["owner_id"] == str(auth_user["id"])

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

    async def test_create_project_keeps_other_integrity_errors(
        self,
        test_session: AsyncSession,
    ) -> None:
        """Only a used code becomes 409. A missing owner is still an integrity error."""
        from app.api.projects import create_project
        from app.models.admin import User
        from app.models.bim_core import Project
        from app.repositories.base import BaseRepository
        from app.schemas.project import ProjectCreate
        from app.services.base import BaseService

        missing_owner = User(id=uuid.uuid4())
        payload = ProjectCreate(owner_id=uuid.uuid4(), code=f"PRJ-X-{uuid.uuid4().hex[:8]}", name="No Owner")
        with pytest.raises(IntegrityError) as caught:
            await create_project(payload, BaseService(BaseRepository(Project, test_session)), missing_owner)
        assert caught.value.orig.__cause__.sqlstate == "23503"
        # The session was rolled back, so it can still read.
        found = await test_session.execute(select(Project).where(Project.code == payload.code))
        assert found.scalar_one_or_none() is None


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
        test_session: AsyncSession,
    ) -> None:
        """Owner delete archives a project and hides it from normal GET."""
        from app.models.bim_core import Project

        proj = await project_factory(code=f"PRJ-D-{uuid.uuid4().hex[:4]}", name="To Delete")
        resp = await async_client.delete(f"/api/v1/projects/{proj['id']}", headers=auth_headers_fixture)
        assert resp.status_code in (200, 204)
        get_resp = await async_client.get(f"/api/v1/projects/{proj['id']}", headers=auth_headers_fixture)
        assert get_resp.status_code == 404
        db_project = (
            await test_session.execute(
                select(Project).where(Project.id == uuid.UUID(proj["id"]))
            )
        ).scalar_one()
        assert db_project.status == "archived"

    async def test_archived_project_is_hidden_from_list(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Archived projects are retained but removed from active project lists."""
        proj = await project_factory(
            code=f"PRJ-ARCH-{uuid.uuid4().hex[:4]}",
            name="Archived List Hidden",
        )
        resp = await async_client.delete(
            f"/api/v1/projects/{proj['id']}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 204)

        list_resp = await async_client.get(
            "/api/v1/projects?limit=100",
            headers=auth_headers_fixture,
        )
        assert list_resp.status_code == 200
        ids = {item["id"] for item in list_resp.json()["items"]}
        assert proj["id"] not in ids

    async def test_delete_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Delete non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.delete(f"/api/v1/projects/{fake_id}", headers=auth_headers_fixture)
        assert resp.status_code == 404

    async def test_delete_project_archives_and_preserves_design_run_evidence(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
        test_session: AsyncSession,
    ) -> None:
        """Owner delete archives project while retaining run/spec evidence.

        Migration 022 keeps hard purge possible for admin/test cleanup, but the
        product-facing DELETE endpoint must not erase immutable design evidence.
        """
        from app.models.bim_core import Project, ProjectSpec
        from app.models.catalog import StandardProfile
        from app.models.run_results import DesignRun

        # 1. Create project via API
        proj = await project_factory(
            code=f"PRJ-CD-{uuid.uuid4().hex[:4]}",
            name="Archive Preserve Evidence Test",
        )
        proj_id = uuid.UUID(proj["id"])

        # 2. Create spec and design_run directly in DB for isolation
        db = test_session
        for _ in range(1):
            # Get an existing standard_profile (seeded)
            sp = (await db.execute(
                select(StandardProfile).limit(1)
            )).scalar_one_or_none()
            if sp is None:
                sp = StandardProfile(
                    name=f"Archive Retention Test {uuid.uuid4().hex[:8]}",
                    version="test",
                    rules_json={},
                )
                db.add(sp)
                await db.commit()
                await db.refresh(sp)

            # Create a spec
            spec = ProjectSpec(
                project_id=proj_id,
                version=1,
                spec_json={"test": True},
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
            run_id = run.id
            spec_id = spec.id
            break

        # 3. Delete project via API — must succeed (no 500)
        resp = await async_client.delete(
            f"/api/v1/projects/{proj_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 204), (
            f"Archive project with design_run should return 204, got {resp.status_code}: "
            f"{resp.text[:300]}"
        )

        # 4. Verify project is hidden from product access but retained in DB
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}",
            headers=auth_headers_fixture,
        )
        assert get_resp.status_code == 404

        db_project = (
            await test_session.execute(select(Project).where(Project.id == proj_id))
        ).scalar_one()
        db_spec = (
            await test_session.execute(select(ProjectSpec).where(ProjectSpec.id == spec_id))
        ).scalar_one()
        db_run = (
            await test_session.execute(select(DesignRun).where(DesignRun.id == run_id))
        ).scalar_one()

        assert db_project.status == "archived"
        assert db_spec.project_id == proj_id
        assert db_run.project_id == proj_id
        assert db_run.spec_id == spec_id
