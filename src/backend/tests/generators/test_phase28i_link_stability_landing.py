"""Conditional EC3 shaft buckling and real lower receiver geometry."""
import math
from copy import deepcopy

import pytest
from app.services.calculators.civil import circular_shaft_compression_buckling_check
from app.services.calculators.roof_bearing_link_mechanics import (
    lower_annular_weld_landing,
)
from app.services.calculators.roof_fitted_joints import frame_context
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from tests.generators.test_batch_b_source_dims import _make_supported_batch_b_input
from tests.helpers.roof_embedded_anchor_fit import proposed_edge_trial


def test_solid_shaft_curve_c_against_independent_hand_calculation():
    d, l, e, fy = 50., 2000., 210000., 335.
    a = math.pi*d*d/4
    i = math.pi*d**4/64
    ncr = math.pi**2*e*i/l**2
    lam = math.sqrt(a*fy/ncr)
    phi = (1+.49*(lam-.2)+lam**2)/2
    chi = (phi-math.sqrt(phi**2-lam**2))/lam**2
    r = circular_shaft_compression_buckling_check(d, 100., l, e, fy, 1.1, 200.)
    assert r["euler_critical_kn"] == pytest.approx(ncr/1000)
    assert r["resistance_kn"] == pytest.approx(chi*a*fy/1100)
    assert not r["within_bound"]
    assert not r["capacity_approval"]
    short = circular_shaft_compression_buckling_check(d, 100., 100., e, fy, 1., 100.)
    assert short["chi"] == pytest.approx(1.)
    assert short["within_bound"]


@pytest.mark.parametrize("value", [0., 99., float("nan"), True])
def test_invalid_effective_length(value):
    with pytest.raises(ValueError, match="CIVIL_RESISTANCE"):
        circular_shaft_compression_buckling_check(50., 100., value, 210000., 335., 1., 100.)


def test_offcentre_real_weld_landing():
    d = {"diameter_mm": 50., "lower_weld_position_allowance_mm": 2.,
         "strength_basis": {"welds": {"lower": {"throat_mm": 9.}}}}
    p = [[0.,0.,0.],[150.,0.,0.],[150.,150.,0.],[0.,150.,0.]]
    r = lower_annular_weld_landing(d, p, (75., 75., 0.))
    assert r["margin_mm"] == pytest.approx(75.-25.-9.*math.sqrt(2)-2.)
    assert r["within_bound"]
    assert not lower_annular_weld_landing(d, p, (35.,75.,0.))["within_bound"]


@pytest.mark.parametrize("flexible", [False, True])
def test_actual_four_links_stability_and_landing_replayed(flexible):
    trial, _ = proposed_edge_trial(20.)
    weld = {"throat_mm": 9., "weaker_part_fu_mpa": 470., "beta_w": .9, "gamma_m2": 1.25}
    strength = {"schema": "scaffold.civil.circular_link_resistance_basis/1",
                "basis_ref": "Conditional S355J2 D50 welded assembly comparison",
                "fy_mpa": 335., "gamma_m0": 1., "welds": {"upper": weld, "lower": deepcopy(weld)}}
    for link in trial["bearing_link_trial"]["links_by_column"].values():
        link.update(schema="scaffold.roof_vertical_bearing_link/4",
                    strength_basis=deepcopy(strength),
                    stability_basis={"basis_ref": "Conditional 200 mm effective-length comparison; actual restraint open",
                                     "effective_length_mm": 200., "gamma_m1": 1.},
                    lower_weld_position_allowance_mm=2.)
    if flexible:
        from tests.unit.test_phase28i_roof_embedded_plate_fem import plate_basis

        for seat in trial["seats_by_column"].values():
            seat["anchor_calculation"].update(
                schema="scaffold.roof_embedded_anchor_calculation/3", flexible_plate=plate_basis())
    data = _make_supported_batch_b_input(trial, contact_link_trial=True, weld_source=trial["weld_source"])
    plane, = data.dxf_composition.roof.planes
    ctx = frame_context(data.dxf_composition)
    r = validate_roof_frame_analysis(plane, ctx)
    assert len(r["bearing_links"]) == 4
    assert len(r["fitted_joints"]["nodes"]) == 42
    for link in r["bearing_links"].values():
        assert link["lower_weld_landing"]["margin_mm"] == pytest.approx(75.-25.-9.*math.sqrt(2)-2.)
        checks = link["section_resistance_check"]
        assert checks["schema"] == "scaffold.civil.circular_link_resistance_report/2"
        assert not checks["preliminary_source_complete"]
        for case, row in checks["combinations"].items():
            expected = max(0., link["axis_actions"][case][2], link["contact_node"]["reactions"][case][2])
            check = row["shaft_buckling_check"]
            assert check["compression_kn"] == pytest.approx(expected, abs=1e-8)
            assert check["within_bound"]
            if case == "STR_GRAVITY":
                assert expected > 0.
    if flexible:
        for contact in r["bearing_contact_demands"].values():
            calc = contact["anchor_contact_calculation"]
            assert calc["schema"] == "scaffold.roof_embedded_anchor_contact_calculation/3"
            assert not calc["preliminary_source_complete"]
            assert all("flexible_plate_check" in row for row in calc["cases"].values())
    props = plane["properties"]
    props["frame_analysis_report"] = r
    assert validate_roof_frame_analysis(plane, ctx) == r
    if flexible:
        return
    bad = deepcopy(plane)
    bad["properties"].pop("frame_analysis_report")
    for support in bad["properties"]["frame_analysis"]["supports"]:
        support["bearing_link"]["stability_basis"]["effective_length_mm"] = 10000.
    weak = validate_roof_frame_analysis(bad, ctx)
    assert weak["equilibrium"] == r["equilibrium"]
    assert weak["fitted_joints"]["bearing_links_outside_component_bounds"]
    assert not weak["fitted_joints"]["preliminary_source_complete"]
    print("LINK_STABILITY", {bid: max(row["shaft_buckling_check"]["utilization"]
        for row in link["section_resistance_check"]["combinations"].values())
        for bid,link in r["bearing_links"].items()})
    stale = deepcopy(plane)
    stale["properties"]["frame_analysis"]["supports"][0]["bearing_link"]["lower_weld_position_allowance_mm"] = 40.
    with pytest.raises(ValueError, match="saved analysis differs"):
        validate_roof_frame_analysis(stale, ctx)
