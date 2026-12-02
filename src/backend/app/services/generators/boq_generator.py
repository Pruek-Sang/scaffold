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
  - Solar/EV rows appear only when persisted by the authoritative calculator

อ้างอิง: วสท. มาตรฐานประมาณราคา, มอก. ระบบงานประมาณราคา
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import zipfile
from typing import Any
from xml.etree import ElementTree

from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.core.money import line_total_thb, sum_thb
from app.services.calculators.structural_document import concrete_component_takeoff
from app.services.calculators.wall_surface_takeoff import wall_surface_takeoff
from app.services.generators.architectural_finish_takeoff import architectural_finish_takeoff
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
    required_generator_lineage,
)

logger = logging.getLogger("scaffold.generators.boq")

# ── Colour scheme (high-contrast print/Excel readable theme for BIM docs) ──
HEADER_FILL = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
HEADER_FONT = Font(name="Sarabun", bold=True, color="F8D58A", size=11)
SECTION_FILL = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
SECTION_FONT = Font(name="Sarabun", bold=True, color="0F172A", size=10)
BODY_FONT = Font(name="Sarabun", size=10, color="111827")
BODY_FONT_MUTED = Font(name="Sarabun", size=10, color="4B5563")
ALT_ROW_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
TOTAL_FONT = Font(name="Sarabun", bold=True, size=11, color="F8D58A")
TOTAL_FILL = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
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
        "disciplines": ["civil", "structural"],
    },
    "BOQ-DW": {
        "name": "BOQ ประตู-หน้าต่าง (Door/Window)",
        "disciplines": ["door_window"],
    },
}


_ALLOWED_PRICE_STATUSES = {"VERIFIED", "PROVISIONAL"}
_PROVISIONAL_SOURCE_FIELDS = {
    "supplier",
    "source_url",
    "captured_date",
    "region",
    "vat_basis",
}


def _trace_text(value: Any) -> str:
    if not isinstance(value, dict):
        return str(value or "")
    parts: list[str] = []
    for key, raw_value in sorted(value.items(), key=lambda pair: str(pair[0])):
        try:
            rendered = f"{float(raw_value):.2f}"
        except (TypeError, ValueError):
            rendered = str(raw_value)
        parts.append(f"{key}: {rendered}")
    return "; ".join(parts)


def _with_cached_formula_results(
    workbook_body: bytes,
    *,
    sheet_name: str,
    values_by_cell: dict[str, float],
) -> bytes:
    """Embed formula caches while keeping the formulas as workbook truth."""
    workbook_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    relationship_ns = (
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    )
    package_relationship_ns = (
        "http://schemas.openxmlformats.org/package/2006/relationships"
    )

    with zipfile.ZipFile(io.BytesIO(workbook_body), "r") as archive:
        workbook_root = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        target_sheet = next(
            (
                sheet
                for sheet in workbook_root.findall(f".//{{{workbook_ns}}}sheet")
                if sheet.get("name") == sheet_name
            ),
            None,
        )
        if target_sheet is None:
            raise ValueError(f"Workbook sheet {sheet_name} is missing")
        relationship_id = target_sheet.get(f"{{{relationship_ns}}}id")
        relationships_root = ElementTree.fromstring(
            archive.read("xl/_rels/workbook.xml.rels")
        )
        relationship = next(
            (
                item
                for item in relationships_root.findall(
                    f".//{{{package_relationship_ns}}}Relationship"
                )
                if item.get("Id") == relationship_id
            ),
            None,
        )
        if relationship is None:
            raise ValueError(f"Workbook relationship for {sheet_name} is missing")
        raw_target = str(relationship.get("Target") or "")
        worksheet_path = (
            raw_target.lstrip("/")
            if raw_target.startswith("/xl/")
            else f"xl/{raw_target.lstrip('/')}"
        )
        worksheet_root = ElementTree.fromstring(archive.read(worksheet_path))
        cells = {
            str(cell.get("r")): cell
            for cell in worksheet_root.findall(f".//{{{workbook_ns}}}c")
        }
        for cell_ref, result in values_by_cell.items():
            cell = cells.get(cell_ref)
            if cell is None or cell.find(f"{{{workbook_ns}}}f") is None:
                raise ValueError(f"Formula cell {sheet_name}!{cell_ref} is missing")
            value_element = cell.find(f"{{{workbook_ns}}}v")
            if value_element is None:
                value_element = ElementTree.SubElement(cell, f"{{{workbook_ns}}}v")
            value_element.text = format(float(result), ".15g")
        worksheet_body = ElementTree.tostring(
            worksheet_root,
            encoding="utf-8",
            xml_declaration=True,
        )

        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as rebuilt:
            for info in archive.infolist():
                body = (
                    worksheet_body
                    if info.filename == worksheet_path
                    else archive.read(info.filename)
                )
                rebuilt.writestr(info, body)
    return output.getvalue()


def _validated_boq_rows(
    doc_code: str,
    all_items: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str, float]:
    """Validate persisted BOQ truth before any workbook cells are written."""
    allowed = set(BOQ_TYPES[doc_code]["disciplines"])
    for item in all_items:
        system = str(item.get("system") or "").lower()
        discipline = str(item.get("discipline") or "").lower()
        if (
            system.startswith("solar") or system == "ev"
        ) and discipline != "electrical":
            raise ValueError("Solar/EV BOQ rows must belong to electrical discipline")

    selected = [
        dict(item)
        for item in all_items
        if str(item.get("discipline") or "").lower() in allowed
    ]
    if not selected:
        raise ValueError(
            f"{doc_code} has no persisted rows for its discipline allowlist"
        )

    normalized: list[dict[str, Any]] = []
    independent_total = 0.0
    for index, item in enumerate(selected, start=1):
        label = str(item.get("description") or item.get("item") or f"row {index}")
        discipline = str(item.get("discipline") or "").lower()
        raw_quantity = item.get("quantity")
        if raw_quantity is None:
            raise ValueError(f"{label} has invalid quantity")
        try:
            quantity = float(raw_quantity)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} has invalid quantity") from exc
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError(f"{label} quantity must be finite and greater than zero")
        unit = str(item.get("unit") or "").strip()
        if not unit:
            raise ValueError(f"{label} has no quantity unit")

        source_table = str(item.get("source_table") or "").strip()
        source_id = str(item.get("source_id") or "").strip()
        evidence_id = str(item.get("quantity_evidence_id") or "").strip()
        trace = item.get("quantity_trace")
        if not evidence_id and not (source_table and source_id) and not trace:
            raise ValueError(f"{label} has no quantity evidence")

        snapshot = item.get("price_snapshot")
        if not isinstance(snapshot, dict) or not snapshot:
            raise ValueError(f"{label} has no price snapshot")
        status = str(snapshot.get("price_source_status") or "").upper()
        if status not in _ALLOWED_PRICE_STATUSES:
            raise ValueError(
                f"{label} price status {status or 'MISSING'} is not acceptable"
            )
        raw_unit_price = item.get("unit_price_thb")
        if raw_unit_price is None:
            raise ValueError(f"{label} has invalid unit price")
        try:
            unit_price = float(raw_unit_price)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} has invalid unit price") from exc
        if not math.isfinite(unit_price) or unit_price <= 0:
            raise ValueError(f"{label} unit price must be greater than zero")
        snapshot_price = snapshot.get("unit_price")
        if (
            snapshot_price is not None
            and abs(float(snapshot_price) - unit_price) > 0.005
        ):
            raise ValueError(f"{label} price snapshot does not match the BOQ row")

        source_meta = snapshot.get("source_meta")
        if not isinstance(source_meta, dict):
            source_meta = {}
        else:
            source_meta = dict(source_meta)
        if status == "PROVISIONAL":
            missing = sorted(
                field
                for field in _PROVISIONAL_SOURCE_FIELDS
                if not source_meta.get(field)
            )
            if missing:
                raise ValueError(
                    f"{label} provisional price source is missing {', '.join(missing)}"
                )
            source_status = str(source_meta.get("status") or status).upper()
            if source_status != status:
                raise ValueError(
                    f"{label} provisional source status does not match its snapshot"
                )
            # The immutable snapshot status is authoritative.  Mirror it into
            # source_meta so legacy persisted rows and every rendered artifact
            # expose one complete provenance shape without inventing a status.
            source_meta["status"] = status
            snapshot = {**snapshot, "source_meta": source_meta}

        amount = line_total_thb(quantity, unit_price)
        raw_declared_amount = item.get("total_price_thb")
        if raw_declared_amount is None:
            raise ValueError(f"{label} has invalid Amount")
        try:
            declared_amount = float(raw_declared_amount)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} has invalid Amount") from exc
        if not math.isfinite(declared_amount) or abs(declared_amount - amount) > 0.01:
            raise ValueError(f"{label} Amount does not equal Quantity x Unit Price")

        normalized.append(
            {
                **item,
                "price_snapshot": snapshot,
                "description": label,
                "discipline": discipline,
                "section": str(item.get("section") or "general"),
                "quantity": quantity,
                "unit": unit,
                "unit_price_thb": unit_price,
                "total_price_thb": amount,
                "price_source_status": status,
                "price_source": str(
                    source_meta.get("source_url")
                    or source_meta.get("supplier")
                    or snapshot.get("price_book_item_id")
                    or "verified catalog snapshot"
                ),
                "trace_text": _trace_text(
                    trace or evidence_id or f"{source_table}:{source_id}"
                ),
            }
        )
        independent_total = sum_thb((independent_total, amount))

    # One presentation order drives both visible rows and their signed readback.
    by_section: dict[str, list[dict[str, Any]]] = {}
    for item in normalized:
        by_section.setdefault(item["section"], []).append(item)
    normalized = [item for section_items in by_section.values() for item in section_items]

    truth_payload = [
        {
            "discipline": item["discipline"],
            "section": item["section"],
            "description": item["description"],
            "quantity": item["quantity"],
            "unit": item["unit"],
            "unit_price_thb": item["unit_price_thb"],
            "total_price_thb": item["total_price_thb"],
            "price_source_status": item["price_source_status"],
            "quantity_trace": item["trace_text"],
            "quantity_evidence_id": item.get("quantity_evidence_id"),
        }
        for item in normalized
    ]
    # DB row order is not a semantic property of a BOQ. Canonicalize the
    # complete truth rows before hashing so identical design runs keep the
    # same truth hash while the workbook may retain its presentation order.
    canonical_truth_payload = sorted(
        truth_payload,
        key=lambda row: json.dumps(
            row,
            sort_keys=True,
            separators=(",", ":"),
        ),
    )
    truth_hash = hashlib.sha256(
        json.dumps(
            canonical_truth_payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return normalized, truth_payload, truth_hash, independent_total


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
        filtered_items, truth_payload, truth_hash, independent_total = (
            _validated_boq_rows(
                self._doc_code,
                input_data.boq_items,
            )
        )
        wb = Workbook()
        wb.calculation.fullCalcOnLoad = True
        wb.calculation.forceFullCalc = True
        wb.calculation.calcMode = "auto"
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
        _write_text_cell(ws_meta, 10, 1, "boq_truth_status")
        _write_text_cell(ws_meta, 10, 2, "PASS")
        _write_text_cell(ws_meta, 11, 1, "boq_truth_hash")
        _write_text_cell(ws_meta, 11, 2, truth_hash)
        _write_text_cell(ws_meta, 12, 1, "boq_truth_independent_total_thb")
        _write_numeric_cell(ws_meta, 12, 2, independent_total)
        _write_text_cell(ws_meta, 13, 1, "boq_truth_payload_json")
        _write_text_cell(
            ws_meta,
            13,
            2,
            json.dumps(truth_payload, sort_keys=True, separators=(",", ":")),
        )
        _write_text_cell(ws_meta, 14, 1, "boq_truth_schema")
        _write_text_cell(ws_meta, 14, 2, "scaffold.boq.truth.v1")

        # ── Sheet 1: Header ──────────────────────────────────────────────

        _write_text_cell(
            ws,
            1,
            1,
            "SCAFFOLD — Bill of Quantities",
            font=Font(name="Sarabun", bold=True, size=14, color="F8D58A"),
            fill=HEADER_FILL,
        )
        _write_text_cell(
            ws,
            2,
            1,
            self.document_name(),
            font=Font(name="Sarabun", bold=True, size=11, color="1E293B"),
        )
        _write_text_cell(ws, 3, 1, f"Project: {header['project_name']}", font=BODY_FONT)
        _write_text_cell(ws, 4, 1, f"Code: {header['project_code']}", font=BODY_FONT)
        _write_text_cell(
            ws, 5, 1, f"Generated: {header['generated_at']}", font=BODY_FONT
        )
        _write_text_cell(
            ws, 6, 1, f"Audit: {header['audit_tag']}", font=BODY_FONT_MUTED
        )

        # ── Sheet 2: Line items ──────────────────────────────────────────
        start_row = 8
        # PRELIMINARY stamp when LOD < 300 (shifts start_row down by 1)
        if self.is_preliminary(input_data.spec_json):
            _write_text_cell(
                ws,
                start_row,
                1,
                "*** PRELIMINARY — ยังไม่ได้รับรองโดยวิศวกร ***",
                font=Font(name="Sarabun", bold=True, size=14, color="FF6B6B"),
                alignment=Alignment(horizontal="left"),
            )
            ws.merge_cells(
                start_row=start_row, start_column=1, end_row=start_row, end_column=11
            )
            start_row += 1  # Shift headers down

        # Determine if any BOQ item has traceability info — add a "Trace" column
        headers_list = [
            "No.",
            "Item Description",
            "Discipline",
            "Section",
            "Quantity",
            "Unit",
            "Unit Price (THB)",
            "Amount (THB)",
            "Price Status",
            "Price Source",
            "Quantity Trace",
        ]

        for col_idx, hdr in enumerate(headers_list, 1):
            _write_text_cell(
                ws,
                start_row,
                col_idx,
                hdr,
                font=HEADER_FONT,
                fill=HEADER_FILL,
                alignment=Alignment(horizontal="center"),
                border=THIN_BORDER,
            )

        # Write items
        row = start_row + 1
        first_data_row = row
        grand_total = 0.0
        formula_results_by_cell: dict[str, float] = {}
        section_subtotals: dict[str, float] = {}
        current_section = ""

        for idx, item in enumerate(filtered_items, 1):
            desc = item["description"]
            section = item["section"]
            # S2: Ensure minimum quantity of 1 for items that appear in the BOQ.
            # Zero-quantity items in a real BOQ are schema artifacts — no item
            # should appear in a Bill of Quantities with a zero count.
            qty = item["quantity"]
            unit = item["unit"]
            unit_price = item["unit_price_thb"]
            total_price = item["total_price_thb"]
            disc = item["discipline"]

            # Determine column count (9 if trace enabled, else 8)

            # Section break
            if section != current_section:
                current_section = section
                _write_text_cell(
                    ws,
                    row,
                    1,
                    f"--- {section} ---",
                    font=SECTION_FONT,
                    fill=SECTION_FILL,
                )
                for c in range(2, 12):
                    ws.cell(row=row, column=c).fill = SECTION_FILL
                row += 1

            values_list: list[Any] = [
                idx,
                desc,
                disc,
                section,
                qty,
                unit,
                unit_price,
                None,
                item["price_source_status"],
                item["price_source"],
                item["trace_text"],
            ]
            row_fill = ALT_ROW_FILL if idx % 2 == 0 else None
            for col_idx, val in enumerate(values_list, 1):
                if col_idx == 8:
                    formula_cell = ws.cell(row=row, column=8)
                    formula_cell.value = f"=ROUND(E{row}*G{row},2)"
                    formula_results_by_cell[f"H{row}"] = total_price
                    formula_cell.number_format = "#,##0.00"
                    formula_cell.font = BODY_FONT
                    formula_cell.border = THIN_BORDER
                    formula_cell.alignment = Alignment(horizontal="right")
                    if row_fill is not None:
                        formula_cell.fill = row_fill
                    continue
                # Numeric columns: 1(No.), 5(Quantity), 7(Unit Price), 8(Total)
                # String columns: 2(Description), 3(Discipline), 4(Section), 9(Trace)
                is_numeric_col = col_idx in (1, 5, 7)
                if is_numeric_col and isinstance(val, (int, float)):
                    _write_numeric_cell(
                        ws,
                        row,
                        col_idx,
                        val,
                        number_format="#,##0.00" if col_idx >= 5 else "#,##0",
                        font=BODY_FONT,
                        border=THIN_BORDER,
                        fill=row_fill,
                        alignment=Alignment(
                            horizontal="right" if col_idx >= 5 else "center"
                        ),
                    )
                else:
                    _write_text_cell(
                        ws,
                        row,
                        col_idx,
                        str(val) if val is not None else "",
                        font=BODY_FONT,
                        border=THIN_BORDER,
                        fill=row_fill,
                        alignment=Alignment(
                            horizontal="right" if col_idx >= 5 else "left"
                        ),
                    )

            grand_total = sum_thb((grand_total, total_price))
            section_subtotals[section] = sum_thb(
                (section_subtotals.get(section, 0.0), total_price)
            )
            row += 1

        # Footer: Grand Total
        row += 1
        _write_text_cell(ws, row, 1, "", font=BODY_FONT)
        row += 1
        _write_text_cell(
            ws,
            row,
            7,
            "Grand Total (THB / Baht)",
            font=TOTAL_FONT,
            fill=TOTAL_FILL,
            alignment=Alignment(horizontal="right"),
        )
        # Use Excel SUM formula for the grand total (validator requires formulas)
        total_col_letter = "H"
        last_data_row = row - 1
        formula = f"=SUM({total_col_letter}{first_data_row}:{total_col_letter}{last_data_row})"
        formula_cell = ws.cell(row=row, column=8)
        formula_cell.value = formula
        formula_results_by_cell[f"H{row}"] = grand_total
        formula_cell.number_format = "#,##0.00"
        formula_cell.font = TOTAL_FONT
        formula_cell.fill = TOTAL_FILL

        # Disclaimer & scope disclosure
        concrete_takeoff = (
            concrete_component_takeoff(input_data.calc_results.get("civil") or {}, lineage=lineage)
            if self._doc_code == "BOQ-CONC" else None
        )
        wall_takeoff = (
            wall_surface_takeoff(input_data.spec_json.get("architecture_geometry"), lineage=lineage)
            if self._doc_code == "BOQ-ARCH" else None
        )
        finish_takeoff = architectural_finish_takeoff(input_data) if self._doc_code == "BOQ-ARCH" else None
        row += 2
        _write_text_cell(ws, row, 1, self.get_disclaimer(), font=BODY_FONT_MUTED)
        scope_notes = {
            "BOQ-CONC": (
                "Priced preliminary scope covers calculated floor slabs. Measured concrete components shown "
                "below carry quantities only. Stairs, formwork, reinforcing steel and other beam details "
                "require separate takeoff. See STR-CALC, C4 Foundation Plan and REBAR-SCHEDULE."
            ),
            "BOQ-ARCH": (
                "Scope Disclosure (Partial Preliminary Takeoff): Subtotal covers the rows with a Run price snapshot. "
                "Wall faces and source-bound finish areas below carry quantities only. Masonry assemblies and "
                "prices need separate evidence (see BOQ-DW, A2, A6, E3 and A7)."
            ),
        }
        if self._doc_code in scope_notes:
            row += 1
            _write_text_cell(ws, row, 1, scope_notes[self._doc_code], font=BODY_FONT_MUTED)

        if self._doc_code == "BOQ-CONC":
            row += 2
            _write_text_cell(ws, row, 2, "Concrete geometry takeoff · unpriced", font=SECTION_FONT)
            row += 1
            if concrete_takeoff and concrete_takeoff["rows"]:
                _write_text_cell(ws, row, 2, "Gross component volumes before joint deductions", font=BODY_FONT_MUTED)
                for component in concrete_takeoff["rows"]:
                    row += 1
                    _write_text_cell(ws, row, 2, component["description"], font=BODY_FONT)
                    _write_numeric_cell(ws, row, 5, component["quantity_m3"], number_format="#,##0.000")
                    _write_text_cell(ws, row, 6, "m3", font=BODY_FONT)
                    _write_text_cell(ws, row, 9, "UNPRICED", font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 11, component["source_table"], font=BODY_FONT_MUTED)
            else:
                _write_text_cell(ws, row, 2, "Source-bound component quantities unavailable", font=BODY_FONT_MUTED)
            if concrete_takeoff:
                for message in concrete_takeoff["missing_sources"]:
                    row += 1
                    _write_text_cell(ws, row, 2, message, font=BODY_FONT_MUTED)
                _write_text_cell(ws_meta, 15, 1, "concrete_geometry_takeoff_manifest_hash")
                _write_text_cell(ws_meta, 15, 2, concrete_takeoff["source_manifest_hash"])
                for index, component in enumerate(concrete_takeoff["rows"], start=16):
                    _write_text_cell(ws_meta, index, 1, "concrete_geometry_takeoff_component")
                    _write_text_cell(ws_meta, index, 2, json.dumps(component, ensure_ascii=False, sort_keys=True))

        if self._doc_code == "BOQ-ARCH":
            row += 2
            _write_text_cell(ws, row, 2, "Wall finish geometry · unpriced", font=SECTION_FONT)
            row += 1
            if not wall_takeoff or not wall_takeoff["rows"]:
                _write_text_cell(ws, row, 2, "Wall face geometry unavailable", font=BODY_FONT_MUTED)
            else:
                _write_text_cell(
                    ws, row, 2, "Nominal source wall faces after modeled openings, before junction and finish deductions.",
                    font=BODY_FONT_MUTED,
                )
                if wall_takeoff["unbound_opening_ids"]:
                    row += 1
                    _write_text_cell(ws, row, 2, "Unbound openings require source review before measuring wall faces.")
                row += 1
                for column, label in (
                    (2, "Room"), (3, "Floor"), (4, "Wall face"), (5, "Net quantity"), (6, "Unit"),
                    (9, "Price status"), (10, "Finish or source finding"), (11, "Source wall ID"),
                ):
                    _write_text_cell(ws, row, column, label, font=SECTION_FONT, fill=SECTION_FILL)
                _write_text_cell(ws_meta, 15, 1, "wall_surface_takeoff_geometry_sha256")
                _write_text_cell(ws_meta, 15, 2, wall_takeoff["source_geometry_sha256"])
                for index, surface in enumerate(wall_takeoff["rows"], start=16):
                    row += 1
                    _write_text_cell(ws, row, 2, surface["room"], font=BODY_FONT)
                    if type(surface["floor_number"]) is int:
                        _write_numeric_cell(ws, row, 3, surface["floor_number"], number_format="0")
                    _write_text_cell(ws, row, 4, surface["face"], font=BODY_FONT)
                    if surface["net_area_m2"] is not None:
                        _write_numeric_cell(ws, row, 5, surface["net_area_m2"], number_format="#,##0.000")
                        _write_text_cell(ws, row, 6, "m2", font=BODY_FONT)
                    _write_text_cell(ws, row, 9, surface["price_status"], font=BODY_FONT_MUTED)
                    finding = "; ".join(surface["findings"]) or surface["finish_code"] or "Finish not specified"
                    _write_text_cell(ws, row, 10, finding, font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 11, surface["wall_id"], font=BODY_FONT_MUTED)
                    _write_text_cell(ws_meta, index, 1, "wall_surface_takeoff_row")
                    _write_text_cell(ws_meta, index, 2, json.dumps(surface, ensure_ascii=False, sort_keys=True))
                for index, separation in enumerate(wall_takeoff["separate_wall_links"], start=16 + len(wall_takeoff["rows"])):
                    _write_text_cell(ws_meta, index, 1, "wall_surface_takeoff_separate_wall_link")
                    _write_text_cell(ws_meta, index, 2, json.dumps(separation, sort_keys=True))

        if wall_takeoff and wall_takeoff["wall_assembly_volumes"]:
            row += 2
            _write_text_cell(ws, row, 2, "Modeled wall assembly volumes · unpriced", font=SECTION_FONT)
            row += 1
            _write_text_cell(ws, row, 2, ("Overlap counted once. Net volume deducts modeled openings. "
                "Separating masonry, finishes and structural inserts requires assembly details."), font=BODY_FONT_MUTED)
            row += 1
            for column, label in (
                (2, "Quantity"), (3, "Floor"), (4, "Gross volume"), (5, "Net volume"),
                (6, "Unit"), (9, "Price status"), (10, "Modeled opening volume"), (11, "Source floor ID"),
            ):
                _write_text_cell(ws, row, column, label, font=SECTION_FONT, fill=SECTION_FILL)
            for assembly in wall_takeoff["wall_assembly_volumes"]:
                row += 1
                _write_text_cell(ws, row, 2, "Modeled wall assembly", font=BODY_FONT)
                if type(assembly["floor_number"]) is int:
                    _write_numeric_cell(ws, row, 3, assembly["floor_number"], number_format="0")
                if assembly["net_volume_m3"] is not None:
                    for column, key in ((4, "gross_volume_m3"), (5, "net_volume_m3"), (10, "opening_volume_m3")):
                        _write_numeric_cell(ws, row, column, assembly[key], number_format="#,##0.000")
                    _write_text_cell(ws, row, 6, "m3", font=BODY_FONT)
                _write_text_cell(ws, row, 9, assembly["price_status"], font=BODY_FONT_MUTED)
                _write_text_cell(ws, row, 11, assembly["floor_id"], font=BODY_FONT_MUTED)
                for finding in assembly["findings"]:
                    row += 1
                    _write_text_cell(ws, row, 2, finding, font=BODY_FONT_MUTED)
                metadata_row = ws_meta.max_row + 1
                _write_text_cell(ws_meta, metadata_row, 1, "wall_assembly_volume_row")
                _write_text_cell(ws_meta, metadata_row, 2, json.dumps(assembly, sort_keys=True))

        if finish_takeoff is not None:
            row += 2
            _write_text_cell(ws, row, 2, "Ceiling and roof finish areas · unpriced", font=SECTION_FONT)
            if finish_takeoff["rows"]:
                row += 1
                for column, label in (
                    (2, "Finish or covering"), (3, "Floor"), (4, "Material"), (5, "Area"), (6, "Unit"),
                    (9, "Price status"), (10, "Measurement basis"), (11, "Finish or roof ID"),
                ):
                    _write_text_cell(ws, row, column, label, font=SECTION_FONT, fill=SECTION_FILL)
            for finish in finish_takeoff["rows"]:
                row += 1
                _write_text_cell(ws, row, 2, f"{finish['kind']} · {finish['label']}", font=BODY_FONT)
                if "floor_number" in finish:
                    _write_numeric_cell(ws, row, 3, finish["floor_number"], number_format="0")
                _write_text_cell(ws, row, 4, finish["material_ref"], font=BODY_FONT)
                _write_numeric_cell(ws, row, 5, finish["area_m2"], number_format="#,##0.000")
                _write_text_cell(ws, row, 6, "m2", font=BODY_FONT)
                _write_text_cell(ws, row, 9, finish["price_status"], font=BODY_FONT_MUTED)
                _write_text_cell(ws, row, 10, finish["basis"], font=BODY_FONT_MUTED)
                _write_text_cell(ws, row, 11, finish["source_id"], font=BODY_FONT_MUTED)
                metadata_row = ws_meta.max_row + 1
                _write_text_cell(ws_meta, metadata_row, 1, "architectural_finish_takeoff_row")
                _write_text_cell(ws_meta, metadata_row, 2, json.dumps(finish, ensure_ascii=False, sort_keys=True))
            for finding in finish_takeoff["findings"]:
                row += 1
                _write_text_cell(ws, row, 2, finding, font=BODY_FONT_MUTED)

        # Column widths
        ws.column_dimensions["A"].width = 6
        ws.column_dimensions["B"].width = 50
        ws.column_dimensions["C"].width = 16
        ws.column_dimensions["D"].width = 18
        ws.column_dimensions["E"].width = 12
        ws.column_dimensions["F"].width = 8
        ws.column_dimensions["G"].width = 16
        ws.column_dimensions["H"].width = 16
        ws.column_dimensions["I"].width = 16
        ws.column_dimensions["J"].width = 45
        ws.column_dimensions["K"].width = 45

        # Write to bytes
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        content = _with_cached_formula_results(
            buf.getvalue(),
            sheet_name=self._doc_code,
            values_by_cell=formula_results_by_cell,
        )

        metadata: dict[str, Any] = {
            **lineage,
            "header": header,
            "item_count": len(filtered_items),
            "grand_total_thb": grand_total,
            "section_subtotals": section_subtotals,
            "boq_truth_status": "PASS",
            "boq_truth_hash": truth_hash,
            "boq_truth_independent_total_thb": independent_total,
            **({"concrete_geometry_takeoff": concrete_takeoff} if concrete_takeoff else {}),
            **({"wall_surface_takeoff": wall_takeoff} if wall_takeoff else {}),
            **({"architectural_finish_takeoff": finish_takeoff} if finish_takeoff else {}),
        }

        return GeneratorResult(
            document_code=self._doc_code,
            document_name=self.document_name(),
            file_format="xlsx",
            content=content,
            file_size_bytes=len(content),
            metadata=metadata,
        )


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
