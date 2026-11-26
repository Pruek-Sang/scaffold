"""Analytical member cases, not whole-roof or construction certification."""
import hashlib
import json
from copy import deepcopy

import pytest
from app.services.calculators.roof_geometry import solve_rectangular_roof
from app.services.generators.roof_structure_model import validate_roof_structure_layout


def declared_source():
    solved = solve_rectangular_roof(footprint_mm=[(0,0),(4000,0),(4000,2000),(0,2000)],
        roof_type="gable_roof",slope_deg=25.,eave_elevation_mm=3000.,overhang_mm=0.)
    plane = {"id":"ANALYTIC-ROOF","vertices":[p[:2] for p in solved["boundary_mm"]],
             "properties":{"solved_geometry":solved,"gaps":list(solved["gaps"])}}
    props = plane["properties"]
    props["structure_layout"] = {
        "schema":"scaffold.roof_structure_layout/1","units":"mm","roof_plane_id":plane["id"],
        "roof_geometry_sha256":solved["geometry_sha256"],
        "source_ref":{"source_id":plane["id"],"source_path":"properties.structure_layout"},
        "members":[{"id":"M1","axis_mm":[[1000.,1000.,2800.],[3000.,1000.,2800.]],
                    "width_mm":100.,"depth_mm":200.,"material":"ANALYTIC-TIMBER",
                    "evidence_ref":"Declared analytic member drawing"}]}
    layout = validate_roof_structure_layout(plane)
    composition = {"floors":[{"floor_id":"F1","level_z_mm":0.}],"columns":[
        {"id":identity,"floor_id":"F1","x_mm":x,"y_mm":1000.,"width_mm":200.,"depth_mm":200.,"height_mm":2700.}
        for identity,x in (("C1",1000.),("C2",3000.))]}
    props["structure_bearings"] = {
        "schema":"scaffold.roof_structure_bearings/1","units":"mm","roof_plane_id":plane["id"],
        "structure_layout_sha256":layout.layout_sha256,"bearings":[
            {"id":identity,"member_id":"M1","column_id":column,"member_station":station,
             "seat_below_axis_mm":100.,"evidence_ref":"Declared analytic seat"}
            for identity,column,station in (("B1","C1",0.),("B2","C2",1.))]}
    props["member_calculations"] = {
        "schema":"scaffold.roof_member_calculations/1","roof_plane_id":plane["id"],
        "structure_layout_sha256":layout.layout_sha256,
        "bearing_source_sha256":hashlib.sha256(json.dumps(props["structure_bearings"],
            sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest(),
        "members":[{"member_id":"M1","method":"horizontal_simply_supported_solid_rectangular_udl",
            "section_basis_ref":"Declared solid rectangular section","material":"ANALYTIC-TIMBER",
            "material_basis_ref":"Analytic material inputs; not a product grade",
            "load_basis_ref":"Analytic full transverse design/service line loads",
            "limit_basis_ref":"Declared analytic serviceability criterion",
            "service_load_kn_m":2.,"design_load_kn_m":4.,"elastic_modulus_mpa":10000.,
            "bending_stress_limit_mpa":8.,"shear_stress_limit_mpa":1.,"deflection_span_ratio":300.}]}
    return plane,composition


def analyze(plane,composition):
    from app.services.calculators import roof_member_calculations as module
    return module.validate_roof_member_calculations(plane,composition)


def test_member_calculation_uses_real_span_section_contacts_and_engine_values():
    plane,composition = declared_source()
    before = deepcopy((plane,composition))
    report = analyze(plane,composition)
    assert (plane,composition) == before
    row, = report["members"]
    assert row["span_m"] == 2.
    assert row["second_moment_m4"] == pytest.approx(1/15000.)
    assert row["section_modulus_m3"] == pytest.approx(1/1500.)
    assert row["design_moment_knm"] == 2. and row["design_shear_kn"] == 4.
    assert row["bending_capacity_knm"] == pytest.approx(16/3.)
    assert row["shear_capacity_kn"] == pytest.approx(40/3.)
    assert row["service_deflection_m"] == pytest.approx(.000625)
    assert row["deflection_limit_m"] == pytest.approx(2/300.)
    assert row["checks"] == {"bending":"PASS","shear":"PASS","deflection":"PASS"}
    assert report["whole_roof_approval"] is False
    assert plane["properties"]["gaps"] == before[0]["properties"]["gaps"]


@pytest.mark.parametrize(("field","value","check"),[
    ("design_load_kn_m",16.,"bending"),
    ("shear_stress_limit_mpa",.2,"shear"),
    ("deflection_span_ratio",4000.,"deflection"),
    ("bending_stress_limit_mpa",2.99999985,"bending"),
])
def test_member_shortfall_is_reported_before_rounding(field,value,check):
    plane,composition = declared_source()
    plane["properties"]["member_calculations"]["members"][0][field] = value
    row, = analyze(plane,composition)["members"]
    assert row["checks"][check] == "FAIL"


def test_solid_rectangular_method_refuses_a_notched_or_noncentral_seat():
    plane,composition = declared_source()
    for column in composition["columns"]:
        column["height_mm"] += 50.
    for bearing in plane["properties"]["structure_bearings"]["bearings"]:
        bearing["seat_below_axis_mm"] = 50.
    source = plane["properties"]["member_calculations"]
    source["bearing_source_sha256"] = hashlib.sha256(json.dumps(
        plane["properties"]["structure_bearings"],sort_keys=True,separators=(",",":")).encode()).hexdigest()
    with pytest.raises(ValueError,match="ROOF_MEMBER_CALC.*seat.*solid rectangular"):
        analyze(plane,composition)


@pytest.mark.parametrize(("change","field"),[
    ("stale_layout","structure_layout_sha256"),("stale_bearings","bearing_source_sha256"),
    ("missing_member","members"),("fake_span","span"),("unsupported","method"),
    ("no_basis","material_basis_ref"),("bool","elastic_modulus_mpa"),
    ("negative","service_load_kn_m"),("missing_seat","end supports"),
])
def test_member_analysis_refuses_incomplete_or_wrong_source(change,field):
    plane,composition = declared_source()
    source = plane["properties"]["member_calculations"]
    row = source["members"][0]
    if change == "stale_layout":
        source["structure_layout_sha256"] = "0"*64
    elif change == "stale_bearings":
        source["bearing_source_sha256"] = "0"*64
    elif change == "missing_member":
        source["members"] = []
    elif change == "fake_span":
        row["span_m"] = .1
    elif change == "unsupported":
        row["method"] = "cantilever"
    elif change == "no_basis":
        del row["material_basis_ref"]
    elif change == "bool":
        row["elastic_modulus_mpa"] = True
    elif change == "negative":
        row["service_load_kn_m"] = -1.
    else:
        plane["properties"]["structure_bearings"]["bearings"].pop()
        source["bearing_source_sha256"] = hashlib.sha256(json.dumps(
            plane["properties"]["structure_bearings"],sort_keys=True,separators=(",",":")).encode()).hexdigest()
    with pytest.raises(ValueError,match=f"ROOF_MEMBER_CALC.*{field}"):
        analyze(plane,composition)


def drawing_source():
    from uuid import UUID, uuid5

    from app.services.calculators.roof_geometry import build_roof_edge_trim
    from app.services.generators.base import DXFColumnInput

    from tests.generators.test_batch_b_source_dims import _make_auxiliary_input

    source = _make_auxiliary_input()
    composition = source.dxf_composition
    target = composition.roof.planes[0]
    raw,structure = declared_source()
    props = deepcopy(raw["properties"])
    owner = str(target["id"])
    floor_id = str(composition.floors[0].floor_id)
    columns = {row["id"]:str(uuid5(UUID(owner),row["id"])) for row in structure["columns"]}
    layout = props["structure_layout"]
    layout["roof_plane_id"] = layout["source_ref"]["source_id"] = owner
    target.update(vertices=raw["vertices"],properties=props,eave_elevation_mm=3000.,slope_deg=25.,
                  ridge_elevation_mm=props["solved_geometry"]["ridge_elevation_mm"])
    layout_hash = validate_roof_structure_layout(target).layout_sha256
    bearings = props["structure_bearings"]
    bearings.update(roof_plane_id=owner,structure_layout_sha256=layout_hash)
    for seat in bearings["bearings"]:
        seat["column_id"] = columns[seat["column_id"]]
    calculations = props["member_calculations"]
    calculations.update(roof_plane_id=owner,structure_layout_sha256=layout_hash,
        bearing_source_sha256=hashlib.sha256(json.dumps(
            bearings,sort_keys=True,separators=(",",":")).encode()).hexdigest())
    props["edge_trim"] = build_roof_edge_trim(props["solved_geometry"],fascia_drop_mm=220.,
                                            source_status="explicit_design_input")
    composition.columns = [DXFColumnInput.from_dict({
        **row,"id":columns[row["id"]],"floor_id":floor_id,"column_label":row["id"],
        "source_status":"explicit_design_input","source_ref":{"source_id":columns[row["id"]]},
    }) for row in structure["columns"]]
    return source


def test_drawing_model_stores_source_bound_member_results_without_mutating_input():
    from app.services.generators.drawing_set_model import build_drawing_set_model

    source = drawing_source()
    before = deepcopy(source.dxf_composition.roof.planes)
    model = build_drawing_set_model(source).to_payload()
    plane, = model["composition"]["roof"]["planes"]
    assert "member_calculation_report" in plane["properties"],"DRAWING_HANDOFF_DROPS_ENGINE_MEMBER_RESULTS"
    row, = plane["properties"]["member_calculation_report"]["members"]
    assert row["span_m"] == 2. and row["design_moment_knm"] == 2. and row["design_shear_kn"] == 4.
    assert source.dxf_composition.roof.planes == before


def test_drawing_model_rejects_incomplete_member_calculation_source():
    from app.services.generators.drawing_set_model import (
        DrawingSetModelError,
        build_drawing_set_model,
    )

    source = drawing_source()
    del source.dxf_composition.roof.planes[0]["properties"]["member_calculations"]["members"][0]["load_basis_ref"]
    with pytest.raises(DrawingSetModelError,match="ROOF_MEMBER_CALC.*load_basis_ref"):
        build_drawing_set_model(source)


@pytest.fixture(scope="module")
def saved_member_package(tmp_path_factory):
    from zipfile import ZipFile

    from tests.helpers.declared_trace_sources import real_trace_export

    path = tmp_path_factory.mktemp("member-calculations")/"declared-unit-cad.zip"
    path.write_bytes(real_trace_export(drawing_source()))
    with ZipFile(path) as archive:
        bundle = {name:archive.read(name) for name in archive.namelist()}
    return json.loads(bundle["manifest.json"]),bundle


def test_actual_unit_cad_zip_retains_calculation_and_unresolved_roof_scope(saved_member_package):
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    manifest,bundle = saved_member_package
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    plane, = model["composition"]["roof"]["planes"]
    report = plane["properties"]["member_calculation_report"]
    row, = report["members"]
    assert (row["span_m"],row["design_moment_knm"],row["design_shear_kn"]) == (2.,2.,4.)
    assert row["service_deflection_m"] == pytest.approx(.000625)
    assert report["whole_roof_approval"] is False
    assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in plane["properties"]["gaps"]
    source,errors = _read_roof_edge_source(manifest,bundle)
    assert not errors and str(plane["id"]) in source


@pytest.mark.parametrize("change",["missing_report","force","deflection","span","hash"])
def test_saved_member_reader_rejects_rehashed_calculation_corruption(saved_member_package,change):
    from app.services.generators.drawing_set_model import drawing_set_semantic_hash
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    old_manifest,old_bundle = saved_member_package
    manifest,bundle = deepcopy(old_manifest),dict(old_bundle)
    registry = manifest["drawing_set"]
    path = registry["proofs"]["model"]
    model = json.loads(bundle[path])
    plane, = model["composition"]["roof"]["planes"]
    props = plane["properties"]
    if change == "missing_report":
        del props["member_calculation_report"]
    elif change == "hash":
        props["member_calculation_report"]["source_sha256"] = "0"*64
    else:
        row, = props["member_calculation_report"]["members"]
        key = {"force":"design_moment_knm","deflection":"service_deflection_m","span":"span_m"}[change]
        row[key] += .01
    model["model_hash"] = registry["model_hash"] = drawing_set_semantic_hash(
        schema=model["schema"],source_status=model["source_status"],composition=model["composition"])
    bundle[path] = json.dumps(model).encode()
    registry["proof_hashes"]["model"] = hashlib.sha256(bundle[path]).hexdigest()
    result,errors = _read_roof_edge_source(manifest,bundle)
    assert result is None and any("ROOF_MEMBER_CALC" in error for error in errors),errors
