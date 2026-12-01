"""Conditional embedment family: geometry and spring changes never inherit a rating."""
from copy import deepcopy
import math

import pytest

from app.services.calculators import roof_framing_draft as draft
from app.services.calculators import roof_shell_matrix_producer as producer
from app.services.calculators.roof_support_resize import prepare_contact_embedment


def seed_profile():
    ea = 200000. * math.pi * 10.**2 / 4.
    seat = {
        "plate_mm": [150., 150., 20.],
        "anchor_fit": {"stud_diameter_mm": 10., "total_depth_mm": 108.,
                       "stud_grid_mm": [66., 66.], "tolerances_mm": {"total_depth": 5.},
                       "cage": {"longitudinal_diameter_mm": 20.}},
        "anchor_calculation": {
            "schema": "scaffold.roof_embedded_anchor_calculation/3",
            "concrete_fck_mpa": 25., "concrete_E_mpa": 31000., "anchor_E_mpa": 200000.,
            "head_thickness_mm": 7., "head_thickness_bounds_mm": [7., 8.],
            "splitting_reinforcement": {"load_transfer_end_depth_mm": 300.},
            "flexible_plate": {"anchor_axial_n_mm": ea/101., "anchor_shear_n_mm": ea/(2.6*101.),
                               "concrete_normal_n_mm3": 31000./101.},
        },
    }
    return {"profile_id": "control", "gravity_analysis": {
        "assembly_seats_by_roof": {"R": {"C0": seat, "C1": deepcopy(seat)}},
        "multiport_joint_stiffness_by_roof": {"R": {"rows": ["unit control"]}},
        "multiport_qualification_catalog": [],
    }}


def seat(profile):
    return profile["gravity_analysis"]["assembly_seats_by_roof"]["R"]["C0"]


def test_depth_proposal_recomputes_comparison_springs_and_preserves_seed(monkeypatch):
    seed = seed_profile()
    saved = deepcopy(seed)
    calls = []
    raw = {k: {} for k in ("load_cases", "load_combinations", "roof_normal_pressure_transfer", "coupled_plate_contacts")}
    def propose(snapshot, profile):
        return {"ancillary_geometry": {"roof_planes": [{"id": "R", "properties": {"frame_analysis": raw}}]}}
    def rebind(snapshot, original, candidate, worker):
        assert original == saved
        assert "multiport_joint_stiffness_by_roof" not in candidate["gravity_analysis"]
        assert "multiport_qualification_catalog" not in candidate["gravity_analysis"]
        with pytest.raises(ValueError, match="changed local roof receiver"):
            worker({})
        calls.append(candidate)
        return deepcopy(candidate), {"R": []}
    monkeypatch.setattr(draft, "propose_roof_framing", propose)
    monkeypatch.setattr(producer, "prepare_changed_receiver_profile", rebind)
    result = prepare_contact_embedment({}, seed, 180.)
    assert seed == saved and len(calls) == 1
    a,b = seat(seed),seat(result)
    assert b["anchor_fit"]["total_depth_mm"] == 187.
    for k in ("stud_grid_mm", "tolerances_mm", "cage"):
        assert a["anchor_fit"][k] == b["anchor_fit"][k]
    assert a["plate_mm"] == b["plate_mm"]
    for k,v in a["anchor_calculation"]["flexible_plate"].items():
        assert b["anchor_calculation"]["flexible_plate"][k] == pytest.approx(v*101./180.)
    assert "not validated" in b["anchor_calculation"]["flexible_plate"]["basis_ref"]


@pytest.mark.parametrize("defect", ["stale_spring", "archived_rating", "too_deep", "no_increase", "wrong_concrete", "bar_conflict"])
def test_reject_unsafe_embedment_input(defect):
    seed = seed_profile()
    hef = 180.
    if defect == "stale_spring":
        seat(seed)["anchor_calculation"]["flexible_plate"]["anchor_axial_n_mm"] *= 2.
    elif defect == "archived_rating":
        seed["gravity_analysis"]["multiport_qualification_catalog"] = ["archived"]
    elif defect == "too_deep":
        hef = 250.
    elif defect == "no_increase":
        hef = 101.
    elif defect == "wrong_concrete":
        seat(seed)["anchor_calculation"]["concrete_fck_mpa"] = 40.
    else:
        seat(seed)["anchor_calculation"]["splitting_reinforcement"]["load_transfer_end_depth_mm"] = 190.
    with pytest.raises(ValueError, match="ROOF_SUPPORT_RESIZE"):
        prepare_contact_embedment({}, seed, hef)
