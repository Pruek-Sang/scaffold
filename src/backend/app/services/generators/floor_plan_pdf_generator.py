"""
Floor Plan PDF Generator
==========================
Generates a PDF floor plan drawing using the layout engine geometry.
Draws each floor with rooms, labels, dimensions, scale bar, and north arrow.

อ้างอิง: มาตรฐานแบบสถาปัตยกรรม วสท.
"""

from __future__ import annotations

import io
import logging
import math
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm, cm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.calculators.layout_engine import generate_layout

logger = logging.getLogger("scaffold.generators.floor_plan_pdf")

# Render constants
PIXELS_PER_METER = 50  # Scale: 1m = 50pt (approx 1:56 on A4)
ROOM_COLORS: dict[str, tuple] = {
    "living_room": (0.12, 0.16, 0.23),
    "dining": (0.12, 0.16, 0.23),
    "bedroom": (0.12, 0.23, 0.37),
    "master": (0.12, 0.23, 0.37),
    "kitchen": (0.23, 0.14, 0.07),
    "bathroom": (0.10, 0.23, 0.23),
    "study": (0.12, 0.16, 0.23),
    "roof": (0.10, 0.10, 0.18),
    "parking": (0.10, 0.10, 0.18),
    "stair": (0.16, 0.10, 0.05),
    "hallway": (0.10, 0.10, 0.18),
}
DEFAULT_ROOM_COLOR = (0.10, 0.10, 0.18)


class FloorPlanPDFGenerator(BaseGenerator):
    """Generate a PDF floor plan for visual review."""

    def document_code(self) -> str:
        return "FLR-PLAN-PDF"

    def document_name(self) -> str:
        return "Floor Plan PDF (แบบพิมพ์เขียว)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate floor plan PDF using layout engine positions."""
        buf = io.BytesIO()

        arch_data = input_data.calc_results.get("architecture", {})
        rooms_list = arch_data.get("rooms", []) if isinstance(arch_data, dict) else []

        # Group rooms by floor_id
        floor_rooms_map: dict[str, list[dict[str, Any]]] = {}
        for room in input_data.rooms:
            floor_id = str(room.get("floor_id", ""))
            if floor_id not in floor_rooms_map:
                floor_rooms_map[floor_id] = []
            # Find matching arch result for area
            matching = [r for r in rooms_list if r.get("name") == room.get("name")]
            room_area = float(matching[0].get("area_m2", 0)) if matching else 0
            room_dict: dict[str, Any] = {
                "id": room.get("id"),
                "name": room.get("name", ""),
                "width_m": float(room.get("width_m", 3.0)),
                "length_m": float(room.get("length_m", 4.0)),
                "area_m2": room_area,
                "type": room.get("type", "unknown"),
            }
            floor_rooms_map[floor_id].append(room_dict)

        # Generate layouts for each floor — iterate the floor map keys
        # so each floor is processed exactly once (avoids fragile group-delete pattern)
        floor_layouts: list[Any] = []
        for floor in input_data.rooms:
            fid = str(floor.get("floor_id"))
            if fid and fid in floor_rooms_map:
                floor_map_entry = next(
                    (r for r in input_data.rooms if str(r.get("floor_id")) == fid),
                    floor,
                )
                fl = generate_layout(
                    rooms=floor_rooms_map.pop(fid),
                    floor_id=fid,
                    floor_name=floor_map_entry.get("floor_name", f"Floor {floor_map_entry.get('floor_number', 1)}"),
                    floor_number=floor_map_entry.get("floor_number", 1),
                )
                floor_layouts.append(fl)

        # Create the PDF
        w, h = landscape(A4)
        c = pdf_canvas.Canvas(buf, pagesize=landscape(A4))
        c.setFillColorRGB(0.03, 0.04, 0.05)
        c.rect(0, 0, w, h, fill=1)

        if not floor_layouts:
            c.setFillColorRGB(0.55, 0.58, 0.64)
            c.setFont("Helvetica", 14)
            c.drawCentredString(w / 2, h / 2, "No floor plan data available")
            c.save()
            buf.seek(0)
            content = buf.getvalue()
            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="pdf",
                content=content,
                file_size_bytes=len(content),
                metadata={"floor_count": 0},
            )

        is_prelim = self.is_preliminary(input_data.spec_json)
        for floor_layout in floor_layouts:
            self._draw_floor(c, floor_layout, w, h, is_prelim)
            c.showPage()
            c.setFillColorRGB(0.03, 0.04, 0.05)
            c.rect(0, 0, w, h, fill=1)

        c.save()
        buf.seek(0)
        content = buf.getvalue()

        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={"floor_count": len(floor_layouts)},
        )

    def _draw_floor(
        self,
        c: pdf_canvas.Canvas,
        floor_layout: Any,
        page_w: float,
        page_h: float,
        is_prelim: bool = False,
    ) -> None:
        """Draw a single floor plan on one page."""
        margin = 30
        scale = PIXELS_PER_METER

        # Calculate offsets to center the drawing
        total_w = floor_layout.total_width * scale
        total_h = floor_layout.total_length * scale
        offset_x = margin + (page_w - total_w - 2 * margin) / 2
        offset_y = margin + (page_h - total_h - 2 * margin) / 2

        # Title
        c.setFillColorRGB(0.85, 0.63, 0.23)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(margin, page_h - 25, floor_layout.floor_name)

        c.setFillColorRGB(0.55, 0.58, 0.64)
        c.setFont("Helvetica", 8)
        c.drawString(margin, page_h - 38,
                     f"{len(floor_layout.rooms)} rooms — "
                     f"{floor_layout.total_width:.1f}m × {floor_layout.total_length:.1f}m")

        # Draw grid
        c.setStrokeColorRGB(0.1, 0.12, 0.16)
        c.setLineWidth(0.3)
        grid_step = scale  # 1m grid
        for gx in range(0, int(total_w) + int(grid_step), int(grid_step)):
            c.line(offset_x + gx, offset_y, offset_x + gx, offset_y + total_h)
        for gy in range(0, int(total_h) + int(grid_step), int(grid_step)):
            c.line(offset_x, offset_y + gy, offset_x + total_w, offset_y + gy)

        # Draw rooms
        for room in floor_layout.rooms:
            rx = offset_x + room.x * scale
            ry = offset_y + room.y * scale
            rw = room.width * scale
            rh = room.length * scale

            color = ROOM_COLORS.get(room.room_type, DEFAULT_ROOM_COLOR)
            c.setFillColorRGB(*color)
            c.setStrokeColorRGB(0.93, 0.95, 0.97)
            c.setLineWidth(1.5)
            c.rect(rx, ry, rw, rh, fill=1, stroke=1)

            # Room label
            c.setFillColorRGB(0.93, 0.95, 0.97)
            c.setFont("Helvetica-Bold", 8)
            c.drawCentredString(rx + rw / 2, ry + rh / 2 + 5, room.name)
            c.setFont("Helvetica-Oblique", 7)
            c.setFillColorRGB(0.55, 0.58, 0.64)
            c.drawCentredString(rx + rw / 2, ry + rh / 2 - 7, f"{room.area_m2:.1f} m²")

        # Scale bar (2m)
        c.setStrokeColorRGB(0.55, 0.58, 0.64)
        c.setLineWidth(1.5)
        sb_x = offset_x + 15
        sb_y = offset_y + 15
        sb_len = 2 * scale
        c.line(sb_x, sb_y, sb_x + sb_len, sb_y)
        c.line(sb_x, sb_y - 3, sb_x, sb_y + 3)
        c.line(sb_x + sb_len, sb_y - 3, sb_x + sb_len, sb_y + 3)
        c.setFillColorRGB(0.55, 0.58, 0.64)
        c.setFont("Helvetica", 6)
        c.drawString(sb_x, sb_y + 5, "2m (1:50)")

        # North arrow
        na_x = offset_x + total_w - 30
        na_y = offset_y + total_h - 20
        na_size = 10
        c.setStrokeColorRGB(0.96, 0.62, 0.04)
        c.setLineWidth(1.5)
        c.line(na_x, na_y, na_x, na_y + na_size)
        c.line(na_x, na_y + na_size, na_x - 5, na_y + na_size - 5)
        c.line(na_x, na_y + na_size, na_x + 5, na_y + na_size - 5)
        c.setFillColorRGB(0.96, 0.62, 0.04)
        c.setFont("Helvetica-Bold", 7)
        c.drawCentredString(na_x, na_y + na_size + 3, "N")

        # PRELIMINARY watermark when LOD < 300
        if is_prelim:
            c.saveState()
            c.setFillColorRGB(0.55, 0.55, 0.55, alpha=0.15)
            c.setFont("Helvetica-Bold", 72)
            c.translate(page_w / 2, page_h / 2)
            c.rotate(45)
            c.drawCentredString(0, 0, "PRELIMINARY")
            c.restoreState()

        # Disclaimer
        c.setFillColorRGB(0.55, 0.58, 0.64)
        c.setFont("Helvetica", 6)
        c.drawString(margin, 10, self.get_disclaimer()[:80])
