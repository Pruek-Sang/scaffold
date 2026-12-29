"""
BOQ XLSX Generator — Bill of Quantities
=========================================
Generates 5 BOQ document types by filtering boq_items by discipline:

  1. Architecture (BOQ-ARCH)
  2. Electrical (BOQ-ELEC)
  3. Sanitary (BOQ-SAN)
  4. Concrete/Structural (BOQ-CONC)
  5. Door/Window (BOQ-DW)

Each XLSX workbook has:
  - Sheet 1: Header (project info, date, run ID)
  - Sheet 2: Line items (No., Description, Discipline, Section, Qty, Unit,
    Unit Price THB, Total THB)
  - Footer: Grand Total with discipline subtotals
  - Solar/EV rows appear only when persisted by the authoritative calculator

อ้างอิง: วสท. มาตรฐานประมาณราคา, มอก. ระบบงานประมาณราคา
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import math
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.core.money import line_total_thb, sum_thb
from app.services.calculators.quantity_evidence import civil_v2_boq_export_measurements
from app.services.calculators.structural_document import concrete_component_takeoff
from app.services.calculators.wall_surface_takeoff import wall_surface_takeoff
from app.services.electrical_clearance_review import water_axes
from app.services.electrical_route_review import routed_circuits
from app.services.generators.architectural_finish_takeoff import architectural_finish_takeoff
from app.services.generators.artifact_render import render_source_date_label
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
    required_generator_lineage,
)
from app.services.generators.electrical_route_sheet import electrical_route_book_sheet
from app.services.generators.pipe_line_sheet import line_book_sheets, line_register, valve_rows
from app.services.generators.sanitary_route_model import build_sanitary_route_model
from app.services.generators.floor_finish_codes import floor_code_rows, floor_code_sheet
from app.services.generators.site_parts_sheet import site_parts_book
from app.services.generators.site_works_sheet import site_works_sheet
from app.services.generators.thai_boq_forms import (
    PR4, add_thai_boq_forms, estimate_room_label, pending_class, pending_reason,
)
from app.services.generators.xlsx_formula_cache import cache_formula_results
from app.services.generators.workbook_serialization import write_workbook
from app.services.sanitary_site_works import drafted_site_works

logger = logging.getLogger("scaffold.generators.boq")

# ── Colour scheme (high-contrast print/Excel readable theme for BIM docs) ──
HEADER_FILL = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
HEADER_FONT = Font(name="Sarabun", bold=True, color="F8D58A", size=11)
SECTION_FILL = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
SECTION_FONT = Font(name="Sarabun", bold=True, color="0F172A", size=10)
BODY_FONT = Font(name="Sarabun", size=10, color="111827")
BODY_FONT_MUTED = Font(name="Sarabun", size=10, color="4B5563")
ALT_ROW_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
TOTAL_FONT = Font(name="Sarabun", bold=True, size=11, color="F8D58A")
TOTAL_FILL = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)

# ── XLSX cell-type safety helpers ────────────────────────────────────────────
# TD-016: read-excel-file (npm) does not support t="inlineStr".
# openpyxl writes shared strings by default, but we enforce numeric types
# to guarantee no inlineStr cells appear in output.


def _write_numeric_cell(
    ws: Any,
    row: int,
    col: int,
    value: int | float,
    number_format: str = "#,##0.00",
    font: Font | None = None,
    border: Any | None = None,
    alignment: Any | None = None,
    fill: Any | None = None,
) -> Cell:
    """Write a numeric cell with guaranteed data_type='n'.

    Prevents the TD-016 inlineStr bug by ensuring numeric values are
    written as proper Excel number cells, not string cells.
    """
    cell = ws.cell(row=row, column=col)
    cell.value = value
    cell.number_format = number_format
    # Font/border/alignment/fill applied AFTER value to avoid openpyxl
    # internal coercion that might change data_type.
    if font is not None:
        cell.font = font
    if border is not None:
        cell.border = border
    if alignment is not None:
        cell.alignment = alignment
    if fill is not None:
        cell.fill = fill
    # Post-condition: cell must be numeric type.
    # In rare cases openpyxl may coerce; catch and force.
    if cell.data_type != "n":
        cell.value = float(value)
        cell.number_format = number_format
    return cell


def _write_text_cell(
    ws: Any,
    row: int,
    col: int,
    value: str,
    font: Font | None = None,
    border: Any | None = None,
    alignment: Any | None = None,
    fill: Any | None = None,
) -> Cell:
    """Write a text cell with guaranteed data_type='s' (shared string).

    Shared strings (t='s') are safe for read-excel-file.
    We explicitly avoid inlineStr by ensuring value is str, not RichText.

    TD-016 fix: openpyxl serialises '' (empty string) as a shared-string
    entry, but on reload it reads back as value=None, data_type='inlineStr'.
    To prevent this, we skip writing the value when it is '' and only
    apply styling.  Empty cells default to data_type='n' which is safe.
    """
    cell = ws.cell(row=row, column=col)
    str_val = str(value)
    if str_val:  # non-empty → safe shared string
        cell.value = str_val
    # If str_val is '' we intentionally leave cell.value as None (default)
    # so that openpyxl keeps data_type='n' instead of producing inlineStr.
    if font is not None:
        cell.font = font
    if border is not None:
        cell.border = border
    if alignment is not None:
        cell.alignment = alignment
    if fill is not None:
        cell.fill = fill
    return cell


# ── BOQ document type definitions ──────────────────────────────────────────
BOQ_TYPES: dict[str, dict[str, Any]] = {
    "BOQ-ARCH": {
        "name": "BOQ สถาปัตยกรรม (Architecture)",
        "disciplines": ["architecture"],
    },
    "BOQ-ELEC": {
        "name": "BOQ ไฟฟ้า (Electrical)",
        "disciplines": ["electrical"],
    },
    "BOQ-SAN": {
        "name": "BOQ สุขาภิบาล (Sanitary)",
        "disciplines": ["sanitary"],
    },
    "BOQ-CONC": {
        "name": "BOQ คอนกรีต/โครงสร้าง (Concrete/Structure)",
        "disciplines": ["civil", "structural"],
    },
    "BOQ-DW": {
        "name": "BOQ ประตู-หน้าต่าง (Door/Window)",
        "disciplines": ["door_window"],
    },
}


_ALLOWED_PRICE_STATUSES = {"VERIFIED", "PROVISIONAL"}
_PROVISIONAL_SOURCE_FIELDS = {
    "supplier",
    "source_url",
    "captured_date",
    "region",
    "vat_basis",
}


def _trace_text(value: Any) -> str:
    if not isinstance(value, dict):
        return str(value or "")
    parts: list[str] = []
    for key, raw_value in sorted(value.items(), key=lambda pair: str(pair[0])):
        try:
            rendered = f"{float(raw_value):.2f}"
        except (TypeError, ValueError):
            rendered = str(raw_value)
        parts.append(f"{key}: {rendered}")
    return "; ".join(parts)


def _route_sheet(wb, register):
    """Keep projected quantities out of installed lengths and priced totals."""
    rows = register.get("rows") or []
    if not rows:
        return
    if not register.get("model_hash") or len({r["segment_id"] for r in rows}) != len(rows):
        raise ValueError("Sanitary register must have one source model and unique segments")
    sheet = wb.create_sheet("แนวท่อรอตรวจ")
    labels = {"supply": "น้ำดี", "drain": "น้ำทิ้ง", "soil": "น้ำโสโครก", "vent": "ระบายอากาศ"}
    sheet.merge_cells("A1:I1")
    _write_text_cell(sheet, 1, 1, "แนวท่อเบื้องต้น ไม่รวมในราคา ห้ามรวมระยะฉายกับระยะสามมิติหรือใช้สั่งซื้อ", font=SECTION_FONT)
    sheet.merge_cells("A2:I2")
    _write_text_cell(sheet, 2, 1, "รอตรวจระดับท้องท่อ แนวซ้อน ข้อต่อ และระยะห่างจากตู้ไฟก่อนถอดปริมาณติดตั้ง", font=BODY_FONT)
    for col, heading in enumerate(("ลำดับ", "ระบบ", "ชั้น", "วัสดุ", "ขนาด (มม.)", "ระยะฉาย (ม.)",
                                  "แนวแกนสามมิติ (ม.)", "ความลาดตามแบบ", "สถานะการวัด"), 1):
        _write_text_cell(sheet, 4, col, heading, font=SECTION_FONT)
    meta = wb["metadata"]
    _write_text_cell(meta, meta.max_row + 1, 1, "sanitary_route_model_hash")
    _write_text_cell(meta, meta.max_row, 2, register["model_hash"])
    for number, row in enumerate(rows, 1):
        index = number + 4
        level = row.get("floor")
        if row.get("from_floor") is not None and row.get("to_floor") is not None:
            level = f'{row["from_floor"]} – {row["to_floor"]}'
        sheet.cell(index, 1, number)
        for col, text in ((2, labels.get(row["system"], "รอยืนยันระบบ")), (3, level),
                          (4, row["material"]), (8, row["slope"])):
            _write_text_cell(sheet, index, col, str(text or "–"), font=BODY_FONT)
        sheet.cell(index, 5, row["diameter_mm"])
        basis = row["length_basis"]
        # Previously frozen registers contain the drawing stroke of the riser.
        # Withhold any unsourced cross-floor length, including those old rows.
        spans_floors = (row.get("from_floor") is not None and row.get("to_floor") is not None
                        and row["from_floor"] != row["to_floor"])
        if basis == "schematic_riser" or (basis == "plan_projection_only" and spans_floors):
            status = "ท่อข้ามชั้น รอระดับและแนวจริง"
        else:
            column = {"plan_projection_only": 6, "source_xyz_centerline": 7}[basis]
            sheet.cell(index, column, row["length_m"]).number_format = "0.000"
            status = "ระยะฉาย รอระดับ" if column == 6 else "แนวแกนจากพิกัด XYZ"
        grade = {
            "reverse": "แนวลาดย้อนทิศ", "below_slope": "ความลาดต่ำกว่าแบบ",
            "needs_direction": "รอทิศไหล", "needs_slope": "รอความลาด", "needs_geometry": "ตรวจจุดซ้ำ",
        }.get(row.get("grade_review"))
        panel = {
            "needs_z_over_panel": "ทับแนวตู้ไฟ รอระดับ", "axis_intersects": "แนวแกนตัดตู้ไฟ",
            "axis_above": "แนวแกนเหนือตู้ไฟ", "axis_below": "แนวแกนใต้ตู้ไฟ",
            "work_area_projection": "ทับเขตทำงานหน้าตู้ไฟ", "needs_panel": "รอยืนยันตำแหน่งตู้ไฟ",
        }.get(row.get("panel_review"))
        notes = [label for label in (status, grade, panel) if label]
        _write_text_cell(sheet, index, 9, "\n".join(notes), font=BODY_FONT,
                         alignment=Alignment(wrap_text=True, vertical="center"))
        if len(notes) > 1:
            sheet.row_dimensions[index].height = 22 * len(notes)
        _write_text_cell(meta, meta.max_row + 1, 1, f"sanitary_route_{number}")
        _write_text_cell(meta, meta.max_row, 2, row["segment_id"])
    from app.services.generators.pipe_quantities import route_quantities

    quantities = route_quantities(register)
    if quantities:
        title = len(rows) + 6
        sheet.merge_cells(start_row=title, end_row=title, start_column=1, end_column=9)
        _write_text_cell(sheet, title, 1, "สรุปแนวแกน XYZ ตามแผ่นท่อแต่ละชั้น นับท่อดิ่งที่ชั้นล่างครั้งเดียว "
                         "ใช้ตรวจแบบเท่านั้น ยังไม่รวมข้อต่อและระยะเผื่อ", font=SECTION_FONT)
        for col, heading in enumerate(("ฐาน", "System", "ชั้น", "ระบบ", "DN (มม.)", "จำนวนแนว",
                                       "XYZ (ม.)", "ความลาดตามแบบ", "สถานะ"), 1):
            _write_text_cell(sheet, title + 1, col, heading, font=SECTION_FONT)
        for index, ((level, system, dn, slope), (count, length)) in enumerate(quantities.items(), title + 2):
            for col, value in ((1, "XYZ"), (2, system), (4, labels.get(system, system)),
                               (8, slope), (9, "รอยืนยันปริมาณติดตั้งและราคา")):
                _write_text_cell(sheet, index, col, value, font=BODY_FONT)
            sheet.cell(index, 3, level)
            sheet.cell(index, 5, dn)
            sheet.cell(index, 6, count)
            sheet.cell(index, 7, length).number_format = "0.000"
    sheet.freeze_panes = "A5"
    sheet.auto_filter.ref = f"A4:I{len(rows)+4}"
    for col, width in zip("ABCDEFGHI", (10, 18, 12, 28, 16, 20, 25, 23, 48), strict=True):
        sheet.column_dimensions[col].width = width


def _wall_review_sheet(wb: Any, source: GeneratorInput, register: dict[str, Any]) -> None:
    from app.services.generators.pipe_coordination_sheet import coordination_sheets
    from app.services.generators.pipe_quantities import wall_crossings
    from app.services.generators.sanitary_route_model import build_sanitary_route_model

    geometry = source.spec_json.get("architecture_geometry") or {}
    if not register.get("designed_terminal") or not geometry.get("walls"):
        return
    # The route builder checks the frozen model hash and every axis digest.
    model = build_sanitary_route_model(source)
    axes = {}
    for seg in model.segments:
        if len(seg.points) != len(seg.elevations_m) or any(z is None for z in seg.elevations_m):
            raise ValueError(f"Missing level on {seg.segment_id}")
        axes[seg.segment_id] = [(x, y, float(z)) for (x, y), z in zip(seg.points, seg.elevations_m, strict=True)
                                if z is not None]
    if set(axes) != {row["segment_id"] for row in register["rows"]}:
        raise ValueError("Wall review and BOQ-SAN use different route inventories")
    hits = wall_crossings(geometry, axes)
    sheet = wb.create_sheet("ตรวจแนวผนัง")
    sheet.merge_cells("A1:H1")
    _write_text_cell(sheet, 1, 1, "จุดตรวจแนวแกนท่อกับผนังตามระดับจริงในแบบเบื้องต้น", font=SECTION_FONT)
    _write_text_cell(sheet, 2, 1, "แนวท่อ", font=BODY_FONT)
    sheet.cell(2, 2, len(axes))
    _write_text_cell(sheet, 2, 3, "จุดตรวจ", font=BODY_FONT)
    sheet.cell(2, 4, len(hits))
    sheet.merge_cells("A3:H3")
    _write_text_cell(sheet, 3, 1, "ตรวจเฉพาะแกนตัดกันในช่วงความสูงผนัง ใช้จุดกึ่งกลางกรณีแนวซ้อน "
                     "รอยืนยันขนาดท่อ ความหนาผนัง ช่องเปิดและปลอกก่อนเจาะ ไม่รวมในราคา", font=BODY_FONT)
    for col, title in enumerate(("ลำดับ", "รหัสแนวท่อ", "ชั้น", "X (ม.)", "Y (ม.)", "Z (ม.)",
                                 "ลักษณะที่ต้องตรวจ", "รหัสผนังต้นทาง"), 1):
        _write_text_cell(sheet, 4, col, title, font=SECTION_FONT)
    kinds = {"opening": "ตรงช่องเปิด", "wall": "ตัดแนวผนัง", "along": "ซ้อนแนวผนัง", "contact": "แตะปลายแนว"}
    for i, hit in enumerate(hits, 5):
        sheet.cell(i, 1, i - 4)
        sheet.cell(i, 3, hit["level"])
        for col, coord in enumerate(("x", "y", "z"), 4):
            sheet.cell(i, col, hit[coord]).number_format = "0.000"
        for col, value in ((2, hit["pipe"]), (7, kinds[hit["kind"]]), (8, " / ".join(hit["walls"]))):
            _write_text_cell(sheet, i, col, value, font=BODY_FONT,
                             alignment=Alignment(wrap_text=True, vertical="center"))
        sheet.row_dimensions[i].height = max(30, 34 * len(hit["walls"]))
    sheet.freeze_panes = "C5"
    sheet.auto_filter.ref = f"A4:H{len(hits) + 4}"
    coordination_sheets(wb, source, register, model, axes, hits)


def _validated_boq_rows(
    doc_code: str,
    all_items: list[dict[str, Any]],
    *,
    allow_unpriced_only: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str, float]:
    """Validate persisted BOQ truth before any workbook cells are written."""
    allowed = set(BOQ_TYPES[doc_code]["disciplines"])
    for item in all_items:
        system = str(item.get("system") or "").lower()
        discipline = str(item.get("discipline") or "").lower()
        if (
            system.startswith("solar") or system == "ev"
        ) and discipline != "electrical":
            raise ValueError("Solar/EV BOQ rows must belong to electrical discipline")

    selected = [
        dict(item)
        for item in all_items
        if str(item.get("discipline") or "").lower() in allowed
    ]
    if not selected and not allow_unpriced_only:
        raise ValueError(
            f"{doc_code} has no persisted rows for its discipline allowlist"
        )

    normalized: list[dict[str, Any]] = []
    independent_total = 0.0
    for index, item in enumerate(selected, start=1):
        label = str(item.get("description") or item.get("item") or f"row {index}")
        discipline = str(item.get("discipline") or "").lower()
        raw_quantity = item.get("quantity")
        if raw_quantity is None:
            raise ValueError(f"{label} has invalid quantity")
        try:
            quantity = float(raw_quantity)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} has invalid quantity") from exc
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError(f"{label} quantity must be finite and greater than zero")
        unit = str(item.get("unit") or "").strip()
        if not unit:
            raise ValueError(f"{label} has no quantity unit")

        source_table = str(item.get("source_table") or "").strip()
        source_id = str(item.get("source_id") or "").strip()
        evidence_id = str(item.get("quantity_evidence_id") or "").strip()
        trace = item.get("quantity_trace")
        if not evidence_id and not (source_table and source_id) and not trace:
            raise ValueError(f"{label} has no quantity evidence")

        snapshot = item.get("price_snapshot")
        if not isinstance(snapshot, dict) or not snapshot:
            raise ValueError(f"{label} has no price snapshot")
        source_ids = snapshot.get("quantity_source_ids")
        if source_ids is not None and (not isinstance(source_ids, list) or not source_ids
                or any(not isinstance(identity, str) or not identity for identity in source_ids)
                or len(set(source_ids)) != len(source_ids)):
            raise ValueError(f"{label} has invalid quantity source identities")
        status = str(snapshot.get("price_source_status") or "").upper()
        if status not in _ALLOWED_PRICE_STATUSES:
            raise ValueError(
                f"{label} price status {status or 'MISSING'} is not acceptable"
            )
        raw_unit_price = item.get("unit_price_thb")
        if raw_unit_price is None:
            raise ValueError(f"{label} has invalid unit price")
        try:
            unit_price = float(raw_unit_price)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} has invalid unit price") from exc
        if not math.isfinite(unit_price) or unit_price <= 0:
            raise ValueError(f"{label} unit price must be greater than zero")
        snapshot_price = snapshot.get("unit_price")
        if (
            snapshot_price is not None
            and abs(float(snapshot_price) - unit_price) > 0.005
        ):
            raise ValueError(f"{label} price snapshot does not match the BOQ row")

        source_meta = snapshot.get("source_meta")
        if not isinstance(source_meta, dict):
            source_meta = {}
        else:
            source_meta = dict(source_meta)
        if status == "PROVISIONAL":
            missing = sorted(
                field
                for field in _PROVISIONAL_SOURCE_FIELDS
                if not source_meta.get(field)
            )
            if missing:
                raise ValueError(
                    f"{label} provisional price source is missing {', '.join(missing)}"
                )
            source_status = str(source_meta.get("status") or status).upper()
            if source_status != status:
                raise ValueError(
                    f"{label} provisional source status does not match its snapshot"
                )
            # The immutable snapshot status is authoritative.  Mirror it into
            # source_meta so legacy persisted rows and every rendered artifact
            # expose one complete provenance shape without inventing a status.
            source_meta["status"] = status
            snapshot = {**snapshot, "source_meta": source_meta}

        amount = line_total_thb(quantity, unit_price)
        raw_declared_amount = item.get("total_price_thb")
        if raw_declared_amount is None:
            raise ValueError(f"{label} has invalid Amount")
        try:
            declared_amount = float(raw_declared_amount)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} has invalid Amount") from exc
        if not math.isfinite(declared_amount) or abs(declared_amount - amount) > 0.01:
            raise ValueError(f"{label} Amount does not equal Quantity x Unit Price")

        # Project-wide quantities use a room row for storage compatibility.
        # The workbook must describe their actual scope and source.
        trace_source = evidence_id or f"{source_table}:{source_id}"
        trace_text = (
            f"ระดับโครงการ | PROJECT-WIDE · {trace_source}"
            if snapshot.get("trace_scope") == "project_wide"
            else _trace_text(trace or trace_source)
        )
        normalized.append(
            {
                **item,
                "price_snapshot": snapshot,
                "description": label,
                "discipline": discipline,
                "section": str(item.get("section") or "general"),
                "quantity": quantity,
                "unit": unit,
                "unit_price_thb": unit_price,
                "total_price_thb": amount,
                "price_source_status": status,
                "price_source": str(
                    source_meta.get("source_url")
                    or source_meta.get("supplier")
                    or snapshot.get("price_book_item_id")
                    or "verified catalog snapshot"
                ),
                "trace_text": trace_text,
            }
        )
        independent_total = sum_thb((independent_total, amount))

    # One presentation order drives both visible rows and their signed readback.
    by_section: dict[str, list[dict[str, Any]]] = {}
    for item in normalized:
        by_section.setdefault(item["section"], []).append(item)
    normalized = [item for section_items in by_section.values() for item in section_items]

    truth_payload = [
        {
            "discipline": item["discipline"],
            "section": item["section"],
            "description": item["description"],
            "quantity": item["quantity"],
            "unit": item["unit"],
            "unit_price_thb": item["unit_price_thb"],
            "total_price_thb": item["total_price_thb"],
            "price_source_status": item["price_source_status"],
            "quantity_trace": item["trace_text"],
            "quantity_evidence_id": item.get("quantity_evidence_id"),
            **({"quantity_source_ids": item["price_snapshot"]["quantity_source_ids"]}
               if "quantity_source_ids" in item["price_snapshot"] else {}),
        }
        for item in normalized
    ]
    # DB row order is not a semantic property of a BOQ. Canonicalize the
    # complete truth rows before hashing so identical design runs keep the
    # same truth hash while the workbook may retain its presentation order.
    canonical_truth_payload = sorted(
        truth_payload,
        key=lambda row: json.dumps(
            row,
            sort_keys=True,
            separators=(",", ":"),
        ),
    )
    truth_hash = hashlib.sha256(
        json.dumps(
            canonical_truth_payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return normalized, truth_payload, truth_hash, independent_total


def _scope_notes(doc_code: str, data: GeneratorInput) -> tuple[str, ...]:
    """Visible measurement boundaries only. Never add these values to priced lines."""
    if doc_code == "BOQ-ARCH":
        walls = (data.spec_json.get("architecture_geometry") or {}).get("walls") or []
        missing = sum(1 for wall in walls if not isinstance(wall, dict)
                      or not str(wall.get("wall_type_code") or "").strip())
        if missing:
            return (f"งานก่อผนัง · ยังไม่ระบุชนิดผนัง {missing} จาก {len(walls)} ช่วง "
                    "ต้องตรวจแนวร่วมและช่องเปิดก่อนถอดปริมาณ ห้ามใช้พื้นที่ฉาบหรือทาสีแทนพื้นที่ก่อ",)
    if doc_code != "BOQ-CONC":
        return ()
    civil = data.calc_results.get("civil") or {}
    foundations = (civil.get("civil_v2") or {}).get("foundations") or []
    if not foundations:
        return ()
    areas: dict[str, float] = {}
    for footing in foundations:
        code = str(footing.get("footing_code") or "").strip() if isinstance(footing, dict) else ""
        area = footing.get("formwork_area_m2") if isinstance(footing, dict) else None
        if (not code or code in areas or isinstance(area, bool) or not isinstance(area, (int, float))
                or not math.isfinite(area) or area < 0):
            return ("แบบหล่อฐานราก · ข้อมูลรายฐานไม่ครบหรือซ้ำ ต้องตรวจรายการก่อนรวมพื้นที่",)
        areas[code] = float(area)
    total = math.fsum(areas.values())
    return (
        f"แบบหล่อฐานราก {len(areas)} ฐาน · พื้นที่ตามผลคำนวณ {total:,.3f} ตร.ม. แยกจากแบบหล่อคานคอดิน "
        "ตรวจวิธีหล่อและรายการที่รวมราคาแล้วก่อนใช้งาน ตัวเลขนี้ไม่เพิ่มยอดเงิน",
    )


class BOQGenerator(BaseGenerator):
    """Generate BOQ XLSX for a single discipline group."""

    def __init__(self, doc_code: str) -> None:
        if doc_code not in BOQ_TYPES:
            raise ValueError(f"Unknown BOQ type: {doc_code}")
        self._doc_code = doc_code
        self._type_info = BOQ_TYPES[doc_code]

    def document_code(self) -> str:
        return self._doc_code

    def document_name(self) -> str:
        return str(self._type_info["name"])

    def file_format(self) -> str:
        return "xlsx"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate a BOQ XLSX workbook."""
        lineage = required_generator_lineage(input_data)
        v2_takeoff, unpriced_v2 = (
            civil_v2_boq_export_measurements(input_data.calc_results, input_data.spec_json, input_data.boq_items)
            if self._doc_code == "BOQ-CONC" else (None, [])
        )
        from app.services.generators.estimate_scope import PRICE_PENDING_LABEL, pending_finishes, pending_items
        pending = list(unpriced_v2)
        if self._doc_code == "BOQ-ARCH":
            pending.extend(pending_items(input_data.spec_json, "architecture",
                                         (input_data.calc_results.get("boq") or {}).get("items") or []))
        if self._doc_code in {"BOQ-ELEC", "BOQ-DW"}:
            pending.extend(pending_items(input_data.spec_json, self._type_info["disciplines"][0]))
        filtered_items, truth_payload, truth_hash, independent_total = (
            _validated_boq_rows(
                self._doc_code,
                input_data.boq_items,
                allow_unpriced_only=bool(pending),
            )
        )
        wb = Workbook()
        wb.calculation.fullCalcOnLoad = True
        wb.calculation.forceFullCalc = True
        wb.calculation.calcMode = "auto"
        ws = wb.active
        ws.title = self._doc_code
        ws.sheet_properties.tabColor = "1A1A2E"

        # ── Hidden metadata sheet (DoD §4.2) ─────────────────────────────
        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )
        ws_meta = wb.create_sheet("metadata")
        ws_meta.sheet_state = "hidden"
        _write_text_cell(ws_meta, 1, 1, "audit_tag")
        _write_text_cell(ws_meta, 1, 2, header["audit_tag"])
        for row, (key, value) in enumerate(lineage.items(), start=2):
            _write_text_cell(ws_meta, row, 1, key)
            _write_text_cell(ws_meta, row, 2, value)
        _write_text_cell(ws_meta, 5, 1, "generated_at")
        _write_text_cell(ws_meta, 5, 2, header["generated_at"])
        _write_text_cell(ws_meta, 10, 1, "boq_truth_status")
        # The truth check covers priced rows. Without one it has proved no price.
        truth_status = "PASS" if truth_payload else "PRICE_PENDING"
        _write_text_cell(ws_meta, 10, 2, truth_status)
        _write_text_cell(ws_meta, 11, 1, "boq_truth_hash")
        _write_text_cell(ws_meta, 11, 2, truth_hash)
        _write_text_cell(ws_meta, 12, 1, "boq_truth_independent_total_thb")
        _write_numeric_cell(ws_meta, 12, 2, independent_total)
        _write_text_cell(ws_meta, 13, 1, "boq_truth_payload_json")
        _write_text_cell(
            ws_meta,
            13,
            2,
            json.dumps(truth_payload, sort_keys=True, separators=(",", ":")),
        )
        _write_text_cell(ws_meta, 14, 1, "boq_truth_schema")
        _write_text_cell(ws_meta, 14, 2, "scaffold.boq.truth.v1")
        if v2_takeoff is not None:
            _write_text_cell(ws_meta, 15, 1, "civil_v2_takeoff")
            _write_text_cell(ws_meta, 15, 2, json.dumps(v2_takeoff, sort_keys=True))

        # ── Sheet 1: Header ──────────────────────────────────────────────

        _write_text_cell(
            ws,
            1,
            1,
            "SCAFFOLD — Bill of Quantities",
            font=Font(name="Sarabun", bold=True, size=14, color="F8D58A"),
            fill=HEADER_FILL,
        )
        _write_text_cell(
            ws,
            2,
            1,
            self.document_name(),
            font=Font(name="Sarabun", bold=True, size=11, color="1E293B"),
        )
        _write_text_cell(ws, 3, 1, f"Project: {header['project_name']}", font=BODY_FONT)
        _write_text_cell(ws, 4, 1, f"Code: {header['project_code']}", font=BODY_FONT)
        _write_text_cell(
            ws, 5, 1, f"{render_source_date_label()}: {header['generated_at']}", font=BODY_FONT
        )
        _write_text_cell(
            ws, 6, 1, f"Audit: {header['audit_tag']}", font=BODY_FONT_MUTED
        )

        # Keep the selected draft basis visible without moving editable price
        # cells or introducing a second, payable line for the panel.
        basis = input_data.spec_json.get("preliminary_basis") or {}
        region = basis.get("region") or {}
        panel = (input_data.calc_results.get("electrical") or {}).get("preliminary_panel") or {}
        if self._doc_code in {"BOQ-ELEC", "BOQ-ARCH"} and self.is_preliminary(input_data.spec_json) and basis:
            notes = []
            if (region.get("label_th") and region.get("material_factor") and region.get("labor_factor")
                    and input_data.spec_json.get("preliminary_price_book")):
                notes.append(f"PRELIMINARY · {region['label_th']} · ค่าวัสดุ × {region['material_factor']:.2f}"
                             f" · ค่าแรง × {region['labor_factor']:.2f} · ใช้เฉพาะรายการประมาณการ")
            if (self._doc_code == "BOQ-ELEC" and panel.get("status") == "derived_preliminary"
                    and panel.get("profile") == basis.get("panel_profile") and panel.get("source_sha256")
                    and panel["source_sha256"] == basis.get("sha256")):
                panel_id = input_data.calc_results["electrical"].get("panel_id")
                if panel_id and panel.get("model") and panel.get("system"):
                    notes.append(f"{panel_id} · {panel['model']} · {panel['system']} · รอยืนยันอุปกรณ์จริง")
            if notes:
                ws.merge_cells("A7:K7")
                ws.row_dimensions[7].height = 21 * len(notes)
                _write_text_cell(ws, 7, 1, "\n".join(notes), font=BODY_FONT,
                                 alignment=Alignment(wrap_text=True, vertical="center"))

        # ── Sheet 2: Line items ──────────────────────────────────────────
        start_row = 8
        # PRELIMINARY stamp when LOD < 300 (shifts start_row down by 1)
        if self.is_preliminary(input_data.spec_json):
            _write_text_cell(
                ws,
                start_row,
                1,
                "*** PRELIMINARY — ยังไม่ได้รับรองโดยวิศวกร ***",
                font=Font(name="Sarabun", bold=True, size=14, color="FF6B6B"),
                alignment=Alignment(horizontal="left"),
            )
            ws.merge_cells(
                start_row=start_row, start_column=1, end_row=start_row, end_column=11
            )
            start_row += 1  # Shift headers down

        # Determine if any BOQ item has traceability info — add a "Trace" column
        headers_list = [
            "No.",
            "Item Description",
            "Discipline",
            "Section",
            "Quantity",
            "Unit",
            "Unit Price (THB)",
            "Amount (THB)",
            "Price Status",
            "Price Source",
            "Quantity Trace",
        ]

        for col_idx, hdr in enumerate(headers_list, 1):
            _write_text_cell(
                ws,
                start_row,
                col_idx,
                hdr,
                font=HEADER_FONT,
                fill=HEADER_FILL,
                alignment=Alignment(horizontal="center"),
                border=THIN_BORDER,
            )

        from app.services.generators.estimate_review import attach_estimate_review, estimate_review

        review: dict[str, Any] | None = None
        if (input_data.calc_results.get("boq") or {}).get("items") and input_data.spec_json.get("architecture_geometry"):
            review = estimate_review(input_data)
            if review["conflicts"] or review["unmatched_ids"]:
                raise ValueError("BOQ quantity and price decisions disagree with the frozen source")
        references = {row["ref"]: row["regional_reference"] for row in (review or {}).get("pending", [])
                      if row["ref"] and "regional_reference" in row}

        # Write items
        row = start_row + 1
        first_data_row = row
        grand_total = 0.0
        formula_results_by_cell: dict[str, float | str] = {}
        section_subtotals: dict[str, float] = {}
        current_section = ""

        # Group priced and pending items stably by section so each section
        # banner appears once (never interleaved when pending rows span sections).
        grouped_sections: dict[str, list[dict[str, Any]]] = {}
        for item in (*filtered_items, *pending):
            grouped_sections.setdefault(str(item["section"]), []).append(item)
        ordered_items = [
            item
            for section_rows in grouped_sections.values()
            for item in section_rows
        ]

        for idx, item in enumerate(ordered_items, 1):
            desc = item["description"]
            section = item["section"]
            # S2: Ensure minimum quantity of 1 for items that appear in the BOQ.
            # Zero-quantity items in a real BOQ are schema artifacts — no item
            # should appear in a Bill of Quantities with a zero count.
            qty = item["quantity"]
            unit = item["unit"]
            unit_price = item["unit_price_thb"]
            total_price = item["total_price_thb"]
            disc = item["discipline"]

            # Determine column count (9 if trace enabled, else 8)

            # Section break
            if section != current_section:
                current_section = section
                _write_text_cell(
                    ws,
                    row,
                    1,
                    f"--- {section} ---",
                    font=SECTION_FONT,
                    fill=SECTION_FILL,
                )
                for c in range(2, 12):
                    ws.cell(row=row, column=c).fill = SECTION_FILL
                row += 1

            if item.get("unpriced"):
                central = (references.get(item.get("quantity_evidence_id"))
                           if (input_data.spec_json.get("hip_quantity_review_version") == 1
                               or input_data.spec_json.get("muji_quantity_review_version") == 1) else None)
                price_note = (f"CENTRAL_REFERENCE · {central['code']} · รอราคาโครงการ" if central else
                              f"{pending_class(item)} · {pending_reason(item)}")
            else:
                price_note = item["price_source"]
            values_list: list[Any] = [
                idx,
                desc,
                disc,
                section,
                qty,
                unit,
                unit_price,
                None,
                item["price_source_status"],
                price_note,
                item["trace_text"],
            ]
            row_fill = ALT_ROW_FILL if idx % 2 == 0 else None
            for col_idx, val in enumerate(values_list, 1):
                if col_idx == 8:
                    formula_cell = ws.cell(row=row, column=8)
                    formula_cell.value = (
                        f'=IF(ISNUMBER(G{row}),ROUND(E{row}*G{row},2),"{PRICE_PENDING_LABEL}")'
                        if item.get("unpriced") else f"=ROUND(E{row}*G{row},2)"
                    )
                    formula_results_by_cell[f"H{row}"] = PRICE_PENDING_LABEL if item.get("unpriced") else total_price
                    formula_cell.number_format = "#,##0.00"
                    formula_cell.font = BODY_FONT
                    formula_cell.border = THIN_BORDER
                    formula_cell.alignment = Alignment(horizontal="right")
                    if row_fill is not None:
                        formula_cell.fill = row_fill
                    continue
                # Numeric columns: 1(No.), 5(Quantity), 7(Unit Price), 8(Total)
                # String columns: 2(Description), 3(Discipline), 4(Section), 9(Trace)
                is_numeric_col = col_idx in (1, 5, 7)
                if is_numeric_col and isinstance(val, (int, float)):
                    _write_numeric_cell(
                        ws,
                        row,
                        col_idx,
                        val,
                        number_format=(
                            "#,##0.0000" if v2_takeoff is not None and col_idx == 5 and unit == "m3"
                            else "#,##0.00" if col_idx >= 5 else "#,##0"
                        ),
                        font=BODY_FONT,
                        border=THIN_BORDER,
                        fill=row_fill,
                        alignment=Alignment(
                            horizontal="right" if col_idx >= 5 else "center"
                        ),
                    )
                elif not (col_idx == 7 and item.get("unpriced")):
                    _write_text_cell(
                        ws,
                        row,
                        col_idx,
                        str(val) if val is not None else "",
                        font=BODY_FONT,
                        border=THIN_BORDER,
                        fill=row_fill,
                        alignment=Alignment(
                            horizontal="right" if col_idx >= 5 else "left"
                        ),
                    )

            # A pending row adds no amount. A section without one price has no subtotal at all.
            if not item.get("unpriced"):
                grand_total = sum_thb((grand_total, total_price))
                section_subtotals[section] = sum_thb(
                    (section_subtotals.get(section, 0.0), total_price)
                )
            row += 1

        # Footer: Grand Total
        row += 1
        _write_text_cell(ws, row, 1, "", font=BODY_FONT)
        row += 1
        _write_text_cell(
            ws,
            row,
            7,
            "Grand Total (THB / Baht)",
            font=TOTAL_FONT,
            fill=TOTAL_FILL,
            alignment=Alignment(horizontal="right"),
        )
        # Use Excel SUM formula for the grand total (validator requires formulas)
        total_col_letter = "H"
        last_data_row = row - 1
        amounts = f"{total_col_letter}{first_data_row}:{total_col_letter}{last_data_row}"
        formula = (f"=SUM({amounts})" if filtered_items
                   else f'=IF(COUNT({amounts})=0,"{PRICE_PENDING_LABEL}",SUM({amounts}))')
        formula_cell = ws.cell(row=row, column=8)
        formula_cell.value = formula
        formula_results_by_cell[f"H{row}"] = grand_total if filtered_items else PRICE_PENDING_LABEL
        formula_cell.number_format = "#,##0.00"
        formula_cell.font = TOTAL_FONT
        formula_cell.fill = TOTAL_FILL

        # Disclaimer & scope disclosure
        concrete_takeoff = (
            concrete_component_takeoff(input_data.calc_results.get("civil") or {}, lineage=lineage)
            if self._doc_code == "BOQ-CONC" and v2_takeoff is None else None
        )
        wall_takeoff = (
            wall_surface_takeoff(input_data.spec_json.get("architecture_geometry"), lineage=lineage)
            if self._doc_code == "BOQ-ARCH" else None
        )
        finish_takeoff = architectural_finish_takeoff(input_data) if self._doc_code == "BOQ-ARCH" else None
        source_price_status = {
            identity: item["price_source_status"]
            for item in truth_payload for identity in item.get("quantity_source_ids", [])
        }
        priced_grade_beams = any(item["section"] == "grade_beam_concrete" for item in truth_payload)
        priced_grade_formwork = any(item["section"] == "grade_beam_formwork" for item in truth_payload)
        net_support_ids = {identity for item in truth_payload if item["section"] in {"footing_concrete", "column_concrete"}
                           for identity in item.get("quantity_source_ids", [])}
        row += 2
        _write_text_cell(ws, row, 1, self.get_disclaimer(), font=BODY_FONT_MUTED)
        scope_notes = {
            "BOQ-CONC": (
                "Frozen Civil V2 net concrete and scheduled reinforcement. UNPRICED rows show measured quantities "
                "and are excluded from the direct cost. "
                + ("Grade-beam form facing and labor cover the two formed sides. " if priced_grade_formwork else "")
                + "Other formwork, excavation and temporary works are separate."
                if v2_takeoff is not None else
                "Priced preliminary scope covers calculated floor slabs"
                + (", net modeled support concrete and placement" if net_support_ids else "")
                + (", grade-beam concrete and placement" if priced_grade_beams else "")
                + (", and grade-beam form facing and labor" if priced_grade_formwork else "")
                + ". Measured rows marked UNPRICED carry quantities only. Stairs, framing and shoring for formwork, reinforcing steel and other beam details "
                "require separate takeoff. See STR-CALC, C4 Foundation Plan and REBAR-SCHEDULE."
            ),
            "BOQ-ARCH": (
                "Scope Disclosure (Partial Preliminary Takeoff): Subtotal covers the rows with a Run price snapshot. "
                "Wall faces and source-bound finish areas below carry quantities only. Masonry assemblies and "
                "prices need separate evidence (see BOQ-DW, A2, A6, E3 and A7)."
            ),
        }
        if self._doc_code in scope_notes:
            row += 1
            _write_text_cell(ws, row, 1, scope_notes[self._doc_code], font=BODY_FONT_MUTED)

        if self._doc_code == "BOQ-CONC" and v2_takeoff is None:
            concrete_price_status = {
                identity: item["price_source_status"]
                for item in truth_payload if item["unit"] == "m3" for identity in item.get("quantity_source_ids", [])
            }
            row += 2
            concrete_title = "Concrete geometry takeoff" if priced_grade_beams else "Concrete geometry takeoff · unpriced"
            _write_text_cell(ws, row, 2, concrete_title, font=SECTION_FONT)
            row += 1
            if concrete_takeoff and concrete_takeoff["rows"]:
                volume_note = ("Foundations and columns shown gross; generated grade beams measured between support faces"
                               if any("quantity_basis" in item for item in concrete_takeoff["rows"])
                               else "Gross component volumes before joint deductions")
                _write_text_cell(ws, row, 2, volume_note, font=BODY_FONT_MUTED)
                for component in concrete_takeoff["rows"]:
                    row += 1
                    _write_text_cell(ws, row, 2, component["description"], font=BODY_FONT)
                    _write_numeric_cell(ws, row, 5, component["quantity_m3"], number_format="#,##0.000")
                    _write_text_cell(ws, row, 6, "m3", font=BODY_FONT)
                    price_label = ("NET PRICED ABOVE" if component["source_id"] in net_support_ids else
                                   concrete_price_status.get(component["source_id"], "UNPRICED"))
                    _write_text_cell(ws, row, 9, price_label, font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 11, component["source_table"], font=BODY_FONT_MUTED)
            else:
                _write_text_cell(ws, row, 2, "Source-bound component quantities unavailable", font=BODY_FONT_MUTED)
            if concrete_takeoff:
                for message in concrete_takeoff["missing_sources"]:
                    row += 1
                    _write_text_cell(ws, row, 2, message, font=BODY_FONT_MUTED)
                _write_text_cell(ws_meta, 15, 1, "concrete_geometry_takeoff_manifest_hash")
                _write_text_cell(ws_meta, 15, 2, concrete_takeoff["source_manifest_hash"])
                for index, component in enumerate(concrete_takeoff["rows"], start=16):
                    _write_text_cell(ws_meta, index, 1, "concrete_geometry_takeoff_component")
                    _write_text_cell(ws_meta, index, 2, json.dumps(component, ensure_ascii=False, sort_keys=True))

            from app.services.calculators.preliminary_boq import GRADE_BEAM_FORMWORK_CODE

            support_register = [entry for entry in input_data.spec_json.get("preliminary_boq_parameter_register") or []
                                if "solid_takeoff" in entry]
            if support_register:
                row += 2
                _write_text_cell(ws, row, 2, "Support concrete volume reconciliation", font=SECTION_FONT)
                row += 1
                for column, heading in enumerate(("Section", "Bottom (m)", "Top (m)", "Gross (m3)",
                                                  "Deduction (m3)", "Net BOQ (m3)", "Price status", "Source ID"), start=2):
                    _write_text_cell(ws, row, column, heading, font=BODY_FONT)
                for entry in support_register:
                    solid = entry["solid_takeoff"]
                    row += 1
                    _write_text_cell(ws, row, 2, entry["section"], font=BODY_FONT)
                    for column, value in enumerate((solid["bottom_z_m"], solid["top_z_m"], solid["gross_m3"],
                                                    solid["deduction_m3"], entry["quantity"]), start=3):
                        _write_numeric_cell(ws, row, column, value, number_format="#,##0.000")
                    _write_text_cell(ws, row, 8, entry["price_status"], font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 9, entry["source_ids"][0], font=BODY_FONT_MUTED)

            unpriced_formwork = [
                entry for entry in input_data.spec_json.get("preliminary_boq_parameter_register") or []
                if entry.get("catalog_code") == GRADE_BEAM_FORMWORK_CODE and entry.get("price_status") == "UNPRICED"
            ]
            if unpriced_formwork:
                row += 2
                _write_text_cell(ws, row, 2, "Grade-beam form facing · unpriced", font=SECTION_FONT)
                for entry in unpriced_formwork:
                    row += 1
                    _write_text_cell(ws, row, 2, "วัสดุผิวแบบและค่าแรงทำแบบหล่อคานคอดิน", font=BODY_FONT)
                    _write_numeric_cell(ws, row, 5, entry["quantity"], number_format="#,##0.000")
                    _write_text_cell(ws, row, 6, "m2", font=BODY_FONT)
                    _write_text_cell(ws, row, 9, "UNPRICED", font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 10, entry["basis"], font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 11, entry["source_ids"][0], font=BODY_FONT_MUTED)

        if self._doc_code == "BOQ-ARCH":
            row += 2
            _write_text_cell(ws, row, 2, "Wall finish geometry · unpriced", font=SECTION_FONT)
            row += 1
            if not wall_takeoff or not wall_takeoff["rows"]:
                _write_text_cell(ws, row, 2, "Wall face geometry unavailable", font=BODY_FONT_MUTED)
            else:
                _write_text_cell(
                    ws, row, 2, "Nominal source wall faces after modeled openings, before junction and finish deductions.",
                    font=BODY_FONT_MUTED,
                )
                if wall_takeoff["unbound_opening_ids"]:
                    row += 1
                    _write_text_cell(ws, row, 2, "Unbound openings require source review before measuring wall faces.")
                row += 1
                for column, label in (
                    (2, "Room"), (3, "Floor"), (4, "Wall face"), (5, "Net quantity"), (6, "Unit"),
                    (9, "Price status"), (10, "Finish or source finding"), (11, "Source wall ID"),
                ):
                    _write_text_cell(ws, row, column, label, font=SECTION_FONT, fill=SECTION_FILL)
                _write_text_cell(ws_meta, 15, 1, "wall_surface_takeoff_geometry_sha256")
                _write_text_cell(ws_meta, 15, 2, wall_takeoff["source_geometry_sha256"])
                for index, surface in enumerate(wall_takeoff["rows"], start=16):
                    row += 1
                    _write_text_cell(ws, row, 2, surface["room"], font=BODY_FONT)
                    if type(surface["floor_number"]) is int:
                        _write_numeric_cell(ws, row, 3, surface["floor_number"], number_format="0")
                    _write_text_cell(ws, row, 4, surface["face"], font=BODY_FONT)
                    if surface["net_area_m2"] is not None:
                        _write_numeric_cell(ws, row, 5, surface["net_area_m2"], number_format="#,##0.000")
                        _write_text_cell(ws, row, 6, "m2", font=BODY_FONT)
                    _write_text_cell(ws, row, 9, surface["price_status"], font=BODY_FONT_MUTED)
                    finding = "; ".join(surface["findings"]) or surface["finish_code"] or "Finish not specified"
                    _write_text_cell(ws, row, 10, finding, font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 11, surface["wall_id"], font=BODY_FONT_MUTED)
                    _write_text_cell(ws_meta, index, 1, "wall_surface_takeoff_row")
                    _write_text_cell(ws_meta, index, 2, json.dumps(surface, ensure_ascii=False, sort_keys=True))
                for index, separation in enumerate(wall_takeoff["separate_wall_links"], start=16 + len(wall_takeoff["rows"])):
                    _write_text_cell(ws_meta, index, 1, "wall_surface_takeoff_separate_wall_link")
                    _write_text_cell(ws_meta, index, 2, json.dumps(separation, sort_keys=True))

        if wall_takeoff and wall_takeoff["wall_assembly_volumes"]:
            row += 2
            wall_title = "Modeled wall assembly volumes" if source_price_status else "Modeled wall assembly volumes · unpriced"
            _write_text_cell(ws, row, 2, wall_title, font=SECTION_FONT)
            row += 1
            _write_text_cell(ws, row, 2, ("Overlap counted once. Net volume deducts modeled openings. "
                "Separating masonry, finishes and structural inserts requires assembly details."), font=BODY_FONT_MUTED)
            row += 1
            for column, label in (
                (2, "Quantity"), (3, "Floor"), (4, "Gross volume"), (5, "Net volume"),
                (6, "Unit"), (9, "Price status"), (10, "Modeled opening volume"), (11, "Source floor ID"),
            ):
                _write_text_cell(ws, row, column, label, font=SECTION_FONT, fill=SECTION_FILL)
            for assembly in wall_takeoff["wall_assembly_volumes"]:
                row += 1
                _write_text_cell(ws, row, 2, "Modeled wall assembly", font=BODY_FONT)
                if type(assembly["floor_number"]) is int:
                    _write_numeric_cell(ws, row, 3, assembly["floor_number"], number_format="0")
                if assembly["net_volume_m3"] is not None:
                    for column, key in ((4, "gross_volume_m3"), (5, "net_volume_m3"), (10, "opening_volume_m3")):
                        _write_numeric_cell(ws, row, column, assembly[key], number_format="#,##0.000")
                    _write_text_cell(ws, row, 6, "m3", font=BODY_FONT)
                price_status = "PRICED ABOVE" if all(
                    identity in source_price_status for identity in assembly["wall_ids"]
                ) else assembly["price_status"]
                _write_text_cell(ws, row, 9, price_status, font=BODY_FONT_MUTED)
                _write_text_cell(ws, row, 11, assembly["floor_id"], font=BODY_FONT_MUTED)
                for finding in assembly["findings"]:
                    row += 1
                    _write_text_cell(ws, row, 2, finding, font=BODY_FONT_MUTED)
                metadata_row = ws_meta.max_row + 1
                _write_text_cell(ws_meta, metadata_row, 1, "wall_assembly_volume_row")
                _write_text_cell(ws_meta, metadata_row, 2, json.dumps(assembly, sort_keys=True))

        if finish_takeoff is not None:
            row += 2
            finish_title = "Ceiling and roof finish areas" if source_price_status else "Ceiling and roof finish areas · unpriced"
            _write_text_cell(ws, row, 2, finish_title, font=SECTION_FONT)
            if finish_takeoff["rows"]:
                row += 1
                for column, label in (
                    (2, "Finish or covering"), (3, "Floor"), (4, "Material"), (5, "Area"), (6, "Unit"),
                    (9, "Price status"), (10, "Measurement basis"), (11, "Finish or roof ID"),
                ):
                    _write_text_cell(ws, row, column, label, font=SECTION_FONT, fill=SECTION_FILL)
            for finish in finish_takeoff["rows"]:
                row += 1
                _write_text_cell(ws, row, 2, f"{finish['kind']} · {finish['label']}", font=BODY_FONT)
                if "floor_number" in finish:
                    _write_numeric_cell(ws, row, 3, finish["floor_number"], number_format="0")
                _write_text_cell(ws, row, 4, finish["material_ref"], font=BODY_FONT)
                _write_numeric_cell(ws, row, 5, finish["area_m2"], number_format="#,##0.000")
                _write_text_cell(ws, row, 6, "m2", font=BODY_FONT)
                _write_text_cell(ws, row, 9, source_price_status.get(finish["source_id"], finish["price_status"]), font=BODY_FONT_MUTED)
                _write_text_cell(ws, row, 10, finish["basis"], font=BODY_FONT_MUTED)
                _write_text_cell(ws, row, 11, finish["source_id"], font=BODY_FONT_MUTED)
                metadata_row = ws_meta.max_row + 1
                _write_text_cell(ws_meta, metadata_row, 1, "architectural_finish_takeoff_row")
                _write_text_cell(ws_meta, metadata_row, 2, json.dumps(finish, ensure_ascii=False, sort_keys=True))
            for finding in finish_takeoff["findings"]:
                row += 1
                _write_text_cell(ws, row, 2, finding, font=BODY_FONT_MUTED)

        if self._doc_code == "BOQ-ARCH":
            from app.services.calculators.wall_datum_source import measure_wall_head_contact, read_wall_head_assemblies

            geometry = input_data.spec_json.get("architecture_geometry")
            heads = read_wall_head_assemblies(geometry) if isinstance(geometry, dict) else []
            if heads:
                assert isinstance(geometry, dict)
                walls_by_id = {wall["id"]: wall for wall in geometry["walls"]}
                head_price_status = {identity: item["price_source_status"] for item in truth_payload
                                     if item["section"] == "wall_head_joint" for identity in item["quantity_source_ids"]}
                contact_by_wall = {entry["wall_id"]: entry["contact_takeoff"]
                                   for entry in input_data.spec_json.get("preliminary_wall_head_parameter_register", [])
                                   if "contact_takeoff" in entry}
                row += 2
                _write_text_cell(ws, row, 2, "Wall head joints · unpriced envelope geometry", font=SECTION_FONT)
                for head in heads:
                    contact = contact_by_wall.get(head["wall_id"])
                    if contact is not None and contact != measure_wall_head_contact(walls_by_id[head["wall_id"]], head):
                        raise ValueError("WALL_HEAD_SOURCE: BOQ contact differs from the frozen wall and slab")
                    row += 1
                    _write_text_cell(ws, row, 2, head["assembly_code"], font=BODY_FONT)
                    _write_numeric_cell(ws, row, 5, head["nominal_void_volume_m3"], number_format="#,##0.000")
                    _write_text_cell(ws, row, 6, "m3", font=BODY_FONT)
                    _write_text_cell(ws, row, 9, "UNPRICED", font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 10, "Nominal joint envelope; engineer review pending", font=BODY_FONT_MUTED)
                    _write_text_cell(ws, row, 11, head["wall_id"], font=BODY_FONT_MUTED)
                    metadata_row = ws_meta.max_row + 1
                    _write_text_cell(ws_meta, metadata_row, 1, "wall_head_assembly")
                    _write_text_cell(ws_meta, metadata_row, 2, json.dumps(head, ensure_ascii=False, sort_keys=True))
                    if contact is not None:
                        row += 1
                        _write_text_cell(ws, row, 2, "Wall head · length beneath slab", font=BODY_FONT)
                        _write_numeric_cell(ws, row, 5, contact["covered_length_m"], number_format="#,##0.000")
                        _write_text_cell(ws, row, 6, "m", font=BODY_FONT)
                        _write_text_cell(ws, row, 9, head_price_status.get(head["wall_id"], "UNPRICED"), font=BODY_FONT_MUTED)
                        _write_text_cell(ws, row, 10, "Projected slab contact length. Lateral restraints priced separately.",
                                         font=BODY_FONT_MUTED)
                        _write_text_cell(ws, row, 11, head["wall_id"], font=BODY_FONT_MUTED)
            wall_register = input_data.spec_json.get("preliminary_wall_parameter_register") or {}
            ceiling_register = input_data.spec_json.get("preliminary_ceiling_parameter_register") or []
            boq_register = input_data.spec_json.get("preliminary_boq_parameter_register") or []
            wall_parameters = wall_register.get("parameters") or []
            wall_findings = wall_register.get("findings") or []
            if wall_parameters or ceiling_register or wall_findings or boq_register:
                row += 2
                _write_text_cell(ws, row, 2, "Preliminary catalog parameter register", font=SECTION_FONT)
                row += 1
                _write_text_cell(
                    ws, row, 2,
                    f"Wall defaults: {len(wall_parameters)}. Wall source gaps: {len(wall_findings)}. "
                    f"Ceiling defaults: {len(ceiling_register)}. Engineer review required.",
                    font=BODY_FONT_MUTED,
                )
                for key, entries in (
                    ("preliminary_wall_parameter", wall_parameters),
                    ("preliminary_wall_finding", wall_findings),
                    ("preliminary_ceiling_parameter", ceiling_register),
                    ("preliminary_boq_parameter", boq_register),
                ):
                    for entry in entries:
                        metadata_row = ws_meta.max_row + 1
                        _write_text_cell(ws_meta, metadata_row, 1, key)
                        _write_text_cell(ws_meta, metadata_row, 2, json.dumps(entry, ensure_ascii=False, sort_keys=True))

            insulation = input_data.spec_json.get("architecture", {}).get("above_ceiling_insulation", [])
            if insulation:
                by_id = {source_id: entry for entry in boq_register
                         for source_id in entry.get("source_ids") or []}
                row += 2
                _write_text_cell(ws, row, 2, "ฉนวนเหนือฝ้าเฉพาะห้องอยู่อาศัยใต้หลังคา", font=SECTION_FONT)
                for region in insulation:
                    row += 1
                    _write_text_cell(ws, row, 2, region["room_name"], font=BODY_FONT)
                    _write_numeric_cell(ws, row, 5, region["net_area_m2"], number_format="#,##0.000")
                    _write_text_cell(ws, row, 6, "m²", font=BODY_FONT)
                    reg_entry = by_id.get(region["id"], {})
                    price_status = reg_entry.get("price_status", "UNPRICED")
                    unit_rate = reg_entry.get("unit_price_thb")
                    _write_text_cell(ws, row, 9, price_status, font=BODY_FONT_MUTED)
                    reference_rate = region["reference_material_thb_per_roll"] / region["reference_roll_area_m2"]
                    if isinstance(unit_rate, (int, float)) and unit_rate > 0:
                        note_txt = (
                            f"DURAONE 75 mm · ราคารวมติดตั้ง {unit_rate:.2f} บาท/ตร.ม. "
                            f"(วัสดุอ้างอิง {reference_rate:.2f} บาท/ตร.ม. · {price_status})"
                        )
                    else:
                        note_txt = f"DURAONE 75 mm · ค่าวัสดุอ้างอิง {reference_rate:.2f} บาท/ตร.ม."
                    _write_text_cell(ws, row, 10, note_txt, font=BODY_FONT_MUTED)
                    meta_row = ws_meta.max_row + 1
                    _write_text_cell(ws_meta, meta_row, 1, "above_ceiling_insulation")
                    _write_text_cell(ws_meta, meta_row, 2, json.dumps(region, ensure_ascii=False, sort_keys=True))

        # Column widths
        ws.column_dimensions["A"].width = 6
        ws.column_dimensions["B"].width = 50
        ws.column_dimensions["C"].width = 16
        ws.column_dimensions["D"].width = 18
        ws.column_dimensions["E"].width = 12
        ws.column_dimensions["F"].width = 8
        ws.column_dimensions["G"].width = 16
        ws.column_dimensions["H"].width = 16
        ws.column_dimensions["I"].width = 16
        ws.column_dimensions["J"].width = 45
        ws.column_dimensions["K"].width = 45

        measured_rows = [*pending, *pending_finishes(wall_takeoff, finish_takeoff, source_price_status, pending)]
        form_caches = add_thai_boq_forms(
            wb, title=self.document_name(), header=header, items=filtered_items, all_items=input_data.boq_items,
            rooms={str(room["id"]): estimate_room_label(room) for room in input_data.rooms if room.get("id")},
            measured=measured_rows, whole_house=self._doc_code == "BOQ-ARCH",
            scope_notes=_scope_notes(self._doc_code, input_data),
            references=references,
            budget=(review or {}).get("boq_budget"),
        )
        floor_codes: list[dict[str, Any]] = []
        if self._doc_code == "BOQ-ARCH" and review is not None and input_data.spec_json.get("unbilled_work_version"):
            floor_codes = floor_code_rows(input_data.rooms, [*input_data.boq_items, *pending])
            floor_code_sheet(wb, floor_codes, {
                str(room["id"]): estimate_room_label(room) for room in input_data.rooms if room.get("id")})
        if self._doc_code == "BOQ-SAN":
            register = (input_data.calc_results.get("sanitary") or {}).get("route_measurements") or {}
            _route_sheet(wb, register)
            _wall_review_sheet(wb, input_data, register)
            site_works = drafted_site_works(register)
            if register.get("designed_terminal"):
                if lines := line_register(register, build_sanitary_route_model(input_data)):
                    line_book_sheets(wb, register, lines, valve_rows(site_works, input_data.spec_json.get("boq_budget")))
            if site_works:
                site_works_sheet(wb, site_works)
                site_parts_book(wb, site_works)
        if self._doc_code == "BOQ-ELEC":
            electrical = input_data.calc_results.get("electrical") or {}
            if routed_circuits(electrical):
                electrical_route_book_sheet(
                    wb, electrical, input_data.spec_json["architecture_geometry"], water_axes(input_data))
        if self._doc_code == "BOQ-CONC":
            from app.services.generators.roof_support_sheets import roof_support_book_sheet

            roof_support_book_sheet(wb, input_data)
        ws.sheet_state = "hidden"
        if self._doc_code != "BOQ-ELEC":
            from app.services.generators.xlsx_design_system import apply_xlsx_design_system

            for sheet in wb.worksheets:
                if sheet.sheet_state == "hidden" or sheet.title == "metadata":
                    continue
                # Preserve all values, formulas, and Thai BOQ form structure while
                # applying unified Sarabun typography, print fitToWidth=1, and auto-fit widths.
                header_idx = None
                for r_probe in range(1, min(sheet.max_row or 0, 15) + 1):
                    row_vals = [str(sheet.cell(row=r_probe, column=c_i).value or "") for c_i in range(1, min(sheet.max_column or 0, 10) + 1)]
                    if any(tok in " ".join(row_vals) for tok in ("รายการ", "ลำดับ", "Description", "Item")):
                        header_idx = r_probe
                        break
                apply_xlsx_design_system(
                    sheet,
                    header_row=7 if sheet.title == PR4 else header_idx,
                    preserve_widths=sheet.title == PR4,
                    title_rows=(1,),
                    landscape=True,
                )
        if review is not None:
            attach_estimate_review(wb, review, self._doc_code == "BOQ-ARCH", form_caches,
                                   disciplines=self._type_info["disciplines"])
        # Write to bytes
        buf = io.BytesIO()
        write_workbook(wb, buf)
        content = cache_formula_results(buf.getvalue(), {self._doc_code: formula_results_by_cell, **form_caches})

        metadata: dict[str, Any] = {
            **lineage,
            "header": header,
            "item_count": len(filtered_items) + len(pending),
            "pending_measurement_count": len(measured_rows),
            "grand_total_thb": grand_total,
            "section_subtotals": section_subtotals,
            "boq_truth_status": truth_status,
            "priced_item_count": len(filtered_items),
            "boq_truth_hash": truth_hash,
            "boq_truth_independent_total_thb": independent_total,
            **({"civil_v2_takeoff": v2_takeoff} if v2_takeoff is not None else {}),
            **({"concrete_geometry_takeoff": concrete_takeoff} if concrete_takeoff else {}),
            **({"wall_surface_takeoff": wall_takeoff} if wall_takeoff else {}),
            **({"architectural_finish_takeoff": finish_takeoff} if finish_takeoff else {}),
            **({"floor_codes": floor_codes} if floor_codes else {}),
        }

        return GeneratorResult(
            document_code=self._doc_code,
            document_name=self.document_name(),
            file_format="xlsx",
            content=content,
            file_size_bytes=len(content),
            metadata=metadata,
        )


# ── Convenience factory functions ──────────────────────────────────────────


async def generate_arch_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Architecture BOQ."""
    gen = BOQGenerator("BOQ-ARCH")
    return await gen.generate(input_data)


async def generate_elec_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Electrical BOQ."""
    gen = BOQGenerator("BOQ-ELEC")
    return await gen.generate(input_data)


async def generate_san_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Sanitary BOQ."""
    gen = BOQGenerator("BOQ-SAN")
    return await gen.generate(input_data)


async def generate_concrete_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Concrete/Structural BOQ."""
    gen = BOQGenerator("BOQ-CONC")
    return await gen.generate(input_data)


async def generate_door_window_boq(input_data: GeneratorInput) -> GeneratorResult:
    """Generate Door/Window BOQ."""
    gen = BOQGenerator("BOQ-DW")
    return await gen.generate(input_data)
