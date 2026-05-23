"""Production smoke test — fast critical-path check after deploy.

Runs against deployed Cloud Run. Must complete in < 60 seconds.
If ANY of these fail, the deploy should be rolled back.

Gate: LIVE_API_URL env must be set, SCAFFOLD_SMOKE=1.

References:
  - SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md §5
  - PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md PT-HUM-001
  - LIVE_ACCEPTANCE_TEST_PROTOCOL.md §Minimum Flow

Cleanup guarantee: every project created is deleted in finally block.
No DB tables are touched. No mocks. Real API calls only.
"""

from __future__ import annotations

import os
import time
import secrets

import pytest
import requests


SMOKE_URL = os.environ.get("LIVE_API_URL", "")
SMOKE_GATE = os.environ.get("SCAFFOLD_SMOKE") == "1"
SEED_EMAIL = os.environ.get("SMOKE_SEED_EMAIL", "e2e-live@scaffold-ci.example.com")
SEED_PASSWORD = os.environ.get("SMOKE_SEED_PASSWORD", "E2eLive!2026")

pytestmark = [
    pytest.mark.smoke,
    pytest.mark.skipif(not SMOKE_URL, reason="LIVE_API_URL not set"),
    pytest.mark.skipif(not SMOKE_GATE, reason="SCAFFOLD_SMOKE != 1"),
]

SMOKE_TIMEOUT = 15  # seconds per request (non-AI)
AI_TIMEOUT = 60     # seconds for brief/AI calls


def _make_code() -> str:
    """Unique project code to avoid collisions."""
    return f"SMOKE-{int(time.time())}-{secrets.token_hex(3)}"


# ── Session-scoped auth fixture ────────────────────────────────
# Login ONCE for the entire test session, share token across all tests.

@pytest.fixture(scope="session")
def smoke_token() -> str:
    """Authenticate once per session. Returns access token."""
    res = requests.post(
        f"{SMOKE_URL}/api/v1/auth/login",
        json={"email": SEED_EMAIL, "password": SEED_PASSWORD},
        timeout=SMOKE_TIMEOUT,
    )
    assert res.status_code == 200, f"Login failed: {res.status_code} — {res.text[:200]}"
    body = res.json()
    assert "access_token" in body, f"No access_token: {list(body.keys())}"
    return body["access_token"]


@pytest.fixture(scope="session")
def smoke_headers(smoke_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {smoke_token}"}


@pytest.fixture(scope="session")
def smoke_user_id(smoke_headers: dict[str, str]) -> str:
    """Get user_id from /me once per session."""
    res = requests.get(f"{SMOKE_URL}/api/v1/me", headers=smoke_headers, timeout=SMOKE_TIMEOUT)
    assert res.status_code == 200, f"/me failed: {res.status_code}"
    return res.json()["id"]


@pytest.fixture
def cleanup_projects(smoke_headers: dict[str, str]):
    """Register project IDs for cleanup after each test."""
    created: list[str] = []
    yield created
    for pid in created:
        try:
            requests.delete(
                f"{SMOKE_URL}/api/v1/projects/{pid}",
                headers=smoke_headers,
                timeout=SMOKE_TIMEOUT,
            )
        except Exception:
            pass


# ── The 7 critical checks ─────────────────────────────────────

class TestProductionSmoke:
    """ALL must pass or deploy is bad.

    Uses the existing seed account. Creates temporary projects,
    runs brief, then deletes the projects in cleanup.
    """

    def test_01_api_health(self):
        """API health endpoint responds 200."""
        res = requests.get(f"{SMOKE_URL}/health", timeout=SMOKE_TIMEOUT)
        assert res.status_code == 200, f"Health check failed: {res.status_code}"
        body = res.json()
        assert body.get("status") == "alive", f"Unexpected health body: {body}"

    def test_02_can_login(self, smoke_token: str):
        """Auth works with seed account — DB + auth service alive."""
        assert smoke_token, "No token from login"

    def test_03_can_read_self(self, smoke_headers: dict[str, str]):
        """GET /me returns user info — DB read works."""
        res = requests.get(f"{SMOKE_URL}/api/v1/me", headers=smoke_headers, timeout=SMOKE_TIMEOUT)
        assert res.status_code == 200, f"/me failed: {res.status_code}"
        me = res.json()
        assert me.get("id"), "No user id in /me response"
        assert me.get("email") == SEED_EMAIL, f"Email mismatch: {me.get('email')}"

    def test_04_can_create_project(
        self, smoke_headers: dict[str, str], smoke_user_id: str,
        cleanup_projects: list[str],
    ):
        """Project creation works — DB write alive."""
        code = _make_code()
        res = requests.post(
            f"{SMOKE_URL}/api/v1/projects",
            headers=smoke_headers,
            json={"name": f"Smoke Test {code}", "code": code, "owner_id": smoke_user_id},
            timeout=SMOKE_TIMEOUT,
        )
        assert res.status_code in (200, 201), f"Project create failed: {res.status_code} — {res.text[:200]}"
        project = res.json()
        pid = project["id"]
        cleanup_projects.append(pid)
        assert project.get("name"), "Project has no name"
        assert project.get("code") == code, f"Code mismatch: {project.get('code')} != {code}"

    def test_05_brief_pipeline_alive(
        self, smoke_headers: dict[str, str], smoke_user_id: str,
        cleanup_projects: list[str],
    ):
        """Brief turn returns structured mapping — AI pipeline alive.

        We assert the response structure is valid and contains mapping data.
        Exact mapping values are NOT asserted (LLM is non-deterministic).
        """
        code = _make_code()

        # Create project
        res = requests.post(
            f"{SMOKE_URL}/api/v1/projects",
            headers=smoke_headers,
            json={"name": f"Smoke Brief {code}", "code": code, "owner_id": smoke_user_id},
            timeout=SMOKE_TIMEOUT,
        )
        assert res.status_code in (200, 201), f"Project create failed: {res.text[:200]}"
        pid = res.json()["id"]
        cleanup_projects.append(pid)

        # Submit brief turn (real AI call)
        res = requests.post(
            f"{SMOKE_URL}/api/v1/brief/projects/{pid}/turns",
            headers=smoke_headers,
            json={
                "input": {
                    "type": "text",
                    "content": "two-story house, 3 bedrooms, facing north, 50 sq wah, 2.5 million THB",
                }
            },
            timeout=AI_TIMEOUT,
        )
        assert res.status_code in (200, 201), f"Brief failed: {res.status_code} — {res.text[:300]}"
        brief = res.json()

        # Assert response structure (real data, not exact values)
        assert brief.get("project_id"), "No project_id in brief response"
        assert brief.get("conversation_id"), "No conversation_id in brief response"
        assert brief.get("mapping_run_id"), "No mapping_run_id in brief response"
        assert isinstance(brief.get("mapping"), dict), "No mapping dict in brief response"
        assert brief.get("response_text"), "No response_text in brief response"

        # Assert mapping has expected top-level keys
        mapping = brief["mapping"]
        assert "program" in mapping, f"No 'program' in mapping keys: {list(mapping.keys())}"

    def test_06_rag_alive(self, smoke_headers: dict[str, str]):
        """RAG knowledge service responds with sources."""
        res = requests.get(
            f"{SMOKE_URL}/api/v1/rag/status",
            headers=smoke_headers,
            timeout=SMOKE_TIMEOUT,
        )
        assert res.status_code == 200, f"RAG status failed: {res.status_code}"
        body = res.json()
        source_count = body.get("source_count", 0)
        assert source_count > 0, f"RAG has no sources (source_count={source_count})"

    def test_07_can_list_projects(self, smoke_headers: dict[str, str]):
        """Project list endpoint works — basic read after auth."""
        res = requests.get(
            f"{SMOKE_URL}/api/v1/projects",
            headers=smoke_headers,
            timeout=SMOKE_TIMEOUT,
        )
        assert res.status_code == 200, f"Project list failed: {res.status_code}"
        body = res.json()
        assert "items" in body, f"No 'items' in project list: {list(body.keys())}"
        assert isinstance(body["items"], list), "items is not a list"
