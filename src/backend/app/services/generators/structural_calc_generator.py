"""Render the calculator-owned preliminary structural calculation report."""

from __future__ import annotations

import io
from copy import deepcopy
from typing import Any
from xml.sax.saxutils import escape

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

from app.services.calculators.roof_framing_search import DRAFT_SCOPE
from app.services.calculators.roof_multiport_reanalysis import digest
from app.services.calculators.roof_parameter_register import (
    KEY,
    build_roof_parameter_register,
)
from app.services.calculators.structural_document import (
    StructuralCalculationEvidenceError,
    resolve_structural_document_source,
    verify_structural_evidence_manifest,
)
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_fonts import get_pdf_font_name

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
            subject=f"Design run {input_data.design_run_id}",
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
        self._append_foundation_basis(story, styles, resolved, input_data)
        story.append(PageBreak())
        self._append_materials_and_seismic(story, styles, resolved)
        if isinstance(resolved.get("civil_v2"), dict):
            story.append(PageBreak())
            self._append_civil_v2_summary(story, styles, resolved["civil_v2"])
        if roof_review is not None or roof_register is not None:
            story.append(PageBreak())
        if roof_review is not None:
            self._append_roof_review(story, styles, roof_review)
        if roof_register is not None:
            self._append_roof_parameters(story, styles, roof_register)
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
        civil_v2 = civil.get("civil_v2")
        if isinstance(civil_v2, dict) and civil_v2.get("foundations"):
            fp = civil_v2.get("framing_load_path") or {}
            sog_ll = fp.get("total_sog_live_kn")
            sog_note = (
                f" Parking slab-on-ground live load under Thai Reg. 2566 (2.942 kN/m2) = {float(sog_ll):.3f} kN."
                if sog_ll is not None
                else ""
            )
            story.append(Spacer(1, 3 * mm))
            story.append(
                Paragraph(
                    f"Note (Civil Level 2 — {civil_v2.get('method_version', 'TH_RESIDENTIAL_RC_LEVEL2/2')}): "
                    "Section 3 above preserves the V1 room-area baseline for audit continuity."
                    f"{sog_note} Authoritative Level 2 tributary load path, 2-storey framing, and per-pad foundation checks govern in Section 6 below.",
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
        rows: list[list[Any]],
        widths: list[float],
    ) -> None:
        table = Table(rows, colWidths=widths, repeatRows=1)
        table.setStyle(self._table_style())
        story.append(table)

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
            status = section.get("load_basis_status")
            if status is not None:
                text = f"Load basis {status} | Frame {section['frame_source_sha256'][:16]}"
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
                shown_unit = "" if row["unit"] == "1" else f" {row['unit']}"
                rows.append([
                    Paragraph(escape(row["parameter"]), cell_style),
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
            f"Source {wind['basis_kind']} | Pressure input {wind['source_sha256'][:16]}",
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
    ) -> None:
        """Render the Civil Level 2 multi-storey load path, per-pad ACI 318 checks, C/Z purlin, and rebar summary."""
        framing = civil_v2.get("framing") or {}
        eq = framing.get("equilibrium") or {}
        foundations = civil_v2.get("foundations") or []
        purlin = civil_v2.get("roof_purlin_check") or {}
        takeoff = (civil_v2.get("rebar_takeoff") or {}).get("summary") or {}

        story.append(Paragraph("6. Civil Level 2 Preliminary Design", styles["h1"]))
        story.append(
            Paragraph(
                f"Method: {escape(str(civil_v2.get('method_version', '')))} | "
                f"Columns (F1/Total): {framing.get('column_count_floor1', 0)}/{framing.get('column_count_total', 0)} | "
                f"Beams: {framing.get('beam_count', 0)} | "
                f"Vertical gravity balance: {'PASS' if eq.get('balanced') else 'CHECK'} "
                f"(Dead={eq.get('applied_dead_kn', 0.0):.2f} kN, Live={eq.get('applied_live_kn', 0.0):.2f} kN, "
                f"SOG Live={eq.get('slab_on_ground_live_kn', 0.0):.3f} kN)",
                styles["small"],
            )
        )
        if civil_v2.get("load_path_scope"):
            story.append(Paragraph(
                "Gravity reactions use tributary distribution. Member-specific roof reactions, "
                "whole-building lateral reactions and foundation moments require evidence.",
                styles["small"],
            ))
        story.append(Spacer(1, 3 * mm))

        fnd_rows: list[list[Any]] = [
            ["Code", "Type", "Grid", "Size B x L x H (m)", "q_max / Pile Util", "Shear/Punch", "Rebar"],
        ]
        for fnd in foundations[:16]:
            ftype = str(fnd.get("foundation_type", "isolated"))
            size_str = f"{float(fnd['width_m']):.2f}x{float(fnd['length_m']):.2f}x{float(fnd['depth_m']):.2f}"
            if ftype == "isolated":
                b_util = f"{fnd['bearing']['q_max_kpa']:.1f}/{fnd['bearing']['allowable_kpa']:g} kPa"
                sh_str = f"1W:{fnd['one_way_shear']['utilization']:.2f} / 2W:{fnd['punching_shear']['utilization']:.2f}"
                rb_str = str((fnd.get("rebar") or {}).get("callout", ""))
            elif ftype == "pile_cap":
                b_util = f"{fnd['pile_count']} piles (u={fnd['pile_utilization']:.2f})"
                sh_str = f"1W:{'OK' if fnd['one_way_shear']['passed'] else 'NG'}"
                rb_str = str((fnd.get("rebar") or {}).get("callout", ""))
            else:
                b_util = f"{fnd['bearing']['q_gross_kpa']:.1f}/{fnd['bearing']['allowable_kpa']:g} kPa"
                sh_str = f"1W:{fnd['one_way_shear']['utilization']:.2f}"
                rb_str = str((fnd.get("rebar") or {}).get("long_bot", ""))
            fnd_rows.append([
                str(fnd["footing_code"]),
                ftype,
                str(fnd.get("grid_ref") or ",".join(fnd.get("columns", []))),
                size_str,
                b_util,
                sh_str,
                Paragraph(escape(rb_str), styles["small"]),
            ])
        t_fnd = Table(fnd_rows, colWidths=[14 * mm, 16 * mm, 14 * mm, 29 * mm, 28 * mm, 26 * mm, 47 * mm])
        t_fnd.setStyle(self._table_style())
        story.append(t_fnd)
        story.append(Spacer(1, 3 * mm))

        if purlin:
            story.append(
                Paragraph(
                    f"Preliminary purlin screen ({escape(str(purlin.get('section_name')))} @ L={purlin.get('span_m')}m): "
                    f"Highest screened ratio = {purlin.get('governing_utilization', 0):.3f} | "
                    f"Deflection {purlin.get('deflection', {}).get('delta_mm', 0):.2f} / {purlin.get('deflection', {}).get('limit_mm', 0):.2f} mm "
                    f"({escape(str(purlin.get('status', 'NEEDS_EVIDENCE'))).replace('_', ' ')}).",
                    styles["small"],
                )
            )
            for reason in purlin.get("missing_evidence", ()):
                story.append(Paragraph(escape(str(reason)), styles["small"]))
        if takeoff:
            story.append(
                Paragraph(
                    f"Canonical Structural Takeoff: Net Concrete = {takeoff.get('total_net_concrete_m3', 0):.3f} m3 | "
                    f"Total Rebar = {takeoff.get('total_rebar_kg', 0):.2f} kg | "
                    f"Formwork = {takeoff.get('total_formwork_m2', 0):.2f} m2",
                    styles["small"],
                )
            )

    def _build_styles(self) -> dict[str, ParagraphStyle]:
        return {
            "title": ParagraphStyle(
                "Title",
                fontName=get_pdf_font_name(bold=True),
                fontSize=20,
                leading=26,
                textColor=GOLD,
                alignment=TA_CENTER,
                spaceAfter=4 * mm,
            ),
            "subtitle": ParagraphStyle(
                "Subtitle",
                fontName=get_pdf_font_name(),
                fontSize=10,
                leading=14,
                textColor=TEXT_SOFT,
                alignment=TA_CENTER,
                spaceAfter=3 * mm,
            ),
            "audit": ParagraphStyle(
                "Audit",
                fontName=get_pdf_font_name(),
                fontSize=7,
                leading=10,
                textColor=TEXT_SOFT,
                alignment=TA_CENTER,
                spaceAfter=4 * mm,
            ),
            "h1": ParagraphStyle(
                "H1",
                fontName=get_pdf_font_name(bold=True),
                fontSize=14,
                leading=18,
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
