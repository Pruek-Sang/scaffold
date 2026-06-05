"""
Integration tests for RoomElement CRUD endpoints (nested under room).

Endpoints:
  POST   /api/v1/rooms/{room_id}/elements          — create (201)
  GET    /api/v1/rooms/{room_id}/elements          — list (200)
  GET    /api/v1/rooms/{room_id}/elements/{id}     — get (200)
  PATCH  /api/v1/rooms/{room_id}/elements/{id}     — update (200)
  DELETE /api/v1/rooms/{room_id}/elements/{id}     — delete (204)

Uses project_factory (conftest). Floors and rooms created inline via API.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from itertools import count
from typing import Any

import pytest
from httpx import AsyncClient


pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]

_FLOOR_NUMBER_SEQUENCE_BY_PROJECT = defaultdict(lambda: count(1))


async def _create_room(
    async_client: AsyncClient,
    project_id: str,
    headers: dict[str, str],
    **overrides: Any,
) -> dict:
    """Create floor + room under a project. Returns room dict."""
    floor_num = overrides.pop("floor_number", None)
    if floor_num is None:
        floor_num = next(_FLOOR_NUMBER_SEQUENCE_BY_PROJECT[str(project_id)])
    floor_resp = await async_client.post(
        f"/api/v1/projects/{project_id}/floors",
        json={"floor_number": floor_num, "name": f"fl-{uuid.uuid4().hex[:6]}"},
        headers=headers,
    )
    assert floor_resp.status_code == 201, f"Floor create failed: {floor_resp.text[:200]}"
    floor_id = floor_resp.json()["id"]

    # Create room
    room_resp = await async_client.post(
        f"/api/v1/projects/{project_id}/rooms",
        json={"floor_id": floor_id, "room_code": overrides.pop("room_code", f"R-{uuid.uuid4().hex[:4]}"), "name": overrides.pop("name", f"room-{uuid.uuid4().hex[:6]}"), "room_type": overrides.pop("room_type", "room"), **overrides},
        headers=headers,
    )
    assert room_resp.status_code == 201, f"Room create failed: {room_resp.text[:200]}"
    return room_resp.json()


class TestCreateElement:
    """POST /api/v1/rooms/{room_id}/elements"""

    async def test_create_element_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Create an element under a room returns 201."""
        proj = await project_factory()
        room = await _create_room(async_client, proj["id"], auth_headers_fixture)
        payload = {"element_type": "lighting", "quantity": 3}
        resp = await async_client.post(
            f"/api/v1/rooms/{room['id']}/elements",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["element_type"] == "lighting"
        assert data["quantity"] == 3

    async def test_create_element_room_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Create element under non-existent room returns 404."""
        fake_id = uuid.uuid4()
        payload = {"element_type": "lighting", "quantity": 1}
        resp = await async_client.post(
            f"/api/v1/rooms/{fake_id}/elements",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestListElements:
    """GET /api/v1/rooms/{room_id}/elements"""

    async def test_list_elements_empty(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing elements when none exist returns empty paginated response."""
        proj = await project_factory()
        room = await _create_room(async_client, proj["id"], auth_headers_fixture)
        resp = await async_client.get(
            f"/api/v1/rooms/{room['id']}/elements",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] == 0

    async def test_list_elements_with_data(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing returns all elements for the room."""
        proj = await project_factory()
        room = await _create_room(async_client, proj["id"], auth_headers_fixture)
        for i in range(2):
            await async_client.post(
                f"/api/v1/rooms/{room['id']}/elements",
                json={"element_type": "lighting", "quantity": i + 1},
                headers=auth_headers_fixture,
            )
        resp = await async_client.get(
            f"/api/v1/rooms/{room['id']}/elements",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2


class TestGetElement:
    """GET /api/v1/rooms/{room_id}/elements/{element_id}"""

    async def test_get_element_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get existing element returns 200."""
        proj = await project_factory()
        room = await _create_room(async_client, proj["id"], auth_headers_fixture)
        create = await async_client.post(
            f"/api/v1/rooms/{room['id']}/elements",
            json={"element_type": "outlet", "quantity": 5},
            headers=auth_headers_fixture,
        )
        elem_id = create.json()["id"]
        resp = await async_client.get(
            f"/api/v1/rooms/{room['id']}/elements/{elem_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == elem_id

    async def test_get_element_not_in_room(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get element from different room returns 404."""
        proj = await project_factory()
        room_a = await _create_room(async_client, proj["id"], auth_headers_fixture, room_number="A01")
        room_b = await _create_room(async_client, proj["id"], auth_headers_fixture, room_number="B01")
        create = await async_client.post(
            f"/api/v1/rooms/{room_a['id']}/elements",
            json={"element_type": "switch", "quantity": 1},
            headers=auth_headers_fixture,
        )
        elem_id = create.json()["id"]
        resp = await async_client.get(
            f"/api/v1/rooms/{room_b['id']}/elements/{elem_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestUpdateElement:
    """PATCH /api/v1/rooms/{room_id}/elements/{element_id}"""

    async def test_update_element(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Update element quantity returns updated element."""
        proj = await project_factory()
        room = await _create_room(async_client, proj["id"], auth_headers_fixture)
        create = await async_client.post(
            f"/api/v1/rooms/{room['id']}/elements",
            json={"element_type": "lighting", "quantity": 2},
            headers=auth_headers_fixture,
        )
        elem_id = create.json()["id"]
        resp = await async_client.patch(
            f"/api/v1/rooms/{room['id']}/elements/{elem_id}",
            json={"quantity": 10},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["quantity"] == 10


class TestDeleteElement:
    """DELETE /api/v1/rooms/{room_id}/elements/{element_id}"""

    async def test_delete_element(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Delete existing element returns 204 and it's gone."""
        proj = await project_factory()
        room = await _create_room(async_client, proj["id"], auth_headers_fixture)
        create = await async_client.post(
            f"/api/v1/rooms/{room['id']}/elements",
            json={"element_type": "lighting", "quantity": 1},
            headers=auth_headers_fixture,
        )
        elem_id = create.json()["id"]
        resp = await async_client.delete(
            f"/api/v1/rooms/{room['id']}/elements/{elem_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 204)
        get_resp = await async_client.get(
            f"/api/v1/rooms/{room['id']}/elements/{elem_id}",
            headers=auth_headers_fixture,
        )
        assert get_resp.status_code == 404
