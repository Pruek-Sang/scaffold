"""Actual Batch B gross column/contact series coupling, no issued rating."""
import json
import math
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_embedded_plate_fem import _Plate
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_multiport_reanalysis import digest
from app.services.calculators.roof_support_stack_stiffness import (
    COUPLED_SCHEMA,
    FLOOR_TRANSFER_SCHEMA,
    PORT_TRANSFORM,
    SCHEMA,
    SupportStack,
    floor_resultant_about_global_origin,
)
from tests.generators.test_phase28i_roof_flexible_plate_contact import _candidate
from tests.unit.test_phase28i_roof_embedded_plate_fem import XY, plate_basis


def stack_basis(base_z=0.):
    return {"schema": SCHEMA, "basis_ref": "Explicit gross elastic unbraced test model; not RC design",
            "foundation_assumption": "unbraced_fixed_base_trial", "base_z_mm": base_z,
            "elastic_modulus_mpa": 30000., "poisson_ratio": .2,
            "unit_weight_kn_m3": 25., "square_torsion_factor": .1406}


def test_two_storey_stack_matches_closed_form_cantilever():
    chain = [
        {"column_id": "UP", "floor_id": "F2", "point_mm": [0., 0., 3000.],
         "width_mm": 200., "depth_mm": 200., "height_mm": 2700.},
        {"column_id": "LOW", "floor_id": "F1", "point_mm": [0., 0., 0.],
         "width_mm": 200., "depth_mm": 200., "height_mm": 3000.},
    ]
    p = _Plate(75.,20.,XY,50.,9.,plate_basis(),[6,2])
    stack = SupportStack(stack_basis(), chain, p, [0.,0.,5700.])
    compliance = np.linalg.inv(stack.stiffness)*1e6*PORT_TRANSFORM[:,None]*PORT_TRANSFORM[None,:]
    length = 5.7
    e = 30e6
    inertia = .2**4/12.
    assert compliance[0,0] == pytest.approx(length**3/(3*e*inertia), rel=1e-8)
    assert compliance[2,2] == pytest.approx(length/(e*.04), rel=1e-8)
    assert compliance[4,4] == pytest.approx(length/(e*inertia), rel=1e-8)
    assert compliance[0,4] == pytest.approx(length**2/(2*e*inertia), rel=1e-8)
    assert stack.weight_kn == pytest.approx(25*(.04*length-.15*.15*.02))
    force = np.array([2.,-3.,-15.,.2,-.1,.05])
    motion = compliance@force + 1.4*stack.weight_motion
    result = stack.replay(force,1.4,motion)
    assert len(result["columns"])==2
    assert max(map(abs,result["equilibrium_residual_kn_knm"]))<2e-6


def test_factored_floor_actions_match_translated_cantilever_and_base_equilibrium():
    chain = [
        {"column_id": "UP", "floor_id": "F2", "point_mm": [2000., 3000., 4000.],
         "width_mm": 200., "depth_mm": 200., "height_mm": 2700.},
        {"column_id": "LOW", "floor_id": "F1", "point_mm": [2000., 3000., 1000.],
         "width_mm": 200., "depth_mm": 200., "height_mm": 3000.},
    ]
    combos = {"ULS": {"SELF_WEIGHT": 1.4}}
    basis = stack_basis(base_z=1000.)
    basis["floor_transfer"] = {
        "schema": FLOOR_TRANSFER_SCHEMA, "basis_ref": "Internal cantilever calibration",
        "combinations_sha256": digest(combos),
        "factored_wrenches_by_case": {"ULS": {"UP": [5., 0., -9., 0., 0., 0.]}},
    }
    plate = _Plate(75., 20., XY, 50., 9., plate_basis(), [6, 2])
    stack = SupportStack(basis, chain, plate, [2000., 3000., 6700.])
    stack.validate_floor_cases(combos)
    a, length, elastic_modulus = 3.0, 5.7, 30e6
    ei = elastic_modulus * .2**4 / 12.
    rotation = 5. * a**2 / (2 * ei)
    dx = 5. * a**3 / (3 * ei) + (length - a) * rotation
    dz = -9. * a / (elastic_modulus * .2**2)
    floor_motion = np.array([dx, 0., dz, 0., rotation, 0.])
    np.testing.assert_allclose(
        np.linalg.solve(stack.stiffness, stack.floor_equivalent("ULS")) * PORT_TRANSFORM,
        floor_motion, atol=1e-10,
    )
    row = stack.replay(np.zeros(6), 1.4, floor_motion + 1.4 * stack.weight_motion, case="ULS")
    assert row["floor_transfer"]["resultant_about_base_kn_knm"] == pytest.approx([5., 0., -9., 0., 15., 0.])
    assert floor_resultant_about_global_origin(row) == pytest.approx([5., 0., -9., -27., 38., -15.])
    assert row["base_reaction_kn_knm"] == pytest.approx([-5., 0., 9. + 1.4 * stack.weight_kn, 0., -15., 0.])
    with pytest.raises(ValueError, match="actual load combination inventory or factors"):
        stack.validate_floor_cases({"ULS": {"SELF_WEIGHT": 1.7}})


@pytest.mark.parametrize("floor_transfer", [False, True], ids=["roof-only", "with-floor-action"])
def test_actual_batch_b_recouples_plate_and_eight_actual_columns(monkeypatch, floor_transfer):
    original = draft.propose_roof_framing
    captured = []
    def record(source,profile):
        if not captured:
            captured.append((deepcopy(source),deepcopy(profile)))
        return original(source,profile)
    with monkeypatch.context() as m:
        m.setattr(draft,"propose_roof_framing",record)
        data,plane,ctx = _candidate(20.)
    source,profile = captured[0]
    gravity = profile["gravity_analysis"]
    for seats in gravity["assembly_seats_by_roof"].values():
        for seat in seats.values():
            seat["anchor_calculation"]["flexible_plate"]["mesh_levels"] = [[6,2],[8,3]]
    gravity["coupled_plate_contacts"] = {"schema":"scaffold.roof_coupled_plate_contacts/2",
                                         "basis_ref":"Comparison fixed substrate"}
    baseline = original(source,profile)
    before, = draft.calculate_draft_gravity_reactions(baseline,draft.read_roof_framing_basis(baseline)).values()
    gravity["coupled_plate_contacts"] = {"schema":COUPLED_SCHEMA,
                                         "basis_ref":"Actual gross aligned column stack trial",
                                         "support_stack":stack_basis(min(row["level_z_mm"] for row in ctx["floors"]))}
    proposal = original(source,profile)
    if floor_transfer:
        raw = proposal["ancillary_geometry"]["roof_planes"][0]["properties"]["frame_analysis"]
        columns = sorted(chain[0]["column_id"] for chain in raw["coupled_plate_contacts"]["column_stacks"].values())
        actions = {cid: [0.] * 6 for cid in columns}
        actions[columns[0]] = [0.10, 0., -1., 0., 0., 0.]
        transfer = {
            "schema": FLOOR_TRANSFER_SCHEMA, "basis_ref": "Explicit floor-action coupling calibration",
            "combinations_sha256": digest(raw["load_combinations"]),
            "factored_wrenches_by_case": {case: deepcopy(actions) for case in raw["load_combinations"]},
        }
        gravity["coupled_plate_contacts"]["support_stack"]["floor_transfer"] = transfer
        proposal = original(source, profile)
        broken = deepcopy(profile)
        del broken["gravity_analysis"]["coupled_plate_contacts"]["support_stack"]["floor_transfer"][
            "factored_wrenches_by_case"][next(iter(raw["load_combinations"]))][columns[0]]
        with pytest.raises(ValueError, match="exact internal column transition inventory"):
            original(source, broken)
    actual, = draft.calculate_draft_gravity_reactions(proposal,draft.read_roof_framing_basis(proposal)).values()
    assert len(actual["members"])==77 and len(actual["fitted_joints"]["nodes"])==42
    assert len(actual["bearing_links"])==4
    assert not actual["capacity_approval"] and not actual["fitted_joints"]["preliminary_source_complete"]
    cp = actual["coupled_plate_contacts"]
    assert cp["schema"]==COUPLED_SCHEMA and not cp["capacity_approval"]
    assert sum(map(len,cp["column_stacks"].values()))==8
    ratio_before=[];ratio_after=[]
    for bid, contact in actual["bearing_contact_demands"].items():
        name=actual["bearing_nodes"][bid]["support_node_id"]
        calc=contact["anchor_contact_calculation"]
        assert "actual_column_stack_strength_stiffness_foundation_and_other_actions" in calc["unverified"]
        for case,row in calc["cases"].items():
            cp_case=cp["cases"][case]
            relative=np.asarray(cp_case["relative_plate_motion_m_rad"][name])
            substrate=np.asarray(cp_case["substrate_motion_m_rad"][name])
            total=np.asarray(cp_case["contact_motion_m_rad"][name])
            np.testing.assert_allclose(relative+substrate,total,rtol=1e-8,atol=1e-10)
            stack=cp_case["column_stack_replay"][name]
            assert len(stack["columns"])==2
            assert max(map(abs,stack["equilibrium_residual_kn_knm"]))<2e-6
            ratio_before.append(before["bearing_contact_demands"][bid]["anchor_contact_calculation"]
                                ["cases"][case]["known_concrete_interaction"]["interaction_1_5"])
            ratio_after.append(row["known_concrete_interaction"]["interaction_1_5"])
    assert not np.allclose(ratio_before,ratio_after)
    print("STACK_CONTACT_COMPARISON", max(ratio_before), max(ratio_after), ratio_after)
    for case,row in actual["equilibrium"].items():
        whole=cp["cases"][case]["whole_load_path_equilibrium"]
        assert max(map(abs,whole["residual_kn_knm"]))<1e-5
        assert whole["applied_kn_knm"][2]<row["applied_force_kn"][2]
        np.testing.assert_allclose(row["applied_force_kn"],before["equilibrium"][case]["applied_force_kn"],atol=1e-8)
        np.testing.assert_allclose(row["applied_moment_knm"],before["equilibrium"][case]["applied_moment_knm"],atol=1e-8)
        if floor_transfer:
            replay = cp["cases"][case]["column_stack_replay"]
            total = sum((floor_resultant_about_global_origin(stack) for stack in replay.values()), np.zeros(6))
            assert total[:3] == pytest.approx([.1, 0., -1.])
            assert whole["applied_kn_knm"][0] == pytest.approx(row["applied_force_kn"][0] + .1)
    new_plane,=proposal["ancillary_geometry"]["roof_planes"]
    for key in ("structure_layout","structure_bearings","frame_analysis"):
        plane["properties"][key]=deepcopy(new_plane["properties"][key])
    plane["properties"]["frame_analysis_report"]=actual
    assert validate_roof_frame_analysis(plane,ctx)==actual
    # Lower-column geometry must bind to actual CAD source, not a cached
    # report or a stiffness value detached from the delivered inventory.
    stale=deepcopy(ctx)
    lower=next(c for c in stale["columns"] if str(c["id"])==next(iter(cp["column_stacks"].values()))[-1]["column_id"])
    lower["width_mm"]+=10.
    lower["depth_mm"]+=10.
    with pytest.raises(ValueError,match="frozen column stack differs"):
        validate_roof_frame_analysis(plane,stale)
    from tests.generators.test_batch_b_source_dims import (
        _auxiliary_failure_summary,
        _generate_zip,
        declared_placement_hash,
        verify_dxf_zip_quality,
    )
    model_hash=declared_placement_hash(data.dxf_composition)
    for device in data.dxf_composition.devices:
        device.source_ref["source_model_hash"]=model_hash
    verdict=verify_dxf_zip_quality(_generate_zip(data))
    assert verdict["local_verdict"]=="FAIL"
    assert "ROOF_STRUCTURE_NEEDS_DATA" in _auxiliary_failure_summary(verdict)["ROOF-PLAN"]["missing_sources"]


def test_automatic_support_resize_uses_existing_resistance_and_full_reanalysis(monkeypatch):
    from app.services.calculators.roof_framing_search import (
        RESIZE_SCHEMA,
        validate_search_declaration,
    )
    from app.services.calculators.roof_support_resize import expand_support_variants
    from tests.generators.test_phase28i_splitting_reinforcement import reinforcement
    from tests.helpers.roof_member_search import member_search_declaration

    original = draft.propose_roof_framing
    captured = []
    def record(source, profile):
        if not captured:
            captured.append((deepcopy(source), deepcopy(profile)))
        return original(source, profile)
    with monkeypatch.context() as m:
        m.setattr(draft, "propose_roof_framing", record)
        _, _, ctx = _candidate(20.)
    source, profile = captured[0]
    gravity = profile["gravity_analysis"]
    gravity.pop("vertical_contact_ratings_by_column", None)
    for seats in gravity["assembly_seats_by_roof"].values():
        for seat in seats.values():
            calc = seat["anchor_calculation"]
            calc["flexible_plate"]["mesh_levels"] = [[6,2],[8,3]]
            calc["splitting_reinforcement"] = reinforcement()
    gravity["coupled_plate_contacts"] = {
        "schema": COUPLED_SCHEMA, "basis_ref": "Actual gross column stack trial",
        "support_stack": stack_basis(min(row["level_z_mm"] for row in ctx["floors"]))}
    # Same geometry family, actual alternative dimensions, no scaled
    # capacities or reuse of previous reaction results.
    options = [
        {"id":"A","diameter_mm":50., "upper_throat_mm":9., "lower_throat_mm":9.,
         "plate_thickness_mm":20., "stud_grid_mm":66.},
        {"id":"B","diameter_mm":55., "upper_throat_mm":7.2, "lower_throat_mm":9.,
         "plate_thickness_mm":18., "stud_grid_mm":66.},
        {"id":"C","diameter_mm":55., "upper_throat_mm":7.2, "lower_throat_mm":9.,
         "plate_thickness_mm":18., "stud_grid_mm":68.},
    ]
    saved = deepcopy(profile)
    expanded = expand_support_variants([profile],options,8)
    assert profile == saved and len(expanded)==3
    for p, option in zip(expanded, options, strict=True):
        g = p["gravity_analysis"]
        assert g["combinations"] == gravity["combinations"]
        for rid, links in g["bearing_links_by_roof"].items():
            joints = {j["node_id"]: j for j in g["joint_self_weight_by_roof"][rid]["joints"]}
            for cid, link in links.items():
                seat = g["assembly_seats_by_roof"][rid][cid]
                assert link["diameter_mm"]==option["diameter_mm"]
                assert seat["embedded_plate_thickness_mm"]==option["plate_thickness_mm"]
                assert seat["anchor_fit"]["stud_grid_mm"]==[option["stud_grid_mm"]]*2
                node=seat["plate_id"].split(":")[0]
                for end in ("upper","lower"):
                    a=option[end+"_throat_mm"]
                    weld,=[r for r in joints[node]["components"] if r["id"]==node+":proposed-stem-fillet-"+end]
                    assert weld["volume_mm3"]==pytest.approx(math.pi*(2*a*a)*(option["diameter_mm"]/2+math.sqrt(2)*a/3))
    declaration=member_search_declaration()
    declaration.update(schema=RESIZE_SCHEMA,candidate_profiles=[profile],
                       support_resize_options=options,
                       strength_combinations=["STR_GRAVITY","UP"],
                       serviceability_combinations=["G","UP"])
    assert validate_search_declaration(declaration)==declaration
    with pytest.raises(ValueError,match="candidate_search.exhausted") as exc:
        draft.propose_roof_framing(source,declaration)
    results=json.loads(str(exc.value).split("candidate_search.exhausted: ",1)[1])
    assert len(results)==3
    print("AUTO_SUPPORT_RESIZE",json.dumps(results,sort_keys=True))
    assert all(row["status"]=="rejected" and row["resize_evaluated"] for row in results[:2]),results
    assert len({row["analysis_sha256"] for row in results[:2]})==2
    # Preserve the exact failed cage-clearance case as a real negative,
    # rather than discard it or call it a numerical solver failure.
    assert results[2]["reasons"]==["invalid_candidate_source_or_model"]
    assert "longitudinal_bar_clearance" in results[2]["diagnostic"]
    assert "analysis_sha256" not in results[2]
    for row,option in zip(results[:2],options[:2],strict=True):
        assert len(row["flexible_plate_component_screens"])==4
        assert row["weight_breakdown_kn"]["embedded_support_plates"]==pytest.approx(
            4*.15*.15*option["plate_thickness_mm"]/1000*77.)
        assert row["self_weight_kn"]>row["roof_assembly_self_weight_kn"]
        assert "assembly_rating_source_missing" in row["reasons"]
        assert "assembly_flexible_contact_qualification_missing" in row["reasons"]
        assert all(v["plate_mm"]==[150.,150.,option["plate_thickness_mm"]]
                   for v in row["flexible_plate_component_screens"])
    bad=deepcopy(options)
    bad[1]["upper_throat_mm"]=12.
    with pytest.raises(ValueError,match="upper weld exceeds"):
        expand_support_variants([profile],bad,8)
    stale=deepcopy(profile)
    stale["gravity_analysis"]["joint_assessments_by_roof"]={"stale":"0"*64}
    with pytest.raises(ValueError,match="no fixed rating inheritance"):
        expand_support_variants([stale],options,8)
    assert profile==saved
