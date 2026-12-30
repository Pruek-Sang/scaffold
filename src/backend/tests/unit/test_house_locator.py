"""Unit & PDF/DXF readback tests for House Locator Key-Plans (ภาพบ้านย่อในแบบขยาย)."""

from __future__ import annotations

import io
import re
from uuid import uuid4

import ezdxf
import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape, portrait
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import GeneratorInput
from app.services.generators.house_locator import (
    LocatorTarget,
    build_house_locator_context,
    draw_chrome_house_locator,
    draw_house_locator,
    with_printed_codes,
    emit_dxf_house_locator,
)
from app.services.generators.opening_detail_sheet_generator import OpeningDetailSheetGenerator
from app.services.generators.pdf_design_system import draw_go_eng_hybrid_sheet_chrome, house_locator_rect


def _sample_spec_and_calc() -> tuple[dict, dict]:
    spec = {
        "architecture_geometry": {
            "floors": [
                {"id": "f1", "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.15},
                {"id": "f2", "floor_number": 2, "level_z_m": 3.2, "slab_thickness_m": 0.15},
            ],
            "rooms": [
                {
                    "id": "rm-liv",
                    "name": "Living",
                    "room_type": "living",
                    "floor_id": "f1",
                    "polygon_m": [[0.0, 0.0], [5.5, 0.0], [5.5, 4.5], [0.0, 4.5]],
                },
                {
                    "id": "rm-bath",
                    "name": "Bath 1",
                    "room_type": "bathroom",
                    "floor_id": "f1",
                    "polygon_m": [[5.5, 0.0], [8.0, 0.0], [8.0, 2.5], [5.5, 2.5]],
                },
            ],
            "walls": [
                {"id": "w1", "floor_id": "f1", "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 8.0, "end_y_m": 0.0},
                {"id": "w2", "floor_id": "f1", "start_x_m": 8.0, "start_y_m": 0.0, "end_x_m": 8.0, "end_y_m": 4.5},
                {"id": "w3", "floor_id": "f1", "start_x_m": 8.0, "start_y_m": 4.5, "end_x_m": 0.0, "end_y_m": 4.5},
                {"id": "w4", "floor_id": "f1", "start_x_m": 0.0, "start_y_m": 4.5, "end_x_m": 0.0, "end_y_m": 0.0},
            ],
            "openings": [
                {
                    "id": "op-d1",
                    "mark": "D1",
                    "opening_type": "door",
                    "wall_segment_id": "w1",
                    "position_along_wall_m": 1.2,
                    "width_m": 0.9,
                    "height_m": 2.1,
                },
                {
                    "id": "op-w1",
                    "mark": "W1",
                    "opening_type": "window",
                    "wall_segment_id": "w2",
                    "position_along_wall_m": 1.0,
                    "width_m": 1.5,
                    "height_m": 1.2,
                },
            ],
            "ancillary_geometry": {
                "structural_grids_v2": [
                    {"axis_label": "A", "axis_direction": "X", "position_m": 0.0},
                    {"axis_label": "B", "axis_direction": "X", "position_m": 5.5},
                    {"axis_label": "C", "axis_direction": "X", "position_m": 8.0},
                    {"axis_label": "1", "axis_direction": "Y", "position_m": 0.0},
                    {"axis_label": "2", "axis_direction": "Y", "position_m": 4.5},
                ],
                "foundations_v2": [
                    {"footing_code": "PC1", "x_m": 0.0, "y_m": 0.0, "width_m": 1.4, "length_m": 1.4},
                ],
                "columns_v2": [
                    {"column_label": "C-A1", "floor_number": 1, "x_m": 0.0, "y_m": 0.0},
                    {"column_label": "C-B1", "floor_number": 1, "x_m": 5.5, "y_m": 0.0},
                ],
                "beams_v2": [
                    {"beam_code": "GB-01", "floor_number": 1, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 5.5, "end_y_m": 0.0},
                ],
                "stair_shafts": [
                    {
                        "id": "shaft-1",
                        "floor_id": "f1",
                        "bottom_floor_number": 1,
                        "properties": {
                            "stair_geometry": {
                                    "flights": [
                                        {"treads": [{"vertices_mm": [[3500, 1000, 180], [4600, 1000, 180], [4600, 3200, 1600], [3500, 3200, 1600]]}]},
                                    ],
                                    "landings": [
                                        {"vertices_mm": [[3500, 3200, 1600], [5700, 3200, 1600], [5700, 4300, 1600], [3500, 4300, 1600]]},
                                    ],
                            },
                        },
                    }
                ],
            },
        }
    }
    calc = {
        "hvac": {
            "split_layout": {
                "units": [
                    {"mark": "CU-01", "refrigerant": {"points": [[2.0, 4.4, 2.6], [8.0, 4.4, 2.6], [8.4, 4.0, 0.25]]}},
                ]
            }
        },
        "sanitary": {
            "route_measurements": {
                "site_works": {
                    "pipes": [
                        {"id": "SW-02", "from": "WM-01", "to": "WT-01", "points": [[0.0, -1.0, -0.35], [8.8, -1.0, -0.35], [8.8, 3.0, 1.5]]},
                    ]
                }
            }
        },
    }
    return spec, calc


def test_house_locator_modes_and_zero_chrome_collision():
    spec, calc = _sample_spec_and_calc()
    ctx = build_house_locator_context(spec, calc)
    assert ctx.has_geometry

    for size in (landscape(A3), portrait(A3)):
        buf = io.BytesIO()
        c = pdf_canvas.Canvas(buf, pagesize=size)
        plan_rect, panel_rect, _ = draw_go_eng_hybrid_sheet_chrome(
            c,
            *size,
            project_name="บ้านทดสอบภาพย่อ",
            project_code="LOC-01",
            drawing_title_th="แบบขยายโครงสร้างและบันได",
            drawing_title_en="STRUCTURAL & STAIR ENLARGED DETAIL",
            scale_text="1:25",
            sheet_no="S-11 (1/2)",
            sheet_tag="A3L" if size[0] > size[1] else "A3P",
            status_text="PRELIMINARY / REVIEW",
            short_ref="RUN-LOC01",
        )
        rec = draw_chrome_house_locator(
            c,
            size,
            ctx,
            sheet_no="S-11 (1/2)",
            floor_number=1,
            target_codes=["ST1", "GB-01", "C-A1", "CU-01", "SW-02"],
        )
        assert rec["mode"] == "located"
        assert rec["highlighted_count"] == 5

        # Also test full vertical card + standard scope + missing coordinate HOLD
        rec_card = draw_house_locator(
            c,
            (plan_rect[0] + 10, plan_rect[1] + 10, 160, 110),
            ctx,
            sheet_no="S-031",
            floor_number=1,
            target_codes=["PC1", "D1", "W1"],
        )
        assert rec_card["mode"] == "located" and rec_card["highlighted_count"] == 3

        rec_std = draw_house_locator(
            c,
            (plan_rect[0] + 190, plan_rect[1] + 10, 160, 60),
            ctx,
            sheet_no="S-17-01",
            standard_scope_note="มาตรฐานการดัดและทาบเหล็กเสริม ใช้กับโครงสร้าง ค.ส.ล. ทั้งหลัง",
        )
        assert rec_std["mode"] == "standard_scope"

        rec_hold = draw_house_locator(
            c,
            (plan_rect[0] + 370, plan_rect[1] + 10, 160, 60),
            ctx,
            sheet_no="S-99",
            target_codes=["UNKNOWN-MEMBER-99"],
        )
        assert rec_hold["mode"] == "missing_coordinates_hold"
        assert rec_hold["missing_codes"] == ["UNKNOWN-MEMBER-99"]

        c.save()
        pdf_bytes = buf.getvalue()
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            page = doc[0]
            txt = page.get_text()
            assert "KEY PLAN · F1" in txt
            assert "STANDARD SCOPE" in txt
            assert "POSITION HOLD" in txt
            # Verify B&W grayscale rendering maintains distinct dark ink & white background contrast
            pix = page.get_pixmap(colorspace=pymupdf.csGRAY, dpi=72)
            samples = pix.samples
            assert min(samples) < 40 and max(samples) > 240
            # Verify header locator y-coordinate never intrudes into plan_rect or panel_rect
            header_blocks = [b for b in page.get_text("blocks") if b[4].lstrip().startswith("KEY PLAN")]
            assert header_blocks
            # PyMuPDF y is top-down: page_h - y_bottom_reportlab
            page_h = size[1]
            body_top_pymupdf = page_h - (plan_rect[1] + plan_rect[3])
            for hb in header_blocks:
                assert hb[3] <= body_top_pymupdf + 1.0


def test_a_target_is_shown_on_its_own_floor_and_unknown_positions_are_not_guessed():
    spec, calc = _sample_spec_and_calc()
    spec["architecture_geometry"]["openings"].append({"id": "op-x", "opening_type": "door", "wall_segment_id": "w1"})
    ctx = build_house_locator_context(spec, calc)
    assert "op-x" not in ctx.targets_by_code
    ctx = with_printed_codes(ctx, {"op-d1": "D01"})
    assert [t.code for t in ctx.targets_by_code["op-d1"]] == ["D01"]
    c = pdf_canvas.Canvas(io.BytesIO(), pagesize=landscape(A3))
    receipt = draw_house_locator(c, (20, 20, 200, 130), ctx, sheet_no="A-11/5", floor_number=2, target_codes=["shaft-1"])
    assert (receipt["mode"], receipt["floor_number"], receipt["target_codes"]) == ("located", 1, ["ST1"])


def test_dxf_house_locator_roundtrip():
    spec, calc = _sample_spec_and_calc()
    ctx = build_house_locator_context(spec, calc)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    added = emit_dxf_house_locator(msp, (320.0, 240.0, 75.0, 48.0), ctx, sheet_no="S-11", target_codes=["ST1", "GB-01", "C-A1"])
    assert added >= 7
    assert "A-ANNO-LOCATOR" in doc.layers
    buf = io.StringIO()
    doc.write(buf)
    reopened = ezdxf.read(io.StringIO(buf.getvalue()))
    entities = [e for e in reopened.modelspace() if e.dxf.layer == "A-ANNO-LOCATOR"]
    assert len(entities) == added


@pytest.mark.asyncio
async def test_a11_opening_generator_attaches_house_locator_receipts():
    spec, calc = _sample_spec_and_calc()
    inp = GeneratorInput(
        project_id=uuid4(),
        project_name="โครงการทดสอบ A-11",
        project_code="A11-LOC",
        design_run_id=uuid4(),
        spec_version=1,
        spec_id=uuid4(),
        export_id=uuid4(),
        rooms=spec["architecture_geometry"]["rooms"],
        calc_results=calc,
        boq_items=[],
        spec_json=spec,
    )
    res = await OpeningDetailSheetGenerator().generate(inp)
    assert res.metadata["house_locators"]
    assert res.metadata["house_locators"][0]["mode"] == "located"


def test_a_note_for_the_whole_house_is_printed_in_full() -> None:
    note = "มาตรฐานงอเหล็ก ระยะฝัง และระยะทาบ ใช้กับโครงสร้าง ค.ส.ล. ทั้งหลัง"
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    receipt = draw_chrome_house_locator(c, landscape(A3), build_house_locator_context({}), sheet_no="S-17-01",
                                        floor_number=None, standard_scope_note=note)
    c.save()
    assert receipt["mode"] == "standard_scope"
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
        assert "".join(note.split()) in "".join(doc[0].get_text().split())


def test_the_strip_prints_whole_codes_and_counts_the_rest():
    """A code cut in the middle can be read as another one, so the strip never shortens a name."""
    codes = [f"L01-LAV-{n:02d}" for n in range(1, 9)]
    ctx = build_house_locator_context(*_sample_spec_and_calc())
    targets = [LocatorTarget(code=code, kind="point", floor_number=1, points_m=((0.5 * n, 1.0),))
               for n, code in enumerate(codes, start=1)]
    for box in ((20, 20, 160, 110), (20, 20, 120, 32), (20, 20, 90, 30)):
        buf = io.BytesIO()
        c = pdf_canvas.Canvas(buf, pagesize=landscape(A3))
        rec = draw_house_locator(c, box, ctx, sheet_no="T-1", floor_number=1, explicit_targets=targets)
        c.save()
        assert rec["highlighted_count"] == len(codes)
        with pymupdf.open(stream=buf.getvalue(), filetype="pdf") as doc:
            text = " ".join(doc[0].get_text().split())
        assert "…" not in text
        printed = re.findall(r"L01-[A-Z0-9-]*", text)
        assert set(printed) <= set(codes), text
        assert f"+{len(codes) - len(printed)}" in text or f"{len(codes)} จุด" in text, text

@pytest.mark.parametrize("size", [portrait(A3), landscape(A3)])
def test_bathroom_title_keeps_both_languages_clear_of_locator(size):
    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf, pagesize=size)
    draw_go_eng_hybrid_sheet_chrome(
        c, *size, project_name="Test", project_code="LOC", sheet_no="SN-01", scale_text="1:25",
        drawing_title_th="รูปผนังภายในห้องน้ำ", drawing_title_en="BATHROOM WALL ELEVATIONS",
        reserve_house_locator=True,
    )
    c.save()
    left, bottom, _, height = house_locator_rect(size)
    with pymupdf.open(stream=buf.getvalue(), filetype="pdf") as pdf:
        header = pymupdf.Rect(0, size[1] - bottom - height, left, size[1] - bottom)
        text = pdf[0].get_text(clip=header)
        assert "รูปผนังภายใน" in text and "BATHROOM WALL ELEVATIONS" in text
        assert all(w[2] < left for w in pdf[0].get_text("words") if w[4] == "ELEVATIONS" and w[1] < header.y1)
