"""Actual receiver and surface source replay, not whole-joint qualification."""
import json
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_bearing_hub_refit import refit_bearing_hubs
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_receiver_geometry import (
    SCHEMA,
    refit_inset_candidate,
)
from tests.generators.test_phase28i_roof_pressure_zones import (
    _candidate as zoned_candidate,
)
from tests.generators.test_phase28i_solid_bearing_hub_refit import actual_refit_source


@pytest.fixture(scope="module")
def fitted():
    source, seed = actual_refit_source(pytest.MonkeyPatch())
    profile, solids = refit_bearing_hubs(seed, 220., longitudinal_axis=0)
    proposal = draft.propose_roof_framing(source, profile)
    plane, = proposal["ancillary_geometry"]["roof_planes"]
    plane = {**plane, "vertices": [p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]}
    raw = zoned_candidate(plane)["properties"]["frame_analysis"]
    g = profile["gravity_analysis"]
    g["normal_pressure_transfer_by_roof"] = {plane["id"]: raw["roof_normal_pressure_transfer"]}
    g["combinations"]["NORMAL_TRIAL"] = {"NORMAL_TRIAL": 1.}
    fixture = Path(__file__).parents[1]/"fixtures"/"phase28i_batch_b_net_hub_trial.json"
    old = json.loads(fixture.read_bytes())
    geoms = {r["node_id"]: r for r in old["net_shell_geometry"]}
    geoms.update({r["node_id"]: r for r in solids})
    receivers = {"schema": SCHEMA, "steel_density_kn_m3": g["unit_weight_kn_m3"],
                 "by_node": {nid: {"point_mm": r["point_mm"], "wall_thickness_mm": 12.,
                                   "receiving_faces": r["receiving_faces"]} for nid, r in geoms.items()}}
    original = deepcopy((source, profile, receivers))
    fitted_profile = refit_inset_candidate(source, profile, receivers, 100.)
    assert (source, profile, receivers) == original
    proposal = draft.propose_roof_framing(source, fitted_profile)
    plane, = proposal["ancillary_geometry"]["roof_planes"]
    plane = {**plane, "vertices": [p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]}
    context = draft._full_bearing_composition(proposal)
    return source, profile, receivers, fitted_profile, proposal, plane, context


def test_inset_geometry_full_surface_wrench_and_frozen_replay(fitted):
    source, profile, receivers, fitted_profile, proposal, plane, context = fitted
    saved = deepcopy((source, profile, receivers, fitted_profile, proposal, plane, context))
    report = validate_roof_frame_analysis(plane, context)
    assert len(report["members"]) == 77
    assert len(report["all_receiver_hubs"]["nodes"]) == 42
    assert report["all_receiver_hubs"]["receiver_count"] == 154
    assert len(report["bearing_links"]) == 4
    assert report["section_fit_check"]["passes"]
    assert not report["capacity_approval"]
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert len(report["fitted_joints"]["unrated_nodes"]) == 42
    assert draft.read_roof_framing_basis(proposal)["declaration"] == fitted_profile
    transfer = report["roof_normal_pressure_transfer"]
    assert transfer["attachment_count"] == 70
    assert transfer["edge_axis_inset_mm"] == 100.
    # Independent full projected rectangle and first moments, not shortened span.
    for case, q in transfer["projected_vertical_kn_m2_by_case"].items():
        f = np.array([0., 0., q*8.65*6.15])
        np.testing.assert_allclose(transfer["surface_resultants"][case]["force_kn"], f, atol=1e-9)
        np.testing.assert_allclose(transfer["surface_resultants"][case]["moment_knm"],
                                   np.cross([4.25, 3., 0.], f), atol=1e-8)
    eq = report["equilibrium"]["NORMAL_TRIAL"]
    expected = np.zeros(6)
    for x0, x1, y, pressure, sign in [(-.075, 4.5, 1.4625, 1.5, -1),
                                      (4.5, 8.575, 1.4625, -.25, -1),
                                      (-.075, 8.575, 4.5375, .5, 1)]:
        normal = np.array([0., sign*.5, np.sqrt(3)/2])
        force = pressure*(x1-x0)*3.075/(np.sqrt(3)/2)*normal
        point = np.array([(x0+x1)/2, y, 6+1.5375/np.sqrt(3)])
        expected += np.r_[force, np.cross(point, force)]
    np.testing.assert_allclose(np.r_[eq["applied_force_kn"], eq["applied_moment_knm"]], expected, atol=1e-8)
    for row in report["equilibrium"].values():
        assert max(map(abs, row["residual_force_kn"]+row["residual_moment_knm"])) < 1e-6
    replay = deepcopy(plane)
    replay["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(replay, context) == report
    assert (source, profile, receivers, fitted_profile, proposal, plane, context) == saved


@pytest.mark.parametrize("defect,pattern", [
    ("node", "every actual joint"),
    ("mass", "mass, centroid"),
    ("face", "receiver rectangle"),
    ("weld", "flat face"),
    ("missing_source", "requires verified physical receivers"),
    ("missing_pressure", "requires verified physical receivers"),
])
def test_inset_physical_source_rejects_tampering(fitted, defect, pattern):
    *_, plane, context = fitted
    plane = deepcopy(plane)
    raw = plane["properties"]["frame_analysis"]
    nodes = raw["all_receiver_hubs"]["by_node"]
    if defect == "node":
        del nodes["N0000"]
    elif defect == "mass":
        joint = next(j for j in raw["joint_self_weight"]["joints"] if j["node_id"] == "N0000")
        hub = next(c for c in joint["components"] if c["id"].endswith(":net-miter-hub"))
        hub["volume_mm3"] *= .99
    elif defect == "face":
        nodes["N0000"]["receiving_faces"][0]["corners_mm"][0][0] += 1.
    elif defect == "weld":
        detail = next(d for d in raw["connection_end_details"] if d["point_mm"] == nodes["N0000"]["point_mm"])
        detail["fillet_weld_group"]["segments_mm"][0]["points_mm"][0][0] += 1.
    elif defect == "missing_source":
        del raw["all_receiver_hubs"]
    else:
        del raw["roof_normal_pressure_transfer"]
    with pytest.raises(ValueError, match=pattern):
        validate_roof_frame_analysis(plane, context)


def test_inset_source_rejects_changed_projected_load(fitted):
    source, _, _, profile, *_ = fitted
    p = deepcopy(profile)
    pressure, = p["gravity_analysis"]["normal_pressure_transfer_by_roof"].values()
    pressure["projected_vertical_kn_m2_by_case"]["ROOF_LIVE"] *= .9
    with pytest.raises(ValueError, match="exactly match"):
        draft.propose_roof_framing(source, p)


def test_inset_candidate_search_compares_surface_not_attachment_coordinates(fitted):
    from app.services.calculators.roof_framing_search import (
        ASSEMBLY_SCHEMA,
        validate_search_declaration,
    )
    from tests.helpers.roof_member_search import member_search_declaration

    source, seed, receivers, first, *_ = fitted
    second = refit_inset_candidate(source, seed, receivers, 125.)
    declaration = member_search_declaration()
    declaration.update(schema=ASSEMBLY_SCHEMA, candidate_profiles=[first, second],
                       strength_combinations=["STR_GRAVITY", "UP"],
                       serviceability_combinations=["G", "UP", "NORMAL_TRIAL"])
    assert validate_search_declaration(declaration) == declaration
    changed = deepcopy(declaration)
    pressure, = changed["candidate_profiles"][1]["gravity_analysis"]["normal_pressure_transfer_by_roof"].values()
    pressure["cases"]["NORMAL_TRIAL"]["pressure_zones"]["F1_WEST"]["c_external"] *= .9
    with pytest.raises(ValueError, match="loads and combinations must be identical"):
        validate_search_declaration(changed)
