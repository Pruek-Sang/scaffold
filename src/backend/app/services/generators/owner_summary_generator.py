"""
Owner Summary PDF Generator
============================
Generates a PDF owner summary document with:
  - Project overview (name, code, address)
  - Key metrics (GFA, rooms, floors, estimated cost)
  - Discipline summary sections (Architecture, Electrical, Sanitary, Civil)
  - Cost breakdown table (per discipline BOQ totals)
  - Solar ROI section (if has_solar)
  - EV charger info (if has_ev)
  - Disclaimer footer
  - "PRELIMINARY" watermark if LOD < 300

อ้างอิง: วสท. มาตรฐานรายงานสรุปสำหรับเจ้าของ
"""

from __future__ import annotations

import io
import logging
import math
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    CondPageBreak,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
)

from app.core.money import THAI_BOQ_DEFAULT_VAT_RATE, sum_thb
from app.services.calculators.quantity_evidence import civil_v2_boq_export_measurements
from app.services.generators.document_labels import price_edition, project_label, short_ids
from app.services.generators.drawing_conventions import extract_orientation
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    REPORT_MARGIN,
    REPORT_PAGE_SIZE,
    REPORT_PRINTABLE_W,
    build_2x2_card_grid,
    build_fullwidth_table,
    build_kpi_card_row,
    build_report_styles,
    humanize_direction,
    humanize_room_type,
    humanize_status_label,
    make_report_page_decorator,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.panel_review_notes import panel_swing_warning

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)

logger = logging.getLogger("scaffold.generators.owner_summary")


def _positive_amount(value: Any) -> float | None:
    """Read a Run provenance leaf or an older authored amount."""
    while isinstance(value, dict):
        value = next((value[key] for key in ("value", "amount", "total") if key in value), None)
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) and number > 0 else None

# ── Colour palette ─────────────────────────────────────────────────────────
GOLD = colors.HexColor("#111827")
GOLD_SOFT = colors.HexColor("#E5E7EB")
DARK_BG = colors.white
PANEL_BG = colors.white
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")
GREEN = colors.HexColor("#4ADE80")
RED = colors.HexColor("#FB7185")
ORANGE = colors.HexColor("#FB923C")
BLUE = colors.HexColor("#4AA3FF")

DISCIPLINE_COLORS: dict[str, colors.Color] = {
    "architecture": colors.HexColor("#94A3B8"),
    "electrical": colors.HexColor("#F59E0B"),
    "sanitary": colors.HexColor("#38BDF8"),
    "civil": colors.HexColor("#FB923C"),
}


_SOLAR_CATALOG_PREFIX = "ELEC-SOLAR-"


def _contract_value(value: Any) -> Any:
    """Unwrap a runtime-spec provenance envelope without discarding its value."""
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


def _solar_contract(input_data: GeneratorInput) -> tuple[str, str]:
    """Read the structured Solar state while preserving legacy projects."""
    solar_spec = input_data.spec_json.get("solar", {})
    solar_spec = solar_spec if isinstance(solar_spec, dict) else {}
    intent = (
        str(
            _contract_value(input_data.spec_json.get("solar_intent"))
            or _contract_value(solar_spec.get("intent"))
            or ("installed" if input_data.has_solar else "none")
        )
        .strip()
        .lower()
    )
    system_type = (
        str(
            _contract_value(input_data.spec_json.get("solar_system_type"))
            or _contract_value(solar_spec.get("system_type"))
            or "on_grid"
        )
        .strip()
        .lower()
    )
    if intent not in {"none", "ready", "installed"}:
        raise ValueError(f"Owner Summary received invalid Solar intent: {intent!r}")
    if system_type not in {"on_grid", "off_grid"}:
        raise ValueError(
            f"Owner Summary received invalid Solar system type: {system_type!r}"
        )
    return intent, system_type


def _row_is_priced(row: dict[str, Any]) -> bool:
    """A BOQ row counts as priced only with an amount and no status that still asks for a rate."""
    amount = float(row.get("total_price_thb", row.get("total_price", 0)) or 0.0)
    status = str(row.get("price_status") or "").lower()
    return amount > 0.0 and status not in {"needs_rate", "unpriced", "needs_engineer_input"}


def _source_backed_solar_boq_total(
    input_data: GeneratorInput,
) -> tuple[float, set[str]]:
    """Return installed Solar cost only from priced BOQ-ELEC snapshots."""
    amounts: list[float] = []
    statuses: set[str] = set()
    for item in input_data.boq_items:
        if str(item.get("discipline") or "").lower() != "electrical":
            continue
        snapshot = item.get("price_snapshot")
        snapshot = snapshot if isinstance(snapshot, dict) else {}
        resolution = snapshot.get("catalog_resolution")
        resolution = resolution if isinstance(resolution, dict) else {}
        code_hint = str(resolution.get("code_hint") or "")
        if not code_hint.startswith(_SOLAR_CATALOG_PREFIX):
            continue
        amount = float(item.get("total_price_thb") or 0.0)
        source_meta = snapshot.get("source_meta")
        source_meta = source_meta if isinstance(source_meta, dict) else {}
        status = str(
            snapshot.get("price_source_status") or source_meta.get("status") or ""
        ).upper()
        if amount <= 0 or status not in {"PROVISIONAL", "VERIFIED"}:
            continue
        amounts.append(amount)
        statuses.add(status)
    return sum_thb(amounts), statuses


def _ev_circuit(input_data: GeneratorInput) -> dict[str, Any] | None:
    electrical = input_data.calc_results.get("electrical", {})
    circuits = electrical.get("circuits", []) if isinstance(electrical, dict) else []
    return next(
        (
            circuit
            for circuit in circuits
            if isinstance(circuit, dict) and circuit.get("type") == "ev_charger"
        ),
        None,
    )


class OwnerSummaryGenerator(BaseGenerator):
    """Generate an Owner Summary PDF document."""

    def document_code(self) -> str:
        return "OWNER-SUMMARY"

    def document_name(self) -> str:
        return "Owner Summary Report"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate the owner summary PDF."""
        buf = io.BytesIO()

        is_prelim = self.is_preliminary(input_data.spec_json)
        status_label, _, _ = humanize_status_label("preliminary" if is_prelim else "pass")
        decorator = make_report_page_decorator(
            doc_code="OWNER-SUMMARY",
            doc_title_th="รายงานสรุปโครงการสำหรับเจ้าของบ้าน (Owner Summary)",
            project_name=input_data.project_name or "โครงการบ้านพักอาศัย",
            project_code=input_data.project_code or "-",
            short_ref=short_audit_ref(str(input_data.design_run_id)),
            status_label=status_label,
        )

        doc = SimpleDocTemplate(
            buf,
            pagesize=REPORT_PAGE_SIZE,
            topMargin=22 * mm,
            bottomMargin=18 * mm,
            leftMargin=REPORT_MARGIN,
            rightMargin=REPORT_MARGIN,
        )
        # Embed design_run_id in PDF info dict so it appears in raw bytes
        # for lineage verification in ZIP package tests.
        doc.title = input_data.project_name or "Owner Summary"
        doc.author = "SCAFFOLD"
        doc.subject = f"run-{input_data.design_run_id}"

        arch_data = input_data.calc_results.get("architecture", {})
        rooms_list = arch_data.get("rooms", []) if isinstance(arch_data, dict) else []
        gfa = arch_data.get("gfa_m2", 0) if isinstance(arch_data, dict) else 0
        floor_count = arch_data.get("floor_count", 0) if isinstance(arch_data, dict) else 0

        boq_items = input_data.boq_items
        v2_takeoff, unpriced_v2 = civil_v2_boq_export_measurements(
            input_data.calc_results, input_data.spec_json, boq_items,
        )
        total_cost = sum_thb(
            float(it.get("total_price_thb", it.get("total_price", 0)))
            for it in boq_items
        )

        orientation = extract_orientation(input_data.spec_json)
        bedroom_count = sum(1 for r in rooms_list if "bedroom" in r.get("type", "").lower() or "bedroom" in r.get("name", "").lower()) or None
        spec_program = input_data.spec_json.get("program", {})
        if not isinstance(spec_program, dict):
            spec_program = {}
        budget = next((
            candidate_budget for raw in (
                input_data.spec_json.get("budget_thb"),
                input_data.spec_json.get("budget"),
                spec_program.get("budget_thb"),
                spec_program.get("budget"),
            )
            if (candidate_budget := _positive_amount(raw)) is not None
        ), None)

        from app.services.generators.estimate_scope import (
            additional_vat, included_amount, owner_pending_finishes, pending_items,
        )

        pending_doors = pending_items(input_data.spec_json, "door_window")
        architecture = pending_items(input_data.spec_json, "architecture",
                                     (input_data.calc_results.get("boq") or {}).get("items") or [])
        pending_count = (len(unpriced_v2) + len(owner_pending_finishes(input_data, architecture))
                         + len(architecture) + len(pending_doors)
                         + len(pending_items(input_data.spec_json, "electrical")))
        review = None
        complete_budget: dict[str, Any] | None = None
        if (
            input_data.spec_json.get("comparable_pricing_version")
            and (input_data.calc_results.get("boq") or {}).get("items")
            and input_data.spec_json.get("architecture_geometry")
        ):
            from app.services.generators.assumption_register_generator import resolve_complete_review

            review = resolve_complete_review(input_data)
            if review["conflicts"] or review["unmatched_ids"]:
                raise ValueError("BOQ quantity and price decisions disagree with the frozen source")
            cand = review.get("boq_budget")
            if cand and cand.get("pricing_summary") and not cand.get("unmatched") and not cand.get("equipment_gaps"):
                complete_budget = cand

        # The BOQ rows hold priced work. Under comparable_pricing_version=1 with zero gaps,
        # every payable item already has an active amount in complete_budget from the first Run.
        priced_boq_count = sum(_row_is_priced(it) for it in boq_items)
        unpriced_boq_count = 0 if complete_budget else (
            pending_count + len(boq_items) - priced_boq_count
        )
        effective_total_cost = float(complete_budget["budget_total_thb"]) if complete_budget else total_cost
        if complete_budget:
            priced_cost_label = "งบประมาณทั้งหลังรวมภาษี · Whole-House Estimate"
            priced_cost_text = f"{effective_total_cost:,.2f} บาท (THB)"
        else:
            priced_cost_label = ("ยอดเฉพาะรายการมีราคา · Priced BOQ Subtotal" if unpriced_boq_count
                                 else "ประมาณการจาก BOQ · BOQ Estimate")
            priced_cost_text = f"{total_cost:,.2f} บาท (THB)" if total_cost else "รอราคาอ้างอิง (Pending)"

        header = self.get_common_header(
            input_data.project_name,
            input_data.project_code,
            input_data.design_run_id,
            input_data.spec_version,
        )

        styles = self._build_styles()
        story: list[Any] = []
        self._append_executive_summary(
            story=story,
            styles=styles,
            input_data=input_data,
            header=header,
            gfa=gfa,
            room_count=len(rooms_list),
            floor_count=floor_count,
            budget=budget,
            total_cost=effective_total_cost,
            orientation=orientation,
            unpriced_item_count=unpriced_boq_count,
        )

        # ── Key Metrics & 2x2 Discipline Summary Grid (Page 2) ───────────
        story.append(PageBreak())
        story.append(Paragraph("สรุปข้อมูลสำคัญและงานวิศวกรรมแยกสาขา (Key Metrics & Disciplines)", styles["h1"]))
        story.append(Spacer(1, 2 * mm))

        # Lot area comes from the frozen brief or site boundary.
        spec_site = input_data.spec_json.get("site", {})
        if not isinstance(spec_site, dict):
            spec_site = {}
        run_lot = input_data.spec_json.get("land_area_sqw")
        provenance = run_lot.get("provenance") if isinstance(run_lot, dict) else None
        assumed_lot = isinstance(provenance, dict) and provenance.get("is_assumption") is True
        lot_info = next((
            candidate_lot for raw in (
                None if assumed_lot else run_lot,
                *(spec_site.get(key) for key in ("area_sqw", "lot_area", "area_sqwah", "land_area_sqw")),
            )
            if (candidate_lot := _positive_amount(raw)) is not None
        ), None)
        if lot_info is None and input_data.dxf_composition is not None:
            site_b = input_data.dxf_composition.site_boundary
            if site_b is not None and len(getattr(site_b, "vertices", ()) or ()) >= 3:
                verts = list(site_b.vertices)
                area_mm2 = abs(
                    sum(
                        verts[i][0] * verts[(i + 1) % len(verts)][1]
                        - verts[(i + 1) % len(verts)][0] * verts[i][1]
                        for i in range(len(verts))
                    )
                ) / 2.0
                if area_mm2 > 0:
                    lot_info = area_mm2 / 4_000_000.0
        lot_text = (
            f"{lot_info:g} sq.w. ({lot_info * 4.0:,.2f} m²) · {lot_info:g} ตร.ว."
            if lot_info is not None
            else "— (ยังไม่ระบุขนาดที่ดิน / not specified)"
        )

        metrics_rows: list[list[str]] = [
            ["พื้นที่ใช้สอยรวม · Gross Floor Area (GFA)", f"{gfa:.2f} ตร.ม. (m²)"],
            ["จำนวนห้องทั้งหมด · Total Rooms", f"{len(rooms_list)} ห้อง"],
            ["จำนวนห้องนอน · Bedrooms", f"{bedroom_count} ห้อง" if bedroom_count else "—"],
            ["จำนวนชั้น · Floors", f"{floor_count} ชั้น"],
            ["ทิศหน้าบ้าน · Site Orientation", humanize_direction(orientation)],
            ["ขนาดที่ดิน · Lot Area", lot_text],
            [priced_cost_label, priced_cost_text],
            ["งบประมาณตั้งไว้ · Budget", f"{budget:,.2f} บาท (THB)" if budget else "ยังไม่ระบุ (—)"],
            [
                "รายการในงบประมาณทั้งหลัง · Budgeted Items" if complete_budget else "รายการ BOQ ที่มีราคา · Priced BOQ Items",
                f"{review['priced_count'] + len(complete_budget['items'])} รายการ" if (complete_budget and review) else f"{priced_boq_count} รายการ",
            ],
        ]
        if unpriced_boq_count:
            metrics_rows.append(["รายการรอราคา · Unpriced Items", f"{unpriced_boq_count} รายการ"])
        story.append(
            build_fullwidth_table(
                ["รายการข้อมูลโครงการ (Metric)", "ค่าที่ได้จากการออกแบบ (Value)"],
                metrics_rows,
                col_ratios=[0.56, 0.44],
                alignments=["LEFT", "RIGHT"],
                styles=styles,
            )
        )

        # ── Discipline Summaries (2x2 Balanced Card Grid) ────────────────
        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph("สรุปผลการออกแบบแยกตามสาขา (Discipline Summaries)", styles["h1"]))
        story.append(Spacer(1, 2 * mm))

        disc_cards: list[tuple[str, list[tuple[str, str]]]] = []
        for disc_name, disc_label in [
            ("architecture", "สถาปัตยกรรม (Architecture)"),
            ("civil", "โครงสร้างและโยธา (Civil / Structural)"),
            ("electrical", "ระบบไฟฟ้า (Electrical)"),
            ("sanitary", "ระบบสุขาภิบาล (Sanitary)"),
        ]:
            disc_data = input_data.calc_results.get(disc_name, {})
            if not isinstance(disc_data, dict) or not disc_data:
                continue
            disc_cards.append((disc_label, self._discipline_summary_rows(disc_name, disc_data)))
        if disc_cards:
            story.append(build_2x2_card_grid(disc_cards, total_width=REPORT_PRINTABLE_W))

        # ── Cost Breakdown & Room Schedule (Page 3) ──────────────────────
        story.append(PageBreak())
        story.append(Paragraph("สรุปประมาณการราคาก่อสร้างแยกหมวดงาน (Cost Breakdown)", styles["h1"]))
        story.append(Spacer(1, 2 * mm))

        discipline_totals: dict[str, float] = {}
        for it in boq_items:
            disc = it.get("discipline", "unknown")
            total = float(it.get("total_price_thb", it.get("total_price", 0)))
            discipline_totals[disc] = sum_thb(
                (discipline_totals.get(disc, 0.0), total)
            )

        _disc_cost_labels = {
            "architecture": "งานสถาปัตยกรรม (Architecture)",
            "civil": "งานโครงสร้าง (Civil / Structural)",
            "electrical": "งานระบบไฟฟ้า (Electrical)",
            "sanitary": "งานระบบสุขาภิบาล (Sanitary)",
            "door_window": "งานประตู-หน้าต่าง (Door / Window)",
        }
        if discipline_totals or complete_budget:
            cost_rows: list[list[str]] = []
            grand_val = sum_thb(discipline_totals.values())
            if complete_budget:
                full_total = float(complete_budget["budget_total_thb"])
                for disc, total in sorted(discipline_totals.items(), key=lambda x: -x[1]):
                    label = _disc_cost_labels.get(disc, disc.replace("_", " ").capitalize())
                    share = (total / full_total * 100.0) if full_total > 0 else 0.0
                    cost_rows.append([f"{label} ({share:.1f}%)", f"{total:,.2f}"])
                sup_sub = float(complete_budget["subtotal_thb"])
                if sup_sub > 0:
                    sup_share = (sup_sub / full_total * 100.0) if full_total > 0 else 0.0
                    cost_rows.append([f"งานตามขอบเขตแบบเพิ่มเติม ({sup_share:.1f}%)", f"{sup_sub:,.2f}"])
                total_vat = sum_thb((
                    additional_vat(total_cost, included_amount(boq_items)) if v2_takeoff is not None else 0.0,
                    float(complete_budget["vat_thb"]),
                ))
                cost_rows.extend([
                    [f"ภาษีมูลค่าเพิ่ม · VAT ({THAI_BOQ_DEFAULT_VAT_RATE:.0%})", f"{total_vat:,.2f}"],
                    ["งบประมาณทั้งหลังรวมภาษี · Total Whole-House Estimate", f"{full_total:,.2f}"],
                ])
            else:
                for disc, total in sorted(discipline_totals.items(), key=lambda x: -x[1]):
                    label = _disc_cost_labels.get(disc, disc.replace("_", " ").capitalize())
                    share = (total / grand_val * 100.0) if grand_val > 0 else 0.0
                    cost_rows.append([f"{label} ({share:.1f}%)", f"{total:,.2f}"])
                cost_rows.append([
                    priced_cost_label if unpriced_boq_count else "รวมค่างานต้นทุน · Grand Total",
                    f"{grand_val:,.2f}",
                ])
                if v2_takeoff is not None:
                    quote_vat = additional_vat(total_cost, included_amount(boq_items))
                    vat_total_label = ("ยอดรายการมีราคารวม VAT · Priced Subtotal Incl. VAT" if unpriced_boq_count
                                       else "รวมภาษีมูลค่าเพิ่ม · Total Including VAT")
                    cost_rows.extend([
                        [f"ภาษีที่คิดเพิ่มเฉพาะยอดยังไม่รวมภาษี · VAT ({THAI_BOQ_DEFAULT_VAT_RATE:.0%})", f"{quote_vat:,.2f}"],
                        [vat_total_label, f"{sum_thb((total_cost, quote_vat)):,.2f}"],
                    ])

            story.append(
                build_fullwidth_table(
                    ["หมวดงานและสัดส่วน (Discipline & Share)", "มูลค่ารวม (บาท / THB)"],
                    cost_rows,
                    col_ratios=[0.66, 0.34],
                    alignments=["LEFT", "RIGHT"],
                    bold_last_row=True,
                    styles=styles,
                )
            )
            if unpriced_boq_count:
                story.append(Spacer(1, 2.5 * mm))
                story.append(Paragraph(
                    f"ราคาโครงการในตารางนี้ · ยอดนี้ยังไม่รวม {unpriced_boq_count} รายการที่รอราคาโครงการ "
                    "ไม่ใช่จำนวนที่ต้องหักจากงบประมาณทั้งหลัง",
                    styles["muted"],
                ))
                if unpriced_v2:
                    story.append(Paragraph(
                        f"Direct costs exclude {len(unpriced_v2)} measured structural BOQ lines "
                        "pending source-backed unit rates.",
                        styles["muted"],
                    ))

        if review is None and (input_data.calc_results.get("boq") or {}).get("items") and input_data.spec_json.get("architecture_geometry"):
            from app.services.generators.estimate_review import estimate_review

            review = estimate_review(input_data)
            if review["conflicts"] or review["unmatched_ids"]:
                raise ValueError("BOQ quantity and price decisions disagree with the frozen source")
        if review is not None:
            budget_doc = review.get("boq_budget")
            if complete_budget and budget_doc:
                included_scope = [r for r in review.get("scope", ()) if r.get("status") == "INCLUDED"]
                inc_note = (
                    f" รายการที่คิดรวมเป็นชุด ({len(included_scope)} รายการ) แสดงรหัสอ้างอิงและไม่บวกซ้ำ"
                    if included_scope else ""
                )
                story.append(Paragraph(
                    f"งบประมาณรวมเต็มขอบเขต {budget_doc['budget_total_thb']:,.2f} บาท · {budget_doc['status']}",
                    styles["section_label"],
                ))
                story.append(Paragraph(
                    f"รวมรายการตามแบบครบทุกหมวด ({review['priced_count'] + len(budget_doc['items'])} รายการ){inc_note} "
                    "ดูรายละเอียดที่มา หน่วย วันที่ สมมติฐาน และรหัสแทนค่าเฉพาะโครงการในเอกสารประกอบ ASSUMPTION-REGISTER",
                    styles["body"],
                ))
            else:
                if budget_doc:
                    budget_label = "ยอดเฉพาะส่วนที่มีอัตรารวมภาษี" if budget_doc["unmatched"] else "งบเบื้องต้นรวมภาษี"
                    story.append(Paragraph(
                        f"{budget_label} {budget_doc['budget_total_thb']:,.2f} บาท · {budget_doc['status']}",
                        styles["section_label"],
                    ))
                    story.append(Paragraph(
                        f"ยอดโครงการรวมภาษี {budget_doc['project_total_thb']:,.2f} บาท บวกงานประมาณเพิ่ม "
                        f"{budget_doc['subtotal_thb']:,.2f} บาท และ VAT เพิ่ม {budget_doc['vat_thb']:,.2f} บาท "
                        f"ยังไม่มีอัตรา {len(budget_doc['unmatched'])} แถว ดูวิธีคิดในแผ่นงบประมาณทั้งหลัง "
                        "ใช้วางงบเท่านั้น ไม่ใช่ราคาสั่งซื้อ",
                        styles["body"],
                    ))
                if budget_doc:
                    note = (f"สมุดราคาโครงการมี {review['priced_count']} รายการ "
                            f"อีก {review['pending_count']} รายการตรวจในงบประมาณทั้งหลัง "
                            "รายการที่รวมในราคาเหมาคิดครั้งเดียว")
                else:
                    note = (f"มีราคา {review['priced_count']} รายการ · รอราคา {review['pending_count']} รายการ "
                            f"· ยังมีงานต้องตรวจนอกยอด {review['scope_open_count']} จุด")
                story.append(Paragraph(
                    f"รุ่น {review['edition'][:8].upper()} · {note} "
                    "ดูขอบเขตงานและที่มาราคาในเล่มสถาปัตยกรรม แก้ราคาแล้วต้องออกเอกสารใหม่ทั้งชุด",
                    styles["muted"],
                ))

        if not complete_budget:
            for entry in pending_doors:
                from app.services.generators.thai_boq_forms import _detail_name

                name, _ = _detail_name(entry, {})
                story.append(Paragraph(
                    f"{escape(name)} จำนวน {entry['quantity']:g} บาน รอราคา ยังไม่รวมในยอดซื้อ",
                    styles["muted"],
                ))

        economy = input_data.spec_json.get("brief_economical_estimate")
        if isinstance(economy, dict) and not complete_budget:
            book = economy["price_book"]
            price_version = escape(str(book["version"]))
            price_date = escape(str(book["effective_from"]))
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                f"ประมาณการบ้านชั้นเดียว · พื้นที่ห้องในแบบ {economy['actual_room_area_m2']:,.2f} ตร.ม. · "
                f"ชุดราคา {price_version} ({price_date}) · "
                f"ยอดเฉพาะรายการที่มีราคา {economy['priced_subtotal_thb']:,.2f} บาท · "
                f"รอราคาต่อหน่วย {economy['unpriced_row_count']} รายการ",
                styles["muted"],
            ))
            if economy["budget_status"] == "NEEDS_OWNER_DECISION":
                story.append(Paragraph(
                    "ยอดเฉพาะรายการที่มีราคาเกินงบที่ระบุ กรุณาเลือกเพิ่มงบหรือทบทวนขอบเขตก่อนลดจำนวนห้องหรือพื้นที่",
                    styles["muted"],
                ))

        # ── Room Schedule ────────────────────────────────────────────────
        if rooms_list:
            story.append(Spacer(1, 6 * mm))
            story.append(Paragraph("ตารางพื้นที่ห้องใช้งาน (Room Schedule)", styles["h1"]))
            story.append(Spacer(1, 2 * mm))

            room_rows: list[list[str]] = []
            for room in rooms_list:
                rname = str(room.get("name") or "ไม่ระบุ")
                rtype = humanize_room_type(room.get("type", "default"))
                area = float(room.get("area_m2", 0) or 0)
                room_rows.append([rname, rtype, f"{area:.2f}"])
            room_rows.append([
                "รวมพื้นที่ห้องทั้งหมด (Total)",
                f"{len(rooms_list)} ห้อง",
                f"{sum(float(r.get('area_m2', 0) or 0) for r in rooms_list):.2f}",
            ])

            story.append(
                build_fullwidth_table(
                    ["ชื่อห้อง (Room)", "ประเภทพื้นที่ (Room Type)", "พื้นที่ (ตร.ม. / m²)"],
                    room_rows,
                    col_ratios=[0.36, 0.44, 0.20],
                    alignments=["LEFT", "LEFT", "RIGHT"],
                    bold_last_row=True,
                    styles=styles,
                )
            )

        area_basis = input_data.spec_json.get("brief_area_basis")
        if isinstance(area_basis, dict):
            scope = "รวมที่จอดรถ" if area_basis["includes_parking"] else "เฉพาะตัวบ้าน"
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                f"พื้นที่เป้าหมาย {area_basis['target_area_m2']:,.2f} ตร.ม. ({scope}) · "
                f"พื้นที่ห้องในแบบ {area_basis['actual_house_room_area_m2']:,.2f} ตร.ม. "
                f"และที่จอดรถ {area_basis['actual_parking_room_area_m2']:,.2f} ตร.ม. · "
                f"เทียบเป้าหมาย {area_basis['difference_from_target_m2']:+,.2f} ตร.ม.",
                styles["muted"],
            ))

        civil = input_data.calc_results.get("civil") or {}
        soil = (((civil.get("civil_v2") or {}).get("profile") or {}).get("soil") or {})
        if soil.get("source_status") == "profile_assumed":
            story.append(Paragraph(
                f"กำลังรับน้ำหนักดินสมมติ {soil['allowable_bearing_kpa']:g} kPa "
                f"({soil['basis']} · {soil['source_status']} ยังไม่มีผลเจาะสำรวจ) ใช้ประมาณฐานรากเบื้องต้น "
                "ต้องตรวจดินจริงก่อนนำไปก่อสร้าง", styles["muted"],
            ))

        parking = input_data.spec_json.get("brief_parking_clearance")
        if isinstance(parking, dict):
            modeled = parking["lowest_modeled_opening_or_ceiling_m"]
            modeled_label = f"{modeled:.2f} ม." if modeled is not None else "รอข้อมูลช่องเปิดและฝ้า"
            shortfall = parking.get("ceiling_target_shortfall_m")
            shortfall_label = (
                f" (ต่ำกว่าเป้า {float(shortfall):.2f} ม.)"
                if isinstance(shortfall, (int, float)) and float(shortfall) > 0.0
                else ""
            )
            route = parking.get("vehicle_route")
            if route:
                slab = parking.get("exposed_slab_height_m")
                slab_label = f"{slab:.3f} ม.{shortfall_label}" if slab is not None else "ไม่มีระดับท้องพื้น"
                lowest = route.get("lowest") or {}
                limit = lowest.get("code") or lowest.get("kind") or "-"
                note = (
                    f"ท้องพื้น {slab_label} · ระยะลอดโครงสร้างและช่องรถ {modeled_label} "
                    f"(เกณฑ์ {parking['vehicle_clear_required_m']:.2f} ม. · {limit} · {route['status']}) "
                    "ใช้ระดับทางเข้าราบสมมติ ยังไม่รวมส่วนยื่นอุปกรณ์และจุดแขวน"
                )
            else:
                note = (f"ค่าต่ำสุดจากช่องเปิดและฝ้าที่มีในแบบ {modeled_label}{shortfall_label} · "
                        "รอหลักฐานตรวจทางรถต่อเนื่อง แนวคาน ประตู และงานระบบ")
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                f"ที่จอดรถ · เป้าฝ้า {parking['ceiling_target_m']:.2f} ม. · "
                f"ความสูงรถอ้างอิง {parking['vehicle']['height_m']:.3f} ม. · {note}",
                styles["muted"],
            ))

        wall_basis = input_data.spec_json.get("brief_wall_thickness_basis")
        if isinstance(wall_basis, dict) and not wall_basis.get("matches_requested", True):
            notice = str(wall_basis.get("notice_th") or "").strip()
            if notice:
                story.append(Spacer(1, 1.5 * mm))
                story.append(Paragraph(notice, styles["muted"]))

        # ── Solar readiness / installation ───────────────────────────────
        solar_intent, solar_system_type = _solar_contract(input_data)
        if solar_intent != "none":
            # A short site/parking continuation can share the solar page.
            story.append(CondPageBreak(135 * mm))
            story.append(Paragraph("ระบบพลังงานแสงอาทิตย์เบื้องต้น (Solar PV System — Preliminary Basis)", styles["h1"]))
            story.append(Spacer(1, 3 * mm))

            solar_data = input_data.calc_results.get("solar", {})
            if isinstance(solar_data, dict):
                solar_rows: list[list[str]] = [
                    ["ระดับการติดตั้ง (Intent)", solar_intent.replace("_", " ").title()],
                    ["ประเภทระบบ (System Type)", solar_system_type.replace("_", " ").title()],
                    [
                        "สถานะการคำนวณ (Calculation Status)",
                        str(solar_data.get("calculation_status") or "รอข้อมูลเพิ่มเติม (Needs Data)"),
                    ],
                ]
                if solar_data.get("pv_kw") is not None:
                    solar_rows.append(
                        [
                            "กำลังผลิตติดตั้งเบื้องต้น (Preliminary Capacity)",
                            f"{float(solar_data['pv_kw']):.2f} kWp",
                        ]
                    )
                if solar_data.get("panel_count") is not None:
                    solar_rows.append(["จำนวนแผงโซลาร์ (PV Modules)", f"{solar_data['panel_count']} แผง"])
                if solar_data.get("target_daily_kwh") is not None:
                    solar_rows.append(
                        [
                            "พลังงานเป้าหมายรายวัน (Target Load Energy)",
                            f"{float(solar_data['target_daily_kwh']):.2f} kWh/day",
                        ]
                    )
                from app.services.generators.solar_reserve_sheet import solar_reserve

                reserve = solar_reserve(input_data)
                roof_area = solar_data.get("roof_area")
                if reserve is not None:
                    sheet = "ผังวางแผงโซลาร์เบื้องต้น" if reserve["installed"] else "ผังพื้นที่จองแผงโซลาร์"
                    solar_rows.append([
                        "พื้นที่แผงบนหลังคา (Panel Area)",
                        f"{reserve['module_area_m2']:.2f} m² ไม่รวมทางเดินซ่อม",
                    ])
                    solar_rows.append([
                        "ผังบนหลังคาจริง (Roof Layout)",
                        f"วางได้ {reserve['placed']} จาก {reserve['panel_count']} แผง · A7 {sheet}",
                    ])
                elif (
                    isinstance(roof_area, dict)
                    and roof_area.get("required_m2") is not None
                ):
                    solar_rows.append(
                        [
                            "พื้นที่หลังคาที่สำรองไว้ (Reserved Roof Area)",
                            f"{float(roof_area['required_m2']):.2f} m²",
                        ]
                    )
                if solar_intent == "ready":
                    solar_rows.append(
                        ["รูปแบบการติดตั้ง (Installation)", "เตรียมระบบรองรับในอนาคต (Future tie-in only; equipment not installed)"]
                    )
                elif solar_intent == "installed":
                    system_cost, price_statuses = _source_backed_solar_boq_total(
                        input_data
                    )
                    if system_cost > 0:
                        status_label_s = ", ".join(sorted(price_statuses))
                        solar_rows.append(
                            [
                                "งบประมาณงานโซลาร์ (Solar BOQ-ELEC Total)",
                                f"{system_cost:,.2f} THB ({status_label_s})",
                            ]
                        )
                    else:
                        solar_rows.append(
                            [
                                "งบประมาณงานโซลาร์ (Solar BOQ-ELEC Total)",
                                "รวมตามขอบเขตในงบประมาณทั้งหลัง" if complete_budget else "รอราคาอ้างอิงจากผู้จำหน่าย",
                            ]
                        )
                solar_rows.append(
                    [
                        "การประหยัดค่าไฟและจุดคุ้มทุน (Savings / Payback)",
                        Paragraph(
                            "คำนวณเมื่อกำหนดอัตราค่าไฟฟ้าของโครงการใน ASSUMPTION-REGISTER<br/>Tariff profile managed in ASSUMPTION-REGISTER"
                            if complete_budget
                            else "รอยืนยันอัตราค่าไฟก่อนคำนวณ<br/>Not calculated without an approved tariff profile",
                            styles["td_right"],
                        ),
                    ]
                )
                story.append(
                    build_fullwidth_table(
                        ["รายการพารามิเตอร์ (Parameter)", "รายละเอียด (Value)"],
                        solar_rows,
                        col_ratios=[0.46, 0.54],
                        alignments=["LEFT", "RIGHT"],
                        styles=styles,
                    )
                )

        # ── EV Charger ───────────────────────────────────────────────────
        if input_data.has_ev:
            story.append(Spacer(1, 6 * mm))
            story.append(Paragraph("ระบบชาร์จรถยนต์ไฟฟ้า (EV Charger Information)", styles["h2"]))
            ev_circuit = _ev_circuit(input_data)
            if ev_circuit is None:
                story.append(
                    Paragraph(
                        "NEEDS_ELECTRICAL_RESULT: ยังไม่มีวงจรชาร์จรถยนต์ไฟฟ้าจากการคำนวณระบบไฟฟ้า (no calculated EV circuit is available).",
                        styles["body"],
                    )
                )
            else:
                story.append(
                    Paragraph(
                        "วงจรเฉพาะที่คำนวณได้ (Calculated dedicated circuit): "
                        f"{ev_circuit.get('circuit_id', 'unassigned')}, "
                        f"{float(ev_circuit['power_w']) / 1000.0:.2f} kW, "
                        f"เบรกเกอร์ (breaker) {float(ev_circuit['breaker_a']):g} AT.",
                        styles["body"],
                    )
                )

        if review is not None and not complete_budget:
            duty = ((input_data.calc_results.get("sanitary") or {}).get("pump_basis") or {}).get("duty")
            if duty:
                story.append(Paragraph(
                    f"ปั๊มรุ่นประมาณการ {escape(duty['code'])} · กำลังไฟฟ้าเข้าสูงสุด (P1 max) {duty['input_w']} W<br/>"
                    "กำลัง ณ จุดออกแบบคำนวณจากอัตราการไหล เฮด และประสิทธิภาพปั๊ม "
                    "ดูโหลดวงจร (VA) ในตารางโหลด<br/>"
                    f"ราคาเผื่อเฉพาะเครื่อง {duty['material_thb']:,} บาท (PROVISIONAL) "
                    "สมมติราคาแยก VAT ไม่รวมค่าติดตั้ง", styles["body"],
                ))
            self._append_price_review(story, styles, review)
            self._append_public_comparison(story, styles, review)

        # ── Disclaimer ───────────────────────────────────────────────────
        story.append(Spacer(1, 8 * mm))
        story.append(Paragraph(self.get_disclaimer(), styles["small"]))
        story.append(Paragraph(
            "รายงานนี้สร้างโดยอัตโนมัติจากระบบ SCAFFOLD — "
            "โปรดตรวจสอบและลงนามรับรองโดยสถาปนิกและวิศวกรผู้มีใบอนุญาตก่อนนำไปใช้ก่อสร้างจริง",
            styles["small"],
        ))

        if review:
            doc.keywords = [review["edition"]]
            if public := review.get("public_comparison"):
                doc.keywords.append(public["version"])
        doc.build(story, onFirstPage=decorator, onLaterPages=decorator)
        buf.seek(0)
        content = finalize_archival_pdf(buf.getvalue())

        metadata: dict[str, Any] = {
            "gfa_m2": gfa,
            "room_count": len(rooms_list),
            "floor_count": floor_count,
            "estimated_cost_thb": effective_total_cost,
            "has_solar": input_data.has_solar,
            "solar_intent": solar_intent,
            "solar_system_type": solar_system_type,
            "has_ev": input_data.has_ev,
            "executive_summary_sections": [
                "PROJECT STATUS OVERVIEW",
                "BUDGET UPDATES",
                "PROJECT ISSUES",
                "PROJECT RISKS",
                "PROJECT CHANGE ORDERS",
                "PROJECT SUMMARY NOTES",
            ],
        }

        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata=metadata,
        )

    def _append_public_comparison(self, story, styles, review):
        public = review.get("public_comparison")
        if not public:
            return
        picks = public["matches"]
        rates = public["rates"]
        origin = "ฐานข้อมูล" if public["origin"] == "database" else "สำเนาตรวจแฮช"
        story.append(CondPageBreak(140 * mm))
        story.append(Paragraph("ราคาเทียบหน่วยงานรัฐ • ปีงบ 2570 และโครงการปี 2569", styles["section_label"]))
        story.append(Paragraph(
            f"เทียบได้อย่างน้อยบางส่วน {len(picks)}/{len(review['pending'])} รายการ · {origin} · {price_edition(public['version'])}"
            " · ห้ามรวมกับตารางหกภาคหรือยอดที่มีราคาแล้ว", styles["body"],
        ))
        if public["rebar"]:
            story.append(Paragraph(
                f"เฉพาะเหล็กเสริมตามเกรดและขนาด {public['rebar_comparison_thb']:,.2f} บาท "
                "ใช้อัตราต่อตันหาร 1,000 คูณน้ำหนักสุทธิเป็นกิโลกรัม ไม่เผื่อเศษหรือปรับ VAT",
                styles["body"],
            ))
        used = {code for codes in picks.values() for code in codes}
        special = ["C2066", "C2067", "RMUTT-PU", "RMUTT-D", "ALRO-16", "DDC-9K"]
        rows = [["รหัส", "รายการอ้างอิง", "บาท/หน่วย", "ข้อจำกัด"]]
        for key in special:
            if key not in used:
                continue
            rate = rates[key]
            rows.append([key, rate["name"], f"{rate['price']:,.2f} / {rate['unit']}", rate["note"]])
        if len(rows) > 1:
            self._append_section_table(story, styles, "ตัวเทียบที่ต้องทวนสเปก", rows, [.15, .32, .21, .32])
        story.append(Paragraph(
            "ปั๊มต้องยืนยันกราฟอัตราไหลที่เฮดออกแบบและโหลดวงจร ราคางานยาแนวต่อเมตรยังไม่ยืนยันความลึกหรือจำนวนหน้า "
            "ห้ามใช้ราคา RCBO ข้ามพิกัดกระแส และห้ามรวมราคาบานประตูต่างวัสดุเข้าด้วยกัน", styles["body"],
        ))
        story.append(Paragraph(
            f"ดูที่มา วันที่ ราคาและฐาน VAT ของ {len(rates)} อัตราใน BOQ สถาปัตยกรรม ชีต อัตรารัฐ 2570 "
            "และตรวจแต่ละรายการที่ชีต เทียบแถว 2570 ราคาวัสดุหรือแรงอย่างเดียวไม่รวมส่วนที่ขาด", styles["muted"],
        ))

    def _append_price_review(
        self, story: list[Any], styles: dict[str, ParagraphStyle], review: dict[str, Any],
    ) -> None:
        from app.services.generators.estimate_review import regional_comparison_rows, regional_labels

        comparison = regional_comparison_rows(review)
        if not comparison:
            return
        pending = review["pending"]
        missing = [row for row in pending if not row.get("regional_reference")]
        extra = len(comparison) - (len(pending) - len(missing))
        unmeasured = [r["name"] for r in review["scope"] if r["status"] == "UNMEASURED"]
        story.append(CondPageBreak(170 * mm))
        story.append(Paragraph("รายการรอยืนยันราคาและขอบเขตงาน", styles["section_label"]))
        story.append(Paragraph(
            f"ยอดที่มีราคาแล้ว {review['subtotal_thb']:,.2f} บาท จาก {review['priced_count']} รายการ"
            f" ยอดที่รวม VAT แล้ว {review['included_thb']:,.2f} บาท"
            f" คิด VAT เพิ่ม {review['vat_thb']:,.2f} บาท รวมเฉพาะรายการมีราคา {review['priced_total_thb']:,.2f} บาท"
            f" ยังต้องยืนยันอีก {len(pending)} รายการก่อนสรุปงบทั้งหลัง",
            styles["body"],
        ))
        counts = review["pending_breakdown"]
        self._append_section_table(
            story, styles, "สถานะรายการรอราคา",
            [
                ["ที่มาของปริมาณ", "มีราคากลางเทียบ", "ต้องหาราคาเพิ่ม"],
                [f"งานที่ถอดปริมาณ {counts['measured']} รายการ และงานผิวสำเร็จ {counts['finishes']} รายการ",
                 f"REF {len(pending) - len(missing)}/{len(pending)}", f"OPEN {len(missing)}"],
            ],
            [.48, .26, .26],
        )
        if missing:
            self._append_section_table(
                story, styles, "รายการที่ไม่มีคู่ในบัญชีเทียบหกภาค",
                [["รายการ", "ปริมาณ", "ข้อมูลที่ต้องยืนยัน"]] + [
                    [row["name"], f"{row['quantity']:g} {row['unit_label']}", row["reason"]]
                    for row in missing
                ],
                [.45, .14, .41],
            )
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph(
            f"ราคากลางเปรียบเทียบรายภาค / {len(comparison)} รายการ", styles["section_label"],
        ))
        story.append(Paragraph(
            "ใช้ฐานกรุงเทพฯ ไตรมาส 2/2569 ปรับค่าวัสดุและค่าแรงตามภาค "
            "แต่ละแถวเป็นทางเลือกสำหรับงานชุดเดียวกัน แยกจากยอดที่มีราคาแล้ว ห้ามบวกรวมข้ามภาค"
            + (f" รวมงานนอกบัญชีรอยืนยันราคาที่มีปริมาณอ้างอิงอีก {extra} รายการ" if extra else ""),
            styles["muted"],
        ))
        amounts = [
            [name, f"{sum_thb(row['regional_reference']['totals'][key] for row in comparison):,.2f}"]
            for key, name in regional_labels(review).items()
        ]
        story.append(build_fullwidth_table(
            ["ภูมิภาค", "ยอดเทียบก่อน VAT (บาท)"], amounts, col_ratios=[.5, .5],
            alignments=["LEFT", "RIGHT"], styles=styles,
        ))
        if unmeasured:
            story.append(Spacer(1, 3 * mm))
            story.append(Paragraph("งานที่ยังถอดปริมาณไม่ได้", styles["section_label"]))
            story.append(Paragraph(escape(" · ".join(unmeasured)), styles["body"]))
        story.append(Paragraph(
            f"ดูรายการแยกใน BOQ สถาปัตยกรรม แผ่นราคากลาง 6 ภาค และขอบเขตงาน รุ่น {review['edition'][:8].upper()}",
            styles["muted"],
        ))

    def _append_executive_summary(
        self,
        *,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        input_data: GeneratorInput,
        header: dict[str, Any],
        gfa: float,
        room_count: int,
        floor_count: int,
        budget: float | None,
        total_cost: float,
        orientation: str,
        unpriced_item_count: int = 0,
    ) -> None:
        """Append the owner-facing executive summary form page with 4 KPI cards & full-width tables."""
        generated_date = str(header.get("generated_at", "")).split("T")[0] or "-"
        budget_text = f"{budget:,.2f} THB" if budget else "ยังไม่ระบุ (Not provided)"
        estimate_text = (
            f"{total_cost:,.2f} THB (เฉพาะรายการที่มีราคา · ยังรอราคา {unpriced_item_count} รายการ)"
            if total_cost and unpriced_item_count > 0
            else (f"{total_cost:,.2f} THB" if total_cost else "รอราคาอ้างอิง (Pending)")
        )
        variance_text = (
            f"{(budget - total_cost):,.2f} THB"
            if budget is not None and total_cost and unpriced_item_count == 0
            else (
                "ไม่ได้ตั้งเพดานงบเทียบ (No target cap)"
                if budget is None and total_cost and unpriced_item_count == 0
                else "รอราคาครบทุกหมวด (Pending)"
            )
        )
        cost_m = f"{total_cost / 1_000_000:.2f} ลบ." if total_cost >= 100_000 else f"{total_cost:,.0f} บ."
        cost_card_title = "ยอดเฉพาะรายการมีราคา" if unpriced_item_count > 0 else "ประมาณการก่อสร้าง"
        cost_card_sub = (
            f"ยังไม่รวม {unpriced_item_count} รายการรอราคา"
            if unpriced_item_count > 0
            else "ยังไม่รวมค่าดำเนินการ/กำไร"
        )

        story.append(Paragraph("EXECUTIVE SUMMARY · บทสรุปสำหรับเจ้าของบ้าน", styles["title"]))
        story.append(
            Paragraph(
                f"โครงการ: {project_label(input_data.project_name or '-', input_data.project_code or '-')} · "
                f"วันที่จัดทำ: {generated_date} · แบบฉบับที่ v{input_data.spec_version}",
                styles["subtitle"],
            )
        )
        story.append(
            build_kpi_card_row(
                [
                    ("พื้นที่ใช้สอยรวม (GFA)", f"{gfa:.1f} ตร.ม.", f"{floor_count} ชั้น · {room_count} ห้อง"),
                    (cost_card_title, cost_m, cost_card_sub),
                    ("ทิศหน้าบ้าน (Orientation)", humanize_direction(orientation).split(" ")[0], orientation.capitalize()),
                    ("สถานะแบบ (LOD)", "แบบเบื้องต้น", "รอวิศวกรรับรองก่อนสร้าง"),
                ],
                total_width=REPORT_PRINTABLE_W,
            )
        )
        story.append(Spacer(1, 2 * mm))

        story.append(
            build_fullwidth_table(
                ["ข้อมูลโครงการ (Project Info)", "รายละเอียด (Details)", "หัวข้ออ้างอิง (Reference)", "สถานะ (Status)"],
                [
                    [Paragraph("ชื่อโครงการ<br/>(Project Name)", styles["td"]), short_ids(input_data.project_name or "-"), "วันที่จัดทำ (Date)", generated_date],
                    [Paragraph("จัดทำโดย<br/>(Prepared By)", styles["td"]), "SCAFFOLD Design Engine", Paragraph("ผู้รับรองแบบ<br/>(Project Lead)", styles["td"]), "รอวิศวกรตรวจสอบ (Review)"],
                ],
                col_ratios=[0.24, 0.28, 0.20, 0.28],
                styles=styles,
            )
        )

        self._append_section_table(
            story,
            styles,
            "PROJECT STATUS OVERVIEW · ภาพรวมสถานะโครงการ",
            [
                ["ระยะงาน (Milestone)", "สถานะ (Status)", "วันที่เริ่มต้น", "การรับรองขั้นสุดท้าย"],
                ["แบบร่างเบื้องต้น (LOD 200-300 Draft)", "Preliminary (เบื้องต้น)", generated_date, "รอวิศวกรลงนามรับรอง"],
            ],
            [0.34, 0.24, 0.18, 0.24],
        )
        self._append_section_table(
            story,
            styles,
            "BUDGET UPDATES · สรุปงบประมาณเบื้องต้น",
            [
                ["ขอบเขตงาน (Scope)", "ประมาณการ (Estimates)", "ส่วนต่าง (Variance)", "งบประมาณตั้งไว้ (Budget)"],
                ["ประมาณการจากแบบจำลอง", estimate_text, variance_text, budget_text],
            ],
            [0.25, 0.25, 0.25, 0.25],
        )
        electrical = input_data.calc_results.get("electrical") or {}
        warning = panel_swing_warning(electrical.get("service_panel_placement"))
        issues = [[warning[0], f"{warning[1]} ดูแผ่น E-04 ให้ผู้ออกแบบตรวจตำแหน่งตู้และทิศเปิดก่อนติดตั้ง"]] if warning else []
        self._append_section_table(
            story,
            styles,
            "PROJECT ISSUES · ประเด็นที่ต้องตรวจสอบก่อนก่อสร้าง",
            [
                ["สรุปประเด็น (Issue Summary)", "แผนการดำเนินการ (Action Plan)"],
                *issues,
                ["รอการตรวจสอบระดับแบบก่อสร้าง", "ให้สถาปนิกและวิศวกรผู้มีใบอนุญาตตรวจสอบและยืนยันแบบก่อนขออนุญาตก่อสร้าง"],
            ],
            [0.32, 0.68],
        )
        self._append_section_table(
            story,
            styles,
            "PROJECT RISKS · ความเสี่ยงและการควบคุม",
            [
                ["ความเสี่ยง (Risk)", "แนวทางลดความเสี่ยง (Mitigation)", "โอกาสเกิด", "ผลกระทบ"],
                ["ข้อมูลเบื้องต้นอาจปรับเปลี่ยน", "ยืนยันผังห้อง ผลทดสอบดิน และราคาตลาดก่อนเซ็นสัญญารับเหมา", "ปานกลาง", "งบ/เวลา"],
            ],
            [0.27, 0.45, 0.14, 0.14],
        )
        self._append_section_table(
            story,
            styles,
            "PROJECT CHANGE ORDERS · บันทึกการขอเปลี่ยนแปลงแบบ",
            [
                ["รายละเอียดการเปลี่ยนแปลง (Details)", "สถานะ (Status)"],
                ["ยังไม่มีบันทึกคำขอเปลี่ยนแปลงแบบในรอบการออกแบบนี้ (No change order recorded)", "ไม่มีการเปลี่ยนแปลง"],
            ],
            [0.72, 0.28],
        )
        self._append_section_table(
            story,
            styles,
            "PROJECT SUMMARY NOTES · หมายเหตุสรุปโครงการ",
            [
                ["หมายเหตุ (Notes)"],
                [
                    f"อาคารพักอาศัย {floor_count} ชั้น จำนวน {room_count} ห้อง พื้นที่ใช้สอยรวม {gfa:.2f} ตร.ม. "
                    f"หันหน้าทาง{humanize_direction(orientation)} งบประมาณตั้งไว้ {budget_text}."
                ],
            ],
            [1.0],
        )

    def _append_section_table(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        title: str,
        rows: list[list[str]],
        widths: list[float],
    ) -> None:
        story.append(Spacer(1, 1.4 * mm))
        story.append(Paragraph(title, styles["section_label"]))
        headers = rows[0]
        body_rows = rows[1:]
        tbl = build_fullwidth_table(
            headers,
            body_rows,
            col_ratios=widths,
            total_width=REPORT_PRINTABLE_W,
            styles=styles,
        )
        tbl.setStyle([
            ("TOPPADDING", (0, 0), (-1, -1), 3.2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ])
        story.append(tbl)

    def _summary_table(
        self,
        rows: list[list[str]],
        widths: list[float],
        styles: dict[str, ParagraphStyle],
    ) -> Table:
        total_w = sum(widths) or 1.0
        ratios = [w / total_w for w in widths]
        return build_fullwidth_table(
            rows[0],
            rows[1:],
            col_ratios=ratios,
            total_width=REPORT_PRINTABLE_W,
            styles=styles,
        )

    def _discipline_summary_rows(self, discipline: str, data: dict[str, Any]) -> list[tuple[str, str]]:
        """Return labelled bilingual summary rows without exposing raw internal keys."""
        if discipline == "architecture":
            rooms = data.get("rooms", [])
            return [
                ("พื้นที่ใช้สอยรวม (GFA)", f"{self._safe_number(data.get('gfa_m2')):.2f} ตร.ม."),
                ("จำนวนชั้น (Floors)", f"{data.get('floor_count', '-')} ชั้น"),
                ("จำนวนห้อง (Rooms)", f"{len(rooms) if isinstance(rooms, list) else '-'} ห้อง"),
            ]
        if discipline == "electrical":
            circuits = data.get("circuits", [])
            return [
                ("จำนวนวงจรย่อย (Circuits)", f"{len(circuits) if isinstance(circuits, list) else '-'} วงจร"),
                ("เมนเบรกเกอร์ (Main Breaker)", f"{self._safe_number(data.get('main_breaker_a')):.0f} A"),
                ("โหลดรวม (Total Demand)", f"{self._safe_number(data.get('total_demand_w')):.0f} W"),
            ]
        if discipline == "sanitary":
            return [
                ("จำนวนสุขภัณฑ์ (Fixtures)", f"{data.get('fixture_count', '-')} จุด"),
                ("ปริมาณใช้น้ำ/วัน (Daily Demand)", f"{self._safe_number(data.get('daily_demand_l')):.0f} ลิตร/วัน"),
                ("กำลังปั๊มคำนวณ ณ จุดออกแบบ", f"{self._safe_number(data.get('pump_power_w')):.0f} W"),
            ]
        if discipline == "civil":
            return [
                ("น้ำหนักคงที่พื้น (Slab DL)", f"{self._safe_number(data.get('slab_dead_load_kn_m2')):.2f} kN/m²"),
                ("น้ำหนักบรรทุกคงที่รวม (DL)", f"{self._safe_number(data.get('total_dead_load_kn')):.2f} kN"),
                ("น้ำหนักบรรทุกจรรวม (LL)", f"{self._safe_number(data.get('total_live_load_kn')):.2f} kN"),
            ]
        return []

    @staticmethod
    def _safe_number(value: Any) -> float:
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    def _build_styles(self) -> dict[str, ParagraphStyle]:
        """Build unified IngeTrazo-grade A4 Sarabun paragraph styles."""
        base = build_report_styles()
        base.update({
            "executive_title": base["title"],
            "section_label": ParagraphStyle(
                "SectionLabel",
                fontName=get_pdf_font_name(bold=True),
                fontSize=10.5,
                leading=14,
                textColor=ACCENT_NAVY,
                alignment=TA_LEFT,
                spaceBefore=1.5 * mm,
                spaceAfter=1.5 * mm,
            ),
            "table_cell": base["td"],
            "small": base["muted"],
        })
        return base

    def _format_value(self, val: Any) -> str:
        """Format a metric value for display."""
        if isinstance(val, float):
            return f"{val:.2f}"
        if isinstance(val, dict):
            return ", ".join(f"{k}: {self._format_value(v)}" for k, v in list(val.items())[:3])
        return str(val)
