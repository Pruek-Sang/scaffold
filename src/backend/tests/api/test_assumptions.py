"""
Integration tests for assumption CRUD + lifecycle transitions.

Endpoints (nested under projects → specs):
  POST   .../assumptions                     — create (201)
  GET    .../assumptions                     — list (200)
  GET    .../assumptions/{id}                — get (200)
  PATCH  .../assumptions/{id}                — update (200)
  POST   .../assumptions/{id}/transition     — lifecycle (200)

Depends on a real database (DATABASE_URL env var).
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
from httpx import AsyncClient

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


# ── Helpers ─────────────────────────────────────────────────────────


async def _create_spec(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    project_id: str,
) -> dict[str, Any]:
    """Create a draft spec and return the parsed response."""
    resp = await async_client.post(
        f"/api/v1/projects/{project_id}/specs",
        json={"spec_json": {"load": "100kW"}, "status": "draft"},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    return resp.json()


async def _create_assumption(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    project_id: str,
    spec_id: str,
    field_path: str = "load",
    assumption_text: str = "Assumed load",
) -> dict[str, Any]:
    """Create an assumption and return the parsed response."""
    resp = await async_client.post(
        f"/api/v1/projects/{project_id}/specs/{spec_id}/assumptions",
        json={"field_path": field_path, "assumption_text": assumption_text},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    return resp.json()


# ── Tests ────────────────────────────────────────────────────────────


class TestCreateAssumption:
    """POST .../assumptions — create assumption."""

    @skip_no_db
    async def test_create_assumption_default_status(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Assumption created without explicit status defaults to 'unknown'."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])

        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions",
            json={"field_path": "load", "assumption_text": "Assume 100kW"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["field_path"] == "load"
        assert data["assumption_text"] == "Assume 100kW"
        assert data["status"] == "unknown"
        assert data["project_spec_id"] == spec["id"]

    @skip_no_db
    async def test_create_assumption_spec_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Creating assumption under non-existent spec returns 404."""
        proj = await project_factory()
        fake_id = uuid.uuid4()
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{fake_id}/assumptions",
            json={"field_path": "load", "assumption_text": "Test"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404

    @skip_no_db
    async def test_create_assumption_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Creating assumption under non-existent project returns 404."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        fake_pid = uuid.uuid4()
        resp = await async_client.post(
            f"/api/v1/projects/{fake_pid}/specs/{spec['id']}/assumptions",
            json={"field_path": "load", "assumption_text": "Test"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestListAssumptions:
    """GET .../assumptions — list assumptions for spec."""

    @skip_no_db
    async def test_list_assumptions_for_spec(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing returns paginated assumptions belonging to the spec."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        await _create_assumption(async_client, auth_headers_fixture, proj["id"], spec["id"])

        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert len(data["items"]) >= 1

    @skip_no_db
    async def test_list_assumptions_empty_spec(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Spec with no assumptions returns empty list."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])

        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0
        assert data["items"] == []


class TestGetAssumption:
    """GET .../assumptions/{id} — get single assumption."""

    @skip_no_db
    async def test_get_assumption_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get existing assumption returns 200."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        assumption = await _create_assumption(
            async_client, auth_headers_fixture, proj["id"], spec["id"],
        )

        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions/{assumption['id']}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == assumption["id"]

    @skip_no_db
    async def test_get_assumption_cross_spec_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Getting an assumption from a different spec returns 404."""
        proj = await project_factory()
        spec_a = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        spec_b = (
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/specs",
                json={"spec_json": {"v": 2}, "status": "draft"},
                headers=auth_headers_fixture,
            )
        ).json()
        assumption = await _create_assumption(
            async_client, auth_headers_fixture, proj["id"], spec_a["id"],
        )

        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/specs/{spec_b['id']}/assumptions/{assumption['id']}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404

    @skip_no_db
    async def test_get_assumption_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Getting non-existent assumption returns 404."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        fake_id = uuid.uuid4()
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions/{fake_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestUpdateAssumption:
    """PATCH .../assumptions/{id} — update assumption text/confidence."""

    @skip_no_db
    async def test_update_assumption_text(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Updating assumption text returns updated text."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        assumption = await _create_assumption(
            async_client, auth_headers_fixture, proj["id"], spec["id"],
        )

        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions/{assumption['id']}",
            json={"assumption_text": "Updated text"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["assumption_text"] == "Updated text"
        # Status should remain unchanged
        assert resp.json()["status"] == "unknown"


class TestTransitionAssumption:
    """POST .../assumptions/{id}/transition — lifecycle transitions."""

    @skip_no_db
    async def test_transition_unknown_to_confirmed(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Transition unknown → confirmed succeeds."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        assumption = await _create_assumption(
            async_client, auth_headers_fixture, proj["id"], spec["id"],
        )

        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions/{assumption['id']}/transition",
            json={"status": "confirmed"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "confirmed"

    @skip_no_db
    async def test_transition_unknown_to_default(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Transition unknown → default succeeds."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        assumption = await _create_assumption(
            async_client, auth_headers_fixture, proj["id"], spec["id"],
        )

        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions/{assumption['id']}/transition",
            json={"status": "default"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "default"

    @skip_no_db
    async def test_transition_invalid_returns_400(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Transition signed → unknown returns 400."""
        proj = await project_factory()
        spec = await _create_spec(async_client, auth_headers_fixture, proj["id"])
        assumption = await _create_assumption(
            async_client, auth_headers_fixture, proj["id"], spec["id"],
        )

        # First transition to confirmed
        await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions/{assumption['id']}/transition",
            json={"status": "confirmed"},
            headers=auth_headers_fixture,
        )

        # Then to signed
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions/{assumption['id']}/transition",
            json={"status": "signed"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "signed"

        # Now try to transition from signed to unknown (invalid)
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/assumptions/{assumption['id']}/transition",
            json={"status": "unknown"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 400
