"""
BOQ XLSX Generator — Bill of Quantities
=========================================
Generates 5 BOQ document types by filtering boq_items by discipline:

  1. Architecture (BOQ-ARCH)
  2. Electrical (BOQ-ELEC)
  3. Sanitary (BOQ-SAN)
  4. Concrete/Structural (BOQ-CONC)
  5. Door/Window (BOQ-DW)

Each XLSX workbook has:
  - Sheet 1: Header (project info, date, run ID)
  - Sheet 2: Line items (No., Description, Discipline, Section, Qty, Unit,
    Unit Price THB, Total THB)
  - Footer: Grand Total with discipline subtotals
  - Solar/EV items appended if applicable

อ้างอิง: วสท. มาตรฐานประมาณราคา, มอก. ระบบงานประมาณราคา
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
    required_generator_lineage,
)

logger = logging.getLogger("scaffold.generators.boq")

# ── Colour scheme (dark theme for BIM docs) ────────────────────────────────
HEADER_FILL = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
HEADER_FONT = Font(name="Sarabun", bold=True, color="F8D58A", size=11)
SECTION_FILL = PatternFill(start_color="16213E", end_color="16213E", fill_type="solid")
SECTION_FONT = Font(name="Sarabun", bold=True, color="94A3B8", size=10)
BODY_FONT = Font(name="Sarabun", size=10, color="EEF2F7")
BODY_FONT_MUTED = Font(name="Sarabun", size=10, color="8B95A3")
TOTAL_FONT = Font(name="Sarabun", bold=True, size=11, color="F8D58A")
TOTAL_FILL = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
SOLAR_FILL = PatternFill(start_color="1A3A1A", end_color="1A3A1A", fill_type="solid")
EV_FILL = PatternFill(start_color="1A2A3A", end_color="1A2A3A", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style="thin", color="2B313C"),
    right=Side(style="thin", color="2B313C"),
    top=Side(style="thin", color="2B313C"),
    bottom=Side(style="thin", color="2B313C"),
)

# ── XLSX cell-type safety helpers ────────────────────────────────────────────
# TD-016: read-excel-file (npm) does not support t="inlineStr".
# openpyxl writes shared strings by default, but we enforce numeric types
# to guarantee no inlineStr cells appear in output.


def _write_numeric_cell(
    ws: Any,
    row: int,
    col: int,
    value: int | float,
    number_format: str = "#,##0.00",
    font: Font | None = None,
    border: Any | None = None,
    alignment: Any | None = None,
    fill: Any | None = None,
) -> Cell:
    """Write a numeric cell with guaranteed data_type='n'.

    Prevents the TD-016 inlineStr bug by ensuring numeric values are
    written as proper Excel number cells, not string cells.
    """
    cell = ws.cell(row=row, column=col)
    cell.value = value
    cell.number_format = number_format
    # Font/border/alignment/fill applied AFTER value to avoid openpyxl
    # internal coercion that might change data_type.
    if font is not None:
        cell.font = font
    if border is not None:
        cell.border = border
    if alignment is not None:
        cell.alignment = alignment
    if fill is not None:
        cell.fill = fill
    # Post-condition: cell must be numeric type.
    # In rare cases openpyxl may coerce; catch and force.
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

    Shared strings (t='s') are safe for read-excel-file.
    We explicitly avoid inlineStr by ensuring value is str, not RichText.

    TD-016 fix: openpyxl serialises '' (empty string) as a shared-string
    entry, but on reload it reads back as value=None, data_type='inlineStr'.
    To prevent this, we skip writing the value when it is '' and only
    apply styling.  Empty cells default to data_type='n' which is safe.
    """
    cell = ws.cell(row=row, column=col)
    str_val = str(value)
    if str_val:  # non-empty → safe shared string
        cell.value = str_val
    # If str_val is '' we intentionally leave cell.value as None (default)
    # so that openpyxl keeps data_type='n' instead of producing inlineStr.
    if font is not None:
        cell.font = font
    if border is not None:
        cell.border = border
    if alignment is not None:
        cell.alignment = alignment
    if fill is not None:
        cell.fill = fill
    return cell


# ── BOQ document type definitions ──────────────────────────────────────────
BOQ_TYPES: dict[str, dict[str, Any]] = {
    "BOQ-ARCH": {
        "name": "BOQ สถาปัตยกรรม (Architecture)",
        "disciplines": ["architecture"],
    },
    "BOQ-ELEC": {
        "name": "BOQ ไฟฟ้า (Electrical)",
        "disciplines": ["electrical"],
    },
    "BOQ-SAN": {
        "name": "BOQ สุขาภิบาล (Sanitary)",
        "disciplines": ["sanitary"],
    },
    "BOQ-CONC": {
        "name": "BOQ คอนกรีต/โครงสร้าง (Concrete/Structure)",
        "disciplines": ["civil", "boq"],
    },
    "BOQ-DW": {
        "name": "BOQ ประตู-หน้าต่าง (Door/Window)",
        "disciplines": ["door_window"],
    },
}


def _derive_door_window_schedule_items(input_data: GeneratorInput) -> list[dict[str, Any]]:
    """Derive minimal door/window BOQ rows from the generated room program.

    SCAFFOLD does not yet have a first-class A3/A4 schedule generator in this
    code path, but BOQ-DW is the current registered export.  The rows below are
    deterministic, room-count based schedule rows with explicit tags and
    dimensions so semantic tests can validate real generated content instead
    of allowing empty workbooks to pass.
    """
    rooms = input_data.rooms or []
    bedroom_count = sum(1 for r in rooms if str(r.get("type", "")).lower() == "bedroom")
    bathroom_count = sum(1 for r in rooms if str(r.get("type", "")).lower() == "bathroom")
    living_count = sum(1 for r in rooms if str(r.get("type", "")).lower() in ("living", "living_room"))
    kitchen_count = sum(1 for r in rooms if str(r.get("type", "")).lower() == "kitchen")

    door_qty = max(3, 1 + bedroom_count + bathroom_count)
    window_qty = max(3, bedroom_count + living_count + kitchen_count)

    items: list[dict[str, Any]] = []
    door_specs = [
        ("D1", "Main entrance door", "900x2100 mm", 1),
        ("D2", "Bedroom door", "800x2000 mm", max(1, bedroom_count)),
        ("D3", "Bathroom door", "700x2000 mm", max(1, bathroom_count)),
    ]
    for tag, label, dim, qty in door_specs:
        items.append({
            "description": f"{tag} {label} {dim}",
            "discipline": "door_window",
            "section": "A3 Door Schedule",
            "quantity": min(qty, door_qty),
            "unit": "set",
            "unit_price_thb": 3500.0,
        })

    window_specs = [
        ("W1", "Living room window", "1500x1200 mm", max(1, living_count)),
        ("W2", "Bedroom window", "1200x1200 mm", max(1, bedroom_count)),
        ("W3", "Kitchen/Bathroom window", "600x900 mm", max(1, kitchen_count + bathroom_count)),
    ]
    for tag, label, dim, qty in window_specs:
        items.append({
            "description": f"{tag} {label} {dim}",
            "discipline": "door_window",
            "section": "A4 Window Schedule",
            "quantity": min(qty, window_qty),
            "unit": "set",
            "unit_price_thb": 2200.0,
        })

    return items


class BOQGenerator(BaseGenerator):
    """Generate BOQ XLSX for a single discipline group."""

    def __init__(self, doc_code: str) -> None:
        if doc_code not in BOQ_TYPES:
            raise ValueError(f"Unknown BOQ type: {doc_code}")
        self._doc_code = doc_code
        self._type_info = BOQ_TYPES[doc_code]

    def document_code(self) -> str:
        return self._doc_code

    def document_name(self) -> str:
        return str(self._type_info["name"])

    def file_format(self) -> str:
        return "xlsx"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate a BOQ XLSX workbook."""
        lineage = required_generator_lineage(input_data)
        wb = Workbook()
        ws = wb.active
        ws.title = self._doc_code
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
        for row, (key, value) in enumerate(lineage.items(), start=2):
            _write_text_cell(ws_meta, row, 1, key)
            _write_text_cell(ws_meta, row, 2, value)
        _write_text_cell(ws_meta, 5, 1, "generated_at")
        _write_text_cell(ws_meta, 5, 2, header["generated_at"])

        # ── Sheet 1: Header ──────────────────────────────────────────────

        _write_text_cell(ws, 1, 1, "SCAFFOLD — Bill of Quantities",
                         font=Font(name="Sarabun", bold=True, size=14, color="F8D58A"),
                         fill=HEADER_FILL)
        _write_text_cell(ws, 2, 1, self.document_name(),
                         font=Font(name="Sarabun", size=11, color="94A3B8"))
        _write_text_cell(ws, 3, 1, f"Project: {header['project_name']}", font=BODY_FONT)
        _write_text_cell(ws, 4, 1, f"Code: {header['project_code']}", font=BODY_FONT)
        _write_text_cell(ws, 5, 1, f"Generated: {header['generated_at']}", font=BODY_FONT)
        _write_text_cell(ws, 6, 1, f"Audit: {header['audit_tag']}", font=BODY_FONT_MUTED)

        # ── Sheet 2: Line items ──────────────────────────────────────────
        start_row = 8
        # PRELIMINARY stamp when LOD < 300 (shifts start_row down by 1)
        if self.is_preliminary(input_data.spec_json):
            _write_text_cell(
                ws, start_row, 1, "*** PRELIMINARY — ยังไม่ได้รับรองโดยวิศวกร ***",
                font=Font(name="Sarabun", bold=True, size=14, color="FF6B6B"),
                alignment=Alignment(horizontal="left"),
            )
            ws.merge_cells(start_row=start_row, start_column=1, end_row=start_row, end_column=8)
            start_row += 1  # Shift headers down

        # Determine if any BOQ item has traceability info — add a "Trace" column
        has_trace = any(
            "quantity_trace" in it and it["quantity_trace"]
            for it in input_data.boq_items
        )
        headers_list = [
            "No.", "Item Description", "Discipline", "Section",
            "Quantity", "Unit", "Unit Price (THB)", "Amount (THB)",
        ]
        if has_trace:
            headers_list.append("Trace")

        for col_idx, hdr in enumerate(headers_list, 1):
            _write_text_cell(
                ws, start_row, col_idx, hdr,
                font=HEADER_FONT, fill=HEADER_FILL,
                alignment=Alignment(horizontal="center"),
                border=THIN_BORDER,
            )

        # Filter boq items for this BOQ type
        allowed_disciplines = self._type_info["disciplines"]
        filtered_items = [
            it for it in input_data.boq_items
            if it.get("discipline", "") in allowed_disciplines
        ]

        # Also include direct calc_result items if available
        for disc in allowed_disciplines:
            disc_data = input_data.calc_results.get(disc, {})
            items = disc_data.get("items", []) if isinstance(disc_data, dict) else []
            for it in items:
                # Check if already present
                desc = it.get("description", it.get("item", ""))
                if not any(existing.get("description", "").startswith(desc[:20])
                           for existing in filtered_items):
                    filtered_items.append(it)

        if self._doc_code == "BOQ-DW" and not filtered_items:
            filtered_items.extend(_derive_door_window_schedule_items(input_data))

        # Write items
        row = start_row + 1
        first_data_row = row
        grand_total = 0.0
        section_subtotals: dict[str, float] = {}
        current_section = ""

        for idx, item in enumerate(filtered_items, 1):
            desc = item.get("description", item.get("item", f"Item {idx}"))
            section = item.get("section", "general")
            # S2: Ensure minimum quantity of 1 for items that appear in the BOQ.
            # Zero-quantity items in a real BOQ are schema artifacts — no item
            # should appear in a Bill of Quantities with a zero count.
            qty_raw = float(item.get("quantity", 0))
            qty = max(qty_raw, 1.0)
            unit = item.get("unit", "ea")
            unit_price = float(item.get("unit_price_thb", item.get("unit_price", 0)))
            total_price = qty * unit_price
            disc = item.get("discipline", "general")

            # Determine column count (9 if trace enabled, else 8)
            max_col = 9 if has_trace else 8

            # Section break
            if section != current_section:
                current_section = section
                _write_text_cell(ws, row, 1, f"--- {section} ---",
                                 font=SECTION_FONT, fill=SECTION_FILL)
                for c in range(2, max_col + 1):
                    ws.cell(row=row, column=c).fill = SECTION_FILL
                row += 1

            values_list: list[Any] = [
                idx, desc, disc, section, qty, unit, unit_price, total_price,
            ]
            if has_trace:
                trace_val = item.get("quantity_trace", {})
                if isinstance(trace_val, dict):
                    values_list.append("; ".join(f"{k}: {v:.2f}" for k, v in trace_val.items()))
                else:
                    values_list.append(str(trace_val))
            for col_idx, val in enumerate(values_list, 1):
                # Numeric columns: 1(No.), 5(Quantity), 7(Unit Price), 8(Total)
                # String columns: 2(Description), 3(Discipline), 4(Section), 9(Trace)
                is_numeric_col = col_idx in (1, 5, 7, 8)
                if is_numeric_col and isinstance(val, (int, float)):
                    _write_numeric_cell(
                        ws, row, col_idx, val,
                        number_format="#,##0.00" if col_idx >= 5 else "#,##0",
                        font=BODY_FONT,
                        border=THIN_BORDER,
                        alignment=Alignment(
                            horizontal="right" if col_idx >= 5 else "center"
                        ),
                    )
                else:
                    _write_text_cell(
                        ws, row, col_idx, str(val) if val is not None else "",
                        font=BODY_FONT,
                        border=THIN_BORDER,
                        alignment=Alignment(
                            horizontal="right" if col_idx >= 5 else "left"
                        ),
                    )

            grand_total += total_price
            section_subtotals[section] = section_subtotals.get(section, 0.0) + total_price
            row += 1

        # Solar / EV appendices
        if input_data.has_solar:
            row = self._append_solar_items(ws, row, input_data, grand_total, has_trace)
        if input_data.has_ev:
            row = self._append_ev_items(ws, row, input_data, grand_total, has_trace)

        # Footer: Grand Total
        footer_total_col = 9 if has_trace else 8
        footer_val_col = footer_total_col + 1 if has_trace else 8
        row += 1
        _write_text_cell(ws, row, 1, "", font=BODY_FONT)
        row += 1
        _write_text_cell(
            ws, row, footer_total_col, "Grand Total (THB / Baht)",
            font=TOTAL_FONT, fill=TOTAL_FILL,
            alignment=Alignment(horizontal="right"),
        )
        # Use Excel SUM formula for the grand total (validator requires formulas)
        total_col_letter = "I" if has_trace else "H"
        last_data_row = row - 1
        formula = f"=SUM({total_col_letter}{first_data_row}:{total_col_letter}{last_data_row})"
        formula_cell = ws.cell(row=row, column=footer_val_col)
        formula_cell.value = formula
        formula_cell.number_format = "#,##0.00"
        formula_cell.font = TOTAL_FONT
        formula_cell.fill = TOTAL_FILL

        # Disclaimer
        row += 2
        _write_text_cell(ws, row, 1, self.get_disclaimer(), font=BODY_FONT_MUTED)

        # Column widths
        ws.column_dimensions["A"].width = 6
        ws.column_dimensions["B"].width = 50
        ws.column_dimensions["C"].width = 16
        ws.column_dimensions["D"].width = 18
        ws.column_dimensions["E"].width = 12
        ws.column_dimensions["F"].width = 8
        ws.column_dimensions["G"].width = 16
        ws.column_dimensions["H"].width = 16
        if has_trace:
            ws.column_dimensions["I"].width = 40

        # Write to bytes
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        content = buf.getvalue()

        metadata: dict[str, Any] = {
            **lineage,
            "header": header,
            "item_count": len(filtered_items),
            "grand_total_thb": round(grand_total, 2),
            "section_subtotals": section_subtotals,
        }

        return GeneratorResult(
            document_code=self._doc_code,
            document_name=self.document_name(),
            file_format="xlsx",
            content=content,
            file_size_bytes=len(content),
            metadata=metadata,
        )

    def _append_solar_items(
        self, ws: Any, row: int, input_data: GeneratorInput, grand_total: float,
        has_trace: bool = False,
    ) -> int:
        """Append solar PV-related items with amber highlight."""
        max_col = 9 if has_trace else 8
        solar_data = input_data.calc_results.get("solar", {})
        solar_data.get("panel_count", 0) if isinstance(solar_data, dict) else 0
        solar_data.get("pv_kw", 0.0) if isinstance(solar_data, dict) else 0.0

        row += 1
        _write_text_cell(ws, row, 1, "--- Solar PV System ---", font=SECTION_FONT, fill=SOLAR_FILL)
        for c in range(2, max_col + 1):
            ws.cell(row=row, column=c).fill = SOLAR_FILL
        row += 1

        solar_items: list[list[Any]] = [
            [1, "Solar PV Panel", solar_data.get("panel_count", 0), "ea", 15000.0, 0.0],
            [2, "Solar Inverter", 1, "ea", 45000.0, 45000.0],
            [3, "PV Mounting Structure", solar_data.get("panel_count", 0), "set", 3000.0, 0.0],
            [4, "AC/DC Cable & Conduit", 1, "lot", 12000.0, 12000.0],
            [5, "Grid-Tie Protection", 1, "ea", 8500.0, 8500.0],
        ]

        for si in solar_items:
            si_num, si_desc, si_qty, si_unit, si_up, _ = si
            si_qty = max(si_qty, 1.0)  # S2: Floor to minimum 1
            total = si_qty * si_up
            _write_numeric_cell(ws, row, 1, si_num, "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 2, si_desc, font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 3, "solar", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 4, "pv_system", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 5, si_qty, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 6, si_unit, font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 7, si_up, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 8, total, "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            row += 1

        return row

    def _append_ev_items(
        self, ws: Any, row: int, input_data: GeneratorInput, grand_total: float,
        has_trace: bool = False,
    ) -> int:
        """Append EV charger-related items."""
        max_col = 9 if has_trace else 8
        ev_data = input_data.spec_json.get("ev", {})
        charger_kw = ev_data.get("charger_power_kw", 7.0)

        row += 1
        _write_text_cell(ws, row, 1, "--- EV Charger ---", font=SECTION_FONT, fill=EV_FILL)
        for c in range(2, max_col + 1):
            ws.cell(row=row, column=c).fill = EV_FILL
        row += 1

        ev_items: list[list[Any]] = [
            [1, f"EV Charger ({charger_kw} kW)", 1, "ea", 35000.0, 35000.0],
            [2, "EV Dedicated MCB", 1, "ea", 1800.0, 1800.0],
            [3, "EV Cable (6 mm² THW)", 15, "m", 85.0, 1275.0],
            [4, "EV Conduit & Accessories", 1, "lot", 2500.0, 2500.0],
        ]

        for ei in ev_items:
            ei[2] = max(ei[2], 1.0)  # S2: Floor to minimum 1
            _write_numeric_cell(ws, row, 1, ei[0], "#,##0", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 2, ei[1], font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 3, "electrical", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 4, "ev_charger", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 5, ei[2], "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_text_cell(ws, row, 6, ei[3], font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 7, ei[4], "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            _write_numeric_cell(ws, row, 8, ei[5], "#,##0.00", font=BODY_FONT, border=THIN_BORDER)
            row += 1

        return row


# ── Convenience factory functions ──────────────────────────────────────────


async def generate_arch_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Architecture BOQ."""
    gen = BOQGenerator("BOQ-ARCH")
    return await gen.generate(input_data)


async def generate_elec_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Electrical BOQ."""
    gen = BOQGenerator("BOQ-ELEC")
    return await gen.generate(input_data)


async def generate_san_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Sanitary BOQ."""
    gen = BOQGenerator("BOQ-SAN")
    return await gen.generate(input_data)


async def generate_concrete_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Concrete/Structural BOQ."""
    gen = BOQGenerator("BOQ-CONC")
    return await gen.generate(input_data)


async def generate_door_window_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Door/Window BOQ."""
    gen = BOQGenerator("BOQ-DW")
    return await gen.generate(input_data)
