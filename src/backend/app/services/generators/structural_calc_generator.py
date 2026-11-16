"""Render the calculator-owned preliminary structural calculation report."""

from __future__ import annotations

import io
from copy import deepcopy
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

from app.services.calculators.structural_document import (
    StructuralCalculationEvidenceError,
    resolve_structural_document_source,
    verify_structural_evidence_manifest,
)
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf


GOLD = colors.HexColor("#111827")
PANEL_BG = colors.white
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")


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

        buf = io.BytesIO()
        is_preliminary = self.is_preliminary(input_data.spec_json)
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            title=f"Structural Calculation - {input_data.project_code}",
            author="SCAFFOLD",
            creator="SCAFFOLD",
        )
        styles = self._build_styles()
        story: list[Any] = []
        self._append_title(story, styles, input_data, manifest, resolved)
        self._append_system(story, styles, resolved)
        story.append(PageBreak())
        self._append_load_basis(story, styles, resolved)
        story.append(PageBreak())
        self._append_room_loads(story, styles, resolved)
        story.append(PageBreak())
        self._append_foundation_basis(story, styles, resolved)
        story.append(PageBreak())
        self._append_materials_and_seismic(story, styles, resolved)
        story.append(Spacer(1, 8 * mm))
        story.append(Paragraph(self.get_disclaimer(), styles["small"]))
        story.append(
            Paragraph(
                "PRELIMINARY ENGINEERING BASIS: final member sizing, reinforcement, "
                "soil capacity, lateral loads, seismic parameters, and construction "
                "details require review by a licensed structural engineer.",
                styles["notice"],
            )
        )

        def _decorate(canvas: Any, _doc: Any) -> None:
            canvas.saveState()
            if is_preliminary:
                canvas.setFillColorRGB(0.55, 0.55, 0.55, alpha=0.15)
                canvas.setFont(get_pdf_font_name(bold=True), 68)
                width, height = A4
                canvas.translate(width / 2, height / 2)
                canvas.rotate(45)
                canvas.drawCentredString(0, 0, "PRELIMINARY")
            canvas.restoreState()

        doc.build(story, onFirstPage=_decorate, onLaterPages=_decorate)
        content = finalize_archival_pdf(buf.getvalue())
        footing = resolved["footing"]
        columns = resolved["column_basis"]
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
                "total_dl_kn": resolved["total_dead_load_kn"],
                "total_ll_kn": resolved["total_live_load_kn"],
                "strength_dead_live_kn": resolved["load_combinations"][
                    "strength_dead_live_kn"
                ],
                "column_count": columns["column_count"],
                "load_per_column_kn": columns["load_per_column_kn"],
                "footing_size_m": footing["width_m"],
                "soil_test_required": footing["soil_test_required"],
                "structural_system": materials["structural_system"],
                "seismic_status": resolved["seismic_design"].get(
                    "status", "PROVIDED"
                ),
                "renderer_calculation_policy": "display_only",
            },
        )

    def _append_title(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        input_data: GeneratorInput,
        manifest: dict[str, Any],
        civil: dict[str, Any],
    ) -> None:
        story.extend(
            [
                Paragraph("STRUCTURAL CALCULATION REPORT", styles["title"]),
                Paragraph(
                    f"Project: {input_data.project_name} | "
                    f"Code: {input_data.project_code} | "
                    f"Spec v{input_data.spec_version}",
                    styles["subtitle"],
                ),
                Paragraph(
                    f"Design run: {input_data.design_run_id} | "
                    f"Evidence: {str(manifest['manifest_hash'])[:16]} | "
                    f"Profile: {civil['calculation_profile']['profile_id']}",
                    styles["audit"],
                ),
                Spacer(1, 5 * mm),
            ]
        )

    def _append_system(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
    ) -> None:
        materials = civil["materials"]
        footing = civil["footing"]
        profile = civil["calculation_profile"]
        story.append(Paragraph("0. Calculation Status", styles["h1"]))
        data = [
            ["Parameter", "Value", "Status"],
            ["Structural system", materials["structural_system"], "Profile-owned"],
            ["Concrete grade", f"{materials['concrete_grade_ksc']:g} KSC", "Profile-owned"],
            ["Steel grade", materials["steel_grade"], "Profile-owned"],
            ["Length input unit", "m", "Calculator unit convention"],
            ["Optional equipment mass input unit", "kg", "Calculator unit convention"],
            ["Inventory scope", civil["inventory_scope"], "Frozen Design Run"],
            ["Floors", str(civil["floor_count"]), "Frozen Design Run"],
            ["Soil bearing", f"{footing['soil_bearing_kpa']:g} kPa", "Preliminary"],
            ["Soil test", "REQUIRED" if footing["soil_test_required"] else "Provided", "Gate"],
            ["Profile source", profile["source_status"], str(profile.get("standard_profile_version") or "compatibility")],
        ]
        self._append_table(story, data, [48 * mm, 66 * mm, 48 * mm])

    def _append_load_basis(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
    ) -> None:
        story.append(Paragraph("1. Dead Load Basis", styles["h1"]))
        dead_rows = [["Component", "Load (kN/m2)", "Authority"]]
        for name, value in civil["dead_load_components_kn_m2"].items():
            dead_rows.append([name.replace("_", " ").title(), f"{value:.3f}", "Calculator profile"])
        dead_rows.append(["Total", f"{civil['total_dead_load_kn_m2']:.3f}", "Calculator aggregate"])
        self._append_table(story, dead_rows, [64 * mm, 42 * mm, 56 * mm])

        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph("2. Live Load Basis", styles["h1"]))
        live_rows = [["Room type", "Live load (kN/m2)", "Authority"]]
        live_table = civil["calculation_profile"]["live_load_kn_m2"]
        for room_type in sorted(live_table):
            live_rows.append(
                [room_type, f"{float(live_table[room_type]):.3f}", "Calculator profile"]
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
                f"U2 = {dead_live['dead_factor']:g}D + {dead_live['live_factor']:g}L.",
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
        story.append(Paragraph("3. Room-by-Room Gravity Loads", styles["h1"]))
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
            ["Building aggregate", "Value", "Unit"],
            ["Dead load including equipment", f"{civil['total_dead_load_kn']:.2f}", "kN"],
            ["Additional tank/solar/HVAC dead load", f"{civil['additional_dead_load_kn']:.2f}", "kN"],
            ["Live load", f"{civil['total_live_load_kn']:.2f}", "kN"],
            ["U1 strength dead-only", f"{combo['strength_dead_only_kn']:.2f}", "kN"],
            ["U2 strength dead-live", f"{combo['strength_dead_live_kn']:.2f}", "kN"],
        ]
        story.append(Spacer(1, 7 * mm))
        self._append_table(story, totals, [84 * mm, 42 * mm, 36 * mm])

    def _append_foundation_basis(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
    ) -> None:
        story.append(Paragraph("4. Preliminary Column and Footing Basis", styles["h1"]))
        columns = civil["column_basis"]
        footing = civil["footing"]
        rows = [
            ["Parameter", "Value", "Status"],
            ["Column distribution method", columns["method"], columns["source_status"]],
            ["Preliminary column count", str(columns["column_count"]), columns["source_status"]],
            ["Load per column", f"{columns['load_per_column_kn']:.3f} kN", columns["source_status"]],
            ["Allowable soil bearing", f"{footing['soil_bearing_kpa']:.3f} kPa", "Needs soil test"],
            ["Required footing area", f"{footing['required_area_m2']:.3f} m2", footing["source_status"]],
            ["Square footing width", f"{footing['width_m']:.3f} m", footing["source_status"]],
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

    def _append_materials_and_seismic(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        civil: dict[str, Any],
    ) -> None:
        story.append(Paragraph("5. Material Basis", styles["h1"]))
        materials = civil["materials"]
        material_rows = [
            ["Parameter", "Value", "Source"],
            ["Structural system", materials["structural_system"], "StandardProfile"],
            ["Specified concrete strength", f"{materials['concrete_grade_ksc']:g} KSC", "StandardProfile"],
            ["Reinforcement grade", materials["steel_grade"], "StandardProfile"],
        ]
        self._append_table(story, material_rows, [62 * mm, 54 * mm, 46 * mm])

        story.append(Spacer(1, 7 * mm))
        story.append(Paragraph("6. Seismic and Site Data", styles["h1"]))
        seismic = civil["seismic_design"]
        if seismic.get("status") == "NEEDS_SITE_DATA":
            rows = [
                ["Parameter", "Status"],
                ["Seismic hazard parameters", "NEEDS SITE DATA"],
                ["Site class / soil profile", "NEEDS SITE DATA"],
                ["Design category and response factor", "ENGINEER SELECTION REQUIRED"],
            ]
            self._append_table(story, rows, [82 * mm, 80 * mm])
        else:
            rows = [["Parameter", "Frozen value"]]
            for key in sorted(seismic):
                rows.append([key.replace("_", " ").title(), str(seismic[key])])
            self._append_table(story, rows, [82 * mm, 80 * mm])

    def _append_table(
        self,
        story: list[Any],
        rows: list[list[str]],
        widths: list[float],
    ) -> None:
        table = Table(rows, colWidths=widths, repeatRows=1)
        table.setStyle(self._table_style())
        story.append(table)

    def _build_styles(self) -> dict[str, ParagraphStyle]:
        return {
            "title": ParagraphStyle(
                "Title",
                fontName=get_pdf_font_name(bold=True),
                fontSize=20,
                textColor=GOLD,
                alignment=TA_CENTER,
                spaceAfter=4 * mm,
            ),
            "subtitle": ParagraphStyle(
                "Subtitle",
                fontName=get_pdf_font_name(),
                fontSize=10,
                textColor=TEXT_SOFT,
                alignment=TA_CENTER,
                spaceAfter=3 * mm,
            ),
            "audit": ParagraphStyle(
                "Audit",
                fontName=get_pdf_font_name(),
                fontSize=7,
                textColor=TEXT_SOFT,
                alignment=TA_CENTER,
                spaceAfter=4 * mm,
            ),
            "h1": ParagraphStyle(
                "H1",
                fontName=get_pdf_font_name(bold=True),
                fontSize=14,
                textColor=GOLD,
                spaceBefore=4 * mm,
                spaceAfter=3 * mm,
            ),
            "ref": ParagraphStyle(
                "Ref",
                fontName=get_pdf_font_name(),
                fontSize=8,
                textColor=TEXT_SOFT,
                spaceAfter=2 * mm,
            ),
            "small": ParagraphStyle(
                "Small",
                fontName=get_pdf_font_name(),
                fontSize=8,
                textColor=TEXT_SOFT,
                spaceAfter=2 * mm,
                leading=11,
            ),
            "notice": ParagraphStyle(
                "Notice",
                fontName=get_pdf_font_name(bold=True),
                fontSize=8,
                textColor=colors.HexColor("#7C2D12"),
                leading=11,
                spaceAfter=2 * mm,
            ),
        }

    def _table_style(self) -> TableStyle:
        return TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                ("TEXTCOLOR", (0, 0), (-1, 0), TEXT_COLOR),
                ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("BACKGROUND", (0, 1), (-1, -1), PANEL_BG2),
                ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_COLOR),
                ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name()),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, LINE_COLOR),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
