"""Serialize generated workbooks with timestamped source provenance."""
from __future__ import annotations

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl.workbook import Workbook
from openpyxl.writer.excel import ExcelWriter

from app.services.generators.archive_serialization import write_archive_member
from app.services.generators.artifact_render import current_artifact_render


def write_workbook(workbook: Workbook, output: BytesIO) -> None:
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
