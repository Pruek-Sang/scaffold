"""Actual raised receiver replay, with independently retained full roof surface."""
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_receiver_geometry import refit_inset_candidate
from tests.generators.test_phase28i_receiver_inset import fitted as inset_fixture

fitted = inset_fixture


@pytest.fixture(scope="module")
def raised_trial(fitted):
    source, _, _, base, *_ = fitted
    original = deepcopy(base)
    receivers, = base["gravity_analysis"]["all_receiver_hubs_by_roof"].values()
    profile = refit_inset_candidate(source,base,receivers,100.,lift_mm=180.,
                                    shaft_diameter_mm=80.,shaft_pocket_mm=220.)
    assert base == original
    prop = draft.propose_roof_framing(source,profile)
    report, = draft.calculate_draft_gravity_reactions(prop,prop[draft.KEY]).values()
    plane, = prop["ancillary_geometry"]["roof_planes"]
    plane = {**plane,"vertices":[p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]}
    return source,profile,plane,draft._full_bearing_composition(prop),report


def test_actual_raised_shaft_load_path_and_replay(raised_trial,fitted):
    _, profile, plane, context, report = raised_trial
    *_, base_plane, base_context = fitted
    base = validate_roof_frame_analysis(base_plane,base_context)
    assert len(report["members"]) == 77
    assert len(report["all_receiver_hubs"]["nodes"]) == 42
    assert report["all_receiver_hubs"]["receiver_count"] == 154
    assert len(report["bearing_links"]) == 4
    assert report["section_fit_check"]["passes"]
    assert not report["capacity_approval"]
    assert len(report["fitted_joints"]["unrated_nodes"]) == 42
    assert profile["frame_axis_lift_mm"] == 180.
    for bearing in plane["properties"]["structure_bearings"]["bearings"]:
        assert bearing["seat_below_axis_mm"] == 280.
        assert bearing["assembly_seat"]["schema"].endswith("/4")
        assert bearing["assembly_seat"]["recess_width_mm"] == 220.
        assert bearing["seat_footprint"]["minimum_head_clearance_mm"] == 10.
    for case in base["roof_normal_pressure_transfer"]["surface_resultants"]:
        for k in ("force_kn","moment_knm"):
            np.testing.assert_allclose(report["roof_normal_pressure_transfer"]["surface_resultants"][case][k],
                                       base["roof_normal_pressure_transfer"]["surface_resultants"][case][k],
                                       rtol=1e-10,atol=1e-8)
    for row in report["equilibrium"].values():
        assert max(map(abs,row["residual_force_kn"]+row["residual_moment_knm"])) < 1e-6
    frozen = deepcopy(plane)
    frozen["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(frozen,context) == report


def test_raised_seat_requires_complete_solid_receivers(raised_trial):
    _, _, plane, context, _ = raised_trial
    bad = deepcopy(plane)
    del bad["properties"]["frame_analysis"]["all_receiver_hubs"]
    with pytest.raises(ValueError,match="complete raised frame"):
        validate_roof_frame_analysis(bad,context)


def test_raised_refit_rejects_unbounded_shaft(fitted):
    source, _, _, base, *_ = fitted
    receivers, = base["gravity_analysis"]["all_receiver_hubs_by_roof"].values()
    with pytest.raises(ValueError,match="bounded receiver family"):
        refit_inset_candidate(source,base,receivers,100.,lift_mm=180.,
                              shaft_diameter_mm=120.,shaft_pocket_mm=220.)