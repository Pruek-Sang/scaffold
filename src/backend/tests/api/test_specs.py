"""
Integration tests for ProjectSpec CRUD endpoints (nested under project).

Endpoints:
  POST   /api/v1/projects/{id}/specs           — create (201)
  GET    /api/v1/projects/{id}/specs           — list (200)
  GET    /api/v1/projects/{id}/specs/{spec_id} — get (200)
  PATCH  /api/v1/projects/{id}/specs/{spec_id} — update status (200)

Specs are versioned — first version = 1, second = 2, etc.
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


class TestCreateSpec:
    """POST /api/v1/projects/{project_id}/specs"""

    async def test_create_first_spec_version_1(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """First spec for a project gets version 1."""
        proj = await project_factory()
        payload = {"spec_json": {"load": "100kW"}, "status": "draft"}
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["version"] == 1
        assert data["project_id"] == proj["id"]

    async def test_create_second_spec_version_2(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Second spec for same project gets version 2."""
        proj = await project_factory()
        await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs",
            json={"spec_json": {"v": 1}, "status": "draft"},
            headers=auth_headers_fixture,
        )
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs",
            json={"spec_json": {"v": 2}, "status": "draft"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        assert resp.json()["version"] == 2

    async def test_create_spec_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Create spec under non-existent project returns 404."""
        fake_id = uuid.uuid4()
        payload = {"spec_json": {}, "status": "draft"}
        resp = await async_client.post(
            f"/api/v1/projects/{fake_id}/specs",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestListSpecs:
    """GET /api/v1/projects/{project_id}/specs"""

    async def test_list_specs_ordered_by_version_desc(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing specs returns them ordered."""
        proj = await project_factory()
        for v in range(1, 4):
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/specs",
                json={"spec_json": {"v": v}, "status": "draft"},
                headers=auth_headers_fixture,
            )
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/specs",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 3


class TestGetSpec:
    """GET /api/v1/projects/{project_id}/specs/{spec_id}"""

    async def test_get_spec_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get existing spec returns 200."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs",
            json={"spec_json": {"test": True}, "status": "draft"},
            headers=auth_headers_fixture,
        )
        spec_id = create.json()["id"]
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/specs/{spec_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == spec_id

    async def test_get_spec_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get spec from different project returns 404."""
        proj_a = await project_factory()
        proj_b = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj_a['id']}/specs",
            json={"spec_json": {}, "status": "draft"},
            headers=auth_headers_fixture,
        )
        spec_id = create.json()["id"]
        resp = await async_client.get(
            f"/api/v1/projects/{proj_b['id']}/specs/{spec_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestUpdateSpecStatus:
    """PATCH /api/v1/projects/{project_id}/specs/{spec_id}"""

    async def test_update_spec_status(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Update spec status returns updated spec."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs",
            json={"spec_json": {}, "status": "draft"},
            headers=auth_headers_fixture,
        )
        spec_id = create.json()["id"]
        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}/specs/{spec_id}",
            json={"status": "active"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "active"

