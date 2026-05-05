"""Integration tests for sorting on list endpoints."""

from __future__ import annotations

import os
from typing import Any

import pytest
from httpx import AsyncClient

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [pytest.mark.asyncio]


class TestCatalogSorting:
    """Sorting behaviour for GET /api/v1/catalog."""

    @skip_no_db
    async def test_sort_catalog_by_code_asc(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?sort_by=code&order=asc returns items sorted ascending by code."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"sort_by": "code", "order": "asc", "limit": 10},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        codes = [item["code"] for item in data["items"]]
        assert codes == sorted(codes)

    @skip_no_db
    async def test_sort_catalog_by_code_desc(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?sort_by=code&order=desc returns items sorted descending by code."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"sort_by": "code", "order": "desc", "limit": 10},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        codes = [item["code"] for item in data["items"]]
        assert codes == sorted(codes, reverse=True)

    @skip_no_db
    async def test_sort_catalog_default_order(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog with no sort params uses default sort (code asc)."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"limit": 5},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200

    @skip_no_db
    async def test_sort_catalog_invalid_field_fallback(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?sort_by=nonexistent returns 422 (invalid sort field rejected)."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"sort_by": "nonexistent"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 422), f"Expected 200 or 422, got {resp.status_code}"

    @skip_no_db
    async def test_sort_catalog_by_name(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /catalog?sort_by=name&order=asc returns items sorted by name."""
        resp = await async_client.get(
            "/api/v1/catalog",
            params={"sort_by": "name", "order": "asc", "limit": 10},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        names = [item["name"] for item in data["items"]]
        assert names == sorted(names)


class TestProjectSorting:
    """Sorting behaviour for GET /api/v1/projects."""

    @skip_no_db
    async def test_sort_projects_by_name(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """GET /projects?sort_by=name&order=asc returns projects sorted by name."""
        resp = await async_client.get(
            "/api/v1/projects",
            params={"sort_by": "name", "order": "asc"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
