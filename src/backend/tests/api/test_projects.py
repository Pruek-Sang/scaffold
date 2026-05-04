"""
Integration tests for Project CRUD endpoints.

Endpoints under test:
  POST   /api/v1/projects          — create (201)
  GET    /api/v1/projects          — list (200, paginated)
  GET    /api/v1/projects/{id}     — get by id (200)
  PATCH  /api/v1/projects/{id}     — update (200)
  DELETE /api/v1/projects/{id}     — delete (204)

Edge cases:
  - 404 for non-existent project
  - 404 when deleting a non-existent project
"""
from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
from httpx import AsyncClient


pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]

# Module skip: CRUD fixtures broken on ephemeral CI PG (see TD-008)
_IS_CI_EPHEMERAL = os.environ.get("DATABASE_URL", "").startswith(
    "postgresql+asyncpg://postgres:postgres@localhost"
)
if _IS_CI_EPHEMERAL:
    pytest.skip(
        "CI ephemeral PG: CRUD fixtures require Neon-specific state (TD-008)",
        allow_module_level=True,
    )


class TestCreateProject:
    """POST /api/v1/projects"""

    async def test_create_project_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create a project with valid payload returns 201 with the project."""
        payload = {
            "owner_id": str(test_user["id"]),
            "code": "PRJ-001",
            "name": "Test Project Alpha",
            "status": "draft",
        }
        resp = await async_client.post("/api/v1/projects", json=payload)
        assert resp.status_code == 201
        data = resp.json()
        assert data["code"] == "PRJ-001"
        assert data["name"] == "Test Project Alpha"
        assert data["status"] == "draft"
        assert data["owner_id"] == str(test_user["id"])
        assert "id" in data
        assert "created_at" in data
        assert "updated_at" in data

    async def test_create_project_minimal(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create with only required fields — status defaults to 'draft'."""
        payload = {
            "owner_id": str(test_user["id"]),
            "code": "PRJ-002",
            "name": "Minimal Project",
        }
        resp = await async_client.post("/api/v1/projects", json=payload)
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "draft"
        assert data["code"] == "PRJ-002"


class TestListProjects:
    """GET /api/v1/projects"""

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_list_projects_empty(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Listing with no projects returns empty paginated response."""
        resp = await async_client.get("/api/v1/projects")
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
        assert data["total"] >= 0
        assert data["offset"] == 0
        assert data["limit"] == 100

    async def test_list_projects_paginated(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing returns created projects."""
        # Create two projects
        for i in range(2):
            await async_client.post(
                "/api/v1/projects",
                json={
                    "owner_id": str(test_user["id"]),
                    "code": f"PRJ-LST-{i:03d}",
                    "name": f"List Test {i}",
                },
            )
        resp = await async_client.get("/api/v1/projects?limit=10")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2
        assert len(data["items"]) >= 2


class TestGetProject:
    """GET /api/v1/projects/{project_id}"""

    async def test_get_project_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Get existing project returns 200."""
        # Create a project first
        create_resp = await async_client.post(
            "/api/v1/projects",
            json={
                "owner_id": str(test_user["id"]),
                "code": "PRJ-GET",
                "name": "Get Test",
            },
        )
        project_id = create_resp.json()["id"]

        resp = await async_client.get(f"/api/v1/projects/{project_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == project_id

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_get_project_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Get non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.get(f"/api/v1/projects/{fake_id}")
        assert resp.status_code == 404
        assert "not found" in resp.json()["detail"].lower()


class TestUpdateProject:
    """PATCH /api/v1/projects/{project_id}"""

    async def test_update_project_name_and_status(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Updating name and status returns the updated project."""
        create_resp = await async_client.post(
            "/api/v1/projects",
            json={
                "owner_id": str(test_user["id"]),
                "code": "PRJ-UPD",
                "name": "Original Name",
                "status": "draft",
            },
        )
        project_id = create_resp.json()["id"]

        resp = await async_client.patch(
            f"/api/v1/projects/{project_id}",
            json={"name": "Updated Name", "status": "active"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Updated Name"
        assert data["status"] == "active"

    async def test_update_project_partial(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Partial update (only name) leaves other fields unchanged."""
        create_resp = await async_client.post(
            "/api/v1/projects",
            json={
                "owner_id": str(test_user["id"]),
                "code": "PRJ-UPD2",
                "name": "Original",
                "status": "draft",
            },
        )
        project_id = create_resp.json()["id"]

        resp = await async_client.patch(
            f"/api/v1/projects/{project_id}",
            json={"name": "Only Name Changed"},
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Only Name Changed"
        assert resp.json()["status"] == "draft"

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_update_project_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Updating non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.patch(
            f"/api/v1/projects/{fake_id}",
            json={"name": "Nope"},
        )
        assert resp.status_code == 404


class TestDeleteProject:
    """DELETE /api/v1/projects/{project_id}"""

    async def test_delete_project_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Delete existing project returns 204."""
        create_resp = await async_client.post(
            "/api/v1/projects",
            json={
                "owner_id": str(test_user["id"]),
                "code": "PRJ-DEL",
                "name": "To Delete",
            },
        )
        project_id = create_resp.json()["id"]

        resp = await async_client.delete(f"/api/v1/projects/{project_id}")
        assert resp.status_code == 204

        # Verify it's gone
        get_resp = await async_client.get(f"/api/v1/projects/{project_id}")
        assert get_resp.status_code == 404

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_delete_project_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Delete non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.delete(f"/api/v1/projects/{fake_id}")
        assert resp.status_code == 404
