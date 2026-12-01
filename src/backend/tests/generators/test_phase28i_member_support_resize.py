"""Same-envelope catalog resizing on the original physical assembly."""
import json
import math
from copy import deepcopy

import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_framing_search import (
    MEMBER_SUPPORT_RESIZE_SCHEMA,
    validate_search_declaration,
)
from app.services.calculators.roof_member_resize import expand_member_variants
from tests.generators.test_phase28i_roof_flexible_plate_contact import _candidate
from tests.generators.test_phase28i_splitting_reinforcement import reinforcement
from tests.generators.test_phase28i_support_stack_coupling import (
    COUPLED_SCHEMA,
    stack_basis,
)
from tests.helpers.roof_member_search import member_search_declaration


def catalog_option(seed, thickness, mass, area, iy, iz, j, wt, minor, major,
                   buckling_minor, buckling_major, axial_minor, axial_major, axial):
    # Retained Steel for Life hot-finished RHS UK v18 table rows:
    # section properties, bending, compression, axial force & bending.
    # 12 m table values, conditional trial; no Thai method/approval claim.
    name = f"HFRHS-200x100x{thickness:g}"
    ref = "Steel for Life HFRHS 200x100 S355 EC3 UK v18, 12 m comparison; nominal trial"
    section = deepcopy(seed["seed_section"])
    section.update(profile_id=name, area_m2=area*1e-4, iy_m4=iy*1e-8,
                   iz_m4=iz*1e-8, j_m4=j*1e-8, basis_ref=ref)
    gravity = seed["gravity_analysis"]
    methods = {k: deepcopy(gravity[k]) for k in ("rhs_shear_basis", "rhs_member_stability_basis",
                "section_bending_rating", "axial_compression_rating")}
    for row in methods.values():
        row.update(profile_id=name, basis_ref=ref)
    methods["rhs_shear_basis"].update(wt_cm3=wt)
    methods["rhs_member_stability_basis"].update(
        local_y_buckling_moment_knm=buckling_minor, local_z_buckling_moment_knm=buckling_major)
    methods["section_bending_rating"].update(local_y_knm=minor, local_z_knm=major)
    methods["section_bending_rating"]["reduced_moment_row"].update(
        basis_ref=ref, plastic_axial_resistance_kn=axial, local_y_knm=minor, local_z_knm=major)
    methods["axial_compression_rating"]["axes"]["local_y"]["resistance_kn"]=axial_minor
    methods["axial_compression_rating"]["axes"]["local_z"]["resistance_kn"]=axial_major
    methods["axial_compression_rating"]["torsional_resistance_kn"]=axial
    return {"id": f"T{str(thickness).replace('.', '_')}", "section": section,
            "wall_thickness_mm": thickness, "outer_corner_radius_mm": 2*thickness,
            "mass_kg_m": mass, "material_basis_ref": ref+"; nominal 2t outer radius, verify product",
            "member_methods": methods}


def test_actual_catalog_member_support_resize_full_frame(monkeypatch):
    original = draft.propose_roof_framing
    captured = []
    def record(source, profile):
        if not captured:
            captured.append((deepcopy(source), deepcopy(profile)))
        return original(source, profile)
    with monkeypatch.context() as m:
        m.setattr(draft, "propose_roof_framing", record)
        _, _, ctx = _candidate(20.)
    source, seed = captured[0]
    gravity = seed["gravity_analysis"]
    gravity.pop("vertical_contact_ratings_by_column", None)
    for seats in gravity["assembly_seats_by_roof"].values():
        for seat in seats.values():
            calc = seat["anchor_calculation"]
            calc["flexible_plate"]["mesh_levels"] = [[6,2],[8,3]]
            calc["splitting_reinforcement"] = reinforcement()
    gravity["coupled_plate_contacts"] = {
        "schema": COUPLED_SCHEMA, "basis_ref": "Actual gross column stack trial",
        "support_stack": stack_basis(min(row["level_z_mm"] for row in ctx["floors"]))}
    # Thickness alternatives from the retained catalog, not scaled capacities.
    options = [
        catalog_option(seed,6.3,28.1,35.8,613,1830,1480,208,49.7,80.9,49.7,77.7,83.6,238,1270),
        catalog_option(seed,8.,35.1,44.8,739,2230,1800,251,61.1,100,61.1,95.9,101,291,1590),
        catalog_option(seed,12.5,52.7,67.1,1000,3140,2540,341,87,145,87,138,137,410,2380),
    ]
    support = {"id":"D50","diameter_mm":50., "upper_throat_mm":9., "lower_throat_mm":9.,
               "plate_thickness_mm":20., "stud_grid_mm":66.}
    saved = deepcopy(seed)
    variants = expand_member_variants([seed], options, 8)
    assert seed == saved and len(variants)==3
    deposit_weights=[]
    for variant, option in zip(variants, sorted(options,key=lambda r:r["id"]), strict=True):
        g=variant["gravity_analysis"]
        assert variant["seed_section"]==option["section"]
        assert g["combinations"]==gravity["combinations"]
        assert g["section_fit_by_roof"]==gravity["section_fit_by_roof"]
        ledger,=g["joint_self_weight_by_roof"].values()
        deposits=[c for row in ledger["joints"] for c in row["components"] if c["id"].endswith(":nominal-deposit")]
        assert len(deposits)==616 and len({c["id"] for c in deposits})==616
        segments=[(d["fillet_weld_group"],seg) for d in g["connection_end_details"]
                  for seg in d["fillet_weld_group"]["segments_mm"]]
        expected=sum(group["throat_mm"]**2*math.dist(*seg["points_mm"]) for group,seg in segments)
        assert sum(r["volume_mm3"] for r in deposits)==pytest.approx(expected)
        deposit_weights.append(expected)
        for d in g["connection_end_details"]:
            w=d["fillet_weld_group"]
            assert w["profile_id"]==option["section"]["profile_id"]
            assert w["outer_corner_radius_mm"]==option["outer_corner_radius_mm"]
    assert len(set(deposit_weights))==3
    declaration=member_search_declaration()
    declaration.update(schema=MEMBER_SUPPORT_RESIZE_SCHEMA,candidate_profiles=[seed],
                       support_resize_options=[support],member_resize_options=options,
                       strength_combinations=["STR_GRAVITY","UP"],serviceability_combinations=["G","UP"])
    assert validate_search_declaration(declaration)==declaration
    with pytest.raises(ValueError,match="candidate_search.exhausted") as exc:
        draft.propose_roof_framing(source,declaration)
    rows=json.loads(str(exc.value).split("candidate_search.exhausted: ",1)[1])
    print("MEMBER_SUPPORT_RESIZE",json.dumps(rows,sort_keys=True))
    assert len(rows)==3 and all(r["status"]=="rejected" and r.get("resize_evaluated") for r in rows),rows
    assert len({r["analysis_sha256"] for r in rows})==3
    assert len({r["weight_breakdown_kn"]["cut_members"] for r in rows})==3
    assert len({r["weight_breakdown_kn"]["joint_components"] for r in rows})==3
    assert len({r["displacement_control"]["utilization"] for r in rows})==3
    assert all("assembly_rating_source_missing" in r["reasons"] for r in rows)
    assert all(len(r["flexible_plate_component_screens"])==4 for r in rows)
    assert seed==saved
    bad=deepcopy(options)
    bad[0]["section"]["width_mm"]=110.
    with pytest.raises(ValueError,match="same outer envelope"):
        expand_member_variants([seed],bad,8)
    bad=deepcopy(options)
    bad[0]["member_methods"]["rhs_shear_basis"]["profile_id"]="stale"
    with pytest.raises(ValueError,match="must match"):
        expand_member_variants([seed],bad,8)
    with pytest.raises(ValueError,match="bounded candidate expansion"):
        expand_member_variants([seed]*3,options,8)
