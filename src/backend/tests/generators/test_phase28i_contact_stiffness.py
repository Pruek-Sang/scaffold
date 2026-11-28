"""Bilateral contact stiffness replay on actual Batch B fitted geometry."""
from copy import deepcopy

import pytest
from app.services.calculators.roof_fitted_joints import frame_context
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_framing_draft import validate_contact_stiffness
from tests.generators.test_batch_b_source_dims import _make_supported_batch_b_input
from tests.helpers.roof_embedded_anchor_fit import proposed_edge_trial


def _source():
    return {"schema": "scaffold.roof_diagonal_contact_stiffness/1",
            "basis_ref": "Conditional gross axial support comparison, not a qualified contact law",
            "stiffness": {"DZ": 222222.22222222222}}


def _restraints():
    return dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True) | {"DZ": False}


@pytest.mark.parametrize("defect", ["fixed", "zero", "nan", "unknown", "empty", "no_basis"])
def test_invalid_stiffness(defect):
    source = _source()
    restraints = _restraints()
    if defect == "fixed":
        restraints["DZ"] = True
    elif defect == "zero":
        source["stiffness"]["DZ"] = 0.
    elif defect == "nan":
        source["stiffness"]["DZ"] = float("nan")
    elif defect == "unknown":
        source["stiffness"]["X"] = 100.
    elif defect == "empty":
        source["stiffness"] = {}
    else:
        source["basis_ref"] = ""
    with pytest.raises(ValueError, match="contact_stiffness"):
        validate_contact_stiffness(source, restraints, "contact_stiffness")


def test_batch_b_actual_contact_stiffness_changes_reanalysis_and_binds_frozen_source():
    trial, _ = proposed_edge_trial(20.)
    for link in trial["bearing_link_trial"]["links_by_column"].values():
        link["schema"] = "scaffold.roof_vertical_bearing_link/2"
    fixed_data = _make_supported_batch_b_input(trial, contact_link_trial=True, weld_source=trial["weld_source"])
    fixed_plane, = fixed_data.dxf_composition.roof.planes
    fixed_ctx = frame_context(fixed_data.dxf_composition)
    fixed = validate_roof_frame_analysis(fixed_plane, fixed_ctx)
    trial["bearing_link_trial"]["restraints_by_column"] = {
        cid: {"basis_ref": "Bilateral axial compliance comparison", "restraints": _restraints(),
              "contact_stiffness": _source()} for cid in trial["seats_by_column"]}
    data = _make_supported_batch_b_input(trial, contact_link_trial=True, weld_source=trial["weld_source"])
    plane, = data.dxf_composition.roof.planes
    ctx = frame_context(data.dxf_composition)
    report = validate_roof_frame_analysis(plane, ctx)
    assert len(report["bearing_links"]) == 4
    assert len(report["fitted_joints"]["nodes"]) == 42
    assert len(report["members"]) == 77
    assert report["source_sha256"] != fixed["source_sha256"]
    assert report["members"] != fixed["members"]
    for case, eq in report["equilibrium"].items():
        assert eq["applied_force_kn"] == pytest.approx(fixed["equilibrium"][case]["applied_force_kn"])
        assert eq["applied_moment_knm"] == pytest.approx(fixed["equilibrium"][case]["applied_moment_knm"])
    for bid, link in report["bearing_links"].items():
        assert link["contact_stiffness"] == _source()
        for case, row in link["contact_stiffness_reactions"].items():
            motion = link["contact_node"]["displacements"][case][2]
            reaction = link["contact_node"]["reactions"][case][2]
            assert row["DZ"] == pytest.approx(reaction, abs=1e-8)
            assert motion == pytest.approx(-reaction/_source()["stiffness"]["DZ"], abs=1e-10)
            assert fixed["bearing_links"][bid]["contact_node"]["displacements"][case][2] == 0.
        assert report["bearing_contact_demands"][bid]["embedded_contact_application_sha256"] != (
            fixed["bearing_contact_demands"][bid]["embedded_contact_application_sha256"])
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert validate_roof_frame_analysis(fixed_plane, fixed_ctx) == fixed
    plane["properties"]["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(plane, ctx) == report
    stale = deepcopy(plane)
    support = stale["properties"]["frame_analysis"]["supports"][0]
    support["contact_stiffness"]["stiffness"]["DZ"] *= 2.
    with pytest.raises(ValueError, match="saved analysis differs"):
        validate_roof_frame_analysis(stale, ctx)
    print("CONTACT_STIFFNESS_G_MM", {bid: link["contact_node"]["displacements"]["G"][2]*1000
                                      for bid, link in report["bearing_links"].items()})
