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
    assert list(msp.query('LINE[layer=="X-NORT"]'))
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
    assert "SCAFFOLD-RUN:SCN-A:v3" in text
    assert ":exp-" in text
    assert "m\u00b2" in text
    assert "\u0e22" not in text

    metadata_text = " ".join(str(value) for value in reader.metadata.values())
    assert "SCAFFOLD" in metadata_text
    assert "SCAFFOLD-BIM-GEOMETRY-v1.0" in metadata_text
    assert ":exp-" in metadata_text
