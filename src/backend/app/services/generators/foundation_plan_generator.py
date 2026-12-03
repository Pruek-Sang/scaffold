"""PDF Foundation Plan Generator (C4) — foundation layout with footings, grids, columns."""

from __future__ import annotations

import io
import logging
import math
from dataclasses import replace
from typing import Any

from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    SHEET_MARGIN_MM,
    build_audit_tag,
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
    SURFACE_CARD,
    SURFACE_ZEBRA,
    draw_ingetrazo_sheet_frame,
    draw_ingetrazo_view_title,
    draw_right_panel_notes,
    draw_right_panel_table,
    draw_typical_footing_section,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf

logger = logging.getLogger("scaffold.generators.foundation_plan_pdf")

MM_PER_M = 1000.0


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

        has_schedule_page = isinstance(civil_v2, dict) and bool(civil_v2.get("foundations"))
        total_sheets = 2 if has_schedule_page else 1
        self._draw_foundation_sheet(
            c=c,
            page_size=page_size,
            input_data=input_data,
            audit_tag=audit_tag,
            is_prelim=is_prelim,
            source_status=source_status,
            geo=geo,
            draft_grade_beams=draft_grade_beams,
            total_sheets=total_sheets,
        )
        if has_schedule_page and isinstance(civil_v2, dict):
            self._draw_civil_v2_footing_schedule(
                c, page_size, civil_v2, audit_tag, input_data, source_status, total_sheets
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
                "grid_count": len(geo.structural_grids),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "source_status": source_status,
                "source_data_contract": source_data_contract,
                **({"grade_beam_design": draft_grade_beams} if draft_grade_beams else {}),
            },
        )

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
        left = (SHEET_MARGIN_MM + 4.0) * mm
        table_w = page_width - 2 * left
        fields = (0, 20, 52, 92, 138, 162, 190, 218, 258)
        soil = (civil.get("profile") or {}).get("soil") or {}
        takeoff = (civil.get("rebar_takeoff") or {}).get("summary") or {}
        for page_offset, first in enumerate(range(0, len(rows), 24)):
            c.showPage()
            draw_ingetrazo_sheet_frame(
                c,
                page_width,
                page_height,
                project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
                project_code=input_data.project_code or "-",
                drawing_title_th="ตารางรายละเอียดฐานรากโครงสร้าง",
                drawing_title_en="CIVIL V2 FOUNDATION SCHEDULE",
                scale_text="NTS",
                sheet_no=f"C-0{2 + page_offset} ({2 + page_offset}/{total_sheets})",
                status_text=status_text,
                short_ref=short_audit_ref(audit_tag),
            )
            c.saveState()
            y = page_height - 25.0 * mm
            c.setFillColor(ACCENT_NAVY)
            c.setFont(_font(bold=True), 13.0)
            c.drawString(left, y, "ตารางรายละเอียดฐานรากโครงสร้าง · Civil V2 Foundation Schedule")
            y -= 5.5 * mm
            c.setFont(_font(), 8.5)
            c.setFillColor(INK_SECONDARY)
            qa_kpa = float(soil.get("allowable_bearing_kpa") or 80.0)
            c.drawString(
                left,
                y,
                f"จำนวนฐานรากทั้งหมด {len(rows)} ฐาน · กำลังรับน้ำหนักดินปลอดภัยเบื้องต้น {qa_kpa:g} kPa · "
                f"มาตรฐาน {civil.get('method_version', 'TH_RESIDENTIAL_RC_LEVEL2')} · ต้องเจาะสำรวจดินยืนยันก่อนก่อสร้าง",
            )
            y -= 8.0 * mm

            # Dark-slate header bar with crisp white 9.0 pt text
            hdr_h = 8.0 * mm
            c.setFillColor(SLATE_HEADER)
            c.rect(left, y - hdr_h, table_w, hdr_h, fill=1, stroke=0)
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.setFont(_font(bold=True), 9.0)
            headings = (
                "ID", "Type", "Grid", "X x Y x H (m)", "Long axis",
                "P_svc (kN)", "P_u (kN)", "Soil / piles", "Reinforcement",
            )
            for x, label in zip(fields, headings, strict=True):
                c.drawString(left + 2.5 * mm + x * mm, y - hdr_h + 2.5 * mm, label)
            cur_y = y - hdr_h

            row_h = 6.8 * mm
            c.setFont(_font(), 8.8)
            chunk = rows[first : first + 24]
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
                bearing = row.get("bearing") or {}
                bearing_value = bearing.get("q_max_kpa", bearing.get("q_gross_kpa"))
                demand = f"{bearing_value:.1f} kPa" if bearing_value is not None else f"{row['pile_count']} piles"
                loads = tuple(
                    f"{row[key]:.3f}" if row.get(key) is not None else "—"
                    for key in ("service_p_kn", "factored_pu_kn")
                )
                values = (
                    row["footing_code"],
                    row["foundation_type"],
                    row.get("grid_ref") or ",".join(row.get("columns", ())),
                    " x ".join(f"{float(row[key]):.3f}" for key in ("width_m", "length_m", "depth_m")),
                    row.get("long_axis", "—"),
                    *loads,
                    demand,
                    reinforcement.get("callout") or reinforcement.get("long_bot") or "See STR-CALC",
                )
                for x, value in zip(fields, values, strict=True):
                    c.drawString(left + 2.5 * mm + x * mm, cur_y + 2.0 * mm, str(value))

            # Crisp table frame
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.6)
            c.rect(left, cur_y, table_w, y - cur_y, fill=0, stroke=1)

            # Bottom-left Structural Takeoff Summary box (in open area left of Title Block)
            box_w = 246.0 * mm
            box_h = 34.0 * mm
            box_y = (SHEET_MARGIN_MM + 4.0) * mm
            c.setFillColor(SURFACE_CARD)
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.6)
            c.roundRect(left, box_y, box_w, box_h, 2.0 * mm, fill=1, stroke=1)
            c.setFont(_font(bold=True), 9.2)
            c.setFillColor(ACCENT_NAVY)
            c.drawString(left + 4.0 * mm, box_y + box_h - 6.5 * mm, "สรุปปริมาณงานโครงสร้างและข้อกำหนดก่อสร้าง (Structural Takeoff & Notes)")
            c.setFont(_font(), 8.4)
            c.setFillColor(INK_PRIMARY)
            if takeoff:
                c.drawString(
                    left + 4.0 * mm,
                    box_y + box_h - 13.5 * mm,
                    f"คอนกรีตสุทธิ (Net Concrete): {takeoff.get('total_net_concrete_m3', 0):.3f} ลบ.ม.  |  "
                    f"เหล็กเสริมรวม (Total Rebar): {takeoff.get('total_rebar_kg', 0):.2f} กก.  |  "
                    f"ไม้แบบ (Formwork): {takeoff.get('total_formwork_m2', 0):.2f} ตร.ม.",
                )
            c.drawString(
                left + 4.0 * mm,
                box_y + box_h - 20.5 * mm,
                "1. คอนกรีตโครงสร้าง fc' >= 240 ksc (Cylinder), เหล็กข้ออ้อย SD40 (fy = 4,000 ksc), เหล็กปลอก SR24, ระยะหุ้มคอนกรีตฐานราก >= 75 มม.",
            )
            c.drawString(
                left + 4.0 * mm,
                box_y + box_h - 27.5 * mm,
                "2. ค่ากำลังรับน้ำหนักดินเป็นค่าเบื้องต้น ต้องตรวจสอบด้วยผลเจาะสำรวจดิน (Soil Boring Test) และวิศวกรโยธาผู้มีใบอนุญาตลงนามก่อนก่อสร้าง",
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
    ) -> None:
        page_w, page_h = page_size
        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else source_status)

        # Determine bounding box from footings and columns
        all_x: list[float] = []
        all_y: list[float] = []
        has_foundation_data = len(geo.footings) > 0
        for f in geo.footings:
            half_w = f.width_m / 2.0
            half_l = f.length_m / 2.0
            all_x.extend([f.x_m - half_w, f.x_m + half_w])
            all_y.extend([f.y_m - half_l, f.y_m + half_l])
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

        # Compute Left Zone dimensions first to pick best standard metric scale
        left_zone_est_w_mm = 224.0
        left_zone_est_h_mm = 216.0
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

        left_zone, right_panel = draw_ingetrazo_sheet_frame(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
            project_code=input_data.project_code or "-",
            drawing_title_th="ผังฐานรากและคานคอดิน",
            drawing_title_en="FOUNDATION PLAN",
            scale_text=f"1:{scale}",
            sheet_no=f"C-01 (1/{total_sheets})",
            status_text=status_text,
            short_ref=short_audit_ref(audit_tag),
        )
        draw_left, draw_bottom, draw_w, draw_h = left_zone
        rp_x, rp_y, rp_w, rp_h = right_panel

        # Reserve 22 mm at bottom of Left Zone for IngeTrazo View Title
        view_title_band = 22.0 * mm
        plan_bottom = draw_bottom + view_title_band
        plan_h = draw_h - view_title_band

        paper_w_mm = total_w_m * MM_PER_M / scale
        paper_h_mm = total_h_m * MM_PER_M / scale
        origin_x = draw_left + max(6.0 * mm, (draw_w - paper_w_mm * mm) / 2.0)
        origin_y = plan_bottom + max(6.0 * mm, (plan_h - paper_h_mm * mm) / 2.0)

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            px = origin_x + ((x_m - min_x) / total_w_m) * paper_w_mm * mm
            py = origin_y + ((y_m - min_y) / total_h_m) * paper_h_mm * mm
            return px, py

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
                c.circle(gx, gy2 + 5.5 * mm, 4.2 * mm, fill=1, stroke=1)
                c.setFont(_font(bold=True), 8.2)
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
                c.circle(gx2 + 5.5 * mm, gy, 4.2 * mm, fill=1, stroke=1)
                c.setFont(_font(bold=True), 8.2)
                c.setFillColor(INK_PRIMARY)
                c.drawCentredString(gx2 + 5.5 * mm, gy - 2.4 * mm, grid.axis_label)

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

        # ── Draw footings (centered accurately on column/footing center) ──
        for ft in geo.footings:
            fx, fy = _to_pdf(ft.x_m - ft.width_m / 2.0, ft.y_m - ft.length_m / 2.0)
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

            # Clean non-overlapping label above/below footing (>= 7.5 pt)
            cx = fx + fw_pt / 2.0
            c.setFont(_font(bold=True), 8.2)
            c.setFillColor(ACCENT_NAVY)
            c.drawCentredString(cx, fy + fl_pt + 2.2 * mm, ft.footing_type_code)
            c.setFont(_font(), 7.5)
            c.setFillColor(INK_SECONDARY)
            c.drawCentredString(cx, fy - 3.6 * mm, f"{ft.width_m:.2f}×{ft.length_m:.2f}m")

        # ── Draw columns ──────────────────────────────────────────────────
        for col in geo.columns:
            col_w_pt = col.section_width_m / total_w_m * paper_w_mm * mm
            col_h_pt = col.section_depth_m / total_h_m * paper_h_mm * mm
            cx_pdf, cy_pdf = _to_pdf(
                col.x_m - col.section_width_m / 2.0,
                col.y_m - col.section_depth_m / 2.0,
            )
            c.setFillColor(SLATE_HEADER)
            c.setStrokeColor(INK_PRIMARY)
            c.setLineWidth(0.5)
            c.rect(cx_pdf, cy_pdf, max(col_w_pt, 2.5 * mm), max(col_h_pt, 2.5 * mm), fill=1, stroke=1)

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
            c.setFont(_font(bold=True), 7.8)
            c.drawCentredString(
                0,
                3 * mm,
                f"GB{index} {beam['width_m'] * 1000:.0f}x{beam['depth_m'] * 1000:.0f} mm",
            )
            c.restoreState()

        # IngeTrazo View Title centered under Left Zone plan
        draw_ingetrazo_view_title(
            c,
            draw_left + draw_w / 2.0,
            draw_bottom + 11.0 * mm,
            "ผังฐานรากและคานคอดิน",
            "FOUNDATION PLAN",
            f"1:{scale}",
        )

        # ── Right Info Panel (Above Compact Title Block) ──────────────────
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
        rep_code = "F1"
        rep_b = 1.30
        rep_h = 0.30
        rep_rebar = "DB12@190mm B.W."
        if v2_foundations:
            f0 = v2_foundations[0]
            rep_code = str(f0.get("footing_code") or "F1")
            rep_b = float(f0.get("width_m") or 1.30)
            rep_h = float(f0.get("depth_m") or 0.30)
            rb0 = f0.get("rebar") or {}
            rep_rebar = str(rb0.get("callout") or rb0.get("long_bot") or rep_rebar)
        elif geo.footings:
            f0 = geo.footings[0]
            rep_code = str(f0.footing_type_code or "F1")
            rep_b = float(f0.width_m)
            rep_h = float(f0.depth_m)
        draw_typical_footing_section(
            c,
            rp_x,
            sec_y,
            rp_w,
            sec_h,
            footing_code=rep_code,
            b_m=rep_b,
            h_m=rep_h,
            rebar_text=rep_rebar,
        )

        # 2) Compact Foundation Schedule Table below Typical Section
        next_y = sec_y - 4.0 * mm
        sched_rows: list[list[str]] = []
        notes_list: list[str] = []
        if v2_foundations:
            v2_soil = (civil_v2.get("profile") or {}).get("soil") or {} if isinstance(civil_v2, dict) else {}
            qa_kpa = float(v2_soil.get("allowable_bearing_kpa") or 80.0)
            grouped: dict[tuple[str, float, float, float, str], list[str]] = {}
            for fnd in v2_foundations:
                rb = fnd.get("rebar") or {}
                callout = str(rb.get("callout") or rb.get("long_bot") or "SD40")
                key = (
                    str(fnd.get("foundation_type", "isolated")),
                    float(fnd["width_m"]),
                    float(fnd["length_m"]),
                    float(fnd["depth_m"]),
                    callout,
                )
                grouped.setdefault(key, []).append(str(fnd["footing_code"]))
            for (ftype, fw, fl, fd, callout), codes in list(grouped.items())[:5]:
                code_str = ",".join(codes)
                sched_rows.append([code_str, f"{fw:.2f}×{fl:.2f}×{fd:.2f}", callout])
            notes_list = [
                f"ฐานรากทั้งหมด {len(v2_foundations)} ฐาน บนกริดโครงสร้าง {len(geo.structural_grids)} แนว (Grid alignment)",
                f"กำลังรับน้ำหนักดินเบื้องต้น (Soil bearing) = {qa_kpa:g} kPa (ต้องเจาะสำรวจดินจริง)",
                "ดูตารางฐานรากฉบับเต็มพร้อมแรงปฏิกิริยา P_svc / P_u ในแผ่นที่ 2 (C-02)",
            ]
        elif has_foundation_data:
            pad_groups: dict[tuple[float, float, float], list[str]] = {}
            for ft in geo.footings:
                k = (round(float(ft.width_m), 3), round(float(ft.length_m), 3), round(float(ft.depth_m), 3))
                pad_groups.setdefault(k, []).append(str(ft.footing_type_code))
            for (fw, fl, fd), codes in list(pad_groups.items())[:5]:
                sched_rows.append([",".join(codes), f"{fw:.2f}×{fl:.2f}×{fd:.2f}", "รอคำนวณเหล็กเสริม"])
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

        next_y = draw_right_panel_table(
            c,
            rp_x,
            next_y,
            rp_w,
            section_title="ตารางสรุปฐานราก (Foundation Schedule)",
            headers=["รหัส (ID)", "ขนาด ก×ย×ส (ม.)", "เหล็กเสริม (Rebar)"],
            rows=sched_rows,
            col_ratios=[0.26, 0.34, 0.40],
            font_size=7.8,
            row_height=13.5,
        )
        draw_right_panel_notes(
            c,
            rp_x,
            next_y,
            rp_w,
            section_title="ข้อกำหนดโครงสร้างฐานราก (Structural Notes)",
            notes=notes_list,
            font_size=7.8,
            line_height=11.0,
            min_y=rp_y + 4.0,
        )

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
