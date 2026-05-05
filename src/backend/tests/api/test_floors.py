"""
Integration tests for Floor CRUD endpoints (nested under project).

Endpoints:
  POST   /api/v1/projects/{id}/floors            — create (201)
  GET    /api/v1/projects/{id}/floors            — list (200)
  GET    /api/v1/projects/{id}/floors/{floor_id} — get (200)
  PATCH  /api/v1/projects/{id}/floors/{floor_id} — update (200)
  DELETE /api/v1/projects/{id}/floors/{floor_id} — delete (204)

Uses project_factory (conftest) for prerequisite project creation.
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


class TestCreateFloor:
    """POST /api/v1/projects/{project_id}/floors"""

    async def test_create_floor_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Create a floor under an existing project returns 201."""
        proj = await project_factory()
        payload = {"floor_number": 1, "name": "Ground Floor", "area_sqm": 500.0}
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/floors",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["floor_number"] == 1
        assert data["name"] == "Ground Floor"
        assert data["project_id"] == proj["id"]
        assert float(data["area_sqm"]) == 500.0

    async def test_create_floor_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Create floor under non-existent project returns 404."""
        fake_id = uuid.uuid4()
        payload = {"floor_number": 1, "name": "Lost Floor"}
        resp = await async_client.post(
            f"/api/v1/projects/{fake_id}/floors",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestListFloors:
    """GET /api/v1/projects/{project_id}/floors"""

    async def test_list_floors_empty(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing floors when none exist returns empty paginated response."""
        proj = await project_factory()
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/floors",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] == 0

    async def test_list_floors_with_data(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing returns all floors for the project."""
        proj = await project_factory()
        for fn in range(3):
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/floors",
                json={"floor_number": fn, "name": f"Floor {fn}"},
                headers=auth_headers_fixture,
            )
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/floors",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 3

    async def test_list_floors_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Listing floors for non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.get(
            f"/api/v1/projects/{fake_id}/floors",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestGetFloor:
    """GET /api/v1/projects/{project_id}/floors/{floor_id}"""

    async def test_get_floor_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get existing floor returns 200."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/floors",
            json={"floor_number": 2, "name": "Second Floor"},
            headers=auth_headers_fixture,
        )
        floor_id = create.json()["id"]
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/floors/{floor_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == floor_id
        assert resp.json()["name"] == "Second Floor"

    async def test_get_floor_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get floor that doesn't belong to project returns 404."""
        proj_a = await project_factory()
        proj_b = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj_a['id']}/floors",
            json={"floor_number": 1, "name": "Floor A"},
            headers=auth_headers_fixture,
        )
        floor_id = create.json()["id"]
        resp = await async_client.get(
            f"/api/v1/projects/{proj_b['id']}/floors/{floor_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestUpdateFloor:
    """PATCH /api/v1/projects/{project_id}/floors/{floor_id}"""

    async def test_update_floor_name(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Update floor name returns the updated floor."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/floors",
            json={"floor_number": 3, "name": "Third Floor"},
            headers=auth_headers_fixture,
        )
        floor_id = create.json()["id"]
        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}/floors/{floor_id}",
            json={"name": "Updated Third Floor"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Third Floor"


class TestDeleteFloor:
    """DELETE /api/v1/projects/{project_id}/floors/{floor_id}"""

    async def test_delete_floor_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Delete existing floor returns 204 and it's gone."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/floors",
            json={"floor_number": 99, "name": "To Delete"},
            headers=auth_headers_fixture,
        )
        floor_id = create.json()["id"]
        resp = await async_client.delete(
            f"/api/v1/projects/{proj['id']}/floors/{floor_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 204)
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/floors/{floor_id}",
            headers=auth_headers_fixture,
        )
        assert get_resp.status_code == 404
