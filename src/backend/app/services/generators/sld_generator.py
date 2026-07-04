"""
SLD (Single Line Diagram) PDF Generator
=========================================
Generates a simplified single-line diagram PDF with:
  - Main DB → MCB → Branch circuits
  - Solar inverter tie-in (if has_solar)
  - EV charger circuit (if has_ev)
  - Equipment schedule table

อ้างอิง: วสท. 2001-56, DEDE มาตรฐานการติดตั้งไฟฟ้า
"""

from __future__ import annotations

import io
import logging
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

logger = logging.getLogger("scaffold.generators.sld")

GOLD = colors.HexColor("#111827")
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")


class SLDGenerator(BaseGenerator):
    """Generate simplified single-line diagram PDF."""

    def document_code(self) -> str:
        return "SLD"

    def document_name(self) -> str:
        return "Single Line Diagram (แผนภาพบรรทัดเดียว)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate SLD PDF."""
        buf = io.BytesIO()

        is_prelim = self.is_preliminary(input_data.spec_json)

        def _prelim_watermark(canvas: Any, _doc: Any) -> None:
            if is_prelim:
                canvas.saveState()
                canvas.setFillColorRGB(0.55, 0.55, 0.55, alpha=0.15)
                canvas.setFont(get_pdf_font_name(bold=True), 72)
                pw, ph = landscape(A3)
                canvas.translate(pw / 2, ph / 2)
                canvas.rotate(45)
                canvas.drawCentredString(0, 0, "PRELIMINARY")
                canvas.restoreState()

        doc = SimpleDocTemplate(
            buf, pagesize=landscape(A3),
            topMargin=15 * mm, bottomMargin=15 * mm,
            leftMargin=15 * mm, rightMargin=15 * mm,
        )

        styles = self._build_styles()
        story: list[Any] = []

        # ── Title ────────────────────────────────────────────────────────
        story.append(Paragraph("SCAFFOLD — Single Line Diagram", styles["title"]))
        story.append(Paragraph(
            f"Project: {input_data.project_name} — {input_data.project_code}",
            styles["subtitle"],
        ))
        story.append(Paragraph(
            f"Document Code: {self.document_code()} | Sheet: E-SLD | Scale: schematic",
            styles["subtitle"],
        ))
        story.append(Spacer(1, 6 * mm))

        elec_data = input_data.calc_results.get("electrical", {})

        circuits: list[dict[str, Any]] = []
        main_breaker = 0
        total_demand = 0
        spare_pct = 0

        if isinstance(elec_data, dict):
            circuits = elec_data.get("circuits", [])
            main_breaker = elec_data.get("main_breaker_a", 0)
            total_demand = elec_data.get("total_demand_w", 0)
            spare_pct = elec_data.get("spare_capacity_pct", 0)

        # ── Simplified SLD as Text Diagram ──────────────────────────────
        story.append(Paragraph("System Overview (ภาพรวมระบบ)", styles["h1"]))
        story.append(Spacer(1, 3 * mm))

        sld_lines: list[str] = []
        sld_lines.append("Meter → Main DB (MCCB Incomer) → ...")
        total_va = total_demand * 1.0  # Assume PF≈1.0 for residential; VA = W
        sld_lines.append(f"  Main MCCB: {main_breaker}A / {total_demand:.0f}W ({total_va:.0f} VA) connected")
        sld_lines.append(f"  Spare Capacity: {spare_pct:.1f}%")
        sld_lines.append("")

        for idx, circ in enumerate(circuits, 1):
            cname = circ.get("name", f"C{idx}")
            ctype = circ.get("type", "")
            cmcb = circ.get("mcb_a", 0)
            cwire = circ.get("wire_mm2", "")
            breaker_label = "MCCB" if (cmcb > 63 or "mccb" in ctype.lower() or "main" in ctype.lower()) else "MCB"
            sld_lines.append(
                f"  Circuit {idx:02d}: {breaker_label} {cmcb}A / {cwire}mm² — {cname} ({ctype})"
            )

        # Solar tie-in
        if input_data.has_solar:
            sld_lines.append("")
            sld_lines.append("  Solar Inverter Tie-in → AC DB (Grid-Tie)")
            solar_data = input_data.calc_results.get("solar", {})
            if isinstance(solar_data, dict):
                pv_kw = solar_data.get("pv_kw", 0)
                sld_lines.append(f"    PV Array: {pv_kw:.2f} kWp")

        # EV charger
        if input_data.has_ev:
            sld_lines.append("")
            ev_data = input_data.spec_json.get("ev", {})
            ev_kw = ev_data.get("charger_power_kw", 7.0)
            sld_lines.append(f"  EV Charger Circuit: {ev_kw} kW (Dedicated MCB)")

        for line in sld_lines:
            story.append(Paragraph(line, styles["sld_line"]))

        # ── Grounding System (P3) ───────────────────────────────────────
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph("Grounding System (ระบบสายดิน)", styles["h1"]))
        story.append(Spacer(1, 2 * mm))
        grounding_lines = [
            "Grounding System: TN-C-S (ระบบกราวด์แบบ TN-C-S)",
            "Main Earth Bar: 50×6 mm Copper at Main DB",
            "Earth Electrode: Copper-clad rod Ø16 mm × 2.4 m (2 rods, 5 m spacing)",
            "Earth Resistance Target: ≤ 5 Ω (วสท. 2001-56 §4.8)",
            "Bonding: All metallic enclosures, conduits, and water/gas pipes",
        ]
        for gline in grounding_lines:
            story.append(Paragraph(gline, styles["sld_line"]))
        story.append(Spacer(1, 3 * mm))

        # ── Equipment Schedule ──────────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("Equipment Schedule (ตารางอุปกรณ์)", styles["h1"]))
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph(
            "อ้างอิง: วสท. 2001-56 §4.3, DEDE มาตรฐานอุปกรณ์ไฟฟ้า",
            styles["ref"],
        ))

        eq_data: list[list[str]] = [
            ["No.", "Equipment", "Rating", "Qty", "Remark"],
        ]
        eq_idx = 1

        # Main DB
        eq_data.append([
            str(eq_idx), "Main Distribution Panel (MDB)", f"{main_breaker}A / 1Ph",
            "1", "Indoor, IP43"
        ])
        eq_idx += 1

        # MCBs
        mcb_types: dict[str, int] = {}
        mccb_types: dict[str, int] = {}
        for circ in circuits:
            mcb = circ.get("mcb_a", 0)
            ctype = circ.get("type", "")
            # Large breakers (>63A) are MCCB
            if mcb > 63 or "mccb" in ctype.lower() or "main" in ctype.lower():
                mcb_label = f"MCCB {mcb}A"
                mccb_types[mcb_label] = mccb_types.get(mcb_label, 0) + 1
            else:
                mcb_label = f"MCB {mcb}A"
                mcb_types[mcb_label] = mcb_types.get(mcb_label, 0) + 1

        for mcb_label, count in sorted(mcb_types.items()):
            eq_data.append([
                str(eq_idx), mcb_label, f"{mcb_label.split()[1]}A", str(count), "IEC 60898"
            ])
            eq_idx += 1

        # MCCB entries
        for mccb_label, count in sorted(mccb_types.items()):
            eq_data.append([
                str(eq_idx), mccb_label, f"{mccb_label.split()[1]}A", str(count), "IEC 60947-2"
            ])
            eq_idx += 1

        # Add main MCCB if not already in circuits
        if main_breaker > 63 or not mccb_types:
            eq_data.append([
                str(eq_idx), f"MCCB {main_breaker}A (Main)", f"{main_breaker}A",
                "1", "IEC 60947-2 — Main Protection"
            ])
            eq_idx += 1

        # RCD/RCBO
        eq_data.append([
            str(eq_idx), "RCD/RCBO (30mA)", "40A, 30mA", "1", "วสท. 2001-56 §4.5"
        ])
        eq_idx += 1

        # Energy meter
        eq_data.append([
            str(eq_idx), "Energy Meter", "15(60)A", "1", "MEA/PEA standard"
        ])
        eq_idx += 1

        # Solar inverter
        if input_data.has_solar:
            solar_data = input_data.calc_results.get("solar", {})
            pv_kw = solar_data.get("pv_kw", 5.0) if isinstance(solar_data, dict) else 5.0
            eq_data.append([
                str(eq_idx), "Solar Inverter (Grid-Tie)", f"{pv_kw:.1f} kW",
                "1", "IP65, TH-M.4.8"
            ])
            eq_idx += 1

        # EV charger
        if input_data.has_ev:
            ev_data = input_data.spec_json.get("ev", {})
            ev_kw = ev_data.get("charger_power_kw", 7.0)
            eq_data.append([
                str(eq_idx), "EV Charger", f"{ev_kw} kW",
                "1", "Mode 3, Type 2"
            ])
            eq_idx += 1

        eq_table = Table(eq_data, colWidths=[12 * mm, 55 * mm, 35 * mm, 12 * mm, 45 * mm])
        eq_table.setStyle(self._table_style())
        story.append(eq_table)

        # ── Load Summary ────────────────────────────────────────────────
        story.append(Spacer(1, 10 * mm))
        story.append(Paragraph("Load Summary (สรุปโหลด)", styles["h1"]))

        load_data: list[list[str]] = [
            ["Parameter", "Value", "Unit"],
            ["Total Connected Load", f"{sum(circ.get('power_w', 0) for circ in circuits):.0f}", "W"],
            ["Total Demand Load", f"{total_demand:.0f}", "W"],
            ["Main Breaker", f"{main_breaker}", "A"],
            ["Voltage", "220/380", "V"],
            ["Phases", "1", "Ph"],
            ["Spare Capacity", f"{spare_pct:.1f}", "%"],
            ["Main Wire Size", f"{max((float(circ.get('wire_mm2', 0) if not isinstance(circ.get('wire_mm2', 0), dict) else 0) for circ in circuits), default=0)}", "mm²"],
        ]

        load_table = Table(load_data, colWidths=[55 * mm, 45 * mm, 30 * mm])
        load_table.setStyle(self._table_style())
        story.append(load_table)

        # ── Disclaimer ──────────────────────────────────────────────────
        story.append(Spacer(1, 15 * mm))
        story.append(Paragraph(self.get_disclaimer(), styles["small"]))
        story.append(Paragraph(
            "แผนภาพบรรทัดเดียวเบื้องต้น — ต้องตรวจสอบโดยวิศวกรไฟฟ้าที่มีใบอนุญาต",
            styles["small"],
        ))

        doc.build(story, onFirstPage=_prelim_watermark, onLaterPages=_prelim_watermark)
        buf.seek(0)
        content = buf.getvalue()

        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={
                "circuit_count": len(circuits),
                "main_breaker_a": main_breaker,
                "total_demand_w": total_demand,
                "has_solar": input_data.has_solar,
                "has_ev": input_data.has_ev,
            },
        )

    def _build_styles(self) -> dict[str, ParagraphStyle]:
        return {
            "title": ParagraphStyle(
                "Title", fontName=get_pdf_font_name(bold=True), fontSize=22,
                textColor=GOLD, alignment=TA_CENTER, spaceAfter=3 * mm,
            ),
            "subtitle": ParagraphStyle(
                "Subtitle", fontName=get_pdf_font_name(), fontSize=10,
                textColor=TEXT_SOFT, alignment=TA_CENTER, spaceAfter=5 * mm,
            ),
            "h1": ParagraphStyle(
                "H1", fontName=get_pdf_font_name(bold=True), fontSize=14,
                textColor=GOLD, spaceBefore=5 * mm, spaceAfter=2 * mm,
            ),
                "sld_line": ParagraphStyle(
                "SLD", fontName=get_pdf_font_name(), fontSize=7,
                textColor=TEXT_COLOR, spaceAfter=1 * mm, leading=10,
            ),
            "ref": ParagraphStyle(
                "Ref", fontName=get_pdf_font_name(), fontSize=8,
                textColor=TEXT_SOFT, spaceAfter=2 * mm,
            ),
            "small": ParagraphStyle(
                "Small", fontName=get_pdf_font_name(), fontSize=8,
                textColor=TEXT_SOFT, spaceAfter=1 * mm, leading=11,
            ),
        }

    def _table_style(self) -> TableStyle:
        return TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
            ("TEXTCOLOR", (0, 0), (-1, 0), TEXT_COLOR),
            ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("BACKGROUND", (0, 1), (-1, -1), PANEL_BG2),
            ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_COLOR),
            ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name()),
            ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, LINE_COLOR),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            ("ALIGN", (1, 1), (-1, -1), "LEFT"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
