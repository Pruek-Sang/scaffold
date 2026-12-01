"""
Integration tests for spec versioning, immutability, and finalization.

Tests the business rules in :class:`app.services.spec_service.SpecService`:
  - ``is_latest`` flag management (create marks old versions as not latest)
  - Immutability (non-latest spec update returns 409)
  - Finalization (double-finalize returns 409)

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


class TestSpecIsLatest:
    """is_latest flag management on create."""

    @skip_no_db
    async def test_create_spec_sets_is_latest_true(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """First spec for a project should have is_latest=True."""
        proj = await project_factory()
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs",
            json={"spec_json": {"load": "100kW"}, "status": "draft"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        assert resp.json()["is_latest"] is True

    @skip_no_db
    async def test_new_spec_marks_old_ones_not_latest(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Creating a second spec sets the first spec's is_latest to False."""
        proj = await project_factory()
        spec1 = (
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/specs",
                json={"spec_json": {"v": 1}, "status": "draft"},
                headers=auth_headers_fixture,
            )
        ).json()

        spec2 = (
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/specs",
                json={"spec_json": {"v": 2}, "status": "draft"},
                headers=auth_headers_fixture,
            )
        ).json()

        # Verify spec1 is no longer latest
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/specs/{spec1['id']}",
            headers=auth_headers_fixture,
        )
        assert get_resp.status_code == 200
        assert get_resp.json()["is_latest"] is False

        # Verify spec2 is latest
        assert spec2["is_latest"] is True

    async def test_nonfitting_stair_revision_keeps_previous_latest_spec(
        self, async_client, auth_headers_fixture, project_factory,
    ) -> None:
        project = await project_factory()
        base = f"/api/v1/projects/{project['id']}/specs"
        original_json = {"program": {"floor_count": 2, "bedroom_count": 3,
            "bathroom_count": 2, "parking_count": 1}}
        response = await async_client.post(base, json={"spec_json": original_json, "status": "draft"},
                                           headers=auth_headers_fixture)
        assert response.status_code == 201, response.text
        original = response.json()
        revision = await async_client.post(f"{base}/{original['id']}/revise",
            json={"edits": {"program.stair_design": {"type": "u_shaped", "available_width_mm": 1000}}},
            headers=auth_headers_fixture)
        assert revision.status_code == 409, revision.text
        assert revision.json()["detail"]["code"] == "NEEDS_ENGINEER_INPUT"
        assert revision.json()["detail"]["field_path"] == "program.stair_design"
        reloaded = await async_client.get(f"{base}/{original['id']}", headers=auth_headers_fixture)
        assert reloaded.status_code == 200, reloaded.text
        assert reloaded.json()["is_latest"] is True
        assert reloaded.json()["spec_json"] == original_json
        listing = await async_client.get(base, headers=auth_headers_fixture)
        assert listing.status_code == 200, listing.text
        assert listing.json()["total"] == 1


class TestSpecImmutability:
    """Non-latest specs cannot be edited."""

    @skip_no_db
    async def test_update_latest_spec_succeeds(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Updating the latest spec should succeed."""
        proj = await project_factory()
        spec = (
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/specs",
                json={"spec_json": {"load": "100kW"}, "status": "draft"},
                headers=auth_headers_fixture,
            )
        ).json()

        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}",
            json={"status": "active"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "active"

    @skip_no_db
    async def test_update_non_latest_spec_returns_409(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Updating a non-latest spec should return 409 with E409002."""
        proj = await project_factory()
        spec1 = (
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/specs",
                json={"spec_json": {"v": 1}, "status": "draft"},
                headers=auth_headers_fixture,
            )
        ).json()

        # Create a second spec to make spec1 non-latest
        await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs",
            json={"spec_json": {"v": 2}, "status": "draft"},
            headers=auth_headers_fixture,
        )

        # Try updating the now-non-latest spec1
        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}/specs/{spec1['id']}",
            json={"status": "active"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 409
        detail = resp.json().get("detail", {})
        if isinstance(detail, dict):
            assert detail.get("code") == "E409002"

    @skip_no_db
    async def test_update_nonexistent_spec_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Updating a spec that doesn't belong to the project returns 404."""
        proj = await project_factory()
        fake_id = uuid.uuid4()
        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}/specs/{fake_id}",
            json={"status": "active"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestFinalizeSpec:
    """Spec finalization (status = 'finalized')."""

    @skip_no_db
    async def test_finalize_spec_succeeds(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Finalizing a draft spec returns status 'finalized'."""
        proj = await project_factory()
        spec = (
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/specs",
                json={"spec_json": {"load": "100kW"}, "status": "draft"},
                headers=auth_headers_fixture,
            )
        ).json()

        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/finalize",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "finalized"

    @skip_no_db
    async def test_double_finalize_returns_409(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Finalizing an already-finalized spec returns 409."""
        proj = await project_factory()
        spec = (
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/specs",
                json={"spec_json": {"load": "100kW"}, "status": "draft"},
                headers=auth_headers_fixture,
            )
        ).json()

        await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/finalize",
            headers=auth_headers_fixture,
        )

        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/specs/{spec['id']}/finalize",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 409
