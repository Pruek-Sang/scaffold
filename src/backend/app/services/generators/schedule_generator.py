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

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.electrical_models import (
    PanelScheduleModel,
    build_electrical_models,
)

logger = logging.getLogger("scaffold.generators.schedule")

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
        ws_meta = wb.create_sheet("metadata")
        ws_meta.sheet_state = "hidden"
        _write_text_cell(ws_meta, 1, 1, "audit_tag")
        _write_text_cell(ws_meta, 1, 2, header["audit_tag"])
        _write_text_cell(ws_meta, 2, 1, "design_run_id")
        _write_text_cell(ws_meta, 2, 2, str(input_data.design_run_id))
        _write_text_cell(ws_meta, 3, 1, "generated_at")
        _write_text_cell(ws_meta, 3, 2, header["generated_at"])

        if self._type == "LOAD-SCHEDULE":
            _topology, panel_model = build_electrical_models(input_data)
            panel_payload = panel_model.to_payload()
            _write_text_cell(ws_meta, 4, 1, "panel_schedule_model_hash")
            _write_text_cell(ws_meta, 4, 2, str(panel_payload["model_hash"]))
            _write_text_cell(ws_meta, 5, 1, "service_type")
            _write_text_cell(ws_meta, 5, 2, panel_model.service_type)
            _write_text_cell(ws_meta, 6, 1, "source_status")
            _write_text_cell(ws_meta, 6, 2, panel_model.source_status)
            _write_text_cell(ws_meta, 7, 1, "circuit_ids")
            _write_text_cell(ws_meta, 7, 2, json.dumps([c.circuit_id for c in panel_model.circuits]))
            self._write_load_schedule_model(ws, panel_model, header, input_data)

            buf = io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            content = buf.getvalue()
            return GeneratorResult(
                document_code=self._type,
                document_name=self.document_name(),
                file_format="xlsx",
                content=content,
                file_size_bytes=len(content),
                metadata={
                    "schedule_type": self._type,
                    "panel_schedule_model_hash": panel_payload["model_hash"],
                    "source_status": panel_model.source_status,
                    "service_type": panel_model.service_type,
                    "circuit_count": len(panel_model.circuits),
                    "connected_load_va": panel_model.connected_load_va,
                    "demand_load_va": panel_model.demand_load_va,
                    "phase_count": panel_model.phase_count,
                    "circuit_ids": [c.circuit_id for c in panel_model.circuits],
                },
            )

        # Header

        _write_text_cell(ws, 1, 1, "SCAFFOLD — Engineering Schedule",
                         font=Font(name="Sarabun", bold=True, size=14, color="111827"),
                         fill=HEADER_FILL)
        _write_text_cell(ws, 2, 1, self.document_name(),
                         font=Font(name="Sarabun", size=11, color="374151"))
        _write_text_cell(ws, 3, 1, f"Project: {header['project_name']}", font=BODY_FONT)
        _write_text_cell(ws, 4, 1, f"Audit: {header['audit_tag']}", font=BODY_FONT_MUTED)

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
            self._write_fixture_schedule(ws, start_row, input_data)
        elif self._type == "REBAR-SCHEDULE":
            self._write_rebar_schedule(ws, start_row, input_data)

        # Formula row (validator requires Excel formulas in schedule sheets)
        formula_row = ws.max_row + 1
        _write_text_cell(ws, formula_row, 1, "Total Items:", font=BODY_FONT)
        formula_cell = ws.cell(row=formula_row, column=2)
        formula_cell.value = f"=COUNTA(B{start_row}:B{ws.max_row - 1})"
        formula_cell.font = BODY_FONT

        # Disclaimer
        row = ws.max_row + 2
        _write_text_cell(ws, row, 1, self.get_disclaimer(), font=BODY_FONT_MUTED)

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        content = buf.getvalue()

        return GeneratorResult(
            document_code=self._type,
            document_name=self.document_name(),
            file_format="xlsx",
            content=content,
            file_size_bytes=len(content),
            metadata={"schedule_type": self._type},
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
                _conduit_size(circuit.conduit_label),
                _conduit_type(circuit.conduit_label),
                circuit.load_va,
            ]
            self._write_schedule_row(ws, row, values)
            row += 1
        for spare_no in range(len(model.circuits) + 1, _panel_capacity_slots(model) + 1):
            self._write_schedule_row(
                ws,
                row,
                [spare_no, "SPARE", 1, 0, 0, "MCB", model.circuits[0].ic_ka if model.circuits else 6, "", "", "", "", 0],
            )
            row += 1

        totals_row = row + 1
        ws.merge_cells(start_row=totals_row, start_column=1, end_row=totals_row + 4, end_column=5)
        _write_text_cell(
            ws,
            totals_row,
            1,
            f"FEEDER CABLE: {model.main_breaker_a:g} A MAIN | ELCB/RCD 30 mA | Source: electrical ledger",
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
        demand_cell.value = f"=L{summary_row}*L{summary_row + 2}"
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
        ws.merge_cells("A1:M1")
        _write_text_cell(
            ws,
            1,
            1,
            f"PANELBOARD: {model.panel_id}",
            font=Font(name="Sarabun", bold=True, size=16, color="111827"),
            fill=HEADER_FILL,
            alignment=Alignment(horizontal="center"),
        )
        ws.merge_cells("A2:M2")
        _write_text_cell(
            ws,
            2,
            1,
            f"Project: {header['project_name']} | Voltage: {model.voltage_label} | Service: {model.service_type}",
            font=BODY_FONT,
            alignment=Alignment(horizontal="center"),
        )
        self._write_panel_header_block(ws, model, input_data, end_col=13)

        header_row = 7
        headers = [
            "Circuit",
            "LOAD DESCRIPTION",
            "BKR",
            "P",
            "A",
            "B",
            "C",
            "CKT",
            "P",
            "BKR",
            "LOAD DESCRIPTION",
            "WIRE",
            "CONDUIT",
        ]
        self._write_header_row(ws, header_row, headers)
        row = header_row + 1
        for circuit in model.circuits:
            values = [
                circuit.circuit_no,
                circuit.description,
                circuit.breaker_a,
                circuit.poles,
                circuit.phase_columns.get("A", 0.0),
                circuit.phase_columns.get("B", 0.0),
                circuit.phase_columns.get("C", 0.0),
                circuit.circuit_no,
                circuit.poles,
                circuit.breaker_a,
                circuit.description,
                circuit.wire_label,
                circuit.conduit_label,
            ]
            self._write_schedule_row(ws, row, values)
            row += 1
        for spare_no in range(len(model.circuits) + 1, _panel_capacity_slots(model) + 1):
            self._write_schedule_row(
                ws,
                row,
                [spare_no, "SPARE", 0, 1, 0, 0, 0, spare_no, 1, 0, "SPARE", "", ""],
            )
            row += 1

        total_row = row + 1
        _write_text_cell(ws, total_row, 4, "TOTAL LOAD:", font=TOTAL_FONT, border=THIN_BORDER)
        for col, phase in zip((5, 6, 7), ("A", "B", "C"), strict=True):
            cell = ws.cell(row=total_row, column=col)
            cell.value = f"=SUM({get_column_letter(col)}{header_row + 1}:{get_column_letter(col)}{row - 1})"
            cell.number_format = "#,##0"
            cell.font = TOTAL_FONT
            cell.border = THIN_BORDER
            ws.cell(row=total_row + 1, column=col).value = f"={get_column_letter(col)}{total_row}/230"
            ws.cell(row=total_row + 1, column=col).number_format = "#,##0.00"
            ws.cell(row=total_row + 1, column=col).font = TOTAL_FONT
            ws.cell(row=total_row + 1, column=col).border = THIN_BORDER
            _write_text_cell(ws, total_row + 2, col, f"{phase} demand", font=BODY_FONT_MUTED, border=THIN_BORDER)
        _write_text_cell(ws, total_row + 1, 4, "TOTAL CURRENT (A):", font=TOTAL_FONT, border=THIN_BORDER)
        _write_text_cell(ws, total_row + 3, 4, "DEMAND LOAD:", font=TOTAL_FONT, border=THIN_BORDER)
        _write_text_cell(ws, total_row + 3, 12, "DEMAND FACTOR:", font=TOTAL_FONT, border=THIN_BORDER)
        demand_factor_cell = ws.cell(row=total_row + 3, column=13)
        demand_factor_cell.value = model.demand_factor
        demand_factor_cell.number_format = "0%"
        demand_factor_cell.font = TOTAL_FONT
        demand_factor_cell.border = THIN_BORDER
        for col in (5, 6, 7):
            cell = ws.cell(row=total_row + 3, column=col)
            cell.value = f"={get_column_letter(col)}{total_row}*M{total_row + 3}"
            cell.number_format = "#,##0.00"
            cell.font = TOTAL_FONT
            cell.border = THIN_BORDER

        class_start = total_row + 5
        _write_text_cell(ws, class_start, 1, "LOAD CLASSIFICATION", font=HEADER_FONT, fill=HEADER_FILL, border=THIN_BORDER)
        _write_text_cell(ws, class_start, 4, "CONNECTED", font=HEADER_FONT, fill=HEADER_FILL, border=THIN_BORDER)
        _write_text_cell(ws, class_start, 6, "DEMAND", font=HEADER_FONT, fill=HEADER_FILL, border=THIN_BORDER)
        _write_text_cell(ws, class_start, 9, "PANEL TOTALS", font=HEADER_FONT, fill=HEADER_FILL, border=THIN_BORDER)
        class_row = class_start + 1
        for label, value in sorted(model.load_classification.items()):
            _write_text_cell(ws, class_row, 1, label, font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, class_row, 4, value, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, class_row, 6, value * model.demand_factor, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            class_row += 1
        _write_text_cell(ws, class_start + 1, 9, "CONNECTED LOAD:", font=TOTAL_FONT, border=THIN_BORDER)
        _write_numeric_cell(ws, class_start + 1, 11, model.connected_load_va, "#,##0", font=TOTAL_FONT, border=THIN_BORDER)
        _write_text_cell(ws, class_start + 2, 9, "ESTIMATED DEMAND:", font=TOTAL_FONT, border=THIN_BORDER)
        _write_numeric_cell(ws, class_start + 2, 11, model.demand_load_va, "#,##0.00", font=TOTAL_FONT, border=THIN_BORDER)
        _write_text_cell(ws, class_start + 3, 9, "MAIN BREAKER:", font=TOTAL_FONT, border=THIN_BORDER)
        _write_numeric_cell(ws, class_start + 3, 11, model.main_breaker_a, "#,##0", font=TOTAL_FONT, border=THIN_BORDER)
        self._format_load_schedule_columns(ws, [28, 8, 6, 8, 12, 12, 12, 8, 6, 8, 28, 16, 16])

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
            ("CAPACITY", f"{_panel_capacity_slots(model)} CKT / {model.main_breaker_a:g} A"),
            ("PROJECT", input_data.project_name),
            ("UP STREAM PANEL", "MDB"),
            ("MAIN BUSBAR", f"{model.main_breaker_a:g} A"),
            ("LOCATION", "INDOOR"),
            ("MAIN CIRCUIT BREAKER", f"MCCB {model.main_breaker_a:g}A"),
            ("IC >=", "10 kA"),
            ("MOUNTING", "WALL MOUNTED"),
        ]
        row = 3
        col = 1
        for label, value in labels:
            _write_text_cell(ws, row, col, label, font=HEADER_FONT, fill=SUBHEADER_FILL, border=THIN_BORDER)
            _write_text_cell(ws, row, col + 1, f": {value}", font=BODY_FONT, border=THIN_BORDER)
            col += 2
            if col >= end_col:
                row += 1
                col = 1
        for r in range(3, 6):
            for c in range(1, end_col + 1):
                ws.cell(row=r, column=c).border = THIN_BORDER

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
        end_col = 13 if model.phase_count == 3 else 11
        ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=end_col)
        _write_text_cell(
            ws,
            note_row,
            1,
            f"Model source status: {model.source_status}. Preview/download must match this export id and metadata hash.",
            font=BODY_FONT_MUTED,
            border=THIN_BORDER,
        )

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
        self, ws: Any, start_row: int, input_data: GeneratorInput
    ) -> None:
        """Write sanitary fixture schedule."""
        headers = ["No.", "Location (Room)", "Type (Fixture)", "Quantity", "Unit", "WSFU", "DFU", "Remark"]
        row = start_row
        for col_idx, hdr in enumerate(headers, 1):
            _write_text_cell(
                ws, row, col_idx, hdr,
                font=HEADER_FONT, fill=HEADER_FILL,
                alignment=Alignment(horizontal="center"),
                border=THIN_BORDER,
            )
        row += 1

        sanitary_data = input_data.calc_results.get("sanitary", {})
        fixture_list: list[dict[str, Any]] = []
        if isinstance(sanitary_data, dict):
            wsfu_val = sanitary_data.get("wsfu", {})
            if isinstance(wsfu_val, dict):
                metric_keys = {
                    "total_wsfu", "fixture_count", "peak_flow_lpm",
                    "dfu_total", "daily_demand_l",
                }
                for fixture, qty in wsfu_val.items():
                    fixture_key = str(fixture).lower()
                    if fixture_key not in metric_keys:
                        fixture_list.append({
                            "fixture": fixture_key,
                            "quantity": qty if isinstance(qty, (int, float)) else 1,
                            "wsfu": 1.0,
                            "dfu": 1.0,
                        })

        if not fixture_list:
            # Fallback: derive from rooms
            rooms = input_data.rooms
            for room in rooms:
                rtype = room.get("type", "")
                if rtype == "bathroom":
                    for fixture in ["water_closet", "lavatory", "shower"]:
                        fixture_list.append({
                            "fixture": fixture,
                            "quantity": 1,
                            "wsfu": {"water_closet": 2.5, "lavatory": 1.0, "shower": 1.5}.get(fixture, 1.0),
                            "dfu": {"water_closet": 4.0, "lavatory": 1.0, "shower": 2.0}.get(fixture, 1.0),
                        })

        for idx, fx in enumerate(fixture_list, 1):
            # Column mapping: 1=No.(n), 2=Room(s), 3=Fixture(s),
            # 4=Quantity(n), 5=Unit(s), 6=WSFU(n), 7=DFU(n), 8=Remark(s)
            _write_numeric_cell(ws, row, 1, idx, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 2, fx.get("room", "-"), font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 3, fx.get("fixture", ""), font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 4, fx.get("quantity", 1), "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 5, "ea", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 6, fx.get("wsfu", 0), "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 7, fx.get("dfu", 0), "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 8, "", font=BODY_FONT, border=THIN_BORDER)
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
        footing_info: dict[str, Any] = {}
        if isinstance(civil_data, dict):
            footing_info = civil_data.get("footing", {})

        # Estimate rebar from footing area
        footing_area = footing_info.get("required_area_m2", 0) if isinstance(footing_info, dict) else 0
        footing_count = max(1, int(footing_area / 1.5)) if footing_area > 0 else 4

        rebar_items: list[tuple[int, str, int, float, int, float, str, str]] = [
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
            _write_text_cell(ws, row, 8, _remark, font=BODY_FONT, border=THIN_BORDER)
            row += 1

        # Column widths
        for i, w in enumerate([6, 26, 10, 10, 8, 12, 8, 12], 1):
            ws.column_dimensions[chr(64 + i)].width = w


def _panel_capacity_slots(model: PanelScheduleModel) -> int:
    """Minimum displayed breaker slots; spare rows are zero-load capacity, not fake circuits."""
    minimum_slots = 12 if model.phase_count == 3 else 10
    return max(minimum_slots, len(model.circuits))


def _conduit_size(label: str) -> str:
    parts = label.split()
    return parts[0] if parts else label


def _conduit_type(label: str) -> str:
    parts = label.split(maxsplit=1)
    return parts[1] if len(parts) > 1 else "PVC"


def _normalize_service_type(raw: str) -> str:
    """Normalize service type string to display format (e.g. '1Φ-220V' or '3Φ-380V')."""
    lower = raw.lower().replace(" ", "").replace("-", "").replace("_", "")
    if "3ph" in lower or "3φ" in lower:
        return "3Φ-380V"
    return "1Φ-220V"
