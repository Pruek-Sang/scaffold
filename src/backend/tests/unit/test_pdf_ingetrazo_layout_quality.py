"""IngeTrazo-grade PDF layout, typography, paper size, and bilingual quality gate.

Verifies all 12 non-electrical SCAFFOLD PDF deliverables:
  - 5 A4 Portrait reports: OWNER-SUMMARY, STR-CALC, C3, PUMP-CALC, X2
  - 7 A3 Landscape drawing sheets: FLR-PLAN-PDF, A2, A6, A7, C4, X3, PIPE-LAYOUT

Electrical deliverables (SLD, E3, E4, LOAD-SCHEDULE, BOQ-ELEC) are intentionally
excluded from this formatting suite per owner scope lock.
"""

from __future__ import annotations

import statistics
import uuid
from typing import Any

import pymupdf
import pytest

from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.structural_document import resolve_structural_document_source
from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    DXFSiteBoundaryInput,
    GeneratorInput,
)
from app.services.generators.elevation_generator import ElevationGenerator
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.foundation_plan_generator import FoundationPlanGenerator
from app.services.generators.load_combination_generator import LoadCombinationGenerator
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.roof_plan_generator import RoofPlanGenerator
from app.services.generators.section_generator import SectionGenerator
from app.services.generators.site_plan_generator import SitePlanGenerator
from app.services.generators.structural_calc_generator import StructuralCalcGenerator
from app.services.generators.validation_report_generator import ValidationReportGenerator

A4_PORTRAIT_PT = (595.28, 841.89)
A3_LANDSCAPE_PT = (1190.55, 841.89)

FORBIDDEN_LEAKS = (
    "Q_day_L=",
    "living_room",
    "master_bedroom",
    "looking_north",
    "looking_south",
    "septic_tank_or_public",
    "derived_preliminary",
    "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW",
    "BUILDING FOOTPRINT - PARTIAL SOURCE",
    "Origin: bottom-left building footprint",
)


async def _sample_generator_input() -> GeneratorInput:
    """Build a self-contained residential GeneratorInput exercising all 12 PDF generators."""
    run_id = uuid.UUID("83afb600-074e-4d5a-9b1f-1234567890ab")
    proj_id = uuid.UUID("11111111-2222-3333-4444-555555555555")
    spec_id = uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    f1_id = uuid.UUID("10000000-0000-0000-0000-000000000001")
    f2_id = uuid.UUID("10000000-0000-0000-0000-000000000002")

    rooms = [
        {"id": "r-liv", "name": "ห้องนั่งเล่น (Living)", "type": "living_room", "room_type": "living_room", "floor_number": 1, "floor_id": str(f1_id), "x": 0.0, "y": 0.0, "width_m": 4.0, "length_m": 5.0, "area_m2": 20.0},
        {"id": "r-kit", "name": "ห้องครัว (Kitchen)", "type": "kitchen", "room_type": "kitchen", "floor_number": 1, "floor_id": str(f1_id), "x": 4.0, "y": 0.0, "width_m": 4.0, "length_m": 3.0, "area_m2": 12.0},
        {"id": "r-wc1", "name": "ห้องน้ำชั้น 1 (Bath 1)", "type": "bathroom", "room_type": "bathroom", "floor_number": 1, "floor_id": str(f1_id), "x": 4.0, "y": 3.0, "width_m": 4.0, "length_m": 2.0, "area_m2": 8.0},
        {"id": "r-bed1", "name": "ห้องนอนใหญ่ (Master Bed)", "type": "bedroom", "room_type": "bedroom", "floor_number": 2, "floor_id": str(f2_id), "x": 0.0, "y": 0.0, "width_m": 5.0, "length_m": 5.0, "area_m2": 25.0},
        {"id": "r-wc2", "name": "ห้องน้ำชั้น 2 (Bath 2)", "type": "bathroom", "room_type": "bathroom", "floor_number": 2, "floor_id": str(f2_id), "x": 5.0, "y": 0.0, "width_m": 3.0, "length_m": 5.0, "area_m2": 15.0},
    ]

    spec_json: dict[str, Any] = {
        "lod": 200,
        "orientation": "east",
        "budget_thb": 3_500_000,
        "floors": 2,
        "occupants": 4,
        "site": {
            "width_m": 16.0,
            "depth_m": 15.0,
            "area_sqw": 60.0,
            "front_setback_m": 3.0,
            "rear_setback_m": 2.0,
            "left_setback_m": 2.0,
            "right_setback_m": 2.0,
        },
        "program": {"floors": 2, "occupants": 4, "bedrooms": 2, "bathrooms": 2},
        "rooms": rooms,
    }

    calc_dict = (await calculate_house(spec_json)).to_dict()
    calc_dict["civil"] = resolve_structural_document_source(calc_dict["civil"], spec_json)
    calc_results: dict[str, Any] = calc_dict

    boq_items = [
        {"discipline": "architecture", "total_price_thb": 850_000.0},
        {"discipline": "civil", "total_price_thb": 1_100_000.0},
        {"discipline": "electrical", "total_price_thb": 220_000.0},
        {"discipline": "sanitary", "total_price_thb": 180_000.0},
        {"discipline": "door_window", "total_price_thb": 250_000.0},
    ]

    site_boundary = DXFSiteBoundaryInput(
        vertices=[(0.0, 0.0), (16000.0, 0.0), (16000.0, 15000.0), (0.0, 15000.0)],
        road_frontage_edges=[(0, 1)],
        road_frontages=[{"start_vertex_index": 0, "end_vertex_index": 1, "road_name": "ถนนโครงการ (Project Road)"}],
    )

    f1_walls = [
        {"id": "w1-s", "start_x_mm": 0.0, "start_y_mm": 0.0, "end_x_mm": 8000.0, "end_y_mm": 0.0, "thickness_mm": 150.0, "height_mm": 3000.0, "is_exterior": True},
        {"id": "w1-e", "start_x_mm": 8000.0, "start_y_mm": 0.0, "end_x_mm": 8000.0, "end_y_mm": 5000.0, "thickness_mm": 150.0, "height_mm": 3000.0, "is_exterior": True},
        {"id": "w1-n", "start_x_mm": 8000.0, "start_y_mm": 5000.0, "end_x_mm": 0.0, "end_y_mm": 5000.0, "thickness_mm": 150.0, "height_mm": 3000.0, "is_exterior": True},
        {"id": "w1-w", "start_x_mm": 0.0, "start_y_mm": 5000.0, "end_x_mm": 0.0, "end_y_mm": 0.0, "thickness_mm": 150.0, "height_mm": 3000.0, "is_exterior": True},
    ]
    fp = [(0.0, 0.0), (8000.0, 0.0), (8000.0, 5000.0), (0.0, 5000.0)]
    dxf_comp = DXFCompositionInput(
        building_id=proj_id,
        profile="thai_residential_2f",
        floor_count=2,
        stair_shaft=None,
        riser_zones=[],
        source_status="preliminary",
        floors=[
            DXFFloorInput(
                floor_id=f1_id,
                floor_number=1,
                level_z_mm=0.0,
                footprint=fp,
                rooms=[r for r in rooms if r["floor_number"] == 1],
                wall_segments=f1_walls,
                openings=[],
            ),
            DXFFloorInput(
                floor_id=f2_id,
                floor_number=2,
                level_z_mm=3000.0,
                footprint=fp,
                rooms=[r for r in rooms if r["floor_number"] == 2],
                wall_segments=[{**w, "id": w["id"].replace("w1", "w2")} for w in f1_walls],
                openings=[],
            ),
        ],
        site_boundary=site_boundary,
    )

    return GeneratorInput(
        project_id=proj_id,
        project_name="บ้านพักอาศัย 2 ชั้น (East 60 sq.w.)",
        project_code="EAST-60",
        design_run_id=run_id,
        spec_id=spec_id,
        spec_version=1,
        spec_json=spec_json,
        calc_results=calc_results,
        boq_items=boq_items,
        rooms=rooms,
        dxf_composition=dxf_comp,
    )


def _inspect_pdf(pdf_bytes: bytes) -> dict[str, Any]:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        sizes: list[tuple[float, float]] = []
        font_sizes: list[float] = []
        full_text_parts: list[str] = []
        for page in doc:
            sizes.append((round(page.rect.width, 2), round(page.rect.height, 2)))
            full_text_parts.append(page.get_text("text"))
            for block in page.get_text("dict").get("blocks", []):
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        if str(span.get("text") or "").strip():
                            font_sizes.append(float(span["size"]))
        return {
            "page_count": len(doc),
            "sizes": sizes,
            "min_font": min(font_sizes) if font_sizes else 0.0,
            "max_font": max(font_sizes) if font_sizes else 0.0,
            "median_font": statistics.median(font_sizes) if font_sizes else 0.0,
            "text": "\n".join(full_text_parts),
        }
    finally:
        doc.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "generator_cls",
    [
        OwnerSummaryGenerator,
        StructuralCalcGenerator,
        LoadCombinationGenerator,
        PumpCalcGenerator,
        ValidationReportGenerator,
    ],
)
async def test_a4_reports_meet_ingetrazo_layout_and_font_standards(generator_cls: type) -> None:
    inp = await _sample_generator_input()
    result = await generator_cls().generate(inp)
    stats = _inspect_pdf(result.content)

    assert stats["page_count"] >= 1
    for pw, ph in stats["sizes"]:
        assert abs(pw - A4_PORTRAIT_PT[0]) < 3.0, f"{result.document_code} width {pw} != A4 Portrait"
        assert abs(ph - A4_PORTRAIT_PT[1]) < 3.0, f"{result.document_code} height {ph} != A4 Portrait"
    assert stats["min_font"] >= 7.4, f"{result.document_code} min font too small: {stats['min_font']:.2f}pt"
    assert stats["median_font"] >= 8.5, f"{result.document_code} median font too small: {stats['median_font']:.2f}pt"
    assert stats["max_font"] < 36.0, f"{result.document_code} giant watermark detected: {stats['max_font']:.1f}pt"
    for leak in FORBIDDEN_LEAKS:
        assert leak not in stats["text"], f"{result.document_code} leaked forbidden token: {leak!r}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "generator_cls",
    [
        FloorPlanPDFGenerator,
        ElevationGenerator,
        SectionGenerator,
        RoofPlanGenerator,
        FoundationPlanGenerator,
        SitePlanGenerator,
        PipeLayoutGenerator,
    ],
)
async def test_a3_drawing_sheets_meet_ingetrazo_layout_and_font_standards(generator_cls: type) -> None:
    inp = await _sample_generator_input()
    result = await generator_cls().generate(inp)
    stats = _inspect_pdf(result.content)

    assert stats["page_count"] >= 1
    for pw, ph in stats["sizes"]:
        assert abs(pw - A3_LANDSCAPE_PT[0]) < 3.0, f"{result.document_code} width {pw} != A3 Landscape"
        assert abs(ph - A3_LANDSCAPE_PT[1]) < 3.0, f"{result.document_code} height {ph} != A3 Landscape"
    assert stats["max_font"] < 36.0, f"{result.document_code} giant watermark detected: {stats['max_font']:.1f}pt"
    for leak in FORBIDDEN_LEAKS:
        assert leak not in stats["text"], f"{result.document_code} leaked forbidden token: {leak!r}"
