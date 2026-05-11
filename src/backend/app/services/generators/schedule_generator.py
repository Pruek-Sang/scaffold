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

        # Header
        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )

        ws.cell(row=1, column=1, value="SCAFFOLD — Engineering Schedule").font = Font(
            name="Sarabun", bold=True, size=14, color="F8D58A"
        )
        ws.cell(row=2, column=1, value=self.document_name()).font = Font(
            name="Sarabun", size=11, color="94A3B8"
        )
        ws.cell(row=3, column=1, value=f"Project: {header['project_name']}").font = BODY_FONT
        ws.cell(row=4, column=1, value=f"Audit: {header['audit_tag']}").font = BODY_FONT_MUTED

        start_row = 6
        # PRELIMINARY stamp when LOD < 300
        if self.is_preliminary(input_data.spec_json):
            prelim_cell = ws.cell(row=start_row, column=1, value="*** PRELIMINARY — ยังไม่ได้รับรองโดยวิศวกร ***")
            prelim_cell.font = Font(name="Sarabun", bold=True, size=14, color="FF6B6B")
            ws.merge_cells(start_row=start_row, start_column=1, end_row=start_row, end_column=8)
            start_row += 1
        if self._type == "LOAD-SCHEDULE":
            self._write_load_schedule(ws, start_row, input_data)
        elif self._type == "FIXTURE-SCHEDULE":
            self._write_fixture_schedule(ws, start_row, input_data)
        elif self._type == "REBAR-SCHEDULE":
            self._write_rebar_schedule(ws, start_row, input_data)

        # Disclaimer
        row = ws.max_row + 2
        ws.cell(row=row, column=1, value=self.get_disclaimer()).font = BODY_FONT_MUTED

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
        """Write electrical load schedule."""
        headers = [
            "Circuit", "Description", "Type", "Power (W)",
            "Current (A)", "Wire (mm²)", "MCB (A)", "Util (%)",
        ]
        row = start_row
        for col_idx, hdr in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col_idx, value=hdr)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center")
            cell.border = THIN_BORDER
        row += 1

        elec_data = input_data.calc_results.get("electrical", {})
        circuits = elec_data.get("circuits", []) if isinstance(elec_data, dict) else []

        for idx, circ in enumerate(circuits, 1):
            vals = [
                idx,
                circ.get("name", ""),
                circ.get("type", ""),
                circ.get("power_w", 0),
                circ.get("current_a", 0),
                circ.get("wire_mm2", ""),
                circ.get("mcb_a", 0),
                circ.get("utilization_pct", 0),
            ]
            for col_idx, val in enumerate(vals, 1):
                cell = ws.cell(row=row, column=col_idx, value=val)
                cell.font = BODY_FONT
                cell.border = THIN_BORDER
                cell.alignment = Alignment(horizontal="right" if col_idx >= 4 else "left")
                if col_idx == 4:
                    cell.number_format = "#,##0"
            row += 1

        # Main breaker row
        row += 1
        main_breaker = elec_data.get("main_breaker_a", 0) if isinstance(elec_data, dict) else 0
        main_current = elec_data.get("main_current_a", 0) if isinstance(elec_data, dict) else 0
        main_vals = ["", "Main Breaker", "", "", main_current, "", main_breaker, ""]
        for col_idx, val in enumerate(main_vals, 1):
            cell = ws.cell(row=row, column=col_idx, value=val)
            cell.font = TOTAL_FONT
        row += 2

        # Column widths
        widths = [8, 24, 16, 12, 12, 12, 10, 10]
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[chr(64 + i)].width = w

    def _write_fixture_schedule(
        self, ws: Any, start_row: int, input_data: GeneratorInput
    ) -> None:
        """Write sanitary fixture schedule."""
        headers = ["No.", "Room", "Fixture", "Quantity", "Unit", "WSFU", "DFU", "Remark"]
        row = start_row
        for col_idx, hdr in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col_idx, value=hdr)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center")
            cell.border = THIN_BORDER
        row += 1

        sanitary_data = input_data.calc_results.get("sanitary", {})
        fixture_list: list[dict[str, Any]] = []
        if isinstance(sanitary_data, dict):
            wsfu_val = sanitary_data.get("wsfu", {})
            if isinstance(wsfu_val, dict):
                for fixture, qty in wsfu_val.items():
                    if fixture != "total_wsfu":
                        fixture_list.append({
                            "fixture": fixture,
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
            vals = [
                idx,
                fx.get("room", "-"),
                fx.get("fixture", ""),
                fx.get("quantity", 1),
                "ea",
                fx.get("wsfu", 0),
                fx.get("dfu", 0),
                "",
            ]
            for col_idx, val in enumerate(vals, 1):
                cell = ws.cell(row=row, column=col_idx, value=val)
                cell.font = BODY_FONT
                cell.border = THIN_BORDER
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
            cell = ws.cell(row=row, column=col_idx, value=hdr)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center")
            cell.border = THIN_BORDER
        row += 1

        civil_data = input_data.calc_results.get("civil", {})
        footing_info: dict[str, Any] = {}
        if isinstance(civil_data, dict):
            footing_info = civil_data.get("footing", {})

        # Estimate rebar from footing area
        footing_area = footing_info.get("required_area_m2", 0) if isinstance(footing_info, dict) else 0
        footing_count = max(1, int(footing_area / 1.5)) if footing_area > 0 else 4

        rebar_items = [
            [1, "Footing Main (RB9)", 9, 1.2, footing_count * 8, footing_count * 8 * 0.5, "SD40", "bottom"],
            [2, "Footing Distribution (RB9)", 9, 1.2, footing_count * 8, footing_count * 8 * 0.5, "SD40", "top"],
            [3, "Column Main (DB12)", 12, 3.0, footing_count * 4, footing_count * 4 * 0.888, "SD40", "vertical"],
            [4, "Column Tie (RB9)", 9, 1.0, footing_count * 12, footing_count * 12 * 0.5, "SD40", "stirrup"],
            [5, "Beam Main (DB12)", 12, 4.0, footing_count * 4, footing_count * 4 * 0.888, "SD40", "longitudinal"],
            [6, "Beam Stirrup (RB9)", 9, 1.5, footing_count * 15, footing_count * 15 * 0.5, "SD40", "stirrup"],
            [7, "Slab Main (RB9)", 9, 6.0, int(footing_area * 3), int(footing_area * 3 * 0.5), "SD40", "bottom"],
            [8, "Slab Distribution (RB6)", 6, 6.0, int(footing_area * 2), int(footing_area * 2 * 0.222), "SD40", "top"],
        ]

        for item in rebar_items:
            for col_idx, val in enumerate(item, 1):
                cell = ws.cell(row=row, column=col_idx, value=val)
                cell.font = BODY_FONT
                cell.border = THIN_BORDER
            row += 1

        # Column widths
        for i, w in enumerate([6, 26, 10, 10, 8, 12, 8, 12], 1):
            ws.column_dimensions[chr(64 + i)].width = w
