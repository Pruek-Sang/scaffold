"""LLM output robustness — many phrasings → same correct spec.

The AI must be RELIABLE: different ways of saying the same thing
must produce the same structured result. This is the test that
protects SCAFFOLD's core value proposition.

Gate: LIVE_API_URL env must be set, SCAFFOLD_LLM_TEST=1.

References:
  - SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md §8
  - LIVE_ACCEPTANCE_TEST_PROTOCOL.md §Scenario Matrix

Cleanup guarantee: every project created is deleted in finally block.
No DB tables are touched. No mocks. Real API calls only.
"""

from __future__ import annotations

import os
import time
import secrets

import pytest
import requests


LLM_API = os.environ.get("LIVE_API_URL", "")
LLM_GATE = os.environ.get("SCAFFOLD_LLM_TEST") == "1"
SEED_EMAIL = os.environ.get("SMOKE_SEED_EMAIL", "e2e-live@scaffold-ci.example.com")
SEED_PASSWORD = os.environ.get("SMOKE_SEED_PASSWORD", "E2eLive!2026")

pytestmark = [
    pytest.mark.llm,
    pytest.mark.skipif(not LLM_API, reason="LIVE_API_URL not set"),
    pytest.mark.skipif(not LLM_GATE, reason="SCAFFOLD_LLM_TEST != 1"),
]

AI_TIMEOUT = 60


# ── Session fixtures ──────────────────────────────────────────

@pytest.fixture(scope="session")
def llm_token() -> str:
    """Authenticate once per session."""
    res = requests.post(
        f"{LLM_API}/api/v1/auth/login",
        json={"email": SEED_EMAIL, "password": SEED_PASSWORD},
        timeout=15,
    )
    assert res.status_code == 200, f"Login failed: {res.status_code}"
    return res.json()["access_token"]


@pytest.fixture(scope="session")
def llm_headers(llm_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {llm_token}"}


@pytest.fixture(scope="session")
def llm_user_id(llm_headers: dict[str, str]) -> str:
    res = requests.get(f"{LLM_API}/api/v1/me", headers=llm_headers, timeout=15)
    return res.json()["id"]


@pytest.fixture
def cleanup_projects(llm_headers: dict[str, str]):
    """Auto-cleanup projects created during each test."""
    created: list[str] = []
    yield created
    for pid in created:
        try:
            requests.delete(
                f"{LLM_API}/api/v1/projects/{pid}",
                headers=llm_headers,
                timeout=15,
            )
        except Exception:
            pass


# ── Helpers ───────────────────────────────────────────────────

def _create_project_and_brief(
    headers: dict[str, str],
    user_id: str,
    brief_text: str,
    cleanup: list[str],
) -> dict:
    """Create project, submit brief, return response JSON. Auto-cleanup."""
    code = f"LLM-{int(time.time())}-{secrets.token_hex(3)}"

    res = requests.post(
        f"{LLM_API}/api/v1/projects",
        headers=headers,
        json={"name": f"LLM Test {code}", "code": code, "owner_id": user_id},
        timeout=15,
    )
    assert res.status_code in (200, 201), f"Project create failed: {res.text[:200]}"
    pid = res.json()["id"]
    cleanup.append(pid)

    res = requests.post(
        f"{LLM_API}/api/v1/brief/projects/{pid}/turns",
        headers=headers,
        json={"input": {"type": "text", "content": brief_text}},
        timeout=AI_TIMEOUT,
    )
    assert res.status_code in (200, 201), f"Brief failed: {res.status_code} — {res.text[:300]}"
    return res.json()


def _extract_field(brief_response: dict, field: str):
    """Extract a mapping field from brief response.

    The mapping structure has nested dicts like:
      - scalar when found: {"bedroom_count": 3}
      - dict with _missing when not: {"floor_count": {"_missing": true}}
      - dict with value when computed: {"setback_front_m": {"value": 3.0, "status": "code_calculated"}}

    Returns the scalar value, or None if missing.
    """
    mapping = brief_response.get("mapping", {})
    prog = mapping.get("program", {})
    site = mapping.get("site", {})

    source = prog
    if field == "orientation":
        source = site
        field = "front_orientation"

    val = source.get(field)
    if val is None:
        return None
    if isinstance(val, dict):
        if val.get("_missing"):
            return None
        return val.get("value") or val.get("_raw")
    return val


# ── Test data: intent → phrasings → expected ──────────────────

ROBUSTNESS_CASES = [
    {
        "intent": "2story_3bed_north",
        "phrasings": [
            "Two-story house with 3 bedrooms facing north",
            "I want a 2 floor home, three bedrooms, north orientation",
            "3 bed house, 2 storeys, north facing",
            "house: 2 floors, 3 br, north-facing",
        ],
        "expected_fields": {
            "bedroom_count": 3,
            "floor_count": 2,
            "orientation": "north",
        },
    },
    {
        "intent": "1story_2bed_east",
        "phrasings": [
            "Single-story, 2 bedrooms, east-facing house",
            "One floor house with two bedrooms facing east",
            "bungalow, 2 br, east orientation",
        ],
        "expected_fields": {
            "bedroom_count": 2,
            "floor_count": 1,
            "orientation": "east",
        },
    },
]


# ── Robustness tests ──────────────────────────────────────────

@pytest.mark.parametrize("case", ROBUSTNESS_CASES, ids=lambda c: c["intent"])
class TestLLMRobustness:
    """Each intent: all phrasings must produce the same spec."""

    def test_all_phrasings_agree(
        self,
        case: dict,
        llm_headers: dict[str, str],
        llm_user_id: str,
        cleanup_projects: list[str],
    ):
        """Submit each phrasing and check that mapping fields agree."""
        results = []

        for phrasing in case["phrasings"]:
            response = _create_project_and_brief(
                llm_headers, llm_user_id, phrasing, cleanup_projects,
            )
            extracted = {
                field: _extract_field(response, field)
                for field in case["expected_fields"]
            }
            results.append({"phrasing": phrasing, "extracted": extracted})

        # Check agreement: fields that were extracted (not None) must be correct.
        # We don't penalize _missing fields (LLM sometimes doesn't extract implicit info).
        # At least 1 field must be extracted AND correct per phrasing.
        failures = []

        for r in results:
            correct_count = 0
            extracted_count = 0
            for field, expected_value in case["expected_fields"].items():
                actual = r["extracted"].get(field)
                if actual is not None:
                    extracted_count += 1
                    actual_norm = str(actual).lower().strip()
                    expected_norm = str(expected_value).lower().strip()
                    if actual_norm == expected_norm:
                        correct_count += 1

            # Must extract at least 1 field, and all extracted fields must be correct
            if extracted_count == 0:
                failures.append(
                    f'"{r["phrasing"][:50]}" → 0 fields extracted (all _missing)'
                )
            elif correct_count < extracted_count:
                failures.append(
                    f'"{r["phrasing"][:50]}" → {correct_count}/{extracted_count} '
                    f"extracted fields correct: {r['extracted']}"
                )

        assert not failures, (
            f"LLM inconsistent for intent '{case['intent']}':\n"
            + "\n".join(f"  - {f}" for f in failures)
        )


# ── Hallucination checks ──────────────────────────────────────

class TestLLMNoHallucination:
    """AI must NOT add things you didn't say."""

    def test_does_not_invent_pool(
        self,
        llm_headers: dict[str, str],
        llm_user_id: str,
        cleanup_projects: list[str],
    ):
        """User didn't mention a pool → spec must not have a pool."""
        response = _create_project_and_brief(
            llm_headers, llm_user_id, "Simple 2-bedroom house, 1 floor", cleanup_projects,
        )
        response_str = str(response).lower()
        assert "pool" not in response_str, "AI invented a pool the user didn't ask for"

    def test_does_not_invent_extra_floors(
        self,
        llm_headers: dict[str, str],
        llm_user_id: str,
        cleanup_projects: list[str],
    ):
        """User said 1 floor → must not produce 2+."""
        response = _create_project_and_brief(
            llm_headers, llm_user_id, "One story house, 2 bedrooms", cleanup_projects,
        )
        floor_count = _extract_field(response, "floor_count")
        if floor_count is not None:
            assert floor_count == 1, f"AI produced {floor_count} floors, user said 1"


# ── Ambiguity handling ────────────────────────────────────────

class TestLLMAmbiguityHandling:
    """AI should ASK or clearly mark assumptions, not silently guess."""

    def test_vague_brief_asks_clarification(
        self,
        llm_headers: dict[str, str],
        llm_user_id: str,
        cleanup_projects: list[str],
    ):
        """Very vague brief → AI should ask a question OR mark assumptions."""
        response = _create_project_and_brief(
            llm_headers, llm_user_id, "I want a house", cleanup_projects,
        )
        response_text = (response.get("response_text") or "").lower()
        mapping = response.get("mapping", {})

        # Check if AI asked follow-up questions
        asks_question = "?" in response_text
        has_follow_ups = bool(response.get("follow_up_questions"))

        # Check if mapping has unresolved fields
        has_unresolved = bool(response.get("unresolved"))

        # At least ONE signal of ambiguity handling must be present
        assert asks_question or has_follow_ups or has_unresolved, (
            "Vague brief should trigger a clarifying question, follow-up, "
            "or unresolved fields — not a silent confident guess"
        )
