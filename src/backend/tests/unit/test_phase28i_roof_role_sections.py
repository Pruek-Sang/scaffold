"""Real mixed-section design and immutable replay; no assembly approval."""
import math
from copy import deepcopy

import pytest
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_framing_draft import (
    KEY,
    calculate_draft_gravity_reactions,
    propose_roof_framing,
    read_roof_framing_basis,
)

from tests.helpers.roof_member_search import member_search_declaration
from tests.unit.test_phase28i_roof_framing_draft import source

METHODS = ("axial_compression_rating", "section_bending_rating",
           "rhs_shear_basis", "rhs_member_stability_basis")


def mixed_profile():
    profile = next(p for p in member_search_declaration()["candidate_profiles"]
                   if p["profile_id"] == "RHS-PUBLISHED")
    profile["bearing_geometry"] = "horizontal_eave_bottom_overlap"
    section = {
        "kind": "rectangular_hollow_catalog", "profile_id": "HFRHS-100x50x10",
        "width_mm": 50., "depth_mm": 100., "material": "S355",
        "basis_ref": "Steel for Life HFRHS S355 UK v18 100x50x10, comparison",
        "area_m2": .00249, "iy_m4": 78.4e-8, "iz_m4": 259e-8, "j_m4": 209e-8,
    }
    methods = {key: deepcopy(profile["gravity_analysis"][key]) for key in METHODS}
    for row in methods.values():
        row.update(profile_id=section["profile_id"], basis_ref=section["basis_ref"])
    methods["rhs_shear_basis"]["wt_cm3"] = 53.6
    methods["axial_compression_rating"].update(
        axes={"local_y": {"buckling_length_m": 12., "table_length_m": 12., "resistance_kn": 11.},
              "local_z": {"buckling_length_m": 12., "table_length_m": 12., "resistance_kn": 35.6}},
        torsional_resistance_kn=884.)
    methods["section_bending_rating"].update(local_y_knm=14.7, local_z_knm=25.3,
        reduced_moment_row={"basis_ref": section["basis_ref"], "plastic_axial_resistance_kn": 884.,
                            "axial_ratio_limit": .1, "local_y_knm": 14.7, "local_z_knm": 25.3})
    methods["rhs_member_stability_basis"].update(section_class=1, local_y_buckling_moment_knm=14.7,
                                                 local_z_buckling_moment_knm=21.2)
    profile["member_sections_by_role"] = {"purlin": {"section": section, **methods}}
    return profile


@pytest.mark.parametrize("swap", [False, True])
def test_role_resize_recomputes_actual_section_resistance_mass_and_frozen_replay(swap):
    snapshot, _ = source(swap=swap)
    profile = mixed_profile()
    uniform = deepcopy(profile)
    uniform.pop("member_sections_by_role")
    old = propose_roof_framing(snapshot, uniform)
    before = deepcopy((snapshot, profile, old))
    resized = propose_roof_framing(snapshot, profile)
    plane, = resized["ancillary_geometry"]["roof_planes"]
    props = plane["properties"]
    layout = props["structure_layout"]
    sections = layout["catalog_sections_by_member"]
    assert set(sections) == {m["id"] for m in layout["members"]}
    assert "catalog_section" not in layout
    base = old["ancillary_geometry"]["roof_planes"][0]["properties"]["structure_layout"]["members"]
    assert [m["axis_mm"] for m in base] == [m["axis_mm"] for m in layout["members"]]
    report = calculate_draft_gravity_reactions(resized, read_roof_framing_basis(resized))["R1"]
    results = {m["member_id"]: m for m in report["members"]}
    mass = 0.
    for row in layout["members"]:
        key = row["id"]
        expected = (profile["member_sections_by_role"]["purlin"]["section"]
                    if row["role"] == "purlin" else profile["seed_section"])
        assert sections[key] == expected
        assert (row["width_mm"], row["depth_mm"]) == (expected["width_mm"], expected["depth_mm"])
        assert results[key]["section"]["area_m2"] == expected["area_m2"]
        case = results[key]["combinations"]["G"]
        assert "rhs_member_stability_check" in case
        if row["role"] == "purlin":
            assert case["uniaxial_section_bending_checks"]["y"]["resistance_knm"] == 14.7
        mass += math.dist(*row["axis_mm"])/1000 * expected["area_m2"] * profile["gravity_analysis"]["unit_weight_kn_m3"]
    assert report["equilibrium"]["G"]["applied_force_kn"][2] == pytest.approx(-(36+mass))
    assert resized[KEY]["roofs"][0]["candidate_volume_m3"] * profile["gravity_analysis"]["unit_weight_kn_m3"] == pytest.approx(mass)
    assert not report["capacity_approval"]
    assert not report.get("fitted_joints", {}).get("preliminary_source_complete", False)
    assert (snapshot, profile, old) == before
    assert read_roof_framing_basis(old)["declaration"] == uniform


@pytest.mark.parametrize("defect", ["wrong_role", "too_deep", "missing_rating", "wrong_rating", "no_seat"])
def test_bad_role_source_fails_closed(defect):
    snapshot, _ = source()
    profile = mixed_profile()
    roles = profile["member_sections_by_role"]
    if defect == "wrong_role":
        roles["eave_beam"] = roles.pop("purlin")
    elif defect == "too_deep":
        roles["purlin"]["section"]["depth_mm"] = 250.
    elif defect == "missing_rating":
        del roles["purlin"]["rhs_shear_basis"]
    elif defect == "wrong_rating":
        roles["purlin"]["rhs_shear_basis"]["profile_id"] = "WRONG"
    else:
        profile.pop("bearing_geometry")
    with pytest.raises(ValueError, match="member_sections_by_role"):
        propose_roof_framing(snapshot, profile)


def test_real_search_reanalyses_mixed_candidate():
    snapshot, _ = source()
    profile = mixed_profile()
    declaration = member_search_declaration()
    uniform = deepcopy(profile)
    uniform.pop("member_sections_by_role")
    uniform["profile_id"] = "UNIFORM"
    profile["profile_id"] = "MIXED"
    declaration["candidate_profiles"] = [profile, uniform]
    result = propose_roof_framing(snapshot, declaration)
    search = read_roof_framing_basis(result)["candidate_search"]
    candidates = {row["profile_id"]: row for row in search["outcomes"]}
    assert candidates["MIXED"]["analysis_sha256"] != candidates["UNIFORM"]["analysis_sha256"]
    assert candidates["MIXED"]["self_weight_kn"] < candidates["UNIFORM"]["self_weight_kn"]
    assert result[KEY]["capacity_approval"] is False


@pytest.mark.parametrize("defect", ["missing_member", "ambiguous_catalog", "mismatched_catalog"])
def test_frozen_mixed_catalog_cannot_be_rebound_to_wrong_section(defect):
    from app.services.calculators.roof_framing_draft import (
        _bearing_composition,
        _digest,
    )

    snapshot, _ = source()
    profile = mixed_profile()
    frozen = propose_roof_framing(snapshot, profile)
    roof, = frozen["ancillary_geometry"]["roof_planes"]
    props = roof["properties"]
    layout = props["structure_layout"]
    by_id = layout["catalog_sections_by_member"]
    key = next(row["id"] for row in layout["members"] if row["role"] == "purlin")
    if defect == "missing_member":
        del by_id[key]
    elif defect == "ambiguous_catalog":
        layout["catalog_section"] = deepcopy(profile["seed_section"])
    else:
        by_id[key] = deepcopy(profile["seed_section"])
    props["frame_analysis"]["structure_layout_sha256"] = _digest(layout)
    props["structure_bearings"]["structure_layout_sha256"] = _digest(layout)
    props["frame_analysis"]["bearing_source_sha256"] = _digest(props["structure_bearings"])
    roof["vertices"] = [point[:2] for point in props["solved_geometry"]["boundary_mm"]]
    ctx = _bearing_composition("F1", 0., snapshot["ancillary_geometry"]["columns"])
    with pytest.raises(ValueError, match="mixed catalog inventory|frozen catalog section"):
        validate_roof_frame_analysis(roof, ctx)
