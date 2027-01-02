"""IngeTrazo-grade PDF layout, typography, paper size, and bilingual quality gate.

Verifies all 12 non-electrical SCAFFOLD PDF deliverables:
  - 5 A4 Portrait reports: OWNER-SUMMARY, STR-CALC, C3, PUMP-CALC, X2
  - 7 A3 Landscape drawing sheets: FLR-PLAN-PDF, A2, A6, A7, C4, X3, PIPE-LAYOUT

Electrical deliverables (SLD, E3, E4, LOAD-SCHEDULE, BOQ-ELEC) are intentionally
excluded from this formatting suite per owner scope lock.
"""

from __future__ import annotations

import dataclasses
import re
import statistics
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Any

import numpy as np
import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from app.services.bim_lapin.preview_renderer import PILE_STUB_M, _pile_triangles
from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.structural_document import resolve_structural_document_source
from app.services.generators.arch_3d_sheets_generator import Arch3DSheetsGenerator
from app.services.generators.artifact_render import artifact_render_scope
from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFloorInput,
    DXFSiteBoundaryInput,
    GeneratorInput,
)
from app.services.generators.elevation_generator import ElevationGenerator
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.foundation_plan_generator import FoundationPlanGenerator
from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
from app.services.generators.load_combination_generator import LoadCombinationGenerator
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator
from app.services.generators.pdf_design_system import draw_go_eng_hybrid_sheet_chrome, draw_ingetrazo_sheet_frame
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.receptacle_plan_generator import ReceptaclePlanGenerator
from app.services.generators.roof_plan_generator import RoofPlanGenerator
from app.services.generators.section_generator import SectionGenerator
from app.services.generators.site_plan_generator import SitePlanGenerator
from app.services.generators.structural_calc_generator import StructuralCalcGenerator
from app.services.generators.validation_report_generator import ValidationReportGenerator
from tests.unit.test_phase3_4_bim_and_sheets import _sample_snapshot

A4_PORTRAIT_PT = (595.28, 841.89)
A3_PORTRAIT_PT = (841.89, 1190.55)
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
async def test_no_section_heading_of_the_validation_report_ends_a_page() -> None:
    inp = await _sample_generator_input()
    seen = set()
    # Each added finding moves the later headings down one row, so some of them meet the end of a page.
    for extra in range(0, 30, 2):
        calc = {**inp.calc_results, "layout_probe": {"warnings": [f"Layout probe {n}" for n in range(extra)]}}
        result = await ValidationReportGenerator().generate(dataclasses.replace(inp, calc_results=calc))
        doc = pymupdf.open(stream=result.content, filetype="pdf")
        for page in doc:
            lines = [
                (line["bbox"][1], "".join(span["text"] for span in line["spans"]).strip())
                for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
            ]
            for top, text in lines:
                section = re.match(r"([2-4](?:\.1)?)\. \S|(3\.1) \S", text)
                if section is None:
                    continue
                seen.add(section[1] or section[2])
                below = [t for y, t in lines if t and top + 12 < y < page.rect.height - 60]
                assert below, (extra, page.number + 1, text)
        doc.close()
    assert {"2", "3", "4"} <= seen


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
    export_id = uuid.uuid4()
    inp = dataclasses.replace(inp, export_id=export_id)
    with artifact_render_scope(datetime(2030, 11, 1, tzinfo=timezone.utc), export_id):
        result = await generator_cls().generate(inp)
    if generator_cls in (ElevationGenerator, SectionGenerator):
        with pymupdf.open(stream=result.content, filetype="pdf") as doc:
            for page in doc:
                footer = [span for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                          for span in line["spans"] if span["origin"][1] > page.rect.height - 10 * mm]
                notice, fields = sorted(footer, key=lambda span: span["origin"][0])
                assert "Design source 01 NOV 2030" in notice["text"]
                assert str(inp.design_run_id)[:8].upper() in notice["text"]
                assert "NOT FOR CONSTRUCTION" in notice["text"]
                for key in ("รุ่น", "ผู้เขียน", "ผู้ตรวจ", "ผู้รับรอง", "เลขใบอนุญาต"):
                    assert key + " ____" in fields["text"]
                assert notice["bbox"][2] + 3 * mm < fields["bbox"][0]
                assert all(page.rect.contains(pymupdf.Rect(span["bbox"])) for span in footer)
    stats = _inspect_pdf(result.content)

    assert stats["page_count"] >= 1
    for pw, ph in stats["sizes"]:
        is_a3_l = abs(pw - A3_LANDSCAPE_PT[0]) < 3.0 and abs(ph - A3_LANDSCAPE_PT[1]) < 3.0
        is_a3_p = abs(pw - A3_PORTRAIT_PT[0]) < 3.0 and abs(ph - A3_PORTRAIT_PT[1]) < 3.0
        assert is_a3_l or is_a3_p, f"{result.document_code} size ({pw}x{ph}) != A3 Portrait/Landscape"
    assert stats["max_font"] < 36.0, f"{result.document_code} giant watermark detected: {stats['max_font']:.1f}pt"
    for leak in FORBIDDEN_LEAKS:
        assert leak not in stats["text"], f"{result.document_code} leaked forbidden token: {leak!r}"


@pytest.mark.asyncio
async def test_narrow_north_house_uses_a3_portrait_true_scale_and_extra_large_typography() -> None:
    """North 50 sq.w. narrow-deep house (5.4 x 14.5 m) must pick A3 Portrait @ 1:50 with >= 10pt text."""
    proj_id = uuid.UUID("22222222-2222-3333-4444-555555555555")
    run_id = uuid.UUID("93afb600-074e-4d5a-9b1f-1234567890ab")
    spec_id = uuid.UUID("bbbbbbbb-bbbb-cccc-dddd-eeeeeeeeeeee")
    f1_id = uuid.UUID("20000000-0000-0000-0000-000000000001")

    specs = [
        ("r-park", "Parking", "parking", 0.0, 0.0, 5.4, 4.5),
        ("r-liv", "Living Room", "living_room", 0.0, 4.5, 5.4, 4.0),
        ("r-kit", "Kitchen", "kitchen", 0.0, 8.5, 3.4, 3.0),
        ("r-wc1", "Bathroom 1", "bathroom", 3.4, 8.5, 2.0, 3.0),
        ("r-bed1", "Bedroom 1", "bedroom", 0.0, 11.5, 5.4, 3.0),
    ]
    rooms: list[dict[str, Any]] = []
    walls: list[dict[str, Any]] = []
    verts_spec: list[dict[str, Any]] = []
    devices: list[DXFDeviceInput] = []
    for rk, name, rtype, x, y, w, length_m in specs:
        rid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"north-gate:{rk}"))
        pts_mm = [(x * 1000, y * 1000), ((x + w) * 1000, y * 1000), ((x + w) * 1000, (y + length_m) * 1000), (x * 1000, (y + length_m) * 1000)]
        rooms.append({
            "id": rid, "name": name, "type": rtype, "room_type": rtype,
            "floor_number": 1, "floor_id": str(f1_id), "x": x, "y": y,
            "width_m": w, "length_m": length_m, "area_m2": round(w * length_m, 2),
            "boundary_vertices": pts_mm,
        })
        for vi, (px, py) in enumerate(pts_mm):
            verts_spec.append({"room_id": rid, "vertex_order": vi, "x_m": px / 1000.0, "y_m": py / 1000.0})
        for ei in range(4):
            p1, p2 = pts_mm[ei], pts_mm[(ei + 1) % 4]
            walls.append({
                "id": f"w-{rk}-{ei}", "room_id": rid,
                "start_x_mm": p1[0], "start_y_mm": p1[1], "end_x_mm": p2[0], "end_y_mm": p2[1],
                "thickness_mm": 150.0, "height_mm": 3000.0, "is_exterior": ei in (0, 2),
            })
        lid = uuid.uuid5(uuid.NAMESPACE_URL, f"north-lgt:{rk}")
        devices.extend([
            DXFDeviceInput(
                id=lid, device_type="light", mounting="ceiling",
                x_mm=(x + w * 0.5) * 1000, y_mm=(y + length_m * 0.5) * 1000,
                label=f"L-C-01-{rk.upper()}", floor_number=1, room_id=rid,
                circuit_id="C-L1", source_status="derived_preliminary",
                properties={"placement_model_hash": "north-v1"},
                source_ref={"source_model_hash": "north-topo-v1"},
            ),
            DXFDeviceInput(
                id=uuid.uuid5(uuid.NAMESPACE_URL, f"north-sw:{rk}"), device_type="switch", mounting="wall",
                x_mm=(x + 0.4) * 1000, y_mm=(y + 0.4) * 1000,
                label=f"S-C-01-{rk.upper()}", floor_number=1, room_id=rid,
                circuit_id="C-L1", source_status="derived_preliminary",
                properties={"controlled_device_ids": [str(lid)], "placement_model_hash": "north-v1"},
                source_ref={"source_model_hash": "north-topo-v1"},
            ),
            DXFDeviceInput(
                id=uuid.uuid5(uuid.NAMESPACE_URL, f"north-rec:{rk}"), device_type="receptacle", mounting="wall",
                x_mm=(x + 0.4) * 1000, y_mm=(y + length_m * 0.6) * 1000,
                label=f"R-C-01-{rk.upper()}", floor_number=1, room_id=rid,
                circuit_id="C-P1", requires_rcd=rtype in ("bathroom", "kitchen"),
                rcd_type="RCBO" if rtype in ("bathroom", "kitchen") else None,
                source_status="derived_preliminary",
            ),
        ])

    inp = GeneratorInput(
        project_id=proj_id, project_name="North 50 sq.w. (5.4x14.5m)", project_code="NORTH-50",
        design_run_id=run_id, spec_id=spec_id, spec_version=1,
        spec_json={"lod": 200, "orientation": "north", "rooms": rooms, "room_boundary_vertices": verts_spec},
        rooms=rooms,
        dxf_composition=DXFCompositionInput(
            building_id=proj_id, profile="north_50", floor_count=1,
            stair_shaft=None, riser_zones=[], source_status="derived_preliminary",
            floors=[DXFFloorInput(
                floor_id=f1_id, floor_number=1, level_z_mm=0.0,
                footprint=[(0.0, 0.0), (5400.0, 0.0), (5400.0, 14500.0), (0.0, 14500.0)],
                rooms=rooms, wall_segments=walls, openings=[],
            )],
            devices=devices,
        ),
    )

    for gen_cls in (FloorPlanPDFGenerator, LightingRCPGenerator, ReceptaclePlanGenerator):
        res = await gen_cls().generate(inp)
        stats = _inspect_pdf(res.content)
        pw, ph = stats["sizes"][0]
        assert abs(pw - A3_PORTRAIT_PT[0]) < 3.0 and abs(ph - A3_PORTRAIT_PT[1]) < 3.0, (
            f"{res.document_code} expected A3 Portrait for narrow 5.4x14.5m house, got {pw}x{ph}"
        )
        assert res.metadata.get("sheet_orientation") == "portrait"
        assert "SCALE 1:50" in stats["text"], f"{res.document_code} must render North house at true 1:50"
        assert stats["min_font"] >= 10.0, f"{res.document_code} min font {stats['min_font']:.2f}pt < 10.0pt"
        assert stats["max_font"] < 36.0, f"{res.document_code} giant watermark detected: {stats['max_font']:.1f}pt"
        if res.document_code == "E4":
            # Verify E4 printed scale matches measured wall vector scale!
            with pymupdf.open(stream=res.content, filetype="pdf") as doc:
                wall_pts = [
                    pt for item in doc[0].get_drawings()
                    if item.get("color") and abs(item["color"][0] - 0.2) < 0.01 and abs(item["width"] - 0.55) < 0.01
                    for kind, *pts in item["items"] if kind == "l" for pt in pts
                ]
                xs = [p.x for p in wall_pts]
                ys = [p.y for p in wall_pts]
                measured_w_mm = (max(xs) - min(xs)) * 25.4 / 72.0
                measured_h_mm = (max(ys) - min(ys)) * 25.4 / 72.0
                assert abs(measured_w_mm - 5400.0 / 50.0) < 0.05
                assert abs(measured_h_mm - 14500.0 / 50.0) < 0.05
                assert re.search(r"R-C-01-R-KIT\s*/\s*RCBO\s*/\s*C-P1", stats["text"])


@pytest.mark.parametrize("size", [A3, landscape(A3)])
@pytest.mark.parametrize("chrome", [draw_go_eng_hybrid_sheet_chrome, draw_ingetrazo_sheet_frame])
def test_responsibility_fields_are_blank_and_clear_of_the_warning(size, chrome):
    raw = BytesIO()
    c = Canvas(raw, pagesize=size)
    chrome(c, *size, project_name="MUJI", project_code="R13", drawing_title_th="ผังพื้น",
           drawing_title_en="FLOOR PLAN", scale_text="1:75", sheet_no="A-01",
           short_ref="REF-" + "R" * 140, date_str="2030-11-01")
    c.save()
    with pymupdf.open(stream=raw.getvalue(), filetype="pdf") as pdf:
        page = pdf[0]
        assert "2030-11-01" in page.get_text()
        footer = [s for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                  for s in line["spans"] if s["origin"][1] > page.rect.height - 10 * mm]
        notice, fields = sorted(footer, key=lambda s: s["origin"][0])
        assert "NOT FOR CONSTRUCTION" in notice["text"]
        for key in ("รุ่น", "ผู้เขียน", "ผู้ตรวจ", "ผู้รับรอง", "เลขใบอนุญาต"):
            assert key + " ____" in fields["text"]
        assert notice["bbox"][2] + 3 * mm < fields["bbox"][0]
        assert page.rect.contains(pymupdf.Rect(fields["bbox"]))


@pytest.mark.parametrize("shape", ["circular", "square"])
@pytest.mark.parametrize("stub", [True, False])
def test_pile_geometry_uses_issued_length_or_the_declared_stub(shape, stub):
    pile = dict(x_m=2.0, y_m=3.0, top_z_m=-0.65, diameter_m=0.3, length_m=13.0,
                length_requires_geotechnical_input=stub, shape=shape)
    points = np.array(_pile_triangles(pile)).reshape(-1, 3)
    assert points[:, 2].min() == pytest.approx(-0.65 - (PILE_STUB_M if stub else 13.0))
    assert points[:, 2].max() == pytest.approx(-0.65)
    radii = np.linalg.norm(points[:, :2] - [2.0, 3.0], axis=1)
    assert radii.max() == pytest.approx(0.15 if shape == "circular" else 0.15 * np.sqrt(2))


@pytest.mark.asyncio
async def test_a12_prints_every_frozen_pile_and_the_stub_limitation():
    snap = _sample_snapshot()
    snap["architecture_geometry"]["ancillary_geometry"]["foundations_v2"] = [
        {"footing_code": "PF1", "foundation_type": "pile_cap", "width_m": 1.6, "length_m": 1.6,
         "center_x_m": 0.0, "center_y_m": 0.0, "depth_m": 0.55, "pile_diameter_mm": 220,
         "pile_coordinates_local_m": [[-0.4, -0.4], [-0.4, 0.4], [0.4, -0.4], [0.4, 0.4]]}]
    source = GeneratorInput(
        project_id=uuid.uuid5(uuid.NAMESPACE_DNS, "p34-proj"), project_name="Pile review", project_code="P-BIM01",
        design_run_id=uuid.uuid5(uuid.NAMESPACE_DNS, "p34-run-2"), spec_version=1, spec_json=snap,
        calc_results={}, boq_items=[], export_id=uuid.uuid5(uuid.NAMESPACE_DNS, "p34-exp-1"),
    )
    result = await Arch3DSheetsGenerator().generate(source)
    assert result.metadata["coordination_counts"]["piles"] == 4
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        page = pdf[result.metadata["sheet_ids"].index("A-12/3")]
        text = " ".join(page.get_text().split())
        assert "เสาเข็ม 4" in text
        assert "ห้ามวัดความยาวจากภาพ" in text
        assert len(page.get_images()) >= 2
