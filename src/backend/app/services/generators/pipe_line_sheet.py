"""Line list of the house pipes: one mark on the plan, in the table and in BOQ-SAN.

Lengths, supports and fittings come from the register frozen in the Run. Nothing here
moves a pipe, adds a quantity or enters the price.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from itertools import pairwise, product
from typing import Any

from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A3
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, box

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import MM_PER_M
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    SheetTypography,
    draw_go_eng_panel_table,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pipe_quantities import takeoff_floor
from app.services.generators.sanitary_route_model import (
    SanitaryRoom,
    SanitaryRouteModel,
    SanitarySegment,
    _assign_display_ids,
)

TEXT = 10.0
# Points for the marks around the pipes, and for the title, scale bar and frame of a view.
MARK_W, MARK_H, FRAME_H = 100.0, 44.0, 66.0
REACHES = (9, 16, 26, 38, 52, 70, 92, 120, 160, 210)
SCALES = (20, 25, 30, 40, 50, 60, 75, 100)
# One sheet for each system of a floor, so that a 2 m bathroom stays readable with every mark.
SHEETS = (("น้ำทิ้งและโสโครก", ("drain", "soil")), ("น้ำดี", ("supply",)), ("ท่ออากาศ", ("vent",)))
SYSTEMS = {"supply": "น้ำดี", "drain": "น้ำทิ้ง", "soil": "น้ำโสโครก", "vent": "ท่ออากาศ"}
KINDS = {"elbow": "ข้องอ", "tee": "สามทาง", "branch_assembly": "ชุดแยกหลายทาง", "wye": "วาย 45° พร้อมข้องอ 45°", "coupling": "ข้อต่อตรง",
         "reducer": "ข้อลด", "hanger": "ที่แขวนท่อแนวราบ", "vertical_guide": "ตัวรัดท่อแนวดิ่ง"}
ENDS = {"toward main stack": "ท่อดิ่งหลัก", "toward septic/tank": "ถังบำบัด", "from main supply": "เมนน้ำดี",
        "toward roof vent": "ท่ออากาศ", "to preliminary roof terminal": "ปลายหลังคา",
        "vertical riser": "ข้ามชั้น"}
MISSING = "ข้อมูลวาล์วประจำสุขภัณฑ์ ชนิดวาล์ว ปลอกท่อและวัสดุกันไฟยังไม่มี ต้องเพิ่มก่อนสั่งซื้อ"


def route_marks(model: SanitaryRouteModel) -> dict[str, str]:
    """Printed mark of every route. A riser keeps one mark on both of its floors."""
    marks = {seg.segment_id: seg.display_id for seg in model.segments}
    risers = [replace(seg, floor_number=None) for seg in model.segments if seg.is_interfloor_riser and seg.elevations_m]
    if risers:
        marks |= {seg.segment_id: seg.display_id for seg in _assign_display_ids([], risers)[1]}
    if len(set(marks.values())) != len(model.segments) or not all(marks.values()):
        raise ValueError("Pipe marks are missing or repeated")
    return marks


def line_register(register: dict[str, Any], model: SanitaryRouteModel) -> list[dict[str, Any]]:
    """One row per route in the order of BOQ-SAN. Empty when the Run has no complete XYZ register."""
    rows = register.get("rows") or []
    if not rows or not register.get("designed_terminal") or any(
            row.get("length_basis") != "source_xyz_centerline" or row.get("missing_z") != 0 for row in rows):
        return []
    marks = route_marks(model)
    segments = {seg.segment_id: seg for seg in model.segments}
    if {row["segment_id"] for row in rows} != segments.keys() or len(rows) != len(segments):
        raise ValueError("Line list and BOQ-SAN use different routes")
    tags = {fixture.fixture_id: fixture.display_id for fixture in model.fixtures}
    parts = register.get("accessories")
    owned = [(part["ref"], part_owner(part, rows)) for part in parts or []]
    lines = []
    for number, row in enumerate(rows, 1):
        seg = segments[row["segment_id"]]
        levels = [float(z) for z in seg.elevations_m if z is not None]
        if len(levels) != len(seg.points):
            raise ValueError(f"Missing level on {seg.segment_id}")
        lines.append({
            "number": number, "mark": marks[seg.segment_id], "segment_id": seg.segment_id, "system": row["system"],
            "material": row["material"], "dn_mm": row["diameter_mm"], "floor": takeoff_floor(row),
            "riser": seg.is_interfloor_riser, "length_m": row["length_m"], "slope": row.get("slope"),
            "z_start_m": levels[0], "z_end_m": levels[-1],
            "serves": tags.get(seg.fixture_id or "") or ENDS.get(seg.direction_label, seg.direction_label),
            "supports": None if parts is None else owned.count(("pipe_support", seg.segment_id)),
            "fittings": None if parts is None else owned.count(("pipe_fitting", seg.segment_id)),
        })
    return lines


def part_owner(part: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    """A fitting joins several pipes. Count it once, on the pipe listed first in BOQ-SAN."""
    for row in rows:
        if row["segment_id"] in part["pipe_ids"]:
            return str(row["segment_id"])
    raise ValueError(f"Unknown pipe for {part['id']}")


UNPRICED = "ยังไม่มีราคา"


def valve_rows(works: dict[str, Any] | None, budget: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Place the drafted valves on the site pipes that carry them, in the direction of flow.

    The price note reads the budget of the same Run, so the table and the budget cannot disagree.
    """
    if not works or not works.get("valves"):
        return []
    pipes = {pipe["id"]: pipe for pipe in works["pipes"]}
    drafted = re.findall(r"C?V-\d+", " ".join(works["valves"]))
    priced = {row["ref"]: row["total_price_thb"] for row in (budget or {}).get("items") or []}
    rows = []
    for mark, kind, pipe_id, end in (
        ("V-01", "วาล์วหลังมิเตอร์", "SW-02", 0), ("V-02", "วาล์วเข้าถังพร้อมลูกลอย", "SW-02", -1),
        ("V-03", "วาล์วออกถัง", "SW-03", 0), ("V-04", "วาล์วหลังปั๊ม", "SW-04", 0),
        ("CV-01", "เช็ควาล์วหลังปั๊ม", "SW-04", 0),
        ("V-05", "วาล์วบายพาส ปกติปิด", "SW-05", -1), ("CV-02", "เช็ควาล์วบายพาส", "SW-05", -1),
    ):
        if mark in {"V-05", "CV-02"} and mark not in drafted and pipe_id not in pipes:
            continue  # A Run without a pump bypass
        pipe = pipes.get(pipe_id)
        if mark not in drafted or pipe is None:
            raise ValueError(f"Drafted valve {mark} has no pipe")
        rows.append({"mark": mark, "kind": kind, "system": "supply", "pipe": pipe_id, "dn_mm": pipe["diameter_mm"],
                     # The budget allows one valve in and one out for each tank.
                     "tank_allowance": mark in {"V-02", "V-03"},
                     "price": "อยู่ในงบเผื่อวาล์วถัง" if mark in {"V-02", "V-03"} else
                     f"ราคาอ้างอิง {priced[ref]:,.2f} บาท" if (ref := f"site_valve.{mark}") in priced else UNPRICED,
                     "flow": f"{pipe['from']} ไป {pipe['to']}", "xyz_m": tuple(pipe["points"][end])})
    if len(drafted) != len(rows):
        raise ValueError("A drafted valve is not in the valve table")
    return rows


def part_totals(register: dict[str, Any], lines: list[dict[str, Any]], floor: int | None = None) -> list[tuple[str, int, str]]:
    """Pieces by kind with the sizes that make up each count."""
    floors = {line["segment_id"]: line["floor"] for line in lines}
    counts: dict[str, Counter[str]] = {}
    for part in register.get("accessories") or []:
        if floor is None or floors[part_owner(part, register["rows"])] == floor:
            size = "/".join(str(dn) for dn in sorted(set(part["sizes_mm"]), reverse=True))
            counts.setdefault(part["kind"], Counter())[size] += 1
    if unknown := counts.keys() - KINDS.keys():
        raise ValueError(f"Unknown pipe part {sorted(unknown)}")
    return [(KINDS[kind], counts[kind].total(), " · ".join(
        f"DN{size} {count}" for size, count in sorted(counts[kind].items(), key=lambda item: int(item[0].split("/")[0]))))
        for kind in KINDS if kind in counts]


def pipe_totals(lines: list[dict[str, Any]]) -> list[tuple[str, int, float]]:
    groups: dict[tuple[str, int], list[float]] = {}
    for line in lines:
        groups.setdefault((line["material"], line["dn_mm"]), []).append(line["length_m"])
    return [(f"{material} DN{dn}", len(values), round(math.fsum(values), 3))
            for (material, dn), values in sorted(groups.items())]


def _place_marks(
    routes: list[tuple[str, list[tuple[float, float]]]], bounds: tuple[float, float, float, float], measure: Any,
) -> list[tuple[str, Point, tuple[float, float, float, float]]]:
    """Put each mark beside a part of its own pipe. Boxes and leaders never cover another mark."""
    axes = {mark: LineString(points) if len(set(points)) > 1 else Point(points[0]) for mark, points in routes}
    placed: list[tuple[str, Point, tuple[float, float, float, float]]] = []
    boxes: list[Any] = []
    leaders: list[LineString] = []
    for mark, points in routes:
        axis = axes[mark]
        others = [other for key, other in axes.items() if key != mark]
        steps = min(16, max(1, int(axis.length // 6)))
        spots = [axis.interpolate(i / steps, normalized=True) for i in range(steps + 1)] if axis.length else [axis]
        wide = measure(mark) + 6
        best = None
        for spot in spots:
            shared = max(0.0, 9 * (12 - min((spot.distance(other) for other in others), default=12.0)))
            for reach, turn in product(REACHES, range(12)):
                if best is not None and reach + shared >= best[0]:
                    break
                dx, dy = math.cos(turn * math.pi / 6), math.sin(turn * math.pi / 6)
                cx, cy = spot.x + dx * (reach + wide / 2 * abs(dx)), spot.y + dy * (reach + 7)
                area = (cx - wide / 2, cy - 7, cx + wide / 2, cy + 7)
                if area[0] < bounds[0] or area[1] < bounds[1] or area[2] > bounds[2] or area[3] > bounds[3]:
                    continue
                if any(area[0] < q[2] + 1.5 and q[0] - 1.5 < area[2] and area[1] < q[3] + 1.5 and q[1] - 1.5 < area[3]
                       for _, _, q in placed):
                    continue
                zone = box(*area)
                edge = zone.exterior.interpolate(zone.exterior.project(spot))
                leader = LineString([spot, edge])
                if any(zone.intersects(q) for q in leaders) or any(leader.intersects(q) for q in (*boxes, *leaders)):
                    continue
                cost = reach + shared + 25 * sum(zone.intersects(a) for a in axes.values())
                cost += 6 * sum(leader.crosses(other) for other in others)
                if best is None or cost < best[0]:
                    best = cost, spot, area, zone, leader
        if best is None:
            raise ValueError(f"No room for pipe mark {mark}")
        _, spot, area, zone, leader = best
        boxes.append(zone)
        leaders.append(leader)
        placed.append((mark, spot, area))
    return placed


def _draw_view(
    sheet: Any, c: pdf_canvas.Canvas, title: str, floor: int, segments: Sequence[SanitarySegment], marks: dict[str, str],
    walls: list[dict[str, Any]], rooms: Sequence[SanitaryRoom], frame: tuple[float, float, float, float], scale: int,
) -> None:
    x, y, width, height = frame
    xs = [p[0] for seg in segments for p in seg.points]
    ys = [p[1] for seg in segments for p in seg.points]
    unit = MM_PER_M * mm / scale
    mid_x, mid_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    centre_x, centre_y = x + width / 2, y + 34 + (height - FRAME_H) / 2

    def at(px: float, py: float) -> tuple[float, float]:
        return centre_x + (px - mid_x) * unit, centre_y + (py - mid_y) * unit

    sheet._draw_panel_frame(c, x, y, width, height, f"F{floor} {title}", scale)
    area = (x + 6, y + 34, x + width - 6, y + height - 30)
    c.saveState()
    clip = c.beginPath()
    clip.rect(area[0], area[1], area[2] - area[0], area[3] - area[1])
    c.clipPath(clip, stroke=0, fill=0)
    c.setStrokeColor(HexColor("#C4C4C4"))
    c.setLineWidth(0.6)
    for wall in walls:
        c.line(*at(float(wall["start_x_m"]), float(wall["start_y_m"])), *at(float(wall["end_x_m"]), float(wall["end_y_m"])))
    c.setFillColor(HexColor("#6B6B6B"))
    c.setFont(get_pdf_font_name(), TEXT)
    for room in rooms:
        corner_x, corner_y = at(room.x_m, room.y_m)
        # A room beyond this view is left out. A clipped name would stay in the file under the table below.
        if (area[0] <= corner_x + 5 and corner_x + 5 + c.stringWidth(room.room_name, get_pdf_font_name(), TEXT) <= area[2]
                and area[1] <= corner_y + 2 and corner_y + 5 + TEXT <= area[3]):
            c.drawString(corner_x + 5, corner_y + 5, room.room_name)
    c.restoreState()
    drawn = []
    for seg in segments:
        path = [at(*point) for point in seg.points]
        color = sheet._system_color(seg.system_class)
        c.setStrokeColor(color)
        c.setFillColor(color)
        c.setLineWidth(1.4 if seg.diameter_mm < 100 else 2.2)
        for a, b in pairwise(path):
            if math.dist(a, b) > 0.01:
                c.line(*a, *b)
            else:
                c.circle(*a, 2.6, fill=0, stroke=1)
        a, b = max(pairwise(path), key=lambda leg: math.dist(*leg))
        if (length := math.dist(a, b)) > 16:
            ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            tip = a[0] + ux * (length / 2 + 4), a[1] + uy * (length / 2 + 4)
            arrow = c.beginPath()
            arrow.moveTo(*tip)
            arrow.lineTo(tip[0] - 8 * ux - 3 * uy, tip[1] - 8 * uy + 3 * ux)
            arrow.lineTo(tip[0] - 8 * ux + 3 * uy, tip[1] - 8 * uy - 3 * ux)
            arrow.close()
            c.drawPath(arrow, fill=1, stroke=0)
        drawn.append((marks[seg.segment_id], path))
    font = get_pdf_font_name(bold=True)
    for mark, spot, zone in _place_marks(sorted(drawn), area, lambda text: c.stringWidth(text, font, TEXT)):
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(0.45)
        outline = box(*zone).exterior
        edge = outline.interpolate(outline.project(spot))
        c.line(spot.x, spot.y, edge.x, edge.y)
        c.setFillColor(INK_PRIMARY)
        c.circle(spot.x, spot.y, 1.3, fill=1, stroke=0)
        c.setFillColor(white)
        c.roundRect(zone[0], zone[1], zone[2] - zone[0], zone[3] - zone[1], 5, fill=1, stroke=1)
        c.setFillColor(INK_PRIMARY)
        c.setFont(font, TEXT)
        c.drawCentredString((zone[0] + zone[2]) / 2, zone[1] + 3.6, mark)
    sheet._draw_scale_bar(c, x + 10, y + 18, scale)


def draw_line_list(
    sheet: Any, c: pdf_canvas.Canvas, input_data: GeneratorInput, model: SanitaryRouteModel, register: dict[str, Any],
    lines: list[dict[str, Any]], floor: int, view: tuple[str, tuple[str, ...]], valves: list[dict[str, Any]],
    header: dict[str, str], is_prelim: bool, *, sheet_number: int,
) -> int:
    """Plan of one system over its own table. The waste sheet also carries the totals of the floor. A3 portrait."""
    w, h = A3
    c.setPageSize((w, h))
    plan, _, _ = sheet._begin_sheet(
        c, w, h, input_data, header, title="PIPE LINE LIST", sheet_code=f"SN-{sheet_number:02d}",
        is_prelim=is_prelim, show_side_panel=False)
    x, y, width, height = plan
    typo = SheetTypography.for_page((w, h))
    marks = route_marks(model)
    here = [line for line in lines if line["floor"] == floor]
    geometry = input_data.spec_json.get("architecture_geometry") or {}
    floor_ids = {str(row["id"]) for row in geometry.get("floors") or [] if row["floor_number"] == floor}
    walls = [wall for wall in geometry.get("walls") or [] if str(wall["floor_id"]) in floor_ids]
    title, systems = view
    rows = [line for line in here if line["system"] in systems]
    present = [seg for seg in model.segments if seg.system_class in systems
               and floor in (seg.floor_number, seg.start_floor_number, seg.end_floor_number)]
    totals = "soil" in systems
    parts, pipes = part_totals(register, lines, floor), pipe_totals(here)
    notes = ["ลูกศรคือทิศจากต้นไปปลายในตาราง · วงกลมคือช่วงดิ่ง · ข้อต่อที่ใช้ร่วมกันนับครั้งเดียวที่ท่อซึ่งอยู่ก่อนใน BOQ-SAN",
             f"{MISSING} · แบบเบื้องต้น ห้ามใช้สั่งซื้อหรือก่อสร้าง"]
    if guests := sorted({marks[seg.segment_id] for seg in present} - {line["mark"] for line in here}):
        notes.insert(0, f"{' และ '.join(guests)} ผ่านชั้นนี้ แต่นับความยาวและอุปกรณ์ที่ชั้นล่างแล้ว")
    branch_ids = {row["segment_id"] for row in rows}
    lowest: dict[str, dict[str, Any]] = {}
    for alert in register.get("ceiling_alerts", []):
        if str(alert["run_id"]) != str(geometry["design_run_id"]):
            raise ValueError("Pipe ceiling advisory belongs to a different Run")
        rid = alert["room_id"]
        if alert["pipe_id"] in branch_ids and (
                rid not in lowest or alert["underside_mm"] < lowest[rid]["underside_mm"]):
            lowest[rid] = alert
    if lowest:
        notes.append("ตรวจท่อต่ำกว่าฝ้า ชั้น 1 · ท้องท่อต่ำสุด/ฝ้า (ม. เหนือพื้น) · " + " · ".join(
            f"{a['room_name']} ({marks[a['pipe_id']]}) {a['underside_mm'] / 1000:.3f}/{a['board_mm'] / 1000:.3f}"
            for a in lowest.values()
        ))
    if totals:
        notes.insert(0, f"รวมทุกระบบชั้น {floor} {len(here)} แนว ยาว {math.fsum(line['length_m'] for line in here):.3f} ม. "
                        "ตรงกับ BOQ-SAN · จำนวนชิ้นนับแยกจากความยาว")
    notes = [line for note in notes for line in simpleSplit(note, get_pdf_font_name(), TEXT, width - 4)]
    row_h, head_h, gap = TEXT * 1.55, 48.0, 8.0
    totals_h = head_h + row_h * max(len(parts), len(pipes), 1) + 6 if totals else 0.0
    valves_h = head_h + row_h * len(valves) + 6 if valves else 0.0
    bottom = y + 13.0 * len(notes) + 6
    xs, ys = ([p[axis] for seg in present for p in seg.points] for axis in (0, 1))
    across, up = max(max(xs) - min(xs), 1.0), max(max(ys) - min(ys), 1.0)
    table_h = head_h + row_h * (len(rows) + 1) + 8
    view_h = y + height - bottom - totals_h - valves_h - table_h
    scale = next((s for s in SCALES if across * MM_PER_M * mm / s <= width - MARK_W
                  and up * MM_PER_M * mm / s <= view_h - MARK_H - FRAME_H), None)
    if scale is None:
        raise ValueError(f"Pipe line list of floor {floor} does not fit the sheet: {title}")
    cursor = y + height - view_h
    _draw_view(sheet, c, title, floor, present, marks, walls, [room for room in model.rooms if room.floor_number == floor],
               (x, cursor, width, view_h), scale)
    draw_go_eng_panel_table(
        c, x, cursor - 5, width, section_title=f"{title} · ชั้น {floor}",
        headers=("รหัส", "ระบบ", "วัสดุ", "DN", "ยาว (ม.)", "Z ต้น (ม.)", "Z ปลาย (ม.)", "ลาด", "ต่อกับ", "จุดรองรับ", "ข้อต่อ"),
        rows=[*((line["mark"], SYSTEMS[line["system"]], line["material"], line["dn_mm"], f"{line['length_m']:.3f}",
                 f"{line['z_start_m']:.3f}", f"{line['z_end_m']:.3f}", line["slope"] or "–", line["serves"],
                 _count(line["supports"]), _count(line["fittings"])) for line in rows),
              (f"รวม {len(rows)} แนว", "", "", "", f"{math.fsum(line['length_m'] for line in rows):.3f}", "", "", "", "",
               _total(rows, "supports"), _total(rows, "fittings"))],
        col_ratios=(90, 70, 50, 40, 66, 72, 78, 50, 100, 66, 54), right_align_cols={3, 4, 5, 6, 9, 10},
        font_size=TEXT, typo=typo, min_y=cursor - table_h, require_complete=True)
    cursor -= table_h
    if totals:
        share = width * 0.36
        draw_go_eng_panel_table(
            c, x, cursor - 4, share, section_title=f"รวมความยาวตามขนาด ชั้น {floor} ทุกระบบ",
            headers=("วัสดุและขนาด", "แนว", "ยาว (ม.)"), rows=[(name, count, f"{length:.3f}") for name, count, length in pipes],
            col_ratios=(2, 1, 1), right_align_cols={1, 2}, font_size=TEXT, typo=typo, min_y=bottom, require_complete=True)
        draw_go_eng_panel_table(
            c, x + share + gap, cursor - 4, width - share - gap, section_title=f"รวมจำนวนชิ้น ชั้น {floor} ทุกระบบ",
            headers=("ชนิด", "ชิ้น", "แยกตามขนาด"), rows=parts or [("รอทะเบียนอุปกรณ์", "–", "–")],
            col_ratios=(1.1, .4, 2.6), right_align_cols={1}, font_size=TEXT, typo=typo, min_y=bottom, require_complete=True)
    if valves:
        draw_go_eng_panel_table(
            c, x, bottom + valves_h - 2, width, section_title="วาล์วระบบน้ำดีนอกบ้าน" + (
                f" · {UNPRICED} {' '.join(waiting)}" if (
                    waiting := [row["mark"] for row in valves if row["price"] == UNPRICED]) else " · ราคาอ้างอิงใน BOQ-SAN"),
            headers=("รหัส", "หน้าที่", "DN", "บนท่อ", "ทิศน้ำไหล", "X (ม.)", "Y (ม.)", "Z (ม.)"),
            rows=[(row["mark"], row["kind"], row["dn_mm"], row["pipe"], row["flow"], *(f"{v:.3f}" for v in row["xyz_m"]))
                  for row in valves],
            col_ratios=(50, 160, 40, 60, 130, 60, 60, 60), right_align_cols={2, 5, 6, 7}, font_size=TEXT, typo=typo,
            min_y=bottom, require_complete=True)
    c.setFillColor(ACCENT_NAVY)
    c.setFont(get_pdf_font_name(), TEXT)
    for index, note in enumerate(notes):
        c.drawString(x + 2, bottom - 14 - 13 * index, note)
    return scale


def _count(value: int | None) -> str:
    return "–" if value is None else str(value)


def _total(rows: list[dict[str, Any]], key: str) -> str:
    return "–" if any(row[key] is None for row in rows) else str(sum(row[key] for row in rows))


def line_book_sheets(
    wb: Any, register: dict[str, Any], lines: list[dict[str, Any]], valves: list[dict[str, Any]],
) -> None:
    """The same marks in BOQ-SAN, then every support and fitting with its position."""
    marks = {line["segment_id"]: line["mark"] for line in lines}
    sheet = wb.create_sheet("รหัสแนวท่อ")
    _write(sheet, 1, ["รหัสแนวท่อตรงกับแผ่น PIPE LINE LIST ใน PIPE-LAYOUT ไม่รวมในราคา"], bold=True)
    _write(sheet, 2, ["ข้อต่อที่ใช้ร่วมกันนับครั้งเดียวที่ท่อซึ่งอยู่ก่อนในตาราง · " + MISSING])
    _write(sheet, 4, ["ลำดับ", "รหัสในแบบ", "รหัสแนวท่อ", "ระบบ", "ชั้น", "วัสดุ", "DN (มม.)", "XYZ (ม.)", "Z ต้น (ม.)",
                      "Z ปลาย (ม.)", "ลาด", "ต่อกับ", "จุดรองรับ", "ข้อต่อ"], bold=True)
    for index, line in enumerate(lines, 5):
        _write(sheet, index, [line["number"], line["mark"], line["segment_id"], SYSTEMS[line["system"]], line["floor"],
                              line["material"], line["dn_mm"], line["length_m"], line["z_start_m"], line["z_end_m"],
                              line["slope"] or "–", line["serves"], line["supports"], line["fittings"]])
    last = len(lines) + 4
    _write(sheet, last + 1, ["รวม", None, len(lines), None, None, None, None, round(math.fsum(line["length_m"] for line in lines), 3), None, None, None, None,
                             *(sum(line[key] for line in lines) if register.get("accessories") else None
                               for key in ("supports", "fittings"))], bold=True)
    row = last + 3
    _write(sheet, row, ["รวมจำนวนชิ้นทั้งบ้าน แยกจากความยาวท่อ"], bold=True)
    for name, count, sizes in part_totals(register, lines):
        row += 1
        _write(sheet, row, ["ชิ้น", name, count, sizes])
    if valves:
        row += 2
        _write(sheet, row, ["วาล์วระบบน้ำดีนอกบ้าน ชนิดและรุ่นรอเลือก"], bold=True)
        row += 1
        _write(sheet, row, ["รหัส", "หน้าที่", "บนท่อ", "ระบบ", None, None, "DN (มม.)", "X (ม.)", "Y (ม.)", "Z (ม.)", None,
                            "ทิศน้ำไหล", "ราคา"], bold=True)
        for valve in valves:
            row += 1
            _write(sheet, row, [valve["mark"], valve["kind"], valve["pipe"], SYSTEMS[valve["system"]], None, None,
                                valve["dn_mm"], *valve["xyz_m"], None, valve["flow"], valve["price"]])
    sheet.freeze_panes = "D5"
    sheet.auto_filter.ref = f"A4:N{last}"
    for col, size in enumerate((9, 26, 26, 24, 8, 12, 11, 12, 12, 12, 10, 24, 12, 10), 1):
        sheet.column_dimensions[get_column_letter(col)].width = size
    if not register.get("accessories"):
        return
    detail = wb.create_sheet("จุดอุปกรณ์ท่อ")
    _write(detail, 1, ["ตำแหน่งที่แขวน ตัวรัด และข้อต่อ จากแนวแกน XYZ ในแบบเบื้องต้น ไม่รวมในราคาแผ่นนี้"], bold=True)
    _write(detail, 3, ["ท่อที่นับ", "ชนิด", "ขนาด (มม.)", "วัสดุ", "X (ม.)", "Y (ม.)", "Z (ม.)", "ท่อที่ต่อกัน", "รหัสจุด"], bold=True)
    for index, part in enumerate(register["accessories"], 4):
        _write(detail, index, [marks[part_owner(part, register["rows"])], KINDS[part["kind"]],
                               "/".join(str(dn) for dn in part["sizes_mm"]), part["material"], *part["xyz_m"],
                               " · ".join(marks[key] for key in part["pipe_ids"]), part["id"]])
    detail.freeze_panes = "B4"
    detail.auto_filter.ref = f"A3:I{len(register['accessories']) + 3}"
    for col, size in enumerate((18, 24, 16, 10, 12, 12, 12, 46, 46), 1):
        detail.column_dimensions[get_column_letter(col)].width = size


def _write(sheet: Any, row: int, values: list[Any], *, bold: bool = False) -> None:
    for col, value in enumerate(values, 1):
        if value is None:
            continue
        cell = sheet.cell(row, col, value)
        cell.font = Font(name="Sarabun", size=11, bold=bold)
        cell.alignment = Alignment(vertical="center")
        if isinstance(value, float):
            cell.number_format = "0.000"
