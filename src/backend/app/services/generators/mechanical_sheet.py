"""Air conditioning and ventilation plans of E4, read from the units and fans frozen in the Run."""
from __future__ import annotations

import math
from collections.abc import Callable
from itertools import pairwise
from typing import Any

from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import polygonize, unary_union

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import MM_PER_M, select_plan_drawing_scale
from app.services.generators.electrical_route_sheet import _name_spot
from app.services.generators.lighting_rcp_generator import _short_room_caption
from app.services.generators.pdf_design_system import (
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.house_locator import build_house_locator_context, draw_chrome_house_locator
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.site_works_sheet import TEXT, _Labels

GAS, WATER, FAN_INK = HexColor("#6A2C91"), HexColor("#1B5FAA"), HexColor("#1F7A3D")
XY = tuple[float, float]
Mark = tuple[float, float, str, float]


def _mark(unit: dict[str, Any]) -> str:
    """The indoor unit has the number of its outdoor unit."""
    return str(unit["mark"]).replace("CU", "AC", 1)


def mechanical_pages(input_data: GeneratorInput) -> list[dict[str, Any]]:
    """One plan for each storey that has an air conditioner, a fan or an outdoor unit."""
    calc, spec = input_data.calc_results or {}, input_data.spec_json
    hvac, geometry = calc.get("hvac") or {}, (spec if isinstance(spec, dict) else {}).get("architecture_geometry") or {}
    layout = hvac.get("split_layout") or {}
    if not (layout or hvac.get("exhaust_fans")) or not geometry.get("floors"):
        return []
    devices = (calc.get("electrical") or {}).get("coordination_devices") or []
    room_floor = {str(room["id"]): room["floor_id"] for room in geometry["rooms"]}
    fans = sorted((d for d in devices if d["type"] == "ventilation_fan"),
                  key=lambda d: (str(d["floor_id"]), str(d["room_id"]), d["x_m"], d["y_m"]))
    floors = sorted(geometry["floors"], key=lambda row: row["floor_number"])
    order = {floor["id"]: index for index, floor in enumerate(floors)}
    fans.sort(key=lambda d: order[d["floor_id"]])
    numbered = [{**fan, "mark": f"VF-{index:02d}"} for index, fan in enumerate(fans, start=1)]
    pages: list[dict[str, Any]] = []
    for index, floor in enumerate(floors):
        units = [u for u in layout.get("units") or [] if room_floor[str(u["room_id"])] == floor["id"]]
        outside = [u for u in layout.get("units") or [] if u["status"] == "derived_preliminary"] if index == 0 else []
        here = [fan for fan in numbered if fan["floor_id"] == floor["id"]]
        if units or here or outside:
            pages.append({
                "kind": "mechanical", "floor": floor, "units": units, "outside": outside, "fans": here, "hvac": hvac,
                "low": -math.inf if index == 0 else float(floor["level_z_m"]),
                "high": float(floors[index + 1]["level_z_m"]) if index + 1 < len(floors) else math.inf,
                "thai": f"ปรับอากาศและระบายอากาศ ชั้น {floor['floor_number']}",
                "english": f"HVAC PLAN L{floor['floor_number']}"})
    return pages


def _pieces(page: dict[str, Any], system: str) -> tuple[list[tuple[XY, XY]], list[XY]]:
    """Level lines and vertical drops of one pipe system between this floor and the next."""
    lines: list[tuple[XY, XY]] = []
    drops: list[XY] = []
    placed = {u["id"]: u for u in [*page["units"], *page["outside"]] if u["status"] == "derived_preliminary"}
    for unit in placed.values():
        for a, b in pairwise(unit[system]["points"]):
            if math.dist(a[:2], b[:2]) > 1e-3:
                if page["low"] <= (a[2] + b[2]) / 2 < page["high"]:
                    lines.append(((a[0], a[1]), (b[0], b[1])))
            elif min(a[2], b[2]) < page["high"] and max(a[2], b[2]) > page["low"]:
                drops.append((a[0], a[1]))
    return lines, drops


def draw_mechanical_page(
    c: pdf_canvas.Canvas, page_size: tuple[float, float], input_data: GeneratorInput, page: dict[str, Any],
    *, audit_tag: str, is_prelim: bool, sheet_no: str,
) -> int:
    """Draw one storey with its tables. Returns the plan scale."""
    w, h = page_size
    portrait = h > w
    status, _, _ = humanize_status_label("preliminary" if is_prelim else "engineer_verified")
    geometry = input_data.spec_json["architecture_geometry"]
    walls = [r for r in geometry["walls"] if r["floor_id"] == page["floor"]["id"]]
    pipes = {system: _pieces(page, system) for system in ("refrigerant", "condensate")}
    spots = [(float(r[f"{k}_x_m"]), float(r[f"{k}_y_m"])) for r in walls for k in ("start", "end")]
    spots += [point for lines, _drops in pipes.values() for line in lines for point in line]
    spots += [(float(px), float(py)) for unit in page["outside"] for px, py in unit["footprint"]]
    x0, y0 = min(p[0] for p in spots), min(p[1] for p in spots)
    x1, y1 = max(p[0] for p in spots), max(p[1] for p in spots)
    plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm("A3", "portrait" if portrait else "landscape", plan_width_ratio=0.56)
    scale = select_plan_drawing_scale(
        (0.0, 0.0, (x1 - x0) * MM_PER_M, (y1 - y0) * MM_PER_M),
        viewport_width_mm=max(plan_w - 24.0, 40.0), viewport_height_mm=max(plan_h - 34.0, 40.0))
    plan, side, typo = draw_go_eng_hybrid_sheet_chrome(
        c, w, h, project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
        project_code=input_data.project_code or "-", drawing_title_th=page["thai"], drawing_title_en=page["english"],
        scale_text=f"1:{scale}", sheet_no=sheet_no, sheet_tag="A3P" if portrait else "A3L",
        status_text=status, short_ref=short_audit_ref(audit_tag), plan_width_ratio=0.56, show_side_panel=True, reserve_house_locator=True)
    loc_ctx = build_house_locator_context(input_data.spec_json, input_data.calc_results, input_data.dxf_composition)
    ac_codes = [str(u["mark"]) for u in [*page["units"], *page["outside"]] if u.get("mark")]
    draw_chrome_house_locator(
        c, page_size, loc_ctx, sheet_no=sheet_no,
        floor_number=int(page["floor"]["floor_number"]), target_codes=ac_codes,
    )
    x, y, width, height = plan
    top = draw_go_eng_view_title(c, x, y + height, page["thai"], page["english"], f"1:{scale}", typo,
                                 max_width=width - 2 * mm)
    unit_pt = MM_PER_M * mm / scale
    left = x + (width - (x1 - x0) * unit_pt) / 2
    low = y + (top - y - (y1 - y0) * unit_pt) / 2

    def at(px: float, py: float) -> XY:
        return left + (float(px) - x0) * unit_pt, low + (float(py) - y0) * unit_pt

    devices = (input_data.calc_results.get("electrical") or {}).get("coordination_devices") or []
    indoor = {str(d["room_id"]): d for d in devices if d["type"] == "air_conditioner"}
    c.saveState()
    unnamed = _draw_floor(c, (x, y, width, top - y), page, geometry, walls, pipes, indoor, at)
    c.restoreState()
    _draw_panel(c, side, typo, page, indoor, geometry, unnamed)
    return scale


def _draw_floor(
    c: pdf_canvas.Canvas, plan: tuple[float, float, float, float], page: dict[str, Any], geometry: dict[str, Any],
    walls: list[dict[str, Any]], pipes: dict[str, tuple[list[tuple[XY, XY]], list[XY]]], indoor: dict[str, dict[str, Any]],
    at: Callable[[float, float], XY],
) -> list[str]:
    x, y, width, height = plan
    labels = _Labels(c, (x + 2, y + 2, x + width - 2, y + height - 2))
    sides: dict[str, list[tuple[XY, XY]]] = {}
    c.setStrokeColor(HexColor("#A9B2BA"))
    unit_pt = at(1, 0)[0] - at(0, 0)[0]
    for wall in walls:
        a, b = (at(wall[f"{k}_x_m"], wall[f"{k}_y_m"]) for k in ("start", "end"))
        c.setLineWidth(max(1.0, float(wall["thickness_m"]) * unit_pt))
        c.line(*a, *b)
        sides.setdefault(str(wall["room_id"]), []).append((a, b))

    # The two pipes leave the room on one line. Shift the drain, so that both can be read.
    shift = {"refrigerant": 0.0, "condensate": 2.4}
    marks: list[Mark] = []
    ink: list[BaseGeometry] = []
    for unit in page["units"]:
        device = indoor.get(str(unit["room_id"]))
        if device:
            px, py = at(device["x_m"], device["y_m"])
            marks.append((px, py, _mark(unit) if unit["status"] == "derived_preliminary" else "AC", 7))
    fans: list[Mark] = [(spot[0], spot[1], fan["mark"], 5.0) for fan in page["fans"]
                        for spot in [at(fan["x_m"], fan["y_m"])]]
    bodies = [[at(*point) for point in unit["footprint"]] for unit in page["outside"]]
    for system, (lines, _drops) in pipes.items():
        ink += [LineString([[value + shift[system] for value in at(*end)] for end in line]) for line in lines]
    ink += [box(px - half, py - half, px + half, py + half) for px, py, _name, half in [*marks, *fans]]
    busy = unary_union(ink)
    font = get_pdf_font_name(bold=False)
    c.setFillColor(HexColor("#66727D"))
    c.setFont(font, TEXT)
    for room in geometry["rooms"]:
        if edges := sides.get(str(room["id"])):
            outline = unary_union([LineString(edge) for edge in edges])
            shape = max(polygonize(outline), key=lambda part: part.area, default=box(*outline.bounds))
            name = _short_room_caption(str(room["name"]))
            half = c.stringWidth(name, font, TEXT) / 2
            cx, cy = _name_spot(shape, half, busy)
            c.drawCentredString(cx, cy - 4, name)
            labels.taken.append((cx - half, cy - 7, cx + half, cy + 8))

    for system, colour in (("condensate", WATER), ("refrigerant", GAS)):
        lines, drops = pipes[system]
        off = shift[system]
        c.setStrokeColor(colour)
        c.setFillColor(white)
        c.setLineWidth(1.3 if system == "refrigerant" else 0.9)
        if system == "condensate":
            c.setDash(4, 2)
        for a, b in lines:
            (ax, ay), (bx, by) = at(*a), at(*b)
            c.line(ax + off, ay + off, bx + off, by + off)
        c.setDash()
        for spot in drops:
            px, py = at(*spot)
            c.circle(px + off, py + off, 2.2, fill=1, stroke=1)
    c.setLineWidth(1.0)
    for body, unit in zip(bodies, page["outside"], strict=True):
        path = c.beginPath()
        path.moveTo(*body[0])
        for point in body[1:]:
            path.lineTo(*point)
        path.close()
        c.setStrokeColor(GAS)
        c.setFillColor(HexColor("#EFE7F6"))
        c.drawPath(path, fill=1, stroke=1)
        px, py = at(unit["x_m"], unit["y_m"])
        marks.append((px, py, unit["mark"], max(math.dist((px, py), point) for point in body) * 0.8))
    for unit in page["units"]:
        device = indoor.get(str(unit["room_id"]))
        if device:
            px, py = at(device["x_m"], device["y_m"])
            c.setStrokeColor(GAS)
            c.setFillColor(white)
            c.rect(px - 7, py - 3.5, 14, 7, fill=1, stroke=1)
            c.line(px - 5, py - 1.2, px + 5, py - 1.2)
    c.setStrokeColor(FAN_INK)
    c.setFillColor(white)
    for px, py, _name, _half in fans:
        c.circle(px, py, 4.6, fill=1, stroke=1)
        c.line(px - 3, py - 3, px + 3, py + 3)
        c.line(px - 3, py + 3, px + 3, py - 3)
    unnamed: list[str] = []
    for px, py, _name, half in [*marks, *fans]:
        labels.hold(px, py, half)
    for px, py, name, half in [*marks, *fans]:
        try:
            labels.put(px, py, name, half)
        except ValueError:
            unnamed.append(name)
    return unnamed


def _draw_panel(
    c: pdf_canvas.Canvas, side: tuple[float, float, float, float], typo: Any, page: dict[str, Any],
    indoor: dict[str, dict[str, Any]], geometry: dict[str, Any], unnamed: list[str],
) -> None:
    sx, sy, sw, sh = side
    names = {str(room["id"]): _short_room_caption(str(room["name"])) for room in geometry["rooms"]}
    hvac = page["hvac"]
    sizes = {str(r["room_id"]): (r.get("ac_size") or {}).get("recommended_btu") for r in hvac.get("ac_rooms") or []}
    layout = hvac.get("split_layout") or {}
    cursor = sy + sh - 4
    if page["units"]:
        rows: list[tuple[str, ...]] = []
        for unit in page["units"]:
            room, placed = str(unit["room_id"]), unit["status"] == "derived_preliminary"
            lengths = [f"{unit[key]['length_m']:.2f}" if placed else "รอข้อมูล" for key in ("refrigerant", "condensate")]
            rows.append((_mark(unit) if placed else "AC", names[room], f"{sizes.get(room) or 0:,.0f}",
                         (indoor.get(room) or {}).get("circuit_id") or "–", *lengths))
        cursor = draw_go_eng_panel_table(
            c, sx, cursor, sw, section_title="เครื่องปรับอากาศในชั้นนี้",
            headers=("เครื่อง", "ห้อง", "BTU/ชม.", "วงจร", "น้ำยา (ม.)", "น้ำทิ้ง (ม.)"), rows=rows,
            col_ratios=(44, 80, 52, 42, 54, 56), right_align_cols={2, 4, 5}, font_size=TEXT, typo=typo, min_y=sy,
            require_complete=True) - 6
    if page["outside"]:
        cursor = draw_go_eng_panel_table(
            c, sx, cursor, sw, section_title="คอยล์ร้อนข้างบ้าน",
            headers=("เครื่อง", "รุ่น", "กว้าง x ลึก x สูง (มม.)", "X (ม.)", "Y (ม.)"),
            rows=[(u["mark"], u["model"], " x ".join(f"{size:g}" for size in u["size_mm"]), f"{u['x_m']:.2f}",
                   f"{u['y_m']:.2f}") for u in page["outside"]],
            col_ratios=(44, 76, 110, 44, 44), right_align_cols={3, 4}, font_size=TEXT, typo=typo, min_y=sy,
            require_complete=True) - 6
    sized = {str(row["room_id"]): row for row in hvac.get("exhaust_fans") or []}
    if page["fans"]:
        cursor = draw_go_eng_panel_table(
            c, sx, cursor, sw, section_title="พัดลมระบายอากาศในชั้นนี้",
            headers=("พัดลม", "ห้อง", "วงจร", "สูง (ม.)", "ห้องต้องการ", "ได้ (ลบ.ม./ชม.)"),
            rows=[(fan["mark"], names[str(fan["room_id"])], fan["circuit_id"] or "–", f"{fan['mounting_height_m']:.2f}",
                   f"{sized[str(fan['room_id'])]['required_m3h']:.0f}",
                   f"{sized[str(fan['room_id'])]['provided_m3h']:.0f}") for fan in page["fans"]],
            col_ratios=(44, 80, 42, 46, 62, 76), right_align_cols={3, 4, 5}, font_size=TEXT, typo=typo, min_y=sy,
            require_complete=True) - 6
    notes: list[str] = []
    if page["units"] or page["outside"]:
        notes += ["เส้นม่วงคือท่อน้ำยา เส้นประน้ำเงินคือท่อน้ำทิ้งแอร์ ลาด 1:100 วงกลมคือจุดเปลี่ยนระดับ",
                  "เส้นทั้งสองเยื้องกันในภาพเพื่อให้อ่านได้ AC และ CU เลขเดียวกันเป็นชุดเดียวกัน"]
    if page["outside"]:
        notes.append("คอยล์ร้อนวางบนฐานสูง 0.10 ม. เว้นหลัง 0.10 ข้าง 0.05 หน้า 0.35 ม. ตามคู่มือรุ่นใกล้เคียง ต้องตรวจกับรุ่นที่ซื้อ")
    if page["fans"]:
        models = " ".join(sorted({sized[str(fan["room_id"])]["fan"] for fan in page["fans"]}))
        notes.append(f"พัดลมติดผนังนอกรุ่นอ้างอิง {models} ทางลมเข้าและทับหลังเหนือช่องเจาะรอวิศวกร")
    notes += [f"{names[str(u['room_id'])]} ยังวางคอยล์ร้อนไม่ได้ {u['reason']}" for u in page["units"] if u.get("reason")]
    notes += [f"ท่อของ {u['mark']} ยังพบ {', '.join(u['structure_meets'])} ต้องเลื่อนแนว ห้ามเจาะคานหรือเสา"
              for u in page["units"] if u.get("structure_meets")]
    if layout.get("missing"):
        notes.append(f"ยังไม่วางคอยล์ร้อน {layout['missing']}")
    if unnamed:
        notes.append("ไม่มีที่ว่างเขียนรหัส " + ", ".join(unnamed))
    notes += [str(text) for text in layout.get("holds") or []]
    draw_go_eng_panel_notes(c, sx, cursor, sw, section_title="การอ่านแบบ", notes=notes, typo=typo, min_y=sy + 4)
