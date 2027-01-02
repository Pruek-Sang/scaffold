"""Render the calculator-owned preliminary structural calculation report."""

from __future__ import annotations

import io
import math
from collections import defaultdict
from copy import deepcopy
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.calculators.civil_v2.framing_load_path import verify_roof_distribution
from app.services.calculators.civil_v2.pile_type import pile_type, reinforcement_callout
from app.services.calculators.roof_framing_search import DRAFT_SCOPE
from app.services.calculators.roof_multiport_reanalysis import digest
from app.services.calculators.roof_parameter_register import (
    KEY,
    build_roof_parameter_register,
)
from app.services.calculators.roof_uplift_review import uplift_review_items
from app.services.calculators.structural_document import (
    StructuralCalculationEvidenceError,
    footing_pressure_label,
    foundation_failures,
    pile_load_label,
    resolve_structural_document_source,
    soil_basis_label,
    verify_structural_evidence_manifest,
)
from app.services.calculators.sway_review import WIND_DRIFT_REVIEW, seismic_exempt, seismic_sway, wind_sway
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.document_labels import short_ids
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    BORDER_LIGHT,
    BORDER_SUBTLE,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    REPORT_MARGIN,
    REPORT_PAGE_SIZE,
    REPORT_PRINTABLE_W,
    SLATE_HEADER,
    STATUS_PRELIM_FG,
    SURFACE_ZEBRA,
    build_kpi_card_row,
    build_report_styles,
    humanize_room_type,
    humanize_status_label,
    humanize_warning,
    make_report_page_decorator,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.structural_basis_register import (
    COVER_HEADERS,
    FLOOR_LOAD_HEADERS,
    MATERIAL_HEADERS,
    PENDING_HEADERS,
    ROOF_LOAD_HEADERS,
    cover_rows,
    floor_load_basis,
    floor_load_rows,
    laps_billed,
    material_rows,
    lateral_rows,
    pending_rows,
    roof_load_rows,
    seismic_basis_text,
)

GOLD = colors.HexColor("#111827")
PANEL_BG = colors.white
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")
_SWAY_RESULT: dict[bool | None, str] = {True: "OK", False: "REVIEW", None: "NOT CHECKED"}


def _sway_cell(template: str, *values: object) -> str:
    """Only print a measurement or a drift/limit pair when all its values are available."""
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
        return "-"
    return template.format(*values)


def fit_column_words(
    widths: list[float], rows: list[list[Any]], header: ParagraphStyle, body: ParagraphStyle, padding: float = 6.0,
) -> list[float]:
    """Widen the columns that would split a word, and take the width from columns with room to spare."""
    words: list[float] = []
    lines: list[float] = []
    for column in range(len(widths)):
        cells = [(str(row[column]), body if index else header) for index, row in enumerate(rows)
                 if not isinstance(row[column], Paragraph)]
        # Thai has no spaces between words, so its own line breaking applies.
        words.append(2 * padding + 0.5 + max((stringWidth(word, style.fontName, style.fontSize)
                                              for text, style in cells for word in text.split() if word.isascii()), default=0.0))
        lines.append(2 * padding + 0.5 + max((stringWidth(text, style.fontName, style.fontSize) for text, style in cells), default=0.0))
    if sum(words) > sum(widths):
        return widths
    fitted = [max(pair) for pair in zip(widths, words, strict=True)]
    # Columns that hold their longest text on one line give first. Text that already wraps gives last.
    for floors in ([max(word, line) for word, line in zip(words, lines, strict=True)], words):
        spare = [max(0.0, width - floor) for width, floor in zip(fitted, floors, strict=True)]
        excess = sum(fitted) - sum(widths)
        if excess > 0 and sum(spare) > 0:
            share = min(1.0, excess / sum(spare))
            fitted = [width - share * room for width, room in zip(fitted, spare, strict=True)]
    return fitted


class StructuralCalcGenerator(BaseGenerator):
    """Render STR-CALC without performing engineering calculations."""

    def document_code(self) -> str:
        return "STR-CALC"

    def document_name(self) -> str:
        return "Structural Calculation Report"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        civil = input_data.calc_results.get("civil")
        if not isinstance(civil, dict):
            raise StructuralCalculationEvidenceError(
                "STR-CALC requires calculator-owned civil results."
            )
        runtime_snapshot = deepcopy(input_data.spec_json)
        if isinstance(input_data.mep_design_basis, dict):
            runtime_snapshot["mep_design_basis"] = deepcopy(
                input_data.mep_design_basis
            )
        resolved = resolve_structural_document_source(
            civil,
            runtime_snapshot,
            design_basis_hash=str(
                input_data.mep_design_basis.get("design_basis_hash")
                if isinstance(input_data.mep_design_basis, dict)
                else ""
            ),
        )
        manifest = resolved.get("calculation_evidence_manifest")
        if not isinstance(manifest, dict):
            raise StructuralCalculationEvidenceError(
                "STR-CALC calculation evidence manifest is missing."
            )
        evidence_errors = verify_structural_evidence_manifest(manifest)
        if evidence_errors:
            raise StructuralCalculationEvidenceError(
                "STR-CALC calculation evidence failed verification: "
                + "; ".join(evidence_errors)
            )
        architecture = input_data.calc_results.get("architecture") or {}
        roof_review = self._roof_review_source(
            runtime_snapshot.get("architecture_geometry"),
            architecture.get("roof_design_first_report"),
        )
        roof_register = architecture.get(KEY)
        if roof_register is not None:
            try:
                expected_register = build_roof_parameter_register(
                    runtime_snapshot.get("residential_roof_design_inputs"),
                    runtime_snapshot.get("architecture_geometry"),
                    architecture.get("roof_design_first_report"),
                    schema=roof_register.get("schema") if isinstance(roof_register, dict) else None,
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise StructuralCalculationEvidenceError(
                    "STR-CALC roof parameter register source could not be verified."
                ) from exc
            if roof_register != expected_register:
                raise StructuralCalculationEvidenceError(
                    "STR-CALC roof parameter register differs from the frozen Run."
                )

        buf = io.BytesIO()
        is_preliminary = self.is_preliminary(input_data.spec_json)
        status_label, _, _ = humanize_status_label("preliminary" if is_preliminary else "pass")
        decorator = make_report_page_decorator(
            doc_code="STR-CALC",
            doc_title_th="รายการคำนวณโครงสร้างเบื้องต้น (Structural Calculation)",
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
            title=f"Structural Calculation - {input_data.project_code}",
            author="SCAFFOLD",
            creator="SCAFFOLD",
            subject=f"Design run {input_data.design_run_id}",
        )
        styles = self._build_styles()
        story: list[Any] = []
        self._append_title(story, styles, input_data, manifest, resolved)
        self._append_system(story, styles, resolved)
        story.append(PageBreak())
        self._append_load_basis(story, styles, resolved)
        # Print the preliminary basis with the design loads, never alone after the register.
        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph(self.get_disclaimer(), styles["small"]))
        story.append(
            Paragraph(
                "PRELIMINARY ENGINEERING BASIS (ฐานข้อมูลการออกแบบเบื้องต้น): "
                "ขนาดหน้าตัดชิ้นส่วนโครงสร้าง เหล็กเสริม กำลังรับน้ำหนักดิน แรงลมและแผ่นดินไหว "
                "ต้องผ่านการตรวจสอบและลงนามรับรองโดยวิศวกรโยธาผู้มีใบอนุญาตก่อนนำไปก่อสร้างจริง",
                styles["notice"],
            )
        )
        story.append(PageBreak())
        self._append_room_loads(story, styles, resolved)
        story.append(PageBreak())
        self._append_foundation_basis(story, styles, resolved, input_data)
        if isinstance(resolved.get("civil_v2"), dict):
            # The register of materials, loads and open items fills its own page.
            story.append(PageBreak())
            self._append_materials_and_seismic(
                story, styles, resolved, roof_register=roof_register if isinstance(roof_register, dict) else None,
            )
        else:
            basis_page: list[Any] = [Spacer(1, 5 * mm)]
            self._append_materials_and_seismic(basis_page, styles, resolved)
            story.append(KeepTogether(basis_page))
        if isinstance(resolved.get("civil_v2"), dict):
            story.append(PageBreak())
            geometry = runtime_snapshot.get("architecture_geometry") or {}
            self._append_civil_v2_summary(
                story, styles, resolved["civil_v2"],
                sections=geometry.get("ancillary_geometry"),
                architecture_geometry=geometry,
            )
        if roof_review is not None or roof_register is not None:
            story.append(PageBreak())
        if roof_review is not None:
            self._append_roof_review(story, styles, roof_review)
        if roof_register is not None:
            self._append_roof_parameters(story, styles, roof_register)

        purlins = (resolved.get("civil_v2") or {}).get("roof_purlin_check") or {}
        digests = {str(row["source"]["design_checksum"]) for row in purlins.get("checks", ())
                   if (row.get("source") or {}).get("design_checksum")}
        if roof_register:
            for section in [roof_register.get("policy"), *roof_register["roofs"].values()]:
                if section and section.get("frame_source_sha256"):
                    digests.add(section["frame_source_sha256"])
                if section and section.get("wind_pressures"):
                    digests.add(section["wind_pressures"]["source_sha256"])
        doc.keywords = sorted(digests)
        doc.build(story, onFirstPage=decorator, onLaterPages=decorator)
        content = finalize_archival_pdf(buf.getvalue())
        materials = resolved["materials"]
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format=self.file_format(),
            content=content,
            file_size_bytes=len(content),
            metadata={
                "source_model_schema": manifest["schema"],
                "source_model_hash": manifest["manifest_hash"],
                "calculation_profile_id": resolved["calculation_profile"][
                    "profile_id"
                ],
                **self._load_metadata(resolved),
                "structural_system": materials["structural_system"],
                "seismic_status": resolved["seismic_design"].get(
                    "status", "PROVIDED"
                ),
                "renderer_calculation_policy": "display_only",
            },
        )

    @staticmethod
    def _load_metadata(civil: dict[str, Any]) -> dict[str, Any]:
        """Keep the old one-size footing and average reaction out of per-member results."""
        columns, footing = civil["column_basis"], civil["footing"]
        baseline = {
            "total_dl_kn": civil["total_dead_load_kn"],
            "total_ll_kn": civil["total_live_load_kn"],
            "strength_dead_live_kn": civil["load_combinations"]["strength_dead_live_kn"],
            "column_count": columns["column_count"],
            "load_per_column_kn": columns["load_per_column_kn"],
            "footing_size_m": footing["width_m"],
            "soil_test_required": footing["soil_test_required"],
        }
        v2 = civil.get("civil_v2")
        if not isinstance(v2, dict):
            return baseline
        framing = v2.get("framing") or {}
        equilibrium = framing.get("equilibrium") or {}
        summary = (v2.get("rebar_takeoff") or {}).get("summary") or {}
        soil = (v2.get("profile") or {}).get("soil") or {}
        foundations = v2.get("foundations")
        purlin = v2.get("roof_purlin_check") or {}
        return {
            **({"roof_purlin_check": purlin} if v2.get("roof_purlin_check_version") == 2 else {}),
            "civil_method_version": v2.get("method_version"),
            "column_count": framing.get("column_count_total"),
            "column_count_floor1": framing.get("column_count_floor1"),
            "footing_count": len(foundations) if isinstance(foundations, list) else None,
            "foundation_concrete_volume_m3": (summary.get("concrete_by_category_m3") or {}).get("footing"),
            "total_dl_kn": equilibrium.get("applied_dead_kn"),
            "total_ll_kn": equilibrium.get("applied_live_kn"),
            "soil_test_required": soil.get("soil_test_required", True),
            "legacy_v1_comparison": baseline,
        }

    @staticmethod
    def _load_cards(civil: dict[str, Any]) -> list[tuple[str, str, str]]:
        v2 = civil.get("civil_v2")
        if not v2:
            footing = civil["footing"]
            return [
                ("น้ำหนักบรรทุกรวม (U2)", f"{civil['load_combinations']['strength_dead_live_kn']:.1f} kN",
                 f"DL {civil['total_dead_load_kn']:.1f} / LL {civil['total_live_load_kn']:.1f}"),
                ("ฐานรากเบื้องต้น", f"{footing['width_m']:.2f} m", f"Soil {footing['soil_bearing_kpa']:g} kPa"),
            ]
        eq = (v2.get("framing") or {}).get("equilibrium") or {}
        dead, live = eq.get("applied_dead_kn"), eq.get("applied_live_kn")
        pads = v2.get("foundations") or []
        caps = sum(p.get("foundation_type") == "pile_cap" for p in pads)
        widths = [p["width_m"] for p in pads if p.get("width_m") is not None]
        size = "ดูรายฐาน ข้อ 6"
        if widths and len(widths) == len(pads):
            size = f"B {min(widths):.2f}–{max(widths):.2f} m"
        return [
            ("แรงลงโครงสร้าง V2", f"D {dead:.1f} kN" if dead is not None else "D —",
             f"L {live:.1f} kN" if live is not None else "L —"),
            ("ฐานราก V2", f"{len(pads)} ฐาน · บนเข็ม {caps}" if pads else "HOLD", size),
        ]

    @staticmethod
    def _cover_profile(civil: dict[str, Any]) -> tuple[str, str, str, bool]:
        """Use the member profile throughout the cover, including the system table."""
        if isinstance(civil.get("civil_v2"), dict):
            profile = civil["civil_v2"].get("profile") or {}
            material, soil = profile.get("materials") or {}, profile.get("soil") or {}
            grade = material.get("main_rebar_grade")
            pressure = soil.get("allowable_bearing_kpa")
        else:
            material, soil = civil["materials"], civil["footing"]
            grade = material.get("steel_grade")
            pressure = soil.get("soil_bearing_kpa")
        concrete = material.get("concrete_grade_ksc")
        return (f"{concrete:g} KSC" if concrete is not None else "HOLD", str(grade or "HOLD"),
                f"{pressure:g} kPa" if pressure is not None else "HOLD", soil.get("soil_test_required") is not False)

    def _append_title(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        input_data: GeneratorInput,
        manifest: dict[str, Any],
        civil: dict[str, Any],
    ) -> None:
        materials = civil["materials"]
        concrete, grade, _, _ = self._cover_profile(civil)
        story.extend(
            [
                Paragraph("รายการคำนวณโครงสร้างเบื้องต้น · STRUCTURAL CALCULATION REPORT", styles["title"]),
                Paragraph(
                    f"โครงการ (Project): {escape(short_ids(str(input_data.project_name)))} | "
                    f"รหัส (Code): {escape(short_ids(str(input_data.project_code)))} | "
                    f"Spec v{input_data.spec_version}",
                    styles["subtitle"],
                ),
                Paragraph(
                    "ข้อมูลคำนวณจากแบบรุ่นนี้ • "
                    + escape(str(civil["calculation_profile"]["profile_id"]).replace(
                        "TH_RESIDENTIAL_PRELIMINARY_STRUCTURAL/1", "เกณฑ์โครงสร้างเบื้องต้นสำหรับบ้านพักอาศัยไทย รุ่น 1",
                    ).replace("_", " ")),
                    styles["audit"],
                ),
                Spacer(1, 2 * mm),
                *([Paragraph(
                    "น้ำหนัก D และ L แยกตามผลวิเคราะห์ V2 · ตรวจขนาดและแรงรายฐานในหัวข้อ 6", styles["small"],
                )] if civil.get("civil_v2") else []),
                build_kpi_card_row(
                    [
                        ("ระบบโครงสร้าง (System)", str(materials["structural_system"]), f"{civil['floor_count']} ชั้น (Floors)"),
                        ("คอนกรีต / เหล็กเสริมหลัก", concrete, grade),
                        *self._load_cards(civil),
                    ],
                    total_width=REPORT_PRINTABLE_W,
                ),
                Spacer(1, 4 * mm),
            ]
        )

    def _append_system(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
    ) -> None:
        materials = civil["materials"]
        concrete, grade, pressure, soil_test = self._cover_profile(civil)
        profile = civil["calculation_profile"]
        story.append(Paragraph("0. สถานะการคำนวณและข้อกำหนดเบื้องต้น (Calculation Status)", styles["h1"]))
        data = [
            ["รายการพารามิเตอร์ (Parameter)", "ค่าอ้างอิง (Value)", "สถานะ (Status)"],
            ["ระบบโครงสร้าง (Structural system)", materials["structural_system"], "Profile-owned"],
            ["กำลังอัดคอนกรีต (Concrete grade)", concrete, "Profile-owned"],
            ["ชั้นคุณภาพเหล็กเสริม (Steel grade)", grade, "Profile-owned"],
            ["หน่วยความยาว (Length input unit)", "m", "Calculator unit convention"],
            ["หน่วยมวลอุปกรณ์เสริม (Equipment mass unit)", "kg", "Calculator unit convention"],
            ["ขอบเขตข้อมูล (Inventory scope)", str(civil["inventory_scope"]).replace("_", " ").title(), "Frozen Design Run"],
            ["จำนวนชั้น (Floors)", str(civil["floor_count"]), "Frozen Design Run"],
            ["กำลังรับน้ำหนักดินเบื้องต้น (Soil bearing)", pressure, "Soil profile V2" if civil.get("civil_v2") else "Preliminary"],
            ["การเจาะสำรวจดิน (Soil test)", "REQUIRED (ต้องเจาะสำรวจ)" if soil_test else "Provided", "Gate"],
            ["แหล่งที่มาโปรไฟล์ (Profile source)", str(profile["source_status"]).replace("_", " ").title(), str(profile.get("standard_profile_version") or "compatibility")],
        ]
        self._append_table(story, data, [48 * mm, 66 * mm, 48 * mm])

    def _append_load_basis(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
    ) -> None:
        compared = " · V1 เทียบเท่านั้น" if isinstance(civil.get("civil_v2"), dict) else ""
        if compared:
            story.append(Paragraph(
                "ค่าในข้อ 1 ถึง 4 เป็นการคำนวณแบบเดิมเก็บไว้เทียบ ค่าที่ใช้ออกแบบฐานราก คาน และพื้นอยู่ในข้อ 5 และ 6.2",
                styles["notice"],
            ))
        story.append(Paragraph(f"1. ฐานน้ำหนักบรรทุกคงที่ (Dead Load Basis){compared}", styles["h1"]))
        dead_rows = [["องค์ประกอบ (Component)", "น้ำหนักบรรทุก (Load, kN/m²)", "แหล่งอ้างอิง (Authority)"]]
        for name, value in civil["dead_load_components_kn_m2"].items():
            dead_rows.append([name.replace("_", " ").title(), f"{value:.3f}", "Calculator profile"])
        dead_rows.append(["รวมทั้งหมด (Total)", f"{civil['total_dead_load_kn_m2']:.3f}", "Calculator aggregate"])
        self._append_table(story, dead_rows, [64 * mm, 42 * mm, 56 * mm])

        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph(f"2. ฐานน้ำหนักบรรทุกจร (Live Load Basis){compared}", styles["h1"]))
        live_rows = [["ประเภทห้อง (Room Type)", "น้ำหนักบรรทุกจร (Live Load, kN/m²)", "แหล่งอ้างอิง (Authority)"]]
        live_table = civil["calculation_profile"]["live_load_kn_m2"]
        for room_type in sorted(live_table):
            live_rows.append(
                [humanize_room_type(room_type), f"{float(live_table[room_type]):.3f}", "Calculator profile"]
            )
        self._append_table(story, live_rows, [64 * mm, 42 * mm, 56 * mm])

        combinations = civil["calculation_profile"]["load_combinations"]
        dead_only = combinations["strength_dead_only"]
        dead_live = combinations["strength_dead_live"]
        story.append(Spacer(1, 5 * mm))
        story.append(
            Paragraph(
                "Frozen strength combinations: "
                f"U1 = {dead_only['dead_factor']:g}D + {dead_only['live_factor']:g}L; "
                f"U2 = {dead_live['dead_factor']:g}D + {dead_live['live_factor']:g}L."
                + (" ชุดแรงที่ใช้ออกแบบอยู่ในแผ่น C3" if compared else ""),
                styles["ref"],
            )
        )
        story.append(
            Paragraph(
                "Reference status: TBC 2562 applicability and the selected load "
                "combination profile require licensed structural engineer confirmation. "
                "The renderer displays the frozen calculator profile without changing "
                "its factors.",
                styles["ref"],
            )
        )

    def _append_room_loads(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
    ) -> None:
        title = "3. Room-by-Room Gravity Loads"
        if isinstance(civil.get("civil_v2"), dict):
            title += " (V1 comparison only)"
        story.append(Paragraph(title, styles["h1"]))
        rows = [["Room", "Floor", "Area", "DL", "LL", "U1", "U2"]]
        for room in civil["room_loads"]:
            rows.append(
                [
                    room["name"],
                    str(room["floor_number"]),
                    f"{room['area_m2']:.2f}",
                    f"{room['dead_load_kn']:.2f}",
                    f"{room['live_load_kn']:.2f}",
                    f"{room['combo_dead_only_kn']:.2f}",
                    f"{room['combo_dead_live_kn']:.2f}",
                ]
            )
        self._append_table(
            story,
            rows,
            [38 * mm, 15 * mm, 20 * mm, 22 * mm, 22 * mm, 22 * mm, 24 * mm],
        )

        combo = civil["load_combinations"]
        totals = [
            ["Building aggregate (V1)" if civil.get("civil_v2") else "Building aggregate", "Value", "Unit"],
            ["Dead load including equipment", f"{civil['total_dead_load_kn']:.2f}", "kN"],
            ["Additional tank/solar/HVAC dead load", f"{civil['additional_dead_load_kn']:.2f}", "kN"],
            ["Live load", f"{civil['total_live_load_kn']:.2f}", "kN"],
            ["U1 strength dead-only", f"{combo['strength_dead_only_kn']:.2f}", "kN"],
            ["U2 strength dead-live", f"{combo['strength_dead_live_kn']:.2f}", "kN"],
        ]
        story.append(Spacer(1, 7 * mm))
        self._append_table(story, totals, [84 * mm, 42 * mm, 36 * mm])
        civil_v2 = civil.get("civil_v2")
        if isinstance(civil_v2, dict) and civil_v2.get("foundations"):
            framing = civil_v2.get("framing") or {}
            sog_ll = (framing.get("slab_on_ground_totals_kn") or {}).get("live_kn")
            sog_note = (
                f" Slab-on-ground live load (V2) = {float(sog_ll):.3f} kN."
                if sog_ll is not None
                else ""
            )
            story.append(Spacer(1, 3 * mm))
            story.append(
                Paragraph(
                    "Note (Civil Level 2): "
                    "Section 3 above preserves the V1 room-area baseline for audit continuity."
                    f"{sog_note} Authoritative Level 2 tributary load path, {civil['floor_count']}-storey framing, and per-pad foundation checks govern in Section 6.2 below.",
                    styles["notice"],
                )
            )

    def _append_foundation_basis(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
        input_data: GeneratorInput,
    ) -> None:
        title = "4. Preliminary Column and Footing Basis"
        if isinstance(civil.get("civil_v2"), dict):
            title += " (V1 comparison only)"
        story.append(Paragraph(title, styles["h1"]))
        columns = civil["column_basis"]
        footing = civil["footing"]
        col_st = humanize_warning(columns["source_status"])
        ft_st = humanize_warning(footing["source_status"])
        rows = [
            ["รายการพารามิเตอร์ (Parameter)", "ค่าอ้างอิง (Value)", "สถานะ (Status)"],
            ["วิธีการกระจายแรงเสา (Column distribution)", str(columns["method"]).replace("_", " ").title(), col_st],
            ["จำนวนเสาเบื้องต้น (Preliminary column count)", str(columns["column_count"]), col_st],
            ["น้ำหนักบรรทุกต่อเสา (Load per column)", f"{columns['load_per_column_kn']:.3f} kN", col_st],
            ["กำลังรับน้ำหนักดินปลอดภัย (Allowable soil bearing)", f"{footing['soil_bearing_kpa']:.3f} kPa", "รอเจาะสำรวจดิน (Needs soil test)"],
            ["พื้นที่ฐานรากต้องการ (Required footing area)", f"{footing['required_area_m2']:.3f} m²", ft_st],
            ["ความกว้างฐานรากสี่เหลี่ยมจัตุรัส (Square footing width)", f"{footing['width_m']:.3f} m", ft_st],
        ]
        self._append_table(story, rows, [70 * mm, 48 * mm, 44 * mm])
        story.append(Spacer(1, 6 * mm))
        story.append(
            Paragraph(
                "The column distribution and footing are preliminary allocation "
                "checks, not construction member design. Soil testing and an "
                "engineer-selected framing system remain mandatory.",
                styles["notice"],
            )
        )
        bearing = civil.get("grade_beam_bearing_screen")
        if bearing:
            story.append(Spacer(1, 5 * mm))
            story.append(Paragraph("Service bearing with preliminary grade beams", styles["h1"]))
            story.append(Paragraph(
                f"Assumed allowable pressure: {bearing['assumed_allowable_bearing_kpa']:.3f} kPa. "
                f"{bearing['method']}. {bearing['limitations']}", styles["notice"],
            ))
            geometry = input_data.spec_json.get("architecture_geometry") or {}
            ancillary = geometry.get("ancillary_geometry") or {}
            column_names = {row["id"]: row["column_label"] for row in ancillary.get("columns", [])}
            footing_names = {
                row["id"]: " · ".join(filter(None, (
                    row.get("footing_type_code"), column_names.get(row.get("column_id")),
                )))
                for row in ancillary.get("footings", [])
            }
            pressure_rows = [["Footing / column", "Beam reaction (kN)", "Pressure (kPa)", "Screen result"]]
            pressure_rows.extend([
                footing_names.get(row["footing_id"]) or "Drawing tag unavailable", f"{row['grade_beam_reaction_kn']:.3f}",
                f"{row['average_service_pressure_kpa']:.3f}",
                "EXCEEDS ASSUMPTION" if row["exceeds_assumed_bearing"] else "Within assumption",
            ] for row in bearing["rows"])
            self._append_table(story, pressure_rows, [40 * mm, 43 * mm, 38 * mm, 41 * mm])

    def _append_materials_and_seismic(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
        *,
        roof_register: dict[str, Any] | None = None,
    ) -> None:
        story.append(Paragraph("5. Material Basis", styles["h1"]))
        civil_v2 = civil.get("civil_v2")
        if isinstance(civil_v2, dict):
            self._append_basis_register(story, styles, civil_v2, roof_register)
        else:
            materials = civil["materials"]
            material_rows = [
                ["Parameter", "Value", "Source"],
                ["Structural system", materials["structural_system"], "StandardProfile"],
                ["Specified concrete strength", f"{materials['concrete_grade_ksc']:g} KSC", "StandardProfile"],
                ["Reinforcement grade", materials["steel_grade"], "StandardProfile"],
            ]
            self._append_table(story, material_rows, [62 * mm, 54 * mm, 46 * mm])

        story.append(Spacer(1, 7 * mm))
        story.append(Paragraph(
            "6.1 Seismic and Site Data" if isinstance(civil.get("civil_v2"), dict) else "6. Seismic and Site Data",
            styles["h1"],
        ))
        seismic = civil["seismic_design"]
        if isinstance(civil_v2, dict) and civil_v2.get("lateral_analysis"):
            self._append_lateral_analysis(story, styles, civil_v2)
        elif seismic.get("status") == "NEEDS_SITE_DATA":
            rows = [
                ["Parameter", "Status"],
                ["Seismic hazard parameters", "Site data required"],
                ["Site class / soil profile", "Site data required"],
                ["Design category and response factor", "ENGINEER SELECTION REQUIRED"],
            ]
            self._append_table(story, rows, [82 * mm, 80 * mm])
        else:
            rows = [["Parameter", "Frozen value"]]
            for key in sorted(seismic):
                rows.append([key.replace("_", " ").title(), str(seismic[key])])
            self._append_table(story, rows, [82 * mm, 80 * mm])

    def _append_lateral_analysis(self, story: list[Any], styles: dict[str, ParagraphStyle], civil_v2: dict[str, Any]) -> None:
        """Whole-building wind and seismic result of this Run, with each storey, joint and tie beam check."""
        record = civil_v2["lateral_analysis"]
        story.append(Paragraph(escape(seismic_basis_text(civil_v2["profile"]["seismic"])), styles["small"]))
        rows = lateral_rows(civil_v2)
        if rows:
            self._append_table(story, [["รายการ", "ค่าของรอบนี้"], *rows], [62 * mm, 116 * mm])
        quake = record.get("seismic") or {}
        storeys = record.get("storeys") or []
        if storeys:
            table: list[list[Any]] = [["Storey", "Height (m)", "Wind V (kN)", f"Wind drift (review h/{WIND_DRIFT_REVIEW})", "Wind result",
                                       "Seismic V (kN)", "Drift / limit (mm)", "P-Delta", "Seismic result"]]
            exempt = seismic_exempt(record)
            for row in storeys:
                seismic = seismic_sway(row)
                table.append([
                    f"{row['storey']} {row['axis']}", f"{row['height_m']:.2f}",
                    _sway_cell("{:.2f}", row.get("wind_shear_kn")),
                    _sway_cell("h/{}", row.get("wind_drift_ratio")),
                    _SWAY_RESULT[wind_sway(row)],
                    _sway_cell("{:.2f}", row.get("seismic_shear_kn")),
                    _sway_cell("{:.2f} / {:.2f}", row.get("seismic_drift_mm"), row.get("seismic_drift_limit_mm")),
                    _sway_cell("{:.3f}", row.get("stability")),
                    "EXEMPT" if seismic is None and exempt else _SWAY_RESULT[seismic]])
            story.append(Paragraph("Storey shear and drift", styles["h2"]))
            self._append_table(story, table, [width * mm for width in (15, 17, 18, 22, 20, 20, 28, 17, 21)])
        columns = [row for row in civil_v2.get("column_designs") or [] if row.get("lateral")]
        if columns:
            table = [["Column", "Case", "Pu (kN)", "Mux / phiMnx (kNm)", "Muy / phiMny (kNm)", "Bending", "Shear", "Result"]]
            for row in columns:
                sway = row["lateral"]
                table.append([
                    row["column_label"], sway["combo_id"], f"{sway['pu_kn']:.2f}", f"{sway['mux_knm']:.2f} / {sway['phi_mnx_knm']:.2f}",
                    f"{sway['muy_knm']:.2f} / {sway['phi_mny_knm']:.2f}",
                    f"{sway['utilization']:.3f}" if sway["utilization"] is not None else "-", f"{sway['shear_utilization']:.3f}",
                    "OK" if sway["passed"] else "REVIEW"])
            story.append(Paragraph("Columns with lateral load", styles["h2"]))
            self._append_table(story, table, [width * mm for width in (19, 32, 18, 32, 32, 16, 14, 15)])
        beams = [row for row in civil_v2.get("beam_designs") or [] if row.get("lateral")]
        if beams:
            table = [["Beam", "End M +/- (kNm)", "Top bars phiMn (kNm)", "Span M (kNm)", "V (kN)", "Use"]]
            table.extend([row["beam_code"], f"{row['lateral']['end_knm']:.2f}", f"{row['lateral']['phi_mn_top_knm']:.2f}",
                          f"{row['lateral']['span_knm']:.2f}", f"{row['lateral']['vu_kn']:.2f}", f"{row['lateral']['utilization']:.3f}"]
                         for row in beams)
            story.append(Paragraph("Beams with lateral load", styles["h2"]))
            self._append_table(story, table, [width * mm for width in (24, 34, 40, 30, 28, 22)])
        if quake.get("applied"):
            table = [["Check", "Demand (kN)", "Strength (kN)", "Result"]]
            table.extend([f"Joint {row['column_label']} {row['axis']}", f"{row['vj_kn']:.2f}", f"{row['phi_vn_kn']:.2f}",
                          "OK" if row["passed"] else "REVIEW"] for row in record.get("joints") or [])
            table.extend([f"Tie beam {row['beam_code']}", f"{row['tie_kn']:.2f}", f"{row['phi_tn_kn']:.2f}",
                          "OK" if row["passed"] else "REVIEW"] for row in record.get("tie_beams") or [])
            if len(table) > 1:
                story.append(Paragraph("Joints and foundation tie beams", styles["h2"]))
                self._append_table(story, table, [width * mm for width in (58, 40, 40, 40)])
        notes = [*(record.get("assumptions") or ()), *(record.get("gaps") or ())]
        if record.get("columns_outside_frame"):
            notes.append("เสาที่ไม่อยู่ในโครงรับแรงด้านข้าง: " + ", ".join(record["columns_outside_frame"]))
        for note in notes:
            story.append(Paragraph(escape(str(note)), styles["small"]))

    def _append_basis_register(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil_v2: dict[str, Any],
        roof_register: dict[str, Any] | None,
    ) -> None:
        """Print the materials, covers, loads and open items the member design was run with."""
        parts: list[tuple[str, list[str], list[list[str]], list[float]]] = [
            ("5.1 วัสดุและชั้นคุณภาพ", MATERIAL_HEADERS, material_rows(civil_v2, roof_register), [44, 54, 40, 40]),
            ("5.2 ระยะหุ้มเหล็ก", COVER_HEADERS, cover_rows(civil_v2), [74, 40, 64]),
            (f"5.3 น้ำหนักบนพื้นที่ใช้ออกแบบ · {floor_load_basis(civil_v2)}",
             FLOOR_LOAD_HEADERS, floor_load_rows(civil_v2), [78, 30, 30, 40]),
            ("5.4 แรงบนผืนหลังคาที่ใช้ตรวจแป (kN/m²)", ROOF_LOAD_HEADERS, roof_load_rows(civil_v2),
             [48, 26, 26, 26, 26, 26]),
            ("5.5 รายการที่ยังต้องยืนยันก่อนใช้แบบ", PENDING_HEADERS, pending_rows(civil_v2, roof_register), [46, 76, 56]),
        ]
        for title, headers, rows, widths in parts:
            if not rows:
                continue
            block: list[Any] = [Paragraph(title, styles["ref"])]
            self._append_table(block, [headers, *rows], widths)
            block.append(Spacer(1, 3 * mm))
            story.append(KeepTogether(block))

    def _append_table(
        self,
        story: list[Any],
        rows: list[list[Any]],
        widths: list[float],
    ) -> None:
        total_w = sum(widths) or 1.0
        scaled_widths = [REPORT_PRINTABLE_W * (w / total_w) for w in widths]
        st = build_report_styles()
        wrapped: list[list[Any]] = []
        for r_idx, row in enumerate(rows):
            if r_idx == 0:
                wrapped.append([
                    cell if isinstance(cell, Paragraph) else Paragraph(escape(str(cell)), st["th"])
                    for cell in row
                ])
            else:
                wrapped.append([
                    cell if isinstance(cell, Paragraph) else Paragraph(escape(str(cell)), st["td"])
                    for cell in row
                ])
        table = Table(wrapped, colWidths=fit_column_words(scaled_widths, rows, st["th"], st["td"]), repeatRows=1, hAlign="LEFT")
        table.setStyle(self._table_style(row_count=len(wrapped)))
        story.append(table)

    def _append_roof_bearing_table(self, story: list[Any], framing: dict[str, Any]) -> None:
        """List the unfactored roof actions and the carriers at every bearing column."""
        carriers: dict[str, set[str]] = {}
        for support in framing["roof_distribution"]["supports"]:
            carriers.setdefault(support["stack_id"], set()).update(support["source_carrier_ids"])
        rows: list[list[Any]] = [[
            "Column", "Grid", "Dead (kN)", "Roof live (kN)", "Wind down (kN)", "Uplift (kN)", "Carriers",
        ]]
        rows += [
            [row["column_label"], row["grid_ref"],
             *(f"{row['components'][key]:.3f}" for key in (
                 "dead_roof_equip_kn", "roof_live_kn", "wind_down_kn", "wind_uplift_kn")),
             ", ".join(item.replace("_", " ") for item in sorted(carriers[row["stack_id"]]))]
            for row in framing["column_reactions"] if row["stack_id"] in carriers
        ]
        self._append_table(story, rows, [18, 12, 18, 20, 20, 18, 56])

    @staticmethod
    def _roof_review_source(snapshot: Any, report: Any) -> dict[str, Any] | None:
        basis = snapshot.get("roof_framing_draft_basis") if isinstance(snapshot, dict) else None
        search = basis.get("candidate_search") if isinstance(basis, dict) else None
        if not isinstance(basis, dict) or not isinstance(search, dict) or search.get("scope") != DRAFT_SCOPE:
            if report is None:
                return None
            raise StructuralCalculationEvidenceError("STR-CALC roof draft has no frozen candidate search.")
        delivery = report.get("delivery") if isinstance(report, dict) else None
        basis_sha256 = basis.get("basis_sha256")
        basis_body = {key: value for key, value in basis.items() if key != "basis_sha256"}
        if (
            not isinstance(report, dict)
            or report.get("framing_basis_sha256") != basis_sha256
            or digest(basis_body) != basis_sha256
            or not isinstance(delivery, dict)
            or delivery != search.get("review_delivery")
            or report.get("capacity_approval") is not False
            or report.get("construction_approval") is not False
        ):
            raise StructuralCalculationEvidenceError("STR-CALC roof draft disposition differs from the frozen Run.")
        return delivery

    def _append_roof_review(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        delivery: dict[str, Any],
    ) -> None:
        story.append(Paragraph("Roof calculation and review status", styles["h1"]))
        story.append(Paragraph(
            "PRELIMINARY / NOT FOR CONSTRUCTION / ENGINEER REVIEW REQUIRED",
            styles["notice"],
        ))
        text = (
            f"Delivery {delivery['delivery_status']} | "
            f"Calculation {delivery['calculation_status']} | Review {delivery['review_status']}"
        )
        story.append(Paragraph(escape(text), styles["notice"]))
        labels = {
            "whole_joint": "Whole roof joints",
            "bearing_link": "Bearing links",
            "bearing_contact": "Bearing contacts",
        }
        for identity, frame in sorted(delivery["frame_sources"].items()):
            text = f"Roof {identity} | Load basis {frame['load_basis_status']}"
            story.append(Paragraph(escape(text), styles["ref"]))
            rows: list[list[Any]] = [["Rating", "Required", "Pass", "Fail", "Incomplete"]]
            for kind, label in labels.items():
                counts = frame["counts"][kind]
                rows.append([label, counts["required"], counts["pass"], counts["fail"], counts["incomplete"]])
            self._append_table(story, rows, [54 * mm, 27 * mm, 27 * mm, 27 * mm, 27 * mm])
            story.append(Spacer(1, 4 * mm))
        for heading, reasons in (
            ("Open calculation evidence", delivery["pending_reasons"]),
            ("Blocking findings", delivery["blocking_reasons"]),
        ):
            if reasons:
                story.append(Paragraph(heading, styles["h1"]))
                for reason in reasons:
                    story.append(Paragraph(escape(reason.replace("_", " ")), styles["ref"]))
        story.append(Spacer(1, 6 * mm))

    def _append_roof_parameters(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        register: dict[str, Any],
    ) -> None:
        parameter_names = {
            "alpha_cc": "ตัวคูณกำลังอัดคอนกรีต (alpha cc)",
            "beta_w": "ตัวประกอบรอยเชื่อม (beta w)",
            "gamma_c": "ตัวประกอบคอนกรีต (gamma c)",
            "gamma_s": "ตัวประกอบเหล็กเสริม (gamma s)",
            "gamma_m0": "ตัวประกอบกำลังหน้าตัด (gamma M0)",
            "gamma_m1": "ตัวประกอบเสถียรภาพ (gamma M1)",
            "gamma_m2": "ตัวประกอบกำลังจุดต่อ (gamma M2)",
            "utilization_limit": "ขีดจำกัดอัตราการใช้กำลัง",
        }
        story.append(Paragraph("7. Roof Parameter Register", styles["h1"]))
        story.append(Paragraph(
            "PRELIMINARY / NOT FOR CONSTRUCTION / ENGINEER REVIEW REQUIRED",
            styles["notice"],
        ))
        cell_style = ParagraphStyle("RoofRegisterCell", parent=styles["small"], spaceAfter=0)
        sections = []
        if register["policy"] is not None:
            sections.append(("Input policy and reference values", register["policy"]))
        sections.extend((f"Roof {identity}: applied analysis values", section)
                        for identity, section in register["roofs"].items())
        for title, section in sections:
            story.append(Paragraph(escape(title), styles["h1"]))
            if section is register.get("policy"):
                story.append(Paragraph(
                    "เกรดวัสดุในตารางนี้เป็นค่าเริ่มต้นของทะเบียนหลังคา "
                    "ตรวจเกรดที่ใช้กับชิ้นส่วนในตารางผลวิเคราะห์รายหลังคา "
                    "ส่วนกำลังเหล็กแปดูแบบ A7 และข้อ 5.1", styles["ref"],
                ))
            status = section.get("load_basis_status")
            if status is not None:
                text = f"Load basis {status} | Frame {section['frame_source_sha256'][:8]}"
                story.append(Paragraph(escape(text), styles["ref"]))
            if (transfer := section.get("surface_load_transfer")) is not None:
                text = (f"Numerical load transfer {transfer['status']} | "
                        f"{transfer['combination_count']} combinations | {transfer['wind_basis_kind']} wind source")
                story.append(Paragraph(escape(text), styles["ref"]))
            if section["unresolved"]:
                issues = ", ".join(item.replace("_", " ") for item in section["unresolved"])
                story.append(Paragraph(f"Open findings: {escape(issues)}", styles["ref"]))
            rows: list[list[Any]] = [["Parameter", "Value / unit", "Origin / use", "Method"]]
            for row in section["rows"]:
                value = row["value"]
                shown_value = "Unresolved" if value is None else str(value)
                if shown_value == "urban_suburban":
                    shown_value = "เขตเมืองและชานเมือง"
                shown_unit = "" if row["unit"] == "1" else f" {row['unit']}"
                if row.get("source_field") in ("material_defaults.steel_grade", "material_defaults.concrete_grade"):
                    shown_unit += " · ค่าตั้งต้น"
                rows.append([
                    Paragraph(escape(parameter_names.get(row["parameter"], row["parameter"])), cell_style),
                    Paragraph(escape(shown_value + shown_unit), cell_style),
                    Paragraph("<br/>".join(escape(row[key]) for key in ("origin", "use", "state")), cell_style),
                    Paragraph(escape(row["method"]), cell_style),
                ])
            self._append_table(story, rows, [39 * mm, 27 * mm, 48 * mm, 48 * mm])
            story.append(Spacer(1, 6 * mm))
            if (wind := section.get("wind_pressures")) is not None:
                self._append_roof_wind_pressures(story, styles, cell_style, wind)

    def _append_roof_wind_pressures(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        cell_style: ParagraphStyle,
        wind: dict[str, Any],
    ) -> None:
        story.extend((PageBreak(), Paragraph("Applied normal pressure by roof zone", styles["h1"])))
        net = "pressure_level" in wind
        domain = "Pressure domain" if net else "Coefficient domain"
        method = (
            "Declared unfactored main-frame equivalent static pressures, positive outward. "
            "Wind-from azimuth is counterclockwise from model +X. " if net else
            "q in kN/m2, z in m, C dimensionless. Net = q(opposite) × C(opposite) "
            "− q(external) × C(external), positive outward. "
        )
        for line in (
            f"Source {wind['basis_kind']} | Pressure input {wind['source_sha256'][:8]}",
            f"Site basis {wind['site_ref']}",
            f"{domain} {wind['coefficient_domain_ref']}",
            method + "Printed values may be rounded. The Run register stores full precision.",
        ):
            story.append(Paragraph(escape(line), styles["ref"]))
        caption_style = ParagraphStyle("RoofPressureCase", parent=styles["ref"], keepWithNext=True)
        for case, detail in wind["cases"].items():
            caption = f"{case} | {detail['limit_state']} | {detail['basis_ref']}"
            if net:
                caption += f" | Wind from {detail['wind_from_model_deg']:.6g}°"
            story.append(Paragraph(escape(caption), caption_style))
            columns = [] if net else ["External side", "Opposite side"]
            rows: list[list[Any]] = [["Zone / face", *columns, "Net kN/m2", "Zone basis"]]
            for zone_id, zone in detail["zones"].items():
                x0, y0, x1, y1 = zone["projected_bounds_mm"]
                location = (f"{zone_id} / {zone['face_id']}", f"({x0:.6g}, {y0:.6g})", f"({x1:.6g}, {y1:.6g}) mm")
                sides = [tuple(f"{label} {zone[field]:.6g}" for label, field in (
                    ("q", f"q_{side}_kn_m2"), ("C", f"c_{side}"), ("z", f"z_{side}_m"),
                )) for side in (() if net else ("external", "opposite"))]
                rows.append([
                    Paragraph("<br/>".join(map(escape, location)), cell_style),
                    *(Paragraph("<br/>".join(side), cell_style) for side in sides),
                    Paragraph(f"{zone['outward_kn_m2']:+.6g}", cell_style),
                    Paragraph(escape(zone["basis_ref"]), cell_style),
                ])
            widths = [54, 31, 77] if net else [38, 27, 27, 27, 43]
            self._append_table(story, rows, [width * mm for width in widths])
            story.append(Spacer(1, 3 * mm))

    def _append_civil_v2_summary(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil_v2: dict[str, Any],
        *,
        sections: dict[str, Any] | None = None,
        architecture_geometry: dict[str, Any] | None = None,
    ) -> None:
        """Render the Civil Level 2 multi-storey load path, per-pad ACI 318 checks, C/Z purlin, and rebar summary."""
        framing = civil_v2.get("framing") or {}
        eq = framing.get("equilibrium") or {}
        foundations = civil_v2.get("foundations") or []
        from app.services.calculators.roof_draft_design import verify_roof_purlin_check
        from app.services.calculators.roof_member_support import verify_roof_member_supports

        try:
            verify_roof_distribution(framing)
            verify_roof_member_supports(framing, architecture_geometry or {})
            verified = verify_roof_purlin_check(civil_v2, architecture_geometry or {})
        except ValueError as exc:
            raise StructuralCalculationEvidenceError(f"STR-CALC: {exc}") from exc
        purlin = verified or civil_v2.get("roof_purlin_check") or {}
        takeoff = (civil_v2.get("rebar_takeoff") or {}).get("summary") or {}

        story.append(Paragraph("6.2 Civil Level 2 Preliminary Design", styles["h1"]))
        story.append(
            Paragraph(
                f"Method: {escape(str(civil_v2.get('method_version', '')).replace('_', ' '))} | "
                f"Columns (F1/Total): {framing.get('column_count_floor1', 0)}/{framing.get('column_count_total', 0)} | "
                f"Beams: {framing.get('beam_count', 0)} | "
                f"Vertical gravity balance: {'PASS' if eq.get('balanced') else 'CHECK'} "
                f"(Dead={eq.get('applied_dead_kn', 0.0):.2f} kN, Live={eq.get('applied_live_kn', 0.0):.2f} kN, "
                f"SOG Live={eq.get('slab_on_ground_live_kn', 0.0):.3f} kN)",
                styles["small"],
            )
        )
        if "roof_distribution" in framing:
            actions = framing["roof_distribution"]["applied_kn"]
            story.append(Paragraph(
                f"Allocated roof actions (kN) / dead including equipment {actions['dead_roof_equip_kn']:.3f} "
                f"/ roof live {actions['roof_live_kn']:.3f} / wind down {actions['wind_down_kn']:.3f} "
                f"/ uplift {actions['wind_uplift_kn']:.3f}. Zero input does not establish zero demand.",
                styles["small"],
            ))
        hvac = (civil_v2.get("equipment_loads") or {}).get("hvac") or {}
        if hvac.get("units"):
            roof = any(item.get("placement") == "roof_frame" for item in hvac["units"])
            location = "ถ่ายน้ำหนักผ่านโครงหลังคา" if roof else "ตั้งบนฐานแยกที่พื้น"
            basis = "ตามข้อมูลรอบนี้" if hvac.get("placement_source") == "civil_spec" else "สมมติเบื้องต้น"
            story.append(Paragraph(
                f"คอยล์ร้อน V2 · {location} ({basis}) ตรวจน้ำหนักและจุดรองรับจริงก่อนใช้ "
                "ไม่บวกน้ำหนักสมมติจาก V1 ซ้ำ", styles["small"],
            ))
        if (civil_v2.get("load_path_scope") or {}).get("roof_member_reactions") == "VERIFIED_PRELIMINARY":
            story.append(Paragraph(
                "Roof reactions follow the drawn members to their bearing columns and balance in force and moment. "
                "Floor gravity uses tributary distribution. Roof supports, connections, whole-building lateral "
                "reactions and foundation moments still require engineer review."
                + (" Section 6.1 holds the preliminary lateral analysis." if civil_v2.get("lateral_analysis") else ""),
                styles["small"],
            ))
            self._append_roof_bearing_table(story, framing)
        elif civil_v2.get("load_path_scope"):
            story.append(Paragraph(
                "Gravity reactions use tributary distribution. Member-specific roof reactions, "
                "whole-building lateral reactions and foundation moments require evidence.",
                styles["small"],
            ))
        story.append(Spacer(1, 3 * mm))

        soil = (civil_v2.get("profile") or {}).get("soil") or {}
        story.append(Paragraph(escape(soil_basis_label(soil)), styles["small"]))
        footing_hdr = ParagraphStyle(
            "CivilV2FootingHdr",
            fontName=get_pdf_font_name(bold=True),
            fontSize=7.8,
            leading=10,
            textColor=colors.white,
        )
        footing_cell = ParagraphStyle(
            "CivilV2FootingCell",
            fontName=get_pdf_font_name(bold=False),
            fontSize=7.8,
            leading=10,
            textColor=INK_PRIMARY,
        )
        fnd_rows: list[list[Any]] = [[
            Paragraph(heading, footing_hdr) for heading in (
                "Code", "Type", "Axis", "Grid", "X x Y x H (m)",
                "P_svc (kN)", "P_u (kN)", "Soil / piles", "Shear / punch", "Rebar",
            )
        ]]
        for fnd in foundations:
            ftype = str(fnd.get("foundation_type", "isolated"))
            size_str = "x".join(f"{float(fnd[key]):.3f}" for key in ("width_m", "length_m", "depth_m"))
            if ftype == "isolated":
                b_util = footing_pressure_label(fnd, soil)
                sh_str = f"1W:{fnd['one_way_shear']['utilization']:.2f} / 2W:{fnd['punching_shear']['utilization']:.2f}"
                rb_str = reinforcement_callout((fnd.get("rebar") or {}).get("callout", ""))
            elif ftype == "pile_cap":
                b_util = pile_load_label(fnd)
                punches = [part for part in fnd["punching_shear"].values() if isinstance(part, dict)]
                sh_str = (f"1W:{'OK' if fnd['one_way_shear']['passed'] else 'NG'} / "
                          f"2W:{'OK' if all(part['passed'] for part in punches) else 'NG'}")
                rb_str = reinforcement_callout((fnd.get("rebar") or {}).get("callout", ""))
            else:
                b_util = footing_pressure_label(fnd, soil)
                punch = fnd["punching_shear"]
                sh_str = f"1W:{fnd['one_way_shear']['utilization']:.2f} / 2W:{max(punch['col1']['utilization'], punch['col2']['utilization']):.2f}"
                rb_str = str((fnd.get("rebar") or {}).get("long_bot", ""))
            loads = tuple(f"{fnd[key]:.3f}" if fnd.get(key) is not None else "—"
                          for key in ("service_p_kn", "factored_pu_kn"))
            row = (
                str(fnd["footing_code"]),
                ftype,
                str(fnd.get("long_axis", "—")),
                str(fnd.get("grid_ref") or ",".join(fnd.get("columns", []))),
                size_str, *loads,
                b_util,
                sh_str,
                rb_str,
            )
            fnd_rows.append([Paragraph(escape(value), footing_cell) for value in row])
        t_fnd = Table(
            fnd_rows,
            colWidths=[width * mm for width in (11, 16, 9, 14, 28, 16, 16, 22, 17, 25)],
            repeatRows=1,
            hAlign="LEFT",
        )
        fnd_style = self._table_style(row_count=len(fnd_rows), compact=True)
        # Keep the code, both reactions and peak pressure on the same baseline
        # even when the reinforcement or bearing note continues on a second line.
        fnd_style.add("VALIGN", (0, 1), (-1, -1), "TOP")
        t_fnd.setStyle(fnd_style)
        story.append(t_fnd)
        for code, reasons in foundation_failures(civil_v2).items():
            story.append(Paragraph(f"<b>ฐานราก {escape(code)} ไม่ผ่าน (FAIL)</b>: {escape(', '.join(reasons))}", styles["small"]))
        story.append(Spacer(1, 3 * mm))

        if purlin:
            self._append_civil_v2_purlin_summary(
                story,
                styles,
                purlin,
                legacy=verified is None,
                hdr_style=footing_hdr,
                cell_style=footing_cell,
            )
        if takeoff:
            story.append(
                Paragraph(
                    f"Canonical Structural Takeoff: Net Concrete = {takeoff.get('total_net_concrete_m3', 0):.3f} m3 | "
                    f"Total Rebar = {takeoff.get('total_rebar_kg', 0):.2f} kg | "
                    f"Formwork = {takeoff.get('total_formwork_m2', 0):.2f} m2",
                    styles["small"],
                )
            )

        self._append_civil_v2_support_checks(story, styles, civil_v2)
        self._append_civil_v2_floor_checks(story, styles, civil_v2)
        self._append_roof_structure_and_guards(story, styles, (architecture_geometry or {}).get("ancillary_geometry") or {})
        if sections:
            self._append_civil_v2_member_schedule(story, styles, sections)
        pile_caps = [fnd for fnd in foundations if fnd["foundation_type"] == "pile_cap"]
        if pile_caps:
            story.append(Paragraph("Pile cap schedule", styles["h2"]))
            pile_rows: list[list[Any]] = [[
                "Cap", "Pile count", "Type / outline (mm)", "Draft capacity (kN)", "Pile length (m)",
            ]]
            for fnd in pile_caps:
                length = fnd.get("pile_length_m")
                pile_rows.append([
                    fnd["footing_code"], fnd["pile_count"], f"{pile_type(fnd['pile_diameter_mm'])} / {fnd['pile_diameter_mm']:g}",
                    f"{fnd['pile_safe_load_kn']:g}" if fnd.get("pile_safe_load_kn") else "NEEDS EVIDENCE",
                    f"{length:.3f}" if length is not None else "NEEDS EVIDENCE",
                ])
            self._append_table(story, pile_rows, [20, 22, 36, 38, 44])

    def _append_civil_v2_purlin_summary(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        purlin: dict[str, Any],
        *,
        legacy: bool,
        hdr_style: ParagraphStyle,
        cell_style: ParagraphStyle,
    ) -> None:
        if legacy:
            story.append(
                Paragraph(
                    f"Preliminary purlin screen ({escape(str(purlin.get('section_name')))} @ L={purlin.get('span_m')}m): "
                    f"Highest screened ratio = {purlin.get('governing_utilization', 0):.3f} | "
                    f"Deflection {purlin.get('deflection', {}).get('delta_mm', 0):.2f} / {purlin.get('deflection', {}).get('limit_mm', 0):.2f} mm "
                    f"({escape(str(purlin.get('status', 'NEEDS_EVIDENCE'))).replace('NEEDS_', 'Pending: ').replace('_', ' ')}).",
                    styles["small"],
                )
            )
            for reason in purlin.get("missing_evidence", ()):
                story.append(Paragraph(escape(str(reason)), styles["small"]))
            return

        story.append(Paragraph("Roof purlin member screen (preliminary)", styles["h2"]))
        wind = purlin["wind_reference_kn_m2"]
        wind_label = f"{wind:g} kN/m²" if wind is not None else "unavailable"
        story.append(Paragraph(
            f"Main structure wind reference: {wind_label}. Roof member pressures are separate draft assumptions.",
            styles["small"],
        ))
        checks = purlin["checks"]
        if checks:
            purlin_rows: list[list[Any]] = [[
                Paragraph(heading, hdr_style)
                for heading in (
                    "Roof / Role",
                    "Section / Steel",
                    "Span / Length (mm)",
                    "Utilization",
                    "Deflection (mm)",
                )
            ]]
            plane_notes: list[str] = []
            seen_planes: set[str] = set()
            for row in checks:
                label = row.get("plane_label") or row["roof_family"]
                s0, s1 = row["support_stations_mm"]
                mat = row["material"]
                defl = row["deflection"]
                purlin_rows.append([
                    Paragraph(
                        f"{escape(str(label))} / {escape(str(row['role']).replace('_', ' '))}"
                        f"<br/>{int(row['member_count'])} axes",
                        cell_style,
                    ),
                    Paragraph(
                        f"{int(row['plies'])}x {escape(str(row['section_name']))}"
                        f"<br/>Fy {mat['fy_mpa']:g} / Fu {mat['fu_mpa']:g} MPa",
                        cell_style,
                    ),
                    Paragraph(
                        f"Span {row['support_span_mm']:.3f} [{s0:g}, {s1:.3f}]"
                        f"<br/>L {row['checked_length_mm']:.3f} (cant. {row['cantilever_mm']:.3f})"
                        f"<br/>Brace {row['brace_spacing_mm']:.3f} / Trib {row['tributary_width_mm']:.1f}",
                        cell_style,
                    ),
                    Paragraph(
                        f"{row['governing_utilization']:.4f}<br/>{escape(str(row['governing_case']))}",
                        cell_style,
                    ),
                    Paragraph(
                        f"{defl['delta_mm']:.3f} / {defl['limit_mm']:.3f}<br/>({escape(str(defl['limit_ratio']))})",
                        cell_style,
                    ),
                ])
                pid = str(row["roof_plane_id"])
                reaction_a, reaction_b = row["support_reactions_kn"]["0.9D-1.6Wu"]
                plane_notes.append(
                    f"{label} / {row['role'].replace('_', ' ')} / 0.9D - 1.6Wu / "
                    f"normal reactions A {reaction_a:.3f} kN, B {reaction_b:.3f} kN"
                )
                if pid not in seen_planes:
                    seen_planes.add(pid)
                    loads = row["loads"]
                    axis_min, axis_max = row["member_axis_length_range_mm"]
                    takeoff_info = row["steel_takeoff"]
                    src = row["source"]
                    axes_str = ", ".join(str(mid) for mid in row["member_ids"])
                    if row.get("face_spans_mm"):
                        spans = ", ".join(f"{key} {value:.3f}" for key, value in sorted(row["face_spans_mm"].items()))
                        plane_notes.extend([
                            f"Rafter spacing by face (mm) {spans}. Screen uses maximum spacing and pitch.",
                            f"Plan equipment {loads['permanent_equipment_kpa']:.2f} kPa. "
                            f"Stabilizing cover for uplift {loads['stabilizing_dead_kpa']:.2f} kPa.",
                        ])
                    plane_notes.extend([
                        f"Roof {label} ({row['roof_family']}, slope {row['slope_deg']:g} deg) | "
                        f"Source {str(src['design_checksum'])[:8]}",
                        f"Axes ({len(row['member_ids'])}, counted once across load checks): {axes_str}",
                        f"Axis L: {axis_min:.3f}..{axis_max:.3f} mm | "
                        f"Steel: purlins {takeoff_info['purlin_group_steel_kg']:.3f} kg / "
                        f"plane {takeoff_info['plane_total_steel_kg']:.3f} kg | "
                        f"Loads: D {loads['dead_kpa']:.2f}, Lr {loads['live_kpa']:.2f}, "
                        f"W +{loads['wind_down_kpa']:.2f}/-{loads['wind_uplift_kpa']:.2f} kPa ({loads['load_source']})",
                    ])
            t_purlin = Table(
                purlin_rows,
                colWidths=[width * mm for width in (34, 34, 48, 30, 28)],
                repeatRows=1,
                hAlign="LEFT",
            )
            t_purlin.setStyle(self._table_style(row_count=len(purlin_rows), compact=True))
            story.append(t_purlin)
            story.append(Spacer(1, 2 * mm))
            for note in plane_notes:
                story.append(Paragraph(escape(note), styles["small"]))

        missing_planes = purlin["missing_planes"]
        for missing in missing_planes:
            label = missing.get("plane_label") or "Unlabelled roof"
            story.append(
                Paragraph(
                    escape(
                        f"Roof purlin source pending: {label} "
                        f"({missing.get('roof_family') or 'unknown'}) — {missing.get('reason', '')}"
                    ),
                    styles["small"],
                )
            )
        if not checks and not missing_planes:
            story.append(
                Paragraph(
                    "Roof purlin member screen: Pending evidence — no verified roof framing member source in frozen geometry.",
                    styles["small"],
                )
            )

        grid = purlin["grid_reference"]
        bays = [
            f"max {axis.upper()} bay = {grid[f'max_{axis}_bay_m']:.3f} m"
            for axis in ("x", "y") if grid[f"max_{axis}_bay_m"] is not None
        ]
        if bays:
            story.append(Paragraph("Column grid for reference only. " + ", ".join(bays), styles["small"]))
        for reason in purlin["missing_evidence"]:
            story.append(Paragraph(escape(str(reason)), styles["small"]))

    def _append_roof_structure_and_guards(
        self, story: list[Any], styles: dict[str, ParagraphStyle], ancillary: dict[str, Any],
    ) -> None:
        """Ring beams, steel under the roof and guards that the drawings show, each with its own demand and capacity."""
        from app.services.calculators.roof_structure import KEY

        structure = ancillary.get(KEY)
        if structure:
            rows: list[list[Any]] = [[
                "Beam", "Columns", "Size (mm)", "Bars each face", "Links", "Mu / phiMn (kNm)", "Vu / phiVn (kN)", "Defl / limit (mm)", "Use", "Result"]]
            for ring in structure["ring_beams"]:
                d = ring["design"]
                rows.append([
                    ring["code"], ", ".join(ring["columns"]), f"{d['width_mm']} x {d['depth_mm']}", f"{d['bars_each_face']}-DB{d['bar_mm']}",
                    f"RB{d['link_mm']}@{d['link_pitch_mm']}", f"{d['moment_kn_m']:.2f} / {d['moment_capacity_kn_m']:.2f}",
                    f"{d['shear_kn']:.2f} / {d['shear_capacity_kn']:.2f}", f"{d['deflection_mm']:.1f} / {d['deflection_limit_mm']:.1f}",
                    f"{d['ratio']:.2f}", "OK" if d["passed"] else "REVIEW"])
            story.append(Paragraph("Ring beams under the roof", styles["h2"]))
            basis = ". ".join(str(v) for v in structure["basis"].values())
            basis = basis.replace("PRELIMINARY_ENGINEER_VERIFY", "Preliminary, engineer verification required")
            story.append(Paragraph(escape(basis + "."), styles["small"]))
            self._append_table(story, rows, [width * mm for width in (17, 20, 17, 17, 21, 24, 24, 19, 14, 17)])
            rows = [["Code", "Section", "Length (m)", "Demand / capacity", "Use", "Result"]]
            for tie in structure["tie_beams"]:
                d = tie["design"]
                rows.append([tie["code"], d["section"], f"{tie['length_mm'] / 1000:.2f}",
                             f"{d['moment_kn_m']:.2f} / {d['moment_capacity_kn_m']:.2f} kNm", f"{d['ratio']:.3f}", "OK" if d["passed"] else "REVIEW"])
            for post in structure["posts"]:
                if d := post["design"]:
                    rows.append([post["code"], d["section"], f"{(post['top_mm'] - post['bottom_mm']) / 1000:.2f}",
                                 f"{max(d['push_kn'], d['pull_kn']):.2f} / {d['capacity_kn']:.2f} kN", f"{d['ratio']:.3f}",
                                 "OK" if d["passed"] else "REVIEW"])
            for seat in structure["seats"]:
                rows.append([seat["code"], f"plate {' x '.join(str(v) for v in seat['plate_mm'])}, {seat['bolts']}", "-",
                             f"up {seat['pull_kn']:.2f} / {seat['tension_capacity_kn']:.2f} kN", f"{seat['ratio']:.3f}",
                             "OK" if seat["passed"] else "REVIEW"])
            if len(rows) > 1:
                story.append(Paragraph("Tie beams, posts and seats under the roof", styles["h2"]))
                self._append_table(story, rows, [width * mm for width in (18, 60, 20, 48, 18, 20)])
            for gap in structure["gaps"]:
                story.append(Paragraph(escape(f"Open: {gap}"), styles["small"]))
        for subject, state, _ in uplift_review_items(ancillary):
            story.append(Paragraph(escape(f"REVIEW: {subject} {state}"), styles["small"]))
        guards = ancillary.get("guards_v2") or []
        if guards:
            rows = [["Guard", "Post", "Post spacing (mm)", "Stress / allowed (MPa)", "Movement (mm)", "Clear gap (mm)", "Anchor pull / capacity (kN)", "Result"]]
            for guard in guards:
                post, infill = guard["post"], guard["infill"]
                held = [a for a in guard["anchors"] if a.get("pull_kn") is not None]
                pull = max(held, key=lambda a: a["pull_kn"] / a["pull_capacity_kn"]) if held else None
                rows.append([
                    guard["code"], post["section"], f"{post['spacing_mm']:.0f}", f"{post['stress_mpa']:.1f} / {post['allowable_mpa']:.1f}",
                    f"{post['movement_mm']:.1f}", f"{infill['clear_gap_mm']:.1f}" if infill.get("clear_gap_mm") is not None else "glass",
                    f"{pull['pull_kn']:.2f} / {pull['pull_capacity_kn']:.2f}" if pull else "engineer to confirm",
                    "OK" if guard["passed"] else "REVIEW"])
            story.append(Paragraph("Guards and stair rail", styles["h2"]))
            story.append(Paragraph(
                "Loads of ASCE 7-16 4.5.1: 0.89 kN at one point or 0.73 kN/m on the top rail, and 0.22 kN on the infill. "
                "The engineer confirms the load, the anchors and the glass before use.", styles["small"]))
            self._append_table(story, rows, [width * mm for width in (16, 28, 22, 30, 20, 20, 34, 16)])
            for guard in guards:
                for gap in guard["gaps"]:
                    story.append(Paragraph(escape(f"{guard['code']} open: {gap}."), styles["small"]))

    def _append_civil_v2_support_checks(
        self, story: list[Any], styles: dict[str, ParagraphStyle], civil_v2: dict[str, Any],
    ) -> None:
        """Show how the column sections, founding levels, pedestals and bar lengths were found."""
        designs = civil_v2.get("column_designs") or []
        if designs:
            rows: list[list[Any]] = [[
                "Column", "Size (mm)", "Bars", "Ties", "Pu (kN)", "Mu (kNm)", "Slender. klu/r", "Moment factor", "Use", "Result"]]
            for row in designs:
                rows.append([
                    row["column_label"], f"{row['width_mm']} x {row.get('depth_mm', row['width_mm'])}", f"{row['bar_count']}-DB{row['bar_diameter_mm']}",
                    f"RB{row['tie_diameter_mm']}@{row['tie_spacing_mm']}", f"{row['pu_kn']:.2f}", f"{row['mu_knm']:.2f}",
                    f"{row['slenderness']:.1f}", f"{row['magnifier']:.3f}", f"{row['utilization']:.3f}",
                    "OK" if row["passed"] else "REVIEW",
                ])
            story.append(Paragraph("Column checks, axial load with minimum eccentricity", styles["h2"]))
            story.append(Paragraph(
                "Strain compatibility and the nonsway moment magnifier of ACI 318-19 6.6.4 and 22.4 with k = 1. "
                "The section grows only where the load needs it. "
                + ("Wind and seismic frame forces are checked in section 6.1. An engineer confirms the result."
                   if any(row.get("lateral") for row in designs)
                   else "Sway, frame moments and seismic detailing still need an engineer."),
                styles["small"],
            ))
            self._append_table(story, rows, [width * mm for width in (19, 20, 17, 19, 18, 18, 18, 18, 14, 17)])
        posts = [(pad, post) for pad in civil_v2.get("foundations") or [] for post in pad.get("pedestals") or ()]
        if posts:
            rows = [["Pad", "Column", "Pad top (m)", "Level basis", "Fill + pedestal (kN)", "Pedestal (mm)", "Starter", "Cover / need (mm)", "In pad / need (mm)", "Result"]]
            for pad, post in posts:
                weight = (pad.get("bearing") or {}).get("surcharge_kn")
                rows.append([
                    pad["footing_code"], post["column_label"], f"{pad['top_z_m']:+.3f}", pad["top_level_basis"],
                    f"{weight:.2f}" if weight is not None else "-", f"{1000 * post['side_m']:g} x {1000 * post['height_m']:g}",
                    f"{post['bar_count']}-DB{post['bar_diameter_mm']}",
                    f"{post['earth_cover_mm']:g} / {post['earth_cover_required_mm']:g}" if "earth_cover_mm" in post else "-",
                    f"{post['embedment_mm']:g} / {post['compression_development_mm']:g}",
                    "OK" if post["passed"] else "REVIEW",
                ])
            story.append(Paragraph("Founding level and pedestals", styles["h2"]))
            story.append(Paragraph(
                "The pad top lies 50 mm or more below every grade beam that crosses the pad. The allowable pressure is gross, "
                "so the fill (18 kN/m3) and the pedestal over the pad count. A starter bar over 16 mm needs 50 mm of cover against "
                "the soil and a smaller one 40 mm (DPT 1101-64 table 13). Level, fill weight and soil capacity are assumed "
                "until a soil report and an engineer confirm them.",
                styles["small"],
            ))
            self._append_table(story, rows, [width * mm for width in (11, 15, 16, 32, 20, 20, 16, 17, 20, 15)])
        frames = (civil_v2.get("framing") or {}).get("stair_frames") or []
        flights = [(frame, strip) for frame in frames for strip in frame.get("designs") or ()]
        if flights:
            rows = [["Flight", "Span + overhang (m)", "Waist / landing", "q dead / live (kPa)", "Mu + / - / phiMn (kNm/m)", "Main bars", "Defl / limit (mm)", "Result"]]
            for _, strip in flights:
                rows.append([
                    strip["code"], f"{strip['span_m']:.2f} + {strip['overhang_m']:.2f}", f"{strip['waist_mm']:g} / {strip['landing_mm']:g}",
                    f"{strip['qd_flight_kpa']:.2f} / {strip['ql_kpa']:.2f}",
                    f"{strip['mu_knm_m']:.2f} / {strip['mu_neg_knm_m']:.2f} / {strip['phi_mn_knm_m']:.2f}",
                    f"DB{strip['bar_diameter_mm']}@{strip['bar_spacing_mm']} both faces",
                    f"{strip['deflection_mm']:.2f} / {strip['deflection_limit_mm']:.2f}", "OK" if strip["passed"] else "REVIEW",
                ])
            story.append(Paragraph("Stair flights and landings", styles["h2"]))
            for frame in frames:
                line = frame.get("landing_line") or {}
                text = f"{frame['code']}: beams {', '.join(frame['beams'])}"
                if frame["posts"]:
                    text += ", posts " + ", ".join(f"{p['code']} on {p['host_beam_code']}" for p in frame["posts"])
                if line.get("rejected"):
                    text += ". The landing beam moved to the fold because the wall line crosses an opening"
                for gap in frame["gaps"]:
                    text += f". Open: {gap}"
                story.append(Paragraph(escape(text) + ".", styles["small"]))
            self._append_table(story, rows, [width * mm for width in (28, 24, 22, 24, 34, 28, 22, 15)])
        detailing = civil_v2.get("detailing") or {}
        if detailing.get("bars"):
            rows = [["Bar", "Development", "Top bar", "Lap class B", "Top bar lap", "Compression", "Hook", "Hook leg", "Bend inside"]]
            rows.extend([
                f"DB{bar['diameter_mm']}", *(f"{bar[key]:g}" for key in (
                    "tension_mm", "tension_top_mm", "lap_mm", "lap_top_mm", "compression_mm", "hook_mm", "hook_leg_mm", "bend_inside_mm")),
            ] for bar in detailing["bars"])
            story.append(Paragraph("Bar lengths used in the schedule (mm)", styles["h2"]))
            story.append(Paragraph(escape(str(detailing["basis"])), styles["small"]))
            self._append_table(story, rows, [width * mm for width in (15, 22, 18, 21, 21, 22, 17, 20, 22)])

    def _append_civil_v2_floor_checks(
        self, story: list[Any], styles: dict[str, ParagraphStyle], civil_v2: dict[str, Any],
    ) -> None:
        """Show the span, demand and capacity behind each beam and slab on C4."""
        beams, slabs = civil_v2.get("beam_designs") or [], civil_v2.get("slab_designs") or []
        if beams:
            rows: list[list[Any]] = [[
                "Beam", "Clear span (m)", "wu (kN/m)", "Mu / phiMn (kNm)", "Vu / phiVn (kN)", "Defl / limit (mm)", "Result"]]
            for row in beams:
                if row.get("passed") is not True or "mu_knm" not in row:
                    rows.append([row["beam_code"], f"{row['clear_span_m']:.3f}", *["-"] * 4, "REVIEW"])
                    continue
                rows.append([
                    row["beam_code"], f"{row['clear_span_m']:.3f}", f"{row['factored_wu_kn_m']:.2f}",
                    f"{row['mu_knm']:.2f} / {row['phi_mn_knm']:.2f}", f"{row['vu_kn']:.2f} / {row['phi_vn_kn']:.2f}",
                    f"{row['deflection_mm']:.2f} / {row['deflection_limit_mm']:.2f}", "OK",
                ])
            story.append(Paragraph("Beam checks, simple span 1.4D + 1.7L", styles["h2"]))
            self._append_table(story, rows, [width * mm for width in (18, 22, 20, 34, 34, 32, 18)])
        spans = [row for row in slabs if row.get("design_span")]
        if spans:
            rows = [["Panel", "Basis", "Span (m)", "qu (kPa)", "M / phiMn (kNm/m)", "Issued bars", "Room only", "Note"]]
            for row in spans:
                basis = row["design_span"]
                note = ("Opening" if basis["opening_m2"] > 0 else "" if basis["regular"] else "Shape")
                short, long = ((basis["short_m"], basis["long_m"]) if basis["governs"]
                               else sorted((row["lx_m"], row["ly_m"])))
                rows.append([
                    row["panel_id"], basis["bay"] if basis["governs"] else "Room",
                    f"{short:.2f} x {long:.2f}",
                    f"{row['qu_kpa']:.2f}", f"{max(row['mu_pos_knm_m'], row['mu_neg_knm_m']):.2f} / {row['phi_mn_knm_m']:.2f}",
                    f"DB{row['bar_diameter_mm']}@{row['bar_spacing_mm']}", f"@{basis['room_bar_spacing_mm']}",
                    note if row["passed"] else "REVIEW",
                ])
            story.append(Paragraph("Suspended slab checks between real beams", styles["h2"]))
            story.append(Paragraph(
                "Room edges are not supports. Room identifies a retained room check, grid axes a governing beam bay. "
                "Openings and irregular bays keep this "
                "as a lower limit and still need a trimmer design. "
                + ("The takeoff counts a lap or an anchorage at each room edge. An engineer confirms the splice positions."
                   if laps_billed(civil_v2) else "Bar laps across rooms are not in the takeoff."),
                styles["small"],
            ))
            # Keep issued bars (DB12@300) and Opening intact after the 6 pt padding on each side.
            self._append_table(story, rows, [width * mm for width in (33, 20, 24, 15, 30, 25, 16, 19)])

    def _append_civil_v2_member_schedule(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        sections: dict[str, Any],
    ) -> None:
        grouped: dict[tuple[str, int, str], list[str]] = defaultdict(list)
        for kind, collection, label, width, depth in (
            ("Column", "columns_v2", "column_label", "section_width_m", "section_depth_m"),
            ("Beam", "beams_v2", "beam_code", "width_m", "depth_m"),
        ):
            for row in sections.get(collection, ()):
                size = f"{row[width] * 1000:g} x {row[depth] * 1000:g}"
                grouped[kind, row["floor_number"], size].append(row[label])
        if grouped:
            schedule: list[Any] = [Paragraph("Frozen Civil V2 member sections", styles["h2"])]
            rows: list[list[Any]] = [["Member", "Level", "Width x depth (mm)", "Member codes"]]
            rows.extend(
                [kind, level, size, ", ".join(sorted(codes))]
                for (kind, level, size), codes in sorted(grouped.items())
            )
            self._append_table(schedule, rows, [25, 15, 41, 101])
            story.append(KeepTogether(schedule))

    def _build_styles(self) -> dict[str, ParagraphStyle]:
        base = build_report_styles()
        base.update({
            "audit": ParagraphStyle(
                "Audit",
                fontName=get_pdf_font_name(),
                fontSize=8.5,
                leading=12,
                textColor=INK_MUTED,
                spaceAfter=3 * mm,
            ),
            "ref": ParagraphStyle(
                "Ref",
                fontName=get_pdf_font_name(),
                fontSize=9.0,
                leading=13,
                textColor=INK_SECONDARY,
                spaceAfter=2 * mm,
            ),
            "small": ParagraphStyle(
                "Small",
                fontName=get_pdf_font_name(),
                fontSize=8.5,
                textColor=INK_SECONDARY,
                spaceAfter=2 * mm,
                leading=12,
            ),
            "notice": ParagraphStyle(
                "Notice",
                fontName=get_pdf_font_name(bold=True),
                fontSize=9.0,
                textColor=STATUS_PRELIM_FG,
                leading=12.5,
                spaceAfter=2 * mm,
            ),
        })
        return base

    def _table_style(self, *, row_count: int = 0, compact: bool = False) -> TableStyle:
        pad_v = 3.5 if compact else 5
        pad_h = 3.0 if compact else 6
        cmds: list[Any] = [
            ("BACKGROUND", (0, 0), (-1, 0), SLATE_HEADER),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
            ("FONTSIZE", (0, 0), (-1, 0), 8.0 if compact else 9.5),
            ("TEXTCOLOR", (0, 1), (-1, -1), INK_PRIMARY),
            ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name()),
            ("FONTSIZE", (0, 1), (-1, -1), 7.8 if compact else 9.5),
            ("LINEBELOW", (0, 0), (-1, 0), 1.0, SLATE_HEADER),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER_LIGHT),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER_SUBTLE),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), pad_v),
            ("BOTTOMPADDING", (0, 0), (-1, -1), pad_v),
            ("LEFTPADDING", (0, 0), (-1, -1), pad_h),
            ("RIGHTPADDING", (0, 0), (-1, -1), pad_h),
        ]
        for r_i in range(2, row_count, 2):
            cmds.append(("BACKGROUND", (0, r_i), (-1, r_i), SURFACE_ZEBRA))
        return TableStyle(cmds)
