"""Fixed source-size residential programs must fit sourced bounds without cheating."""
from copy import deepcopy
import uuid

import pytest

from app.services.calculators.layout_engine import LayoutReservation, generate_layout
from app.services.calculators.room_program import build_residential_room_program
from app.services.brief_materialization import _plan_brief_stairs


@pytest.mark.parametrize("floor_number", [1, 2])
@pytest.mark.parametrize("variant", ["wet_core_left", "wet_core_right", "area_rows"])
def test_feasible_actual_room_program_respects_wall_inset_and_stair_source(floor_number, variant):
    programs = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)
    definitions = programs[floor_number-1]
    floor = uuid.uuid4()
    rooms = [{"id": uuid.uuid5(floor, row["room_code"]), "name": row["name"], "type": row["room_type"],
        "width_m": row["width_m"], "length_m": row["length_m"],
        "area_m2": row["width_m"]*row["length_m"]} for row in definitions]
    before = deepcopy(rooms)
    stair = LayoutReservation("actual-profile-stair", 0, 0, 2.2, 4.08)
    layout = generate_layout(rooms, floor, f"F{floor_number}", floor_number, variant=variant,
        max_row_width_m=6.85, hard_bounds_m=(6.85, 14.85), reservations=[stair])
    assert rooms == before
    assert {r.name for r in layout.rooms} == {r["name"] for r in rooms}
    assert sum(r.area_m2 for r in layout.rooms) == sum(row["area_m2"] for row in rooms)
    occupied = [*layout.rooms, *layout.reservations]
    for index, room in enumerate(occupied):
        assert room.x >= 0 and room.y >= 0 and room.x+room.width <= 6.85+1e-8 and room.y+room.length <= 14.85+1e-8
        for other in occupied[index+1:]:
            assert min(room.x+room.width, other.x+other.width) <= max(room.x, other.x)+1e-8 or (
                min(room.y+room.length, other.y+other.length) <= max(room.y, other.y)+1e-8)
    for room in layout.rooms:
        source = next(row for row in rooms if row["name"] == room.name)
        assert (room.width, room.length) == (source["width_m"], source["length_m"])
    again = generate_layout(list(reversed(rooms)), uuid.uuid4(), "Other project", floor_number,
        variant=variant, max_row_width_m=6.85, hard_bounds_m=(6.85, 14.85), reservations=[stair])
    assert [(r.name, r.x, r.y, r.width, r.length) for r in again.rooms] == [
        (r.name, r.x, r.y, r.width, r.length) for r in layout.rooms]


def test_seven_metre_front_setback_is_not_called_feasible_by_positive_area_alone():
    program = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)[0]
    rooms = [{"name": r["name"], "type": r["room_type"], "width_m": r["width_m"],
        "length_m": r["length_m"], "area_m2": r["width_m"]*r["length_m"]} for r in program]
    assert sum(row["area_m2"] for row in rooms)+2.2*4.08 > 6.85*10.85
    with pytest.raises(ValueError, match="hard bounds; no dimensions reduced"):
        generate_layout(rooms, uuid.uuid4(), "F1", 1, max_row_width_m=6.85,
            hard_bounds_m=(6.85, 10.85), reservations=[LayoutReservation("stair", 0, 0, 2.2, 4.08)])


def test_original_compiled_two_metre_sides_leave_an_infeasible_width_clique():
    program = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)[0]
    large = [row for row in program if row["room_type"] in {"living_room", "kitchen", "dining_room", "parking"}]
    assert len(large) == 4 and sum(row["length_m"] for row in large) == 17.5
    assert all(a["width_m"]+b["width_m"] > 5.85 for i, a in enumerate(large) for b in large[i+1:])
    rooms = [{"name": r["name"], "type": r["room_type"], "width_m": r["width_m"],
        "length_m": r["length_m"], "area_m2": r["width_m"]*r["length_m"]} for r in program]
    with pytest.raises(ValueError, match="hard bounds; no dimensions reduced"):
        generate_layout(rooms, uuid.uuid4(), "Original50sqwah", 1, max_row_width_m=5.85,
            hard_bounds_m=(5.85, 14.85), reservations=[LayoutReservation("stair", 0, 0, 2.2, 4.08)])


def test_default_site_origin_reaches_actual_stair_solver_but_explicit_wcs_wins():
    from app.services.calculators.stair_geometry import solve_u_stair

    default = _plan_brief_stairs({}, 2, 3., default_origin_m=(2.075, 3.075))[0]
    assert default["geometry"] == solve_u_stair(bottom_level_mm=0, top_level_mm=3000,
        origin_x_mm=2075., origin_y_mm=3075.)
    assert (float(default["x_m"]), float(default["y_m"])) == (2.075, 3.075)
    explicit = _plan_brief_stairs({"program": {"stair_design": {"origin_x_mm": 5000., "origin_y_mm": 6000.}}},
        2, 3., default_origin_m=(2.075, 3.075))[0]
    assert explicit["geometry"] == solve_u_stair(bottom_level_mm=0, top_level_mm=3000,
        origin_x_mm=5000., origin_y_mm=6000.)
    assert (float(explicit["x_m"]), float(explicit["y_m"])) == (5., 6.)
