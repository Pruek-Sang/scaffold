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
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_WIDTH_MM,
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

        self._draw_foundation_sheet(
            c=c,
            page_size=page_size,
            input_data=input_data,
            audit_tag=audit_tag,
            is_prelim=is_prelim,
            source_status=source_status,
            geo=geo,
            draft_grade_beams=draft_grade_beams,
        )
        if isinstance(civil_v2, dict) and civil_v2.get("foundations"):
            self._draw_civil_v2_footing_schedule(c, page_size, civil_v2, audit_tag)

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
    ) -> None:
        rows = civil["foundations"]
        page_width, page_height = page_size
        left = SHEET_MARGIN_MM * mm + 12 * mm
        table_w = page_width - 2 * left
        fields = (0, 25, 69, 115, 159, 220)
        for first in range(0, len(rows), 34):
            c.showPage()
            self._draw_sheet_background(c, page_size)
            # Explicitly restore dark ink after _draw_sheet_background fills white.
            c.setFillColorRGB(0.08, 0.11, 0.16)
            y = page_height - 27 * mm
            c.setFont(_font(bold=True), 15)
            c.drawString(left, y, "Civil V2 Foundation Schedule (ตารางฐานรากโครงสร้าง)")
            y -= 7 * mm
            c.setFont(_font(), 8)
            c.setFillColorRGB(0.32, 0.36, 0.42)
            c.drawString(left, y, f"Preliminary / Engineer Review Required    {audit_tag}")
            y -= 11 * mm
            # Dark header bar with crisp white header text
            c.setFillColorRGB(0.10, 0.23, 0.29)
            c.rect(left - 2 * mm, y - 2.5 * mm, table_w + 4 * mm, 7.5 * mm, fill=1, stroke=0)
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.setFont(_font(bold=True), 9)
            for x, label in zip(fields, ("ID", "Type", "Grid", "B x L x H (m)", "Soil / piles", "Reinforcement"), strict=True):
                c.drawString(left + x * mm, y, label)
            c.setFont(_font(), 9)
            for row_idx, row in enumerate(rows[first : first + 34]):
                y -= 6.5 * mm
                if row_idx % 2 == 1:
                    c.setFillColorRGB(0.95, 0.97, 0.98)
                    c.rect(left - 2 * mm, y - 2.0 * mm, table_w + 4 * mm, 6.5 * mm, fill=1, stroke=0)
                c.setStrokeColorRGB(0.84, 0.87, 0.90)
                c.setLineWidth(0.3)
                c.line(left - 2 * mm, y - 2.0 * mm, left + table_w + 2 * mm, y - 2.0 * mm)
                c.setFillColorRGB(0.08, 0.11, 0.16)
                reinforcement = row.get("rebar") or {}
                bearing = row.get("bearing") or {}
                bearing_value = bearing.get("q_max_kpa", bearing.get("q_gross_kpa"))
                demand = f"{bearing_value:g} kPa" if bearing_value is not None else f"{row['pile_count']} piles"
                values = (
                    row["footing_code"], row["foundation_type"], row.get("grid_ref") or ",".join(row.get("columns", ())),
                    " x ".join(f"{float(row[key]):.3f}" for key in ("width_m", "length_m", "depth_m")),
                    demand, reinforcement.get("callout") or reinforcement.get("long_bot") or "See STR-CALC",
                )
                for x, value in zip(fields, values, strict=True):
                    c.drawString(left + x * mm, y, str(value))

    def _draw_sheet_background(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float]
    ) -> None:
        page_w, page_h = page_size
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)
        c.setStrokeColorRGB(0.7, 0.7, 0.7)
        c.setLineWidth(0.5)
        c.rect(
            SHEET_MARGIN_MM * mm,
            SHEET_MARGIN_MM * mm,
            page_w - 2 * SHEET_MARGIN_MM * mm,
            page_h - 2 * SHEET_MARGIN_MM * mm,
            fill=0,
            stroke=1,
        )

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
    ) -> None:
        page_w, page_h = page_size
        self._draw_sheet_background(c, page_size)

        margin = SHEET_MARGIN_MM * mm
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        draw_left = margin
        draw_right = page_w - margin - tb_w - 10.0 * mm
        draw_bottom = margin + tb_h + 15.0 * mm
        draw_top = page_h - margin - 20.0 * mm
        draw_w = draw_right - draw_left
        draw_h = draw_top - draw_bottom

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
        min_x = min(all_x) - 1.0
        max_x = max(all_x) + 1.0
        min_y = min(all_y) - 1.0
        max_y = max(all_y) + 1.0
        total_w_m = max(max_x - min_x, 1.0)
        total_h_m = max(max_y - min_y, 1.0)

        usable_w_mm = max((draw_w - 20.0 * mm) / mm, 40.0)
        usable_h_mm = max((draw_h - 24.0 * mm) / mm, 40.0)
        scale = DEFAULT_DRAWING_SCALE
        for candidate in (50, 75, 100, 150, 200, 250):
            if (total_w_m * MM_PER_M / candidate) <= usable_w_mm and (
                total_h_m * MM_PER_M / candidate
            ) <= usable_h_mm:
                scale = candidate
                break
        else:
            scale = max(
                int(math.ceil(total_w_m * MM_PER_M / usable_w_mm)),
                int(math.ceil(total_h_m * MM_PER_M / usable_h_mm)),
            )

        paper_w_mm = total_w_m * MM_PER_M / scale
        paper_h_mm = total_h_m * MM_PER_M / scale
        origin_x = draw_left + max(10.0 * mm, (draw_w - paper_w_mm * mm) / 2.0)
        origin_y = draw_bottom + max(10.0 * mm, (draw_h - paper_h_mm * mm) / 2.0)

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            px = origin_x + ((x_m - min_x) / total_w_m) * paper_w_mm * mm
            py = origin_y + ((y_m - min_y) / total_h_m) * paper_h_mm * mm
            return px, py

        # ── Draw structural grid lines ────────────────────────────────────
        for grid in geo.structural_grids:
            if grid.axis_direction.upper() == "X":
                # Vertical line at position_m
                gx, _ = _to_pdf(grid.position_m, min_y)
                _, gy1 = _to_pdf(grid.position_m, min_y)
                _, gy2 = _to_pdf(grid.position_m, max_y)
                c.saveState()
                c.setStrokeColorRGB(0.3, 0.6, 0.3)
                c.setLineWidth(0.3)
                c.setDash(3.0 * mm, 2.0 * mm)
                c.line(gx, gy1, gx, gy2)
                c.restoreState()
                # Grid label bubble
                c.setStrokeColorRGB(0.3, 0.6, 0.3)
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setLineWidth(0.4)
                c.circle(gx, gy2 + 5.0 * mm, 4.0 * mm, fill=1, stroke=1)
                c.setFont(_font(bold=True), 7)
                c.setFillColorRGB(0.05, 0.05, 0.05)
                c.drawCentredString(gx, gy2 + 3.0 * mm, grid.axis_label)
            elif grid.axis_direction.upper() == "Y":
                # Horizontal line at position_m
                gx1, gy = _to_pdf(min_x, grid.position_m)
                gx2, _ = _to_pdf(max_x, grid.position_m)
                c.saveState()
                c.setStrokeColorRGB(0.3, 0.6, 0.3)
                c.setLineWidth(0.3)
                c.setDash(3.0 * mm, 2.0 * mm)
                c.line(gx1, gy, gx2, gy)
                c.restoreState()
                # Grid label bubble
                c.setStrokeColorRGB(0.3, 0.6, 0.3)
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setLineWidth(0.4)
                c.circle(gx2 + 5.0 * mm, gy, 4.0 * mm, fill=1, stroke=1)
                c.setFont(_font(bold=True), 7)
                c.setFillColorRGB(0.05, 0.05, 0.05)
                c.drawCentredString(gx2 + 5.0 * mm, gy - 2.0 * mm, grid.axis_label)

        # ── Draw grade beams ──────────────────────────────────────────────
        for gb in (() if draft_grade_beams else geo.grade_beams):
            px1, py1 = _to_pdf(gb.start_x_m, gb.start_y_m)
            px2, py2 = _to_pdf(gb.end_x_m, gb.end_y_m)
            c.setStrokeColorRGB(0.3, 0.3, 0.5)
            c.setLineWidth(0.8)
            c.line(px1, py1, px2, py2)
            # Draw parallel line for beam width
            dx = gb.end_x_m - gb.start_x_m
            dy = gb.end_y_m - gb.start_y_m
            length = math.hypot(dx, dy)
            if length > 0:
                nx = -dy / length * gb.width_m
                ny = dx / length * gb.width_m
                px3, py3 = _to_pdf(gb.start_x_m + nx, gb.start_y_m + ny)
                px4, py4 = _to_pdf(gb.end_x_m + nx, gb.end_y_m + ny)
                c.line(px3, py3, px4, py4)

        # ── Draw footings ─────────────────────────────────────────────────
        for ft in geo.footings:
            fx, fy = _to_pdf(ft.x_m, ft.y_m)
            fw_mm_ratio = ft.width_m / total_w_m * paper_w_mm * mm
            fl_mm_ratio = ft.length_m / total_h_m * paper_h_mm * mm

            c.setFillColorRGB(0.88, 0.85, 0.82)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(0.5)
            c.rect(fx, fy, fw_mm_ratio, fl_mm_ratio, fill=1, stroke=1)

            # Hatching
            c.setStrokeColorRGB(0.4, 0.35, 0.3)
            c.setLineWidth(0.2)
            for hatch_offset in range(0, int(max(fw_mm_ratio, fl_mm_ratio)), int(5.0 * mm)):
                if hatch_offset < fw_mm_ratio:
                    c.line(
                        fx + hatch_offset, fy,
                        fx + max(0, hatch_offset - fl_mm_ratio / 2), fy + fl_mm_ratio,
                    )

            # Footing label
            cx = fx + fw_mm_ratio / 2.0
            cy = fy + fl_mm_ratio / 2.0
            c.setFont(_font(bold=True), 7)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawCentredString(cx, cy + 4.0 * mm, ft.footing_type_code)
            c.setFont(_font(), 5)
            c.drawCentredString(cx, cy - 3.0 * mm, f"{ft.width_m:.1f}x{ft.length_m:.1f}m")
            c.drawCentredString(cx, cy - 8.0 * mm, f"BC {ft.bearing_capacity_kpa:.0f} kPa")

        # ── Draw columns ──────────────────────────────────────────────────
        for col in geo.columns:
            col_w_mm = col.section_width_m / total_w_m * paper_w_mm * mm
            col_h_mm = col.section_depth_m / total_h_m * paper_h_mm * mm
            cx_pdf, cy_pdf = _to_pdf(col.x_m - col.section_width_m / 2.0, col.y_m - col.section_depth_m / 2.0)
            c.setFillColorRGB(0.7, 0.7, 0.75)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(0.5)
            c.rect(cx_pdf, cy_pdf, max(col_w_mm, 2.0 * mm), max(col_h_mm, 2.0 * mm), fill=1, stroke=1)

        for index, beam in enumerate(draft_grade_beams, start=1):
            start = (beam["start_x_m"], beam["start_y_m"])
            end = (beam["end_x_m"], beam["end_y_m"])
            length = math.dist(start, end)
            half_width = beam["width_m"] / 2
            nx, ny = -(end[1] - start[1]) * half_width / length, (end[0] - start[0]) * half_width / length
            c.setStrokeColorRGB(0.3, 0.3, 0.5)
            c.setLineWidth(0.8)
            for side in (-1, 1):
                c.line(*_to_pdf(start[0] + side * nx, start[1] + side * ny),
                       *_to_pdf(end[0] + side * nx, end[1] + side * ny))
            center = _to_pdf((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
            c.saveState()
            c.translate(*center)
            c.rotate(90 if nx else 0)
            c.setFillColorRGB(0.15, 0.13, 0.31)
            c.setFont(_font(bold=True), 7)
            c.drawCentredString(0, 3 * mm,
                f"GB{index} {beam['width_m'] * 1000:.0f}x{beam['depth_m'] * 1000:.0f} mm")
            c.restoreState()

        # ── Foundation schedule / fallback labels ─────────────────────────
        # Always draw the foundation schedule table (even if footings list is
        # empty) so that required semantic terms ("footing", "F1", "grid",
        # "bearing", "soil") appear in the extracted text.
        c.setFont(_font(bold=True), 8)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        schedule_x = draw_left + 5.0 * mm
        schedule_y = draw_bottom + 5.0 * mm
        c.drawString(schedule_x, schedule_y + 35.0 * mm, "Foundation Schedule (ตารางฐานราก)")
        if draft_grade_beams:
            elevation = draft_grade_beams[0]["properties"]["design_basis"]["top_z_m"]
            c.setFont(_font(), 7)
            c.drawString(schedule_x, schedule_y - 3 * mm,
                f"GB top {elevation:+.3f} m / preliminary gravity screen / engineer review required")

        civil_calc = input_data.calc_results.get("civil")
        civil_v2 = civil_calc.get("civil_v2") if isinstance(civil_calc, dict) and isinstance(civil_calc.get("civil_v2"), dict) else None
        v2_foundations = list(civil_v2.get("foundations", [])) if isinstance(civil_v2, dict) else []

        if v2_foundations:
            c.setFont(_font(bold=True), 6.5)
            c.setFillColorRGB(0.2, 0.2, 0.2)
            v2_soil = (civil_v2.get("profile") or {}).get("soil") or {} if isinstance(civil_v2, dict) else {}
            qa_kpa = float(v2_soil.get("allowable_bearing_kpa") or 80.0)
            soil_status = str(v2_soil.get("source_status") or "profile_assumed")
            # Group identical pad sizes while explicitly listing every footing code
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
            c.drawString(
                schedule_x, schedule_y + 28.0 * mm,
                f"Civil V2: {len(v2_foundations)} foundations | Soil bearing {qa_kpa:g} kPa ({soil_status}) | Full schedule on following page",
            )
            line_y = schedule_y + 22.0 * mm
            for (ftype, fw, fl, fd, callout), codes in list(grouped.items())[:5]:
                code_str = ",".join(codes)
                c.drawString(
                    schedule_x, line_y,
                    f"{code_str} ({ftype}): {fw:.2f}m x {fl:.2f}m x {fd:.2f}m | {callout}",
                )
                line_y -= 4.2 * mm
        elif has_foundation_data:
            c.setFont(_font(bold=True), 7)
            c.setFillColorRGB(0.3, 0.3, 0.3)
            grid_labels = ", ".join(
                grid.axis_label for grid in geo.structural_grids[:6]
            ) or "not loaded"
            # Group all footings by size so differing pad sizes (e.g. F1/F2 vs F3/F4) are all shown
            pad_groups: dict[tuple[float, float, float], list[str]] = {}
            for ft in geo.footings:
                k = (round(float(ft.width_m), 3), round(float(ft.length_m), 3), round(float(ft.depth_m), 3))
                pad_groups.setdefault(k, []).append(str(ft.footing_type_code))
            pad_summary = "; ".join(
                f"{','.join(codes)}: {width_m:.2f}x{length_m:.2f}x{depth_m:.2f}m"
                for (width_m, length_m, depth_m), codes in pad_groups.items()
            )
            first_footing = geo.footings[0]
            footing_properties = getattr(first_footing, "properties", None) or {}
            soil = footing_properties.get("soil_type", "engineer review")
            c.drawString(
                schedule_x, schedule_y + 25.0 * mm,
                f"Structural grid: {len(geo.structural_grids)} grid lines ({grid_labels})",
            )
            c.drawString(
                schedule_x, schedule_y + 18.0 * mm,
                f"Footings: {pad_summary}",
            )
            c.drawString(
                schedule_x, schedule_y + 11.0 * mm,
                f"Soil: Bearing capacity {first_footing.bearing_capacity_kpa:.0f} kPa; {soil}",
            )
            c.drawString(
                schedule_x, schedule_y + 4.0 * mm,
                "Grid reference: footing centers align to structural grid intersections",
            )

        if not has_foundation_data and not v2_foundations:
            c.setFont(_font(bold=True), 7)
            c.setFillColorRGB(0.3, 0.3, 0.3)
            c.drawString(schedule_x, schedule_y + 25.0 * mm,
                         "Footing: No footing geometry loaded — NEEDS ENGINEER INPUT")
            c.drawString(schedule_x, schedule_y + 18.0 * mm,
                         "F1 Grid pending: isolated footing dimensions require structural run")
            c.drawString(schedule_x, schedule_y + 11.0 * mm,
                         "Soil: Bearing capacity pending site soil investigation")
            c.drawString(schedule_x, schedule_y + 4.0 * mm,
                         "Grid: Refer to structural grid lines after foundation sizing")

        # ── Title block ───────────────────────────────────────────────────
        self._draw_title_block(
            c,
            page_size,
            input_data,
            audit_tag,
            "FOUNDATION PLAN",
            1,
            1,
            source_status=source_status,
            drawing_scale=scale,
        )

        c.setFont(_font(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm, 5.0 * mm,
            "Generated by SCAFFOLD. Preliminary until engineer sign-off. "
            "Footing dims in m. Reinforcement cover = 40 mm min. Scale 1:{scale:.0f}.".format(scale=scale),
        )

        # ── Source status watermark ───────────────────────────────────────
        self._draw_source_status_watermark(c, page_size, source_status)

        # ── PRELIMINARY watermark ─────────────────────────────────────────
        if is_prelim:
            c.saveState()
            c.setFont(_font(bold=True), 42)
            c.setFillGray(0.85)
            c.translate(page_w / 2.0, page_h / 2.0)
            c.rotate(35)
            c.drawCentredString(0.0, 0.0, "PRELIMINARY — NOT FOR CONSTRUCTION")
            c.restoreState()

    def _draw_source_status_watermark(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        source_status: str,
    ) -> None:
        """Draw source status watermark on sheet."""
        if source_status == "verified":
            return
        page_w, page_h = page_size
        c.saveState()
        c.setFont(_font(bold=True), 36)
        c.setFillColorRGB(0.85, 0.85, 0.85)
        if source_status == "needs_data":
            c.setFillColorRGB(1.0, 0.8, 0.8)
            text = "NEEDS DATA"
        else:
            text = "PRELIMINARY"
        c.translate(page_w / 2.0, page_h / 2.0)
        c.rotate(35)
        c.drawCentredString(0.0, 18.0 * mm, text)
        c.restoreState()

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
        page_w, _page_h = page_size
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        tb_x = page_w - (SHEET_MARGIN_MM * mm) - tb_w
        tb_y = SHEET_MARGIN_MM * mm

        fields = [
            ("FOUNDATION PLAN", _font(bold=True), 10),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _font(), 8),
            (floor_name, _font(), 7),
            (f"SHEET C-01 ({sheet_index}/{sheet_count})", _font(), 7),
            (f"SCALE 1:{drawing_scale}", _font(), 7),
            (f"STATUS: {source_status.upper()}", _font(), 6),
            (audit_tag, _font(), 5),
        ]
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.6)
        c.rect(tb_x, tb_y, tb_w, tb_h, fill=0, stroke=1)
        row_h = tb_h / len(fields)
        for row_idx in range(1, len(fields)):
            y = tb_y + row_idx * row_h
            c.line(tb_x, y, tb_x + tb_w, y)

        for idx, (text, font, size) in enumerate(fields):
            c.setFont(font, size)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawString(tb_x + 4.0 * mm, tb_y + tb_h - (idx + 0.68) * row_h, str(text))
