"""Editable Thai estimates built from the same persisted rows as the BOQ ledger."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.services.calculators.equipment_selection import heater_price_note
from app.services.generators.document_labels import material_label
from app.services.generators.estimate_scope import PRICE_PENDING_LABEL, additional_vat, included_amount, includes_vat
from app.core.money import THAI_BOQ_DEFAULT_VAT_RATE, line_total_thb, sum_thb

PR4 = "แบบ ปร.4"
PR5 = "แบบ ปร.5"
HOUSE = "ปร.5 รวมทั้งบ้าน"
DIRECT_COST = "รวมค่างานต้นทุนทั้งสิ้น (Total Direct Cost)"
RATE_PENDING = "รอกรอกราคา / ระบุสเปกวัสดุ"
DISCIPLINES = {
    "architecture": "งานสถาปัตยกรรม",
    "civil": "งานโครงสร้างและคอนกรีต",
    "structural": "งานโครงสร้างและคอนกรีต",
    "door_window": "งานประตูและหน้าต่าง",
    "electrical": "งานระบบไฟฟ้า",
    "sanitary": "งานระบบสุขาภิบาล",
}
SECTION_NAMES = {
    "masonry": "งานก่ออิฐผนัง", "wall_head_joint": "งานรอยต่อหัวผนัง",
    "ceiling_finish": "งานฝ้าเพดาน", "floor_finish": "งานวัสดุปูพื้น",
    "plaster_paint": "งานฉาบและทาสีผนัง", "roof_covering": "งานวัสดุมุงหลังคา",
    "concrete": "งานคอนกรีตพื้น", "footing_concrete": "งานคอนกรีตฐานราก",
    "pedestal_concrete": "งานคอนกรีตตอม่อ", "stair_concrete": "งานคอนกรีตบันได",
    "grade_beam_concrete": "งานคอนกรีตคานคอดิน", "grade_beam_formwork": "งานแบบหล่อคานคอดิน",
    "column_concrete": "งานคอนกรีตเสา", "doors": "งานประตู", "windows": "งานหน้าต่าง",
    "beam_concrete": "งานคอนกรีตคานพื้น", "rebar_round": "งานเหล็กเส้นกลม",
    "rebar_deformed": "งานเหล็กข้ออ้อย",
    "wiring": "งานสายไฟฟ้า", "conduit": "งานท่อร้อยสายไฟฟ้า", "panel": "งานตู้ควบคุมไฟฟ้า",
    "branch_protection": "งานอุปกรณ์ป้องกันวงจร", "connected_equipment": "งานอุปกรณ์ไฟฟ้า",
    "fixtures": "งานสุขภัณฑ์และอุปกรณ์ห้องน้ำและครัว", "solar": "งานระบบผลิตไฟฟ้าจากแสงอาทิตย์",
    "piping": "งานท่อสุขาภิบาล", "wall_finish": "งานตกแต่งผนัง",
}
CATALOG_TH = {
    "ARCH-FLOOR-FINISH-GENERIC": "งานวัสดุปูพื้นสำเร็จรูป",
    "CIV-CONCRETE-FLOOR-SLAB": "คอนกรีตผสมเสร็จสำหรับพื้น ค.ส.ล.",
    "ELEC-MDB-RESIDENTIAL": "ตู้เมนไฟฟ้าสำหรับบ้านพักอาศัย",
    "ELEC-AC-UNIT": "เครื่องปรับอากาศแบบติดผนัง 12,000 BTU",
    "ELEC-WATER-HEATER": "เครื่องทำน้ำอุ่น 3,500 W",
    "ELEC-WATER-PUMP": "ปั๊มน้ำอัตโนมัติ 180 W",
    "ELEC-VENT-FAN": "พัดลมระบายอากาศติดผนัง",
    "ELEC-EV-CHARGER": "เครื่องชาร์จรถยนต์ไฟฟ้า 7 kW 1 เฟส",
    "SAN-FIXTURE-WATER_CLOSET": "โถสุขภัณฑ์แบบชิ้นเดียว",
    "SAN-FIXTURE-LAVATORY": "อ่างล้างหน้าแบบแขวนผนัง",
    "SAN-FIXTURE-SHOWER": "ชุดฝักบัวอาบน้ำ",
    "SAN-FIXTURE-FLOOR_DRAIN": "ตะแกรงระบายน้ำทิ้งพื้น",
    "SAN-FIXTURE-KITCHEN_SINK": "อ่างล้างจาน",
    "ARCH-DOOR-GENERIC": "ชุดประตูสำหรับบ้านพักอาศัย",
    "ARCH-WINDOW-GENERIC": "ชุดหน้าต่างสำหรับบ้านพักอาศัย",
    "ARCH-WALL-HEAD-SLIP-JOINT-50MM": "ประมาณการวัสดุอุดและยาแนวยืดหยุ่นหัวผนังสองด้าน ร่อง 50 มม.",
    "CLG-FIBRECEMENT-VENTED-4": "ฝ้าโรงรถไฟเบอร์ซีเมนต์ระบายอากาศ 4 มม.",
    "CLG-KNAUF-CONCEALED-STD-9": "ฝ้ายิปซัมฉาบเรียบ หนา 9 มม. โครงคร่าวเหล็กชุบสังกะสี",
    "CLG-KNAUF-CONCEALED-MOIST-9": "ฝ้ายิปซัมฉาบเรียบทนชื้น หนา 9 มม. โครงคร่าวเหล็กชุบสังกะสี",
    "ELEC-SOLAR-PV-MODULE": "แผงเซลล์แสงอาทิตย์",
    "ELEC-SOLAR-INVERTER-ON-GRID": "อินเวอร์เตอร์เชื่อมต่อโครงข่าย",
    "ELEC-SOLAR-PROTECTION-SET": "ชุดป้องกันไฟฟ้ากระแสตรงและกระแสสลับสำหรับโซลาร์",
    "ELEC-SOLAR-MOUNTING-SET": "ชุดยึดแผงเซลล์แสงอาทิตย์กับหลังคา",
}
ROOM_NAMES = {
    "Cross Hall": "โถงเชื่อม", "Hallway Floor": "โถงทางเดิน", "Landing": "ชานพักบันได",
    "Living Room": "ห้องนั่งเล่น", "Dining Room": "ห้องรับประทานอาหาร",
    "Kitchen": "ห้องครัว", "Bathroom": "ห้องน้ำ", "Bedroom": "ห้องนอน",
    "Utility Room": "ห้องอเนกประสงค์", "Hallway": "โถงทางเดิน", "Parking": "ที่จอดรถ",
}
SOURCE_NAMES = {
    "Department of Lands public construction estimate": "แบบ ปร.4 กรมที่ดิน",
    "Ministry of Commerce construction material index": "อ้างอิงดัชนีวัสดุก่อสร้าง กระทรวงพาณิชย์",
    "Revenue Department public residential construction estimate": "แบบ ปร.4 กรมสรรพากร",
    "Sub Perb Subdistrict public construction estimate": "แบบ ปร.4 อบต.ซับเปิบ",
    "HomePro": "ราคาอ้างอิง HomePro",
}
UNITS = {
    "m": "ม.", "m2": "ตร.ม.", "m3": "ลบ.ม.", "sq.m": "ตร.ม.", "cu.m": "ลบ.ม.",
    "pile": "ต้น", "set": "ชุด", "point": "จุด", "each": "ชิ้น", "kg": "กก.",
}
UUID_TEXT = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)
MONEY = "#,##0.00"
INPUT_FILL = PatternFill("solid", fgColor="FFF2CD")
_PENDING_CLASSES = {
    "NEEDS_CATALOG_SOURCE": "CATALOG_MISSING", "NO_PRICE_SOURCE": "PRICE_MISSING",
    "CATALOG_UNIT_MISMATCH": "UNIT_MISMATCH", "ขนาดในบัญชีกลางไม่ตรง": "SPEC_MISMATCH",
}
_PENDING_REASONS = {
    "NEEDS_CATALOG_SOURCE": "ยังไม่มีราคาที่ตรงชนิดและขนาดในบัญชีกลาง",
    "NO_PRICE_SOURCE": "มีรหัสวัสดุแล้ว แต่สมุดราคาของโครงการยังไม่มีราคา",
    "CATALOG_UNIT_MISMATCH": "หน่วยของราคาในบัญชีกลางไม่ตรงกับหน่วยที่วัดได้",
}


def _known(values: Iterable[float | str]) -> float | str:
    """Add the known amounts. Without one known amount the sum is pending, not zero baht."""
    amounts = [value for value in values if not isinstance(value, str)]
    return sum_thb(amounts) if amounts else PRICE_PENDING_LABEL


def _sum_formula(cells: str, value: float | str, editable: bool = False) -> str:
    """Rates that a person may clear need the guard too, so an empty group reads as pending and not as zero."""
    if editable or isinstance(value, str):
        return f'=IF(COUNT({cells})=0,"{PRICE_PENDING_LABEL}",SUM({cells}))'
    return f"=SUM({cells})"


def pending_class(item: dict[str, Any]) -> str:
    """Say which step of the price search stopped, so a wrong code never looks like a missing price."""
    finding = str(item.get("finding") or item.get("price_source") or "")
    return next((name for prefix, name in _PENDING_CLASSES.items() if finding.startswith(prefix)), "SOURCE_PENDING")


def pending_reason(item: dict[str, Any]) -> str:
    finding = str(item.get("finding") or item.get("price_source") or "")
    if reason := _PENDING_REASONS.get(finding.split(":")[0]):
        return reason
    return finding or "รอราคาและข้อมูลวัสดุ"


def _text(sheet: Worksheet, row: int, column: int, value: str) -> None:
    cell = sheet.cell(row, column, UUID_TEXT.sub("", value).strip())
    cell.data_type = "s"


def _style(sheet: Worksheet, widths: tuple[int, ...], bars: list[int]) -> None:
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "C8"
    sheet.print_options.horizontalCentered = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = "1:7"
    sheet.print_area = f"A1:{get_column_letter(len(widths))}{sheet.max_row}"
    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    for cells in sheet.iter_rows(max_col=len(widths)):
        for cell in cells:
            bar = cell.row in bars
            cell.font = Font(name="Sarabun", size=11, bold=bar or cell.row == 1,
                             color="FFFFFF" if bar else "162637")
            cell.alignment = Alignment(vertical="center", wrap_text=isinstance(cell.value, str))
            if bar:
                cell.fill = PatternFill("solid", fgColor="193B4A")
    sheet.row_dimensions[7].height = 36


def _header(sheet: Worksheet, title: str, header: dict[str, Any], columns: int) -> None:
    for row, value in enumerate((
        title, f"โครงการ {header['project_name']}", f"รหัสโครงการ {header['project_code']}",
        f"วันที่จัดทำ {header['generated_at'][:10]}",
        "PRELIMINARY · ประมาณการเบื้องต้น ยังไม่ได้รับรองโดยวิศวกร",
    ), 1):
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        _text(sheet, row, 1, value)


def _rates(item: dict[str, Any]) -> tuple[float, float, str]:
    snapshot = item.get("price_snapshot") or {}
    source = snapshot.get("source_meta") or {}
    price = float(item["unit_price_thb"])
    material, labor = source.get("material_thb"), source.get("labor_thb")
    supplier = str(source.get("supplier") or "")
    remark = str(source.get("source_name_th") or SOURCE_NAMES.get(supplier, supplier)
                 or source.get("source_url") or "ราคาตามทะเบียนของงาน")
    if snapshot.get("price_source_status") == "PROVISIONAL":
        remark = f"{remark} · ราคาเบื้องต้น"
    if material is None or labor is None:
        return price, 0., f"{remark} · ราคาต้นทางรวมรายการ ยังไม่มีอัตราค่าแรงแยก"
    if sum_thb((material, labor)) != price:
        raise ValueError("BOQ material and labor rates do not match the frozen unit rate")
    return float(material), float(labor), remark


def _detail_name(item: dict[str, Any], rooms: dict[str, str]) -> tuple[str, str]:
    if item.get("unpriced") and item.get("discipline") == "electrical":
        return item["description"], ""
    snapshot = item.get("price_snapshot") or {}
    catalog = snapshot.get("catalog_presentation") or {}
    data = catalog.get("data") or {}
    section = item["section"]
    description = item["description"]
    brand = catalog.get("manufacturer")
    code = str(catalog.get("code") or "")
    generic = CATALOG_TH.get(code)
    if isinstance(data.get("diameter_mm"), (int, float)) and code.startswith("ELEC-CONDUIT-PVC-"):
        generic = f"ท่อร้อยสายไฟฟ้า PVC ขนาด {data['diameter_mm']:g} มม."
    if isinstance(data.get("wire_mm2"), (int, float)) and code.startswith("ELEC-CABLE-THW-"):
        generic = f"สายไฟฟ้าทองแดง THW ขนาด {data['wire_mm2']:g} ตร.มม."
    if isinstance(data.get("rating_a"), (int, float)) and data.get("poles") and code.startswith("ELEC-MCB-"):
        generic = f"เซอร์กิตเบรกเกอร์ {data['poles']} ขั้ว {data['rating_a']:g} A"
    if (
        code == "ELEC-SOLAR-PV-MODULE"
        and not isinstance(data.get("panel_watt"), bool)
        and isinstance(data.get("panel_watt"), (int, float))
    ):
        generic = f"แผงเซลล์แสงอาทิตย์ {data['panel_watt']:g} W"
    if (
        code == "ELEC-SOLAR-INVERTER-ON-GRID"
        and not isinstance(data.get("rated_power_kw"), bool)
        and isinstance(data.get("rated_power_kw"), (int, float))
    ):
        generic = f"อินเวอร์เตอร์เชื่อมต่อโครงข่าย {data['rated_power_kw']:g} kW"
    name = str(data.get("generic_name_th") or generic or catalog.get("name") or description)
    if brand:
        name = re.sub(re.escape(str(brand)), "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s*ตรา\s*[^\s()]+", "", name)
    trace = item.get("quantity_trace")
    is_project_wide = snapshot.get("trace_scope") == "project_wide"
    trace_rooms = (
        []
        if is_project_wide
        else [rooms[key] for key in trace if key in rooms] if isinstance(trace, dict) else []
    )
    if len(trace_rooms) == 1:
        location = trace_rooms[0]
    elif 1 < len(trace_rooms) <= 4:
        location = ", ".join(sorted(trace_rooms))
    else:
        location = ""
    if section in {"wiring", "conduit", "branch_protection"}:
        circuit = re.search(r"\bC-?\d+\b", description)
        if circuit:
            location = f"วงจร {circuit[0]}"
    if section in {"doors", "windows"}:
        dimensions = re.search(r"(\d+)\s*[x×]\s*(\d+)\s*mm", description)
        tag = re.search(r"\b[DW]\d+\b", description)
        if tag and dimensions:
            label = {"entry_single_swing": "บานเปิดเดี่ยวทางเข้า", "single_swing": "บานเปิดเดี่ยว",
                     "sliding": "บานเลื่อน"}
            for key, text in label.items():
                if key in description:
                    name = f"{'ประตู' if section == 'doors' else 'หน้าต่าง'}{text}"
                    break
            if "ห้องน้ำ" in description:
                name += " ห้องน้ำ บานกันชื้น UPVC/WPC รอยืนยันชนิด"
            name = f"{name} {tag[0]} ขนาด {dimensions[1]} × {dimensions[2]} มม."
    if section in {"footing_concrete", "pedestal_concrete", "stair_concrete", "column_concrete", "grade_beam_concrete", "grade_beam_formwork", "masonry"}:
        if description != name and name not in description:
            name = f"{name} · {description}"
    if str(item.get("quantity_evidence_id") or "").startswith("boq.civil_v2."):
        name = description
    if location and location not in name:
        name = f"{name} · {location}"
    reference = " ".join(str(value) for value in (brand, catalog.get("model"), data.get("board"), data.get("standard_ref")) if value)
    return name.replace("_", " "), reference


def estimate_room_label(room: dict[str, Any]) -> str:
    name = str(room.get("name") or "").strip()
    match = re.fullmatch(r"(.*?)( \d+)?", name)
    if match and match[1] in ROOM_NAMES:
        name = ROOM_NAMES[match[1]] + (match[2] or "")
    level = room.get("floor_number")
    return f"{name} (ชั้น {level})" if name and level else name


def add_thai_boq_forms(
    book: Workbook, *, title: str, header: dict[str, Any], items: list[dict[str, Any]],
    all_items: list[dict[str, Any]], rooms: dict[str, str], measured: list[dict[str, Any]], whole_house: bool,
    scope_notes: tuple[str, ...] = (), references: dict[str, dict[str, Any]] | None = None,
    budget: dict[str, Any] | None = None,
) -> dict[str, dict[str, float | str]]:
    """Return evaluated formula values, keyed by worksheet and cell."""
    detail = book.create_sheet(PR4)
    summary = book.create_sheet(PR5)
    book.active = detail
    # The project columns stay editable. K and L reproduce the immutable Run budget.
    quotes: dict[str, dict[str, Any]] = {}
    missing: set[str] = set()
    if budget is not None:
        # estimate_review has already replayed the frozen rates against this Run.
        # Unmatched rates leave blank cells. They never authorize a price.
        gaps = budget.get("unmatched", [])
        if (budget.get("run") != str(header["run_id"]) or budget.get("payable") is not False
                or not isinstance(gaps, list) or any(not isinstance(k, str) or not k.strip() for k in gaps)
                or len(gaps) != len(set(gaps))
                or budget.get("status") != ("INCOMPLETE" if gaps else "PROVISIONAL")):
            raise ValueError("Invalid provisional BOQ source")
        missing = set(gaps)
        if missing.intersection(row["ref"] for row in [*budget["items"], *budget.get("covered", [])]):
            raise ValueError("Invalid provisional BOQ source: unresolved rate already counted")
        for quote in budget["items"]:
            if quote["group"] != "measured":
                continue
            if quote["ref"] in quotes:
                raise ValueError(f"Duplicate provisional BOQ ref {quote['ref']}")
            quotes[quote["ref"]] = quote
    refs = [str(r.get("quantity_evidence_id") or "") for r in measured]
    if (quotes or missing) and len(refs) != len(set(refs)):
        raise ValueError("Duplicate BOQ measurement in discipline")
    show_reference = any(key in quotes or key in missing for key in refs)
    # Only a complete, replayed comparable-price edition may prefill editable figures.
    estimates = bool(budget and budget.get("pricing_summary") and not missing and not budget.get("equipment_gaps")
                     and all(key in quotes for key in refs))
    projected: dict[str, dict[str, Any]] = {}
    estimate_included: list[float] = []
    _header(detail, title, header, 12 if show_reference else 10)
    if show_reference:
        detail.merge_cells(start_row=6, start_column=1, end_row=6, end_column=12)
        _text(detail, 6, 1, "คอลัมน์ E–I ราคาโครงการ • K–L ราคาตั้งงบจาก Run เดิม เฉพาะส่วนที่ยังไม่มีราคาโครงการ "
              "รวมในงบทั้งหลังแล้ว ห้ามบวกซ้ำหรือใช้เรียกเก็บ")
        if estimates:
            _text(detail, 6, 1, "E–I ใช้ราคาโครงการและราคาเทียบที่แก้ไขได้ • K–L แสดงราคาเทียบตั้งต้น "
                  "รวมในประมาณการแล้ว ห้ามบวกซ้ำหรือใช้เรียกเก็บ")
        detail.row_dimensions[6].height = 30
        _text(detail, 7, 11, "งบต่อหน่วย (บาท)")
        _text(detail, 7, 12, "งบรายการ (บาท)")
        _text(detail, 7, 13, "quantity_evidence_id")
        detail.column_dimensions["M"].hidden = True
        _text(detail, 7, 14, "rate_source")
        detail.column_dimensions["N"].hidden = True
    _header(summary, title, header, 5)
    if missing:
        for sheet in (detail, summary):
            _text(sheet, 5, 1, f"PRELIMINARY · INCOMPLETE · ทั้งโครงการขาดอัตรา {len(missing)} แถว · รวมเฉพาะส่วนที่มีราคา")
            sheet.row_dimensions[5].height = 36
    for cell, label in enumerate((
        "ลำดับ (No.)", "รายการงานก่อสร้าง (Item Description)", "จำนวน (Quantity)", "หน่วย (Unit)",
        "ค่าวัสดุ/หน่วย (Material Unit Price)", "รวมค่าวัสดุ (Material Amount)",
        "ค่าแรง/หน่วย (Labor Unit Price)", "รวมค่าแรง (Labor Amount)", "รวมเป็นเงิน (Total THB)",
        "หมายเหตุ / แหล่งอ้างอิง (Price Source)",
    ), 1):
        _text(detail, 7, cell, label)
    sections: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in (*items, *measured):
        sections[item["section"]].append(item)
    included_cells = []
    included_delta = []
    detail_cache: dict[str, float | str] = {}
    section_links = []
    bars = [7]
    index = 0
    # Rows inserted together share a timestamp. Keep the printed section
    # and line order independent of DB retrieval order and fresh room IDs.
    rank = {name: i for i, name in enumerate(SECTION_NAMES)}

    def print_key(item: dict[str, Any]) -> tuple:
        pending = bool(item.get("unpriced"))
        source = (item.get("price_snapshot") or {}).get("source_meta") or {}
        # Equal totals can still print different rates, notes or source links.
        rates = (0.0, 0.0, str(item.get("finding") or "")) if pending else _rates(item)
        return (
            _detail_name(item, rooms), item["unit"], item["quantity"],
            pending, item.get("unit_price_thb") or 0, item.get("total_price_thb") or 0,
            includes_vat(item), rates, str(source.get("source_url") or ""),
            str(item.get("quantity_evidence_id") or "").startswith("boq.civil_v2."),
        )

    for section in sorted(sections, key=lambda key: (rank.get(key, len(rank)), key)):
        rows = sorted(sections[section], key=print_key)
        label = SECTION_NAMES.get(section, section.replace("_", " ").title())
        start = detail.max_row + 2
        _text(detail, start - 1, 2, label)
        bars.append(start - 1)
        amounts: list[tuple[float | str, float | str, float | str]] = []
        for row, item in enumerate(rows, start):
            index += 1
            pending = item.get("unpriced", False)
            name, reference = _detail_name(item, rooms)
            material, labor, remark = (0., 0., RATE_PENDING) if pending else _rates(item)
            quantity = item["quantity"]
            detail.cell(row, 1, index)
            _text(detail, row, 2, name)
            detail.cell(row, 3, quantity).number_format = (
                "#,##0.0000"
                if str(item.get("quantity_evidence_id") or "").startswith("boq.civil_v2.")
                and item["unit"] == "m3" else "#,##0.000"
            )
            _text(detail, row, 4, UNITS.get(item["unit"], item["unit"]))
            for column, rate in ((5, material), (7, labor)):
                cell = detail.cell(row, column, None if pending else rate)
                cell.number_format = MONEY
                cell.fill = INPUT_FILL
            central = (references or {}).get(str(item.get("quantity_evidence_id") or "")) if pending else None
            ref = str(item.get("quantity_evidence_id") or "")
            frozen = quotes.pop(ref, None)
            if frozen is not None:
                if (not pending or frozen["status"] != "PROVISIONAL" or frozen["unit"] != item["unit"]
                        or frozen["quantity"] != quantity or not frozen["source"] or not frozen["unit_price_thb"] > 0
                        or line_total_thb(quantity, frozen["unit_price_thb"]) != frozen["total_price_thb"]):
                    raise ValueError(f"Invalid provisional BOQ match {ref}")
                detail.cell(row, 14, f"PROVISIONAL · {frozen['code']} · {frozen['source']} · "
                            f"{frozen['version']} · {frozen['vat_basis']}").data_type = "s"
                tax_note = {"VAT_INCLUDED": "รวม VAT แล้ว", "VAT_EXCLUDED": "ยังไม่รวม VAT",
                            "ASSUMED_EXCLUDED": "สมมติว่ายังไม่รวม VAT"}.get(frozen["vat_basis"], frozen["vat_basis"])
                remark = f"ราคาตั้งงบเบื้องต้น · {material_label(frozen['code'])} · {frozen['source']} · {tax_note}"
                for column, field in ((11, "unit_price_thb"), (12, "total_price_thb")):
                    price_cell = detail.cell(row, column, frozen[field])
                    price_cell.number_format = MONEY
                    price_cell.fill = PatternFill("solid", fgColor="EAF4F2")
                detail.cell(row, 13, ref).data_type = "s"
                if estimates:
                    material = frozen["material_thb"]
                    labor = frozen["labor_thb"]
                    if (material < 0 or labor < 0
                            or abs(material + labor - frozen["unit_price_thb"]) > 1e-7):
                        raise ValueError(f"Provisional components disagree with unit rate for {ref}")
                    detail.cell(row, 5).value = material
                    detail.cell(row, 7).value = labor
                    projected[ref] = frozen
                    if frozen["vat_basis"] == "VAT_INCLUDED":
                        estimate_included.append(frozen["total_price_thb"])
                        included_cells.append(f"N('{PR4}'!I{row})")  # A cleared rate leaves text here.
                    pending = False
            elif ref in missing:
                if not pending:
                    raise ValueError(f"Unresolved BOQ rate on a priced row {ref}")
                detail.cell(row, 13, ref).data_type = "s"
                remark += f" · รออัตราอ้างอิง ยังไม่รวมในงบ ห้ามแทนด้วยศูนย์ · {pending_reason(item)}"
            elif pending and item.get("finding") and not central:
                remark = f"{remark} · {pending_reason(item)}"
            elif central:
                # The central reference never enters a payable total. Print it beside the open line.
                remark += (f" · รอราคาโครงการ · ราคากลางอ้างอิง วัสดุ {central['material']:,.2f} + แรง {central['labour']:,.2f} บาท"
                           " ยังไม่รวมในยอด")
            remark = f"{remark} · สเปกอ้างอิง {reference}" if reference else remark
            if frozen is None and not pending and includes_vat(item):
                remark += " · รวมภาษีแล้ว"
                included_cells.append(f"'{PR4}'!I{row}")
            snapshot = item.get("price_snapshot") or {}
            source_url = (snapshot.get("source_meta") or {}).get("source_url")
            if heater := heater_price_note((snapshot.get("catalog_presentation") or {}).get("code"), source_url):
                remark += f" · {heater}"
            _text(detail, row, 10, remark)
            if isinstance(source_url, str) and source_url.startswith("https://"):
                detail.cell(row, 10).hyperlink = source_url
            detail.row_dimensions[row].height = max(32, 15 * math.ceil(max(len(name) / 48, len(remark) / 40)))
            if pending or ref in projected:
                # The amount appears as soon as a rate is typed in. Until then, or once cleared, it reads as pending.
                shown: tuple[float | str, float | str, float | str] = (PRICE_PENDING_LABEL,) * 3
                if not pending:
                    cost, wage = line_total_thb(quantity, material), line_total_thb(quantity, labor)
                    line = sum_thb((cost, wage))
                    shown = (cost, wage, line)
                    if projected[ref]["vat_basis"] == "VAT_INCLUDED":
                        included_delta.append(sum_thb((projected[ref]["total_price_thb"], -line)))
                for col, expression, value in (
                    ("F", f'IF(ISNUMBER(E{row}),ROUND(C{row}*E{row},2),"{PRICE_PENDING_LABEL}")', shown[0]),
                    ("H", f'IF(ISNUMBER(G{row}),ROUND(C{row}*G{row},2),"{PRICE_PENDING_LABEL}")', shown[1]),
                    ("I", _sum_formula(f"F{row},H{row}", PRICE_PENDING_LABEL)[1:], shown[2]),
                ):
                    detail[f"{col}{row}"] = "=" + expression
                    detail[f"{col}{row}"].number_format = MONEY
                    detail_cache[f"{col}{row}"] = value
                amounts.append(shown)
                continue
            part1, part2 = line_total_thb(quantity, material), line_total_thb(quantity, labor)
            combined = sum_thb((part1, part2))
            for col, expression, value in (("F", f"ROUND(C{row}*E{row},2)", part1),
                                           ("H", f"ROUND(C{row}*G{row},2)", part2),
                                           ("I", f"F{row}+H{row}", combined)):
                detail[f"{col}{row}"] = "=" + expression
                detail[f"{col}{row}"].number_format = MONEY
                detail_cache[f"{col}{row}"] = value
            if includes_vat(item):
                included_delta.append(sum_thb((item["total_price_thb"], -combined)))
            amounts.append((part1, part2, combined))
        # Separate computed source-rounding differences from the physical quantity rows.
        delta = sum_thb(item["total_price_thb"] for item in rows if not item.get("unpriced"))
        projected_totals = [projected[row["quantity_evidence_id"]]["total_price_thb"] for row in rows
                            if row.get("unpriced") and row.get("quantity_evidence_id") in projected]
        delta = sum_thb((delta, *projected_totals))
        delta = sum_thb((delta, -sum_thb(item[2] for item in amounts if not isinstance(item[2], str))))
        if delta:
            row = detail.max_row + 1
            _text(detail, row, 2, "ปรับเศษสตางค์ตามยอดราคาใน Run")
            _text(detail, row, 10, "ผลต่างจากการปัดเศษค่าวัสดุและค่าแรงแยกกัน")
            for col, value in (("F", delta), ("I", delta)):
                detail[f"{col}{row}"] = value
                detail[f"{col}{row}"].number_format = MONEY
            amounts.append((delta, 0., delta))
        subtotal = detail.max_row + 1
        totals = tuple(_known(values) for values in zip(*amounts, strict=True))
        _text(detail, subtotal, 2, f"รวม {label}")
        for col, total in zip("FHI", totals, strict=True):
            detail[f"{col}{subtotal}"] = _sum_formula(f"{col}{start}:{col}{subtotal - 1}", total, bool(projected))
            detail[f"{col}{subtotal}"].number_format = MONEY
            detail_cache[f"{col}{subtotal}"] = total
        section_links.append((label, subtotal, totals))
    direct = detail.max_row + 1
    _text(detail, direct, 2, DIRECT_COST)
    bars.append(direct)
    for index, col in enumerate("FHI"):
        values = [linked[index] for _, _, linked in section_links]
        cells = [f"{col}{row}" for _, row, _ in section_links]
        pending_section = any(isinstance(value, str) for value in values)
        detail[f"{col}{direct}"] = (_sum_formula(",".join(cells), _known(values), bool(projected))
                                    if pending_section or projected
                                    else "=" + "+".join(cells))
        detail[f"{col}{direct}"].number_format = MONEY
        detail_cache[f"{col}{direct}"] = _known(values)
    last = detail.max_row + 2
    detail.merge_cells(start_row=last, start_column=2, end_row=last, end_column=10)
    followup_work = (
        "ขอบเขตที่ต้องตรวจราคาแยก ได้แก่ รายการที่ยังไม่มีราคาต้นทาง แบบหล่อ งานดิน และงานชั่วคราว"
        if any(key in sections for key in ("rebar_round", "rebar_deformed")) else
        "ขอบเขตเพิ่มเติมที่ต้องถอดแบบและตั้งราคาแยก ได้แก่ เหล็กเสริม แบบหล่อส่วนอื่น งานดิน "
        "ท่อสุขาภิบาล ถังบำบัด โครงหลังคา และชุดยึดหัวผนัง"
    )
    _text(detail, last, 2, followup_work)
    detail.row_dimensions[last].height = 30
    for note in scope_notes:
        last += 1
        detail.merge_cells(start_row=last, start_column=2, end_row=last, end_column=10)
        _text(detail, last, 2, note)
        detail.row_dimensions[last].height = 32
    widths = (9, 55, 13, 10, 15, 16, 15, 16, 17, 46)
    _style(detail, (*widths, 17, 18) if show_reference else widths, bars)
    detail.page_setup.paperSize = detail.PAPERSIZE_A3
    detail.row_dimensions[7].height = 60
    for (number,) in detail.iter_rows(min_row=8, max_col=1):
        if type(number.value) is int:
            number.number_format = "0"

    summary_rows = [
        (label, tuple(f"='{PR4}'!{col}{row}" for col in "FHI"), amounts)
        for label, row, amounts in section_links
    ]
    included = sum_thb((included_amount(items), *estimate_included))
    correction = sum_thb(included_delta)
    if correction:
        included_cells.append(str(correction))
    summary_cache, summary_total = _summary(summary, summary_rows, included, included_cells, bool(measured))
    cached = {PR4: detail_cache, PR5: summary_cache}
    if whole_house:
        house = book.create_sheet(HOUSE)
        _header(house, "สรุปเฉพาะรายการที่มีราคาทุกหมวด", header, 5)
        if estimates:
            _text(house, 1, 1, "ปร.5 ประมาณการทั้งหลัง • PROVISIONAL • ไม่ใช้สำหรับเรียกเก็บ")
        if missing:
            _text(house, 5, 1, f"PRELIMINARY · INCOMPLETE · ขาดอัตรา {len(missing)} แถว · ดูชีตขอบเขตงาน")
            house.row_dimensions[5].height = 36
        other: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
        for item in all_items:
            discipline = item.get("discipline")
            if discipline not in DISCIPLINES or discipline == "architecture":
                continue
            _, labor, _ = _rates(item)
            amount = item["total_price_thb"]
            labor_amount = line_total_thb(item["quantity"], labor)
            other[DISCIPLINES[discipline]].append((sum_thb((amount, -labor_amount)), labor_amount, amount))
        total_values = tuple(summary_cache[f"{c}{summary_total}"] for c in "CDE")
        house_rows: list[tuple[str, tuple[Any, ...], tuple[float | str, ...]]] = [
            (DISCIPLINES["architecture"], tuple(f"='{PR5}'!{c}{summary_total}" for c in "CDE"), total_values),
        ]
        for label in dict.fromkeys(DISCIPLINES.values()):
            if label != DISCIPLINES["architecture"]:
                discipline_totals = tuple(_known(value[i] for value in other[label]) for i in range(3))
                house_rows.append((label, discipline_totals, discipline_totals))
        other_included = included_amount([row for row in all_items if row.get("discipline") in DISCIPLINES
                                         and row["discipline"] != "architecture"])
        if estimates and budget is not None:
            # The architecture estimates already reached the first row via PR.5.
            leftovers = [quote for quote in budget["items"] if quote["ref"] not in projected]
            if leftovers:
                rest = sum_thb(row["total_price_thb"] for row in leftovers)
                wages = sum_thb(line_total_thb(row["quantity"], row["labor_thb"]) for row in leftovers)
                added = (sum_thb((rest, -wages)), wages, rest)
                house_rows.append(("งานเพิ่มและค่าเผื่อที่ยังไม่รวมในแถวข้างต้น", added, added))
                other_included = sum_thb((other_included, *(q["total_price_thb"] for q in leftovers
                                                           if q["vat_basis"] == "VAT_INCLUDED")))
        links = [f"'{PR5}'!E{summary_total + 6}", str(other_included)] if included_cells else [str(other_included)]
        cached[HOUSE], _ = _summary(house, house_rows, sum_thb((included, other_included)),
                                    links if included_cells or other_included else [], not estimates)
        if estimates and budget is not None:
            if cached[HOUSE][f"E{len(house_rows) + 13}"] != budget["budget_total_thb"]:
                raise ValueError("The issued whole-house estimate does not reconcile with the frozen budget")
    return cached


def _summary(
    sheet: Worksheet,
    rows: list[tuple[str, tuple[Any, ...], tuple[float | str, ...]]],
    included: float, links: list[str], partial: bool,
) -> tuple[dict[str, float | str], int]:
    for cell, label in enumerate(("ลำดับ", "หมวดงาน", "รวมค่าวัสดุ (บาท)", "รวมค่าแรง (บาท)", "ค่างานต้นทุน (บาท)"), 1):
        _text(sheet, 7, cell, label)
    cached: dict[str, float | str] = {}
    for row, (label, sources, amounts) in enumerate(rows, 8):
        sheet.cell(row, 1, row - 7)
        _text(sheet, row, 2, label)
        for col, source, amount in zip("CDE", sources, amounts, strict=True):
            sheet[f"{col}{row}"] = source
            sheet[f"{col}{row}"].number_format = MONEY
            if isinstance(source, str) and source.startswith("="):
                cached[f"{col}{row}"] = amount
    total_row = 8 + len(rows)
    _text(sheet, total_row, 2, DIRECT_COST)
    totals = tuple(_known(amounts[index] for _, _, amounts in rows) for index in range(3))
    for col, amount in zip("CDE", totals, strict=True):
        sheet[f"{col}{total_row}"] = _sum_formula(f"{col}8:{col}{total_row - 1}", amount)
        sheet[f"{col}{total_row}"].number_format = MONEY
        cached[f"{col}{total_row}"] = amount
    factor, after, vat_rate, vat, grand = range(total_row + 1, total_row + 6)
    _text(sheet, factor, 2, "ตัวคูณค่าก่อสร้าง (Factor F)")
    sheet[f"E{factor}"] = 1.
    sheet[f"E{factor}"].number_format = "0.0000"
    sheet[f"E{factor}"].fill = INPUT_FILL
    _text(sheet, vat_rate, 2, "อัตราภาษีมูลค่าเพิ่มที่คิดแยก")
    sheet[f"E{vat_rate}"] = THAI_BOQ_DEFAULT_VAT_RATE
    sheet[f"E{vat_rate}"].number_format = "0%"
    sheet[f"E{vat_rate}"].fill = INPUT_FILL
    direct = totals[2]
    vat_value: float | str = PRICE_PENDING_LABEL if isinstance(direct, str) else additional_vat(direct, included)
    after_vat: float | str = PRICE_PENDING_LABEL if isinstance(direct, str) else sum_thb((direct, vat_value))
    base = f"E{after}"
    if links:
        _text(sheet, grand + 1, 2, "ยอดที่รวมภาษีแล้วก่อนคูณตัวคูณ")
        address = f"E{grand + 1}"
        sheet[address] = "=" + "+".join(links)
        sheet[address].number_format = MONEY
        cached[address] = included
        base = f"(E{after}-ROUND({address}*E{factor},2))"
    for row, label, formula, value in (
        (after, "ค่าก่อสร้างหลังคูณ Factor F", f"ROUND(E{total_row}*E{factor},2)", direct),
        (vat, "ภาษีมูลค่าเพิ่ม (VAT)", f"ROUND({base}*E{vat_rate},2)", vat_value),
        (grand, "รวมเฉพาะรายการที่มีราคา" if partial else "รวมค่าก่อสร้างประมาณการทั้งสิ้น", f"ROUND(E{after}+E{vat},2)", after_vat),
    ):
        _text(sheet, row, 2, label)
        sheet[f"E{row}"] = (f'=IF(ISNUMBER(E{total_row}),{formula},"{PRICE_PENDING_LABEL}")'
                            if isinstance(value, str) else "=" + formula)
        sheet[f"E{row}"].number_format = MONEY
        cached[f"E{row}"] = value
    sheet.merge_cells(start_row=grand+2, start_column=2, end_row=grand+2, end_column=5)
    _text(sheet, grand+2, 2, "เมื่อใช้ Factor F ที่รวม VAT แล้ว ให้ใส่ภาษีที่คิดแยกเป็น 0%")
    _style(sheet, (8, 54, 20, 20, 24), [7, total_row, grand])
    return cached, total_row
