"""Fresh real 1P/3P calculations through actual CAD/XLSX panel adapters."""
from __future__ import annotations

import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import pytest
import pytest_asyncio

from app.services.generators.panel_workbook_registry import read_panel_registry
from tests.helpers.report_panel_cad import (
    panel_actual_cell_bounds, probe_frontend_xlsx_reader, recompute_panel_input, render_actual_panel, verify_panel_values,
)
from tests.helpers.report_rcp_cad import data


@pytest_asyncio.fixture
async def real_panel(phase_count: int, tmp_path: Path):
    source = await recompute_panel_input(phase_count)
    document, book, model = await render_actual_panel(source, tmp_path)
    return source, document, book, model


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("audit", ["all_values", "cell_bounds"])
async def test_report_actual_panel_source_and_visible_cells(real_panel, tmp_path: Path, phase_count: int, audit: str):
    source, document, book, model = real_panel
    assert model["phase_count"] == phase_count
    if audit == "all_values":
        result = verify_panel_values(document, book, model, source.calc_results["electrical"])
        (tmp_path / "values-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    else:
        measurements = panel_actual_cell_bounds(document)
        (tmp_path / "bounds-readback.json").write_text(json.dumps(measurements, indent=2), encoding="utf-8")
        errors = [row for row in measurements if not row["fits"] or row["text_height_paper_mm"] < 2.5]
        assert errors == [], f"R16-E602-2: actual panel MTEXT bounds leave logical cells or text is too small: {errors}"


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_actual_panel_workbook_is_readable_by_installed_frontend_consumer(real_panel, tmp_path: Path):
    result = probe_frontend_xlsx_reader(tmp_path / "LOAD-SCHEDULE.xlsx")
    (tmp_path / "consumer-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    assert result["exit_code"] == 0, f"R16-E602/R16-X-1: actual installed XLSX consumer rejects generated workbook: {result}"


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_actual_panel_empty_headers_have_valid_ooxml(real_panel, tmp_path: Path):
    namespace = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    invalid = []
    inspected = []
    with zipfile.ZipFile(tmp_path / "LOAD-SCHEDULE.xlsx") as archive:
        for name in archive.namelist():
            if not name.startswith("xl/worksheets/sheet") or not name.endswith(".xml"):
                continue
            inspected.append(name)
            sheet = ET.fromstring(archive.read(name))
            for cell in sheet.findall(".//s:c[@t='inlineStr']", namespace):
                if not cell.findall(".//s:t", namespace):
                    invalid.append({"worksheet": name, "cell": cell.attrib["r"]})
    _, _, workbook, _ = real_panel
    assert len(inspected) == len(workbook.worksheets)
    assert invalid == [], f"DP1_XLSX_EMPTY_INLINE_STRING: {invalid}"


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [3])
@pytest.mark.parametrize("corruption", ["missing_circuit", "wrong_phase", "off_center", "wrong_total", "wrong_protection"])
async def test_panel_cad_reader_rejects_corrupted_real_output(real_panel, corruption: str):
    source, document, book, model = real_panel
    verify_panel_values(document, book, model, source.calc_results["electrical"])
    field = {"missing_circuit": "main_circuit_id", "wrong_phase": "main_phase_A",
             "off_center": "main_phase_A", "wrong_total": "connected_load_va",
             "wrong_protection": "main_breaker_type"}[corruption]
    entity = next(
        row for row in document.modelspace().query("MTEXT")
        if data(row).get("schedule_field") == field
        and (corruption != "wrong_protection" or row.plain_text().startswith("RCBO"))
    )
    if corruption == "missing_circuit":
        document.modelspace().delete_entity(entity)
    elif corruption == "off_center":
        entity.translate(200, 0, 0)
    elif corruption == "wrong_protection":
        entity.text = "MCB"
    else:
        entity.text = "999999"
    with pytest.raises(AssertionError, match="R16-PANEL_CAD_VISIBLE"):
        verify_panel_values(document, book, model, source.calc_results["electrical"])


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [3])
@pytest.mark.parametrize("corruption", ["missing_circuit", "wrong_phase"])
async def test_panel_workbook_reader_rejects_corrupted_real_output(real_panel, corruption: str):
    source, document, book, model = real_panel
    verify_panel_values(document, book, model, source.calc_results["electrical"])
    field = "main_circuit_id" if corruption == "missing_circuit" else "main_phase_A"
    records = [(book[page["sheet_name"]], cell) for page in read_panel_registry(book)["pages"]
               for cell in page["cells"] if cell["field"] == field]
    assert records
    sheet, record = records[0]
    sheet[record["address"]].value = None if corruption == "missing_circuit" else 999999
    with pytest.raises(AssertionError, match="R16-PANEL_XLSX_VISIBLE"):
        verify_panel_values(document, book, model, source.calc_results["electrical"])
