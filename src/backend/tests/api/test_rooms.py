"""
Integration tests for Room CRUD endpoints (nested under project).

Endpoints under test:
  POST   /api/v1/projects/{id}/rooms            — create (201, validates floor_id)
  GET    /api/v1/projects/{id}/rooms            — list (200)
  PATCH  /api/v1/projects/{id}/rooms/{room_id}  — update (200)
  DELETE /api/v1/projects/{id}/rooms/{room_id}  — delete (204)

Edge cases:
  - 404 when parent project does not exist
  - 404 when floor_id does not belong to project
  - 404 when room not in project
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
    resp = await client.post(
        "/api/v1/projects",
        json={
            "owner_id": user_id,
            "code": f"ROM-PRJ-{code_suffix or uuid.uuid4().hex[:6]}",
            "name": f"Room Test Project {code_suffix}",
        },
    )
    assert resp.status_code == 201
    return resp.json()


async def _create_floor(
    client: AsyncClient,
    project_id: str,
    floor_number: int = 1,
    name: str = "Test Floor",
) -> dict[str, Any]:
    resp = await client.post(
        f"/api/v1/projects/{project_id}/floors",
        json={"floor_number": floor_number, "name": name},
    )
    assert resp.status_code == 201
    return resp.json()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCreateRoom:
    """POST /api/v1/projects/{project_id}/rooms"""

    async def test_create_room_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create a room under an existing project + floor returns 201."""
        project = await _create_project(async_client, str(test_user["id"]), "CR1")
        floor = await _create_floor(async_client, project["id"])

        payload = {
            "floor_id": floor["id"],
            "room_code": "R-001",
            "name": "Main Hall",
            "room_type": "hall",
            "area_sqm": 200.0,
            "width_m": 10.0,
            "length_m": 20.0,
            "sort_order": 1,
        }
        resp = await async_client.post(
            f"/api/v1/projects/{project['id']}/rooms",
            json=payload,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["room_code"] == "R-001"
        assert data["name"] == "Main Hall"
        assert data["room_type"] == "hall"
        assert data["project_id"] == project["id"]
        assert data["floor_id"] == floor["id"]

    async def test_create_room_project_not_found(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create room under non-existent project returns 404."""
        project = await _create_project(async_client, str(test_user["id"]), "CR2")
        floor = await _create_floor(async_client, project["id"])
        fake_project_id = uuid.uuid4()

        resp = await async_client.post(
            f"/api/v1/projects/{fake_project_id}/rooms",
            json={
                "floor_id": floor["id"],
                "room_code": "R-X",
                "name": "Ghost Room",
                "room_type": "other",
            },
        )
        assert resp.status_code == 404

    async def test_create_room_floor_not_in_project(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create room with floor_id from another project returns 404."""
        project_a = await _create_project(async_client, str(test_user["id"]), "CR3A")
        project_b = await _create_project(async_client, str(test_user["id"]), "CR3B")
        floor_in_b = await _create_floor(async_client, project_b["id"])

        resp = await async_client.post(
            f"/api/v1/projects/{project_a['id']}/rooms",
            json={
                "floor_id": floor_in_b["id"],
                "room_code": "R-WRONG",
                "name": "Wrong Floor",
                "room_type": "other",
            },
        )
        assert resp.status_code == 404
        assert "floor not found" in resp.json()["detail"].lower()


class TestListRooms:
    """GET /api/v1/projects/{project_id}/rooms"""

    async def test_list_rooms_empty(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing rooms when none exist returns empty."""
        project = await _create_project(async_client, str(test_user["id"]), "LR1")
        resp = await async_client.get(f"/api/v1/projects/{project['id']}/rooms")
        assert resp.status_code == 200
        assert resp.json()["items"] == []
        assert resp.json()["total"] == 0

    async def test_list_rooms_with_data(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing returns all rooms for the project."""
        project = await _create_project(async_client, str(test_user["id"]), "LR2")
        floor = await _create_floor(async_client, project["id"])
        for i in range(3):
            await async_client.post(
                f"/api/v1/projects/{project['id']}/rooms",
                json={
                    "floor_id": floor["id"],
                    "room_code": f"R-LST-{i:03d}",
                    "name": f"Room {i}",
                    "room_type": "office",
                },
            )

        resp = await async_client.get(f"/api/v1/projects/{project['id']}/rooms")
        assert resp.status_code == 200
        assert resp.json()["total"] == 3


class TestUpdateRoom:
    """PATCH /api/v1/projects/{project_id}/rooms/{room_id}"""

    async def test_update_room_name_and_type(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Updating room name and type returns updated room."""
        project = await _create_project(async_client, str(test_user["id"]), "UR1")
        floor = await _create_floor(async_client, project["id"])
        create = await async_client.post(
            f"/api/v1/projects/{project['id']}/rooms",
            json={
                "floor_id": floor["id"],
                "room_code": "R-UPD",
                "name": "Original",
                "room_type": "office",
            },
        )
        room_id = create.json()["id"]

        resp = await async_client.patch(
            f"/api/v1/projects/{project['id']}/rooms/{room_id}",
            json={"name": "Updated Room", "room_type": "meeting"},
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Room"
        assert resp.json()["room_type"] == "meeting"

    async def test_update_room_not_in_project(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Updating a room that belongs to another project returns 404."""
        project_a = await _create_project(async_client, str(test_user["id"]), "UR2A")
        project_b = await _create_project(async_client, str(test_user["id"]), "UR2B")
        floor_a = await _create_floor(async_client, project_a["id"])
        create = await async_client.post(
            f"/api/v1/projects/{project_a['id']}/rooms",
            json={
                "floor_id": floor_a["id"],
                "room_code": "R-GHOST",
                "name": "Ghost",
                "room_type": "other",
            },
        )
        room_id = create.json()["id"]

        resp = await async_client.patch(
            f"/api/v1/projects/{project_b['id']}/rooms/{room_id}",
            json={"name": "Nope"},
        )
        assert resp.status_code == 404


class TestDeleteRoom:
    """DELETE /api/v1/projects/{project_id}/rooms/{room_id}"""

    async def test_delete_room_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Delete existing room returns 204 and it is gone."""
        project = await _create_project(async_client, str(test_user["id"]), "DR1")
        floor = await _create_floor(async_client, project["id"])
        create = await async_client.post(
            f"/api/v1/projects/{project['id']}/rooms",
            json={
                "floor_id": floor["id"],
                "room_code": "R-DEL",
                "name": "To Delete",
                "room_type": "storage",
            },
        )
        room_id = create.json()["id"]

        resp = await async_client.delete(
            f"/api/v1/projects/{project['id']}/rooms/{room_id}",
        )
        assert resp.status_code == 204

        get_resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/rooms/{room_id}",
        )
        assert get_resp.status_code == 404
