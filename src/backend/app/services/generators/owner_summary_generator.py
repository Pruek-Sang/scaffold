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

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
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

from app.core.money import sum_thb
from app.services.generators.drawing_conventions import extract_orientation
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf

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

        def _prelim_watermark(canvas: Any, _doc: Any) -> None:
            """Draw diagonal PRELIMINARY watermark on each page when LOD < 300."""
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
            buf,
            pagesize=A4,
            topMargin=20 * mm,
            bottomMargin=20 * mm,
            leftMargin=20 * mm,
            rightMargin=20 * mm,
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
            total_cost=total_cost,
            orientation=orientation,
        )

        # ── Key Metrics ──────────────────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("Owner Summary Report", styles["title"]))
        story.append(Paragraph("Key Metrics", styles["h1"]))
        story.append(Spacer(1, 5 * mm))

        metrics_data: list[list[str]] = [
            ["Metric", "Value"],
            ["Gross Floor Area (GFA)", f"{gfa:.2f} m²"],
            ["Total Rooms", str(len(rooms_list))],
            ["Bedrooms", str(bedroom_count) if bedroom_count else "—"],
            ["Floors", str(floor_count)],
            ["Site Orientation", orientation.capitalize()],
            ["Estimated Total Cost", f"{total_cost:,.2f} THB"],
            ["Budget", f"{budget:,.2f} THB" if budget else "—"],
            ["BOQ Items", str(len(boq_items))],
        ]

        metrics_table = Table(metrics_data, colWidths=[80 * mm, 80 * mm])
        metrics_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0A0D14")),
            ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
            ("FONTSIZE", (0, 0), (-1, 0), 10),
            ("BACKGROUND", (0, 1), (-1, -1), PANEL_BG2),
            ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_COLOR),
            ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name(bold=False)),
            ("FONTSIZE", (0, 1), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, LINE_COLOR),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(metrics_table)

        # ── Discipline Summaries ─────────────────────────────────────────
        story.append(Spacer(1, 10 * mm))
        story.append(Paragraph("Discipline Summaries", styles["h1"]))
        story.append(Spacer(1, 5 * mm))

        for disc_name, disc_label in [
            ("architecture", "Architecture"),
            ("electrical", "Electrical"),
            ("sanitary", "Sanitary"),
            ("civil", "Civil/Structural"),
        ]:
            disc_data = input_data.calc_results.get(disc_name, {})
            if not isinstance(disc_data, dict) or not disc_data:
                continue

            story.append(Paragraph(disc_label, styles["h2"]))
            for label, value in self._discipline_summary_rows(disc_name, disc_data):
                story.append(Paragraph(f"<b>{label}:</b> {value}", styles["body"]))
            story.append(Spacer(1, 3 * mm))

        # ── Cost Breakdown ───────────────────────────────────────────────
        story.append(PageBreak())
        story.append(Paragraph("Cost Breakdown", styles["h1"]))
        story.append(Spacer(1, 5 * mm))

        discipline_totals: dict[str, float] = {}
        for it in boq_items:
            disc = it.get("discipline", "unknown")
            total = float(it.get("total_price_thb", it.get("total_price", 0)))
            discipline_totals[disc] = sum_thb(
                (discipline_totals.get(disc, 0.0), total)
            )

        if discipline_totals:
            cost_data: list[list[str]] = [["Discipline", "Total (THB)"]]
            for disc, total in sorted(discipline_totals.items(), key=lambda x: -x[1]):
                label = "Door / Window" if disc == "door_window" else disc.replace("_", " ").capitalize()
                cost_data.append([label, f"{total:,.2f}"])
            cost_data.append(["Grand Total", f"{sum_thb(discipline_totals.values()):,.2f}"])

            cost_table = Table(cost_data, colWidths=[80 * mm, 80 * mm])
            cost_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0A0D14")),
                ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
                ("FONTSIZE", (0, 0), (-1, 0), 10),
                ("BACKGROUND", (0, 1), (-1, -2), PANEL_BG2),
                ("TEXTCOLOR", (0, 1), (-1, -2), TEXT_COLOR),
                ("FONTNAME", (0, 1), (-1, -2), get_pdf_font_name(bold=False)),
                ("BACKGROUND", (0, -1), (-1, -1), HEADER_BG),
                ("TEXTCOLOR", (0, -1), (-1, -1), colors.HexColor("#0A0D14")),
                ("FONTNAME", (0, -1), (-1, -1), get_pdf_font_name(bold=True)),
                ("GRID", (0, 0), (-1, -1), 0.5, LINE_COLOR),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(cost_table)

        # ── Room Schedule ────────────────────────────────────────────────
        if rooms_list:
            story.append(PageBreak())
            story.append(Paragraph("Room Schedule (ตารางห้อง)", styles["h1"]))
            story.append(Spacer(1, 5 * mm))

            room_data: list[list[str]] = [["Room", "Type", "Area (m²)"]]
            for room in rooms_list:
                rname = room.get("name", "Unknown")
                rtype = str(room.get("type", "unknown")).replace("_", " ").title()
                area = room.get("area_m2", 0)
                room_data.append([rname, rtype, f"{area:.2f}"])
            room_data.append(["Total", "", f"{sum(r.get('area_m2', 0) for r in rooms_list):.2f}"])

            room_table = Table(room_data, colWidths=[55 * mm, 55 * mm, 50 * mm])
            room_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0A0D14")),
                ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
                ("FONTSIZE", (0, 0), (-1, 0), 10),
                ("BACKGROUND", (0, 1), (-1, -1), PANEL_BG2),
                ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_COLOR),
                ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name(bold=False)),
                ("FONTSIZE", (0, 1), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, LINE_COLOR),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(room_table)

        # ── Site / Lot Info ─────────────────────────────────────────────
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
        story.append(Spacer(1, 5 * mm))
        lot_text = f"{lot_info:g} sq.w. ({lot_info * 4.0:,.2f} m²)" if lot_info is not None else "— (not specified)"
        story.append(Paragraph(f"Lot Area: {lot_text}", styles["body"]))

        # ── Solar readiness / installation ───────────────────────────────
        solar_intent, solar_system_type = _solar_contract(input_data)
        if solar_intent != "none":
            story.append(PageBreak())
            story.append(Paragraph("Solar PV System — Preliminary Basis", styles["h1"]))
            story.append(Spacer(1, 5 * mm))

            solar_data = input_data.calc_results.get("solar", {})
            if isinstance(solar_data, dict):
                solar_metrics: list[list[str]] = [
                    ["Parameter", "Value"],
                    ["Intent", solar_intent.replace("_", " ").title()],
                    ["System Type", solar_system_type.replace("_", " ").title()],
                    [
                        "Calculation Status",
                        str(solar_data.get("calculation_status") or "NEEDS_DATA"),
                    ],
                ]
                if solar_data.get("pv_kw") is not None:
                    solar_metrics.append(
                        [
                            "Preliminary Capacity",
                            f"{float(solar_data['pv_kw']):.2f} kWp",
                        ]
                    )
                if solar_data.get("panel_count") is not None:
                    solar_metrics.append(["PV Modules", str(solar_data["panel_count"])])
                if solar_data.get("target_daily_kwh") is not None:
                    solar_metrics.append(
                        [
                            "Target Load Energy",
                            f"{float(solar_data['target_daily_kwh']):.2f} kWh/day",
                        ]
                    )
                roof_area = solar_data.get("roof_area")
                if (
                    isinstance(roof_area, dict)
                    and roof_area.get("required_m2") is not None
                ):
                    solar_metrics.append(
                        [
                            "Reserved Roof Area",
                            f"{float(roof_area['required_m2']):.2f} m²",
                        ]
                    )
                if solar_intent == "ready":
                    solar_metrics.append(
                        ["Installation", "Future tie-in only; equipment not installed"]
                    )
                elif solar_intent == "installed":
                    system_cost, price_statuses = _source_backed_solar_boq_total(
                        input_data
                    )
                    if system_cost > 0:
                        status_label = ", ".join(sorted(price_statuses))
                        solar_metrics.append(
                            [
                                "Solar BOQ-ELEC Total",
                                f"{system_cost:,.2f} THB ({status_label})",
                            ]
                        )
                    else:
                        solar_metrics.append(
                            ["Solar BOQ-ELEC Total", "NEEDS_PRICE_SOURCE"]
                        )
                solar_metrics.append(
                    [
                        "Savings / Payback",
                        "Not calculated without an approved tariff profile",
                    ]
                )
                solar_table = Table(solar_metrics, colWidths=[80 * mm, 80 * mm])
                solar_table.setStyle(
                    TableStyle(
                        [
                            ("FONTNAME", (0, 0), (-1, -1), get_pdf_font_name()),
                            ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
                            ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0A0D14")),
                            ("GRID", (0, 0), (-1, -1), 0.5, LINE_COLOR),
                            ("BACKGROUND", (0, 1), (-1, -1), PANEL_BG2),
                            ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_COLOR),
                            ("FONTSIZE", (0, 1), (-1, -1), 9),
                            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ]
                    )
                )
                story.append(solar_table)

        # ── EV Charger ───────────────────────────────────────────────────
        if input_data.has_ev:
            story.append(Spacer(1, 10 * mm))
            story.append(Paragraph("EV Charger Information", styles["h2"]))
            ev_circuit = _ev_circuit(input_data)
            if ev_circuit is None:
                story.append(
                    Paragraph(
                        "NEEDS_ELECTRICAL_RESULT: no calculated EV circuit is available.",
                        styles["body"],
                    )
                )
            else:
                story.append(
                    Paragraph(
                        "Calculated dedicated circuit: "
                        f"{ev_circuit.get('circuit_id', 'unassigned')}, "
                        f"{float(ev_circuit['power_w']) / 1000.0:.2f} kW, "
                        f"breaker {float(ev_circuit['breaker_a']):g} AT.",
                        styles["body"],
                    )
                )

        # ── Disclaimer ───────────────────────────────────────────────────
        story.append(Spacer(1, 20 * mm))
        story.append(Paragraph(self.get_disclaimer(), styles["small"]))
        story.append(Paragraph(
            "รายงานนี้สร้างโดยอัตโนมัติจากระบบ SCAFFOLD — "
            "โปรดตรวจสอบโดยวิศวกรผู้มีใบอนุญาตก่อนใช้งาน",
            styles["small"],
        ))

        # Build PDF with PRELIMINARY watermark on every page
        doc.build(story, onFirstPage=_prelim_watermark, onLaterPages=_prelim_watermark)
        buf.seek(0)
        content = finalize_archival_pdf(buf.getvalue())

        metadata: dict[str, Any] = {
            "gfa_m2": gfa,
            "room_count": len(rooms_list),
            "floor_count": floor_count,
            "estimated_cost_thb": total_cost,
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
    ) -> None:
        """Append the owner-facing executive summary form page."""
        generated_date = str(header.get("generated_at", "")).split("T")[0] or "-"
        budget_text = f"{budget:,.2f} THB" if budget else "Not provided"
        estimate_text = f"{total_cost:,.2f} THB" if total_cost else "Pending BOQ pricing"
        variance_text = (
            f"{(budget - total_cost):,.2f} THB"
            if budget is not None and total_cost
            else "Pending estimate"
        )

        story.append(Paragraph("EXECUTIVE SUMMARY", styles["executive_title"]))
        story.append(
            Paragraph("Owner Summary Report · รายงานสรุปโครงการสำหรับเจ้าของบ้าน", styles["subtitle"])
        )
        story.append(Spacer(1, 4 * mm))
        story.append(self._summary_table(
            [
                ["PROJECT NAME (ชื่อโครงการ)", input_data.project_name or "-", "DATE (วันที่)", generated_date],
                ["PREPARED BY (ผู้จัดทำ)", "SCAFFOLD", "PROJECT LEAD (ผู้รับรอง)", "รอวิศวกรตรวจสอบ (Engineer Review Pending)"],
                ["COMPANY CONTACT INFO", "SCAFFOLD", "ON-SITE CONTACT INFO", "รอเจ้าของบ้านยืนยัน (Owner confirmation required)"],
            ],
            [42 * mm, 58 * mm, 36 * mm, 34 * mm],
            styles,
        ))

        self._append_section_table(
            story,
            styles,
            "PROJECT STATUS OVERVIEW · ภาพรวมสถานะโครงการ",
            [["MILESTONE (ระยะงาน)", "STATUS (สถานะ)", "START DATE", "COMPLETION DATE"],
             ["LOD 200-300 Draft (แบบร่างเบื้องต้น)", "Preliminary (เบื้องต้น)", generated_date, "รอวิศวกรลงนามรับรอง"]],
            [56 * mm, 46 * mm, 34 * mm, 34 * mm],
        )
        self._append_section_table(
            story,
            styles,
            "BUDGET UPDATES · สรุปงบประมาณเบื้องต้น",
            [["ENHANCEMENTS (ขอบเขต)", "ESTIMATES (ประมาณการ)", "VARIANCE (ส่วนต่าง)", "TIME AND MATERIALS UPDATE (งบตั้งไว้)"],
             ["ประมาณการจากแบบจำลอง (Model-derived scope)", estimate_text, variance_text, budget_text]],
            [43 * mm, 43 * mm, 42 * mm, 42 * mm],
        )
        self._append_section_table(
            story,
            styles,
            "PROJECT ISSUES",
            [["ISSUE SUMMARY", "PLAN"],
             ["Construction-grade verification pending", "Engineer review and source-ledger validation before release"]],
            [55 * mm, 115 * mm],
        )
        self._append_section_table(
            story,
            styles,
            "PROJECT RISKS",
            [["RISK", "PLAN", "PROBABILITY", "IMPACT"],
             ["Preliminary data may change", "Lock dimensions, BOQ, and engineering assumptions before construction use", "Medium", "Cost / schedule"]],
            [45 * mm, 75 * mm, 25 * mm, 25 * mm],
        )
        self._append_section_table(
            story,
            styles,
            "PROJECT CHANGE ORDERS",
            [["DETAILS", "STATUS"],
             ["No owner-approved change order recorded in this design run", "No change"]],
            [120 * mm, 50 * mm],
        )
        self._append_section_table(
            story,
            styles,
            "PROJECT SUMMARY NOTES",
            [["NOTES"],
             [
                 (
                     f"{floor_count} floor(s), {room_count} room(s), GFA {gfa:.2f} m2, "
                     f"orientation {orientation.capitalize()}, budget {budget_text}."
                 )
             ]],
            [170 * mm],
        )

    def _append_section_table(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        title: str,
        rows: list[list[str]],
        widths: list[float],
    ) -> None:
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(title, styles["section_label"]))
        story.append(self._summary_table(rows, widths, styles))

    def _summary_table(
        self,
        rows: list[list[str]],
        widths: list[float],
        styles: dict[str, ParagraphStyle],
    ) -> Table:
        table_rows = [
            [Paragraph(str(cell), styles["table_cell"]) for cell in row]
            for row in rows
        ]
        table = Table(table_rows, colWidths=widths, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
            ("TEXTCOLOR", (0, 0), (-1, 0), TEXT_COLOR),
            ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F7F9FC")),
            ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_COLOR),
            ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name(bold=False)),
            ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.45, LINE_COLOR),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        return table

    def _discipline_summary_rows(self, discipline: str, data: dict[str, Any]) -> list[tuple[str, str]]:
        """Return labelled summary rows without exposing raw internal keys."""
        if discipline == "architecture":
            rooms = data.get("rooms", [])
            return [
                ("Gross Floor Area", f"{self._safe_number(data.get('gfa_m2')):.2f} m2"),
                ("Floors", str(data.get("floor_count", "-"))),
                ("Rooms", str(len(rooms) if isinstance(rooms, list) else "-")),
            ]
        if discipline == "electrical":
            circuits = data.get("circuits", [])
            return [
                ("Circuits", str(len(circuits) if isinstance(circuits, list) else "-")),
                ("Main Breaker", f"{self._safe_number(data.get('main_breaker_a')):.0f} A"),
                ("Total Demand", f"{self._safe_number(data.get('total_demand_w')):.0f} W"),
            ]
        if discipline == "sanitary":
            return [
                ("Fixture Count", str(data.get("fixture_count", "-"))),
                ("Daily Demand", f"{self._safe_number(data.get('daily_demand_l')):.0f} L/day"),
                ("Pump Power", f"{self._safe_number(data.get('pump_power_w')):.0f} W"),
            ]
        if discipline == "civil":
            return [
                ("Slab Dead Load", f"{self._safe_number(data.get('slab_dead_load_kn_m2')):.2f} kN/m2"),
                ("Total Dead Load", f"{self._safe_number(data.get('total_dead_load_kn')):.2f} kN"),
                ("Total Live Load", f"{self._safe_number(data.get('total_live_load_kn')):.2f} kN"),
            ]
        return []

    @staticmethod
    def _safe_number(value: Any) -> float:
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    def _build_styles(self) -> dict[str, ParagraphStyle]:
        """Build ReportLab paragraph styles matching dark theme."""
        return {
            "executive_title": ParagraphStyle(
                "ExecutiveTitle", fontName=get_pdf_font_name(bold=True), fontSize=22, leading=28,
                textColor=TEXT_COLOR, alignment=TA_CENTER, spaceAfter=2 * mm,
            ),
            "section_label": ParagraphStyle(
                "SectionLabel", fontName=get_pdf_font_name(bold=True), fontSize=10, leading=14,
                textColor=TEXT_COLOR, alignment=TA_LEFT, spaceBefore=2 * mm, spaceAfter=1 * mm,
            ),
            "table_cell": ParagraphStyle(
                "TableCell", fontName=get_pdf_font_name(bold=False), fontSize=8,
                textColor=TEXT_COLOR, leading=10,
            ),
            "title": ParagraphStyle(
                "Title", fontName=get_pdf_font_name(bold=True), fontSize=28, leading=34,
                textColor=GOLD, alignment=TA_CENTER, spaceAfter=4 * mm,
            ),
            "subtitle": ParagraphStyle(
                "Subtitle", fontName=get_pdf_font_name(bold=False), fontSize=14, leading=18,
                textColor=TEXT_SOFT, alignment=TA_CENTER, spaceAfter=8 * mm,
            ),
            "h1": ParagraphStyle(
                "H1", fontName=get_pdf_font_name(bold=True), fontSize=18, leading=23,
                textColor=GOLD, spaceBefore=6 * mm, spaceAfter=3 * mm,
            ),
            "h2": ParagraphStyle(
                "H2", fontName=get_pdf_font_name(bold=True), fontSize=13, leading=17,
                textColor=TEXT_COLOR, spaceBefore=4 * mm, spaceAfter=2 * mm,
            ),
            "body": ParagraphStyle(
                "Body", fontName=get_pdf_font_name(bold=False), fontSize=10,
                textColor=TEXT_COLOR, spaceAfter=2 * mm, leading=14,
            ),
            "small": ParagraphStyle(
                "Small", fontName=get_pdf_font_name(bold=False), fontSize=8,
                textColor=TEXT_SOFT, spaceAfter=1 * mm, leading=11,
            ),
        }

    def _format_value(self, val: Any) -> str:
        """Format a metric value for display."""
        if isinstance(val, float):
            return f"{val:.2f}"
        if isinstance(val, dict):
            return ", ".join(f"{k}: {self._format_value(v)}" for k, v in list(val.items())[:3])
        return str(val)
