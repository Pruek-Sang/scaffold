"""
Schedule XLSX Generator
========================
Generates engineering schedule documents:
  - Load Schedule (electrical panel loads)
  - Fixture Schedule (sanitary fixtures)
  - Rebar Schedule (reinforcement bar quantities)

Each is an XLSX workbook with formatted tables.

อ้างอิง: วสท. 2001-56, วสท. ประปา, มยผ. 1332-57
"""

from __future__ import annotations

import io
import json
import logging
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.utils import get_column_letter
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.services.calculators.civil_v2.rebar_takeoff import BEAM_ANCHORAGE_ALLOWANCE_M, COLUMN_LAP_ALLOWANCE_M
from app.services.cross_artifact_trace import build_electrical_artifact_trace
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
    required_generator_lineage,
)
from app.services.generators.electrical_models import (
    LOAD_CLASS_THAI,
    PanelScheduleModel,
    build_electrical_models,
)
from app.services.generators.sanitary_route_model import build_sanitary_route_model
from app.services.generators.xlsx_design_system import apply_xlsx_design_system
from app.services.generators.xlsx_formula_cache import cache_formula_results
from app.services.generators.workbook_serialization import write_workbook
from app.services.generators.electrical_panel_presentation import build_panel_presentation
from app.services.generators.panel_workbook_registry import write_panel_registry
from app.services.generators.electrical_panel_workbook import format_support_sheet, write_panel_workbook

logger = logging.getLogger("scaffold.generators.schedule")


def _load_classification_label(key: str) -> str:
    return f"{key}\n{LOAD_CLASS_THAI[key]}"

# ── Shared styles ──────────────────────────────────────────────────────────
HEADER_FILL = PatternFill(start_color="D9E1E8", end_color="D9E1E8", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="F2F5F8", end_color="F2F5F8", fill_type="solid")
HEADER_FONT = Font(name="Sarabun", bold=True, color="111827", size=10)
BODY_FONT = Font(name="Sarabun", size=10, color="111827")
BODY_FONT_MUTED = Font(name="Sarabun", size=9, color="374151")
TOTAL_FONT = Font(name="Sarabun", bold=True, size=10, color="111827")
SECTION_FILL = PatternFill(start_color="E5E7EB", end_color="E5E7EB", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style="thin", color="111827"),
    right=Side(style="thin", color="111827"),
    top=Side(style="thin", color="111827"),
    bottom=Side(style="thin", color="111827"),
)


# ── XLSX cell-type safety helpers (TD-016) ────────────────────────────────


def _write_numeric_cell(
    ws: Any,
    row: int,
    col: int,
    value: int | float,
    number_format: str = "#,##0.00",
    font: Font | None = None,
    border: Any | None = None,
    alignment: Any | None = None,
) -> Cell:
    """Write a numeric cell with guaranteed data_type='n' (TD-016 fix)."""
    cell = ws.cell(row=row, column=col)
    cell.value = value
    cell.number_format = number_format
    if font is not None:
        cell.font = font
    if border is not None:
        cell.border = border
    if alignment is not None:
        cell.alignment = alignment
    if cell.data_type != "n":
        cell.value = float(value)
        cell.number_format = number_format
    return cell


def _write_text_cell(
    ws: Any,
    row: int,
    col: int,
    value: str,
    font: Font | None = None,
    border: Any | None = None,
    alignment: Any | None = None,
    fill: Any | None = None,
) -> Cell:
    """Write a text cell with guaranteed data_type='s' (shared string).

    TD-016 fix: openpyxl serialises '' (empty string) as a shared-string
    entry, but on reload it reads back as value=None, data_type='inlineStr'.
    To prevent this, we skip writing the value when it is '' and only
    apply styling.  Empty cells default to data_type='n' which is safe.
    """
    cell = ws.cell(row=row, column=col)
    str_val = str(value)
    if str_val:  # non-empty → safe shared string
        cell.value = str_val
    if font is not None:
        cell.font = font
    if border is not None:
        cell.border = border
    if alignment is not None:
        cell.alignment = alignment
    if fill is not None:
        cell.fill = fill
    return cell


def _write_merged_cell(
    ws: Any,
    row: int,
    start_col: int,
    end_col: int,
    value: str | int | float,
    *,
    font: Font,
    fill: PatternFill | None = None,
    number_format: str | None = None,
    horizontal: str = "center",
) -> Cell:
    """Write one bordered summary value across a stable column span."""
    ws.merge_cells(
        start_row=row,
        start_column=start_col,
        end_row=row,
        end_column=end_col,
    )
    cell = ws.cell(row=row, column=start_col)
    cell.value = value
    cell.font = font
    cell.alignment = Alignment(horizontal=horizontal, vertical="center", wrap_text=True)
    if fill is not None:
        cell.fill = fill
    if number_format is not None:
        cell.number_format = number_format
    for col in range(start_col, end_col + 1):
        ws.cell(row=row, column=col).border = THIN_BORDER
    return cell


class ScheduleGenerator(BaseGenerator):
    """Generate schedule XLSX documents by type."""

    SCHEDULE_TYPES: dict[str, dict[str, Any]] = {
        "LOAD-SCHEDULE": {
            "name": "Load Schedule (ตารางโหลดไฟฟ้า)",
            "default_discipline": "electrical",
        },
        "FIXTURE-SCHEDULE": {
            "name": "Fixture Schedule (ตารางสุขภัณฑ์)",
            "default_discipline": "sanitary",
        },
        "REBAR-SCHEDULE": {
            "name": "Rebar Schedule (ตารางเหล็กเสริม)",
            "default_discipline": "civil",
        },
    }

    def __init__(self, schedule_type: str) -> None:
        if schedule_type not in self.SCHEDULE_TYPES:
            raise ValueError(f"Unknown schedule type: {schedule_type}")
        self._type = schedule_type
        self._info = self.SCHEDULE_TYPES[schedule_type]

    def document_code(self) -> str:
        return self._type

    def document_name(self) -> str:
        return str(self._info["name"])

    def file_format(self) -> str:
        return "xlsx"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate the schedule workbook."""
        lineage = required_generator_lineage(input_data)
        wb = Workbook()
        ws = wb.active
        ws.title = self._type
        ws.sheet_properties.tabColor = "D9E1E8"

        # ── Hidden metadata sheet (DoD §4.2) ─────────────────────────────
        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )
        # ``metadata`` is the public workbook contract used by Documents
        # preview/download validation.  Keep it hidden, but do not use a
        # private alias that makes the live UI contract report it as missing.
        ws_meta = wb.create_sheet("metadata")
        ws_meta.sheet_state = "hidden"
        _write_text_cell(ws_meta, 1, 1, "audit_tag")
        _write_text_cell(ws_meta, 1, 2, header["audit_tag"])
        for row, (key, value) in enumerate(lineage.items(), start=2):
            _write_text_cell(ws_meta, row, 1, key)
            _write_text_cell(ws_meta, row, 2, value)
        _write_text_cell(ws_meta, 5, 1, "generated_at")
        _write_text_cell(ws_meta, 5, 2, header["generated_at"])

        if self._type == "LOAD-SCHEDULE":
            topology, panel_model = build_electrical_models(input_data)
            panel_payload = panel_model.to_payload()
            artifact_trace = build_electrical_artifact_trace(
                topology,
                panel_model,
            )
            _write_text_cell(ws_meta, 6, 1, "panel_schedule_model_hash")
            _write_text_cell(ws_meta, 6, 2, str(panel_payload["model_hash"]))
            _write_text_cell(ws_meta, 7, 1, "service_type")
            _write_text_cell(ws_meta, 7, 2, panel_model.service_type)
            _write_text_cell(ws_meta, 8, 1, "source_status")
            _write_text_cell(ws_meta, 8, 2, panel_model.source_status)
            _write_text_cell(ws_meta, 9, 1, "circuit_ids")
            _write_text_cell(ws_meta, 9, 2, json.dumps([c.circuit_id for c in panel_model.circuits]))
            _write_text_cell(ws_meta, 10, 1, "voltage_ln")
            _write_numeric_cell(ws_meta, 10, 2, panel_model.voltage_ln, "0.00")
            _write_text_cell(ws_meta, 11, 1, "phase_totals_va")
            _write_text_cell(
                ws_meta,
                11,
                2,
                json.dumps(panel_model.phase_totals_va, sort_keys=True),
            )
            _write_text_cell(ws_meta, 12, 1, "phase_demand_totals_va")
            _write_text_cell(
                ws_meta,
                12,
                2,
                json.dumps(
                    panel_model.phase_demand_totals_va,
                    sort_keys=True,
                ),
            )
            _write_text_cell(ws_meta, 13, 1, "phase_demand_currents_a")
            _write_text_cell(
                ws_meta,
                13,
                2,
                json.dumps(
                    panel_model.phase_demand_currents_a,
                    sort_keys=True,
                ),
            )
            _write_text_cell(ws_meta, 14, 1, "main_current_a")
            _write_numeric_cell(
                ws_meta,
                14,
                2,
                panel_model.main_current_a,
                "0.00",
            )
            _write_text_cell(ws_meta, 15, 1, "main_current_basis")
            _write_text_cell(
                ws_meta,
                15,
                2,
                panel_model.main_current_basis,
            )
            for meta_row, (key, basis_value) in enumerate((
                ("panel_basis", panel_model.panel_basis),
                ("panel_layout", panel_model.panel_layout),
            ), start=16):
                _write_text_cell(ws_meta, meta_row, 1, key)
                _write_text_cell(ws_meta, meta_row, 2, json.dumps(basis_value, sort_keys=True))
            presentation = build_panel_presentation(panel_payload, header["project_name"])
            presentation_index = write_panel_workbook(
                wb, ws, presentation, panel_payload, spec_version=input_data.spec_version,
            )
            write_panel_registry(ws_meta, 18, presentation_index)
            _write_text_cell(ws_meta, 19, 1, "phase_count")
            _write_numeric_cell(ws_meta, 19, 2, panel_model.phase_count, "0")
            load_cache = self._write_load_schedule_supporting_sheets(wb, panel_model, input_data)
            # The summary can move to a continuation page. Use the same cell
            # registry as the printed panel, never a fixed address or page.
            totals = load_cache["PER-ROOM-LOAD"]
            last = len(panel_model.circuits) + 5
            panel_values = {"connected_load_va": totals[f"E{last}"], "demand_load_va": totals[f"G{last}"]}
            for page in presentation_index["pages"]:
                load_cache[page["sheet_name"]] = {
                    cell["address"]: panel_values[cell["field"]]
                    for cell in page["cells"] if cell["field"] in panel_values
                }

            buf = io.BytesIO()
            write_workbook(wb, buf)
            content = cache_formula_results(buf.getvalue(), load_cache)
            return GeneratorResult(
                document_code=self._type,
                document_name=self.document_name(),
                file_format="xlsx",
                content=content,
                file_size_bytes=len(content),
                metadata={
                    **lineage,
                    "schedule_type": self._type,
                    "panel_schedule_model_hash": panel_payload["model_hash"],
                    "source_status": panel_model.source_status,
                    "service_type": panel_model.service_type,
                    "circuit_count": len(panel_model.circuits),
                    "connected_load_va": panel_model.connected_load_va,
                    "demand_load_va": panel_model.demand_load_va,
                    "phase_count": panel_model.phase_count,
                    "voltage_ln": panel_model.voltage_ln,
                    "phase_totals_va": dict(panel_model.phase_totals_va),
                    "phase_currents_a": dict(panel_model.phase_currents_a),
                    "phase_demand_totals_va": dict(
                        panel_model.phase_demand_totals_va
                    ),
                    "phase_demand_currents_a": dict(
                        panel_model.phase_demand_currents_a
                    ),
                    "main_current_a": panel_model.main_current_a,
                    "main_current_basis": panel_model.main_current_basis,
                    "main_breaker_a": panel_model.main_breaker_a,
                    "panel_id": panel_model.panel_id,
                    "panel_basis": panel_model.panel_basis,
                    "panel_layout": panel_model.panel_layout,
                    "circuit_ids": [c.circuit_id for c in panel_model.circuits],
                    "electrical_artifact_trace": artifact_trace,
                    "panel_presentation": presentation_index,
                },
            )

        # Header

        _write_text_cell(ws, 1, 1, "SCAFFOLD — Engineering Schedule",
                         font=Font(name="Sarabun", bold=True, size=14, color="111827"),
                         fill=HEADER_FILL)
        _write_text_cell(ws, 2, 1, self.document_name(),
                         font=Font(name="Sarabun", size=11, color="374151"))
        _write_text_cell(ws, 3, 1, f"Project: {header['project_name']}", font=BODY_FONT)
        _write_text_cell(ws, 4, 1, f"Project code: {header['project_code']}", font=BODY_FONT_MUTED)

        start_row = 6
        # PRELIMINARY stamp when LOD < 300
        if self.is_preliminary(input_data.spec_json):
            _write_text_cell(
                ws, start_row, 1, "*** PRELIMINARY — ยังไม่ได้รับรองโดยวิศวกร ***",
                font=Font(name="Sarabun", bold=True, size=14, color="FF6B6B"),
            )
            ws.merge_cells(start_row=start_row, start_column=1, end_row=start_row, end_column=8)
            start_row += 1
        if self._type == "LOAD-SCHEDULE":
            self._write_load_schedule(ws, start_row, input_data)
        elif self._type == "FIXTURE-SCHEDULE":
            self._write_fixture_schedule(ws, ws_meta, start_row, input_data)
        elif self._type == "REBAR-SCHEDULE":
            self._write_rebar_schedule(ws, start_row, input_data)

        # Formula row (validator requires Excel formulas in schedule sheets)
        first_item = start_row + 1
        last_item = ws.max_row
        formula_row = last_item + 1
        items = range(first_item, last_item + 1)
        _write_text_cell(ws, formula_row, 1, "Total Items:", font=BODY_FONT)
        formula_cell = ws.cell(row=formula_row, column=2)
        formula_cell.value = f"=COUNTA(B{first_item}:B{last_item})" if items else "=0"
        formula_cell.font = BODY_FONT
        formula_cache: dict[str, float] = {f"B{formula_row}": sum(ws[f"B{row}"].value is not None for row in items)}
        for column in {"FIXTURE-SCHEDULE": "EGH", "REBAR-SCHEDULE": "EF"}.get(self._type, ""):
            cell = ws[f"{column}{formula_row}"]
            cell.value = f"=SUM({column}{first_item}:{column}{last_item})" if items else "=0"
            cell.font = BODY_FONT
            cell.number_format = "#,##0.00"
            formula_cache[cell.coordinate] = sum(float(ws[f"{column}{row}"].value or 0) for row in items)

        # Disclaimer
        row = ws.max_row + 2
        _write_text_cell(ws, row, 1, self.get_disclaimer(), font=BODY_FONT_MUTED)

        if self._type in {"FIXTURE-SCHEDULE", "REBAR-SCHEDULE"}:
            apply_xlsx_design_system(
                ws,
                header_row=start_row,
                title_rows=(1,),
                landscape=True,
            )

        buf = io.BytesIO()
        write_workbook(wb, buf)
        content = cache_formula_results(buf.getvalue(), {ws.title: formula_cache})

        return GeneratorResult(
            document_code=self._type,
            document_name=self.document_name(),
            file_format="xlsx",
            content=content,
            file_size_bytes=len(content),
            metadata={**lineage, "schedule_type": self._type},
        )

    def _write_load_schedule(
        self, ws: Any, start_row: int, input_data: GeneratorInput
    ) -> None:
        """Write electrical load schedule with phase columns."""
        elec_data = input_data.calc_results.get("electrical", {})
        service_type: str = "1Φ-220V"
        if isinstance(elec_data, dict):
            raw_service = elec_data.get("service_type", "1ph-220v")
            service_type = _normalize_service_type(str(raw_service))

        # ── Service Type row ──────────────────────────────────────────────
        row = start_row
        _write_text_cell(
            ws, row, 1,
            f"Service Type: {service_type}",
            font=Font(name="Sarabun", bold=True, size=11, color="F8D58A"),
            fill=SECTION_FILL,
        )
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
        row += 1

        # ── Headers ──────────────────────────────────────────────────────
        headers = [
            "Circuit", "Description", "Type", "Phase",
            "Rating (VA)", "Current (A)", "L1 (A)", "L2 (A)", "L3 (A)",
            "Wire (mm²)", "MCB (A)", "Util (%)",
        ]
        for col_idx, hdr in enumerate(headers, 1):
            _write_text_cell(
                ws, row, col_idx, hdr,
                font=HEADER_FONT, fill=HEADER_FILL,
                alignment=Alignment(horizontal="center"),
                border=THIN_BORDER,
            )
        row += 1

        circuits = elec_data.get("circuits", []) if isinstance(elec_data, dict) else []

        for idx, circ in enumerate(circuits, 1):
            # Determine phase
            is_3ph = (
                str(circ.get("phase", "")).lower() == "3ph"
                or float(circ.get("voltage_v", 220)) > 250
            )
            phase_label = "3Φ" if is_3ph else "1Φ"

            # Per-phase current for 3-phase circuits
            current_a = circ.get("current_a", 0)
            l1 = round(current_a / 3.0, 2) if is_3ph else 0.0
            l2 = round(current_a / 3.0, 2) if is_3ph else 0.0
            l3 = round(current_a / 3.0, 2) if is_3ph else 0.0

            # Column mapping: 1=Circuit(n), 2=Description(s), 3=Type(s),
            # 4=Phase(s), 5=Power(n), 6=Current(n), 7=L1(n), 8=L2(n), 9=L3(n),
            # 10=Wire(s), 11=MCB(n), 12=Util(n)
            _write_numeric_cell(ws, row, 1, idx, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 2, circ.get("name", ""), font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 3, circ.get("type", ""), font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 4, phase_label, font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 5, circ.get("power_w", 0), "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 6, current_a, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 7, l1, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 8, l2, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 9, l3, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            wire_raw = circ.get("wire_mm2", "")
            wire_display = f"{wire_raw} mm²" if wire_raw not in ("", None) else ""
            _write_text_cell(ws, row, 10, wire_display, font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 11, circ.get("mcb_a", 0), "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 12, circ.get("utilization_pct", 0), "#,##0", font=BODY_FONT, border=THIN_BORDER)
            row += 1

        # Main breaker row
        row += 1
        main_breaker = elec_data.get("main_breaker_a", 0) if isinstance(elec_data, dict) else 0
        main_current = elec_data.get("main_current_a", 0) if isinstance(elec_data, dict) else 0
        main_vals_text = ["", "Main Breaker", "", ""]
        main_vals_num = {6: main_current}
        for col_idx in range(1, 13):
            if col_idx in main_vals_num:
                _write_numeric_cell(
                    ws, row, col_idx, main_vals_num[col_idx],
                    "#,##0.00", font=TOTAL_FONT,
                )
            elif col_idx == 11:
                _write_numeric_cell(
                    ws, row, col_idx, main_breaker,
                    "#,##0", font=TOTAL_FONT,
                )
            else:
                _write_text_cell(
                    ws, row, col_idx, main_vals_text[col_idx - 1] if col_idx <= 4 else "",
                    font=TOTAL_FONT,
                )
        row += 2

        # Column widths
        widths = [8, 24, 16, 8, 12, 12, 10, 10, 10, 12, 10, 10]
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[chr(64 + i)].width = w

    def _write_load_schedule_model(
        self,
        ws: Any,
        model: PanelScheduleModel,
        header: dict[str, Any],
        input_data: GeneratorInput,
    ) -> None:
        """Write a source-driven panel schedule from PanelScheduleModel."""
        ws.title = "LOAD-SCHEDULE"
        ws.freeze_panes = "A8"
        ws.sheet_view.showGridLines = False
        if model.phase_count == 3:
            self._write_three_phase_panel_schedule(ws, model, header, input_data)
        else:
            self._write_single_phase_panel_schedule(ws, model, header, input_data)
        self._write_load_schedule_metadata_sheet_note(ws, model)
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A3
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "1:7"
        ws.print_area = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"

    def _write_single_phase_panel_schedule(
        self,
        ws: Any,
        model: PanelScheduleModel,
        header: dict[str, Any],
        input_data: GeneratorInput,
    ) -> None:
        ws.merge_cells("A1:L1")
        _write_text_cell(
            ws,
            1,
            1,
            f"{model.voltage_label} PANEL BOARD SCHEDULE FOR",
            font=Font(name="Sarabun", bold=True, size=14, color="111827"),
            fill=HEADER_FILL,
            alignment=Alignment(horizontal="center"),
        )
        ws.merge_cells("A2:L2")
        _write_text_cell(
            ws,
            2,
            1,
            f"Project: {header['project_name']} | Document: LOAD-SCHEDULE | Panel: {model.panel_id} | Service: {model.service_type}",
            font=BODY_FONT,
            alignment=Alignment(horizontal="center"),
        )
        self._write_panel_header_block(ws, model, input_data, end_col=12)

        header_row = 7
        headers = [
            "Circuit",
            "DESCRIPTION",
            "NO POLE",
            "CURRENT (A)",
            "CB RATING (A) / AT",
            "CB TYPE",
            "IC >=",
            "WIRE SIZE",
            "WIRE TYPE",
            "CONDUIT SIZE",
            "CONDUIT TYPE",
            "CONNECTED LOAD IN VA",
        ]
        self._write_header_row(ws, header_row, headers)
        row = header_row + 1
        for circuit in model.circuits:
            values: list[Any] = [
                circuit.circuit_no,
                circuit.description,
                circuit.poles,
                circuit.current_a,
                circuit.breaker_a,
                circuit.breaker_type,
                circuit.ic_ka,
                circuit.wire_label,
                "IEC01 (THW)",
                circuit.conduit_size_mm,
                _conduit_type(circuit.conduit_label),
                circuit.load_va,
            ]
            self._write_schedule_row(ws, row, values)
            row += 1

        totals_row = row + 1
        ws.merge_cells(start_row=totals_row, start_column=1, end_row=totals_row + 4, end_column=5)
        _write_text_cell(
            ws,
            totals_row,
            1,
            "FEEDER CABLE: NEEDS ENGINEER INPUT. Residual protection: see circuit detail; sensitivity needs source.",
            font=TOTAL_FONT,
            alignment=Alignment(horizontal="center", vertical="center", wrap_text=True),
            border=THIN_BORDER,
        )
        for r in range(totals_row, totals_row + 5):
            for c in range(1, 6):
                ws.cell(row=r, column=c).border = THIN_BORDER

        class_row = totals_row
        for label, value in sorted(model.load_classification.items()):
            _write_text_cell(ws, class_row, 6, label.upper(), font=TOTAL_FONT, border=THIN_BORDER)
            ws.cell(row=class_row, column=7).value = ":"
            ws.cell(row=class_row, column=7).font = TOTAL_FONT
            _write_numeric_cell(ws, class_row, 8, value, "#,##0", font=TOTAL_FONT, border=THIN_BORDER)
            _write_text_cell(ws, class_row, 9, "VA", font=TOTAL_FONT, border=THIN_BORDER)
            class_row += 1
        summary_row = totals_row
        _write_text_cell(ws, summary_row, 10, "CONNECTED LOAD:", font=TOTAL_FONT, border=THIN_BORDER)
        connected_cell = ws.cell(row=summary_row, column=12)
        connected_cell.value = f"=SUM(L{header_row + 1}:L{row - 1})"
        connected_cell.number_format = "#,##0"
        connected_cell.font = TOTAL_FONT
        connected_cell.border = THIN_BORDER
        _write_text_cell(ws, summary_row + 1, 10, f"DEMAND LOAD ({model.demand_factor:.0%}):", font=TOTAL_FONT, border=THIN_BORDER)
        _write_text_cell(ws, summary_row + 2, 10, "DEMAND FACTOR:", font=TOTAL_FONT, border=THIN_BORDER)
        demand_factor_cell = ws.cell(row=summary_row + 2, column=12)
        demand_factor_cell.value = model.demand_factor
        demand_factor_cell.number_format = "0%"
        demand_factor_cell.font = TOTAL_FONT
        demand_factor_cell.border = THIN_BORDER
        demand_cell = ws.cell(row=summary_row + 1, column=12)
        demand_cell.value = f"='PER-ROOM-LOAD'!G{len(model.circuits) + 5}"
        demand_cell.number_format = "#,##0.00"
        demand_cell.font = TOTAL_FONT
        demand_cell.border = THIN_BORDER
        _write_text_cell(ws, summary_row + 3, 10, "MODEL DEMAND VA:", font=TOTAL_FONT, border=THIN_BORDER)
        _write_numeric_cell(ws, summary_row + 3, 12, model.demand_load_va, "#,##0.00", font=TOTAL_FONT, border=THIN_BORDER)

        note_row = totals_row + 6
        ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=12)
        _write_text_cell(
            ws,
            note_row,
            1,
            "NOTE: Values are generated from the electrical calculation ledger, not from the reference image.",
            font=BODY_FONT_MUTED,
            border=THIN_BORDER,
        )
        self._format_load_schedule_columns(ws, [8, 31, 10, 12, 8, 12, 8, 16, 16, 14, 14, 20])

    def _write_three_phase_panel_schedule(
        self,
        ws: Any,
        model: PanelScheduleModel,
        header: dict[str, Any],
        input_data: GeneratorInput,
    ) -> None:
        ws.merge_cells("A1:R1")
        _write_text_cell(
            ws,
            1,
            1,
            f"PANELBOARD: {model.panel_id}",
            font=Font(name="Sarabun", bold=True, size=16, color="111827"),
            fill=HEADER_FILL,
            alignment=Alignment(horizontal="center"),
        )
        ws.merge_cells("A2:R2")
        _write_text_cell(
            ws,
            2,
            1,
            f"Project: {header['project_name']} | Voltage: {model.voltage_label} | Service: {model.service_type}",
            font=BODY_FONT,
            alignment=Alignment(horizontal="center"),
        )
        self._write_panel_header_block(ws, model, input_data, end_col=18)

        header_row = 7
        headers = [
            "LOAD DESCRIPTION (ODD)", "BKR-ODD", "P-ODD", "CKT-ODD", "WIRE-ODD", "CONDUIT-ODD",
            "A-ODD", "A-EVEN", "B-ODD", "B-EVEN", "C-ODD", "C-EVEN",
            "WIRE-EVEN", "CONDUIT-EVEN", "CKT-EVEN", "P-EVEN", "BKR-EVEN",
            "LOAD DESCRIPTION (EVEN)",
        ]
        self._write_header_row(ws, header_row, headers)
        row = header_row + 1
        # This compatibility register shows phase allocation, not physical ways.
        # The source map is frozen separately until the full slot template lands.
        for left in model.circuits:
            values: list[Any] = [
                left.description, left.breaker_a, left.poles, left.circuit_no,
                left.wire_label, left.conduit_label,
                left.phase_columns.get("A", 0.0), "",
                left.phase_columns.get("B", 0.0), "",
                left.phase_columns.get("C", 0.0), "",
                "", "", "", "", "", "",
            ]
            self._write_schedule_row(ws, row, values)
            row += 1

        total_row = row + 1
        _write_merged_cell(
            ws, total_row, 1, 6, "PANEL PHASE TOTALS", font=HEADER_FONT, fill=HEADER_FILL
        )
        for start_col, phase in zip((7, 9, 11), ("A", "B", "C"), strict=True):
            _write_merged_cell(
                ws,
                total_row,
                start_col,
                start_col + 1,
                f"PHASE {phase}",
                font=HEADER_FONT,
                fill=HEADER_FILL,
            )
        _write_merged_cell(
            ws, total_row, 13, 16, "PANEL SUMMARY", font=HEADER_FONT, fill=HEADER_FILL
        )
        _write_merged_cell(
            ws, total_row, 17, 18, "VALUE", font=HEADER_FONT, fill=HEADER_FILL
        )

        summary_rows = (
            (total_row + 1, "CONNECTED LOAD (VA)", "CONNECTED LOAD (VA)", model.connected_load_va, "#,##0"),
            (total_row + 2, "TOTAL CURRENT (A)", "DEMAND FACTOR", model.demand_factor, "0%"),
            (total_row + 3, "DEMAND LOAD (VA)", "ESTIMATED DEMAND (VA)", model.demand_load_va, "#,##0.00"),
            (total_row + 4, "DEMAND CURRENT (A)", "MAIN BREAKER (A)", model.main_breaker_a, "#,##0"),
        )
        for summary_row, phase_label, panel_label, panel_value, panel_format in summary_rows:
            _write_merged_cell(
                ws, summary_row, 1, 6, phase_label, font=TOTAL_FONT, horizontal="left"
            )
            _write_merged_cell(
                ws, summary_row, 13, 16, panel_label, font=TOTAL_FONT, horizontal="left"
            )
            _write_merged_cell(
                ws,
                summary_row,
                17,
                18,
                panel_value,
                font=TOTAL_FONT,
                number_format=panel_format,
                horizontal="right",
            )

        per_room_total = len(model.circuits) + 5
        for start_col, source_col, phase in zip(
            (7, 9, 11), (13, 14, 15), ("A", "B", "C"), strict=True
        ):
            phase_total = _write_merged_cell(
                ws,
                total_row + 1,
                start_col,
                start_col + 1,
                f"=SUM({get_column_letter(start_col)}{header_row + 1}:{get_column_letter(start_col + 1)}{row - 1})",
                font=TOTAL_FONT,
                number_format="#,##0",
                horizontal="right",
            )
            _write_merged_cell(
                ws,
                total_row + 2,
                start_col,
                start_col + 1,
                f"={phase_total.coordinate}/{model.voltage_ln:g}",
                font=TOTAL_FONT,
                number_format="#,##0.00",
                horizontal="right",
            )
            _write_merged_cell(
                ws,
                total_row + 3,
                start_col,
                start_col + 1,
                f"='PER-ROOM-LOAD'!{get_column_letter(source_col)}{per_room_total}",
                font=TOTAL_FONT,
                number_format="#,##0.00",
                horizontal="right",
            )
            _write_merged_cell(
                ws,
                total_row + 4,
                start_col,
                start_col + 1,
                model.phase_demand_currents_a.get(phase, 0.0),
                font=TOTAL_FONT,
                number_format="#,##0.00",
                horizontal="right",
            )

        class_start = total_row + 6
        _write_merged_cell(
            ws, class_start, 1, 4, "LOAD CLASSIFICATION", font=HEADER_FONT, fill=HEADER_FILL
        )
        _write_merged_cell(
            ws, class_start, 5, 6, "CONNECTED VA", font=HEADER_FONT, fill=HEADER_FILL
        )
        _write_merged_cell(
            ws, class_start, 7, 8, "DEMAND VA", font=HEADER_FONT, fill=HEADER_FILL
        )
        class_row = class_start + 1
        for label, value in sorted(model.load_classification.items()):
            _write_merged_cell(
                ws, class_row, 1, 4, label, font=BODY_FONT, horizontal="left"
            )
            _write_merged_cell(
                ws,
                class_row,
                5,
                6,
                value,
                font=BODY_FONT,
                number_format="#,##0",
                horizontal="right",
            )
            _write_merged_cell(
                ws,
                class_row,
                7,
                8,
                model.demand_load_classification.get(label, 0.0),
                font=BODY_FONT,
                number_format="#,##0.00",
                horizontal="right",
            )
            class_row += 1
        _write_merged_cell(
            ws,
            class_start + 1,
            10,
            16,
            "MAX PHASE DEMAND CURRENT (A)",
            font=TOTAL_FONT,
            horizontal="left",
        )
        _write_merged_cell(
            ws,
            class_start + 1,
            17,
            18,
            model.main_current_a,
            font=TOTAL_FONT,
            number_format="#,##0.00",
            horizontal="right",
        )
        self._format_load_schedule_columns(
            ws,
            [24, 7, 5, 6, 14, 12, 8, 8, 8, 8, 8, 8, 14, 12, 6, 5, 7, 24],
        )

    def _write_panel_header_block(
        self,
        ws: Any,
        model: PanelScheduleModel,
        input_data: GeneratorInput,
        *,
        end_col: int,
    ) -> None:
        labels = [
            ("PANEL NO.", model.panel_id),
            ("CAPACITY", _panel_capacity_label(model)),
            ("PROJECT", input_data.project_name),
            ("UP STREAM PANEL", _panel_field_label(model, "upstream_panel")),
            ("MAIN BUSBAR", _panel_field_label(model, "bus_rating_a", unit=" A", missing="BUS NEEDS ENGINEER INPUT")),
            ("LOCATION", _panel_field_label(model, "panel_location")),
            ("MAIN CIRCUIT BREAKER", _panel_main_label(model)),
            ("IC >=", _panel_field_label(model, "main_ic_ka", unit=" kA")),
            ("MOUNTING", _panel_field_label(model, "panel_mounting")),
        ]
        fields_per_row = 3
        field_width = end_col // fields_per_row
        label_width = 2
        for index, (label, value) in enumerate(labels):
            row = 3 + (index // fields_per_row)
            field_start = 1 + (index % fields_per_row) * field_width
            field_end = field_start + field_width - 1
            label_end = field_start + label_width - 1
            value_start = label_end + 1

            ws.merge_cells(
                start_row=row,
                start_column=field_start,
                end_row=row,
                end_column=label_end,
            )
            ws.merge_cells(
                start_row=row,
                start_column=value_start,
                end_row=row,
                end_column=field_end,
            )
            _write_text_cell(
                ws,
                row,
                field_start,
                label,
                font=HEADER_FONT,
                fill=SUBHEADER_FILL,
                border=THIN_BORDER,
                alignment=Alignment(vertical="center", wrap_text=True),
            )
            _write_text_cell(
                ws,
                row,
                value_start,
                f": {value}",
                font=BODY_FONT,
                border=THIN_BORDER,
                alignment=Alignment(vertical="center", wrap_text=True),
            )
        for r in range(3, 6):
            ws.row_dimensions[r].height = 24
            for c in range(1, end_col + 1):
                ws.cell(row=r, column=c).border = THIN_BORDER
        _write_merged_cell(
            ws, 6, 1, end_col,
            "PHASE ALLOCATION / CIRCUIT REGISTER - NOT PANEL SLOT POSITIONS; physical template pending",
            font=BODY_FONT_MUTED, horizontal="left",
        )
        ws.row_dimensions[6].height = 30

    def _write_header_row(self, ws: Any, row: int, headers: list[str]) -> None:
        for col_idx, header in enumerate(headers, 1):
            _write_text_cell(
                ws,
                row,
                col_idx,
                header,
                font=HEADER_FONT,
                fill=HEADER_FILL,
                alignment=Alignment(horizontal="center", vertical="center", wrap_text=True),
                border=THIN_BORDER,
            )

    def _write_schedule_row(self, ws: Any, row: int, values: list[Any]) -> None:
        for col_idx, value in enumerate(values, 1):
            if isinstance(value, (int, float)):
                _write_numeric_cell(
                    ws,
                    row,
                    col_idx,
                    float(value),
                    "#,##0.00" if not float(value).is_integer() else "#,##0",
                    font=BODY_FONT,
                    border=THIN_BORDER,
                    alignment=Alignment(horizontal="center", vertical="center"),
                )
            else:
                _write_text_cell(
                    ws,
                    row,
                    col_idx,
                    str(value),
                    font=BODY_FONT,
                    border=THIN_BORDER,
                    alignment=Alignment(vertical="center", wrap_text=True),
                )

    def _write_load_schedule_metadata_sheet_note(self, ws: Any, model: PanelScheduleModel) -> None:
        note_row = ws.max_row + 2
        end_col = 18 if model.phase_count == 3 else 12
        ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=end_col)
        _write_text_cell(
            ws,
            note_row,
            1,
            f"Model source status: {model.source_status}. Preview/download must match this export id and metadata hash.",
            font=BODY_FONT_MUTED,
            border=THIN_BORDER,
        )

    def _write_load_schedule_supporting_sheets(
        self,
        wb: Workbook,
        model: PanelScheduleModel,
        input_data: GeneratorInput,
    ) -> dict[str, dict[str, float]]:
        """Write E2 calculation sheets and return their live formulas' initial values."""
        phases = ["L1"] if model.phase_count == 1 else ["A", "B", "C"]
        room_names = {str(room.get("id")): str(room.get("name") or "ROOM NAME MISSING")
                      for room in input_data.rooms}
        metadata = wb["metadata"]
        metadata.append(["circuit_room_ids", json.dumps({c.circuit_id: c.room_ids for c in model.circuits})])
        per_room = wb.create_sheet("PER-ROOM-LOAD")
        self._prepare_support_sheet(
            per_room,
            "Per-Room Electrical Load",
            [
                "Circuit ID", "Floor", "Rooms", "Description", "Connected VA",
                "Demand Factor", "Demand VA", "Phase", "Current A", "Breaker Rating A",
                "Wire Size (mm²)", "Conduit Size (mm)", *[f"{phase} Demand VA" for phase in phases],
                "Load Classification",
            ],
        )
        for row_index, circuit in enumerate(model.circuits, start=4):
            self._write_schedule_row(
                per_room,
                row_index,
                [
                    circuit.circuit_id,
                    circuit.floor_number,
                    ", ".join(room_names.get(str(room_id), "ROOM NAME MISSING") for room_id in circuit.room_ids) or "Project-level",
                    circuit.description,
                    circuit.load_va,
                    circuit.demand_factor,
                    circuit.demand_load_va,
                    circuit.phase,
                    circuit.current_a,
                    circuit.breaker_a,
                    circuit.wire_size_mm2,
                    circuit.conduit_size_mm,
                    *[circuit.phase_demand_columns[phase] for phase in phases],
                    _load_classification_label(circuit.load_class),
                ],
            )
        total_row = len(model.circuits) + 5
        room_cache: dict[str, float] = {}
        _write_text_cell(per_room, total_row, 4, "TOTAL", font=TOTAL_FONT, border=THIN_BORDER)
        for column in (5, 7, *range(13, 13 + len(phases))):
            cell = per_room.cell(row=total_row, column=column)
            letter = get_column_letter(column)
            cell.value = f"=SUM({letter}4:{letter}{total_row - 2})"
            room_cache[cell.coordinate] = sum(
                per_room.cell(row=r, column=column).value for r in range(4, total_row - 1)
            )
            cell.number_format = "#,##0.00"
            cell.font = TOTAL_FONT
            cell.border = THIN_BORDER

        demand = wb.create_sheet("DEMAND-CALC")
        self._prepare_support_sheet(
            demand,
            "Demand Calculation",
            ["Load Classification", "Connected VA", "Demand Factor", "Demand VA", "Source"],
        )
        demand_rows: dict[str, list[int]] = {}
        for source_row, circuit in enumerate(model.circuits, start=4):
            demand_rows.setdefault(circuit.load_class, []).append(source_row)
        demand_cache: dict[str, float] = {}
        for row_index, (label, rows) in enumerate(sorted(demand_rows.items()), start=4):
            connected_refs = [f"'PER-ROOM-LOAD'!$E${r}" for r in rows]
            demand_refs = [f"'PER-ROOM-LOAD'!$G${r}" for r in rows]
            connected = sum(per_room[f"E{r}"].value for r in rows)
            required = sum(per_room[f"G{r}"].value for r in rows)
            demand_cache[f"B{row_index}"] = connected
            demand_cache[f"C{row_index}"] = required / connected
            demand_cache[f"D{row_index}"] = required
            self._write_schedule_row(
                demand,
                row_index,
                [
                    _load_classification_label(label),
                    f"=SUM({','.join(connected_refs)})",
                    f"=D{row_index}/B{row_index}",
                    f"=SUM({','.join(demand_refs)})",
                    "รวมจากแถววงจรใน PER-ROOM-LOAD",
                ],
            )
        demand_total = len(demand_rows) + 5
        _write_text_cell(demand, demand_total, 1, "TOTAL", font=TOTAL_FONT, border=THIN_BORDER)
        demand_last_row = demand_total - 2
        for col in ("B", "D"):
            demand_cache[f"{col}{demand_total}"] = sum(
                demand_cache[f"{col}{r}"] for r in range(4, demand_last_row + 1)
            )
        demand_connected_total = demand.cell(row=demand_total, column=2)
        demand_connected_total.value = f"=SUM(B4:B{demand_last_row})"
        demand_connected_total.number_format = "#,##0.00"
        demand_connected_total.font = TOTAL_FONT
        demand_connected_total.border = THIN_BORDER
        demand_load_total = demand.cell(row=demand_total, column=4)
        demand_load_total.value = f"=SUM(D4:D{demand_last_row})"
        demand_load_total.number_format = "#,##0.00"
        demand_load_total.font = TOTAL_FONT
        demand_load_total.border = THIN_BORDER

        vd = wb.create_sheet("VD-DETAIL")
        self._prepare_support_sheet(
            vd,
            "Voltage Drop Detail",
            [
                "Circuit ID",
                "Description",
                "Route Length m",
                "Current A",
                "Power Factor",
                "Wire mm2",
                "Base Ampacity A",
                "Derating Factor",
                "Effective Ampacity A",
                "Ampacity Status",
                "Conductor Temp C",
                "Reactance ohm/km",
                "VD %",
                "Limit %",
                "Status",
                "Formula Profile",
            ],
        )
        for row_index, circuit in enumerate(model.circuits, start=4):
            status = (
                "PASS"
                if circuit.voltage_drop_pct is not None
                and circuit.voltage_drop_pct <= circuit.voltage_drop_limit_pct
                else "NEEDS_DATA"
            )
            if (
                circuit.voltage_drop_pct is not None
                and circuit.voltage_drop_pct > circuit.voltage_drop_limit_pct
            ):
                status = "FAIL"
            metadata.append([f"voltage_drop_source:{circuit.circuit_id}", json.dumps({
                "formula": circuit.voltage_drop_formula_profile,
                "voltage_drop": status,
                "ampacity": circuit.wire_ampacity_status,
            }, sort_keys=True)])
            self._write_schedule_row(
                vd,
                row_index,
                [
                    circuit.circuit_id,
                    circuit.description,
                    circuit.route_length_m if circuit.route_length_m is not None else "NEEDS_DATA",
                    circuit.current_a,
                    circuit.power_factor,
                    circuit.wire_size_mm2,
                    (
                        circuit.ampacity_a
                        if circuit.ampacity_a is not None
                        else "NEEDS_DATA"
                    ),
                    circuit.ampacity_derating_factor,
                    (
                        circuit.effective_ampacity_a
                        if circuit.effective_ampacity_a is not None
                        else "NEEDS_DATA"
                    ),
                    circuit.wire_ampacity_status,
                    circuit.conductor_temperature_c,
                    circuit.reactance_ohm_per_km,
                    circuit.voltage_drop_pct if circuit.voltage_drop_pct is not None else "NEEDS_DATA",
                    circuit.voltage_drop_limit_pct,
                    status,
                    circuit.voltage_drop_formula_profile,
                ],
            )

            for vd_column in (3, 7, 9, 10, 13, 15):
                item = vd.cell(row_index, vd_column)
                if item.value == "NEEDS_DATA":
                    item.value = "ข้อมูลไม่ครบ"
            if circuit.voltage_drop_formula_profile == "schneider-eig-steady-load-rx/1":
                vd.cell(row_index, 16).value = "Schneider EIG · R/X"

        metadata.append(["load_labels", "th/1"])
        compliance = wb.create_sheet("COMPLIANCE")
        self._prepare_support_sheet(
            compliance,
            "Electrical Standard Compliance",
            ["Rule", "Result", "Measured", "Limit / Basis", "Evidence"],
        )
        measured_vd = [c.voltage_drop_pct for c in model.circuits if c.voltage_drop_pct is not None]
        missing_vd = [c.circuit_id for c in model.circuits if c.voltage_drop_pct is None]
        failing_vd = [
            c.circuit_id
            for c in model.circuits
            if c.voltage_drop_pct is not None
            and c.voltage_drop_pct > c.voltage_drop_limit_pct
        ]
        max_vd = max(measured_vd, default=0.0)
        vd_limits = sorted({c.voltage_drop_limit_pct for c in model.circuits})
        wet_missing = [c.circuit_id for c in model.circuits if c.load_type in {"water_heater", "receptacle", "ev_charger"} and not c.requires_rcd]
        derating_missing = [
            c.circuit_id
            for c in model.circuits
            if c.ampacity_derating_source_status == "needs_data"
        ]
        derating_failures = [
            c.circuit_id
            for c in model.circuits
            if c.wire_ampacity_status == "FAIL"
        ]
        derating_result = (
            "FAIL"
            if derating_failures
            else "NEEDS_DATA"
            if derating_missing
            else "PASS"
        )
        derating_evidence = []
        if derating_missing:
            derating_evidence.append(
                f"missing installation factor={','.join(derating_missing)}"
            )
        if derating_failures:
            derating_evidence.append(
                f"insufficient effective ampacity={','.join(derating_failures)}"
            )
        if not derating_evidence:
            derating_evidence.append("all circuits use sourced derating factors")
        phase_values = list(model.phase_demand_totals_va.values())
        phase_average = sum(phase_values) / len(phase_values) if phase_values else 0.0
        imbalance = ((max(phase_values) - min(phase_values)) / phase_average * 100.0) if len(phase_values) == 3 and phase_average else 0.0
        vd_result = "NEEDS_DATA" if missing_vd else "FAIL" if failing_vd else "PASS"
        vd_evidence_parts: list[str] = []
        if missing_vd:
            vd_evidence_parts.append(f"missing={','.join(missing_vd)}")
        if failing_vd:
            vd_evidence_parts.append(f"over_limit={','.join(failing_vd)}")
        if not vd_evidence_parts:
            vd_evidence_parts.append("all circuit rows within own limit")
        missing_panel_sources = [
            name for name, source in model.panel_basis.items()
            if source.get("value") is None
            or source.get("source_status") in {"needs_data", "needs_engineer_input"}
        ]
        missing_panel_sources.extend(
            name for name in ("main_breaker_type", "main_breaker_poles")
            if model.service_equipment.get(name, {}).get("value") is None
            or model.service_equipment[name]["source_status"] in {"needs_data", "needs_engineer_input"}
        )
        layout = model.panel_layout
        if not layout.get("ways") or layout.get("source_status") in {"needs_data", "needs_engineer_input"}:
            missing_panel_sources.append("physical_way_map")
        if layout.get("unplaced_circuit_ids"):
            missing_panel_sources.append("unplaced=" + ",".join(layout["unplaced_circuit_ids"]))
        panel_conflicts = []
        bus_rating = model.panel_basis["bus_rating_a"]["value"]
        module_capacity = model.panel_basis["module_capacity"]["value"]
        if bus_rating is not None and model.main_breaker_a > bus_rating:
            panel_conflicts.append("main breaker exceeds sourced bus rating")
        # A pole count is not a DIN width. Physical multipole assignments are
        # validated against their own way map by _resolve_panel_basis.
        usable_ways = model.panel_basis["usable_ways"]["value"]
        if usable_ways is not None and len(model.circuits) > usable_ways:
            panel_conflicts.append("branch circuits exceed sourced usable ways")
        # Keep a lower-bound rejection even without manufacturer widths. Use the
        # actual assigned way inventory and one minimum position per unplaced device.
        occupied = sum(len(slots) for slots in layout.get("circuit_slots", {}).values())
        minimum_positions = occupied + len(layout.get("unplaced_circuit_ids", []))
        if module_capacity is not None and minimum_positions > module_capacity:
            panel_conflicts.append("minimum mounting positions exceed module capacity")
        panel_result = "FAIL" if panel_conflicts else "NEEDS_DATA" if missing_panel_sources else "PASS"
        panel_evidence = "; ".join(panel_conflicts + missing_panel_sources) or (
            "Source main/bus/capacity and physical branch way assignments reconcile; "
            "not a verification of manufacturer mounting or utility approval."
        )
        checks = [
            (
                "Panel basis and physical way mapping", panel_result,
                len(model.panel_layout.get("unplaced_circuit_ids", [])),
                "sourced main/bus/capacity/way profile and physical-slot presentation",
                panel_evidence,
            ),
            ("Demand does not exceed connected load", "PASS" if model.demand_load_va <= model.connected_load_va else "FAIL", model.demand_load_va, model.connected_load_va, "model totals"),
            (
                "Branch voltage drop",
                vd_result,
                max_vd if measured_vd else "NEEDS_DATA",
                ", ".join(f"<= {value:g}%" for value in vd_limits),
                "; ".join(vd_evidence_parts),
            ),
            (
                "Cable ampacity after installation derating",
                derating_result,
                min(
                    (
                        c.effective_ampacity_a
                        for c in model.circuits
                        if c.effective_ampacity_a is not None
                    ),
                    default="NEEDS_DATA",
                ),
                "sourced ambient/grouping/installation factor",
                "; ".join(derating_evidence),
            ),
            ("Wet/socket/EV RCD protection", "PASS" if not wet_missing else "FAIL", len(wet_missing), "0 unprotected", ", ".join(wet_missing) or "all protected"),
            (
                "Three-phase demand balance",
                ("PASS" if imbalance <= 15.0 else "FAIL") if model.phase_count == 3 else "N/A",
                imbalance if model.phase_count == 3 else None,
                "<= 15%" if model.phase_count == 3 else None,
                json.dumps(model.phase_demand_totals_va),
            ),
        ]
        draft = (input_data.calc_results.get("electrical") or {}).get("preliminary_panel") or {}
        if layout.get("layout_kind") == "hip_din_4x18":
            checks.append(("LP-1 / LVSXM418", "NEEDS_DATA", 3, "แถว 1 / 18 โมดูล",
                           "A9F84340 3P 40 A รอตรวจบัส ขั้ว N และกระแสลัดวงจร"))
            placement = (input_data.calc_results.get("electrical") or {}).get("service_panel_placement") or {}
            option = placement.get("clearance_alternative")
            if option:
                checks.append(("ตำแหน่งทางเลือก LP-1", "NEEDS_DATA", "ร่าง", "พิกัดในแปลน (ม.)",
                               f'{option["room_name"]} X {option["x_m"]:.3f} Y {option["y_m"]:.3f} '
                               "ยังไม่ย้าย ต้องตรวจความยาวสายใหม่"))
            for row_index_din in (2, 3, 4):
                ids = sorted((slots[0], cid) for cid, slots in layout["circuit_slots"].items()
                             if layout["ways"][slots[0] - 1]["row"] == row_index_din)
                checks.append((f"ราง {row_index_din} เฟส {'ABC'[row_index_din-2]} / ร่าง", "NEEDS_DATA",
                               2 * len(ids), "RCBO ร่าง 2M / รวมไม่เกิน 18M",
                               " / ".join(f"{slot} {cid}" for slot, cid in ids)))
        elif (draft.get("profile") == "full_rcbo_din_rail" and draft.get("status") == "derived_preliminary"
                and not layout.get("ways") and module_capacity == 24
                and model.panel_basis["module_capacity"]["source_ref"].get("source_sha256")
                == draft.get("source_sha256") and draft.get("source_sha256")):
            from app.services.mep_design_basis import preliminary_rail_review

            rail = preliminary_rail_review([(c.circuit_id, c.load_type) for c in model.circuits])
            if draft.get("rail_review", rail) != rail or draft.get("branch_count") != len(model.circuits):
                raise ValueError("Preliminary rail review differs from the frozen panel circuits")
            for key, label in (("upper", "แถวบนรวมเมน"), ("lower", "แถวล่าง")):
                checks.append((
                    f"ตู้แบบ B ร่าง{label}", "FAIL" if key in rail["over_limit"] else "NEEDS_DATA",
                    rail[f"{key}_modules"], "12 โมดูลต่อแถว",
                    "สมมติลูกย่อย 2 โมดูล ต้องทวนรุ่นและผังติดตั้งจริง",
                ))
            checks.append((
                "ร่างจำนวนโมดูลรวม", "NEEDS_DATA", 2 + 2 * len(model.circuits), "24 โมดูลรวมเมน",
                "ยังไม่ระบุแถว " + (", ".join(rail["unclassified"]) or "ไม่มี") + " · จำนวนช่องที่เหลือไม่ยืนยันพื้นที่สำรอง",
            ))
        elif module_capacity is not None and layout.get("required_modules") is not None:
            required = layout["required_modules"]
            reserve = layout["module_schedule"]["reserve_modules"]
            checks.append((
                "พื้นที่ติดตั้งอุปกรณ์", "FAIL" if required > module_capacity else panel_result,
                required, f"ไม่เกิน {module_capacity} โมดูล",
                f"ตามรุ่นอุปกรณ์ {required - reserve} โมดูล สำรอง {reserve} โมดูล · ตรวจเฉพาะความจุรวม",
            ))
        elif module_capacity is not None:
            checks.append((
                "พื้นที่ติดตั้งอุปกรณ์", "NEEDS_DATA", module_capacity, "ความจุตู้ตามข้อมูลต้นทาง (โมดูล)",
                "รอความกว้างเมนและลูกย่อยตามรุ่นจริง จำนวนขั้วไม่ระบุจำนวนโมดูล",
            ))
        surge = (input_data.calc_results.get("electrical") or {}).get("surge_protection")
        if surge:
            place, breaker = surge["place"], surge["breaker"]
            checks.append((
                "อุปกรณ์กันไฟกระชาก (SPD)", "NEEDS_DATA", surge["total_modules"],
                "ยังไม่มีช่องติดกันในตู้" if place is None else
                f"แถว {place['row']} โมดูล {place['first_module']} ถึง {place['last_module']}",
                f"{surge['name']} กับเบรกเกอร์ {breaker['name']} รุ่นตั้งต้นของแบบร่าง วิศวกรยืนยันก่อนซื้อ",
            ))
        # Preserve original machine states separately from recipient-facing text.
        metadata.append(["load_check_results", json.dumps([
            {"rule": rule, "result": result, "measured": measured, "evidence": evidence}
            for rule, result, measured, _, evidence in checks
        ], sort_keys=True)])
        panel_fields = {
            "bus_rating_a": "พิกัดบัส", "usable_ways": "จำนวนช่องใช้งาน",
            "module_capacity": "ความจุโมดูล", "main_breaker_type": "ชนิดเมน",
            "main_breaker_poles": "จำนวนขั้วเมน", "physical_way_map": "ผังช่องติดตั้ง",
            "main_ic_ka": "พิกัดตัดกระแสเมน", "upstream_panel": "ตู้ต้นทาง",
            "panel_location": "ตำแหน่งตู้", "panel_mounting": "วิธีติดตั้งตู้",
            "main breaker exceeds sourced bus rating": "เมนเกินพิกัดบัส",
            "branch circuits exceed sourced usable ways": "จำนวนวงจรย่อยเกินช่องใช้งาน",
            "minimum mounting positions exceed module capacity": "ตำแหน่งติดตั้งขั้นต่ำเกินความจุโมดูล",
        }
        for row_index, (rule, result, measured, limit, evidence) in enumerate(checks, start=4):
            if rule == "Panel basis and physical way mapping" and (panel_conflicts or missing_panel_sources):
                evidence = " · ".join(
                    "ยังไม่จัดช่อง " + key.removeprefix("unplaced=") if key.startswith("unplaced=")
                    else panel_fields.get(key, key) for key in panel_conflicts + missing_panel_sources
                )
            elif rule == "Branch voltage drop":
                evidence = evidence.replace("over_limit=", "เกินเกณฑ์ ").replace("missing=", "ข้อมูลไม่ครบ ")
            elif rule == "Three-phase demand balance":
                evidence = " · ".join(f"{key} {va} VA" for key, va in model.phase_demand_totals_va.items())
            display_result = {"NEEDS_DATA": "ข้อมูลไม่ครบ", "N/A": "ไม่เกี่ยวข้อง"}.get(result, result)
            display_measurement = "ข้อมูลไม่ครบ" if measured == "NEEDS_DATA" else measured
            self._write_schedule_row(compliance, row_index, [
                rule, display_result, display_measurement if display_measurement is not None else "—",
                limit if limit is not None else "—", evidence,
            ])

        for sheet in (per_room, demand, vd, compliance):
            sheet["A1"] = f"{sheet['A1'].value} - {model.phase_count}-PHASE"
            format_support_sheet(sheet)
        return {per_room.title: room_cache, demand.title: demand_cache}

    def _prepare_support_sheet(self, ws: Any, title: str, headers: list[str]) -> None:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        _write_text_cell(
            ws,
            1,
            1,
            title,
            font=Font(name="Sarabun", bold=True, size=14, color="111827"),
            fill=HEADER_FILL,
            alignment=Alignment(horizontal="center"),
        )
        _write_text_cell(ws, 2, 1, "PRELIMINARY - ENGINEER REVIEW REQUIRED", font=BODY_FONT_MUTED)
        self._write_header_row(ws, 3, headers)

    def _format_load_schedule_columns(self, ws: Any, widths: list[int]) -> None:
        for index, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(index)].width = width
        for row in ws.iter_rows():
            for cell in row:
                cell.alignment = Alignment(
                    horizontal=cell.alignment.horizontal,
                    vertical="center",
                    wrap_text=True,
                )

    def _write_fixture_schedule(
        self, ws: Any, ws_meta: Any, start_row: int, input_data: GeneratorInput
    ) -> None:
        """Write the same source fixture inventory consumed by PIPE-LAYOUT."""
        headers = [
            "No.", "Fixture ID", "Location (Room)", "Type (Fixture)",
            "Quantity", "Unit", "WSFU", "DFU", "Source Status", "Drawing Ref",
        ]
        row = start_row
        for col_idx, hdr in enumerate(headers, 1):
            _write_text_cell(
                ws, row, col_idx, hdr,
                font=HEADER_FONT, fill=HEADER_FILL,
                alignment=Alignment(horizontal="center"),
                border=THIN_BORDER,
            )
        row += 1

        route_model = build_sanitary_route_model(input_data)
        referenced = [f for f in route_model.fixtures if f.presentation.get("connection_reference")]
        if referenced:
            sheet = ws.parent.create_sheet("ระยะต่อสุขภัณฑ์")
            for line, heading in enumerate((
                "ระยะอ้างอิงจากแบบผู้ผลิต (มม.)   /   PRELIMINARY · NOT FOR CONSTRUCTION",
                f"Run {input_data.design_run_id}   ·   ใช้รหัสเดียวกับ PIPE-LAYOUT",
                "ระบบใช้ระดับน้ำเข้าจากพื้นสำเร็จ ส่วนระยะเยื้องและแกนท่อเป็นข้อมูลอ้างอิง ห้ามใช้จุดกลางสัญลักษณ์เจาะพื้น",
            ), 1):
                sheet.merge_cells(start_row=line, end_row=line, start_column=1, end_column=7)
                _write_text_cell(sheet, line, 1, heading)
            for col, label in enumerate(("รหัสแบบ", "ห้อง", "รุ่น", "น้ำเข้าสูงจากพื้น", "เยื้องจากแกนโถ",
                                         "ผิวผนังถึงแกนท่อพื้น", "แหล่งมิติ"), 1):
                _write_text_cell(sheet, 4, col, label)
            for line, fixture in enumerate(referenced, 5):
                ref = fixture.presentation["connection_reference"]
                for col, label in enumerate((fixture.display_id, fixture.room_name, ref["model"]), 1):
                    _write_text_cell(sheet, line, col, label)
                for col, field in enumerate(("supply_above_floor_mm", "supply_lateral_mm",
                                             "soil_from_finished_wall_mm"), 4):
                    _write_numeric_cell(sheet, line, col, ref[field], "#,##0")
                _write_text_cell(sheet, line, 7, "แบบผู้ผลิต").hyperlink = ref["drawing"]
            apply_xlsx_design_system(sheet, header_row=4, landscape=True)
            for letter, span in zip("ABCDEFG", (16, 24, 21, 21, 21, 25, 16), strict=True):
                sheet.column_dimensions[letter].width = span
            for line in range(1, sheet.max_row + 1):
                sheet.row_dimensions[line].height = 35 if line in (3, 4) else 25
            sheet.freeze_panes = "A5"
        hot_water = (input_data.calc_results.get("sanitary") or {}).get("hot_water_study")
        if hot_water:
            from app.services.hot_water_study import table

            sheet = ws.parent.create_sheet("ศึกษาน้ำร้อน")
            rows = table(hot_water)
            for line, cells in enumerate(rows, 1):
                for col, value in enumerate(cells, 1):
                    _write_text_cell(sheet, line, col, str(value))
            apply_xlsx_design_system(sheet, header_row=3, landscape=True)
            widths = (26, 30, 30, 38, 60)
            for letter, span in zip("ABCDE", widths, strict=True):
                sheet.column_dimensions[letter].width = span
            for line in (1, 2):
                sheet.merge_cells(start_row=line, end_row=line, start_column=1, end_column=5)
                sheet.cell(line, 1).alignment = Alignment(vertical="center", wrap_text=True)
                sheet.row_dimensions[line].height = 30
            sheet.row_dimensions[3].height = 27
            # Reserve space for wrapped review notes in previews that do not auto-fit rows.
            for line, cells in enumerate(rows[3:], 4):
                lines = max(1 + int(1.2 * len(str(text)) / width) for text, width in zip(cells, widths, strict=True))
                sheet.row_dimensions[line].height = min(390, 19 * (lines + 1))
            sheet.print_title_rows = "1:3"
            sheet.freeze_panes = "A4"
        ws_meta.append(["fixture_ids_by_tag", json.dumps({fixture.display_id: fixture.fixture_id
                                                         for fixture in route_model.fixtures})])
        labels = {
            "water_closet": "โถสุขภัณฑ์ (Water Closet)",
            "lavatory": "อ่างล้างหน้า (Lavatory)",
            "shower": "ชุดฝักบัวอาบน้ำ (Shower)",
            "kitchen_sink": "อ่างล้างจาน (Kitchen Sink)",
            "floor_drain": "ตะแกรงระบายน้ำพื้น (Floor Drain)",
        }
        for idx, fixture in enumerate(route_model.fixtures, 1):
            _write_numeric_cell(ws, row, 1, idx, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 2, fixture.display_id, font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(
                ws, row, 3,
                fixture.room_name if fixture.room_name != fixture.room_id else "Room name unavailable",
                font=BODY_FONT, border=THIN_BORDER,
            )
            _write_text_cell(
                ws, row, 4,
                labels.get(fixture.fixture_type, fixture.fixture_type.replace("_", " ").title()),
                font=BODY_FONT, border=THIN_BORDER,
            )
            # Each route-model fixture is a traceable physical instance.  The
            # schedule therefore uses one row and quantity one per fixture ID.
            _write_numeric_cell(ws, row, 5, 1, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 6, "ea", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 7, fixture.wsfu, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 8, fixture.dfu, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(
                ws, row, 9,
                "Preliminary (เบื้องต้น)" if fixture.source_status == "derived_preliminary"
                else fixture.source_status.replace("_", " ").title(),
                font=BODY_FONT, border=THIN_BORDER,
            )
            _write_text_cell(ws, row, 10, fixture.display_id, font=BODY_FONT, border=THIN_BORDER)
            row += 1

    def _write_rebar_schedule(
        self, ws: Any, start_row: int, input_data: GeneratorInput
    ) -> None:
        """Write rebar/steel reinforcement schedule."""
        headers = [
            "No.", "Element", "Size (mm)", "Length (m)",
            "Qty", "Weight (kg)", "Grade", "Remark",
        ]
        row = start_row
        for col_idx, hdr in enumerate(headers, 1):
            _write_text_cell(
                ws, row, col_idx, hdr,
                font=HEADER_FONT, fill=HEADER_FILL,
                alignment=Alignment(horizontal="center"),
                border=THIN_BORDER,
            )
        row += 1

        civil_data = input_data.calc_results.get("civil", {})
        civil_v2 = (
            civil_data.get("civil_v2")
            if isinstance(civil_data, dict) and isinstance(civil_data.get("civil_v2"), dict)
            else None
        )
        v2_rebar_rows = (
            civil_v2.get("rebar_takeoff", {}).get("rebar_rows", [])
            if isinstance(civil_v2, dict) and isinstance(civil_v2.get("rebar_takeoff"), dict)
            else []
        )

        if v2_rebar_rows:
            rebar_items: list[tuple[int, str, int, float, int, float, str, str]] = [
                (
                    int(item["no"]),
                    str(item["element"]),
                    int(item["size_mm"]),
                    float(item["length_m"]),
                    int(item["qty"]),
                    float(item["weight_kg"]),
                    str(item["grade"]),
                    str(item["remark"]),
                )
                for item in v2_rebar_rows
            ]
            # REF06 (A5 fix): Keep the main REBAR-SCHEDULE sheet 1-to-1 with rebar_rows for column_readback.py,
            # and write concrete roof ring beam (RB-*) rebar onto a dedicated second worksheet with anti-double-billing disclosure.
            geometry = (input_data.spec_json or {}).get("architecture_geometry")
            if isinstance(geometry, dict) and isinstance(civil_v2, dict):
                from app.services.generators.structural_steel_sheets import ring_rows

                rb_list = ring_rows(geometry, civil_v2)
                if rb_list:
                    materials = (civil_v2.get("profile") or {}).get("materials") or {}
                    main_grade = str(materials.get("main_rebar_grade") or "SD40")
                    tie_grade = str(materials.get("tie_rebar_grade") or "SR24")
                    rb_ws = ws.parent.create_sheet("คานรัดหัวเสา RB")
                    rb_ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=8)
                    _write_text_cell(
                        rb_ws, 1, 1,
                        "รายการเหล็กคานรัดหัวเสารับหลังคา (Roof Ring Beams RB) · PRELIMINARY",
                        font=HEADER_FONT, fill=HEADER_FILL, alignment=Alignment(horizontal="center"), border=THIN_BORDER,
                    )
                    rb_ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=8)
                    _write_text_cell(
                        rb_ws, 2, 1,
                        "รหัสตรงกับ A7 และ C4 (แผ่น S-18) · งบประมาณคิดรวมอยู่ในรายการคานรับหลังคา (unbilled.ring_bars) แล้ว ห้ามบวกซ้ำกับแผ่นหลัก",
                        font=BODY_FONT_MUTED,
                    )
                    for col_idx, hdr in enumerate(headers, 1):
                        _write_text_cell(
                            rb_ws, 3, col_idx, hdr,
                            font=HEADER_FONT, fill=HEADER_FILL, alignment=Alignment(horizontal="center"), border=THIN_BORDER,
                        )
                    rb_row_idx = 4
                    rb_no = 1
                    rb_total_kg = 0.0
                    for rb in rb_list:
                        d = rb["design"]
                        code = rb["code"]
                        for elem_lbl, sz_mm, len_m, count_n, wt_kg, grd, rmk in (
                            (
                                f"{code} Roof Ring Beam Main (DB{d['bar_mm']})",
                                int(d["bar_mm"]),
                                float(rb["main_m"]),
                                int(rb["main_count"]),
                                round(float(rb["main_kg"]), 2),
                                main_grade,
                                f"คานรัดหัวเสา {code} เหล็กบน+ล่าง ฝังงอ {rb['embed_mm']} มม. (รวมในงบคานรับหลังคาแล้ว ไม่คิดซ้ำ)",
                            ),
                            (
                                f"{code} Roof Ring Beam Stirrup (RB{d['link_mm']})",
                                int(d["link_mm"]),
                                float(rb["link_m"]),
                                int(rb["link_count"]),
                                round(float(rb["link_kg"]), 2),
                                tie_grade,
                                f"คานรัดหัวเสา {code} ปลอก @{d['link_pitch_mm']} มม. (รวมในงบคานรับหลังคาแล้ว ไม่คิดซ้ำ)",
                            ),
                        ):
                            _write_numeric_cell(rb_ws, rb_row_idx, 1, rb_no, "#,##0", font=BODY_FONT, border=THIN_BORDER)
                            _write_text_cell(rb_ws, rb_row_idx, 2, elem_lbl, font=BODY_FONT, border=THIN_BORDER)
                            _write_numeric_cell(rb_ws, rb_row_idx, 3, sz_mm, "#,##0", font=BODY_FONT, border=THIN_BORDER)
                            _write_numeric_cell(rb_ws, rb_row_idx, 4, len_m, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
                            _write_numeric_cell(rb_ws, rb_row_idx, 5, count_n, "#,##0", font=BODY_FONT, border=THIN_BORDER)
                            _write_numeric_cell(rb_ws, rb_row_idx, 6, wt_kg, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
                            _write_text_cell(rb_ws, rb_row_idx, 7, grd, font=BODY_FONT, border=THIN_BORDER)
                            _write_text_cell(rb_ws, rb_row_idx, 8, rmk, font=BODY_FONT, border=THIN_BORDER)
                            rb_row_idx += 1
                            rb_no += 1
                        rb_total_kg += float(rb["kg"])
                    for i, w in enumerate([6, 30, 10, 10, 8, 12, 8, 44], 1):
                        rb_ws.column_dimensions[chr(64 + i)].width = w
                    ws.parent["metadata"].append(["ring_beam_rebar_kg", f"{rb_total_kg:.2f}"])
                    ws.parent["metadata"].append(["ring_beam_codes", json.dumps([r["code"] for r in rb_list])])
        else:
            # Legacy V1 historical Run compatibility fallback
            footing_info: dict[str, Any] = {}
            if isinstance(civil_data, dict):
                footing_info = civil_data.get("footing", {})

            footing_area = footing_info.get("required_area_m2", 0) if isinstance(footing_info, dict) else 0
            footing_count = max(1, int(footing_area / 1.5)) if footing_area > 0 else 4

            rebar_items = [
                (1, "F1 Footing Main (RB9)", 9, 1.2, footing_count * 8, footing_count * 8 * 0.5, "SD40", "bottom"),
                (2, "F2 Footing Distribution (RB9)", 9, 1.2, footing_count * 8, footing_count * 8 * 0.5, "SD40", "top"),
                (3, "C1 Column Main (DB12)", 12, 3.0, footing_count * 4, footing_count * 4 * 0.888, "SD40", "vertical"),
                (4, "C2 Column Tie (RB9)", 9, 1.0, footing_count * 12, footing_count * 12 * 0.5, "SD40", "stirrup"),
                (5, "B1 Beam Main (DB12)", 12, 4.0, footing_count * 4, footing_count * 4 * 0.888, "SD40", "longitudinal"),
                (6, "B2 Beam Stirrup (RB9)", 9, 1.5, footing_count * 15, footing_count * 15 * 0.5, "SD40", "stirrup"),
                (7, "S1 Slab Main (RB9)", 9, 6.0, int(footing_area * 3), int(footing_area * 3 * 0.5), "SD40", "bottom"),
                (8, "S2 Slab Distribution (RB6)", 6, 6.0, int(footing_area * 2), int(footing_area * 2 * 0.222), "SD40", "top"),
            ]

        for (
            _no, _element, _size, _length,
            _qty, _weight, _grade, _remark,
        ) in rebar_items:
            # Column mapping: 1=No.(n), 2=Element(s), 3=Size(n),
            # 4=Length(n), 5=Qty(n), 6=Weight(n), 7=Grade(s), 8=Remark(s)
            _write_numeric_cell(ws, row, 1, _no, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 2, _element, font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 3, _size, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 4, _length, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 5, _qty, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 6, _weight, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 7, _grade, font=BODY_FONT, border=THIN_BORDER)
            # Localize only the generated slab classification, keeping spacing and user notes.
            kind, separator, spacing = _remark.partition(" @")
            labels = {"one_way": "พื้นทางเดียว", "two_way": "พื้นสองทาง", "slab_on_ground": "พื้นวางบนดิน"}
            if separator and kind in labels:
                ws.parent["metadata"].append([f"rebar_note:{_no}", _remark])
                _remark = labels[kind] + separator + spacing
            elif v2_rebar_rows and _remark == "vertical+lap":
                ws.parent["metadata"].append([f"rebar_note:{_no}", _remark])
                _remark = f"สูงช่วง + เผื่อทาบ {COLUMN_LAP_ALLOWANCE_M:.2f} ม. (ประมาณ)"
            elif v2_rebar_rows and _remark.startswith("vertical+lap "):
                ws.parent["metadata"].append([f"rebar_note:{_no}", _remark])
                _remark = f"สูงช่วง + ระยะทาบ {_remark.removeprefix('vertical+lap ').removesuffix('m')} ม."
            elif v2_rebar_rows and _remark == "vertical, top cover":
                ws.parent["metadata"].append([f"rebar_note:{_no}", _remark])
                _remark = "สูงช่วง หักระยะหุ้มหัวเสา"
            elif v2_rebar_rows and _remark.startswith("starter lap "):
                ws.parent["metadata"].append([f"rebar_note:{_no}", _remark])
                _lap, _, _pad = _remark.removeprefix("starter lap ").partition("m, hook in ")
                _remark = f"เหล็กเดือยรูปตัว L ทาบ {_lap} ม. ขอฝังใน {_pad}"
            _write_text_cell(ws, row, 8, _remark, font=BODY_FONT, border=THIN_BORDER)
            row += 1

        if v2_rebar_rows:
            ws.parent["metadata"].append(["rebar_length_basis", (
                "Lap, development and hook lengths follow ACI 318-19 25.4 and 25.5 for the bar size and concrete of this Run. "
                "They are preliminary. An engineer confirms splice positions, bend shapes and congestion."
                if any("lap_m" in row or "extension_m" in row for row in v2_rebar_rows) else
                f"Column main = storey height + {COLUMN_LAP_ALLOWANCE_M:.2f} m lap allowance. "
                f"Beam main = clear span + {BEAM_ANCHORAGE_ALLOWANCE_M:.2f} m end allowance. "
                "Both are estimates. Lap, embedment, hook, starter bars and pedestals need an engineer."
            )])

        # Column widths
        for i, w in enumerate([6, 26, 10, 10, 8, 12, 8, 36 if v2_rebar_rows else 24], 1):
            ws.column_dimensions[chr(64 + i)].width = w


def _panel_field_label(
    model: PanelScheduleModel, name: str, *, unit: str = "", missing: str = "NEEDS ENGINEER INPUT",
) -> str:
    source = model.panel_basis.get(name, {})
    value = source.get("value")
    if value is None:
        return missing
    text = f"{value:g}" if type(value) in (int, float) else str(value)
    status = source.get("source_status") or "needs_data"
    return f"{text}{unit} [{status}]"


def _panel_capacity_label(model: PanelScheduleModel) -> str:
    ways = model.panel_basis.get("usable_ways", {}).get("value")
    modules = model.panel_basis.get("module_capacity", {}).get("value")
    if ways is None:
        return "CAPACITY NEEDS ENGINEER INPUT"
    return f"{ways} ways / {modules if modules is not None else 'unknown'} modules"


def _panel_main_label(model: PanelScheduleModel) -> str:
    kind = model.service_equipment.get("main_breaker_type", {})
    poles = model.service_equipment.get("main_breaker_poles", {})
    type_label = str(kind.get("value") or "TYPE NEEDS ENGINEER INPUT")
    poles_label = f"{poles['value']}P" if poles.get("value") is not None else "POLES NEEDS ENGINEER INPUT"
    unverified = any(field.get("source_status") in {None, "needs_data", "needs_engineer_input"} for field in (kind, poles))
    return f"{type_label} {poles_label} / {model.main_breaker_a:g} A" + (" [UNVERIFIED]" if unverified else "")


def _conduit_size(label: str) -> str:
    parts = label.split()
    return parts[0] if parts else label


def _conduit_type(label: str) -> str:
    parts = label.split()
    if not parts:
        return "NEEDS_DATA"
    try:
        float(parts[0])
    except ValueError:
        # Only a material-only label is usable without the normalized size prefix.
        return label.strip() if not any(char.isdigit() for char in parts[0]) else "NEEDS_DATA"
    start = 2 if len(parts) > 1 and parts[1].lower() == "mm" else 1
    return " ".join(parts[start:]) or "NEEDS_DATA"


def _normalize_service_type(raw: str) -> str:
    """Normalize service type string to display format (e.g. '1Φ-220V' or '3Φ-380V')."""
    lower = raw.lower().replace(" ", "").replace("-", "").replace("_", "")
    if "3ph" in lower or "3φ" in lower:
        return "3Φ-380V"
    return "1Φ-220V"
