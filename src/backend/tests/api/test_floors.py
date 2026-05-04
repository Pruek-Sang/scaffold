"""
Integration tests for Floor CRUD endpoints (nested under project).

Endpoints under test:
  POST   /api/v1/projects/{id}/floors            — create (201)
  GET    /api/v1/projects/{id}/floors            — list (200)
  GET    /api/v1/projects/{id}/floors/{floor_id} — get (200)
  PATCH  /api/v1/projects/{id}/floors/{floor_id} — update (200)
  DELETE /api/v1/projects/{id}/floors/{floor_id} — delete (204)

Edge cases:
  - 404 when parent project does not exist
  - 404 when floor does not belong to the project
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
            "code": f"FLR-PRJ-{code_suffix or uuid.uuid4().hex[:6]}",
            "name": f"Floor Test Project {code_suffix}",
        },
    )
    assert resp.status_code == 201
    return resp.json()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCreateFloor:
    """POST /api/v1/projects/{project_id}/floors"""

    async def test_create_floor_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create a floor under an existing project returns 201."""
        project = await _create_project(async_client, str(test_user["id"]), "CF1")
        payload = {"floor_number": 1, "name": "Ground Floor", "area_sqm": 500.0}
        resp = await async_client.post(
            f"/api/v1/projects/{project['id']}/floors",
            json=payload,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["floor_number"] == 1
        assert data["name"] == "Ground Floor"
        assert data["project_id"] == project["id"]
        assert float(data["area_sqm"]) == 500.0

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_create_floor_project_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Create floor under non-existent project returns 404."""
        fake_id = uuid.uuid4()
        payload = {"floor_number": 1, "name": "Lost Floor"}
        resp = await async_client.post(
            f"/api/v1/projects/{fake_id}/floors",
            json=payload,
        )
        assert resp.status_code == 404
        assert "project not found" in resp.json()["detail"].lower()


class TestListFloors:
    """GET /api/v1/projects/{project_id}/floors"""

    async def test_list_floors_empty(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing floors when none exist returns empty paginated response."""
        project = await _create_project(async_client, str(test_user["id"]), "LF1")
        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/floors",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_list_floors_with_data(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing returns all floors for the project."""
        project = await _create_project(async_client, str(test_user["id"]), "LF2")
        for fn in range(3):
            await async_client.post(
                f"/api/v1/projects/{project['id']}/floors",
                json={"floor_number": fn, "name": f"Floor {fn}"},
            )

        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/floors",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["items"]) == 3

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_list_floors_project_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Listing floors for non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.get(f"/api/v1/projects/{fake_id}/floors")
        assert resp.status_code == 404


class TestGetFloor:
    """GET /api/v1/projects/{project_id}/floors/{floor_id}"""

    async def test_get_floor_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Get existing floor returns 200."""
        project = await _create_project(async_client, str(test_user["id"]), "GF1")
        create = await async_client.post(
            f"/api/v1/projects/{project['id']}/floors",
            json={"floor_number": 2, "name": "Second Floor"},
        )
        floor_id = create.json()["id"]

        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/floors/{floor_id}",
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == floor_id
        assert resp.json()["name"] == "Second Floor"

    async def test_get_floor_not_found(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Get floor that doesn't belong to project returns 404."""
        project_a = await _create_project(async_client, str(test_user["id"]), "GF2A")
        project_b = await _create_project(async_client, str(test_user["id"]), "GF2B")

        create = await async_client.post(
            f"/api/v1/projects/{project_a['id']}/floors",
            json={"floor_number": 1, "name": "Floor A"},
        )
        floor_id = create.json()["id"]

        # Try to get it via project_b
        resp = await async_client.get(
            f"/api/v1/projects/{project_b['id']}/floors/{floor_id}",
        )
        assert resp.status_code == 404
        assert "floor not found" in resp.json()["detail"].lower()


class TestUpdateFloor:
    """PATCH /api/v1/projects/{project_id}/floors/{floor_id}"""

    async def test_update_floor_name(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Update floor name returns the updated floor."""
        project = await _create_project(async_client, str(test_user["id"]), "UF1")
        create = await async_client.post(
            f"/api/v1/projects/{project['id']}/floors",
            json={"floor_number": 3, "name": "Third Floor"},
        )
        floor_id = create.json()["id"]

        resp = await async_client.patch(
            f"/api/v1/projects/{project['id']}/floors/{floor_id}",
            json={"name": "Updated Third Floor"},
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Third Floor"


class TestDeleteFloor:
    """DELETE /api/v1/projects/{project_id}/floors/{floor_id}"""

    async def test_delete_floor_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Delete existing floor returns 204 and it's gone."""
        project = await _create_project(async_client, str(test_user["id"]), "DF1")
        create = await async_client.post(
            f"/api/v1/projects/{project['id']}/floors",
            json={"floor_number": 99, "name": "To Delete"},
        )
        floor_id = create.json()["id"]

        resp = await async_client.delete(
            f"/api/v1/projects/{project['id']}/floors/{floor_id}",
        )
        assert resp.status_code == 204

        # Verify it's gone
        get_resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/floors/{floor_id}",
        )
        assert get_resp.status_code == 404
