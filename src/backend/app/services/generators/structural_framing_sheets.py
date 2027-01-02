"""C4 sheets for column lines and floor framing, drawn from the frozen Civil V2 register."""
from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import Polygon, box

from app.services.calculators.civil_v2.framing_register import column_lines, floor_framing, has_framing
from app.services.generators.base import GeneratorInput
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    ARCH_FOOTING_FILL,
    BORDER_LIGHT,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.house_locator import HouseLocatorContext, draw_chrome_house_locator
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.structural_steel_sheets import draw_steel_sheet, steel_metadata, steel_sheets

Row = dict[str, Any]
LINES_PER_SHEET = 10
SEGMENTS_PER_TABLE = 18
PANELS_PER_TABLE = 14
ROWS_WITH_BAYS = 18
PLAN_RATIO = 0.58
SCALES = (50, 75, 100, 150, 200, 250)
RED = Color(0.78, 0.13, 0.10)
VOID_FILL = Color(0.93, 0.94, 0.96)
PENDING_FILL = Color(1.0, 0.95, 0.80)
ACTIONS = {"one_way": "ทางเดียว", "two_way": "สองทาง", "slab_on_ground": "วางบนดิน"}
SIDES = {"left": "ซ้าย", "right": "ขวา", "top": "บน", "bottom": "ล่าง"}
BAY_STATUS = {
    "ground": "วางบนดิน", "empty": "ไม่มีแผงพื้น", "enough": "พอตามเกณฑ์ร่าง",
    "short": "ไม่พอ ต้องแก้แบบ",
    "opening": "ผ่านขั้นต่ำ แต่ขอบช่องเปิดรอวิศวกร",
    "shape": "ผ่านขั้นต่ำ แต่รูปทรงรอวิศวกร",
}


def _font(bold: bool = False) -> str:
    return str(get_pdf_font_name(bold=bold))


def framing_sheets(geometry: Row, bundle: Row) -> list[Row]:
    """Plan and check sheets of every storey, then the column lines. Empty for older Runs."""
    if not has_framing(geometry, bundle):
        return []
    sheets: list[Row] = []
    floors = floor_framing(geometry, bundle)
    for floor in floors:
        base = f"S-07-F{floor['number']}"
        sheets.append({"id": base, "kind": "plan", "floor": floor, "axis_moves": bundle["framing"].get("axis_moves") or []})
        panels = floor["panels"]
        chunks = [panels[i:i + PANELS_PER_TABLE] for i in range(0, len(panels), PANELS_PER_TABLE)] or [[]]
        apart = len(chunks[-1]) + len(floor["bays"]) > ROWS_WITH_BAYS
        for chunk in chunks:
            last = chunk is chunks[-1]
            sheets.append({"kind": "panels", "floor": floor, "panels": chunk, "bays": last and not apart})
        if apart:
            sheets.append({"kind": "panels", "floor": floor, "panels": [], "bays": True})
        checks = [s for s in sheets if s["kind"] == "panels" and s["floor"] is floor]
        for index, sheet in enumerate(checks, start=1):
            sheet["id"] = f"{base}-T{index}"
    lines = column_lines(geometry, bundle)
    for start in range(0, len(lines), LINES_PER_SHEET):
        sheets.append({"id": f"S-14-{start // LINES_PER_SHEET + 1:02d}", "kind": "columns",
                       "lines": lines[start:start + LINES_PER_SHEET], "all_lines": lines})
    segments = [(line, segment) for line in lines for segment in line["segments"]]
    for start in range(0, len(segments), SEGMENTS_PER_TABLE):
        sheets.append({"id": f"S-14-T{start // SEGMENTS_PER_TABLE + 1}", "kind": "column_table",
                       "segments": segments[start:start + SEGMENTS_PER_TABLE], "all_lines": lines})
    # Setting out and bar details follow the number of their own sheet, S-05 before the framing plans of S-07.
    return sorted([*sheets, *steel_sheets(geometry, bundle, floors, lines)], key=lambda s: int(s["id"].split("-")[1]))


def framing_metadata(sheets: list[Row]) -> Row:
    """Identities and open review items that a reader can compare with the frozen record."""
    floors = [s["floor"] for s in sheets if s["kind"] == "plan"]
    lines: list[Row] = next((s["all_lines"] for s in sheets if s["kind"] == "columns"), [])
    return {
        "sheets": [s["id"] for s in sheets], "steel": steel_metadata(sheets),
        "column_lines": [{"grid": line["grid"], "footing": line["footing"],
                          "columns": [s["code"] for s in line["segments"]],
                          "level_gaps_m": line["level_gaps_m"]} for line in lines],
        "pedestal_volume_not_in_takeoff_m3": round(sum(line["pedestal_volume_m3"] for line in lines if not line["pedestal"]), 4),
        "floors": [{
            "floor_number": f["number"], "beams": [b["code"] for b in f["beams"]],
            "panels": [p["code"] for p in f["panels"]],
            "open_edges_m": {p["code"]: round(sum(e["length_m"] for e in p["open_edges"]), 3)
                             for p in f["panels"] if p["open_edges"]},
            "opening_edges_without_beam_m": round(sum(e["length_m"] for v in f["voids"] for e in v["open_edges"]), 3),
            "bays": {b["bay"]: b["status"] for b in f["bays"]},
            "plate_without_panel_m2": f["undesigned_m2"], "shared_concrete_m3": f["shared_concrete_m3"],
        } for f in floors],
    }


def _chrome(
    c: pdf_canvas.Canvas, data: GeneratorInput, audit_tag: str, status: str, sheet: Row,
    number: int, total: int, titles: tuple[str, str], scale: str, side: bool,
) -> Any:
    c.showPage()
    size = landscape(A3)
    c.setPageSize(size)
    return draw_go_eng_hybrid_sheet_chrome(
        c, *size, project_name=data.project_name or data.project_code or "SCAFFOLD PROJECT",
        project_code=data.project_code or "-", drawing_title_th=titles[0], drawing_title_en=titles[1],
        scale_text=scale, sheet_no=f"{sheet['id']} ({number}/{total})",
        status_text=humanize_status_label(status)[0], short_ref=short_audit_ref(audit_tag),
        sheet_tag="A3L", plan_width_ratio=PLAN_RATIO, show_side_panel=side,
    )


def draw_framing_sheet(
    c: pdf_canvas.Canvas, data: GeneratorInput, audit_tag: str, status: str,
    sheet: Row, number: int, total: int,
    *, locator_ctx: HouseLocatorContext | None = None,
    locator_receipts: list[dict[str, Any]] | None = None,
) -> None:
    draw = {"plan": _draw_plan, "panels": _draw_panels, "columns": _draw_columns,
            "column_table": _draw_column_table}.get(sheet["kind"])
    if draw is None:
        draw_steel_sheet(c, data, sheet, lambda titles, scale, side: _chrome(
            c, data, audit_tag, status, sheet, number, total, titles, scale, side))
    else:
        draw(c, data, audit_tag, status, sheet, number, total)
    if locator_ctx is not None:
        kind = sheet["kind"]
        std_note: str | None = None
        if kind in {"plan", "panels", "slab_bars"}:
            fnum = int(sheet["floor"]["number"])
            codes = [str(b["code"]) for b in sheet["floor"]["beams"][:6]]
        elif kind == "columns":
            fnum = 1
            codes = [str(seg["code"]) for ln in sheet["lines"] for seg in ln["segments"][:1]]
        elif kind == "column_table":
            fnum = 1
            codes = [str(seg["code"]) for _ln, seg in sheet["segments"][:6]]
        elif kind == "setting_out":
            fnum = 0
            codes = [str(f["code"]) for f in sheet["footings"][:6]]
        elif kind == "footing_table":
            fnum = 0
            codes = [str(f["code"]) for f in sheet["rows"][:6]]
        elif kind == "pile_table":
            fnum = 0
            codes = list(dict.fromkeys(str(item["code"]) for _pile, item in sheet["rows"]))[:6]
        elif kind == "footing_details":
            fnum = 0
            codes = [str(code) for grp in sheet["groups"] for code in grp["codes"][:2]][:6]
        elif kind == "beam_lines":
            fnum = int(sheet["lines"][0]["floor"]) if sheet["lines"] else 1
            codes = [str(sp["code"]) for ln in sheet["lines"] for sp in ln["spans"][:2]][:6]
        elif kind == "beam_table":
            fnum = int(sheet["rows"][0][0]["floor"]) if sheet["rows"] else 1
            codes = [str(sp["code"]) for _ln, sp in sheet["rows"][:6]]
        elif kind in {"stair_sections", "stair_bends"}:
            fnum = int(sheet["stair"]["frame"]["top_floor"])
            codes = sheet["stair"]["beams"][:6]
        elif kind == "column_sections":
            fnum = 1
            codes = [str(code) for sec in sheet["sections"] for code in sec["codes"][:1]][:6]
        elif kind == "bends":
            fnum = None
            codes = []
            std_note = "มาตรฐานงอเหล็ก ระยะฝัง และระยะทาบ ใช้กับโครงสร้าง ค.ส.ล. ทั้งหลัง"
        elif kind == "joints":
            fnum = 1
            codes = [
                str(pair[0]["code"])
                for pair in (sheet.get("outer"), sheet.get("inner"))
                if pair is not None
            ]
            if not codes:
                std_note = "รายละเอียดมาตรฐานรอยต่อคาน-เสาและปลายเหล็กพื้น ใช้ตามตาราง S-09-T"
        elif kind == "ring_plan":
            fnum = 99
            codes = [str(r["code"]) for r in sheet["rings"][:6]]
        elif kind == "ring_sections":
            fnum = 99
            codes = [str(code) for sec in sheet["sections"] for code in sec["codes"][:2]][:6]
        elif kind == "ring_table":
            fnum = 99
            codes = [str(r["code"]) for r in sheet["rows"][:6]]
        else:
            fnum = 1
            codes = []
        rec = draw_chrome_house_locator(
            c, landscape(A3), locator_ctx,
            sheet_no=f"{sheet['id']} ({number}/{total})",
            floor_number=fnum,
            target_codes=codes,
            standard_scope_note=std_note,
        )
        if locator_receipts is not None:
            locator_receipts.append(rec)


def _dimension(row: Row) -> str:
    return f"{row['width_mm']:g}×{row['depth_mm']:g}"


def _draw_plan(
    c: pdf_canvas.Canvas, data: GeneratorInput, audit_tag: str, status: str, sheet: Row, number: int, total: int,
) -> None:
    floor = sheet["floor"]
    points = [p for b in floor["beams"] for p in (b["start_m"], b["end_m"])]
    points += [(col["x_m"], col["y_m"]) for col in floor["columns"]]
    for shape in [floor["plate"], *(p["shape"] for p in floor["panels"])]:
        if shape is not None:
            points += [shape.bounds[:2], shape.bounds[2:]]
    x0, x1 = min(p[0] for p in points) - 0.9, max(p[0] for p in points) + 0.9
    y0, y1 = min(p[1] for p in points) - 0.9, max(p[1] for p in points) + 0.9
    room_w, room_h, _, _ = adaptive_sheet_viewport_mm("A3", "landscape", plan_width_ratio=PLAN_RATIO)
    room_w, room_h = room_w - 16.0, room_h - 26.0
    need = max((x1 - x0) * 1000 / room_w, (y1 - y0) * 1000 / room_h)
    scale = next((s for s in SCALES if need <= s), math.ceil(need))
    titles = (f"ผังคานและพื้น ชั้น {floor['number']}", f"FLOOR {floor['number']} FRAMING PLAN")
    zone, panel, typo = _chrome(c, data, audit_tag, status, sheet, number, total, titles, f"1:{scale}", True)
    left, bottom, width, height = zone
    top = draw_go_eng_view_title(c, left, bottom + height, *titles, f"1:{scale}", typo, max_width=width)
    unit = 1000 * mm / scale
    ox = left + max(2 * mm, (width - 12 * mm - (x1 - x0) * unit) / 2)
    oy = bottom + max(2 * mm, (top - bottom - 12 * mm - (y1 - y0) * unit) / 2)

    def at(x: float, y: float) -> tuple[float, float]:
        return ox + (x - x0) * unit, oy + (y - y0) * unit

    def outline(shape: Polygon, *, fill: Color | None = None, stroke: Color | None = None, line: float = 0.5) -> None:
        path = c.beginPath()
        for ring in (shape.exterior, *shape.interiors):
            for index, (x, y) in enumerate(ring.coords):
                (path.moveTo if index == 0 else path.lineTo)(*at(x, y))
            path.close()
        if fill is not None:
            c.setFillColor(fill)
        if stroke is not None:
            c.setStrokeColor(stroke)
            c.setLineWidth(line)
        c.drawPath(path, fill=int(fill is not None), stroke=int(stroke is not None), fillMode=0)

    occupied: list[Any] = []
    c.saveState()
    for shape in floor["undesigned"]:
        outline(shape, fill=PENDING_FILL)
    for item in floor["panels"]:
        if item["shape"] is not None:
            outline(item["shape"], stroke=INK_SECONDARY, line=0.35)
    if floor["plate"] is not None:
        for shape in getattr(floor["plate"], "geoms", [floor["plate"]]):
            outline(shape, stroke=INK_SECONDARY, line=1.0)
    for void in floor["voids"]:
        outline(void["shape"], fill=VOID_FILL, stroke=INK_PRIMARY, line=0.8)
        a, b, d, e = void["shape"].bounds
        c.line(*at(a, b), *at(d, e))
        c.line(*at(a, e), *at(d, b))
    for grid in floor["grids"]:
        position, name = float(grid["position_m"]), str(grid["axis_label"])
        vertical = str(grid["axis_direction"]).upper() == "X"
        a, b = (at(position, y0), at(position, y1)) if vertical else (at(x0, position), at(x1, position))
        c.setStrokeColorRGB(0.25, 0.48, 0.35)
        c.setLineWidth(0.35)
        c.setDash(3.5 * mm, 2.0 * mm)
        c.line(*a, *b)
        c.setDash()
        bx, by = (b[0], b[1] + 5 * mm) if vertical else (b[0] + 5 * mm, b[1])
        c.setStrokeColor(ACCENT_NAVY)
        c.setFillColorRGB(1, 1, 1)
        c.setLineWidth(0.6)
        c.circle(bx, by, 4.5 * mm, fill=1, stroke=1)
        c.setFillColor(INK_PRIMARY)
        c.setFont(_font(True), typo.min_label)
        c.drawCentredString(bx, by - 3.6, name)
        occupied.append(box(bx - 5 * mm, by - 5 * mm, bx + 5 * mm, by + 5 * mm))
    for beam in floor["beams"]:
        (ax, ay), (bx, by) = beam["start_m"], beam["end_m"]
        length = math.dist((ax, ay), (bx, by))
        nx, ny = (ay - by) / length * beam["width_mm"] / 2000, (bx - ax) / length * beam["width_mm"] / 2000
        c.setStrokeColorRGB(0.22, 0.30, 0.45)
        c.setLineWidth(0.9)
        for side in (-1, 1):
            c.line(*at(ax + side * nx, ay + side * ny), *at(bx + side * nx, by + side * ny))
    c.setStrokeColor(RED)
    c.setLineWidth(1.8)
    c.setDash(4, 2.5)
    for item in [*floor["panels"], *floor["voids"]]:
        for edge in item["open_edges"]:
            c.line(*at(*edge["ends_m"][0]), *at(*edge["ends_m"][1]))
    c.setDash()
    c.setFillColor(SLATE_HEADER)
    for column in floor["columns"]:
        px, py = at(column["x_m"], column["y_m"])
        w, h = max(column["width_m"] * unit, 2.5 * mm), max(column["depth_m"] * unit, 2.5 * mm)
        c.rect(px - w / 2, py - h / 2, w, h, fill=1, stroke=0)
        occupied.append(box(px - w / 2, py - h / 2, px + w / 2, py + h / 2))

    def place(lines: list[str], spots: list[tuple[float, float, int]], bold: bool, color: Color) -> bool:
        font, size = _font(bold), typo.min_label
        wide = max(c.stringWidth(line, font, size) for line in lines) / 2 + 1.5
        tall = len(lines) * size * 0.58 + 1.0
        for px, py, turn in spots:
            half_x, half_y = (tall, wide) if turn else (wide, tall)
            area = box(px - half_x, py - half_y, px + half_x, py + half_y)
            if any(area.intersects(other) for other in occupied):
                continue
            occupied.append(area)
            c.saveState()
            c.translate(px, py)
            c.rotate(turn)
            c.setFillColorRGB(1, 1, 1)
            c.rect(-wide, -tall, 2 * wide, 2 * tall, fill=1, stroke=0)
            c.setFillColor(color)
            c.setFont(font, size)
            for index, line in enumerate(lines):
                c.drawCentredString(0, tall - (index + 0.86) * size * 1.12, line)
            c.restoreState()
            return True
        return False

    # A slab can span across a beam. Draw its arrows first so that no code is crossed.
    for item in floor["panels"]:
        if item["shape"] is None:
            continue
        a, b, d, e = item["shape"].bounds
        cx, cy = at((a + d) / 2, (b + e) / 2)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.7)
        spans = {"one_way": ("X",) if d - a < e - b else ("Y",), "two_way": ("X", "Y")}.get(item["action"], ())
        for axis in spans:
            half = 0.42 * unit * ((d - a) if axis == "X" else (e - b))
            ends = [(cx - half, cy), (cx + half, cy)] if axis == "X" else [(cx, cy - half), (cx, cy + half)]
            c.line(*ends[0], *ends[1])
            for (tx, ty), way in zip(ends, (1, -1), strict=True):
                for spread in (-1, 1):
                    c.line(tx, ty, *((tx + way * 5, ty + spread * 2.5) if axis == "X"
                                     else (tx + spread * 2.5, ty + way * 5)))
    for beam in floor["beams"]:
        (ax, ay), (bx, by) = beam["start_m"], beam["end_m"]
        spots = [(*at(ax + (bx - ax) * f, ay + (by - ay) * f), 90 if abs(bx - ax) < abs(by - ay) else 0)
                 for f in (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8)]
        if not place([beam["code"]], spots, True, INK_PRIMARY if beam["passed"] else RED):
            raise ValueError(f"C4 beam label needs more drawing space: {beam['code']}")
    for void in floor["voids"]:
        a, b, d, e = void["shape"].bounds
        cx, cy = at((a + d) / 2, (b + e) / 2)
        place(["ช่องบันได"], [(cx, cy, 0), (cx, cy, 90)], True, INK_PRIMARY)
    # Slab text stays clear of the beams. Beam codes may sit on their own beam.
    for beam in floor["beams"]:
        (ax, ay), (bx, by) = beam["start_m"], beam["end_m"]
        half = beam["width_mm"] / 2000
        occupied.append(box(*at(min(ax, bx) - half, min(ay, by) - half), *at(max(ax, bx) + half, max(ay, by) + half)))
    for row_number, item in enumerate(floor["panels"], start=1):
        if item["shape"] is None:
            continue
        a, b, d, e = item["shape"].bounds
        cx, cy = at((a + d) / 2, (b + e) / 2)
        text = [item["code"], f"หนา {float(item['design']['selected_thickness_mm']):g}"]
        spots = [(cx + fx * (d - a) * unit, cy + fy * (e - b) * unit, turn)
                 for turn in ((0, 90) if d - a >= e - b else (90, 0))
                 for fx, fy in ((0, 0), (0, 0.25), (0, -0.25), (0.25, 0), (-0.25, 0))]
        fits = [(px, py, turn) for px, py, turn in spots
                if c.stringWidth(item["code"], _font(), typo.min_label) + 6 <= unit * ((e - b) if turn else (d - a))]
        # A small panel carries its row number of the panel table instead of the full code.
        near = [(cx + sx, cy + sy, 0) for sy in (0, 12, -12, 24, -24) for sx in (0, 14, -14)]
        if not (fits and place(text, fits, False, INK_PRIMARY)) and not place(
                [f"#{row_number}"], near, True, INK_PRIMARY):
            raise ValueError(f"C4 slab label needs more drawing space: {item['code']}")
    c.restoreState()

    px, py, pw, ph = panel
    rows = [[b["code"], _dimension(b), f"{b['top_m']:+.3f}", f"{b['clear_m']:.2f}",
             f"{b['concrete_m3']:.3f}" + ("" if b["passed"] else " ไม่ผ่าน")] for b in [*floor["beams"], *floor["landing_beams"]]]
    after = draw_go_eng_panel_table(
        c, px, py + ph, pw, section_title=f"คานชั้น {floor['number']} (BEAMS)",
        headers=["รหัส", "ขนาด (มม.)", "หลังคาน (ม.)", "ช่วงสุทธิ (ม.)", "คอนกรีต (ลบ.ม.)"], rows=rows, typo=typo,
        col_ratios=[0.17, 0.20, 0.21, 0.20, 0.24], font_size=typo.min_label, require_complete=True, min_y=py + 4,
    )
    open_length = sum(e["length_m"] for p in floor["panels"] for e in p["open_edges"])
    notes = [
        f"ระดับพื้นชั้น {floor['number']} {floor['level_m']:+.3f} ม. · คาน {len(rows)} ตัว · แผงพื้น {len(floor['panels'])} แผง",
        "ลูกศรบอกทิศถ่ายแรงของแผง สองลูกศรคือพื้นสองทาง ไม่มีลูกศรคือพื้นวางบนดิน ป้าย # คือเลขแถวในแผ่นตรวจ",
    ]
    if floor["landing_beams"]:
        notes.append(f"คานชานพักกลาง {', '.join(b['code'] for b in floor['landing_beams'])} อยู่ระหว่างชั้น "
                     "รับด้วยเสาบนคานคอดิน จึงไม่เขียนในผังชั้นนี้ ดูรูปตัดบันได")
    for move in sheet.get("axis_moves") or ():
        notes.append(f"แนวเสา {move['axis']} ใช้ผนังที่ {move['to_m']:.3f} ม. แทน {move['from_m']:.3f} ม. "
                     f"เสาที่ลอยพ้นผนังลดจาก {move['columns_off_wall'][0]} เหลือ {move['columns_off_wall'][1]} ต้น")
    if open_length > 0:
        notes.append("เส้นประแดงคือขอบห้องหรือขอบช่องที่ไม่มีคาน พื้นจึงถ่ายแรงข้ามไปถึงคานถัดไป ดูช่วงคานและเหล็กที่แผ่นตรวจ")
    if floor["undesigned_m2"] > 0:
        notes.append(f"พื้นสีเหลือง {floor['undesigned_m2']:.2f} ตร.ม. อยู่ในขอบพื้น แต่ยังไม่มีแผงออกแบบและไม่อยู่ในปริมาณ")
    draw_go_eng_panel_notes(c, px, after, pw, section_title="หมายเหตุ (NOTES)", notes=notes, typo=typo,
                            font_size=typo.min_label, min_y=py + 4)


def _draw_panels(
    c: pdf_canvas.Canvas, data: GeneratorInput, audit_tag: str, status: str, sheet: Row, number: int, total: int,
) -> None:
    floor = sheet["floor"]
    body, _, typo = _chrome(
        c, data, audit_tag, status, sheet, number, total,
        (f"ตรวจแนวรับและปริมาณพื้น ชั้น {floor['number']}", f"FLOOR {floor['number']} SLAB SUPPORT CHECK"), "NTS", False)
    x, y, w, h = body
    top = y + h
    order = {p["code"]: i for i, p in enumerate(floor["panels"], start=1)}
    if sheet["panels"]:
        rows = []
        for item in sheet["panels"]:
            design = item["design"]
            edges = " · ".join(f"{SIDES[e['side']]} {e['length_m']:.2f}" for e in item["open_edges"])
            if item["shape"] is None:
                edges = "ไม่มีขอบห้องให้ตรวจ"
            elif item["action"] == "slab_on_ground":
                edges = "ดินรองรับ"
            rows.append([
                f"#{order[item['code']]}", item["code"], ACTIONS[item["action"]],
                f"{float(design['lx_m']):.2f}×{float(design['ly_m']):.2f}", f"{float(design['selected_thickness_mm']):g}",
                f"{int(design['bar_diameter_mm'])}@{int(design['bar_spacing_mm'])}", ", ".join(item["beams"]) or "-",
                edges or "มีคานครบ", f"{item['void_m2']:.2f}" if item["void_m2"] else "-",
                f"{item['concrete_m3']:.3f}", f"{item['steel_kg']:.2f}",
            ])
        top = draw_go_eng_panel_table(
            c, x, top, w, section_title="แผงพื้นตามห้องและคานรอบแผง (SLAB PANELS)",
            headers=["#", "รหัส", "ชนิด", "ช่วงห้อง (ม.)", "หนา", "เหล็ก", "คานรับแรง", "ขอบไม่มีคาน (ม.)",
                     "ช่องเปิด", "ลบ.ม.", "กก."],
            rows=rows, typo=typo, col_ratios=[0.035, 0.125, 0.075, 0.095, 0.045, 0.065, 0.20, 0.17, 0.065, 0.06, 0.065],
            font_size=typo.min_label, require_complete=True, min_y=y + 4,
        )
    if not sheet["bays"]:
        return
    rows = []
    for bay in floor["bays"]:
        issued = f"{bay['issued_thickness_mm']:g} / @{bay['issued_spacing_mm']}" if "issued_spacing_mm" in bay else "-"
        need = f"{bay['required_thickness_mm']:g} / @{bay['required_spacing_mm']}" if "required_spacing_mm" in bay else "-"
        rows.append([bay["bay"], f"{bay['short_m']:.2f}×{bay['long_m']:.2f}",
                     ", ".join(f"#{order[code]}" for code in bay["panels"]) or "-", issued, need,
                     f"{bay['void_m2']:.2f}" if bay["void_m2"] else "-", BAY_STATUS[bay["status"]]])
    if rows:
        top = draw_go_eng_panel_table(
            c, x, top, w, section_title="เทียบเหล็กพื้นกับช่วงคานถึงคานจริง (BAY CHECK)",
            headers=["ช่วงกริด", "ช่วงคาน (ม.)", "แผงในช่วง", "แบบ หนา/เหล็ก", "ต้องการ หนา/เหล็ก", "ช่องเปิด ตร.ม.", "ผล"],
            rows=rows, typo=typo, col_ratios=[0.12, 0.12, 0.20, 0.13, 0.14, 0.10, 0.19],
            font_size=typo.min_label, require_complete=True, min_y=y + 4,
        )
    openings = sum(e["length_m"] for v in floor["voids"] for e in v["open_edges"])
    notes = [
        f"รวมชั้นนี้ คาน {floor['beam_concrete_m3']:.3f} ลบ.ม. พื้น {floor['slab_concrete_m3']:.3f} ลบ.ม. "
        f"เหล็กคานและพื้น {floor['steel_kg']:.2f} กก. ตรงกับ BOQ-CONC และ REBAR-SCHEDULE",
        "ขอบห้องไม่ใช่แนวรับ เหล็กพื้นใน Run ใหม่จึงคิดจากช่วงคานถึงคาน ช่องต้องการเป็นการคำนวณซ้ำเพื่อตรวจ ไม่ได้แก้ค่าใน Run",
        "เหล็กที่ผ่านขอบห้องซึ่งไม่มีคานต้องต่อเนื่อง BBS แยกความยาวตามห้อง" + (
            "และรวมระยะทาบหรือฝังปลายแล้ว รอวิศวกรยืนยันจุดต่อ" if floor["slab_laps_billed"] else
            "และยังไม่รวมระยะทาบ รอวิศวกรกำหนดจุดต่อ"),
    ]
    if floor["voids"]:
        notes.append(f"ช่องบันได {sum(v['area_m2'] for v in floor['voids']):.2f} ตร.ม. หักจากแผ่นพื้นแล้ว "
                     + (f"ขอบช่องที่ยังไม่มีคาน {openings:.2f} ม. รอวิศวกรออกแบบคานขอบ" if openings > 0 else
                        "ทุกขอบช่องมีคานรับ รอวิศวกรตรวจ"))
    if floor["undesigned_m2"] > 0:
        notes.append(f"พื้นในขอบแผ่นที่ยังไม่มีแผงออกแบบ {floor['undesigned_m2']:.2f} ตร.ม. ยังไม่อยู่ใน BOQ")
    if floor["shared_concrete_m3"] > 0:
        notes.append(f"คอนกรีตพื้นที่ซ้อนกับคานและหัวเสา {floor['shared_concrete_m3']:.3f} ลบ.ม. ยังไม่หักจากปริมาณ")
    notes.extend(_headroom_notes(floor["beams"]))
    draw_go_eng_panel_notes(c, x, top, w, section_title="หมายเหตุ (NOTES)", notes=notes, typo=typo,
                            font_size=typo.min_label, min_y=y + 2)


def _headroom_notes(beams: list[Row]) -> list[str]:
    checked = [b for b in beams if b.get("headroom")]
    low = [b for b in checked if not b["headroom"]["target_met"]]
    notes = []
    if low:
        listed = " ".join(f"{b['code']} {b['headroom']['clear_m']:.2f}/{b['headroom']['target_m']:.2f}" for b in low)
        notes.append(f"ความสูงใต้คานต่ำกว่าเป้าร่าง (ได้/เป้า ม.) {listed} ขยายหน้าคานถึงขีดของแบบร่างแล้ว "
                     "ห้ามลดความลึกโดยไม่คำนวณใหม่")
    narrow = [b["code"] for b in low if b["headroom"].get("kept_narrow_for_room_ids")]
    if narrow:
        notes.append(f"คาน {' '.join(narrow)} ติดห้องน้ำหรือครัวชั้นบน คงหน้าคานเดิมไว้เพื่อให้ท่อน้ำทิ้งลงข้างคานได้ "
                     "ถ้าต้องการสูงกว่านี้ให้ย้ายจุดท่อก่อน")
    wide = [b["code"] for b in checked if b["headroom"].get("joint_note")]
    if wide:
        notes.append(f"คานกว้างกว่าเสา {' '.join(wide)} ให้วิศวกรตรวจเหล็กที่ผ่านข้างเสาและแรงเฉือนที่จุดต่อ")
    return notes


def _draw_columns(
    c: pdf_canvas.Canvas, data: GeneratorInput, audit_tag: str, status: str, sheet: Row, number: int, total: int,
) -> None:
    lines, every = sheet["lines"], sheet["all_lines"]
    body, _, typo = _chrome(c, data, audit_tag, status, sheet, number, total,
                            ("แนวเสาตามกริด", "COLUMN LINES BY GRID"), "NTS", False)
    x, y, w, h = body
    size = typo.min_label
    base = y + 36 * mm
    head = y + h - 14 * mm
    low = min(line["footing_top_m"] - line["footing_depth_m"] for line in every) - 0.1
    high = max(line["segments"][-1]["top_m"] for line in every) + 0.25
    rise = (head - base) / (high - low)

    def level(z: float) -> float:
        return float(base + (z - low) * rise)

    marks: dict[float, str] = {}
    for line in every:
        marks.setdefault(line["footing_top_m"], "หลังฐาน")
        for segment in line["segments"]:
            if not segment["short_stub"]:
                marks.setdefault(segment["top_m"], "หัวเสา")
            marks[segment["bottom_m"]] = f"พื้นชั้น {segment['floor_number']}"
    label_w = 34 * mm
    c.saveState()
    c.setFont(_font(), size)
    last = -math.inf
    for z in sorted(marks):
        c.setStrokeColor(BORDER_LIGHT)
        c.setLineWidth(0.5)
        c.line(x + label_w, level(z), x + w, level(z))
        spot = max(level(z) + 2, last + size * 1.15)
        last = spot
        c.setFillColor(INK_PRIMARY)
        c.drawString(x, spot, f"{marks[z]} {z:+.3f}")
    step = (w - label_w) / LINES_PER_SHEET
    for index, line in enumerate(lines):
        cx = x + label_w + index * step + 7 * mm
        text = cx + 5 * mm
        c.setStrokeColor(ACCENT_NAVY)
        c.setFillColorRGB(1, 1, 1)
        c.setLineWidth(0.7)
        c.circle(cx, head + 6 * mm, 5.4 * mm, fill=1, stroke=1)
        c.setFillColor(INK_PRIMARY)
        c.setFont(_font(True), size)
        c.drawCentredString(cx, head + 6 * mm - 3.6, line["grid"])
        pad_top, pad_bottom = level(line["footing_top_m"]), level(line["footing_top_m"] - line["footing_depth_m"])
        c.setFillColor(ARCH_FOOTING_FILL)
        c.setStrokeColor(INK_PRIMARY)
        c.rect(cx - 6 * mm, pad_bottom, 12 * mm, pad_top - pad_bottom, fill=1, stroke=1)
        c.setFillColor(INK_PRIMARY)
        c.drawCentredString(cx, pad_bottom - size - 1, line["footing"])
        post = line["pedestal"]
        if line["pedestal_height_m"] > 0 and post:
            top = level(line["segments"][0]["bottom_m"])
            c.setStrokeColor(INK_PRIMARY if post["passed"] else RED)
            c.setFillColorRGB(0.92, 0.93, 0.95)
            c.rect(cx - 3.4 * mm, pad_top, 6.8 * mm, top - pad_top, fill=1, stroke=1)
            c.setStrokeColorRGB(.67, .19, .065)
            for side in (-1.5, 1.5):
                c.line(cx + side * mm, pad_bottom + 2, cx + side * mm, top)
            c.setFillColor(INK_PRIMARY)
            c.setFont(_font(), size)
            c.drawString(text, pad_top + 3, f"ตอม่อ {1000 * post['side_m']:g}")
        elif line["pedestal_height_m"] > 0:
            c.setDash(3, 2)
            c.setStrokeColor(RED)
            c.rect(cx - 3.4 * mm, pad_top, 6.8 * mm, level(line["segments"][0]["bottom_m"]) - pad_top, fill=0, stroke=1)
            c.setDash()
            c.setFillColor(RED)
            c.setFont(_font(), size)
            c.drawString(text, pad_top + 3, "ตอม่อ")
        for segment in line["segments"]:
            z0, z1 = level(segment["bottom_m"]), level(segment["top_m"])
            c.setStrokeColor(INK_PRIMARY)
            c.setFillColorRGB(0.96, 0.97, 0.98)
            c.setLineWidth(0.8)
            c.rect(cx - 2.7 * mm, z0, 5.4 * mm, z1 - z0, fill=1, stroke=1)
            c.setStrokeColorRGB(.67, .19, .065)
            for side in (-1.5, 1.5):
                c.line(cx + side * mm, z0, cx + side * mm, z1)
            main, tie = segment["main"], segment["tie"]
            words = [segment["code"], f"{segment['width_mm']:g}×{segment['depth_mm']:g}",
                     f"{main['qty']}-DB{main['size_mm']}", f"RB{tie['size_mm']}{_pitch(tie)}"]
            room = max(1, int((z1 - z0 - 4) / (size * 1.25)))
            c.setFillColor(INK_PRIMARY)
            shown = words[:room] if z1 - z0 >= size * 1.25 + 4 else words[:1]
            start = (z0 + z1) / 2 + (len(shown) / 2 - 0.8) * size * 1.25
            for row, word in enumerate(shown):
                c.setFont(_font(row == 0), size)
                c.drawString(text, start - row * size * 1.25, word)
    c.restoreState()
    pedestals = [line for line in every if line["pedestal_height_m"] > 0]
    notes = ["ความสูงตามสัดส่วน ความกว้างไม่ตามมาตราส่วน ข้อความเต็มของทุกช่วงอยู่ในตารางแผ่นถัดไป"]
    designed = [line["pedestal"] for line in pedestals if line["pedestal"]]
    if designed:
        volume = sum(p["pedestal_volume_m3"] for p in pedestals)
        failed = [post["column_label"] for post in designed if not post["passed"]]
        notes.append(
            f"ตอม่อ {len(designed)} จุด รวม {volume:.3f} ลบ.ม. อยู่ใน BOQ แล้ว เหล็กเดือยเท่าเหล็กเสาชั้นล่าง "
            "หลังฐานเริ่มใต้ท้องคานคอดินที่พาดผ่าน ระดับยังเป็นค่าสมมติ รอผลสำรวจดินและวิศวกร"
            + (f" ไม่ผ่านการตรวจ {', '.join(failed)}" if failed else ""))
    elif pedestals:
        notes.append(
            f"กรอบประแดงคือตอม่อ {len(pedestals)} จุด รวม {sum(p['pedestal_volume_m3'] for p in pedestals):.3f} ลบ.ม. "
            "ขนาดและเหล็กยังไม่ออกแบบ ยังไม่อยู่ใน BOQ และเหล็กเสาในตารางเริ่มที่ระดับพื้นชั้นล่าง")
    draw_go_eng_panel_notes(c, x, y + 29 * mm, w, section_title="หมายเหตุ (NOTES)", notes=notes, typo=typo,
                            font_size=size, min_y=y - 2)


def _pitch(tie: Row) -> str:
    remark = str(tie["remark"])
    return "@" + remark.split("@", 1)[1].removesuffix("mm") if "@" in remark else ""


def _draw_column_table(
    c: pdf_canvas.Canvas, data: GeneratorInput, audit_tag: str, status: str, sheet: Row, number: int, total: int,
) -> None:
    body, _, typo = _chrome(c, data, audit_tag, status, sheet, number, total,
                            ("ตารางเสาและความยาวเหล็ก", "COLUMN SCHEDULE"), "NTS", False)
    x, y, w, h = body
    rows = []
    for line, segment in sheet["segments"]:
        main, tie = segment["main"], segment["tie"]
        rows.append([
            line["grid"], segment["code"], segment["floor_number"], line["footing"], f"{segment['bottom_m']:+.3f}",
            f"{segment['top_m']:+.3f}", f"{segment['height_m']:.3f}", _dimension(segment),
            f"{main['qty']}-DB{main['size_mm']}", f"{tie['qty']}-RB{tie['size_mm']}{_pitch(tie)}",
            f"{main['no']} / {tie['no']}", f"{segment['lap_allowance_m']:.2f}",
            "รอวิศวกร" if segment["length_basis"] == "estimate" else
            f"{segment['embedment_m']:.3f}" if segment["embedment_m"] is not None else "-",
            f"{segment['cut_length_m']:.3f}", f"{main['weight_kg'] + tie['weight_kg']:.2f}",
        ])
    top = draw_go_eng_panel_table(
        c, x, y + h, w, section_title="เสาทุกช่วงตามกริดและชั้น (COLUMN SEGMENTS)",
        headers=["กริด", "รหัสเสา", "ชั้น", "ฐาน", "ล่าง (ม.)", "บน (ม.)", "สูง (ม.)", "หน้าตัด", "เหล็กยืน",
                 "เหล็กปลอก", "BBS", "เผื่อทาบ", "ระยะฝัง", "ยาวตัด", "กก."],
        rows=rows, typo=typo, font_size=typo.min_label, require_complete=True, min_y=y + 4,
        col_ratios=[.045, .075, .035, .045, .065, .065, .06, .075, .07, .10, .08, .065, .075, .065, .06],
    )
    lines = sheet["all_lines"]
    gaps = [f"{line['grid']} {gap:+.3f}" for line in lines for gap in line["level_gaps_m"]]
    stubs = [s["code"] for line in lines for s in line["segments"] if s["short_stub"]]
    designed = all(s["length_basis"] != "estimate" for line in lines for s in line["segments"])
    notes = [
        "ระยะทาบ class B และระยะฝังคำนวณตาม ACI 318-19 จากขนาดเหล็กและกำลังคอนกรีตของรอบนี้ ช่วงบนสุดหักระยะหุ้มหัวเสา",
        "ระยะฝังคือส่วนเหล็กเดือยในฐาน ความยาวเหล็กเดือยอยู่ในตารางเหล็กหมวดตอม่อ วิศวกรต้องยืนยันตำแหน่งทาบและปลอกช่วงปลายเสา",
    ] if designed else [
        "ยาวตัดเหล็กยืน = ความสูงช่วง + ค่าเผื่อทาบของระบบ เป็นค่าประมาณ ไม่ใช่ระยะทาบหรือระยะฝังที่ออกแบบแล้ว",
        "วิศวกรต้องยืนยันตำแหน่งและระยะทาบ ระยะฝังในฐาน เหล็กเดือยตอม่อ ขอปลาย และการถี่ปลอกช่วงปลายเสา",
    ]
    if any(line["footing_top_assumed"] for line in lines):
        notes.append("ระดับหลังฐานเป็นค่าประสานแบบเบื้องต้น รอผลสำรวจดินและวิศวกร")
    if stubs:
        notes.append(f"เสาสั้นกว่าค่าเผื่อทาบ {', '.join(stubs)} ให้วิศวกรกำหนดรายละเอียดเหล็กเฉพาะจุด")
    if gaps:
        notes.append(f"ระดับเสาระหว่างชั้นไม่ต่อกัน {', '.join(gaps)} ม. ต้องแก้ก่อนใช้แบบ")
    draw_go_eng_panel_notes(c, x, top, w, section_title="ที่มาของความยาวเหล็ก (LENGTH BASIS)", notes=notes, typo=typo,
                            font_size=typo.min_label, min_y=y + 2)
