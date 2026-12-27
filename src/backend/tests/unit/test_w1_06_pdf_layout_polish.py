"""Regression tests for W1-06 2D PDF layout polish (NEW-43, NEW-45, NEW-46, NEW-47)."""

from __future__ import annotations

import uuid
from io import BytesIO
from typing import Any

import pymupdf
import pytest
from reportlab.lib.pagesizes import A2, A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from app.services.calculators.orchestrator import calculate_house
from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    DXFSectionLineInput,
    GeneratorInput,
)
from app.services.generators.elevation_generator import ElevationGenerator
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.pdf_design_system import (
    GO_ENG_SIDEBAR_WIDTH_MM,
    SHEET_BORDER_INSET_MM,
    draw_go_eng_hybrid_sheet_chrome,
    project_lines,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.sld_generator import SLDGenerator


def _make_two_storey_asymmetric_input() -> tuple[dict[str, Any], DXFCompositionInput]:
    """Build a 2-storey house whose L2 is half as wide as L1, plus structural grids & section lines."""
    f1_id = uuid.UUID("30000000-0000-0000-0000-000000000001")
    f2_id = uuid.UUID("30000000-0000-0000-0000-000000000002")
    rooms_f1 = [
        {"id": "r1-liv", "name": "Living Room", "type": "living_room", "room_type": "living_room",
         "floor_number": 1, "floor_id": str(f1_id), "x": 0.0, "y": 0.0, "width_m": 6.0, "length_m": 5.0, "area_m2": 30.0},
        {"id": "r1-util", "name": "Utility Room", "type": "utility", "room_type": "utility",
         "floor_number": 1, "floor_id": str(f1_id), "x": 6.0, "y": 0.0, "width_m": 1.5, "length_m": 2.0, "area_m2": 3.0},
        {"id": "r1-park", "name": "Parking", "type": "parking", "room_type": "parking",
         "floor_number": 1, "floor_id": str(f1_id), "x": 7.5, "y": 0.0, "width_m": 6.0, "length_m": 5.0, "area_m2": 30.0},
        {"id": "r1-bath", "name": "Bathroom 1", "type": "bathroom", "room_type": "bathroom",
         "floor_number": 1, "floor_id": str(f1_id), "x": 6.0, "y": 2.0, "width_m": 1.8, "length_m": 2.2, "area_m2": 3.96},
    ]
    rooms_f2 = [
        {"id": "r2-bed1", "name": "Bedroom 1", "type": "bedroom", "room_type": "bedroom",
         "floor_number": 2, "floor_id": str(f2_id), "x": 0.0, "y": 0.0, "width_m": 3.5, "length_m": 5.0, "area_m2": 17.5},
        {"id": "r2-hall", "name": "Hallway Floor 2", "type": "hallway", "room_type": "hallway",
         "floor_number": 2, "floor_id": str(f2_id), "x": 3.5, "y": 0.0, "width_m": 1.2, "length_m": 5.0, "area_m2": 6.0},
        {"id": "r2-bath2", "name": "Bathroom 2", "type": "bathroom", "room_type": "bathroom",
         "floor_number": 2, "floor_id": str(f2_id), "x": 4.7, "y": 0.0, "width_m": 1.8, "length_m": 2.2, "area_m2": 3.96},
    ]

    def _box_walls(prefix: str, w_mm: float, h_mm: float, fid: uuid.UUID, rid: str) -> list[dict[str, Any]]:
        pts = [(0.0, 0.0), (w_mm, 0.0), (w_mm, h_mm), (0.0, h_mm)]
        return [
            {
                "id": f"{prefix}-{i}",
                "floor_id": str(fid),
                "room_id": rid,
                "start_x_mm": pts[i][0],
                "start_y_mm": pts[i][1],
                "end_x_mm": pts[(i + 1) % 4][0],
                "end_y_mm": pts[(i + 1) % 4][1],
                "thickness_mm": 150.0,
                "height_mm": 3000.0,
                "is_exterior": True,
            }
            for i in range(4)
        ]

    f1_walls = _box_walls("w1", 13500.0, 5000.0, f1_id, "r1-liv")
    f2_walls = _box_walls("w2", 6500.0, 5000.0, f2_id, "r2-bed1")

    grids = [
        {"axis_direction": "X", "axis_label": "A", "position_m": 0.0},
        {"axis_direction": "X", "axis_label": "B", "position_m": 6.0},
        {"axis_direction": "X", "axis_label": "C", "position_m": 13.5},
        {"axis_direction": "Y", "axis_label": "1", "position_m": 0.0},
        {"axis_direction": "Y", "axis_label": "2", "position_m": 5.0},
    ]
    spec: dict[str, Any] = {
        "lod": 200,
        "orientation": "east",
        "budget_thb": 4_000_000,
        "floors": 2,
        "occupants": 4,
        "rooms": [*rooms_f1, *rooms_f2],
        "architecture_geometry": {"ancillary_geometry": {"structural_grids_v2": grids}},
    }
    comp = DXFCompositionInput(
        building_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        profile="thai_residential_2f",
        floor_count=2,
        stair_shaft=None,
        riser_zones=[],
        source_status="preliminary",
        floors=[
            DXFFloorInput(
                floor_id=f1_id, floor_number=1, level_z_mm=0.0,
                footprint=[(0.0, 0.0), (13500.0, 0.0), (13500.0, 5000.0), (0.0, 5000.0)],
                rooms=rooms_f1, wall_segments=f1_walls, openings=[],
            ),
            DXFFloorInput(
                floor_id=f2_id, floor_number=2, level_z_mm=3000.0,
                footprint=[(0.0, 0.0), (6500.0, 0.0), (6500.0, 5000.0), (0.0, 5000.0)],
                rooms=rooms_f2, wall_segments=f2_walls, openings=[],
            ),
        ],
        section_lines=[
            DXFSectionLineInput(
                section_id="A-A",
                start_x_mm=-1500.0,
                start_y_mm=2500.0,
                end_x_mm=15000.0,
                end_y_mm=2500.0,
                view_direction="north",
            ),
        ],
    )
    return spec, comp


@pytest.mark.asyncio
async def test_floor_plan_l2_section_marker_never_overflows_into_right_panel() -> None:
    """NEW-43: Wide L1 section cut lines must stay strictly inside the L2 plan viewport."""
    spec, comp = _make_two_storey_asymmetric_input()
    inp = GeneratorInput(
        project_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        project_name="Asymmetric 2F",
        project_code="W1-06-FP",
        design_run_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        spec_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        spec_version=1,
        spec_json=spec,
        rooms=spec["rooms"],
        dxf_composition=comp,
    )
    res = await FloorPlanPDFGenerator().generate(inp)
    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        assert len(doc) == 2
        l2 = doc[1]
        # Right schedule panel starts around ~56% of page width on A3 Landscape.
        # Section A badge text "A" (font size 10.5pt) must remain strictly left of panel.
        panel_x_pt = l2.rect.width * 0.56
        a_badges = [
            span for block in l2.get_text("dict")["blocks"] if block["type"] == 0
            for line in block["lines"] for span in line["spans"]
            if span["text"].strip() == "A" and span["size"] >= 10.0
        ]
        assert len(a_badges) == 2, f"Expected 2 section A badges on L2, got {len(a_badges)}"
        assert all(span["bbox"][2] < panel_x_pt for span in a_badges), (
            f"Section A badge overflowed into right panel (panel_x={panel_x_pt:.1f}): {a_badges}"
        )


@pytest.mark.asyncio
async def test_sld_branch_breaker_labels_stack_cleanly_without_column_overlap() -> None:
    """NEW-46: each branch has one ID and rotated rating in its own clear column."""
    from app.services.generators.electrical_models import build_electrical_models
    from tests.helpers.report_sld_pdf import diagram_labels

    spec, comp = _make_two_storey_asymmetric_input()
    calc = (await calculate_house(spec)).to_dict()
    inp = GeneratorInput(
        project_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        project_name="SLD Test",
        project_code="W1-06-SLD",
        design_run_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        spec_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        spec_version=1,
        spec_json=spec,
        calc_results=calc,
        rooms=spec["rooms"],
        dxf_composition=comp,
    )
    res = await SLDGenerator().generate(inp)
    topology, _ = build_electrical_models(inp)
    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        seen = []
        for page in doc:
            if "SCAFFOLD - SINGLE LINE DIAGRAM" not in page.get_text():
                continue
            labels = diagram_labels(page, topology)
            seen.extend(cid for _, cid, role in labels if role == "diagram_breaker")
            breaker_spans = [s for s, _, role in labels if role in {"diagram_breaker", "diagram_rating"}]
            for idx, left in enumerate(breaker_spans):
                for right in breaker_spans[idx + 1:]:
                    overlap = pymupdf.Rect(left["bbox"]) & pymupdf.Rect(right["bbox"])
                    assert overlap.is_empty, f"Branch breaker labels overlapped: {left['text']} vs {right['text']}"
        assert seen and seen == [c.circuit_id for c in topology.circuits]


@pytest.mark.asyncio
async def test_elevation_pdf_draws_structural_grid_bubbles_above_facade() -> None:
    """NEW-47: A2 elevations project structural grid bubbles cleanly with >= 2.5 mm glyphs."""
    spec, comp = _make_two_storey_asymmetric_input()
    inp = GeneratorInput(
        project_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        project_name="Elev Grid Test",
        project_code="W1-06-A2",
        design_run_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        spec_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        spec_version=1,
        spec_json=spec,
        rooms=spec["rooms"],
        dxf_composition=comp,
    )
    res = await ElevationGenerator().generate(inp)
    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        assert len(doc) == 8
        # Front/Rear facades project X-axis grids (A, B, C); Side facades project Y-axis grids (G1, G2)
        all_grid_hits = set()
        for page in doc:
            for block in page.get_text("dict")["blocks"]:
                if block["type"] != 0:
                    continue
                for line in block["lines"]:
                    for span in line["spans"]:
                        txt = span["text"].strip()
                        if txt in {"A", "B", "C", "G1", "G2"} and abs(span["size"] - 7.5) < 0.2:
                            all_grid_hits.add(txt)
                            # Must meet >= 2.5 mm minimum text height check (~7.09 pt)
                            assert span["size"] >= 7.1
        assert {"A", "B", "C", "G1", "G2"} <= all_grid_hits, f"Missing projected elevation grids: {all_grid_hits}"


@pytest.mark.asyncio
async def test_pipe_layout_callouts_avoid_overlapping_each_other() -> None:
    """NEW-45: PIPE-LAYOUT callout labels must remain collision-free on dense wet cores."""
    spec, comp = _make_two_storey_asymmetric_input()
    calc = (await calculate_house(spec)).to_dict()
    inp = GeneratorInput(
        project_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        project_name="Pipe Callout Test",
        project_code="W1-06-PIPE",
        design_run_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        spec_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        spec_version=1,
        spec_json=spec,
        calc_results=calc,
        rooms=spec["rooms"],
        dxf_composition=comp,
    )
    res = await PipeLayoutGenerator().generate(inp)
    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        assert len(doc) >= 1
        page = doc[0]
        fixture_spans = [
            span for block in page.get_text("dict")["blocks"] if block["type"] == 0
            for line in block["lines"] for span in line["spans"]
            if span["text"].strip().startswith(("L01-", "L02-", "Main Stack"))
        ]
        assert fixture_spans
        for idx, left in enumerate(fixture_spans):
            for right in fixture_spans[idx + 1:]:
                overlap = pymupdf.Rect(left["bbox"]) & pymupdf.Rect(right["bbox"])
                assert overlap.width <= 0.2 or overlap.height <= 0.2, (
                    f"Pipe callouts overlapped: {left['text']} vs {right['text']}"
                )


def test_project_title_moves_a_whole_word_and_keeps_thai_marks_with_their_base():
    canvas = Canvas(BytesIO(), pagesize=A3)
    font = get_pdf_font_name(bold=True)
    for size in (10.5, 15.0):
        field = canvas.stringWidth("Architecture", font, size) + 0.1
        assert project_lines(canvas, "บ้าน Architecture", font, size, field) == ["บ้าน", "Architecture"]
        thai = "เก้าน้ำ" * 12
        for compact in (False, True):
            rows = project_lines(canvas, thai, font, size, field, compact=compact)
            assert len(rows) > 1 and "".join(rows) == thai
            for row in rows:
                assert row[0] not in "้ะาำ" and row[-1] != "เ"
                assert canvas.stringWidth(row, font, size) <= field
            # Force a break immediately before a spacing vowel in an unspaced code.
            prefix = "Q23-WEST-"
            for syllable in ("เก้า", "เกาะ", "จะ", "น้ำ"):
                narrow = canvas.stringWidth(prefix + syllable[:-1], font, size) + 0.1
                assert project_lines(canvas, prefix + syllable, font, size, narrow, compact=compact) == [
                    prefix, syllable,
                ]


@pytest.mark.parametrize("paper", [landscape(A3), A3, landscape(A2), A2])
def test_project_title_keeps_the_name_and_code_inside_the_printed_frame(paper):
    """A long name must not steal drawing area, obscure other fields or disappear behind an ellipsis."""
    width, height = paper
    # ProjectCreate allows 255 characters plus a 50-character project code.
    # The per mille symbol is wider than W in the embedded Sarabun face.
    projects = [
        ("House", "Q23-20261227"),
        ("บ้าน Architecture PAVILION Residential Garden", "WEST-26"),
        ("TEST parity muji right TEST-164-" + "72428e71a" * 6, "Q23-20261227"),
        ("W" * 255, "W" * 50),
        ("‰" * 255, "‰" * 50),
        ("โครงการ" * 24 + " FINAL", "ไทย-23"),
    ]
    raw = BytesIO()
    canvas = Canvas(raw, pagesize=paper)
    frames = []
    for name, code in projects:
        plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            canvas, width, height, project_name=name, project_code=code,
            drawing_title_th="แปลนฝ้า", drawing_title_en="LIGHTING RCP",
            scale_text="1:75", sheet_no="E-03 (1/1)", status_text="PRELIMINARY",
            sheet_tag=("A3" if paper in (A3, landscape(A3)) else "A2") + ("L" if width > height else "P"),
            date_str="27 DEC 2026",
        )
        frames.append((plan, panel))
        canvas.showPage()
    canvas.save()
    assert all(frame == frames[0] for frame in frames)
    inset = SHEET_BORDER_INSET_MM * mm
    if height > width:
        bounds = pymupdf.Rect(inset, height - inset - 44 * typo.scale_factor * mm, width - inset, height - inset)
    else:
        left = width - inset - GO_ENG_SIDEBAR_WIDTH_MM * typo.scale_factor * mm
        bounds = pymupdf.Rect(left, inset, width - inset, height - inset)
    with pymupdf.open(stream=raw.getvalue(), filetype="pdf") as document:
        assert len(document) == len(projects)
        for (name, code), page in zip(projects, document, strict=True):
            spans = [
                span for block in page.get_text("dict")["blocks"] if block["type"] == 0
                for line in block["lines"] for span in line["spans"]
                if pymupdf.Point(span["origin"]) in bounds
            ]
            text = "".join("".join(span["text"] for span in spans).split())
            assert "".join(name.split()) + f"({code})" in text
            if code == "WEST-26":
                for word in name.split():
                    assert any(word in span["text"] for span in spans), (paper, word)
            for field in ("LIGHTINGRCP", "E-03(1/1)", "SCALE1:75", "27DEC2026", "PRELIMINARY"):
                assert field in text
            if width > height:
                # This bilingual title fits one row even when the project uses the spare height.
                rows: dict[float, str] = {}
                for span in spans:
                    baseline = round(span["origin"][1], 1)
                    rows[baseline] = rows.get(baseline, "") + "".join(span["text"].split())
                assert any("แปลนฝ้าLIGHTINGRCP" in row for row in rows.values())
            for i, span in enumerate(spans):
                assert span["size"] >= typo.min_label - 0.01
                box = pymupdf.Rect(span["bbox"])
                assert bounds.contains(box), (span["text"], box, bounds)
                for other in spans[i + 1:]:
                    overlap = box & pymupdf.Rect(other["bbox"])
                    assert overlap.width <= 0.2 or overlap.height <= 0.2, (span["text"], other["text"])
