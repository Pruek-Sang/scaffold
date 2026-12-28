"""Pure generator tests for the drawing convention contract."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from typing import Any

import ezdxf
import pytest
from pypdf import PdfReader

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    CANONICAL_LAYER_BY_NAME,
    LEGACY_LAYER_NAMES,
)
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from tests.helpers.cad_symbols import symbol_parts


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """No-op override: these tests do not use DB roles."""

    return None


@pytest.fixture
def drawing_input() -> GeneratorInput:
    floor_id = uuid.UUID("10000000-0000-0000-0000-000000000001")
    return GeneratorInput(
        project_id=uuid.UUID("10000000-0000-0000-0000-000000000010"),
        project_name="Scenario A House",
        project_code="SCN-A",
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000020"),
        spec_id=uuid.UUID("10000000-0000-0000-0000-000000000021"),
        spec_version=3,
        export_id=uuid.UUID("10000000-0000-0000-0000-000000000030"),
        rooms=[
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000101"),
                "name": "Living",
                "type": "living_room",
                "room_type": "living_room",
                "width_m": 4.2,
                "length_m": 5.1,
                "area_m2": 21.42,
                "floor_id": floor_id,
                "floor_name": "Ground Floor",
                "floor_number": 1,
            },
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000102"),
                "name": "Bedroom",
                "type": "bedroom",
                "room_type": "bedroom",
                "width_m": 3.3,
                "length_m": 3.6,
                "area_m2": 11.88,
                "floor_id": floor_id,
                "floor_name": "Ground Floor",
                "floor_number": 1,
            },
        ],
        calc_results={
            "architecture": {
                "rooms": [
                    {"name": "Living", "area_m2": 21.42},
                    {"name": "Bedroom", "area_m2": 11.88},
                ]
            }
        },
        spec_json={"version": 3, "lod_level": 200, "site": {"front_orientation": "east"}},
    )


def _load_dxf(content: bytes) -> Any:
    if zipfile.is_zipfile(io.BytesIO(content)):
        with zipfile.ZipFile(io.BytesIO(content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            content = bundle.read(manifest["floors"][0]["dxf_file"])
    return ezdxf.read(io.StringIO(content.decode("utf-8")))


def _xdata_text(entity: Any) -> str:
    try:
        return " ".join(str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD))
    except Exception:
        return ""


@pytest.mark.asyncio
async def test_dxf_uses_canonical_layers_units_and_audit_xdata(
    drawing_input: GeneratorInput,
) -> None:
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    assert doc.dxfversion == "AC1024"
    assert doc.header.get("$INSUNITS") == 4
    assert result.metadata["object_count"] == 2
    assert result.metadata["floor_count"] == 1

    dxf_layers = {layer.dxf.name: layer.dxf.color for layer in doc.layers}
    for name, spec in CANONICAL_LAYER_BY_NAME.items():
        if name == "DEFPOINTS":
            # ezdxf creates "Defpoints" automatically — either name is acceptable
            assert "Defpoints" in dxf_layers or name in dxf_layers, (
                f"Expected DEFPOINTS or Defpoints layer, found: {sorted(dxf_layers.keys())}"
            )
            continue
        assert name in dxf_layers, (
            f"Missing canonical layer '{name}'. Found: {sorted(dxf_layers.keys())}"
        )
        assert dxf_layers[name] == spec.color, (
            f"Layer '{name}' color {dxf_layers[name]} != expected {spec.color}"
        )

    entity_layers = {
        entity.dxf.layer
        for layout in (doc.modelspace(), doc.layout("Layout1"))
        for entity in layout
        if entity.dxftype() != "VIEWPORT"
    }
    assert not entity_layers.intersection(LEGACY_LAYER_NAMES)
    assert not entity_layers.intersection({"0", "DEFPOINTS", "Defpoints"})

    title_entities = [
        entity
        for entity in doc.layout("Layout1")
        if getattr(entity.dxf, "layer", "") == "X-TBLK"
    ]
    assert title_entities
    assert any(":exp-" in _xdata_text(entity) for entity in title_entities)


@pytest.mark.asyncio
async def test_dxf_room_polygons_are_unique_and_snapped(
    drawing_input: GeneratorInput,
) -> None:
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)
    msp = doc.modelspace()

    room_areas = list(msp.query('LWPOLYLINE[layer=="A-ROOM"]'))
    room_annotations = list(msp.query('TEXT[layer=="A-ROOM"]'))
    assert len(room_areas) == 2
    annotation_text = {entity.dxf.text for entity in room_annotations}
    assert {"Living", "Bedroom"}.issubset(annotation_text)
    assert {"21.4 m2", "11.9 m2"}.issubset(annotation_text)

    for polyline in room_areas:
        assert polyline.closed
        assert len(polyline) >= 4
        for x, y in polyline.get_points("xy"):
            assert x % 100 == 0
            assert y % 100 == 0

    assert list(msp.query('LINE[layer=="A-GRID"]'))
    assert [part for part in symbol_parts(msp.query('INSERT[layer=="X-NORT"]')) if part.dxftype() == "LINE"]
    assert list(doc.layout("Layout1").query('LWPOLYLINE[layer=="X-SCBAR"]'))

    drawing_titles = [
        entity
        for entity in msp.query('TEXT[layer=="A-ANNO"]')
        if entity.dxf.text == "FLOOR PLAN - LEVEL 1"
    ]
    assert len(drawing_titles) == 1
    assert "DRAWING_TITLE" in _xdata_text(drawing_titles[0])


@pytest.mark.asyncio
async def test_pdf_is_a3_sheet_without_blank_page_and_has_audit_text(
    drawing_input: GeneratorInput,
) -> None:
    result = await FloorPlanPDFGenerator().generate(drawing_input)
    reader = PdfReader(io.BytesIO(result.content))

    assert len(reader.pages) == 1
    page = reader.pages[0]
    assert float(page.mediabox.width) == pytest.approx(1190.55, abs=1.0)
    assert float(page.mediabox.height) == pytest.approx(841.89, abs=1.0)

    text = page.extract_text() or ""
    assert "FLOOR PLAN" in text
    assert "SCALE 1:50" in text
    assert f"REF: {str(drawing_input.design_run_id)[:8].upper()}" in text
    assert "m\u00b2" in text
    assert "\ufffd" not in text and "\u25a1" not in text

    metadata_text = " ".join(str(value) for value in reader.metadata.values())
    assert "SCAFFOLD" in metadata_text
    assert "SCAFFOLD-BIM-GEOMETRY-v1.0" in metadata_text
    assert (f"SCAFFOLD-RUN:SCN-A:v3:run-{drawing_input.design_run_id}:exp-{drawing_input.export_id}"
            in metadata_text)


@pytest.mark.parametrize(
    ("length_m", "expected_scale"),
    [(5.0, 50), (9.0, 75), (13.8, 100), (18.5, 150)],
)
@pytest.mark.asyncio
async def test_paired_floor_plan_scale_reserves_actual_dimension_ink(
    drawing_input: GeneratorInput, length_m: float, expected_scale: int,
) -> None:
    from copy import deepcopy

    import pymupdf
    from ezdxf import bbox

    from app.services.generators.base import DXFCompositionInput, DXFFloorInput
    from app.services.generators.drawing_conventions import (
        A3_DRAWING_VIEWPORT_HEIGHT_MM,
        A3_DRAWING_VIEWPORT_WIDTH_MM,
    )
    from app.services.generators.dxf_generator import _LEGACY_FLOOR_PLAN_FROZEN_LAYERS

    source = deepcopy(drawing_input)
    room = deepcopy(source.rooms[0])
    room.update(x=0.0, y=0.0, width_m=4.2, length_m=length_m, area_m2=4.2 * length_m)
    source.rooms = [room]
    source.dxf_composition = DXFCompositionInput(
        building_id=uuid.UUID("10000000-0000-0000-0000-000000000040"),
        profile="paired_scale_boundary_test", floor_count=1,
        source_status="derived_preliminary", stair_shaft=None, riser_zones=[],
        floors=[DXFFloorInput(
            floor_id=room["floor_id"], floor_number=1, level_z_mm=0.0,
            footprint=[], rooms=[room], wall_segments=[], openings=[],
        )],
    )
    before = deepcopy(source.dxf_composition)
    dxf_result = await DXFGenerator().generate(source)
    pdf_result = await FloorPlanPDFGenerator().generate(source)
    assert source.dxf_composition == before
    document = _load_dxf(dxf_result.content)
    for layout in document.layouts:
        if layout.name != "Model":
            assert layout.dxf.plot_configuration_file == "AutoCAD PDF (High Quality Print).pc3"
            assert layout.dxf.paper_size == "ISO_full_bleed_A3_(420.00_x_297.00_MM)"
    viewport = next(vp for vp in document.layout("Layout1").query("VIEWPORT")
                    if vp.dxf.id > 1)
    scale = viewport.dxf.view_height / viewport.dxf.height
    assert scale == pytest.approx(expected_scale)
    pdf_scale = pdf_result.metadata["drawing_scales"][0]
    assert pdf_scale <= expected_scale
    if length_m > 4.2 * 1.15:
        assert pdf_result.metadata["sheet_orientation"] == "portrait"
    ink = bbox.extents([
        entity for entity in document.modelspace()
        if entity.dxf.layer not in _LEGACY_FLOOR_PLAN_FROZEN_LAYERS
    ], fast=True)
    assert ink.size.x / scale <= A3_DRAWING_VIEWPORT_WIDTH_MM
    assert ink.size.y / scale <= A3_DRAWING_VIEWPORT_HEIGHT_MM
    dimensions = {float(dim.get_measurement())
                  for dim in document.modelspace().query("DIMENSION")}
    assert {4200.0, length_m * 1000.0} <= dimensions
    with pymupdf.open(stream=pdf_result.content, filetype="pdf") as pdf:
        assert len(pdf) == 1
        text = pdf[0].get_text()
        assert f"SCALE 1:{pdf_scale}" in text
        assert f"{length_m * 1000:.0f} mm" in text
        room_dimensions = [
            span for span in pdf[0].get_texttrace()
            if span["size"] == pytest.approx(10)
            and "".join(chr(char[0]) for char in span["chars"]) in {"4200 mm", f"{length_m * 1000:.0f} mm"}
        ]
        assert len(room_dimensions) == 2
        assert all(span["type"] == 0 and max(span["color"]) < 0.2 for span in room_dimensions)
        segments = [
            (item[1], item[2]) for drawing in pdf[0].get_drawings()
            for item in drawing["items"] if item[0] == "l"
        ]
        # Independently measure the plotted overall-width dimension, not metadata.
        assert any(abs(a.y - b.y) < 0.01 and
                   abs(abs(a.x - b.x) * 25.4 / 72 - 4200 / pdf_scale) < 0.05
                   for a, b in segments)
