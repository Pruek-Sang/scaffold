"""Post-deploy brief smoke -- hit live API and verify brief state transitions.

Run:   pytest scratch/test_post_deploy_brief.py -v
Envs:  LIVE_API_URL (set in CD workflow)
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import httpx
import pytest

URL = os.getenv("LIVE_API_URL", "")
YES_TH = "\u0e43\u0e0a\u0e48"
NO_TH = "\u0e44\u0e21\u0e48"
COMPLETE_OWNER_BRIEF = (
    "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m "
    "depth 20 m facing north north aligns with front budget 2.5 million "
    "4 people parking 1 car architecture electrical sanitary structural BOQ"
)
PARTIAL_OWNER_BRIEF = "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah"

pytestmark = pytest.mark.skipif(not URL, reason="LIVE_API_URL not set")


@pytest.mark.asyncio
async def test_health_endpoint_ok() -> None:
    """Health endpoint must return 200 before any auth."""
    async with httpx.AsyncClient(base_url=URL, timeout=15) as client:
        resp = await client.get("/health")
        assert resp.status_code == 200, f"Health check failed: {resp.status_code}"


@pytest.mark.asyncio
async def test_brief_endpoint_converges_on_bare_engineer_yes_without_fake_correction() -> None:
    """Live brief turns must assert state deltas, not just 201/shape.

    Register a throw-away user, login, create a project, then submit a brief
    that leaves only engineer confirmation unresolved. The second turn sends a
    bare Thai "yes" and must preserve plot dimensions, clear the engineer
    follow-up, and generate a real spec.
    """
    async with httpx.AsyncClient(base_url=URL, timeout=30) as client:
        # --- Step 1: Register a test user ---
        test_email = f"ci-smoke-{uuid.uuid4().hex[:8]}@scaffold-ci.example.com"
        test_password = "SmokeTest!2026"
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={"email": test_email, "password": test_password, "display_name": "CI Smoke"},
        )
        assert reg_resp.status_code in (200, 201), (
            f"Registration failed: {reg_resp.status_code} {reg_resp.text[:300]}"
        )

        # --- Step 2: Login to get access token ---
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": test_email, "password": test_password},
        )
        assert login_resp.status_code == 200, (
            f"Login failed: {login_resp.status_code} {login_resp.text[:300]}"
        )
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # --- Step 3: Create project ---
        reg_data = reg_resp.json()
        owner_id = reg_data["id"]
        proj_payload = {
            "owner_id": owner_id,
            "name": f"Post-Deploy Smoke {uuid.uuid4().hex[:8]}",
            "code": f"PD-{uuid.uuid4().hex[:6].upper()}",
        }
        proj_resp = await client.post("/api/v1/projects", json=proj_payload, headers=headers)
        assert proj_resp.status_code in (200, 201), (
            f"Project creation failed: {proj_resp.status_code} {proj_resp.text[:300]}"
        )
        project_id = proj_resp.json()["id"]

        # --- Step 4: Submit complete brief, then contextual short answer ---
        try:
            turn1 = await _post_brief_turn(
                client,
                headers,
                project_id,
                COMPLETE_OWNER_BRIEF,
            )
            assert turn1.get("unresolved") == ["engineer_default_confirmation"], turn1
            assert _mapping_value(turn1, "site.plot_width_m") == 10.0
            assert _mapping_value(turn1, "site.plot_depth_m") == 20.0
            assert _mapping_value(turn1, "site.lot_dimension_status") == "user_provided"

            body = await _post_brief_turn(
                client,
                headers,
                project_id,
                YES_TH,
                conversation_id=turn1["conversation_id"],
            )

            # --- Step 5: Verify response shape ---
            mapping = body.get("mapping", {})
            assert mapping, "mapping must not be empty"

            # Verify no nulls in mapping (null sanitizer converts None -> {"_missing": True})
            _assert_no_none(mapping)

            # Assert follow_up_questions is a list (possibly empty)
            follow_up = body.get("follow_up_questions", None)
            assert isinstance(follow_up, list), (
                f"follow_up_questions must be a list, got {type(follow_up)}"
            )

            response_text = body.get("response_text", "")
            assert isinstance(response_text, str), (
                f"response_text must be a string, got {type(response_text)}"
            )
            _assert_readable_response_text(response_text)
            _assert_no_fake_lot_correction(body)
            assert "engineer_default_confirmation" not in body.get("unresolved", []), body
            assert _mapping_value(body, "engineering.engineer_ack") is True
            assert _mapping_value(body, "engineering.engineer_confirmation_status") == "accepted"
            assert body.get("spec_generated") is True, body
            assert body.get("spec_id"), body

            # Assert correct basic fields
            assert body.get("project_id") == project_id
            assert body.get("mode") is not None
        finally:
            del_resp = await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
            assert del_resp.status_code in (200, 204, 404), (
                f"Project cleanup failed: {del_resp.status_code}"
            )


@pytest.mark.asyncio
async def test_brief_endpoint_does_not_overresolve_bare_yes_with_many_unresolved() -> None:
    """A bare yes must not guess the engineer target while several fields remain open."""
    async with httpx.AsyncClient(base_url=URL, timeout=30) as client:
        test_email = f"ci-smoke-neg-{uuid.uuid4().hex[:8]}@scaffold-ci.example.com"
        test_password = "SmokeTest!2026"
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={"email": test_email, "password": test_password, "display_name": "CI Smoke"},
        )
        assert reg_resp.status_code in (200, 201), reg_resp.text[:300]
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": test_email, "password": test_password},
        )
        assert login_resp.status_code == 200, login_resp.text[:300]
        headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
        owner_id = reg_resp.json()["id"]
        proj_resp = await client.post(
            "/api/v1/projects",
            json={
                "owner_id": owner_id,
                "name": f"Post-Deploy Negative {uuid.uuid4().hex[:8]}",
                "code": f"PDN-{uuid.uuid4().hex[:6].upper()}",
            },
            headers=headers,
        )
        assert proj_resp.status_code in (200, 201), proj_resp.text[:300]
        project_id = proj_resp.json()["id"]

        try:
            turn1 = await _post_brief_turn(client, headers, project_id, PARTIAL_OWNER_BRIEF)
            assert "plot_width" in turn1.get("unresolved", []), turn1
            assert "engineer_default_confirmation" in turn1.get("unresolved", []), turn1

            turn2 = await _post_brief_turn(
                client,
                headers,
                project_id,
                YES_TH,
                conversation_id=turn1["conversation_id"],
            )

            assert "plot_width" in turn2.get("unresolved", []), turn2
            assert "engineer_default_confirmation" in turn2.get("unresolved", []), turn2
            assert _mapping_value(turn2, "engineering.engineer_ack") is not True
            assert _mapping_value(turn2, "engineering.engineer_confirmation_status") is None
            assert turn2.get("spec_generated") is False, turn2
            assert "หลายข้อมูล" in turn2.get("response_text", ""), turn2.get("response_text", "")
        finally:
            del_resp = await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
            assert del_resp.status_code in (200, 204, 404), (
                f"Negative project cleanup failed: {del_resp.status_code}"
            )


async def _post_brief_turn(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    project_id: str,
    content: str,
    *,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    turn_resp = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json={
            "conversation_id": conversation_id,
            "input": {"type": "text", "content": content},
        },
        headers=headers,
    )
    assert turn_resp.status_code == 201, (
        f"Brief turn failed: {turn_resp.status_code} {turn_resp.text[:500]}"
    )
    return turn_resp.json()


def _mapping_value(body: dict[str, Any], path: str) -> Any:
    current: Any = body.get("mapping", {})
    for part in path.split("."):
        assert isinstance(current, dict), f"{path} walked into non-dict {current!r}"
        current = current.get(part)
    if isinstance(current, dict) and current.get("_missing") is True:
        return None
    if isinstance(current, dict) and set(current) == {"value"}:
        return current["value"]
    return current


def _assert_no_fake_lot_correction(body: dict[str, Any]) -> None:
    response_text = str(body.get("response_text", ""))
    forbidden = ("lot dimension status", "needs_data", "ตรวจพบการแก้ไข")
    assert not any(token in response_text for token in forbidden), response_text
    assert _mapping_value(body, "site.plot_width_m") == 10.0
    assert _mapping_value(body, "site.plot_depth_m") == 20.0
    assert _mapping_value(body, "site.lot_dimension_status") == "user_provided"
    assert "plot_width" not in body.get("unresolved", [])
    assert "plot_depth" not in body.get("unresolved", [])


def _assert_no_none(mapping: dict[str, Any], path: str = "") -> None:
    """Recursively assert no None/null values exist in the mapping."""
    for k, v in mapping.items():
        cur = f"{path}.{k}" if path else k
        if isinstance(v, dict):
            # {"_missing": True} is the null sanitizer's sentinel -- valid
            if v.get("_missing") is True and len(v) == 1:
                continue
            _assert_no_none(v, cur)
        elif v is None:
            pytest.fail(f"Null found at {cur}")


def _assert_readable_response_text(value: str) -> None:
    """Catch obvious server-side mojibake without requiring Thai-only output."""
    assert "\ufffd" not in value, "response_text contains Unicode replacement characters"
    assert "????" not in value, "response_text contains question-mark mojibake"
    assert "à¸" not in value and "Ã" not in value, (
        f"response_text contains common UTF-8 mojibake markers: {value[:120]!r}"
    )
