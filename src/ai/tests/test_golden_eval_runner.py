"""Golden eval runner — sends Thai construction text to live RAG and checks responses.

This module is designed for scheduled biweekly evaluation (nightly-rag-eval.yml).
It loads golden test cases from YAML, registers a single CI user, and sends each
case to the live deployed gateway API for fuzzy correctness checking.

Run:   pytest src/ai/tests/test_golden_eval_runner.py -v
Envs:  LIVE_API_URL    (required — set in CI workflow)
       CI_USER_PREFIX  (optional, default "ci-golden")
"""

from __future__ import annotations

import os
import re
import uuid
from typing import Any

import httpx
import pytest
import pytest_asyncio

from src.ai.rag.golden_eval import GoldenCase, load_golden_cases

URL = os.getenv("LIVE_API_URL", "")
_CI_PREFIX = os.getenv("CI_USER_PREFIX", "ci-golden")

pytestmark = pytest.mark.skipif(not URL, reason="LIVE_API_URL not set")

# ---------------------------------------------------------------------------
# Session-scoped fixture — single user + project for all 20 golden cases
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session")
async def authenticated_client() -> tuple[httpx.AsyncClient, str]:
    """Register a CI user, login, create a project, and return (client, project_id).

    The same user and project are reused across all 20 golden test cases to
    avoid creating 20 separate database records per eval run.
    """
    user_suffix = uuid.uuid4().hex[:12]
    email = f"{_CI_PREFIX}-{user_suffix}@scaffold-ci.example.com"
    password = f"GE!{uuid.uuid4().hex[:16]}"
    project_name = f"GoldenEval-{uuid.uuid4().hex[:8]}"

    async with httpx.AsyncClient(base_url=URL, timeout=30) as setup_client:
        # --- Register ---
        reg_resp = await setup_client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "display_name": "CI Golden Eval",
            },
        )
        assert reg_resp.status_code in (200, 201), (
            f"Registration failed: {reg_resp.status_code} {reg_resp.text[:300]}"
        )
        owner_id = reg_resp.json()["id"]

        # --- Login ---
        login_resp = await setup_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login_resp.status_code == 200, (
            f"Login failed: {login_resp.status_code} {login_resp.text[:300]}"
        )
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # --- Create project ---
        proj_resp = await setup_client.post(
            "/api/v1/projects",
            json={
                "owner_id": owner_id,
                "name": project_name,
                "code": f"GE-{uuid.uuid4().hex[:6].upper()}",
            },
            headers=headers,
        )
        assert proj_resp.status_code in (200, 201), (
            f"Project creation failed: {proj_resp.status_code} {proj_resp.text[:300]}"
        )
        project_id = proj_resp.json()["id"]

    # Create a dedicated authenticated client that lives for the session
    client = httpx.AsyncClient(base_url=URL, timeout=60, headers=headers)
    try:
        yield (client, str(project_id))
    finally:
        del_resp = await client.delete(f"/api/v1/projects/{project_id}")
        assert del_resp.status_code in (200, 204, 404), (
            f"Golden eval project cleanup failed: {del_resp.status_code}"
        )
        await client.aclose()


# ---------------------------------------------------------------------------
# Load golden test cases at module level for parametrization
# ---------------------------------------------------------------------------

_cases = load_golden_cases()
assert len(_cases) == 20, f"Expected 20 golden cases, got {len(_cases)}"
_ids = [c.id for c in _cases]

# ---------------------------------------------------------------------------
# Check 1: Liveness — response received, no timeout, no 500
# ---------------------------------------------------------------------------


def _check_liveness(response: httpx.Response) -> None:
    """Assert the API responded with a 2xx status and within timeout."""
    assert response.status_code in (200, 201), (
        f"Brief turn returned {response.status_code}: {response.text[:500]}"
    )


# ---------------------------------------------------------------------------
# Check 2: Structural conformance — mapping is non-empty, has expected keys
# ---------------------------------------------------------------------------


def _check_structural(body: dict[str, Any]) -> None:
    """Assert the response body has the expected structure."""
    mapping = body.get("mapping")
    assert isinstance(mapping, dict), f"mapping must be a dict, got {type(mapping)}"
    assert len(mapping) > 0, "mapping must not be empty"

    # Verify other top-level fields
    assert body.get("project_id") is not None, "project_id must not be None"
    assert body.get("conversation_id") is not None, "conversation_id must not be None"
    assert body.get("mode") is not None, "mode must not be None"

    follow_up = body.get("follow_up_questions")
    assert isinstance(follow_up, list), (
        f"follow_up_questions must be a list, got {type(follow_up)}"
    )

    spec_gen = body.get("spec_generated")
    assert isinstance(spec_gen, bool), (
        f"spec_generated must be a bool, got {type(spec_gen)}"
    )

    unresolved = body.get("unresolved")
    assert isinstance(unresolved, list), (
        f"unresolved must be a list, got {type(unresolved)}"
    )

    confidence = body.get("confidence")
    assert isinstance(confidence, dict), (
        f"confidence must be a dict, got {type(confidence)}"
    )


# ---------------------------------------------------------------------------
# Check 3: Value sanity — numeric values are positive and reasonable
# ---------------------------------------------------------------------------


def _check_value_sanity(body: dict[str, Any]) -> None:
    """Check that numeric values in the mapping are positive and not absurdly large.

    This is a soft sanity check: values that look numeric are parsed and
    validated to be in the range (0, 100_000_000).

    The upper bound covers all Thai construction domain values:
    area (sq.m.), budget (THB), dimensions (m), load (kg), and counts.
    """
    mapping = body.get("mapping", {})
    for key, value in mapping.items():
        # Check native numeric types (int, float) directly
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            assert 0 < value < 100_000_000, (
                f"Numeric value {value} for key '{key}' is unreasonable: "
                f"expected 0 < n < 100_000_000"
            )
            continue

        if not isinstance(value, str):
            continue

        # Try to parse as a number (handle ranges like "120-150" and "3,000,000")
        cleaned = value.replace(",", "").strip()

        # Guard: negative values should fail (e.g., "-5" is invalid)
        if cleaned.startswith("-"):
            pytest.fail(
                f"Negative value '{value}' for key '{key}' is invalid — "
                f"expected positive numbers only"
            )

        if "-" in cleaned:
            parts = cleaned.split("-", 1)
            nums: list[float] = []
            for p in parts:
                p = p.strip()
                try:
                    nums.append(float(p))
                except ValueError:
                    pass
            if nums:
                for n in nums:
                    assert 0 < n < 100_000_000, (
                        f"Value '{value}' for key '{key}' contains unreasonable "
                        f"number {n}: expected 0 < n < 100_000_000"
                    )
        else:
            try:
                n = float(cleaned)
            except ValueError:
                continue
            assert 0 < n < 100_000_000, (
                f"Value '{value}' for key '{key}' is unreasonable: "
                f"expected 0 < n < 100_000_000"
            )


# ---------------------------------------------------------------------------
# Check 4: Expected mapping overlap — at least 50% of expected keys present
# ---------------------------------------------------------------------------


def _check_expected_keys(golden_case: GoldenCase, body: dict[str, Any]) -> None:
    """Fuzzy check: at least 50% of expected_mapping keys appear in the response.

    This is intentionally lenient — LLM output is non-deterministic, so we
    check key *presence* rather than exact value matches. The goal is to
    detect regressions where large swaths of expected fields go missing.
    """
    expected = golden_case.expected_mapping
    if not expected:
        return  # no expectations to check

    actual_mapping = body.get("mapping", {})
    if not actual_mapping:
        pytest.fail(
            f"expected mapping keys {list(expected.keys())} "
            f"but response mapping is empty"
        )

    # Normalize keys: response may use different casing or separators
    norm_actual = _normalize_keys(actual_mapping)
    norm_expected = _normalize_keys(expected)

    found = norm_expected.keys() & norm_actual.keys()
    ratio = len(found) / len(norm_expected) if norm_expected else 1.0

    assert ratio >= 0.5, (
        f"Expected mapping overlap too low: {len(found)}/{len(norm_expected)} "
        f"keys found ({ratio:.0%}). "
        f"Missing: {sorted(set(norm_expected.keys()) - found)}"
    )


def _normalize_keys(d: dict[str, Any]) -> dict[str, Any]:
    """Normalize dictionary keys for fuzzy comparison.

    - Lowercase
    - Strip whitespace
    - Replace underscores, hyphens, spaces with single underscore
    """
    result: dict[str, Any] = {}
    for key, value in d.items():
        normalized = re.sub(r"[\s_-]+", "_", key.strip().lower())
        result[normalized] = value
    return result


# ---------------------------------------------------------------------------
# Parametrized test — one per golden case
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("golden_case", _cases, ids=_ids)
@pytest.mark.asyncio
async def test_golden_case(
    golden_case: GoldenCase,
    authenticated_client: tuple[httpx.AsyncClient, str],
) -> None:
    """Run all 4 checks against one golden test case.

    Each test sends the case input as a fresh conversation (conversation_id=None)
    so every test is independent.
    """
    client, project_id = authenticated_client

    payload: dict[str, Any] = {
        "conversation_id": None,
        "input": {
            "type": "text",
            "content": golden_case.input,
        },
    }

    response = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json=payload,
    )

    # ---- Check 1: Liveness ----
    _check_liveness(response)
    body = response.json()

    # ---- Check 2: Structural conformance ----
    _check_structural(body)

    # ---- Check 3: Value sanity ----
    _check_value_sanity(body)

    # ---- Check 4: Expected mapping overlap ----
    _check_expected_keys(golden_case, body)
