"""Serialize generated workbooks with timestamped source provenance."""
from __future__ import annotations

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl.workbook import Workbook
from openpyxl.writer.excel import ExcelWriter

from app.services.generators.archive_serialization import write_archive_member
from app.services.generators.artifact_render import CONSTRUCTION_NOTICE, current_artifact_render
from app.services.generators.document_labels import OPAQUE_ID, equipment_label, material_label, short_ids


def _pipe_references(workbook: Workbook) -> None:
    """Keep the source on the same row when sorting. Both bills use one register per Run."""
    from app.services.generators.pipe_line_sheet import KINDS

    for title, first, column, raw in (("จุดติดตั้งอุปกรณ์ท่อ", 2, "A", "K"), ("จุดอุปกรณ์ท่อ", 4, "I", "J")):
        if title not in workbook.sheetnames:
            continue
        sheet = workbook[title]
        if sheet[f"{raw}{first - 1}"].value is not None:
            continue
        points = [sheet[f"{column}{i}"] for i in range(first, sheet.max_row + 1)]
        marks = {key: f"P-{i:03d}" for i, key in enumerate(sorted({cell.value for cell in points}), 1)}
        sheet.column_dimensions[column].width = 16
        sheet.column_dimensions[raw].hidden = True
        sheet[f"{raw}{first - 1}"] = "รหัสจุดต้นทาง"
        if column == "A":
            sheet.column_dimensions["B"].hidden = True
            sheet.column_dimensions["L"].hidden = True
            sheet["L1"] = "ชนิดต้นทาง"
        for cell in points:
            source = sheet[f"{raw}{cell.row}"]
            source.value = cell.value
            source.data_type = "s"
            cell.value = marks[source.value]
            if column == "A":
                kind = sheet[f"C{cell.row}"]
                sheet[f"L{cell.row}"] = kind.value
                kind.value = KINDS.get(kind.value, kind.value)
        sheet.auto_filter.ref = f"A{first - 1}:{'L' if column == 'A' else raw}{sheet.max_row}"


def _reader_references(workbook: Workbook) -> None:
    """Keep the exact source next to its issued sheet and cell address in hidden metadata."""
    if "metadata" not in workbook.sheetnames:
        return
    metadata = workbook["metadata"]
    if metadata.sheet_state == "visible":
        return

    def label(cell, value: str) -> None:
        if cell.value == value:
            return
        metadata.append([f"source:{cell.parent.title}!{cell.coordinate}", cell.value])
        # Source strings can begin with "=". Neither copy may become an Excel formula.
        metadata.cell(metadata.max_row, 2).data_type = "s"
        cell.value = value
        cell.data_type = "s"

    _pipe_references(workbook)
    for title, column, start in (("งบประมาณทั้งหลัง", "B", 8), ("งบเพิ่มงานโครงสร้าง", "B", 8),
                                 ("ขอบเขตงาน", "F", 5), ("ตรวจขอบเขตงบ", "G", 4)):
        if title in workbook.sheetnames:
            for cell in workbook[title][column][start - 1:]:
                if isinstance(cell.value, str) and cell.data_type == "s":
                    label(cell, material_label(short_ids(cell.value)))
    for title, column in (("P02 คำนวณ", "R"), ("S09 ออกแบบพื้น", "R"), ("S09 ปลอกผนัง", "M")):
        if title in workbook.sheetnames:
            for cell in workbook[title][column][3:]:
                if cell.value == "PRELIMINARY_CALCULATED":
                    label(cell, "คำนวณเบื้องต้น")

    # One opening can appear in both the review and the corresponding floor or wall register.
    openings: dict[str, str] = {}
    walls: dict[str, str] = {}
    for title in ("S09 จุดตรวจช่อง", "S09 ออกแบบพื้น", "S09 ปลอกผนัง"):
        if title not in workbook.sheetnames:
            continue
        sheet = workbook[title]
        for row in sheet.iter_rows(min_row=4, max_col=4):
            code = row[0].value
            if not isinstance(code, str) or "@" not in code:
                continue
            label(row[0], openings.setdefault(code, f"S09-{len(openings) + 1:03d}"))
            if title == "S09 จุดตรวจช่อง" and isinstance(row[3].value, str):
                def wall(match):
                    return walls.setdefault(match[0], f"ผนัง {len(walls) + 1:03d}")

                label(row[3], OPAQUE_ID.sub(wall, row[3].value))
        sheet.column_dimensions["A"].width = 16
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    if "ตรวจแนวผนัง" in workbook.sheetnames:
        workbook["ตรวจแนวผนัง"].column_dimensions["H"].hidden = True

    # These columns contain the raw rate version and primary key, never money or units.
    for title in ("งบประมาณทั้งหลัง", "งบเพิ่มงานโครงสร้าง"):
        if title in workbook.sheetnames:
            sheet = workbook[title]
            sheet.column_dimensions["L"].hidden = True
            sheet.column_dimensions["M"].hidden = True
            label(sheet["A5"], short_ids(sheet["A5"].value))
    if "ตรวจขอบเขตงบ" in workbook.sheetnames:
        sheet = workbook["ตรวจขอบเขตงบ"]
        label(sheet["A2"], short_ids(sheet["A2"].value))
        for row in sheet.iter_rows(min_row=4, max_col=7):
            if isinstance(row[0].value, str):
                label(row[0], f"QTY-{row[0].row - 3:03d}")
        sheet.column_dimensions["A"].width = 18
    for title in ("ระยะต่อสุขภัณฑ์", "ศึกษาน้ำร้อน"):
        if title in workbook.sheetnames:
            cell = workbook[title]["A2"]
            if isinstance(cell.value, str):
                label(cell, short_ids(cell.value))
    if "ระบบนอกบ้านรอตรวจ" in workbook.sheetnames:
        for (cell,) in workbook["ระบบนอกบ้านรอตรวจ"].iter_rows(max_col=1):
            if isinstance(cell.value, str) and cell.data_type == "s":
                label(cell, equipment_label(cell.value))


def write_workbook(workbook: Workbook, output: BytesIO) -> None:
    _reader_references(workbook)
    for sheet in workbook.worksheets:
        # The footer prints on every page and leaves the cells that other readers address untouched.
        sheet.oddFooter.center.text = CONSTRUCTION_NOTICE
    render = current_artifact_render.get()
    if render is None:
        workbook.save(output)
        return
    source_time = render.source_time.replace(tzinfo=None)
    workbook.properties.created = source_time
    workbook.properties.modified = source_time
    intermediate = BytesIO()
    with ZipFile(intermediate, mode="w", compression=ZIP_DEFLATED) as archive:
        ExcelWriter(workbook, archive).write_data()
    with ZipFile(intermediate) as original, ZipFile(output, mode="w", compression=ZIP_DEFLATED) as archive:
        for member in original.infolist():
            write_archive_member(archive, member, original.read(member))
