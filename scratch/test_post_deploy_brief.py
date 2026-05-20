"""Post-deploy brief smoke -- hit live API and verify response has no nulls.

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

pytestmark = pytest.mark.skipif(not URL, reason="LIVE_API_URL not set")


@pytest.mark.asyncio
async def test_health_endpoint_ok() -> None:
    """Health endpoint must return 200 before any auth."""
    async with httpx.AsyncClient(base_url=URL, timeout=15) as client:
        resp = await client.get("/health")
        assert resp.status_code == 200, f"Health check failed: {resp.status_code}"


@pytest.mark.asyncio
async def test_brief_endpoint_returns_no_nulls() -> None:
    """POST /api/v1/brief/projects/{project_id}/turns against live API must return complete response.

    Register a throw-away user, login, create a project, then submit a brief
    turn and verify the response mapping has zero null values.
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

        # --- Step 4: Submit brief turn ---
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

        # Assert spec_generated is bool
        spec_gen = body.get("spec_generated", None)
        assert isinstance(spec_gen, bool), (
            f"spec_generated must be a bool, got {type(spec_gen)}"
        )

        response_text = body.get("response_text", "")
        assert isinstance(response_text, str), (
            f"response_text must be a string, got {type(response_text)}"
        )
        _assert_readable_response_text(response_text)

        # Assert correct basic fields
        assert body.get("project_id") == project_id
        assert body.get("mode") is not None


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
