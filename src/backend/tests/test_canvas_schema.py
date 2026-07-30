from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from app.schemas.canvas import FloorLayoutDTO, OpeningLayoutDTO, WallLayoutDTO
from app.services.geometry_selection import (
    _walls_form_closed_loop,
    select_atomic_geometry_by_room,
)


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Canvas schema unit tests do not touch database-backed role data."""


def test_floor_layout_keeps_source_driven_wall_and_opening_lineage() -> None:
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    wall_id = uuid.uuid4()
    opening_id = uuid.uuid4()
    spec_id = uuid.uuid4()

    floor = FloorLayoutDTO(
        floor_id=floor_id,
        floor_name="Ground Floor",
        floor_number=1,
        total_width=10.0,
        total_length=12.0,
        wall_segments=[
            WallLayoutDTO(
                wall_segment_id=wall_id,
                room_id=room_id,
                start_x=0.0,
                start_y=0.0,
                end_x=4.0,
                end_y=0.0,
                thickness_m=0.15,
                height_m=2.8,
                source="ai",
                status="preliminary",
                source_spec_id=spec_id,
            )
        ],
        openings=[
            OpeningLayoutDTO(
                opening_id=opening_id,
                wall_segment_id=wall_id,
                room_id=room_id,
                opening_type="door",
                width_m=0.9,
                height_m=2.0,
                sill_height_m=0.0,
                position_along_wall_m=1.0,
                source="ai",
                status="preliminary",
                source_spec_id=spec_id,
            )
        ],
    )

    assert floor.wall_segments[0].wall_segment_id == wall_id
    assert floor.openings[0].wall_segment_id == wall_id
    assert floor.openings[0].source == floor.wall_segments[0].source
    assert floor.openings[0].source_spec_id == floor.wall_segments[0].source_spec_id


def test_atomic_selector_rejects_partial_run_and_keeps_baseline_room_unit() -> None:
    room_id = uuid.uuid4()
    run_id = uuid.uuid4()
    baseline_wall_ids = [uuid.uuid4() for _ in range(4)]
    run_boundaries = [
        SimpleNamespace(room_id=room_id, design_run_id=run_id) for _ in range(4)
    ]
    run_walls = [
        SimpleNamespace(id=uuid.uuid4(), room_id=room_id, design_run_id=run_id)
    ]
    wall_coordinates = [
        (0.0, 0.0, 4.0, 0.0),
        (4.0, 0.0, 4.0, 3.0),
        (4.0, 3.0, 0.0, 3.0),
        (0.0, 3.0, 0.0, 0.0),
    ]
    baseline_boundaries = [
        SimpleNamespace(
            room_id=room_id,
            vertex_order=index,
            x_m=coordinates[0],
            y_m=coordinates[1],
        )
        for index, coordinates in enumerate(wall_coordinates)
    ]
    baseline_walls = [
        SimpleNamespace(
            id=wall_id,
            room_id=room_id,
            start_x_m=coordinates[0],
            start_y_m=coordinates[1],
            end_x_m=coordinates[2],
            end_y_m=coordinates[3],
        )
        for wall_id, coordinates in zip(
            baseline_wall_ids, wall_coordinates, strict=True
        )
    ]
    baseline_openings = [
        SimpleNamespace(
            id=uuid.uuid4(),
            room_id=room_id,
            wall_segment_id=baseline_wall_ids[0],
            position_along_wall_m=1.0,
            width_m=0.9,
        )
    ]

    selection = select_atomic_geometry_by_room(
        [room_id],
        run_boundaries,
        run_walls,
        [],
        baseline_boundaries,
        baseline_walls,
        baseline_openings,
    )

    assert selection.boundaries == baseline_boundaries
    assert selection.walls == baseline_walls
    assert selection.openings == baseline_openings
    assert selection.lineage_by_room[room_id] == "baseline_room_unit"


def test_atomic_selector_rejects_four_walls_that_do_not_close() -> None:
    room_id = uuid.uuid4()
    boundaries = [SimpleNamespace(room_id=room_id) for _ in range(4)]
    walls = [
        SimpleNamespace(
            id=uuid.uuid4(),
            room_id=room_id,
            start_x_m=start_x,
            start_y_m=start_y,
            end_x_m=end_x,
            end_y_m=end_y,
        )
        for start_x, start_y, end_x, end_y in [
            (0.0, 0.0, 4.0, 0.0),
            (4.0, 0.0, 4.0, 3.0),
            (4.0, 3.0, 0.0, 3.0),
            (0.0, 3.0, 0.0, 0.5),
        ]
    ]

    selection = select_atomic_geometry_by_room(
        [room_id],
        [],
        [],
        [],
        boundaries,
        walls,
        [],
    )

    assert selection.boundaries == boundaries
    assert selection.walls == []
    assert selection.openings == []
    assert selection.lineage_by_room[room_id] == "incomplete"


def test_wall_loop_rejects_two_disconnected_closed_cycles() -> None:
    room_id = uuid.uuid4()
    coordinates = [
        (0.0, 0.0, 4.0, 0.0),
        (4.0, 0.0, 4.0, 3.0),
        (4.0, 3.0, 0.0, 3.0),
        (0.0, 3.0, 0.0, 0.0),
        (10.0, 0.0, 12.0, 0.0),
        (12.0, 0.0, 12.0, 2.0),
        (12.0, 2.0, 10.0, 2.0),
        (10.0, 2.0, 10.0, 0.0),
    ]
    walls = [
        SimpleNamespace(
            id=uuid.uuid4(),
            room_id=room_id,
            start_x_m=start_x,
            start_y_m=start_y,
            end_x_m=end_x,
            end_y_m=end_y,
        )
        for start_x, start_y, end_x, end_y in coordinates
    ]

    assert _walls_form_closed_loop(walls) is False
