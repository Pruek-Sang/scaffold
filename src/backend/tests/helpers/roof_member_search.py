"""Published RHS row plus explicit analytical rejection/weight controls."""
from copy import deepcopy


def member_search_declaration():
    identity = "HFRHS-200x100x6.3"
    reference = "Steel for Life HFRHS EC3 UK v18; 200x100x6.3; analytical 12 m lengths"
    profile = {
        "schema": "scaffold.roof_framing_draft_input/1", "profile_id": "RHS-PUBLISHED",
        "profile_version": "1", "basis_ref": "Conditional member search calibration",
        "max_frame_spacing_mm": 3000., "max_purlin_spacing_mm": 1800., "roof_clearance_mm": 50.,
        "seed_section": {"kind": "rectangular_hollow_catalog", "width_mm": 100., "depth_mm": 200.,
                         "material": "S355", "basis_ref": reference, "profile_id": identity,
                         "area_m2": .00358, "iy_m4": 613e-8, "iz_m4": 1830e-8, "j_m4": 1480e-8},
        "gravity_analysis": {
            "basis_ref": "Analytical common gravity calibration", "material_basis_ref": reference,
            "restraint_basis_ref": "Fixed analytical bearings", "section_basis_ref": reference,
            "elastic_modulus_mpa": 210000., "poisson_ratio": .3,
            "unit_weight_kn_m3": 28.1*9.80665/1000/.00358, "torsion_m4": 1480e-8,
            "projected_dead_kn_m2": .5, "projected_live_kn_m2": 1.,
            "restraints": dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True),
            "combinations": {"G": {"SELF_WEIGHT": 1., "COVERING_DEAD": 1., "ROOF_LIVE": 1.}},
            "rhs_shear_basis": {"profile_id": identity, "material": "S355", "yield_mpa": 355.,
                                "gamma_m0": 1., "wt_cm3": 208., "basis_ref": reference},
            "rhs_member_stability_basis": {
                "profile_id": identity, "material": "S355", "basis_ref": "SCI P362 App D and AD552; "+reference,
                "restraint_basis_ref": "Analytical 12 m effective and lateral lengths", "section_class": 2,
                "non_torsional_rhs": True, "cm_y": 1., "cm_z": 1., "lateral_unrestrained_length_m": 12.,
                "lateral_table_length_m": 12., "local_y_buckling_moment_knm": 49.7,
                "local_z_buckling_moment_knm": 77.7},
            "section_bending_rating": {
                "profile_id": identity, "material": "S355", "basis_ref": reference,
                "local_y_knm": 49.7, "local_z_knm": 80.9,
                "linear_interaction_basis_ref": "EC3 6.2.1(7) conditional linear section bound",
                "reduced_moment_row": {"basis_ref": reference, "plastic_axial_resistance_kn": 1270.,
                                       "axial_ratio_limit": .1, "local_y_knm": 49.7, "local_z_knm": 80.9}},
            "axial_compression_rating": {
                "profile_id": identity, "material": "S355", "basis_ref": reference,
                "restraint_basis_ref": "Analytical 12 m lengths",
                "axes": {"local_y": {"buckling_length_m": 12., "table_length_m": 12., "resistance_kn": 83.6},
                         "local_z": {"buckling_length_m": 12., "table_length_m": 12., "resistance_kn": 238.}},
                "torsional_resistance_kn": 1270.},
        },
    }
    # These two scaled profiles are analytical controls, not catalog rows.
    light = deepcopy(profile)
    light["profile_id"] = "ANALYTICAL-LIGHT-SHORTFALL"
    light["seed_section"]["basis_ref"] = "Analytical reduced area/inertia control, not a published section"
    for key in ("area_m2", "iy_m4", "iz_m4", "j_m4"):
        light["seed_section"][key] *= .001
    light["gravity_analysis"]["torsion_m4"] *= .001
    heavy = deepcopy(profile)
    heavy["profile_id"] = "ANALYTICAL-HEAVY"
    heavy["seed_section"]["basis_ref"] = "Analytical increased area/inertia control, not a published section"
    for key in ("area_m2", "iy_m4", "iz_m4", "j_m4"):
        heavy["seed_section"][key] *= 1.3
    heavy["gravity_analysis"]["torsion_m4"] *= 1.3
    for control in (light, heavy):
        control["seed_section"]["profile_id"] = control["profile_id"]
        gravity = control["gravity_analysis"]
        gravity["section_basis_ref"] = "Analytical scaled section control, not a catalog row"
        for key in ("rhs_shear_basis", "rhs_member_stability_basis", "section_bending_rating", "axial_compression_rating"):
            gravity[key]["profile_id"] = control["profile_id"]
            gravity[key]["basis_ref"] = "Analytical resistance inputs for scaled method control"
    return {"schema": "scaffold.roof_framing_search_input/1", "profile_id": "MEMBER-SEARCH-CALIBRATION",
            "profile_version": "1", "basis_ref": "Analytical search with one published RHS seed",
            "candidate_profiles": [heavy, light, profile], "strength_combinations": ["G"],
            "serviceability_combinations": ["G"],
            "serviceability": {"basis_ref": "Analytical calibration limit, not a project serviceability selection",
                               "span_ratio": 100., "maximum_displacement_mm": 50.}}
