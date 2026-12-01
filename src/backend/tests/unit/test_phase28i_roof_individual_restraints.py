"""Strict opt-in support declarations; no implied hardware qualification."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_framing_draft import _validate_gravity_profile
from tests.helpers.roof_member_search import member_search_declaration


def individual():
    profile = next(p for p in member_search_declaration()["candidate_profiles"]
                   if p["profile_id"] == "RHS-PUBLISHED")
    gravity = profile["gravity_analysis"]
    flags = gravity.pop("restraints")
    gravity["bearing_restraints_by_roof"] = {
        "R1": {"C1": {"basis_ref": "Declared trial", "restraints": flags}},
    }
    gravity["bearing_links_by_roof"] = {"R1": {"C1": {"trial": True}}}
    return gravity


def test_new_declaration_does_not_mutate_explicit_sources():
    source = individual()
    before = deepcopy(source)
    _validate_gravity_profile(source)
    assert source == before


@pytest.mark.parametrize("defect", [
    "ambiguous", "missing_links", "wrong_roof", "missing_basis",
    "invalid_flag", "all_free", "missing_column",
])
def test_invalid_individual_restraints_are_rejected(defect):
    source = individual()
    roof = source["bearing_restraints_by_roof"]["R1"]
    flags = roof["C1"]["restraints"]
    if defect == "ambiguous":
        source["restraints"] = deepcopy(flags)
    elif defect == "missing_links":
        source.pop("bearing_links_by_roof")
    elif defect == "wrong_roof":
        source["bearing_links_by_roof"]["R2"] = source["bearing_links_by_roof"].pop("R1")
    elif defect == "missing_basis":
        roof["C1"].pop("basis_ref")
    elif defect == "invalid_flag":
        flags["DX"] = 1
    elif defect == "all_free":
        flags.update(dict.fromkeys(flags, False))
    elif defect == "missing_column":
        roof.clear()
    with pytest.raises(ValueError, match="ROOF_FRAMING_DRAFT:gravity_analysis"):
        _validate_gravity_profile(source)
