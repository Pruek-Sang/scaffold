"""PDF Receptacle Plan Generator (E4) — outlet placement plan with circuit homeruns."""

from __future__ import annotations

import io
import logging
import math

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
    safe_float,
)
from app.services.generators.geometry_loader import (
    GeometryData,
    WallSegment,
    load_geometry,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf

logger = logging.getLogger("scaffold.generators.receptacle_plan_pdf")

MM_PER_M = 1000.0


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


def _wall_length_m(w: WallSegment) -> float:
    """Compute wall segment length in meters."""
    dx = w.end_x_m - w.start_x_m
    dy = w.end_y_m - w.start_y_m
    return math.sqrt(dx * dx + dy * dy)


def _compute_outlets_for_room(
    wall_segments: list[WallSegment],
    room_type: str,
    room_area: float,
) -> int:
    """Compute number of outlets for a room based on type and area."""
    # Compute total wall length for this room
    total_wall_m = sum(_wall_length_m(w) for w in wall_segments)

    if room_type in ("kitchen",):
        # Kitchen: 1 outlet per 1.5m of wall
        return max(4, int(total_wall_m / 1.5 + 0.5))
    elif room_type in ("bathroom", "toilet", "restroom"):
        # Bathroom: 1 outlet, GFCI
        return 1
    else:
        # Living, bedroom, dining, etc: 1 per 3m, minimum 2
        return max(2, int(total_wall_m / 3.0 + 0.5))


class ReceptaclePlanGenerator(BaseGenerator):
    """Generate A3 landscape PDF showing receptacle/outlet placement plan."""

    def document_code(self) -> str:
        return "E4"

    def document_name(self) -> str:
        return "Receptacle Plan (แปลนเต้ารับ)"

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
        c.setTitle(f"Receptacle Plan - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)
        source_status = self._compute_source_status({
            "rooms": len(input_data.rooms) > 0,
            "walls": len(geo.walls) > 0,
        }, geo=geo)

        has_data = len(input_data.rooms) > 0
        if not has_data:
            self._draw_empty_sheet(
                c, page_size, input_data, audit_tag, is_prelim, source_status,
            )
        else:
            self._draw_receptacle_sheet(
                c=c,
                page_size=page_size,
                input_data=input_data,
                audit_tag=audit_tag,
                is_prelim=is_prelim,
                source_status=source_status,
                geo=geo,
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
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "source_status": source_status,
            },
        )

    def _draw_empty_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool = False,
        source_status: str = "needs_data",
    ) -> None:
        page_w, page_h = page_size
        self._draw_sheet_background(c, page_size)
        c.setFont(_font(), 14)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawCentredString(page_w / 2.0, page_h / 2.0, "No receptacle plan data available")
        c.setFont(_font(), 7)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(
            SHEET_MARGIN_MM * mm, 12.0 * mm,
            "Units: dimensions in mm.",
        )
        self._draw_title_block(
            c, page_size, input_data, audit_tag, "NO DATA",
            1, 1, source_status=source_status,
        )
        self._draw_source_status_watermark(c, page_size, source_status)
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
            fill=0, stroke=1,
        )

    def _draw_receptacle_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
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

        # Determine plan extents from walls
        all_x: list[float] = []
        all_y: list[float] = []
        for w in geo.walls:
            all_x.extend([w.start_x_m, w.end_x_m])
            all_y.extend([w.start_y_m, w.end_y_m])
        if not all_x:
            self._draw_empty_sheet(c, page_size, input_data, audit_tag, is_prelim, source_status)
            return

        min_x = min(all_x)
        max_x = max(all_x)
        min_y = min(all_y)
        max_y = max(all_y)
        extent_x = max(max_x - min_x, 5.0)
        extent_y = max(max_y - min_y, 5.0)

        origin_x = draw_left + 20.0 * mm
        origin_y = draw_bottom + 20.0 * mm
        plan_scale = min(
            (draw_w - 40.0 * mm) / extent_x,
            (draw_h - 40.0 * mm) / extent_y,
        )

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            px = origin_x + (x_m - min_x) * plan_scale
            py = origin_y + (y_m - min_y) * plan_scale
            return px, py

        # Draw walls
        for w in geo.walls:
            px1, py1 = _to_pdf(w.start_x_m, w.start_y_m)
            px2, py2 = _to_pdf(w.end_x_m, w.end_y_m)
            c.setStrokeColorRGB(0.2, 0.2, 0.2)
            c.setLineWidth(0.4)
            c.line(px1, py1, px2, py2)

        # Group walls by room to compute outlets
        # Partition rooms by boundaries: we use rooms from input_data
        # Build a simple outlet plan per room
        outlet_counter = 0

        # Get the electrical panel location from calc_results or spec
        panel_x = 0.0
        panel_y = 0.0
        elec_data = input_data.calc_results.get("electrical", {})
        if isinstance(elec_data, dict):
            panel = elec_data.get("panel_location", {})
            if isinstance(panel, dict):
                panel_x = safe_float(panel.get("x_m", 0.0), 0.0)
                panel_y = safe_float(panel.get("y_m", 0.0), 0.0)
        elif input_data.spec_json:
            elec_spec = input_data.spec_json.get("electrical", {})
            if isinstance(elec_spec, dict):
                panel = elec_spec.get("panel_location", {})
                if isinstance(panel, dict):
                    panel_x = safe_float(panel.get("x_m", 0.0), 0.0)
                    panel_y = safe_float(panel.get("y_m", 0.0), 0.0)

        # Draw panel location
        ppx, ppy = _to_pdf(panel_x, panel_y)
        c.setFillColorRGB(0.8, 0.3, 0.1)
        c.setStrokeColorRGB(0.3, 0.1, 0.05)
        c.setLineWidth(0.5)
        c.rect(ppx - 4.0 * mm, ppy - 3.0 * mm, 8.0 * mm, 6.0 * mm, fill=1, stroke=1)
        c.setFont(_font(bold=True), 6)
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.drawCentredString(ppx, ppy - 1.5 * mm, "Panel")

        # Process each room
        for rm in input_data.rooms:
            room_type = str(rm.get("type", rm.get("room_type", "living"))).lower()
            room_name = rm.get("name", "Room")
            room_area = safe_float(rm.get("area_m2", 24.0), 24.0)
            is_wet_room = room_type in ("bathroom", "toilet", "restroom", "kitchen")

            # Find walls that belong to this room (approximate: walls near room center)
            # Use wall segments that have matching room_id
            room_walls = [w for w in geo.walls if getattr(w, "room_id", "") == rm.get("id", "")]

            outlet_count = _compute_outlets_for_room(
                room_walls or geo.walls, room_type, room_area,
            )

            # Place outlets along walls
            if room_walls:
                for w_idx, w in enumerate(room_walls):
                    num_outlets_on_wall = max(1, outlet_count // max(len(room_walls), 1))
                    for j in range(num_outlets_on_wall):
                        if outlet_counter >= 50:
                            break
                        outlet_counter += 1
                        t = (j + 1) / (num_outlets_on_wall + 1)
                        ox_m = w.start_x_m + t * (w.end_x_m - w.start_x_m)
                        oy_m = w.start_y_m + t * (w.end_y_m - w.start_y_m)
                        # Offset slightly from wall
                        ox_m += 0.2
                        opx, opy = _to_pdf(ox_m, oy_m)

                        # Draw outlet circle with R label
                        c.setFillColorRGB(1.0, 0.9, 0.4)
                        c.setStrokeColorRGB(0.3, 0.3, 0.1)
                        c.setLineWidth(0.4)
                        c.circle(opx, opy, 2.5 * mm, fill=1, stroke=1)
                        c.setFont(_font(), 5)
                        c.setFillColorRGB(0.1, 0.1, 0.1)
                        c.drawCentredString(opx, opy - 1.5 * mm, f"R{outlet_counter}")
                        if is_wet_room:
                            c.setFont(_font(bold=True), 4)
                            c.drawCentredString(opx, opy - 4.5 * mm, "GFCI")

                        # Draw homerun line from outlet to panel
                        c.setStrokeColorRGB(0.6, 0.3, 0.1)
                        c.setLineWidth(0.2)
                        c.setDash(3, 2)  # dashed
                        c.line(opx, opy, ppx, ppy)
                        c.setDash()  # solid

            # Label room with name and outlet count
            cx = (min_x + max_x) / 2.0
            cy = (min_y + max_y) / 2.0
            cpx, cpy = _to_pdf(cx, cy)
            c.setFont(_font(bold=True), 8)
            c.setFillColorRGB(0.1, 0.1, 0.3)
            c.drawCentredString(cpx, cpy + 6.0 * mm, room_name)
            c.setFont(_font(), 6)
            c.setFillColorRGB(0.4, 0.4, 0.4)
            c.drawCentredString(cpx, cpy - 2.0 * mm, f"{outlet_count} outlets")

        # Legend
        legend_x = draw_left + 5.0 * mm
        legend_y = draw_bottom + 5.0 * mm
        c.setFont(_font(bold=True), 7)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(legend_x, legend_y, "R = Receptacle (Outlet)   --- = Circuit Homerun")
        c.drawString(legend_x, legend_y - 3.0 * mm, "Panel = Electrical Distribution Panel")
        c.drawString(legend_x, legend_y - 6.0 * mm, "GFCI = Wet-area protected receptacle")
        c.drawString(
            legend_x,
            legend_y - 9.0 * mm,
            "Units: room dimensions in m; receptacle mounting heights and conduit sizes in mm",
        )
        c.drawString(
            legend_x,
            legend_y - 12.0 * mm,
            "Typical mounting: dry area 300 mm AFFL; wet-area GFCI 1200 mm AFFL; conduit 20 mm PVC",
        )

        # Title block
        self._draw_title_block(
            c, page_size, input_data, audit_tag,
            "RECEPTACLE PLAN", 1, 1,
            source_status=source_status,
        )

        # Info text
        c.setFont(_font(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm, 5.0 * mm,
            f"Generated by SCAFFOLD. Preliminary until engineer sign-off. "
            f"Scale: 1:{DEFAULT_DRAWING_SCALE}. Outlet spacing per NEC (วสท.).",
        )

        # Watermarks
        self._draw_source_status_watermark(c, page_size, source_status)
        if is_prelim:
            c.saveState()
            c.setFont(_font(bold=True), 42)
            c.setFillGray(0.85)
            c.translate(page_w / 2.0, page_h / 2.0)
            c.rotate(35)
            c.drawCentredString(0.0, 0.0, "PRELIMINARY — NOT FOR CONSTRUCTION")
            c.restoreState()

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        view_name: str,
        sheet_index: int,
        sheet_count: int,
        source_status: str = "verified",
    ) -> None:
        page_w, _page_h = page_size
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        tb_x = page_w - (SHEET_MARGIN_MM * mm) - tb_w
        tb_y = SHEET_MARGIN_MM * mm

        fields = [
            ("RECEPTACLE PLAN (E4)", _font(bold=True), 10),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _font(), 8),
            (view_name, _font(), 7),
            (f"SHEET E-04 ({sheet_index}/{sheet_count})", _font(), 7),
            (f"SCALE 1:{DEFAULT_DRAWING_SCALE}", _font(), 7),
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
