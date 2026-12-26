from __future__ import annotations

import uuid
from copy import deepcopy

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


def test_opening_hosts_and_clearances_are_independent_of_new_room_ids() -> None:
    # Rebuilding the same room boundaries gives each room a fresh UUID.
    # Reverse the ID order as well as the list order without moving any walls.
    def signature(ids: tuple[int, ...], reverse: bool) -> list[tuple]:
        rooms = [
            _room("Living", "living_room", 0.0, 0.0, 4.0, 4.0),
            _room("Bedroom", "bedroom", 4.0, 0.0, 3.0, 4.0),
            _room("Dining", "dining_room", 0.0, 4.0, 4.0, 3.0),
        ]
        for room, value in zip(rooms, ids, strict=True):
            room.room_id = uuid.UUID(int=value)
        if reverse:
            rooms.reverse()
        names = {r.room_id: r.name for r in rooms}
        ops = derive_preliminary_openings(rooms)
        assert len([o for o in ops if o.connects_to_room_id is not None]) == 2
        return sorted(
            (
                names[o.room_id], names.get(o.connects_to_room_id, ""), o.wall_order,
                o.opening_type, o.position_along_wall_m, o.width_m, o.swing_side or "",
            )
            for o in ops
        )

    original = signature((1, 2, 3), False)
    assert signature((3, 2, 1), False) == original
    assert signature((3, 1, 2), True) == original


def test_isolated_non_entry_room_does_not_receive_a_fake_door() -> None:
    bedroom = _room("Bedroom", "bedroom", 10.0, 10.0, 3.0, 4.0)

    openings = derive_preliminary_openings([bedroom])

    assert not [opening for opening in openings if opening.opening_type == "door"]
    assert [opening for opening in openings if opening.opening_type == "window"]


def test_enclosed_upper_floor_keeps_internal_doors_without_an_exterior_entry() -> None:
    landing = _room("Landing", "foyer", 0.0, 0.0, 2.0, 4.0)
    bedroom = _room("Bedroom", "bedroom", 2.0, 0.0, 3.0, 4.0)

    doors = [opening for opening in derive_preliminary_openings(
        [landing, bedroom], allow_exterior_entry=False) if opening.opening_type == "door"]

    assert len(doors) == 1
    assert {doors[0].room_id, doors[0].connects_to_room_id} == {landing.room_id, bedroom.room_id}


def test_upper_circulation_begins_at_the_actual_stair_opening() -> None:
    from app.services.calculators.opening_layout import evaluate_public_circulation_connections

    landing, bedroom, hallway, bathroom = [uuid.uuid4() for _ in range(4)]
    rooms = {landing: "foyer", bedroom: "bedroom", hallway: "hallway", bathroom: "bathroom"}
    doors = [(landing, bedroom), (bedroom, hallway), (hallway, bathroom)]
    root = frozenset({landing})

    assert evaluate_public_circulation_connections(
        rooms, doors, floor_number=2, stair_access_rooms=root,
    ).blocked_room_ids == tuple(sorted((hallway, bathroom), key=str))
    assert evaluate_public_circulation_connections(
        rooms, [*doors, (landing, hallway)], floor_number=2, stair_access_rooms=root,
    ).status == "complete"


def test_external_parking_opens_exterior_sides_and_keeps_the_shared_wall() -> None:
    garage = _room("Parking", "parking", 0., 0., 3., 5.5)
    living = _room("Living", "living_room", 3., 0., 4., 5.5)
    plan = [garage, living]

    integrated = derive_preliminary_openings(plan, vehicle_front_y_m=0.)
    external = derive_preliminary_openings(plan, vehicle_front_y_m=0., open_carport_sides=True)
    assert [row.wall_order for row in integrated if row.opening_subtype == "vehicle_open_front"] == [1]
    assert {row.wall_order for row in external if row.opening_subtype == "carport_open_side"} == {3, 4}
    assert any(row.connects_to_room_id in {garage.room_id, living.room_id} for row in external)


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


def test_derived_joinery_is_source_owned_versioned_and_does_not_resize_openings() -> None:
    from app.services.calculators.opening_layout import validate_opening_assembly

    rooms = [_room("Living", "living_room", 0, 0, 4, 4),
             _room("Bathroom", "bathroom", 4.2, 0, 2, 4)]
    first = derive_preliminary_openings(rooms)
    assert first == derive_preliminary_openings(rooms)
    for opening in first:
        assembly = opening.assembly_profile
        assert assembly is not None
        payload = assembly.as_dict()
        assert payload["source_status"] == "derived_preliminary"
        assert payload["units"] == "mm"
        assert len(payload["checksum"]) == 64
        assert validate_opening_assembly(payload, opening.opening_type) == payload
        assert opening.width_m > 0 and opening.height_m > 0
        assert "width_mm" not in payload and "height_mm" not in payload
        assert payload["panel_count"] == (2 if opening.opening_type == "window" else 1)


@pytest.mark.parametrize("field,value", [("panel_count", True), ("panel_count", 0),
    ("frame_face_mm", -10), ("frame_face_mm", float("nan")),
    ("checksum", "0" * 64), ("opening_type", "door")])
def test_opening_assembly_rejects_invalid_or_changed_source(field, value) -> None:
    from app.services.calculators.opening_layout import validate_opening_assembly

    opening = derive_preliminary_openings([_room("Bed", "bedroom", 0, 0, 4, 4)])[0]
    payload = opening.assembly_profile.as_dict()
    payload[field] = value
    with pytest.raises(ValueError):
        validate_opening_assembly(payload, "window")


@pytest.mark.parametrize("field,value", [("frame_depth_mm", 0), ("sash_depth_mm", 120),
    ("infill_depth_mm", 80), ("infill_depth_mm", True), ("center_offset_mm", float("nan")),
    ("frame_depth_mm", float("inf")), ("checksum", "0"*64), ("units", "m"),
    ("opening_type", "door"), ("source_rule", ""), ("source_status", "renderer_default")])
def test_opening_section_assembly_rejects_invalid_or_forged_physical_intent(field, value):
    from app.services.calculators.opening_layout import (
        OpeningSectionAssemblyProfile, validate_opening_section_assembly,
    )

    profile = OpeningSectionAssemblyProfile("owned-window-depth", "window", 100, 60, 4, -10,
        "explicit_design_input", "local-owned-input").as_dict()
    assert validate_opening_section_assembly(profile, "window") == profile
    changed = dict(profile, **{field: value})
    with pytest.raises(ValueError):
        validate_opening_section_assembly(changed, "window")


def _owned_selections():
    from app.services.calculators.opening_layout import (
        OpeningAssemblyProfile, OpeningSectionAssemblyProfile,
    )
    return {
        "window": {
            "face": OpeningAssemblyProfile("owned-window-face", "window", 32, 18, 36, 2,
                True, source_status="explicit_design_input", source_rule="test.owned_selection/1").as_dict(),
            "section": OpeningSectionAssemblyProfile("owned-window-depth", "window", 88, 38, 6, 7,
                "explicit_design_input", "test.owned_selection/1").as_dict(),
        },
    }


def test_owned_assembly_selection_reaches_topology_without_changing_apertures():
    rooms = [_room("Living", "living_room", 0, 0, 4, 4),
             _room("Bathroom", "bathroom", 4.2, 0, 2, 2.5)]
    selections = _owned_selections()
    before = deepcopy(selections)
    legacy = derive_preliminary_openings(rooms)
    selected = derive_preliminary_openings(rooms, assembly_selections=selections)
    assert selections == before
    assert len(selected) == len(legacy)
    for old, new in zip(legacy, selected, strict=True):
        assert (new.room_id, new.wall_order, new.width_m, new.height_m,
                new.sill_height_m, new.position_along_wall_m, new.swing_side,
                new.connects_to_room_id) == (
                    old.room_id, old.wall_order, old.width_m, old.height_m,
                    old.sill_height_m, old.position_along_wall_m, old.swing_side,
                    old.connects_to_room_id)
        if new.opening_type == "window":
            assert new.assembly_profile.as_dict() == selections["window"]["face"]
            assert new.section_assembly_profile.as_dict() == selections["window"]["section"]
        else:
            assert new.assembly_profile == old.assembly_profile
            assert new.section_assembly_profile is None
    again = derive_preliminary_openings(rooms, assembly_selections=deepcopy(selections))
    assert selected == again
    assert all(opening.section_assembly_profile is None for opening in legacy)


@pytest.mark.parametrize("corruption", ["unknown_type", "unknown_field", "wrong_type",
    "bad_checksum", "missing_face", "oversized_face"])
def test_bad_owned_assembly_selection_fails_before_topology_output(corruption):
    selections = _owned_selections()
    if corruption == "unknown_type":
        selections["awning"] = selections.pop("window")
    elif corruption == "unknown_field":
        selections["window"]["frame_depth_mm"] = 10
    elif corruption == "wrong_type":
        selections["door"] = selections.pop("window")
    elif corruption == "bad_checksum":
        selections["window"]["section"]["frame_depth_mm"] = 99
    elif corruption == "missing_face":
        selections["window"].pop("face")
    else:
        from app.services.calculators.opening_layout import OpeningAssemblyProfile
        selections["window"]["face"] = OpeningAssemblyProfile(
            "too-wide-frame", "window", 310, 20, 30, 2, True).as_dict()
    with pytest.raises(ValueError, match="assembly|aperture"):
        derive_preliminary_openings([_room("Bathroom", "bathroom", 0, 0, 2, 2.5)],
                                   assembly_selections=selections)
def test_opening_fit_cannot_use_reserved_gap_beyond_actual_room_contact():
    from app.services.calculators.opening_layout import _fit_opening_position

    position = _fit_opening_position(available_start=1., available_length=1., width=.7,
        occupied=[(3., 4.)])
    assert position is not None
    assert 1.1-1e-9 <= position and position+.7 <= 1.9+1e-9, (
        "DOOR_EXCEEDS_ACTUAL_CONTACT_BEFORE_DISTANT_RESERVED_SPAN", position)


@pytest.mark.parametrize("column", [1.56, 1.75])
def test_a_column_splits_the_window_of_a_living_room_instead_of_removing_it(column) -> None:
    room = _room("Living", "living_room", 0.0, 0.0, 4.55, 3.31)
    wall = 2
    # Only one wall can hold a window. The column leaves two stretches that are each too short for a full one.
    reserved = {(room.room_id, order): [(0.0, 4.55 if order != 4 else 3.31)] for order in (1, 3, 4)}
    reserved[room.room_id, wall] = [(column - 0.145, column + 0.145)]

    def windows(**options):
        return [o for o in derive_preliminary_openings([room], reserved_wall_spans=reserved,
                                                       allow_exterior_entry=False, **options)
                if o.opening_type == "window"]

    assert windows() == []
    first, second = sorted(windows(split_public_windows=True), key=lambda o: o.position_along_wall_m)
    assert (first.wall_order, first.width_m) == (second.wall_order, second.width_m) == (wall, 1.2)
    assert first.position_along_wall_m >= 0.1 - 1e-9
    assert first.position_along_wall_m + 1.2 <= column - 0.245 + 1e-6
    assert second.position_along_wall_m >= column + 0.245 - 1e-6
    assert second.position_along_wall_m + 1.2 <= 3.21 + 1e-6
    # Half of both windows is the area that the screening counts.
    assert 2 * 1.2 * 1.2 / 2 >= 13.904 / 10


def test_a_wall_without_two_usable_stretches_stays_without_a_window() -> None:
    room = _room("Living", "living_room", 0.0, 0.0, 4.55, 3.31)
    reserved = {(room.room_id, order): [(0.0, 4.55 if order != 4 else 3.31)] for order in (1, 3, 4)}
    reserved[room.room_id, 2] = [(0.9, 2.4)]
    openings = derive_preliminary_openings(
        [room], reserved_wall_spans=reserved, allow_exterior_entry=False, split_public_windows=True)
    assert not [o for o in openings if o.opening_type == "window"]
