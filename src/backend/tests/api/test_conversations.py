"""
Integration tests for Conversation + Message CRUD endpoints.

Conversation endpoints:
  POST   /api/v1/projects/{id}/conversations           — create (201, auto-increments)
  GET    /api/v1/projects/{id}/conversations           — list (200)
  GET    /api/v1/projects/{id}/conversations/{conv_id} — get single (200)
  PATCH  /api/v1/projects/{id}/conversations/{conv_id} — update title (200)
  DELETE /api/v1/projects/{id}/conversations/{conv_id} — delete (204)

Message endpoints:
  POST   /api/v1/conversations/{conv_id}/messages  — send message (201)
  GET    /api/v1/conversations/{conv_id}/messages  — list messages (200)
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
            "code": f"CONV-PRJ-{code_suffix or uuid.uuid4().hex[:6]}",
            "name": f"Conv Test Project {code_suffix}",
        },
    )
    assert resp.status_code == 201
    return resp.json()


async def _create_conversation(
    client: AsyncClient,
    project_id: str,
    title: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if title:
        payload["title"] = title
    resp = await client.post(
        f"/api/v1/projects/{project_id}/conversations",
        json=payload,
    )
    assert resp.status_code == 201
    return resp.json()


# ---------------------------------------------------------------------------
# Conversation Tests
# ---------------------------------------------------------------------------


class TestCreateConversation:
    """POST /api/v1/projects/{project_id}/conversations"""

    async def test_create_conversation_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Create a conversation returns 201 with conversation_no=1."""
        project = await _create_project(async_client, str(test_user["id"]), "CC1")
        resp = await async_client.post(
            f"/api/v1/projects/{project['id']}/conversations",
            json={"title": "Design Discussion"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["conversation_no"] == 1
        assert data["title"] == "Design Discussion"
        assert data["project_id"] == project["id"]

    async def test_create_conversation_auto_increment(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Creating two conversations auto-increments conversation_no."""
        project = await _create_project(async_client, str(test_user["id"]), "CC2")
        conv1 = await _create_conversation(async_client, project["id"])
        assert conv1["conversation_no"] == 1

        conv2 = await _create_conversation(async_client, project["id"])
        assert conv2["conversation_no"] == 2

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_create_conversation_project_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Create conversation under non-existent project returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.post(
            f"/api/v1/projects/{fake_id}/conversations",
            json={"title": "Ghost Chat"},
        )
        assert resp.status_code == 404


class TestListConversations:
    """GET /api/v1/projects/{project_id}/conversations"""

    async def test_list_conversations_empty(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing with no conversations returns empty."""
        project = await _create_project(async_client, str(test_user["id"]), "LC1")
        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/conversations",
        )
        assert resp.status_code == 200
        assert resp.json()["items"] == []
        assert resp.json()["total"] == 0

    async def test_list_conversations_with_data(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing returns all conversations for the project."""
        project = await _create_project(async_client, str(test_user["id"]), "LC2")
        for i in range(3):
            await _create_conversation(
                async_client, project["id"], f"Chat {i}",
            )

        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/conversations",
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 3


class TestGetConversation:
    """GET /api/v1/projects/{project_id}/conversations/{conv_id}"""

    async def test_get_conversation_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Get existing conversation returns 200."""
        project = await _create_project(async_client, str(test_user["id"]), "GC1")
        conv = await _create_conversation(async_client, project["id"], "My Chat")

        resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/conversations/{conv['id']}",
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == conv["id"]
        assert resp.json()["title"] == "My Chat"


class TestUpdateConversation:
    """PATCH /api/v1/projects/{project_id}/conversations/{conv_id}"""

    async def test_update_conversation_title(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Update conversation title returns the updated conversation."""
        project = await _create_project(async_client, str(test_user["id"]), "UC1")
        conv = await _create_conversation(async_client, project["id"], "Old Title")

        resp = await async_client.patch(
            f"/api/v1/projects/{project['id']}/conversations/{conv['id']}",
            json={"title": "New Title"},
        )
        assert resp.status_code == 200
        assert resp.json()["title"] == "New Title"


class TestDeleteConversation:
    """DELETE /api/v1/projects/{project_id}/conversations/{conv_id}"""

    async def test_delete_conversation_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Delete existing conversation returns 204 and it is gone."""
        project = await _create_project(async_client, str(test_user["id"]), "DC1")
        conv = await _create_conversation(async_client, project["id"])

        resp = await async_client.delete(
            f"/api/v1/projects/{project['id']}/conversations/{conv['id']}",
        )
        assert resp.status_code == 204

        get_resp = await async_client.get(
            f"/api/v1/projects/{project['id']}/conversations/{conv['id']}",
        )
        assert get_resp.status_code == 404


# ---------------------------------------------------------------------------
# Message Tests
# ---------------------------------------------------------------------------


class TestSendMessage:
    """POST /api/v1/conversations/{conv_id}/messages"""

    async def test_send_message_success(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Send a message in a conversation returns 201."""
        project = await _create_project(async_client, str(test_user["id"]), "SM1")
        conv = await _create_conversation(async_client, project["id"])

        payload = {
            "author_id": str(test_user["id"]),
            "role": "user",
            "content": "What is the building height?",
        }
        resp = await async_client.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json=payload,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["role"] == "user"
        assert data["content"] == "What is the building height?"
        assert data["conversation_id"] == conv["id"]
        assert data["author_id"] == str(test_user["id"])

    @pytest.mark.xfail(
        strict=True,
        reason="XF-LEGACY: Pre-existing CRUD test state dependency. Owner: @cipher. Ticket: TD-008. Closes when: Reclassified into specific code within 1 phase.",
    )
    async def test_send_message_conversation_not_found(
        self,
        async_client: AsyncClient,
    ) -> None:
        """Send message to non-existent conversation returns 404."""
        fake_id = uuid.uuid4()
        resp = await async_client.post(
            f"/api/v1/conversations/{fake_id}/messages",
            json={"role": "user", "content": "Hello"},
        )
        assert resp.status_code == 404


class TestListMessages:
    """GET /api/v1/conversations/{conv_id}/messages"""

    async def test_list_messages_empty(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing messages with none returns empty."""
        project = await _create_project(async_client, str(test_user["id"]), "LM1")
        conv = await _create_conversation(async_client, project["id"])

        resp = await async_client.get(
            f"/api/v1/conversations/{conv['id']}/messages",
        )
        assert resp.status_code == 200
        assert resp.json()["items"] == []
        assert resp.json()["total"] == 0

    async def test_list_messages_with_data(
        self,
        async_client: AsyncClient,
        test_user: dict[str, Any],
    ) -> None:
        """Listing returns messages in chronological order."""
        project = await _create_project(async_client, str(test_user["id"]), "LM2")
        conv = await _create_conversation(async_client, project["id"])

        # Send two messages
        msg1 = await async_client.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json={"role": "user", "content": "First"},
        )
        msg2 = await async_client.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json={"role": "assistant", "content": "Second"},
        )

        resp = await async_client.get(
            f"/api/v1/conversations/{conv['id']}/messages",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        # Messages are ordered by created_at asc
        assert data["items"][0]["content"] == "First"
        assert data["items"][1]["content"] == "Second"
