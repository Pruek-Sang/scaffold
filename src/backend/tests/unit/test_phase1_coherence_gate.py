"""Unit verification suite for Phase 1 2D/3D/Civil/MEP coherence fixes (P-01..P-13)."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, box

from app.services.brief_materialization import _plan_brief_stairs, _stair_reservations
from app.services.calculators.civil_v2.framing_load_path import build_multi_storey_framing_and_load_path
from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile
from app.services.calculators.layout_engine import RoomLayout
from app.services.calculators.opening_layout import (
    CASED_OPENING_RULE,
    CASED_OPENING_SUBTYPE,
    derive_preliminary_openings,
    evaluate_derived_circulation,
)
from app.services.calculators.orchestrator import HouseCalculationResult, _calc_electrical
from app.services.calculators.floor_plate_source import derive_floor_plate_sources
from app.services.calculators.preliminary_ceiling_catalog import resolve_preliminary_ceiling_finishes
from app.services.calculators.residential_site_program import select_site_room_program
from app.services.calculators.roof_geometry import (
    ROOF_OVERHANG_SETBACK_GAP,
    check_roof_overhang_setback,
    solve_rectangular_roof,
)
from app.services.calculators.room_program import build_residential_room_program
from app.services.calculators.vehicle_opening_source import validate_cased_opening_sources
from app.services.electrical_placement_model import build_electrical_placement_model
from app.services.generators.arch_furniture_layout import build_room_furniture_layout


def test_cpsat_enclosed_two_storey_all_lot_widths_and_repeatability() -> None:
    """P-01/P-03/BQ-1/BQ-4/BQ-7: flush 2-storey envelopes across T1, T3, T4, and wide open-side carport."""
    cases = [
        ("T1", (10.85, 16.85), 0, False, "wet_core_left", None, True),
        ("T3", (5.85, 16.85), 1, False, "wet_core_left", None, True),
        ("T4", (7.85, 16.85), 1, False, "wet_core_left", None, True),
        ("T4_left", (7.85, 16.85), 1, True, "wet_core_left", None, True),
        ("T_wide", (11.50, 16.85), 1, False, "wet_core_left", None, False),
    ]
    for label, bounds, cars, exp_wet, var, pmode, expect_identical_footprint in cases:
        runs = []
        for _ in range(3):
            prog = build_residential_room_program(
                floor_count=2, bedroom_count=3, bathroom_count=2, car_count=cars
            )
            sp = _plan_brief_stairs({}, 2, 3.0)
            res_map = {1: _stair_reservations(sp, 1), 2: _stair_reservations(sp, 2)}
            sel = select_site_room_program(
                prog,
                bounds=bounds,
                reservations=res_map,
                variant=var,
                stair_plans=sp,
                stair_world_origin_m=(0.0, 0.0),
                movable_stairs=True,
                allow_stair_reversal=True,
                target_house_area_m2=120.0,
                explicit_wet_core=exp_wet,
                prefer_enclosed_two_storey=True,
                parking_integration=pmode,
            )
            assert sel.enclosed_storeys is True, f"{label} fell back to non-enclosed"
            assert sel.stair_rotation_deg in (0, 180)
            f1, f2 = sel.layouts
            if expect_identical_footprint:
                assert abs(f1.total_width - f2.total_width) < 1e-6, label
                assert abs(f1.total_length - f2.total_length) < 1e-6, label
            else:
                assert f1.total_width > f2.total_width + 2.5, label
            # Verify all bedrooms >= 2.50 m width (Thai Min. Reg. 55)
            for rm in f2.rooms:
                if rm.room_type == "bedroom":
                    assert min(rm.width, rm.length) >= 2.50 - 1e-6, (label, rm.name, rm.width, rm.length)
            runs.append([(fl.total_width, fl.total_length, [(r.name, r.x, r.y, r.width, r.length) for r in fl.rooms]) for fl in sel.layouts])
        assert runs[0] == runs[1] == runs[2], f"{label} non-deterministic across 3 runs"


@pytest.mark.parametrize(("side", "clause"), [("left", "บันไดฝั่งซ้าย"), ("right", "stairs on the right")])
def test_requested_stair_side_changes_the_stair_and_both_floor_reservations(side: str, clause: str) -> None:
    from src.ai.rag.brief_contract import map_brief_text

    intent = map_brief_text(f"บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ\n{clause}")
    assert intent.mapping["program"]["stair_side"] == side
    assert intent.mapping["program"]["layout_variant"] is None
    assert intent.source_status["program.stair_side"] == "verified"

    program = build_residential_room_program(
        floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1,
    )
    plans = _plan_brief_stairs({}, 2, 3.0)
    selected = select_site_room_program(
        program, bounds=(11.5, 16.85),
        reservations={number: _stair_reservations(plans, number) for number in (1, 2)},
        variant="wet_core_left", stair_plans=plans, movable_stairs=True, allow_stair_reversal=True,
        target_house_area_m2=120.0, parking_integration="external", parking_side="left",
        stair_side=intent.mapping["program"]["stair_side"],
    )
    assert selected.enclosed_storeys and selected.stair_origin_m is not None
    for floor in selected.layouts:
        (shaft,) = floor.reservations
        house_rooms = [room for room in floor.rooms if room.room_type != "parking"]
        house_min = min(shaft.x, *(room.x for room in house_rooms))
        house_max = max(shaft.x + shaft.width, *(room.x + room.width for room in house_rooms))
        assert 2 * shaft.x + shaft.width != pytest.approx(house_min + house_max)
        assert (2 * shaft.x + shaft.width < house_min + house_max) == (side == "left")
    carport = next(room for room in selected.layouts[0].rooms if room.room_type == "parking")
    assert carport.x + carport.width <= min(room.x for room in selected.layouts[1].rooms) + 1e-7


def test_open_kitchen_connects_to_the_dining_room_before_a_longer_utility_edge() -> None:
    from src.ai.rag.brief_contract import map_brief_text

    floor_id = uuid.uuid4()
    dining = RoomLayout(uuid.uuid4(), "Dining", 4.595, 6.475, 4.68, 4.24, 19.8432, "dining_room", floor_id)
    kitchen = RoomLayout(uuid.uuid4(), "Kitchen", 2.075, 10.715, 3.75, 2.4, 9.0, "kitchen", floor_id)
    utility = RoomLayout(uuid.uuid4(), "Utility", 5.825, 10.715, 1.65, 2.4, 3.96, "utility", floor_id)
    request = map_brief_text("บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ครัวเปิดโล่ง")
    mode = request.mapping["program"]["public_zone_partition_mode"]
    for rooms in ([dining, kitchen, utility], [utility, kitchen, dining]):
        ops = derive_preliminary_openings(rooms, public_zone_partition_mode=mode)
        cased = [o for o in ops if o.opening_subtype == CASED_OPENING_SUBTYPE]
        assert len(cased) == 1
        assert {cased[0].room_id, cased[0].connects_to_room_id} == {dining.room_id, kitchen.room_id}
        assert 1.0 <= cased[0].width_m <= 1.03
        assert len([o for o in ops if o.connects_to_room_id is not None]) == 2
        assert evaluate_derived_circulation(rooms, ops).status == "complete"


def test_cased_opening_bq3_modes_and_validator() -> None:
    """P-04/BQ-3: Living<->Dining open cased_opening, Kitchen closed by default, full open when requested."""
    fl_id = uuid.uuid4()
    liv = RoomLayout(uuid.uuid4(), "Living", 0.0, 0.0, 4.0, 4.0, 16.0, "living_room", fl_id)
    din = RoomLayout(uuid.uuid4(), "Dining", 0.0, 4.0, 4.0, 4.0, 16.0, "dining_room", fl_id)
    kit = RoomLayout(uuid.uuid4(), "Kitchen", 0.0, 8.0, 4.0, 3.0, 12.0, "kitchen", fl_id)
    rooms = [liv, din, kit]

    ops_default = derive_preliminary_openings(
        rooms, public_zone_partition_mode="living_dining_open_kitchen_closed"
    )
    assert evaluate_derived_circulation(rooms, ops_default).status == "complete"
    cased_default = [o for o in ops_default if o.opening_subtype == CASED_OPENING_SUBTYPE]
    assert len(cased_default) == 1
    assert cased_default[0].opening_type == "opening"
    assert {cased_default[0].room_id, cased_default[0].connects_to_room_id} == {liv.room_id, din.room_id}

    # Exercise the actual Thai Brief choice, including its persisted mode name.
    from src.ai.rag.brief_contract import map_brief_text

    selected = map_brief_text("บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ปิดครัวไทย")
    mode = selected.mapping["program"]["public_zone_partition_mode"]
    ops_closed = derive_preliminary_openings(rooms, public_zone_partition_mode=mode)
    pairs = {
        frozenset((o.room_id, o.connects_to_room_id)): o.opening_type
        for o in ops_closed if o.connects_to_room_id is not None
    }
    assert pairs[frozenset((liv.room_id, din.room_id))] == "opening"
    assert pairs[frozenset((din.room_id, kit.room_id))] == "door"

    ops_full = derive_preliminary_openings(rooms, public_zone_partition_mode="full_open_plan")
    cased_full = [o for o in ops_full if o.opening_subtype == CASED_OPENING_SUBTYPE]
    assert len(cased_full) == 2

    # Verify validate_cased_opening_sources authenticates a valid cased_opening
    op = cased_default[0]
    w_id = str(uuid.uuid4())
    op_id = str(uuid.uuid4())
    floor_dict = {
        "floor_id": str(fl_id),
        "floor_number": 1,
        "rooms": [
            {"id": str(liv.room_id), "room_type": "living_room", "floor_id": str(fl_id)},
            {"id": str(din.room_id), "room_type": "dining_room", "floor_id": str(fl_id)},
        ],
        "wall_segments": [
            {
                "id": w_id,
                "room_id": str(op.room_id),
                "floor_id": str(fl_id),
                "start_x_mm": 0.0,
                "start_y_mm": 4000.0,
                "end_x_mm": 4000.0,
                "end_y_mm": 4000.0,
                "height_mm": 2800.0,
            }
        ],
        "openings": [
            {
                "id": op_id,
                "floor_id": str(fl_id),
                "room_id": str(op.room_id),
                "host_wall_segment_id": w_id,
                "connects_to_room_id": str(op.connects_to_room_id),
                "opening_type": "opening",
                "opening_subtype": CASED_OPENING_SUBTYPE,
                "width_mm": op.width_m * 1000.0,
                "height_mm": op.height_m * 1000.0,
                "sill_height_mm": 0.0,
                "position_along_wall_mm": op.position_along_wall_m * 1000.0,
                "swing_side": None,
                "swing_direction": None,
                "catalog_ref": None,
                "properties": {
                    "source_rule": CASED_OPENING_RULE,
                    "source_status": "derived_preliminary",
                },
            }
        ],
    }
    assert op_id in validate_cased_opening_sources([floor_dict])


def test_electrical_1p_to_3p_auto_upgrade_and_explicit_lock() -> None:
    """BQ-6/P-11: auto-upgrades 1P -> 3P with balanced phases when demand > 80 A, respects explicit 1P lock."""
    rooms = [
        {"id": f"r{i}", "name": f"Bed {i}", "room_type": "bedroom", "area_sqm": 16.0, "floor_number": 2}
        for i in range(1, 7)
    ]
    hvac_payload = {
        "total_btu": 108000,
        "ac_rooms": [
            {
                "room_id": f"r{i}",
                "room_name": f"Bed {i}",
                "room_type": "bedroom",
                "selected_btu": 18000,
                "circuit_load": {"power_w": 2400},
                "floor_number": 2,
            }
            for i in range(1, 7)
        ],
    }
    pass1 = HouseCalculationResult()
    pass1.architecture = {"rooms": rooms, "total_area_sqm": 96.0}
    pass1.hvac = hvac_payload
    pass1.sanitary = {"pump_power_w": 750}
    heavy_spec = {
        "program": {"floor_count": 2},
        "has_ev": True,
        "ev": {"power_kw": 7.4},
        "electrical": {
            "phases": {"value": 1, "source": "system_default"},
            "auto_upgrade_three_phase": {"value": True, "threshold_a": 80.0},
        },
    }
    res_auto = _calc_electrical(heavy_spec, pass1)
    assert res_auto["phase_count"] == 3
    assert isinstance(res_auto.get("phase_upgrade_basis"), str) and "1p" in res_auto["phase_upgrade_basis"].lower()

    # Explicit user 1P lock must NOT auto-upgrade
    locked_spec = {
        "program": {"floor_count": 2},
        "has_ev": True,
        "ev": {"power_kw": 7.4},
        "electrical": {
            "phases": {"value": 1, "source": "user"},
            "auto_upgrade_three_phase": {"value": True, "threshold_a": 80.0},
        },
    }
    res_locked = _calc_electrical(locked_spec, pass1)
    assert res_locked["phase_count"] == 1
    assert not res_locked.get("phase_upgrade_basis")


def test_civil_v2_zero_floating_columns_and_zero_beam_cutting_stair() -> None:
    """P-02/P-08: Floor 2 beams never cut interior stair void, Floor 2 columns stop over attached F1 carport."""
    f1_id = str(uuid.uuid4())
    f2_id = str(uuid.uuid4())
    # Main 2-storey house [0..8, 0..10] + attached F1-only carport [8..11, 0..5.5] + stair [0..2.2, 3.4..7.48]
    r_liv = str(uuid.uuid4())
    r_park = str(uuid.uuid4())
    r_bed = str(uuid.uuid4())

    def _verts(rid: str, fid: str, x0: float, y0: float, x1: float, y1: float) -> list[dict]:
        return [
            {"room_id": rid, "floor_id": fid, "vertex_order": 1, "x_m": x0, "y_m": y0},
            {"room_id": rid, "floor_id": fid, "vertex_order": 2, "x_m": x1, "y_m": y0},
            {"room_id": rid, "floor_id": fid, "vertex_order": 3, "x_m": x1, "y_m": y1},
            {"room_id": rid, "floor_id": fid, "vertex_order": 4, "x_m": x0, "y_m": y1},
        ]

    arch = {
        "project_id": str(uuid.uuid4()),
        "spec_id": str(uuid.uuid4()),
        "design_run_id": str(uuid.uuid4()),
        "floors": [
            {"id": f1_id, "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.12},
            {"id": f2_id, "floor_number": 2, "level_z_m": 3.0, "slab_thickness_m": 0.12},
        ],
        "rooms": [
            {"id": r_liv, "floor_id": f1_id, "room_code": "LIV-01", "room_type": "living_room", "area_sqm": 80.0},
            {"id": r_park, "floor_id": f1_id, "room_code": "PARK-01", "room_type": "parking", "area_sqm": 16.5},
            {"id": r_bed, "floor_id": f2_id, "room_code": "BED-01", "room_type": "bedroom", "area_sqm": 80.0},
        ],
        "boundaries": (
            _verts(r_liv, f1_id, 0.0, 0.0, 8.0, 10.0)
            + _verts(r_park, f1_id, 8.0, 0.0, 11.0, 5.5)
            + _verts(r_bed, f2_id, 0.0, 0.0, 8.0, 10.0)
        ),
        "walls": [],
        "ancillary_geometry": {
            "stair_shafts": [
                {
                    "id": str(uuid.uuid4()),
                    "x_m": 0.0,
                    "y_m": 3.4,
                    "width_m": 2.2,
                    "length_m": 4.08,
                    "bottom_floor_number": 1,
                    "top_floor_number": 2,
                }
            ]
        },
    }
    equip = {
        "water_tank": {"effective_service_kn": 0.0, "transfers_to_building_footings": False},
        "solar": {"service_dead_kn": 0.0},
        "hvac": {"units": []},
    }
    framing = build_multi_storey_framing_and_load_path(
        architecture_geometry=arch,
        profile=resolve_civil_v2_profile({}),
        equipment_loads=equip,
        roof_total_dead_kn=45.0,
        roof_total_live_kn=15.0,
    )
    assert framing["equilibrium"]["balanced"] is True
    assert framing["equilibrium"]["dead_error_kn"] <= 1e-6
    assert framing["equilibrium"]["live_error_kn"] <= 1e-6

    # Zero Floor 2 columns over attached F1 carport (x > 8.25)
    f2_cols = [c for c in framing["columns"] if c["floor_number"] == 2]
    assert all(c["x_m"] <= 8.25 for c in f2_cols)

    # Zero Floor 1 floating columns in empty corner [8..11, 5.5..10]
    f1_cols = [c for c in framing["columns"] if c["floor_number"] == 1]
    assert not any(c["x_m"] > 8.25 and c["y_m"] > 5.75 for c in f1_cols)

    # Zero Floor 2 beams cutting stair interior [0..2.2, 3.4..7.48]
    stair_inner = box(0.0, 3.4, 2.2, 7.48).buffer(-0.08)
    for b in framing["beams"]:
        if b["floor_number"] == 2:
            bline = LineString([(b["start_x_m"], b["start_y_m"]), (b["end_x_m"], b["end_y_m"])])
            assert not bline.intersects(stair_inner), f"Beam {b['beam_code']} cuts Floor 2 stair void!"


def test_mep_wall_hosting_ac_and_switch_via_wall_span_ledger() -> None:
    """P-10: AC and Switch mount onto real solid wall spans and emit review issue when blocked."""
    rid = str(uuid.uuid4())
    w_solid = str(uuid.uuid4())
    w_door = str(uuid.uuid4())
    rooms = [
        {
            "id": rid,
            "name": "Bedroom 1",
            "room_type": "bedroom",
            "x_m": 0.0,
            "y_m": 0.0,
            "width": 3.5,
            "length": 4.0,
        }
    ]
    walls = [
        {"id": w_door, "room_id": rid, "segment_order": 1, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 3.5, "end_y_m": 0.0, "is_exterior": False},
        {"id": w_solid, "room_id": rid, "segment_order": 2, "start_x_m": 3.5, "start_y_m": 0.0, "end_x_m": 3.5, "end_y_m": 4.0, "is_exterior": False},
    ]
    openings = [
        {"wall_segment_id": w_door, "opening_type": "door", "position_along_wall_m": 0.3, "width_m": 0.9},
    ]
    circuits = [
        {"circuit_id": "L1", "type": "lighting", "room_ids": [rid], "quantity": 1},
        {"circuit_id": "AC1", "type": "air_conditioner", "room_ids": [rid], "quantity": 1},
    ]
    model = build_electrical_placement_model(
        design_run_id=uuid.uuid4(),
        circuits=circuits,
        rooms=rooms,
        source_model_hash="hash123",
        walls=walls,
        openings=openings,
    )
    ac_item = next(p for p in model.placements if p.device_type == "air_conditioner")
    sw_item = next(p for p in model.placements if p.device_type == "switch")
    assert ac_item.properties["host_wall_status"] == "derived_preliminary_host"
    assert ac_item.properties["host_wall_segment_id"] == w_solid
    assert sw_item.properties["host_wall_status"] == "derived_preliminary_host"
    assert sw_item.properties["host_wall_segment_id"] == w_door
    assert not any("AC_NO_CLEAR_WALL_SPAN_NEEDS_REVIEW" in i for i in model.issues)


def test_furniture_clears_cased_opening_and_roof_setback_check() -> None:
    """P-05 & P-13: Living TV console skips blocking cased_opening; roof overhang detects parcel trespass."""
    # cased_opening centered along top wall y=4.0 of Living [0..4, 0..4]
    passage = box(0.8, 3.2, 3.2, 4.8)
    pieces = build_room_furniture_layout(
        room_id="liv-1",
        room_type="living_room",
        x_m=0.0,
        y_m=0.0,
        width_m=4.0,
        depth_m=4.0,
        passage_clearances_m=[passage],
    )
    assert not any(p.category == "tv_console" for p in pieces)

    # Roof overhang setback check
    solved = solve_rectangular_roof(
        footprint_mm=[(0.0, 0.0), (6000.0, 0.0), (6000.0, 8000.0), (0.0, 8000.0)],
        roof_type="gable_roof",
        slope_deg=25.0,
        eave_elevation_mm=6000.0,
        overhang_mm=500.0,
        slope_direction_deg=90.0,
    )
    bad = check_roof_overhang_setback(solved, (0.0, 0.0, 6.2, 8.2))
    assert bad["passed"] is False
    assert ROOF_OVERHANG_SETBACK_GAP in bad["gaps"]
    good = check_roof_overhang_setback(solved, (-1.0, -1.0, 7.0, 9.0))
    assert good["passed"] is True
    assert good["gaps"] == []


def test_ceiling_under_beam_clearance_honesty() -> None:
    """P-09: Integrated carport ceiling lowers cleanly below Floor 2 beam soffit with honest clear height."""
    f1_id, f2_id = str(uuid.uuid4()), str(uuid.uuid4())
    rm_id, rm2_id = str(uuid.uuid4()), str(uuid.uuid4())
    spec_id, proj_id, run_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    raw_geom = {
        "project_id": proj_id,
        "spec_id": spec_id,
        "design_run_id": run_id,
        "floors": [
            {"id": f1_id, "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.12},
            {"id": f2_id, "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "floor_number": 2, "level_z_m": 3.0, "slab_thickness_m": 0.12},
        ],
        "rooms": [
            {"id": rm_id, "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "floor_id": f1_id, "room_type": "parking", "area_sqm": 16.5, "status": "preliminary"},
            {"id": rm2_id, "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "floor_id": f2_id, "room_type": "bedroom", "area_sqm": 16.5, "status": "preliminary"},
        ],
        "boundaries": [
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm_id, "floor_id": f1_id, "vertex_order": 1, "x_m": 0.0, "y_m": 0.0},
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm_id, "floor_id": f1_id, "vertex_order": 2, "x_m": 3.0, "y_m": 0.0},
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm_id, "floor_id": f1_id, "vertex_order": 3, "x_m": 3.0, "y_m": 5.5},
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm_id, "floor_id": f1_id, "vertex_order": 4, "x_m": 0.0, "y_m": 5.5},
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm2_id, "floor_id": f2_id, "vertex_order": 1, "x_m": 0.0, "y_m": 0.0},
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm2_id, "floor_id": f2_id, "vertex_order": 2, "x_m": 3.0, "y_m": 0.0},
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm2_id, "floor_id": f2_id, "vertex_order": 3, "x_m": 3.0, "y_m": 5.5},
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm2_id, "floor_id": f2_id, "vertex_order": 4, "x_m": 0.0, "y_m": 5.5},
        ],
        "walls": [
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm_id, "floor_id": f1_id, "segment_order": 1, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 3.0, "end_y_m": 0.0, "thickness_m": 0.15, "height_m": 3.0},
            {"id": str(uuid.uuid4()), "project_id": proj_id, "source_spec_id": spec_id, "design_run_id": run_id, "room_id": rm2_id, "floor_id": f2_id, "segment_order": 1, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 3.0, "end_y_m": 0.0, "thickness_m": 0.15, "height_m": 3.0},
        ],
        "openings": [],
        "ancillary_geometry": {"roof_planes": [], "roof_plane_boundary_vertices": [], "stair_shafts": []},
    }
    plates = {p["floor_id"]: p for p in derive_floor_plate_sources(raw_geom)}
    geom = {
        **raw_geom,
        "floors": [
            {**raw_geom["floors"][0], "floor_plate_source": plates[f1_id]},
            {**raw_geom["floors"][1], "floor_plate_source": plates[f2_id]},
        ],
        "civil_v2": {
            "beams": [
                {
                    "floor_number": 2,
                    "start_x_m": 0.0,
                    "start_y_m": 0.0,
                    "end_x_m": 3.0,
                    "end_y_m": 0.0,
                    "top_z_m": 3.0,
                    "width_m": 0.20,
                    "depth_m": 0.45,
                }
            ]
        },
    }
    cat = [
        SimpleNamespace(
            id=uuid.uuid4(),
            code="CLG-FIBRECEMENT-VENTED-4",
            data={
                "environment": "exterior_sheltered",
                "source_status": "PROVISIONAL",
                "source_url": "https://example.local",
                "source_section": "S1",
                "board_thickness_mm": 4,
            },
        )
    ]
    results, params = resolve_preliminary_ceiling_finishes(
        geom, {"ceiling_targets_m": {"parking": 2.70}}, cat
    )
    assert len(results) == 1
    # Beam soffit is at 3.00 - 0.45 = 2.55 m; ceiling must sit below 2.55 m (zero clash!)
    assert results[0]["height_above_floor_mm"] <= 2550.0 - 4.0
    assert params[0]["actual_min_clear_under_beam_m"] == 2.55
    assert params[0]["target_met"] is False


def test_roof_backed_ceiling_measures_clearance_over_room() -> None:
    spec_id, floor_id, room_id, roof_id = (str(uuid.uuid4()) for _ in range(4))
    footprint = [(0., 0.), (6000., 0.), (6000., 6000.), (0., 6000.)]
    room_outline_m = [(1., 2.), (4., 2.), (4., 4.), (1., 4.)]
    catalog = [
        SimpleNamespace(
            id=uuid.uuid4(),
            code="CLG-KNAUF-CONCEALED-STD-9",
            data={
                "environment": "interior_dry",
                "source_status": "PROVISIONAL",
                "source_url": "https://example.local",
                "source_section": "S1",
                "board_thickness_mm": 9,
            },
        )
    ]

    def geometry_at(eave_mm: float) -> dict:
        roof = solve_rectangular_roof(
            footprint_mm=footprint, roof_type="mono_pitch", slope_deg=15.0,
            eave_elevation_mm=eave_mm, overhang_mm=0.0,
        )
        return {
            "spec_id": spec_id,
            "floors": [{"id": floor_id, "floor_number": 1, "level_z_m": 0.0}],
            "rooms": [{"id": room_id, "floor_id": floor_id, "room_type": "bedroom", "status": "preliminary"}],
            "boundaries": [
                {"room_id": room_id, "vertex_order": order, "x_m": x, "y_m": y}
                for order, (x, y) in enumerate(room_outline_m, start=1)
            ],
            "walls": [{"room_id": room_id, "height_m": 2.9}],
            "openings": [],
            "ancillary_geometry": {
                "roof_planes": [{"id": roof_id, "properties": {"solved_geometry": roof}}],
                "roof_plane_boundary_vertices": [
                    {"roof_plane_id": roof_id, "vertex_order": order, "x_m": x / 1000,
                     "y_m": y / 1000, "z_m": z / 1000}
                    for order, (x, y, z) in enumerate(roof["boundary_mm"], start=1)
                ],
            },
        }

    intent = {"ceiling_targets_m": {"bedroom": 2.70}}
    results, params = resolve_preliminary_ceiling_finishes(geometry_at(2500.), intent, catalog)
    finish, = results
    parameter, = params
    assert finish["height_above_floor_mm"] == 2700.
    assert parameter["target_met"] is True
    assert parameter["overhead_sources"][0]["minimum_underside_mm"] > 2700 + 9 + 100

    # A low roof over the actual room must still reject the proposed ceiling.
    assert resolve_preliminary_ceiling_finishes(geometry_at(1800.), intent, catalog) == ([], [])
