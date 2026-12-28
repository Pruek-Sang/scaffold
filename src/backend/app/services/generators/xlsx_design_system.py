"""Unified Excel (XLSX) Styling & Print Setup Design System.

Applies consistent visual formatting (`11 pt` Sarabun/Segoe UI body, dark-slate
`#1E293B` bold white header, zebra `#F8FAFC` striping, right-aligned `#,##0.00`
numbers, auto-fitted column widths, and print `fitToWidth=1` + repeating headers)
without ever altering a single cell value or Excel formula.
"""

from __future__ import annotations

from typing import Sequence

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

XLSX_FONT_FAMILY = "Sarabun"

_HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
_SUBHEADER_FILL = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
_ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
_THIN_SIDE = Side(style="thin", color="CBD5E1")
_HEADER_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=Side(style="medium", color="0F172A"))
_CELL_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)


def apply_xlsx_design_system(
    ws: Worksheet,
    *,
    header_row: int | None = None,
    title_rows: Sequence[int] = (1,),
    landscape: bool = True,
    min_col_width: float = 10.0,
    max_col_width: float = 46.0,
    preserve_widths: bool = False,
) -> None:
    """Apply unified non-destructive styling, column auto-fit, and print setup to a worksheet."""
    max_row = ws.max_row or 0
    max_col = ws.max_column or 0
    if max_row == 0 or max_col == 0:
        return

    title_set = set(title_rows)

    for r_idx in range(1, max_row + 1):
        for c_idx in range(1, max_col + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            val = cell.value
            if val is None and r_idx > (header_row or 1):
                continue

            if r_idx in title_set:
                cell.font = Font(name=XLSX_FONT_FAMILY, size=14, bold=True, color="0F172A")
            elif header_row is not None and r_idx == header_row:
                cell.font = Font(name=XLSX_FONT_FAMILY, size=11, bold=True, color="FFFFFF")
                cell.fill = _HEADER_FILL
                cell.border = _HEADER_BORDER
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            elif header_row is not None and r_idx > header_row:
                is_bold = bool(cell.font and cell.font.bold)
                cell.font = Font(name=XLSX_FONT_FAMILY, size=11, bold=is_bold, color="0F172A")
                if not is_bold and (r_idx - header_row) % 2 == 0:
                    cell.fill = _ZEBRA_FILL
                elif is_bold:
                    cell.fill = _SUBHEADER_FILL
                cell.border = _CELL_BORDER
                is_numeric = isinstance(val, (int, float)) or (
                    isinstance(val, str) and val.startswith("=")
                )
                cell.alignment = Alignment(
                    horizontal="right" if is_numeric else "left",
                    vertical="center",
                    wrap_text=not is_numeric,
                )
                if is_numeric and (not cell.number_format or cell.number_format == "General"):
                    cell.number_format = "#,##0.00"

    # A merged heading is not a measure of its first column on a fixed-width form.
    for c_idx in range(1, max_col + 1) if not preserve_widths else ():
        best_len = min_col_width
        for r_idx in range(1, min(max_row, 250) + 1):
            val = ws.cell(row=r_idx, column=c_idx).value
            if val is None:
                continue
            s = str(val)
            if s.startswith("="):
                s = "1,234,567.89"
            # Thai glyphs average ~0.95 Latin width; add breathing padding
            est = max((len(line) for line in s.splitlines()), default=0) * 1.12 + 3.0
            if est > best_len:
                best_len = est
        col_letter = get_column_letter(c_idx)
        ws.column_dimensions[col_letter].width = min(max_col_width, max(min_col_width, round(best_len, 1)))

    # Clean print setup: fit all columns onto 1 page width and repeat header row
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE if landscape else ws.ORIENTATION_PORTRAIT
    ws.page_setup.paperSize = ws.page_setup.paperSize or ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    if header_row is not None and header_row >= 1:
        ws.print_title_rows = f"{header_row}:{header_row}"
