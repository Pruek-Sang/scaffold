"""A-24 Standard Thai Stiffener Column & Lintel Detail (แบบขยายเสาเอ็นและทับหลังคอนกรีต) Generator (PDF/A-2b)."""

from __future__ import annotations

import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.opening_detail import BEARING, SILL_DEPTH, opening_details
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.drawing_conventions import CONVENTION_VERSION, build_audit_tag
from app.services.generators.opening_detail_sheets import draw_lintel_sheets
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_LIGHT,
    BORDER_SUBTLE,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    SURFACE_CARD,
    SURFACE_TINT_AMBER,
    SURFACE_TINT_BLUE,
    SURFACE_ZEBRA,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name


def _section_examples(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Show one identified section per role, never a default bar in place of a missing design."""
    examples = {}
    for role in ("post", "design"):
        for row in rows:
            part = (row["lintel"] or {}).get(role)
            if part:
                examples[role] = {
                    "opening_id": row["id"], "floor": row["floor"], "number": row["number"],
                    **{key: part[key] for key in ("code", "section_mm", "bars", "links", "passed")},
                }
                break
    return examples


def _example_rows(examples: dict[str, dict[str, Any]]) -> list[tuple[str, str, str]]:
    result = []
    for role, name in (("post", "เสาเอ็น"), ("design", "ทับหลัง")):
        part = examples.get(role)
        if not part:
            result.append((name, "–", "ไม่มีในตาราง"))
            continue
        b, h = part["section_mm"]
        steel = f"{part['bars']} {part['links']}" if part["bars"] else "HOLD"
        result.append((f"{name} {part['code']}", f"{b}×{h}", steel))
    return result


class StandardLintelDetailGenerator(BaseGenerator):
    """Generate A-24 Standard Thai Stiffener Column & Lintel Detail for masonry door/window openings."""

    def document_code(self) -> str:
        return "A-24"

    def document_name(self) -> str:
        return "แบบขยายเสาเอ็นและทับหลังคอนกรีต (Standard Stiffener Column & Lintel)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        page_size = landscape(A3)
        page_w, page_h = page_size
        buf = io.BytesIO()
        c = pdf_canvas.Canvas(buf, pagesize=page_size)
        c.setTitle(f"A-24 Standard Stiffener Column & Lintel Detail - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        reg = get_pdf_font_name(bold=False)
        bold = get_pdf_font_name(bold=True)
        # A frozen Run also gets the lintel of each opening. An input without floors keeps the standard sheet only.
        geometry = (input_data.spec_json or {}).get("architecture_geometry") or {}
        openings = opening_details(geometry) if input_data.dxf_composition is not None and geometry.get("floors") else []
        examples = _section_examples(openings) if openings else None

        plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            drawing_title_th="เสาเอ็นและทับหลังผนังก่ออิฐ",
            drawing_title_en="STIFFENER & LINTEL DETAILS",
            scale_text="SEE DETAIL",
            sheet_no="A-24/1" if openings else "A-24",
            sheet_tag="A3L",
            short_ref=short_audit_ref(audit_tag),
            status_text="PRELIMINARY STANDARD DETAIL",
            plan_width_ratio=0.73,
        )
        px, py, pw, ph = plan
        sx, sy, sw, sh = panel

        gap = 5.0 * mm
        top_h = ph * 0.56
        bot_h = ph - top_h - gap
        half_w = (pw - gap) / 2.0

        # Detail 1 (Top-Left): Door Opening Stiffener & Lintel Elevation
        self._draw_opening_detail_box(
            c, px, py + bot_h + gap, half_w, top_h, is_window=False, reg=reg, bold=bold, scheduled=bool(openings)
        )
        # Detail 2 (Top-Right): Window Opening Stiffener, Top Lintel & Sill Lintel Elevation
        self._draw_opening_detail_box(
            c, px + half_w + gap, py + bot_h + gap, half_w, top_h, is_window=True, reg=reg, bold=bold,
            scheduled=bool(openings)
        )
        self._draw_section_details_box(c, px, py, pw, bot_h, reg=reg, bold=bold, examples=examples)

        # Right panel: Rebar Schedule & Construction Standard Notes
        rebar_rows = _example_rows(examples) if examples is not None else [
            ("เสาเอ็น (SC)", "100 × 100 มม.", "2-DB12 / ป. RB6@0.15"),
            ("ทับหลังบน (LT)", "100 × 150 มม.", "2-DB12 / ป. RB6@0.15"),
            ("ทับหลังล่าง (SL)", "100 × 100 มม.", "2-RB9 / ป. RB6@0.20"),
            ("เหล็กหนวดกุ้ง", "RB6 ยาว 400 มม.", "เสียบเสาหลัก @ 0.40 ม."),
            ("ระยะฝาก ทับหลัง", "≥ 300 มม. ต่อข้าง", "หรือยึดเข้า เสาโครงสร้าง"),
            ("คอนกรีต", "fc' ≥ 180 ksc", "หินเกล็ด 3/8\" ผสมเครื่อง"),
        ]
        cur_y = draw_go_eng_panel_table(
            c,
            sx,
            sy + sh,
            sw,
            section_title="ตัวอย่างจากตารางรายช่อง (มม.)" if openings else "รายการเหล็กเสริม (REBAR)",
            headers=("องค์ประกอบ", "หน้าตัด", "เหล็กและปลอก" if openings else "เหล็กเสริม"),
            rows=rebar_rows,
            col_ratios=(0.30, 0.30, 0.40),
            typo=typo,
            min_y=sy + 72 * mm,
            require_complete=True,
        )
        draw_go_eng_panel_notes(
            c,
            sx,
            cur_y - 3 * mm,
            sw,
            section_title="ข้อกำหนดงานก่ออิฐ (NOTES)",
            notes=[
                "รูปด้านแสดงตำแหน่งเท่านั้น เลือกรหัส L และ P ของแต่ละช่องจาก A-24/2 เป็นต้นไป",
                *(f"{part['code']} · ชั้น {part['floor']} ช่อง {part['number']}"
                  + (" · HOLD" if not part["passed"] else "") for part in examples.values()),
                *(["เหล็กทับหลังในตารางเป็นเหล็กล่าง เหล็กบน 2-RB9 ตามตารางรายช่อง"] if "design" in examples else []),
                f"ระยะฝากอ้างอิง {BEARING} มม. ต่อข้าง ดูระยะจริงและจุดต่อของแต่ละช่อง",
                "รูปตัดแสดงจำนวนเหล็กตามรหัส ไม่ใช้วัดระยะหุ้มและจุดยึด · Engineering HOLD",
            ] if examples is not None else [
                "1. ผนังยาวเกิน 3.0 ม. หรือพื้นที่เกิน 9 ตร.ม. ต้องมีเสาเอ็น–ทับหลัง",
                "2. ช่องเปิดประตู/หน้าต่าง ต้องมีเสาเอ็นขนาบ และทับหลังบน–ล่าง",
                "3. เสียบเหล็กหนวดกุ้ง RB6 ลึก 75 มม. เข้าเสา ค.ส.ล. ทุก 40 ซม.",
                "4. ขอบบนผนังเว้นร่อง 20–50 มม. อุดโฟมยืดหยุ่น (Preliminary)",
                "5. RB9 งอฉากมุมช่อง (หน้าต่าง 4 ประตู 2) แสดงตำแหน่งตามแบบเบื้องต้น รอวิศวกรยืนยันระยะและการยึด",
            ],
            typo=typo,
            min_y=sy + 4 * mm,
        )

        lintel_pages = draw_lintel_sheets(
            c, page_size, audit_tag, openings, project_name=input_data.project_name, project_code=input_data.project_code,
            first_page=2, roof_designed=bool((geometry.get("ancillary_geometry") or {}).get("roof_structure_v2")))
        c.save()
        content = finalize_archival_pdf(buf.getvalue())
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format=self.file_format(),
            content=content,
            file_size_bytes=len(content),
            metadata={
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_orientation": "landscape",
                "sheet_count": 1 + len(lintel_pages),
                **({"opening_lintels": lintel_pages} if lintel_pages else {}),
                **({"section_examples": examples} if examples is not None else {}),
                "source_status": "preliminary",
                "source_data_contract": {
                    "document_code": self.document_code(),
                    "source_status": "preliminary",
                    "data_present": True,
                    "required_sources": {"standard_details": 3},
                },
            },
        )

    def _draw_opening_detail_box(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        is_window: bool,
        reg: str,
        bold: str,
        scheduled: bool = False,
    ) -> None:
        c.saveState()
        c.setFillColor(colors.white)
        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.8)
        c.rect(x, y, w, h, fill=1, stroke=1)

        # Header strip
        bar_h = 9.0 * mm
        c.setFillColor(SLATE_HEADER)
        c.rect(x, y + h - bar_h, w, bar_h, fill=1, stroke=0)
        c.setFont(bold, 9.2)
        c.setFillColor(colors.white)
        title = (
            "02 · ช่องเปิดหน้าต่าง / WINDOW · NTS"
            if is_window
            else "01 · ช่องเปิดประตู / DOOR · NTS"
        )
        c.drawString(x + 3.5 * mm, y + h - 6.2 * mm, title)

        # Wall panel frame (representing 3.2 m wide x 2.8 m tall masonry bay between RC columns)
        wx0 = x + 16 * mm
        wy0 = y + 14 * mm
        ww = w - 32 * mm
        wh = h - bar_h - 24 * mm

        # Masonry background (warm light beige with horizontal brick course lines)
        c.setFillColor(SURFACE_ZEBRA)
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(0.8)
        c.rect(wx0, wy0, ww, wh, fill=1, stroke=1)
        c.setStrokeColor(BORDER_LIGHT)
        c.setLineWidth(0.3)
        n_courses = 16
        for ci in range(1, n_courses):
            cy_c = wy0 + ci * (wh / n_courses)
            c.line(wx0, cy_c, wx0 + ww, cy_c)

        # Top RC Beam + Bottom Floor Slab
        rc_fill = colors.Color(0.76, 0.79, 0.84)
        c.setFillColor(rc_fill)
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(0.9)
        c.rect(wx0 - 4 * mm, wy0 - 5 * mm, ww + 8 * mm, 5 * mm, fill=1, stroke=1)  # Slab
        c.rect(wx0 - 4 * mm, wy0 + wh, ww + 8 * mm, 6 * mm, fill=1, stroke=1)  # Upper beam
        # Flanking main structural columns
        col_w = 7.0 * mm
        c.rect(wx0 - col_w, wy0 - 5 * mm, col_w, wh + 11 * mm, fill=1, stroke=1)
        c.rect(wx0 + ww, wy0 - 5 * mm, col_w, wh + 11 * mm, fill=1, stroke=1)

        # Dowel bars (เหล็กหนวดกุ้ง RB6 @ 0.40 m) along left/right structural columns
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.9)
        for di in range(1, 7):
            dy_d = wy0 + di * (wh / 7.0)
            c.line(wx0 - 2 * mm, dy_d, wx0 + 6 * mm, dy_d)
            c.line(wx0 + ww - 6 * mm, dy_d, wx0 + ww + 2 * mm, dy_d)

        # Opening cutout
        op_w = ww * (0.44 if is_window else 0.34)
        op_h = wh * (0.44 if is_window else 0.74)
        op_x = wx0 + (ww - op_w) / 2.0
        op_y = wy0 + (wh * 0.30 if is_window else 0.0)

        # RC Stiffener Columns (เสาเอ็น 100x100) flanking opening full height
        stiff_fill = colors.Color(0.56, 0.65, 0.78)
        stiff_w = 4.5 * mm
        c.setFillColor(stiff_fill)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.9)
        c.rect(op_x - stiff_w, wy0, stiff_w, wh, fill=1, stroke=1)
        c.rect(op_x + op_w, wy0, stiff_w, wh, fill=1, stroke=1)

        # RC Top Lintel Beam (คานทับหลัง 100x150) spanning full bay or >= 300 mm bearing each side
        lintel_h = 5.5 * mm
        c.rect(wx0, op_y + op_h, ww, lintel_h, fill=1, stroke=1)
        if is_window:
            # Bottom Sill Lintel (ทับหลังล่าง 100x100)
            c.rect(wx0, op_y - 4.2 * mm, ww, 4.2 * mm, fill=1, stroke=1)

        # Opening clear void
        c.setFillColor(colors.white if not is_window else SURFACE_TINT_BLUE)
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(1.1)
        c.rect(op_x, op_y, op_w, op_h, fill=1, stroke=1)

        # The two elevations are schematic. The marks locate the
        # preliminary corner bars without implying bend or anchorage lengths.
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(1.25)
        corner_offset = 1.2 * mm
        symbol_leg = 2.4 * mm
        for corner_x, outward_x in ((op_x, -1), (op_x + op_w, 1)):
            for corner_y, outward_y in ((op_y, -1), (op_y + op_h, 1))[0 if is_window else 1:]:
                bend_x = corner_x + outward_x * corner_offset
                bend_y = corner_y + outward_y * corner_offset
                mark = c.beginPath()
                mark.moveTo(bend_x + outward_x * symbol_leg, bend_y)
                mark.lineTo(bend_x, bend_y)
                mark.lineTo(bend_x, bend_y + outward_y * symbol_leg)
                c.drawPath(mark)

        c.setFont(bold, 8.8)
        c.setFillColor(SLATE_HEADER)
        c.drawCentredString(op_x + op_w / 2.0, op_y + op_h / 2.0, "ช่องเปิดหน้าต่าง" if is_window else "ช่องเปิดประตู")
        c.setFont(reg, 7.2)
        c.setFillColor(INK_MUTED)
        c.drawCentredString(op_x + op_w / 2.0, op_y + op_h / 2.0 - 4.2 * mm, "(WINDOW OPENING)" if is_window else "(DOOR OPENING)")
        c.setFillColor(ACCENT_NAVY)
        c.setFont(bold, 8.6)
        corners = "RB9 งอฉาก 4 มุม" if is_window else "RB9 งอฉาก 2 มุมบน"
        c.drawCentredString(op_x + op_w / 2.0, op_y + op_h / 2.0 - 9.3 * mm, corners)

        def note(baseline: float, text: str, font: str, size: float) -> None:
            """A wall note on its own ground, so a stiffener behind it does not cross the letters."""
            c.setFont(font, size)
            ink = c.stringWidth(text, font, size)
            c.saveState()
            c.setFillColor(SURFACE_ZEBRA)
            c.rect(wx0 + 1.5 * mm, baseline - .25 * size, ink + 1 * mm, 1.25 * size, fill=1, stroke=0)
            c.restoreState()
            c.drawString(wx0 + 2 * mm, baseline, text)

        # Crisp Thai engineering callouts
        c.setFont(bold, 7.6)
        c.setFillColor(ACCENT_NAVY)
        lintel_label = "ทับหลังบน · ดูรหัส L รายช่อง" if scheduled else "คานทับหลัง ค.ส.ล. 100×150 มม. (2-DB12)"
        note(op_y + op_h + lintel_h + 1.5 * mm, lintel_label, bold, 7.6)
        label_left = op_x + op_w + stiff_w
        label_right = wx0 + ww
        label_center = (label_left + label_right) / 2
        label_bottom = wy0 + wh * 3 / 7
        label_band = wh / 7
        labels = ("เสาเอ็น", "รหัส P", "ตามตาราง", "รายช่อง") if scheduled else ("เสาเอ็น", "100×100", "2-DB12", "RB6@0.15")
        c.setFillColor(SURFACE_ZEBRA)
        c.rect(label_left + 1, label_bottom + 2, label_right - label_left - 2, label_band - 4, fill=1, stroke=0)
        c.setFillColor(ACCENT_NAVY)
        for index, label in enumerate(labels, start=1):
            c.drawCentredString(label_center, label_bottom + label_band * (1 - index / 5), label)
        if is_window:
            sill = f"ทับหลังล่างสูง {SILL_DEPTH} มม. เมื่อมีในตาราง" if scheduled else "ทับหลังล่าง 100×100 มม. + ร่องหยดน้ำ"
            note(op_y - 8.5 * mm, sill, bold, 7.6)
        c.setFont(reg, 7.2)
        c.setFillColor(INK_SECONDARY)
        note(wy0 + 3.0 * mm, "เหล็กหนวดกุ้ง RB6 @ 0.40 ม.", reg, 7.2)
        c.drawRightString(wx0 + ww - 2 * mm, wy0 - 3.8 * mm, "พื้น ค.ส.ล. (RC SLAB)")
        c.restoreState()

    def _draw_section_details_box(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        reg: str,
        bold: str,
        examples: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        c.saveState()
        c.setFillColor(colors.white)
        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.8)
        c.rect(x, y, w, h, fill=1, stroke=1)

        bar_h = 9.0 * mm
        c.setFillColor(SLATE_HEADER)
        c.rect(x, y + h - bar_h, w, bar_h, fill=1, stroke=0)
        c.setFont(bold, 9.2)
        c.setFillColor(colors.white)
        scale = "NTS" if examples is not None else "1:10"
        c.drawString(x + 3.5 * mm, y + h - 6.2 * mm, f"03 · รูปตัดเสาเอ็น–ทับหลัง {scale} / รอยต่อหัวผนัง NTS")

        col_w = w / 3.0
        for i, (role, label) in enumerate((("post", "เสาเอ็น"), ("design", "คานทับหลัง"))):
            left = x + i * col_w + 6 * mm
            if examples is None:
                b, depth = 100, (100 if i == 0 else 150)
                title = f"รูปตัด{label} ({'SC' if i == 0 else 'LT'} {b}×{depth} มม.)"
                bars = ("เหล็กยืน" if i == 0 else "เหล็กนอน") + " 2-DB12 · เหล็กปลอก RB6@0.15 ม."
            else:
                part = examples.get(role)
                if not part or not part["bars"]:
                    c.setFont(reg, 9)
                    c.setFillColor(INK_PRIMARY)
                    status = f"{part['code']} · HOLD" if part else "ไม่มีในตารางรายช่อง"
                    c.drawCentredString(x + (i + .5) * col_w, y + h / 2, f"{label} · {status}")
                    continue
                b, depth = part["section_mm"]
                title = f"{label} {part['code']} · ชั้น {part['floor']} ช่อง {part['number']}"
                main = f"ยืน {part['bars']}" if i == 0 else f"บน 2-RB9 · ล่าง {part['bars']}"
                bars = f"{main} · ปลอก {part['links']} มม."
            self._draw_rebar_section(
                c, left, y + 8 * mm, col_w - 12 * mm, h - bar_h - 14 * mm,
                sec_w_mm=b, sec_h_mm=depth, title=title, bars_text=bars, reg=reg, bold=bold,
                scheduled=examples is not None,
            )
        # Sub-detail C: Wall-Head Flexible Joint under RC Slab/Beam
        jx = x + 2 * col_w + 6 * mm
        jy = y + 8 * mm
        jw = col_w - 12 * mm
        jh = h - bar_h - 14 * mm
        c.setFillColor(SURFACE_CARD)
        c.setStrokeColor(BORDER_LIGHT)
        c.rect(jx, jy, jw, jh, fill=1, stroke=1)
        c.setFont(bold, 8.6)
        c.setFillColor(SLATE_HEADER)
        c.drawCentredString(jx + jw / 2.0, jy + jh - 6 * mm, "รอยต่อหัวผนังใต้ท้องพื้น/คาน")
        c.drawCentredString(jx + jw / 2.0, jy + jh - 10 * mm, "WALL HEAD JOINT · NTS")
        # Slab top, 50mm flexible gap, 150mm brick wall below
        bx_c = jx + jw * 0.25
        bw_c = jw * 0.50
        slab_y = jy + jh * 0.62
        c.setFillColor(colors.Color(0.76, 0.79, 0.84))
        c.setStrokeColor(SLATE_HEADER)
        c.rect(jx + 8 * mm, slab_y, jw - 16 * mm, 10 * mm, fill=1, stroke=1)
        c.setFillColor(SURFACE_TINT_AMBER)
        c.setStrokeColor(ACCENT_NAVY)
        c.rect(bx_c, slab_y - 5.5 * mm, bw_c, 5.5 * mm, fill=1, stroke=1)
        c.setFillColor(SURFACE_ZEBRA)
        c.setStrokeColor(INK_PRIMARY)
        c.rect(bx_c, jy + 12 * mm, bw_c, slab_y - 5.5 * mm - (jy + 12 * mm), fill=1, stroke=1)
        c.setFont(reg, 7.4)
        c.setFillColor(INK_PRIMARY)
        c.drawCentredString(jx + jw / 2.0, slab_y + 3.5 * mm, "ท้องพื้น/คาน ค.ส.ล.")
        c.drawCentredString(jx + jw / 2.0, slab_y - 3.8 * mm, "ร่องอุดโฟม+ยาแนว 50 มม.")
        c.drawCentredString(jx + jw / 2.0, jy + 19 * mm, "ผนังก่ออิฐ 150 มม.")
        c.setFillColor(INK_MUTED)
        c.drawCentredString(jx + jw / 2.0, jy + 4.0 * mm, "ไม่รับน้ำหนักบรรทุกจากโครงสร้าง (Non-Bearing)")
        c.restoreState()

    def _draw_rebar_section(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        sec_w_mm: int,
        sec_h_mm: int,
        title: str,
        bars_text: str,
        reg: str,
        bold: str,
        scheduled: bool = False,
    ) -> None:
        c.saveState()
        c.setFillColor(SURFACE_CARD)
        c.setStrokeColor(BORDER_LIGHT)
        c.rect(x, y, w, h, fill=1, stroke=1)
        c.setFont(bold, 8.6)
        c.setFillColor(SLATE_HEADER)
        c.drawCentredString(x + w / 2.0, y + h - 6 * mm, title)

        sc = min((w - 32 * mm) / sec_w_mm, (h - 28 * mm) / sec_h_mm) if scheduled else mm / 10
        rw = sec_w_mm * sc
        rh = sec_h_mm * sc
        rx = x + (w - rw) / 2.0
        ry = y + 15 * mm + (h - 26 * mm - rh) / 2.0
        # Concrete section
        c.setFillColor(colors.Color(0.84, 0.86, 0.89))
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(1.0)
        c.rect(rx, ry, rw, rh, fill=1, stroke=1)
        # Stirrup loop
        cov = min(rw, rh) * 0.16 if scheduled else max(2.2 * mm, rw * 0.16)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.9)
        c.rect(rx + cov, ry + cov, rw - 2 * cov, rh - 2 * cov, fill=0, stroke=1)
        # Current post designs have four corner bars. Lintels have two bottom bars and two hangers.
        c.setFillColor(INK_PRIMARY)
        inset = cov + (min(1.2 * mm, min(rw, rh) * .1) if scheduled else 1.2 * mm)
        rows = (inset, rh - inset) if scheduled else (rh / 2 if sec_w_mm == sec_h_mm else inset,)
        for bar_y in rows:
            for bar_x in (inset, rw - inset):
                c.circle(rx + bar_x, ry + bar_y, min(.6 * mm, inset / 3), fill=1, stroke=0)
        # Dimension labels
        c.setFont(bold, 7.4)
        c.setFillColor(INK_PRIMARY)
        c.drawCentredString(rx + rw / 2.0, ry - 4.0 * mm, f"{sec_w_mm} มม.")
        c.drawString(rx + rw + 2.5 * mm, ry + rh / 2.0 - 1.0 * mm, f"{sec_h_mm} มม.")
        c.setFont(reg, 7.6)
        c.setFillColor(INK_SECONDARY)
        c.drawCentredString(x + w / 2.0, y + 4.0 * mm, bars_text)
        c.restoreState()
