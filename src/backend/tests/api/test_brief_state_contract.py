"""API-level state contract tests for Brief Mode turns.

These tests intentionally assert response body state deltas after each turn.
They do not treat HTTP 201, a non-empty mapping, or a boolean spec_generated
field as acceptance proof.
"""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("auto_apply_migrations"),
]

YES_TH = "\u0e43\u0e0a\u0e48"
NO_TH = "\u0e44\u0e21\u0e48"
COMPLETE_OWNER_BRIEF = (
    "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 12 m "
    "depth 16 m facing north north aligns with front budget 2.5 million "
    "4 people parking 1 car architecture electrical sanitary structural BOQ"
)
PARTIAL_OWNER_BRIEF = "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah"


async def _post_brief_turn(
    async_client: AsyncClient,
    headers: dict[str, str],
    project_id: str,
    content: str,
    *,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    response = await async_client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json={
            "conversation_id": conversation_id,
            "input": {"type": "text", "content": content},
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text[:500]
    return response.json()


def _value(body: dict[str, Any], path: str) -> Any:
    current: Any = body["mapping"]
    for part in path.split("."):
        assert isinstance(current, dict), f"{path} walked into non-dict {current!r}"
        current = current.get(part)
    if isinstance(current, dict) and current.get("_missing") is True:
        return None
    if isinstance(current, dict) and set(current) == {"value"}:
        return current["value"]
    return current


def _assert_not_fake_lot_correction(body: dict[str, Any]) -> None:
    response_text = str(body.get("response_text", ""))
    forbidden = ("lot dimension status", "needs_data", "ตรวจพบการแก้ไข")
    assert not any(token in response_text for token in forbidden), response_text
    assert body.get("unresolved") is not None
    assert "plot_width" not in body["unresolved"]
    assert "plot_depth" not in body["unresolved"]
    assert _value(body, "site.plot_width_m") == 12.0
    assert _value(body, "site.plot_depth_m") == 16.0
    assert _value(body, "site.lot_dimension_status") == "user_provided"


async def test_complete_brief_then_bare_yes_converges_without_fake_lot_correction(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
) -> None:
    project = await project_factory(name="Brief State Yes Contract")

    turn1 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        COMPLETE_OWNER_BRIEF,
    )
    assert turn1["unresolved"] == ["engineer_default_confirmation"], turn1
    assert _value(turn1, "site.lot_dimension_status") == "user_provided"
    assert _value(turn1, "site.plot_width_m") == 12.0
    assert _value(turn1, "site.plot_depth_m") == 16.0

    turn2 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        YES_TH,
        conversation_id=turn1["conversation_id"],
    )

    _assert_not_fake_lot_correction(turn2)
    assert "engineer_default_confirmation" not in turn2["unresolved"], turn2
    assert _value(turn2, "engineering.engineer_ack") is True
    assert _value(turn2, "engineering.engineer_confirmation_status") == "accepted"
    assert turn2["spec_generated"] is True, turn2
    assert turn2["spec_id"], turn2


async def test_complete_brief_then_bare_no_declines_engineer_confirmation_without_loop(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
) -> None:
    project = await project_factory(name="Brief State No Contract")

    turn1 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        COMPLETE_OWNER_BRIEF,
    )
    assert turn1["unresolved"] == ["engineer_default_confirmation"], turn1

    turn2 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        NO_TH,
        conversation_id=turn1["conversation_id"],
    )

    _assert_not_fake_lot_correction(turn2)
    assert "engineer_default_confirmation" not in turn2["unresolved"], turn2
    assert _value(turn2, "engineering.engineer_ack") is False
    assert _value(turn2, "engineering.engineer_confirmation_status") == "declined"


async def test_bare_yes_with_multiple_unresolved_fields_does_not_guess_target(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
) -> None:
    project = await project_factory(name="Brief Ambiguous Yes Contract")

    turn1 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        PARTIAL_OWNER_BRIEF,
    )
    assert "plot_width" in turn1["unresolved"], turn1
    assert "engineer_default_confirmation" in turn1["unresolved"], turn1

    turn2 = await _post_brief_turn(
        async_client,
        auth_headers_fixture,
        project["id"],
        YES_TH,
        conversation_id=turn1["conversation_id"],
    )

    assert "engineer_default_confirmation" in turn2["unresolved"], turn2
    assert "plot_width" in turn2["unresolved"], turn2
    assert _value(turn2, "engineering.engineer_ack") is not True
    assert _value(turn2, "engineering.engineer_confirmation_status") is None
    assert turn2["spec_generated"] is False, turn2
    assert "หลายข้อมูล" in turn2["response_text"], turn2["response_text"]
