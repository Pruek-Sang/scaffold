"""Integration tests for account and project command-surface reads."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


class TestCurrentUser:
    """GET /api/v1/me"""

    async def test_get_me_returns_auth_context(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        auth_user: dict[str, Any],
    ) -> None:
        resp = await async_client.get("/api/v1/me", headers=auth_headers_fixture)

        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == str(auth_user["id"])
        assert data["email"] == auth_user["email"]
        assert data["display_name"] == auth_user["display_name"]
        assert data["roles"] == auth_user["role_names"]

    async def test_get_me_requires_auth(self, async_client: AsyncClient) -> None:
        resp = await async_client.get("/api/v1/me")

        assert resp.status_code == 401


class TestProjectSurfaceReads:
    """Project command-surface read endpoints."""

    async def test_project_surface_endpoints_return_empty_pages(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        project = await project_factory()

        for suffix in ("validation", "exports", "review-tasks"):
            resp = await async_client.get(
                f"/api/v1/projects/{project['id']}/{suffix}",
                headers=auth_headers_fixture,
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data == {"items": [], "total": 0, "offset": 0, "limit": 100}

    async def test_review_tasks_returns_project_queue_items(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
        test_session: AsyncSession,
    ) -> None:
        from app.models.ops_security import ReviewTask

        project = await project_factory()
        task = ReviewTask(
            project_id=uuid.UUID(project["id"]),
            task_type="engineer_review",
            title="Confirm stair headroom",
            priority="high",
            status="open",
            assigned_role="Design Engineer",
            task_metadata={"source": "api-test"},
        )
        test_session.add(task)
        await test_session.commit()

        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/review-tasks",
            headers=auth_headers_fixture,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["title"] == "Confirm stair headroom"
        assert data["items"][0]["metadata"] == {"source": "api-test"}

    async def test_project_surface_returns_404_for_unknown_project(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        resp = await async_client.get(
            f"/api/v1/projects/{uuid.uuid4()}/review-tasks",
            headers=auth_headers_fixture,
        )

        assert resp.status_code == 404
