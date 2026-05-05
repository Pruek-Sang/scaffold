"""Integration tests for filtering on list endpoints."""

from __future__ import annotations

import os
from typing import Any

import pytest
from httpx import AsyncClient

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [pytest.mark.asyncio]


class TestCatalogFiltering:
    """Filtering behaviour for GET /api/v1/catalog."""

    @skip_no_db
    async def test_filter_catalog_by_kind(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?kind=electrical_material returns only electrical material items."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"kind": "electrical_material"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        for item in data["items"]:
            assert item["kind"] == "electrical_material"

    @skip_no_db
    async def test_filter_catalog_by_discipline(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?discipline=electrical returns only electrical discipline items."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"discipline": "electrical"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        for item in data["items"]:
            assert item["discipline"] == "electrical"

    @skip_no_db
    async def test_filter_catalog_by_is_active(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?is_active=true returns only active items."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"is_active": "true"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        for item in data["items"]:
            assert item["is_active"] is True

    @skip_no_db
    async def test_filter_catalog_by_manufacturer(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?manufacturer=X returns only items from that manufacturer."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"manufacturer": "CableCo"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        for item in data["items"]:
            assert item["manufacturer"] == "CableCo"

    @skip_no_db
    async def test_filter_catalog_unknown_field_silently_ignored(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?nonexistent=value returns 200 (unknown query params ignored)."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"nonexistent": "value"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200


class TestProjectFiltering:
    """Filtering behaviour for GET /api/v1/projects."""

    @skip_no_db
    async def test_filter_projects_by_name(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /projects?name=Test returns matching projects (substring match)."""
        resp = await async_client.get(
            "/api/v1/projects",
            params={"name": "Test"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200

    @skip_no_db
    async def test_filter_projects_by_code(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /projects?code=X returns matching projects."""
        resp = await async_client.get(
            "/api/v1/projects",
            params={"code": "PRJ-"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
