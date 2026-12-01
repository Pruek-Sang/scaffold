"""Physical faceted-pocket resize, unchanged loads and fail-closed search."""
import json
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_bearing_hub_refit import (
    RELIEF_SCHEMA,
    pocket_planes,
    refit_corner_relief,
)
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_framing_search import (
    ASSEMBLY_SCHEMA,
    _expanded_candidates,
    search_roof_framing,
    validate_search_declaration,
)
from tests.generators.test_phase28i_receiver_inset import fitted as inset_fixture
from tests.helpers.roof_member_search import member_search_declaration

fitted = inset_fixture


def test_faceted_relief_contains_entire_clear_square():
    q = pocket_planes(185., 185., 12.)
    assert q.shape == (17,4)
    vertices = np.array([[x,y,z] for x in (-185.,185.) for y in (-185.,185.) for z in (-300.,0.)])
    assert np.max(vertices@q[:,:3].T+q[:,3]) < 1e-9
    np.testing.assert_allclose(q[0], [1.,0.,0.,-197.], atol=1e-9)
    assert np.max(np.array([198.,0.,-50.])@q[:,:3].T+q[:,3]) > 0.
    assert np.max(np.array([0.,0.,1.])@q[:,:3].T+q[:,3]) > 0.
    with pytest.raises(ValueError, match="square clear pocket"):
        pocket_planes(185.,180.,12.)
    with pytest.raises(ValueError, match="bounded"):
        pocket_planes(185.,185.,19.)


@pytest.fixture(scope="module")
def relief_trial(fitted):
    source, _, _, base, *_ = fitted
    saved = deepcopy(base)
    candidate = refit_corner_relief(base,12.)
    assert base == saved
    proposal = draft.propose_roof_framing(source,candidate)
    report, = draft.calculate_draft_gravity_reactions(proposal,proposal[draft.KEY]).values()
    plane, = proposal["ancillary_geometry"]["roof_planes"]
    plane = {**plane,"vertices":[p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]}
    return source, base, candidate, plane, draft._full_bearing_composition(proposal), report


def test_actual_relief_rebuilds_complete_geometry_and_wrenches(relief_trial, fitted):
    _, base, candidate, plane, context, report = relief_trial
    _, _, _, _, _, base_plane, base_context = fitted
    original = validate_roof_frame_analysis(base_plane,base_context)
    assert len(report["members"]) == 77
    assert len(report["all_receiver_hubs"]["nodes"]) == 42
    assert report["all_receiver_hubs"]["receiver_count"] == 154
    assert len(report["bearing_links"]) == 4
    assert report["section_fit_check"]["passes"]
    assert report["solid_bearing_hubs"]["schema"] == RELIEF_SCHEMA
    assert not report["capacity_approval"] and not report["fitted_joints"]["preliminary_source_complete"]
    old = base["gravity_analysis"]
    new = candidate["gravity_analysis"]
    assert new["combinations"] == old["combinations"]
    assert new["bearing_links_by_roof"] == old["bearing_links_by_roof"]
    for hub in report["solid_bearing_hubs"]["hubs"]:
        assert hub["faceted_corner_relief_mm"] == 12.
        assert len(hub["pocket_planes_local"]) == 17
        assert hub["net_hub_volume_mm3"] > 0.
    actual = report["roof_normal_pressure_transfer"]["surface_resultants"]
    previous = original["roof_normal_pressure_transfer"]["surface_resultants"]
    assert set(actual) == set(previous)
    for case in actual:
        for key in ("force_kn","moment_knm"):
            np.testing.assert_allclose(actual[case][key],previous[case][key],rtol=1e-10,atol=1e-8)
    for row in report["equilibrium"].values():
        assert max(map(abs,row["residual_force_kn"]+row["residual_moment_knm"])) < 1e-6
    frozen = deepcopy(plane)
    frozen["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(frozen,context) == report


@pytest.mark.parametrize("defect,match",[
    ("relief","mass or centroid differs|consumes actual receiving"),
    ("mass","mass or centroid differs"),
    ("missing_receivers","complete actual receiver verification"),
])
def test_relief_tampering_fails_closed(relief_trial,defect,match):
    *_, plane, context, _ = relief_trial
    plane = deepcopy(plane)
    raw = plane["properties"]["frame_analysis"]
    if defect == "relief":
        next(iter(raw["solid_bearing_hubs"]["by_column"].values()))["faceted_corner_relief_mm"] = 5.
    elif defect == "mass":
        row = next(c for j in raw["joint_self_weight"]["joints"] if j["node_id"] == "N0023"
                   for c in j["components"] if c["id"] == "N0023:net-miter-hub")
        row["volume_mm3"] *= .95
    else:
        del raw["all_receiver_hubs"]
    with pytest.raises(ValueError,match=match):
        validate_roof_frame_analysis(plane,context)


def test_actual_search_rebuilds_and_rejects_incomplete_qualification(relief_trial):
    source, base, *_ = relief_trial
    declaration = member_search_declaration()
    declaration.update(schema=ASSEMBLY_SCHEMA,candidate_profiles=[base],
                       corner_relief_options_mm=[12.],strength_combinations=["STR_GRAVITY","UP"],
                       serviceability_combinations=["G","UP","NORMAL_TRIAL"])
    assert validate_search_declaration(declaration) == declaration
    expanded = _expanded_candidates(declaration)
    assert len(expanded) == 2 and expanded[0] == base
    assert expanded[1]["profile_id"].endswith("--relief-12.0")
    with pytest.raises(ValueError,match="candidate_search.exhausted") as exc:
        search_roof_framing(source,declaration)
    outcomes = json.loads(str(exc.value).split("candidate_search.exhausted: ",1)[1])
    assert len(outcomes) == 2
    assert all(r["status"] == "rejected" and "analysis_sha256" in r for r in outcomes)
    assert all("assembly_rating_source_missing" in r["reasons"] for r in outcomes)
    assert len({r["analysis_sha256"] for r in outcomes}) == 2
    bad = deepcopy(declaration)
    bad["corner_relief_options_mm"] = [12.,12.]
    with pytest.raises(ValueError,match="bounded distinct"):
        validate_search_declaration(bad)
