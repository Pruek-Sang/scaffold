"""Unit tests verifying open-plan cased_opening passages in Canvas & DXF circulation."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.canvas import _run_fixtures
from app.services.calculators.opening_layout import (
    evaluate_circulation_connections,
    evaluate_public_circulation_connections,
    is_room_passage,
)
from app.services.generators.dxf_generator import _floor_circulation_evidence
from app.services.sanitary_fixture_bodies import freeze_layout
from tests.unit.test_sanitary_fixture_bodies import _scene
from tests.unit.test_sanitary_wall_layout import DATA, HOUSES, _sanitary


def _house_run(house):
    source = DATA[house]["sanitary_spatial_source"]
    run_id = DATA[house]["run_id"]
    layout = freeze_layout(_sanitary(house)["fixtures"], run_id)
    run = SimpleNamespace(id=run_id, input_snapshot={"sanitary_layout": layout})
    return run, [SimpleNamespace(**f) for f in source["floors"]], [SimpleNamespace(**r) for r in source["rooms"]]


@pytest.mark.parametrize("house", HOUSES)
def test_canvas_shows_every_fixture_of_the_3d_view_at_the_same_place(house) -> None:
    drawn = _run_fixtures(*_house_run(house))
    expected = {f["id"]: f for f in _scene(house)["sanitary"]["fixtures"]}
    rows = [(floor_id, row) for floor_id, found in drawn.items() for row in found]
    assert len(rows) == len(expected) and {row.fixture_id for _, row in rows} == expected.keys()
    for floor_id, row in rows:
        fixture = expected[row.fixture_id]
        assert (row.tag, row.kind, str(row.room_id), floor_id) == (
            fixture["tag"], fixture["kind"], str(fixture["room_id"]), fixture["floor_id"])
        x0, y0, _z0, x1, y1, _z1 = fixture["body_m"]
        parts = list(row.parts_m.values())
        assert [min(p[0] for p in parts), min(p[1] for p in parts),
                max(p[2] for p in parts), max(p[3] for p in parts)] == pytest.approx([x0, y0, x1, y1])


def test_canvas_keeps_older_runs_and_refuses_a_changed_fixture_record() -> None:
    run, floors, rooms = _house_run(HOUSES[0])
    assert _run_fixtures(None, floors, rooms) is None
    assert _run_fixtures(SimpleNamespace(id=run.id, input_snapshot={}), floors, rooms) is None
    for floor in floors:
        floor.floor_number += 1
    with pytest.raises(HTTPException) as wrong_floor:
        _run_fixtures(run, floors, rooms)
    assert wrong_floor.value.status_code == 409
    run, floors, rooms = _house_run(HOUSES[0])
    run.input_snapshot["sanitary_layout"]["fixtures"][0]["body_m"][0] -= 0.1
    with pytest.raises(HTTPException) as changed:
        _run_fixtures(run, floors, rooms)
    assert changed.value.status_code == 409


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
