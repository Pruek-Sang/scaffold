"""
Integration tests for ProjectSpec versioned CRUD endpoints.

Endpoints under test:
  POST   /api/v1/projects/{id}/specs            — create spec version (201)
  GET    /api/v1/projects/{id}/specs            — list versions (200, ordered by version desc)
  GET    /api/v1/projects/{id}/specs/{spec_id}  — get specific version (200)
  PATCH  /api/v1/projects/{id}/specs/{spec_id}  — update status only (200)

Business rules:
  - Version auto-increments (starts at 1).
  - Creating a second spec automatically gets version=2.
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
            "code": f"SPC-PRJ-{code_suffix or uuid.uuid4().hex[:6]}",
            "name": f"Spec Test Project {code_suffix}",
        },
    )
    assert resp.status_code == 201
    return resp.json()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCreateSpec:
    """POST /api/v1/projects/{project_id}/specs"""

    async def test_create_first_spec_version_1(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """First spec for a project gets version=1."""
        project = await _create_project(async_client, str(test_user["id"]), "CS1")
        payload = {
            "spec_json": {"building_type": "residential", "floors": 3},
            "source_type": "user_input",
        }
        resp = await async_client.post(
            f"/api/v1/projects/{project['id']}/specs",
            json=payload,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["version"] == 1
        assert data["status"] == "draft"
        assert data["spec_json"] == {"building_type": "residential", "floors": 3}
        assert data["source_type"] == "user_input"
        assert data["project_id"] == project["id"]

    async def test_create_second_spec_version_2(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Second spec for the same project gets version=2."""
        project = await _create_project(async_client, str(test_user["id"]), "CS2")
        # First spec
        await async_client.post(
            f"/api/v1/projects/{project['id']}/specs",
            json={"spec_json": {"version": "v1"}},
        )
        # Second spec
        resp = await async_client.post(
            f"/api/v1/projects/{project['id']}/specs",
            json={"spec_json": {"version": "v2"}},
        )
        assert resp.status_code == 201
        assert resp.json()["version"] == 2

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_create_spec_project_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Create spec under non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.post(
            f"/api/v1/projects/{fake_id}/specs",
            json={"spec_json": {"test": True}},
        )
        assert resp.status_code == 404


class TestListSpecs:
    """GET /api/v1/projects/{project_id}/specs"""

    async def test_list_specs_ordered_by_version_desc(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Specs are returned ordered by version descending."""
        project = await _create_project(async_client, str(test_user["id"]), "LS1")
        # Create 3 specs
        for v in range(1, 4):
            await async_client.post(
                f"/api/v1/projects/{project['id']}/specs",
                json={"spec_json": {"v": v}},
            )

        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/specs",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        versions = [item["version"] for item in data["items"]]
        assert versions == [3, 2, 1]  # desc order


class TestGetSpec:
    """GET /api/v1/projects/{project_id}/specs/{spec_id}"""

    async def test_get_spec_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Get specific spec version returns 200."""
        project = await _create_project(async_client, str(test_user["id"]), "GS1")
        create = await async_client.post(
            f"/api/v1/projects/{project['id']}/specs",
            json={"spec_json": {"key": "value"}},
        )
        spec_id = create.json()["id"]

        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/specs/{spec_id}",
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == spec_id

    async def test_get_spec_not_found(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Get spec that doesn't exist returns 404."""
        project = await _create_project(async_client, str(test_user["id"]), "GS2")
        fake_id = uuid.uuid4()
        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/specs/{fake_id}",
        )
        assert resp.status_code == 404


class TestUpdateSpecStatus:
    """PATCH /api/v1/projects/{project_id}/specs/{spec_id}"""

    async def test_update_spec_status(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Update spec status from draft to approved."""
        project = await _create_project(async_client, str(test_user["id"]), "US1")
        create = await async_client.post(
            f"/api/v1/projects/{project['id']}/specs",
            json={"spec_json": {"key": "value"}},
        )
        spec_id = create.json()["id"]

        resp = await async_client.patch(
            f"/api/v1/projects/{project['id']}/specs/{spec_id}",
            json={"status": "approved"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"
        # Spec JSON should remain unchanged
        assert resp.json()["spec_json"] == {"key": "value"}
