"""Pure contract tests for Brief-driven preliminary room programs."""

import uuid

import pytest

from app.services.calculators.layout_engine import generate_layout
from app.services.calculators.opening_layout import (
    derive_preliminary_openings,
    derive_wall_adjacencies,
    evaluate_derived_circulation,
)
from app.services.calculators.room_program import build_residential_room_program


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Room program tests are pure and require no database fixtures."""


def _flatten(program: list[list[dict]]) -> list[dict]:
    return [room for floor in program for room in floor]


def test_one_floor_program_matches_brief_counts_and_omits_parking() -> None:
    program = build_residential_room_program(
        floor_count=1,
        bedroom_count=2,
        bathroom_count=1,
        car_count=0,
    )
    rooms = _flatten(program)

    assert len(program) == 1
    assert sum(room["room_type"] == "bedroom" for room in rooms) == 2
    assert sum(room["room_type"] == "bathroom" for room in rooms) == 1
    assert not any(room["room_type"] == "parking" for room in rooms)


def test_two_floor_program_distributes_wet_rooms_and_sizes_two_car_parking() -> None:
    program = build_residential_room_program(
        floor_count=2,
        bedroom_count=3,
        bathroom_count=2,
        car_count=2,
    )
    rooms = _flatten(program)
    parking = next(room for room in rooms if room["room_type"] == "parking")

    assert sum(room["room_type"] == "bedroom" for room in rooms) == 3
    assert sum(room["room_type"] == "bathroom" for room in rooms) == 2
    assert any(room["room_type"] == "bathroom" for room in program[0])
    assert any(room["room_type"] == "bathroom" for room in program[1])
    assert parking["width_m"] == 6.0
    assert parking["length_m"] == 5.5
    assert parking["dimension_source"] == "calculated_from_brief"


def test_room_dimensions_accept_explicit_brief_overrides_with_provenance() -> None:
    program = build_residential_room_program(
        floor_count=1,
        bedroom_count=1,
        bathroom_count=1,
        car_count=0,
        dimension_overrides={
            "BED-01": (3.6, 4.2),
            "bathroom": (2.2, 2.8),
        },
    )
    rooms = _flatten(program)
    bedroom = next(room for room in rooms if room["room_code"] == "BED-01")
    bathroom = next(room for room in rooms if room["room_type"] == "bathroom")
    living = next(room for room in rooms if room["room_type"] == "living_room")

    assert (bedroom["width_m"], bedroom["length_m"]) == (3.6, 4.2)
    assert (bathroom["width_m"], bathroom["length_m"]) == (2.2, 2.8)
    assert bedroom["dimension_source"] == "brief"
    assert bathroom["dimension_source"] == "brief"
    assert living["dimension_source"] == "standard_preliminary"


def test_three_floor_program_uses_every_floor_without_inventing_counts() -> None:
    program = build_residential_room_program(
        floor_count=3,
        bedroom_count=4,
        bathroom_count=3,
        car_count=1,
    )
    rooms = _flatten(program)

    assert all(program)
    assert sum(room["room_type"] == "bedroom" for room in rooms) == 4
    assert sum(room["room_type"] == "bathroom" for room in rooms) == 3
    assert sum(room["room_type"] == "parking" for room in rooms) == 1
    assert {room["floor_number"] for room in rooms} == {1, 2, 3}


def test_program_rejects_non_residential_counts() -> None:
    invalid = (
        {"floor_count": 0, "bedroom_count": 2, "bathroom_count": 1, "car_count": 1},
        {"floor_count": 1, "bedroom_count": 0, "bathroom_count": 1, "car_count": 1},
        {"floor_count": 1, "bedroom_count": 2, "bathroom_count": 0, "car_count": 1},
        {"floor_count": 1, "bedroom_count": 2, "bathroom_count": 1, "car_count": -1},
    )

    for values in invalid:
        try:
            build_residential_room_program(**values)
        except ValueError:
            continue
        raise AssertionError(f"Expected invalid room program to fail: {values}")


def test_brief_program_flows_into_distinct_layout_and_opening_topology() -> None:
    def materialize(
        *,
        floor_count: int,
        bedroom_count: int,
        bathroom_count: int,
        car_count: int,
    ) -> tuple[list[list], list[list]]:
        program = build_residential_room_program(
            floor_count=floor_count,
            bedroom_count=bedroom_count,
            bathroom_count=bathroom_count,
            car_count=car_count,
        )
        layouts: list[list] = []
        openings_by_floor: list[list] = []
        for floor_number, floor_rooms in enumerate(program, start=1):
            floor_id = uuid.uuid5(
                uuid.NAMESPACE_DNS,
                f"brief-pipeline-floor-{floor_number}",
            )
            layout = generate_layout(
                [
                    {
                        "id": str(uuid.uuid5(floor_id, room["room_code"])),
                        "name": room["name"],
                        "type": room["room_type"],
                        "width_m": room["width_m"],
                        "length_m": room["length_m"],
                        "area_m2": room["width_m"] * room["length_m"],
                    }
                    for room in floor_rooms
                ],
                floor_id,
                f"Floor {floor_number}",
                floor_number,
                variant="wet_core_left",
            )
            adjacencies = derive_wall_adjacencies(layout.rooms)
            openings = derive_preliminary_openings(layout.rooms)
            adjacency_keys = {
                (adjacency.room_id, adjacency.wall_order)
                for adjacency in adjacencies
            }
            internal_doors = [
                opening
                for opening in openings
                if opening.opening_type == "door"
                and opening.connects_to_room_id is not None
            ]
            windows = [
                opening
                for opening in openings
                if opening.opening_type == "window"
            ]

            assert all(
                (door.room_id, door.wall_order) in adjacency_keys
                for door in internal_doors
            )
            assert all(
                (window.room_id, window.wall_order) not in adjacency_keys
                for window in windows
            )
            layouts.append(layout.rooms)
            openings_by_floor.append(openings)
        return layouts, openings_by_floor

    compact_layouts, compact_openings = materialize(
        floor_count=1,
        bedroom_count=1,
        bathroom_count=1,
        car_count=0,
    )
    family_layouts, family_openings = materialize(
        floor_count=2,
        bedroom_count=3,
        bathroom_count=2,
        car_count=1,
    )

    assert sum(map(len, family_layouts)) > sum(map(len, compact_layouts))
    assert sum(map(len, family_openings)) > sum(map(len, compact_openings))
    assert len(family_layouts) == 2
    assert {
        room.room_type for floor in family_layouts for room in floor
    }.issuperset({"bedroom", "bathroom", "parking", "kitchen", "living_room"})


@pytest.mark.parametrize(
    "variant",
    ["area_rows", "wet_core_left", "wet_core_right"],
)
def test_live_golden_room_program_keeps_every_floor_connected(variant: str) -> None:
    program = build_residential_room_program(
        floor_count=2,
        bedroom_count=3,
        bathroom_count=2,
        car_count=1,
    )

    for floor_number, floor_rooms in enumerate(program, start=1):
        floor_id = uuid.uuid5(
            uuid.NAMESPACE_DNS,
            f"live-golden-{variant}-{floor_number}",
        )
        layout = generate_layout(
            [
                {
                    "id": str(uuid.uuid5(floor_id, room["room_code"])),
                    "name": room["name"],
                    "type": room["room_type"],
                    "width_m": room["width_m"],
                    "length_m": room["length_m"],
                    "area_m2": room["width_m"] * room["length_m"],
                }
                for room in floor_rooms
            ],
            floor_id,
            f"Floor {floor_number}",
            floor_number,
            variant=variant,
        )
        evidence = evaluate_derived_circulation(
            layout.rooms,
            derive_preliminary_openings(layout.rooms),
        )

        assert evidence.status == "complete"
        assert evidence.connected_room_count == len(layout.rooms)
        assert evidence.component_count == 1
