"""Real calculated unknown-way register bytes, not synthesized oracle values."""
from hashlib import sha256
import io
from pathlib import Path

import openpyxl
import pytest

from app.services.generators.panel_workbook_registry import read_panel_registry
from scratch.post_test_oracles import _load_schedule_snapshot


@pytest.fixture
def actual_workbook():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_unknown_way_panel_actual_20261029.xlsx").read_bytes()
    assert sha256(body).hexdigest() == "9f6cd7093e9d5e537120e1742dff5f2db8860a6dcaadb96e554280e9b9c1ae6c"
    return body


def test_actual_unknown_way_register_keeps_all_visible_connected_loads(actual_workbook):
    snapshot = _load_schedule_snapshot(actual_workbook)
    expected = {row["Circuit ID"]: row["Connected VA"] for row in snapshot["actual_rows"]}
    assert len(expected) == 19 and expected["C-01"] == 84.71 and expected["C-19"] == 8235.29
    assert snapshot["main_row_ids"] == sorted(expected)
    assert snapshot["main_connected_by_id"] == pytest.approx(expected, abs=.05)


def test_actual_unknown_way_register_phase_totals_are_read_from_visible_cells(actual_workbook):
    snapshot = _load_schedule_snapshot(actual_workbook)
    expected = {phase: 0. for phase in ("A", "B", "C")}
    for row in snapshot["actual_rows"]:
        phases = str(row["Phase"])
        assert phases in {"A", "B", "C", "ABC"}
        for phase in phases:
            expected[phase] += row["Connected VA"] / len(phases)
    assert all(value > 0 for value in expected.values())
    assert snapshot["main_phase_totals"] == pytest.approx(expected, abs=.05)


@pytest.mark.parametrize("value", (1441., "unreadable"))
def test_actual_register_reader_uses_edited_visible_cell_not_cached_index(actual_workbook, value):
    workbook = openpyxl.load_workbook(io.BytesIO(actual_workbook))
    registry = read_panel_registry(workbook)
    records = [(page, record) for page in registry["pages"] for record in page["cells"]
               if record["circuit_id"] == "C-03" and record["field"] == "main_phase_C"]
    (page, record), = records
    sheet = workbook[page["sheet_name"]]
    cell = sheet[record["address"]]
    assert cell.value == 1440.
    cell.value = value
    stream = io.BytesIO()
    workbook.save(stream)
    changed = _load_schedule_snapshot(stream.getvalue())
    if value == "unreadable":
        assert f"CAD_NUMERIC_DISPLAY: {sheet.title}/C-03/main_phase_C" in changed["logical_panel_source_errors"]
    else:
        baseline = _load_schedule_snapshot(actual_workbook)
        assert changed["main_connected_by_id"]["C-03"] == 1441.
        assert changed["main_phase_totals"]["C"] == pytest.approx(baseline["main_phase_totals"]["C"] + 1.)
        assert {key: number for key, number in changed["main_connected_by_id"].items() if key != "C-03"} == {
            key: number for key, number in baseline["main_connected_by_id"].items() if key != "C-03"}
    assert read_panel_registry(workbook) == registry
