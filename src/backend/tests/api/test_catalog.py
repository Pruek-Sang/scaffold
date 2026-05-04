"""
Integration tests for CatalogEntry CRUD endpoints (global, not project-scoped).

Endpoints under test:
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_DEFAULT_ENTRY: dict[str, Any] = {
    "kind": "cable_type",
    "code": "CBL-4X16",
    "name": "4x16 mm² Copper Cable",
    "unit": "m",
    "discipline": "electrical",
    "description": "Standard power cable",
    "manufacturer": "CableCo",
    "is_active": True,
}


async def _create_entry(
    client: AsyncClient,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {**_DEFAULT_ENTRY, **(overrides or {})}
    resp = await client.post("/api/v1/catalog", json=payload)
    assert resp.status_code == 201
    return resp.json()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCreateCatalogEntry:
    """POST /api/v1/catalog"""

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_create_entry_success(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Create a catalog entry returns 201."""
        resp = await async_client.post("/api/v1/catalog", json=_DEFAULT_ENTRY)
        assert resp.status_code == 201
        data = resp.json()
        assert data["kind"] == "cable_type"
        assert data["code"] == "CBL-4X16"
        assert data["name"] == "4x16 mm² Copper Cable"
        assert data["unit"] == "m"
        assert data["discipline"] == "electrical"
        assert data["is_active"] is True
        assert "id" in data

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_create_entry_with_data(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Create an entry with polymorphic JSONB data."""
        payload = {**_DEFAULT_ENTRY, "code": "CBL-2X4", "data": {"voltage": 230, "material": "copper"}}
        resp = await async_client.post("/api/v1/catalog", json=payload)
        assert resp.status_code == 201
        assert resp.json()["data"] == {"voltage": 230, "material": "copper"}


class TestListCatalog:
    """GET /api/v1/catalog"""

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_list_empty(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Listing with no entries returns empty."""
        resp = await async_client.get("/api/v1/catalog")
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_list_all_entries(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Listing returns all catalog entries."""
        await _create_entry(async_client, {"code": "CBL-A"})
        await _create_entry(async_client, {"code": "CBL-B"})
        resp = await async_client.get("/api/v1/catalog")
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_list_filter_by_kind(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Filtering by kind returns only matching entries."""
        await _create_entry(async_client, {"code": "CBL-FILTER", "kind": "cable_type"})
        await _create_entry(async_client, {"code": "FIX-001", "kind": "fixture"})

        resp = await async_client.get("/api/v1/catalog?kind=cable_type")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["kind"] == "cable_type"


class TestGetCatalogEntry:
    """GET /api/v1/catalog/{entry_id}"""

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_get_entry_success(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Get existing entry returns 200."""
        entry = await _create_entry(async_client, {"code": "CBL-GET"})
        resp = await async_client.get(f"/api/v1/catalog/{entry['id']}")
        assert resp.status_code == 200
        assert resp.json()["id"] == entry["id"]

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_get_entry_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Get non-existent entry returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.get(f"/api/v1/catalog/{fake_id}")
        assert resp.status_code == 404


class TestUpdateCatalogEntry:
    """PATCH /api/v1/catalog/{entry_id}"""

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_update_entry(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Update entry name and description returns 200."""
        entry = await _create_entry(async_client, {"code": "CBL-UPD"})
        resp = await async_client.patch(
            f"/api/v1/catalog/{entry['id']}",
            json={"name": "Updated Cable", "is_active": False},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Updated Cable"
        assert data["is_active"] is False
        # Other fields unchanged
        assert data["kind"] == "cable_type"

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_update_entry_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Update non-existent entry returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.patch(
            f"/api/v1/catalog/{fake_id}",
            json={"name": "Nope"},
        )
        assert resp.status_code == 404


class TestDeleteCatalogEntry:
    """DELETE /api/v1/catalog/{entry_id}"""

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_delete_entry_success(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Delete existing entry returns 204 and it is gone."""
        entry = await _create_entry(async_client, {"code": "CBL-DEL"})
        resp = await async_client.delete(f"/api/v1/catalog/{entry['id']}")
        assert resp.status_code == 204

        get_resp = await async_client.get(f"/api/v1/catalog/{entry['id']}")
        assert get_resp.status_code == 404

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_delete_entry_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Delete non-existent entry returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.delete(f"/api/v1/catalog/{fake_id}")
        assert resp.status_code == 404
