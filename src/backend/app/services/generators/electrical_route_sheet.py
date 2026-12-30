"""Conduit route sheets of E4 and the leg table of BOQ-ELEC, both read from the frozen branch routes."""
from __future__ import annotations

import math
from typing import Any

from openpyxl.styles import Alignment, Font
from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import polygonize, unary_union

from app.services.calculators.branch_route import RISER_ID, SCALE
from app.services.calculators.quantity_evidence import CABLE_WASTE_FACTOR
from app.services.electrical_clearance_review import (
    conduit_meets,
    conduits_below_ceiling,
    floor_openings,
    meet_counts,
    meet_limits,
    meet_summary,
    open_air_note,
    plan_anchors,
    water_axes,
)
from app.services.electrical_route_review import (
    KINDS,
    box_ids,
    route_holds,
    route_legs,
    routed_circuits,
)
from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import MM_PER_M, select_plan_drawing_scale
from app.services.generators.lighting_rcp_generator import _short_room_caption
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.site_works_sheet import TEXT, _Labels

GROUPS = (("lighting", "แสงสว่างและสวิตช์", "LIGHTING CONDUIT"), ("power", "ไฟฟ้ากำลัง", "POWER CONDUIT"))
INKS = tuple(HexColor(v) for v in (
    "#B3261E", "#1B5FAA", "#1F7A3D", "#8A4B00", "#6A2C91", "#00707A", "#A0195B", "#4A5A00", "#3D3D8F", "#5B4636"))
LANE = 1.9  # Paper points between circuits that share one line on the plan.
SHEET_NAME = "แนวท่อไฟรอตรวจ"
MEET_HEADERS = ("พบกับ", "ข้อมูลฝั่งนั้น", "วงจร", "จุดใกล้สุด X Y Z (ม.)", "ผิวถึงผิว (มม.)")
SHOWN_HEADERS = ("วงจร", "ห้อง · ผนังที่ใกล้สุด", "กึ่งกลางช่วง X Y Z (ม.)", "ยาว (มม.)", "ใต้ฝ้า (มม.)")


def wall_note(wall: dict[str, Any] | None) -> str:
    if wall is None:
        return "ไม่มีข้อมูลผนัง"
    name = "ผนัง " + (" / ".join(_short_room_caption(room) for room in wall["rooms"]) or "ไม่ทราบห้อง")
    return name + (" แนวอยู่ในผนัง" if not wall["gap_mm"] else f" ห่างผิว {wall['gap_mm']:g} มม.")
WAITING = "รอประสานงาน"
MEET_ROOM = 460.0  # Points of table height that fit the smaller A3 plan area under its headings.


def _geometry(input_data: GeneratorInput) -> dict[str, Any]:
    spec = input_data.spec_json if isinstance(input_data.spec_json, dict) else {}
    geometry = spec.get("architecture_geometry")
    return geometry if isinstance(geometry, dict) else {}


def route_pages(input_data: GeneratorInput, covered: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """One plan for each storey and use, then one sheet of the riser and the totals."""
    electrical = (input_data.calc_results or {}).get("electrical") or {}
    circuits, geometry = routed_circuits(electrical), _geometry(input_data)
    if not circuits or not geometry.get("floors"):
        return []
    floor_of = {d["id"]: d["floor_id"] for d in electrical["coordination_devices"]}
    pages: list[dict[str, Any]] = []
    for floor in sorted(geometry["floors"], key=lambda row: row["floor_number"]):
        run = electrical["branch_run_levels"].get(floor["id"])
        if run is None:
            continue
        level = round((float(floor["level_z_m"]) + run) * SCALE)
        for key, thai, english in GROUPS:
            rows = [c for c in circuits if (c["type"] == "lighting") == (key == "lighting") and (
                any(floor_of[uid] == floor["id"] for uid in c["branch_route"]["terminals"])
                or any(s["from"][2] == s["to"][2] == level for s in c["branch_route"]["segments"]))]
            if rows:
                pages.append({"kind": "plan", "floor": floor, "run_m": run, "level": level, "circuits": rows,
                              "thai": f"แนวท่อ{thai} ชั้น {floor['floor_number']}",
                              "english": f"{english} L{floor['floor_number']}"})
    pages.append({"kind": "riser", "circuits": circuits, "thai": "แนวขึ้นชั้นและระยะท่อรายวงจร",
                  "english": "RISER AND CONDUIT LENGTHS"})
    water = water_axes(input_data)
    meets = conduit_meets(electrical, geometry, water)
    sets = _meet_sets(meet_summary(meets))
    met = bool(sets[0])
    shown = conduits_below_ceiling(electrical, geometry)
    limits = [*open_air_note(electrical, geometry), *meet_limits(water)]
    if shown is None:
        limits += ceiling_notes(None, [])
    elif met:
        sets.append([])  # The ceiling check keeps its own sheet when beams or pipes fill the others.
    for index, rows in enumerate(sets, start=1):
        tail = f" ({index}/{len(sets)})" if len(sets) > 1 else ""
        pages.append({"kind": "meets", "rows": rows, "limits": limits, "circuits": circuits, "covered": covered or [],
                      "met": met, "counts": meet_counts(meets), "shown": shown, "anchors": plan_anchors(electrical, geometry),
                      "thai": f"จุดที่แนวท่อพบคานและท่อน้ำ{tail}", "english": f"CONDUIT MEETINGS{tail}"})
    return pages


def _split(text: str, size: int) -> str:
    """Let a long identity wrap inside its cell without losing a character."""
    return " ".join(word[i:i + size] for word in text.split() for i in range(0, len(word), size))


def beam_name(row: dict[str, Any]) -> str:
    return "คานหลังคา" if row.get("roof") else f"คานชั้น {row['floor_number']}"


def meet_cells(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    if row["kind"] == "beam":
        facts = f"{beam_name(row)} ท้อง {row['bottom_m']:+.3f}"
    else:
        facts = f"{'ท่อนอกบ้าน' if row['site'] else 'ท่อน้ำ'} {'นอก' if row['outside_known'] else 'เรียก'} {row['outside_mm']:g}"
    x, y, z = row["xyz_m"]
    return (_split(row["name"], 11), facts, _split(" ".join(row["circuits"]), 14), f"{x:.3f} {y:.3f} {z:+.3f}",
            f"{row['clearance_mm']:.1f}")


def ceiling_notes(shown: list[dict[str, Any]] | None, anchors: list[tuple[str, float, int]]) -> list[str]:
    """What the ceiling check found and what it leaves to site coordination."""
    if shown is None:
        notes = ["Run นี้บันทึกแนวท่อก่อนมีระดับฝ้า ยังไม่ได้เทียบท่อกับผิวฝ้า"]
    elif shown:
        notes = [f"ช่วงในตารางยื่นในห้อง ไม่มีทางหลบที่ซ่อนได้ {WAITING}ว่าจะฝังผนัง เดินลอย หรือเลื่อนจุด"]
    else:
        notes = ["ไม่พบท่อแนวราบต่ำกว่าผิวฝ้าของห้องที่มีระดับฝ้า"]
    names = {"receptacle": "เต้ารับ", "switch": "สวิตช์"}
    notes += [f"{names[kind]} {count} จุด ปลายท่ออยู่ที่สัญลักษณ์ ห่างผิวผนัง {gap:g} มม. ไม่ใช่ตำแหน่งกล่องจริง {WAITING}"
              for kind, gap, count in anchors]
    return notes


def _meet_sets(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Share the rows between sheets. A cell of circuits holds at least three names on a line."""
    sets: list[list[dict[str, Any]]] = [[]]
    used = 0.0
    for row in rows:
        need = TEXT * 1.55 + (max(3, math.ceil(len(row["circuits"]) / 3)) - 1) * TEXT * 1.2
        if sets[-1] and used + need > MEET_ROOM:
            sets.append([])
            used = 0.0
        sets[-1].append(row)
        used += need
    return sets


def draw_route_page(
    c: pdf_canvas.Canvas, page_size: tuple[float, float], input_data: GeneratorInput, page: dict[str, Any],
    *, audit_tag: str, is_prelim: bool, sheet_no: str,
) -> int | None:
    """Draw one page. Returns the plan scale, or nothing for the riser diagram."""
    w, h = page_size
    portrait = h > w
    status, _, _ = humanize_status_label("preliminary" if is_prelim else "engineer_verified")
    geometry = _geometry(input_data)
    scale, bounds = None, (0.0, 0.0, 0.0, 0.0)
    if page["kind"] == "plan":
        walls = [r for r in geometry["walls"] if r["floor_id"] == page["floor"]["id"]]
        spots = [(p[0] / SCALE, p[1] / SCALE) for circuit in page["circuits"] for s in circuit["branch_route"]["segments"]
                 if s["from"][2] == s["to"][2] == page["level"] for p in (s["from"], s["to"])]
        spots += [(float(r[f"{k}_x_m"]), float(r[f"{k}_y_m"])) for r in walls for k in ("start", "end")]
        bounds = (min(p[0] for p in spots), min(p[1] for p in spots), max(p[0] for p in spots), max(p[1] for p in spots))
        plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm(
            "A3", "portrait" if portrait else "landscape", plan_width_ratio=0.56)
        scale = select_plan_drawing_scale(
            (0.0, 0.0, (bounds[2] - bounds[0]) * MM_PER_M, (bounds[3] - bounds[1]) * MM_PER_M),
            viewport_width_mm=max(plan_w - 24.0, 40.0), viewport_height_mm=max(plan_h - 34.0, 40.0))
    plan, side, typo = draw_go_eng_hybrid_sheet_chrome(
        c, w, h, project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
        project_code=input_data.project_code or "-", drawing_title_th=page["thai"], drawing_title_en=page["english"],
        scale_text=f"1:{scale}" if scale else "NTS", sheet_no=sheet_no, sheet_tag="A3P" if portrait else "A3L",
        status_text=status, short_ref=short_audit_ref(audit_tag), plan_width_ratio=0.56, show_side_panel=True)
    x, y, width, height = plan
    top = draw_go_eng_view_title(c, x, y + height, page["thai"], page["english"], f"1:{scale}" if scale else "NTS", typo,
                                 max_width=width - 2 * mm)
    electrical = input_data.calc_results["electrical"]
    if scale:
        _draw_plan(c, (x, y, width, top - y), side, typo, page, electrical, geometry, bounds, scale)
    elif page["kind"] == "riser":
        _draw_riser(c, (x, y, width, top - y), side, typo, page, electrical, geometry)
    else:
        _draw_meets(c, (x, y, width, top - y), side, typo, page)
    return scale


def _device(c: pdf_canvas.Canvas, kind: str, x: float, y: float) -> None:
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.7)
    c.setFillColor(white)
    if kind == "light":
        c.circle(x, y, 3.4, fill=1, stroke=1)
        c.line(x - 2.4, y - 2.4, x + 2.4, y + 2.4)
        c.line(x - 2.4, y + 2.4, x + 2.4, y - 2.4)
    elif kind == "switch":
        c.rect(x - 3, y - 3, 6, 6, fill=1, stroke=1)
        c.line(x - 3, y - 3, x + 3, y + 3)
    elif kind == "receptacle":
        c.circle(x, y, 3.2, fill=1, stroke=1)
        c.line(x - 1.2, y - 1.6, x - 1.2, y + 1.6)
        c.line(x + 1.2, y - 1.6, x + 1.2, y + 1.6)
    else:
        path = c.beginPath()
        path.moveTo(x, y + 4.6)
        for dx, dy in ((4.6, 0), (0, -4.6), (-4.6, 0)):
            path.lineTo(x + dx, y + dy)
        path.close()
        c.drawPath(path, fill=1, stroke=1)


LINE = 13.0  # Text height with Thai marks above and below.


def _name_spot(room: BaseGeometry, half: float, ink: BaseGeometry) -> tuple[float, float]:
    """The spot for a room name nearest to the middle of the room that covers the least conduit and equipment."""
    x0, y0, x1, y1 = room.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    best = (math.inf, cx, cy)
    across, up = int((x1 - x0) / 2 // 8), int((y1 - y0) / 2 // 6)
    steps = [(i * 8.0, j * 6.0) for i in range(-across, across + 1) for j in range(-up, up + 1)]
    for dx, dy in sorted(steps, key=lambda step: (math.hypot(*step), step)):
        area = box(cx + dx - half, cy + dy - 7, cx + dx + half, cy + dy + 8)
        if (dx or dy) and not room.covers(area):
            continue
        covered = ink.intersection(area).length
        if covered < best[0]:
            best = covered, cx + dx, cy + dy
        if best[0] == 0:
            break
    return best[1], best[2]


def _draw_plan(
    c: pdf_canvas.Canvas, plan: tuple[float, float, float, float], side: tuple[float, float, float, float], typo: Any,
    page: dict[str, Any], electrical: dict[str, Any], geometry: dict[str, Any],
    bounds: tuple[float, float, float, float], scale: int,
) -> None:
    x, y, width, height = plan
    unit = MM_PER_M * mm / scale
    left = x + (width - (bounds[2] - bounds[0]) * unit) / 2
    low = y + (height - (bounds[3] - bounds[1]) * unit) / 2
    floor, level, circuits = page["floor"], page["level"], page["circuits"]
    ground = round(float(floor["level_z_m"]) * SCALE)
    lowered = False

    def at(px: float, py: float) -> tuple[float, float]:
        return left + (px - bounds[0]) * unit, low + (py - bounds[1]) * unit

    c.saveState()
    labels = _Labels(c, (x + 2, y + 2, x + width - 2, y + height - 2))
    rooms: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {}
    c.setStrokeColor(HexColor("#A9B2BA"))
    for wall in (r for r in geometry["walls"] if r["floor_id"] == floor["id"]):
        a, b = ((float(wall[f"{k}_x_m"]), float(wall[f"{k}_y_m"])) for k in ("start", "end"))
        c.setLineWidth(max(1.0, float(wall["thickness_m"]) * unit))
        c.line(*at(*a), *at(*b))
        rooms.setdefault(str(wall["room_id"]), []).append((a, b))
    devices = {d["id"]: d for d in electrical["coordination_devices"]}

    def lane(p: Any, index: int) -> tuple[float, float]:
        # Circuits keep their own conduits. Shift each one so that coincident lines stay readable.
        shift = (index - (len(circuits) - 1) / 2) * LANE
        px, py = at(p[0] / SCALE, p[1] / SCALE)
        return px + shift, py + shift

    ink: list[BaseGeometry] = []
    for index, circuit in enumerate(circuits):
        route = circuit["branch_route"]
        ink += [LineString([lane(row["from"], index), lane(row["to"], index)]) for row in route["segments"]
                if row["from"][2] == row["to"][2] and ground <= row["from"][2] <= level]
        for uid, spot in route["terminals"].items():
            if devices[uid]["floor_id"] == floor["id"]:
                px, py = at(spot[0] / SCALE, spot[1] / SCALE)
                ink.append(box(px - 4.6, py - 4.6, px + 4.6, py + 4.6))
    busy = unary_union(ink)
    c.setFillColor(HexColor("#66727D"))
    c.setFont(get_pdf_font_name(bold=False), TEXT)
    for room in geometry["rooms"]:
        sides = rooms.get(str(room["id"]))
        if sides:
            outline = unary_union([LineString([at(*a), at(*b)]) for a, b in sides])
            shape = max(polygonize(outline), key=lambda part: part.area, default=box(*outline.bounds))
            name = _short_room_caption(str(room["name"]))
            half = c.stringWidth(name, get_pdf_font_name(bold=False), TEXT) / 2
            cx, cy = _name_spot(shape, half, busy)
            c.drawCentredString(cx, cy - 4, name)
            labels.taken.append((cx - half, cy - 7, cx + half, cy + 8))

    drawn: list[tuple[str, float, float]] = []
    marks: list[tuple[int, float, float, str]] = []
    for index, circuit in enumerate(circuits):
        route, colour = circuit["branch_route"], INKS[index % len(INKS)]
        c.setStrokeColor(colour)
        longest: tuple[float, float, float] | None = None
        for row, loads in zip(route["segments"], route["segment_loads"], strict=True):
            if row["from"][2] != row["to"][2] or not ground <= row["from"][2] <= level:
                continue
            a, b = lane(row["from"], index), lane(row["to"], index)
            c.setLineWidth(1.5 if loads > 1 else 0.75)
            if row["from"][2] < level:  # Lowered under a beam or beside a pipe.
                lowered = True
                c.setDash(2.4, 1.4)
            c.line(*a, *b)
            c.setDash()
            size = math.dist(a, b)
            if longest is None or size > longest[0]:
                longest = size, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        c.setLineWidth(0.6)
        for uid, spot in route["terminals"].items():
            if devices[uid]["floor_id"] == floor["id"]:
                true = at(spot[0] / SCALE, spot[1] / SCALE)
                c.line(*lane(spot, index), *true)
                drawn.append((devices[uid]["type"], *true))
                labels.hold(*true, 4.6)
        c.setFillColor(colour)
        for spot, name in box_ids(circuit).items():
            if ground <= spot[2] <= level:
                px, py = lane(spot, index)
                c.rect(px - 2.4, py - 2.4, 4.8, 4.8, fill=1, stroke=0)
                marks.append((1, px, py, name))
        if longest:
            marks.append((0, longest[1], longest[2], circuit["circuit_id"]))
    for kind, px, py in drawn:
        _device(c, kind, px, py)
    panel = electrical["service_panel_placement"]
    px, py = at(float(panel["x_m"]), float(panel["y_m"]))
    rising = any(circuit["branch_route"]["riser"] for circuit in circuits)
    home = panel["floor_id"] == floor["id"]
    c.setStrokeColor(INK_PRIMARY)
    c.setFillColor(white)
    c.setLineWidth(1.2)
    if home:
        c.rect(px - 9, py - 5, 18, 10, fill=1, stroke=1)
    if rising:
        c.circle(px, py, 4, fill=1, stroke=1)
        c.circle(px, py, 1.2, fill=1, stroke=1)
    labels.hold(px, py, 9)
    labels.put(px, py, " / ".join(([str(panel["panel_id"])] if home else []) + ([RISER_ID] if rising else [])) or "–", 9)
    unnamed = []
    for _, mx, my, name in sorted(marks):
        try:
            labels.put(mx, my, name, 3)
        except ValueError:
            unnamed.append(name)
    c.restoreState()

    sx, sy, sw, sh = side
    rows = []
    for circuit in circuits:
        route = circuit["branch_route"]
        here = sum(1 for uid in route["terminals"] if devices[uid]["floor_id"] == floor["id"])
        rows.append((circuit["circuit_id"], KINDS.get(circuit["type"], circuit["type"]), f"{here}/{len(route['terminals'])}",
                     f"{circuit['conduit_size_mm']:g}", route["peak_conductors"],
                     sum(1 for spot in route["boxes"] if ground <= spot[2] <= level)))
    cursor = draw_go_eng_panel_table(
        c, sx, sy + sh - 4, sw, section_title="วงจรในแผ่นนี้",
        headers=("วงจร", "งาน", "จุด", "ท่อ มม.", "สายสูงสุด", "กล่อง"), rows=rows,
        col_ratios=(38, 82, 36, 42, 50, 36), right_align_cols={2, 3, 4, 5}, font_size=TEXT, typo=typo, min_y=sy,
        require_complete=True)
    notes = [
        f"แนวราบเหนือพื้นชั้นนี้ {page['run_m']:.3f} ม. ระดับ {level / SCALE:+.3f} ม.",
        "เส้นหนาคือช่วงใช้ร่วมหลายจุดในวงจรเดียว เส้นบางคือช่วงของจุดเดียว",
        "แต่ละวงจรมีท่อของตัวเอง เส้นเยื้องกันในภาพเพื่อให้อ่านได้ ระยะจริงใช้แกนเดียวกัน",
        "สี่เหลี่ยมทึบ JB คือกล่องพักสาย วงกลมกากบาทคือโคม สี่เหลี่ยมขีดคือสวิตช์ "
        "วงกลมสองขีดคือเต้ารับ สี่เหลี่ยมข้าวหลามตัดคือเครื่อง",
        "จุด หมายถึงจำนวนในชั้นนี้ต่อทั้งวงจร สายสูงสุดคือจำนวนตัวนำในช่วงที่มากที่สุด",
        "ระยะและระดับทุกช่วงอยู่ใน BOQ-ELEC แผ่น " + SHEET_NAME,
    ]
    if rising:
        notes.insert(1, f"ทุกวงจรข้ามชั้นที่ {RISER_ID} เหนือ {panel['panel_id']} จุดเดียว")
    if lowered:
        notes.insert(1, "เส้นประคือช่วงที่ลดระดับลอดใต้คานหรือหลบท่อน้ำ")
    if unnamed:
        notes.append("ไม่มีที่ว่างเขียนรหัส " + ", ".join(unnamed))
    draw_go_eng_panel_notes(c, sx, cursor - 6, sw, section_title="การอ่านแบบ", notes=notes, typo=typo, min_y=sy + 4)


def _draw_riser(
    c: pdf_canvas.Canvas, plan: tuple[float, float, float, float], side: tuple[float, float, float, float], typo: Any,
    page: dict[str, Any], electrical: dict[str, Any], geometry: dict[str, Any],
) -> None:
    x, y, width, height = plan
    circuits, panel = page["circuits"], electrical["service_panel_placement"]
    runs = electrical["branch_run_levels"]
    floors = [f for f in sorted(geometry["floors"], key=lambda r: r["floor_number"]) if f["id"] in runs]
    base = float(next(f for f in floors if f["id"] == panel["floor_id"])["level_z_m"])
    low = min(float(f["level_z_m"]) for f in floors)
    high = max(float(f["level_z_m"]) + runs[f["id"]] for f in floors)
    foot, room = y + height * 0.52, height * 0.48 - 84

    def z(value: float) -> float:
        return float(foot + (value - low) / (high - low) * room)

    bold, regular = get_pdf_font_name(bold=True), get_pdf_font_name(bold=False)
    start, end = x + 122, x + width - 8
    c.saveState()
    levels: list[tuple[float, str]] = []
    for floor in floors:
        level = float(floor["level_z_m"])
        for value, text, dash in ((level, f"พื้นชั้น {floor['floor_number']} {level:+.3f}", False),
                                  (level + runs[floor["id"]], f"แนวราบ {level + runs[floor['id']]:+.3f}", True)):
            c.setStrokeColor(HexColor("#8A6D3B") if dash else INK_PRIMARY)
            c.setLineWidth(0.7 if dash else 1.4)
            c.setDash(*((5, 3) if dash else ()))
            c.line(start - 4, z(value), end, z(value))
            c.setDash()
            levels.append((z(value) - 4, text))
    c.setFillColor(INK_PRIMARY)
    c.setFont(regular, TEXT)
    below = -math.inf
    for spot, text in sorted(levels):  # A run just under the next floor needs a line of its own.
        below = max(spot, below + LINE)
        c.drawString(x + 2, below, text)
    middle = base + float(panel["mounting_height_m"])
    c.setStrokeColor(INK_PRIMARY)
    c.setFillColor(HexColor("#E8EEF4"))
    c.setLineWidth(1.2)
    c.rect(start, z(middle) - 9, end - start, 18, fill=1, stroke=1)
    c.setFillColor(ACCENT_NAVY)
    c.setFont(bold, TEXT)
    c.drawCentredString((start + end) / 2, z(middle) - 4, f"{panel['panel_id']} กึ่งกลางตู้ {middle:+.3f}")
    step = (end - start) / len(circuits)
    for index, circuit in enumerate(circuits):
        route = circuit["branch_route"]
        px = start + step * (index + 0.5)
        top = route["riser"]["to_z"] / SCALE if route["riser"] else base + runs[panel["floor_id"]]
        c.setStrokeColor(INKS[index % len(INKS)])
        c.setLineWidth(1.3)
        c.line(px, z(middle) + 9, px, z(top))
        c.line(px, z(top), px + min(5.0, step / 3), z(top))
        c.saveState()
        c.translate(px + 3.5, z(high) + 8)
        c.rotate(90)
        c.setFillColor(INK_PRIMARY)
        c.setFont(bold, TEXT)
        c.drawString(0, 0, circuit["circuit_id"])
        c.restoreState()
    c.restoreState()

    slots = floor_openings(electrical, geometry)
    if slots:
        under = draw_go_eng_panel_table(
            c, x, y + height * 0.52 - 14, width - 6, section_title="ช่องผ่านพื้นที่ต้องกำหนด",
            headers=("ช่อง", "พื้นชั้น", "ระดับ (ม.)", "X (ม.)", "Y (ม.)", "พื้นหนา (ม.)", "ท่อ"),
            rows=[(s["id"], s["floor_number"], f"{s['level_m']:+.3f}", f"{s['x_m']:.3f}", f"{s['y_m']:.3f}",
                   "รอข้อมูล" if s["thickness_m"] is None else f"{float(s['thickness_m']):.3f}",
                   " ".join(f"{n}x{size:g}" for size, n in s["conduits"])) for s in slots],
            col_ratios=(44, 46, 58, 52, 52, 66, 90), right_align_cols={1, 2, 3, 4, 5}, font_size=TEXT, typo=typo,
            min_y=y, require_complete=True)
        under = draw_go_eng_panel_notes(
            c, x, under - 6, width - 6, section_title="การอ่านช่องผ่านพื้น", typo=typo, min_y=y,
            notes=["ท่อ เขียนเป็นจำนวนคูณขนาดเรียก มม. ทุกวงจรใช้แกนวัดเดียวกัน ตำแหน่งจริงต้องเรียงแยกท่อ",
                   "ขนาดช่อง เหล็กเสริมรอบช่อง และวัสดุกันไฟลามรอวิศวกร", "คานและท่อน้ำที่แนวพบอยู่ในแผ่นถัดไป"])
    else:
        under = draw_go_eng_panel_notes(
            c, x, y + height * 0.52 - 14, width - 6, section_title="ช่องผ่านพื้น", typo=typo, min_y=y,
            notes=["ไม่มีวงจรผ่านพื้น", "คานและท่อน้ำที่แนวพบอยู่ในแผ่นถัดไป"])

    # A circuit can appear on several storey plans. Count each frozen route only here, before BOQ waste.
    by_size: dict[float, list[dict[str, Any]]] = {}
    for circuit in circuits:
        by_size.setdefault(float(circuit["conduit_size_mm"]), []).append(circuit["branch_route"])
    lengths = ("shared_m", "individual_m", "conduit_m", "wire_m")
    draw_go_eng_panel_table(
        c, x, under - 6, width - 6, section_title="ระยะท่อวงจรย่อยแยกตามขนาด ก่อนเผื่อ (ม.)",
        headers=("ท่อ (มม.)", "วงจร", "ท่อร่วม", "ท่อเดี่ยว", "ท่อรวม", "สายรวม"),
        rows=[(f"{size:g}", len(group), *(f"{math.fsum(r[k] for r in group):.2f}" for k in lengths))
              for size, group in sorted(by_size.items())],
        col_ratios=(60, 40, 62, 62, 62, 66), right_align_cols=set(range(6)), font_size=TEXT, typo=typo,
        min_y=y, require_complete=True)

    sx, sy, sw, sh = side
    rows: list[tuple[Any, ...]] = [(circuit["circuit_id"], f"{r['shared_m']:.2f}", f"{r['individual_m']:.2f}", f"{r['conduit_m']:.2f}",
             f"{r['wire_m']:.2f}", len(r["boxes"])) for circuit in circuits for r in (circuit["branch_route"],)]
    totals = [math.fsum(circuit["branch_route"][k] for circuit in circuits) for k in lengths]
    rows.append(("รวม", *(f"{v:.2f}" for v in totals), sum(len(circuit["branch_route"]["boxes"]) for circuit in circuits)))
    cursor = draw_go_eng_panel_table(
        c, sx, sy + sh - 4, sw, section_title="ระยะตามแนวแกน (ม.)",
        headers=("วงจร", "ท่อร่วม", "ท่อเดี่ยว", "ท่อรวม", "สายรวม", "กล่อง"), rows=rows,
        col_ratios=(40, 48, 50, 48, 54, 38), right_align_cols={1, 2, 3, 4, 5}, font_size=TEXT, typo=typo, min_y=sy,
        require_complete=True)
    draw_go_eng_panel_notes(
        c, sx, cursor - 6, sw, section_title="ข้อกำหนดและงานที่รอ", typo=typo, min_y=sy + 4,
        notes=[f"ท่อช่วงร่วมนับครั้งเดียว สายนับทุกตัวนำ BOQ-ELEC เผื่อ {(CABLE_WASTE_FACTOR - 1) * 100:.0f}% จากยอดนี้",
               *route_holds(circuits, electrical)])


def _draw_meets(
    c: pdf_canvas.Canvas, plan: tuple[float, float, float, float], side: tuple[float, float, float, float], typo: Any,
    page: dict[str, Any],
) -> None:
    x, y, width, height = plan
    cursor = y + height - 8
    if page["rows"]:
        draw_go_eng_panel_table(
            c, x, y + height - 8, width - 6, section_title="แนวร่างที่ผิวแตะหรือซ้อนกัน ต้องแก้ก่อนใช้",
            headers=MEET_HEADERS, rows=[meet_cells(row) for row in page["rows"]], col_ratios=(72, 92, 96, 118, 66),
            right_align_cols={4}, font_size=TEXT, typo=typo, min_y=y, require_complete=True)
    else:
        if not page["met"]:
            cursor = draw_go_eng_panel_notes(
                c, x, cursor, width - 6, section_title="ผลเทียบผิวท่อ", typo=typo, min_y=y,
                notes=["ไม่พบแนวท่อแตะตัวคานคอนกรีตหรือท่อน้ำที่มีแกนครบ เสา โครงหลังคาและโครงฝ้ายังไม่ได้ตรวจ"]) - 6
        if page["shown"]:
            cursor = draw_go_eng_panel_table(
                c, x, cursor, width - 6, section_title=f"ท่อแนวราบต่ำกว่าผิวฝ้า {WAITING}", headers=SHOWN_HEADERS,
                rows=[(r["circuit_id"], f"{r['room']} · {wall_note(r['wall'])}", "{:.3f} {:.3f} {:+.3f}".format(*r["xyz_m"]), f"{r['length_mm']:.1f}",
                       f"{r['below_ceiling_mm']:.1f}") for r in page["shown"]],
                col_ratios=(50, 118, 136, 66, 76), right_align_cols={3, 4}, font_size=TEXT, typo=typo, min_y=y,
                require_complete=True) - 6
        if page["shown"] is not None:
            draw_go_eng_panel_notes(
                c, x, cursor, width - 6, section_title="ท่อกับผิวฝ้าและจุดติดตั้ง", typo=typo, min_y=y,
                notes=ceiling_notes(page["shown"], page["anchors"]))
    sx, sy, sw, sh = side
    # A piece drawn in two parts, such as a toilet, covers the same outlet twice.
    behind: dict[str, dict[str, None]] = {}
    for row in page["covered"]:
        behind.setdefault(row["piece"], {})[f"{row['label']} ({row['level_m']:.2f})"] = None
    cursor = draw_go_eng_panel_notes(
        c, sx, sy + sh - 4, sw, section_title="เต้ารับและสวิตช์หลังเฟอร์นิเจอร์", typo=typo, min_y=sy + 4,
        notes=[*(f"{piece}: {', '.join(names)}" for piece, names in sorted(behind.items())),
               "ตัวเลขในวงเล็บคือความสูงจากพื้น (ม.) เฟอร์นิเจอร์เป็นผังแนะนำ ย้ายของหรือย้ายจุดก่อนติดตั้ง"]
        if behind else ["ไม่พบในผังเฟอร์นิเจอร์แนะนำ"])
    draw_go_eng_panel_notes(
        c, sx, cursor - 6, sw, section_title="ข้อจำกัดของการเทียบ", typo=typo, min_y=sy + 4,
        notes=[*page["limits"], f"ช่วงที่พบทุกช่วงอยู่ใน BOQ-ELEC แผ่น {SHEET_NAME}"])


def electrical_route_book_sheet(
    book: Any, electrical: dict[str, Any], geometry: dict[str, Any], water: dict[str, Any] | None = None,
) -> None:
    """List every leg from the panel to each device. Nothing here enters a price."""
    circuits = routed_circuits(electrical)
    if not circuits:
        return
    page = book.create_sheet(SHEET_NAME)
    bold, wrap = Font(name="Sarabun", bold=True), Alignment(wrap_text=True, vertical="center")

    def line(values: tuple[Any, ...], *, title: bool = False) -> None:
        page.append(values)
        for cell in page[page.max_row]:
            cell.alignment = wrap
            cell.font = bold if title else Font(name="Sarabun")
            if isinstance(cell.value, float):
                cell.number_format = "0.000"

    line(("แนวท่อร้อยสายเบื้องต้นรายช่วง ไม่รวมในราคาซ้ำ ห้ามใช้สั่งซื้อหรือก่อสร้าง",), title=True)
    line(("วงจร", "ช่วง", "จาก", "ถึง", "แนวราบ (ม.)", "แนวตั้ง (ม.)", "รวม (ม.)", "ระดับต่ำสุด (ม.)",
          "ระดับสูงสุด (ม.)", "ท่อ (มม.)", "ตัวนำ (เส้น)", "จุดที่ใช้ช่วงนี้", "การใช้ท่อ"), title=True)
    for circuit in circuits:
        for leg in route_legs(circuit, electrical):
            line((leg["circuit_id"], leg["number"], leg["from"], leg["to"], leg["level_m"], leg["vertical_m"],
                  leg["length_m"], leg["low_m"], leg["high_m"], float(circuit["conduit_size_mm"]), leg["conductors"],
                  leg["loads"], "ร่วม" if leg["shared"] else "เดี่ยว"))
    page.append(())
    line(("วงจร", "กล่อง", "ท่อร่วม (ม.)", "ท่อเดี่ยว (ม.)", "ท่อรวม (ม.)", "สายรวม (ม.)", "ข้ามชั้น"), title=True)
    for circuit in circuits:
        route = circuit["branch_route"]
        line((circuit["circuit_id"], len(route["boxes"]), float(route["shared_m"]), float(route["individual_m"]),
              float(route["conduit_m"]), float(route["wire_m"]), RISER_ID if route["riser"] else "–"))
    page.append(())
    line(("กล่อง", "วงจร", "X (ม.)", "Y (ม.)", "ระดับ (ม.)"), title=True)
    for circuit in circuits:
        for spot, name in box_ids(circuit).items():
            line((name, circuit["circuit_id"], *(v / SCALE for v in spot)))
    page.append(())
    water = water or {"pipes": [], "unchecked": [], "available": False}
    line(("ช่วง", "พบกับ", "ชนิด", "รหัส", "X (ม.)", "Y (ม.)", "Z (ม.)", "ผิวถึงผิว (มม.)", "แนว"), title=True)
    for row in conduit_meets(electrical, geometry, water):
        kind = beam_name(row) if row["kind"] == "beam" else f"{row['system']} {row['outside_mm']:g} มม."
        line((row["leg_id"], row["name"], kind, row["other_id"], *(float(v) for v in row["xyz_m"]),
              float(row["clearance_mm"]), "ตั้ง" if row["upright"] and not row["level"] else "ราบ"
              if row["level"] and not row["upright"] else "ราบและตั้ง"))
    page.append(())
    shown = conduits_below_ceiling(electrical, geometry)
    line(("ช่วงใต้ฝ้า", "วงจร", "ห้อง", "ยาว (มม.)", "X (ม.)", "Y (ม.)", "Z (ม.)", "ใต้ฝ้า (มม.)", "สถานะ", "จาก", "ถึง",
          "ผนังที่ใกล้สุด"), title=True)
    for row in shown or []:
        line((row["leg_id"], row["circuit_id"], row["room"], float(row["length_mm"]), *(float(v) for v in row["xyz_m"]),
              float(row["below_ceiling_mm"]), WAITING, row["from"], row["to"], wall_note(row["wall"])))
    page.append(())
    line(("ช่องพื้น", "ชั้น", "ระดับ (ม.)", "X (ม.)", "Y (ม.)", "ท่อ", "วงจร"), title=True)
    for slot in floor_openings(electrical, geometry):
        line((slot["id"], slot["floor_number"], slot["level_m"], slot["x_m"], slot["y_m"],
              " ".join(f"{n}x{size:g}" for size, n in slot["conduits"]), " ".join(slot["circuits"])))
    page.append(())
    line(("งานที่รอ",), title=True)
    for text in (*open_air_note(electrical, geometry), *route_holds(circuits, electrical), *meet_limits(water),
                 *ceiling_notes(shown, plan_anchors(electrical, geometry))):
        line((text,))
        page.merge_cells(start_row=page.max_row, end_row=page.max_row, start_column=1, end_column=13)
    page.merge_cells("A1:M1")
    for column, width in zip("ABCDEFGHIJKLM", (12, 14, 24, 24, 14, 14, 14, 16, 16, 12, 14, 16, 14), strict=True):
        page.column_dimensions[column].width = width
    page.freeze_panes = "A3"
