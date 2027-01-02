"""Connection details of PIPE-LAYOUT: a side section and the levels of every fixture port.

Each section is cut across the wall that carries the fixture. It shows the frozen body, the declared
connection points and the designed pipes beside them. Traps and outlet drawings are not in the Run, so they
are named as missing and never drawn.
"""
from __future__ import annotations

import math
from collections import Counter
from itertools import pairwise
from typing import Any

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.pipe_dimensions import SIZES
from app.services.calculators.sanitary_wall_layout import RULE
from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import MM_PER_M
from app.services.generators.pdf_design_system import INK_PRIMARY, INK_SECONDARY, draw_go_eng_panel_table
from app.services.generators.house_locator import LocatorTarget
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.sanitary_route_model import SanitaryRouteModel, SanitarySegment
from app.services.generators.wet_room_details import detail_for, floor_section, number, service_for
from app.services.generators.wet_room_sheet import (
    JOIN_M,
    SCALES,
    SIDES,
    SYSTEMS,
    TEXT,
    _begin,
    _chain,
    _drawable,
    _levels,
    _on_wall,
    _port_end,
    _validate_port_register,
    _wall_sides,
)
from app.services.sanitary_fixture_bodies import body_boxes, read_layout

KINDS = {"water_closet": "โถสุขภัณฑ์", "lavatory": "อ่างล้างหน้า", "shower": "ฝักบัว", "floor_drain": "ตะแกรงพื้น",
         "kitchen_sink": "อ่างล้างจาน"}
# Extent of one section in metres: behind the finished wall, in front of it, below and above the floor.
BEHIND, AHEAD, BELOW, ABOVE = 0.20, 0.85, 0.45, 1.20
BESIDE = 0.35  # Pipes farther than this along the wall belong to another section.
Point3 = tuple[float, float, float]


def _outside_m(segment: SanitarySegment) -> float | None:
    size = SIZES.get((segment.material, segment.diameter_mm))
    return size.outside_mm / MM_PER_M if size else None


def _path(segment: SanitarySegment) -> list[Point3]:
    return [(float(p[0]), float(p[1]), z) for p, z in zip(segment.points, segment.elevations_m, strict=True) if z is not None]


def _first_run(path: list[Point3]) -> tuple[float, float] | None:
    """Axis level at the start of the first sloping leg, and its fall as metres of length per metre."""
    for a, b in pairwise(path):
        flat = math.hypot(b[0] - a[0], b[1] - a[1])
        if flat > 0.005:
            fall = a[2] - b[2]
            return a[2], flat / fall if abs(fall) > 1e-9 else math.inf
    return None


def fixture_connections(input_data: GeneratorInput, model: SanitaryRouteModel) -> list[dict[str, Any]]:
    """Collect every fixture with its ports, its own pipes and the wall that carries it."""
    spec = input_data.spec_json if isinstance(input_data.spec_json, dict) else {}
    sanitary = (input_data.calc_results or {}).get("sanitary") or {}
    register = sanitary.get("route_measurements") or {}
    ports = register.get("fixture_ports")
    geometry = spec.get("architecture_geometry")
    layout = read_layout(spec.get("sanitary_layout"), str(input_data.design_run_id), sanitary)
    if not layout or not ports or not isinstance(geometry, dict):
        return []
    _validate_port_register(layout, ports, str(input_data.design_run_id))
    rooms = {f["fixture_id"]: tuple(float(v) for v in f["source_ref"]["layout_room_m"]) for f in sanitary["fixtures"]}
    names = {room.room_id: room.room_name for room in model.rooms}
    floors = {f["floor_number"]: f for f in geometry["floors"]}
    finish = float(RULE["wall_finish_mm"]) / MM_PER_M
    found = []
    for row in sorted(layout, key=lambda r: r["tag"]):
        x_min, y_min, x_max, y_max = rooms[row["fixture_id"]]
        clear = (x_min, y_min, x_max, y_max)
        floor = floors[row["floor_number"]]
        detail = detail_for(register, str(input_data.design_run_id), row["room_id"], row["floor_number"])
        service = service_for(detail, row["fixture_id"])
        own = [s for s in model.segments if s.fixture_id == row["fixture_id"] and s.elevations_m
               and len(s.points) == len(s.elevations_m) and len(s.points) >= 2
               and all(number(z) is not None for z in s.elevations_m)]
        lines = []
        for port in (p for p in ports if p["fixture_id"] == row["fixture_id"]):
            pipe, end, gap, ambiguous = _port_end(port, own)
            run = None
            if pipe and port["system"] == "drainage":
                path = _path(pipe)
                if end == -1:
                    path.reverse()
                run = _first_run(path)
            outside = _outside_m(pipe) if pipe else None
            under = run[0] - outside / 2 if run and outside else None
            wall = number(service.get("drain_wall_mm"))
            invert = None
            if (under is not None and outside and pipe and service.get("drain_segment_id") == pipe.segment_id
                    and wall is not None and 0 < 2 * wall < outside * MM_PER_M):
                invert = under + wall / MM_PER_M
            lines.append({
                **port, "pipe": (pipe.display_id or pipe.segment_id) if pipe else None,
                "diameter_mm": pipe.diameter_mm if pipe else None, "run_axis_m": run[0] if run else None,
                "slope": run[1] if run else None,
                "run_under_m": under, "invert_m": invert,
                "segment_id": pipe.segment_id if pipe else None, "gap_m": gap, "ambiguous": ambiguous,
                "outside_mm": outside * MM_PER_M if outside is not None else None,
            })
        if row["kind"] == "shower":
            # The mixer names the wall of a shower. Its zone may touch two walls.
            supply = next((p for p in lines if p["system"] == "supply_cold"), None)
            mixer_xy = (supply["x_m"], supply["y_m"]) if supply else (row["x_m"], row["y_m"])
            side = min(SIDES, key=lambda s: round(_on_wall(clear, s, *mixer_xy)[1], 3))
        else:
            x0, y0, x1, y1 = row["body_m"]
            side = min(SIDES, key=lambda s: round(min(_on_wall(clear, s, x0, y0)[1], _on_wall(clear, s, x1, y1)[1]), 3))
        walls = [w for w in geometry["walls"] if str(w["floor_id"]) == str(floor["id"])]
        hosts = [h["half_m"] for h in _wall_sides(clear, walls, finish).values() if h["side"] == side]
        found.append({
            **row, "room": names.get(row["room_id"]) or row["room_id"], "level_m": float(floor["level_z_m"]),
            "clear_m": clear, "side": side, "finish_m": finish, "wall_m": 2 * max(hosts, default=0.0),
            "ports": lines, "pipes": own,
            "slab_drop_mm": floor_section(float(floor["level_z_m"]), detail)["drop_mm"],
        })
    return found


def _beside(a: Point3, b: Point3, centre: float) -> tuple[Point3, Point3] | None:
    """Keep the part of a leg that lies within the depth of the section. Points are along, out and height."""
    change = b[0] - a[0]
    if abs(change) < 1e-9:
        return (a, b) if abs(a[0] - centre) <= BESIDE else None
    ends = sorted(((centre - BESIDE - a[0]) / change, (centre + BESIDE - a[0]) / change))
    low, high = max(0.0, ends[0]), min(1.0, ends[1])
    if low >= high:
        return None

    def at(t: float) -> Point3:
        return a[0] + change * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t

    return at(low), at(high)


def _section(sheet: Any, c: pdf_canvas.Canvas, fixture: dict[str, Any], x: float, y: float, unit: float) -> None:
    """Draw one side section. X and Y are the finished wall face at the storey datum."""
    clear, side, level = fixture["clear_m"], fixture["side"], fixture["level_m"]

    def turned(px: float, py: float, z: float) -> Point3:
        return (*_on_wall(clear, side, px, py), z - level)

    ports = [(port, turned(port["x_m"], port["y_m"], port["z_m"])) for port in fixture["ports"]
             if number(port.get("z_m")) is not None]
    drain = next((spot for port, spot in ports if port["system"] == "drainage"), None)
    centre = drain[0] if drain else ports[0][1][0]
    slab = max((float(port.get("slab_mm") or 0) for port, _ in ports), default=0.0) / MM_PER_M
    # Preserve the legacy section at datum until the slab offset is supplied.
    drop_mm = fixture.get("slab_drop_mm")
    drop = drop_mm / MM_PER_M if drop_mm is not None else 0.
    c.saveState()
    window = c.beginPath()
    window.rect(x - BEHIND * unit, y - BELOW * unit, (BEHIND + AHEAD) * unit, (BELOW + ABOVE) * unit)
    c.clipPath(window, stroke=0, fill=0)
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.8)
    c.setFillColor(HexColor("#C9CED4"))
    if slab:
        c.rect(x - BEHIND * unit, y - (slab + drop) * unit, (BEHIND + AHEAD) * unit, slab * unit, fill=1, stroke=1)
    if fixture["wall_m"]:
        c.rect(x - (fixture["finish_m"] + fixture["wall_m"]) * unit, y, fixture["wall_m"] * unit, ABOVE * unit, fill=1, stroke=1)
        c.setFillColor(white)
        c.rect(x - fixture["finish_m"] * unit, y, fixture["finish_m"] * unit, ABOVE * unit, fill=1, stroke=1)
    for _, (x0, y0, x1, y1), low, high in body_boxes(fixture):
        out = sorted(_on_wall(clear, side, *p)[1] for p in ((x0, y0), (x1, y1)))
        c.setFillColor(white)
        c.setDash(*((4, 2) if fixture["kind"] == "shower" else ()))
        c.rect(x + out[0] * unit, y + low / MM_PER_M * unit, (out[1] - out[0]) * unit, (high - low) / MM_PER_M * unit,
               fill=1, stroke=1)
    c.setDash()
    for pipe in sorted(fixture["pipes"], key=lambda s: s.segment_id):
        color = sheet._system_color(pipe.system_class)
        thick = (_outside_m(pipe) or pipe.diameter_mm / MM_PER_M) * unit
        c.setStrokeColor(color)
        c.setFillColor(color)
        for a, b in pairwise(turned(*p) for p in _path(pipe)):
            kept = _beside(a, b, centre)
            if kept is None:
                continue
            (_, oa, za), (_, ob, zb) = kept
            p, q = (x + oa * unit, y + za * unit), (x + ob * unit, y + zb * unit)
            if math.dist(p, q) < 0.5:
                c.circle(*p, thick / 2, fill=0, stroke=1)  # This leg runs along the wall.
                continue
            c.saveState()
            c.setStrokeColor(Color(*(1 - 0.35 * (1 - part) for part in color.rgb())))
            c.setLineCap(1)
            c.setLineWidth(thick)
            c.line(*p, *q)
            c.restoreState()
            c.setLineWidth(0.6)
            c.line(*p, *q)
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(1.4)
    c.line(x - (BEHIND if not fixture["wall_m"] else 0) * unit, y, x + AHEAD * unit, y)
    for port, (_, depth, port_z) in ports:
        kind = "supply" if port["system"] == "supply_cold" else "soil" if fixture["kind"] == "water_closet" else "drain"
        c.setFillColor(sheet._system_color(kind))
        c.setLineWidth(0.6)
        c.circle(x + depth * unit, y + port_z * unit, 2.8, fill=1, stroke=1)
    c.restoreState()
    supply = {spot[2] for port, spot in ports if port["system"] == "supply_cold"}
    _levels(c, x - BEHIND * unit, y, unit, {0.0, *supply}, left=True)
    tops = {v / MM_PER_M for v in (fixture["bottom_mm"], fixture["top_mm"]) if v > 50}
    edges = {-slab - drop, -drop} if slab and drop else {-slab} if slab else set()
    _levels(c, x + AHEAD * unit, y, unit, {v for v in tops | edges if -BELOW <= v <= ABOVE}, left=False)
    if drain and 0.005 < drain[1] < AHEAD:
        _chain(c, y - BELOW * unit - 14, [(x, 0.0), (x + drain[1] * unit, drain[1])])


def _captions(fixture: dict[str, Any]) -> list[str]:
    """Name the product and the pipes of one section. The list replaces labels inside a crowded drawing."""
    lines = [fixture["model"] or "ยังไม่เลือกรุ่น"]
    for port in fixture["ports"]:
        height = number(port.get("above_floor_mm"))
        shown = f"{height:+.0f}" if height is not None else "–"
        ref = port["pipe"] or ("หลายจุด" if port.get("ambiguous") else "ไม่พบท่อ")
        lines.append(f"{SYSTEMS[port['system']]} {ref} {shown}")
    vents = sorted(p.display_id or p.segment_id for p in fixture["pipes"] if p.system_class == "vent")
    if vents:
        lines.append(f"อากาศ {' '.join(vents)}")
    return lines


def connection_notes(fixtures: list[dict[str, Any]]) -> list[str]:
    counts = Counter(f["kind"] for f in fixtures)
    listed = " · ".join(f"{KINDS[kind]} {counts[kind]}" for kind in KINDS if counts[kind])
    notes = [
        f"จำนวนชั้นนี้: {listed} · ตะแกรงพื้นมีเฉพาะในตาราง · กรณีขาดค่าลดพื้น แสดงพื้น คสล. ที่ระดับชั้น",
        f"รูปตัดฉายท่อที่ห่างจากแกนน้ำทิ้งไม่เกิน {BESIDE * MM_PER_M:.0f} มม. วงกลมคือท่อที่วิ่งขนานผนัง",
        "ที่มาระดับ Z · P = PRODUCT ตามรุ่น · A = ASSUMED สมมติ · ? รอที่มา · มิติรูปตัดวัดจากระดับชั้น",
        "ใต้ท่อคือผิวนอกล่าง · HOLD ทวนสะดือและวาล์วแยก ดูตำแหน่งดักกลิ่น จุดล้างและเขตซ่อมในผังขยายห้องน้ำ",
    ]
    drains = [p for f in fixtures for p in f["ports"] if p["system"] == "drainage"]
    inverts = [f"{p['pipe']} {p['invert_m']:+.3f}" for p in drains if p.get("invert_m") is not None]
    if inverts:
        notes.append("ท้องท่อใน (ม.) จากผิวนอกบวกความหนา " + " · ".join(inverts))
    pending = [p["pipe"] or p["tag"] for p in drains if p.get("invert_m") is None]
    if pending:
        refs = "ทุกสาขาน้ำทิ้ง" if len(pending) == len(drains) else ", ".join(pending)
        notes.append(f"HOLD ท้องท่อใน {refs} ต้องมีทั้งแนวแกน ขนาดนอก และความหนาท่อของช่วงนั้น")
    conflicts = [
        f"{fixture['tag']} {SYSTEMS[port['system']]}"
        for fixture in fixtures for port in fixture["ports"]
        if (z := number(port.get("z_m"))) is not None
        and (height := number(port.get("above_floor_mm"))) is not None
        and abs(z - fixture["level_m"] - height / MM_PER_M) > JOIN_M
    ]
    if conflicts:
        notes.append("HOLD ระดับ Z ไม่ตรงกับความสูงจากระดับชั้น " + ", ".join(conflicts))
    reverse = [str(p["pipe"]) for p in drains if p.get("slope") is not None and p["slope"] < 0]
    if reverse:
        notes.append("HOLD ระดับช่วงแรกสูงขึ้นจากฝั่งสุขภัณฑ์ " + ", ".join(reverse))
    ambiguous = [f"{f['tag']} {SYSTEMS[p['system']]}" for f in fixtures for p in f["ports"] if p.get("ambiguous")]
    if ambiguous:
        notes.insert(0, "HOLD พบหลายปลายท่อที่จุดต่อ " + ", ".join(ambiguous))
    missing_levels = [f"{f['tag']} {SYSTEMS[p['system']]}" for f in fixtures for p in f["ports"]
                      if number(p.get("z_m")) is None or number(p.get("above_floor_mm")) is None]
    if missing_levels:
        notes.insert(0, "ขาดระดับจุดต่อ " + ", ".join(missing_levels))
    missing = [f"{f['tag']} {SYSTEMS[p['system']]}" for f in fixtures for p in f["ports"]
               if p["pipe"] is None and not p.get("ambiguous") and number(p.get("z_m")) is not None]
    if missing:
        notes.insert(0, "ไม่มีปลายท่อที่จุดต่อ: " + ", ".join(missing))
    return notes


def _rows(fixtures: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    def slope(value: float | None) -> str:
        if value is None:
            return "–"
        if math.isinf(value):
            return "ราบ"
        return "ย้อน" if value < 0 else f"1:{value:.0f}"

    def level(value: float | None) -> str:
        return "–" if value is None else f"{value:+.3f}"

    return [(f["tag"], SYSTEMS[p["system"]], p["pipe"] or ("หลายจุด" if p.get("ambiguous") else "ไม่พบ"), f"{p['diameter_mm']:.0f}" if p["diameter_mm"] else "–",
             f"{p['x_m']:.3f}", f"{p['y_m']:.3f}", level(number(p.get("z_m"))), level(p["run_axis_m"]), level(p["run_under_m"]),
             slope(p["slope"]), {"PRODUCT": "P", "ASSUMED": "A"}.get(p.get("level_basis"), "?"))
            for f in fixtures for p in f["ports"]]


def draw_fixture_connections(
    sheet: Any, c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, fixtures: list[dict[str, Any]],
    header: dict[str, str], is_prelim: bool, *, sheet_number: int,
) -> int:
    """Draw the sections and the port table of one floor."""
    portrait = h > w
    free_w, free_h = _drawable(w, h)
    shown = [f for f in fixtures if f["kind"] != "floor_drain"
             and any(number(p.get("z_m")) is not None for p in f["ports"])]
    rows, notes, font = _rows(fixtures), connection_notes(fixtures), get_pdf_font_name()
    table_w = free_w if portrait else free_w * 0.52
    note_lines = [line for note in notes for line in simpleSplit(f"• {note}", font, TEXT, table_w - 4)]
    table_h = (len(rows) + 1) * TEXT * 1.75 + 34 + len(note_lines) * 12.5 + 14
    space_w, space_h = (free_w, free_h - table_h) if portrait else (free_w * 0.47, free_h)

    def fit(scale: int) -> tuple[int, float, float] | None:
        unit = MM_PER_M * mm / scale
        cell_w, cell_h = (BEHIND + AHEAD) * unit + 66, (BELOW + ABOVE) * unit + 102
        columns = min(max(1, len(shown)), int(space_w // cell_w))
        if columns and math.ceil(len(shown) / columns) * cell_h <= space_h:
            return columns, cell_w, cell_h
        return None

    choice = next(((s, found) for s in SCALES if (found := fit(s))), None)
    if choice is None:
        raise ValueError("Fixture connection details do not fit the sheet")
    scale, (columns, cell_w, cell_h) = choice
    unit = MM_PER_M * mm / scale
    floor = fixtures[0]["floor_number"]
    fix_targets = [
        LocatorTarget(
            code=str(f["tag"]),
            kind="point",
            floor_number=int(floor),
            points_m=((float(f["ports"][0]["x_m"]), float(f["ports"][0]["y_m"])),),
        )
        for f in shown if f.get("ports")
    ]
    (x, y, width, height), typo = _begin(
        c, w, h, input_data, header, is_prelim, title_th="รูปขยายจุดต่อสุขภัณฑ์",
        title_en="FIXTURE CONNECTION DETAILS", scale=f"1:{scale}", sheet_number=sheet_number,
        locator_floor=int(floor), locator_targets=fix_targets)
    for index, fixture in enumerate(shown):
        left = x + (space_w / columns) * (index % columns)
        top = y + height - cell_h * (index // columns)
        c.setFillColor(INK_PRIMARY)
        c.setFont(get_pdf_font_name(bold=True), 11.0)
        c.drawString(left + 4, top - 12, f"{fixture['tag']} · {KINDS[fixture['kind']]}")
        base = top - 22 - ABOVE * unit
        _section(sheet, c, fixture, left + 35 + BEHIND * unit, base, unit)
        c.setFillColor(INK_PRIMARY)
        c.setFont(font, TEXT)
        for line, text in enumerate(_captions(fixture)):
            c.drawString(left + 4, base - BELOW * unit - 28 - 12 * line, text)
        c.setStrokeColor(INK_SECONDARY)
        c.setLineWidth(0.3)
        c.rect(left + 1, top - cell_h + 2, space_w / columns - 2, cell_h - 4, fill=0, stroke=1)
    table_x = x if portrait else x + width - table_w
    table_top = y + table_h - 4 if portrait else y + height - 2
    bottom = draw_go_eng_panel_table(
        c, table_x, table_top, table_w, section_title=f"จุดต่อชั้น {floor} · พิกัดและระดับเป็นเมตร",
        headers=("สุขภัณฑ์", "ระบบ", "ท่อ", "DN", "X", "Y", "Z", "แกนราบ", "ใต้ท่อ", "ลาด", "P/A"), rows=rows,
        col_ratios=(75, 44, 74, 32, 46, 46, 46, 50, 49, 39, 32), right_align_cols={3, 4, 5, 6, 7, 8, 9}, font_size=TEXT,
        typo=typo, min_y=y, require_complete=True)
    c.setFillColor(INK_PRIMARY)
    c.setFont(font, TEXT)
    for index, line in enumerate(note_lines):
        line_y = bottom - 12 - 12.5 * index
        if line_y < y:
            raise ValueError("Fixture connection notes do not fit the sheet")
        c.drawString(table_x, line_y, line)
    return scale
