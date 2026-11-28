"""Real solver controls for bounded member search and immutable replay."""
import hashlib
import json
import math
from copy import deepcopy

import pytest

from app.services.calculators.roof_framing_draft import (
    KEY, calculate_draft_gravity_reactions, propose_roof_framing, read_roof_framing_basis,
    select_framing_declaration,
)
from tests.helpers.roof_member_search import member_search_declaration
from tests.unit.test_phase28i_roof_framing_draft import source


@pytest.fixture(scope="module")
def delivered_search(selected):
    from app.services.generators.drawing_set_model import drawing_set_semantic_hash
    from app.services.generators.roof_member_search_proof import BINDING, PROOF_MEMBER, build_member_search_proof, member_search_digest

    _, _, frozen = selected
    lineage = {key: frozen[key] for key in ("project_id", "spec_id", "design_run_id")}
    lineage["export_id"] = "EXPORT-SEARCH"
    proof = build_member_search_proof(frozen, lineage)
    reports = calculate_draft_gravity_reactions(frozen, frozen[KEY])
    planes = deepcopy(frozen["ancillary_geometry"]["roof_planes"])
    for plane in planes:
        plane["vertices"] = [p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]
        plane["properties"][BINDING] = member_search_digest(frozen[KEY]["candidate_search"])
        plane["properties"]["frame_analysis_report"] = reports[plane["id"]]
    composition = {
        "floors": [{"floor_id": f["id"], "level_z_mm": f["level_z_m"]*1000} for f in frozen["floors"]],
        "columns": [{"id": c["id"], "floor_id": c["floor_id"], "x_mm": c["x_m"]*1000,
                     "y_mm": c["y_m"]*1000, "width_mm": c["section_width_m"]*1000,
                     "depth_mm": c["section_depth_m"]*1000, "height_mm": c["height_m"]*1000}
                    for c in frozen["ancillary_geometry"]["columns"]], "roof": {"planes": planes}}
    model = {"schema": "scaffold.drawing_set_model/1", "source_status": "preliminary",
             "lineage": lineage, "composition": composition}
    model["model_hash"] = drawing_set_semantic_hash(schema=model["schema"], source_status=model["source_status"], composition=composition)
    model_body = json.dumps(model).encode()
    proof_body = json.dumps(proof, sort_keys=True).encode()
    manifest = {**lineage, "drawing_set": {"proofs": {"model": "model.json"},
                "proof_hashes": {"model": hashlib.sha256(model_body).hexdigest()}, "model_hash": model["model_hash"]},
                "roof_member_search": {"schema": proof["schema"], "proof": PROOF_MEMBER,
                                       "sha256": hashlib.sha256(proof_body).hexdigest()}}
    return manifest, {"model.json": model_body, PROOF_MEMBER: proof_body}


@pytest.fixture(scope="module")
def selected():
    snapshot, _ = source()
    declaration = member_search_declaration()
    before = deepcopy((snapshot, declaration))
    result = propose_roof_framing(snapshot, declaration)
    assert (snapshot, declaration) == before
    return snapshot, declaration, result


def test_search_uses_real_member_results_and_selects_minimum_actual_self_weight(selected):
    snapshot, declaration, frozen = selected
    basis = read_roof_framing_basis(frozen)
    search = basis["candidate_search"]
    assert search["selected_profile_id"] == "RHS-PUBLISHED"
    outcomes = {row["profile_id"]: row for row in search["outcomes"]}
    assert outcomes["ANALYTICAL-LIGHT-SHORTFALL"]["status"] == "rejected"
    assert "member_displacement_shortfall" in outcomes["ANALYTICAL-LIGHT-SHORTFALL"]["reasons"]
    assert outcomes["ANALYTICAL-HEAVY"]["status"] == "within_declared_member_bounds"
    assert outcomes["RHS-PUBLISHED"]["missing_connection_end_details"] > 0
    assert outcomes["RHS-PUBLISHED"]["missing_vertical_contact_ratings"] == 4
    assert outcomes["RHS-PUBLISHED"]["self_weight_kn"] < outcomes["ANALYTICAL-HEAVY"]["self_weight_kn"]
    assert search["scope"] == "declared_member_bounds_only" and basis["capacity_approval"] is False
    plane, = frozen["ancillary_geometry"]["roof_planes"]
    length = math.fsum(math.dist(*m["axis_mm"]) for m in plane["properties"]["structure_layout"]["members"])/1000
    weight = length*28.1*9.80665/1000
    assert search["selected_self_weight_kn"] == pytest.approx(weight)
    reports = calculate_draft_gravity_reactions(frozen, basis)
    roof_report, = reports.values()
    assert roof_report["equilibrium"]["G"]["applied_force_kn"] == pytest.approx([0., 0., -(24*1.5+weight)])
    assert roof_report["capacity_approval"] is False
    assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in plane["properties"]["gaps"]
    assert "Member search selected RHS-PUBLISHED" in basis["roofs"][0]["statement"]
    for outcome in search["outcomes"]:
        candidate, = [row for row in declaration["candidate_profiles"] if row["profile_id"] == outcome["profile_id"]]
        candidate = deepcopy(candidate)
        candidate["gravity_analysis"]["combination_ordering"] = "lexicographic"
        trial = propose_roof_framing(snapshot, candidate)
        report = calculate_draft_gravity_reactions(trial, trial[KEY])
        roof, = trial["ancillary_geometry"]["roof_planes"]
        area = candidate["seed_section"]["area_m2"]
        independent_weight = math.fsum(math.dist(*m["axis_mm"]) for m in roof["properties"]["structure_layout"]["members"])/1000*area*candidate["gravity_analysis"]["unit_weight_kn_m3"]
        assert outcome["self_weight_kn"] == pytest.approx(independent_weight)
        assert report[roof["id"]]["equilibrium"]["G"]["applied_force_kn"][2] == pytest.approx(-(36+independent_weight))


def test_search_is_order_independent_and_freezes_selected_standard_source(selected):
    snapshot, declaration, frozen = selected
    reordered = deepcopy(declaration)
    reordered["candidate_profiles"].reverse()
    alternate = propose_roof_framing(snapshot, reordered)
    expected = deepcopy(frozen[KEY]["candidate_search"])
    expected["declaration"] = reordered
    assert alternate[KEY]["candidate_search"] == expected
    rules = {"structural": {"roof_framing_profiles": {declaration["profile_id"]: declaration}}}
    selection = select_framing_declaration({"framing_profile_id": declaration["profile_id"]}, rules)
    rules["structural"]["roof_framing_profiles"].clear()
    assert selection == declaration
    assert propose_roof_framing(snapshot, selection) == frozen


@pytest.mark.parametrize("defect", ["result", "rejected_candidate", "selected_declaration", "search_removed"])
def test_saved_search_cannot_be_rehashed_to_hide_changed_selection(selected, defect):
    _, _, frozen = selected
    corrupted = deepcopy(frozen)
    basis = corrupted[KEY]
    if defect == "result":
        basis["candidate_search"]["selected_self_weight_kn"] += .1
    elif defect == "rejected_candidate":
        basis["candidate_search"]["outcomes"][1]["status"] = "within_declared_member_bounds"
    elif defect == "selected_declaration":
        basis["declaration"]["seed_section"]["area_m2"] *= 1.01
    else:
        basis.pop("candidate_search")
    body = {key: value for key, value in basis.items() if key != "basis_sha256"}
    basis["basis_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    with pytest.raises(ValueError, match="frozen framing differs"):
        read_roof_framing_basis(corrupted)


def test_search_exhaustion_reports_actual_failures_and_preserves_source(selected):
    snapshot, declaration, _ = selected
    exhausted = deepcopy(declaration)
    exhausted["candidate_profiles"] = [exhausted["candidate_profiles"][1]]
    before = deepcopy((snapshot, exhausted))
    with pytest.raises(ValueError, match="candidate_search.exhausted") as failure:
        propose_roof_framing(snapshot, exhausted)
    rows = json.loads(str(failure.value).split("candidate_search.exhausted: ", 1)[1])
    assert rows[0]["profile_id"] == "ANALYTICAL-LIGHT-SHORTFALL"
    assert rows[0]["displacement_control"]["utilization"] > 1.
    assert (snapshot, exhausted) == before


def test_equal_weight_tie_uses_profile_identity(selected):
    snapshot, declaration, _ = selected
    tied = deepcopy(declaration)
    candidate = deepcopy(next(row for row in tied["candidate_profiles"] if row["profile_id"] == "RHS-PUBLISHED"))
    earlier = deepcopy(candidate)
    earlier["profile_id"] = "A-EQUAL-WEIGHT"
    tied["candidate_profiles"] = [candidate, earlier]
    selected = propose_roof_framing(snapshot, tied)[KEY]["candidate_search"]
    assert selected["selected_profile_id"] == "A-EQUAL-WEIGHT"
    assert selected["outcomes"][0]["self_weight_kn"] == selected["outcomes"][1]["self_weight_kn"]


def test_new_search_survives_sorted_json_and_separates_run_from_physical_binding(selected):
    from app.services.generators.roof_member_search_proof import member_search_digest

    snapshot, declaration, frozen = selected
    serialized = json.loads(json.dumps(frozen, sort_keys=True))
    assert read_roof_framing_basis(serialized) == frozen[KEY]
    assert frozen[KEY]["candidate_search"]["schema"] == "scaffold.roof_framing_member_search_report/2"
    plane, = frozen["ancillary_geometry"]["roof_planes"]
    assert plane["properties"]["frame_analysis"]["schema"] == "scaffold.roof_frame_analysis/2"
    another = deepcopy(snapshot)
    another["design_run_id"] = "RUN2"
    result = propose_roof_framing(another, declaration)
    assert result[KEY]["basis_sha256"] != frozen[KEY]["basis_sha256"]
    assert member_search_digest(result[KEY]["candidate_search"]) == member_search_digest(frozen[KEY]["candidate_search"])


def test_legacy_search_keeps_its_declared_physics_and_replay_contract():
    from app.services.calculators.roof_framing_search import search_roof_framing

    snapshot, _ = source()
    legacy = search_roof_framing(snapshot, member_search_declaration(), legacy=True)
    before = deepcopy(legacy)
    assert read_roof_framing_basis(legacy) == legacy[KEY]
    assert legacy == before
    assert legacy[KEY]["candidate_search"]["schema"] == "scaffold.roof_framing_member_search_report/1"
    plane, = legacy["ancillary_geometry"]["roof_planes"]
    assert plane["properties"]["frame_analysis"]["schema"] == "scaffold.roof_frame_analysis/1"


def test_candidate_with_contact_shortfall_cannot_win_on_member_strength(selected):
    snapshot, declaration, _ = selected
    changed = deepcopy(declaration)
    candidate, = [row for row in changed["candidate_profiles"] if row["profile_id"] == "RHS-PUBLISHED"]
    axes = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
    candidate["gravity_analysis"]["contact_envelopes_by_column"] = {
        column["id"]: {
            "schema": "scaffold.roof_bearing_contact_envelope/1",
            "column_id": column["id"],
            "detail_ref": "Analytical rejected seat", "basis_ref": "Analytical compression shortfall",
            "positive_limits": dict.fromkeys(axes, 100.),
            "negative_limits": {**dict.fromkeys(axes, 100.), "fz_kn": .01},
        }
        for column in snapshot["ancillary_geometry"]["columns"]
    }
    result = propose_roof_framing(snapshot, changed)[KEY]["candidate_search"]
    assert result["selected_profile_id"] == "ANALYTICAL-HEAVY"
    rejected, = [row for row in result["outcomes"] if row["profile_id"] == "RHS-PUBLISHED"]
    assert rejected["strength_control"]["utilization"] < 1.
    assert rejected["reasons"] == ["declared_contact_envelope_shortfall"]


@pytest.mark.parametrize("defect", ["budget", "duplicate", "loads", "missing_method", "unclassified_case", "negative_limit"])
def test_invalid_search_is_rejected_before_selection(defect):
    snapshot, _ = source()
    declaration = member_search_declaration()
    candidates = declaration["candidate_profiles"]
    if defect == "budget":
        declaration["candidate_profiles"] *= 3
    elif defect == "duplicate":
        candidates[1]["profile_id"] = candidates[0]["profile_id"]
    elif defect == "loads":
        candidates[1]["gravity_analysis"]["projected_live_kn_m2"] /= 10
    elif defect == "missing_method":
        candidates[1]["gravity_analysis"].pop("rhs_shear_basis")
    elif defect == "unclassified_case":
        declaration["strength_combinations"] = ["UNKNOWN"]
    else:
        declaration["serviceability"]["maximum_displacement_mm"] = -1
    with pytest.raises(ValueError, match="candidate_search"):
        propose_roof_framing(snapshot, declaration)


def test_delivered_search_recomputes_all_candidates_and_binds_real_model(delivered_search, selected):
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source
    from app.services.generators.roof_member_search_proof import check_member_search_bundle

    manifest, bundle = delivered_search
    composition = json.loads(bundle["model.json"])["composition"]
    result = check_member_search_bundle(manifest, bundle, composition)
    assert result == selected[2][KEY]["candidate_search"]
    source, errors = _read_roof_edge_source(manifest, bundle)
    assert source is not None and not errors, errors
    assert source["R1"]["_frame_report"]["capacity_approval"] is False


@pytest.mark.parametrize("defect", ["missing_proof", "byte_hash", "missing_reference", "lineage", "winner",
                                  "rejected_candidate", "source_column", "delivered_column", "floor_level",
                                  "member_geometry", "selected_frame", "missing_binding"])
def test_saved_reader_rejects_changed_search_even_with_rewritten_hashes(delivered_search, defect):
    from app.services.generators.drawing_set_model import drawing_set_semantic_hash
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source
    from app.services.generators.roof_member_search_proof import BINDING, PROOF_MEMBER

    manifest, bundle = deepcopy(delivered_search)
    model = json.loads(bundle["model.json"])
    proof = json.loads(bundle[PROOF_MEMBER])
    snapshot = proof["architecture_snapshot"]
    if defect == "missing_proof":
        bundle.pop(PROOF_MEMBER)
    elif defect == "byte_hash":
        bundle[PROOF_MEMBER] += b" "
    elif defect == "missing_reference":
        manifest.pop("roof_member_search")
    elif defect == "lineage":
        proof["lineage"]["export_id"] = "OTHER-EXPORT"
    elif defect == "winner":
        snapshot[KEY]["candidate_search"]["selected_profile_id"] = "ANALYTICAL-HEAVY"
    elif defect == "rejected_candidate":
        snapshot[KEY]["candidate_search"]["outcomes"][1]["status"] = "within_declared_member_bounds"
    elif defect == "source_column":
        snapshot["ancillary_geometry"]["columns"][0]["height_m"] -= .01
    elif defect == "delivered_column":
        model["composition"]["columns"][0]["width_mm"] += 1
    elif defect == "floor_level":
        model["composition"]["floors"][0]["level_z_mm"] += 1
    elif defect == "member_geometry":
        model["composition"]["roof"]["planes"][0]["properties"]["structure_layout"]["members"].pop()
    elif defect == "selected_frame":
        model["composition"]["roof"]["planes"][0]["properties"]["frame_analysis_report"]["equilibrium"]["G"]["applied_force_kn"][2] += 1
    else:
        model["composition"]["roof"]["planes"][0]["properties"].pop(BINDING)
    if defect not in {"missing_proof", "byte_hash", "missing_reference"}:
        if KEY in snapshot:
            body = {k:v for k,v in snapshot[KEY].items() if k != "basis_sha256"}
            snapshot[KEY]["basis_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            proof["basis_sha256"] = snapshot[KEY]["basis_sha256"]
        bundle[PROOF_MEMBER] = json.dumps(proof).encode()
        manifest["roof_member_search"]["sha256"] = hashlib.sha256(bundle[PROOF_MEMBER]).hexdigest()
    model["model_hash"] = drawing_set_semantic_hash(schema=model["schema"], source_status=model["source_status"], composition=model["composition"])
    bundle["model.json"] = json.dumps(model).encode()
    manifest["drawing_set"]["model_hash"] = model["model_hash"]
    manifest["drawing_set"]["proof_hashes"]["model"] = hashlib.sha256(bundle["model.json"]).hexdigest()
    source, errors = _read_roof_edge_source(manifest, bundle)
    assert source is None and errors, defect


def test_non_search_exports_do_not_require_a_new_proof():
    from app.services.generators.roof_member_search_proof import check_member_search_bundle

    assert check_member_search_bundle({}, {}, {"roof": {"planes": [{"properties": {}}]}}) is None


def test_delivered_legacy_search_retains_original_source_order(delivered_search):
    from app.services.calculators.roof_framing_search import search_roof_framing
    from app.services.generators.drawing_set_model import drawing_set_semantic_hash
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source
    from app.services.generators.roof_member_search_proof import (
        BINDING, PROOF_MEMBER, build_member_search_proof, member_search_digest,
    )

    manifest, bundle = deepcopy(delivered_search)
    snapshot, _ = source()
    legacy = search_roof_framing(snapshot, member_search_declaration(), legacy=True)
    model = json.loads(bundle["model.json"])
    proof = build_member_search_proof(legacy, model["lineage"])
    reports = calculate_draft_gravity_reactions(legacy, legacy[KEY])
    planes = deepcopy(legacy["ancillary_geometry"]["roof_planes"])
    for plane in planes:
        plane["vertices"] = [p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]
        plane["properties"][BINDING] = member_search_digest(legacy[KEY]["candidate_search"])
        plane["properties"]["frame_analysis_report"] = reports[plane["id"]]
    model["composition"]["roof"]["planes"] = planes
    model["model_hash"] = drawing_set_semantic_hash(schema=model["schema"], source_status=model["source_status"], composition=model["composition"])
    bundle["model.json"] = json.dumps(model, sort_keys=True).encode()
    bundle[PROOF_MEMBER] = json.dumps(proof).encode()
    manifest["drawing_set"]["model_hash"] = model["model_hash"]
    manifest["drawing_set"]["proof_hashes"]["model"] = hashlib.sha256(bundle["model.json"]).hexdigest()
    manifest["roof_member_search"]["sha256"] = hashlib.sha256(bundle[PROOF_MEMBER]).hexdigest()
    verified, errors = _read_roof_edge_source(manifest, bundle)
    assert verified is not None and not errors, errors
    assert proof["architecture_snapshot"] == legacy


def test_assembly_search_uses_complete_declared_physical_mass_and_qualification():
    # Pure search-policy calibration. These isolated report values are NOT
    # project engineering ratings and never feed a Batch B positive.
    from app.services.calculators.roof_framing_search import _assembly_screen

    limits = {"basis_ref": "Search policy calibration", "span_ratio": 100.,
              "maximum_displacement_mm": 50.}
    declaration = {"strength_combinations": ["G"], "serviceability_combinations": ["G"],
                   "serviceability": limits}
    member = {"member_id": "M", "span_m": 2., "combinations": {"G": {
        "linear_section_interaction": {"utilization_upper_bound": .1, "within_table": True},
        "rhs_shear_torsion_screen": {"sum_of_absolute_ratios": .1},
        "rhs_member_stability_check": {"equation_6_61_upper_bound": .1, "equation_6_62_upper_bound": .1,
                                       "within_table_and_factor_bounds": True},
        **{f"local_{axis}_range_m": [0., 0.] for axis in ("dx", "dy", "dz")},
    }}}
    schedule = {**declaration, "schema": "scaffold.roof_simultaneous_joint_envelopes/2"}
    report = {
        "members": [member],
        "member_on_joint_global_actions": {"N1": [{"member_id": "M", "connection_end_check": {
            "within_declared_envelope": True}}]},
        "section_fit_check": {"passes": True},
        "physical_member_self_weight": {"case": "SELF_WEIGHT", "members": {"M": {"weight_kn": 1.5}},
                                        "total_weight_kn": 1.5, "analytical_axis_weight_kn": 3.},
        "joint_self_weight": {"case": "SELF_WEIGHT", "nodes": {"N1": {"weight_kn": .75}}, "total_weight_kn": .75},
        "bearing_nodes": {"B1": {"node_id": "N1"}},
        "bearing_contact_demands": {"B1": {
            "seat_footprint": {"method": "fitted_assembly_plate_overlap"},
            "vertical_check": {"combinations": {"G": {"passes": True}}},
            "contact_envelope_check": {"combinations": {"G": {"passes": True}}},
        }},
        "bearing_links": {"B1": {"case": "SELF_WEIGHT", "weight_kn": .25}},
        "fitted_joints": {"nodes": {"N1": {}}, "rating_schedule_sha256": "a"*64,
                          "rating_schedule": schedule, "preliminary_source_complete": True,
                          "unrated_nodes": [], "unrated_bearings": [], "unverified_bearing_links": [],
                          "joint_shortfalls": [], "bearing_shortfalls": [], "bearing_link_shortfalls": []},
    }
    result = _assembly_screen({"R": report}, declaration)
    assert result["status"] == "within_declared_assembly_bounds"
    assert result["self_weight_kn"] == pytest.approx(2.5)
    assert result["weight_breakdown_kn"] == {"cut_members": 1.5, "joint_components": .75, "bearing_links": .25}
    assert result["missing_connection_end_details"] == result["missing_vertical_contact_ratings"] == 0
    for defect, reason in (
        ("schedule", "assembly_rating_source_missing"),
        ("limit", "assembly_rating_basis_differs"),
        ("incomplete", "assembly_checks_incomplete_or_outside_bounds"),
        ("weight", "assembly_physical_weight_missing"),
        ("contact", "assembly_contact_source_missing"),
        ("end", "assembly_connection_end_source_missing"),
    ):
        invalid = deepcopy(report)
        if defect == "schedule":
            invalid["fitted_joints"]["rating_schedule_sha256"] = None
        elif defect == "limit":
            invalid["fitted_joints"]["rating_schedule"]["serviceability"]["span_ratio"] = 200.
        elif defect == "incomplete":
            invalid["fitted_joints"]["preliminary_source_complete"] = False
        elif defect == "weight":
            invalid.pop("joint_self_weight")
        elif defect == "contact":
            invalid["bearing_contact_demands"]["B1"].pop("contact_envelope_check")
        else:
            invalid["member_on_joint_global_actions"]["N1"][0].pop("connection_end_check")
        failure = _assembly_screen({"R": invalid}, declaration)
        assert failure["status"] == "rejected"
        assert reason in failure["reasons"], failure
