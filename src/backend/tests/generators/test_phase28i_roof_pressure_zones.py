"""Nonuniform roof pressure zones: analytic wrench and source rejection.

Calibration pressures only; this does not select a site wind standard.
"""
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators.roof_fitted_joints import frame_context
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from tests.generators.test_batch_b_source_dims import _make_supported_batch_b_input
from tests.generators.test_phase28i_roof_normal_pressure_transfer import (
    _pressure_source,
)


def _zone(face, bounds, outward):
    return {
        "face_id": face,
        "projected_bounds_mm": bounds,
        "q_external_kn_m2": 1.,
        "c_external": -outward,
        "q_opposite_kn_m2": 0.,
        "c_opposite": 0.,
        "basis_ref": "Independent rectangular patch calibration",
    }


def _candidate(plane):
    plane = deepcopy(plane)
    props = plane["properties"]
    props.pop("frame_analysis_report", None)
    source = _pressure_source(plane)
    source["schema"] = "scaffold.roof_normal_pressure_transfer/3"
    source["cases"]["NORMAL_TRIAL"] = {
        "basis_ref": "Piecewise pressure calibration, not site wind",
        "pressure_zones": {
            "F1_WEST": _zone("F1", [-75., -75., 4500., 3000.], 1.5),
            "F1_EAST": _zone("F1", [4500., -75., 8575., 3000.], -.25),
            "F2_ALL": _zone("F2", [-75., 3000., 8575., 6075.], .5),
        },
    }
    frame = props["frame_analysis"]
    frame["roof_normal_pressure_transfer"] = source
    frame["load_cases"].append("NORMAL_TRIAL")
    frame["load_combinations"]["NORMAL_TRIAL"] = {"NORMAL_TRIAL": 1.}
    return plane


def test_nonuniform_zones_reach_actual_frame_and_replay():
    data = _make_supported_batch_b_input()
    composition = data.dxf_composition
    plane, = composition.roof.planes
    candidate = _candidate(plane)
    context = frame_context(composition)
    report = validate_roof_frame_analysis(candidate, context)
    # Independent integration of three rectangles at actual 30 degree pitch.
    # Datum of the retained fixture: lower surface elevation z=6 at eaves.
    expected = np.zeros(6)
    for x0, x1, y, p, sign in [(-.075, 4.5, 1.4625, 1.5, -1),
                               (4.5, 8.575, 1.4625, -.25, -1),
                               (-.075, 8.575, 4.5375, .5, 1)]:
        normal = np.array([0., sign*.5, np.sqrt(3)/2])
        force = p*(x1-x0)*3.075/(np.sqrt(3)/2)*normal
        point = np.array([(x0+x1)/2, y, 6+1.5375/np.sqrt(3)])
        expected += np.r_[force, np.cross(point, force)]
    eq = report["equilibrium"]["NORMAL_TRIAL"]
    np.testing.assert_allclose(np.r_[eq["applied_force_kn"], eq["applied_moment_knm"]],
                               expected, atol=1e-8)
    np.testing.assert_allclose(eq["residual_force_kn"], 0., atol=1e-7)
    np.testing.assert_allclose(eq["residual_moment_knm"], 0., atol=1e-7)
    transfer = report["roof_normal_pressure_transfer"]
    assert transfer["computed_outward_kn_m2_by_case"]["NORMAL_TRIAL"] == {
        "F1_WEST": 1.5, "F1_EAST": -.25, "F2_ALL": .5}
    assert not transfer["capacity_approval"]
    assert not report["fitted_joints"]["preliminary_source_complete"]
    candidate["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(candidate, context) == report
    candidate["properties"]["frame_analysis"]["roof_normal_pressure_transfer"]["cases"][
        "NORMAL_TRIAL"]["pressure_zones"]["F1_WEST"]["c_external"] = -2.
    with pytest.raises(ValueError, match="saved analysis differs"):
        validate_roof_frame_analysis(candidate, context)


@pytest.mark.parametrize("mode,match", [
    ("overlap", "overlap"), ("hole", "cover"), ("outside", "outside"),
    ("wrong_face", "outside"), ("missing_face", "cover"), ("reversed", "bounds"),
    ("bad_id", "source reference"), ("negative_q", "velocity pressures"),
])
def test_zones_reject_bad_geometry(mode, match):
    data = _make_supported_batch_b_input()
    composition = data.dxf_composition
    plane, = composition.roof.planes
    candidate = _candidate(plane)
    zones = candidate["properties"]["frame_analysis"]["roof_normal_pressure_transfer"]["cases"][
        "NORMAL_TRIAL"]["pressure_zones"]
    if mode == "overlap":
        zones["F1_EAST"]["projected_bounds_mm"][0] = 4400.
        zones["F1_EAST"]["projected_bounds_mm"][2] = 8475.
    elif mode == "hole":
        zones["F1_EAST"]["projected_bounds_mm"][0] = 4600.
    elif mode == "outside":
        zones["F1_EAST"]["projected_bounds_mm"][2] = 8675.
    elif mode == "wrong_face":
        zones["F1_EAST"]["face_id"] = "F2"
    elif mode == "missing_face":
        del zones["F2_ALL"]
    elif mode == "reversed":
        zones["F1_EAST"]["projected_bounds_mm"][0] = 9000.
    elif mode == "bad_id":
        zones[123] = zones.pop("F1_EAST")
    elif mode == "negative_q":
        zones["F1_EAST"]["q_external_kn_m2"] = -1.
    with pytest.raises(ValueError, match=match):
        validate_roof_frame_analysis(candidate, frame_context(composition))

def test_pressure_zone_wrenches_cover_all_actual_joints_and_cad_readback():
    from tests.generators.test_batch_b_source_dims import (
        _auxiliary_failure_summary,
        _generate_zip,
        declared_placement_hash,
        verify_dxf_zip_quality,
    )

    data = _make_supported_batch_b_input()
    composition = data.dxf_composition
    plane, = composition.roof.planes
    candidate = _candidate(plane)
    report = validate_roof_frame_analysis(candidate, frame_context(composition))
    nodes = report["fitted_joints"]["nodes"]
    assert len(nodes) == 42
    assert sum(len(node["ends"]) for node in nodes.values()) == 154
    assert sum("bearing" in node for node in nodes.values()) == 4
    for node in nodes.values():
        centre = np.asarray(node["point_mm"])/1000.
        total = np.zeros(6)
        for end in node["ends"]:
            wrench = np.asarray(end["actions"]["NORMAL_TRIAL"])
            arm = np.asarray(end["face_mm"])/1000. - centre
            total += np.r_[wrench[:3], wrench[3:] + np.cross(arm, wrench[:3])]
        if "bearing" in node:
            bearing = node["bearing"]
            wrench = np.asarray(bearing["actions"]["NORMAL_TRIAL"])
            arm = np.asarray(bearing.get("action_datum_mm", bearing["contact_mm"]))/1000. - centre
            total += np.r_[wrench[:3], wrench[3:] + np.cross(arm, wrench[:3])]
        np.testing.assert_allclose(total, 0., atol=1e-7)
    # Actual delivered ZIP is still RED for genuinely missing ratings.
    plane["properties"] = deepcopy(candidate["properties"])
    plane["properties"]["frame_analysis_report"] = report
    model_hash = declared_placement_hash(composition)
    for device in composition.devices:
        device.source_ref["source_model_hash"] = model_hash
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    gaps = _auxiliary_failure_summary(result)
    assert set(gaps) == {"ELEV-SOUTH", "ELEV-NORTH", "ELEV-WEST", "ELEV-EAST", "ROOF-PLAN"}
    assert "ROOF_STRUCTURE_NEEDS_DATA" in gaps["ROOF-PLAN"]["missing_sources"]


@pytest.mark.parametrize("swap", [False, True])
def test_zones_in_new_run_frozen_design(swap):
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions,
        propose_roof_framing,
        read_roof_framing_basis,
    )
    from tests.helpers.roof_member_search import member_search_declaration
    from tests.unit.test_phase28i_roof_framing_draft import source as make_roof

    snapshot, _ = make_roof(swap=swap)
    original = deepcopy(snapshot)
    profile = member_search_declaration()["candidate_profiles"][-1]
    gravity = profile["gravity_analysis"]
    baseline = propose_roof_framing(snapshot, profile)
    plane, = baseline["ancillary_geometry"]["roof_planes"]
    gravity["section_fit_by_roof"] = {"R1": {
        "schema": "scaffold.roof_member_section_fit/2",
        "basis_ref": "Analytical fitted body station calibration",
        "cuts": {row["id"]: {"start_mm": 0., "end_mm": 0.}
                 for row in plane["properties"]["structure_layout"]["members"]},
    }}
    baseline = propose_roof_framing(snapshot, profile)
    plane, = baseline["ancillary_geometry"]["roof_planes"]
    old = calculate_draft_gravity_reactions(baseline, read_roof_framing_basis(baseline))["R1"]
    declaration = _pressure_source(plane)
    declaration["schema"] = "scaffold.roof_normal_pressure_transfer/3"
    zones = {}
    expected = np.zeros(6)
    for face in plane["properties"]["solved_geometry"]["faces"]:
        pts = np.asarray(face["vertices_mm"])
        normal = np.asarray(face["normal"])
        xmin, ymin = pts[:, :2].min(axis=0)
        xmax, ymax = pts[:, :2].max(axis=0)
        along = int(swap)
        for index, pressure in enumerate((1.25, -.5)):
            low, high = np.array([xmin, ymin]), np.array([xmax, ymax])
            mid = (low[along]+high[along])/2
            if index == 0:
                high[along] = mid
            else:
                low[along] = mid
            zones[f"{face['id']}-{index}"] = _zone(
                face["id"], [*low.tolist(), *high.tolist()], pressure)
            xy = (low+high)/2
            z = pts[0, 2] - np.dot(normal[:2], xy-pts[0, :2])/normal[2]
            force = pressure*np.prod(high-low)/(1e6*normal[2])*normal
            expected += np.r_[force, np.cross(np.r_[xy, z]/1000., force)]
    declaration["cases"]["NORMAL_TRIAL"] = {
        "basis_ref": "Rectangular zone calibration, not wind design", "pressure_zones": zones,
    }
    gravity["normal_pressure_transfer_by_roof"] = {"R1": declaration}
    gravity["combinations"]["NORMAL_TRIAL"] = {"NORMAL_TRIAL": 1.}
    frozen = propose_roof_framing(snapshot, profile)
    basis = read_roof_framing_basis(frozen)
    report = calculate_draft_gravity_reactions(frozen, basis)["R1"]
    eq = report["equilibrium"]["NORMAL_TRIAL"]
    np.testing.assert_allclose(np.r_[eq["applied_force_kn"], eq["applied_moment_knm"]],
                               expected, atol=1e-8)
    assert snapshot == original
    assert basis["declaration"] == profile
    assert calculate_draft_gravity_reactions(baseline, read_roof_framing_basis(baseline))["R1"] == old
    assert not report["fitted_joints"]["preliminary_source_complete"]
