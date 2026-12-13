"""Post-deploy integration tests — RAG status, brief citations, and RAG search.

Extends the existing smoke test with RAG-specific checks against the live deployed
gateway. All tests share a single module-scoped auth fixture to minimise user
registrations (one user per module run).

Run:   pytest scratch/test_post_deploy_integration.py -v
Envs:  LIVE_API_URL (set in CD workflow)
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import httpx
import pytest
import pytest_asyncio

URL = os.getenv("LIVE_API_URL", "")

pytestmark = pytest.mark.skipif(not URL, reason="LIVE_API_URL not set")


# ---------------------------------------------------------------------------
# Shared auth fixture — register + login once per module
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def test_email() -> str:
    return f"ci-integ-{uuid.uuid4().hex[:12]}@scaffold-ci.example.com"


@pytest.fixture(scope="module")
def test_password() -> str:
    return "IntegTest!2026"


@pytest.fixture(scope="module")
def test_display_name() -> str:
    return "CI Integration"


@pytest_asyncio.fixture(scope="module")
async def auth_context(
    test_email: str,
    test_password: str,
    test_display_name: str,
) -> dict[str, Any]:
    """Register a throw-away user, login, and return auth tokens + user data.

    Returns:
        dict with keys: access_token, headers, user_id, email, password.
    """
    async with httpx.AsyncClient(base_url=URL, timeout=15) as client:
        # --- Register ---
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": test_email,
                "password": test_password,
                "display_name": test_display_name,
            },
        )
        assert reg_resp.status_code in (200, 201), (
            f"Registration failed: {reg_resp.status_code} {reg_resp.text[:300]}"
        )
        reg_data = reg_resp.json()

        # --- Login with 429 retry (backend enforces 5 logins/min) ---
        import asyncio

        token: str = ""
        for attempt in range(4):
            login_resp = await client.post(
                "/api/v1/auth/login",
                json={"email": test_email, "password": test_password},
            )
            if login_resp.status_code == 200:
                token = login_resp.json()["access_token"]
                break
            if login_resp.status_code == 429:
                retry_after = login_resp.headers.get("Retry-After")
                delay = max(65.0, float(retry_after)) if retry_after else 65.0
                print(f"  [RateLimit] Login 429 in auth_context, waiting {delay:.0f}s "
                      f"(attempt {attempt + 1}/4, "
                      f"Retry-After={retry_after or 'N/A'})...")
                await asyncio.sleep(delay)
                continue
            assert False, (
                f"Login failed: {login_resp.status_code} {login_resp.text[:300]}"
            )
        else:
            raise RuntimeError("Login failed after 4 retries (rate limit exhausted)")

        assert token, "Login returned empty token"

        return {
            "access_token": token,
            "headers": {"Authorization": f"Bearer {token}"},
            "user_id": reg_data["id"],
            "email": test_email,
            "password": test_password,
        }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_rag_status_authenticated(auth_context: dict[str, Any]) -> None:
    """GET /api/v1/rag/status must return vector store metadata.

    Validates the shape: source_count, chunk_count, embedded_chunk_count, vector_ready.
    Logs actual values for debugging in CD logs.
    """
    headers: dict[str, str] = auth_context["headers"]
    async with httpx.AsyncClient(base_url=URL, timeout=15) as client:
        resp = await client.get("/api/v1/rag/status", headers=headers)
        assert resp.status_code == 200, (
            f"RAG status failed: {resp.status_code} {resp.text[:300]}"
        )

        body = resp.json()
        source_count: int = body["source_count"]
        chunk_count: int = body["chunk_count"]
        embedded_chunk_count: int = body["embedded_chunk_count"]
        vector_ready: bool = body["vector_ready"]

        assert isinstance(source_count, int), f"source_count must be int, got {type(source_count)}"
        assert isinstance(chunk_count, int), f"chunk_count must be int, got {type(chunk_count)}"
        assert isinstance(embedded_chunk_count, int), (
            f"embedded_chunk_count must be int, got {type(embedded_chunk_count)}"
        )
        assert isinstance(vector_ready, bool), (
            f"vector_ready must be bool, got {type(vector_ready)}"
        )

        # Log for debugging in CD
        print(f"  [RAG Status] source_count={source_count}, chunk_count={chunk_count}, "
              f"embedded_chunk_count={embedded_chunk_count}, vector_ready={vector_ready}")


@pytest.mark.asyncio
async def test_brief_turn_citations_and_mapping_depth(auth_context: dict[str, Any]) -> None:
    """Submit a brief turn and verify citations, mapping, confidence, and mode.

    Citations are mandatory for Phase 23.5 strict live acceptance; a deployed
    RAG path with zero citations is NEEDS_EVIDENCE/FAIL, not PASS.
    """
    headers: dict[str, str] = auth_context["headers"]
    user_id: str = auth_context["user_id"]

    async with httpx.AsyncClient(base_url=URL, timeout=60) as client:
        # --- Create project ---
        project_payload = {
            "owner_id": user_id,
            "name": f"Integ Test Project {uuid.uuid4().hex[:8]}",
            "code": f"INT-{uuid.uuid4().hex[:6].upper()}",
        }
        proj_resp = await client.post("/api/v1/projects", json=project_payload, headers=headers)
        assert proj_resp.status_code in (200, 201), (
            f"Project creation failed: {proj_resp.status_code} {proj_resp.text[:300]}"
        )
        project_id: str = proj_resp.json()["id"]

        # --- Submit brief turn ---
        try:
            brief_payload = {
                "conversation_id": None,
                "input": {
                    "type": "text",
                    "content": "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตร.ว.",
                },
            }
            turn_resp = await client.post(
                f"/api/v1/brief/projects/{project_id}/turns",
                json=brief_payload,
                headers=headers,
            )
            assert turn_resp.status_code in (200, 201), (
                f"Brief turn failed: {turn_resp.status_code} {turn_resp.text[:500]}"
            )
            body = turn_resp.json()

            # --- Assert citations ---
            citations: list[dict[str, Any]] = body.get("citations", [])
            assert isinstance(citations, list), (
                f"citations must be a list, got {type(citations)}"
            )
            assert citations, "citations must be non-empty for strict live acceptance"
            for i, citation in enumerate(citations):
                assert "chunk_id" in citation, f"citation[{i}] missing chunk_id"
                assert "source_path" in citation, f"citation[{i}] missing source_path"
                score = citation.get("score")
                assert isinstance(score, (int, float)), (
                    f"citation[{i}] score must be numeric, got {type(score)}"
                )
                assert score >= 0, f"citation[{i}] score must be >= 0, got {score}"

            # --- Assert mapping ---
            mapping: dict[str, Any] = body.get("mapping", {})
            assert isinstance(mapping, dict), (
                f"mapping must be a dict, got {type(mapping)}"
            )
            assert len(mapping) > 0, "mapping must be a non-empty dict"

            # --- Assert follow_up_questions ---
            follow_up: list[str] = body.get("follow_up_questions", [])
            assert isinstance(follow_up, list), (
                f"follow_up_questions must be a list, got {type(follow_up)}"
            )

            # --- Assert spec_generated ---
            spec_gen: bool = body.get("spec_generated", None)
            assert isinstance(spec_gen, bool), (
                f"spec_generated must be a bool, got {type(spec_gen)}"
            )

            # --- Assert mode ---
            mode: str = body.get("mode", "")
            assert isinstance(mode, str) and mode, (
                f"mode must be a non-empty string, got {mode!r}"
            )

            # --- Assert confidence ---
            confidence: dict[str, Any] = body.get("confidence", {})
            assert isinstance(confidence, dict), (
                f"confidence must be a dict, got {type(confidence)}"
            )
            for key, val in confidence.items():
                assert isinstance(val, (int, float)), (
                    f"confidence[{key}] must be numeric, got {type(val)}"
                )
                assert 0.0 <= val <= 1.0, (
                    f"confidence[{key}] must be between 0 and 1, got {val}"
                )

            print(f"  [Brief Turn] project_id={project_id}, mode={mode}, "
                  f"citations={len(citations)}, spec_generated={spec_gen}, "
                  f"confidence_keys={list(confidence.keys())}")
        finally:
            del_resp = await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
            assert del_resp.status_code in (200, 204, 404), (
                f"Integration project cleanup failed: {del_resp.status_code}"
            )


@pytest.mark.asyncio
async def test_rag_search_authenticated(auth_context: dict[str, Any]) -> None:
    """POST /api/v1/rag/search must return search results.

    Validates response shape: query, mode, latency_ms, hits (list).
    Logs latency_ms for performance tracking.
    """
    headers: dict[str, str] = auth_context["headers"]

    async with httpx.AsyncClient(base_url=URL, timeout=30) as client:
        search_payload = {
            "query": "บ้านเดี่ยว 2 ชั้น",
            "top_k": 3,
            "embedding_mode": "none",
        }
        resp = await client.post("/api/v1/rag/search", json=search_payload, headers=headers)
        assert resp.status_code == 200, (
            f"RAG search failed: {resp.status_code} {resp.text[:300]}"
        )

        body = resp.json()

        # Assert shape
        query: str = body["query"]
        mode: str = body["mode"]
        latency_ms: int | float = body["latency_ms"]
        hits: list[dict[str, Any]] = body["hits"]

        assert isinstance(query, str), f"query must be string, got {type(query)}"
        assert isinstance(mode, str), f"mode must be string, got {type(mode)}"
        assert isinstance(latency_ms, (int, float)), (
            f"latency_ms must be numeric, got {type(latency_ms)}"
        )
        assert isinstance(hits, list), f"hits must be a list, got {type(hits)}"

        # Log latency for performance tracking
        print(f"  [RAG Search] query={query!r}, mode={mode}, "
              f"latency_ms={latency_ms}, hits={len(hits)}")
