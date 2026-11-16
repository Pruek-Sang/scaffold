"""Actual gable source must not acquire fake hips to satisfy a presence gate."""
from copy import deepcopy
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import ezdxf
import pytest

from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.drawing_set_model import drawing_set_semantic_hash
from app.services.generators.drawing_sheet_scorecard import build_auxiliary_sheet_scorecards


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_actual_source_replay_20261105.zip"


@pytest.fixture(scope="module")
def actual():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == "a073948d54147bca351994786ff71a3d756701d257e9ec5da0dbbbe39010090b"
    verify_cad_font_package(raw)
    with ZipFile(io.BytesIO(raw)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    return json.loads(bundle["manifest.json"]), bundle


def roof_score(manifest, bundle):
    report = build_auxiliary_sheet_scorecards(manifest, bundle)
    score, = [s for s in report["scorecards"] if s["layout_name"] == "ROOF-PLAN"]
    criterion, = [c for c in score["criteria"] if c["name"] == "ridge_and_hip_geometry"]
    return report, score, criterion


def roof_document(manifest, bundle):
    floor, = [f for f in manifest["floors"] if any(s["model_kind"] == "roof_plan" for s in f["auxiliary_sheets"])]
    return floor["dxf_file"], ezdxf.read(io.StringIO(bundle[floor["dxf_file"]].decode()))


def tags(entity):
    return [str(t.value) for t in entity.get_xdata("SCAFFOLD") if t.code == 1000] if entity.has_xdata("SCAFFOLD") else []


def saved(bundle, name, document):
    stream = io.StringIO()
    document.write(stream)
    return {**bundle, name: stream.getvalue().encode()}


def test_actual_gable_has_complete_source_edges_without_a_hip(actual):
    manifest, bundle = actual
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    plane, = model["composition"]["roof"]["planes"]
    solved = plane["properties"]["solved_geometry"]
    assert plane["roof_type_code"] == "gable_roof" and solved["roof_family"] == "gable"
    assert {k: len(solved[k]) for k in ("ridges", "hips", "eaves", "verges")} == {"ridges": 1, "hips": 0, "eaves": 2, "verges": 4}
    report, score, criterion = roof_score(manifest, bundle)
    assert criterion["pass"] is True, criterion
    assert score["local_verdict"] == report["local_verdict"] == "FAIL"
    assert "unresolved_source_markers" in score["hard_failures"]
    assert "ROOF_DRAINAGE_NEEDS_DATA" in score["marker_counts"]
    assert "ROOF_STRUCTURE_NEEDS_DATA" in score["marker_counts"]


@pytest.mark.parametrize("mutation", ["extra_hip", "missing_ridge", "duplicate_ridge", "wrong_plane", "wrong_hash", "shift", "hide", "nonplot", "viewport_freeze", "boundary_scale"])
def test_actual_source_edge_inventory_rejects_forged_or_wrong_geometry(actual, mutation):
    manifest, bundle = actual
    name, document = roof_document(manifest, bundle)
    ridge, = [e for e in document.modelspace() if "ROOF_RIDGE" in tags(e)]
    if mutation == "extra_hip":
        copy = ridge.copy()
        copy.set_xdata("SCAFFOLD", [(t.code, "ROOF_HIP" if t.value == "ROOF_RIDGE" else t.value) for t in ridge.get_xdata("SCAFFOLD")])
        document.modelspace().add_entity(copy)
    elif mutation == "missing_ridge":
        document.modelspace().delete_entity(ridge)
    elif mutation == "duplicate_ridge":
        document.modelspace().add_entity(ridge.copy())
    elif mutation in {"wrong_plane", "wrong_hash"}:
        key = "roof_plane_id" if mutation == "wrong_plane" else "geometry_sha256"
        ridge.set_xdata("SCAFFOLD", [(t.code, key+"=invalid" if str(t.value).startswith(key+"=") else t.value) for t in ridge.get_xdata("SCAFFOLD")])
    elif mutation == "shift":
        ridge.translate(1., 0., 0.)
    elif mutation == "hide":
        ridge.dxf.invisible = 1
    elif mutation == "nonplot":
        document.layers.get(ridge.dxf.layer).dxf.plot = 0
    elif mutation == "viewport_freeze":
        viewport, = [v for v in document.layout("ROOF-PLAN").query("VIEWPORT") if int(v.dxf.id) > 1]
        viewport.frozen_layers = [*viewport.frozen_layers, ridge.dxf.layer]
    else:
        boundary, = [e for e in document.modelspace() if "ROOF_PLANE" in tags(e)]
        boundary.scale(1.001, 1., 1.)
    _, _, criterion = roof_score(manifest, saved(bundle, name, document))
    assert criterion["pass"] is False, (mutation, criterion)


@pytest.mark.parametrize("delta", [(100000., -50000.), (-100000., 50000.)])
def test_only_rigid_presentation_translation_preserves_the_source_inventory(actual, delta):
    manifest, bundle = actual
    name, document = roof_document(manifest, bundle)
    for entity in document.modelspace():
        if "sheet_layout=ROOF-PLAN" in tags(entity):
            entity.translate(*delta, 0.)
    _, _, criterion = roof_score(manifest, saved(bundle, name, document))
    assert criterion["pass"] is True, criterion


@pytest.mark.parametrize("mutation", ["missing", "byte_hash", "semantic_hash", "lineage", "solved_hash", "malformed_edge"])
def test_roof_applicability_never_trusts_missing_or_unbound_source(actual, mutation):
    original, source = actual
    manifest, bundle = deepcopy(original), dict(source)
    path = manifest["drawing_set"]["proofs"]["model"]
    if mutation == "missing":
        del bundle[path]
    elif mutation == "byte_hash":
        bundle[path] += b" "
    else:
        model = json.loads(bundle[path])
        if mutation == "lineage":
            model["lineage"]["spec_id"] = "foreign-spec"
        elif mutation == "semantic_hash":
            model["model_hash"] = "0"*64
        else:
            solved = model["composition"]["roof"]["planes"][0]["properties"]["solved_geometry"]
            if mutation == "solved_hash":
                solved["geometry_sha256"] = "0"*64
            else:
                solved["ridges"] = [[[math.nan, 0., 1.], [0., 0., 1.]]]
                payload = {k: v for k, v in solved.items() if k != "geometry_sha256"}
                solved["geometry_sha256"] = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            model["model_hash"] = drawing_set_semantic_hash(schema=model["schema"], source_status=model["source_status"], composition=model["composition"])
            manifest["drawing_set"]["model_hash"] = model["model_hash"]
        bundle[path] = json.dumps(model).encode()
        manifest["drawing_set"]["proof_hashes"]["model"] = sha256(bundle[path]).hexdigest()
    report, _, criterion = roof_score(manifest, bundle)
    assert criterion["pass"] is False
    assert any("CAD_ROOF_SOURCE" in text for text in report["errors"]), report["errors"]


def declared_drainage_layout(actual):
    """Explicit UNIT layout on retained roof faces; not a hydraulic design."""
    from shapely.geometry import LineString, Polygon

    manifest, bundle = actual
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    plane = deepcopy(model["composition"]["roof"]["planes"][0])
    solved = plane["properties"]["solved_geometry"]
    layout = {"schema": "scaffold.roof_drainage_layout/1", "units": "mm",
              "roof_plane_id": str(plane["id"]),
              "roof_geometry_sha256": solved["geometry_sha256"],
              "source_status": "explicit_design_input",
              "source_ref": {"source_id": str(plane["id"]),
                             "source_path": "properties.drainage_layout"},
              "gutters": [], "outlets": [], "flow_paths": []}
    for face in solved["faces"]:
        shape = Polygon([point[:2] for point in face["vertices_mm"]])
        edges = [edge for edge in solved["eaves"]
                 if shape.boundary.buffer(1e-6).covers(LineString([p[:2] for p in edge]))]
        assert len(edges) == 1, "UNIT_LAYOUT_REQUIRES_ONE_SOURCE_EAVE_PER_FACE"
        start, end = [list(point[:2]) for point in edges[0]]
        middle = [(a+b)/2 for a, b in zip(start, end, strict=True)]
        identity = str(face["id"])
        layout["gutters"].append({"id": "G-"+identity, "points_mm": [start, end]})
        layout["outlets"].append({"id": "DP-"+identity, "gutter_id": "G-"+identity,
                                  "position_mm": end, "diameter_mm": 100.})
        layout["flow_paths"].append({"id": "FLOW-"+identity, "roof_face_id": identity,
            "gutter_id": "G-"+identity, "outlet_id": "DP-"+identity,
            "points_mm": [[shape.centroid.x, shape.centroid.y], middle, end]})
    plane["properties"]["drainage_layout"] = layout
    return plane


def render_drainage_plane(plane, path, offset=(0., 0.)):
    from app.services.generators.base import DXFRoofInput
    from app.services.generators.dxf_architectural_views import draw_roof_plan_view
    from app.services.generators.dxf_generator import CompositeAssembler

    original = deepcopy(plane)
    assembler = CompositeAssembler()
    view = draw_roof_plan_view(assembler.msp, DXFRoofInput(planes=[plane]),
        offset_x=offset[0], offset_y=offset[1], audit_tag="DECLARED_UNIT_LAYOUT_NOT_HYDRAULIC_PROOF")
    assert view is not None and plane == original
    assembler.doc.saveas(path)
    document = ezdxf.readfile(path)
    audit = document.audit()
    assert not audit.errors and not audit.fixes
    return document


@pytest.mark.parametrize("offset", [(0., 0.), (100000., -50000.)])
def test_solved_roof_draws_every_declared_drainage_coordinate(actual, tmp_path, offset):
    plane = declared_drainage_layout(actual)
    source_before = deepcopy(plane["properties"])
    document = render_drainage_plane(plane, tmp_path / "declared-layout.dxf", offset)
    rows = list(document.modelspace())
    layout = plane["properties"]["drainage_layout"]
    for marker, key in (("ROOF_GUTTER", "gutters"), ("ROOF_DOWNSPOUT", "outlets"),
                        ("ROOF_DRAIN_FLOW", "flow_paths")):
        actual_rows = [row for row in rows if marker in tags(row)]
        assert len(actual_rows) == len(layout[key]), ("ROOF_DECLARED_LAYOUT_NOT_DRAWN", marker)
        by_id = {dict(item.split("=", 1) for item in tags(row) if "=" in item)["drainage_item_id"]: row
                 for row in actual_rows}
        assert set(by_id) == {item["id"] for item in layout[key]}
        for source in layout[key]:
            entity = by_id[source["id"]]
            attributes = dict(item.split("=", 1) for item in tags(entity) if "=" in item)
            assert attributes["roof_plane_id"] == str(plane["id"])
            assert attributes["geometry_sha256"] == layout["roof_geometry_sha256"]
            assert attributes["source_status"] == "explicit_design_input"
            assert attributes["layout_scope"] == "plan_geometry_not_hydraulic_approval"
            if key == "outlets":
                assert entity.dxftype() == "CIRCLE"
                assert tuple(entity.dxf.center)[:2] == pytest.approx(tuple(
                    value+shift for value, shift in zip(source["position_mm"], offset, strict=True)), abs=1e-6)
                assert entity.dxf.radius == source["diameter_mm"]/2
            else:
                assert entity.dxftype() == "LWPOLYLINE" and not entity.closed
                points = list(entity.get_points("xy"))
                assert len(points) == len(source["points_mm"])
                for observed, original in zip(points, source["points_mm"], strict=True):
                    assert observed == pytest.approx(tuple(a+b for a, b in zip(original, offset, strict=True)), abs=1e-6)
    assert any("ROOF_DRAINAGE_NEEDS_DATA" in tags(row) for row in rows)
    assert any("ROOF_STRUCTURE_NEEDS_DATA" in tags(row) for row in rows)
    assert plane["properties"] == source_before


def test_solved_roof_rejects_foreign_declared_layout_before_any_ink(actual, tmp_path):
    plane = declared_drainage_layout(actual)
    plane["properties"]["drainage_layout"]["roof_geometry_sha256"] = "0"*64
    with pytest.raises(ValueError, match="ROOF_DRAINAGE_SOURCE.*roof_geometry_sha256"):
        render_drainage_plane(plane, tmp_path / "must-not-exist.dxf")
    assert not (tmp_path / "must-not-exist.dxf").exists()


@pytest.mark.parametrize("mutation,field", [
    ("units", "units"), ("plane", "roof_plane_id"), ("provenance", "source_ref"),
    ("status", "source_status"), ("nan", "position_mm"), ("bool", "points_mm"),
    ("diameter", "diameter_mm"), ("numeric_string", "diameter_mm"),
    ("duplicate_id", "id"), ("zero_length", "points_mm"),
    ("off_eave", "points_mm"), ("overlap", "gutters"),
    ("foreign_gutter", "gutter_id"), ("off_gutter", "position_mm"),
    ("foreign_face", "roof_face_id"), ("missing_face", "flow_paths"),
    ("outside_face", "points_mm"), ("wrong_endpoint", "points_mm"),
    ("uphill", "points_mm"), ("repeated_point", "points_mm"),
    ("unreferenced_outlet", "outlets"), ("null_contract", "drainage_layout"),
])
def test_declared_layout_invalid_source_never_falls_back(actual, tmp_path, mutation, field):
    plane = declared_drainage_layout(actual)
    layout = plane["properties"]["drainage_layout"]
    if mutation == "units":
        layout["units"] = "m"
    elif mutation == "plane":
        layout["roof_plane_id"] = "foreign-plane"
    elif mutation == "provenance":
        layout["source_ref"]["source_id"] = "foreign-source"
    elif mutation == "status":
        layout["source_status"] = "needs_data"
    elif mutation == "nan":
        layout["outlets"][0]["position_mm"] = [math.nan, 0.]
    elif mutation == "bool":
        layout["gutters"][0]["points_mm"][0][0] = True
    elif mutation == "diameter":
        layout["outlets"][0]["diameter_mm"] = 0.
    elif mutation == "numeric_string":
        layout["outlets"][0]["diameter_mm"] = "100"
    elif mutation == "duplicate_id":
        layout["gutters"][1]["id"] = layout["gutters"][0]["id"]
    elif mutation == "zero_length":
        layout["gutters"][0]["points_mm"][1] = layout["gutters"][0]["points_mm"][0][:]
    elif mutation == "off_eave":
        layout["gutters"][0]["points_mm"][0][0] += 10.
    elif mutation == "overlap":
        duplicate = deepcopy(layout["gutters"][0])
        duplicate["id"] = "EXTRA-GUTTER"
        layout["gutters"].append(duplicate)
    elif mutation == "foreign_gutter":
        layout["outlets"][0]["gutter_id"] = "foreign-gutter"
    elif mutation == "off_gutter":
        layout["outlets"][0]["position_mm"] = [0., 0.]
    elif mutation == "foreign_face":
        layout["flow_paths"][0]["roof_face_id"] = "foreign-face"
    elif mutation == "missing_face":
        layout["flow_paths"].pop()
    elif mutation == "outside_face":
        layout["flow_paths"][0]["points_mm"][0] = [0., 0.]
    elif mutation == "wrong_endpoint":
        layout["flow_paths"][0]["points_mm"].pop()
    elif mutation == "uphill":
        path = layout["flow_paths"][0]["points_mm"]
        path[0], path[1] = path[1], path[0]
    elif mutation == "repeated_point":
        path = layout["flow_paths"][0]["points_mm"]
        path.insert(1, path[0][:])
    elif mutation == "unreferenced_outlet":
        duplicate = deepcopy(layout["outlets"][0])
        duplicate["id"] = "UNREFERENCED-OUTLET"
        layout["outlets"].append(duplicate)
    else:
        plane["properties"]["drainage_layout"] = None
    with pytest.raises(ValueError, match="ROOF_DRAINAGE_SOURCE.*"+field):
        render_drainage_plane(plane, tmp_path / "invalid.dxf")
    assert not (tmp_path / "invalid.dxf").exists()


def test_drawing_handoff_rejects_wrong_roof_layout_binding(actual):
    from app.services.generators.base import DXFCompositionInput
    from app.services.generators.drawing_set_model import _validate_site_roof_and_footings

    manifest, bundle = actual
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    composition = DXFCompositionInput.from_dict(model["composition"])
    plane = declared_drainage_layout(actual)
    plane["properties"]["drainage_layout"]["roof_geometry_sha256"] = "0"*64
    composition.roof.planes = [plane]
    issues = []
    wall_ids = {str(wall["id"]) for floor in composition.floors for wall in floor.wall_segments}
    _validate_site_roof_and_footings(composition, wall_ids, issues)
    failures = [issue for issue in issues if issue.code == "invalid_roof_drainage_source"]
    assert len(failures) == 1, "DRAWING_HANDOFF_ACCEPTS_FOREIGN_DRAINAGE_SOURCE"
    assert failures[0].source_path == "dxf_composition.roof.planes[0].properties.drainage_layout"
    assert failures[0].entity_id == str(plane["id"])
    assert "roof_geometry_sha256" in failures[0].message


def test_declared_drainage_source_map_resolves_each_actual_child_path(actual):
    from app.services.generators.base import DXFCompositionInput
    from app.services.generators.drawing_set_model import _build_source_map, _canonical_composition_payload

    manifest, bundle = actual
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    original = DXFCompositionInput.from_dict(model["composition"])
    baseline = _build_source_map(_canonical_composition_payload(original), model["lineage"])
    original.roof.planes = [declared_drainage_layout(actual)]
    payload = _canonical_composition_payload(original)
    mapped = _build_source_map(payload, model["lineage"])
    children = [entry for entry in mapped["entries"] if entry["entity_type"].startswith("roof_drainage_")]
    source = payload["roof"]["planes"][0]
    expected = {(kind, item["id"]): (index, key) for kind, key in (
        ("gutter", "gutters"), ("outlet", "outlets"), ("flow_path", "flow_paths"))
        for index, item in enumerate(source["properties"]["drainage_layout"][key])}
    assert len(children) == len(expected), "ROOF_DRAINAGE_CHILD_SOURCE_MAP_MISSING"
    for entry in children:
        kind = entry["entity_type"].removeprefix("roof_drainage_")
        source_id = entry["source_ref"]["source_item_id"]
        index, key = expected[(kind, source_id)]
        assert entry["entity_id"] == str(source["id"])+":"+source_id
        assert entry["source_path"] == f"dxf_composition.roof.planes[0].properties.drainage_layout.{key}[{index}]"
        assert entry["source_ref"]["source_id"] == str(source["id"])
    assert [entry for entry in mapped["entries"] if entry not in children] == baseline["entries"]


def declared_layout_readback(actual, tmp_path):
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    manifest, bundle = actual
    manifest, bundle = deepcopy(manifest), dict(bundle)
    path = manifest["drawing_set"]["proofs"]["model"]
    model = json.loads(bundle[path])
    plane = declared_drainage_layout(actual)
    model["composition"]["roof"]["planes"] = [plane]
    model["model_hash"] = drawing_set_semantic_hash(schema=model["schema"],
        source_status=model["source_status"], composition=model["composition"])
    manifest["drawing_set"]["model_hash"] = model["model_hash"]
    bundle[path] = json.dumps(model).encode()
    manifest["drawing_set"]["proof_hashes"]["model"] = sha256(bundle[path]).hexdigest()
    source, errors = _read_roof_edge_source(manifest, bundle)
    assert errors == [], errors
    document = render_drainage_plane(plane, tmp_path / "readback.dxf")
    space = document.layouts.new("ROOF-PLAN")
    space.add_viewport(center=(210., 148.), size=(380., 250.),
        view_center_point=(6325., 9405.), view_height=16000., status=1)
    return source, document


@pytest.mark.parametrize("mutation", ["missing", "shift", "diameter", "layout_hash", "hide", "duplicate",
    "missing_gutter", "shift_gutter", "missing_flow", "shift_flow", "bulge", "close",
    "elevation", "extrusion", "duplicate_xdata", "nonplot", "viewport_freeze", "stroke_width", "wrong_target"])
def test_saved_roof_reader_rejects_corrupted_declared_layout(actual, tmp_path, mutation):
    from app.services.generators.drawing_sheet_scorecard import _check_roof_edge_inventory

    source, document = declared_layout_readback(actual, tmp_path)
    before, _ = _check_roof_edge_inventory(document, list(document.modelspace()), source, "ROOF-PLAN")
    assert before == [], before
    outlet = next(row for row in document.modelspace() if "ROOF_DOWNSPOUT" in tags(row))
    if mutation in {"missing_gutter", "shift_gutter", "missing_flow", "shift_flow", "bulge", "close", "elevation", "stroke_width", "wrong_target"}:
        marker = "ROOF_GUTTER" if mutation.endswith("gutter") else "ROOF_DRAIN_FLOW"
        target = next(row for row in document.modelspace() if marker in tags(row))
        if mutation.startswith("missing"):
            document.modelspace().delete_entity(target)
        elif mutation.startswith("shift"):
            target.translate(10., 0., 0.)
        elif mutation == "bulge":
            points = list(target.get_points("xyseb"))
            x, y, start, end, _ = points[0]
            points[0] = (x, y, start, end, .2)
            target.set_points(points, format="xyseb")
        elif mutation == "close":
            target.close()
        elif mutation == "elevation":
            target.dxf.elevation = 100.
        elif mutation == "stroke_width":
            target.dxf.const_width = 20.
        else:
            target.set_xdata("SCAFFOLD", [(1000, "outlet_id=foreign" if value.startswith("outlet_id=") else value)
                                        for value in tags(target)])
    elif mutation == "missing":
        document.modelspace().delete_entity(outlet)
    elif mutation == "shift":
        outlet.translate(10., 0., 0.)
    elif mutation == "diameter":
        outlet.dxf.radius += 1.
    elif mutation == "layout_hash":
        outlet.set_xdata("SCAFFOLD", [(1000, "layout_sha256="+"0"*64 if value.startswith("layout_sha256=") else value)
                                     for value in tags(outlet)])
    elif mutation == "hide":
        outlet.dxf.invisible = 1
    elif mutation == "extrusion":
        outlet.dxf.extrusion = (1., 0., 0.)
    elif mutation == "duplicate_xdata":
        outlet.set_xdata("SCAFFOLD", [(1000, value) for value in [*tags(outlet), "layout_sha256=duplicate"]])
    elif mutation == "nonplot":
        document.layers.get(outlet.dxf.layer).dxf.plot = 0
    elif mutation == "viewport_freeze":
        viewport, = [v for v in document.layout("ROOF-PLAN").query("VIEWPORT") if int(v.dxf.id) > 1]
        viewport.frozen_layers = [outlet.dxf.layer]
    else:
        document.modelspace().add_entity(outlet.copy())
    path = tmp_path / "corrupt-saved.dxf"
    document.saveas(path)
    saved_document = ezdxf.readfile(path)
    failures, evidence = _check_roof_edge_inventory(saved_document,
        list(saved_document.modelspace()), source, "ROOF-PLAN")
    if mutation in {"nonplot", "viewport_freeze"}:
        assert failures == ["roof_source_boundary_mismatch:"+identity for identity in source], (mutation, failures)
    else:
        assert any("roof_drainage" in failure for failure in failures), (mutation, failures, evidence)
