"""Actual source dimensions and public landing contact without invented land."""
from copy import deepcopy

import pytest
from shapely.geometry import Polygon, box

from app.services import brief_materialization as materialization
from app.services.calculators import residential_site_program as programs
from app.services.calculators.room_program import build_residential_room_program
from app.services.calculators.opening_layout import PRIVATE_TRANSIT_TYPES
from tests.helpers.report_stair_approach import measure_landing_contact


@pytest.mark.parametrize("variant", ["area_rows", "wet_core_left", "wet_core_right"])
@pytest.mark.parametrize("floor_count", [2, 3])
def test_sketch_keeps_original_dimensions_and_real_landing_contact(variant, floor_count):
    source = build_residential_room_program(floor_count=floor_count, bedroom_count=3, bathroom_count=2, car_count=1)
    stairs = materialization._plan_brief_stairs({}, floor_count, 3.)
    reservations = {n: materialization._stair_reservations(stairs, n) for n in range(1, floor_count+1)}
    before = deepcopy((source, stairs, reservations))
    selected = programs.select_sketch_room_program(source, reservations=reservations, variant=variant,
        stair_plans=stairs, movable_stairs=True, allow_stair_reversal=True)
    assert (source, stairs, reservations) == before
    assert selected.program == source and selected.profile_id == "residential_preliminary"
    assert "sketch" in selected.reason and "not" in selected.reason and "site" in selected.reason
    actual_stairs = materialization._plan_brief_stairs({}, floor_count, 3.,
        default_origin_m=selected.stair_origin_m, default_rotation_deg=selected.stair_rotation_deg)
    for layout, definitions in zip(selected.layouts, source, strict=True):
        by_name = {row["name"]: row for row in definitions}
        public = {}
        for room in layout.rooms:
            expected = by_name[room.name]
            assert (room.width, room.length, room.area_m2) == (
                expected["width_m"], expected["length_m"], expected["width_m"]*expected["length_m"])
            if room.room_type not in PRIVATE_TRANSIT_TYPES:
                public[str(room.room_id)] = box(room.x*1000, room.y*1000,
                    (room.x+room.width)*1000, (room.y+room.length)*1000)
        served = 0
        for stair in actual_stairs:
            if layout.floor_number not in (stair["bottom_floor_number"], stair["top_floor_number"]):
                continue
            geometry = stair["geometry"]
            landing, = [row for row in geometry["landings"] if row["role"] == "floor_access"
                and row["level_mm"] == (layout.floor_number-1)*3000]
            measured = measure_landing_contact(Polygon([p[:2] for p in landing["vertices_mm"]]),
                public, geometry["profile"]["clear_width_mm"])
            assert measured["has_necessary_surface_contact"], measured
            served += 1
        assert served == (2 if 1 < layout.floor_number < floor_count else 1)
    repeat = programs.select_sketch_room_program(source, reservations=reservations, variant=variant,
        stair_plans=stairs, movable_stairs=True, allow_stair_reversal=True)
    assert repeat == selected
