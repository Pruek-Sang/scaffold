"""Read every BOQ row/formula/cache against persisted inputs, not metadata PASS."""
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
import math
from typing import Any
from xml.etree import ElementTree
import zipfile

import openpyxl


DISCIPLINES = {"BOQ-ARCH": {"architecture"}, "BOQ-ELEC": {"electrical"},
               "BOQ-SAN": {"sanitary"}, "BOQ-CONC": {"civil", "structural"},
               "BOQ-DW": {"door_window"}}


def read_boq_workbook(content: bytes, code: str, items: list[dict[str, Any]],
                      lineage: dict[str, str], *, expect_house_review: bool = False) -> dict[str, Any]:
    book = openpyxl.load_workbook(BytesIO(content), data_only=False)
    cached = openpyxl.load_workbook(BytesIO(content), data_only=True)
    names = [code, "metadata", "แบบ ปร.4", "แบบ ปร.5"]
    if code == "BOQ-ARCH":
        names.append("ปร.5 รวมทั้งบ้าน")
    if expect_house_review:
        assert code == "BOQ-ARCH", "BOQ_REVIEW_SCOPE"
        names.extend(["ขอบเขตงาน", "ที่มาราคา"])
    assert book.sheetnames == names, ("BOQ_SHEET_INVENTORY", names, book.sheetnames)
    assert book.active is not None and book.active.title == "แบบ ปร.4", "BOQ_ACTIVE_SHEET"
    if expect_house_review:
        for title, headings in (
            ("ขอบเขตงาน", ("ลำดับ", "สถานะ", "รายการ", "ปริมาณ", "หน่วย")),
            ("ที่มาราคา", ("ลำดับ", "ประเภท", "รายการ", "ต่อหน่วย", "หน่วย", "พื้นที่", "วันที่บันทึก", "ที่มา")),
        ):
            review = book[title]
            assert review.sheet_state == "visible" and review["A1"].value == f"{title} · ทั้งโครงการ"
            assert tuple(review.cell(4, i).value for i in range(1, len(headings) + 1)) == headings, title
    sheet, values = book[code], cached[code]
    metadata = {row[0]: row[1] for row in book["metadata"].iter_rows(values_only=True) if row[0]}
    assert book["metadata"].sheet_state == "hidden"
    for key, value in lineage.items():
        assert metadata[key] == value, ("BOQ_LINEAGE", key)
    header, = [row[0].row for row in sheet.iter_rows() if row[0].value == "No."]
    assert [sheet.cell(header, column).value for column in range(1, 12)] == [
        "No.", "Item Description", "Discipline", "Section", "Quantity", "Unit",
        "Unit Price (THB)", "Amount (THB)", "Price Status", "Price Source", "Quantity Trace"]
    eligible = [item for item in items if item["discipline"] in DISCIPLINES[code]]
    sections = list(dict.fromkeys(item["section"] for item in eligible))
    expected = [item for section in sections for item in eligible if item["section"] == section]
    section_headings = [row[0].value for row in sheet.iter_rows(min_row=header + 1)
                        if isinstance(row[0].value, str) and row[0].value.startswith("--- ")]
    assert section_headings == [f"--- {section} ---" for section in sections], "BOQ_SECTION_INVENTORY"
    rows = [row[0].row for row in sheet.iter_rows(min_row=header+1)
            if type(row[0].value) is int]
    assert expected and len(rows) == len(expected), "BOQ_ROW_INVENTORY"
    total = Decimal(0)
    formula_cells = set()
    for number, (row, item) in enumerate(zip(rows, expected, strict=True), 1):
        assert sheet.cell(row, 1).value == number
        for column, field in ((2, "description"), (3, "discipline"), (4, "section"), (6, "unit")):
            assert sheet.cell(row, column).value == item[field], ("BOQ_UNIT_OR_SOURCE", code, row, field)
        for column, field in ((5, "quantity"), (7, "unit_price_thb")):
            value = sheet.cell(row, column).value
            assert type(value) in (int, float) and math.isclose(value, item[field], rel_tol=0, abs_tol=1e-9), (
                "BOQ_NUMERIC_SOURCE", code, row, field)
        amount = (Decimal(str(item["quantity"])) * Decimal(str(item["unit_price_thb"]))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP)
        assert amount == Decimal(str(item["total_price_thb"])).quantize(Decimal("0.01")), ("BOQ_PERSISTED_AMOUNT", row)
        cell = sheet.cell(row, 8)
        assert cell.data_type == "f" and cell.value == f"=ROUND(E{row}*G{row},2)", ("BOQ_FORMULA", cell.coordinate)
        value = values.cell(row, 8).value
        assert type(value) in (int, float) and Decimal(str(value)).quantize(Decimal("0.01")) == amount, (
            "BOQ_CACHE", cell.coordinate)
        snapshot = item["price_snapshot"]
        assert sheet.cell(row, 9).value == snapshot["price_source_status"]
        source_url = snapshot.get("source_meta", {}).get("source_url")
        if source_url:
            assert sheet.cell(row, 10).value == source_url, ("BOQ_PRICE_SOURCE", row)
        trace_text = str(sheet.cell(row, 11).value)
        if snapshot.get("trace_scope") == "project_wide":
            trace_source = item.get("quantity_evidence_id") or f"{item['source_table']}:{item['source_id']}"
            assert trace_text == f"ระดับโครงการ | PROJECT-WIDE · {trace_source}", ("BOQ_PROJECT_TRACE", row)
        else:
            for identifier in item.get("quantity_trace", {}):
                assert identifier in trace_text, ("BOQ_QUANTITY_TRACE", row, identifier)
        total += amount
        formula_cells.add(cell.coordinate)
    total_row, = [row[6].row for row in sheet.iter_rows() if row[6].value == "Grand Total (THB / Baht)"]
    total_cell = sheet.cell(total_row, 8)
    assert total_cell.data_type == "f" and total_cell.value == f"=SUM(H{header+1}:H{total_row-1})", "BOQ_TOTAL_FORMULA"
    assert Decimal(str(values.cell(total_row, 8).value)).quantize(Decimal("0.01")) == total, "BOQ_TOTAL_CACHE"
    assert Decimal(str(metadata["boq_truth_independent_total_thb"])).quantize(Decimal("0.01")) == total
    formula_cells.add(total_cell.coordinate)
    assert {cell.coordinate for row in sheet for cell in row if cell.data_type == "f"} == formula_cells, "BOQ_FORMULA_INVENTORY"
    assert book.calculation.calcMode == "auto" and book.calculation.fullCalcOnLoad is True
    assert book.calculation.forceFullCalc is True
    return {"code": code, "rows": len(rows), "total_thb": str(total),
            "data_rows": rows, "total_cell": total_cell.coordinate, "formula_cells": sorted(formula_cells),
            "scope": "FORMULAS_AND_CACHES_NOT_NATIVE_EXCEL_RECALC_OR_PRICE_APPROVAL"}


def corrupt_workbook_cell(content: bytes, coordinate: str, field: str, value: str) -> bytes:
    """Edit a single actual XML cell obligation; leave all other caches intact."""
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    output = BytesIO()
    with zipfile.ZipFile(BytesIO(content)) as archive, zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for info in archive.infolist():
            body = archive.read(info)
            if info.filename == "xl/worksheets/sheet1.xml":
                root = ElementTree.fromstring(body)
                cell, = root.findall(f".//{{{namespace}}}c[@r='{coordinate}']")
                if field == "text":
                    cell.set("t", "inlineStr")
                    for child in list(cell):
                        cell.remove(child)
                    text = ElementTree.SubElement(ElementTree.SubElement(cell, f"{{{namespace}}}is"), f"{{{namespace}}}t")
                    text.text = value
                else:
                    element, = cell.findall(f"{{{namespace}}}{field}")
                    element.text = value
                body = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
            target.writestr(info, body)
    return output.getvalue()
