"""
Integration tests for Conversation + Message CRUD endpoints.

Conversation endpoints (under project):
  POST   /api/v1/projects/{id}/conversations              — create (201)
  GET    /api/v1/projects/{id}/conversations              — list (200)
  GET    /api/v1/projects/{id}/conversations/{conv_id}    — get (200)
  PATCH  /api/v1/projects/{id}/conversations/{conv_id}    — update (200)
  DELETE /api/v1/projects/{id}/conversations/{conv_id}    — delete (204)

Message endpoints (under conversation):
  POST   /api/v1/conversations/{conv_id}/messages         — send (201)
  GET    /api/v1/conversations/{conv_id}/messages         — list (200)

Uses project_factory (conftest) for prerequisite project creation.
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


class TestCreateConversation:
    """POST /api/v1/projects/{project_id}/conversations"""

    async def test_create_conversation_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Create a conversation under a project returns 201."""
        proj = await project_factory()
        payload = {"title": "Design Discussion", "status": "active"}
        resp = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "Design Discussion"
        assert data["project_id"] == proj["id"]

    async def test_create_conversation_auto_increment(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Conversation numbers auto-increment per project."""
        proj = await project_factory()
        c1 = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json={"title": "First", "status": "active"},
            headers=auth_headers_fixture,
        )
        c2 = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json={"title": "Second", "status": "active"},
            headers=auth_headers_fixture,
        )
        assert c1.status_code == 201
        assert c2.status_code == 201
        assert c2.json()["conversation_no"] == c1.json()["conversation_no"] + 1

    async def test_create_conversation_project_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Create conversation under non-existent project returns 404."""
        fake_id = uuid.uuid4()
        payload = {"title": "Ghost Chat", "status": "active"}
        resp = await async_client.post(
            f"/api/v1/projects/{fake_id}/conversations",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestListConversations:
    """GET /api/v1/projects/{project_id}/conversations"""

    async def test_list_conversations_empty(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing when none exist returns empty paginated response."""
        proj = await project_factory()
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/conversations",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] == 0

    async def test_list_conversations_with_data(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing returns created conversations."""
        proj = await project_factory()
        for i in range(2):
            await async_client.post(
                f"/api/v1/projects/{proj['id']}/conversations",
                json={"title": f"Chat {i}", "status": "active"},
                headers=auth_headers_fixture,
            )
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/conversations",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2


class TestGetConversation:
    """GET /api/v1/projects/{project_id}/conversations/{conv_id}"""

    async def test_get_conversation_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Get existing conversation returns 200."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json={"title": "Lookup", "status": "active"},
            headers=auth_headers_fixture,
        )
        conv_id = create.json()["id"]
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/conversations/{conv_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == conv_id


class TestUpdateConversation:
    """PATCH /api/v1/projects/{project_id}/conversations/{conv_id}"""

    async def test_update_conversation_title(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Update conversation title returns updated conversation."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json={"title": "Original", "status": "active"},
            headers=auth_headers_fixture,
        )
        conv_id = create.json()["id"]
        resp = await async_client.patch(
            f"/api/v1/projects/{proj['id']}/conversations/{conv_id}",
            json={"title": "Renamed"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        assert resp.json()["title"] == "Renamed"


class TestDeleteConversation:
    """DELETE /api/v1/projects/{project_id}/conversations/{conv_id}"""

    async def test_delete_conversation_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Delete conversation returns 204 and it's gone."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json={"title": "To Delete", "status": "active"},
            headers=auth_headers_fixture,
        )
        conv_id = create.json()["id"]
        resp = await async_client.delete(
            f"/api/v1/projects/{proj['id']}/conversations/{conv_id}",
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 204)
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/conversations/{conv_id}",
            headers=auth_headers_fixture,
        )
        assert get_resp.status_code == 404


class TestSendMessage:
    """POST /api/v1/conversations/{conv_id}/messages"""

    async def test_send_message_success(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Send a message to a conversation returns 201."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json={"title": "Chat", "status": "active"},
            headers=auth_headers_fixture,
        )
        conv_id = create.json()["id"]
        resp = await async_client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "Hello World", "role": "user"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["content"] == "Hello World"

    async def test_send_message_conversation_not_found(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
    ) -> None:
        """Send message to non-existent conversation returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.post(
            f"/api/v1/conversations/{fake_id}/messages",
            json={"content": "Ghost message", "role": "user"},
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 404


class TestListMessages:
    """GET /api/v1/conversations/{conv_id}/messages"""

    async def test_list_messages_empty(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing messages when none exist returns empty response."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json={"title": "Empty Chat", "status": "active"},
            headers=auth_headers_fixture,
        )
        conv_id = create.json()["id"]
        resp = await async_client.get(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] == 0

    async def test_list_messages_with_data(
        self,
        async_client: AsyncClient,
        auth_headers_fixture: dict[str, str],
        project_factory,
    ) -> None:
        """Listing returns sent messages."""
        proj = await project_factory()
        create = await async_client.post(
            f"/api/v1/projects/{proj['id']}/conversations",
            json={"title": "Active Chat", "status": "active"},
            headers=auth_headers_fixture,
        )
        conv_id = create.json()["id"]
        for i in range(2):
            await async_client.post(
                f"/api/v1/conversations/{conv_id}/messages",
                json={"content": f"Message {i}", "role": "user"},
                headers=auth_headers_fixture,
            )
        resp = await async_client.get(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=auth_headers_fixture,
        )
        assert resp.status_code == 200
