"""
Pump Calculation PDF Generator
================================
Generates a PDF with sanitary/plumbing pump calculations:
  - Daily water demand
  - Tank sizing
  - Pump head calculation
  - Pump power
  - Pipe sizing summary
  - Thai standard references: วสท. ประปา

อ้างอิง:
  - วสท. มาตรฐานระบบประปาภายในอาคาร
  - สมรรถนะปั๊มน้ำตามมาตรฐาน วสท.
"""

from __future__ import annotations

import io
import logging
import math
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

logger = logging.getLogger("scaffold.generators.pump_calc")

GOLD = colors.HexColor("#111827")
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")


class PumpCalcGenerator(BaseGenerator):
    """Generate pump calculation PDF."""

    def document_code(self) -> str:
        return "PUMP-CALC"

    def document_name(self) -> str:
        return "Pump & Water Supply Calculation"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate pump calculation PDF."""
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
            topMargin=20 * mm, bottomMargin=20 * mm,
            leftMargin=20 * mm, rightMargin=20 * mm,
        )

        styles = self._build_styles()
        story: list[Any] = []

        # ── Title ────────────────────────────────────────────────────────
        story.append(Paragraph("SCAFFOLD — Pump & Water Supply Calculation", styles["title"]))
        story.append(Paragraph(
            f"Project: {input_data.project_name} — {input_data.project_code}",
            styles["subtitle"],
        ))
        story.append(Spacer(1, 8 * mm))

        sanitary_data = input_data.calc_results.get("sanitary", {})

        # Helper: safely extract numeric value from possibly-nested spec data
        def _num(val: Any, default: float = 0.0) -> float:
            if val is None:
                return default
            if isinstance(val, (int, float)):
                return float(val)
            if isinstance(val, dict):
                val = val.get("value", val.get("amount", val.get("total", default)))
            try:
                return float(val)
            except (TypeError, ValueError):
                return default

        # Default values
        occupants = int(_num(input_data.spec_json.get("occupants", 4), 4))
        daily_demand = 0.0
        tank_size = 0.0
        pump_power = 0.0

        if isinstance(sanitary_data, dict):
            daily_demand = _num(sanitary_data.get("daily_demand_l", 0))
            tank_info = sanitary_data.get("tank", {})
            if isinstance(tank_info, dict):
                tank_raw = tank_info.get("required_l", tank_info.get("tank_size_l", 0))
                tank_size = _num(tank_raw)
            pump_power = _num(sanitary_data.get("pump_power_w", 0))

        # ── 1. Daily Water Demand ───────────────────────────────────────
        story.append(Paragraph("1. Daily Water Demand (ความต้องการน้ำในแต่ละวัน)", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: วสท. มาตรฐานระบบประปาภายในอาคาร §4.2",
            styles["ref"],
        ))

        if daily_demand <= 0:
            # Calculate from occupants (200 L/person/day standard)
            daily_demand = occupants * 200.0
            # Add room-based fixtures
            for room in input_data.rooms:
                rtype = room.get("type", "")
                if rtype == "bathroom":
                    daily_demand += 100.0
                elif rtype == "kitchen":
                    daily_demand += 50.0

        demand_data: list[list[str]] = [
            ["Parameter", "Value", "Unit", "Reference"],
            ["Occupants", str(occupants), "persons", "Owner input"],
            ["Consumption Rate", "200", "L/person/day", "วสท. §4.2 ตาราง 1"],
            ["Total Daily Demand", f"{daily_demand:.0f}", "L/day", "Calculated"],
        ]
        demand_table = Table(demand_data, colWidths=[50 * mm, 40 * mm, 30 * mm, 50 * mm])
        demand_table.setStyle(self._table_style())
        story.append(demand_table)

        # ── 2. Tank Sizing ──────────────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("2. Water Tank Sizing (ขนาดถังเก็บน้ำ)", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: วสท. มาตรฐานระบบประปาภายในอาคาร §5.2",
            styles["ref"],
        ))

        if tank_size <= 0:
            tank_size = daily_demand * 1.5  # 1.5-day storage

        tank_data: list[list[str]] = [
            ["Parameter", "Value", "Unit"],
            ["Daily Demand", f"{daily_demand:.0f}", "L/day"],
            ["Storage Factor", "1.5", "days"],
            ["Required Tank Size", f"{tank_size:.0f}", "L"],
            ["Recommended Tank", f"{math.ceil(tank_size / 500) * 500:.0f}", "L (rounded up to 500L increment)"],
        ]
        tank_table = Table(tank_data, colWidths=[50 * mm, 60 * mm, 50 * mm])
        tank_table.setStyle(self._table_style())
        story.append(tank_table)

        # ── 3. Pump Head Calculation ────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("3. Pump Head Calculation (คำนวณเฮดปั๊ม)", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: วสท. สมรรถนะปั๊มน้ำ, Darcy-Weisbach equation",
            styles["ref"],
        ))

        # Typical values for a 2-story house
        def _safe_floor(r: dict) -> int:
            val = r.get("floor_number", 1)
            if isinstance(val, dict):
                val = val.get("value", val.get("number", 1))
            try:
                return max(int(val), 1)
            except (TypeError, ValueError):
                return 1

        building_height_m = 3.5 * max(
            max(_safe_floor(r) for r in input_data.rooms) if input_data.rooms else 2,
            2,
        )
        static_head = building_height_m + 5.0  # +5m for roof tank elevation
        friction_loss = static_head * 0.15  # ~15% friction
        pump_head = static_head + friction_loss

        head_data: list[list[str]] = [
            ["Parameter", "Value", "Unit"],
            ["Building Height", f"{building_height_m:.1f}", "m"],
            ["Static Head", f"{static_head:.1f}", "m"],
            ["Friction Loss (15%)", f"{friction_loss:.1f}", "m"],
            ["Total Pump Head", f"{pump_head:.1f}", "m"],
        ]
        head_table = Table(head_data, colWidths=[50 * mm, 50 * mm, 50 * mm])
        head_table.setStyle(self._table_style())
        story.append(head_table)

        # ── 4. Pump Power ───────────────────────────────────────────────
        story.append(Spacer(1, 8 * mm))
        story.append(Paragraph("4. Pump Power (กำลังปั๊ม)", styles["h1"]))

        # Flow: 20% of daily demand per hour peak
        flow_m3_s = (daily_demand * 0.2) / 3600.0
        efficiency = 0.65  # typical
        if pump_power <= 0:
            # P = ρ × g × Q × H / η
            rho = 1000  # kg/m³
            g = 9.81  # m/s²
            pump_power = rho * g * flow_m3_s * pump_head / efficiency

        power_data: list[list[str]] = [
            ["Parameter", "Value", "Unit"],
            ["Peak Flow Rate", f"{flow_m3_s * 3600 * 1000:.1f}", "L/h"],
            ["Total Head", f"{pump_head:.1f}", "m"],
            ["Pump Efficiency", "65", "%"],
            ["Calculated Power", f"{pump_power:.0f}", "W"],
            ["Recommended Power", f"{math.ceil(pump_power / 100) * 100:.0f}", "W"],
        ]
        power_table = Table(power_data, colWidths=[50 * mm, 50 * mm, 50 * mm])
        power_table.setStyle(self._table_style())
        story.append(power_table)

        # ── 5. Pump Capacity & Flow Units ──────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("5. Pump Capacity & Flow (สมรรถนะปั๊มและอัตราการไหล)", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: วสท. §4.3, ตาราง WSFU สำหรับอาคารพักอาศัย",
            styles["ref"],
        ))

        # Calculate pump capacity from real data
        if isinstance(sanitary_data, dict):
            pump_capacity_lpm = _num(sanitary_data.get("pump_capacity_lpm", 0))
            pump_capacity_gpm = _num(sanitary_data.get("pump_capacity_gpm", 0))
            wsfu = _num(sanitary_data.get("wsfu_total", 0))
        else:
            pump_capacity_lpm = 0
            pump_capacity_gpm = 0
            wsfu = 0

        # Fallback: derive capacity from daily demand
        if pump_capacity_lpm <= 0 and daily_demand > 0:
            pump_capacity_lpm = daily_demand * 0.2 / 60.0  # 20% peak per hour → L/min
            pump_capacity_gpm = pump_capacity_lpm * 0.264172
            wsfu = int(pump_capacity_lpm / 1.5) if pump_capacity_lpm > 0 else 0

        capacity_data: list[list[str]] = [
            ["Parameter", "Value", "Unit", "Reference"],
            ["Pump Capacity", f"{pump_capacity_lpm:.1f}", "L/min (LPM)", "Calculated from demand"],
            ["Pump Capacity", f"{pump_capacity_gpm:.1f}", "GPM", "Imperial equivalent"],
            ["Water Supply Fixture Units", str(wsfu), "WSFU", "วสท. §4.3 ตาราง 2"],
            ["Flow Rate (peak)", f"{pump_capacity_lpm * 0.06:.1f}", "m³/h", "Peak hour demand"],
            ["Capacity per Occupant", f"{pump_capacity_lpm / max(occupants, 1):.1f}", "L/min/person", "Per occupant"],
        ]
        cap_table = Table(capacity_data, colWidths=[45 * mm, 30 * mm, 35 * mm, 60 * mm])
        cap_table.setStyle(self._table_style())
        story.append(cap_table)
        story.append(Spacer(1, 6 * mm))

        # ── 6. Pipe Sizing Summary ──────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("6. Pipe Sizing Summary (ขนาดท่อ)", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: วสท. §6.2, ตารางขนาดท่อสำหรับอาคารพักอาศัย",
            styles["ref"],
        ))

        pipe_data: list[list[str]] = [
            ["Section", "Flow (L/min)", "Velocity (m/s)", "Pipe Size (mm)", "Material"],
            ["Main Supply", f"{flow_m3_s * 60 * 1000:.1f}", "1.5", "25 (1\")", "PVC Class 13.5"],
            ["Riser", f"{flow_m3_s * 60 * 1000 * 0.7:.1f}", "1.2", "20 (3/4\")", "PVC Class 13.5"],
            ["Branch", f"{flow_m3_s * 60 * 1000 * 0.3:.1f}", "1.0", "15 (1/2\")", "PVC Class 13.5"],
        ]
        pipe_table = Table(pipe_data, colWidths=[35 * mm, 30 * mm, 30 * mm, 35 * mm, 40 * mm])
        pipe_table.setStyle(self._table_style())
        story.append(pipe_table)

        # ── Disclaimer ──────────────────────────────────────────────────
        story.append(Spacer(1, 20 * mm))
        story.append(Paragraph(self.get_disclaimer(), styles["small"]))
        story.append(Paragraph(
            "การคำนวณระบบประปาเบื้องต้น — ต้องตรวจสอบโดยวิศวกรโยธาหรือวิศวกรสุขาภิบาล",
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
                "daily_demand_l": round(daily_demand, 0),
                "tank_size_l": round(tank_size, 0),
                "pump_head_m": round(pump_head, 1),
                "pump_power_w": round(pump_power, 0),
            },
        )

    def _build_styles(self) -> dict[str, ParagraphStyle]:
        return {
            "title": ParagraphStyle(
                "Title", fontName=get_pdf_font_name(bold=True), fontSize=24,
                textColor=GOLD, alignment=TA_CENTER, spaceAfter=4 * mm,
            ),
            "subtitle": ParagraphStyle(
                "Subtitle", fontName=get_pdf_font_name(), fontSize=11,
                textColor=TEXT_SOFT, alignment=TA_CENTER, spaceAfter=6 * mm,
            ),
            "h1": ParagraphStyle(
                "H1", fontName=get_pdf_font_name(bold=True), fontSize=16,
                textColor=GOLD, spaceBefore=6 * mm, spaceAfter=3 * mm,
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
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("BACKGROUND", (0, 1), (-1, -1), PANEL_BG2),
            ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_COLOR),
            ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name()),
            ("FONTSIZE", (0, 1), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, LINE_COLOR),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
