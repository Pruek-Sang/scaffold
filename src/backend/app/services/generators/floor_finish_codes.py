"""One floor code per use of a room, shared by the floor plan and BOQ-ARCH.

A code groups the rooms whose floor must meet the same demands. It never names a material:
the owner still has to choose one for each code.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from openpyxl.styles import Alignment, Font

FLOOR_USES = {
    "FL1": ("แห้ง", "ห้องแห้งในบ้าน", "วัสดุและบัวเชิงผนัง"),
    "FL2": ("ใช้น้ำ", "ห้องที่ใช้น้ำ", "วัสดุ ค่ากันลื่น ระดับลดพื้น และกันซึม"),
    "FL3": ("รถ", "ที่จอดรถ", "ผิวรับล้อรถ ค่ากันลื่น และความลาด"),
    "FL4": ("โล่ง", "ระเบียงและเฉลียง", "วัสดุ ค่ากันลื่น ความลาด และกันซึม"),
}
_SPECIAL = {
    **dict.fromkeys(("bathroom", "toilet", "shower", "powder_room", "kitchen", "laundry", "utility", "utility_room"), "FL2"),
    **dict.fromkeys(("parking", "garage", "carport"), "FL3"),
    **dict.fromkeys(("terrace", "balcony", "porch", "veranda"), "FL4"),
}
SHEET = "รหัสพื้นรายห้อง"


def floor_code(room_type: Any) -> str | None:
    """None when the room does not say what it is used for."""
    kind = str(room_type or "").strip().lower()
    return _SPECIAL.get(kind, "FL1") if kind else None


def floor_code_note(room_types: Iterable[Any]) -> str | None:
    """Explain the codes used on one plan."""
    codes = sorted({code for kind in room_types if (code := floor_code(kind))})
    if not codes:
        return None
    return "พื้น " + " ".join(f"{code} {FLOOR_USES[code][0]}" for code in codes) + " ยังไม่เลือกวัสดุ"


def floor_code_rows(rooms: Iterable[Mapping[str, Any]], items: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Every room with its code and the finish quantity that BOQ-ARCH already holds for it."""
    billed: dict[str, float] = {}
    for item in items:
        trace = item.get("quantity_trace")
        if item.get("section") == "floor_finish" and isinstance(trace, Mapping):
            for key, quantity in trace.items():
                billed[str(key)] = billed.get(str(key), 0.0) + float(quantity)
    rows = [{
        "room_id": str(room["id"]), "name": str(room.get("name") or ""), "floor": int(room.get("floor_number") or 1),
        "code": floor_code(room.get("room_type") or room.get("type")), "boq_m2": billed.get(str(room["id"])),
    } for room in rooms if room.get("id")]
    return sorted(rows, key=lambda row: (row["floor"], row["code"] or "", row["name"], row["room_id"]))


def floor_code_sheet(book: Any, rows: list[dict[str, Any]], labels: Mapping[str, str]) -> None:
    """List the codes in BOQ-ARCH. Nothing here enters a price."""
    page = book.create_sheet(SHEET)
    bold, wrap = Font(name="Sarabun", bold=True), Alignment(wrap_text=True, vertical="center")

    def line(values: tuple[Any, ...], *, title: bool = False) -> None:
        page.append(values)
        for cell in page[page.max_row]:
            cell.alignment = wrap
            if title:
                cell.font = bold
            if isinstance(cell.value, float):
                cell.number_format = "0.00"

    line(("รหัสพื้นตรงกับผังพื้น ราคาในตารางยังเป็นรายการกลางรายการเดียวจนกว่าจะเลือกวัสดุ",), title=True)
    page.merge_cells("A1:E1")
    line(("ลำดับ", "ห้อง", "รหัสพื้น", "ปริมาณใน BOQ (ตร.ม.)", "ต้องเลือกหรือยืนยัน"), title=True)
    for number, row in enumerate(rows, 1):
        use = FLOOR_USES.get(row["code"])
        line((number, labels.get(row["room_id"], row["name"]), row["code"] or "–",
              "–" if row["boq_m2"] is None else row["boq_m2"], use[2] if use else "ชนิดการใช้ห้อง"))
    line(())
    line(("รวม", "การใช้", "รหัสพื้น", "ปริมาณใน BOQ (ตร.ม.)", "จำนวนห้อง"), title=True)
    for code, (_short, use_name, _choose) in FLOOR_USES.items():
        group = [row for row in rows if row["code"] == code]
        if group:
            line(("", use_name, code, round(sum(row["boq_m2"] or 0.0 for row in group), 2), len(group)))
    for column, width in zip("ABCDE", (9, 34, 12, 22, 44), strict=True):
        page.column_dimensions[column].width = width
    page.freeze_panes = "A3"
