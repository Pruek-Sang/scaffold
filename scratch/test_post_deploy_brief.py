"""Post-deploy brief smoke — hit live API and verify response has no nulls.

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
async def test_brief_endpoint_returns_no_nulls() -> None:
    """POST /api/brief/turn against live API must return complete response."""
    async with httpx.AsyncClient(base_url=URL, timeout=30) as client:
        # Create project first
        proj_payload = {
            "name": f"Post-Deploy Smoke {uuid.uuid4().hex[:8]}",
            "code": f"PD-{uuid.uuid4().hex[:6].upper()}",
        }
        proj_resp = await client.post("/api/v1/projects", json=proj_payload)
        assert proj_resp.status_code in (200, 201), (
            f"Project creation failed: {proj_resp.status_code} {proj_resp.text[:300]}"
        )
        project_id = proj_resp.json()["id"]

        # Submit brief turn
        brief_payload = {
            "conversation_id": None,
            "input": {
                "type": "text",
                "content": "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตร.ว.",
            },
        }
        turn_resp = await client.post(
            f"/api/v1/projects/{project_id}/turns",
            json=brief_payload,
        )
        assert turn_resp.status_code == 201, (
            f"Brief turn failed: {turn_resp.status_code} {turn_resp.text[:300]}"
        )
        body = turn_resp.json()

        # Assert response shape — mapping must have no None/null values
        mapping = body.get("mapping", {})
        assert mapping, "mapping must not be empty"

        # Verify no nulls in mapping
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

        # Assert correct basic fields
        assert body.get("project_id") == project_id
        assert body.get("mode") is not None


def _assert_no_none(mapping: dict[str, Any], path: str = "") -> None:
    """Recursively assert no None values exist in the mapping."""
    for k, v in mapping.items():
        cur = f"{path}.{k}" if path else k
        if isinstance(v, dict):
            _assert_no_none(v, cur)
        elif v is None:
            pytest.fail(f"Null found at {cur}")
