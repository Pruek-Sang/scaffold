"""
Integration tests for CatalogEntry CRUD endpoints (global, not project-scoped).

Endpoints:
  POST   /api/v1/catalog              — create (201)
  GET    /api/v1/catalog              — list all (200)
  GET    /api/v1/catalog?kind=...     — filter by kind (200)
  GET    /api/v1/catalog/{id}         — get by id (200)
  PATCH  /api/v1/catalog/{id}         — update (200)
  DELETE /api/v1/catalog/{id}         — delete (204)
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


async def _create_entry(
    async_client: AsyncClient,
    headers: dict[str, str],
    **overrides: Any,
) -> dict:
    """Create a catalog entry via API. Returns entry dict."""
    payload = {
        "kind": overrides.pop("kind", "cable_type"),
        "code": overrides.pop("code", f"CBL-{uuid.uuid4().hex[:6]}"),
        "name": overrides.pop("name", "Test Cable"),
        "unit": overrides.pop("unit", "m"),
        "discipline": overrides.pop("discipline", "electrical"),
        "is_active": overrides.pop("is_active", True),
        **overrides,
    }
    resp = await async_client.post("/api/v1/catalog", json=payload, headers=headers)
    assert resp.status_code in (200, 201), f"Create entry failed: {resp.status_code} {resp.text[:300]}"
    return resp.json()


class TestCreateCatalogEntry:
    """POST /api/v1/catalog"""

    async def test_create_entry_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Create a catalog entry with valid payload returns 201."""
        entry = await _create_entry(async_client, auth_headers_fixture)
        assert entry["kind"] == "cable_type"
        assert entry["discipline"] == "electrical"
        assert "id" in entry

    async def test_create_entry_with_data(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Create entry with complete data returns 201."""
        code = f"PIPE-{uuid.uuid4().hex[:4]}"
        entry = await _create_entry(
            async_client, auth_headers_fixture,
            kind="pipe", code=code, name="PVC Pipe 2 inch",
            unit="m", discipline="sanitary",
            manufacturer="PipeCo", is_active=True,
        )
        assert entry["kind"] == "pipe"
        assert entry["code"] == code
        assert entry["manufacturer"] == "PipeCo"


class TestListCatalog:
    """GET /api/v1/catalog"""

    async def test_list_all_entries(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Listing returns all entries (including seed data)."""
        resp = await async_client.get("/api/v1/catalog", headers=auth_headers_fixture)
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] >= 0

    async def test_list_filter_by_kind(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Filtering by kind returns only matching entries."""
        code1 = f"FIXT-{uuid.uuid4().hex[:4]}"
        code2 = f"FIXT-{uuid.uuid4().hex[:4]}"
        await _create_entry(async_client, auth_headers_fixture, kind="fixture", code=code1, name="Fixture A", unit="ea")
        await _create_entry(async_client, auth_headers_fixture, kind="fixture", code=code2, name="Fixture B", unit="ea")
        resp = await async_client.get("/api/v1/catalog?kind=fixture", headers=auth_headers_fixture)
        assert resp.status_code == 200
        data = resp.json()
        for item in data["items"]:
            assert item["kind"] == "fixture"
        assert data["total"] >= 2


class TestGetCatalogEntry:
    """GET /api/v1/catalog/{entry_id}"""

    async def test_get_entry_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Get existing entry returns 200."""
        entry = await _create_entry(async_client, auth_headers_fixture)
        resp = await async_client.get(f"/api/v1/catalog/{entry['id']}", headers=auth_headers_fixture)
        assert resp.status_code == 200
        assert resp.json()["id"] == entry["id"]

    async def test_get_entry_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Get non-existent entry returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.get(f"/api/v1/catalog/{fake_id}", headers=auth_headers_fixture)
        assert resp.status_code == 404


class TestUpdateCatalogEntry:
    """PATCH /api/v1/catalog/{entry_id}"""

    async def test_update_entry(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Update entry name returns updated entry."""
        entry = await _create_entry(async_client, auth_headers_fixture)
        resp = await async_client.patch(
            f"/api/v1/catalog/{entry['id']}",
            json={"name": "Updated Cable Name"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Cable Name"

    async def test_update_entry_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Update non-existent entry returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.patch(
            f"/api/v1/catalog/{fake_id}",
            json={"name": "Nope"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestDeleteCatalogEntry:
    """DELETE /api/v1/catalog/{entry_id}"""

    async def test_delete_entry_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Delete existing entry returns 204 and is gone."""
        entry = await _create_entry(async_client, auth_headers_fixture)
        resp = await async_client.delete(f"/api/v1/catalog/{entry['id']}", headers=auth_headers_fixture)
        assert resp.status_code in (200, 204)
        get_resp = await async_client.get(f"/api/v1/catalog/{entry['id']}", headers=auth_headers_fixture)
        assert get_resp.status_code == 404

    async def test_delete_entry_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Delete non-existent entry returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.delete(f"/api/v1/catalog/{fake_id}", headers=auth_headers_fixture)
        assert resp.status_code == 404
