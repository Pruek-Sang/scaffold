from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.services.design_runs import _architecture_openings_need_repair
from app.services.geometry_selection import select_atomic_geometry_by_room


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Pure geometry-selection tests do not require database role fixtures."""


def test_missing_door_requires_architecture_opening_repair() -> None:
    assert _architecture_openings_need_repair([])
    assert _architecture_openings_need_repair(
        [SimpleNamespace(opening_type="window")]
    )
    assert not _architecture_openings_need_repair(
        [SimpleNamespace(opening_type="door")]
    )


def _room_unit(
    room_id: uuid.UUID,
    *,
    run_id: uuid.UUID | None,
    spec_id: uuid.UUID,
    x_offset: float,
) -> tuple[list[SimpleNamespace], list[SimpleNamespace], list[SimpleNamespace]]:
    floor_id = uuid.uuid5(room_id, "floor")
    points = [
        (x_offset, 0.0),
        (x_offset + 4.0, 0.0),
        (x_offset + 4.0, 3.0),
        (x_offset, 3.0),
    ]
    boundaries = [
        SimpleNamespace(
            id=uuid.uuid5(room_id, f"boundary-{index}"),
            room_id=room_id,
            floor_id=floor_id,
            vertex_order=index,
            x_m=Decimal(str(x)),
            y_m=Decimal(str(y)),
            source_spec_id=spec_id,
            design_run_id=run_id,
        )
        for index, (x, y) in enumerate(points)
    ]
    walls = []
    for index, ((start_x, start_y), (end_x, end_y)) in enumerate(
        zip(points, points[1:] + points[:1], strict=True),
        start=1,
    ):
        walls.append(
            SimpleNamespace(
                id=uuid.uuid5(room_id, f"wall-{run_id}-{index}"),
                room_id=room_id,
                floor_id=floor_id,
                segment_order=index,
                start_x_m=Decimal(str(start_x)),
                start_y_m=Decimal(str(start_y)),
                end_x_m=Decimal(str(end_x)),
                end_y_m=Decimal(str(end_y)),
                source_spec_id=spec_id,
                design_run_id=run_id,
            )
        )
    openings = [
        SimpleNamespace(
            id=uuid.uuid5(room_id, f"opening-{run_id}"),
            room_id=room_id,
            floor_id=floor_id,
            wall_segment_id=walls[0].id,
            position_along_wall_m=Decimal("1.0"),
            width_m=Decimal("0.9"),
            source_spec_id=spec_id,
            design_run_id=run_id,
        )
    ]
    return boundaries, walls, openings


def test_partial_run_geometry_falls_back_per_room_without_suppressing_other_rooms() -> None:
    spec_id = uuid.uuid4()
    run_id = uuid.uuid4()
    first_room = uuid.uuid4()
    second_room = uuid.uuid4()
    baseline_first = _room_unit(first_room, run_id=None, spec_id=spec_id, x_offset=0.0)
    baseline_second = _room_unit(second_room, run_id=None, spec_id=spec_id, x_offset=4.0)
    run_first = _room_unit(first_room, run_id=run_id, spec_id=spec_id, x_offset=10.0)

    selection = select_atomic_geometry_by_room(
        [first_room, second_room],
        run_first[0],
        run_first[1][:-1],
        run_first[2],
        [*baseline_first[0], *baseline_second[0]],
        [*baseline_first[1], *baseline_second[1]],
        [*baseline_first[2], *baseline_second[2]],
    )

    assert selection.lineage_by_room == {
        first_room: "baseline_room_unit",
        second_room: "baseline_room_unit",
    }
    assert {wall.room_id for wall in selection.walls} == {first_room, second_room}


def test_overlapping_openings_make_geometry_unit_incomplete() -> None:
    spec_id = uuid.uuid4()
    room_id = uuid.uuid4()
    unit = _room_unit(room_id, run_id=None, spec_id=spec_id, x_offset=0.0)
    overlap = SimpleNamespace(
        **{
            **unit[2][0].__dict__,
            "id": uuid.uuid4(),
            "position_along_wall_m": Decimal("1.4"),
        }
    )

    selection = select_atomic_geometry_by_room(
        [room_id],
        [],
        [],
        [],
        unit[0],
        unit[1],
        [unit[2][0], overlap],
    )

    assert selection.lineage_by_room[room_id] == "incomplete"
    assert selection.walls == []
    assert selection.openings == []


def test_closed_walls_that_do_not_match_boundary_are_incomplete() -> None:
    spec_id = uuid.uuid4()
    room_id = uuid.uuid4()
    unit = _room_unit(room_id, run_id=None, spec_id=spec_id, x_offset=0.0)
    shifted_walls = _room_unit(
        room_id,
        run_id=None,
        spec_id=spec_id,
        x_offset=10.0,
    )[1]

    selection = select_atomic_geometry_by_room(
        [room_id],
        [],
        [],
        [],
        unit[0],
        shifted_walls,
        [],
    )

    assert selection.lineage_by_room[room_id] == "incomplete"
    assert selection.walls == []
