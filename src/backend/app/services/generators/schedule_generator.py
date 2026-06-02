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
import logging
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)

logger = logging.getLogger("scaffold.generators.schedule")

# ── Shared styles ──────────────────────────────────────────────────────────
HEADER_FILL = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
HEADER_FONT = Font(name="Sarabun", bold=True, color="F8D58A", size=10)
BODY_FONT = Font(name="Sarabun", size=10, color="EEF2F7")
BODY_FONT_MUTED = Font(name="Sarabun", size=9, color="8B95A3")
TOTAL_FONT = Font(name="Sarabun", bold=True, size=10, color="F8D58A")
SECTION_FILL = PatternFill(start_color="16213E", end_color="16213E", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style="thin", color="2B313C"),
    right=Side(style="thin", color="2B313C"),
    top=Side(style="thin", color="2B313C"),
    bottom=Side(style="thin", color="2B313C"),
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
        ws.sheet_properties.tabColor = "1A1A2E"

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

        # Header

        _write_text_cell(ws, 1, 1, "SCAFFOLD — Engineering Schedule",
                         font=Font(name="Sarabun", bold=True, size=14, color="F8D58A"),
                         fill=HEADER_FILL)
        _write_text_cell(ws, 2, 1, self.document_name(),
                         font=Font(name="Sarabun", size=11, color="94A3B8"))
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


def _normalize_service_type(raw: str) -> str:
    """Normalize service type string to display format (e.g. '1Φ-220V' or '3Φ-380V')."""
    lower = raw.lower().replace(" ", "").replace("-", "").replace("_", "")
    if "3ph" in lower or "3φ" in lower:
        return "3Φ-380V"
    return "1Φ-220V"
