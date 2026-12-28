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


def _current_house_review(book, source, run_id):
    """Check the current BOQ-ARCH sheets in source order against this run's frozen inputs."""
    from app.services.calculators.boq_selection import FLOOR_USES
    from app.services.generators.estimate_review import estimate_review, regional_comparison_rows
    from app.services.generators.estimate_scope import pending_items
    from app.services.generators.floor_finish_codes import floor_code_rows
    from app.services.generators.thai_boq_forms import UUID_TEXT, estimate_room_label
    from app.services.generators.document_labels import material_label

    assert source.spec_json["unbilled_work_version"]
    review = estimate_review(source)
    assert review["run"] == run_id and not review["conflicts"] and not review["unmatched_ids"]
    metadata = {row[0]: row[1] for row in book["metadata"].values if row[0]}
    assert metadata["estimate_run"] == run_id and metadata["estimate_edition"] == review["edition"]
    held = pending_items(source.spec_json, "architecture", source.calc_results["boq"]["items"])
    names = []

    def display_name(row):
        # The review sheets omit UUIDs from the printed label. Metadata retains the run.
        return UUID_TEXT.sub("", row["name"]).strip()

    def check(title, first, columns, expected, *, footer=0):
        names.append(title)
        sheet = book[title]
        assert sheet.sheet_state == "visible", title
        assert sheet.max_row == first - 1 + len(expected) + footer, ("BOQ_REVIEW_ROWS", title)
        for number, row in enumerate(expected, first):
            actual = tuple(sheet.cell(number, col).value for col in columns)
            assert actual == row, ("BOQ_REVIEW_CONTENT", title, number, actual, row)

    floors = floor_code_rows(source.rooms, [*source.boq_items, *held])
    labels = {str(room["id"]): estimate_room_label(room) for room in source.rooms if room.get("id")}
    assert floors and len(floors) == len(labels)
    groups = [code for code in FLOOR_USES if any(row["code"] == code for row in floors)]
    check("รหัสพื้นรายห้อง", 3, (1, 2, 3, 4), [
        (i, labels[row["room_id"]], row["code"] or "–", "–" if row["boq_m2"] is None else row["boq_m2"])
        for i, row in enumerate(floors, 1)
    ], footer=2 + len(groups))
    for index, code in enumerate(groups, len(floors) + 5):
        group = [row for row in floors if row["code"] == code]
        assert tuple(book["รหัสพื้นรายห้อง"].cell(index, col).value for col in (3, 4, 5)) == (
            code, round(sum(row["boq_m2"] or 0 for row in group), 2), len(group))
    if public := review.get("public_comparison"):
        check("อัตรารัฐ 2570", 5, (1, 2, 6), [
            (code, rate["name"], rate["price"]) for code, rate in sorted(public["rates"].items())])
        check("เทียบแถว 2570", 5, (1, 2), [(display_name(row), row["quantity"]) for row in review["pending"]])
    if regional := regional_comparison_rows(review):
        check("ราคากลาง 6 ภาค", 7, (1, 2, 3), [
            (display_name(row), row["regional_reference"]["code"], row["quantity"]) for row in regional
        ], footer=1)
    if budget := review.get("boq_budget"):
        assert budget["run"] == run_id
        if parts := budget.get("pipe_accessories"):
            title = "จุดติดตั้งอุปกรณ์ท่อ"
            assert all(book[title].column_dimensions[col].hidden for col in ("B", "K", "L"))
            check(title, 2, (11, 2, 12), [(part["id"], part["ref"], part["kind"]) for part in parts])
        if resolved := budget.get("scope_resolution"):
            check("ตรวจขอบเขตงบ", 4, (1, 6), [
                (f"QTY-{i:03d}", row["budget_state"]) for i, row in enumerate(resolved, 1)])
            assert book["metadata"].sheet_state == "hidden"
            for index, row in enumerate(resolved, 4):
                assert metadata[f"source:ตรวจขอบเขตงบ!A{index}"] == row["ref"]
        check("งบประมาณทั้งหลัง", 8, (2, 8, 13), [
            (material_label(row["code"]), row["total_price_thb"], row["ref"]) for row in budget["items"]])
        for index, row in enumerate(budget["items"], 8):
            shown = book["งบประมาณทั้งหลัง"][f"B{index}"].value
            assert metadata.get(f"source:งบประมาณทั้งหลัง!B{index}", shown) == row["code"]
        assert book["งบประมาณทั้งหลัง"]["D1"].value == budget["budget_total_thb"]
    scope = [*review["pending"], *review["scope"]]
    if comparisons := [row for row in scope if row.get("comparison")]:
        check("ราคาเปรียบเทียบ", 5, (1, 6), [(display_name(row), row["comparison"]["amount"]) for row in comparisons])
    check("ขอบเขตงาน", 5, (1, 3), [(i, display_name(row)) for i, row in enumerate(scope, 1)])
    check("ที่มาราคา", 5, (3, 4), [(display_name(row), row["rate"]) for row in review["prices"]])
    return names, held


def read_boq_workbook(content: bytes, code: str, items: list[dict[str, Any]],
                      lineage: dict[str, str], *, expect_house_review: bool = False,
                      current_source: Any | None = None) -> dict[str, Any]:
    book = openpyxl.load_workbook(BytesIO(content), data_only=False)
    cached = openpyxl.load_workbook(BytesIO(content), data_only=True)
    names = [code, "metadata", "แบบ ปร.4", "แบบ ปร.5"]
    if code == "BOQ-ARCH":
        names.append("ปร.5 รวมทั้งบ้าน")
    held = []
    if current_source is not None:
        assert code == "BOQ-ARCH" and expect_house_review and items == current_source.boq_items
        extra, held = _current_house_review(book, current_source, lineage["design_run_id"])
        names.extend(extra)
    elif expect_house_review:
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
    pending_only = current_source is not None and not eligible and bool(held)
    eligible.extend(held)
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
        if current_source is not None and item.get("unpriced"):
            assert item in held and item["price_status"] == "UNPRICED"
            assert sheet.cell(row, 5).value == item["quantity"] and sheet.cell(row, 7).value is None
            cell = sheet.cell(row, 8)
            assert cell.data_type == "f" and cell.value == f'=IF(ISNUMBER(G{row}),ROUND(E{row}*G{row},2),"รอราคา")'
            assert values.cell(row, 8).value == "รอราคา" and sheet.cell(row, 9).value == "UNPRICED"
            assert sheet.cell(row, 11).value == item["quantity_evidence_id"]
            formula_cells.add(cell.coordinate)
            continue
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
    if pending_only:
        amounts = f"H{header+1}:H{total_row-1}"
        assert total_cell.data_type == "f" and total_cell.value == f'=IF(COUNT({amounts})=0,"รอราคา",SUM({amounts}))'
        assert values.cell(total_row, 8).value == "รอราคา" and metadata["boq_truth_status"] == "PRICE_PENDING"
    else:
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
