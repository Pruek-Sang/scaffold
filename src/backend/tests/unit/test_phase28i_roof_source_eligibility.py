"""Actual gable source must not acquire fake hips to satisfy a presence gate."""
import asyncio
from copy import deepcopy
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import ezdxf
import fitz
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


def _declare_roof_members(plane):
    solved = plane["properties"]["solved_geometry"]
    eave = solved["eaves"][0]
    ridge = solved["ridges"][0]
    # Declared test member coordinates on a retained gable; no sizing claim.
    start = [(a+b)/2 for a, b in zip(*eave, strict=True)]
    end = [(a+b)/2 for a, b in zip(*ridge, strict=True)]
    start[2] -= 175
    end[2] -= 175
    plane["properties"]["structure_layout"] = {
        "schema": "scaffold.roof_structure_layout/1",
        "units": "mm",
        "roof_plane_id": str(plane["id"]),
        "roof_geometry_sha256": solved["geometry_sha256"],
        "source_ref": {"source_id": str(plane["id"]), "source_path": "properties.structure_layout"},
        "members": [
            {"id": "RM-F1", "axis_mm": [start, end], "width_mm": 60, "depth_mm": 120,
             "material": "test-steel", "evidence_ref": "unit-test drawing RM-F1"},
        ],
    }
    return plane


@pytest.fixture
def explicit_roof_members(actual):
    return _declare_roof_members(declared_drainage_layout(actual))


@pytest.fixture
def declared_bearing(actual, explicit_roof_members):
    from app.services.generators.roof_structure_model import validate_roof_structure_layout

    manifest, bundle = actual
    manifest, bundle = deepcopy(manifest), dict(bundle)
    path = manifest["drawing_set"]["proofs"]["model"]
    model = json.loads(bundle[path])
    composition = model["composition"]
    plane = explicit_roof_members
    composition["roof"]["planes"] = [plane]
    layout = validate_roof_structure_layout(plane)
    member, = layout.members
    station, offset = .125, 85.
    x, y, axis_z = (a+(b-a)*station for a, b in zip(member.start_mm, member.end_mm, strict=True))
    point = (x, y, axis_z-offset)
    floor = composition["floors"][0]
    column_id = str(uuid4())
    column = {"id": column_id, "floor_id": floor["floor_id"], "column_label": "Test bearing support",
        "x_mm": x, "y_mm": y, "width_mm": 160., "depth_mm": 200.,
        "height_mm": point[2]-floor["level_z_mm"], "source_status": "explicit_design_input",
        "source_ref": {"source_id": column_id}}
    composition.setdefault("columns", []).append(column)
    item = {"id": "B-TEST-01", "member_id": member.id, "column_id": column_id,
        "member_station": station, "seat_below_axis_mm": offset, "evidence_ref": "test-only seat drawing B-TEST-01"}
    plane["properties"]["structure_bearings"] = {
        "schema": "scaffold.roof_structure_bearings/1", "units": "mm",
        "roof_plane_id": layout.roof_plane_id, "structure_layout_sha256": layout.layout_sha256,
        "bearings": [item],
    }
    return manifest, bundle, model, point


@pytest.mark.parametrize("mutation,field", [
    ("layout", "structure_layout_sha256"), ("member", "member_id"), ("column", "column_id"),
    ("station", "member_station"), ("footprint", "column_id"), ("elevation", "seat_below_axis_mm"),
    ("duplicate", "bearings[1].id"), ("duplicate_contact", "bearings[1].member_station"), ("floor", "column_id"),
])
def test_declared_bearing_input_and_saved_model_reject_noncontact(declared_bearing, mutation, field):
    from app.services.generators.base import DXFCompositionInput
    from app.services.generators.drawing_set_model import _validate_site_roof_and_footings
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    manifest, bundle, model, _ = declared_bearing
    payload = model["composition"]
    plane = payload["roof"]["planes"][0]
    raw = plane["properties"]["structure_bearings"]
    item, = raw["bearings"]
    column = next(row for row in payload["columns"] if row["id"] == item["column_id"])
    if mutation == "layout":
        raw["structure_layout_sha256"] = "0"*64
    elif mutation in {"member", "column"}:
        item[field] = str(uuid4())
    elif mutation == "station":
        item[field] = 1.001
    elif mutation == "footprint":
        column["x_mm"] += column["width_mm"]/2+.01
    elif mutation == "elevation":
        column["height_mm"] += .01
    elif mutation == "duplicate":
        raw["bearings"].append(dict(item))
    elif mutation == "duplicate_contact":
        raw["bearings"].append({**item, "id": str(uuid4())})
    else:
        column["floor_id"] = str(uuid4())
    composition = DXFCompositionInput.from_dict(payload)
    issues = []
    _validate_site_roof_and_footings(composition,
        {str(wall["id"]) for floor in composition.floors for wall in floor.wall_segments}, issues)
    findings = [issue for issue in issues if issue.code == "invalid_roof_bearing_source"]

    registry = manifest["drawing_set"]
    path = registry["proofs"]["model"]
    model["model_hash"] = registry["model_hash"] = drawing_set_semantic_hash(
        schema=model["schema"], source_status=model["source_status"], composition=payload)
    bundle[path] = json.dumps(model).encode()
    registry["proof_hashes"]["model"] = sha256(bundle[path]).hexdigest()
    source, errors = _read_roof_edge_source(manifest, bundle)
    assert (len(findings), source is None) == (1, True), (
        f"BEARING_{mutation}: expected rejection at intake and saved-model readback", findings, errors)
    assert findings[0].source_path == "dxf_composition.roof.planes[0].properties.structure_bearings"
    assert findings[0].entity_id == str(plane["id"])
    assert field in findings[0].message and field in errors[0]


def test_declared_bearing_source_map_resolves_member_and_column(declared_bearing):
    from app.services.generators.base import DXFCompositionInput
    from app.services.generators.drawing_set_model import (
        _build_source_map, _canonical_composition_payload, _validate_site_roof_and_footings,
    )
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    manifest, bundle, model, point = declared_bearing
    composition = DXFCompositionInput.from_dict(model["composition"])
    base_composition = deepcopy(composition)
    del base_composition.roof.planes[0]["properties"]["structure_bearings"]
    baseline = []
    issues = []
    wall_ids = {str(wall["id"]) for floor in composition.floors for wall in floor.wall_segments}
    _validate_site_roof_and_footings(base_composition, wall_ids, baseline)
    _validate_site_roof_and_footings(composition, wall_ids, issues)
    assert issues == baseline
    payload = _canonical_composition_payload(composition)
    lookup = _build_source_map(payload, model["lineage"])
    plane, = payload["roof"]["planes"]
    raw = plane["properties"]["structure_bearings"]
    item, = raw["bearings"]
    entries = [entry for entry in lookup["entries"] if entry["entity_type"] == "roof_bearing"]
    assert len(entries) == 1, "DECLARED_BEARING_DROPPED_FROM_SOURCE_MAP"
    entry, = entries
    ref = entry["source_ref"]
    assert entry["entity_id"] == f"{plane['id']}:{item['id']}"
    assert entry["source_path"] == "dxf_composition.roof.planes[0].properties.structure_bearings.bearings[0]"
    assert (ref["member_id"], ref["column_id"], ref["evidence_ref"]) == (
        item["member_id"], item["column_id"], item["evidence_ref"])
    assert ref["structure_layout_sha256"] == raw["structure_layout_sha256"]
    assert ref["contact_mm"] == pytest.approx(point, abs=1e-6)
    assert plane["properties"]["gaps"] == model["composition"]["roof"]["planes"][0]["properties"]["gaps"]

    registry = manifest["drawing_set"]
    path = registry["proofs"]["model"]
    model["composition"] = payload
    model["model_hash"] = registry["model_hash"] = drawing_set_semantic_hash(
        schema=model["schema"], source_status=model["source_status"], composition=payload)
    bundle[path] = json.dumps(model).encode()
    registry["proof_hashes"]["model"] = sha256(bundle[path]).hexdigest()
    source, errors = _read_roof_edge_source(manifest, bundle)
    assert errors == []
    bearing, = source[str(plane["id"])]["_structure_bearings"]
    assert (bearing.id, bearing.member_id, bearing.column_id, bearing.evidence_ref) == (
        item["id"], item["member_id"], item["column_id"], item["evidence_ref"])
    assert bearing.contact_mm == pytest.approx(point, abs=1e-6)


def test_declared_member_axis_is_in_saved_roof_plan(explicit_roof_members, tmp_path):
    source = explicit_roof_members
    layout = source["properties"]["structure_layout"]
    member, = layout["members"]
    doc = render_drainage_plane(source, tmp_path / "roof-member.dxf", (100000., -50000.))
    rows = [row for row in doc.modelspace() if "ROOF_MEMBER_AXIS" in tags(row)]
    assert len(rows) == 1, "DECLARED_ROOF_MEMBER_DROPPED_FROM_PLAN"
    axis = rows[0]
    assert axis.dxftype() == "LINE"
    # Plan ink changes only XY translation, not the declared source.
    for point, key in zip(member["axis_mm"], ["start", "end"], strict=True):
        assert tuple(axis.dxf.get(key)) == pytest.approx((point[0]+100000, point[1]-50000, 0))
    assert {"roof_member_id=RM-F1", f"roof_plane_id={source['id']}",
            f"geometry_sha256={layout['roof_geometry_sha256']}",
            "source_path=properties.structure_layout.members[0]"} <= set(tags(axis))
    assert any("ROOF_STRUCTURE_NEEDS_DATA" in tags(row) for row in doc.modelspace())


@pytest.mark.parametrize(("change", "path"), [
    ("foreign", "roof_geometry_sha256"),
    ("missing_ref", "evidence_ref"),
    ("exterior_axis", "axis_mm"),
    ("above_cover", "axis_mm"),
    ("no_depth", "depth_mm"),
    ("duplicate", "members"),
])
def test_invalid_roof_member_source_cannot_silently_drop_from_export(
    explicit_roof_members, tmp_path, change, path
):
    plane = explicit_roof_members
    layout = plane["properties"]["structure_layout"]
    member = layout["members"][0]
    if change == "foreign":
        layout["roof_geometry_sha256"] = "0"*64
    elif change == "missing_ref":
        del member["evidence_ref"]
    elif change == "exterior_axis":
        member["axis_mm"][0][0] += 123456
    elif change == "above_cover":
        member["axis_mm"][1][2] += 400
    elif change == "no_depth":
        member["depth_mm"] = 0
    else:
        layout["members"].append(deepcopy(member))
    delivered = tmp_path / "must-not-exist.dxf"
    with pytest.raises(ValueError, match=f"ROOF_MEMBER_SOURCE.*{path}"):
        render_drainage_plane(plane, delivered)
    assert not delivered.exists()


@pytest.fixture(scope="module")
def member_package(tmp_path_factory):
    from tests.generators.test_batch_b_source_dims import _make_auxiliary_input
    from tests.helpers.declared_trace_sources import real_trace_export

    input_data = _make_auxiliary_input()
    plane, = input_data.dxf_composition.roof.planes
    _declare_roof_members(plane)
    path = tmp_path_factory.mktemp("member-package") / "roof-member.zip"
    path.write_bytes(real_trace_export(input_data, fresh=True))
    with ZipFile(path) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    return json.loads(bundle["manifest.json"]), bundle, plane


@pytest.mark.parametrize("layout,mutation", [
    ("ELEV-SOUTH", "remove"), ("ELEV-WEST", "hide"), ("ELEV-NORTH", "wrong_source"),
    ("ELEV-EAST", "wrong_text"), ("ROOF-PLAN", "remove"), ("ROOF-PLAN", "hide"),
])
def test_scorecard_rejects_missing_frozen_roof_disclosure(member_package, layout, mutation):
    old_manifest, old_bundle, plane = member_package
    manifest, bundle = deepcopy(old_manifest), dict(old_bundle)
    (floor, summary), = [(floor, row) for floor in manifest["floors"] for row in floor["auxiliary_sheets"]
                        if row["layout_name"] == layout]
    path = floor["dxf_file"]
    document = ezdxf.read(io.StringIO(bundle[path].decode()))
    code = "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"
    marker = "ROOF_STRUCTURE_NEEDS_DATA" if layout == "ROOF-PLAN" else "ELEVATION_ROOF_SOURCE_GAP"
    target, = [row for row in document.modelspace()
        if f"sheet_layout={layout}" in tags(row) and marker in tags(row)
        and (layout == "ROOF-PLAN" or f"gap_code={code}" in tags(row))]
    diagnosis = f"roof_source_gap_disclosure:{plane['id']}:{code}"
    original = build_auxiliary_sheet_scorecards(manifest, bundle)
    before, = [row for row in original["scorecards"] if row["layout_name"] == layout]
    assert "unresolved_source_markers" in before["hard_failures"]
    assert diagnosis not in before["hard_failures"]

    if mutation == "remove":
        document.modelspace().delete_entity(target)
        summary["entity_count"] -= 1
    elif mutation == "hide":
        target.dxf.invisible = 1
    elif mutation == "wrong_text":
        target.dxf.text = "ROOF STRUCTURE VERIFIED"
    else:
        target.set_xdata("SCAFFOLD", [(1000, "geometry_sha256="+"0"*64
            if value.startswith("geometry_sha256=") else value) for value in tags(target)])
    output = io.StringIO()
    document.write(output)
    bundle[path] = output.getvalue().encode()
    changed = build_auxiliary_sheet_scorecards(manifest, bundle)
    after, = [row for row in changed["scorecards"] if row["layout_name"] == layout]
    assert diagnosis in after["hard_failures"], (
        "FROZEN_ROOF_DISCLOSURE_INK_NOT_RECONCILED", layout, mutation, after["hard_failures"])
    assert after["local_verdict"] == "FAIL"


def test_draft_roof_review_is_plane_bound_and_never_grants_approval():
    from app.services.generators.drawing_sheet_scorecard import _check_frozen_roof_disclosures
    from app.services.generators.dxf_section_elevation_views import _draw_roof_source_gaps
    from app.services.generators.roof_drainage_model import plane_roof_gap_assessment
    from app.services.generators.roof_sheet_review import roof_sheet_review
    from tests.unit.civil.test_civil_v2_benchmarks import _asymmetric_one_storey_gable_with_canopy

    geometry = _asymmetric_one_storey_gable_with_canopy()
    planes = geometry["ancillary_geometry"]["roof_planes"]
    document = ezdxf.new()
    document.layers.new("A-ANNO")
    document.appids.new("SCAFFOLD")
    source = {}
    for plane in planes:
        plane["label"] = plane.pop("plane_label")
        props = plane["properties"]
        solved = props["solved_geometry"]
        plane["vertices"] = [point[:2] for point in solved["boundary_mm"]]
        props["gaps"] = ["ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT", "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"]
        codes, hydraulics = plane_roof_gap_assessment(plane, props["gaps"], None)
        assert set(codes) == set(props["gaps"])
        review = roof_sheet_review(plane, hydraulics)
        assert review["status"] == "PRELIMINARY" and review["construction_release"] is False
        assert review["member_checks_passed"] == review["member_checks"] > 0
        source[plane["id"]] = {**solved, "_draft_review": review, "_elevation_gaps": codes}
        assert _draw_roof_source_gaps(
            document.modelspace(), plane, solved, layout_name="SECTION-A-A",
            marker="SECTION_ROOF_SOURCE_GAP", offset_x=0., offset_y=0., audit_tag="test=bound",
        ) == 2
    rows = list(document.modelspace())
    assert {row.dxf.text.split(" / ")[0] for row in rows} == {"R1", "R2-CARPORT"}
    assert all("source_status=needs_engineer_input" in tags(row) for row in rows)

    def failures():
        return _check_frozen_roof_disclosures(
            document, rows, source, "SECTION-A-A", roof_plan=False, section=True)

    assert not failures()
    swapped = source[planes[1]["id"]]["_draft_review"]["draft_sha256"]
    rows[0].set_xdata("SCAFFOLD", [(1000, f"draft_sha256={swapped}" if value.startswith("draft_sha256=")
                                  else value) for value in tags(rows[0])])
    assert len(failures()) == 1
    rows[1].dxf.text = "APPROVED"
    assert len(failures()) == 2


def test_muji_supplied_receiver_ratings_preserve_both_drafts_and_replay_exact_routes():
    from app.services.calculators.roof_draft_design import KEY as DESIGN, read_draft_design, with_draft_design
    from app.services.calculators.roof_draft_drainage import RULE
    from app.services.calculators.roof_drainage_draft import (
        KEY, freeze_eave_drainage, read_eave_hydraulic_evidence, without_verified_eave_drainage,
    )
    from app.services.calculators.roof_site_wind import site_wind
    from app.services.muji_preliminary import with_draft_gutters
    from tests.unit.civil.test_civil_v2_benchmarks import _asymmetric_one_storey_gable_with_canopy

    draft = {"roof": {"rainwater": {"plan_rule": RULE, "draft_diameter_mm": 100}}}
    house = _asymmetric_one_storey_gable_with_canopy()
    bare = without_verified_eave_drainage(house)
    # A new run records the wind of its site, which the house fixture leaves at the older fixed value.
    unrated = with_draft_design(freeze_eave_drainage(bare, house[KEY]), house[DESIGN]["roof_plane_ids"], site_wind(None))
    assert with_draft_gutters(bare, draft) == unrated
    assert "rated_drainage_sha256" not in unrated[DESIGN]
    main, carport = [row["id"] for row in unrated["ancillary_geometry"]["roof_planes"]]
    checks = read_eave_hydraulic_evidence(unrated)
    declarations = deepcopy(unrated[KEY])
    for pid, declaration in declarations.items():
        declaration["hydraulics"]["conveyance"]["receiver_ratings"] = [
            {"id": row["receiver_ref"], "capacity_lpm": row["required_lpm"] + 1.,
             "capacity_ref": f"Test fixture {pid} / {row['receiver_ref']}"}
            for row in checks[pid]["receiver_schedule"]
        ]

    def capture(data):
        explicit = freeze_eave_drainage(bare, data)
        original = deepcopy(explicit)
        result = with_draft_gutters(explicit, draft)
        assert explicit == original
        assert with_draft_gutters(result, draft) is result
        assert without_verified_eave_drainage(result) == bare
        assert set(result[DESIGN]["rated_drainage_sha256"]) == set(data)
        for old, new in zip(unrated["ancillary_geometry"]["roof_planes"],
                            result["ancillary_geometry"]["roof_planes"], strict=True):
            assert read_draft_design(new) == read_draft_design(old) is not None
        return result

    one = read_eave_hydraulic_evidence(capture({main: declarations[main]}))
    assert one[main]["passes"] is True and one[carport] == checks[carport]
    both = capture(declarations)
    assert all(row["passes"] is True for row in read_eave_hydraulic_evidence(both).values())
    partial = deepcopy(declarations)
    rows = partial[main]["hydraulics"]["conveyance"]["receiver_ratings"]
    absent = rows.pop()["id"]
    rows[0]["capacity_lpm"] = 0.01
    report = read_eave_hydraulic_evidence(capture(partial))[main]
    assert report["missing"]["receiver_ratings"] == [absent]
    assert report["shortfalls"]["receivers"] == [rows[0]["id"]] and report["passes"] is False

    foreign = deepcopy(declarations)
    foreign[main]["hydraulics"]["conveyance"]["receiver_ratings"] = (
        declarations[carport]["hydraulics"]["conveyance"]["receiver_ratings"])
    with pytest.raises(ValueError, match="unknown or duplicate terminal receiver"):
        freeze_eave_drainage(bare, foreign)
    changed = deepcopy(declarations)
    changed[main]["hydraulics"]["basis_ref"] = "Different design basis"
    with pytest.raises(ValueError, match="drainage basis differs"):
        with_draft_gutters(freeze_eave_drainage(bare, changed), draft)
    # Tampering with both copies of a rating must still break the saved design binding.
    both[KEY][main]["hydraulics"]["conveyance"]["receiver_ratings"][0]["capacity_lpm"] += 1
    props = both["ancillary_geometry"]["roof_planes"][0]["properties"]
    props["drainage_hydraulics"]["conveyance"]["receiver_ratings"][0]["capacity_lpm"] += 1
    with pytest.raises(ValueError, match="draft design differs"):
        without_verified_eave_drainage(both)


def test_hip_sheet_traces_actual_axes_and_unrated_pits_without_claiming_member_checks():
    from dataclasses import replace
    from app.services.calculators.civil_v2 import run_civil_v2_pipeline
    from app.services.calculators.roof_draft_drainage import with_hip_gutters
    from app.services.generators.roof_drainage_model import plane_roof_gap_assessment
    from app.services.generators.roof_sheet_review import review_text, roof_sheet_review
    from app.services.generators.roof_structure_model import validate_roof_structure_layout
    from tests.unit.civil.test_civil_v2_benchmarks import _l_shaped_hip_two_storey_house

    spec, geometry = _l_shaped_hip_two_storey_house()
    result = run_civil_v2_pipeline(spec=spec, architecture_geometry=geometry, prepare_draft_frame=True)
    snapshot = result["updated_geometry"]
    ancillary = snapshot["ancillary_geometry"]
    roof, = ancillary["roof_planes"]
    boundary = roof["properties"]["solved_geometry"]["boundary_mm"]
    ancillary["roof_plane_boundary_vertices"] = [
        {"roof_plane_id": roof["id"], "vertex_order": i, "x_m": x/1000, "y_m": y/1000, "z_m": z/1000}
        for i, (x, y, z) in enumerate(boundary, 1)
    ]
    plane, = with_hip_gutters(snapshot)["ancillary_geometry"]["roof_planes"]
    plane["vertices"] = [point[:2] for point in boundary]
    structure = validate_roof_structure_layout(plane)
    drainage = "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"
    framing = "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"
    codes, hydraulics = plane_roof_gap_assessment(plane, [drainage, framing], None)
    assert set(codes) == {drainage, framing}
    assert roof_sheet_review(plane, hydraulics, None) is None
    review = roof_sheet_review(plane, hydraulics, structure)
    assert review["member_axes"] == len(structure.members) > 0
    assert review["member_checks"] is None and review["construction_release"] is False
    assert len(review["missing"]["receiver_ratings"]) == 6
    assert "UNRATED RECEIVERS 6" in review_text(review, drainage, "")
    assert "VERIFY FRAME" in review_text(review, framing, "")
    with pytest.raises(ValueError, match="foreign structure"):
        roof_sheet_review(plane, hydraulics, replace(structure, roof_plane_id="other"))


@pytest.fixture(scope="module", params=[True, False], ids=["drafted", "undrafted"])
def roof_pair_package(request, tmp_path_factory):
    """Save one main roof and one carport. Cut A-A crosses both planes and cut B-B only the main roof."""
    from app.services.generators.base import DXFSectionLineInput
    from tests.generators.test_batch_b_source_dims import _make_auxiliary_input
    from tests.helpers.declared_trace_sources import declared_trace_id, real_trace_export
    from tests.unit.civil.test_civil_v2_benchmarks import _asymmetric_one_storey_gable_with_canopy

    source = _make_auxiliary_input()
    composition = source.dxf_composition
    planes, ids = [], {}
    for plane in _asymmetric_one_storey_gable_with_canopy()["ancillary_geometry"]["roof_planes"]:
        props = plane["properties"]
        solved = props["solved_geometry"]
        if not request.param:
            for key in ("draft_design", "structure_layout"):
                del props[key]
        props["gaps"] = sorted({*solved["gaps"], *props["edge_trim"]["gaps"]})
        label = plane.pop("plane_label")
        ids[label] = plane["id"]
        planes.append({**plane, "label": label, "floor_id": str(composition.floors[-1].floor_id),
            "material": "metal_sheet", "roof_type_code": f"{solved['roof_family']}_roof",
            "vertices": [point[:2] for point in solved["boundary_mm"]], "overhang_mm": solved["inputs"]["overhang_mm"],
            "slope_deg": solved["inputs"]["slope_deg"], "slope_direction_deg": solved["inputs"]["slope_direction_deg"],
            "eave_elevation_mm": solved["eave_elevation_mm"], "ridge_elevation_mm": solved["ridge_elevation_mm"],
            "source_status": "preliminary", "source_ref": {"source_table": "unit_roof", "source_id": plane["id"]}})
    composition.roof.planes = planes
    composition.section_lines = [DXFSectionLineInput(
        name, *ends, view, "preliminary", {"source_table": "unit_cut", "source_id": str(declared_trace_id("roof", name))})
        for name, ends, view in (("A-A", (-900., 1600., 11400., 1600.), "looking_north"),
                                 ("B-B", (3000., -900., 3000., 6700.), "looking_east"))]
    path = tmp_path_factory.mktemp("roof-pair") / "pair.zip"
    path.write_bytes(real_trace_export(source, fresh=True))
    with ZipFile(path) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    return json.loads(bundle["manifest.json"]), bundle, ids["R1"], ids["R2-CARPORT"]


@pytest.mark.parametrize(("layout", "damage", "lost"), [
    ("SECTION-A-A", "plane", "carport"), ("SECTION-B-B", "plane", "main"), ("SECTION-B-B", "notes", "main"),
    ("SECTION-A-A", "swap_profile", "both"), ("SECTION-A-A", "swap_notes", "both"), ("SECTION-A-A", "shift", "carport"),
    ("ELEV-SOUTH", "profile", "carport"), ("ELEV-NORTH", "swap_profile", "both"), ("ELEV-WEST", "swap_notes", "both"),
    ("ELEV-EAST", "shift", "main"),
])
def test_a_swapped_or_lost_roof_plane_is_named_on_its_own_sheet(roof_pair_package, layout, damage, lost):
    old_manifest, old_bundle, main, carport = roof_pair_package
    manifest, bundle = deepcopy(old_manifest), dict(old_bundle)
    (floor, summary), = [(floor, row) for floor in manifest["floors"] for row in floor["auxiliary_sheets"]
                         if row["layout_name"] == layout]
    view = "SECTION" if layout.startswith("SECTION") else "ELEVATION"
    profile, note = f"{view}_ROOF_PROFILE", f"{view}_ROOF_SOURCE_GAP"

    def findings():
        report = build_auxiliary_sheet_scorecards(manifest, bundle)
        score, = [row for row in report["scorecards"] if row["layout_name"] == layout]
        assert score["local_verdict"] == "FAIL"
        return {identity for failure in score["hard_failures"] for identity in (main, carport)
                if failure.startswith("roof_") and identity in failure.split(":")}

    assert not findings()
    document = ezdxf.read(io.StringIO(bundle[floor["dxf_file"]].decode()))
    target = main if lost == "main" else carport
    for row in [row for row in document.modelspace() if f"sheet_layout={layout}" in tags(row)]:
        values = tags(row)
        owned = f"roof_plane_id={target}" in values
        if owned and (damage == "plane" or (damage == "notes" and note in values)
                      or (damage == "profile" and profile in values)):
            document.modelspace().delete_entity(row)
            summary["entity_count"] -= 1
        elif owned and damage == "shift" and profile in values:
            row.set_points([(x, y + 50.) for x, y in row.get_points("xy")], format="xy")
        elif (damage == "swap_profile" and profile in values) or (damage == "swap_notes" and note in values):
            exchange = {f"roof_plane_id={main}": f"roof_plane_id={carport}",
                        f"roof_plane_id={carport}": f"roof_plane_id={main}"}
            row.set_xdata("SCAFFOLD", [(1000, exchange.get(value, value)) for value in values])
    if damage == "plane":
        summary["source_refs"] = [value for value in summary["source_refs"] if value != target]
    bundle = saved(bundle, floor["dxf_file"], document)
    assert findings() == ({main, carport} if lost == "both" else {target})


def test_saved_roof_member_package_resolves_member_source_and_preserves_gap(member_package):
    manifest, bundle, plane = member_package
    _, score, criterion = roof_score(manifest, bundle)
    assert criterion["pass"], criterion
    assert "unresolved_source_markers" in score["hard_failures"]
    assert score["marker_counts"]["ROOF_STRUCTURE_NEEDS_DATA"] == 1
    source_map = json.loads(bundle[manifest["drawing_set"]["proofs"]["source_map"]])
    entry, = [entry for entry in source_map["entries"] if entry["entity_type"] == "roof_member"]
    assert entry["entity_id"] == f"{plane['id']}:RM-F1"
    assert entry["source_path"] == "dxf_composition.roof.planes[0].properties.structure_layout.members[0]"
    assert entry["source_ref"]["evidence_ref"] == "unit-test drawing RM-F1"
    doc = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
    roof = [row for row in doc.modelspace() if "cad_sheet_id=A-301" in tags(row)]
    axis, = [row for row in roof if "ROOF_MEMBER_AXIS" in tags(row)]
    boundary, = [row for row in roof if "ROOF_PLANE" in tags(row)]
    assert axis.dxf.linetype == "DASHED" and axis.dxf.color == 7 and axis.dxf.lineweight == 13
    saved_boundary = list(boundary.get_points("xy"))
    shift = [min(p[i] for p in saved_boundary) - min(p[i] for p in plane["vertices"]) for i in (0, 1)]
    member, = plane["properties"]["structure_layout"]["members"]
    for observed, point in zip((axis.dxf.start, axis.dxf.end), member["axis_mm"], strict=True):
        assert tuple(observed) == pytest.approx((point[0]+shift[0], point[1]+shift[1], 0.), rel=0., abs=1e-6)
    viewport, = [item for item in doc.layout("A-301").query("VIEWPORT") if int(item.dxf.id) > 1]
    title, = [item for item in doc.layout("A-301").query("INSERT") if item.dxf.name == "SCAFFOLD-TITLEBLOCK"]
    scale, = [row.dxf.text for row in title.attribs if row.dxf.tag == "SCALE"]
    assert viewport.dxf.view_height/viewport.dxf.height == pytest.approx(
        float(scale.split(":")[1]), rel=0., abs=1e-8)
    for point in viewport.get_transformation_matrix().transform_vertices((axis.dxf.start, axis.dxf.end)):
        assert abs(point.x-viewport.dxf.center.x) < viewport.dxf.width/2
        assert abs(point.y-viewport.dxf.center.y) < viewport.dxf.height/2


@pytest.mark.parametrize(("mutation", "diagnostic"), [
    ("shift", "geometry"), ("remove", "missing"), ("hide", "inventory_or_visibility"), ("width", "binding"),
    ("crop", "outside_viewport"),
])
def test_saved_roof_member_readback_rejects_printed_axis_mutation(member_package, mutation, diagnostic):
    manifest, bundle, _ = member_package
    name, doc = roof_document(manifest, bundle)
    axis, = [row for row in doc.modelspace() if "ROOF_MEMBER_AXIS" in tags(row)]
    if mutation == "shift":
        axis.translate(0., 15., 0.)
    elif mutation == "remove":
        doc.modelspace().delete_entity(axis)
    elif mutation == "hide":
        axis.dxf.invisible = 1
    elif mutation == "crop":
        viewport, = [row for row in doc.layout("ROOF-PLAN").query("VIEWPORT") if int(row.dxf.id) > 1]
        viewport.dxf.view_center_point += (100000., 0.)
    else:
        axis.set_xdata("SCAFFOLD", [(1000, "width_mm=70" if tag == "width_mm=60" else tag) for tag in tags(axis)])
    _, _, criterion = roof_score(manifest, saved(bundle, name, doc))
    assert not criterion["pass"], criterion
    assert any(error.startswith("roof_member_axis:") and error.endswith(f":RM-F1:{diagnostic}")
               for error in criterion["evidence"]["errors"]), criterion


@pytest.fixture(scope="module")
def member_projections(tmp_path_factory):
    from app.services.generators.base import DXFSectionLineInput
    from app.services.generators.elevation_generator import ElevationGenerator
    from tests.generators.test_batch_b_source_dims import _make_auxiliary_input
    from tests.helpers.declared_trace_sources import real_trace_export

    input_data = _make_auxiliary_input()
    composition = input_data.dxf_composition
    plane, = composition.roof.planes
    _declare_roof_members(plane)
    a, b = plane["properties"]["structure_layout"]["members"][0]["axis_mm"]
    x, y = a[0], (a[1]+b[1])/2
    composition.section_lines = [
        DXFSectionLineInput("A", x, a[1]+(b[1]-a[1])/4, x, b[1], "looking_east",
                            "explicit_design_input"),
        DXFSectionLineInput("B", x-1500., y, x+1500., y, "looking_north",
                            "explicit_design_input"),
        DXFSectionLineInput("C", x+500., a[1], x+500., b[1], "looking_east",
                            "explicit_design_input"),
    ]
    root = tmp_path_factory.mktemp("member-projections")
    archive_path = root / "roof-member-views.zip"
    archive_path.write_bytes(real_trace_export(input_data, fresh=True))
    with ZipFile(archive_path) as archive:
        arch = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode("utf-8-sig")))
    pdf = root / "roof-member-elevations.pdf"
    pdf.write_bytes(asyncio.run(ElevationGenerator().generate(input_data)).content)
    return arch, pdf, composition, archive_path, a, b


def test_roof_member_section_ink_matches_finite_cut_and_exact_crossing(member_projections):
    arch, _, composition, _, a, b = member_projections
    expected = {
        "A": [(0., a[2]+(b[2]-a[2])/4), (abs(b[1]-a[1])*0.75, b[2])],
        "B": [(1500., (a[2]+b[2])/2)],
        "C": [],
    }
    for section in composition.section_lines:
        rows = [row for row in arch.modelspace() if f"sheet_layout=SECTION-{section.section_id}" in tags(row)]
        ground, = [row for row in rows if "SECTION_GROUND" in tags(row)]
        ink = [row for row in rows if "SECTION_ROOF_MEMBER_AXIS" in tags(row)]
        target = expected[section.section_id]
        assert len(ink) == bool(target), ("CAD_FINITE_ROOF_MEMBER_CUT", section.section_id)
        if target:
            row = ink[0]
            assert "roof_member_id=RM-F1" in tags(row)
            expected_type = "LINE" if len(target) == 2 else "POINT"
            assert row.dxftype() == expected_type
            points = (row.dxf.start, row.dxf.end) if len(target) == 2 else (row.dxf.location,)
            sheet_id, = [tag.split("=", 1)[1] for tag in tags(row) if tag.startswith("cad_sheet_id=")]
            viewport, = [item for item in arch.layout(sheet_id).query("VIEWPORT") if int(item.dxf.id) > 1]
            for position in viewport.get_transformation_matrix().transform_vertices(points):
                assert abs(position.x-viewport.dxf.center.x) < viewport.dxf.width/2
                assert abs(position.y-viewport.dxf.center.y) < viewport.dxf.height/2
            for point, (station, height) in zip(points, target, strict=True):
                assert (point.x-ground.dxf.start.x, point.y-ground.dxf.start.y) == pytest.approx(
                    (station, height), rel=0., abs=1e-6)


def test_roof_member_elevation_cad_and_pdf_vectors_agree(member_projections):
    arch, pdf, composition, _, a, b = member_projections
    expected_directions = ("SOUTH", "NORTH", "WEST", "EAST")
    with fitz.open(pdf) as doc:
        # Member axes belong to the line views. Each links to its own finish view.
        sides = len(expected_directions)
        assert len(doc) == 2 * sides
        for direction, page in zip(expected_directions, doc.pages(0, sides), strict=True):
            material = doc[page.number + sides]
            assert f"A2({page.number + 1}/{len(doc)})" in "".join(material.get_text().split())
            assert f"A2({material.number + 1}/{len(doc)})" in "".join(page.get_text().split())
            model = [row for row in arch.modelspace() if f"sheet_layout=ELEV-{direction}" in tags(row)]
            rows = [row for row in model if "ELEVATION_ROOF_MEMBER_AXIS" in tags(row)]
            assert len(rows) == 1, ("CAD_ELEVATION_MEMBER_AXIS_MISSING", direction)
            axis = rows[0]
            ground, = [row for row in model if "ELEVATION_GROUND" in tags(row)]
            assert axis.dxf.linetype == "DASHED" and axis.dxf.lineweight == 13
            xy = [p for floor in composition.floors for p in floor.footprint]
            index = 0 if direction in ("NORTH", "SOUTH") else 1
            reverse = direction in ("NORTH", "WEST")
            origin = (max if reverse else min)(p[index] for p in xy)
            for point, source in zip((axis.dxf.start, axis.dxf.end), (a, b), strict=True):
                proj = origin-source[index] if reverse else source[index]-origin
                assert (point.x-ground.dxf.start.x, point.y-ground.dxf.start.y) == pytest.approx(
                    (proj, source[2]), rel=0., abs=1e-6)
            text = page.get_text()
            assert "ROOF MEMBER AXES - HIDDEN REFERENCE" in text
            assert "Roof structure needs engineer input" in text
            strokes = [item for row in page.get_drawings() if row.get("color")
                       and abs(row["color"][0]-.18) < .001 and row.get("dashes") != "[] 0"
                       for item in row["items"] if item[0] == "l"]
            assert len(strokes) == 1, ("PDF_ELEVATION_MEMBER_AXIS_MISSING", direction)
            scale = int(text.split("SCALE 1:", 1)[1].split()[0])
            factor = 72/25.4/scale
            _, first, last = strokes[0]
            assert ((last.x-first.x)/factor, -(last.y-first.y)/factor) == pytest.approx(
                (axis.dxf.end.x-axis.dxf.start.x, axis.dxf.end.y-axis.dxf.start.y), rel=0., abs=1.)
            assert page.rect.contains(fitz.Rect(min(first.x, last.x), min(first.y, last.y),
                                                max(first.x, last.x), max(first.y, last.y)))


def test_saved_elevation_reader_rejects_axis_shift_without_length_change(member_projections):
    from pypdf import PdfWriter
    from pypdf.generic import FloatObject
    from app.services.generators.cad_truth_gate import verify_elevation_pdf_against_cad

    _, pdf, _, archive_path, _, _ = member_projections
    cad_bytes = archive_path.read_bytes()
    verdict = verify_elevation_pdf_against_cad(pdf.read_bytes(), cad_bytes)
    checks = {item["check"]: item for item in verdict["checks"] if item["check"].endswith(":roof_member_axes")}
    assert len(checks) == 4 and all(item["pass"] for item in checks.values()), checks
    writer = PdfWriter(clone_from=io.BytesIO(pdf.read_bytes()))
    page = writer.pages[0]
    contents = page.get_contents()
    assert contents is not None
    active, shifted = False, 0
    for operands, operator in contents.operations:
        if operator == b"G":
            active = abs(float(operands[0])-.18) < .001
        elif active and operator in {b"m", b"l"}:
            operands[0] = FloatObject(float(operands[0])+5)
            shifted += 1
            if shifted == 2:
                break
    assert shifted == 2
    page.replace_contents(contents)
    output = io.BytesIO()
    writer.write(output)
    altered = verify_elevation_pdf_against_cad(output.getvalue(), cad_bytes)
    assert "A2:SOUTH:roof_member_axes" in altered["errors"], altered["errors"]
    assert all(f"A2:{direction}:roof_member_axes" not in altered["errors"] for direction in ("NORTH", "WEST", "EAST"))


def test_a6_section_pdf_uses_same_ground_roof_and_member_cut_as_delivered_cad(member_projections):
    from app.services.generators.base import GeneratorInput
    from app.services.generators.geometry_loader import FloorLevel, SectionLine, load_geometry
    from app.services.generators.section_generator import SectionGenerator
    from tests.helpers.report_roof_drainage import pdf_source_payload
    from tests.helpers.report_roof_views import verify_section_pdf_cut_ink

    arch, _, composition, archive_path, _, _ = member_projections
    plane, = composition.roof.planes
    geo = load_geometry(pdf_source_payload(plane))
    geo.floors = [FloorLevel(f.floor_number, f"L{f.floor_number}", f.level_z_mm,
                            f.level_z_mm-f.slab_thickness_mm, f.slab_thickness_mm) for f in composition.floors]
    geo.section_lines = [
        SectionLine(s.section_id, s.start_x_mm/1000, s.start_y_mm/1000,
                    s.end_x_mm/1000, s.end_y_mm/1000, s.view_direction)
        for s in composition.section_lines
    ]
    # This is the normal web input shape: both the canonical handoff and older
    # geometry adapter are available. They must not select different cut truth.
    with ZipFile(archive_path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    source = GeneratorInput.from_dict({
        **{key: manifest[key] for key in ("project_id", "design_run_id", "spec_id", "export_id")},
        "project_code": "BB02-A6", "project_name": "BB02 Section Cut Test", "spec_version": 2,
    })
    source.dxf_composition = deepcopy(composition)
    before = deepcopy(source.dxf_composition)
    source.geometry_data = geo
    result = asyncio.run(SectionGenerator().generate(source))
    import pymupdf

    with pymupdf.open(stream=result.content, filetype="pdf") as doc:
        visible_text = "\n".join(page.get_text() for page in doc)
    assert str(source.design_run_id) not in visible_text
    assert f"RUN {source.design_run_id.hex[:8].upper()}" in visible_text
    assert str(source.design_run_id) in result.metadata["audit_tag"]
    pdf = archive_path.with_name("roof-member-sections.pdf")
    pdf.write_bytes(result.content)
    assert source.dxf_composition == before
    checks = verify_section_pdf_cut_ink(pdf.read_bytes(), arch, composition.section_lines)
    assert [row["axes"] for row in checks] == [1, 1, 0]
    assert all(row["roof_paths"] > 0 and row["levels"] == 2 for row in checks)
    assert result.metadata["source_status"] == "needs_engineer_input"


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
