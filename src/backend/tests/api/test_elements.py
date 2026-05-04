"""
Integration tests for RoomElement CRUD endpoints.

Endpoints under test:
  POST   /api/v1/rooms/{room_id}/elements          — create (201)
  GET    /api/v1/rooms/{room_id}/elements          — list (200)
  GET    /api/v1/rooms/{room_id}/elements/{id}     — get (200)
  PATCH  /api/v1/rooms/{room_id}/elements/{id}     — update (200)
  DELETE /api/v1/rooms/{room_id}/elements/{id}     — delete (204)

Edge cases:
  - 404 when parent room does not exist
  - 404 when element does not belong to the requested room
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _create_project(
    client: AsyncClient,
    user_id: str,
    code_suffix: str = "",
) -> dict[str, Any]:
    """Create user → project → floor → room and return the room dict.

    This gives us a complete room_id to use in element endpoints.
    """
    # Create project
    resp = await client.post(
        "/api/v1/projects",
        json={
            "owner_id": user_id,
            "code": f"ELM-PRJ-{code_suffix or uuid.uuid4().hex[:6]}",
            "name": f"Element Test Project {code_suffix}",
        },
    )
    assert resp.status_code == 201
    project = resp.json()

    # Create floor
    resp = await client.post(
        f"/api/v1/projects/{project['id']}/floors",
        json={"floor_number": 1, "name": "Element Test Floor"},
    )
    assert resp.status_code == 201
    floor = resp.json()

    # Create room
    resp = await client.post(
        f"/api/v1/projects/{project['id']}/rooms",
        json={
            "floor_id": floor["id"],
            "room_code": f"R-ELM-{code_suffix or uuid.uuid4().hex[:4]}",
            "name": "Element Test Room",
            "room_type": "office",
        },
    )
    assert resp.status_code == 201
    return resp.json()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCreateElement:
    """POST /api/v1/rooms/{room_id}/elements"""

    async def test_create_element_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create an element in a room returns 201 with element data."""
        room = await _create_project(async_client, str(test_user["id"]), "CE1")

        resp = await async_client.post(
            f"/api/v1/rooms/{room['id']}/elements",
            json={
                "element_type": "door",
                "quantity": 2,
                "catalog_ref": "CAT-DOOR-001",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["element_type"] == "door"
        assert data["quantity"] == 2
        assert data["catalog_ref"] == "CAT-DOOR-001"
        assert data["room_id"] == room["id"]
        assert "id" in data

    async def test_create_element_room_not_found(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create element in non-existent room returns 404."""
        fake_room_id = uuid.uuid4()

        resp = await async_client.post(
            f"/api/v1/rooms/{fake_room_id}/elements",
            json={
                "element_type": "window",
                "quantity": 1,
            },
        )
        assert resp.status_code == 404
        assert "room not found" in resp.json()["detail"].lower()


class TestListElements:
    """GET /api/v1/rooms/{room_id}/elements"""

    async def test_list_elements_empty(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """List elements when room has none returns empty."""
        room = await _create_project(async_client, str(test_user["id"]), "LE1")

        resp = await async_client.get(
            f"/api/v1/rooms/{room['id']}/elements",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_list_elements_with_data(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """List returns all elements for the room."""
        room = await _create_project(async_client, str(test_user["id"]), "LE2")

        # Create two elements
        for et in ("wall", "window"):
            await async_client.post(
                f"/api/v1/rooms/{room['id']}/elements",
                json={"element_type": et, "quantity": 1},
            )

        resp = await async_client.get(
            f"/api/v1/rooms/{room['id']}/elements",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["items"]) == 2
        types = {item["element_type"] for item in data["items"]}
        assert types == {"wall", "window"}


class TestGetElement:
    """GET /api/v1/rooms/{room_id}/elements/{element_id}"""

    async def test_get_element_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Get single element by id returns 200."""
        room = await _create_project(async_client, str(test_user["id"]), "GE1")

        create = await async_client.post(
            f"/api/v1/rooms/{room['id']}/elements",
            json={
                "element_type": "outlet",
                "quantity": 4,
                "catalog_ref": "CAT-OUT-001",
            },
        )
        element_id = create.json()["id"]

        resp = await async_client.get(
            f"/api/v1/rooms/{room['id']}/elements/{element_id}",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == element_id
        assert data["element_type"] == "outlet"
        assert data["quantity"] == 4
        assert data["catalog_ref"] == "CAT-OUT-001"

    async def test_get_element_not_in_room(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Get element from a different room returns 404."""
        room_a = await _create_project(async_client, str(test_user["id"]), "GN1A")
        room_b = await _create_project(async_client, str(test_user["id"]), "GN1B")

        # Create element in room_a
        create = await async_client.post(
            f"/api/v1/rooms/{room_a['id']}/elements",
            json={"element_type": "door", "quantity": 1},
        )
        element_id = create.json()["id"]

        # Try to get it via room_b
        resp = await async_client.get(
            f"/api/v1/rooms/{room_b['id']}/elements/{element_id}",
        )
        assert resp.status_code == 404
        assert "element not found" in resp.json()["detail"].lower()


class TestUpdateElement:
    """PATCH /api/v1/rooms/{room_id}/elements/{element_id}"""

    async def test_update_element(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Update element quantity and catalog_ref returns 200 with updated data."""
        room = await _create_project(async_client, str(test_user["id"]), "UE1")

        create = await async_client.post(
            f"/api/v1/rooms/{room['id']}/elements",
            json={
                "element_type": "window",
                "quantity": 1,
                "catalog_ref": "CAT-WIN-OLD",
            },
        )
        element_id = create.json()["id"]

        resp = await async_client.patch(
            f"/api/v1/rooms/{room['id']}/elements/{element_id}",
            json={"quantity": 3, "catalog_ref": "CAT-WIN-NEW"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == element_id
        assert data["quantity"] == 3
        assert data["catalog_ref"] == "CAT-WIN-NEW"
        # element_type should remain unchanged
        assert data["element_type"] == "window"


class TestDeleteElement:
    """DELETE /api/v1/rooms/{room_id}/elements/{element_id}"""

    async def test_delete_element(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Delete element returns 204 and the element is gone."""
        room = await _create_project(async_client, str(test_user["id"]), "DE1")

        create = await async_client.post(
            f"/api/v1/rooms/{room['id']}/elements",
            json={
                "element_type": "wall",
                "quantity": 1,
            },
        )
        element_id = create.json()["id"]

        # Delete
        resp = await async_client.delete(
            f"/api/v1/rooms/{room['id']}/elements/{element_id}",
        )
        assert resp.status_code == 204

        # Verify it's gone
        get_resp = await async_client.get(
            f"/api/v1/rooms/{room['id']}/elements/{element_id}",
        )
        assert get_resp.status_code == 404
