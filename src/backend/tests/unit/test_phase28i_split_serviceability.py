"""Serviceability demand separation must never bypass the legacy verdict."""
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators.roof_framing_search import _member_screen
from app.services.calculators.roof_multiport_reanalysis import outboard_port_demands

from tests.helpers.roof_member_search import member_search_declaration


def test_actual_port_projection_and_support_reference_are_distinct():
    positions = {"a": [0., 0., 10.], "b": [0., 100., 10.],
                 "c": [100., 0., 10.], "d": [100., 100., 10.],
                 "e": [500., 50., 20.], "f": [400., 10., 20.]}
    roots = dict(zip("ABCD", "abcd", strict=True))
    u = dict(zip(positions, ([0., 0., z] for z in (-1., -2., -3., -5., -10., -11.)), strict=True))
    out = outboard_port_demands(positions, u, roots)
    assert set(out) == {"x_max"}
    row = out["x_max"]
    assert row["maximum_port_projection_mm"] == 400.
    assert row["farthest_port"] == "e"
    assert row["maximum_absolute_vertical_mm"] == 11.
    assert row["absolute_port"] == "f"
    assert row["maximum_root_relative_vertical_mm"] == 8.
    assert row["relative_port"] == "f" and row["relative_root_port"] == "c"
    # Whole-system translation must not reduce the relative deformation.
    translated = {k: (np.asarray(v)+[4., 5., -7.]).tolist() for k, v in u.items()}
    shifted = outboard_port_demands(positions, translated, roots)["x_max"]
    assert shifted["maximum_root_relative_vertical_mm"] == 8.
    assert shifted["maximum_absolute_vertical_mm"] == 18.


def test_outboard_invalid_or_incomplete_inventory_is_not_silent():
    p = {"a": [0., 0., 0.], "b": [100., 0., 0.]}
    u = {k: [0., 0., 0.] for k in p}
    with pytest.raises(ValueError, match="complete physical ports"):
        outboard_port_demands(p, u, {"A": "missing"})
    with pytest.raises(ValueError, match="complete physical ports"):
        outboard_port_demands(p, {"a": u["a"]}, {"A": "a"})
    p["b"][0] = float("nan")
    with pytest.raises(ValueError, match="finite bounded matrix"):
        outboard_port_demands(p, u, {"A": "a"})


def screen_fixture():
    # Isolated policy test with a declared demand record. These are not
    # qualification records. The real frame replay is tested separately.
    row = {"linear_section_interaction": {"utilization_upper_bound": .1, "within_table": True},
           "rhs_shear_torsion_screen": {"sum_of_absolute_ratios": .1},
           "rhs_member_stability_check": {"equation_6_61_upper_bound": .1,
                                          "equation_6_62_upper_bound": .1,
                                          "within_table_and_factor_bounds": True},
           "local_dx_range_m": [.012, .012],
           "local_dy_range_m": [0., 0.],
           "local_dz_range_m": [0., 0.]}
    member = {"member_id": "body", "span_m": .5, "combinations": {"G": row}}
    report = {"members": [member], "bearing_contact_demands": {},
              "multiport_reanalysis": {"members": [deepcopy(member)]}}
    declaration = member_search_declaration()
    return report, declaration


@pytest.mark.parametrize("local_mm,absolute_mm,action", [
    (0., 12., "resolve_combined_absolute_span_criterion_before_more_resize"),
    (6., 12., "investigate_local_member_flexure"),
    (0., 60., "investigate_global_frame_and_support_motion"),
    (0., 2., "establish_project_overhang_support_and_cladding_limits"),
])
def test_diagnostic_routing_does_not_change_status_or_ratio(local_mm, absolute_mm, action):
    r, decl = screen_fixture()
    row = r["multiport_reanalysis"]["members"][0]["combinations"]["G"]
    row["local_dx_range_m"] = [absolute_mm/1000.]*2
    baseline = _member_screen({"roof": r}, decl)
    row["relative_deflection_diagnostics"] = {"body_span_m": .5, "transverse_upper_bound_m": local_mm/1000.}
    r["multiport_reanalysis"]["serviceability_diagnostics"] = {
        "cases": {"G": {"supports": {}, "outboard_ports": {}}}}
    trial = _member_screen({"roof": r}, decl)
    diag = trial.pop("split_serviceability_diagnostics")["roof"]
    assert trial == baseline
    assert diag["next_design_action"] == action
    assert diag["legacy_combined_ratio"] == pytest.approx(absolute_mm/5.)
    assert diag["local_cut_body_chord_trial"]["trial_utilization"] == pytest.approx(local_mm/5.)
    assert diag["global_member_absolute_cap_trial"]["trial_utilization"] == pytest.approx(absolute_mm/50.)
    assert not diag["capacity_approval"]
    if absolute_mm > 5.:
        assert "member_displacement_shortfall" in trial["reasons"]
    row["relative_deflection_diagnostics"]["body_span_m"] = 1.
    with pytest.raises(ValueError, match="actual cut-body chord demand"):
        _member_screen({"roof": r}, decl)
