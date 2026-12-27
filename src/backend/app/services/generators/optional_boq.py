"""BOQ with optional costs, kept separate from the signed/exported design package."""
from __future__ import annotations

from io import BytesIO
import re
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.services.calculators.optional_scope import OptionalReview


def optional_workbook(result: OptionalReview, review: dict[str, Any]) -> bytes:
    book = Workbook()
    book.remove(book.active)
    budget = review.get("boq_budget") or {}
    identity = f"Run {result.run_id} · PRELIMINARY / NOT FOR CONSTRUCTION · HOLD"

    def sheet(name: str, headers: list[str], widths: list[int], rows: list[list[Any]]) -> None:
        tab = book.create_sheet(name)
        tab.sheet_view.showGridLines = False
        tab.freeze_panes = "B3"
        tab.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        tab["A1"] = identity
        tab["A1"].font = Font(bold=True, color="9A4117")
        tab.row_dimensions[1].height = 24
        for column, width in enumerate(widths, 1):
            tab.column_dimensions[get_column_letter(column)].width = width
        tab.append(headers)
        for cell in tab[2]:
            cell.fill = PatternFill("solid", fgColor="123E43")
            cell.font = Font(bold=True, color="FFFFFF")
        for index, values in enumerate(rows, 3):
            for col, value in enumerate(values, 1):
                target = tab.cell(index, col)
                if isinstance(value, str):
                    # Preserve names and quote references as data, never Excel formulas.
                    target.value = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]", " ", value)
                    target.data_type = "s"
                else:
                    target.value = value
                    target.number_format = "#,##0.000" if headers[col - 1] == "ปริมาณ" else "#,##0.00"
                target.alignment = Alignment(wrap_text=True, vertical="center")
                if index % 2:
                    target.fill = PatternFill("solid", fgColor="EFF6F5")
            tab.row_dimensions[index].height = 62 if name == "งานเพิ่ม" else 38
        tab.auto_filter.ref = f"A2:{get_column_letter(len(headers))}{2 + len(rows)}"
        tab.sheet_properties.pageSetUpPr.fitToPage = True
        tab.page_setup.orientation = "landscape"
        tab.page_setup.fitToWidth = 1
        tab.page_setup.fitToHeight = 0
        tab.print_title_rows = "1:2"

    sheet("สรุป", ["รายการ", "ค่า / บาท", "ที่มาและข้อจำกัด"], [35, 67, 50], [
        ["โครงการ", str(result.project_id), "แบบจำลองงบประมาณเท่านั้น"],
        ["สเปก", str(result.spec_id), "ไม่เปลี่ยนเอกสารของรุ่นที่บันทึกไว้"],
        ["รุ่น BOQ", result.edition, "ใช้เฉพาะ Run ที่ระบุ"],
        ["สถานะ", result.status, "ไม่รวมยอดที่ยังรอราคาและรอตรวจ"],
        ["ยอดสมุดราคาโครงการ", review["priced_total_thb"], "รวม VAT ตามฐานราคาแต่ละรายการ"],
        ["งานประมาณเดิมก่อน VAT เพิ่ม", budget.get("subtotal_thb"), "รวมบางรายการที่ยังรอราคาโครงการ"],
        ["VAT เพิ่มของงบเดิม", budget.get("vat_thb"), "เว้นรายการที่รวม VAT แล้ว"],
        ["ฐานเปรียบเทียบ", result.base_total_thb, "รวมสมุดราคาและงานประมาณเดิมเพียงครั้งเดียว"],
        ["ส่วนเพิ่มก่อน VAT", result.additional_before_vat_thb, "เฉพาะงานเพิ่มที่มีราคาอ้างอิงและตรวจซ้ำแล้ว"],
        ["VAT ที่เพิ่ม", result.additional_vat_thb, "คำนวณภาษีจากฐานรวมแล้วหักภาษีเดิม"],
        ["รวมเฉพาะยอดที่คำนวณได้", result.combined_total_thb, "ไม่ใช่ยอดชำระหรือราคาเสนอขาย"],
    ])
    sheet("งานเพิ่ม", ["รหัส", "หมวด", "ตัดสินใจ", "สถานะ", "รหัสงาน", "ขอบเขต", "ปริมาณ", "หน่วย",
                     "อัตราก่อน VAT", "แหล่งราคา", "ตรวจซ้ำ", "รวมก่อน VAT", "หมายเหตุ"],
          [15, 24, 15, 20, 26, 36, 13, 12, 17, 33, 13, 19, 34], [
              [row.code, row.label, row.pv_stage or row.decision, row.status, row.refs, row.detail,
               row.quantity, row.unit, row.rate, row.source, row.checked, row.amount_thb, row.reason]
              for row in result.rows
          ])
    scheduled = {r["ref"] for r in budget.get("items", [])}
    base_rows = []
    for block, rows in (("สมุดราคา", review["prices"]), ("ประมาณเดิม", budget.get("items", [])),
                        ("รอราคาโครงการ", review["pending"])):
        for item in rows:
            pending = block == "รอราคาโครงการ"
            base_rows.append([
                block, item["ref"], item["name"], item.get("code"), item.get("quantity"), item.get("unit"),
                item.get("unit_price_thb", item.get("rate")), item.get("total_price_thb", item.get("amount")),
                item.get("vat_basis"), item.get("status"),
                item.get("source") or item.get("supplier") or item.get("reason"),
                "มีในประมาณเดิมแล้ว" if pending and item["ref"] in scheduled else item.get("basis"),
            ])
    sheet("BOQ ของรุ่น", ["กลุ่ม", "รหัสอ้างอิง", "รายการ", "รหัส", "ปริมาณ", "หน่วย", "อัตรา",
                          "จำนวนเงิน", "ภาษี", "สถานะ", "แหล่งราคา", "หมายเหตุ"],
          [20, 38, 43, 26, 14, 12, 16, 18, 22, 19, 37, 30], base_rows)
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
