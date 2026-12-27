"""C3 Load Combination PDF generator (Unified A4 Portrait Bilingual Report)."""

from __future__ import annotations

import io
import math
from typing import Any

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import CondPageBreak, Paragraph, SimpleDocTemplate, Spacer

from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    BORDER_SUBTLE,
    INK_PRIMARY,
    REPORT_MARGIN,
    REPORT_PAGE_SIZE,
    SLATE_HEADER,
    build_fullwidth_table,
    build_report_styles,
    humanize_status_label,
    make_report_page_decorator,
    short_audit_ref,
)
from app.services.generators.structural_basis_register import (
    ROOF_LOAD_HEADERS,
    floor_load_rows,
    roof_load_rows,
    standard_role,
)

# Legacy palette aliases kept for import compatibility
GOLD = colors.HexColor("#0F4C81")
TEXT = INK_PRIMARY
TEXT_MUTED = colors.HexColor("#4B5563")
GRID = BORDER_SUBTLE
HEADER_BG = SLATE_HEADER
HEADER_TEXT = colors.white


class LoadCombinationGenerator(BaseGenerator):
    """Generate C3 structural load combinations on unified A4 Portrait."""

    def document_code(self) -> str:
        return "C3"

    def document_name(self) -> str:
        return "Load Combinations"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        buf = io.BytesIO()
        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )
        is_prelim = self.is_preliminary(input_data.spec_json)
        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else "pass")
        ref_tag = short_audit_ref(header["audit_tag"])

        doc = SimpleDocTemplate(
            buf,
            pagesize=REPORT_PAGE_SIZE,
            topMargin=22 * mm,
            bottomMargin=20 * mm,
            leftMargin=REPORT_MARGIN,
            rightMargin=REPORT_MARGIN,
            title=f"รายการชุดแรงออกแบบโครงสร้าง C3 - {input_data.project_code}",
            author="SCAFFOLD",
            creator="SCAFFOLD",
            subject=header["audit_tag"],
        )
        styles = build_report_styles()
        story: list[Any] = []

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
            live_source = f"เกณฑ์น้ำหนักบรรทุกจรหลังคา ({roof_basis_id})"
            wind_source = f"แรงลมอ้างอิง ({roof_basis_id} · รอตรวจสอบสภาพพื้นที่)"
        else:
            roof_live_val = civil.get("roof_live_load_kn_m2")
            wind_val = civil.get("wind_load_kn_m2")
            roof_basis_id = None
            wind_status = "LEGACY_INPUT" if wind_val is not None else "PENDING"
            live_source = "ข้อมูลน้ำหนักจรหลังคาเดิม" if roof_live_val is not None else "รอข้อมูลน้ำหนักจรหลังคา"
            wind_source = "ข้อมูลแรงลมเดิม" if wind_val is not None else "รอข้อมูลแรงลมสนาม"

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
                else "รอข้อมูลพื้นที่"
            )
        )
        seismic_status_human = (
            "Site data required" if seismic_status == "NEEDS_SITE_DATA" else seismic_status.replace("_", " ")
        )
        if seismic_status in {"EXEMPT_LOW_RISE_HOUSE", "CATEGORY_A_NOT_REQUIRED"}:
            seismic_val_display, seismic_status_human = "ไม่ต้องคำนวณ", "Exempt, engineer to confirm"
        elif seismic_status == "PRELIMINARY_PROVINCE_BASIS":
            seismic_status_human = "Province basis, preliminary"
        seismic_source_text = (
            f"มยผ. 1301/1302-61 (DPT Seismic · {seismic_status_human})"
            if combos_v2 is not None
            else f"TIS 1301-2562 / ASCE 7-16 ({seismic_status_human})"
        )

        story.append(Paragraph("รายการชุดน้ำหนักบรรทุกออกแบบ (C3 Load Combinations)", styles["title"]))
        story.append(
            Paragraph(
                f"โครงการ: {header['project_name']} ({header['project_code']}) · มาตรฐานกฎกระทรวง พ.ศ. 2566 และ วสท.",
                styles["subtitle"],
            )
        )
        story.append(Spacer(1, 2 * mm))

        load_rows = [
            ["น้ำหนักบรรทุกคงที่ (Dead Load)", "D", self._fmt(civil.get("slab_dead_load_kn_m2"), 3.5), "kN/m2", "จากรายการคำนวณโครงสร้าง C1/STR-CALC"],
            [
                "น้ำหนักบรรทุกจร (Live Load)",
                "L",
                self._fmt(civil.get("live_load_kn_m2"), 2.0),
                "kN/m2",
                "กฎกระทรวง พ.ศ. 2566 (ที่จอดรถ 2.942 kN/m2)" if combos_v2 is not None else "อาคารพักอาศัยทั่วไป",
            ],
            ["Ordinary Roof Live", "Lr", self._fmt(roof_live_val), "kN/m2", f"น้ำหนักจรหลังคา · {live_source}"],
            ["Reference wind pressure", "W", self._fmt(wind_val), "kN/m2", f"แรงลมอ้างอิง · {wind_source}"],
            ["แรงแผ่นดินไหว (Seismic Load)", "E", seismic_val_display, "g / สถานะ" if combos_v2 is not None else "kN/m2", seismic_source_text],
        ]
        roof_rows = roof_load_rows(civil_v2)
        if (
            isinstance(civil_v2, dict)
            and isinstance(framing := civil_v2.get("framing"), dict)
            and framing.get("room_loads")
        ):
            floor_rows = floor_load_rows(civil_v2)
            used = ("จากน้ำหนักรายห้องใน STR-CALC ข้อ 5.3 รวมพื้นและวัสดุผิว ไม่รวมผนังและคาน",
                    "จากน้ำหนักรายห้องใน STR-CALC ข้อ 5.3 ค่าสูงเป็นที่จอดรถ" if any("วางบนดิน" in row[3] for row in floor_rows)
                    else "จากน้ำหนักรายห้องใน STR-CALC ข้อ 5.3")
            for position, source_text in enumerate(used):
                values = sorted(float(row[position + 1]) for row in floor_rows)
                load_rows[position][2] = (f"{values[0]:.2f}" if values[0] == values[-1]
                                          else f"{values[0]:.2f} ถึง {values[-1]:.2f}")
                load_rows[position][4] = source_text
        if roof_rows and roof_live_val is None:
            load_rows[2][2], load_rows[2][4] = "ดูรายผืน", "ค่าที่ใช้ตรวจแป อยู่ในตารางถัดไป"
        if roof_rows and wind_val is None:
            load_rows[3][2], load_rows[3][4] = "ดูรายผืน", "ค่าสมมติรายผืน อยู่ในตารางถัดไป รอแรงลมของที่ตั้ง"
        story.append(Paragraph("1. น้ำหนักบรรทุกพื้นฐานในการออกแบบ (Design Load Basis)", styles["h1"]))
        story.append(
            build_fullwidth_table(
                ["ประเภทแรง (Load Type)", "สัญลักษณ์", "ค่า (Value)", "หน่วย", "แหล่งอ้างอิง (Source)"],
                load_rows,
                col_ratios=[27, 13, 14, 11, 35],
                alignments=["LEFT", "CENTER", "RIGHT", "CENTER", "LEFT"],
                styles=styles,
            )
        )
        if isinstance(roof_inputs, dict):
            story.append(Spacer(1, 2 * mm))
            story.append(
                Paragraph(
                    "หมายเหตุ: แรงลมอ้างอิงใช้สำหรับการตรวจสอบโครงสร้างหลักของอาคาร ส่วนแรงลมกระทำบนผืนหลังคาและแปใช้เกณฑ์คำนวณเฉพาะส่วนหลังคา",
                    styles["muted"],
                )
            )
        if roof_rows:
            story.append(Spacer(1, 3 * mm))
            story.append(
                build_fullwidth_table(
                    ROOF_LOAD_HEADERS,
                    roof_rows,
                    col_ratios=[25, 15, 15, 15, 15, 15],
                    alignments=["LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT"],
                    styles=styles,
                )
            )
            story.append(Spacer(1, 1 * mm))
            story.append(Paragraph(
                "แรงบนผืนหลังคาเป็น kN/m² ใช้ตรวจแปในรอบนี้ ค่าลมเป็นค่าสมมติเบื้องต้น "
                "ถ้าคำนวณตามจังหวัด ค่านี้คือแรงเฉพาะที่มุมหลังคา จันทันและคานใช้แรงตามโซนของตัวเอง", styles["muted"],
            ))
        story.append(Spacer(1, 4 * mm))

        if combos_v2 is not None:
            combo_rows = [
                [
                    str(c_item["id"]),
                    f"[{c_item['limit_state']}] {c_item['formula']}",
                    str(c_item.get("clause_ref", "")),
                ]
                for c_item in combos_v2.get("combinations", [])
            ]
            story.append(Paragraph("2. ชุดน้ำหนักบรรทุกตามกฎกระทรวง พ.ศ. 2566 (SLS & ULS)", styles["h1"]))
            story.append(
                build_fullwidth_table(
                    ["รหัส", "สภาวะจำกัดและสมการ (Limit State / Formula)", "อ้างอิง / สถานะ (Reference)"],
                    combo_rows,
                    col_ratios=[11, 52, 37],
                    alignments=["CENTER", "LEFT", "LEFT"],
                    styles=styles,
                )
            )
            story.append(Spacer(1, 4 * mm))

            story.append(CondPageBreak(45 * mm))  # Keep the heading with its first rows.
            story.append(Paragraph("3. มาตรฐานวิศวกรรมอ้างอิง (Standards)", styles["h1"]))
            standards = [
                [str(st).replace(seismic_status, seismic_status_human), standard_role(str(st), seismic_status)]
                for st in combos_v2.get("standards", [])
            ]
            story.append(
                build_fullwidth_table(
                    ["มาตรฐาน (Standard)", "บทบาทการอ้างอิง (Role)"],
                    standards,
                    col_ratios=[58, 42],
                    alignments=["LEFT", "LEFT"],
                    styles=styles,
                )
            )
            combo_count = len(combos_v2.get("combinations", []))
            standards_meta = list(combos_v2.get("standards", []))
        else:
            combo_rows = [
                ["U1", "1.4D", "น้ำหนักคงที่ (Dead)"],
                ["U2", "1.2D + 1.6L + 0.5(Lr or R)", "น้ำหนักคงที่, น้ำหนักจร, หลังคา"],
                ["U3", "1.2D + 1.0W + 1.0L + 0.5(Lr or R)", "น้ำหนักคงที่, ลม, น้ำหนักจร"],
                ["U4", "1.2D + 1.0E + 1.0L", "น้ำหนักคงที่, แผ่นดินไหว, น้ำหนักจร"],
                ["U5", "0.9D + 1.0W", "น้ำหนักคงที่, แรงลมยก"],
                ["U6", "0.9D + 1.0E", "น้ำหนักคงที่, แรงแผ่นดินไหวยก"],
            ]
            story.append(Paragraph("2. ชุดน้ำหนักบรรทุกประลัย (U1-U6 Load Combinations)", styles["h1"]))
            story.append(
                build_fullwidth_table(
                    ["รหัส", "สมการประลัย (Strength Load Combination)", "องค์ประกอบแรง (Terms)"],
                    combo_rows,
                    col_ratios=[12, 54, 34],
                    alignments=["CENTER", "LEFT", "LEFT"],
                    styles=styles,
                )
            )
            story.append(Spacer(1, 4 * mm))

            story.append(Paragraph("3. มาตรฐานอ้างอิง (Standards)", styles["h1"]))
            standards = [
                ["ASCE 7-16", "มาตรฐานน้ำหนักบรรทุกออกแบบขั้นต่ำและชุดแรง"],
                ["TIS 1301-2562", "มาตรฐานการออกแบบต้านทานแผ่นดินไหว"],
                ["ACI 318-19", "มาตรฐานการออกแบบชิ้นส่วนคอนกรีตเสริมเหล็ก"],
            ]
            story.append(
                build_fullwidth_table(
                    ["มาตรฐาน (Standard)", "การใช้งาน (Use)"],
                    standards,
                    col_ratios=[30, 70],
                    alignments=["LEFT", "LEFT"],
                    styles=styles,
                )
            )
            combo_count = 6
            standards_meta = ["ASCE 7-16", "TIS 1301-2562", "ACI 318-19"]

        decorator = make_report_page_decorator(
            doc_code="C3",
            doc_title_th="รายการชุดน้ำหนักบรรทุกออกแบบ",
            project_name=header["project_name"],
            project_code=header["project_code"],
            short_ref=ref_tag,
            status_label=status_text,
        )
        doc.build(story, onFirstPage=decorator, onLaterPages=decorator)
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
                    "roof_planes": [dict(zip(("roof", "dead", "equipment", "live", "wind_down", "wind_uplift"), row,
                                             strict=True)) for row in roof_rows],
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
        return f"{number:.2f}" if number is not None else "รอข้อมูล"
