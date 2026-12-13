"""Actual roof-view XYZ controls and missing source-coordination gap disclosure."""
from __future__ import annotations

import asyncio
from dataclasses import asdict
from collections import Counter
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
import pytest

from app.services.generators.base import DXFCompositionInput
from app.services.generators.drawing_conventions import APPID_SCAFFOLD, xdata_strings
from tests.helpers.report_architectural_cad import recorded_architecture_composition
from tests.helpers.report_rcp_cad import markers, data
from tests.helpers.report_roof_views import render_actual_roof_views, roof_gap_readback, verify_roof_view_geometry
from tests.unit.test_phase28i_floor_plate_facade_datum import CASES


@pytest.mark.parametrize(("code", "topic"), [
    ("FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW", "ราคาต่อหน่วย"),
    ("FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT", "การยึดติดตั้ง"),
    ("ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT", "ระบบระบายน้ำหลังคา"),
    ("ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT", "กรอบหลังคา"),
    ("ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT", "โครงสร้างหลังคา"),
    ("SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT", "ฝ้าชายคา"),
])
def test_roof_notice_matches_only_the_exact_source_warning(code, topic):
    from app.services.generators.pdf_design_system import humanize_warning

    text = code.replace("_", " ")
    assert topic in humanize_warning(text, exact=True)
    assert humanize_warning(text, exact=True) == humanize_warning(code)
    unknown = "UNVERIFIED " + text
    assert humanize_warning(unknown, exact=True) == unknown


@pytest.fixture(params=CASES, ids=[case[0] for case in CASES])
def downloaded_roof_source(request):
    case, name, expected_sha = request.param
    path = Path(__file__).resolve().parents[1] / "fixtures" / name
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected_sha
    with ZipFile(BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        registry = manifest["drawing_set"]
        model = archive.read(registry["proofs"]["model"])
        assert hashlib.sha256(model).hexdigest() == registry["proof_hashes"]["model"]
        composition = DXFCompositionInput.from_dict(json.loads(model)["composition"])
        document = ezdxf.read(StringIO(archive.read("A-ARCH.dxf").decode("utf-8-sig")))
    assert any(floor.floor_plate_source is not None for floor in composition.floors)
    return case, path, raw, composition, document


def test_actual_download_roof_projection_uses_full_floor_profile_datum(downloaded_roof_source):
    case, path, raw, composition, document = downloaded_roof_source
    before = asdict(composition)
    result = verify_roof_view_geometry(document, composition)
    actual_pairs = {(row["view"], row["roof_id"]) for row in result["views"]}
    expected_pairs = {(f"ELEV-{direction}", str(plane["id"]))
                      for direction in ("NORTH", "SOUTH", "WEST", "EAST")
                      for plane in composition.roof.planes}
    assert expected_pairs <= actual_pairs, (case, result)
    assert len(actual_pairs) == len(result["views"])
    assert asdict(composition) == before and path.read_bytes() == raw


def test_a6_pdf_replay_matches_fresh_cad_from_downloaded_source(downloaded_roof_source, tmp_path):
    from app.services.generators.base import GeneratorInput
    from app.services.generators.section_generator import SectionGenerator
    from tests.helpers.document_semantic_expectations import validate_document_semantics
    from tests.helpers.report_roof_views import verify_section_pdf_cut_ink

    case, path, raw, composition, _ = downloaded_roof_source
    with ZipFile(BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    source = GeneratorInput.from_dict({
        **{key: manifest[key] for key in ("project_id", "design_run_id", "spec_id", "export_id")},
        "project_code": f"A6-REPLAY-{case}", "spec_version": manifest["spec_version"],
        "dxf_composition": asdict(composition),
    })
    result = asyncio.run(SectionGenerator().generate(source))
    validate_document_semantics(result.content, "A6")
    pdf = tmp_path / f"{case}-sections.pdf"
    pdf.write_bytes(result.content)
    # Old CAD can contain the recorded footing defect. Reopen fresh CAD from
    # the same immutable snapshot, and independently check source corners below.
    fresh = render_actual_roof_views(composition, tmp_path)
    checks = verify_section_pdf_cut_ink(pdf.read_bytes(), fresh, composition.section_lines)
    assert [row["section_id"] for row in checks] == ["A-A", "B-B"]
    assert all(row["levels"] == len(composition.floors) and row["structural_outlines"] > 0 for row in checks)
    assert path.read_bytes() == raw


@pytest.mark.parametrize("reverse_inventory", [False, True])
def test_section_footing_projection_is_from_source_corners(
    downloaded_roof_source, tmp_path, reverse_inventory
):
    case, _, _, composition, _ = downloaded_roof_source
    first = composition.section_lines[0]
    footings = composition.footings.footings
    # For A-A the cut is horizontal, so X stations are exact differences.
    assert first.start_y_mm == first.end_y_mm and first.end_x_mm > first.start_x_mm
    if reverse_inventory:
        footings.reverse()
    doc = render_actual_roof_views(composition, tmp_path)
    sheet = [row for row in doc.modelspace() if data(row).get("sheet_layout") == "SECTION-A-A"]
    ground, = [row for row in sheet if "SECTION_GROUND" in markers(row)]
    selected = [row for row in sheet if "SECTION_FOOTING" in markers(row)]
    assert selected, case
    if case == "one-floor":
        projected, = selected
        assert data(projected)["projection_status"] == "projected"
        # The four actual boxes are symmetrically tied. The lower-left world
        # anchor wins even when every input row is presented in reverse.
        winner = min(footings, key=lambda row: (row["x_mm"], row["y_mm"]))
        assert data(projected)["footing_id"] == str(winner["id"])
    for outline in selected:
        match, = [row for row in footings if str(row["id"]) == data(outline)["footing_id"]]
        low = match["x_mm"] - first.start_x_mm
        high = low + match["width_mm"]
        if data(outline)["projection_status"] == "cut":
            low, high = max(0., low), min(first.end_x_mm-first.start_x_mm, high)
            assert match["y_mm"] <= first.start_y_mm <= match["y_mm"]+match["length_mm"]
        limits = [x-ground.dxf.start.x for x, _ in outline.get_points("xy")]
        assert (min(limits), max(limits)) == pytest.approx((low, high), abs=1e-6), (
            "SECTION_FOOTING_CHANGES_SOURCE_X", case, match["id"])


@pytest.mark.parametrize("shift", [-75., 75.])
def test_full_profile_reader_rejects_actual_roof_displacement(downloaded_roof_source, tmp_path, shift):
    _case, path, raw, composition, document = downloaded_roof_source
    verify_roof_view_geometry(document, composition)
    entity = next(row for row in document.modelspace() if "ELEVATION_ROOF_PROFILE" in markers(row))
    entity.translate(shift, 0, 0)
    altered = tmp_path / "altered-roof-not-original-download.dxf"
    document.saveas(altered)
    with pytest.raises(AssertionError, match="R16-ROOF_VIEW_GEOMETRY"):
        verify_roof_view_geometry(ezdxf.readfile(altered), composition)
    assert path.read_bytes() == raw


@pytest.mark.parametrize("field,value,message", [
    ("profile_sha256", "0" * 64, "floor profile hash"),
    ("floor_id", "00000000-0000-0000-0000-000000000001", "floor profile owner"),
    ("units", "mm", "floor profile units"),
])
def test_roof_reader_rejects_invalid_supplied_profile(downloaded_roof_source, field, value, message):
    _case, path, raw, composition, document = downloaded_roof_source
    profile = next(floor.floor_plate_source for floor in composition.floors
                   if floor.floor_plate_source is not None)
    profile[field] = value
    with pytest.raises(ValueError, match=message):
        verify_roof_view_geometry(document, composition)
    assert path.read_bytes() == raw


@pytest.fixture
def composition():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return recorded_architecture_composition(json.loads(raw))


def actual(composition, tmp_path):
    document = render_actual_roof_views(composition, tmp_path)
    (tmp_path / "composition.json").write_text(json.dumps(asdict(composition), sort_keys=True, default=str), encoding="utf-8")
    return document


@pytest.mark.parametrize("audit", ["elevation_gaps", "section_gaps", "elevation_geometry", "section_geometry"])
def test_actual_roof_sections_and_elevations(composition, tmp_path: Path, audit: str):
    document = actual(composition, tmp_path)
    geometry = verify_roof_view_geometry(document, composition)
    gaps = roof_gap_readback(document, composition)
    (tmp_path / "roof-view-readback.json").write_text(json.dumps({
        "audit": audit, "geometry": geometry, "gaps": gaps}, indent=2), encoding="utf-8")
    if audit.endswith("gaps"):
        prefix = "ELEV-" if audit == "elevation_gaps" else "SECTION-"
        missing = [row for row in gaps if row["view"].startswith(prefix) and not row["visible"]]
        assert missing == [], f"R16-A401-1/R16-A501-1: actual roof views omit source coordination gaps: {missing}"


@pytest.mark.parametrize("corruption", ["missing", "shifted", "hash"])
def test_roof_view_geometry_reader_detects_altered_actual_ink(composition, tmp_path: Path, corruption: str):
    document = actual(composition, tmp_path)
    verify_roof_view_geometry(document, composition)
    entity = next(row for row in document.modelspace() if "SECTION_ROOF_PROFILE" in markers(row))
    if corruption == "missing":
        document.modelspace().delete_entity(entity)
    elif corruption == "shifted":
        entity.translate(0, 10, 0)
    else:
        entity.set_xdata(APPID_SCAFFOLD, [(tag.code, "geometry_sha256=ALTERED_READER_CONTROL" if
            tag.code == 1000 and str(tag.value).startswith("geometry_sha256=") else tag.value)
            for tag in entity.get_xdata(APPID_SCAFFOLD)])
    with pytest.raises(AssertionError, match="R16-ROOF_"):
        verify_roof_view_geometry(document, composition)


@pytest.mark.parametrize("mode", ["visible", "white", "hidden_layer"])
def test_roof_gap_reader_accepts_real_text_not_invisible_metadata(composition, tmp_path: Path, mode: str):
    document = actual(composition, tmp_path)
    rows = roof_gap_readback(document, composition)
    assert rows and all(row["visible"] for row in rows)
    for entity in list(document.modelspace()):
        if markers(entity) & {"SECTION_ROOF_SOURCE_GAP", "ELEVATION_ROOF_SOURCE_GAP"}:
            document.modelspace().delete_entity(entity)
    rows = roof_gap_readback(document, composition)
    assert rows and all(not row["visible"] for row in rows)
    layer = "READER-CONTROL-NOT-PRODUCT"
    document.layers.new(layer, dxfattribs={"color": 7, "plot": 0 if mode == "hidden_layer" else 1})
    for index, row in enumerate(rows):
        entity = document.modelspace().add_text(row["gap_code"].replace("_", " "), dxfattribs={
            "layer": layer, "height": 125., "true_color": 0xFFFFFF if mode == "white" else 0x000000})
        entity.set_placement((0, -60000-index*220))
        entity.set_xdata(APPID_SCAFFOLD, xdata_strings("ROOF_SOURCE_GAP",
            f"sheet_layout={row['view']}", f"roof_plane_id={row['roof_id']}", f"gap_code={row['gap_code']}"))
    observed = roof_gap_readback(document, composition)
    assert len(observed) == len(rows) and all(row["visible"] is (mode == "visible") for row in observed)
    document.saveas(tmp_path / "altered-reader-control-not-product.dxf")


@pytest.mark.parametrize("scale", [50., 100., 250.])
def test_actual_source_gap_rows_remain_readable_separate_and_source_bound(composition, tmp_path, scale):
    from ezdxf import bbox
    from app.services.generators.dxf_section_elevation_views import (
        fit_elevation_gap_notes, fit_section_gap_notes, fit_elevation_dimension_lanes,
    )
    document = actual(composition, tmp_path)
    before = asdict(composition)
    expected = roof_gap_readback(document, composition)
    assert len(expected) == 18 and all(row['visible'] for row in expected)
    for layout in sorted({row['view'] for row in expected}):
        entities = [entity for entity in document.modelspace() if data(entity).get('sheet_layout') == layout]
        if layout.startswith('ELEV-'):
            fit_elevation_dimension_lanes(entities, scale)
            fit_elevation_gap_notes(entities, scale)
        else:
            fit_section_gap_notes(entities, scale)
        notes = [entity for entity in entities
                 if markers(entity) & {'SECTION_ROOF_SOURCE_GAP', 'ELEVATION_ROOF_SOURCE_GAP'}]
        plane_ids = {row['roof_id'] for row in expected if row['view'] == layout}
        expected_notes = {(str(plane['id']), code) for plane in composition.roof.planes
                          if str(plane['id']) in plane_ids for code in plane['properties']['gaps']}
        assert Counter((data(note)['roof_plane_id'], data(note)['gap_code']) for note in notes) == Counter(
            {identity: 1 for identity in expected_notes}), ('ROOF_SOURCE_GAP_NOTE_INVENTORY', layout)
        rectangles = []
        for note in notes:
            binding = data(note)
            plane, = [plane for plane in composition.roof.planes if str(plane['id']) == binding['roof_plane_id']]
            assert binding['geometry_sha256'] == plane['properties']['solved_geometry']['geometry_sha256']
            assert binding['gap_code'] in plane['properties']['gaps']
            assert note.dxf.text == binding['gap_code'].replace('_', ' ')
            assert note.dxf.height / scale >= 2.5
            box = bbox.extents([note], fast=False)
            rectangles.append((box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y))
        ordered = sorted(rectangles, key=lambda box: box[1])
        assert all(upper[1] - lower[3] >= scale for lower, upper in zip(ordered, ordered[1:])), (
            'ROOF_SOURCE_GAP_NOTE_ROWS_TOUCH_OR_OVERLAP', layout, scale, ordered)
    path = tmp_path / 'actual-final-scale-source-gaps.dxf'
    document.saveas(path)
    import ezdxf
    reopened = ezdxf.readfile(path)
    assert all(row['visible'] for row in roof_gap_readback(reopened, composition))
    verify_roof_view_geometry(reopened, composition)
    assert asdict(composition) == before


def test_section_outside_actual_roof_does_not_invent_a_cut_or_gap_note(composition, tmp_path):
    from dataclasses import replace
    variant = replace(composition, section_lines=[replace(section,
        start_x_mm=section.start_x_mm + 100000., end_x_mm=section.end_x_mm + 100000.)
        for section in composition.section_lines])
    document = actual(variant, tmp_path)
    verify_roof_view_geometry(document, variant)
    assert not any(markers(entity) & {"SECTION_ROOF_PROFILE", "SECTION_ROOF_SOURCE_GAP"}
                   for entity in document.modelspace())
    rows = roof_gap_readback(document, variant)
    assert rows and all(row['view'].startswith('ELEV-') and row['visible'] for row in rows), (
        'ROOF_SOURCE_GAP_ORACLE_INVENTS_UNAFFECTED_SECTION', rows)
