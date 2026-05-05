"""
Integration tests for Project CRUD endpoints.

Endpoints:
  POST   /api/v1/projects          — create (201)
  GET    /api/v1/projects          — list (200, paginated)
  GET    /api/v1/projects/{id}     — get by id (200)
  PATCH  /api/v1/projects/{id}     — update (200)
  DELETE /api/v1/projects/{id}     — delete (204)

All tests use auth_headers_fixture for authentication.
project_factory fixture creates test data via API and cleans up.
"""
from __future__ import annotations

import uuid
from typing import Any, AsyncIterator

import pytest
import pytest_asyncio
from httpx import AsyncClient


pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


# ── Factory fixture — creates projects via API, cleans up ────────────────


@pytest_asyncio.fixture
async def project_factory(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    auth_user: dict[str, Any],
) -> AsyncIterator[Any]:
    """Create projects via API. Track IDs and delete on teardown."""
    created_ids: list[str] = []

    async def _create(**overrides: Any) -> dict:
        payload = {
            "name": overrides.pop("name", f"proj-{uuid.uuid4().hex[:8]}"),
            "code": overrides.pop("code", f"PRJ-{uuid.uuid4().hex[:4]}"),
            "owner_id": overrides.pop("owner_id", str(auth_user["id"])),
            **overrides,
        }
        resp = await async_client.post(
            "/api/v1/projects",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 201), f"Create project failed: {resp.status_code} {resp.text[:300]}"
        body = resp.json()
        created_ids.append(body["id"])
        return body

    yield _create

    # Teardown: delete in reverse order (FK safety)
    for pid in reversed(created_ids):
        try:
            await async_client.delete(
                f"/api/v1/projects/{pid}",
                headers=auth_headers_fixture,
            )
        except Exception:
            pass  # Ephemeral CI DB — not critical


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
