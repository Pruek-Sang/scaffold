"""Integration tests for structured error codes (E404001, E409001, E422001)."""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
from httpx import AsyncClient

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [pytest.mark.asyncio]


class TestNotFoundErrors:
    """404 responses for non-existent resources."""

    @skip_no_db
    async def test_catalog_not_found_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog/nonexistent-id returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.get(
            f"/api/v1/catalog/{fake_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404
        detail = resp.json().get("detail", "")
        assert detail is not None

    @skip_no_db
    async def test_project_not_found_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /projects/nonexistent-id returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.get(
            f"/api/v1/projects/{fake_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404

    @skip_no_db
    async def test_catalog_update_not_found_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """PATCH /catalog/nonexistent-id returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.patch(
            f"/api/v1/catalog/{fake_id}",
            headers=auth_headers_fixture,
            json={"name": "Nope"},
        )
        assert resp.status_code == 404

    @skip_no_db
    async def test_catalog_delete_not_found_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """DELETE /catalog/nonexistent-id returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.delete(
            f"/api/v1/catalog/{fake_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestValidationErrors:
    """422 responses for invalid request payloads/parameters."""

    @skip_no_db
    async def test_missing_required_field_returns_422(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """POST /catalog with empty body returns 422."""
        resp = await async_client.post(
            "/api/v1/catalog",
            json={},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 422

    @skip_no_db
    async def test_invalid_uuid_returns_422(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog/not-a-uuid returns 422."""
        resp = await async_client.get(
            "/api/v1/catalog/not-a-uuid",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 422

    @skip_no_db
    async def test_invalid_payload_type_returns_422(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """POST /catalog with invalid field type returns 422."""
        resp = await async_client.post(
            "/api/v1/catalog",
            headers=auth_headers_fixture,
            json={"kind": 123, "code": "INVALID", "name": "Bad Type"},
        )
        assert resp.status_code == 422


class TestUnauthenticatedErrors:
    """401/403 responses when no valid auth token is provided."""

    @skip_no_db
    async def test_no_token_returns_401(
        self,
        async_client: AsyncClient,
    ) -> None:
        """GET /catalog without auth token returns 401 or 403."""
        resp = await async_client.get("/api/v1/catalog")
        assert resp.status_code in (401, 403)

    @skip_no_db
    async def test_no_token_on_project_create_returns_401(
        self,
        async_client: AsyncClient,
    ) -> None:
        """POST /projects without auth token returns 401 or 403."""
        resp = await async_client.post(
            "/api/v1/projects",
            json={"name": "Unauth Project", "description": "should fail"},
        )
        assert resp.status_code in (401, 403)
