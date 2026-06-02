"""PDF Lighting RCP Generator (E3) — reflected ceiling plan with fixtures and grid."""

from __future__ import annotations

import io
import logging
import math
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
    GeometryData,
    RoomBoundary,
    load_geometry,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

logger = logging.getLogger("scaffold.generators.lighting_rcp_pdf")

MM_PER_M = 1000.0
FIXTURE_SPACING_M2 = 4.0  # default m² per fixture
CEILING_GRID_SPACING_M = 0.6  # 600mm grid


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


def _group_vertices_by_room(
    vertices: list[RoomBoundary],
) -> dict[str, list[RoomBoundary]]:
    """Group boundary vertices by room_id."""
    groups: dict[str, list[RoomBoundary]] = {}
    for v in vertices:
        rid = getattr(v, "room_id", "default")
        if rid not in groups:
            groups[rid] = []
        groups[rid].append(v)
    # Sort each group by vertex_order
    for rid in groups:
        groups[rid].sort(key=lambda x: x.vertex_order)
    return groups


class LightingRCPGenerator(BaseGenerator):
    """Generate A3 landscape PDF showing reflected ceiling plan with lighting fixtures."""

    def document_code(self) -> str:
        return "E3"

    def document_name(self) -> str:
        return "Lighting RCP (Reflected Ceiling Plan)"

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
        c.setTitle(f"Lighting RCP - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)
        source_status = self._compute_source_status({
            "rooms": len(input_data.rooms) > 0,
            "room_boundary_vertices": len(geo.room_boundary_vertices) > 0,
        }, geo=geo)

        has_data = len(geo.room_boundary_vertices) > 0
        if not has_data:
            self._draw_empty_sheet(
                c, page_size, input_data, audit_tag, is_prelim, source_status,
            )
        else:
            self._draw_rcp_sheet(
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
        content = buf.getvalue()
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
        c.drawCentredString(page_w / 2.0, page_h / 2.0, "No RCP data available")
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
        c.drawCentredString(0.0, 0.0, text)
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

    def _draw_rcp_sheet(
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

        # Determine plan extents from room boundary vertices
        all_x = [v.x_m for v in geo.room_boundary_vertices]
        all_y = [v.y_m for v in geo.room_boundary_vertices]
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

        # Group room boundary vertices by room_id
        room_verts: dict[str, list[RoomBoundary]] = {}
        for v in geo.room_boundary_vertices:
            rid = getattr(v, "room_id", "default")
            if rid not in room_verts:
                room_verts[rid] = []
            room_verts[rid].append(v)

        for rid in room_verts:
            room_verts[rid].sort(key=lambda x: x.vertex_order)

        # Build a room lookup by id
        room_by_id: dict[str, dict[str, Any]] = {}
        for rm in input_data.rooms:
            rid_str = str(rm.get("id", ""))
            if rid_str:
                room_by_id[rid_str] = rm

        # Draw room outlines, fixtures, ceiling grid for each room
        fixture_counter = 0
        for rid, verts in room_verts.items():
            if len(verts) < 3:
                continue

            # Draw room outline
            c.setStrokeColorRGB(0.2, 0.2, 0.2)
            c.setLineWidth(0.4)
            p = c.beginPath()
            px0, py0 = _to_pdf(verts[0].x_m, verts[0].y_m)
            p.moveTo(px0, py0)
            for v in verts[1:]:
                px, py = _to_pdf(v.x_m, v.y_m)
                p.lineTo(px, py)
            p.close()
            c.drawPath(p, fill=0, stroke=1)

            # Compute room area from boundary vertices
            room_area = self._polygon_area([(v.x_m, v.y_m) for v in verts])

            # Determine room name from input_data.rooms by matching room_id
            rm_match = room_by_id.get(str(rid))
            room_name = str(rm_match.get("name", f"Room-{rid[:8]}")) if rm_match else (f"Room-{rid[:8]}" if len(rid) > 8 else rid)

            # Label room
            cx = sum(v.x_m for v in verts) / len(verts)
            cy = sum(v.y_m for v in verts) / len(verts)
            cpx, cpy = _to_pdf(cx, cy)
            c.setFont(_font(bold=True), 8)
            c.setFillColorRGB(0.1, 0.1, 0.3)
            c.drawCentredString(cpx, cpy + 6.0 * mm, room_name)

            # Place lighting fixtures based on room area
            fixture_count = max(1, int(room_area / FIXTURE_SPACING_M2))
            for i in range(fixture_count):
                fixture_counter += 1
                # Distribute fixtures evenly within the room
                offset_x = (i + 1) * (extent_x / (fixture_count + 1))
                offset_y = extent_y / 3.0
                fx_m = min_x + offset_x
                fy_m = min_y + offset_y + (i % 3) * 0.5
                # Clamp to room bounds (approximate)
                fx_m = max(min_x, min(fx_m, max_x))
                fy_m = max(min_y, min(fy_m, max_y))
                fpx, fpy = _to_pdf(fx_m, fy_m)

                # Draw fixture as circle with label
                c.setFillColorRGB(0.95, 0.85, 0.2)
                c.setStrokeColorRGB(0.3, 0.3, 0.1)
                c.setLineWidth(0.4)
                c.circle(fpx, fpy, 3.0 * mm, fill=1, stroke=1)
                c.setFont(_font(), 5)
                c.setFillColorRGB(0.1, 0.1, 0.1)
                c.drawCentredString(fpx, fpy - 1.5 * mm, f"F{fixture_counter}")

            # Draw ceiling grid (dashed lines at 600mm spacing)
            c.setStrokeColorRGB(0.75, 0.75, 0.75)
            c.setLineWidth(0.15)
            c.setDash(2, 2)  # dashed
            # Grid lines in X direction
            x_start = math.floor(min_x / CEILING_GRID_SPACING_M) * CEILING_GRID_SPACING_M
            x_pos = x_start
            while x_pos <= max_x:
                if x_pos >= min_x:
                    gx1, gy1 = _to_pdf(x_pos, min_y)
                    gx2, gy2 = _to_pdf(x_pos, max_y)
                    c.line(gx1, gy1, gx2, gy2)
                x_pos += CEILING_GRID_SPACING_M
            # Grid lines in Y direction
            y_start = math.floor(min_y / CEILING_GRID_SPACING_M) * CEILING_GRID_SPACING_M
            y_pos = y_start
            while y_pos <= max_y:
                if y_pos >= min_y:
                    gx1, gy1 = _to_pdf(min_x, y_pos)
                    gx2, gy2 = _to_pdf(max_x, y_pos)
                    c.line(gx1, gy1, gx2, gy2)
                y_pos += CEILING_GRID_SPACING_M
            c.setDash()  # solid

            # Switch locations at room entries (small triangle)
            switch_x = min_x + 0.3
            switch_y = min_y + 0.3
            spx, spy = _to_pdf(switch_x, switch_y)
            c.setFillColorRGB(0.3, 0.3, 0.3)
            # Small triangle
            c.setLineWidth(0.3)
            p = c.beginPath()
            p.moveTo(spx, spy)
            p.lineTo(spx - 2.0 * mm, spy - 3.0 * mm)
            p.lineTo(spx + 2.0 * mm, spy - 3.0 * mm)
            p.close()
            c.drawPath(p, fill=1, stroke=1)
            c.setFont(_font(), 5)
            c.drawString(spx - 3.0 * mm, spy - 5.0 * mm, "S")

        # Legend
        legend_x = draw_left + 5.0 * mm
        legend_y = draw_bottom + 5.0 * mm
        c.setFont(_font(bold=True), 7)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(legend_x, legend_y, "F = Lighting Fixture   S = Switch")
        c.drawString(legend_x, legend_y - 6.0 * mm, "RCP = Reflected Ceiling Plan with ceiling grid")
        c.drawString(legend_x, legend_y - 3.0 * mm, f"Fixture spacing: {FIXTURE_SPACING_M2} m² per fixture")

        # Title block
        self._draw_title_block(
            c, page_size, input_data, audit_tag,
            "LIGHTING RCP", 1, 1,
            source_status=source_status,
        )

        # Info text
        c.setFont(_font(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm, 5.0 * mm,
            f"Generated by SCAFFOLD. Preliminary until engineer sign-off. "
            f"Scale: 1:{DEFAULT_DRAWING_SCALE}. Grid: {int(CEILING_GRID_SPACING_M * 1000)}mm.",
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

    @staticmethod
    def _polygon_area(vertices: list[tuple[float, float]]) -> float:
        """Compute area of polygon using shoelace formula."""
        n = len(vertices)
        if n < 3:
            return 0.0
        area = 0.0
        for i in range(n):
            x1, y1 = vertices[i]
            x2, y2 = vertices[(i + 1) % n]
            area += x1 * y2 - x2 * y1
        return abs(area) / 2.0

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

        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.6)
        c.rect(tb_x, tb_y, tb_w, tb_h, fill=0, stroke=1)
        for offset_mm in (18.0, 32.0, 46.0, 60.0):
            y = tb_y + offset_mm * mm
            c.line(tb_x, y, tb_x + tb_w, y)

        fields = [
            ("LIGHTING RCP (E3)", _font(bold=True), 11),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _font(), 8),
            (view_name, _font(), 7),
            (f"SHEET E-03 ({sheet_index}/{sheet_count})", _font(), 7),
            (f"SCALE 1:{DEFAULT_DRAWING_SCALE}", _font(), 7),
            (f"STATUS: {source_status.upper()}", _font(), 5),
            (audit_tag, _font(), 5),
        ]
        for idx, (text, font, size) in enumerate(fields):
            c.setFont(font, size)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawString(tb_x + 4.0 * mm, tb_y + tb_h - (10.0 + idx * 10.5) * mm, str(text))
