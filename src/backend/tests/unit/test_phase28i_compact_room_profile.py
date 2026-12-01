"""Source-profile invariants; real fixed-size solver, no core replacements."""
from copy import deepcopy

import pytest

from app.services.calculators.bounded_room_layout import BoundedLayoutInfeasible
from app.services.calculators.layout_engine import LayoutReservation
from app.services.calculators.residential_site_program import select_site_room_program
from app.services.calculators.room_program import build_residential_room_program


def program(overrides=None):
    return build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2,
        car_count=1, dimension_overrides=overrides)


def stairs():
    return {number: (LayoutReservation("source-stair", 0., 0., 2.2, 4.08),) for number in (1, 2)}


@pytest.mark.parametrize("variant", ["area_rows", "wet_core_left", "wet_core_right"])
def test_compact_selection_preserves_program_and_exact_wall_inset_geometry(variant):
    source = program()
    before = deepcopy(source)
    selected = select_site_room_program(source, bounds=(5.85, 14.85), reservations=stairs(), variant=variant)
    assert source == before
    assert selected.profile_id == "residential_compact_narrow_v1" and "infeasible" in selected.reason
    assert all((row["width_m"], row["length_m"]) == (2.8, 3.5)
               for definitions in selected.program for row in definitions if row["room_type"] == "bedroom")
    assert [[r["room_code"] for r in floor] for floor in selected.program] == [[r["room_code"] for r in floor] for floor in source]
    for definitions, layout in zip(selected.program, selected.layouts, strict=True):
        by_name = {row["name"]: row for row in definitions}
        assert len(layout.rooms) == len(definitions)
        for room in layout.rooms:
            definition = by_name[room.name]
            assert (room.width, room.length, room.area_m2) == (definition["width_m"], definition["length_m"],
                definition["width_m"]*definition["length_m"])
            assert room.x >= 0 and room.y >= 0 and room.x+room.width <= 5.85+1e-8 and room.y+room.length <= 14.85+1e-8
        occupied = [*layout.rooms, *layout.reservations]
        for index, room in enumerate(occupied):
            for other in occupied[index+1:]:
                assert (min(room.x+room.width, other.x+other.width) <= max(room.x, other.x)+1e-8
                    or min(room.y+room.length, other.y+other.length) <= max(room.y, other.y)+1e-8)
    reordered = [list(reversed(floor)) for floor in source]
    again = select_site_room_program(reordered, bounds=(5.85, 14.85), reservations=stairs(), variant=variant)
    assert again.profile_id == selected.profile_id
    assert [[(r.name, r.x, r.y, r.width, r.length) for r in floor.rooms] for floor in again.layouts] == [
        [(r.name, r.x, r.y, r.width, r.length) for r in floor.rooms] for floor in selected.layouts]
    parking = next(row for row in selected.program[0] if row["room_type"] == "parking")
    assert (parking["width_m"], parking["length_m"], parking["dimension_source"]) == (3., 5.5, "calculated_from_brief")


def test_original_feasible_profile_is_not_compacted_and_explicit_override_stays_locked():
    source = program()
    original = select_site_room_program(source, bounds=(8.85, 14.85), reservations=stairs(), variant="area_rows")
    assert original.profile_id == "residential_preliminary" and original.program == source
    source = program({"BATH-01": (2., 2.5)})
    compact = select_site_room_program(source, bounds=(5.85, 14.85), reservations=stairs(), variant="area_rows")
    bath = next(row for row in compact.program[0] if row["room_code"] == "BATH-01")
    assert bath == next(row for row in source[0] if row["room_code"] == "BATH-01")
    assert bath["dimension_source"] == "brief" and (bath["width_m"], bath["length_m"]) == (2., 2.5)


def test_rectangle_feasible_original_does_not_bypass_public_access_or_locks():
    with pytest.raises(BoundedLayoutInfeasible, match="protected source"):
        select_site_room_program(program(), bounds=(6.85, 14.85), reservations=stairs(),
            variant="area_rows", allow_compact=False)
    selected = select_site_room_program(program(), bounds=(6.85, 14.85),
        reservations=stairs(), variant="area_rows")
    assert selected.profile_id == "residential_compact_v1"
    assert "public door access" in selected.reason


def test_protected_source_does_not_authorize_an_automatic_profile_change():
    with pytest.raises(BoundedLayoutInfeasible, match="protected source"):
        select_site_room_program(program(), bounds=(5.85, 14.85), reservations=stairs(),
            variant="area_rows", allow_compact=False)


def test_invalid_explicit_stair_is_not_misclassified_as_room_profile_infeasibility():
    with pytest.raises(ValueError) as error:
        select_site_room_program(program(), bounds=(5.85, 14.85),
            reservations={1: [LayoutReservation("explicit", -1., 0., 2.2, 4.08)]}, variant="area_rows")
    assert type(error.value) is ValueError, "Invalid fixed geometry must not activate compact fallback"


@pytest.mark.parametrize("variant", ["area_rows", "wet_core_left", "wet_core_right"])
def test_narrow_source_program_uses_a_disclosed_finite_profile_not_site_clamping(variant):
    floors, bedrooms, bounds = 1, 2, (5.85, 14.85)
    source = build_residential_room_program(floor_count=floors, bedroom_count=bedrooms,
        bathroom_count=1 if floors == 1 else 2, car_count=1)
    selected = select_site_room_program(source, bounds=bounds, reservations={}, variant=variant)
    assert selected.profile_id == "residential_compact_narrow_v1"
    assert len(selected.layouts) == floors
    for floor in selected.layouts:
        for room in floor.rooms:
            assert room.x+room.width <= bounds[0]+1e-8 and room.y+room.length <= bounds[1]+1e-8
    assert all((row["width_m"], row["length_m"]) == (2.8, 3.5) for definitions in selected.program
        for row in definitions if row["room_type"] == "bedroom")


def test_seven_metre_front_does_not_authorize_shrinking_beyond_finite_profiles():
    with pytest.raises(BoundedLayoutInfeasible, match="all finite preliminary profiles infeasible"):
        select_site_room_program(program(), bounds=(5.85, 10.85), reservations=stairs(), variant="area_rows")
