"""Plan, tables and open work of the site parts: bypass, tank vent, cleanouts, traps, joints and soakaway pits.

Reads the parts frozen in the Run. The priced lines of the budget count the same rows.
"""
from __future__ import annotations

import math
from itertools import pairwise
from typing import Any

from openpyxl.styles import Alignment, Font
from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import MM_PER_M, select_plan_drawing_scale
from app.services.generators.pdf_design_system import ACCENT_NAVY, INK_PRIMARY, draw_go_eng_panel_table
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.site_works_sheet import MISSING, TEXT, _draw_pipes, _half, _Labels, treatment_lines
from app.services.sanitary_site_parts import BYPASS, TANK_VENT, checked_parts
from app.services.soakaway import BOUNDARY_GAP_M, BOUNDARY_RULE, soakaway_line

PART_NAMES = {"bypass": "บายพาสปั๊ม", "tank_vent": "ท่ออากาศถังบำบัด"}
SHOWN = {"cleanout", "bypass_tee", "tank_vent", "treatment_tank", "soakaway_pit", "pump", "storage_tank"}


def trap_groups(parts: dict[str, Any]) -> list[tuple[str, int, list[str]]]:
    """Name, count and fixture tags, one row for each kind and size."""
    groups: dict[str, list[str]] = {}
    for row in parts["traps"]:
        name = f"ดักกลิ่น{row['integral']}" if row["integral"] else f"P-trap มีช่องล้าง DN{row['dn_mm']}"
        groups.setdefault(name, []).append(row["tag"])
    return [(name, len(tags), sorted(tags)) for name, tags in sorted(groups.items())]


def equipment_rows(works: dict[str, Any]) -> list[tuple[str, str, str]]:
    parts = checked_parts(works)
    assert parts is not None
    pipes = {row["id"]: row for row in works["pipes"]}
    places = {row["id"]: row for row in works["nodes"]}
    rows = []
    if line := pipes.get(BYPASS):
        rows += [(BYPASS, f"บายพาสปั๊ม BP-01 ถึง BP-02 พร้อม V-05 และ CV-02 DN{line['diameter_mm']}", f"{line['length_m']:.3f} ม.")]
    if line := pipes.get(TANK_VENT):
        rows += [(TANK_VENT, f"ท่ออากาศถังบำบัด DN{line['diameter_mm']} ปลาย VT-01 {places['VT-01']['level_m']:+.3f}",
                  f"{line['length_m']:.3f} ม.")]
    return rows + [(row["id"], f"ข้อต่ออ่อน DN{row['dn_mm']} {row['place']}", f"{row['z_m']:+.3f}")
                   for row in parts["flexible_joints"]]


def part_notes(works: dict[str, Any]) -> list[str]:
    """Everything of this set that is still open. The workbook prints the same lines."""
    parts = checked_parts(works)
    assert parts is not None
    lines = [f"{name} {count} จุด: {', '.join(tags)}" for name, count, tags in trap_groups(parts)]
    if text := soakaway_line(works):
        lines += [text, *(works["soakaway"].get("open") or [])]
    lines += [f"ยังไม่ได้ร่าง{PART_NAMES[key]}: {reason}" for key, reason in sorted(parts["missing"].items())]
    if loose := [row["id"] for row in parts["cleanouts"] if not row["place_checked"]]:
        lines.append(f"ทวนที่ตั้งฝา {', '.join(loose)} ใกล้ผนังหรือสุขภัณฑ์")
    if any(row.get("under_house") for row in works["nodes"]):
        lines.append("ข้อต่อฝัง BP-01 อยู่ใต้พื้นบ้าน ต้องทำช่องเปิดหรือย้ายแนวก่อนก่อสร้าง")
    if below := [f"{row['id']} {row['length_m']:.2f} ม." for row in parts.get("under_house") or []]:
        lines.append(f"ท่อฝังผ่านใต้บ้าน {', '.join(below)} ร้อยปลอกท่อที่ดึงเปลี่ยนได้ หรือย้ายแนวก่อนทำพื้น")
    if works.get("treatment"):
        legal = works["treatment"].get("legal_minimum_l")
        lines.append(f"ถังบำบัดขั้นต่ำตามประกาศกระทรวงมหาดไทย 2567 {legal:g} ลิตร สำหรับ {works['treatment']['occupants']:g} คน"
                     if legal else "ถังบำบัดยังไม่ได้เทียบขั้นต่ำตามประกาศกระทรวงมหาดไทย 2567")
        gap = works["treatment"]["boundary_gap_m"]
        if gap < BOUNDARY_GAP_M:
            lines.append(f"ถังบำบัดห่างแนวเขต {gap:.2f} ม. น้อยกว่า {BOUNDARY_GAP_M:g} ม. ศาลฎีกา 1607/2518 นับถังส้วมเป็นหลุมรับน้ำโสโครก"
                         f"ตาม{BOUNDARY_RULE} ต้องยืนยันตำแหน่งก่อนก่อสร้าง")
    return [*lines, *(works.get("valves") or []), *(f"รอ: {text}" for text in (*parts["holds"], *works["holds"]))]


def draw_site_parts_sheet(
    sheet: Any, c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, works: dict[str, Any],
    segments: list[Any], header: dict[str, str], is_prelim: bool, *, sheet_number: int,
) -> int:
    parts = checked_parts(works)
    assert parts is not None
    geometry = input_data.spec_json.get("architecture_geometry") or {}
    ground = min(geometry["floors"], key=lambda floor: floor["floor_number"])
    walls = [((float(r["start_x_m"]), float(r["start_y_m"])), (float(r["end_x_m"]), float(r["end_y_m"])))
             for r in geometry.get("walls") or [] if r["floor_id"] == ground["id"]]
    nodes = [n for n in works["nodes"] if n["kind"] in SHOWN]
    shown = {**works, "pipes": [p for p in works["pipes"] if p["id"] in {BYPASS, TANK_VENT, "SW-02", "SW-04"}
                                or p["system"] == "drain" and p["to"].startswith("SP-")]}
    seen = [p for leg in walls for p in leg] + [tuple(p[:2]) for row in shown["pipes"] for p in row["points"]]
    for node in nodes:
        half = float(node.get("diameter_m") or 0) / 2
        seen += [(node["x_m"] - half, node["y_m"] - half), (node["x_m"] + half, node["y_m"] + half)]
    x0, x1 = min(p[0] for p in seen), max(p[0] for p in seen)
    y0, y1 = min(p[1] for p in seen), max(p[1] for p in seen)
    pits = [n for n in nodes if n["kind"] == "soakaway_pit"]
    drains = {p["to"]: p for p in works["pipes"] if p["system"] == "drain"}

    portrait = h > w
    # The usable frame is known only after the chrome, so estimate the scale from the same viewport as the site plan.
    beside = bool(pits) and not portrait  # An upright page has room for the pits below the other tables.
    share = 0.42 if beside else 0.52
    font = get_pdf_font_name()
    frame_w, frame_h = (w - 30 * mm, h - 75 * mm)
    notes = [part for line in part_notes(works) for part in simpleSplit(line, font, TEXT, frame_w - 12 * mm)]
    band = 13 * len(notes) + 28
    scale = select_plan_drawing_scale(
        (0.0, 0.0, (x1 - x0) * MM_PER_M, (y1 - y0) * MM_PER_M),
        viewport_width_mm=(frame_w * share - 100) / mm, viewport_height_mm=(frame_h - band - 110) / mm)
    (x, y, width, height), _, typo = sheet._begin_sheet(
        c, w, h, input_data, header, title="SITE PARTS AND CLEANOUTS", sheet_code=f"SN-{sheet_number:02d}",
        is_prelim=is_prelim, show_side_panel=False, scale_text=f"1:{scale}")
    plan_w, low = width * share, y + band
    unit = MM_PER_M * mm / scale
    left = x + (plan_w - (x1 - x0) * unit) / 2
    base = low + 40 + (height - band - 80 - (y1 - y0) * unit) / 2

    def at(px: float, py: float) -> tuple[float, float]:
        return left + (px - x0) * unit, base + (py - y0) * unit

    c.saveState()
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.8)
    c.rect(x, low, plan_w, height - band, fill=0, stroke=1)
    c.setFillColor(ACCENT_NAVY)
    c.setFont(get_pdf_font_name(bold=True), 12.0)
    c.drawString(x + 8, y + height - 16, f"ผังอุปกรณ์ท่อชั้นล่างและนอกบ้าน 1:{scale}")
    c.setStrokeColor(HexColor("#A0A6AD"))
    c.setLineWidth(1.4)
    for a, b in walls:
        c.line(*at(*a), *at(*b))
    for segment in segments:
        if segment.system_class in {"drain", "soil"} and segment.floor_number == ground["floor_number"]:
            c.setStrokeColor(sheet._system_color(segment.system_class))
            c.setLineWidth(0.9)
            for a, b in pairwise(segment.points):
                c.line(*at(*a), *at(*b))
    labels = _Labels(c, (x + 4, low + 30, x + plan_w - 4, y + height - 24))
    for node in nodes:
        px, py = at(node["x_m"], node["y_m"])
        half = _half(node, unit)
        labels.hold(px, py, half)
        c.setStrokeColor(sheet._system_color(node["system"]))
        c.setFillColor(white)
        c.setLineWidth(1.4)
        if node["kind"] == "cleanout":
            c.rect(px - half, py - half, 2 * half, 2 * half, fill=1, stroke=1)
            c.line(px - half, py - half, px + half, py + half)
        else:
            c.circle(px, py, half, fill=1, stroke=1)
    _draw_pipes(sheet, c, shown, at, labels)
    for node in nodes:
        labels.put(*at(node["x_m"], node["y_m"]), node["id"], _half(node, unit))
    for row in parts["flexible_joints"]:
        labels.put(*at(row["x_m"], row["y_m"]), row["id"], 3.0)
    c.restoreState()
    sheet._draw_scale_bar(c, x + 12, low + 14, scale)

    columns = 2 if beside else 1
    table_w = (width - plan_w - 10 * columns) / columns
    table_x = x + plan_w + 10
    top = y + height - 4
    top = draw_go_eng_panel_table(
        c, table_x, top, table_w, section_title="ช่องล้างท่อ", headers=("รหัส", "ตำแหน่ง", "DN", "แกนท่อ", "ขึ้น (ม.)"),
        rows=[(r["id"], f"{r['reason']} {r['room'] or 'นอกบ้าน'}", r["dn_mm"], f"{r['axis_m'][2]:+.3f}",
               f"{r['extension_m']:.3f}") for r in parts["cleanouts"]] or [("–", "ไม่มีท่อเมนที่ต้องมีช่องล้าง", "–", "–", "–")],
        col_ratios=(46, 110, 34, 48, 46), right_align_cols={2, 3, 4}, font_size=TEXT, typo=typo, min_y=low, require_complete=True)
    top = draw_go_eng_panel_table(
        c, table_x, top - 10, table_w, section_title="บายพาส ท่ออากาศ และข้อต่ออ่อน", headers=("รหัส", "รายการ", "ยาว/ระดับ"),
        rows=equipment_rows(works) or [("–", "ยังไม่มีรายการ", "–")], col_ratios=(46, 176, 62), right_align_cols={2},
        font_size=TEXT, typo=typo, min_y=low, require_complete=True)
    if pits:
        draw_go_eng_panel_table(
            c, table_x + table_w + 10 if beside else table_x, y + height - 4 if beside else top - 10, table_w,
            section_title="บ่อซึม", headers=("บ่อ", "ท่อ", "เข้า", "ก้น", "ยาว (ม.)"),
            rows=[(n["id"], drains[n["id"]]["id"], f"{n['level_m']:+.3f}", f"{n['bottom_m']:+.3f}",
                   f"{drains[n['id']]['length_m']:.3f}") for n in pits],
            col_ratios=(44, 44, 48, 48, 50), right_align_cols={2, 3, 4}, font_size=TEXT, typo=typo, min_y=low, require_complete=True)
    c.setFillColor(ACCENT_NAVY)
    c.setFont(get_pdf_font_name(bold=True), 12.0)
    c.drawString(x + 4, low - 16, "จุดดักกลิ่นและงานที่รอ")
    c.setFillColor(INK_PRIMARY)
    c.setFont(font, TEXT)
    for index, line in enumerate(notes, 1):
        c.drawString(x + 4, low - 16 - 13 * index, line)
    return scale


def site_parts_book(book: Any, works: dict[str, Any]) -> None:
    """Same parts in BOQ-SAN. The house budget holds the prices."""
    parts = checked_parts(works)
    if parts is None:
        return
    page = book.create_sheet("อุปกรณ์ท่อนอกบ้าน")
    bold, wrap = Font(name="Sarabun", bold=True), Alignment(wrap_text=True, vertical="center")

    def line(values: tuple[Any, ...], *, title: bool = False) -> None:
        page.append(values)
        for cell in page[page.max_row]:
            cell.alignment = wrap
            if title:
                cell.font = bold
            if isinstance(cell.value, float):
                cell.number_format = "0.000"

    line(("อุปกรณ์ท่อเบื้องต้น ราคาดูงบทั้งหลัง ห้ามใช้สั่งซื้อหรือก่อสร้าง",), title=True)
    line(("รหัส", "รายการ", "ท่อ", "DN (มม.)", "X (ม.)", "Y (ม.)", "Z (ม.)", "ท่อขึ้น (ม.)"), title=True)
    for row in parts["cleanouts"]:
        x, y, z = map(float, row["axis_m"])
        line((row["id"], f"ช่องล้างท่อ {row['reason']}", row["pipe"], row["dn_mm"], x, y, z, float(row["extension_m"])))
    for row in parts["flexible_joints"]:
        line((row["id"], f"ข้อต่ออ่อน {row['place']}", row["pipe"], row["dn_mm"], float(row["x_m"]), float(row["y_m"]),
              float(row["z_m"]), "–"))
    line(())
    line(("สุขภัณฑ์", "ดักกลิ่น", "ชั้น", "DN (มม.)", "X (ม.)", "Y (ม.)"), title=True)
    for row in parts["traps"]:
        line((row["tag"], f"{row['kind']} {row['integral'] or ''}".strip(), row["floor_number"], row["dn_mm"],
              float(row["x_m"]), float(row["y_m"])))
    line(())
    for text in (*(treatment_lines(works) if works.get("treatment") else ()), *part_notes(works),
                 *(f"ยังไม่ได้ร่าง{MISSING[k]}: {v}" for k, v in sorted(works["missing"].items()))):
        line((text,))
        page.merge_cells(start_row=page.max_row, end_row=page.max_row, start_column=1, end_column=8)
        page.row_dimensions[page.max_row].height = 18 * max(2, math.ceil(len(text) / 110))
    page.merge_cells("A1:H1")
    for column, size in zip("ABCDEFGH", (14, 34, 26, 12, 12, 12, 12, 14), strict=True):
        page.column_dimensions[column].width = size
    page.freeze_panes = "A3"
