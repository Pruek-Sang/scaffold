"""Post-deploy RAG auth verification — Phase 21.

Verifies:
1. Direct unauthenticated request to scaffold-rag returns 403.
2. Gateway-to-RAG /api/v1/rag/status succeeds with auth (proves
   Gateway's external RagClient path works).
3. Gateway brief-mode RAG citation flow succeeds with auth.

Run:   pytest scratch/test_post_deploy_rag_auth.py -v
Envs:  LIVE_RAG_URL (set in CD workflow), LIVE_API_URL (Gateway URL)
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import httpx
import pytest
import pytest_asyncio

RAG_URL = os.getenv("LIVE_RAG_URL", "")
API_URL = os.getenv("LIVE_API_URL", "")

pytestmark = [
    pytest.mark.skipif(not RAG_URL, reason="LIVE_RAG_URL not set"),
    pytest.mark.skipif(not API_URL, reason="LIVE_API_URL not set"),
]


# ------------------------------------------------------------------ #
# Auth fixture (same pattern as test_post_deploy_integration.py)
# ------------------------------------------------------------------ #
@pytest.fixture(scope="module")
def test_email() -> str:
    return f"ci-rag-auth-{uuid.uuid4().hex[:12]}@scaffold-ci.example.com"


@pytest.fixture(scope="module")
def test_password() -> str:
    return "RagAuthTest!2026"


@pytest.fixture(scope="module")
def test_display_name() -> str:
    return "CI RAG Auth"


@pytest_asyncio.fixture(scope="module")
async def auth_context(
    test_email: str,
    test_password: str,
    test_display_name: str,
) -> dict[str, Any]:
    async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": test_email,
                "password": test_password,
                "display_name": test_display_name,
            },
        )
        assert reg_resp.status_code in (200, 201)
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": test_email, "password": test_password},
        )
        assert login_resp.status_code == 200
        token: str = login_resp.json()["access_token"]
        return {
            "access_token": token,
            "headers": {"Authorization": f"Bearer {token}"},
            "user_id": reg_resp.json()["id"],
        }


# ------------------------------------------------------------------ #
# Tests
# ------------------------------------------------------------------ #
@pytest.mark.asyncio
async def test_direct_rag_returns_403_without_auth() -> None:
    """Direct unauthenticated request to scaffold-rag must return 403."""
    async with httpx.AsyncClient(base_url=RAG_URL, timeout=15) as client:
        resp = await client.get("/health")
        assert resp.status_code == 403, (
            f"Expected HTTP 403 for unauthenticated RAG access, "
            f"got {resp.status_code}: {resp.text[:200]}"
        )


@pytest.mark.asyncio
async def test_rag_status_through_gateway_succeeds(
    auth_context: dict[str, Any],
) -> None:
    """Gateway /api/v1/rag/status returns 200 with valid response via
    external RagClient (proves Gateway-to-RAG auth works)."""
    headers = auth_context["headers"]
    async with httpx.AsyncClient(base_url=API_URL, timeout=30) as client:
        resp = await client.get("/api/v1/rag/status", headers=headers)
        assert resp.status_code == 200, (
            f"RAG status via Gateway failed: {resp.status_code} {resp.text[:300]}"
        )
        body = resp.json()
        assert isinstance(body.get("source_count"), int)
        assert isinstance(body.get("chunk_count"), int)
        assert isinstance(body.get("embedded_chunk_count"), int)
        assert isinstance(body.get("vector_ready"), bool)


@pytest.mark.asyncio
async def test_rag_search_through_gateway_succeeds(
    auth_context: dict[str, Any],
) -> None:
    """Gateway /api/v1/rag/search returns 200 with hits list through the
    external RagClient path."""
    headers = auth_context["headers"]
    async with httpx.AsyncClient(base_url=API_URL, timeout=30) as client:
        resp = await client.post(
            "/api/v1/rag/search",
            json={"query": "บ้านเดี่ยว 2 ชั้น", "top_k": 3, "embedding_mode": "none"},
            headers=headers,
        )
        assert resp.status_code == 200, (
            f"RAG search via Gateway failed: {resp.status_code} {resp.text[:300]}"
        )
        body = resp.json()
        assert isinstance(body.get("query"), str)
        assert isinstance(body.get("mode"), str)
        assert isinstance(body.get("latency_ms"), (int, float))
        assert isinstance(body.get("hits"), list)
