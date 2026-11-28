"""Independent archive/solver integration controls, NOT actual ratings."""
import hashlib
import json
from copy import deepcopy

import pytest
from app.services.calculators import roof_fitted_joints as joints
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_contact_qualification import (
    SCHEMA,
    SELECTOR,
    component_shortfalls,
    physical_frame_digest,
)
from app.services.calculators.roof_frame_analysis import (
    _digest,
    validate_roof_frame_analysis,
)
from app.services.calculators.roof_framing_search import _assembly_screen
from tests.generators.test_phase28i_roof_flexible_plate_contact import _candidate
from tests.helpers.roof_member_search import member_search_declaration


def test_actual_coupled_frame_accepts_independent_contact_archive_without_geometry_cycle(tmp_path, monkeypatch):
    original = draft.propose_roof_framing
    captured = []
    def record(source, profile):
        if not captured:
            captured.append((deepcopy(source), deepcopy(profile)))
        return original(source, profile)
    with monkeypatch.context() as m:
        m.setattr(draft, "propose_roof_framing", record)
        data, plane, ctx = _candidate(20.)
    source, profile = captured[0]
    gravity = profile["gravity_analysis"]
    gravity.pop("vertical_contact_ratings_by_column", None)
    gravity["combination_ordering"] = "lexicographic"
    for seats in gravity["assembly_seats_by_roof"].values():
        for seat in seats.values():
            seat["anchor_calculation"]["flexible_plate"]["mesh_levels"] = [[6, 2], [8, 3]]
    gravity["coupled_plate_contacts"] = {"schema": "scaffold.roof_coupled_plate_contacts/2",
                                        "basis_ref": "Test-only numerical contact coupling"}
    baseline = original(source, profile)
    old_plane, = baseline["ancillary_geometry"]["roof_planes"]
    old_frame = old_plane["properties"]["frame_analysis"]
    old, = draft.calculate_draft_gravity_reactions(baseline, draft.read_roof_framing_basis(baseline)).values()

    archive = tmp_path / "ratings"
    documents = archive / "documents"
    documents.mkdir(parents=True)
    monkeypatch.setattr(joints, "RATING_SCHEDULES", archive)
    def store(payload):
        if isinstance(payload, dict):
            payload = json.dumps(payload, sort_keys=True, allow_nan=False).encode()
        digest = hashlib.sha256(payload).hexdigest()
        (documents / digest).write_bytes(payload)
        return digest

    document = store(b"Synthetic regression manifest supporting document. NOT an engineering rating.")
    limits = dict.fromkeys(("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm"), 100.)
    manifests = {}
    selectors = {}
    for bid, contact in old["bearing_contact_demands"].items():
        calc = contact["anchor_contact_calculation"]
        cid = old["bearing_nodes"][bid]["column_id"]
        manifest = {
            "schema": SCHEMA, "frame_basis_sha256": physical_frame_digest(old_frame),
            "bearing_id": bid, "column_id": cid, "action_datum": "embedded_plate_top",
            "geometry_source_sha256": contact["seat_footprint"]["geometry_source_sha256"],
            "application_sha256": contact["embedded_contact_application_sha256"],
            "calculation_sha256": _digest(calc),
            "detail_ref": "Synthetic method test only", "basis_ref": "Synthetic method test only",
            "positive_limits": limits.copy(), "negative_limits": limits.copy(),
            "source_document_sha256": document,
            "gap_evidence": {gap: document for gap in calc["unverified"]},
        }
        manifests[cid] = manifest
        selectors[cid] = {"schema": SELECTOR, "qualification_sha256": store(manifest)}
    gravity["contact_envelopes_by_column"] = selectors
    frozen = original(source, profile)
    new_plane, = frozen["ancillary_geometry"]["roof_planes"]
    props = new_plane["properties"]
    assert props["structure_layout"] == old_plane["properties"]["structure_layout"]
    assert props["structure_bearings"] == old_plane["properties"]["structure_bearings"]
    assert physical_frame_digest(props["frame_analysis"]) == physical_frame_digest(old_frame)
    actual, = draft.calculate_draft_gravity_reactions(frozen, draft.read_roof_framing_basis(frozen)).values()
    assert actual["equilibrium"] == old["equilibrium"]
    assert actual["members"] == old["members"]
    assert len(actual["fitted_joints"]["nodes"]) == 42
    assert len(actual["bearing_links"]) == 4
    assert not actual["capacity_approval"]
    assert not actual["fitted_joints"]["preliminary_source_complete"]
    assert len(actual["fitted_joints"]["unrated_nodes"]) == 42
    assert len(actual["fitted_joints"]["unverified_bearing_links"]) == 4
    assert not actual["fitted_joints"]["unrated_bearings"]
    shortfall_count = 0
    for bid, contact in actual["bearing_contact_demands"].items():
        calc = contact["anchor_contact_calculation"]
        assert calc == old["bearing_contact_demands"][bid]["anchor_contact_calculation"]
        assert not calc["preliminary_source_complete"]
        check = contact["contact_envelope_check"]
        assert check["issued_qualification_replay"]["calculation_sha256"] == _digest(calc)
        assert not check["issued_qualification_replay"]["capacity_approval"]
        assert contact["vertical_check"]["compression_kn"] == 100.
        for case, result in check["combinations"].items():
            shortfalls = component_shortfalls(calc, case)
            assert result["component_shortfalls"] == shortfalls
            assert result["passes"] == (result["utilization"] <= 1. and not shortfalls)
            shortfall_count += bool(shortfalls)
    declaration = member_search_declaration()
    declaration["strength_combinations"] = ["STR_GRAVITY", "UP"]
    declaration["serviceability_combinations"] = ["G", "UP"]
    screening = _assembly_screen({"R": actual}, declaration)
    assert screening["status"] == "rejected"
    assert "assembly_rating_source_missing" in screening["reasons"]
    assert "assembly_flexible_contact_qualification_missing" not in screening["reasons"]
    if shortfall_count:
        assert "assembly_issued_contact_qualification_shortfall" in screening["reasons"]
    print("CONTACT_ISSUED_METHOD_CONTROL", shortfall_count, screening["reasons"])

    # Catalog selection inside the actual draft and bounded search. It must
    # match the exact candidate frame, without geometry/digest self-reference.
    gravity.pop("contact_envelopes_by_column")
    gravity["contact_qualification_catalog"] = [s["qualification_sha256"] for s in selectors.values()]
    catalog_candidate = original(source, profile)
    catalog_plane, = catalog_candidate["ancillary_geometry"]["roof_planes"]
    assert catalog_plane == new_plane
    assert draft.calculate_draft_gravity_reactions(
        catalog_candidate, draft.read_roof_framing_basis(catalog_candidate)) == {new_plane["id"]: actual}
    search = deepcopy(declaration)
    search.update(schema="scaffold.roof_framing_search_input/2", candidate_profiles=[deepcopy(profile)])
    with pytest.raises(ValueError, match="candidate_search.exhausted") as exc:
        original(source, search)
    outcome, = json.loads(str(exc.value).split("candidate_search.exhausted: ", 1)[1])
    assert outcome["status"] == "rejected"
    assert "assembly_flexible_contact_qualification_missing" not in outcome["reasons"]
    assert "assembly_issued_contact_qualification_shortfall" in outcome["reasons"]
    assert "assembly_rating_source_missing" in outcome["reasons"]

    # A manifest for another frame cannot match this candidate.
    unrelated = deepcopy(profile)
    unrelated["profile_id"] += "-DIFFERENT"
    other = original(source, unrelated)
    other_frame = other["ancillary_geometry"]["roof_planes"][0]["properties"]["frame_analysis"]
    assert not any("contact_envelope" in row for row in other_frame["supports"])
    # An ambiguous revision must not be picked by order.
    duplicate = deepcopy(next(iter(manifests.values())))
    duplicate["detail_ref"] += " second revision"
    gravity["contact_qualification_catalog"].append(store(duplicate))
    with pytest.raises(ValueError, match="ambiguous issued revision"):
        original(source, profile)
    gravity["contact_qualification_catalog"].pop()

    # Compile the whole schedule from independent per-assembly records.
    # All of these are TEST-ONLY evidence in a temporary archive. No actual
    # engineering capacity is inferred from the solver's demand.
    fitted = actual["fitted_joints"]
    frame_basis = fitted["frame_basis_sha256"]
    load_basis = {"load_basis_ref": "Synthetic regression cases only",
                  "load_basis_document_sha256": document,
                  "strength_combinations": declaration["strength_combinations"],
                  "serviceability_combinations": declaration["serviceability_combinations"],
                  "serviceability": declaration["serviceability"]}

    def signed(keys):
        return {sign: dict.fromkeys(keys, 100.) for sign in ("positive", "negative")}

    def rating(application):
        return {"application_sha256": application, "detail_ref": "Synthetic method",
                "rating_ref": "Synthetic method", "revision": "1",
                "source_document_sha256": document, "assembly_materials_ref": "Synthetic method",
                "restraint_and_offset_model_ref": "Synthetic method"}

    node_records = {}
    link_records = {}
    expected_nodes = {}
    expected_links = {}
    for nid, node in fitted["nodes"].items():
        r = rating(node["application_sha256"])
        ports = [f"{end['member_id']}:{end['end']}" for end in node["ends"]]
        if "bearing" in node:
            ports.append("bearing:"+node["bearing"]["bearing_id"])
        r["interfaces"] = {port: signed(limits) for port in ports}
        expected_nodes[nid] = r
        node_records[nid] = store({"schema": joints.JOINT_QUALIFICATION_SCHEMA,
            "frame_basis_sha256": frame_basis, "kind": "whole_joint", "identity": nid,
            "load_basis": load_basis, "rating": r})
    for bid, link in actual["bearing_links"].items():
        r = rating(joints.bearing_link_application_sha256(frame_basis, bid, link))
        r.update(schema="scaffold.roof_bearing_link_envelope/2",
                 interfaces={port: signed(limits) for port in ("axis_on_roof", "contact_on_support")},
                 contact_rotations=signed(("rx_rad", "ry_rad", "rz_rad")),
                 contact_translations=signed(("dx_m", "dy_m", "dz_m")))
        expected_links[bid] = r
        link_records[bid] = store({"schema": joints.JOINT_QUALIFICATION_SCHEMA,
            "frame_basis_sha256": frame_basis, "kind": "bearing_link", "identity": bid,
            "load_basis": load_basis, "rating": r})
    gravity["joint_qualification_catalog"] = [*node_records.values(), *link_records.values()]
    compiled_candidate = original(source, profile)
    compiled_plane, = compiled_candidate["ancillary_geometry"]["roof_planes"]
    compiled_props = compiled_plane["properties"]
    assert compiled_props["structure_layout"] == props["structure_layout"]
    assert compiled_props["structure_bearings"] == props["structure_bearings"]
    compiled, = draft.calculate_draft_gravity_reactions(
        compiled_candidate, draft.read_roof_framing_basis(compiled_candidate)).values()
    proof = compiled["fitted_joints"]
    assert proof["frame_basis_sha256"] == frame_basis
    assert proof["rating_schedule"]["nodes"] == expected_nodes
    assert proof["rating_schedule"]["bearing_links"] == expected_links
    assert proof["rating_schedule_sha256"] == _digest(proof["rating_schedule"])
    assert len(proof["rating_schedule_selection"]["documents"]) == 46
    assert not proof["unrated_nodes"] and not proof["unverified_bearing_links"]
    assert proof["bearing_shortfalls"] == fitted["bearing_shortfalls"]
    assert proof["bearing_shortfalls"] and not proof["preliminary_source_complete"]
    assert compiled["members"] == actual["members"]
    assert compiled["equilibrium"] == actual["equilibrium"]
    assert not compiled["capacity_approval"]

    # Compiler rejects mixed frames, mixed load bases, duplicate revisions,
    # and missing independent documents. Partial selection retains omissions.
    selection = deepcopy(proof["rating_schedule_selection"])
    one = next(iter(node_records))
    original_record = json.loads((documents / node_records[one]).read_bytes())
    partial = deepcopy(selection)
    partial["documents"].remove(node_records[one])
    partial_schedule = joints.compile_joint_qualification_schedule(partial, frame_basis)
    assert one not in partial_schedule["nodes"]
    assert len(partial_schedule["nodes"]) == 41
    for defect, match in (("duplicate", "ambiguous qualification revision"),
                          ("stale", "differs from actual frame"),
                          ("load", "load bases disagree"),
                          ("document", "engineering document unavailable")):
        bad = deepcopy(original_record)
        selected = deepcopy(selection)
        if defect == "duplicate":
            bad["rating"]["revision"] = "2"
        else:
            selected["documents"].remove(node_records[one])
            if defect == "stale":
                bad["frame_basis_sha256"] = "0"*64
            elif defect == "load":
                bad["load_basis"]["load_basis_ref"] += " inconsistent"
            else:
                bad["rating"]["source_document_sha256"] = "0"*64
        selected["documents"].append(store(bad))
        with pytest.raises(ValueError, match=match):
            joints.compile_joint_qualification_schedule(selected, frame_basis)

    # Actual delivered CAD reads the compiled evidence but stays rejected
    # because the real calculated component/member bounds are not satisfied.
    from tests.generators.test_batch_b_source_dims import (
        _auxiliary_failure_summary,
        _generate_zip,
        declared_placement_hash,
        verify_dxf_zip_quality,
    )

    for key in ("structure_layout", "structure_bearings", "frame_analysis"):
        plane["properties"][key] = deepcopy(compiled_props[key])
    plane["properties"]["frame_analysis_report"] = compiled
    assert validate_roof_frame_analysis(plane, ctx) == compiled
    model_hash = declared_placement_hash(data.dxf_composition)
    for device in data.dxf_composition.devices:
        device.source_ref["source_model_hash"] = model_hash
    delivery = verify_dxf_zip_quality(_generate_zip(data))
    assert delivery["local_verdict"] == "FAIL"
    assert "ROOF_STRUCTURE_NEEDS_DATA" in _auxiliary_failure_summary(delivery)["ROOF-PLAN"]["missing_sources"]
    print("COMPILED_METHOD_CONTROL", len(expected_nodes), len(expected_links), len(proof["bearing_shortfalls"]))

    # Actual CAD source accepts the same contact-only calculation and independently replays it.
    for key in ("structure_layout", "structure_bearings", "frame_analysis"):
        plane["properties"][key] = deepcopy(props[key])
    plane["properties"]["frame_analysis_report"] = actual
    assert validate_roof_frame_analysis(plane, ctx) == actual

    # Reject partial, stale and missing independent evidence. Work entirely
    # inside the temporary archive, never write a real rating.
    support = plane["properties"]["frame_analysis"]["supports"][0]
    cid = actual["bearing_nodes"][support["bearing_id"]]["column_id"]
    plane["properties"].pop("frame_analysis_report")
    valid = deepcopy(support["contact_envelope"])
    for defect, match in (("missing_gap", "every calculation gap"),
                          ("stale_calc", "actual frame, geometry or calculated cases"),
                          ("stale_frame", "actual frame, geometry or calculated cases"),
                          ("missing_document", "engineering document unavailable")):
        bad = deepcopy(manifests[cid])
        if defect == "missing_gap":
            bad["gap_evidence"].pop(next(iter(bad["gap_evidence"])))
        elif defect == "stale_calc":
            bad["calculation_sha256"] = "0"*64
        elif defect == "stale_frame":
            bad["frame_basis_sha256"] = "0"*64
        else:
            bad["source_document_sha256"] = "0"*64
        support["contact_envelope"] = {"schema": SELECTOR, "qualification_sha256": store(bad)}
        with pytest.raises(ValueError, match=match):
            validate_roof_frame_analysis(plane, ctx)
    support["contact_envelope"] = valid
    # Legacy contact envelope cannot simply replace the independent manifest.
    support["contact_envelope"] = {"schema": "scaffold.roof_bearing_contact_envelope/2"}
    with pytest.raises(ValueError, match="incomplete anchor calculation"):
        validate_roof_frame_analysis(plane, ctx)


def test_component_shortfalls_never_hidden_by_issued_limits():
    case = {"flexible_plate_check": {"plate_elastic_utilization": .5,
                                    "coarse_plate_elastic_vm_corner_bound_mpa": 300.,
                                    "plate_yield_limit_mpa": 200.},
            "known_concrete_interaction": None,
            "conditional_steel_interaction": [.5, 1.1],
            "conditional_pullout_utilization": [.2]}
    calc = {"basis": {}, "cases": {"G": case}}
    assert component_shortfalls(calc, "G") == ["concrete", "plate", "steel"]
