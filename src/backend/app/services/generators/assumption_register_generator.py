"""Companion Assumption, Price Basis & Editable Parameter Register PDF (>= 2 Pages).

Implements the BIM124 companion specification:
- Page 1 (Human Reader View): Plain-Thai summary of active defaults & assumptions in this Run,
  the 4-tier pricing hierarchy, reconciled whole-house total, included/excluded scope rows
  (with bundle pointers preventing double-counting), separation of Engineering HOLD from
  provisional budget estimation, and what the customer can replace per project.
- Page 2+ (Human & AI Copyable Table): Selectable text table with stable IDs, value & unit,
  source/edition/date/VAT basis, replacement slot/options, canonical Run input JSON path,
  and calculations/sheets to regenerate on change. Expands across pages automatically.
- Embedded JSON Attachment: Attaches `scaffold-assumptions-v1.json` inside the same PDF
  (PDF/A-3b Associated File) and prints a verifiable JSON manifest anchor on the final page.
"""

from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
import io
import json
from typing import Any
import uuid
from xml.sax.saxutils import escape

from pypdf import PdfReader
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

from app.services.calculators.boq_budget import build_budget
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.document_labels import project_label
from app.services.generators.estimate_review import _assumption_document, estimate_review
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    REPORT_MARGIN,
    REPORT_PAGE_SIZE,
    REPORT_PRINTABLE_W,
    build_fullwidth_table,
    build_kpi_card_row,
    build_report_styles,
    make_report_page_decorator,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

EMBEDDED_JSON_FILENAME = "scaffold-assumptions-v1.json"


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, uuid.UUID):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def resolve_complete_review(input_data: GeneratorInput) -> dict[str, Any]:
    """Run estimate_review and synthesize boq_budget on-the-fly when comparable_pricing_version=1 is active."""
    is_comp = bool((input_data.spec_json or {}).get("comparable_pricing_version"))
    review = estimate_review(input_data, include_supplement=is_comp)
    if (
        review.get("boq_budget") is None
        and is_comp
        and not (input_data.spec_json or {}).get("engineer_overrides")
        and not review.get("conflicts")
        and not review.get("unmatched_ids")
    ):
        computed = build_budget(input_data, review)
        if computed:
            review = {**review, "boq_budget": computed}
            if computed.get("pricing_summary"):
                review["assumption_document"] = _assumption_document(review)
    return review


def _unwrap(val: Any) -> Any:
    if isinstance(val, dict) and "value" in val:
        return val["value"]
    return val


def build_assumption_register_payload(input_data: GeneratorInput) -> dict[str, Any]:
    """Assemble the complete human + AI assumption & price register bound to a single Run."""
    spec = input_data.spec_json or {}
    calc = input_data.calc_results or {}
    has_boq = bool((calc.get("boq") or {}).get("items") and spec.get("architecture_geometry"))
    review = resolve_complete_review(input_data) if has_boq else {
        "edition": "none",
        "priced_count": len(input_data.boq_items or []),
        "priced_total_thb": sum(float(r.get("total_price_thb") or 0.0) for r in (input_data.boq_items or [])),
        "prices": [],
        "pending": [],
        "scope": [],
        "boq_budget": None,
        "assumption_document": None,
    }
    budget = review.get("boq_budget") or {}
    summary = budget.get("pricing_summary") or {}
    companion = review.get("assumption_document") or {}

    # 1. Core Run Design & Site Assumptions
    site = spec.get("site") if isinstance(spec.get("site"), dict) else {}
    lot_sqw = _unwrap(spec.get("land_area_sqw")) or _unwrap(site.get("area_sqw"))
    ground_m = _unwrap(site.get("ground_level_m"))
    if ground_m is None:
        arch_geom = spec.get("architecture_geometry") or {}
        floors = arch_geom.get("floors") or []
        if floors:
            f0 = min(floors, key=lambda f: int(f.get("floor_number", 1)))
            ground_m = round(float(f0.get("level_z_m", 0.0)) - float(f0.get("slab_thickness_m", 0.15)), 3)
        else:
            ground_m = -0.15

    civil_v2 = (calc.get("civil") or {}).get("civil_v2") or {}
    profile = civil_v2.get("profile") or {}
    soil = profile.get("soil") or {}
    soil_kpa = soil.get("allowable_bearing_kpa", 50.0)
    foundations = civil_v2.get("foundations") or []
    pile_count = int(round(sum(float(f.get("pile_count") or 0) for f in foundations)))
    pile_loads = sorted({round(float(f["pile_safe_load_kn"]), 2) for f in foundations if f.get("pile_safe_load_kn")})

    parameter_rows: list[dict[str, Any]] = [
        {
            "id": "PARAM-SITE-LOT-AREA",
            "category": "site",
            "name_th": "ขนาดแปลงที่ดินตั้งต้น",
            "value": lot_sqw if lot_sqw is not None else "auto_envelope",
            "unit": "sq.w." if lot_sqw is not None else "mode",
            "tier": "OWNER_DEFAULT",
            "source": "SCAFFOLD Owner Site Default / Brief",
            "version": f"spec-v{input_data.spec_version}",
            "effective_date": "2026-12-30",
            "vat_basis": "N/A",
            "replaceable_options": "ขนาดที่ดินจริงตามโฉนด (ตร.ว.) และระยะแนวเขต",
            "source_field": "spec_json.site.area_sqw",
            "affected_outputs": ["X3", "FLR-PLAN-PDF", "PIPE-LAYOUT", "BOQ-SAN"],
        },
        {
            "id": "PARAM-SITE-GROUND-DATUM",
            "category": "site",
            "name_th": "ระดับดินอ้างอิงเทียบพื้นชั้นล่าง (GL vs FFL)",
            "value": ground_m,
            "unit": "m",
            "tier": "OWNER_DEFAULT",
            "source": "SCAFFOLD Datum Default (รอค่าระดับสำรวจจริง)",
            "version": f"spec-v{input_data.spec_version}",
            "effective_date": "2026-12-30",
            "vat_basis": "N/A",
            "replaceable_options": "ค่าระดับถนนและระดับดินสำรวจจริง (ม. รทก. หรือเทียบ ±0.000)",
            "source_field": "spec_json.site.ground_level_m",
            "affected_outputs": ["A2", "A6", "X3", "A-11", "PIPE-LAYOUT", "BIM-MODEL"],
        },
        {
            "id": "PARAM-SOIL-BEARING",
            "category": "structural",
            "name_th": "กำลังรับน้ำหนักดินและฐานรากเสาเข็มสมมติ",
            "value": f"{soil_kpa:g} kPa · เข็ม {pile_count} ต้น"
            + (f" ({', '.join(f'{v:g}' for v in pile_loads)} kN/ต้น)" if pile_loads else ""),
            "unit": "kPa / pile",
            "tier": "ASSUMED_HOLD",
            "source": str(soil.get("basis") or "Bangkok soft-clay preliminary profile (รอผลเจาะสำรวจดิน)"),
            "version": "civil_v2",
            "effective_date": "2026-12-30",
            "vat_basis": "N/A",
            "replaceable_options": "ผลเจาะสำรวจดิน (Boring Log) และกำลังรับน้ำหนักเสาเข็มที่วิศวกรรับรอง",
            "source_field": "spec_json.civil.soil_allowable_bearing_kpa",
            "affected_outputs": ["C4", "STR-CALC", "REBAR-SCHEDULE", "BOQ-CONC", "X2"],
        },
        {
            "id": "PARAM-CEIL-FINISH-SPLIT",
            "category": "architecture",
            "name_th": "ระบบฝ้าเพดานแยกส่วนแห้ง (CF1) ห้องชื้น (CF1-M) และภายนอก (CF2)",
            "value": "CF1=CEIL-GYP9-STD · CF1-M=CEIL-GYP9-MOIST · CF2=CEIL-FC4-VENTED",
            "unit": "m2",
            "tier": "OWNER_DEFAULT",
            "source": "OBEC FY2570 Public Construction Price Reference",
            "version": str((spec.get("ceiling_price_reference") or {}).get("version") or "fy2570-v1"),
            "effective_date": "2026-10-01",
            "vat_basis": "VAT_EXCLUDED",
            "replaceable_options": "เปลี่ยนชนิดแผ่นฝ้า/โครงคร่าว หรือระบุราคาต่อ ตร.ม. เฉพาะโครงการ",
            "source_field": "spec_json.architecture.ceiling_finishes",
            "affected_outputs": ["E3", "BOQ-ARCH", "OWNER-SUMMARY"],
        },
    ]

    # 2. All Priced & Comparable Rows (ungrouped per reference so AI can trace exact source_field)
    price_rows: list[dict[str, Any]] = []
    for item in review.get("prices") or ():
        price_rows.append({
            "id": str(item["ref"]),
            "code": str(item.get("code") or item["ref"]),
            "name_th": str(item.get("name") or item["ref"]),
            "quantity": item["quantity"],
            "unit": str(item["unit"]),
            "material_thb": item.get("material_thb"),
            "labor_thb": item.get("labor_thb"),
            "unit_price_thb": item.get("unit_price_thb"),
            "total_price_thb": item["amount"],
            "tier": "PROJECT_PRICE",
            "vat_basis": str(item.get("vat_basis") or "VAT_EXCLUDED"),
            "source": str(item.get("source") or "Project catalog snapshot"),
            "version": str(item.get("version") or review.get("edition") or "-"),
            "effective_date": str(item.get("effective_date") or "2026-12-29"),
            "source_field": f"boq_items[quantity_evidence_id={item['ref']}].unit_price_thb",
            "replaceable_options": "แทนด้วยใบเสนอราคาผู้รับเหมา (ตรวจหน่วย วันที่ และ VAT)",
            "affected_outputs": ["BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC", "BOQ-DW", "OWNER-SUMMARY"],
        })

    for item in budget.get("items") or ():
        price_rows.append({
            "id": str(item["ref"]),
            "code": str(item["code"]),
            "name_th": str(item["name"]),
            "quantity": item["quantity"],
            "unit": str(item["unit"]),
            "material_thb": item["material_thb"],
            "labor_thb": item["labor_thb"],
            "unit_price_thb": item["unit_price_thb"],
            "total_price_thb": item["total_price_thb"],
            "tier": str(item.get("pricing_tier") or "AUTO_COMPARABLE"),
            "vat_basis": str(item["vat_basis"]),
            "source": str(item["source"]),
            "version": str(item["version"]),
            "effective_date": "2026-10-01",
            "basis": str(item.get("basis") or ""),
            "source_field": f"spec_json.project_price_overrides[{item['ref']}]",
            "replaceable_options": f"แทนราคาต่อหน่วย ({item['unit']}) พร้อมระบุ VAT_INCLUDED หรือ VAT_EXCLUDED",
            "affected_outputs": ["BOQ-ARCH", "OWNER-SUMMARY", "ASSUMPTION-REGISTER"],
        })

    scope_disclosures: list[dict[str, Any]] = []
    for srow in review.get("scope") or ():
        if srow.get("status") in {"INCLUDED", "EXCLUDED", "NOT_APPLICABLE"}:
            scope_disclosures.append({
                "id": str(srow["ref"]),
                "name_th": str(srow["name"]),
                "quantity": srow.get("quantity", 0),
                "unit": str(srow.get("unit") or "-"),
                "status": str(srow["status"]),
                "reason": str(srow.get("reason") or ""),
                "source_ids": list(srow.get("source_ids") or ()),
            })

    return {
        "schema": "scaffold.assumption_register/1",
        "status_lock": "PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD",
        "not_a_vendor_quotation": True,
        "project": {
            "project_name": input_data.project_name or "-",
            "project_code": input_data.project_code or "-",
            "design_run_id": str(input_data.design_run_id),
            "spec_id": str(input_data.spec_id or ""),
            "spec_version": input_data.spec_version,
        },
        "pricing_hierarchy": [
            "1. PROJECT_PRICE — ราคาที่ลูกค้ากำหนดไว้เฉพาะโครงการนั้น",
            "2. OWNER_DEFAULT — ราคาตั้งต้นของเจ้าของระบบ SCAFFOLD ตามรุ่น",
            "3. AUTO_COMPARABLE — ราคาเทียบอัตโนมัติที่สเปกและหน่วยสอดคล้องกัน",
            "4. CATEGORY_ALLOWANCE — ต้นทุนย่อยวัสดุ+ค่าแรง หรือวงเงินเผื่อประจำหมวด",
        ],
        "budget_overview": {
            "edition": review.get("edition"),
            "project_priced_count": len(review.get("prices") or ()),
            "project_total_thb": budget.get("project_total_thb", review.get("priced_total_thb", 0.0)),
            "supplement_item_count": len(budget.get("items") or ()),
            "supplement_subtotal_thb": budget.get("subtotal_thb", 0.0),
            "supplement_vat_thb": budget.get("vat_thb", 0.0),
            "whole_house_total_thb": budget.get("budget_total_thb", review.get("priced_total_thb", 0.0)),
            "unmatched_count": len(budget.get("unmatched") or ()),
            "pile_reconciliation": summary.get("pile_reconciliation"),
            "ceiling_split": summary.get("ceiling_split"),
            "roof_steel_reconciliation": summary.get("roof_steel_reconciliation"),
        },
        "parameters": parameter_rows,
        "price_register": price_rows,
        "scope_disclosures": scope_disclosures,
        "moved_main_doc_phrases_count": len(companion.get("print_changes") or ()),
        "moved_main_doc_phrases": list(companion.get("print_changes") or ()),
    }


class AssumptionRegisterGenerator(BaseGenerator):
    """Generate the >= 2-page Human + AI Companion Assumption & Price Basis PDF."""

    def document_code(self) -> str:
        return "ASSUMPTION-REGISTER"

    def document_name(self) -> str:
        return "เอกสารประกอบค่าสมมติ ฐานราคา และรหัสแทนค่า (Human & AI Register)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        payload = build_assumption_register_payload(input_data)
        json_bytes = json.dumps(
            payload, ensure_ascii=False, indent=2, sort_keys=True, default=_json_default,
        ).encode("utf-8")
        json_sha256 = sha256(json_bytes).hexdigest()

        buf = io.BytesIO()
        decorator = make_report_page_decorator(
            doc_code="ASSUMPTION-REGISTER",
            doc_title_th="เอกสารประกอบค่าสมมติ ฐานราคา และรหัสแทนค่า (Human & AI Register)",
            project_name=input_data.project_name or "โครงการบ้านพักอาศัย",
            project_code=input_data.project_code or "-",
            short_ref=short_audit_ref(str(input_data.design_run_id)),
            status_label="PRELIMINARY · Engineering HOLD",
        )
        doc = SimpleDocTemplate(
            buf,
            pagesize=REPORT_PAGE_SIZE,
            topMargin=22 * mm,
            bottomMargin=18 * mm,
            leftMargin=REPORT_MARGIN,
            rightMargin=REPORT_MARGIN,
        )
        doc.title = f"Assumption & Price Register - {input_data.project_code or 'SCAFFOLD'}"
        doc.author = "SCAFFOLD"
        doc.subject = f"run-{input_data.design_run_id} schema=scaffold.assumption_register/1"

        base_styles = build_report_styles()
        font_reg = get_pdf_font_name(bold=False)
        font_bold = get_pdf_font_name(bold=True)
        compact_td = ParagraphStyle(
            "CompactTD",
            parent=base_styles["td"],
            fontName=font_reg,
            fontSize=7.5,
            leading=10.0,
            alignment=TA_LEFT,
        )
        mono_style = ParagraphStyle(
            "JSONAnchor",
            parent=base_styles["muted"],
            fontName=font_reg,
            fontSize=7.5,
            leading=10.0,
            alignment=TA_LEFT,
        )
        section_style = ParagraphStyle(
            "AssumptionSection",
            fontName=font_bold,
            fontSize=10.5,
            leading=14,
            textColor=ACCENT_NAVY,
            spaceBefore=2 * mm,
            spaceAfter=1.5 * mm,
        )

        ov = payload["budget_overview"]
        whole_total = float(ov["whole_house_total_thb"] or 0.0)
        proj_total = float(ov["project_total_thb"] or 0.0)
        supp_total = float(ov["supplement_subtotal_thb"] or 0.0)
        supp_vat = float(ov["supplement_vat_thb"] or 0.0)
        pile_rec = ov.get("pile_reconciliation") or {}

        story: list[Any] = []

        # ── PAGE 1: FOR HUMAN READERS (สำหรับเจ้าของโครงการและทีมตรวจ) ──
        story.append(Paragraph("เอกสารประกอบค่าสมมติ ฐานราคา และทางเลือกแทนค่าเฉพาะโครงการ", base_styles["title"]))
        story.append(Paragraph(
            f"โครงการ: {escape(project_label(input_data.project_name or '-', input_data.project_code or '-'))} · "
            f"Run: {escape(str(input_data.design_run_id))} · รุ่นสเปก v{input_data.spec_version} · "
            "สถานะ: PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD",
            base_styles["subtitle"],
        ))
        story.append(build_kpi_card_row(
            [
                ("งบรวมเต็มขอบเขต", f"{whole_total:,.2f} บ.", "รวม VAT ครั้งเดียว ไม่ใช่ใบเสนอราคาจริง"),
                ("ราคาโครงการตั้งต้น", f"{proj_total:,.2f} บ.", f"{ov['project_priced_count']} รายการหลัก"),
                ("ราคาเทียบและค่าตั้งต้น", f"{supp_total + supp_vat:,.2f} บ.", f"{ov['supplement_item_count']} รายการ (รวม VAT {supp_vat:,.2f})"),
                ("รายการขาดราคา", f"{ov['unmatched_count']} รายการ", "ต้องเป็น 0 ในชุดส่งมอบ"),
            ],
            total_width=REPORT_PRINTABLE_W,
        ))
        story.append(Spacer(1, 2.5 * mm))

        story.append(Paragraph("1. หลักการเลือกใช้ค่าตั้งต้นและลำดับฐานราคา (สำหรับผู้อ่าน)", section_style))
        story.append(Paragraph(
            "เอกสารหลักและ BOQ แสดงยอดงบประมาณเต็มขอบเขตตั้งแต่ครั้งแรกโดยไม่ทิ้งช่องว่าง ไม่ใส่ศูนย์แทนราคาที่ขาด "
            "และไม่แสดงข้อความรอยืนยันในเล่มหลัก โดยรวบรวมที่มาของค่าสมมติและราคาเทียบทั้งหมดไว้ในไฟล์ประกอบนี้ตามลำดับ: "
            "(1) ราคาที่ลูกค้ากำหนดเฉพาะโครงการ → (2) ราคาตั้งต้นของเจ้าของระบบ SCAFFOLD → "
            "(3) ราคาเทียบอัตโนมัติที่สเปกและหน่วยสอดคล้องกัน → (4) ต้นทุนย่อยวัสดุและค่าแรงหรือวงเงินเผื่อประจำหมวด "
            "ทั้งนี้ ราคาเทียบใช้เพื่อตั้งงบเบื้องต้นเท่านั้น ไม่เปลี่ยนสเปกทางวิศวกรรมและไม่ใช่ใบเสนอราคาผู้รับเหมา",
            base_styles["body"],
        ))

        story.append(Paragraph("2. สรุปค่าสมมติหลักที่ใช้ในรอบการออกแบบนี้", section_style))
        human_param_rows = [
            [
                Paragraph(escape(p["name_th"]), compact_td),
                Paragraph(escape(f"{p['value']} ({p['unit']})"), compact_td),
                Paragraph(escape(p["source"]), compact_td),
                Paragraph(escape(p["replaceable_options"]), compact_td),
            ]
            for p in payload["parameters"]
        ]
        story.append(build_fullwidth_table(
            ["หมวดค่าสมมติ", "ค่าที่ใช้จริงใน Run", "แหล่งที่มาและเหตุผล", "สิ่งที่ลูกค้าแทนค่าได้"],
            human_param_rows,
            col_ratios=[0.24, 0.22, 0.26, 0.28],
            total_width=REPORT_PRINTABLE_W,
            styles=base_styles,
        ))

        if pile_rec:
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph("3. การกระทบยอดเสาเข็ม งานฝ้า และรายการรวมในชุด (ป้องกันนับซ้ำ)", section_style))
            story.append(Paragraph(
                f"• เสาเข็มตามฐานรากจริง: {pile_rec.get('foundations_pile_count', 0)} ต้น "
                f"(คิดในรายการโครงการแล้ว {pile_rec.get('project_billed_count', 0)} ต้น · "
                f"ตั้งราคาเทียบในงบ {pile_rec.get('unbilled_priced_count', 0)} ต้น = "
                f"{float(pile_rec.get('unbilled_total_thb') or 0.0):,.2f} บาทก่อนภาษี · "
                f"คิดค่าตอกครั้งเดียว ไม่บวกซ้ำ: {'ผ่าน' if pile_rec.get('double_count_prevented') else 'ตรวจพบส่วนเกิน'})",
                base_styles["body"],
            ))

        if payload["scope_disclosures"]:
            scope_rows = [
                [
                    Paragraph(escape(s["id"]), compact_td),
                    Paragraph(escape(s["name_th"]), compact_td),
                    Paragraph(
                        escape(f"{float(s['quantity']):g} {s['unit']}" if s.get("quantity") is not None else "-"),
                        compact_td,
                    ),
                    Paragraph(escape(s["status"]), compact_td),
                    Paragraph(escape(s["reason"]), compact_td),
                ]
                for s in payload["scope_disclosures"]
            ]
            story.append(Spacer(1, 1.5 * mm))
            story.append(build_fullwidth_table(
                ["รหัสอ้างอิง", "รายการขอบเขต", "ปริมาณ", "สถานะ", "เหตุผล / แถวที่รวมราคาไว้แล้ว"],
                scope_rows,
                col_ratios=[0.18, 0.22, 0.12, 0.14, 0.34],
                total_width=REPORT_PRINTABLE_W,
                styles=base_styles,
            ))

        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph("4. วิธีแก้ไขเมื่อลูกค้ามีข้อมูลที่ดินหรือราคาจริงเฉพาะโครงการ", section_style))
        story.append(Paragraph(
            "เมื่อลูกค้ามีราคาผู้รับเหมาหรือข้อมูลสำรวจที่ดินจริง ระบบจะบันทึกเฉพาะโครงการนั้น (ตรวจความตรงกันของหน่วย วันที่ และภาษี) "
            "และแสดงผลต่างก่อนสร้าง Run รุ่นใหม่โดยเก็บผล Run เดิมไว้ไม่เขียนทับ: "
            "การเปลี่ยนราคาอย่างเดียวจะไม่เปลี่ยนรูปทรงบ้าน ส่วนการเปลี่ยนขนาดแปลงหรือระดับดินจะทวนผัง ระยะ ระดับ และปริมาณใหม่ทั้งหมด",
            base_styles["body"],
        ))

        # ── PAGE 2+: COPYABLE TEXT TABLE FOR HUMANS & AI ─────────────────
        story.append(PageBreak())
        story.append(Paragraph(
            "ทะเบียนรหัสคงที่ ตำแหน่งข้อมูลต้นทาง และฐานราคา (สำหรับคนและ AI คัดลอก/แทนค่า)",
            base_styles["h1"],
        ))
        story.append(Paragraph(
            f"ไฟล์ JSON แนบภายใน PDF เดียวกัน: {EMBEDDED_JSON_FILENAME} · SHA-256: {json_sha256} · "
            f"ข้อความที่ย้ายออกจากเล่มหลัก: {payload['moved_main_doc_phrases_count']} จุด",
            base_styles["muted"],
        ))
        story.append(Spacer(1, 2 * mm))

        id_td = ParagraphStyle(
            "CompactID",
            parent=compact_td,
            fontName=font_bold,
            fontSize=6.4,
            leading=8.8,
        )
        ai_table_rows: list[list[Any]] = []
        for p in payload["parameters"]:
            ai_table_rows.append([
                Paragraph(escape(str(p["id"])), id_td),
                Paragraph(escape(str(p["name_th"])), compact_td),
                Paragraph(escape(f"{p['value']} {p['unit']}"), compact_td),
                Paragraph(escape(f"{p['tier']} · {p['source']} · {p['version']} ({p['effective_date']})"), compact_td),
                Paragraph(escape(str(p["source_field"])), compact_td),
                Paragraph(escape(", ".join(p["affected_outputs"])), compact_td),
            ])
        for r in payload["price_register"]:
            rate_str = (
                f"{float(r['quantity']):g} {r['unit']} @ {float(r['unit_price_thb']):,.2f} = "
                f"{float(r['total_price_thb']):,.2f} THB"
                if r.get("unit_price_thb") is not None
                else f"{float(r['quantity']):g} {r['unit']} = {float(r['total_price_thb']):,.2f} THB"
            )
            src_str = f"{r['tier']} · {r['code']} · {r['vat_basis']} · {r['source']} ({r['version']} · {r['effective_date']})"
            ai_table_rows.append([
                Paragraph(escape(str(r["id"])), id_td),
                Paragraph(escape(str(r["name_th"])), compact_td),
                Paragraph(escape(rate_str), compact_td),
                Paragraph(escape(src_str), compact_td),
                Paragraph(escape(str(r["source_field"])), compact_td),
                Paragraph(escape(", ".join(r["affected_outputs"])), compact_td),
            ])

        story.append(build_fullwidth_table(
            [
                "รหัสคงที่ (ID)",
                "รายการ / พารามิเตอร์",
                "ค่า หน่วย และยอดที่ใช้",
                "ที่มา · รุ่น · วันที่ · VAT",
                "ช่องข้อมูลต้นทาง (Source Path)",
                "แผ่นที่ออกใหม่",
            ],
            ai_table_rows,
            col_ratios=[0.23, 0.17, 0.16, 0.19, 0.15, 0.10],
            total_width=REPORT_PRINTABLE_W,
            styles=base_styles,
        ))

        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph("AI Machine-Readable Manifest Anchor (Text + Embedded PDF/A-3 Attachment)", section_style))
        compact_anchor = json.dumps(
            {
                "schema": payload["schema"],
                "design_run_id": payload["project"]["design_run_id"],
                "embedded_file": EMBEDDED_JSON_FILENAME,
                "embedded_sha256": json_sha256,
                "whole_house_total_thb": whole_total,
                "parameter_count": len(payload["parameters"]),
                "price_row_count": len(payload["price_register"]),
                "unmatched_count": ov["unmatched_count"],
                "status_lock": payload["status_lock"],
            },
            ensure_ascii=False,
        )
        story.append(Paragraph(escape(compact_anchor), mono_style))

        doc.build(story, onFirstPage=decorator, onLaterPages=decorator)
        buf.seek(0)
        content = finalize_archival_pdf(
            buf.getvalue(),
            embedded_files={EMBEDDED_JSON_FILENAME: ("application/json", json_bytes)},
        )
        page_count = len(PdfReader(io.BytesIO(content)).pages)
        if page_count < 2:
            raise ValueError(f"ASSUMPTION-REGISTER must contain at least 2 pages, got {page_count}")

        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format=self.file_format(),
            content=content,
            file_size_bytes=len(content),
            metadata={
                "schema": payload["schema"],
                "page_count": page_count,
                "embedded_json_filename": EMBEDDED_JSON_FILENAME,
                "embedded_json_sha256": json_sha256,
                "whole_house_total_thb": whole_total,
                "parameter_count": len(payload["parameters"]),
                "price_row_count": len(payload["price_register"]),
                "moved_main_doc_phrases_count": payload["moved_main_doc_phrases_count"],
                "status_lock": payload["status_lock"],
            },
        )
