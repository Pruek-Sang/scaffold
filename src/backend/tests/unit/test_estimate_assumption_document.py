from copy import deepcopy

from openpyxl import Workbook

from app.services.generators.estimate_review import _assumption_document, _print_estimate_terms


def test_terms_preserve_full_assumptions_and_old_workbooks():
    book = Workbook()
    sheet = book.active
    sheet.title = "งบประมาณทั้งหลัง"
    sheet["J8"] = "ความยาวจริงรอผลเจาะดิน · Engineering HOLD"
    sheet["J9"] = "รอยืนยันรุ่นให้เข้ากับตู้"
    sheet["H9"] = '=IF(1,123,"รอราคา")'
    book.create_sheet("metadata")["A1"] = "รอยืนยันรุ่นให้เข้ากับตู้"
    old = {"status": "PROVISIONAL", "run": "test", "items": [{"ref": "P-1", "basis": sheet["J8"].value}]}
    review = {"boq_budget": old, "prices": [], "scope": [], "pending": []}
    _print_estimate_terms(book, review)
    assert sheet["J8"].value == old["items"][0]["basis"]
    current = {**old, "pricing_summary": {"assumptions": []}}
    review["boq_budget"] = current
    snapshot = deepcopy(current)
    companion = review["assumption_document"] = _assumption_document(review)
    _print_estimate_terms(book, review)
    assert sheet["J8"].value == "ความยาวจริงต้องอ้างอิงผลเจาะดิน · Engineering HOLD"
    assert sheet["J9"].value == "ตรวจรุ่นให้เข้ากับตู้ก่อนติดตั้ง"
    assert sheet["H9"].value == '=IF(1,123,"รอราคา")'
    assert book["metadata"]["A1"].value == "รอยืนยันรุ่นให้เข้ากับตู้"
    assert len(companion["print_changes"]) == 2
    assert companion["print_changes"][0]["original"] == old["items"][0]["basis"]
    assert current == snapshot == companion["budget"]
    assert current["items"] is not companion["budget"]["items"]
    _print_estimate_terms(book, review)
    assert len(companion["print_changes"]) == 2
