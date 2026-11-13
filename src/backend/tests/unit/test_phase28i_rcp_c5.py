"""Real saved RCP C5 source/native evidence and differential emitted-ink checks."""

from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import zipfile

import ezdxf
from ezdxf import bbox
from ezdxf.path import make_path
import pymupdf
import pytest
from shapely.geometry import LineString, box

from app.services.generators import discipline_dxf_package as producer
from app.services.generators import cad_rendered_drafting_gate as reader
from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.cad_font_profile import FONT_FAMILY, FONT_FILENAME
from tests.helpers.report_rcp_cad import data, markers


@pytest.fixture(scope="module")
def actual():
    path = Path(__file__).parents[1] / "fixtures/phase28i_rcp_c5_20261021.zip"
    body = path.read_bytes()
    assert hashlib.sha256(body).hexdigest() == "88fd4fbe4788c75aef2ebbcf68e8d0d238c08ccfac2de583e75b7089af4d22d9"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    provenance = json.loads(files["provenance.json"])
    for name, record in provenance["members"].items():
        assert len(files[name]) == record["bytes"] and hashlib.sha256(files[name]).hexdigest() == record["sha256"]
    with zipfile.ZipFile(io.BytesIO(files["package.zip"])) as archive:
        package = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(package["manifest.json"])
    assert all(manifest[key] == value and value for key, value in provenance["lineage"].items())
    contract = json.loads(package["proofs/cad_package_contract.json"])
    return files, package, manifest, contract


def document(actual):
    return ezdxf.read(io.StringIO(actual[1]["E-ELECTRICAL.dxf"].decode("utf-8-sig")))


def component(actual):
    doc = document(actual)
    sheet = next(row for file in actual[2]["cad_package_contract"]["discipline_files"]
                 if file["file_name"] == "E-ELECTRICAL.dxf" for row in file["sheets"] if row["sheet_id"] == "E-101-R06")
    selected = [entity for entity in doc.modelspace() if data(entity).get("cad_sheet_id") == sheet["sheet_id"]]
    label = next(entity for entity in selected if entity.dxftype() == "MTEXT"
                 and "RCP_LIGHT" in markers(entity) and entity.plain_text().splitlines()[-1] == "L-C-01-4")
    control = next(entity for entity in selected if "RCP_CONTROL" in markers(entity)
                   and data(entity)["controlled_device_id"] == data(label)["device_id"])
    boundary = next(entity for entity in selected if entity.dxftype() == "LWPOLYLINE"
                    and "RCP_ROOM" in markers(entity) and data(entity)["room_id"] == data(label)["room_id"])
    keep = {label.dxf.handle, control.dxf.handle, boundary.dxf.handle}
    for entity in list(doc.modelspace()):
        if entity.dxf.handle not in keep:
            doc.modelspace().delete_entity(entity)
    return doc, sheet, label, control, boundary


@pytest.mark.parametrize("hit", ["chord_only", "curve_only"])
@pytest.mark.parametrize("encoding", ["bulged_polyline", "arc"])
def test_actual_rcp_boundary_reader_follows_curved_ink_not_chord(actual, hit, encoding):
    doc, sheet, label, control, boundary = component(actual)
    if encoding == "arc":
        arc, = list(control.virtual_entities())
        assert arc.dxftype() == "ARC"
        arc.set_xdata("SCAFFOLD", [(tag.code, tag.value) for tag in control.get_xdata("SCAFFOLD")])
        doc.modelspace().add_entity(arc)
        doc.modelspace().delete_entity(control)
        control = arc
    points = [tuple(point)[:2] for point in make_path(control).flattening(.01)]
    curve, chord = LineString(points), LineString([points[0], points[-1]])
    room = bbox.extents([boundary], fast=False)
    scale = float(sheet["viewport_scale"].split(":")[1])
    placements = []
    for x in range(1, 20):
        for y in range(1, 20):
            label.set_location((room.extmin.x+room.size.x*x/20., room.extmin.y+room.size.y*y/20.))
            extent = bbox.extents([label], fast=False)
            expanded = box(extent.extmin.x-scale, extent.extmin.y-scale,
                           extent.extmax.x+scale, extent.extmax.y+scale)
            if not box(room.extmin.x, room.extmin.y, room.extmax.x, room.extmax.y).contains(expanded):
                continue
            if curve.intersects(expanded) == (hit == "curve_only") and chord.intersects(expanded) == (hit == "chord_only"):
                placements.append(tuple(label.dxf.insert))
    assert placements, "Actual curved control needs distinct true-ink/chord regions for differential proof"
    label.set_location(placements[0])
    metrics = reader._model_metrics(doc, sheet)
    assert metrics["rcp_device_boundary_overlap_count"] == int(hit == "curve_only"), (
        "RCP_C5_CHORD_REPLACED_CURVED_INK", hit, metrics["rcp_device_boundary_overlap_examples"])


def test_actual_rcp_room_implicit_closing_edge_is_still_an_obstacle(actual):
    doc, sheet, label, control, boundary = component(actual)
    doc.modelspace().delete_entity(control)
    points = list(boundary.get_points("xy"))
    assert points[-1][0] == points[0][0] == min(x for x, _y in points)
    scale = float(sheet["viewport_scale"].split(":")[1])
    label.set_location((points[0][0]+scale/2., (points[-1][1]+points[0][1])/2.))
    result = reader._model_metrics(doc, sheet)
    assert result["rcp_device_boundary_overlap_count"] == 1, "RCP_C5_IMPLICIT_CLOSING_EDGE_OMITTED"


@pytest.mark.parametrize("existing", [True, False])
def test_real_rcp_emission_pins_same_regular_face_used_for_layout(actual, existing, tmp_path):
    doc = document(actual)
    name = "SCAFFOLD-RCP-REGULAR"
    assert name not in doc.styles
    if existing:
        style = doc.styles.new(name, dxfattribs={"font": "arial.ttf", "width": .8})
        style.set_extended_font_data("Arial", italic=True, bold=True)
    raw = next(row for file in actual[3]["files"] if file["discipline"] == "electrical"
               for row in file["sheets"] if row["sheet_id"] == "E-101")
    fields = deepcopy(raw)
    fields["viewport_policy"] = CadViewportPolicy(**fields["viewport_policy"])
    sheet = CadSheetContract(**fields)
    layout = doc.layout(sheet.sheet_id)
    viewport = next(row for row in layout.query("VIEWPORT") if row.dxf.id > 1 and row.dxf.status > 0)
    producer._draw_rcp_paper_notes(layout, sheet, (), viewport)
    path = tmp_path / "actual-style-reopened.dxf"
    doc.saveas(path)
    result = ezdxf.readfile(path).styles.get(name)
    assert result.dxf.font == FONT_FILENAME and result.dxf.width == 1.
    assert result.dxf.oblique == 0. and result.dxf.generation_flags == 0
    assert result.get_extended_font_data() == (FONT_FAMILY, False, False), "RCP_C5_NATIVE_FACE_SELECTION_UNSPECIFIED"


def test_retained_native_face_mismatch_and_three_line_overlap_are_real_evidence(actual):
    doc, sheet, label, _control, _boundary = component(actual)
    assert doc.styles.get(label.dxf.style).dxf.font.lower() == "arial.ttf"
    pdf = pymupdf.open(stream=actual[0]["electrical-native.pdf"], filetype="pdf")
    sheets = next(row for row in actual[2]["cad_package_contract"]["discipline_files"]
                  if row["file_name"] == "E-ELECTRICAL.dxf")["sheets"]
    page = pdf[[row["sheet_id"] for row in sheets].index(sheet["sheet_id"])]
    spans = [span for block in page.get_text("dict")["blocks"] if "lines" in block
             for line in block["lines"] for span in line["spans"]]
    reference = next(row for row in spans if row["text"] == "L-C-01-5")
    others = [row for row in spans if row["text"] == "Lighting" and row["bbox"][0] > reference["bbox"][0]]
    overlaps = [row for row in others if pymupdf.Rect(row["bbox"]).intersects(pymupdf.Rect(reference["bbox"]))]
    assert reference["font"] == "Arial-BoldMT" and overlaps
    assert label.plain_text().splitlines() == ["Lighting fixture", "L-C-01-4"]


def test_source_equivalent_device_ids_do_not_change_actual_rcp_label_placement(actual):
    outputs = []
    for reverse_ids in (False, True):
        doc = document(actual)
        entities = [entity for entity in doc.modelspace() if data(entity).get("cad_sheet_id") == "E-101-R06"]
        ids = sorted({data(entity)["device_id"] for entity in entities if data(entity).get("device_id")})
        replacements = dict(zip(ids, reversed(ids), strict=True)) if reverse_ids else dict(zip(ids, ids, strict=True))
        for entity in entities:
            if entity.has_xdata("SCAFFOLD"):
                tags = [(tag.code, "device_id="+replacements[str(tag.value).split("=", 1)[1]])
                        if tag.code == 1000 and str(tag.value).startswith("device_id=") else (tag.code, tag.value)
                        for tag in entity.get_xdata("SCAFFOLD")]
                entity.set_xdata("SCAFFOLD", tags)
        callouts = []
        producer._reflow_rcp_device_annotations(entities, paper_callouts=callouts)
        labels = [(entity.plain_text(), tuple(entity.dxf.insert), entity.dxf.attachment_point)
                  for entity in entities if entity.is_alive and entity.dxftype() == "MTEXT"
                  and {"RCP_LIGHT", "RCP_SWITCH"}.intersection(markers(entity))]
        deferred = [(row.name, row.reference, row.anchor) for row in callouts]
        outputs.append((sorted(labels), sorted(deferred)))
    assert outputs[0] == outputs[1], "RCP_C5_OPAQUE_ID_ORDER_CHANGES_GEOMETRY_EQUIVALENT_ANNOTATIONS"


@pytest.mark.parametrize("sheet_id", ["E-101-R03", "E-101-R05"])
def test_real_download_font_checks_include_source_backed_paper_only_annotations(sheet_id):
    from app.services.generators.base import GeneratorInput
    from tests.helpers.report_power_export import verify_legacy_rcp_reference

    path = Path(__file__).parents[1] / "fixtures/phase28i_rcp_font_scope_20261021.zip"
    body = path.read_bytes()
    assert hashlib.sha256(body).hexdigest() == "f88ecb81890a103bdefe876d52f34d6b00960e14553ea9a7b6b2caa082061ae3"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    provenance = json.loads(files["provenance.json"])
    for name, record in provenance["members"].items():
        assert hashlib.sha256(files[name]).hexdigest() == record["sha256"] and len(files[name]) == record["bytes"]
    with zipfile.ZipFile(io.BytesIO(files["package.zip"])) as archive:
        doc = ezdxf.read(io.StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8-sig")))
        manifest = json.loads(archive.read("manifest.json"))
    assert all(manifest[key] == value for key, value in provenance["lineage"].items())
    model = [entity for entity in doc.modelspace() if entity.dxftype() in {"TEXT", "MTEXT"}
             and data(entity).get("cad_sheet_id") == sheet_id and "WCS_NORTH" not in markers(entity)]
    paper = [entity for entity in doc.layout(sheet_id).query("TEXT MTEXT")
             if {"RCP_ROOM_CALLOUT", "RCP_DEVICE_CALLOUT"}.intersection(markers(entity))]
    assert model == [] and len(paper) == 6
    assert sorted(data(entity).get("device_label_field", data(entity).get("room_label_field"))
                  for entity in paper) == ["ceiling", "name", "name", "name", "reference", "reference"]
    assert all(doc.styles.get(entity.dxf.style).get_extended_font_data() == ("Arial", False, False) for entity in paper)
    rows = verify_legacy_rcp_reference(files["package.zip"], GeneratorInput.from_dict(json.loads(files["source-input.json"])))
    selected, = [row for row in rows if row["sheet_id"] == sheet_id]
    assert selected["font_annotation_count"] == 6 and selected["font_face"] == ["Arial", False, False]
    assert selected["font_evidence_scope"] == "LEGACY_REFERENCE_ONLY_NOT_CURRENT"
    assert selected["font_profile_id"] is None and selected["font_sha256"] is None
    assert selected["critical_failures"] == {} and selected["metrics"]["paper_domain_text_count"] == 6
