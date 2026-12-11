"""
Unit tests for the deterministic room layout engine.
=====================================================
Tests:
  - Deterministic output (same input → same output)
  - Room count preservation
  - Row packing behavior
  - Edge cases (empty list, single room, large rooms)
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.services.calculators.layout_engine import (
    MAX_ROW_WIDTH_M,
    ROOM_GAP_M,
    ROW_GAP_M,
    FloorLayout,
    LayoutReservation,
    RoomLayout,
    generate_layout,
    generate_layout_from_boundaries,
    select_layout_variant,
)

# Override global seed_roles fixture — layout engine tests are pure Python (no DB)
@pytest.fixture(autouse=True)
def seed_roles():
    """No-op override: layout engine tests do not use DB."""
    return None


@pytest.mark.parametrize("variant", ["wet_core_left", "wet_core_right"])
def test_wet_core_variant_places_bathroom_on_requested_side(variant: str) -> None:
    rooms = [
        _make_room("Kitchen", 3, 3, room_type="kitchen"),
        _make_room("Bathroom", 2, 2.5, room_type="bathroom"),
        _make_room("Utility", 2, 2, room_type="utility"),
        _make_room("Living", 4, 5),
        _make_room("Bedroom", 4, 4, room_type="bedroom"),
        _make_room("Parking", 3, 5.5, room_type="parking"),
    ]
    layout = generate_layout(rooms, uuid.uuid4(), "F1", 1, variant=variant)
    min_x = min(room.x for room in layout.rooms)
    max_x = max(room.x + room.width for room in layout.rooms)
    mid_x = (min_x + max_x) / 2
    bathroom = next(room for room in layout.rooms if room.room_type == "bathroom")
    center_x = bathroom.x + bathroom.width / 2
    assert center_x < mid_x if variant == "wet_core_left" else center_x > mid_x
    assert {room.room_id for room in layout.rooms} == {room["id"] for room in rooms}
    for room in layout.rooms:
        source = next(item for item in rooms if item["id"] == room.room_id)
        assert (room.width, room.length) == (source["width_m"], source["length_m"])
        for other in layout.rooms:
            if room.room_id == other.room_id:
                continue
            overlap_x = min(room.x + room.width, other.x + other.width) - max(
                room.x, other.x
            )
            overlap_y = min(room.y + room.length, other.y + other.length) - max(
                room.y, other.y
            )
            assert overlap_x <= 0 or overlap_y <= 0


def _make_room(
    name: str,
    width_m: float,
    length_m: float,
    area_m2: float | None = None,
    room_type: str = "living_room",
    room_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    return {
        "id": room_id or uuid.uuid4(),
        "name": name,
        "width_m": width_m,
        "length_m": length_m,
        "area_m2": area_m2 or (width_m * length_m),
        "type": room_type,
    }


@pytest.mark.parametrize("variant", ["area_rows", "wet_core_left", "wet_core_right"])
def test_source_reservation_keeps_stair_clear_without_changing_room_quantities(variant):
    from copy import deepcopy

    rooms = [_make_room("Kitchen", 3, 3, room_type="kitchen"),
             _make_room("Bathroom", 2, 2.5, room_type="bathroom"),
             _make_room("Living", 4, 5), _make_room("Bedroom", 4, 4)]
    before = deepcopy(rooms)
    floor_id = uuid.uuid4()
    shaft = LayoutReservation("stair-F1-F2", 0, 0, 2.2, 4.08)
    access = LayoutReservation("stair-access", 2.2, 0, 1, 1)
    layout = generate_layout(rooms, floor_id, "F1", 1, variant=variant,
                             reservations=[shaft, access])
    reordered = generate_layout(rooms, floor_id, "F1", 1, variant=variant,
                                reservations=[access, shaft])
    assert layout == reordered
    assert rooms == before
    assert len(layout.rooms) == len(rooms)
    assert sum(r.area_m2 for r in layout.rooms) == sum(r["area_m2"] for r in rooms)
    occupied = [*layout.rooms, *layout.reservations]
    for index, a in enumerate(occupied):
        for b in occupied[index + 1:]:
            assert min(a.x + a.width, b.x + b.width) <= max(a.x, b.x) + 1e-8 or (
                min(a.y + a.length, b.y + b.length) <= max(a.y, b.y) + 1e-8)
    for room in layout.rooms:
        source = next(r for r in rooms if r["id"] == room.room_id)
        assert (room.width, room.length) == (source["width_m"], source["length_m"])
    with pytest.raises(ValueError, match="hard bounds; no dimensions reduced"):
        generate_layout(rooms, floor_id, "F1", 1, variant=variant,
                        reservations=[shaft], hard_bounds_m=(5, 5))


def test_reservation_only_floor_retains_source_bounds_and_no_fake_room():
    shaft = LayoutReservation("stair-F1-F2", 1, 2, 2.2, 4.08)
    layout = generate_layout([], uuid.uuid4(), "F1", 1, reservations=[shaft])
    assert layout.rooms == []
    assert layout.total_width == 10
    assert layout.total_length == 6.08
    assert layout.reservations == (shaft,)


@pytest.mark.parametrize("value", [None, "invalid", True, float("nan"), float("inf"), 10**400, -1])
def test_invalid_reservation_is_a_domain_error_not_an_arithmetic_exception(value):
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: invalid layout reservation"):
        LayoutReservation("stair", 0, 0, value, 4)


class TestGenerateLayout:
    """Tests for generate_layout function."""

    FLOOR_ID = uuid.uuid4()
    FLOOR_NAME = "Test Floor"
    FLOOR_NUMBER = 1

    def test_empty_rooms(self) -> None:
        """Empty room list should produce empty layout."""
        layout = generate_layout([], self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        assert isinstance(layout, FloorLayout)
        assert layout.rooms == []
        assert layout.total_width == MAX_ROW_WIDTH_M
        assert layout.total_length == 0.0

    def test_single_room(self) -> None:
        """Single room should be placed at origin."""
        room = _make_room("Living", 4.0, 5.0, area_m2=20.0)
        layout = generate_layout([room], self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        assert len(layout.rooms) == 1
        r = layout.rooms[0]
        assert r.x == 0.0
        assert r.y == 0.0
        assert r.name == "Living"
        assert r.width == 4.0  # min of 4,5
        assert r.length == 5.0

    def test_deterministic_output(self) -> None:
        """Same input must produce identical output."""
        rooms = [
            _make_room("A", 3.0, 4.0, area_m2=12.0),
            _make_room("B", 4.0, 5.0, area_m2=20.0),
            _make_room("C", 2.5, 3.0, area_m2=7.5),
        ]
        layout1 = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        layout2 = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)

        assert len(layout1.rooms) == len(layout2.rooms)
        for r1, r2 in zip(layout1.rooms, layout2.rooms):
            assert r1.x == r2.x
            assert r1.y == r2.y
            assert r1.width == r2.width

    def test_sort_by_area_descending(self) -> None:
        """Largest rooms should appear first."""
        rooms = [
            _make_room("Small", 2.0, 2.0, area_m2=4.0),
            _make_room("Large", 5.0, 6.0, area_m2=30.0),
            _make_room("Medium", 3.0, 4.0, area_m2=12.0),
        ]
        layout = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        # First room should be the largest
        assert layout.rooms[0].name == "Large"
        assert layout.rooms[1].name == "Medium"
        assert layout.rooms[2].name == "Small"

    def test_row_wrapping(self) -> None:
        """Rooms wider than MAX_ROW_WIDTH should wrap to next row.

        The effective width = min(width_m, length_m). For a 9×9 room,
        effective width = 9. Since 9 + 0.2 > 10 only after 1 room,
        each 9x9 room starts a new row.
        """
        rooms = [
            _make_room("A", 9.0, 9.0, area_m2=81.0),
            _make_room("B", 9.0, 9.0, area_m2=81.0),
            _make_room("C", 9.0, 9.0, area_m2=81.0),
        ]
        layout = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)

        # Each 9m wide room goes to its own row: 9 + 0.2 = 9.2 > 10?
        # 9 < 10, but 9 + 0.2 + 9 = 18.2 > 10, so only 1 per row
        assert layout.rooms[0].y == 0.0, f"Expected 0, got {layout.rooms[0].y}"
        # Room B starts at row 1 (y = A.length + row_gap = 9 + 0.2 = 9.2)
        assert layout.rooms[1].y > 0.0, f"Expected >0, got {layout.rooms[1].y}"
        assert layout.rooms[2].y > layout.rooms[1].y, (
            f"Room C y={layout.rooms[2].y} should be > B y={layout.rooms[1].y}"
        )

    def test_gap_between_rooms(self) -> None:
        """Adjacent rooms should have ROOM_GAP_M spacing."""
        rooms = [
            _make_room("A", 3.0, 4.0, area_m2=12.0),
            _make_room("B", 3.0, 4.0, area_m2=12.0),
        ]
        layout = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        assert layout.rooms[1].x == pytest.approx(
            layout.rooms[0].width + ROOM_GAP_M
        )

    def test_gap_between_rows(self) -> None:
        """Rooms on different rows should have ROW_GAP_M spacing.

        The baseline uses shared wall centrelines, so both gap constants are
        currently zero and the next row remains connected to the prior row.
        """
        rooms = [
            _make_room("A", 9.0, 9.0, area_m2=81.0),
            _make_room("B", 9.0, 9.0, area_m2=81.0),  # starts new row
        ]
        layout = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        expected_y = layout.rooms[0].length + ROOM_GAP_M + ROW_GAP_M
        assert abs(layout.rooms[1].y - expected_y) < 0.01, (
            f"Room B y={layout.rooms[1].y} expected {expected_y}"
        )

    def test_room_count_preserved(self) -> None:
        """Number of output rooms should match input."""
        rooms = [_make_room(f"Room {i}", 3.0, 4.0, area_m2=12.0) for i in range(10)]
        layout = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        assert len(layout.rooms) == 10

    def test_layout_type(self) -> None:
        """Verify output types."""
        rooms = [_make_room("Test", 3.0, 4.0, area_m2=12.0)]
        layout = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        assert isinstance(layout, FloorLayout)
        assert isinstance(layout.rooms[0], RoomLayout)
        assert isinstance(layout.rooms[0].room_id, uuid.UUID)
        assert layout.floor_id == self.FLOOR_ID
        assert layout.floor_name == self.FLOOR_NAME
        assert layout.floor_number == self.FLOOR_NUMBER

    def test_negative_dimensions(self) -> None:
        """Negative or zero dimensions should not crash."""
        rooms = [_make_room("Zero", 0.0, 0.0, area_m2=0.0)]
        layout = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        assert len(layout.rooms) == 1
        assert layout.rooms[0].width >= 0

    def test_missing_id_generates_uuid(self) -> None:
        """Rooms without IDs should get auto-generated UUIDs."""
        room_no_id: dict[str, Any] = {
            "name": "NoID",
            "width_m": 3.0,
            "length_m": 4.0,
            "area_m2": 12.0,
            "type": "living_room",
        }
        layout = generate_layout([room_no_id], self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)
        assert isinstance(layout.rooms[0].room_id, uuid.UUID)

    def test_room_width_drives_packing_without_overlap(self) -> None:
        rooms = [
            _make_room("Wide", 5.0, 3.0, area_m2=15.0),
            _make_room("Next", 4.0, 3.0, area_m2=12.0),
        ]
        layout = generate_layout(rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER)

        assert layout.rooms[1].x >= layout.rooms[0].x + layout.rooms[0].width + ROOM_GAP_M

    def test_wet_core_variants_are_deterministic_and_distinct(self) -> None:
        rooms = [
            _make_room("Living", 4.0, 5.0, room_type="living_room"),
            _make_room("Kitchen", 3.0, 4.0, room_type="kitchen"),
            _make_room("Bathroom", 2.0, 2.5, room_type="bathroom"),
        ]
        left = generate_layout(
            rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER, variant="wet_core_left"
        )
        right = generate_layout(
            rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER, variant="wet_core_right"
        )

        assert [(room.name, room.x, room.y) for room in left.rooms] != [
            (room.name, room.x, room.y) for room in right.rooms
        ]
        assert generate_layout(
            rooms, self.FLOOR_ID, self.FLOOR_NAME, self.FLOOR_NUMBER, variant="wet_core_left"
        ) == left

    def test_persisted_boundaries_are_not_repacked(self) -> None:
        room = _make_room("Bathroom", 2.0, 2.5, room_type="bathroom")
        room_id = room["id"]
        layout = generate_layout_from_boundaries(
            [room],
            {str(room_id): [(7.0, 3.0), (9.0, 3.0), (9.0, 5.5), (7.0, 5.5)]},
            self.FLOOR_ID,
            self.FLOOR_NAME,
            self.FLOOR_NUMBER,
            variant="wet_core_right",
        )

        assert layout.rooms[0].x == 7.0
        assert layout.rooms[0].y == 3.0
        assert layout.rooms[0].width == 2.0
        assert layout.source_status == "persisted_geometry"

    def test_project_default_variant_is_stable_and_explicit_value_wins(self) -> None:
        project_id = uuid.uuid4()
        assert select_layout_variant({}, project_id) == select_layout_variant({}, project_id)
        assert select_layout_variant(
            {"program": {"layout_variant": {"value": "right"}}}, project_id
        ) == "wet_core_right"

    def test_new_brief_layout_is_equal_across_distinct_project_and_room_ids(self) -> None:
        from src.ai.nlp.spec_compiler import SpecCompiler

        spec = SpecCompiler([]).compile(
            {"program": {"floor_count": 2, "bedroom_count": 3, "bathroom_count": 2}},
            {"overall": 1.0},
        )
        variants = []
        plans = []
        for project_id in (uuid.UUID(int=2), uuid.UUID(int=3)):
            variant = select_layout_variant(spec, project_id)
            variants.append(variant)
            rooms = [
                _make_room("Living", 4, 5),
                _make_room("Bathroom", 2, 2.5, room_type="bathroom"),
                _make_room("Kitchen", 3, 3, room_type="kitchen"),
            ]
            layout = generate_layout(rooms, project_id, "F1", 1, variant=variant)
            assert {r.room_id for r in layout.rooms} == {r["id"] for r in rooms}
            plans.append({r.name: (r.x, r.y, r.width, r.length) for r in layout.rooms})

        assert variants == ["wet_core_left", "wet_core_left"]
        assert plans[0] == plans[1]


def test_enclosed_two_storey_brief_tiles_one_outline_around_the_real_stair():
    from shapely.geometry import box
    from shapely.ops import unary_union

    from app.services.calculators.residential_site_program import compose_enclosed_storeys
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.calculators.stair_geometry import solve_u_stair

    program = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=0)
    geometry = solve_u_stair(bottom_level_mm=0, top_level_mm=3000, origin_x_mm=2000, origin_y_mm=3000)
    result = compose_enclosed_storeys(
        program, {"geometry": geometry, "shaft_label": "F1-F2"},
        bounds=(10.85, 16.85), target_area=120, variant="area_rows",
    )
    assert result is not None and result.enclosed_storeys
    footprints = []
    for floor in result.layouts:
        shaft, = floor.reservations
        outline = box(0, 0, floor.total_width, floor.total_length)
        shaft_box = box(shaft.x, shaft.y, shaft.x + shaft.width, shaft.y + shaft.length)
        assert outline.covers(shaft_box)
        # Stair must be tucked against a side outer wall inside the envelope, never blocking dead center
        assert min(shaft.x, abs(floor.total_width - (shaft.x + shaft.width))) < 1e-6
        union = unary_union(
            [box(r.x, r.y, round(r.x + r.width, 4), round(r.y + r.length, 4)) for r in floor.rooms]
            + [shaft_box]
        )
        assert union.symmetric_difference(outline).area < 1e-7
        footprints.append(outline)
    assert footprints[0].equals(footprints[1])
    assert sum(r.room_type == "bedroom" for f in result.layouts for r in f.rooms) == 3
    assert sum(r.room_type == "bathroom" for f in result.layouts for r in f.rooms) == 2
    assert next(r for r in result.layouts[0].rooms if r.room_type == "living_room").y == 0
    # Architectural proportions: realistic compact bathrooms (<= 5.5 m2) stacked vertically
    baths = [r for f in result.layouts for r in f.rooms if r.room_type == "bathroom"]
    assert all(3.5 <= b.area_m2 <= 5.5 for b in baths)
    assert abs(baths[0].x - baths[1].x) < 1e-6 and abs(baths[0].y - baths[1].y) < 1e-6


def test_enclosed_single_storey_forms_clean_rectangle_with_flush_carport():
    from shapely.geometry import box
    from shapely.ops import unary_union

    from app.services.calculators.residential_site_program import _compose_enclosed_single_storey
    from app.services.calculators.room_program import build_residential_room_program

    program = build_residential_room_program(floor_count=1, bedroom_count=2, bathroom_count=1, car_count=1)
    for side in ("right", "left"):
        result = _compose_enclosed_single_storey(
            program, bounds=(14.0, 16.0), target_area=98.5, variant="wet_core_right", parking_side=side,
        )
        assert result is not None
        floor = result.layouts[0]
        house_rooms = [r for r in floor.rooms if r.room_type != "parking"]
        parking = next(r for r in floor.rooms if r.room_type == "parking")
        xs = [v for r in house_rooms for v in (r.x, round(r.x + r.width, 4))]
        ys = [v for r in house_rooms for v in (r.y, round(r.y + r.length, 4))]
        house_box = box(min(xs), min(ys), max(xs), max(ys))
        house_union = unary_union([box(r.x, r.y, round(r.x + r.width, 4), round(r.y + r.length, 4)) for r in house_rooms])
        assert house_union.symmetric_difference(house_box).area < 1e-6
        assert parking.y == 0.0
        bath = next(r for r in house_rooms if r.room_type == "bathroom")
        assert 3.5 <= bath.area_m2 <= 6.0


def test_select_site_room_program_uses_enclosed_single_storey_with_brief_parking():
    from shapely.geometry import box
    from shapely.ops import unary_union

    from app.services.calculators.residential_site_program import select_site_room_program
    from app.services.calculators.room_program import build_residential_room_program

    program = build_residential_room_program(floor_count=1, bedroom_count=2, bathroom_count=1, car_count=1)
    assert any(r["room_type"] == "parking" and r["dimension_source"] == "calculated_from_brief" for r in program[0])
    result = select_site_room_program(
        program,
        bounds=(14.0, 16.0),
        reservations={},
        stair_plans=(),
        stair_world_origin_m=(0.0, 0.0),
        source_profile_id="residential_preliminary",
        variant="wet_core_right",
        target_house_area_m2=100.0,
        parking_side="right",
    )
    floor = result.layouts[0]
    house_rooms = [r for r in floor.rooms if r.room_type != "parking"]
    xs = [v for r in house_rooms for v in (r.x, round(r.x + r.width, 4))]
    ys = [v for r in house_rooms for v in (r.y, round(r.y + r.length, 4))]
    house_box = box(min(xs), min(ys), max(xs), max(ys))
    house_union = unary_union([box(r.x, r.y, round(r.x + r.width, 4), round(r.y + r.length, 4)) for r in house_rooms])
    assert house_union.symmetric_difference(house_box).area < 1e-6


def test_room_rcp_detail_policy_preserves_a3_for_standard_room_and_escalates_tall_parking():
    from app.services.generators.cad_package_contract import CadViewportPolicy, _room_rcp_detail_policy

    base = CadViewportPolicy(
        preferred_scale=50,
        annotation_rail_width_mm=50.0,
        top_annotation_band_height_mm=22.0,
        bottom_annotation_band_height_mm=65.0,
        allow_annotation_crossings=True,
    )
    bedroom_policy = _room_rcp_detail_policy((0.0, 0.0, 4300.0, 4800.0), base)
    assert bedroom_policy.paper_format == "A3"
    assert bedroom_policy.allowed_scales == (50,)

    parking_policy = _room_rcp_detail_policy((0.0, 0.0, 3800.0, 6300.0), base)
    assert parking_policy.paper_format == "A2"
    assert parking_policy.allowed_scales == (50,)
    assert parking_policy.oversize_fallback == "rcp_room_detail"
