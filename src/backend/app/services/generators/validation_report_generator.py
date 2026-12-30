"""X2 Validation Report PDF Generator (Unified A4 Portrait Bilingual Report)."""

from __future__ import annotations

import io
import logging
from typing import Any

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from app.services.calculators.engineering_adjudication_register import (
    ADJUDICATION_HEADERS, CROSS_FILE_HEADERS, adjudication_table_rows, build_cross_file_reconciliation,
    build_engineer_adjudication_packets, cross_file_table_rows,
)
from app.services.calculators.roof_uplift_review import canopy_uplift_rows, uplift_review_items
from app.services.calculators.structural_document import foundation_failures
from app.services.calculators.sway_review import lateral_verdict, lateral_verdict_text
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.cover_sheet_content import DISCIPLINES, DOCUMENTS
from app.services.generators.document_labels import project_label, short_ids
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    INK_PRIMARY,
    REPORT_MARGIN,
    REPORT_PAGE_SIZE,
    STATUS_PASS_FG,
    STATUS_PRELIM_FG,
    STATUS_WARN_FG,
    build_fullwidth_table,
    build_kpi_card_row,
    build_report_styles,
    humanize_status_label,
    humanize_validation_rule,
    humanize_warning,
    make_report_page_decorator,
    short_audit_ref,
)
from app.services.generators.structural_basis_register import PENDING_HEADERS, pending_rows

logger = logging.getLogger("scaffold.generators.validation_report")

# Legacy palette exports kept for readability tests
GOLD = INK_PRIMARY
PANEL_BG = colors.white
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")
GREEN = STATUS_PASS_FG
RED = STATUS_WARN_FG
ORANGE = STATUS_PRELIM_FG
BLUE = colors.HexColor("#0F4C81")

_DISC_TH = {
    "ARCHITECTURE": "สถาปัตยกรรม (Architecture)",
    "ELECTRICAL": "ไฟฟ้า (Electrical)",
    "CIVIL": "โครงสร้าง (Civil)",
    "SANITARY": "สุขาภิบาล (Sanitary)",
    "GENERAL": "ทั่วไป (General)",
    "RCD_COMPLIANCE": "ความปลอดภัยไฟฟ้า (RCD)",
}


_DOCUMENT_SCOPE = {
    "A-00": "ปก สารบัญ สัญลักษณ์ และภาพสี่มุม",
    "A-11": "ขนาดบาน การยึด และรายละเอียดบันได",
    "A-12": "ภาพตัดจากแบบจำลองรอบนี้",
    "ASSUMPTION-REGISTER": "ค่าสมมติ ที่มาของราคา และสิ่งที่แทนค่าได้",
    "A-24": "ระยะเสาเอ็นและทับหลังรอบช่องเปิด",
    "A3": "ชนิด ขนาด และจำนวนประตู",
    "A4": "ชนิด ขนาด และจำนวนหน้าต่าง",
    "BOQ-ARCH": "ปริมาณและราคาสถาปัตยกรรม",
    "BOQ-DW": "ปริมาณและราคาประตูหน้าต่าง",
    "BOQ-CONC": "ปริมาณคอนกรีต เหล็ก และแบบหล่อ",
    "BOQ-ELEC": "ปริมาณและราคาไฟฟ้า",
    "BOQ-SAN": "ปริมาณและราคาสุขาภิบาล",
    "STR-CALC": "วัสดุ น้ำหนัก ฐานราก และแปหลังคา",
    "BIM-MODEL": "ชิ้นส่วนสามมิติและรหัสอ้างอิง",
    "OWNER-SUMMARY": "สรุปโครงการ และงบประมาณ",
    "FLR-PLAN-PDF": "ขนาดพื้นที่ห้อง มาตราส่วน และกริดเสา",
    "FLR-PLAN-DXF": "เลเยอร์มาตรฐานและพิกัด WCS",
    "A2": "ระดับพื้น FFL และความสูงหลังคา",
    "A6": "หน้าตัดผนัง พื้น บันได และหลังคา",
    "A7": "ความชัน พื้นที่ผืนหลังคา และชายคา",
    "SLD": "เมนเบรกเกอร์ และโครงสร้างวงจรไฟฟ้า",
    "LOAD-SCHEDULE": "วงจร เบรกเกอร์ ขนาดสาย และโหลด",
    "E3": "ตำแหน่งโคมไฟและสวิตช์แยกห้อง",
    "E4": "จุดปลั๊กไฟและวงจรกันดูด RCD",
    "PIPE-LAYOUT": "ขนาดท่อ ท่อแนวดิ่ง และความลาดเอียง",
    "FIXTURE-SCHEDULE": "รายการสุขภัณฑ์และหน่วย WSFU/DFU",
    "PUMP-CALC": "ความต้องการใช้น้ำ ถังสำรอง และปั๊ม",
    "C3": "ชุดแรงกฎกระทรวง พ.ศ. 2566 (S1-U6)",
    "C4": "ขนาดฐานราก แรงดิน และเหล็กเสริม",
    "REBAR-SCHEDULE": "รหัสชิ้นส่วนและน้ำหนักเหล็กเสริม",
    "X3": "ขอบเขตที่ดิน ระยะร่น และทิศหน้าบ้าน",
}

HEADING_ROOM = 45 * mm  # A section heading starts a new page unless the head and first row of its table fit too.


def _current_civil_note(rule: str, civil_v2: dict[str, Any]) -> str:
    """Reconcile historical assumptions with the frozen placement without dropping checks."""
    loads = civil_v2.get("equipment_loads") or {}
    units = (loads.get("hvac") or {}).get("units") or []
    if rule.startswith("HVAC outdoor unit roof load ") and units and all(
        u.get("placement") == "ground_bracket" for u in units
    ):
        return "คอยล์ร้อนตั้งบนฐานที่พื้น · ตรวจน้ำหนักและจุดรองรับที่ฐานแยกตาม V2"
    tank = loads.get("water_tank") or {}
    if rule.startswith("Water tank load ") and tank.get("placement") == "ground_pad":
        return rule.split(" — ")[0] + " · ถังตั้งบนพื้น ตรวจฐานรับน้ำหนักถังเต็มตาม V2"
    pads = civil_v2.get("foundations") or []
    if pads and rule.startswith(("Preliminary foundation bearing at ", "Preliminary foundation source alignment: ")):
        caps = sum(pad.get("foundation_type") == "pile_cap" for pad in pads)
        return (f"ฐานราก V2 รวม {len(pads)} ฐาน บนเสาเข็ม {caps} ฐาน · "
                "ตรวจผลสำรวจดิน แรงรายฐาน กำลังรับน้ำหนัก เหล็กเสริมและการทรุดตัวตาม C4 และ STR-CALC")
    if pads and rule.startswith("Draft grade-beam bearing screen: "):
        return "V1 เปรียบเทียบเท่านั้น · " + rule + " · ใช้ผลรายฐาน V2 ใน C4 และ STR-CALC"
    return rule


class ValidationReportGenerator(BaseGenerator):
    """Generate X2 Validation Report PDF on unified A4 Portrait."""

    def document_code(self) -> str:
        return "X2"

    def document_name(self) -> str:
        return "Validation Report (รายงานการตรวจสอบ)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate validation report PDF."""
        buf = io.BytesIO()
        is_prelim = self.is_preliminary(input_data.spec_json)
        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else "pass")
        ref_tag = short_audit_ref(str(input_data.design_run_id))

        doc = SimpleDocTemplate(
            buf,
            pagesize=REPORT_PAGE_SIZE,
            topMargin=22 * mm,
            bottomMargin=20 * mm,
            leftMargin=REPORT_MARGIN,
            rightMargin=REPORT_MARGIN,
            title=f"รายงานตรวจสอบความถูกต้องโครงการ - {input_data.project_code}",
            author="SCAFFOLD",
            creator="SCAFFOLD",
            subject=f"Design run {input_data.design_run_id}",
        )
        styles = build_report_styles()
        story: list[Any] = []

        # ── Build validation outcomes first so KPI banner can summarize at top ──
        rcd = input_data.calc_results.get("rcd_compliance", {})
        circuit_checks = rcd.get("circuit_checks") if isinstance(rcd, dict) else None

        calc_warnings: list[list[str]] = []
        seen_warnings: set[tuple[str, str]] = set()
        for discipline, data in input_data.calc_results.items():
            if isinstance(data, dict):
                warnings = data.get("warnings", [])
                if isinstance(warnings, list):
                    for w in warnings:
                        if isinstance(w, dict):
                            rule = str(w.get("rule", w.get("message", str(w))))
                            outcome = str(w.get("outcome", w.get("status", "INFO")))
                        else:
                            rule = str(w)
                            if discipline == "rcd_compliance" and isinstance(circuit_checks, list):
                                outcome = "FAIL" if rule.startswith("RCD violation (") else "WARNING"
                            else:
                                outcome = "INFO"
                        if discipline.lower() == "civil" and outcome.upper() == "INFO":
                            rule = _current_civil_note(rule, data.get("civil_v2") or {})
                        key = (discipline.upper(), rule.strip())
                        if key in seen_warnings:
                            continue
                        seen_warnings.add(key)
                        calc_warnings.append([discipline.upper(), humanize_warning(rule), outcome])

        rule_outcomes: list[list[str]] = []
        arch_data = input_data.calc_results.get("architecture", {})
        if isinstance(arch_data, dict):
            rule_outcomes.extend(
                [
                    ["Architecture", humanize_validation_rule("Room count >= 1"), "PASS" if len(input_data.rooms) >= 1 else "FAIL"],
                    ["Architecture", humanize_validation_rule("GFA calculation present"), "PASS" if arch_data.get("gfa_m2") else "FAIL"],
                    ["Architecture", humanize_validation_rule("All rooms have area_m2"), "PASS" if all(r.get("area_m2", 0) > 0 for r in arch_data.get("rooms", [])) else "WARNING"],
                ]
            )
        elec_data = input_data.calc_results.get("electrical", {})
        if isinstance(elec_data, dict):
            rule_outcomes.extend(
                [
                    ["Electrical", humanize_validation_rule("Main breaker defined"), "PASS" if elec_data.get("main_breaker_a", 0) > 0 else "FAIL"],
                    ["Electrical", humanize_validation_rule("Circuits populated"), "PASS" if len(elec_data.get("circuits", [])) > 0 else "WARNING"],
                    ["Electrical", humanize_validation_rule("Total demand calculated"), "PASS" if elec_data.get("total_demand_w", 0) > 0 else "FAIL"],
                ]
            )
        civil_data = input_data.calc_results.get("civil", {})
        if isinstance(civil_data, dict):
            failures = foundation_failures(civil_data.get("civil_v2") or {})
            rule_outcomes.extend(
                [
                    ["Civil", humanize_validation_rule("Dead load defined"), "PASS" if civil_data.get("slab_dead_load_kn_m2", 0) > 0 else "WARNING"],
                    ["Civil", humanize_validation_rule("Footing design present"), "FAIL" if failures else "PASS" if civil_data.get("footing", {}) else "WARNING"],
                    *(["Civil", f"ฐานราก {code} ไม่ผ่าน: {', '.join(reasons)}", "FAIL"] for code, reasons in failures.items()),
                ]
            )
            lateral = (civil_data.get("civil_v2") or {}).get("lateral_analysis")
            if lateral:
                outcome = {True: "PASS", False: "FAIL", None: "WARNING"}[lateral_verdict(lateral)["passed"]]
                rule_outcomes.append(["Civil", f"แรงด้านข้างและการเซ {lateral_verdict_text(lateral)}", outcome])
        geometry = (input_data.spec_json or {}).get("architecture_geometry") or {}
        ancillary = geometry.get("ancillary_geometry") or {}
        uplift_items = uplift_review_items(ancillary)
        rule_outcomes.extend(["Civil", f"{item[0]} {item[1]}", "WARNING"] for item in uplift_items)
        sanitary_data = input_data.calc_results.get("sanitary", {})
        if isinstance(sanitary_data, dict):
            rule_outcomes.extend(
                [
                    ["Sanitary", humanize_validation_rule("Fixture count > 0"), "PASS" if sanitary_data.get("fixture_count", 0) > 0 else "WARNING"],
                    ["Sanitary", humanize_validation_rule("DFU total computed"), "PASS" if sanitary_data.get("dfu_total", 0) > 0 else "WARNING"],
                    ["Sanitary", humanize_validation_rule("Daily demand estimated"), "PASS" if sanitary_data.get("daily_demand_l", 0) > 0 else "WARNING"],
                ]
            )

        actionable = [row for row in calc_warnings if row[2].upper() != "INFO"]
        informational = [row for row in calc_warnings if row[2].upper() == "INFO"]
        for disc, rule, outcome in [*actionable, *informational]:
            rule_outcomes.append([disc, rule, outcome[:20]])

        if not any(r[2] in ("FAIL", "WARNING", "INFO") for r in rule_outcomes):
            rule_outcomes.append(["General", "ตรวจสอบความครบถ้วนของผลคำนวณทุกงานระบบ (All Disciplines)", "INFO"])
            rule_outcomes.append(["General", "ตรวจสอบการตั้งค่าระบบโซลาร์เซลล์ (Solar Configuration)", "PASS" if input_data.has_solar else "INFO"])
            rule_outcomes.append(["General", "ตรวจสอบการตั้งค่าระบบอัดประจุยานยนต์ไฟฟ้า (EV Configuration)", "PASS" if input_data.has_ev else "INFO"])

        pass_count = sum(1 for r in rule_outcomes if r[2] == "PASS")
        fail_count = sum(1 for r in rule_outcomes if r[2] == "FAIL")
        warn_count = sum(1 for r in rule_outcomes if r[2] == "WARNING")
        info_count = sum(1 for r in rule_outcomes if r[2] == "INFO")

        # ── Title & Executive KPI Banner ──────────────────────────────────
        story.append(Paragraph("รายงานตรวจสอบความถูกต้องโครงการ (Validation Report)", styles["title"]))
        story.append(
            Paragraph(
                f"โครงการ: {project_label(input_data.project_name, input_data.project_code)} · เอกสารรหัส X2 · ตรวจสอบความครบถ้วนของเกณฑ์วิศวกรรมและเอกสารทั้งชุด",
                styles["subtitle"],
            )
        )
        story.append(
            build_kpi_card_row(
                [
                    ("รายการตรวจทั้งหมด", f"{len(rule_outcomes)} ข้อ", "ครอบคลุมทุกงานระบบ"),
                    ("ผ่านเกณฑ์ (PASS)", f"{pass_count} ข้อ", "มีผลคำนวณครบ"),
                    ("คำเตือน / รอข้อมูล", f"{warn_count + info_count} ข้อ", f"Warn {warn_count} · Info {info_count}"),
                    ("ไม่ผ่าน (FAIL)", f"{fail_count} ข้อ", "ต้องแก้ไขก่อนก่อสร้าง" if fail_count else "ไม่พบข้อผิดพลาดวิกฤต"),
                ]
            )
        )
        story.append(Spacer(1, 5 * mm))

        # ── 1. Project Summary ────────────────────────────────────────────
        story.append(Paragraph("1. ข้อมูลสรุปโครงการ (Project Summary)", styles["h1"]))
        solar_data = input_data.calc_results.get("solar", {})
        solar_intent = ""
        if isinstance(solar_data, dict):
            solar_intent = str(solar_data.get("intent") or "").strip().lower()
        if not solar_intent and isinstance(input_data.spec_json, dict):
            solar_spec = input_data.spec_json.get("solar") or {}
            if isinstance(solar_spec, dict):
                solar_intent = str(solar_spec.get("intent") or "").strip().lower()
        if input_data.has_solar or solar_intent == "installed":
            pv_kw = solar_data.get("pv_kw") if isinstance(solar_data, dict) else None
            solar_label = f"ติดตั้งระบบโซลาร์ ({float(pv_kw):.2f} kWp)" if pv_kw else "มีระบบโซลาร์ (Yes)"
        elif solar_intent == "ready":
            pv_kw = solar_data.get("pv_kw") if isinstance(solar_data, dict) else None
            panels = solar_data.get("panel_count") if isinstance(solar_data, dict) else None
            if pv_kw and panels:
                solar_label = f"รองรับการติดตั้งโซลาร์ ({float(pv_kw):.2f} kWp / {int(panels)} แผง)"
            elif pv_kw:
                solar_label = f"รองรับการติดตั้งโซลาร์ ({float(pv_kw):.2f} kWp)"
            else:
                solar_label = "รองรับโซลาร์ (PV Ready)"
        else:
            solar_label = "ไม่มี (No)"

        project_summary: list[list[Any]] = [
            ["ชื่อโครงการ (Project Name)", short_ids(input_data.project_name or "-")],
            ["รหัสโครงการ (Project Code)", short_ids(input_data.project_code or "-")],
            ["รุ่นข้อกำหนด (Spec Version)", f"v{input_data.spec_version}"],
            ["ขนาดแผ่นแบบมาตรฐาน (Drawing Sheet)", "A3 แนวนอน (420 × 297 มม.) / รายงาน A4 แนวตั้ง"],
            ["ระบบพลังงานแสงอาทิตย์ (Solar PV)", solar_label],
            ["จุดชาร์จรถยนต์ไฟฟ้า (EV Charger)", "มี (Yes)" if input_data.has_ev else "ไม่มี (No)"],
            ["จำนวนห้องทั้งหมด (Rooms)", f"{len(input_data.rooms)} ห้อง"],
        ]
        if isinstance(circuit_checks, list):
            failed = sum(check["status"] == "FAIL" for check in circuit_checks)
            status = (
                f"ตรวจแล้ว {len(circuit_checks)} วงจร / พบข้อสังเกต {failed} รายการ "
                f"({len(circuit_checks)} circuits assessed / {failed} findings)"
                if circuit_checks
                else "รอข้อมูลวงจรไฟฟ้า"
            )
            project_summary.append(["การตรวจอุปกรณ์ตัดไฟรั่ว (RCD Checks)", status])
            earthing = input_data.calc_results.get("earthing", {})
            if isinstance(earthing, dict):
                system = earthing.get("system_check") or {}
                rods = earthing.get("rod_count") or {}
                measured = system.get("resistance_ohm")
                target = rods.get("target_ohm")
                system_type = system.get("system_type")
                if isinstance(measured, (float, int)) and isinstance(target, (float, int)) and system_type:
                    project_summary.append(
                        [
                            "ระบบสายดิน (Earthing Design Basis)",
                            f"{system_type} / modeled {measured:g} ohm / design target ≤ {target:g} ohm",
                        ]
                    )

        story.append(
            build_fullwidth_table(
                ["หัวข้อ (Attribute)", "รายละเอียด (Value)"],
                project_summary,
                col_ratios=[36, 64],
                alignments=["LEFT", "LEFT"],
                styles=styles,
            )
        )
        story.append(Spacer(1, 5 * mm))

        # ── 2. Validation Rules Checked ──────────────────────────────────
        story.append(CondPageBreak(HEADING_ROOM))
        story.append(Paragraph("2. รายการตรวจสอบตามเกณฑ์วิศวกรรม (Validation Rules Checked)", styles["h1"]))
        formatted_rules = [
            [_DISC_TH.get(d.upper(), d), r, o]
            for d, r, o in rule_outcomes
        ]
        story.append(
            build_fullwidth_table(
                ["งานระบบ (Discipline)", "เกณฑ์ที่ตรวจสอบ (Rule Checked)", "ผล (Outcome)"],
                formatted_rules,
                col_ratios=[24, 62, 14],
                alignments=["LEFT", "LEFT", "CENTER"],
                styles=styles,
            )
        )
        story.append(Spacer(1, 5 * mm))

        # ── 3. Document Coverage Cross-Check ─────────────────────────────
        story.append(CondPageBreak(HEADING_ROOM))
        story.append(Paragraph("3. ทะเบียนเอกสารทั้งชุด (Document Register)", styles["h1"]))
        doc_coverage_rows: list[list[str]] = [
            [code, title, DISCIPLINES[letter], "เอกสารฉบับนี้" if code == "X2" else _DOCUMENT_SCOPE.get(code, "-")]
            for code, (letter, title) in DOCUMENTS.items()
        ]
        story.append(
            build_fullwidth_table(
                ["รหัส (Code)", "เอกสาร (Document)", "หมวด (Discipline)", "ข้อมูลหลักในแผ่น (Content)"],
                doc_coverage_rows,
                col_ratios=[20, 32, 16, 32],
                alignments=["LEFT", "LEFT", "LEFT", "LEFT"],
                styles=styles,
            )
        )
        story.append(Spacer(1, 5 * mm))

        compared = ("ใบนี้เทียบเฉพาะแรงยกคานริมโรงรถระหว่าง A7 กับจุดต่อใน STR-CALC จากค่าใน Run ไม่ได้เปรียบเทียบตัวเลขอื่นข้ามไฟล์ "
                    if canopy_uplift_rows(ancillary) else "ใบนี้ไม่ได้เปรียบเทียบตัวเลขข้ามไฟล์ ")
        structural = civil_data.get("civil_v2") if isinstance(civil_data, dict) else None
        reviewed = isinstance(structural, dict) and bool(structural.get("profile") and structural.get("framing"))
        if reviewed:
            compared = "ข้อ 3.2 เทียบค่าข้ามไฟล์เฉพาะเจ็ดเรื่องที่ระบุ ช่องที่ขึ้นว่าตรวจไม่ได้ไม่นับว่าผ่าน "
        story.append(Paragraph(
            f"ทุกแผ่นอ่านจาก Run เดียวกัน {compared}"
            "และผ่านเกณฑ์หมายถึงมีผลคำนวณครบ ไม่ใช่การรับรองของวิศวกร",
            styles["muted"],
        ))
        story.append(Spacer(1, 4 * mm))
        civil_v2 = civil_data.get("civil_v2") if isinstance(civil_data, dict) else None
        if isinstance(civil_v2, dict) and civil_v2.get("profile") and civil_v2.get("framing"):
            register = arch_data.get("roof_parameter_register") if isinstance(arch_data, dict) else None
            story.append(CondPageBreak(HEADING_ROOM))
            story.append(Paragraph("3.1 งานโครงสร้างที่ยังต้องยืนยัน (Open Structural Items)", styles["h1"]))
            story.append(
                build_fullwidth_table(
                    PENDING_HEADERS,
                    [*pending_rows(civil_v2, register), *uplift_items],
                    col_ratios=[26, 42, 32],
                    alignments=["LEFT", "LEFT", "LEFT"],
                    styles=styles,
                )
            )
            story.append(Spacer(1, 5 * mm))

        if reviewed:
            story.append(CondPageBreak(HEADING_ROOM))
            story.append(Paragraph("3.2 เทียบค่าข้ามไฟล์ (Cross-File Comparison)", styles["h1"]))
            story.append(build_fullwidth_table(
                CROSS_FILE_HEADERS, cross_file_table_rows(
                    build_cross_file_reconciliation(input_data, input_data.issued_files)),
                col_ratios=[13, 16, 18, 15, 16, 22], alignments=["LEFT"] * 6, styles=styles,
            ))
            story.append(Spacer(1, 5 * mm))
            story.append(CondPageBreak(HEADING_ROOM))
            story.append(Paragraph("3.3 รายการที่วิศวกรต้องตัดสิน (Engineer Decisions)", styles["h1"]))
            story.append(build_fullwidth_table(
                ADJUDICATION_HEADERS, adjudication_table_rows(build_engineer_adjudication_packets(input_data)),
                col_ratios=[12, 18, 28, 24, 18], alignments=["LEFT"] * 5, styles=styles,
            ))
            story.append(Paragraph("ทุกข้อคง HOLD จนวิศวกรลงคำตัดสิน ระบบไม่เลือกค่าแทน", styles["muted"]))
            story.append(Spacer(1, 5 * mm))

        # ── 4. Design Standards Cited ────────────────────────────────────
        story.append(CondPageBreak(HEADING_ROOM))
        story.append(Paragraph("4. มาตรฐานและกฎหมายอ้างอิง (Design Standards Cited)", styles["h1"]))
        standards_rows: list[list[str]] = [
            ["กฎกระทรวง 2566", "กฎกระทรวงกำหนดการรับน้ำหนักและความต้านทานของอาคาร", "โครงสร้าง (Civil)"],
            ["มยผ. 1301/1302-61", "มาตรฐานการออกแบบอาคาร ต้านทานการสั่นสะเทือนของแผ่นดินไหว", "โครงสร้าง (Civil)"],
            ["ACI 318-19 / วสท.", "มาตรฐานการออกแบบโครงสร้างคอนกรีตเสริมเหล็ก", "โครงสร้าง (Civil)"],
            ["TIS 24-2559 / TIS 20-2559", "มอก. เหล็กข้ออ้อย และ มอก. เหล็กเส้นกลม สำหรับเสริมคอนกรีต", "โครงสร้าง (Civil)"],
            ["วสท. 2001-56 / IEC 60898", "มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทยและเบรกเกอร์", "ไฟฟ้า (Electrical)"],
            ["วสท. สุขาภิบาล", "มาตรฐานการติดตั้งระบบประปาและระบายน้ำภายในอาคาร", "สุขาภิบาล (Sanitary)"],
            ["ISO 216 (A3/A4)", "มาตรฐานขนาดกระดาษแบบก่อสร้าง A3 และรายงาน A4", "ทั่วไป (General)"],
        ]
        story.append(
            build_fullwidth_table(
                ["มาตรฐาน (Standard)", "ชื่อมาตรฐาน (Title)", "หมวดงาน (Discipline)"],
                standards_rows,
                col_ratios=[26, 52, 22],
                alignments=["LEFT", "LEFT", "LEFT"],
                styles=styles,
            )
        )
        story.append(Spacer(1, 5 * mm))

        # ── 5. Summary ───────────────────────────────────────────────────
        # The five-row summary must travel with its heading.
        summary = [
            Paragraph("5. สรุปผลการตรวจสอบ (Validation Summary)", styles["h1"]),
            build_fullwidth_table(
                ["สถานะ (Outcome)", "จำนวนรายการ (Count)"],
                [
                    ["ผ่านเกณฑ์ (PASS)", str(pass_count)],
                    ["ไม่ผ่านเกณฑ์ (FAIL)", str(fail_count)],
                    ["คำเตือน (WARNING)", str(warn_count)],
                    ["ข้อมูลประกอบ (INFO)", str(info_count)],
                    ["รวมเกณฑ์ที่ตรวจสอบทั้งหมด (Total Rules Checked)", str(len(rule_outcomes))],
                ],
                col_ratios=[72, 28],
                alignments=["LEFT", "RIGHT"],
                bold_last_row=True,
                styles=styles,
            ),
        ]
        story.append(KeepTogether(summary))

        decorator = make_report_page_decorator(
            doc_code="X2",
            doc_title_th="รายงานตรวจสอบความถูกต้องโครงการ",
            project_name=input_data.project_name,
            project_code=input_data.project_code,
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
                "total_rules": len(rule_outcomes),
                "pass_count": pass_count,
                "fail_count": fail_count,
                "warn_count": warn_count,
                "standards_count": len(standards_rows),
            },
        )
