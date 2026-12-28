"""Serialize generated workbooks with timestamped source provenance."""
from __future__ import annotations

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl.workbook import Workbook
from openpyxl.writer.excel import ExcelWriter

from app.services.generators.archive_serialization import write_archive_member
from app.services.generators.artifact_render import current_artifact_render
from app.services.generators.document_labels import OPAQUE_ID, short_ids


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
            if isinstance(row[6].value, str) and OPAQUE_ID.search(row[6].value):
                label(row[6], short_ids(row[6].value))
        sheet.column_dimensions["A"].width = 18
    for title in ("ระยะต่อสุขภัณฑ์", "ศึกษาน้ำร้อน"):
        if title in workbook.sheetnames:
            cell = workbook[title]["A2"]
            if isinstance(cell.value, str):
                label(cell, short_ids(cell.value))
    if "ระบบนอกบ้านรอตรวจ" in workbook.sheetnames:
        for (cell,) in workbook["ระบบนอกบ้านรอตรวจ"].iter_rows(max_col=1):
            if isinstance(cell.value, str) and OPAQUE_ID.search(cell.value):
                label(cell, short_ids(cell.value))


def write_workbook(workbook: Workbook, output: BytesIO) -> None:
    _reader_references(workbook)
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
