"""
Integration tests for Room CRUD endpoints (nested under project).

Endpoints:
  POST   /api/v1/projects/{id}/rooms           — create (201)
  GET    /api/v1/projects/{id}/rooms           — list (200)
  GET    /api/v1/projects/{id}/rooms/{room_id} — get (200)
  PATCH  /api/v1/projects/{id}/rooms/{room_id} — update (200)
  DELETE /api/v1/projects/{id}/rooms/{room_id} — delete (204)

Uses project_factory (conftest). Floors are created inline via API.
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


async def _create_floor(
    async_client: AsyncClient,
    project_id: str,
    headers: dict[str, str],
    **overrides: Any,
) -> dict:
    """Create a floor under a project via API. Returns floor dict."""
    payload = {"floor_number": overrides.pop("floor_number", 1), "name": overrides.pop("name", f"floor-{uuid.uuid4().hex[:6]}"), **overrides}
    resp = await async_client.post(
        f"/api/v1/projects/{project_id}/floors",
        json=payload,
        headers=headers,
    )
    assert resp.status_code == 201, f"Create floor failed: {resp.status_code} {resp.text[:200]}"
    return resp.json()


class TestCreateRoom:
    """POST /api/v1/projects/{project_id}/rooms"""

    async def test_create_room_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Create a room under a project + floor returns 201."""
        proj = await project_factory()
        floor = await _create_floor(async_client, proj["id"], auth_headers_fixture)
        payload = {"floor_id": floor["id"], "room_code": "101", "name": "Living Room", "room_type": "living"}
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/rooms",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["room_code"] == "101"
        assert data["name"] == "Living Room"

    async def test_create_room_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Create room under non-existent project returns 404."""
        fake_id = uuid.uuid4()
        payload = {"floor_id": str(uuid.uuid4()), "room_code": "001", "name": "Ghost Room", "room_type": "ghost"}
        resp = await async_client.post(
            f"/api/v1/projects/{fake_id}/rooms",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404

    async def test_create_room_floor_not_in_project(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Create room with floor from different project returns 404."""
        proj_a = await project_factory()
        proj_b = await project_factory()
        floor_b = await _create_floor(async_client, proj_b["id"], auth_headers_fixture)
        payload = {"floor_id": floor_b["id"], "room_code": "002", "name": "Wrong Floor", "room_type": "wrong"}
        resp = await async_client.post(
            f"/api/v1/projects/{proj_a['id']}/rooms",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestListRooms:
    """GET /api/v1/projects/{project_id}/rooms"""

    async def test_list_rooms_empty(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing rooms when none exist returns empty paginated response."""
        proj = await project_factory()
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/rooms",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] == 0

    async def test_list_rooms_with_data(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing returns all rooms for the project."""
        proj = await project_factory()
        floor = await _create_floor(async_client, proj["id"], auth_headers_fixture)
        for i in range(3):
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/rooms",
                json={"floor_id": floor["id"], "room_code": f"10{i}", "name": f"Room {i}", "room_type": "room"},
                headers=auth_headers_fixture,
            )
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/rooms",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 3


class TestUpdateRoom:
    """PATCH /api/v1/projects/{project_id}/rooms/{room_id}"""

    async def test_update_room_name_and_type(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Update room name returns the updated room."""
        proj = await project_factory()
        floor = await _create_floor(async_client, proj["id"], auth_headers_fixture)
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/rooms",
            json={"floor_id": floor["id"], "room_code": "200", "name": "Original", "room_type": "office"},
            headers=auth_headers_fixture,
        )
        room_id = create.json()["id"]
        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}/rooms/{room_id}",
            json={"name": "Renamed Room", "room_type": "office"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Renamed Room"

    async def test_update_room_not_in_project(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Update room from different project returns 404."""
        proj_a = await project_factory()
        proj_b = await project_factory()
        floor_a = await _create_floor(async_client, proj_a["id"], auth_headers_fixture)
        create = await async_client.post(
            f"/api/v1/projects/{proj_a['id']}/rooms",
            json={"floor_id": floor_a["id"], "room_code": "300", "name": "Room A", "room_type": "bedroom"},
            headers=auth_headers_fixture,
        )
        room_id = create.json()["id"]
        resp = await async_client.patch(
            f"/api/v1/projects/{proj_b['id']}/rooms/{room_id}",
            json={"name": "Nope"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestDeleteRoom:
    """DELETE /api/v1/projects/{project_id}/rooms/{room_id}"""

    async def test_delete_room_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Delete existing room returns 204 and it's gone."""
        proj = await project_factory()
        floor = await _create_floor(async_client, proj["id"], auth_headers_fixture)
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/rooms",
            json={"floor_id": floor["id"], "room_code": "999", "name": "To Delete", "room_type": "storage"},
            headers=auth_headers_fixture,
        )
        room_id = create.json()["id"]
        resp = await async_client.delete(
            f"/api/v1/projects/{proj['id']}/rooms/{room_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 204)
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/rooms/{room_id}",
            headers=auth_headers_fixture,
        )
        assert get_resp.status_code == 404


