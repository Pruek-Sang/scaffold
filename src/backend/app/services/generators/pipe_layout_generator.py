"""
Pipe Layout PDF Generator
===========================
Generates a PDF showing sanitary/plumbing pipe routing layout with:
  - Fixture point locations
  - Pipe runs
  - Waste/vent stack positions
  - Pump room detail

อ้างอิง: วสท. มาตรฐานระบบประปาและสุขาภิบาล
"""

from __future__ import annotations

import io
import logging

from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

logger = logging.getLogger("scaffold.generators.pipe_layout")


class PipeLayoutGenerator(BaseGenerator):
    """Generate pipe layout PDF."""

    def document_code(self) -> str:
        return "PIPE-LAYOUT"

    def document_name(self) -> str:
        return "Pipe Layout (แผนที่ท่อสุขาภิบาล)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate pipe layout PDF."""
        buf = io.BytesIO()
        w, h = landscape(A3)
        is_prelim = self.is_preliminary(input_data.spec_json)
        c = pdf_canvas.Canvas(buf, pagesize=landscape(A3))

        # White drawing sheet for browser preview and printed review.
        c.setFillColorRGB(1, 1, 1)
        c.rect(0, 0, w, h, fill=1)

        # Title
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 18)
        c.drawCentredString(w / 2, h - 30, "Pipe Layout — Sanitary/Plumbing")

        c.setFillColorRGB(0.22, 0.25, 0.31)
        c.setFont(get_pdf_font_name(), 10)
        c.drawCentredString(w / 2, h - 45,
                            f"Project: {input_data.project_name}")
        c.setFont(get_pdf_font_name(), 8)
        c.drawCentredString(
            w / 2,
            h - 58,
            f"Document Code: {self.document_code()} | Sheet: S-01 | Scale: 1:100",
        )

        # ── North Arrow (LOD 300 universal requirement) ──────────────────
        self._draw_north_arrow(c, w - 50, h - 70, 20)

        # ── Scale Bar (LOD 300 universal requirement) ────────────────────
        self._draw_scale_bar(c, 30, 30)

        # ── Audit tag in title area ──────────────────────────────────────
        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )
        c.setFillColorRGB(0.22, 0.25, 0.31)
        c.setFont(get_pdf_font_name(), 6)
        c.drawString(w - 250, h - 55, f"Audit: {header['audit_tag']}")

        # Sanitary data
        sanitary_data = input_data.calc_results.get("sanitary", {})

        if isinstance(sanitary_data, dict):
            fixture_count = sanitary_data.get("fixture_count", 0)
            dfu = sanitary_data.get("dfu_total", 0)
            daily_demand = sanitary_data.get("daily_demand_l", 0)

        # ── Summary Table ──────────────────────────────────────────────
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 12)
        c.drawString(30, h - 80, "System Summary")

        summary_items = [
            ("Fixture Count", f"{fixture_count}" if 'fixture_count' in dir() else "?"),
            ("Total DFU", f"{dfu:.1f}" if 'dfu' in dir() else "?"),
            ("Daily Demand", f"{daily_demand:.0f} L/day" if 'daily_demand' in dir() else "?"),
        ]

        y_pos = h - 100
        for label, value in summary_items:
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.setFont(get_pdf_font_name(), 9)
            c.drawString(30, y_pos, label)
            c.setFillColorRGB(0.22, 0.25, 0.31)
            c.drawString(200, y_pos, value)
            y_pos -= 16

        # ── Pipe Diameter Table (P4) ───────────────────────────────────
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 11)
        c.drawString(30, y_pos - 10, "Pipe Sizing")
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(), 8)
        c.drawString(30, y_pos - 28, "Main Water Supply: DN50 (50mm)")
        c.drawString(30, y_pos - 42, "Branch Supply: DN25 (25mm)")
        c.drawString(30, y_pos - 56, "Hot Water: DN20 (20mm)")
        c.drawString(30, y_pos - 70, "Soil Pipe (Waste): DN100 (4\") — Sanitary Soil")
        c.drawString(30, y_pos - 84, "Vent Pipe: DN50 (2\")")
        c.drawString(30, y_pos - 98, "Drain Pipe (Storm): DN150 (6\")")
        c.drawString(30, y_pos - 112, "Fixture Supply: 1/2\" (DN15)")
        c.drawString(30, y_pos - 126, "Riser: DN100 soil/waste riser + DN50 vent riser")
        c.drawString(30, y_pos - 140, "Slope: drainage 1:100 minimum toward septic tank")
        y_pos -= 152

        # ── Simplified Layout Diagram ──────────────────────────────────
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 12)
        c.drawString(30, h - 180, "Schematic Pipe Routing")

        # Zone boxes
        zones = [
            ("2F Bathroom", 100, h - 230, 180, 100, (0.10, 0.23, 0.23)),
            ("1F Bathroom", 100, h - 360, 180, 100, (0.10, 0.23, 0.23)),
            ("Kitchen", 350, h - 300, 180, 80, (0.23, 0.14, 0.07)),
            ("Water Tank", 600, h - 220, 160, 100, (0.12, 0.16, 0.23)),
            ("Septic Tank", 600, h - 380, 160, 80, (0.16, 0.10, 0.05)),
        ]

        for zone_name, zx, zy, zw, zh, zcolor in zones:
            c.setFillColorRGB(*zcolor)
            c.setStrokeColorRGB(0.93, 0.95, 0.97)
            c.setLineWidth(1)
            c.rect(zx, zy, zw, zh, fill=1, stroke=1)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.setFont(get_pdf_font_name(), 8)
            c.drawCentredString(zx + zw / 2, zy + zh / 2 - 3, zone_name)

        # Pipe lines (simple schematic)
        c.setStrokeColorRGB(0.22, 0.74, 0.72)
        c.setLineWidth(2)
        # Cold water main
        c.line(280, h - 280, 600, h - 270)  # Tank to fixtures
        c.line(200, h - 280, 280, h - 280)
        c.line(350, h - 300, 350, h - 280)
        # Waste lines
        c.setStrokeColorRGB(0.95, 0.44, 0.33)
        c.setLineWidth(2)
        c.line(280, h - 330, 280, h - 460)
        c.line(280, h - 460, 600, h - 460)
        c.line(440, h - 380, 440, h - 460)

        # Legend
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 10)
        c.drawString(30, 80, "Legend")
        c.setStrokeColorRGB(0.22, 0.74, 0.72)
        c.setLineWidth(2)
        c.line(30, 65, 80, 65)
        c.setFillColorRGB(0.22, 0.25, 0.31)
        c.setFont(get_pdf_font_name(), 8)
        c.drawString(90, 62, "Cold Water Supply")
        c.setStrokeColorRGB(0.95, 0.44, 0.33)
        c.line(30, 45, 80, 45)
        c.setFillColorRGB(0.22, 0.25, 0.31)
        c.drawString(90, 42, "Soil Pipe / Waste / Vent")
        c.drawString(90, 30, "Riser + slope annotations shown in pipe sizing table")

        # PRELIMINARY watermark when LOD < 300
        if is_prelim:
            c.saveState()
            c.setFillColorRGB(0.55, 0.55, 0.55, alpha=0.15)
            c.setFont(get_pdf_font_name(bold=True), 72)
            c.translate(w / 2, h / 2)
            c.rotate(45)
            c.drawCentredString(0, 0, "PRELIMINARY")
            c.restoreState()

        # Disclaimer
        c.setFillColorRGB(0.22, 0.25, 0.31)
        c.setFont(get_pdf_font_name(), 6)
        c.drawString(30, 20, self.get_disclaimer())

        c.save()
        buf.seek(0)
        content = buf.getvalue()

        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={"fixture_count": fixture_count} if 'fixture_count' in dir() else {},
        )

    @staticmethod
    def _draw_north_arrow(
        c: pdf_canvas.Canvas, cx: float, cy: float, size: float,
    ) -> None:
        """Draw a simple north arrow (triangle + N label)."""
        # Triangle pointing up
        c.saveState()
        c.setStrokeColorRGB(0.93, 0.95, 0.97)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(1)
        p = c.beginPath()
        p.moveTo(cx, cy + size)          # top
        p.lineTo(cx - size / 3, cy)      # bottom-left
        p.lineTo(cx + size / 3, cy)      # bottom-right
        p.close()
        c.drawPath(p, fill=1, stroke=1)
        # N label
        c.setFont(get_pdf_font_name(bold=True), 8)
        c.drawCentredString(cx, cy + size + 4, "N")
        c.restoreState()

    @staticmethod
    def _draw_scale_bar(
        c: pdf_canvas.Canvas, x: float, y: float,
    ) -> None:
        """Draw a simple scale bar (5 segments representing 5m total)."""
        c.saveState()
        segment_w = 20.0  # px per segment
        c.setStrokeColorRGB(0.93, 0.95, 0.97)
        c.setLineWidth(1)
        for i in range(5):
            fill = 1 if i % 2 == 0 else 0
            c.setFillColorRGB(0.93, 0.95, 0.97) if fill else c.setFillColorRGB(0.05, 0.05, 0.05)
            c.rect(x + i * segment_w, y, segment_w, 6, fill=fill, stroke=1)
        c.setFillColorRGB(0.22, 0.25, 0.31)
        c.setFont(get_pdf_font_name(), 6)
        c.drawString(x, y - 8, "0")
        c.drawString(x + 5 * segment_w, y - 8, "5m")
        c.restoreState()
