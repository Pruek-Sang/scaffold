"""Unit tests verifying open-plan cased_opening passages in Canvas & DXF circulation."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from app.services.calculators.opening_layout import (
    evaluate_circulation_connections,
    evaluate_public_circulation_connections,
    is_room_passage,
)
from app.services.generators.dxf_generator import _floor_circulation_evidence


def test_cased_opening_completes_ground_and_upper_floor_circulation() -> None:
    """Open-plan cased_opening transitions (Living<->Dining, Landing<->Hall) must connect rooms."""
    living = uuid.uuid4()
    dining = uuid.uuid4()
    kitchen = uuid.uuid4()
    bath = uuid.uuid4()
    parking = uuid.uuid4()

    floor = SimpleNamespace(
        floor_number=1,
        rooms=[
            SimpleNamespace(id=living, room_type="living_room"),
            SimpleNamespace(id=dining, room_type="dining_room"),
            SimpleNamespace(id=kitchen, room_type="kitchen"),
            SimpleNamespace(id=bath, room_type="bathroom"),
            SimpleNamespace(id=parking, room_type="parking"),
        ],
        openings=[
            SimpleNamespace(
                opening_type="door",
                opening_subtype="entry_single_swing",
                room_id=living,
                connects_to_room_id=None,
            ),
            SimpleNamespace(
                opening_type="door",
                opening_subtype="single_swing",
                room_id=living,
                connects_to_room_id=parking,
            ),
            SimpleNamespace(
                opening_type="opening",
                opening_subtype="cased_opening",
                room_id=living,
                connects_to_room_id=dining,
            ),
            SimpleNamespace(
                opening_type="door",
                opening_subtype="single_swing",
                room_id=dining,
                connects_to_room_id=kitchen,
            ),
            SimpleNamespace(
                opening_type="door",
                opening_subtype="single_swing",
                room_id=dining,
                connects_to_room_id=bath,
            ),
            # Windows must NOT count as circulation passages
            SimpleNamespace(
                opening_type="window",
                opening_subtype="sliding",
                room_id=bath,
                connects_to_room_id=None,
            ),
        ],
    )

    evidence = _floor_circulation_evidence(floor)
    assert evidence["status"] == "complete"
    assert evidence["public_access_status"] == "complete"
    assert evidence["blocked_room_ids"] == []
    assert evidence["room_count"] == 5
    assert evidence["connected_room_count"] == 5
    assert evidence["component_count"] == 1


def test_private_room_transit_remains_blocked_even_with_cased_opening() -> None:
    """A cased_opening through a bedroom/bathroom must still fail public_access_status."""
    living = uuid.uuid4()
    bedroom = uuid.uuid4()
    dining = uuid.uuid4()

    openings = [
        SimpleNamespace(
            opening_type="door",
            opening_subtype="entry_single_swing",
            room_id=living,
            connects_to_room_id=None,
        ),
        SimpleNamespace(
            opening_type="door",
            opening_subtype="single_swing",
            room_id=living,
            connects_to_room_id=bedroom,
        ),
        SimpleNamespace(
            opening_type="opening",
            opening_subtype="cased_opening",
            room_id=bedroom,
            connects_to_room_id=dining,
        ),
    ]
    passages = [
        (o.room_id, o.connects_to_room_id)
        for o in openings
        if is_room_passage(o.opening_type, o.opening_subtype)
    ]
    circ = evaluate_circulation_connections(
        [living, bedroom, dining],
        [(a, b) for a, b in passages if b is not None],
    )
    pub = evaluate_public_circulation_connections(
        {living: "living_room", bedroom: "bedroom", dining: "dining_room"},
        passages,
        floor_number=1,
    )
    assert circ.status == "complete"
    assert pub.status == "incomplete"
    assert pub.blocked_room_ids == (dining,)
