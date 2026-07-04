"""
Structural Calculation PDF Generator
=======================================
Generates a PDF with structural engineering calculations:
  - Dead loads per room
  - Live loads per room type
  - Load combinations (1.4DL, 1.2DL+1.6LL)
  - Column loads, footing areas
  - Thai standard references: มยผ. 1332-57, มอก. 24-2559

อ้างอิง:
  - มยผ. 1332-57: การออกแบบอาคารต้านทานแผ่นดินไหว
  - มอก. 24-2559: มาตรฐานงานคอนกรีตเสริมเหล็ก
  - วสท. มาตรฐานกำลังอัด
"""

from __future__ import annotations

import io
import logging
import math
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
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

logger = logging.getLogger("scaffold.generators.structural_calc")

GOLD = colors.HexColor("#111827")
PANEL_BG = colors.white
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")
GREEN = colors.HexColor("#4ADE80")


class StructuralCalcGenerator(BaseGenerator):
    """Generate structural calculation PDF."""

    def document_code(self) -> str:
        return "STR-CALC"

    def document_name(self) -> str:
        return "Structural Calculation Report"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate structural calc PDF."""
        buf = io.BytesIO()

        is_prelim = self.is_preliminary(input_data.spec_json)

        def _prelim_watermark(canvas: Any, _doc: Any) -> None:
            if is_prelim:
                canvas.saveState()
                canvas.setFillColorRGB(0.55, 0.55, 0.55, alpha=0.15)
                canvas.setFont(get_pdf_font_name(bold=True), 72)
                pw, ph = A4
                canvas.translate(pw / 2, ph / 2)
                canvas.rotate(45)
                canvas.drawCentredString(0, 0, "PRELIMINARY")
                canvas.restoreState()

        doc = SimpleDocTemplate(
            buf, pagesize=A4,
            topMargin=20 * mm, bottomMargin=20 * mm,
            leftMargin=20 * mm, rightMargin=20 * mm,
        )

        styles = self._build_styles()
        story: list[Any] = []

        # ── Title ────────────────────────────────────────────────────────
        story.append(Paragraph("SCAFFOLD — Structural Calculation", styles["title"]))
        story.append(Paragraph(
            f"Project: {input_data.project_name} — {input_data.project_code}",
            styles["subtitle"],
        ))
        story.append(Spacer(1, 8 * mm))

        civil_data = input_data.calc_results.get("civil", {})
        rooms_data = input_data.calc_results.get("architecture", {})
        rooms_list = rooms_data.get("rooms", []) if isinstance(rooms_data, dict) else []

        # ── 0. Structural System ─────────────────────────────────────────
        story.append(Paragraph("0. Structural System (ระบบโครงสร้าง)", styles["h1"]))
        story.append(Spacer(1, 3 * mm))

        # Determine structural system type: Timber/Brick/Concrete (TBC) default
        structural_system = "Reinforced Concrete (RC)"
        tbc_code = "RC"
        if isinstance(civil_data, dict):
            structural_system = civil_data.get("structural_system", str(
                input_data.spec_json.get("structural", {}).get("system", "Reinforced Concrete (RC)")
            ))
        # Check spec_json for TBC designation
        spec_struct = input_data.spec_json.get("structural", {})
        if isinstance(spec_struct, dict):
            s_type = spec_struct.get("system", "")
            if s_type:
                structural_system = s_type
        # Compute TBC abbreviation
        sys_lower = structural_system.lower()
        if "timber" in sys_lower or "wood" in sys_lower:
            tbc_code = "T"
        elif "brick" in sys_lower or "masonry" in sys_lower or "block" in sys_lower:
            tbc_code = "B"
        elif "concrete" in sys_lower or "rc" in sys_lower or "reinforced" in sys_lower:
            tbc_code = "C"
        else:
            tbc_code = "RC"

        # Determine concrete grade early for system table
        if isinstance(civil_data, dict):
            concrete_ksc = civil_data.get("concrete_grade_ksc", 240)
        else:
            concrete_ksc = 240

        sys_data: list[list[str]] = [
            ["Parameter", "Value", "Designation"],
            ["Structural System", structural_system, f"TBC: {tbc_code}"],
            ["Concrete Grade", f"fc' = {concrete_ksc} KSC", "มอก. 24-2559"],
            ["Steel Grade", "SD40 / SD50 (400-500 MPa)", "มอก. 24-2559"],
            ["Seismic Category", "C (Residential)", "ASCE 7-16 Table 12.2-1"],
        ]
        sys_table = Table(sys_data, colWidths=[50 * mm, 60 * mm, 50 * mm])
        sys_table.setStyle(self._table_style())
        story.append(sys_table)
        story.append(Spacer(1, 5 * mm))

        # ── 1. Dead Loads per Room ──────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("1. Dead Loads (น้ำหนักบรรทุกคงที่)", styles["h1"]))
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph(
            "อ้างอิง: มยผ. 1332-57 ตารางที่ 4.1, วสท. มาตรฐานกำลังอัด",
            styles["ref"],
        ))

        if isinstance(civil_data, dict):
            slab_dead = civil_data.get("slab_dead_load_kn_m2", 3.6)
        else:
            slab_dead = 3.6

        dl_data: list[list[str]] = [
            ["Element", "Load (kN/m²)", "Source"],
            ["Slab (150mm RC)", f"{slab_dead:.2f}", "มยผ. 1332-57 §4.1"],
            ["Floor Finish", "1.00", "มยผ. 1332-57 ตาราง 4.2"],
            ["Ceiling + MEP", "0.50", "มยผ. 1332-57 ตาราง 4.3"],
            ["Partition Wall", "1.00", "มยผ. 1332-57 ตาราง 4.4"],
            ["Total Dead Load", f"{slab_dead + 2.50:.2f}", "Sum"],
        ]

        dl_table = Table(dl_data, colWidths=[50 * mm, 40 * mm, 70 * mm])
        dl_table.setStyle(self._table_style())
        story.append(dl_table)

        # ── 2. Live Loads per Room Type ─────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("2. Live Loads (น้ำหนักบรรทุกจร)", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: มยผ. 1332-57 ตารางที่ 5.1, ข้อกำหนด วสท.",
            styles["ref"],
        ))

        live_load_map: dict[str, float] = {
            "living_room": 2.0,
            "dining": 2.0,
            "bedroom": 1.5,
            "master": 1.5,
            "kitchen": 3.0,
            "bathroom": 1.5,
            "study": 2.0,
            "hallway": 3.0,
            "stair": 3.0,
            "roof": 1.0,
            "parking": 2.5,
        }

        ll_data: list[list[str]] = [
            ["Room Type", "Live Load (kN/m²)", "Reference"],
        ]
        for rtype, ll_val in sorted(live_load_map.items()):
            ll_data.append([rtype, f"{ll_val:.2f}", "มยผ. 1332-57 ตาราง 5.1"])

        ll_table = Table(ll_data, colWidths=[50 * mm, 40 * mm, 70 * mm])
        ll_table.setStyle(self._table_style())
        story.append(ll_table)

        # ── 3. Room-by-Room Loads ───────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("3. Room-by-Room Load Analysis", styles["h1"]))
        story.append(Spacer(1, 3 * mm))

        room_load_data: list[list[str]] = [
            ["Room", "Area (m²)", "DL (kN)", "LL (kN)", "1.4DL", "1.2DL+1.6LL"],
        ]
        total_dl = 0.0
        total_ll = 0.0

        for room in rooms_list:
            rname = room.get("name", "room")
            rtype = room.get("type", "living_room")
            area = float(room.get("area_m2", 0))
            ll_per_m2 = live_load_map.get(rtype, 2.0)
            dl_total = (slab_dead + 2.50) * area
            ll_total = ll_per_m2 * area
            combo1 = 1.4 * dl_total
            combo2 = 1.2 * dl_total + 1.6 * ll_total
            total_dl += dl_total
            total_ll += ll_total

            room_load_data.append([
                rname, f"{area:.2f}", f"{dl_total:.2f}", f"{ll_total:.2f}",
                f"{combo1:.2f}", f"{combo2:.2f}",
            ])

        # Total row
        room_load_data.append([
            "Total", "", f"{total_dl:.2f}", f"{total_ll:.2f}",
            f"{1.4 * total_dl:.2f}", f"{1.2 * total_dl + 1.6 * total_ll:.2f}",
        ])

        rl_table = Table(room_load_data, colWidths=[30 * mm, 22 * mm, 22 * mm, 22 * mm, 22 * mm, 28 * mm])
        rl_table.setStyle(self._table_style())
        story.append(rl_table)

        story.append(Spacer(1, 5 * mm))
        story.append(Paragraph(
            "Load combinations ตาม มยผ. 1332-57 ข้อ 6.2: "
            "U = 1.4DL (กรณีทั่วไป), U = 1.2DL + 1.6LL (กรณีมีน้ำหนักจร)",
            styles["ref"],
        ))

        # ── 4. Column Loads & Footings ──────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("4. Column Loads & Footing Design", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: มอก. 24-2559 ข้อ 7.3, มยผ. 1332-57 ข้อ 8.2",
            styles["ref"],
        ))

        floor_count = max(
            len({r.get("floor_id") for r in input_data.rooms}),
            1,
        )
        total_floor_load = (1.2 * total_dl + 1.6 * total_ll) * floor_count
        column_count = max(len(rooms_list) // 2, 4)
        load_per_column = total_floor_load / column_count

        soil_bearing = 80.0  # kPa, default
        if isinstance(civil_data, dict):
            ft = civil_data.get("footing", {})
            if isinstance(ft, dict):
                soil_bearing = ft.get("soil_bearing_kpa", soil_bearing)

        footing_area_req = (load_per_column * 1000) / (soil_bearing * 1000)
        footing_size = math.sqrt(footing_area_req) if footing_area_req > 0 else 1.0

        footing_data: list[list[str]] = [
            ["Parameter", "Value", "Unit"],
            ["Floors", str(floor_count), "-"],
            ["Total Load per Floor", f"{total_dl + total_ll:.2f}", "kN"],
            ["Load Combination (1.2DL+1.6LL)", f"{total_floor_load:.2f}", "kN"],
            ["Number of Columns", str(column_count), "-"],
            ["Load per Column", f"{load_per_column:.2f}", "kN"],
            ["Soil Bearing Capacity", f"{soil_bearing:.0f}", "kPa"],
            ["Required Footing Area", f"{footing_area_req:.2f}", "m²"],
            ["Footing Size (square)", f"{footing_size:.2f} × {footing_size:.2f}", "m"],
        ]

        ft_table = Table(footing_data, colWidths=[60 * mm, 50 * mm, 50 * mm])
        ft_table.setStyle(self._table_style())
        story.append(ft_table)

        # Please note: all load values are in kN (1 kN ≈ 101.97 kg)
        # ── 5. Concrete Grade (P1) ──────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("5. Concrete Grade (กำลังอัดคอนกรีต)", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: มอก. 24-2559 §4.2, วสท. มาตรฐานกำลังอัดคอนกรีต",
            styles["ref"],
        ))
        story.append(Paragraph(
            "Concrete strength unit: kg/cm² (KSC) — 1 KSC = 0.09807 MPa",
            styles["ref"],
        ))

        # Determine concrete grade from civil data or use a reasonable default
        if isinstance(civil_data, dict):
            concrete_grade_ksc = civil_data.get("concrete_grade_ksc", 240)
        else:
            concrete_grade_ksc = 240

        conc_data: list[list[str]] = [
            ["Parameter", "Value", "Standard"],
            ["Specified Compressive Strength (fc')", f"{concrete_grade_ksc} KSC", "วสท. มาตรฐาน"],
            ["Equivalent Cylinder Strength", f"{concrete_grade_ksc * 0.083:.1f} MPa", "ASTM C39"],
            ["Modulus of Elasticity (Ec)", f"{4700 * (concrete_grade_ksc * 0.083 ** 0.5):.0f} MPa", "ACI 318-19"],
            ["Concrete Type", "Normal Weight", "มอก. 24-2559"],
        ]
        conc_table = Table(conc_data, colWidths=[60 * mm, 50 * mm, 50 * mm])
        conc_table.setStyle(self._table_style())
        story.append(conc_table)

        # ── 6. Seismic Design (P2) ──────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("6. Seismic Design (การออกแบบต้านแผ่นดินไหว)", styles["h1"]))
        story.append(Paragraph(
            "อ้างอิง: มยผ. 1332-57, ASCE 7-16, TIS 1301-2562",
            styles["ref"],
        ))

        # Extract seismic parameters from civil data or use defaults for Thailand
        if isinstance(civil_data, dict):
            seismic_zone = civil_data.get("seismic_zone", "Zone 2")
            pga = civil_data.get("pga_g", 0.20)
            sds = civil_data.get("sds_g", 0.50)
            sd1 = civil_data.get("sd1_g", 0.30)
            site_class = civil_data.get("site_class", "D — Stiff Soil")
        else:
            seismic_zone = "Zone 2"
            pga = 0.20
            sds = 0.50
            sd1 = 0.30
            site_class = "D — Stiff Soil"

        seismic_data: list[list[str]] = [
            ["Parameter", "Value", "Reference"],
            ["Seismic Zone", str(seismic_zone), "มยผ. 1332-57 §3.2"],
            ["PGA (Peak Ground Acceleration)", f"{pga:.2f}g", "ASCE 7-16 §11.8.3"],
            ["SDS (Short Period)", f"{sds:.2f}g", "ASCE 7-16 §11.4.4"],
            ["SD1 (1-Second Period)", f"{sd1:.2f}g", "ASCE 7-16 §11.4.4"],
            ["Site Class", site_class, "TIS 1301-2562"],
            ["Seismic Design Category", "C", "ASCE 7-16 Table 11.6-1"],
            ["Response Modification (R)", "5.0 (IMFs)", "ASCE 7-16 Table 12.2-1"],
        ]
        seismic_table = Table(seismic_data, colWidths=[55 * mm, 50 * mm, 55 * mm])
        seismic_table.setStyle(self._table_style())
        story.append(seismic_table)

        # ── 7. Standards Reference Summary ──────────────────────────────
        story.append(Spacer(1, 8 * mm))
        story.append(Paragraph("Applicable Standards", styles["h1"]))
        story.append(Spacer(1, 2 * mm))
        standards_lines = [
            "• มยผ. 1332-57: การออกแบบอาคารต้านทานแผ่นดินไหว (Seismic Design)",
            "•  มอก. 24-2559: มาตรฐานงานคอนกรีตเสริมเหล็ก (Reinforced Concrete)",
            "• TIS 1301-2562: แนวปฏิบัติการออกแบบต้านแผ่นดินไหว",
            "• ASCE 7-16: Minimum Design Loads for Buildings",
            "• ACI 318-19: Building Code Requirements for Structural Concrete",
            "• วสท. มาตรฐานกำลังอัดคอนกรีต (Thailand Concrete Standard)",
        ]
        for line in standards_lines:
            story.append(Paragraph(line, styles["ref"]))

        # ── Disclaimer ──────────────────────────────────────────────────
        story.append(Spacer(1, 20 * mm))
        story.append(Paragraph(self.get_disclaimer(), styles["small"]))
        story.append(Paragraph(
            "การคำนวณเบื้องต้น — ต้องตรวจสอบโดยวิศวกรโยธาที่มีใบอนุญาต",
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
                "total_dl_kn": round(total_dl, 2),
                "total_ll_kn": round(total_ll, 2),
                "column_count": column_count,
                "footing_size_m": round(footing_size, 2),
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
