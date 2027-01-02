"""A-11 Graphic PDF Door & Window Schedule Cards Generator (PDF/A-2b)."""

from __future__ import annotations

import io
import math
from typing import Any

from app.services.calculators.opening_detail import opening_details
from app.services.calculators.entry_stair import read_basis
from app.services.calculators.stair_components import entry_stairs, internal_stairs
from app.services.calculators.stair_detail import stair_details
from app.services.calculators.terrace_deck import terrace_decks
from app.services.calculators.utility_room import utility_rooms
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    build_audit_tag,
)
from app.services.generators.finish_detail_sheets import draw_finish_sheets, finish_register
from app.services.generators.general_requirements_sheet import draw_requirement_sheets, requirement_sections
from app.services.generators.open_area_sheets import draw_open_area_sheets
from app.services.generators.opening_detail_sheets import draw_opening_plans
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
    OpeningScheduleType,
    SheetTypography,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    opening_marks,
    opening_schedule_type,
    short_audit_ref,
)
from app.services.generators.house_locator import (
    build_house_locator_context,
    draw_chrome_house_locator,
    with_printed_codes,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.entry_stair_sheet import draw_entry_sheets
from app.services.generators.stair_detail_sheet import draw_stair_sheets
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas


def _collect_opening_groups(input_data: GeneratorInput) -> list[dict[str, Any]]:
    """Aggregate doors & windows from frozen composition or spec_json into sorted graphic schedule groups."""
    raw_openings: list[dict[str, Any]] = []
    if input_data.dxf_composition is not None:
        for fl in input_data.dxf_composition.floors:
            for op in fl.openings:
                raw_openings.append({**op, "_floor_number": fl.floor_number})
    if not raw_openings:
        arch = (input_data.spec_json or {}).get("architecture_geometry") or {}
        for op in arch.get("openings") or []:
            raw_openings.append(dict(op))

    from app.services.opening_register import classify_openings, wet_room_ids
    composition = input_data.dxf_composition
    rooms = ([room for floor in composition.floors for room in floor.rooms] if composition is not None
             else ((input_data.spec_json or {}).get("architecture_geometry") or {}).get("rooms"))
    raw_openings = classify_openings(raw_openings, rooms or input_data.rooms or [])
    wet_rooms = wet_room_ids(rooms or input_data.rooms or [])
    groups: dict[OpeningScheduleType, dict[str, Any]] = {}
    for op in raw_openings:
        key = opening_schedule_type(op)
        if key is None:
            continue
        if key not in groups:
            groups[key] = {
                "opening_type": key.kind,
                "subtype": key.subtype,
                "wet_room": key.wet_room,
                "width_mm": key.width_mm,
                "height_mm": key.height_mm,
                "sill_mm": key.sill_mm,
                "count": 0,
                "ids": [],
                "wet_windows": 0,
                "floors": set(),
            }
        groups[key]["count"] += 1
        groups[key]["ids"].append(str(op.get("id") or ""))
        groups[key]["wet_windows"] += key.kind == "window" and str(op.get("room_id")) in wet_rooms
        fl_n = op.get("_floor_number") or op.get("floor_number")
        if fl_n:
            groups[key]["floors"].add(int(fl_n))

    marks = opening_marks(tuple(groups))
    doors = [(mark, groups[key]) for key, mark in marks.items() if key.kind == "door"]
    windows = [(mark, groups[key]) for key, mark in marks.items() if key.kind == "window"]

    out: list[dict[str, Any]] = []
    for mark, g in doors:
        sub = g["subtype"]
        is_sliding = "slid" in sub or g["width_mm"] >= 1600
        is_bath = g["wet_room"]
        spec_th = (
            "บานกันชื้น UPVC/WPC รอยืนยันชนิด"
            if is_bath
            else ("บานเลื่อนอะลูมิเนียมอบดำ + กระจกใส 6 มม." if is_sliding
                  else "บานไม้เนื้อแข็ง/HDF + วงกบไม้สังเคราะห์")
        )
        out.append({**g, "code": mark, "spec_th": spec_th, "is_sliding": is_sliding, "is_bath": is_bath})
    for mark, g in windows:
        sub = g["subtype"]
        is_round = sub == "fixed_circular_infill"
        is_fixed = is_round or sub == "fixed"
        is_sliding = not is_fixed and ("slid" in sub or g["width_mm"] >= 1100)
        is_awning = not is_fixed and (g["width_mm"] <= 700 or g["height_mm"] <= 700)
        spec_th = (
            ("ช่องแสงกลมติดตาย" if is_round else "ช่องแสงติดตาย") + " กรอบอะลูมิเนียมอบดำ + กระจก 6 มม."
            if is_fixed
            else "หน้าต่างบานเลื่อนคู่ อะลูมิเนียมอบดำ + กระจกเขียวตัดแสง 6 มม."
            if is_sliding
            else ("หน้าต่างบานกระทุ้ง อะลูมิเนียมอบดำ + กระจกฝ้า 6 มม." if is_awning else "หน้าต่างบานเปิดเดี่ยว อะลูมิเนียมอบดำ + กระจก 6 มม.")
        )
        if g["wet_windows"] == g["count"]:
            spec_th = spec_th.split(" + กระจก")[0] + " + กระจกฝ้า 6 มม."
        elif g["wet_windows"]:
            spec_th += f" · {g['wet_windows']} ชุดในห้องน้ำใช้กระจกฝ้า"
        out.append({**g, "code": mark, "spec_th": spec_th, "is_sliding": is_sliding, "is_awning": is_awning, "is_round": is_round})
    return out


class OpeningDetailSheetGenerator(BaseGenerator):
    """Generate A-11 Graphic PDF Door & Window Schedule Cards with dimensioned vector elevations."""

    def document_code(self) -> str:
        return "A-11"

    def document_name(self) -> str:
        return "แบบขยายประตู หน้าต่าง และบันได (Doors, Windows & Stairs)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        groups = _collect_opening_groups(input_data)
        page_size = landscape(A3)
        page_w, page_h = page_size
        buf = io.BytesIO()
        c = pdf_canvas.Canvas(buf, pagesize=page_size)
        c.setTitle(f"A-11 Doors, Windows & Stairs - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        reg = get_pdf_font_name(bold=False)
        bold = get_pdf_font_name(bold=True)

        cols, rows_n = 3, 2
        cards_per_page = cols * rows_n
        chunks = [groups[i : i + cards_per_page] for i in range(0, max(1, len(groups)), cards_per_page)]
        # A frozen Run also gets its open decks, utility rooms and stairs. An input without floors keeps the cards only.
        geometry = (input_data.spec_json or {}).get("architecture_geometry") or {}
        composition = input_data.dxf_composition
        decks: list[dict[str, Any]] = []
        utilities: list[dict[str, Any]] = []
        stairs: list[dict[str, Any]] = []
        entries: list[dict[str, Any]] = []
        numbered: list[dict[str, Any]] = []
        if composition is not None and geometry.get("floors"):
            decks = terrace_decks(geometry, frozenset(
                str(f.room_id) for f in composition.fixtures if f.fixture_type == "floor_drain"))
            utilities = utility_rooms(geometry, [vars(d) for d in composition.devices], [vars(r) for r in composition.routes])
            from app.services.hip_preliminary import read_stair_clearance

            stairs = stair_details(geometry, read_stair_clearance(input_data.spec_json or {}, input_data.design_run_id))
            # A Run without frozen entry levels keeps the sheets that it was issued with.
            if read_basis(input_data.spec_json or {}):
                from app.services.generators.floor_plan_pdf_generator import compile_plan_scene

                entries = entry_stairs(compile_plan_scene(input_data))
            numbered = opening_details(geometry, [
                d.properties["placement_review"] for d in composition.devices
                if d.device_type == "distribution_panel" and (d.properties or {}).get("placement_review")])
        locator_ctx = with_printed_codes(
            build_house_locator_context(input_data.spec_json, input_data.calc_results, composition),
            {key: group["code"] for group in groups for key in group["ids"]})
        locator_receipts: list[dict[str, Any]] = []
        hands = {r["id"]: r["swing"]["hand"] for r in numbered if r["swing"]}
        for group in groups:
            sides = [hands[key] for key in group["ids"] if key in hands]
            if sides:
                group["hands"] = f"มือบาน: ซ้าย {sides.count('left')} · ขวา {sides.count('right')}"
        finishes = finish_register(geometry, input_data.spec_json or {}, numbered) if composition is not None else []
        # Keep the existing card, deck, stair and numbered opening references stable.
        frames = any(r["type"] in {"door", "window"} and r["face"] and r["section"] for r in numbered)
        total_pages = (len(chunks) + len(decks) + len(utilities) + len(stairs)
                       + sum(bool(row["steps"]) for row in entries)
                       + len({r["floor"] for r in numbered}) + int(frames))
        first_finish_page = total_pages + 1
        total_pages += sum(math.ceil(len(r["faces"]) / 4) for r in finishes)
        total_pages += sum(math.ceil(sum(r["floor"] == f for r in finishes) / 12)
                           for f in {r["floor"] for r in finishes})
        requirements = requirement_sections(input_data, groups)

        for p_idx, chunk in enumerate(chunks, 1):
            if p_idx > 1:
                c.showPage()
            sheet_label = f"A-11/{p_idx}" if total_pages > 1 or requirements else "A-11"
            plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
                c,
                page_w,
                page_h,
                project_name=input_data.project_name,
                project_code=input_data.project_code,
                drawing_title_th="แบบขยาย และรายการประตู–หน้าต่าง",
                drawing_title_en="DOOR & WINDOW GRAPHIC SCHEDULE",
                scale_text="SEE CARD",
                sheet_no=sheet_label,
                sheet_tag="A3L",
                short_ref=short_audit_ref(audit_tag),
                status_text="PRELIMINARY SCHEDULE",
                plan_width_ratio=0.75,
            )
            chunk_codes = [str(oid) for g in chunk for oid in (g.get("ids") or [g.get("code")]) if oid]
            locator_receipts.append(
                draw_chrome_house_locator(
                    c,
                    page_size,
                    locator_ctx,
                    sheet_no=sheet_label,
                    floor_number=1,
                    target_codes=chunk_codes,
                    standard_scope_note=(
                        "ตารางประตู–หน้าต่างทั้งหลัง (อ้างอิงรหัสตามผังพื้น)" if not locator_ctx.has_geometry else None
                    ),
                )
            )
            px, py, pw, ph = plan
            sx, sy, sw, sh = panel

            gap = 4.0 * mm
            cw = (pw - gap * (cols - 1)) / cols
            ch = (ph - gap * (rows_n - 1)) / rows_n

            for idx, item in enumerate(chunk):
                col_i = idx % cols
                row_i = idx // cols
                cx0 = px + col_i * (cw + gap)
                cy0 = py + ph - (row_i + 1) * ch - row_i * gap
                self._draw_opening_card(c, cx0, cy0, cw, ch, item, reg, bold, typo)

            # Match the summary to the cards on this sheet.
            summary_rows = [
                (
                    g["code"],
                    f"{g['width_mm']/1000:.2f}×{g['height_mm']/1000:.2f} ม.",
                    f"+{g['sill_mm']/1000:.2f}",
                    f"{g['count']} ชุด",
                )
                for g in chunk
            ]
            cur_y = draw_go_eng_panel_table(
                c,
                sx,
                sy + sh,
                sw,
                section_title="สรุปประตู–หน้าต่าง (SUMMARY)",
                headers=("รหัส", "ขนาด", "ระดับล่าง", "ชุด"),
                rows=summary_rows or [("-", "ไม่มีข้อมูล", "-", "0")],
                col_ratios=(0.16, 0.38, 0.26, 0.20),
                typo=typo,
                min_y=sy + 68 * mm,
                require_complete=True,
            )
            draw_go_eng_panel_notes(
                c,
                sx,
                cur_y - 3 * mm,
                sw,
                section_title="ข้อกำหนดวัสดุ (HARDWARE)",
                notes=[
                    "1. อะลูมิเนียมอบสีดำ (Powder Coat) หนาไม่น้อยกว่า 1.2 มม.",
                    "2. กระจกใส/เขียวตัดแสง หนา 6 มม. ซีลซิลิโคนกันรั่วรอบกรอบ",
                    "3. บานประตูห้องน้ำใช้บาน UPVC/WPC พร้อมเกล็ดระบายอากาศด้านล่าง",
                    "4. ตรวจสอบขนาดช่องเปิดจริงหน้างานก่อนสั่งผลิต (Shop Drawing)",
                ],
                typo=typo,
                min_y=sy + 4 * mm,
            )

        details = draw_open_area_sheets(
            c, page_size, audit_tag, decks, utilities, project_name=input_data.project_name,
            project_code=input_data.project_code, first_page=len(chunks) + 1, total=len(chunks) + len(decks) + len(utilities),
            locator_ctx=locator_ctx, locator_receipts=locator_receipts)
        stair_pages = draw_stair_sheets(
            c, page_size, audit_tag, stairs, project_name=input_data.project_name, project_code=input_data.project_code,
            first_page=len(chunks) + len(details) + 1,
            locator_ctx=locator_ctx, locator_receipts=locator_receipts)
        entry_pages = draw_entry_sheets(
            c, page_size, audit_tag, [row for row in entries if row["steps"]], project_name=input_data.project_name,
            project_code=input_data.project_code, first_page=len(chunks) + len(details) + len(stair_pages) + 1,
            locator_ctx=locator_ctx, locator_receipts=locator_receipts)
        sheet_of = {**{p["shaft_id"]: p["page"] for p in stair_pages}, **{p["opening_id"]: p["page"] for p in entry_pages}}
        register = [{**row, "page": sheet_of.get(row.get("shaft_id") or row.get("opening_id"))}
                    for row in (*(internal_stairs(geometry) if stairs else ()), *entries)]
        plan_pages = draw_opening_plans(
            c, page_size, audit_tag, numbered, geometry.get("walls") or [], project_name=input_data.project_name,
            project_code=input_data.project_code, first_page=len(chunks) + len(details) + len(stair_pages) + len(entry_pages) + 1)
        finish_pages = draw_finish_sheets(
            c, page_size, audit_tag, finishes, project_name=input_data.project_name,
            project_code=input_data.project_code, first_page=first_finish_page)
        # Last, so that every sheet that another drawing names keeps its number.
        requirement_pages = draw_requirement_sheets(
            c, page_size, audit_tag, requirements, project_name=input_data.project_name,
            project_code=input_data.project_code, first_page=total_pages + 1) if requirements else []
        total_pages += len(requirement_pages)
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
                "sheet_count": total_pages,
                "opening_group_count": len(groups),
                "house_locators": locator_receipts,
                **({"open_area_details": details} if details else {}),
                **({"stair_details": stair_pages} if stair_pages else {}),
                **({"entry_stair_details": entry_pages} if entry_pages else {}),
                "stairs": register,
                **({"opening_plans": plan_pages} if plan_pages else {}),
                **({"finish_sheets": finish_pages} if finish_pages else {}),
                **({"general_requirements": requirement_pages} if requirement_pages else {}),
                "source_status": "preliminary",
                "source_data_contract": {
                    "document_code": self.document_code(),
                    "source_status": "preliminary",
                    "data_present": bool(groups),
                    "required_sources": {"opening_groups": len(groups)},
                },
            },
        )

    def _draw_opening_card(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        w: float,
        h: float,
        item: dict[str, Any],
        reg: str,
        bold: str,
        typo: SheetTypography,
    ) -> None:
        c.saveState()
        c.setFillColor(colors.white)
        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.8)
        c.rect(x, y, w, h, fill=1, stroke=1)

        # Card top badge strip
        hdr_h = 10.0 * mm
        is_door = item["opening_type"] == "door"
        c.setFillColor(SURFACE_TINT_AMBER if is_door else SURFACE_TINT_BLUE)
        c.rect(x + 0.5, y + h - hdr_h, w - 1.0, hdr_h - 0.5, fill=1, stroke=0)
        c.setStrokeColor(BORDER_LIGHT)
        c.line(x, y + h - hdr_h, x + w, y + h - hdr_h)

        c.setFont(bold, typo.room_name)
        c.setFillColor(SLATE_HEADER)
        c.drawString(x + 2.8 * mm, y + h - 6.8 * mm, f"{item['code']} · {'ประตู' if is_door else 'หน้าต่าง'}")
        c.setFont(bold, typo.body)
        c.setFillColor(ACCENT_NAVY)
        c.drawRightString(x + w - 2.8 * mm, y + h - 6.8 * mm, f"จำนวน {item['count']} ชุด")

        # Bottom specification block
        text_width = w - 6 * mm
        leading = typo.body * 1.45
        spec_lines = simpleSplit(item["spec_th"], reg, typo.body, text_width)
        floors = sorted(item.get("floors") or [])
        floor_text = ", ".join(f"ชั้น {floor}" for floor in floors) if floors else "ตามแปลน"
        floor_lines = simpleSplit(f"ตำแหน่ง: {floor_text}", reg, typo.body, text_width)
        if item.get("hands"):
            floor_lines += simpleSplit(item["hands"], reg, typo.body, text_width)
        spec_h = 6.5 * mm + leading * (2 + len(spec_lines) + len(floor_lines))
        c.setFillColor(SURFACE_ZEBRA)
        c.rect(x + 0.5, y + 0.5, w - 1.0, spec_h, fill=1, stroke=0)
        c.setStrokeColor(BORDER_LIGHT)
        c.line(x, y + spec_h, x + w, y + spec_h)

        c.setFont(bold, typo.body)
        c.setFillColor(INK_PRIMARY)
        baseline = y + spec_h - 6.0 * mm
        c.drawString(
            x + 3 * mm,
            baseline,
            f"ขนาด: {item['width_mm']/1000:.2f} × {item['height_mm']/1000:.2f} ม.",
        )
        baseline -= leading
        c.drawString(x + 3 * mm, baseline, f"ระดับล่าง +{item['sill_mm']/1000:.2f} ม.")
        c.setFont(reg, typo.body)
        c.setFillColor(INK_SECONDARY)
        for line in spec_lines + floor_lines:
            baseline -= leading
            c.drawString(x + 3 * mm, baseline, line)

        # Center vector elevation drawing area (proportional to actual mm dimensions + FFL baseline!)
        draw_y0 = y + spec_h + 8.5 * mm
        draw_h = h - hdr_h - spec_h - 18.5 * mm
        draw_w = w - 22.0 * mm
        max_elev_mm = max(2400.0, float(item["sill_mm"] + item["height_mm"] + 150.0))
        minimum_denominator = max(
            float(item["width_mm"]) * mm / draw_w, max_elev_mm * mm / draw_h,
        )
        denominator = max(50, math.ceil(minimum_denominator / 25) * 25)
        sc = mm / denominator
        c.setFont(reg, typo.min_label)
        c.setFillColor(INK_MUTED)
        c.drawRightString(x + w - 3 * mm, draw_y0 - 5.5 * mm, f"1:{denominator}")

        ow_pt = float(item["width_mm"]) * sc
        oh_pt = float(item["height_mm"]) * sc
        sill_pt = float(item["sill_mm"]) * sc
        ox = x + 13.0 * mm + (draw_w - ow_pt) / 2.0
        ffl_y = draw_y0
        oy = ffl_y + sill_pt

        # FFL datum line
        c.setStrokeColor(INK_MUTED)
        c.setLineWidth(0.6)
        c.setDash(3, 2)
        c.line(x + 4 * mm, ffl_y, x + w - 4 * mm, ffl_y)
        c.setDash()
        c.setFont(reg, typo.min_label)
        c.setFillColor(INK_MUTED)
        c.drawString(x + 4.5 * mm, ffl_y + 1.2 * mm, "FFL")

        # Outer frame
        c.setStrokeColor(SLATE_HEADER)
        c.setFillColor(SURFACE_CARD if is_door else colors.Color(0.89, 0.94, 0.98))
        c.setLineWidth(1.3)
        frame_t = max(1.6, min(3.0, ow_pt * 0.06))
        if item.get("is_round"):
            centre = (ox + ow_pt / 2.0, oy + oh_pt / 2.0)
            radius = min(ow_pt, oh_pt) / 2.0
            c.circle(*centre, radius, fill=1, stroke=1)
            c.setLineWidth(0.7)
            c.circle(*centre, radius - frame_t, fill=0, stroke=1)
        else:
            c.rect(ox, oy, ow_pt, oh_pt, fill=1, stroke=1)
            c.setLineWidth(0.7)
            c.rect(ox + frame_t, oy + frame_t, ow_pt - 2 * frame_t, oh_pt - 2 * frame_t, fill=0, stroke=1)

        # Panel & operation symbols (sliding arrows, swing dashed V, glazing diagonal marks)
        if item.get("is_sliding"):
            mid_x = ox + ow_pt / 2.0
            c.setLineWidth(1.0)
            c.line(mid_x, oy + frame_t, mid_x, oy + oh_pt - frame_t)
            c.setFont(bold, typo.min_label)
            c.setFillColor(ACCENT_NAVY)
            c.drawCentredString(ox + ow_pt * 0.25, oy + oh_pt * 0.48, "→")
            c.drawCentredString(ox + ow_pt * 0.75, oy + oh_pt * 0.48, "←")
        elif is_door:
            # Dashed hinged swing elevation triangle + handle dot
            c.setStrokeColor(INK_MUTED)
            c.setLineWidth(0.55)
            c.setDash(2, 2)
            c.line(ox + frame_t, oy + oh_pt - frame_t, ox + ow_pt - frame_t, oy + oh_pt * 0.5)
            c.line(ox + frame_t, oy + frame_t, ox + ow_pt - frame_t, oy + oh_pt * 0.5)
            c.setDash()
            c.setFillColor(SLATE_HEADER)
            # The dashed lines meet at the hinge, so the handle is on the other edge.
            c.circle(ox + frame_t + 2.2 * mm, oy + oh_pt * 0.48, 0.9 * mm, fill=1, stroke=0)
            if item.get("is_bath"):
                # Bottom ventilation louver lines
                c.setStrokeColor(INK_SECONDARY)
                c.setLineWidth(0.45)
                for li in range(4):
                    ly_l = oy + frame_t + (2.5 + li * 1.6) * mm
                    if ly_l < oy + oh_pt * 0.35:
                        c.line(ox + frame_t + 2 * mm, ly_l, ox + ow_pt - frame_t - 2 * mm, ly_l)
        else:
            # Window glazing diagonal reflection strokes + Fix/Awning hint
            c.setStrokeColor(ACCENT_NAVY)
            c.setLineWidth(0.5)
            cx_w, cy_w = ox + ow_pt / 2.0, oy + oh_pt / 2.0
            c.line(cx_w - 3 * mm, cy_w - 2 * mm, cx_w + 1 * mm, cy_w + 2 * mm)
            c.line(cx_w - 1 * mm, cy_w - 3 * mm, cx_w + 3 * mm, cy_w + 1 * mm)
            if item.get("is_awning"):
                c.setStrokeColor(INK_MUTED)
                c.setDash(2, 2)
                c.line(ox + frame_t, oy + oh_pt - frame_t, ox + ow_pt / 2.0, oy + frame_t)
                c.line(ox + ow_pt - frame_t, oy + oh_pt - frame_t, ox + ow_pt / 2.0, oy + frame_t)
                c.setDash()

        # Crisp Width & Height Dimension Lines
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(0.55)
        dim_top_y = oy + oh_pt + 3.2 * mm
        c.line(ox, dim_top_y, ox + ow_pt, dim_top_y)
        c.line(ox, dim_top_y - 1.2 * mm, ox, dim_top_y + 1.2 * mm)
        c.line(ox + ow_pt, dim_top_y - 1.2 * mm, ox + ow_pt, dim_top_y + 1.2 * mm)
        c.setFont(bold, typo.min_label)
        c.setFillColor(INK_PRIMARY)
        c.drawCentredString(ox + ow_pt / 2.0, dim_top_y + 1.2 * mm, f"{item['width_mm']}")

        dim_left_x = ox - 4.2 * mm
        c.line(dim_left_x, oy, dim_left_x, oy + oh_pt)
        c.line(dim_left_x - 1.2 * mm, oy, dim_left_x + 1.2 * mm, oy)
        c.line(dim_left_x - 1.2 * mm, oy + oh_pt, dim_left_x + 1.2 * mm, oy + oh_pt)
        c.saveState()
        c.translate(dim_left_x - 1.5 * mm, oy + oh_pt / 2.0)
        c.rotate(90)
        c.drawCentredString(0, 0, f"{item['height_mm']}")
        c.restoreState()

        c.restoreState()
