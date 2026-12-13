"""XLSX presentation adapter for the shared, source-only E-602 paper model."""

from __future__ import annotations

from math import ceil, isfinite
import re
from typing import Any, Mapping, Sequence

from ezdxf.fonts import fonts
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.page import PageMargins
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.utils import get_column_letter

from app.services.generators.electrical_panel_presentation import (
    PanelPresentation, panel_display_text, panel_source_label,
)


MM_TO_POINTS = 72 / 25.4
ARIAL_CAP_RATIO = 0.716
PHYSICAL_ADAPTER_PROFILE = "XLSX-ARIAL-CELLS-COURIER10-A3/4"


def _physical_tracks(spans: list[float], *, quantum: float, encoding: float) -> list[float]:
    """Quantize absolute edges so narrow padding tracks cannot accumulate drift."""
    edge, previous, tracks = 0.0, 0.0, []
    for span in spans:
        if not isfinite(span) or span <= 0:
            raise ValueError("Physical print tracks must be finite and positive")
        edge += span
        encoded_edge = round(edge / quantum) * quantum
        width = encoded_edge - previous
        if width <= 0:
            raise ValueError("Physical print track collapses at the supported print resolution")
        tracks.append(round(width * encoding, 8))
        previous = encoded_edge
    return tracks


def _set_physical_columns(sheet: Worksheet, widths_mm: Sequence[float]) -> None:
    # Excel 16 native PDF calibration: Courier New 10 is the column metric,
    # while every visible cell retains its own explicit Arial font.
    widths = _physical_tracks([mm * MM_TO_POINTS for mm in widths_mm], quantum=0.6, encoding=1 / 6)
    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width


def _set_physical_rows(sheet: Worksheet, heights_points: list[float]) -> None:
    # The same native profile prints serialized row points at 5/6. Correct
    # the physical edges, not the glyph size or the workbook's 100% scale.
    heights = _physical_tracks(heights_points, quantum=0.125, encoding=1.2)
    for row, height in enumerate(heights, 1):
        sheet.row_dimensions[row].height = height


def _numeric_format(display: str) -> tuple[float, str]:
    match = re.fullmatch(r"([-+]?\d+(?:\.(\d+))?)(\s*(?:VA|A|kA|mm|%))?", display)
    if match is None:
        raise ValueError(f"Panel numeric display is not supported: {display!r}")
    fraction, unit = match[2] or "", match[3] or ""
    number_format = "0" + ("." + "0" * len(fraction) if fraction else "")
    # Excel centres numeric advance boxes, not ink. Reserve one trailing space
    # width (not a displayed character); native /4 proof checks actual ink.
    return float(match[1]), number_format + (f'"{unit}"' if unit else "") + "_ "


def format_support_sheet(sheet: Worksheet) -> None:
    """Keep calculation rows readable at actual A3 size; allow vertical pages."""
    profiles = {
        # Reserve 40 mm for Thai load classes within the same 398 mm A3 print width.
        "PER-ROOM-LOAD": ([18, 12, 60, 81, 28, 20, 23, 14, 20, 20, 20, 22, 20, 40]
                          if sheet.max_column == 14 else
                          [18, 12, 40, 61, 28, 20, 23, 14, 20, 20, 20, 22, 20, 20, 20, 40]),
        "DEMAND-CALC": [80, 50, 40, 50, 178],
        "VD-DETAIL": [18, 65, 23, 20, 20, 20, 22, 20, 24, 25, 23, 26, 16, 16, 25, 35],
        "COMPLIANCE": [72, 35, 35, 96, 160],
    }
    widths = profiles[sheet.title]
    if len(widths) != sheet.max_column or sum(widths) > 398:
        raise ValueError("Calculation sheet has no valid physical print profile")
    sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(widths))
    metric = fonts.make_font("Arial.ttf", 12 / MM_TO_POINTS * ARIAL_CAP_RATIO)
    _set_physical_columns(sheet, widths)
    for row in sheet:
        line_count = 1
        for cell in row:
            if cell.value is None:
                continue
            cell.font = Font(name="Arial", size=12, bold=cell.row <= 3 or cell.font.bold, color="111111")
            numeric = isinstance(cell.value, (float, int)) or cell.data_type == "f"
            if numeric and re.fullmatch(r"#,##0(?:\.0+)?", cell.number_format):
                cell.number_format = cell.number_format.replace("#,##0", "0")
            cell.alignment = Alignment(horizontal="center" if numeric or cell.row == 3 else "left",
                                       vertical="center", wrap_text=not numeric, shrink_to_fit=False)
            width = (sum(widths) if cell.row <= 2 else widths[cell.column - 1]) - 3
            # Measure glyphs, including long unbroken profile names. Values stay
            # intact so worksheet formulas and independent oracles see the source.
            text = "999,999,999.99" if cell.data_type == "f" else str(cell.value)
            lines, occupied = 1, 0.0
            for character in text:
                advance = metric.text_width(character)
                if character == "\n" or occupied + advance > width:
                    lines += 1
                    occupied = 0.0
                if character != "\n":
                    occupied += advance
            line_count = max(line_count, lines)
        sheet.row_dimensions[row[0].row].height = max(24, (line_count + 1) * 16)
    _set_physical_rows(sheet, [sheet.row_dimensions[row].height for row in range(1, sheet.max_row + 1)])
    sheet.freeze_panes = "A4"
    sheet.sheet_view.showGridLines = False
    sheet.auto_filter.ref = f"A3:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.scale = 100
    sheet.page_setup.fitToWidth = None
    sheet.page_setup.fitToHeight = None
    sheet.sheet_properties.pageSetUpPr.fitToPage = False
    sheet.page_margins = PageMargins(left=11 / 25.4, right=10.75 / 25.4, top=11 / 25.4,
                                    bottom=11 / 25.4, header=0, footer=0)
    sheet.print_title_rows = "1:3"
    sheet.print_area = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"


def write_panel_workbook(
    workbook: Workbook,
    first_sheet: Worksheet,
    presentation: PanelPresentation,
    model: Mapping[str, Any],
    *,
    spec_version: int,
) -> dict[str, Any]:
    """Render paper cells; business values/formulas remain owned by the frozen model."""
    workbook._fonts[0] = Font(name="Courier New", size=10)
    workbook._named_styles["Normal"].font = Font(name="Courier New", size=10)
    circuits = {circuit["circuit_id"]: circuit for circuit in model["circuits"]}
    pages: list[dict[str, Any]] = []
    for page_index, page in enumerate(presentation.pages):
        sheet = first_sheet if page_index == 0 else workbook.create_sheet(page.sheet_id)
        sheet.title = "LOAD-SCHEDULE" if page_index == 0 else page.sheet_id
        sheet.sheet_view.showGridLines = False
        sheet.sheet_view.zoomScale = 80
        # Use the union of real cell edges, not an arbitrary Excel table/fit-to-page.
        xs = sorted({round(x, 6) for cell in page.cells
                     for x in (cell.x, cell.x + 1, cell.x + cell.width - 1, cell.x + cell.width)})
        ys = sorted({0.0, 207.0, 211.0, 217.0, 223.0, 229.0, 235.0,
                     *(round(286 - y, 6) for cell in page.cells
                       for y in (cell.top, cell.top - 1, cell.top - cell.height + 1, cell.top - cell.height))})
        x_index = {value: index + 1 for index, value in enumerate(xs)}
        y_index = {value: index + 1 for index, value in enumerate(ys)}
        _set_physical_columns(sheet, [right - left for left, right in zip(xs, xs[1:])])
        _set_physical_rows(sheet, [(bottom - top) * MM_TO_POINTS for top, bottom in zip(ys, ys[1:])])
        records: list[dict[str, Any]] = []
        notes: list[str] = []
        edge = Side(style="thin", color="111111")
        for cell in page.cells:
            left, right = x_index[round(cell.x, 6)], x_index[round(cell.x + cell.width, 6)] - 1
            top, bottom = y_index[round(286 - cell.top, 6)], y_index[round(286 - cell.top + cell.height, 6)] - 1
            # One Excel logical cell owns its text and complete border. Separate
            # inset merges caused native printing to drop thin padding-row rails.
            text_left, text_right, text_top, text_bottom = left, right, top, bottom
            sheet.merge_cells(start_row=text_top, end_row=text_bottom, start_column=text_left, end_column=text_right)
            target = sheet.cell(text_top, text_left)
            text = panel_display_text(cell.field, "\n".join(cell.lines))
            target.value = text if text else None
            if text:
                target.data_type = "s"  # Descriptions starting with '=' are literal source text.
            circuit = circuits.get(cell.circuit_id)
            numeric_field = cell.field.removeprefix("main_")
            number, number_format = _numeric_format(cell.lines[0]) if cell.numeric else (None, None)
            if cell.numeric and circuit is not None and numeric_field in {"poles", "breaker_a", "ic_ka", "conduit_size_mm", "load_va"}:
                target.value = circuit[numeric_field]
            elif cell.field in {"connected_load_va", "demand_load_va"}:
                column = "E" if cell.field == "connected_load_va" else "G"
                target.value = f"=SUM('PER-ROOM-LOAD'!{column}4:{column}{len(circuits) + 3})"
            elif cell.numeric:
                target.value = number
            if cell.numeric:
                # Keep source values/formulas typed; use the same compact display
                # precision and literal units as the CAD logical cell.
                target.number_format = number_format
            target.font = Font(name="Arial", size=ceil(cell.text_height * MM_TO_POINTS / ARIAL_CAP_RATIO),
                               bold=cell.major, color="111111")
            target.alignment = Alignment(horizontal=cell.alignment, vertical="center",
                                         wrap_text=not cell.numeric, shrink_to_fit=False)
            # Numeric clearance and text padding are checked on native ink.
            for row in range(top, bottom + 1):
                for col in range(left, right + 1):
                    if cell.major:
                        sheet.cell(row, col).fill = PatternFill(fill_type="solid", fgColor="EEEEEE")
                    sheet.cell(row, col).border = Border(
                        left=edge if col == left else None, right=edge if col == right else None,
                        top=edge if row == top else None, bottom=edge if row == bottom else None,
                    )
            records.append({"address": target.coordinate, "range": f"{target.coordinate}:{get_column_letter(text_right)}{text_bottom}",
                            "field": cell.field, "circuit_id": cell.circuit_id})
        for offset, text in ((211, "NOT FOR CONSTRUCTION - PRELIMINARY / PENDING ENGINEER SIGN-OFF • แบบเบื้องต้น รอวิศวกรยืนยัน ห้ามใช้ก่อสร้าง"),
                             (217, f"ข้อกำหนดรุ่น {spec_version} • ข้อมูลอ้างอิงจากแบบจำลอง"),
                             (223, f"สถานะข้อมูล • {panel_source_label(model['source_status'])} • ดูผลตรวจใน COMPLIANCE"),
                             (229, f"{page.sheet_id} / {page.title} / NTS")):
            row = y_index[float(offset)]
            sheet.merge_cells(start_row=row, end_row=row, start_column=1, end_column=len(xs) - 1)
            target = sheet.cell(row, 1, text)
            notes.append(target.coordinate)
            target.font = Font(name="Arial", size=10, color="111111")
            target.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
        sheet.page_setup.scale = 100
        sheet.sheet_properties.pageSetUpPr.fitToPage = False
        sheet.page_setup.fitToWidth = None
        sheet.page_setup.fitToHeight = None
        sheet.page_margins = PageMargins(left=11 / 25.4, right=10.75 / 25.4, top=11 / 25.4,
                                        bottom=11 / 25.4, header=0, footer=0)
        sheet.print_options.horizontalCentered = False
        sheet.print_area = f"A1:{get_column_letter(len(xs) - 1)}{len(ys) - 1}"
        pages.append({"sheet_id": page.sheet_id, "sheet_name": sheet.title, "kind": page.kind, "cells": records, "notes": notes})
    return {"version": 1, "profile": presentation.profile, "source_model_hash": presentation.source_model_hash,
            "adapter_profile": PHYSICAL_ADAPTER_PROFILE,
            "pages": pages}
