"""Trace a saved estimate without assigning prices or inventing construction quantities."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
import math
from typing import Any

from app.core.money import sum_thb
from app.services.calculators.quantity_evidence import civil_v2_boq_export_measurements
from app.services.generators.base import GeneratorInput
from app.services.generators.estimate_scope import (
    additional_vat, included_amount, owner_pending_finishes, pending_items,
)


def _digest(value: Any) -> str:
    encoded = json.dumps(value, default=str, ensure_ascii=False, sort_keys=True,
                         allow_nan=False, separators=(",", ":"))
    return sha256(encoded.encode("utf-8")).hexdigest()


def _identity(row: dict[str, Any]) -> str:
    return str(row.get("quantity_evidence_id") or (row.get("price_snapshot") or {}).get("quantity_evidence_id") or "")


def _name(item: dict[str, Any], rooms: dict[str, str]) -> str:
    from app.services.generators.thai_boq_forms import _detail_name
    if not item.get("section") or not item.get("description"):
        return str(item.get("description") or "รอตรวจรายการ")
    name, location = _detail_name(item, rooms)
    return " · ".join(part for part in (name, location) if part)


def _price(row: dict[str, Any], rooms: dict[str, str]) -> dict[str, Any]:
    snap = row.get("price_snapshot") or {}
    meta = snap.get("source_meta") or {}
    state = str(snap.get("price_source_status") or meta.get("status") or "UNKNOWN").upper()
    authority = bool(snap.get("price_book_id") and snap.get("price_book_item_id")
                     and all(meta.get(k) for k in ("supplier", "captured_date", "region", "vat_basis")))
    if state == "VERIFIED" and (not authority or str(meta.get("status") or "").upper() != "VERIFIED"):
        state = "UNKNOWN"
    return {
        "ref": _identity(row), "name": _name(row, rooms), "discipline": row.get("discipline"),
        "quantity": row.get("quantity"), "unit": row.get("unit"),
        "rate": row.get("unit_price_thb"), "amount": row.get("total_price_thb"),
        "status": state, "book": snap.get("price_book_id"), "item": snap.get("price_book_item_id"),
        "supplier": meta.get("source_name_th") or meta.get("supplier"),
        "region": meta.get("region"), "date": meta.get("captured_date"), "vat_basis": meta.get("vat_basis"),
        "source_unit": meta.get("unit"), "source_url": meta.get("source_url"),
        "code": (snap.get("catalog_presentation") or {}).get("code"),
    }


_FORMWORK_BASIS = {
    "footing": ("ฐานราก", "ด้านข้างฐาน ตรวจวิธีหล่อและงานที่รวมในราคาฐาน"),
    "column": ("เสา", "รอบเสาตามความสูงสุทธิ ตรวจการรวมในราคาเสา"),
    "grade_beam": ("คานคอดิน", "สองด้านตามช่วงสุทธิระหว่างหน้าเสา"),
    "floor_beam": ("คานพื้น", "สองด้านและท้องคานตามช่วงสุทธิ ตรวจการรวมในราคาคาน"),
    "suspended_slab": ("พื้นยกระดับ", "ท้องพื้นตามแผง ตรวจช่องเปิดและการรวมในราคาพื้น"),
    "slab_on_ground": ("พื้นวางบนดิน", "ไม่มีแบบท้องพื้น ตรวจแบบขอบแยกตามวิธีหล่อ"),
}


def _formwork_members(
    civil: dict[str, Any], source: list[dict[str, Any]], prices: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Explain the frozen V2 contact areas. These are never additional payable lines."""
    takeoff = civil.get("rebar_takeoff") or {}
    members = takeoff.get("concrete_rows") or []
    summary = (takeoff.get("summary") or {}).get("formwork_by_category_m2") or {}
    if not members:
        return [dict(ref="formwork", name="แบบหล่อทุกชิ้น", amount=None, quantity=None,
                     unit=None, status="UNMEASURED", reason="ไม่มีทะเบียนพื้นที่สัมผัสรายชิ้น")]
    counts = Counter((r.get("category"), r.get("floor_number"), r.get("member_id")) for r in members)
    result: list[dict[str, Any]] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for index, member in enumerate(members, 1):
        category = str(member.get("category") or "")
        code = str(member.get("member_id") or "").strip()
        floor = member.get("floor_number")
        label, reason = _FORMWORK_BASIS.get(category, ("ไม่ทราบชนิด", "ตรวจชนิดชิ้นงาน"))
        position = f" ชั้น {floor}" if floor else ""
        area = member.get("formwork_m2")
        valid = (category in _FORMWORK_BASIS and code and counts[category, floor, code] == 1
                 and area is not None and type(area) in (int, float) and math.isfinite(area)
                 and (area == 0 if category == "slab_on_ground" else area > 0))
        row = {"ref": f"{code}:{index}", "name": f"แบบหล่อ{label} {code}{position}",
               "amount": None, "quantity": area if valid else None, "unit": "m2" if valid else None,
               "status": "REVIEW", "reason": reason}
        result.append(row)
        grouped.setdefault(category, []).append(row)

    expected = set(summary)
    if civil.get("foundations"):
        expected.add("footing")
    if any(_identity(item) == "boq.civil_v2.formwork.grade_beam" for item in source):
        expected.add("grade_beam")
    for category in sorted(expected - grouped.keys()):
        label = _FORMWORK_BASIS.get(category, ("ไม่ทราบชนิด", ""))[0]
        result.append(dict(ref=f"formwork.{category}", name=f"แบบหล่อ{label}", amount=None,
                           quantity=None, unit=None, status="UNMEASURED",
                           reason="ไม่มีรายการรายชิ้นสำหรับตรวจยอดกลุ่ม"))
    for category, group in grouped.items():
        total = summary.get(category)
        if (total is None or type(total) not in (int, float) or not math.isfinite(total)
                or (category == "footing" and len(group) != len(civil.get("foundations") or []))
                or any(r["quantity"] is None for r in group)
                or round(math.fsum(r["quantity"] for r in group), 4) != total):
            for row in group:
                row.update(status="UNMEASURED", quantity=None, unit=None,
                           reason="รหัสหรือพื้นที่รายชิ้นไม่ครบ ซ้ำ หรือไม่ตรงยอดกลุ่ม ตรวจต้นทางก่อนใช้")
            continue
        if category == "slab_on_ground":
            for row in group:
                row["status"] = "NOT_APPLICABLE"
        elif category == "grade_beam":
            key = "boq.civil_v2.formwork.grade_beam"
            measured = [item for item in source if _identity(item) == key]
            charged = [item for item in prices if _identity(item) == key]
            ids = [row["ref"] for row in group]
            if (len(measured) == len(charged) == 1
                    and all(item.get("discipline") == "civil" for item in (measured[0], charged[0]))
                    and charged[0].get("total_price_thb") is not None
                    and all(item.get("quantity") == total and item.get("unit") == "m2"
                            and item.get("section") == "grade_beam_formwork"
                            for item in (measured[0], charged[0]))
                    and measured[0].get("quantity_source_ids") == ids
                    and (charged[0].get("price_snapshot") or {}).get("quantity_source_ids") == ids):
                for row in group:
                    row.update(status="INCLUDED", reason="รวมสองด้านในแถวแบบหล่อคานคอดินแล้ว ไม่บวกซ้ำ")
            else:
                for row in group:
                    row["reason"] += " ตรวจแถวราคาและรหัสชิ้นงานก่อนรวมยอด"
    return result


def _scope(data: GeneratorInput, source: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def add(ref: str, name: str, reason: str, status: str = "UNMEASURED",
            quantity: float | None = None, unit: str | None = None) -> None:
        rows.append(dict(ref=ref, name=name, reason=reason, status=status,
                         quantity=quantity, unit=unit, amount=None))

    geometry = data.spec_json.get("architecture_geometry") or {}
    anc = geometry.get("ancillary_geometry") or {}
    walls = geometry.get("walls") or []
    if not geometry:
        add("geometry", "ข้อมูลรูปทรง", "ยังไม่มีแบบตรึงรุ่นสำหรับตรวจปริมาณ")
    types = {r.get("kind") for r in source}
    for wall in walls:
        if not (wall.get("wall_type_code") and wall.get("thickness_m")):
            add(str(wall.get("id") or ""), "ผนังก่อ", "รอชนิดและความหนาผนัง ตรวจแนวร่วมและหักช่องเปิดครั้งเดียว")
    covered_walls = {
        str(wall_id) for row in source if row.get("kind") == "wall_type"
        for wall_id in row.get("quantity_source_ids") or []
    }
    for wall in walls:
        if wall.get("wall_type_code") and wall.get("thickness_m") and str(wall.get("id")) not in covered_walls:
            add(str(wall.get("id") or ""), "ผนังที่มีชนิด", "ตรวจการจับคู่แนวร่วมและปริมาณก่อสุทธิกับบัญชีงาน")
    if anc.get("roof_planes"):
        for key, label, note in [
            ("fascia", "เชิงชาย", "ตรวจแนวขอบและรายละเอียดติดตั้ง"),
            ("soffit", "ฝ้าชายคา", "ต้องแยกจากฝ้าในห้อง"),
            ("roof_drainage", "รางและทางลงน้ำ", "ตรวจตำแหน่งและรายละเอียดก่อนวัด"),
            ("roof_framing", "โครงหลังคา", "ตรวจผังและจุดรองรับ"),
            ("roof_net", "พื้นที่หลังคาสุทธิ", "ตรวจขอบเขตซ้อนทับระหว่างหลังคาหลักกับส่วนต่อเติมก่อนสั่งซื้อ"),
            ("roof_waste", "ระยะซ้อนและเศษวัสดุมุง", "พื้นที่ผืนลาดไม่ใช่ปริมาณสั่งซื้อ"),
        ]:
            if key not in types:
                add(key, label, note)
    civil = (data.calc_results.get("civil") or {}).get("civil_v2") or {}
    if data.spec_json.get("formwork_scope_version") == 1:
        rows.extend(_formwork_members(civil, source, data.boq_items))
    else:
        # Keep the exact scope and edition of runs issued before member-level review.
        for footing in civil.get("foundations") or []:
            code = str(footing.get("footing_code") or "")
            area = footing.get("formwork_area_m2")
            valid = type(area) in (int, float) and math.isfinite(area) and area >= 0
            add(code, "แบบหล่อฐานราก", "ตรวจวิธีหล่อและการรวมในราคา ไม่บวกซ้ำกับคานคอดิน",
                "REVIEW" if valid else "UNMEASURED", area if valid else None, "m2" if valid else None)
        if civil:
            for key, label in (("columns_v2", "เสา"), ("beams_v2", "คาน"), ("floors", "พื้น")):
                if anc.get(key) or geometry.get(key):
                    add(key, "แบบหล่อ"+label, "ตรวจพื้นที่สัมผัสและขอบเขตราคารวมรายชิ้น", "REVIEW")
    sanitary = data.calc_results.get("sanitary") or {}
    routes = (sanitary.get("route_measurements") or {}).get("rows") or []
    if sanitary.get("fixtures") and not routes:
        add("pipes", "ท่อสุขาภิบาล", "มีสุขภัณฑ์แต่ยังไม่มีทะเบียนวัดท่อ")
    for route in routes:
        basis = route.get("length_basis")
        missing = route.get("missing_z")
        reason = ("เส้นสัญลักษณ์ ไม่มีความยาวสำหรับสั่งซื้อ" if "symbol" in str(basis)
                  else "ระยะฉายในแปลน ต้องตรวจระดับและความลาด" if basis == "plan_projection_only" or missing
                  else "ตรวจปริมาณติดตั้งกับรายการซื้อและข้อต่อ")
        add(str(route.get("segment_id") or ""), "ท่อสุขาภิบาล", reason,
            "UNMEASURED" if missing or basis == "plan_projection_only" or "symbol" in str(basis) else "REVIEW")
    if routes:
        for kind, label in (("pipe_fitting", "ข้อต่อท่อ"), ("pipe_support", "อุปกรณ์แขวนท่อ")):
            if kind not in types:
                add(kind, label, "ตรวจรายละเอียดติดตั้งรายจุด ไม่มีการประมาณจากความยาวแนวท่อ")
    if geometry.get("floors") and len(geometry["floors"]) == 1 and not anc.get("stair_shafts"):
        add("stair", "บันไดระหว่างชั้น", "บ้านชั้นเดียว ไม่มีช่องบันไดในแบบชุดนี้", "NOT_APPLICABLE")
    for opening in geometry.get("openings") or []:
        if opening.get("opening_type") == "opening":
            add(str(opening.get("id") or ""), "ช่องทางผ่าน", "ไม่มีบาน ไม่รวมในรายการซื้อเฉพาะบาน", "EXCLUDED")
    return rows


def estimate_review(data: GeneratorInput) -> dict[str, Any]:
    """Keep measured work, unresolved scope, and actual frozen price decisions separate."""
    from app.services.generators.thai_boq_forms import UNITS, estimate_room_label, pending_reason

    items = data.boq_items
    rooms = {str(r["id"]): estimate_room_label(r) for r in getattr(data, "rooms", ()) if r.get("id")}
    source = (data.calc_results.get("boq") or {}).get("items") or []
    _, civil = civil_v2_boq_export_measurements(data.calc_results, data.spec_json, items)
    architecture = pending_items(data.spec_json, "architecture", source)
    holds = [*civil, *architecture, *pending_items(data.spec_json, "electrical"), *pending_items(data.spec_json, "door_window")]
    finishes = owner_pending_finishes(data, architecture)
    prices = [_price(row, rooms) for row in items]
    pending = [
        {"ref": _identity(row), "name": _name(row, rooms), "quantity": row.get("quantity"),
         "unit": row.get("unit"), "amount": None, "status": "UNPRICED",
         "reason": pending_reason(row),
         "discipline": row.get("discipline") or ("civil" if _identity(row) else "architecture")}
        for row in [*holds, *finishes]
    ]
    scope = _scope(data, source)
    expected = Counter(_identity(row) for row in source)
    observed = Counter(_identity(row) for row in [*items, *holds])
    by_id = {_identity(row): row for row in source}
    from app.services.calculators.estimate_reference import reference_for

    book = data.spec_json.get("estimate_reference_book")
    for held, detail in zip([*holds, *finishes], pending, strict=True):
        reference = reference_for(book, held, by_id.get(_identity(held)))
        if reference:
            detail["comparison"] = reference
    missing = sorted(set(expected) - set(observed))
    conflicts = {key for key in expected.keys() | observed.keys()
                 if not key or expected[key] > 1 or observed[key] > 1 or (source and key not in expected)}
    for row in [*items, *holds]:
        key = _identity(row)
        ref = by_id.get(key)
        if ref and (row.get("unit") != ref.get("unit")
                    or Decimal(str(row.get("quantity"))) != Decimal(str(ref.get("quantity")))
                    or row.get("discipline", ref.get("discipline")) != ref.get("discipline")):
            conflicts.add(key)
        snap = row.get("price_snapshot") or {}
        if snap.get("unit_price") is not None and Decimal(str(snap["unit_price"])) != Decimal(str(row["unit_price_thb"])):
            conflicts.add(key)
    for key in missing:
        scope.append(dict(ref=key, name=by_id[key].get("description") or "งานที่ตกหล่น",
                          quantity=by_id[key].get("quantity"), unit=by_id[key].get("unit"),
                          status="MISSING", reason="มีปริมาณต้นทางแต่ไม่มีแถวราคาหรือรายการรอราคา", amount=None))
    if not source:
        scope.append(dict(ref="boq", name="ทะเบียนปริมาณ", reason="ไม่มีทะเบียนสำหรับตรวจย้อนกลับ",
                          status="UNMEASURED", quantity=None, unit=None, amount=None))
    regions = {"TH-CENTRAL": "ภาคกลาง", "TH-BANGKOK": "กรุงเทพฯ", "TH-PHETCHABUN": "เพชรบูรณ์"}
    vat_labels = {"VAT_INCLUDED": "รวมภาษีแล้ว", "VAT_EXCLUDED": "ยังไม่รวมภาษี",
                  "DIRECT_COST_BEFORE_FACTOR_F": "ต้นทุนก่อนคูณ Factor F"}
    for price in prices:
        price["region_label"] = regions.get(price["region"], price["region"])
        price["source_unit_label"] = UNITS.get(price["source_unit"], price["source_unit"])
        price["vat_label"] = vat_labels.get(price["vat_basis"], "ตรวจฐานภาษีจากบัญชีราคา")
    for rowset in (prices, pending, scope):
        for entry in rowset:
            entry["unit_label"] = UNITS.get(entry["unit"], entry["unit"])
        rowset.sort(key=lambda row: (row["ref"], row["name"], _digest(row)))
    subtotal = sum_thb(row["total_price_thb"] for row in items)
    included = included_amount(items)
    vat = additional_vat(subtotal, included)
    run = str(data.design_run_id)
    edition = _digest([run, sorted(_digest(item) for item in items),
                       sorted(_digest(item) for item in source), pending, scope, book])
    return {
        "run": run, "edition": edition, "source_count": len(source),
        "comparison_count": sum("comparison" in row for row in pending),
        "priced_count": len(items), "pending_count": len(pending), "pending": pending,
        "prices": prices, "scope": scope, "unmatched_ids": missing, "conflicts": sorted(conflicts),
        "scope_open_count": sum(row["status"] not in {"EXCLUDED", "NOT_APPLICABLE", "INCLUDED"} for row in scope),
        "status": "INCOMPLETE" if conflicts or missing or not source else "PRELIMINARY",
        "subtotal_thb": subtotal, "included_thb": included, "vat_thb": vat,
        "priced_total_thb": sum_thb((subtotal, vat)),
    }


def attach_estimate_review(
    book: Any, review: dict[str, Any], whole_house: bool, caches: dict[str, dict[str, float]],
) -> None:
    """Keep local editable totals separate from the immutable multi-workbook price basis."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from app.services.generators.thai_boq_forms import HOUSE, PR5, _text

    tag = review["edition"][:16].upper()
    warning = f"รุ่น {tag} · แก้ราคาในเล่มนี้ไม่อัปเดตเล่มอื่น ต้องปรับต้นทางและออกใหม่ทั้งชุด"
    for title in (PR5, HOUSE):
        if title not in book.sheetnames:
            continue
        tab = book[title]
        index = tab.max_row + 1
        tab.merge_cells(start_row=index, end_row=index, start_column=1, end_column=5)
        _text(tab, index, 1, warning)
        tab.cell(index, 1).alignment = Alignment(wrap_text=True, vertical="center")
        tab.cell(index, 1).font = Font(name="Sarabun", size=11, bold=True, color="86410C")
        tab.row_dimensions[index].height = 35
        # Capture the issued VAT-inclusive total before a recipient edits the local workbook.
        final = next(row for row in range(8, index)
                     if str(tab.cell(row, 2).value).startswith(("รวมเฉพาะรายการที่มีราคา", "รวมค่าก่อสร้างประมาณการทั้งสิ้น")))
        original = caches[title][f"E{final}"]
        address = f"E{index + 1}"
        _text(tab, index + 1, 2, "ส่วนต่างจากยอดออกเอกสารรวมภาษี (บาท)")
        tab[address] = f"=ROUND(E{final}-{original:.2f},2)"
        tab[address].number_format = '[Red]+#,##0.00;[Red]-#,##0.00;"ตรงกับยอดเดิม"'
        caches[title][address] = 0.0
        tab.print_area = f"A1:E{index + 1}"
    for field in ("edition", "run", "status", "scope_open_count", "pending_count"):
        book["metadata"].append(["estimate_" + field, review[field]])
    if not whole_house:
        return
    states = {"PROVISIONAL": "ราคาอ้างอิง", "VERIFIED": "ราคาตรวจแล้ว", "UNPRICED": "รอราคา",
              "INCLUDED": "รวมในแถวราคาแล้ว",
              "UNMEASURED": "ยังวัดไม่ได้", "NOT_APPLICABLE": "นอกขอบเขต", "EXCLUDED": "ยกเว้น",
              "MISSING": "ไม่มีแถว", "REVIEW": "รอตรวจวิธีวัด"}
    comparisons = [entry for entry in review["pending"] if entry.get("comparison")]
    if comparisons:
        sheet = book.create_sheet("ราคาเปรียบเทียบ")
        labels = (
            f"ราคาเทียบย้อนหลัง · {comparisons[0]['comparison']['edition']} · รุ่น {tag}",
            "ยังรอราคาจริง ไม่รวมในยอด ปร.4 และ ปร.5 ตรวจพื้นที่ งวดราคา สเปกและภาษีก่อนใช้",
            warning,
        )
        for idx, label in enumerate(labels, 1):
            sheet.merge_cells(start_row=idx, end_row=idx, start_column=1, end_column=8)
            _text(sheet, idx, 1, label)
        sheet.append(["รายการ", "ปริมาณ", "หน่วย", "วัสดุ/หน่วย", "แรง/หน่วย", "เทียบ (บาท)", "เอกสารอ้างอิง", "ขอบเขต"])
        for idx, entry in enumerate(comparisons, 5):
            comparison = entry["comparison"]
            for column, value in enumerate([entry["name"], entry["quantity"], comparison["unit"],
                                            comparison["material"], comparison["labour"], comparison["amount"],
                                            comparison["source"], comparison["limit"]], 1):
                if isinstance(value, str):
                    _text(sheet, idx, column, value)
                else:
                    sheet.cell(idx, column, value).number_format = "#,##0.000" if column == 2 else "#,##0.00"
            if comparison["url"].startswith("https://"):
                sheet.cell(idx, 7).hyperlink = comparison["url"]
        for k, width in enumerate([38, 12, 9, 14, 14, 16, 37, 34], 1):
            sheet.column_dimensions[get_column_letter(k)].width = width
        for row in sheet.iter_rows():
            idx = row[0].row
            sheet.row_dimensions[idx].height = 30 if idx < 5 else 67
            for cell in row:
                dark = idx in (1, 4)
                cell.fill = PatternFill("solid", fgColor="193B4A" if dark else "EDF5F4" if idx % 2 else "FFFFFF")
                cell.font = Font(name="Sarabun", size=11, bold=idx < 5, color="FFFFFF" if dark else "153343")
                cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.freeze_panes = "B5"
        sheet.print_title_rows = "1:4"
        sheet.page_setup.orientation = "landscape"
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_area = f"A1:H{sheet.max_row}"
    scope_note = ("วิธีวัดและขอบเขตที่รวมในราคา" if any(row["status"] == "INCLUDED" for row in review["scope"])
                  else "เหตุผลที่ยังไม่รวมยอด")
    for title, rows, headers, widths in [
        ("ขอบเขตงาน", [*review["pending"], *review["scope"]],
         ("ลำดับ", "สถานะ", "รายการ", "ปริมาณ", "หน่วย", scope_note), (8, 20, 43, 14, 11, 66)),
        ("ที่มาราคา", review["prices"],
         ("ลำดับ", "ประเภท", "รายการ", "ต่อหน่วย", "หน่วย", "พื้นที่", "วันที่บันทึก", "ที่มา"),
         (8, 18, 46, 14, 10, 20, 18, 46)),
    ]:
        sheet = book.create_sheet(title)
        end = get_column_letter(len(headers))
        summary = (f"มีราคา {review['priced_count']} รายการ · รอราคา {review['pending_count']} รายการ"
                   f" · จุดตรวจนอกยอด {review['scope_open_count']} จุด · ยังไม่ใช่ราคาทั้งหลัง")
        for number, label in enumerate((title+" · ทั้งโครงการ", summary, warning), 1):
            sheet.merge_cells(start_row=number, end_row=number, start_column=1, end_column=len(headers))
            _text(sheet, number, 1, label)
        sheet.append(headers)
        for idx, entry in enumerate(rows, 1):
            status = states.get(entry["status"], "รอตรวจที่มา")
            tail = ([entry["rate"], entry["unit_label"], entry["region_label"], entry["date"], entry["supplier"]]
                    if "rate" in entry else [entry["quantity"], entry["unit_label"], entry["reason"]])
            for column, value in enumerate([idx, status, entry["name"], *tail], 1):
                if isinstance(value, str):
                    _text(sheet, idx + 4, column, value)
                elif value is not None:
                    sheet.cell(idx + 4, column, value)
            book["metadata"].append([f"{title}.{idx}", json.dumps(entry, default=str, ensure_ascii=False, sort_keys=True)])
        for k, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(k)].width = width
        for row in sheet.iter_rows():
            index = row[0].row
            dark = index in (1, 4)
            sheet.row_dimensions[index].height = 29 if index <= 4 else 50
            for cell in row:
                cell.font = Font(name="Sarabun", size=11, bold=index <= 4, color="FFFFFF" if dark else "153343")
                cell.fill = PatternFill("solid", fgColor="193B4A" if dark else ("EDF5F4" if index % 2 else "FFFFFF"))
                cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.sheet_view.showGridLines = False
        sheet.freeze_panes = "C5"
        sheet.auto_filter.ref = f"A4:{end}{sheet.max_row}"
        sheet.print_title_rows = "1:4"
        sheet.page_setup.orientation = "landscape"
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_area = f"A1:{end}{sheet.max_row}"
