"""Render the source-validated pump and water-supply calculation PDF."""

from __future__ import annotations

import io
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
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pump_calculation_model import (
    PumpCalculationModel,
    build_pump_calculation_model,
)


TEXT = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
HEADER_BG = colors.HexColor("#F3F4F6")
LINE = colors.HexColor("#D1D5DB")
WHITE = colors.white

# Shared print-palette contract used by document readability tests.
TEXT_COLOR = TEXT
LINE_COLOR = LINE
PANEL_BG2 = WHITE


class PumpCalcGenerator(BaseGenerator):
    """Render PUMP-CALC from a reconciled calculation model."""

    def document_code(self) -> str:
        return "PUMP-CALC"

    def document_name(self) -> str:
        return "Pump & Water Supply Calculation"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        model = build_pump_calculation_model(input_data)
        payload = model.to_payload()
        buf = io.BytesIO()
        is_preliminary = self.is_preliminary(input_data.spec_json)

        doc = SimpleDocTemplate(
            buf,
            pagesize=landscape(A3),
            topMargin=16 * mm,
            bottomMargin=16 * mm,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            title=f"Pump Calculation - {input_data.project_code}",
            author="SCAFFOLD",
            creator="SCAFFOLD",
            subject=f"Design run {input_data.design_run_id}",
        )
        styles = self._build_styles()
        story: list[Any] = []
        self._append_title(story, styles, input_data, payload["model_hash"])
        self._append_demand_and_tank(story, styles, model)
        story.append(PageBreak())
        self._append_fixture_and_pump(story, styles, model)
        self._append_pipe_basis(story, styles, model)
        for note in model.source_notes:
            story.append(Paragraph(note, styles["notice"]))
        story.append(Spacer(1, 7 * mm))
        story.append(
            Paragraph(
                "PRELIMINARY ENGINEERING BASIS: final route losses, pressure "
                "requirements, pump curve selection, and manufacturer checks "
                "require engineer review.",
                styles["notice"],
            )
        )

        def _decorate(canvas: Any, _doc: Any) -> None:
            self._draw_footer(
                canvas,
                input_data=input_data,
                model_hash=str(payload["model_hash"]),
                is_preliminary=is_preliminary,
            )

        doc.build(story, onFirstPage=_decorate, onLaterPages=_decorate)
        content = finalize_archival_pdf(buf.getvalue())
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format=self.file_format(),
            content=content,
            file_size_bytes=len(content),
            metadata={
                "source_model_hash": payload["model_hash"],
                "pump_calculation_model_hash": payload["model_hash"],
                "source_model_schema": model.schema,
                "source_status": model.source_status,
                "daily_demand_l": model.daily_demand_l,
                "occupants": model.occupants,
                "demand_l_per_person_day": model.demand_l_per_person_day,
                "special_demand_l": model.special_demand_l,
                "daily_demand_formula": model.daily_demand_formula,
                "tank_required_l": model.tank_required_l,
                "tank_installed_l": model.tank_installed_l,
                "tank_unit_sizes_l": model.tank_unit_sizes_l,
                "tank_reserve_days": model.tank_reserve_days,
                "tank_safety_factor": model.tank_safety_factor,
                "tank_selection_status": model.tank_selection_status,
                "total_wsfu": model.total_wsfu,
                "total_dfu": model.total_dfu,
                "fixture_count": model.fixture_count,
                "peak_flow_lpm": model.peak_flow_lpm,
                "calculation_peak_flow_lpm": model.calculation_peak_flow_lpm,
                "peak_flow_gpm": model.peak_flow_gpm,
                "pump_flow_m3_s": model.pump_flow_m3_s,
                "pump_head_m": model.pump_head_m,
                "pump_efficiency": model.pump_efficiency,
                "fluid_density_kg_m3": model.fluid_density_kg_m3,
                "gravity_m_s2": model.gravity_m_s2,
                "pump_power_w": model.pump_power_w,
                "pump_power_formula": model.pump_power_formula,
                "pipe_sizes_mm": model.pipe_sizes_mm,
                "minimum_slope": model.minimum_slope,
                "fixture_profile_id": model.fixture_profile_id,
                "demand_profile_id": model.demand_profile_id,
                "engineer_review_required": model.engineer_review_required,
                "renderer_calculation_policy": "display_only",
            },
        )

    def _append_title(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        input_data: GeneratorInput,
        model_hash: str,
    ) -> None:
        story.extend(
            [
                Paragraph(
                    "PUMP & WATER SUPPLY CALCULATION",
                    styles["title"],
                ),
                Paragraph(
                    f"Project: {input_data.project_name} | "
                    f"Code: {input_data.project_code} | "
                    f"Spec v{input_data.spec_version}",
                    styles["subtitle"],
                ),
                Paragraph(
                    f"Model: {model_hash[:16]}",
                    styles["audit"],
                ),
                Spacer(1, 5 * mm),
            ]
        )

    def _append_demand_and_tank(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        model: PumpCalculationModel,
    ) -> None:
        story.append(Paragraph("1. Daily Water Demand", styles["heading"]))
        story.append(
            self._table(
                [
                    ["Input / Result", "Value", "Unit", "Trace / Formula"],
                    ["Occupants", model.occupants, "person", "Runtime brief/spec"],
                    [
                        "Demand rate",
                        self._number(model.demand_l_per_person_day),
                        "L/person/day",
                        "Frozen sanitary profile",
                    ],
                    [
                        "Special demand",
                        self._number(model.special_demand_l),
                        "L/day",
                        "Runtime brief/spec",
                    ],
                    [
                        "Total daily demand",
                        self._number(model.daily_demand_l),
                        "L/day",
                        model.daily_demand_formula,
                    ],
                ],
                [58, 34, 38, 116],
            )
        )
        story.append(Spacer(1, 5 * mm))
        story.append(Paragraph("2. Water Tank Sizing", styles["heading"]))
        story.append(
            self._table(
                [
                    ["Input / Result", "Value", "Unit", "Trace / Formula"],
                    [
                        "Reserve period",
                        self._number(model.tank_reserve_days),
                        "day",
                        "Frozen sanitary profile",
                    ],
                    [
                        "Safety factor",
                        self._number(model.tank_safety_factor),
                        "ratio",
                        "Frozen sanitary profile",
                    ],
                    [
                        "Required storage",
                        self._number(model.tank_required_l),
                        "L",
                        "Q_day x reserve days x safety factor",
                    ],
                    [
                        "Installed tank bank",
                        self._number(model.tank_installed_l),
                        "L",
                        " + ".join(str(value) for value in model.tank_unit_sizes_l),
                    ],
                    [
                        "Selection status",
                        model.tank_selection_status.replace("_", " ").title(),
                        "-",
                        "Minimum sufficient catalog capacity, then unit count",
                    ],
                ],
                [58, 54, 30, 104],
            )
        )

    def _append_fixture_and_pump(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        model: PumpCalculationModel,
    ) -> None:
        story.append(Paragraph("3. Fixture Units and Peak Flow", styles["heading"]))
        story.append(
            self._table(
                [
                    ["Parameter", "Value", "Unit", "Source"],
                    ["Fixture count", model.fixture_count, "fixture", "Sanitary ledger"],
                    ["Total WSFU", self._number(model.total_wsfu), "WSFU", model.fixture_profile_id],
                    ["Total DFU", self._number(model.total_dfu), "DFU", "Fixture schedule rows"],
                    [
                        "Peak flow (display)",
                        self._number(model.peak_flow_lpm),
                        "LPM",
                        model.demand_profile_id,
                    ],
                    [
                        "Peak flow (calculation)",
                        f"{model.calculation_peak_flow_lpm:.8f}",
                        "L/min",
                        "Unrounded demand-table conversion",
                    ],
                    [
                        "Peak flow",
                        self._number(model.peak_flow_gpm),
                        "GPM",
                        "L/min = US_gpm x 3.785411784",
                    ],
                ],
                [58, 46, 32, 110],
            )
        )
        story.append(Spacer(1, 5 * mm))
        story.append(Paragraph("4. Pump Hydraulic Power", styles["heading"]))
        story.append(
            self._table(
                [
                    ["Input / Result", "Value", "Unit", "Formula / Source"],
                    [
                        "Calculation flow",
                        f"{model.pump_flow_m3_s:.10f}",
                        "m³/s",
                        "Exact L/min / 60,000",
                    ],
                    ["Total head", self._number(model.pump_head_m), "m", "Runtime design basis"],
                    [
                        "Hydraulic efficiency",
                        self._number(model.pump_efficiency),
                        "ratio",
                        "Runtime design basis",
                    ],
                    [
                        "Water density",
                        self._number(model.fluid_density_kg_m3),
                        "kg/m³",
                        "Calculation basis",
                    ],
                    [
                        "Gravity",
                        self._number(model.gravity_m_s2),
                        "m/s²",
                        "Calculation basis",
                    ],
                    [
                        "Calculated input power",
                        self._number(model.pump_power_w),
                        "W",
                        model.pump_power_formula,
                    ],
                ],
                [58, 48, 32, 108],
            )
        )

    def _append_pipe_basis(
        self,
        story: list[Any],
        styles: dict[str, ParagraphStyle],
        model: PumpCalculationModel,
    ) -> None:
        def nominal(role: str) -> str:
            value = model.pipe_sizes_mm[role]
            return self._number(value) if value is not None else "NEEDS INPUT"

        story.append(Spacer(1, 5 * mm))
        story.append(Paragraph("5. Pipe and Route Design Basis", styles["heading"]))
        story.append(
            self._table(
                [
                    ["System", "Nominal diameter", "Unit", "Status"],
                    [
                        "Main supply",
                        nominal("supply"),
                        "mm",
                        "Frozen nominal input only / verify catalog, pressure and velocity",
                    ],
                    [
                        "Supply branch", nominal("branch_supply"), "mm",
                        "Fixture branch input / not a main pipe size",
                    ],
                    [
                        "Supply riser", nominal("riser_supply"), "mm",
                        "Frozen riser input / coordinate route and verify hydraulics",
                    ],
                    [
                        "Waste branch",
                        nominal("waste"),
                        "mm",
                        f"Minimum slope {model.minimum_slope}",
                    ],
                    [
                        "Soil stack",
                        nominal("soil"),
                        "mm",
                        f"Minimum slope {model.minimum_slope}",
                    ],
                    [
                        "Vent",
                        nominal("vent"),
                        "mm",
                        "Coordinate with sanitary route model",
                    ],
                ],
                [60, 48, 30, 108],
            )
        )

    def _draw_footer(
        self,
        canvas: Any,
        *,
        input_data: GeneratorInput,
        model_hash: str,
        is_preliminary: bool,
    ) -> None:
        width, height = landscape(A3)
        canvas.saveState()
        canvas.setFillColor(TEXT_SOFT)
        canvas.setFont(get_pdf_font_name(), 7)
        canvas.drawString(
            18 * mm,
            8 * mm,
            f"PUMP-CALC | {input_data.project_code} | "
            f"Spec v{input_data.spec_version} | Model {model_hash[:16]}",
        )
        canvas.drawRightString(width - 18 * mm, 8 * mm, f"Page {canvas.getPageNumber()}")
        if is_preliminary:
            canvas.setFillColorRGB(0.45, 0.45, 0.45, alpha=0.10)
            canvas.setFont(get_pdf_font_name(bold=True), 64)
            canvas.translate(width / 2, height / 2)
            canvas.rotate(45)
            canvas.drawCentredString(0, 0, "PRELIMINARY")
        canvas.restoreState()

    @staticmethod
    def _number(value: float) -> str:
        return f"{value:,.4f}".rstrip("0").rstrip(".")

    def _table(
        self,
        rows: list[list[Any]],
        widths_mm: list[int],
    ) -> Table:
        table = Table(
            rows,
            colWidths=[width * mm for width in widths_mm],
            repeatRows=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                    ("TEXTCOLOR", (0, 0), (-1, -1), TEXT),
                    ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
                    ("FONTNAME", (0, 1), (-1, -1), get_pdf_font_name()),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, LINE),
                    ("BACKGROUND", (0, 1), (-1, -1), WHITE),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (1, 1), (2, -1), "RIGHT"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        return table

    @staticmethod
    def _build_styles() -> dict[str, ParagraphStyle]:
        return {
            "title": ParagraphStyle(
                "PumpTitle",
                fontName=get_pdf_font_name(bold=True),
                fontSize=20,
                leading=26,
                textColor=TEXT,
                alignment=TA_CENTER,
                spaceAfter=3 * mm,
            ),
            "subtitle": ParagraphStyle(
                "PumpSubtitle",
                fontName=get_pdf_font_name(),
                fontSize=10,
                textColor=TEXT,
                alignment=TA_CENTER,
                spaceAfter=1 * mm,
            ),
            "audit": ParagraphStyle(
                "PumpAudit",
                fontName=get_pdf_font_name(),
                fontSize=7,
                textColor=TEXT_SOFT,
                alignment=TA_CENTER,
            ),
            "heading": ParagraphStyle(
                "PumpHeading",
                fontName=get_pdf_font_name(bold=True),
                fontSize=13,
                leading=17,
                textColor=TEXT,
                spaceBefore=2 * mm,
                spaceAfter=2 * mm,
            ),
            "notice": ParagraphStyle(
                "PumpNotice",
                fontName=get_pdf_font_name(bold=True),
                fontSize=8,
                textColor=TEXT,
                leading=11,
            ),
        }
