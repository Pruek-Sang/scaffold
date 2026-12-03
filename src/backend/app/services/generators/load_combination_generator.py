"""C3 Load Combination PDF generator.

Generates the required U1-U6 structural load combinations as a current
document.  This is intentionally data-backed by the calculation payload where
available, with pending roof and wind inputs disclosed for incomplete Runs.
"""

from __future__ import annotations

import io
import math
from typing import Any
from xml.sax.saxutils import escape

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
        arch = input_data.calc_results.get("architecture", {})
        roof_inputs = input_data.spec_json.get("residential_roof_design_inputs")
        if roof_inputs is None and isinstance(arch, dict):
            roof_inputs = arch.get("residential_roof_design_inputs")
        if isinstance(roof_inputs, dict):
            gravity = roof_inputs.get("gravity_defaults_kn_m2") or {}
            wind = roof_inputs.get("wind_reference") or {}
            roof_live_val = gravity.get("ordinary_roof_live")
            wind_val = wind.get("value_kn_m2")
            roof_basis_id = str(roof_inputs.get("profile_id") or "Frozen Run input")
            wind_status = str(wind.get("status") or "PENDING")
            live_source = f"Roof gravity input ({roof_basis_id})"
            wind_source = f"{roof_basis_id} / {wind_status}"
        else:
            roof_live_val = civil.get("roof_live_load_kn_m2")
            wind_val = civil.get("wind_load_kn_m2")
            roof_basis_id = None
            wind_status = "LEGACY_INPUT" if wind_val is not None else "PENDING"
            live_source = "Legacy civil input" if roof_live_val is not None else "Roof live load pending"
            wind_source = "Legacy wind input" if wind_val is not None else "Wind input pending"

        civil_v2 = civil.get("civil_v2") if isinstance(civil.get("civil_v2"), dict) else None
        combos_v2 = (
            civil_v2.get("load_combinations_v2")
            if isinstance(civil_v2, dict) and isinstance(civil_v2.get("load_combinations_v2"), dict)
            else None
        )
        seismic_v2 = (
            civil_v2.get("profile", {}).get("seismic", {})
            if isinstance(civil_v2, dict) and isinstance(civil_v2.get("profile"), dict)
            else {}
        )
        seismic_status = str(
            seismic_v2.get("status")
            or (civil.get("seismic_design") or {}).get("status")
            or "NEEDS_SITE_DATA"
        )
        seismic_val_display = (
            f"Sds={seismic_v2['sds_g']:.2f}g"
            if isinstance(seismic_v2, dict) and seismic_v2.get("sds_g") is not None
            else (
                self._fmt(civil.get("seismic_load_kn_m2"))
                if civil.get("seismic_load_kn_m2") is not None
                else "NEEDS SITE DATA"
            )
        )
        seismic_source_text = (
            f"DPT 1301/1302-61 ({seismic_status})"
            if combos_v2 is not None
            else "TIS 1301-2562 / ASCE 7-16"
        )

        story.append(Paragraph("SCAFFOLD - C3 Load Combinations", styles["title"]))
        story.append(Paragraph(f"Project: {header['project_name']} ({header['project_code']})", styles["sub"]))
        story.append(Paragraph(f"Audit: {header['audit_tag']}", styles["small"]))
        story.append(Spacer(1, 6 * mm))

        load_rows = [
            ["Load Type", "Symbol", "Value", "Unit", "Source"],
            ["Dead Load", "D", self._fmt(civil.get("slab_dead_load_kn_m2"), 3.5), "kN/m2", "C1 structural calc"],
            ["Live Load", "L", self._fmt(civil.get("live_load_kn_m2"), 2.0), "kN/m2",
             "Thai Reg. 2566 (Parking 2.942)" if combos_v2 is not None else "Residential occupancy"],
            ["Ordinary Roof Live", "Lr", self._fmt(roof_live_val), "kN/m2",
             Paragraph(escape(live_source), styles["source"])],
            ["Reference wind pressure", "W", self._fmt(wind_val), "kN/m2",
             Paragraph(escape(wind_source), styles["source"])],
            ["Seismic Load", "E", seismic_val_display, "g / status" if combos_v2 is not None else "kN/m2",
             Paragraph(escape(seismic_source_text), styles["source"])],
        ]
        story.append(Paragraph("1. Design Load Basis", styles["h1"]))
        story.append(self._table(load_rows, [41 * mm, 14 * mm, 24 * mm, 22 * mm, 62 * mm]))
        if isinstance(roof_inputs, dict):
            story.append(Paragraph(
                "Reference pressure is an input for main-structure wind review. "
                "Roof surface actions use their own calculation basis.",
                styles["source"],
            ))
        story.append(Spacer(1, 6 * mm))

        if combos_v2 is not None:
            combo_rows = [["ID", "Limit State / Formula", "Reference / Status"]]
            for c_item in combos_v2.get("combinations", []):
                combo_rows.append([
                    str(c_item["id"]),
                    Paragraph(escape(f"[{c_item['limit_state']}] {c_item['formula']}"), styles["source"]),
                    Paragraph(escape(str(c_item.get("clause_ref", ""))), styles["source"]),
                ])
            story.append(Paragraph("2. Thai Reg. 2566 Load Combinations (SLS & ULS)", styles["h1"]))
            story.append(self._table(combo_rows, [16 * mm, 88 * mm, 59 * mm]))
            story.append(Spacer(1, 6 * mm))

            story.append(Paragraph("3. Standards", styles["h1"]))
            standards = [["Standard", "Role"]] + [
                [Paragraph(escape(str(st)), styles["source"]), "Frozen Run Profile"]
                for st in combos_v2.get("standards", [])
            ]
            story.append(self._table(standards, [108 * mm, 55 * mm]))
            combo_count = len(combos_v2.get("combinations", []))
            standards_meta = list(combos_v2.get("standards", []))
        else:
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
            combo_count = 6
            standards_meta = ["ASCE 7-16", "TIS 1301-2562", "ACI 318-19"]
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
                "combination_count": combo_count,
                "seismic_status": seismic_status,
                "roof_design_load_basis": {
                    "profile_id": roof_basis_id,
                    "ordinary_roof_live_kn_m2": self._number(roof_live_val),
                    "reference_wind_pressure_kn_m2": self._number(wind_val),
                    "wind_reference_status": wind_status,
                },
                "standards": standards_meta,
            },
        )

    @staticmethod
    def _number(value: Any) -> float | None:
        if isinstance(value, bool):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return number if math.isfinite(number) and number >= 0 else None

    @classmethod
    def _fmt(cls, value: Any, default: float | None = None) -> str:
        number = cls._number(value)
        if number is None:
            number = default
        return f"{number:.2f}" if number is not None else "Pending"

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
            "source": ParagraphStyle(
                "LoadSource", fontName=get_pdf_font_name(), fontSize=8,
                textColor=TEXT_MUTED, leading=10, spaceBefore=2 * mm,
            ),
            "small": ParagraphStyle(
                "Small",
                fontName=get_pdf_font_name(),
                fontSize=8,
                textColor=TEXT_MUTED,
                alignment=TA_CENTER,
            ),
        }

    def _table(self, rows: list[list[Any]], widths: list[float]) -> Table:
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
