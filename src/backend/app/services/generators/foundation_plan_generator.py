"""PDF Foundation Plan Generator (C4) — foundation layout with footings, grids, columns."""

from __future__ import annotations

import io
import logging
import math
from dataclasses import replace
from typing import Any

from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    build_audit_tag,
    choose_sheet_orientation,
    paper_size_pt,
)
from app.services.generators.geometry_loader import (
    Footing,
    GeometryData,
    GradeBeam,
    GridColumn,
    StructuralGrid,
    load_geometry,
)
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    ARCH_FOOTING_FILL,
    BORDER_LIGHT,
    BORDER_SUBTLE,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    SURFACE_ZEBRA,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    draw_typical_footing_section,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.house_locator import (
    HouseLocatorContext,
    build_house_locator_context,
    draw_chrome_house_locator,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.calculators.civil_v2.framing_load_path import verify_roof_distribution
from app.services.calculators.civil_v2.pile_type import pile_outline, reinforcement_callout
from app.services.calculators.civil_v2.rebar_takeoff import rc_detail_pages
from app.services.calculators.civil_v2.profile_v2 import ASSUMED_PILE_SAFE_LOAD_KN, EARLIER_PILE_SAFE_LOAD_KN
from app.services.calculators.structural_document import (
    footing_pressure_label, foundation_failures, pile_load_label, soil_basis_label,
)
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.structural_detail_sheets import HEIGHT, WIDTH, detail_ink
from app.services.generators.structural_framing_sheets import draw_framing_sheet, framing_metadata, framing_sheets

logger = logging.getLogger("scaffold.generators.foundation_plan_pdf")

MM_PER_M = 1000.0
FOUNDATION_SCHEDULE_ROWS_PER_PAGE = 20


def _font(bold: bool = False) -> str:
    return str(get_pdf_font_name(bold=bold))


class FoundationPlanGenerator(BaseGenerator):
    """Generate an A3 landscape PDF showing foundation layout with grids and footings."""

    def document_code(self) -> str:
        return "C4"

    def document_name(self) -> str:
        return "Foundation Plan"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        buf = io.BytesIO()
        page_size = landscape(A3)
        c = pdf_canvas.Canvas(buf, pagesize=page_size)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        c.setTitle(f"Foundation Plan - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        draft_grade_beams = []
        architecture = input_data.spec_json.get("architecture_geometry") or {}
        civil = input_data.calc_results.get("civil") or {}
        civil_v2 = civil.get("civil_v2")
        if isinstance(civil_v2, dict):
            verify_roof_distribution(civil_v2.get("framing") or {})
        ancillary = architecture.get("ancillary_geometry") or {}
        if isinstance(civil_v2, dict) and "foundations_v2" in ancillary:
            soil = civil_v2["profile"]["soil"]
            geo = replace(
                geo,
                structural_grids=[
                    StructuralGrid(row["axis_label"], row["axis_direction"], row["position_m"])
                    for row in ancillary["structural_grids_v2"]
                ],
                columns=[
                    GridColumn(row["column_label"], row["x_m"], row["y_m"],
                               row["section_width_m"], row["section_depth_m"])
                    for row in ancillary["columns_v2"] if row["floor_number"] == 1
                ],
                grade_beams=[
                    GradeBeam(row["start_x_m"], row["start_y_m"], row["end_x_m"], row["end_y_m"],
                              row["width_m"], row["depth_m"])
                    for row in ancillary["beams_v2"] if row["floor_number"] == 1
                ],
                footings=[
                    Footing(row["footing_code"], row["x_m"], row["y_m"],
                            row["width_m"], row["length_m"], row["depth_m"],
                            soil["allowable_bearing_kpa"], soil["source_status"])
                    for row in ancillary["foundations_v2"]
                ],
            )
        elif "grade_beam_design" in architecture:
            from app.services.calculators.grade_beam_source import read_grade_beam_design

            profile = input_data.calc_results["civil"]["calculation_profile"]
            draft = read_grade_beam_design(architecture, profile)
            if draft is not None:
                draft_grade_beams = draft["beams"]
        is_prelim = self.is_preliminary(input_data.spec_json)
        source_checks = {
            "has_grids_or_columns": len(geo.structural_grids) > 0 or len(geo.columns) > 0,
            "footings": len(geo.footings) > 0,
            "bearing_capacity": any(ft.bearing_capacity_kpa > 0 for ft in geo.footings),
        }
        structural_source_tables = tuple(
            table
            for table, present in (
                ("structural_grids", bool(geo.structural_grids)),
                ("columns", bool(geo.columns)),
                ("grade_beams", bool(geo.grade_beams)),
            )
            if present
        )
        source_status = self._compute_source_status(
            source_checks,
            geo=geo,
            required_source_tables=structural_source_tables + ("footings",),
        )
        source_data_contract = {
            "document_code": self.document_code(),
            "source_status": source_status,
            "data_present": all(source_checks.values()),
            "required_sources": {
                "structural_grids": len(geo.structural_grids),
                "columns": len(geo.columns),
                "grade_beams": len(geo.grade_beams),
                "footings": len(geo.footings),
                "bearing_capacity": len([
                    ft for ft in geo.footings if ft.bearing_capacity_kpa > 0
                ]),
            },
            "geometry_source_status": getattr(geo, "source_status", "preliminary"),
            "db_row_statuses": getattr(geo, "db_row_statuses", {}),
        }

        schedule_rows = civil_v2.get("foundations", []) if isinstance(civil_v2, dict) else []
        has_schedule_page = bool(schedule_rows)
        total_sheets = 1 + math.ceil(len(schedule_rows) / FOUNDATION_SCHEDULE_ROWS_PER_PAGE)
        details = rc_detail_pages(civil_v2) if has_schedule_page and isinstance(civil_v2, dict) else []
        framing = framing_sheets(architecture, civil_v2) if has_schedule_page and isinstance(civil_v2, dict) else []
        total_sheets += len(details) + len(framing)

        # Choose adaptive A3 Portrait/Landscape from actual structural foundation footprint
        all_fx = [v for f in geo.footings for v in (f.x_m, f.x_m + f.width_m)] + [col.x_m for col in geo.columns]
        all_fy = [v for f in geo.footings for v in (f.y_m, f.y_m + f.length_m)] + [col.y_m for col in geo.columns]
        if all_fx and all_fy:
            sheet_orientation = choose_sheet_orientation(
                (max(all_fx) - min(all_fx)) * MM_PER_M,
                (max(all_fy) - min(all_fy)) * MM_PER_M,
            )
        else:
            sheet_orientation = "landscape"
        page_size = paper_size_pt("A3", sheet_orientation)
        c.setPageSize(page_size)

        drawing_scale = self._draw_foundation_sheet(
            c=c,
            page_size=page_size,
            input_data=input_data,
            audit_tag=audit_tag,
            is_prelim=is_prelim,
            source_status=source_status,
            geo=geo,
            draft_grade_beams=draft_grade_beams,
            total_sheets=total_sheets,
            sheet_orientation=sheet_orientation,
            has_setting_out=any(sheet["kind"] == "setting_out" for sheet in framing),
        )
        if has_schedule_page and isinstance(civil_v2, dict):
            # Wide 9-column Civil V2 Foundation Schedule always uses A3 Landscape for Extra-Large readability
            self._draw_civil_v2_footing_schedule(
                c, landscape(A3), civil_v2, audit_tag, input_data, source_status, total_sheets
            )

        locator_ctx = build_house_locator_context(input_data.spec_json, input_data.calc_results, input_data.dxf_composition)
        locator_receipts: list[dict[str, Any]] = []
        first_framing = total_sheets - len(details) - len(framing) + 1
        for number, sheet in enumerate(framing, first_framing):
            draw_framing_sheet(
                c, input_data, audit_tag, source_status, sheet, number, total_sheets,
                locator_ctx=locator_ctx, locator_receipts=locator_receipts,
            )
        for number, detail in enumerate(details, total_sheets - len(details) + 1):
            self._draw_member_sheet(
                c, input_data, audit_tag, source_status, detail, number, total_sheets,
                locator_ctx=locator_ctx, locator_receipts=locator_receipts,
            )
        c.save()
        buf.seek(0)
        content = finalize_archival_pdf(buf.getvalue())
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={
                "footing_count": len(geo.footings),
                "detail_sheets": [page["id"] for page in details],
                **({"framing_register": framing_metadata(framing)} if framing else {}),
                "house_locators": locator_receipts,
                "grid_count": len(geo.structural_grids),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_orientation": sheet_orientation,
                "drawing_scale": drawing_scale,
                "source_status": source_status,
                "source_data_contract": source_data_contract,
                **({"grade_beam_design": draft_grade_beams} if draft_grade_beams else {}),
            },
        )

    @staticmethod
    def _draw_member_sheet(
        c: pdf_canvas.Canvas, data: GeneratorInput, audit_tag: str, status: str,
        page: dict[str, Any], number: int, total: int,
        *, locator_ctx: HouseLocatorContext | None = None,
        locator_receipts: list[dict[str, Any]] | None = None,
    ) -> None:
        c.showPage()
        size = landscape(A3)
        c.setPageSize(size)
        beam = page["kind"] == "beam"
        sheet_label = f"{page['id']} ({number}/{total})"
        body, _, _ = draw_go_eng_hybrid_sheet_chrome(
            c, *size, project_name=data.project_name or data.project_code or "SCAFFOLD PROJECT",
            project_code=data.project_code or "-",
            drawing_title_th="แบบขยายคานและหน้าตัด" if beam else "แบบขยายเหล็กเสริมพื้น",
            drawing_title_en="Beam Reinforcement" if beam else "Slab Reinforcement",
            scale_text="NTS", sheet_no=sheet_label,
            status_text=humanize_status_label(status)[0], short_ref=short_audit_ref(audit_tag),
            sheet_tag="A3L", show_side_panel=False,
        )
        if locator_ctx is not None:
            card_codes = [str(card["code"]) for card in page.get("cards", ()) if card.get("code")]
            card_floors = [int(card["floor"]) for card in page.get("cards", ()) if card.get("floor")]
            rec = draw_chrome_house_locator(
                c, size, locator_ctx, sheet_no=sheet_label,
                floor_number=card_floors[0] if card_floors else 1,
                target_codes=card_codes if beam else (),
                standard_scope_note=(
                    f"หน้าตัดเหล็กพื้น {', '.join(card_codes[:3])}" if (not beam and not locator_ctx.has_geometry) else None
                ),
            )
            if locator_receipts is not None:
                locator_receipts.append(rec)
        x, y, w, h = body
        unit = min((w - 4 * mm) / WIDTH, (h - 4 * mm) / HEIGHT)
        c.saveState()
        c.translate(x + (w - WIDTH * unit) / 2, y + (h + HEIGHT * unit) / 2)
        c.scale(unit, unit)
        for ink in detail_ink(page):
            a, b, *rest = ink.xy
            if ink.text:
                c.setFillColorRGB(.08, .18, .28)
                c.setFont(_font(ink.size > 3), ink.size * 1.32)
                c.drawString(a, -b, ink.text)
            elif ink.role == "bar":
                c.setFillColorRGB(.67, .19, .065)
                c.circle(a, -b, ink.size, fill=1, stroke=0)
            else:
                color = {"steel": (.67, .19, .065), "link": (.02, .39, .45),
                         "outline": (.55, .64, .7)}.get(ink.role, (.11, .23, .33))
                c.setStrokeColorRGB(*color)
                c.setLineWidth(.61 if ink.role == "steel" else .26)
                path = c.beginPath()
                path.moveTo(a, -b)
                for i in range(0, len(rest), 2):
                    path.lineTo(rest[i], -rest[i + 1])
                c.drawPath(path)
        c.restoreState()

    def _draw_civil_v2_footing_schedule(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        civil: dict[str, Any],
        audit_tag: str,
        input_data: GeneratorInput,
        source_status: str,
        total_sheets: int,
    ) -> None:
        rows = civil["foundations"]
        page_width, page_height = page_size
        status_text, _, _ = humanize_status_label(source_status)
        columns_mm = (14, 24, 35, 41, 22, 26, 26, 31)
        fields = (0, *[sum(columns_mm[:index]) for index in range(1, len(columns_mm) + 1)])
        soil = (civil.get("profile") or {}).get("soil") or {}
        materials = (civil.get("profile") or {}).get("materials") or {}
        takeoff = (civil.get("rebar_takeoff") or {}).get("summary") or {}
        for page_offset, first in enumerate(range(0, len(rows), FOUNDATION_SCHEDULE_ROWS_PER_PAGE)):
            c.showPage()
            c.setPageSize(page_size)
            body, _, typo = draw_go_eng_hybrid_sheet_chrome(
                c,
                page_width,
                page_height,
                project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
                project_code=input_data.project_code or "-",
                drawing_title_th="ตารางรายละเอียดฐานรากโครงสร้าง",
                drawing_title_en="Civil V2 Foundation Schedule",
                scale_text="NTS",
                sheet_no=f"C-0{2 + page_offset} ({2 + page_offset}/{total_sheets})",
                status_text=status_text,
                short_ref=short_audit_ref(audit_tag),
                sheet_tag="A3L", show_side_panel=False,
            )
            left, body_y, table_w, body_h = body
            c.saveState()
            y = body_y + body_h - typo.body
            c.setFont(_font(), typo.body)
            c.setFillColor(INK_SECONDARY)
            soil_note = soil_basis_label(soil)
            c.drawString(
                left,
                y,
                f"จำนวนฐานรากทั้งหมด {len(rows)} ฐาน · {soil_note} · "
                f"วิธีคำนวณ {str(civil.get('method_version') or 'Civil V2').replace('_', ' ')}",
            )
            y -= 8.0 * mm

            hdr_h = 8.0 * mm
            c.setFillColor(SLATE_HEADER)
            c.rect(left, y - hdr_h, table_w, hdr_h, fill=1, stroke=0)
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.setFont(_font(bold=True), typo.table_header)
            headings = (
                "ID", "Type", "Grid", "X x Y x H (m)", "Long axis",
                "P_svc (kN)", "P_u (kN)", "Soil / piles", "Reinforcement",
            )
            for x, label in zip(fields, headings, strict=True):
                c.drawString(left + 2.5 * mm + x * mm, y - hdr_h + 2.5 * mm, label)
            cur_y = y - hdr_h

            row_h = 8.6 * mm
            c.setFont(_font(), typo.min_label)
            chunk = rows[first : first + FOUNDATION_SCHEDULE_ROWS_PER_PAGE]
            for row_idx, row in enumerate(chunk):
                cur_y -= row_h
                if row_idx % 2 == 1:
                    c.setFillColor(SURFACE_ZEBRA)
                    c.rect(left, cur_y, table_w, row_h, fill=1, stroke=0)
                c.setStrokeColor(BORDER_LIGHT)
                c.setLineWidth(0.35)
                c.line(left, cur_y, left + table_w, cur_y)
                c.setFillColor(INK_PRIMARY)
                reinforcement = row.get("rebar") or {}
                demand = (pile_load_label(row) if row.get("pile_count")
                          else footing_pressure_label(row, soil))
                loads = tuple(
                    f"{row[key]:.3f}" if row.get(key) is not None else "—"
                    for key in ("service_p_kn", "factored_pu_kn")
                )
                values = (
                    row["footing_code"],
                    str(row["foundation_type"]).replace("_", " "),
                    row.get("grid_ref") or ",".join(row.get("columns", ())),
                    " x ".join(f"{float(row[key]):.3f}" for key in ("width_m", "length_m", "depth_m")),
                    row.get("long_axis", "—"),
                    *loads,
                    demand,
                    reinforcement_callout(reinforcement.get("callout") or reinforcement.get("long_bot") or "See STR-CALC"),
                )
                column_widths = (*[width * mm for width in columns_mm], table_w - fields[-1] * mm)
                for x, width, value in zip(fields, column_widths, values, strict=True):
                    body_lines = simpleSplit(str(value), _font(), typo.min_label, width - 4 * mm) or [""]
                    if len(body_lines) > 2 or any(c.stringWidth(line) > width - 4 * mm for line in body_lines):
                        raise ValueError(f"C4 footing {row['footing_code']} schedule cell exceeds readable width")
                    for line_index, line in enumerate(body_lines):
                        c.drawString(left + (2.5 + x) * mm, cur_y + (5.0 - line_index * 4.0) * mm, line)

            # Crisp table frame
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.6)
            c.rect(left, cur_y, table_w, y - cur_y, fill=0, stroke=1)

            notes = []
            failures = foundation_failures(civil)
            if failures:
                notes.append("ฐานรากที่ตรวจไม่ผ่าน: " + " · ".join(
                    f"{code} {', '.join(reasons)}" for code, reasons in failures.items()))
            capacities = sorted({float(row["pile_safe_load_kn"]) for row in rows if row.get("pile_safe_load_kn")})
            if capacities:
                source = {
                    ASSUMED_PILE_SAFE_LOAD_KN: " (ASSUMED แรงเสียดทานดินเหนียวตามกฎกระทรวงฐานราก 2566 ข้อ 8 เข็ม I-22 ยาว 21 ม.)",
                    EARLIER_PILE_SAFE_LOAD_KN: " (ASSUMED ค่าบนของช่วง 15–20 ตัน เข็ม I-22 ยาว 21 ม.)",
                }.get(capacities[0], "") if len(capacities) == 1 else ""
                notes.append(f"กำลังเสาเข็มที่ใช้คำนวณ {', '.join(f'{value:g}' for value in capacities)} kN ต่อต้น{source} "
                             "ต้องยืนยันจากผลสำรวจดินและตารางเข็มของวิศวกร (u = แรงต่อกำลังเข็ม)")
            if takeoff:
                notes.append(
                    f"คอนกรีตสุทธิ (Net Concrete): {takeoff.get('total_net_concrete_m3', 0):.3f} ลบ.ม.  |  "
                    f"เหล็กเสริมรวม (Total Rebar): {takeoff.get('total_rebar_kg', 0):.2f} กก.  |  "
                    f"ไม้แบบ (Formwork): {takeoff.get('total_formwork_m2', 0):.2f} ตร.ม.",
                )
            if materials.get("concrete_grade_ksc") is not None:
                notes.append(f"คอนกรีต {materials['concrete_grade_ksc']:g} ksc · เหล็กหลัก "
                             f"{materials['main_rebar_grade']} · เหล็กปลอก {materials['tie_rebar_grade']}")
            notes.append("ยืนยันกำลังรับน้ำหนักดินจากผลสำรวจดินและให้วิศวกรตรวจสอบก่อนก่อสร้าง")
            draw_go_eng_panel_notes(
                c, left, cur_y - 5 * mm, table_w, section_title="สรุปปริมาณงาน (Structural Takeoff)",
                notes=notes, typo=typo, min_y=body_y,
            )
            c.restoreState()

    def _draw_sheet_background(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float]
    ) -> None:
        page_w, page_h = page_size
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)

    def _draw_foundation_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
        draft_grade_beams: list[dict[str, Any]],
        total_sheets: int = 1,
        sheet_orientation: str = "landscape",
        has_setting_out: bool = False,
    ) -> int:
        page_w, page_h = page_size
        is_portrait = sheet_orientation == "portrait" or page_h > page_w
        orient_key = "portrait" if is_portrait else "landscape"
        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else source_status)

        all_x: list[float] = []
        all_y: list[float] = []
        has_foundation_data = len(geo.footings) > 0
        for f in geo.footings:
            all_x.extend([f.x_m, f.x_m + f.width_m])
            all_y.extend([f.y_m, f.y_m + f.length_m])
        for col in geo.columns:
            all_x.append(col.x_m)
            all_y.append(col.y_m)
        if not all_x:
            all_x = [0.0, 10.0]
        if not all_y:
            all_y = [0.0, 10.0]
        min_x = min(all_x) - 1.2
        max_x = max(all_x) + 1.2
        min_y = min(all_y) - 1.2
        max_y = max(all_y) + 1.2
        total_w_m = max(max_x - min_x, 1.0)
        total_h_m = max(max_y - min_y, 1.0)

        plan_ratio = 0.56 if is_portrait else 0.58
        plan_w_mm, plan_h_mm, _, _ = adaptive_sheet_viewport_mm(
            "A3", orient_key, plan_width_ratio=plan_ratio
        )
        left_zone_est_w_mm = max(plan_w_mm - 16.0, 60.0)
        left_zone_est_h_mm = max(plan_h_mm - 24.0, 60.0)
        scale = DEFAULT_DRAWING_SCALE
        for candidate in (50, 75, 100, 150, 200, 250):
            if (total_w_m * MM_PER_M / candidate) <= left_zone_est_w_mm and (
                total_h_m * MM_PER_M / candidate
            ) <= left_zone_est_h_mm:
                scale = candidate
                break
        else:
            scale = max(
                int(math.ceil(total_w_m * MM_PER_M / left_zone_est_w_mm)),
                int(math.ceil(total_h_m * MM_PER_M / left_zone_est_h_mm)),
            )

        sheet_tag = "A3P" if is_portrait else "A3L"
        left_zone, right_panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
            project_code=input_data.project_code or "-",
            drawing_title_th="ผังฐานรากและคานคอดิน",
            drawing_title_en="FOUNDATION PLAN",
            scale_text=f"1:{scale}",
            sheet_no=f"C-01 (1/{total_sheets})",
            sheet_tag=sheet_tag,
            status_text=status_text,
            short_ref=short_audit_ref(audit_tag),
            plan_width_ratio=plan_ratio,
            show_side_panel=True,
        )
        draw_left, draw_bottom, draw_w, draw_h = left_zone
        rp_x, rp_y, rp_w, rp_h = right_panel

        plan_top = draw_go_eng_view_title(
            c, draw_left, draw_bottom + draw_h, "ผังฐานรากและคานคอดิน", "FOUNDATION PLAN", f"1:{scale}", typo
        )
        plan_bottom = draw_bottom + 4.0 * mm
        plan_h = plan_top - plan_bottom

        paper_w_mm = total_w_m * MM_PER_M / scale
        paper_h_mm = total_h_m * MM_PER_M / scale
        origin_x = draw_left + max(6.0 * mm, (draw_w - paper_w_mm * mm) / 2.0)
        origin_y = plan_bottom + max(6.0 * mm, (plan_h - paper_h_mm * mm) / 2.0)

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            px = origin_x + ((x_m - min_x) / total_w_m) * paper_w_mm * mm
            py = origin_y + ((y_m - min_y) / total_h_m) * paper_h_mm * mm
            return px, py

        # Reserve the grid bubbles and all pads before placing any footing text.
        from shapely.geometry import box

        occupied = []
        # ── Draw structural grid lines ────────────────────────────────────
        for grid in geo.structural_grids:
            if grid.axis_direction.upper() == "X":
                gx, gy1 = _to_pdf(grid.position_m, min_y)
                _, gy2 = _to_pdf(grid.position_m, max_y)
                c.saveState()
                c.setStrokeColorRGB(0.25, 0.48, 0.35)
                c.setLineWidth(0.35)
                c.setDash(3.5 * mm, 2.0 * mm)
                c.line(gx, gy1, gx, gy2)
                c.restoreState()
                c.setStrokeColor(ACCENT_NAVY)
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setLineWidth(0.6)
                occupied.append(box(gx - 5*mm, gy2, gx + 5*mm, gy2 + 11*mm))
                c.circle(gx, gy2 + 5.5 * mm, 4.8 * mm, fill=1, stroke=1)
                c.setFont(_font(bold=True), 10.5)
                c.setFillColor(INK_PRIMARY)
                c.drawCentredString(gx, gy2 + 3.2 * mm, grid.axis_label)
            elif grid.axis_direction.upper() == "Y":
                gx1, gy = _to_pdf(min_x, grid.position_m)
                gx2, _ = _to_pdf(max_x, grid.position_m)
                c.saveState()
                c.setStrokeColorRGB(0.25, 0.48, 0.35)
                c.setLineWidth(0.35)
                c.setDash(3.5 * mm, 2.0 * mm)
                c.line(gx1, gy, gx2, gy)
                c.restoreState()
                c.setStrokeColor(ACCENT_NAVY)
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setLineWidth(0.6)
                occupied.append(box(gx2, gy - 5*mm, gx2 + 11*mm, gy + 5*mm))
                c.circle(gx2 + 5.5 * mm, gy, 4.8 * mm, fill=1, stroke=1)
                c.setFont(_font(bold=True), 10.5)
                c.setFillColor(INK_PRIMARY)
                c.drawCentredString(gx2 + 5.5 * mm, gy - 2.6 * mm, grid.axis_label)

        # ── Draw grade beams ──────────────────────────────────────────────
        for gb in (() if draft_grade_beams else geo.grade_beams):
            px1, py1 = _to_pdf(gb.start_x_m, gb.start_y_m)
            px2, py2 = _to_pdf(gb.end_x_m, gb.end_y_m)
            dx = gb.end_x_m - gb.start_x_m
            dy = gb.end_y_m - gb.start_y_m
            length = math.hypot(dx, dy)
            c.setStrokeColorRGB(0.22, 0.30, 0.45)
            c.setLineWidth(0.8)
            if length > 0:
                nx = -dy / length * (gb.width_m / 2.0)
                ny = dx / length * (gb.width_m / 2.0)
                for side in (-1.0, 1.0):
                    s1 = _to_pdf(gb.start_x_m + side * nx, gb.start_y_m + side * ny)
                    s2 = _to_pdf(gb.end_x_m + side * nx, gb.end_y_m + side * ny)
                    c.line(*s1, *s2)
            else:
                c.line(px1, py1, px2, py2)

        labels: list[tuple[bool, str, float, float, float, float]] = []
        # Footing coordinates store the lower-left plan corner, including V2 shared pads.
        for ft in geo.footings:
            fx, fy = _to_pdf(ft.x_m, ft.y_m)
            fw_pt = ft.width_m / total_w_m * paper_w_mm * mm
            fl_pt = ft.length_m / total_h_m * paper_h_mm * mm

            c.setFillColor(ARCH_FOOTING_FILL)
            c.setStrokeColor(INK_PRIMARY)
            c.setLineWidth(0.75)
            c.rect(fx, fy, fw_pt, fl_pt, fill=1, stroke=1)

            # Crisp diagonal concrete hatch
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.3)
            c.line(fx, fy, fx + fw_pt, fy + fl_pt)
            c.line(fx, fy + fl_pt, fx + fw_pt, fy)

            occupied.append(box(fx, fy, fx + fw_pt, fy + fl_pt))
            labels.append((False, f"{ft.width_m:.2f}×{ft.length_m:.2f}m", fx, fy, fw_pt, fl_pt))
            labels.append((True, ft.footing_type_code, fx, fy, fw_pt, fl_pt))

        # ── Draw columns ──────────────────────────────────────────────────
        for col in geo.columns:
            # A column is a scaled section. Enlarging it from one corner shifts its axis.
            col_w_pt = col.section_width_m * MM_PER_M * mm / scale
            col_h_pt = col.section_depth_m * MM_PER_M * mm / scale
            cx_pdf, cy_pdf = _to_pdf(col.x_m, col.y_m)
            c.setFillColor(SLATE_HEADER)
            c.setStrokeColor(INK_PRIMARY)
            c.setLineWidth(0.5)
            c.rect(cx_pdf - col_w_pt / 2, cy_pdf - col_h_pt / 2, col_w_pt, col_h_pt, fill=1, stroke=1)

        for index, beam in enumerate(draft_grade_beams, start=1):
            start = (beam["start_x_m"], beam["start_y_m"])
            end = (beam["end_x_m"], beam["end_y_m"])
            length = math.dist(start, end)
            half_width = beam["width_m"] / 2
            nx, ny = -(end[1] - start[1]) * half_width / length, (end[0] - start[0]) * half_width / length
            c.setStrokeColorRGB(0.22, 0.30, 0.45)
            c.setLineWidth(0.85)
            for side in (-1, 1):
                c.line(
                    *_to_pdf(start[0] + side * nx, start[1] + side * ny),
                    *_to_pdf(end[0] + side * nx, end[1] + side * ny),
                )
            center = _to_pdf((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
            c.saveState()
            c.translate(*center)
            c.rotate(90 if nx else 0)
            c.setFillColor(INK_PRIMARY)
            c.setFont(_font(bold=True), 10.0)
            c.drawCentredString(
                0,
                3.5 * mm,
                f"GB{index} {beam['width_m'] * 1000:.0f}x{beam['depth_m'] * 1000:.0f} mm",
            )
            c.restoreState()

        # Fit the wider dimensions first. Place short IDs beside their own
        # pad if the normal gap to the next row is already occupied.
        for bold, text, fx, fy, fw_pt, fl_pt in sorted(labels):
            font, size = _font(bold=bold), 10.5 if bold else 10.0
            half = c.stringWidth(text, font, size) / 2 + 1.5
            cx, cy = fx + fw_pt / 2, fy + fl_pt / 2
            above, below = fy + fl_pt + 9, fy - 9
            sides = (fx + fw_pt + half + 3, fx - half - 3)
            choices = [(cx, above if bold else below)]
            choices.extend((x, y) for y in (cy + 5, cy - 5) for x in sides)
            choices.append((cx, below if bold else above))
            choices.extend((x, y) for y in (above, below) for x in sides)
            for tx, ty in choices:
                # Allow for the embedded font's full ascender and descender.
                rect = box(tx - half, ty - 0.75 * size, tx + half, ty + 0.75 * size)
                if (draw_left <= tx - half and tx + half <= draw_left + draw_w
                        and plan_bottom + 8 <= ty <= plan_top - 8
                        and not any(rect.intersects(other) for other in occupied)):
                    break
            else:
                raise ValueError(f"C4 footing label needs more drawing space: {text}")
            occupied.append(rect)
            c.setFillColorRGB(1, 1, 1)
            c.rect(tx - half, ty - 6, 2 * half, 12, fill=1, stroke=0)
            c.setFont(font, size)
            c.setFillColor(ACCENT_NAVY if bold else INK_SECONDARY)
            c.drawCentredString(tx, ty - 3.5, text)

        # ── Right Info Panel (GO-Engineering Extra-Large >= 10.5 pt) ──────
        civil_calc = input_data.calc_results.get("civil")
        civil_v2 = (
            civil_calc.get("civil_v2")
            if isinstance(civil_calc, dict) and isinstance(civil_calc.get("civil_v2"), dict)
            else None
        )
        v2_foundations = list(civil_v2.get("foundations", [])) if isinstance(civil_v2, dict) else []

        # 1) Typical Footing Section diagram at top of Right Panel
        sec_h = 84.0 * mm
        sec_y = rp_y + rp_h - sec_h
        typical = next((row for row in v2_foundations if row.get("foundation_type") == "isolated"), None)
        if typical is not None and isinstance(civil_v2, dict):
            draw_typical_footing_section(
                c,
                rp_x,
                sec_y,
                rp_w,
                sec_h,
                footing_code=str(typical["footing_code"]),
                b_m=float(typical["width_m"]),
                h_m=float(typical["depth_m"]),
                rebar_text=str((typical.get("rebar") or {}).get("callout") or "รอรายละเอียดเหล็กเสริม"),
                concrete_grade_ksc=float(civil_v2["profile"]["materials"]["concrete_grade_ksc"]),
                cover_mm=(civil_v2["profile"].get("covers_mm") or {}).get("footing_earth"),
            )
        else:
            sec_y = rp_y + rp_h

        # 2) Compact Foundation Schedule Table below Typical Section
        next_y = sec_y - 4.0 * mm
        sched_rows: list[list[str]] = []
        sched_codes: list[list[str]] = []
        notes_list: list[str] = []
        if v2_foundations:
            v2_soil = (civil_v2.get("profile") or {}).get("soil") or {} if isinstance(civil_v2, dict) else {}
            grouped: dict[tuple[str, float, float, float, str], list[str]] = {}
            for fnd in v2_foundations:
                rb = fnd.get("rebar") or {}
                callout = reinforcement_callout(rb.get("callout") or rb.get("long_bot") or "SD40")
                key = (
                    str(fnd.get("foundation_type", "isolated")),
                    float(fnd["width_m"]),
                    float(fnd["length_m"]),
                    float(fnd["depth_m"]),
                    callout,
                )
                grouped.setdefault(key, []).append(str(fnd["footing_code"]))
            for (ftype, fw, fl, fd, callout), codes in grouped.items():
                code_str = ", ".join(codes[:3])
                remaining = len(codes) - 3
                if remaining > 0:
                    code_str += f" (+{remaining})"
                sched_rows.append([code_str, f"{fw:.2f}×{fl:.2f}×{fd:.2f}", callout])
                sched_codes.append(codes)
            notes_list = [
                f"ฐานรากทั้งหมด {len(v2_foundations)} ฐาน บนกริดโครงสร้าง {len(geo.structural_grids)} แนว (Grid alignment)",
                soil_basis_label(v2_soil),
                "ดูตารางฐานรากฉบับเต็มพร้อมแรงปฏิกิริยา P_svc / P_u ในแผ่นที่ 2 (C-02)",
            ]
            if has_setting_out:
                notes_list.append("ระยะกริด ศูนย์ฐานและเข็มดูแผ่น S-05-01 และตาราง S-05-T เหล็กฐานดูแผ่น S-06")
            caps = [row for row in v2_foundations if row.get("foundation_type") == "pile_cap"]
            if caps:
                sizes = ", ".join(pile_outline(size) for size in sorted({float(row["pile_diameter_mm"]) for row in caps}))
                notes_list.insert(0, f"เสาเข็ม {sum(int(row['pile_count']) for row in caps)} ต้น {sizes} "
                                     "ชนิดและความยาวเข็มรอผลสำรวจดินและวิศวกรยืนยัน")
        elif has_foundation_data:
            pad_groups: dict[tuple[float, float, float], list[str]] = {}
            for ft in geo.footings:
                k = (round(float(ft.width_m), 3), round(float(ft.length_m), 3), round(float(ft.depth_m), 3))
                pad_groups.setdefault(k, []).append(str(ft.footing_type_code))
            for (fw, fl, fd), codes in pad_groups.items():
                sched_rows.append([", ".join(dict.fromkeys(codes)), f"{fw:.2f}×{fl:.2f}×{fd:.2f}", "รอคำนวณเหล็กเสริม"])
                sched_codes.append(codes)
            first_footing = geo.footings[0]
            notes_list = [
                f"กริดโครงสร้าง (Structural grid): {len(geo.structural_grids)} แนว",
                f"กำลังรับน้ำหนักดินเบื้องต้น (Soil bearing): {first_footing.bearing_capacity_kpa:.0f} kPa",
                "ตำแหน่งศูนย์กลางฐานรากตรงกับจุดตัดกริดเสา (Grid intersection)",
            ]
        else:
            sched_rows.append(["F1", "รอข้อมูลคำนวณ", "รอวิศวกรกำหนด"])
            notes_list = [
                "Footing & Grid: ยังไม่พบข้อมูลขนาดฐานรากในรอบการออกแบบนี้",
                "Soil bearing: รอผลทดสอบดินและวิศวกรโครงสร้างออกแบบ",
            ]

        if draft_grade_beams:
            elevation = draft_grade_beams[0]["properties"]["design_basis"]["top_z_m"]
            notes_list.append(f"ระดับหลังคานคอดิน (GB top): {elevation:+.3f} ม. (แบบเบื้องต้น)")

        # Show every size when the panel holds them. Otherwise name the omitted
        # codes, because a short list looks like the whole foundation.
        for shown in range(len(sched_rows), 0, -1):
            rows = sched_rows[:shown]
            omitted = [code for codes in sched_codes[shown:] for code in dict.fromkeys(codes)]
            if omitted:
                where = "ดูแผ่นที่ 2 (C-02)" if v2_foundations else "ดูผังฐานราก"
                rows = [*rows, [f"อีก {len(omitted)} รหัส", where, ", ".join(omitted)]]
            try:
                next_y = draw_go_eng_panel_table(
                    c,
                    rp_x,
                    next_y,
                    rp_w,
                    section_title="ตารางสรุปฐานราก (FOUNDATION SCHEDULE)",
                    headers=["รหัส", "ขนาด (ม.)", "เหล็กเสริม"],
                    rows=rows,
                    typo=typo,
                    col_ratios=[0.23, 0.29, 0.48],
                    font_size=typo.min_label,
                    require_complete=True,
                    min_y=rp_y + 34.0 * mm,
                )
                break
            except ValueError:
                # The table measures itself before it draws anything.
                if shown == 1:
                    raise
        draw_go_eng_panel_notes(
            c,
            rp_x,
            next_y,
            rp_w,
            section_title="ข้อกำหนดโครงสร้าง (STRUCTURAL NOTES)",
            notes=notes_list,
            typo=typo,
            font_size=typo.min_label,
            min_y=rp_y + 4.0,
        )
        return scale

    def _draw_source_status_watermark(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        source_status: str,
    ) -> None:
        """Retained as no-op: status is shown in IngeTrazo header ribbon & Title Block."""
        return

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        floor_name: str,
        sheet_index: int,
        sheet_count: int,
        source_status: str = "verified",
        drawing_scale: int = DEFAULT_DRAWING_SCALE,
    ) -> None:
        """Retained for API compatibility; superseded by draw_ingetrazo_sheet_frame."""
        return
