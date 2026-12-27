"""Independent hand-calculation and real-house benchmarks for Civil Level 2 (`calculators/civil_v2/`)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from app.services.calculators.civil_v2 import (
    CIVIL_METHOD_VERSION_V2,
    build_load_combinations_v2,
    check_cz_purlin_dsm_and_ec3,
    check_two_way_punching_shear,
    design_combined_footing_aci318,
    design_isolated_footing_aci318,
    design_pile_cap_aci318,
    evaluate_member_combinations,
    resolve_civil_v2_profile,
    resolve_equipment_loads,
    resolve_room_occupancy_load,
    run_civil_v2_pipeline,
)


def test_steel_beam_deflection_checks_unrounded_mm_with_distinct_load_units() -> None:
    from calculate.civil.steel_beam import SteelBeamDesign

    steel = SteelBeamDesign()
    # Independent metre basis: E = 200e9 Pa, I = 4e-5 m4, span = 6 m.
    uniform = steel.check_deflection(w=10, L=6000, Ix=40e6)
    assert uniform["delta"] == 21.09
    assert uniform["delta_over_L"] == pytest.approx(0.02109375 / 6, abs=5.1e-9)
    assert uniform["delta_allowable"] == 16.67
    assert uniform["is_adequate"] is False
    point = steel.check_deflection(w=10, L=6000, Ix=40e6, P=20)
    assert point["delta"] == 11.25
    assert point["is_adequate"] is True
    assert steel.check_deflection(w=10, L=6000, Ix=40e6, P=0)["delta"] == 0
    # Exactly 4 mm and just over 4 mm both display as 4.00.
    for load, adequate in ((12.0, True), (12.001, False)):
        result = steel.check_deflection(w=load, L=4000, Ix=50e6, limit_ratio=1000)
        assert result["delta"] == result["delta_allowable"] == 4.0
        assert result["is_adequate"] is adequate


@pytest.mark.parametrize("invalid", [
    {"w": -1}, {"w": float("nan")}, {"L": 0}, {"Ix": -1},
    {"limit_ratio": 0}, {"P": float("inf")}, {"P": -1},
])
def test_steel_deflection_rejects_invalid_inputs(invalid: dict[str, float]) -> None:
    from calculate.civil.steel_beam import SteelBeamDesign

    with pytest.raises(ValueError):
        SteelBeamDesign().check_deflection(**({"w": 10, "L": 6000, "Ix": 40e6} | invalid))


@pytest.mark.parametrize(("height", "cover", "diameter", "centres"), [
    (400, 50, 20, [331, 331, 286]),
    (350, 50, 20, [281, 281, 236]),
    (600, 40, 25, [538.5, 538.5, 488.5]),
    (400, 50, 20, [331, 331]),
    (400, 50, 20, [331, 331, 286, 286]),
    (400, 50, 20, [331, 331, 286, 286, 241, 241]),
])
def test_beam_depth_is_the_centroid_of_individual_bar_areas(
    height: int, cover: int, diameter: int, centres: list[float],
) -> None:
    from app.services.calculators.civil_v2.rc_slab_and_beam import bottom_bar_layout

    depth, layers = bottom_bar_layout(height, cover, 9, diameter, len(centres))
    assert [layer["depth_from_top_mm"] for layer in layers for _ in range(layer["count"])] == centres
    areas = [math.pi * (diameter / 2) ** 2 for _ in centres]
    assert depth == pytest.approx(sum(a * z for a, z in zip(areas, centres, strict=True)) / sum(areas))


def test_new_beam_uses_same_bottom_rows_for_strength_and_section_readback() -> None:
    from app.services.calculators.civil_v2.rc_slab_and_beam import design_rc_beam, rc_section_data

    profile = resolve_civil_v2_profile({})
    beam = design_rc_beam({
        "id": "b", "beam_code": "GB-01", "floor_number": 1, "clear_length_m": 4,
        "width_m": 0.20, "depth_m": 0.35, "tributary_slab_dead_kn": 33.28,
        "wall_dead_kn": 0, "tributary_slab_live_kn": 0,
    }, profile)
    assert beam["passed"] and beam["main_bar_diameter_mm"] == 12
    assert beam["mu_knm"] == 28
    assert beam["bottom_bar_layers"] == [
        {"count": 2, "diameter_mm": 12, "depth_from_top_mm": 285},
        {"count": 1, "diameter_mm": 12, "depth_from_top_mm": 248},
    ]
    d = (285 + 285 + 248) / 3
    assert beam["effective_depth_mm"] == round(d, 1)
    area = 3 * math.pi * 6**2
    block = area * 390 / (0.85 * 23.536 * 200)
    assert beam["phi_mn_knm"] == round(0.90 * area * 390 * (d - block / 2) / 1e6, 3)
    vc = 0.17 * math.sqrt(23.536) * 200 * d
    vs = 2 * math.pi * 4.5**2 * 235 * d / 125
    assert beam["stirrup_pitch_mm"] == 125
    assert beam["phi_vn_kn"] == round(0.75 * (vc + vs) / 1000, 3)
    covers = profile["covers_mm"]
    assert rc_section_data(beam, covers)["bot"] == 3
    altered = json.loads(json.dumps(beam))
    altered["bottom_bar_layers"][0]["count"] = 1
    with pytest.raises(ValueError, match="bottom bar layout"):
        rc_section_data(altered, covers)
    # No layout was frozen on the historical record. Read it without rewriting d.
    old = dict(beam, effective_depth_mm=266.5)
    del old["bottom_bar_layers"]
    assert rc_section_data(old, covers)["bot"] == 3
    assert old["effective_depth_mm"] == 266.5 and "bottom_bar_layers" not in old


def _synthetic_two_storey_house() -> dict[str, Any]:
    """Deterministic 2-storey house geometry matching East dimensions (7.7 m x 14.5 m)."""
    import uuid

    pid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-test-project"))
    sid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-test-spec"))
    rid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-test-run"))
    f1_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-f1"))
    f2_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-f2"))

    def _rect_room(
        code: str, rtype: str, fl_id: str, x1: float, y1: float, x2: float, y2: float
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        rm_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-rm:{code}"))
        room = {
            "id": rm_id,
            "project_id": pid,
            "floor_id": fl_id,
            "room_code": code,
            "name": code,
            "room_type": rtype,
            "area_sqm": round((x2 - x1) * (y2 - y1), 4),
            "width_m": round(x2 - x1, 4),
            "length_m": round(y2 - y1, 4),
        }
        pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        bnds = [
            {
                "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-bnd:{code}:{i}")),
                "room_id": rm_id,
                "floor_id": fl_id,
                "vertex_order": i,
                "x_m": px,
                "y_m": py,
            }
            for i, (px, py) in enumerate(pts)
        ]
        return room, bnds

    room_defs = [
        # Floor 1 (x in [2.0, 9.7], y in [3.0, 17.5])
        ("PARK-01", "parking", f1_id, 2.0, 3.0, 5.0, 8.5),  # 3.0 x 5.5 = 16.50 m² exact!
        ("LIV-01", "living_room", f1_id, 5.0, 3.0, 9.7, 8.5),
        ("DIN-01", "dining_room", f1_id, 5.0, 8.5, 9.7, 13.0),
        ("KIT-01", "kitchen", f1_id, 2.0, 13.0, 6.0, 17.5),
        ("BATH-01", "bathroom", f1_id, 6.0, 13.0, 9.7, 17.5),
        # Floor 2
        ("BED-01", "bedroom", f2_id, 2.0, 3.0, 5.8, 8.5),
        ("BED-02", "bedroom", f2_id, 5.8, 3.0, 9.7, 8.5),
        ("HALL-02", "hallway", f2_id, 4.2, 8.5, 9.7, 13.0),
        ("BED-03", "bedroom", f2_id, 2.0, 13.0, 6.0, 17.5),
        ("BATH-02", "bathroom", f2_id, 6.0, 13.0, 9.7, 17.5),
    ]
    rooms: list[dict[str, Any]] = []
    boundaries: list[dict[str, Any]] = []
    walls: list[dict[str, Any]] = []
    for code, rtype, fl_id, x1, y1, x2, y2 in room_defs:
        rm, bnds = _rect_room(code, rtype, fl_id, x1, y1, x2, y2)
        rooms.append(rm)
        boundaries.extend(bnds)

    # Perimeter walls on Floor 1 and Floor 2
    for fl_idx, fl_id in enumerate((f1_id, f2_id), start=1):
        for w_i, (ax, ay, bx, by) in enumerate(
            [
                (2.0, 3.0, 9.7, 3.0),
                (9.7, 3.0, 9.7, 17.5),
                (9.7, 17.5, 2.0, 17.5),
                (2.0, 17.5, 2.0, 3.0),
            ],
            start=1,
        ):
            walls.append(
                {
                    "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-w:F{fl_idx}:{w_i}")),
                    "floor_id": fl_id,
                    "start_x_m": ax,
                    "start_y_m": ay,
                    "end_x_m": bx,
                    "end_y_m": by,
                    "thickness_m": 0.15,
                    "height_m": 2.85,
                }
            )

    return {
        "project_id": pid,
        "spec_id": sid,
        "design_run_id": rid,
        "floors": [
            {"id": f1_id, "floor_number": 1, "name": "Ground Floor", "level_z_m": 0.0, "slab_thickness_m": 0.15},
            {"id": f2_id, "floor_number": 2, "name": "Floor 2", "level_z_m": 3.0, "slab_thickness_m": 0.15},
        ],
        "rooms": rooms,
        "boundaries": boundaries,
        "walls": walls,
        "ancillary_geometry": {
            "stair_shafts": [
                {
                    "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-stair")),
                    "floor_id": f1_id,
                    "x_m": 2.0,
                    "y_m": 8.5,
                    "width_m": 2.2,
                    "length_m": 4.5,
                }
            ]
        },
    }


def test_thai_2566_parking_exact_48_543_kn_and_load_path_split() -> None:
    """Ministerial Reg. B.E. 2566 Clause 11: 16.50 m² * 2.942 kN/m² = 48.543 kN exact."""
    sog = resolve_room_occupancy_load(
        room_id="r-park",
        room_code="PARK-01",
        room_type="parking",
        area_m2=16.50,
        floor_number=1,
        parking_slab_mode="slab_on_ground",
    )
    assert sog["live_load_kn_m2"] == pytest.approx(2.942, rel=0, abs=1e-9)
    assert sog["live_load_exact_kn"] == pytest.approx(48.543, rel=0, abs=1e-9)
    assert sog["support_path"] == "slab_on_ground"

    susp = resolve_room_occupancy_load(
        room_id="r-park",
        room_code="PARK-01",
        room_type="parking",
        area_m2=16.50,
        floor_number=1,
        parking_slab_mode="suspended",
    )
    assert susp["live_load_exact_kn"] == pytest.approx(48.543, rel=0, abs=1e-9)
    assert susp["support_path"] == "suspended_slab"
    assert sog["minimum_kgf_m2"] == 300
    for kind, selected, minimum, item in (
        ("hallway", 2.0, 200, "6(1)"), ("landing", 2.0, 200, "6(2)"), ("stair", 3.0, 200, "6(2)"),
        ("balcony", 2.5, 200, "6(2)"), ("roof", 0.5, 50, "7(5)"), ("canopy", 1.0, 100, "7(6)"),
        ("roof_flat", 2.0, 200, "7(7)"), ("terrace", 2.0, 200, "7(7)"),
    ):
        row = resolve_room_occupancy_load(room_id="r", room_code="R", room_type=kind, area_m2=10, floor_number=2)
        assert row["minimum_kgf_m2"] == minimum and row["live_load_exact_kn"] == pytest.approx(10 * selected)
        assert selected >= minimum * 9.80665 / 1000 and f"Clause 11, {item}" in row["clause_ref"]
    for kind in ("", "other", "corridor"):
        row = resolve_room_occupancy_load(room_id="r", room_code="R", room_type=kind, area_m2=10, floor_number=2)
        assert row["minimum_kgf_m2"] is None and "Verify" in row["clause_ref"]


def test_water_tank_empty_full_no_double_1_3_factor() -> None:
    eq = resolve_equipment_loads(water_tank_volume_l=1000.0, water_tank_empty_kn=0.5, water_tank_placement="ground_pad")
    wt = eq["water_tank"]
    assert wt["empty_service_kn"] == pytest.approx(0.5)
    assert wt["water_fluid_kn"] == pytest.approx(9.80665, rel=1e-6)
    assert wt["full_service_kn"] == pytest.approx(10.30665, rel=1e-6)
    assert wt["dynamic_factor"] == 1.0
    assert wt["effective_service_kn"] == pytest.approx(10.30665, rel=1e-6)
    assert wt["transfers_to_building_footings"] is False

    # Unjustified dynamic override must fail closed
    with pytest.raises(ValueError, match="dynamic_factor_reason"):
        resolve_equipment_loads(water_tank_volume_l=1000.0, dynamic_factor_override=1.3)


def test_thai_2566_combinations_uplift_reversal_and_seismic_sync() -> None:
    prof_default = resolve_civil_v2_profile({})
    combos_default = build_load_combinations_v2(profile=prof_default, wind_pressure_kn_m2=0.60)
    assert combos_default["seismic_status"] == "NEEDS_SITE_DATA"
    u5 = next(c for c in combos_default["combinations"] if c["id"] == "U5")
    assert u5["active"] is False

    # Uplift wind exceeding 0.9D must flag reversal; downward wind U3 = 1.05*10 + 1.275*5 + 1.6*4 = 23.275 > U1 = 22.5
    ev = evaluate_member_combinations(
        combinations_bundle=combos_default,
        dead_kn=10.0,
        live_kn=5.0,
        wind_down_kn=4.0,
        wind_uplift_kn=8.0,  # 0.9*10 - 1.6*8 = 9.0 - 12.8 = -3.8 kN uplift!
    )
    assert ev["governing_uls"]["combo_id"] == "U3"
    assert ev["governing_uls"]["p_kn"] == pytest.approx(1.05 * 10.0 + 1.275 * 5.0 + 1.6 * 4.0)
    assert ev["has_uplift_reversal"] is True
    assert ev["governing_uls_uplift"]["p_kn"] == pytest.approx(-3.8, abs=1e-6)

    # Gravity-only case: Thai Reg. 2566 Clause 7(1) U1 = 1.4D + 1.7L governs
    ev_grav = evaluate_member_combinations(
        combinations_bundle=combos_default,
        dead_kn=10.0,
        live_kn=5.0,
    )
    assert ev_grav["governing_uls"]["combo_id"] == "U1"
    assert ev_grav["governing_uls"]["p_kn"] == pytest.approx(22.5)

    # Explicit seismic province activates U5/U6
    prof_cm = resolve_civil_v2_profile({"seismic_province": "chiang_mai"})
    combos_cm = build_load_combinations_v2(profile=prof_cm, wind_pressure_kn_m2=0.60)
    assert combos_cm["seismic_status"] == "PRELIMINARY_PROVINCE_BASIS"
    assert next(c for c in combos_cm["combinations"] if c["id"] == "U5")["active"] is True


def test_aci318_punching_shear_interior_edge_corner_benchmark() -> None:
    # Hand calculation: c1=c2=300mm, d=300mm, fc'=24 MPa
    # Interior: b0 = 2*(600+600) = 2400mm, alpha_s=40, Vc = 0.33*sqrt(24)*2400*300/1000 = 1163.996 kN
    res_int = check_two_way_punching_shear(vu_kn=400.0, col_c1_mm=300.0, col_c2_mm=300.0, d_mm=300.0, fc_mpa=24.0, column_position="interior")
    expected_vc_int = 0.33 * math.sqrt(24.0) * 2400.0 * 300.0 / 1000.0
    assert res_int["b0_mm"] == pytest.approx(2400.0)
    assert res_int["vc_kn"] == pytest.approx(expected_vc_int, rel=1e-3)
    assert res_int["phi_vc_kn"] == pytest.approx(0.75 * expected_vc_int, rel=1e-3)
    assert res_int["passed"] is True

    # Edge (alpha_s=30, b0=600 + 2*450 = 1500mm) & Corner (alpha_s=20, b0=450+450=900mm)
    res_edge = check_two_way_punching_shear(vu_kn=400.0, col_c1_mm=300.0, col_c2_mm=300.0, d_mm=300.0, fc_mpa=24.0, column_position="edge")
    res_corner = check_two_way_punching_shear(vu_kn=400.0, col_c1_mm=300.0, col_c2_mm=300.0, d_mm=300.0, fc_mpa=24.0, column_position="corner")
    assert res_edge["b0_mm"] == pytest.approx(1500.0)
    assert res_corner["b0_mm"] == pytest.approx(900.0)
    assert res_corner["phi_vc_kn"] < res_edge["phi_vc_kn"] < res_int["phi_vc_kn"]


def _combined_footing_scenario(axis: str, mode: str = "combined") -> tuple[dict[str, Any], dict[str, Any]]:
    geometry = _synthetic_two_storey_house()
    if axis == "Y":
        for section in ("rooms", "walls", "boundaries"):
            for row in geometry[section]:
                for field in ("y_m", "start_y_m", "end_y_m", "width_m", "area_sqm"):
                    if field in row:
                        row[field] *= 0.47
    # The bearing check includes the fill and pedestals above the pad, so these soils leave a pair that fits.
    qa_kpa, roof_dead_kn = (120.0, 0.0) if axis == "Y" else (
        (56.0, 1000.0) if mode == "combined" else (60.0, 1250.0)
    )
    result = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": qa_kpa, "foundation_mode": mode}},
        architecture_geometry=geometry,
        roof_total_dead_kn=roof_dead_kn,
    )
    return geometry, result


@pytest.mark.parametrize(("axis", "mode"), [("X", "combined"), ("X", "auto"), ("Y", "combined")])
def test_combined_footing_loads_layout_and_takeoff_are_axis_aligned(axis: str, mode: str) -> None:
    _, result = _combined_footing_scenario(axis, mode)
    bundle = result["civil_v2"]
    combined = [f for f in bundle["foundations"] if f["foundation_type"] == "combined"]
    assert combined and not bundle["foundation_layout_conflicts"]
    if axis == "X":
        assert any(row["footing_codes"] == ["F3", "F7"] for row in bundle["foundation_overlap_findings"])
        assert any(f["member_footing_codes"] == ["F3", "F7"] for f in combined)
    else:
        assert not bundle["foundation_overlap_findings"]
    assert bundle["framing"]["equilibrium"]["balanced"]
    for footing in combined:
        assert footing["long_axis"] == axis and footing["passed"]
        assert footing["width_m" if axis == "X" else "length_m"] == footing["design_length_m"]
        assert footing["length_m" if axis == "X" else "width_m"] == footing["design_width_m"]
        assert footing["service_p_kn"] > 0 and footing["factored_pu_kn"] > footing["service_p_kn"]
        assert footing["bearing"]["q_max_kpa"] <= footing["bearing"]["allowable_kpa"]
        assert max(map(abs, footing["equilibrium"].values())) < 1e-4
        assert footing["one_way_shear"]["passed"] and footing["punching_shear"]["passed"] and footing["flexure"]["passed"]
        for x, y in footing["column_coords_m"]:
            assert footing["x_m"] + 0.125 < x < footing["x_m"] + footing["width_m"] - 0.125
            assert footing["y_m"] + 0.125 < y < footing["y_m"] + footing["length_m"] - 0.125
        rows = [row for row in bundle["rebar_takeoff"]["rebar_rows"] if row["member_id"] == footing["footing_code"]]
        assert len(rows) == 3
        assert sum(row["weight_kg"] for row in rows) == pytest.approx(footing["rebar"]["total_weight_kg"], abs=0.02)


def test_overlapping_pads_that_cannot_be_combined_stay_a_reported_conflict() -> None:
    bundle = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 45.0, "foundation_mode": "combined"}},
        architecture_geometry=_synthetic_two_storey_house(), roof_total_dead_kn=800.0,
    )["civil_v2"]
    pairs = [row["footing_codes"] for row in bundle["foundation_overlap_findings"]]
    assert ["F3", "F7"] in pairs
    assert [row["footing_codes"] for row in bundle["foundation_layout_conflicts"]] == pairs
    assert not any(f["foundation_type"] == "combined" for f in bundle["foundations"])


def test_isolated_combined_and_pile_cap_benchmarks() -> None:
    prof = resolve_civil_v2_profile({"soil_bearing_kpa": 80.0})

    # 1. Isolated footing
    f1 = design_isolated_footing_aci318(
        footing_code="F1", column_label="C-A1", grid_ref="A-1", x_m=2.0, y_m=3.0,
        col_c1_m=0.20, col_c2_m=0.20, column_position="corner",
        service_p_kn=180.0, service_mx_knm=5.0, service_my_knm=5.0,
        factored_pu_kn=265.0, factored_mux_knm=7.5, factored_muy_knm=7.5,
        governing_sls_id="S1", governing_uls_id="U1", profile=prof,
    )
    assert f1["passed"] is True
    assert f1["bearing"]["q_max_kpa"] <= 80.0 + 1e-6
    assert f1["width_m"] >= f1["calculated_min_width_m"]
    assert f1["rebar"]["cut_length_m"] > 1.0

    # 2. Combined footing (rigid method)
    cf = design_combined_footing_aci318(
        footing_code="CF1", col1_label="C-A1", col2_label="C-B1", col_spacing_m=3.2,
        col1_service_p_kn=160.0, col2_service_p_kn=240.0,
        col1_factored_pu_kn=235.0, col2_factored_pu_kn=355.0,
        profile=prof,
    )
    assert cf["passed"] is True
    assert cf["bearing"]["q_gross_kpa"] <= 80.0 + 1e-6
    assert cf["length_m"] > 3.6

    # 3. Pile cap under P + Mx + My
    prof_soft = resolve_civil_v2_profile({"soil_bearing_kpa": 35.0, "pile_capacity_kn": 200.0})
    pc = design_pile_cap_aci318(
        cap_code="PC1", column_label="C-B2", grid_ref="B-2", x_m=5.0, y_m=8.0,
        col_c1_m=0.25, col_c2_m=0.25,
        service_p_kn=420.0, service_mx_knm=18.0, service_my_knm=12.0,
        factored_pu_kn=620.0, factored_mux_knm=26.0, factored_muy_knm=18.0,
        profile=prof_soft,
    )
    assert pc["pile_count"] in (3, 4)
    assert pc["passed"] is True
    assert max(pc["pile_reactions_service_kn"]) <= 200.0 + 1e-6
    assert pc["pile_uplift_detected"] is False


@pytest.mark.parametrize("piles", range(1, 10))
def test_pile_cap_bars_fit_the_side_they_run_along(piles: int) -> None:
    from app.services.calculators.civil_v2.rebar_takeoff import bar_kg_per_m

    cap = design_pile_cap_aci318(
        cap_code="PC1", column_label="C-B2", grid_ref="B-2", x_m=5.0, y_m=8.0, col_c1_m=0.20, col_c2_m=0.20,
        service_p_kn=90.0 * piles, service_mx_knm=0.0, service_my_knm=0.0,
        factored_pu_kn=135.0 * piles, factored_mux_knm=0.0, factored_muy_knm=0.0,
        profile=resolve_civil_v2_profile({"soil_bearing_kpa": 35.0, "pile_capacity_kn": 200.0}),
        forced_pile_count=piles,
    )
    sides = {"X": (cap["width_m"], cap["length_m"]), "Y": (cap["length_m"], cap["width_m"])}
    assert [row["direction"] for row in cap["rebar"]["bar_sets"]] == ["X", "Y"]
    for row in cap["rebar"]["bar_sets"]:
        along, across = sides[row["direction"]]
        hooks = row["cut_length_m"] - (along - 2 * 0.075)
        assert hooks == pytest.approx(0.30, abs=0.001), row
        area = row["qty"] * math.pi * row["diameter_mm"] ** 2 / 4
        assert area >= 0.0018 * across * cap["depth_m"] * 1e6, row
    weight = sum(row["qty"] * row["cut_length_m"] * bar_kg_per_m(16) for row in cap["rebar"]["bar_sets"])
    assert cap["rebar"]["weight_kg"] == pytest.approx(weight, abs=0.05)
    if piles == 2:
        assert cap["width_m"] > cap["length_m"]
        assert cap["rebar"]["bar_sets"][0]["cut_length_m"] > cap["rebar"]["bar_sets"][1]["cut_length_m"]
        assert "B.W." not in cap["rebar"]["callout"]


def test_pile_cap_adds_piles_until_every_pile_carries_its_share() -> None:
    """HIP column B-2 on 50 kPa soil needs a fifth pile of 20 t. A load beyond the largest cap must say that it fails."""
    from app.services.calculators.structural_document import foundation_failures

    def cap(p_kn: float, moment: float = 0.0, capacity: float = 196.1) -> dict[str, Any]:
        return design_pile_cap_aci318(
            cap_code="PC5", column_label="C-B2", grid_ref="B-2", x_m=5.0, y_m=8.0, col_c1_m=0.20, col_c2_m=0.35,
            service_p_kn=p_kn, service_mx_knm=moment, service_my_knm=moment, factored_pu_kn=1.41 * p_kn,
            factored_mux_knm=1.41 * moment, factored_muy_knm=1.41 * moment, cover_height_m=0.70, pedestal_m=0.40,
            profile=resolve_civil_v2_profile({"soil_bearing_kpa": 50.0, "pile_capacity_kn": capacity}),
        )

    hip = cap(776.318)
    assert hip["pile_count"] == 5 and hip["passed"] and hip["pile_utilization"] <= 1.0
    counts = []
    for p_kn in range(100, 1501, 50):
        for moment in (0.0, 20.0):
            row = cap(float(p_kn), moment)
            assert row["passed"], (p_kn, moment, foundation_failures({"foundations": [row]}))
            piles = row["pile_coordinates_local_m"]
            assert len(piles) == row["pile_count"]
            assert all(math.dist(a, b) >= row["pile_spacing_m"] - 0.001 for i, a in enumerate(piles) for b in piles[:i])
            assert all(abs(math.fsum(p[axis] for p in piles)) < 0.001 for axis in (0, 1))
            # The edge of the cap stays clear of every pile, and the piles carry the column, the cap and the fill over it.
            for axis, side in ((0, row["width_m"]), (1, row["length_m"])):
                assert side / 2 - max(abs(p[axis]) for p in piles) >= 0.30 - 0.001 or row["pile_count"] == 3
            area = row["width_m"] * row["length_m"]
            weight = area * row["depth_m"] * 24.0 + 0.70 * (18.0 * (area - 0.16) + 24.0 * 0.16)
            assert math.fsum(row["pile_reactions_service_kn"]) == pytest.approx(p_kn + weight, abs=0.05)
            if not moment:
                counts.append(row["pile_count"])
    assert counts == sorted(counts) and counts[0] == 1 and counts[-1] == 9
    failed = cap(2400.0)
    assert failed["pile_count"] == 9 and failed["passed"] is False
    assert any("Pile load" in text for text in foundation_failures({"foundations": [failed]})["PC5"])
    assert foundation_failures({"foundations": [hip]}) == {}


def test_cz_purlin_dsm_and_ec3_checks() -> None:
    res = check_cz_purlin_dsm_and_ec3(
        section_name="Z200x75x20x2.3",
        span_m=4.5,
        spacing_m=1.2,
        roof_slope_deg=15.0,
        continuous_spans=2,
        sag_rod_count=1,
        wind_uplift_kpa=1.057,  # DPT 1311-50 C&C benchmark (107.81 kgf/m²)
        fy_mpa=450.0,
        fu_mpa=480.0,
    )
    assert res["passed"] is None
    assert res["status"] == "NEEDS_EVIDENCE"
    assert res["capacities"]["r_factor"] == 0.70
    assert res["demands"]["uplift_reversal"] is True
    assert "AISI_S100_I6_2_1_R_factor_uplift" in res["utilizations"]
    assert "EN_1993_1_3_10_1_free_flange_uplift" in res["utilizations"]
    assert "EN_1993_1_3_5_5_EWM_gravity" in res["utilizations"]
    assert any("AISI A3.1.3" in f for f in res["flags"])


def _offset_floor_fixture(
    rectangles: list[tuple[str, str, int, float, float, float, float]],
) -> dict[str, Any]:
    source = _synthetic_two_storey_house()
    source.update(rooms=[], boundaries=[], walls=[], ancillary_geometry={})
    for code, kind, floor, x0, y0, x1, y1 in rectangles:
        source["rooms"].append({
            "room_code": code, "room_type": kind, "id": code,
            "floor_id": source["floors"][floor - 1]["id"], "area_sqm": (x1 - x0) * (y1 - y0),
        })
        for i, (x, y) in enumerate(((x0, y0), (x1, y0), (x1, y1), (x0, y1))):
            source["boundaries"].append({"room_id": code, "vertex_order": i, "x_m": x, "y_m": y})
    return source


def test_driveway_offset_upper_floor_uses_real_edges_before_load_transfer() -> None:
    from itertools import pairwise

    from shapely.geometry import LineString, Point, box

    from app.services.calculators.civil_v2.framing_load_path import (
        build_framing_grid, build_multi_storey_framing_and_load_path,
    )

    # Measured room bounds from the 12 x 16 m Brief with left driveway.
    house = _offset_floor_fixture([
        ("LIV-01", "living_room", 1, 6.275, 8.575, 9.475, 12.575),
        ("KIT-01", "kitchen", 1, 3.575, 6.475, 6.275, 9.475),
        ("DIN-01", "dining_room", 1, 2.375, 3.275, 5.075, 6.475),
        ("UTL-01", "utility", 1, 2.075, 7.475, 3.575, 9.475),
        ("PARK-01", "parking", 1, 6.875, 3.075, 9.875, 8.575),
        ("BED-01", "bedroom", 2, 5.075, 3.235, 8.075, 6.735),
        ("BED-02", "bedroom", 2, 2.075, 4.135, 5.075, 7.635),
        ("BED-03", "bedroom", 2, 6.275, 6.735, 9.275, 10.235),
        ("BATH-01", "bathroom", 1, 5.075, 3.075, 6.875, 5.275),
        ("BATH-02", "bathroom", 2, 5.075, 10.735, 6.875, 12.935),
        ("HALL-02", "hallway", 2, 5.075, 6.735, 6.275, 10.735),
    ])
    house["ancillary_geometry"]["stair_shafts"] = [
        {"x_m": 2.555, "y_m": 9.475, "width_m": 2.52, "length_m": 4.24},
    ]
    policy = resolve_civil_v2_profile({})["framing_policy"]
    grid = build_framing_grid(house, policy)
    frame = build_multi_storey_framing_and_load_path(
        architecture_geometry=house, profile=resolve_civil_v2_profile({}),
        equipment_loads=resolve_equipment_loads(water_tank_volume_l=0.0),
    )
    assert frame["equilibrium"]["balanced"]
    for axis, key in ((grid.x_axes, "x_m"), (grid.y_axes, "y_m")):
        assert set(axis) <= {v[key] for v in house["boundaries"]} | {2.555, 5.075, 9.475, 13.715}
        assert all(2.5 <= b - a <= 5.5 for a, b in pairwise(axis))
    shaft = box(2.555, 9.475, 5.075, 13.715).buffer(-0.08)
    parking = box(6.875, 3.075, 9.875, 8.575).buffer(-0.1)
    for column in frame["columns"]:
        assert not parking.contains(Point(column["x_m"], column["y_m"]))
    for fn in (1, 2):
        columns = {(c["x_m"], c["y_m"]) for c in frame["columns"] if c["floor_number"] == fn}
        assert columns == {(x, y) for x in grid.x_axes for y in grid.y_axes if grid.supports(x, y, fn)}
        beams = [b for b in frame["beams"] if b["floor_number"] == fn]
        assert {b["axis"] for b in beams} == {"X", "Y"}
        for beam in beams:
            ends = [(beam[f"{side}_x_m"], beam[f"{side}_y_m"]) for side in ("start", "end")]
            assert set(ends) <= columns
            assert fn == 1 or not LineString(ends).intersects(shaft)
    house["rooms"].reverse()
    house["boundaries"].reverse()
    replay = build_framing_grid(house, policy)
    assert (replay.x_axes, replay.y_axes) == (grid.x_axes, grid.y_axes)


@pytest.mark.parametrize("split", [False, True])
def test_no_supported_axis_requests_input_without_reinstating_floating_beams(split: bool) -> None:
    house = _offset_floor_fixture([
        ("LIV-01", "living_room", 1, 0, 0, 5, 4),
        ("BED-01", "bedroom", 2, 0, 0, 1, 4),
    ] + ([("BED-02", "bedroom", 2, 4, 0, 5, 4)] if split else []))
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: .*floor 2.*X"):
        run_civil_v2_pipeline(spec={}, architecture_geometry=house)


def test_hvac_mass_follows_the_declared_support_once_only() -> None:
    def result(placement: str | None) -> dict[str, Any]:
        spec = {"civil": {} if placement is None else {"hvac_outdoor_placement": placement}}
        return run_civil_v2_pipeline(
            spec=spec, architecture_geometry=_synthetic_two_storey_house(),
            hvac_outdoor_unit_weight_kg=40.0,
        )["civil_v2"]

    assumed = result(None)
    ground = result("ground_bracket")
    roof = result("roof_frame")
    expected = 40.0 * 9.80665 / 1000.0
    assert roof["equipment_loads"]["hvac"]["units"][0]["placement"] == "roof_frame"
    assert assumed["equipment_loads"]["hvac"]["placement_source"] == "preliminary"
    assert roof["equipment_loads"]["hvac"]["placement_source"] == "civil_spec"
    assert ground["framing"]["equilibrium"] == assumed["framing"]["equilibrium"]
    for field in ("applied_dead_kn", "footings_dead_kn"):
        assert (roof["framing"]["equilibrium"][field] - ground["framing"]["equilibrium"][field]
                == pytest.approx(expected, abs=1e-8))
    assert roof["framing"]["equilibrium"]["balanced"]
    assert roof["framing"]["equilibrium"]["applied_live_kn"] == ground["framing"]["equilibrium"]["applied_live_kn"]
    with pytest.raises(ValueError, match="hvac_outdoor_placement"):
        result("other")


def test_beam_weight_and_reactions_use_the_same_section_as_the_issued_geometry() -> None:
    out = run_civil_v2_pipeline(spec={}, architecture_geometry=_synthetic_two_storey_house())
    cv = out["civil_v2"]
    geometry = out["updated_geometry"]["ancillary_geometry"]
    cols = {row["id"]: row for row in geometry["columns_v2"]}
    sections = {row["beam_id"]: row for row in cv["beam_designs"]}
    reactions = {row["stack_id"]: row for row in cv["framing"]["column_reactions"]}
    gamma = cv["profile"]["materials"]["concrete_unit_weight_kn_m3"]
    expected = dict.fromkeys(reactions, 0.0)
    beams = geometry["beams_v2"]
    assert len(beams) == len(sections) > 0
    assert any(b["floor_number"] > 1 for b in beams)
    for b in beams:
        section = sections[b["id"]]
        assert b["depth_m"] == section["depth_m"]
        assert b["self_weight_basis"] == ("selected_section" if section["passed"] else "span_estimate_unverified")
        weight = section["width_m"] * section["depth_m"] * section["clear_span_m"] * gamma
        assert b["self_weight_kn"] == pytest.approx(weight)
        dead = b["wall_dead_kn"] + b["tributary_slab_dead_kn"] + weight
        assert b["total_service_dead_kn"] == pytest.approx(dead)
        assert b["service_dead_kn_m"] * b["clear_length_m"] == pytest.approx(dead)
        assert len(b["support_stack_ids"]) == 2
        for stack, base, col in zip(
            b["support_stack_ids"], b["support_column_ids"], b["storey_column_ids"], strict=True,
        ):
            assert cols[col]["floor_number"] == b["floor_number"]
            assert cols[col]["stack_id"] == cols[base]["stack_id"] == stack
            assert base == reactions[stack]["floor1_column_id"]
            if b["floor_number"] == 2:
                assert base != col
                assert cols[col]["z_bottom_m"] == pytest.approx(b["top_z_m"])
                assert cols[base]["z_bottom_m"] + cols[base]["height_m"] == pytest.approx(b["top_z_m"])
            expected[stack] += dead / 2
    for stack, load in expected.items():
        assert reactions[stack]["components"]["dead_slab_beam_wall_kn"] == pytest.approx(load)


def test_slab_mass_change_reaches_supports_at_the_correct_level() -> None:
    geom = _synthetic_two_storey_house()
    before = run_civil_v2_pipeline(spec={}, architecture_geometry=geom)["civil_v2"]
    geom["floors"][1]["slab_thickness_m"] += 0.01
    after = run_civil_v2_pipeline(spec={}, architecture_geometry=geom)["civil_v2"]
    area = sum(r["net_slab_area_m2"] for r in before["framing"]["room_loads"] if r["floor_number"] == 2)
    delta = 0.01 * area * before["profile"]["materials"]["concrete_unit_weight_kn_m3"]
    left, right = (v["framing"]["equilibrium"] for v in (before, after))
    assert delta > 0 and left["balanced"] and right["balanced"]
    rooms = before["framing"]["room_loads"]
    assert sum(r["applied_live_kn"] for r in rooms) == pytest.approx(left["applied_live_kn"])
    for room in rooms:
        expected_area = room["net_slab_area_m2"] if room["floor_number"] > 1 else room["area_m2"]
        assert room["applied_live_area_m2"] == pytest.approx(expected_area, abs=0.000051)
        assert room["applied_live_kn"] == pytest.approx(room["applied_live_area_m2"] * room["live_load_kn_m2"])

    # If the slab change also resizes a beam, its change in concrete volume
    # must reach the footings exactly once, independently of the slab mass.
    def beam_weight(bundle: dict[str, Any]) -> float:
        return sum(
            row["width_m"] * row["depth_m"] * row["clear_span_m"]
            for row in bundle["beam_designs"]
        ) * bundle["profile"]["materials"]["concrete_unit_weight_kn_m3"]

    total_delta = delta + beam_weight(after) - beam_weight(before)
    assert right["footings_dead_kn"] - left["footings_dead_kn"] == pytest.approx(total_delta, abs=1e-5)
    for field in ("footings_live_kn", "slab_on_ground_live_kn", "slab_on_ground_dead_kn"):
        assert right[field] == left[field]


def test_full_two_storey_pipeline_equilibrium_and_auto_modes() -> None:
    geom = _synthetic_two_storey_house()

    # Case 1: Slab-on-ground parking vs suspended parking
    out_sog = run_civil_v2_pipeline(
        spec={"civil": {"parking_slab_mode": "slab_on_ground", "soil_bearing_kpa": 80.0}},
        architecture_geometry=geom,
        water_tank_volume_l=1000.0,
        solar_panel_count=10,
        roof_wind_pressure_kn_m2=0.60,
    )
    cv_sog = out_sog["civil_v2"]
    assert cv_sog["method_version"] == CIVIL_METHOD_VERSION_V2
    assert cv_sog["framing"]["equilibrium"]["balanced"] is True
    assert cv_sog["framing"]["slab_on_ground_totals_kn"]["live_kn"] == pytest.approx(48.543, abs=1e-6)
    # No monster 1.10m grade beam — realistic multi-bay framing keeps beams <= 0.65m!
    max_beam_depth = max(b["depth_m"] for b in cv_sog["beam_designs"])
    assert max_beam_depth <= 0.65
    assert cv_sog["framing"]["column_count_floor1"] >= 6
    assert cv_sog["framing"]["column_count_total"] == 2 * cv_sog["framing"]["column_count_floor1"]
    assert all(f["passed"] for f in cv_sog["foundations"])

    out_susp = run_civil_v2_pipeline(
        spec={"civil": {"parking_slab_mode": "suspended", "soil_bearing_kpa": 80.0}},
        architecture_geometry=geom,
        water_tank_volume_l=1000.0,
        solar_panel_count=10,
        roof_wind_pressure_kn_m2=0.60,
    )
    cv_susp = out_susp["civil_v2"]
    assert cv_susp["framing"]["slab_on_ground_totals_kn"]["live_kn"] == 0.0
    # Moving parking from slab-on-ground to suspended increases footing live load by exactly 48.543 kN!
    delta_footing_ll = (
        cv_susp["framing"]["equilibrium"]["footings_live_kn"]
        - cv_sog["framing"]["equilibrium"]["footings_live_kn"]
    )
    assert delta_footing_ll == pytest.approx(48.543, abs=1e-6)

    # Case 2: Soft clay (qa=35 kPa < 50 kPa) auto-switches to 1-4 Pile Caps!
    out_pile = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 35.0, "pile_capacity_kn": 200.0}},
        architecture_geometry=geom,
    )
    assert all(f["foundation_type"] == "pile_cap" for f in out_pile["civil_v2"]["foundations"])

    # Q33: 50 and 80 kPa on one house with isolated footings. Only the soil value differs.
    from app.services.structure_review import frame_changes

    soft, firm = (
        run_civil_v2_pipeline(
            spec={"civil": {"parking_slab_mode": "slab_on_ground", "foundation_mode": "isolated", "soil_bearing_kpa": qa}},
            architecture_geometry=geom,
            water_tank_volume_l=1000.0,
            solar_panel_count=10,
            roof_wind_pressure_kn_m2=0.60,
        )
        for qa in (50.0, 80.0)
    )
    assert frame_changes(soft["updated_geometry"], firm["updated_geometry"]) == []
    for key in ("equipment_loads", "load_combinations_v2", "framing", "column_designs"):
        assert soft["civil_v2"][key] == firm["civil_v2"][key]
    soft_profile, firm_profile = soft["civil_v2"]["profile"], firm["civil_v2"]["profile"]
    assert {k for k in firm_profile if soft_profile[k] != firm_profile[k]} == {"soil", "profile_hash"}
    assert {k for k in firm_profile["soil"] if soft_profile["soil"][k] != firm_profile["soil"][k]} == {
        "allowable_bearing_kpa", "note"}
    concrete_gamma = firm_profile["materials"]["concrete_unit_weight_kn_m3"]
    for out, qa in ((soft, 50.0), (firm, 80.0)):
        soil = out["civil_v2"]["profile"]["soil"]
        assert (soil["allowable_bearing_kpa"], soil["source_status"], soil["soil_test_required"]) == (
            qa, "user_specified", True)
        for pad in out["civil_v2"]["foundations"]:
            bearing = pad["bearing"]
            assert pad["foundation_type"] == "isolated" and bearing["allowable_kpa"] == qa
            pressure = (pad["service_p_kn"] + bearing["surcharge_kn"]) / pad["width_m"] ** 2 + concrete_gamma * pad["depth_m"]
            assert bearing["q_max_unrounded_kpa"] == pytest.approx(pressure, abs=0.002)
            # The verdict must follow the pressure. This pair does not require either soil to pass.
            assert bearing["passed"] == (bearing["q_max_unrounded_kpa"] <= qa and not bearing["partial_contact"])
    pads = list(zip(soft["civil_v2"]["foundations"], firm["civil_v2"]["foundations"], strict=True))
    assert pads
    for weak, strong in pads:
        for key in ("footing_code", "column_label", "center_x_m", "center_y_m", "service_p_kn", "factored_pu_kn"):
            assert weak[key] == strong[key]
        assert weak["calculated_min_width_m"] >= strong["calculated_min_width_m"]
        assert weak["width_m"] >= strong["width_m"]
    assert any(weak["calculated_min_width_m"] > strong["calculated_min_width_m"] for weak, strong in pads)

    # Case 3: Moving water tank from ground_pad to roof_frame increases footing dead load by exact full weight
    out_roof_tank = run_civil_v2_pipeline(
        spec={"civil": {"parking_slab_mode": "slab_on_ground", "water_tank_placement": "roof_frame"}},
        architecture_geometry=geom,
        water_tank_volume_l=1000.0,
        solar_panel_count=10,
    )
    delta_dead = (
        out_roof_tank["civil_v2"]["framing"]["equilibrium"]["footings_dead_kn"]
        - cv_sog["framing"]["equilibrium"]["footings_dead_kn"]
    )
    assert delta_dead == pytest.approx(10.30665, abs=1e-4)


def test_recessed_floor_checks_actual_supported_lengths_not_only_grid_spacing() -> None:
    from app.services.calculators.civil_v2.framing_load_path import build_multi_storey_framing_and_load_path

    fixture = Path(__file__).parents[2] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
    snapshot = json.loads(fixture.read_text(encoding="utf-8"))
    profile = resolve_civil_v2_profile(snapshot)
    framing = build_multi_storey_framing_and_load_path(
        architecture_geometry=snapshot["architecture_geometry"], profile=profile,
        equipment_loads=resolve_equipment_loads(water_tank_volume_l=1000.0),
    )
    assert framing["equilibrium"]["balanced"]
    assert framing["beams"]
    for beam in framing["beams"]:
        length = math.hypot(beam["end_x_m"] - beam["start_x_m"], beam["end_y_m"] - beam["start_y_m"])
        assert length <= profile["framing_policy"]["target_max_span_m"] + 1e-6


def test_real_east_snapshot_if_present() -> None:
    snap_path = Path(
        "scratch/acceptance-runs/phase28i-level2-repair-20261202/market-browser-a5c05c7/east_60sqw/design-run-input-snapshot.json"
    )
    if snap_path.exists():
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
    else:
        fixture = Path(__file__).parents[2] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
        snap = json.loads(fixture.read_text(encoding="utf-8"))
    arch = snap["architecture_geometry"]
    out = run_civil_v2_pipeline(spec=snap, architecture_geometry=arch, water_tank_volume_l=1000.0)
    cv = out["civil_v2"]
    assert cv["framing"]["equilibrium"]["balanced"] is True
    assert max(b["depth_m"] for b in cv["beam_designs"]) <= 0.65
    assert all(f["passed"] for f in cv["foundations"])
    assert cv["rebar_takeoff"]["summary"]["total_rebar_kg"] > 200.0


@pytest.mark.parametrize("stair_side", ["left", "right"])
def test_four_bedroom_storeys_cover_same_envelope_and_stack_baths(stair_side: str) -> None:
    from shapely import box, union_all

    from app.services.calculators.residential_site_program import compose_enclosed_storeys
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.calculators.stair_geometry import StairDesignProfile, solve_u_stair

    rooms = build_residential_room_program(floor_count=2, bedroom_count=4, bathroom_count=3, car_count=2)
    geometry = solve_u_stair(bottom_level_mm=0, top_level_mm=3400, origin_x_mm=0, origin_y_mm=0,
        rotation_deg=0, profile=StairDesignProfile(framing_edge_allowance_mm=110))
    result = compose_enclosed_storeys(
        rooms, {"shaft_label": "ST1", "geometry": geometry}, bounds=(15.85, 19.85),
        target_area=None, variant="wet_core_right", parking_side="right",
        parking_integration="external", stair_side=stair_side,
    )
    assert result and result.stair_origin_m
    x, y = result.stair_origin_m
    shaft = geometry["reservation_mm"]
    void = box(x, y, x + shaft["width"] / 1000, y + shaft["length"] / 1000)
    by_name = {r.name: box(r.x, r.y, r.x + r.width, r.y + r.length) for fl in result.layouts for r in fl.rooms}
    assert by_name["Bathroom 1"].equals(by_name["Bathroom 2"])
    assert by_name["Bathroom 1"].disjoint(by_name["Parking"])
    assert by_name["Bathroom 1"].intersection(by_name["Dining Room"]).length >= 1.0
    plates = []
    for floor in result.layouts:
        tiles = [by_name[r.name] for r in floor.rooms if r.room_type != "parking"] + [void]
        plate = union_all(tiles, grid_size=0.0001)
        assert plate.area == pytest.approx(sum(room.area for room in tiles))
        assert plate.equals(plate.envelope)
        plates.append(plate)
    assert plates[0].equals(plates[1])


def test_divided_frontage_requires_a_complete_matching_pair() -> None:
    from app.services.calculators.opening_layout import VEHICLE_OPEN_FRONT_RULE
    from app.services.calculators.vehicle_opening_source import validate_vehicle_opening_sources

    host = dict(id="wall", floor_id="f", room_id="car", is_exterior=True, segment_order=1,
                start_x_mm=0, start_y_mm=0, end_x_mm=6000, end_y_mm=0, height_mm=3000)
    bays = [dict(id=str(i), floor_id="f", room_id="car", host_wall_segment_id="wall",
                 opening_type="opening", opening_subtype="vehicle_open_front", width_mm=2760,
                 height_mm=2600, sill_height_mm=0, position_along_wall_mm=120 + 3000*i,
                 properties=dict(source_rule=VEHICLE_OPEN_FRONT_RULE, source_status="derived_preliminary",
                                 vehicle_divider_mm=200)) for i in range(2)]
    floor = dict(floor_id="f", floor_number=1, openings=bays, wall_segments=[host],
                 rooms=[dict(id="car", room_type="parking", floor_id="f")])
    assert validate_vehicle_opening_sources([floor]) == {"0", "1"}
    for invalid in (bays[:1], [bays[0], dict(bays[1], position_along_wall_mm=120)],
                    [bays[0], dict(bays[1], width_mm=2900)]):
        with pytest.raises(ValueError, match="VEHICLE_OPENING_SOURCE"):
            validate_vehicle_opening_sources([dict(floor, openings=invalid)])


def test_projected_loads_are_mirrored_and_preserve_soil_provenance() -> None:
    """A project bearing override cannot turn a preliminary load path into approval."""
    pairs = []
    for mirror in (False, True):
        geometry = _synthetic_two_storey_house()
        geometry["pilot_layout"] = {"archetype_id": "SC-2F-HIP", "mirror_x": mirror}
        geometry["ancillary_geometry"]["stair_shafts"] = []
        if mirror:
            for vertex in geometry["boundaries"]:
                vertex["x_m"] = round(11.7 - vertex["x_m"], 4)
            for wall in geometry["walls"]:
                for key in ("start_x_m", "end_x_m"):
                    wall[key] = round(11.7 - wall[key], 4)
        bundle = run_civil_v2_pipeline(
            spec={"civil": {"soil_bearing_kpa": 98.0}},
            architecture_geometry=geometry, water_tank_volume_l=1000.0,
        )["civil_v2"]
        framing = bundle["framing"]
        assert framing["equilibrium"]["balanced"]
        assert framing["support_transfer"]["method"] == "projected_span_length"
        assert bundle["load_path_scope"]["status"] == "PRELIMINARY"
        soil = bundle["profile"]["soil"]
        assert soil["source_status"] == "user_specified"
        assert soil["allowable_bearing_kpa"] == 98 and soil["soil_test_required"]
        reactions = {
            (round(11.7 - row["x_m"] if mirror else row["x_m"], 4), row["y_m"]):
            (row["dead_kn"], row["live_kn"], row["roof_live_kn"])
            for row in framing["column_reactions"]
        }
        assert len(reactions) == len(framing["column_reactions"]) > 0
        pairs.append((reactions, bundle["rebar_takeoff"]["summary"]))
    left, right = pairs
    assert left[0].keys() == right[0].keys()
    for point in left[0]:
        assert left[0][point] == pytest.approx(right[0][point], abs=1e-8)
    assert left[1] == right[1]

    legacy = run_civil_v2_pipeline(
        spec={}, architecture_geometry=_synthetic_two_storey_house(), water_tank_volume_l=1000.0,
    )["civil_v2"]
    assert "support_transfer" not in legacy["framing"]
    assert "support_transfer" not in legacy["load_path_scope"]
    assert legacy["profile"]["soil"]["source_status"] == "profile_assumed"
    assert legacy["profile"]["soil"]["soil_test_required"]


def _asymmetric_one_storey_gable_with_canopy(mid_x_m: float = 3.2) -> dict[str, Any]:
    """1-storey synthetic house with asymmetric main bays + attached carport canopy.

    The plan gives the framing grid the same axes as the source columns, as in a materialized brief.
    The canopy follows the product rule: one bay deep, off the outside wall face and falling away from the house.
    """
    import uuid

    from app.services.calculators.roof_draft_design import source_columns, with_draft_design
    from app.services.calculators.roof_draft_drainage import eave_end_declaration
    from app.services.calculators.roof_drainage_draft import freeze_eave_drainage
    from app.services.calculators.roof_geometry import (
        build_roof_edge_trim,
        solve_declared_mono_roof,
        solve_rectangular_roof,
    )
    from shapely.geometry import Polygon

    pid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-151-gable-proj"))
    sid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-151-gable-spec"))
    rid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-151-gable-run:{mid_x_m}"))
    f1_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-151-f1"))

    room_defs = [
        ("LIV-01", "living_room", 0.0, 0.0, mid_x_m, 3.2),
        ("BED-01", "bedroom", mid_x_m, 0.0, 7.6, 3.2),
        ("KIT-01", "kitchen", 0.0, 3.2, mid_x_m, 5.8),
        ("BATH-01", "bathroom", mid_x_m, 3.2, 7.6, 5.8),
        ("PARK-01", "parking", 7.6, 0.0, 11.2, 3.2),
    ]
    rooms: list[dict[str, Any]] = []
    boundaries: list[dict[str, Any]] = []
    for code, rtype, x1, y1, x2, y2 in room_defs:
        rm_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-151-rm:{code}"))
        rooms.append({
            "id": rm_id, "project_id": pid, "floor_id": f1_id,
            "room_code": code, "name": code, "room_type": rtype,
            "area_sqm": round((x2 - x1) * (y2 - y1), 4),
            "width_m": round(x2 - x1, 4), "length_m": round(y2 - y1, 4),
        })
        for idx, (px, py) in enumerate([(x1, y1), (x2, y1), (x2, y2), (x1, y2)]):
            boundaries.append({
                "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-151-bnd:{code}:{idx}")),
                "room_id": rm_id, "floor_id": f1_id, "vertex_order": idx, "x_m": px, "y_m": py,
            })

    walls = [
        {
            "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-151-w:{idx}")),
            "floor_id": f1_id, "start_x_m": ax, "start_y_m": ay, "end_x_m": bx, "end_y_m": by,
            "thickness_m": 0.15, "height_m": 2.8,
        }
        for idx, (ax, ay, bx, by) in enumerate([
            (0.0, 0.0, 7.6, 0.0), (7.6, 0.0, 7.6, 5.8), (7.6, 5.8, 0.0, 5.8), (0.0, 5.8, 0.0, 0.0),
            (mid_x_m, 0.0, mid_x_m, 5.8), (0.0, 3.2, 7.6, 3.2),
        ], start=1)
    ]

    xs = (0.0, mid_x_m, 7.6, 11.2)
    ys = (0.0, 3.2, 5.8)
    src_cols = [
        {
            "id": f"col-{x:.2f}-{y:.2f}", "floor_id": f1_id,
            "x_m": x, "y_m": y, "section_width_m": 0.20, "section_depth_m": 0.20, "height_m": 2.8,
        }
        for x in xs for y in ys
        if not (x == 11.2 and y == 5.8)
    ]

    r1_solved = solve_rectangular_roof(
        footprint_mm=[(0.0, 0.0), (7600.0, 0.0), (7600.0, 5800.0), (0.0, 5800.0)],
        roof_type="gable", slope_deg=22.0, eave_elevation_mm=3100.0, overhang_mm=800.0,
        gable_ridge_axis="X", attached_verge_x_mm=7675.0,
    )
    r1_trim = build_roof_edge_trim(r1_solved, fascia_drop_mm=200.0, source_status="profile_default")
    r2_solved = solve_declared_mono_roof(
        footprint_mm=[(7675.0, -100.0), (11300.0, -100.0), (11300.0, 3300.0), (7675.0, 3300.0)],
        roof_type="mono_pitch", slope_deg=2.0, eave_elevation_mm=3100.0, overhang_mm=0.0,
        slope_direction_deg=0.0,
    )
    r2_trim = build_roof_edge_trim(r2_solved, fascia_drop_mm=200.0, source_status="profile_default")

    geometry: dict[str, Any] = {
        "project_id": pid, "spec_id": sid, "design_run_id": rid,
        "floors": [{"id": f1_id, "floor_number": 1, "name": "Ground Floor", "level_z_m": 0.0, "slab_thickness_m": 0.15}],
        "rooms": rooms, "boundaries": boundaries, "walls": walls,
        "ancillary_geometry": {
            "columns": src_cols,
            "roof_planes": [
                {"id": "R1-MAIN", "plane_label": "R1", "source": "ai", "status": "preliminary",
                 "properties": {"solved_geometry": r1_solved, "edge_trim": r1_trim}},
                {"id": "R2-CANOPY", "plane_label": "R2-CARPORT", "source": "ai", "status": "preliminary",
                 "properties": {"solved_geometry": r2_solved, "edge_trim": r2_trim}},
            ],
            "roof_plane_boundary_vertices": [
                {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-151-roof:{roof_id}:{order}")),
                 "roof_plane_id": roof_id, "vertex_order": order,
                 "x_m": x / 1000.0, "y_m": y / 1000.0, "z_m": z / 1000.0}
                for roof_id, solved in (("R1-MAIN", r1_solved), ("R2-CANOPY", r2_solved))
                for order, (x, y, z) in enumerate(solved["boundary_mm"], start=1)
            ],
        },
    }
    roofs = geometry["ancillary_geometry"]["roof_planes"]
    centres = {
        r["id"]: Polygon([p[:2] for p in r["properties"]["solved_geometry"]["boundary_mm"]]).centroid
        for r in roofs
    }
    declarations = {}
    for r in roofs:
        other, = (c for k, c in centres.items() if k != r["id"])
        declarations[r["id"]] = eave_end_declaration(r, (other.x, other.y), source_columns(geometry), 100)
    geometry = freeze_eave_drainage(geometry, declarations)
    geometry = with_draft_design(geometry, [r["id"] for r in roofs])
    assert not geometry["roof_draft_design_basis"]["unresolved"]
    return geometry


def _l_shaped_hip_two_storey_house(*, upper_m: float | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """2-storey L-shape HIP house with Floor-2 open terrace curb stub.

    The right bay is 5.3 m, so the framing grid keeps one interior line and the nine-column plan of the HIP.
    """
    import uuid

    from app.services.calculators.roof_design_first import residential_gravity_defaults
    from app.services.calculators.roof_draft_drainage import HIP_RULE
    from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_declared_hip_roof

    pid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-151-hip-proj"))
    sid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-151-hip-spec"))
    rid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-151-hip-run"))
    f1_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-151-hip-f1"))
    f2_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "civil-v2-151-hip-f2"))

    room_defs = [
        ("LIV-01", "living_room", f1_id, 2.075, 3.075, 6.625, 8.875),
        ("PARK-01", "parking", f1_id, 6.625, 3.075, 11.925, 8.875),
        ("DIN-01", "dining_room", f1_id, 2.075, 8.875, 6.625, 13.925),
        ("KIT-01", "kitchen", f1_id, 6.625, 8.875, 11.925, 13.925),
        ("BED-01", "bedroom", f2_id, 2.075, 3.075, 6.625, 8.875),
        ("TERR-02", "terrace", f2_id, 6.625, 3.075, 11.925, 8.875),
        ("BED-02", "bedroom", f2_id, 2.075, 8.875, 6.625, 13.925),
        ("BED-03", "bedroom", f2_id, 6.625, 8.875, 11.925, 13.925),
    ]
    rooms: list[dict[str, Any]] = []
    boundaries: list[dict[str, Any]] = []
    for code, rtype, fl_id, x1, y1, x2, y2 in room_defs:
        rm_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-151-hip-rm:{code}"))
        rooms.append({
            "id": rm_id, "project_id": pid, "floor_id": fl_id,
            "room_code": code, "name": code, "room_type": rtype,
            "area_sqm": round((x2 - x1) * (y2 - y1), 4),
            "width_m": round(x2 - x1, 4), "length_m": round(y2 - y1, 4),
        })
        for idx, (px, py) in enumerate([(x1, y1), (x2, y1), (x2, y2), (x1, y2)]):
            boundaries.append({
                "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-151-hip-bnd:{code}:{idx}")),
                "room_id": rm_id, "floor_id": fl_id, "vertex_order": idx, "x_m": px, "y_m": py,
            })

    walls = [
        {
            "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"civil-v2-151-hip-w:{fl_id}:{idx}")),
            "floor_id": fl_id, "start_x_m": ax, "start_y_m": ay, "end_x_m": bx, "end_y_m": by,
            "thickness_m": 0.15, "height_m": 2.85,
        }
        for fl_id in (f1_id, f2_id)
        for idx, (ax, ay, bx, by) in enumerate([
            (2.075, 3.075, 6.625, 3.075), (6.625, 3.075, 6.625, 8.875),
            (6.625, 8.875, 11.925, 8.875), (11.925, 8.875, 11.925, 13.925),
            (11.925, 13.925, 2.075, 13.925), (2.075, 13.925, 2.075, 3.075),
        ], start=1)
    ]

    footprint = [
        (2075.0, 3075.0), (6625.0, 3075.0), (6625.0, 8875.0),
        (11925.0, 8875.0), (11925.0, 13925.0), (2075.0, 13925.0),
    ]
    solved = solve_declared_hip_roof(
        footprint_mm=footprint, roof_type="hip", slope_deg=25.0,
        eave_elevation_mm=5400.0 + (0. if upper_m is None else (upper_m - 2.85) * 1000),
        overhang_mm=1000.0, slope_direction_deg=0.0,
    )
    trim = build_roof_edge_trim(solved, fascia_drop_mm=200.0, source_status="profile_default")

    geometry = {
        "project_id": pid, "spec_id": sid, "design_run_id": rid,
        "pilot_layout": {"archetype_id": "SC-2F-HIP", "frame_study": "fixed-frame-1217-v1", "mirror_x": False},
        "hip_drainage_rule": HIP_RULE,
        "floors": [
            {"id": f1_id, "floor_number": 1, "name": "Ground Floor", "level_z_m": 0.0, "slab_thickness_m": 0.15},
            {"id": f2_id, "floor_number": 2, "name": "Floor 2", "level_z_m": 3.0, "slab_thickness_m": 0.15},
        ],
        "rooms": rooms, "boundaries": boundaries, "walls": walls,
        "ancillary_geometry": {
            "stair_shafts": [],
            "roof_planes": [{
                "id": "HIP-MAIN", "plane_label": "R1", "source": "ai", "status": "preliminary",
                "properties": {"solved_geometry": solved, "edge_trim": trim},
            }],
        },
    }
    spec = {
        "civil": {"soil_bearing_kpa": 80.0, "parking_slab_mode": "slab_on_ground"},
        "residential_roof_design_inputs": {"gravity_defaults_kn_m2": residential_gravity_defaults()},
    }
    if upper_m is not None:
        for wall in walls:
            if wall["floor_id"] == f2_id:
                wall["height_m"] = upper_m
        props = geometry["ancillary_geometry"]["roof_planes"][0]["properties"]
        props["input_provenance"] = {"eave_elevation_mm": {"ceiling_lift": {"wall_height_mm": upper_m * 1000}}}
    return spec, geometry


def test_hip_upper_column_load_follows_the_coordinated_wall_head() -> None:
    """#151: vary one vertical input without moving a support or double-counting the outdoor unit."""
    def design(height):
        spec, geometry = _l_shaped_hip_two_storey_house(upper_m=height)
        out = run_civil_v2_pipeline(spec=spec, architecture_geometry=geometry, prepare_draft_frame=True)
        cv = out["civil_v2"]
        columns = out["updated_geometry"]["ancillary_geometry"]["columns_v2"]
        pads = out["updated_geometry"]["ancillary_geometry"]["foundations_v2"]
        gamma = cv["profile"]["materials"]["concrete_unit_weight_kn_m3"]
        expected = {}
        top = []
        for col in columns:
            h = col["height_m"]
            if col["floor_number"] == 2:
                if col["properties"].get("terrace_curb_stub"):
                    assert h == .2
                else:
                    top.append(h)
            key = col["stack_id"]
            expected[key] = expected.get(key, 0) + h * col["section_width_m"] * col["section_depth_m"] * gamma
        # The designed ring beam meets the drawn roof below the wall head, and every column stops at its top.
        roof = out["updated_geometry"]["ancillary_geometry"]["roof_structure_v2"]
        level, = {ring["top_mm"] / 1000 for ring in roof["ring_beams"]}
        assert len(top) == 8 and set(top) == {round(level - 3.0, 4)}
        assert level - 3.0 == pytest.approx((height or 2.85) - .335)
        reactions = cv["framing"]["column_reactions"]
        assert {r["stack_id"]: r["components"]["dead_column_self_kn"] for r in reactions} == pytest.approx(expected)
        assert pads and len(pads) == len(cv["foundations"])
        return sum(expected.values()), sum(p["service_p_kn"] for p in pads)

    original = design(None)
    low, high = design(2.85), design(3.13)
    assert high[0] > low[0] and original == pytest.approx(low)  # The undeclared house has 2.85 m walls.
    assert high[1] > low[1] and design(2.85) == pytest.approx(low)
    spec, geometry = _l_shaped_hip_two_storey_house(upper_m=3.13)
    upper_id = geometry["floors"][1]["id"]
    next(w for w in geometry["walls"] if w["floor_id"] == upper_id)["height_m"] = 3.12
    with pytest.raises(ValueError, match="wall head"):
        run_civil_v2_pipeline(spec=spec, architecture_geometry=geometry, prepare_draft_frame=True)


def test_roof_member_load_path_separates_actual_bearings_lever_arms_and_equipment() -> None:
    """#151 RCA 02: trace member -> carrier -> bearing -> column -> footing for gable+canopy and 6-face HIP."""
    from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG

    # (A) Asymmetric 1-storey gable + canopy: shifting interior column line changes reactions by lever-arm statics
    geo_left = _asymmetric_one_storey_gable_with_canopy(mid_x_m=3.0)
    geo_right = _asymmetric_one_storey_gable_with_canopy(mid_x_m=4.6)

    out_left = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 80.0, "parking_slab_mode": "slab_on_ground"}},
        architecture_geometry=geo_left,
        water_tank_volume_l=1000.0,
        hvac_outdoor_unit_weight_kg=60.0,
    )
    out_right = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 80.0, "parking_slab_mode": "slab_on_ground"}},
        architecture_geometry=geo_right,
        water_tank_volume_l=1000.0,
        hvac_outdoor_unit_weight_kg=60.0,
    )
    cv_left, cv_right = out_left["civil_v2"], out_right["civil_v2"]
    assert cv_left["load_path_scope"]["roof_member_reactions"] == "VERIFIED_PRELIMINARY"
    dist_left = cv_left["framing"]["roof_distribution"]
    assert dist_left["method"] == "member_to_carrier_to_support"
    assert dist_left["member_reactions"] == "VERIFIED_PRELIMINARY"

    planes = out_left["updated_geometry"]["ancillary_geometry"]["roof_planes"]
    expected_cov_dead = sum(
        0.25 * float(p["properties"]["solved_geometry"]["surface_area_m2"]) for p in planes
    )
    expected_steel_kn = sum(
        m["length_mm"] / 1000.0 * m["plies"] * PURLIN_CATALOG[m["section"]].weight_kg_m * 9.80665e-3
        for p in planes for m in p["properties"]["draft_design"]["members"]
    )
    expected_plan = sum(float(p["properties"]["solved_geometry"]["plan_area_m2"]) for p in planes)
    applied = dist_left["applied_kn"]
    # Every 150 x 300 mm ring beam and the 150 mm gable masonry also reach the columns.
    structure = out_left["updated_geometry"]["ancillary_geometry"]["roof_structure_v2"]
    expected_ring_kn = sum(
        (math.dist(r["start_mm"], r["end_mm"]) / 1000 - 0.20) * 0.15 * 0.30 * 24 for r in structure["ring_beams"]
    ) + 0.15 * 18 * sum(g["area_m2"] for g in structure["gables"])
    ring_kn = sum(r["dead_kn"] for r in structure["ring_beams"])
    assert ring_kn == pytest.approx(expected_ring_kn, abs=0.01)
    # Ground-pad tank (1000 L) and ground-bracket CDU (60 kg) transfer directly to ground, NOT building columns
    assert applied["dead_roof_equip_kn"] == pytest.approx(expected_cov_dead + expected_steel_kn + ring_kn, rel=0, abs=1e-5)
    assert applied["roof_live_kn"] == pytest.approx(0.50 * expected_plan, rel=0, abs=1e-6)
    assert applied["wind_down_kn"] == pytest.approx(0.30 * expected_plan, rel=0, abs=1e-6)
    assert applied["wind_uplift_kn"] == pytest.approx(0.90 * expected_plan, rel=0, abs=1e-6)

    # Shifting interior column line from x=3.0 to x=4.6 shifts lever-arm roof reaction from x=7.6 toward x=0.0
    rx_left_0 = sum(r["components"]["dead_roof_equip_kn"] for r in cv_left["framing"]["column_reactions"] if r["x_m"] == 0.0)
    rx_right_0 = sum(r["components"]["dead_roof_equip_kn"] for r in cv_right["framing"]["column_reactions"] if r["x_m"] == 0.0)
    assert rx_right_0 > rx_left_0 + 0.2
    assert sum(r["components"]["dead_roof_equip_kn"] for r in cv_right["framing"]["column_reactions"]) == pytest.approx(
        applied["dead_roof_equip_kn"], rel=0, abs=1e-5
    )

    # Roof-mounted CDU adds its dead weight once and updates column/footing design
    out_roof_cdu = run_civil_v2_pipeline(
        spec={"civil": {"soil_bearing_kpa": 80.0, "parking_slab_mode": "slab_on_ground", "hvac_outdoor_placement": "roof_frame"}},
        architecture_geometry=geo_left,
        water_tank_volume_l=1000.0,
        hvac_outdoor_unit_weight_kg=60.0,
    )
    cdu_kn = 60.0 * 9.80665e-3
    assert out_roof_cdu["civil_v2"]["framing"]["roof_distribution"]["applied_kn"]["dead_roof_equip_kn"] == pytest.approx(
        applied["dead_roof_equip_kn"] + cdu_kn, rel=0, abs=1e-6
    )

    # (B) 6-face L-shape HIP: exclude terrace curb stub from upper_grid_mm and trace all 106 members
    hip_spec, hip_geo = _l_shaped_hip_two_storey_house()
    hip_out = run_civil_v2_pipeline(spec=hip_spec, architecture_geometry=hip_geo, prepare_draft_frame=True)
    hip_cv = hip_out["civil_v2"]
    hip_frame = hip_out["roof_frame"]
    assert hip_frame is not None
    cols_v2 = hip_out["updated_geometry"]["ancillary_geometry"]["columns_v2"]
    eligible = [c for c in cols_v2 if c["floor_number"] == 2 and not c["properties"].get("terrace_curb_stub")]
    stubs = [c for c in cols_v2 if c["floor_number"] == 2 and c["properties"].get("terrace_curb_stub")]
    assert len(stubs) == 1 and len(eligible) == 8
    assert [row[0] for row in hip_frame["upper_grid_mm"]] == sorted(c["id"] for c in eligible)

    transfer = hip_frame["load_transfer"]
    assert transfer["schema"] == "scaffold.roof_member_load_transfer/1"
    assert transfer["equilibrium_max_error_kn"] <= 1e-9
    assert set(transfer["bearing_upper_column_ids"]) <= set(transfer["candidate_upper_column_ids"])
    hip_solved = hip_out["updated_geometry"]["ancillary_geometry"]["roof_planes"][0]["properties"]["solved_geometry"]
    hip_steel_kn = sum(
        m["length_mm"] / 1000.0 * m["plies"] * PURLIN_CATALOG[m["section"]].weight_kg_m * 9.80665e-3
        for m in hip_frame["members"]
    )
    hip_expected_dead = (
        0.50 * float(hip_solved["surface_area_m2"])
        + 0.25 * float(hip_solved["plan_area_m2"])
        + hip_steel_kn
    )
    ring = hip_out["updated_geometry"]["ancillary_geometry"]["roof_structure_v2"]
    hip_ring_kn = sum(
        (math.dist(r["start_mm"], r["end_mm"]) / 1000 - 0.20) * r["design"]["width_mm"] * r["design"]["depth_mm"] * 24e-6
        for r in ring["ring_beams"]
    ) + sum(t["length_mm"] * t["design"]["mass_kg_m"] * 9.80665e-6 for t in ring["tie_beams"])
    hip_applied = hip_cv["framing"]["roof_distribution"]["applied_kn"]
    assert hip_cv["load_path_scope"]["roof_member_reactions"] == "VERIFIED_PRELIMINARY"
    assert hip_applied["dead_roof_equip_kn"] == pytest.approx(hip_expected_dead + hip_ring_kn, rel=0, abs=0.01)
    assert hip_applied["roof_live_kn"] == pytest.approx(1.00 * float(hip_solved["plan_area_m2"]), rel=0, abs=1e-6)
    # The main members take the site wind and never less than the earlier house policy.
    for case, floor in (("wind_down", 0.30), ("wind_uplift", 0.90)):
        pressure = hip_frame["basis"][f"{case}_kpa"]
        assert floor <= pressure < 1.1 * floor + 0.01
        assert hip_applied[f"{case}_kn"] == pytest.approx(pressure * float(hip_solved["plan_area_m2"]), rel=0, abs=1e-6)


def test_roof_load_path_and_pre_rounding_bearing_reject_tamper() -> None:
    """#151 negative gates: pre-rounding soil pressure, two-column reaction swap, missing support, cross-run soil, V3 forces."""
    from copy import deepcopy

    from app.services.structure_review import frame_changes, load_problems, member_changes
    from tests.helpers.run_consistency import check_bearing_from_reactions

    # 1. Pre-rounding soil pressure strictly enforced: 80.0000005 kPa > 80.0 kPa (prints 80.00/80) MUST NOT pass at 1.00 m!
    profile = resolve_civil_v2_profile({"civil": {"soil_bearing_kpa": 80.0}})
    pad = design_isolated_footing_aci318(
        footing_code="F-EDGE",
        column_label="C-A1",
        grid_ref="A-1",
        x_m=0.0,
        y_m=0.0,
        col_c1_m=0.20,
        col_c2_m=0.20,
        column_position="interior",
        service_p_kn=72.8000005,
        service_mx_knm=0.0,
        service_my_knm=0.0,
        factored_pu_kn=105.0,
        factored_mux_knm=0.0,
        factored_muy_knm=0.0,
        governing_sls_id="S1",
        governing_uls_id="U1",
        profile=profile,
    )
    assert pad["width_m"] >= 1.05
    assert pad["bearing"]["q_max_unrounded_kpa"] <= 80.0

    # 2. Tamper checks on HIP run: swap unequal column reactions with unchanged total, detach support, wrong soil qa, 80.004 > 80.0
    hip_spec, hip_geo = _l_shaped_hip_two_storey_house()
    hip_out = run_civil_v2_pipeline(spec=hip_spec, architecture_geometry=hip_geo, prepare_draft_frame=True)
    base_cv = hip_out["civil_v2"]
    base_geo = hip_out["updated_geometry"]
    assert load_problems({"civil_v2": base_cv}, base_geo) == []

    missing_path = deepcopy(base_cv)
    del missing_path["framing"]["roof_distribution"]
    assert any("roof" in issue.lower() for issue in load_problems({"civil_v2": missing_path}, base_geo))

    swapped_cv = deepcopy(base_cv)
    rxs = sorted(
        [r for r in swapped_cv["framing"]["column_reactions"] if r["roof_live_kn"] > 0],
        key=lambda r: r["roof_live_kn"],
    )
    low_rx, high_rx = rxs[0], rxs[-1]
    assert low_rx["roof_live_kn"] < high_rx["roof_live_kn"] - 0.1
    delta_lr = high_rx["roof_live_kn"] - low_rx["roof_live_kn"]
    low_rx["roof_live_kn"] += delta_lr
    low_rx["components"]["roof_live_kn"] += delta_lr
    low_rx["service_gravity_kn"] += delta_lr
    high_rx["roof_live_kn"] -= delta_lr
    high_rx["components"]["roof_live_kn"] -= delta_lr
    high_rx["service_gravity_kn"] -= delta_lr
    if "expected_by_stack" in swapped_cv["framing"]["roof_distribution"]:
        exp = swapped_cv["framing"]["roof_distribution"]["expected_by_stack"]
        exp[low_rx["stack_id"]]["roof_live_kn"], exp[high_rx["stack_id"]]["roof_live_kn"] = (
            exp[high_rx["stack_id"]]["roof_live_kn"], exp[low_rx["stack_id"]]["roof_live_kn"],
        )
    assert math.isclose(
        sum(r["roof_live_kn"] for r in swapped_cv["framing"]["column_reactions"]),
        sum(r["roof_live_kn"] for r in base_cv["framing"]["column_reactions"]),
        rel_tol=0, abs_tol=1e-9,
    )
    assert load_problems({"civil_v2": swapped_cv}, base_geo)

    detached_geo = deepcopy(base_geo)
    detached_geo["ancillary_geometry"]["columns_v2"] = [
        c for c in detached_geo["ancillary_geometry"]["columns_v2"]
        if not (c["floor_number"] == 2 and not c["properties"].get("terrace_curb_stub") and c["column_label"].startswith("C-A1"))
    ]
    assert load_problems({"civil_v2": base_cv}, detached_geo)

    wrong_soil_cv = deepcopy(base_cv)
    wrong_soil_cv["foundations"][0]["bearing"]["allowable_kpa"] = 120.0
    assert load_problems({"civil_v2": wrong_soil_cv}, base_geo)
    with pytest.raises(AssertionError):
        check_bearing_from_reactions(wrong_soil_cv, wrong_soil_cv["foundations"][0])

    exceeded_cv = deepcopy(base_cv)
    exceeded_cv["foundations"][0]["bearing"]["q_max_unrounded_kpa"] = 80.004
    assert f"{exceeded_cv['foundations'][0]['bearing']['q_max_unrounded_kpa']:.2f}" == "80.00"
    assert load_problems({"civil_v2": exceeded_cv}, base_geo)
    with pytest.raises(AssertionError):
        check_bearing_from_reactions(exceeded_cv, exceeded_cv["foundations"][0])

    # 3. structure_review checks foundation forces on V1 vs V3 and opens legacy pre-V2 snapshots
    altered_force_geo = deepcopy(base_geo)
    altered_force_geo["ancillary_geometry"]["foundations_v2"][0]["service_p_kn"] += 2.5
    assert frame_changes(base_geo, altered_force_geo) == []
    assert any("foundations" in diff for diff in member_changes(base_geo, altered_force_geo))

    legacy_geo = {"ancillary_geometry": {"columns": [], "footings": []}, "rooms": []}
    assert frame_changes(legacy_geo, deepcopy(legacy_geo)) == []
    assert member_changes(legacy_geo, deepcopy(legacy_geo)) == []

