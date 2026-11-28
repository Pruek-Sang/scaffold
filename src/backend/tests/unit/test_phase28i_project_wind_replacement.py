"""Project declaration intake controls, not independent wind evidence."""
from copy import deepcopy
from math import sqrt
from types import SimpleNamespace

import pytest

from app.services.calculators.roof_wind_profile import (
    THAI_WIND_BASIS_SCHEMA, compile_project_wind_replacement,
    prepare_project_wind_replacement, thai_strength_rows,
    validate_compiled_wind_basis,
)
from tests.unit.test_phase28i_thai_strength_combinations import source


def fixture():
    old,p,raw,plane=source()
    plane["id"]="R"
    plane["properties"]["solved_geometry"]["geometry_sha256"]=old["roof_geometry_sha256"]
    previous=deepcopy(raw["load_combinations"])
    previous["G"]={"SELF_WEIGHT":1.,"COVERING_DEAD":1.,"EQUIPMENT":1.,"ROOF_LIVE":1.}
    previous["SLS_DEAD"]={k:v for k,v in previous["G"].items() if k!="ROOF_LIVE"}
    previous["UP"]={"SELF_WEIGHT":1.,"UPLIFT":1.}
    d={k:deepcopy(p[k]) for k in ("site_ref","coefficient_domain_ref","ground_elevation_mm","site")}
    d["cases"]={"PROJECT_U":deepcopy(p["cases"]["W1"]),"PROJECT_S":deepcopy(p["cases"]["WS"])}
    d["site"]["v50_m_s"]=27.
    service={"C_PROJECT_S":{**previous["G"],"PROJECT_S":1.}}
    return plane,old,previous,d,service


def test_direct_thai_v2_replacement():
    args=fixture()
    before=deepcopy(args)
    new,combos=compile_project_wind_replacement(*args)
    packet=new["wind_design_basis"]
    validate_compiled_wind_basis(new)
    assert packet["schema"]==THAI_WIND_BASIS_SCHEMA
    assert packet["basis_kind"]=="declared_project"
    assert packet["site"]["v50_m_s"]==27.
    assert set(new["cases"])=={"PROJECT_U","PROJECT_S"}
    assert new["stations_mm_by_member"]==args[1]["stations_mm_by_member"]
    assert new["projected_vertical_kn_m2_by_case"]==args[1]["projected_vertical_kn_m2_by_case"]
    for name in ("G","SLS_DEAD","UP","THAI7_GRAVITY"):
        assert combos[name]==args[2][name]
    assert all(combos[k]==v for k,v in thai_strength_rows(new,packet).items())
    assert len(combos)==7
    assert args==before


def net_fixture():
    from app.services.calculators.roof_declared_net_wind import PRESSURE_LEVEL

    plane, old, previous, declaration, service = fixture()
    declaration.update(pressure_level=PRESSURE_LEVEL, site={"building_height_m": 10.0})
    for key, direction, scale in (("PROJECT_U", 45.0, 1.0), ("PROJECT_S", 170.0, -0.4)):
        case = declaration["cases"][key]
        case["wind_from_model_deg"] = direction
        case["pressure_zones"] = {
            "SOUTH": {"face_id": "F1", "projected_bounds_mm": [0, 0, 2000, 1000],
                      "basis_ref": "Calibration region 1", "outward_kn_m2": 1.25 * scale},
            "NORTH": {"face_id": "F2", "projected_bounds_mm": [0, 1000, 2000, 2000],
                      "basis_ref": "Calibration region 2", "outward_kn_m2": -0.25 * scale},
        }
    return plane, old, previous, declaration, service


def test_net_wind_field_reaches_physical_attachments_and_independent_readback():
    import numpy as np

    from app.services.calculators.roof_declared_net_wind import NET_WIND_BASIS_SCHEMA
    from app.services.calculators.roof_load_transfer_review import _attachment_wrench, _surface_resultants
    from app.services.calculators.roof_normal_pressure_transfer import NET_INSET_SCHEMA, pressure_transfer
    from app.services.calculators.roof_parameter_register import _wind_trace

    plane, old, previous, declaration, service = net_fixture()
    exact = deepcopy(declaration)
    root = plane["properties"]["solved_geometry"]
    root.update(ridges=[[[0, 1000, 10000], [2000, 1000, 10000]]], faces=[
        {"id": "F1", "vertices_mm": [[0, 0, 9500], [2000, 0, 9500], [2000, 1000, 10000], [0, 1000, 10000]],
         "normal": [0.0, -1 / sqrt(5), 2 / sqrt(5)]},
        {"id": "F2", "vertices_mm": [[0, 1000, 10000], [2000, 1000, 10000], [2000, 2000, 9500], [0, 2000, 9500]],
         "normal": [0.0, 1 / sqrt(5), 2 / sqrt(5)]},
    ])
    source, combinations = compile_project_wind_replacement(plane, old, previous, declaration, service)
    assert source["schema"] == NET_INSET_SCHEMA
    assert source["wind_design_basis"]["schema"] == NET_WIND_BASIS_SCHEMA
    assert source["wind_design_basis"]["cases"] == exact["cases"]
    assert source["cases"]["PROJECT_U"]["pressure_zones"] == exact["cases"]["PROJECT_U"]["pressure_zones"]
    assert combinations["THAI7_PROJECT_U_COMBINED"]["PROJECT_U"] == 1.6
    assert combinations["C_PROJECT_S"]["PROJECT_S"] == 1.0
    assert declaration == exact

    members = [SimpleNamespace(id=identity, start_mm=(50, y, 9525), end_mm=(1950, y, 9525))
               for identity, y in (("S", 50), ("N", 1950))]
    layout = SimpleNamespace(roof_geometry_sha256=root["geometry_sha256"], members=members)
    plane["properties"]["structure_layout"] = {
        "edge_axis_inset_mm": 50, "members": [{"id": member.id, "role": "eave_beam"} for member in members],
    }
    source["stations_mm_by_member"] = {member.id: [950] for member in members}
    cuts = {member.id: {"start_mm": 20, "end_mm": 20} for member in members}
    transferred = pressure_transfer(plane, layout, cuts, source)
    assert transferred["computed_outward_kn_m2_by_case"]["PROJECT_U"] == {"SOUTH": 1.25, "NORTH": -0.25}
    independently_integrated, faces, zones = _surface_resultants(root, source, transferred)
    for attachment in transferred["attachments"]:
        datum = np.asarray(attachment["axis_point_mm"]) / 1000
        for case, action in attachment["cases"].items():
            if case in zones:
                wrench = _attachment_wrench(attachment["zone_patches_by_case"][case], datum, faces, zones=zones[case])
            else:
                pressure = source["projected_vertical_kn_m2_by_case"][case]
                wrench = _attachment_wrench(attachment["patches"], datum, faces, vertical_pressure=pressure)
            assert list(wrench) == pytest.approx(action["force_kn"] + action["moment_knm"])
    applied = transferred["surface_resultants"]["PROJECT_U"]
    assert applied["force_kn"] + applied["moment_knm"] == pytest.approx([0.0, -1.5, 2.0, 15.125, -2.0, -1.5])
    assert list(independently_integrated["PROJECT_U"]) == pytest.approx(applied["force_kn"] + applied["moment_knm"])
    assert not transferred["capacity_approval"]
    trace = _wind_trace(source)
    assert trace["cases"]["PROJECT_S"]["wind_from_model_deg"] == 170.0
    assert trace["cases"]["PROJECT_U"]["zones"]["NORTH"] == exact["cases"]["PROJECT_U"]["pressure_zones"]["NORTH"]

    bad = deepcopy(source)
    bad["cases"]["PROJECT_U"]["pressure_zones"]["SOUTH"]["outward_kn_m2"] += 0.05
    with pytest.raises(ValueError, match="compiled pressure differs"):
        pressure_transfer(plane, layout, cuts, bad)

    bad = deepcopy(source)
    for inventory in (bad["cases"], bad["wind_design_basis"]["cases"]):
        inventory["PROJECT_U"]["pressure_zones"]["SOUTH"]["projected_bounds_mm"][2] -= 20
    with pytest.raises(ValueError, match="cover every actual face"):
        pressure_transfer(plane, layout, cuts, bad)


@pytest.mark.parametrize("defect,match", [
    ("factored", "unfactored external pressure"),
    ("angle", "wind-from direction"),
    ("mixed", "pressure inputs"),
    ("nonfinite", "finite numeric"),
])
def test_net_pressure_metadata_and_numeric_inputs_are_validated(defect, match):
    plane, old, previous, declaration, service = net_fixture()
    case = declaration["cases"]["PROJECT_U"]
    zone = case["pressure_zones"]["SOUTH"]
    if defect == "factored":
        declaration["pressure_level"] = "factored"
    elif defect == "angle":
        case["wind_from_model_deg"] = 360.0
    elif defect == "mixed":
        zone["c_external"] = -1.0
    else:
        zone["outward_kn_m2"] = float("nan")
    with pytest.raises(ValueError, match=match):
        compile_project_wind_replacement(plane, old, previous, declaration, service)


def test_parameter_register_pairs_applied_pressures_with_each_case_and_face():
    from app.services.calculators.roof_multiport_reanalysis import digest
    from app.services.calculators.roof_parameter_register import (
        SCHEMA,
        WIND_TRACE_SCHEMA,
        build_roof_parameter_register,
    )

    plane, old, previous, declaration, service = fixture()
    zone = declaration["cases"]["PROJECT_S"]["pressure_zones"]["Z"]
    zone.update(c_external=0.5, z_opposite_m=7.0)
    source, combinations = compile_project_wind_replacement(plane, old, previous, declaration, service)
    frame = {"roof_normal_pressure_transfer": source, "load_combinations": combinations}
    plane["properties"]["frame_analysis"] = frame
    snapshot = {"roof_framing_draft_basis": {"basis_sha256": "unit"}, "ancillary_geometry": {"roof_planes": [plane]}}
    evidence = {
        "frame_source_sha256": digest(frame),
        "load_basis": {"calculation_gravity": None, "full_design_status": "INCOMPLETE", "unresolved": [],
                       "case_classifications": {k: {"classification": "CONTROL"} for k in combinations}},
        "engineering_design": {"load_basis_unverified": ["coefficient_applicability"]},
    }
    draft = {"framing_basis_sha256": "unit", "roofs": {"R": evidence}}
    register = build_roof_parameter_register(None, snapshot, draft)
    group = register["roofs"]["R"]
    assert register["schema"] == WIND_TRACE_SCHEMA
    assert group["load_basis_status"] == "INCOMPLETE"
    wind = group["wind_pressures"]
    assert wind["source_sha256"] == digest(source)
    assert wind["basis_kind"] == "declared_project"
    assert wind["cases"]["PROJECT_U"]["zones"]["Z"]["outward_kn_m2"] > 0
    service_case = wind["cases"]["PROJECT_S"]
    assert service_case["limit_state"] == "SLS"
    applied = source["cases"]["PROJECT_S"]["pressure_zones"]["Z"]
    service_zone = service_case["zones"]["Z"]
    assert service_zone["projected_bounds_mm"] == applied["projected_bounds_mm"]
    assert service_zone["z_opposite_m"] == 7.0
    assert service_zone["outward_kn_m2"] == pytest.approx(
        applied["q_opposite_kn_m2"] * 0.2 - applied["q_external_kn_m2"] * 0.5,
    )
    assert service_zone["outward_kn_m2"] < 0
    legacy = build_roof_parameter_register(None, snapshot, draft, schema=SCHEMA)
    assert legacy["schema"] == SCHEMA
    assert "wind_pressures" not in legacy["roofs"]["R"]

    applied["q_opposite_kn_m2"] += 0.1
    evidence["frame_source_sha256"] = digest(frame)
    with pytest.raises(ValueError, match="compiled pressure differs"):
        build_roof_parameter_register(None, snapshot, draft)


@pytest.mark.parametrize("defect,match",[
    ("height","declared building height"),("geometry","actual roof geometry"),
    ("diagnostic_zone","diagnostic references"),("old_case","distinct explicit replacement"),
    ("gravity","gravity basis"),("baseline","unique independent baseline"),
    ("ambiguous_baseline","unique independent baseline"),("service_collision","distinct explicit project service"),
])
def test_project_replacement_rejects_bad_inputs(defect,match):
    plane,old,previous,d,service=fixture()
    if defect=="height":
        d["site"]["building_height_m"]=11.
    elif defect=="geometry":
        plane["properties"]["solved_geometry"]["geometry_sha256"]="other"
    elif defect=="diagnostic_zone":
        d["cases"]["PROJECT_U"]["pressure_zones"]["Z"]["basis_ref"]="Synthetic pressure"
    elif defect=="old_case":
        d["cases"]["W1"]=d["cases"].pop("PROJECT_U")
    elif defect=="gravity":
        previous["THAI7_GRAVITY"]["SELF_WEIGHT"]=2.
    elif defect=="baseline":
        service["C_PROJECT_S"]["ROOF_LIVE"]=.5
    elif defect=="ambiguous_baseline":
        previous["G_DUP"]=deepcopy(previous["G"])
    else:
        service["THAI7_PROJECT_U_COMBINED"]=service.pop("C_PROJECT_S")
    with pytest.raises(ValueError,match=match):
        compile_project_wind_replacement(plane,old,previous,d,service)


def test_project_profile_prechecks_transfer_and_never_inherits_ratings(monkeypatch):
    from app.services.calculators import (
        roof_framing_draft, roof_load_review_scope, roof_normal_pressure_transfer,
        roof_shell_matrix_producer, roof_wind_geometry_domain,
    )
    from app.services.calculators.roof_thai_sls import BASIS,V4
    from app.services.generators import roof_structure_model

    plane,old,previous,d,service=fixture()
    plane["properties"]["frame_analysis"]={"section_fit":{"cuts":{"M":"cut"}}}
    seed={"gravity_analysis":{"multiport_qualification_catalog":[],
        "multiport_joint_stiffness_by_roof":{"R":{"rows":["unit-matrix"]}},
        "normal_pressure_transfer_by_roof":{"R":old},"combinations":previous,
        "relative_deflection_diagnostics":{"schema":V4,"basis_ref":BASIS,
            "ceiling":"plastered","total_case":"G","dead_case":"SLS_DEAD"}}}
    before=deepcopy(seed)
    monkeypatch.setattr(roof_framing_draft,"propose_roof_framing",
        lambda *_:{"ancillary_geometry":{"roof_planes":[plane]}})
    monkeypatch.setattr(roof_framing_draft, "_full_bearing_composition", lambda _: {})
    monkeypatch.setattr(roof_load_review_scope, "draft_context", lambda *_: {})
    monkeypatch.setattr(roof_load_review_scope, "wind_enclosure_digest", lambda *_: "a"*64)
    monkeypatch.setattr(roof_load_review_scope, "wind_enclosure_geometry", lambda *_: {})
    monkeypatch.setattr(roof_wind_geometry_domain, "assess_dpt_gable_geometry", lambda *_a, **_k: {
        "status": "GEOMETRY_NOT_ESTABLISHED", "findings": ["roof_underside_exposure"],
    })
    monkeypatch.setattr(roof_structure_model,"validate_roof_structure_layout",lambda p:"layout")
    seen=[]
    def transfer(p,layout,cuts,source):
        assert p==plane and layout=="layout" and cuts=={"M":"cut"}
        assert source["wind_design_basis"]["basis_kind"]=="declared_project"
        seen.append("transfer")
    monkeypatch.setattr(roof_normal_pressure_transfer,"pressure_transfer",transfer)
    def bind(snapshot,original,candidate,worker):
        assert seen==["transfer"]
        assert original==before
        g=candidate["gravity_analysis"]
        assert "multiport_joint_stiffness_by_roof" not in g
        g["multiport_joint_stiffness_by_roof"]=deepcopy(original["gravity_analysis"]["multiport_joint_stiffness_by_roof"])
        return candidate,{"R":[]}
    monkeypatch.setattr(roof_shell_matrix_producer,"prepare_changed_receiver_profile",bind)
    with pytest.raises(ValueError, match="different roof, enclosure or support"):
        prepare_project_wind_replacement({}, seed, {"R": d}, service, enclosure_sha256="b"*64)
    with pytest.raises(ValueError, match="geometry screen failed: roof_underside_exposure"):
        prepare_project_wind_replacement({}, seed, {"R": d}, service, enclosure_sha256="a"*64,
                                         domain_method=roof_wind_geometry_domain.METHOD)
    assert seen == []
    revised=prepare_project_wind_replacement({},seed,{"R":d},service,enclosure_sha256="a"*64)
    assert seed==before
    assert revised["gravity_analysis"]["multiport_qualification_catalog"]==[]
    assert revised["gravity_analysis"]["multiport_joint_stiffness_by_roof"]==seed["gravity_analysis"]["multiport_joint_stiffness_by_roof"]
    bad=deepcopy(seed)
    bad["gravity_analysis"]["multiport_qualification_catalog"]=["not inherited"]
    with pytest.raises(ValueError,match="unrated physical"):
        prepare_project_wind_replacement({},bad,{"R":d},service)


def test_search_wind_input_requires_one_complete_bound_submission():
    from app.services.calculators.roof_framing_search import ASSEMBLY_SCHEMA, DRAFT_DELIVERY_POLICY, with_project_wind

    with pytest.raises(ValueError, match="one project declaration"):
        with_project_wind(None, {})
    with pytest.raises(ValueError, match="enclosure checksum"):
        with_project_wind({"schema": ASSEMBLY_SCHEMA, "delivery_policy": DRAFT_DELIVERY_POLICY},
                          {"geometry_sha256": "bad"})
    with pytest.raises(ValueError, match="one project declaration"):
        with_project_wind({"delivery_policy": DRAFT_DELIVERY_POLICY, "project_wind": {}}, {})


@pytest.mark.parametrize("wind_fixture", [fixture, net_fixture], ids=["coefficients", "net"])
def test_search_solves_and_replays_derived_combinations(monkeypatch, wind_fixture):
    """Persistence and screening control. The numerical solver is isolated here."""
    from app.services.calculators import roof_framing_draft, roof_framing_search, roof_wind_profile
    from tests.unit.test_phase28i_design_first_delivery import solved

    plane, old, previous, inputs, service = wind_fixture()
    seed = {"profile_id": "SEED", "gravity_analysis": {
        "normal_pressure_transfer_by_roof": {"R": old}, "combinations": previous,
    }}
    declaration = {"schema": roof_framing_search.ASSEMBLY_SCHEMA, "profile_id": "TEST",
        "delivery_policy": roof_framing_search.DRAFT_DELIVERY_POLICY, "candidate_profiles": [seed],
        "strength_combinations": ["THAI7_GRAVITY", "THAI7_W1_COMBINED", "THAI7_W2_COMBINED",
            "THAI7_W1_STABILIZING", "THAI7_W2_STABILIZING", "UP"],
        "serviceability_combinations": ["G", "SLS_W", "SLS_DEAD"]}
    submission = {"schema": roof_framing_search.PROJECT_WIND_INPUT, "roof_id": "R",
        "geometry_sha256": "a"*64, "declaration": inputs, "service_combinations": service}

    def validation(raw):
        roof_framing_search._validate_project_wind_submission(raw["project_wind"])
        return deepcopy(raw)

    monkeypatch.setattr(roof_framing_search, "validate_search_declaration", validation)
    search = roof_framing_search.with_project_wind(declaration, submission)
    snapshot = {"ancillary_geometry": {"roof_planes": [plane]}}
    before = deepcopy((snapshot, search))
    seen = []

    def prepare(snap, profile, winds, combos, *, enclosure_sha256, domain_method):
        assert snap["ancillary_geometry"] == snapshot["ancillary_geometry"]
        assert enclosure_sha256 == submission["geometry_sha256"]
        assert domain_method is None
        updated, cases = compile_project_wind_replacement(plane, old, previous, winds["R"], combos)
        revised = deepcopy(profile)
        revised["gravity_analysis"].update(normal_pressure_transfer_by_roof={"R": updated}, combinations=cases)
        return revised

    propose = roof_framing_draft.propose_roof_framing

    def propose_candidate(snap, prof):
        if prof.get("schema") == roof_framing_search.ASSEMBLY_SCHEMA:
            return propose(snap, prof)
        return {**snap, roof_framing_draft.KEY: {
            "schema": roof_framing_draft.SCHEMA, "parents": [plane], "declaration": prof,
            "roofs": [{"statement": "Test statement."}],
        }}

    def analyze(proposal, basis):
        gravity = basis["declaration"]["gravity_analysis"]
        seen.append(tuple(gravity["combinations"]))
        return {"R": solved()}

    def screen(reports, source):
        assert set(source["strength_combinations"]) == {"THAI7_GRAVITY", "UP",
            "THAI7_PROJECT_U_COMBINED", "THAI7_PROJECT_U_STABILIZING"}
        assert set(source["serviceability_combinations"]) == {"G", "SLS_DEAD", "C_PROJECT_S"}
        assert set(seen[-1]) == set(source["strength_combinations"]) | set(source["serviceability_combinations"])
        return {"status": "rejected", "self_weight_kn": 10., "reasons": ["assembly_rating_source_missing"]}

    monkeypatch.setattr(roof_wind_profile, "prepare_project_wind_replacement", prepare)
    monkeypatch.setattr(roof_framing_draft, "propose_roof_framing", propose_candidate)
    monkeypatch.setattr(roof_framing_draft, "calculate_draft_gravity_reactions", analyze)
    monkeypatch.setattr(roof_framing_search, "_assembly_screen", screen)
    frozen = roof_framing_search.search_roof_framing(snapshot, search)
    basis = frozen[roof_framing_draft.KEY]
    assert basis["candidate_search"]["review_delivery"]["calculation_status"] == "INCOMPLETE"
    assert basis["candidate_search"]["declaration"]["project_wind"] == submission
    assert roof_framing_draft.read_roof_framing_basis(frozen) == basis
    assert len(seen) == 2
    assert (snapshot, search) == before
