from copy import deepcopy
from math import sqrt

import pytest

from app.services.calculators.roof_link_design import upper_annular_weld_landing
from app.services.calculators.roof_wind_design import (
    compile_declared_wind_cases,
    dpt_reference_pressure,
)


def test_upper_annulus_real_ceiling_geometry():
    link = {"schema": "scaffold.roof_vertical_bearing_link/4", "diameter_mm": 90.,
            "strength_basis": {"welds": {"upper": {"throat_mm": 9.}}},
            "lower_weld_position_allowance_mm": 5.}
    hub = {"point_mm": [0., 0., 0.], "recess_half_width_mm": 110.,
           "recess_half_depth_mm": 110.,
           "outer_planes_local": [[1., 0., 0., -120.], [-1., 0., 0., -120.],
                                  [0., 1., 0., -120.], [0., -1., 0., -120.],
                                  [0., 0., 1., -200.], [0., 0., -1., -30.]]}
    result = upper_annular_weld_landing(link, hub, [0., 0., 0.])
    assert result["within_bound"]
    assert result["margin_mm"] == pytest.approx(110 - 45 - sqrt(2)*9 - 5)
    assert result["minimum_material_above_disk_mm"] == pytest.approx(200.)
    assert not result["capacity_approval"]
    with pytest.raises(ValueError, match="coincide"):
        upper_annular_weld_landing(link, hub, [1., 0., 0.])
    narrow = deepcopy(hub)
    narrow["recess_half_width_mm"] = 60.
    assert not upper_annular_weld_landing(link, narrow, [0., 0., 0.])["within_bound"]
    shallow = deepcopy(hub)
    shallow["outer_planes_local"][4][3] = 0.
    assert not upper_annular_weld_landing(link, shallow, [0., 0., 0.])["within_bound"]


def site():
    return {"v50_m_s": 25., "typhoon_factor": 1.2, "importance": "normal", "terrain": "A",
            "building_height_m": 10., "upstream_fetch_m": 0., "topography_pressure_multiplier": 1.}


def test_dpt_reference_pressure_strength_serviceability_and_terrain():
    assert dpt_reference_pressure(**site(), limit_state="ULS", z_m=10.)["effective_q_kn_m2"] == pytest.approx(.5625)
    assert dpt_reference_pressure(**site(), limit_state="SLS", z_m=10.)["effective_q_kn_m2"] == pytest.approx(.29296875)
    assert dpt_reference_pressure(**site(), limit_state="ULS", z_m=1.)["exposure_factor"] == .9
    b = {**site(), "terrain": "B", "upstream_fetch_m": 1000.}
    assert dpt_reference_pressure(**b, limit_state="ULS", z_m=10.)["exposure_factor"] == .7
    for bad in ({**b, "upstream_fetch_m": 999.}, {**b, "typhoon_factor": 1.}):
        with pytest.raises(ValueError, match="terrain B"):
            dpt_reference_pressure(**bad, limit_state="ULS", z_m=10.)


def test_explicit_zones_compile_without_mutating_geometry():
    t = {"schema": "scaffold.roof_normal_pressure_transfer/4",
         "roof_geometry_sha256": "test-geometry", "transfer_basis_ref": "test",
         "stations_mm_by_member": {"m": [0., 50.]},
         "projected_vertical_kn_m2_by_case": {"G": -0.5}, "cases": {}}
    z = {"face_id": "face", "projected_bounds_mm": [0., 0., 100., 100.],
         "basis_ref": "synthetic arithmetic only", "z_external_m": 10., "z_opposite_m": 10.,
         "c_external": -1.3, "c_opposite": .4}
    c = {k: {"limit_state": state, "basis_ref": "synthetic case", "pressure_zones": {"zone": z}}
         for k, state in (("W_U", "ULS"), ("W_S", "SLS"))}
    before = deepcopy(t)
    r = compile_declared_wind_cases(t, site_ref="synthetic test site",
                                    coefficient_domain_ref="synthetic test coefficients", site=site(), cases=c)
    assert t == before
    assert r["projected_vertical_kn_m2_by_case"] == t["projected_vertical_kn_m2_by_case"]
    assert r["stations_mm_by_member"] == t["stations_mm_by_member"]
    assert r["cases"]["W_U"]["pressure_zones"]["zone"]["q_external_kn_m2"] == pytest.approx(.5625)
    assert r["cases"]["W_S"]["pressure_zones"]["zone"]["q_opposite_kn_m2"] == pytest.approx(.29296875)
    with pytest.raises(ValueError, match="both strength"):
        compile_declared_wind_cases(t, site_ref="test", coefficient_domain_ref="test", site=site(), cases={"W_U": c["W_U"]})


def test_physical_cad_disclosure_separates_basic_and_rating():
    from app.services.calculators.roof_connection_welds import connection_note_lines

    kinds = {"whole_joint": 42, "bearing_link": 4, "bearing_contact": 4}
    q = {"counts": {k: {"required": n, "within_issued_envelope": 0} for k, n in kinds.items()},
         "basic_component_screen": {"counts": {
             k: {"required": n, "pass": n, "fail": 0, "incomplete": 0} for k, n in kinds.items()}},
         "all_items_within_issued_envelopes": False}
    report = {"multiport_reanalysis": {"member_count": 77, "node_count": 42},
              "multiport_qualification": q, "fitted_joints": {"preliminary_source_complete": True}}
    notes = connection_note_lines(report)
    assert "42/42 | 4/4 | 4/4 | FAIL 0 | INCOMPLETE 0" in notes
    assert "0/42 | 0/4 | 0/4 | ENGINEER INPUT REQUIRED" in notes
    assert "PRELIMINARY - NOT FOR CONSTRUCTION" in notes
    q["basic_component_screen"]["counts"]["bearing_link"].update({"pass": 3, "fail": 1})
    assert "42/42 | 3/4 | 4/4 | FAIL 1 | INCOMPLETE 0" in connection_note_lines(report)


@pytest.mark.parametrize(("defect", "expected"), [(None, "PASS"), ("upper", "INCOMPLETE"), ("buckling", "FAIL")])
def test_extended_bearing_link_basic_screen(defect, expected):
    from app.services.calculators.roof_multiport_qualification import (
        basic_component_screen,
    )

    row = {"upper": {m: {"utilization_upper_bound": .2, "within_bound": True} for m in ("section", "weld")},
           "lower": {m: {"utilization_upper_bound": .3, "within_bound": True} for m in ("section", "weld")},
           "shaft_buckling_check": {"utilization": .1, "within_bound": True},
           "upper_weld_landing": {"required_radial_mm": 50., "available_radial_mm": 80., "within_bound": True},
           "lower_weld_landing": {"required_radial_mm": 50., "available_radial_mm": 75., "within_bound": True},
           "within_component_bounds": True}
    if defect == "upper":
        row.pop("upper_weld_landing")
    elif defect == "buckling":
        row["shaft_buckling_check"]["utilization"] = 1.01
    item = {"kind": "bearing_link", "component_shortfalls": [],
            "demand": {"component_checks": {"U": row}}}
    r = basic_component_screen({"bearing_link:B": item}, {"U"})
    assert r["items"]["bearing_link:B"]["status"] == expected
    assert not r["capacity_approval"]
    if defect is None:
        assert r["items"]["bearing_link:B"]["checked_ratios"] == 7
