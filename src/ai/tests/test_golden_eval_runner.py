"""Golden eval runner — sends Thai construction text to live RAG and checks responses.

This module is designed for scheduled biweekly evaluation (nightly-rag-eval.yml).
It loads golden test cases from YAML, registers a single CI user, and sends each
case to the live deployed gateway API for fuzzy correctness checking.

Run:   pytest src/ai/tests/test_golden_eval_runner.py -v
Envs:  LIVE_API_URL    (required — set in CI workflow)
       CI_USER_PREFIX  (optional, default "ci-golden")
"""

from __future__ import annotations

from collections.abc import AsyncIterator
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


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def authenticated_client() -> AsyncIterator[tuple[httpx.AsyncClient, str]]:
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

# Out-of-envelope residential storey counts (>3 floors, e.g. 5-storey house)
# intentionally fail closed with HTTP 409 Conflict (StairGeometryInputError /
# NEEDS_ENGINEER_RECONFIRMATION) instead of fabricating geometry or returning 500.
_FAIL_CLOSED_OUT_OF_ENVELOPE_IDS = frozenset({"TC-012"})


def _check_liveness(golden_case: GoldenCase, response: httpx.Response) -> bool:
    """Assert the API responded with 2xx (or expected fail-closed 409), never 500.

    Returns True when a full 2xx mapping body is expected; False when the case
    hit an expected fail-closed 409 rejection for out-of-envelope input.
    """
    if (
        golden_case.id in _FAIL_CLOSED_OUT_OF_ENVELOPE_IDS
        and response.status_code == 409
    ):
        body = response.json()
        assert body.get("detail"), f"Expected structured 409 detail, got: {body}"
        return False

    assert response.status_code in (200, 201), (
        f"Brief turn returned {response.status_code}: {response.text[:500]}"
    )
    return True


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


_MAPPING_SECTIONS = (
    "program",
    "site",
    "catalog",
    "engineering",
    "roof",
    "structure",
    "solar",
)
_STRICTLY_POSITIVE_KEYS = frozenset(
    {
        "floor_count",
        "bedroom_count",
        "bathroom_count",
        "land_area_sqw",
        "lot_area",
        "area_sqwah",
        "plot_width_m",
        "lot_width",
        "plot_depth_m",
        "lot_depth",
        "budget_million_thb",
        "wall_thickness",
        "external_wall_mm",
        "internal_wall_mm",
        "floor_thickness",
        "slab_thickness_mm",
    }
)
_PHASE28_KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "floor_count": ("floors", "building_floors", "working_levels"),
    "bedroom_count": ("bedrooms",),
    "bathroom_count": ("bathrooms",),
    "budget_million_thb": ("budget",),
    "land_area_sqw": ("land_area",),
    "lot_area": ("land_area",),
    "area_sqwah": ("land_area",),
    "plot_width_m": ("width_m", "land_width_m"),
    "lot_width": ("width_m", "land_width_m"),
    "plot_depth_m": ("depth_m", "land_length_m", "length_m"),
    "lot_depth": ("depth_m", "land_length_m", "length_m"),
    "residential_brief_profile": ("building_type",),
    "target_area_sqm": ("area_sqm",),
    "gfa_sqm": ("area_sqm",),
}
_SUPPORTED_PHASE28_KEYS = frozenset(
    alias
    for aliases in _PHASE28_KEY_ALIASES.values()
    for alias in aliases
    if alias != "building_type"
)


def _iter_mapping_leaves(mapping: dict[str, Any]) -> list[tuple[str, Any]]:
    """Flatten nested Phase 28 mapping sections into (key, value) pairs."""
    leaves: list[tuple[str, Any]] = []
    for key, value in mapping.items():
        if key == "__conversation_state":
            continue
        if isinstance(value, dict):
            if "value" in value and not any(
                sub in value for sub in _MAPPING_SECTIONS
            ):
                leaves.append((key, value["value"]))
            else:
                for sub_key, sub_val in value.items():
                    if sub_key == "site_boundary_vertices":
                        continue
                    if isinstance(sub_val, dict) and "value" in sub_val:
                        leaves.append((sub_key, sub_val["value"]))
                    else:
                        leaves.append((sub_key, sub_val))
        else:
            leaves.append((key, value))
    return leaves


def _check_value_sanity(body: dict[str, Any]) -> None:
    """Check that numeric values in nested mapping sections are non-negative and sane.

    Validates both top-level and nested Phase 28 section values so regressions
    producing negative or absurdly large numbers (>= 100,000,000) fail loudly.
    """
    mapping = body.get("mapping", {})
    for key, value in _iter_mapping_leaves(mapping):
        if value is None or isinstance(value, bool):
            continue

        # Check native numeric types (int, float) directly
        if isinstance(value, (int, float)):
            if key in _STRICTLY_POSITIVE_KEYS:
                assert 0 < value < 100_000_000, (
                    f"Numeric value {value} for key '{key}' is unreasonable: "
                    f"expected 0 < n < 100_000_000"
                )
            else:
                assert 0 <= value < 100_000_000, (
                    f"Numeric value {value} for key '{key}' is unreasonable: "
                    f"expected 0 <= n < 100_000_000"
                )
            continue

        if not isinstance(value, str):
            continue

        # Try to parse as a number (handle ranges like "120-150" and "3,000,000")
        cleaned = value.replace(",", "").strip()

        # Guard: negative values should fail (e.g., "-5" is invalid)
        if re.fullmatch(r"-\d+(?:\.\d+)?", cleaned):
            pytest.fail(
                f"Negative value '{value}' for key '{key}' is invalid — "
                f"expected non-negative numbers only"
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
            if len(nums) == 2:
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
            assert 0 <= n < 100_000_000, (
                f"Value '{value}' for key '{key}' is unreasonable: "
                f"expected 0 <= n < 100_000_000"
            )


# ---------------------------------------------------------------------------
# Check 4: Expected mapping overlap — at least 50% of supported keys present
# ---------------------------------------------------------------------------


def _extract_present_normalized_keys(actual_mapping: dict[str, Any]) -> set[str]:
    """Collect normalized non-null keys from flat or nested Phase 28 mappings."""
    present: set[str] = set()
    for key, value in _iter_mapping_leaves(actual_mapping):
        if value is None or value == "" or value == {} or value == []:
            continue
        norm_key = re.sub(r"[\s_-]+", "_", key.strip().lower())
        present.add(norm_key)
        for alias in _PHASE28_KEY_ALIASES.get(norm_key, ()):
            present.add(alias)
    return present


def _check_expected_keys(golden_case: GoldenCase, body: dict[str, Any]) -> None:
    """Fuzzy check: at least 50% of supported expected_mapping keys appear in mapping.

    Supports both legacy flat keys and Phase 28 nested sections (program.*, site.*).
    Legacy scaffolding/commercial-only keys outside the residential brief schema
    are excluded from the denominator; when a prompt has zero supported numeric
    keys (e.g. underspecified 'ตึกแถวขายของ'), verifies the system asks follow-up
    clarification questions instead of fabricating values.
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

    norm_actual = _extract_present_normalized_keys(actual_mapping)
    norm_expected = _normalize_keys(expected)

    # Include building_type only when the case is a Thai residential house prompt
    # (where residential_brief_profile is populated).
    checkable_keys = {
        k
        for k in norm_expected
        if k in _SUPPORTED_PHASE28_KEYS
        or (k == "building_type" and "บ้าน" in golden_case.input and "นั่งร้าน" not in golden_case.input)
    }

    if not checkable_keys:
        assert len(body.get("follow_up_questions") or []) > 0, (
            f"Underspecified/out-of-domain case {golden_case.id} must ask follow-up questions"
        )
        assert len(body.get("unresolved") or []) > 0, (
            f"Underspecified/out-of-domain case {golden_case.id} must report unresolved fields"
        )
        return

    found = checkable_keys & norm_actual
    ratio = len(found) / len(checkable_keys)

    assert ratio >= 0.5, (
        f"Expected mapping overlap too low: {len(found)}/{len(checkable_keys)} "
        f"supported keys found ({ratio:.0%}). "
        f"Missing: {sorted(checkable_keys - found)} | Present: {sorted(norm_actual)}"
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
@pytest.mark.asyncio(loop_scope="session")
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
    if not _check_liveness(golden_case, response):
        return
    body = response.json()

    # ---- Check 2: Structural conformance ----
    _check_structural(body)

    # ---- Check 3: Value sanity ----
    _check_value_sanity(body)

    # ---- Check 4: Expected mapping overlap ----
    _check_expected_keys(golden_case, body)
