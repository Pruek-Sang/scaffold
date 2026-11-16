"""C3 Load Combination PDF generator.

Generates the required U1-U6 structural load combinations as a current
document.  This is intentionally data-backed by the calculation payload where
available, with conservative default labels when live calc values are absent.
"""

from __future__ import annotations

import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf


GOLD = colors.HexColor("#D8A23A")
TEXT = colors.HexColor("#111827")
TEXT_MUTED = colors.HexColor("#4B5563")
GRID = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#111827")
HEADER_TEXT = colors.HexColor("#F8D58A")


class LoadCombinationGenerator(BaseGenerator):
    """Generate C3 structural load combinations with U1-U6 formulas."""

    def document_code(self) -> str:
        return "C3"

    def document_name(self) -> str:
        return "Load Combinations"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
        )
        styles = self._styles()
        story: list[Any] = []

        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )

        civil = input_data.calc_results.get("civil", {})
        if not isinstance(civil, dict):
            civil = {}

        story.append(Paragraph("SCAFFOLD - C3 Load Combinations", styles["title"]))
        story.append(Paragraph(f"Project: {header['project_name']} ({header['project_code']})", styles["sub"]))
        story.append(Paragraph(f"Audit: {header['audit_tag']}", styles["small"]))
        story.append(Spacer(1, 6 * mm))

        load_rows = [
            ["Load Type", "Symbol", "Value", "Unit", "Source"],
            ["Dead Load", "D", self._fmt(civil.get("slab_dead_load_kn_m2"), 3.5), "kN/m2", "C1 structural calc"],
            ["Live Load", "L", self._fmt(civil.get("live_load_kn_m2"), 2.0), "kN/m2", "Residential occupancy"],
            ["Roof Live/Rain", "Lr/R", self._fmt(civil.get("roof_live_load_kn_m2"), 0.75), "kN/m2", "Roof design basis"],
            ["Wind Load", "W", self._fmt(civil.get("wind_load_kn_m2"), 0.8), "kN/m2", "ASCE 7-16 / TIS wind basis"],
            ["Seismic Load", "E", self._fmt(civil.get("seismic_load_kn_m2"), 0.6), "kN/m2", "TIS 1301-2562 / ASCE 7-16"],
        ]
        story.append(Paragraph("1. Design Load Basis", styles["h1"]))
        story.append(self._table(load_rows, [34 * mm, 18 * mm, 25 * mm, 24 * mm, 62 * mm]))
        story.append(Spacer(1, 6 * mm))

        combo_rows = [
            ["ID", "Strength Load Combination", "Required Terms"],
            ["U1", "1.4D", "dead"],
            ["U2", "1.2D + 1.6L + 0.5(Lr or R)", "dead, live, roof/rain"],
            ["U3", "1.2D + 1.0W + 1.0L + 0.5(Lr or R)", "dead, wind, live"],
            ["U4", "1.2D + 1.0E + 1.0L", "dead, seismic, live"],
            ["U5", "0.9D + 1.0W", "dead, wind uplift"],
            ["U6", "0.9D + 1.0E", "dead, seismic uplift"],
        ]
        story.append(Paragraph("2. U1-U6 Load Combinations", styles["h1"]))
        story.append(self._table(combo_rows, [18 * mm, 90 * mm, 55 * mm]))
        story.append(Spacer(1, 6 * mm))

        story.append(Paragraph("3. Standards", styles["h1"]))
        standards = [
            ["Standard", "Use"],
            ["ASCE 7-16", "Minimum design loads and load combination structure"],
            ["TIS 1301-2562", "Thai seismic design reference"],
            ["ACI 318-19", "Concrete member design downstream of C3"],
        ]
        story.append(self._table(standards, [45 * mm, 118 * mm]))
        story.append(Spacer(1, 10 * mm))
        story.append(Paragraph(self.get_disclaimer(), styles["small"]))

        doc.build(story)
        buf.seek(0)
        content = finalize_archival_pdf(buf.getvalue())
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={
                "audit_tag": header["audit_tag"],
                "combination_count": 6,
                "standards": ["ASCE 7-16", "TIS 1301-2562", "ACI 318-19"],
            },
        )

    @staticmethod
    def _fmt(value: Any, default: float) -> str:
        try:
            return f"{float(value):.2f}"
        except (TypeError, ValueError):
            return f"{default:.2f}"

    def _styles(self) -> dict[str, ParagraphStyle]:
        return {
            "title": ParagraphStyle(
                "Title",
                fontName=get_pdf_font_name(bold=True),
                fontSize=18,
                textColor=GOLD,
                alignment=TA_CENTER,
                spaceAfter=3 * mm,
            ),
            "sub": ParagraphStyle(
                "Subtitle",
                fontName=get_pdf_font_name(),
                fontSize=10,
                textColor=TEXT_MUTED,
                alignment=TA_CENTER,
                spaceAfter=2 * mm,
            ),
            "h1": ParagraphStyle(
                "H1",
                fontName=get_pdf_font_name(bold=True),
                fontSize=12,
                textColor=TEXT,
                spaceBefore=4 * mm,
                spaceAfter=2 * mm,
            ),
            "small": ParagraphStyle(
                "Small",
                fontName=get_pdf_font_name(),
                fontSize=8,
                textColor=TEXT_MUTED,
                alignment=TA_CENTER,
            ),
        }

    def _table(self, rows: list[list[str]], widths: list[float]) -> Table:
        table = Table(rows, colWidths=widths)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
            ("TEXTCOLOR", (0, 0), (-1, 0), HEADER_TEXT),
            ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
            ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name()),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.3, GRID),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        return table
