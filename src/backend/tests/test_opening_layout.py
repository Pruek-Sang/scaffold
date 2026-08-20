from __future__ import annotations

import uuid

import pytest

from app.services.calculators.layout_engine import RoomLayout
from app.services.calculators.opening_layout import (
    derive_preliminary_openings,
    derive_wall_adjacencies,
    evaluate_derived_circulation,
)


FLOOR_ID = uuid.UUID("00000000-0000-0000-0000-000000000100")


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Opening topology tests are pure and require no database fixtures."""


def _room(
    name: str,
    room_type: str,
    x: float,
    y: float,
    width: float,
    length: float,
) -> RoomLayout:
    return RoomLayout(
        room_id=uuid.uuid5(FLOOR_ID, name),
        name=name,
        x=x,
        y=y,
        width=width,
        length=length,
        area_m2=width * length,
        room_type=room_type,
        floor_id=FLOOR_ID,
    )


def test_openings_follow_adjacency_and_exterior_walls() -> None:
    living = _room("Living", "living_room", 0.0, 0.0, 4.0, 4.0)
    bedroom = _room("Bedroom", "bedroom", 4.2, 0.0, 3.0, 4.0)
    bathroom = _room("Bathroom", "bathroom", 0.0, 4.2, 2.0, 2.5)
    rooms = [living, bedroom, bathroom]

    adjacencies = derive_wall_adjacencies(rooms)
    openings = derive_preliminary_openings(rooms)

    adjacency_keys = {
        (adjacency.room_id, adjacency.wall_order) for adjacency in adjacencies
    }
    internal_doors = [
        opening
        for opening in openings
        if opening.opening_type == "door" and opening.connects_to_room_id is not None
    ]
    windows = [opening for opening in openings if opening.opening_type == "window"]

    assert internal_doors
    assert all(
        (door.room_id, door.wall_order) in adjacency_keys for door in internal_doors
    )
    assert windows
    assert all(
        (window.room_id, window.wall_order) not in adjacency_keys for window in windows
    )
    assert any(window.room_id == bathroom.room_id for window in windows)
    assert {window.width_m for window in windows} == {0.6, 1.2, 1.8}


def test_layout_change_changes_opening_topology_without_changing_room_program() -> None:
    left_layout = [
        _room("Living", "living_room", 0.0, 0.0, 4.0, 4.0),
        _room("Bedroom", "bedroom", 4.2, 0.0, 3.0, 4.0),
        _room("Bathroom", "bathroom", 0.0, 4.2, 2.0, 2.5),
    ]
    right_layout = [
        _room("Living", "living_room", 3.2, 0.0, 4.0, 4.0),
        _room("Bedroom", "bedroom", 0.0, 0.0, 3.0, 4.0),
        _room("Bathroom", "bathroom", 5.2, 4.2, 2.0, 2.5),
    ]

    def signature(rooms: list[RoomLayout]) -> set[tuple[str, int, str, str | None]]:
        names = {room.room_id: room.name for room in rooms}
        return {
            (
                names[opening.room_id],
                opening.wall_order,
                opening.opening_type,
                names.get(opening.connects_to_room_id),
            )
            for opening in derive_preliminary_openings(rooms)
        }

    assert signature(left_layout) != signature(right_layout)


def test_isolated_non_entry_room_does_not_receive_a_fake_door() -> None:
    bedroom = _room("Bedroom", "bedroom", 10.0, 10.0, 3.0, 4.0)

    openings = derive_preliminary_openings([bedroom])

    assert not [opening for opening in openings if opening.opening_type == "door"]
    assert [opening for opening in openings if opening.opening_type == "window"]


def test_internal_doors_connect_each_reachable_room_component() -> None:
    rooms = [
        _room("Living", "living_room", 0.0, 0.0, 3.0, 4.0),
        _room("Bedroom 1", "bedroom", 3.2, 0.0, 3.0, 4.0),
        _room("Bedroom 2", "bedroom", 6.4, 0.0, 3.0, 4.0),
        _room("Bathroom", "bathroom", 9.6, 0.0, 2.0, 4.0),
    ]

    internal_doors = [
        opening
        for opening in derive_preliminary_openings(rooms)
        if opening.opening_type == "door"
        and opening.connects_to_room_id is not None
    ]
    graph: dict[uuid.UUID, set[uuid.UUID]] = {
        room.room_id: set() for room in rooms
    }
    for door in internal_doors:
        assert door.connects_to_room_id is not None
        graph[door.room_id].add(door.connects_to_room_id)
        graph[door.connects_to_room_id].add(door.room_id)

    visited = {rooms[0].room_id}
    pending = [rooms[0].room_id]
    while pending:
        current = pending.pop()
        for neighbor in graph[current] - visited:
            visited.add(neighbor)
            pending.append(neighbor)

    assert visited == {room.room_id for room in rooms}
    assert len(internal_doors) == len(rooms) - 1
    evidence = evaluate_derived_circulation(
        rooms,
        derive_preliminary_openings(rooms),
    )
    assert evidence.status == "complete"
    assert evidence.connected_room_count == len(rooms)
    assert evidence.component_count == 1


def test_isolated_room_component_is_reported_incomplete() -> None:
    rooms = [
        _room("Living", "living_room", 0.0, 0.0, 4.0, 4.0),
        _room("Bedroom", "bedroom", 10.0, 10.0, 3.0, 4.0),
    ]

    evidence = evaluate_derived_circulation(
        rooms,
        derive_preliminary_openings(rooms),
    )

    assert evidence.status == "incomplete"
    assert evidence.room_count == 2
    assert evidence.connected_room_count == 1
    assert evidence.component_count == 2


def test_entry_door_and_window_do_not_overlap_on_same_wall() -> None:
    living = _room("Living", "living_room", 0.0, 0.0, 4.0, 4.0)

    openings = derive_preliminary_openings([living])

    by_wall: dict[int, list[tuple[float, float]]] = {}
    for opening in openings:
        interval = (
            opening.position_along_wall_m,
            opening.position_along_wall_m + opening.width_m,
        )
        for existing_start, existing_end in by_wall.setdefault(
            opening.wall_order, []
        ):
            assert interval[1] <= existing_start or interval[0] >= existing_end
        by_wall[opening.wall_order].append(interval)
