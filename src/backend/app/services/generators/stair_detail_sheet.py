"""Stair section, plan and level schedule, added behind the opening cards of A-11.

Black lines are values of the Run. Dashed red lines are draft guards for places where the Run has none.
The flight and landing thicknesses come from Civil V2. An older Run shows those of the 3D model.
"""
from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import white
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.stair_detail import GAP_DRAFT, GUARD_DRAFT, LANDING_SLAB, WAIST, local_shape
from app.services.generators.open_area_sheets import (
    CONCRETE,
    DRAFT,
    PALE,
    PLAN_RATIO,
    WALL,
    WATER,
    DetailView,
    detail_panel,
    detail_sheet,
    fit_scale,
    level_text,
)
from app.services.generators.house_locator import (
    HouseLocatorContext,
    draw_chrome_house_locator,
    draw_house_locator,
)
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_view_title,
)

Row = dict[str, Any]
FLOOR_SLAB = 150.0
KEY_PLAN = 60 * mm  # Largest height of the key plan at the foot of the side column.
OPEN_TEXT = {
    "edge_guard": ("ขอบชานบน ไม่มีราวกันตก", "เพิ่มราว และจุดยึด"),
    "window_guard": ("ขอบล่างหน้าต่าง เทียบชานพัก", "ราวกันตก กระจกนิรภัย"),
    "rail_gap": ("ช่องว่างลูกกรง ตามแบบเดิม", f"ลดเหลือไม่เกิน {GAP_DRAFT:.0f} (ร่าง)"),
    "narrow_access": ("ช่องเข้าออก แคบกว่าช่องเดิน", "ขยายชาน หรือยอมรับค่าจริง"),
    "headroom": ("ระยะศีรษะ ยังไม่มีผลวัด", "วัดจากคาน และหลังคา"),
    "structure": ("คอนกรีตบันได ยังไม่ได้ออกแบบ", "วิศวกรออกแบบ ท้อง ชาน คานรับ"),
    "not_in_bill": ("ราวบันได ไม่มีใน BOQ", "เลือกวัสดุ แล้วถอดราคา"),
    "guard_review": ("ราวกันตก คำนวณเบื้องต้น", "วิศวกรตรวจแรง จุดยึด รอยเชื่อม"),
    "guard_price": ("ราวบันได รอราคาสินค้าจริง", "เลือกสินค้า แล้วขอใบเสนอราคา"),
}
# These two do not change the shape. They stand in ASSUMPTION-REGISTER only.
REGISTER_ONLY = frozenset({"guard_review", "guard_price"})
UNITS = {"m": "ม.", "mm": "มม.", "m3": "ม³", "place": "จุด"}


def _plan_points(row: Row, vertices: list[Any]) -> Any:
    return local_shape(row, Polygon([p[:2] for p in vertices]))


def _guard_line(guard: Row) -> list[list[float]]:
    return [[1000 * value for value in point] for point in guard["line_m"]]


def _station(row: Row, point: Any) -> float:
    """Distance of a building point along the first flight."""
    return float(local_shape(row, Point(point[0], point[1])).x)


def stair_notes(row: Row) -> list[str]:
    quantity, head, design = row["quantity"], row["headroom"], row["design"]
    rises = [b["level_mm"] - a["level_mm"] for a, b in zip(row["steps"], row["steps"][1:])]
    notes = [f"ลูกตั้ง {len(row['steps'])} × {row['rise_mm']:.2f} มม. รวม {(row['top_mm'] - row['bottom_mm']) / 1000:.3f} ม. "
             f"ต่างกันระหว่างขั้นไม่เกิน {max(rises) - min(rises):.2f} มม. เป็นระดับโครงร่าง ยังไม่หักวัสดุปิดผิว"]
    if row["edges"]:
        notes.append("ชานบนมีด้านเปิดลงช่องบันได " + ", ".join(
            f"ยาว {e['length_mm'] / 1000:.2f} ม. สูง {e['drop_mm'] / 1000:.2f} ม." for e in row["edges"])
            + (f" มีราว {row['edges'][0]['guard']['code']} สูง {row['edges'][0]['guard']['top_above_floor_mm']:.0f} มม."
               if "guard" in row["edges"][0] else f" แบบเดิมไม่มีราว เส้นแดงคือร่างราวสูง {GUARD_DRAFT:.0f} มม."))
    for window in row["windows"]:
        if window["above_landing_mm"] < GUARD_DRAFT:
            side = "ต่ำกว่า" if window["above_landing_mm"] < 0 else "สูงกว่า"
            notes.append(f"หน้าต่างหลังชานพักมีขอบล่าง{side}ชาน {abs(window['above_landing_mm']):.0f} มม. "
                         + ("แผ่นชานตัดผ่านหน้าช่องกระจก " if window["slab_crosses"] else "")
                         + (f"มีราว {window['guard']['code']} หน้ากระจก ช่องกระจกต้องเป็นกระจกนิรภัย ยึดปลายราวกับเสาเอ็นข้างช่อง"
                            if "guard" in window else "ต้องเลือกราวหน้ากระจกพร้อมกระจกนิรภัย หรือแบ่งช่องหน้าต่าง"))
    rail = row["rail"].get("guard")
    notes.append(f"ราวสูง {row['rail']['height_mm']:.0f} มม. จากจมูกขั้น "
                 + (f"ซี่ขั้นละ {rail['infill']['between'] + 1} ต้น เว้น {row['rail']['gap_mm']:.0f} มม. เสาปลาย {rail['post']['section']} "
                    f"สเตนเลส 304 หน่วยแรง {rail['post']['stress_mpa']:.0f} จากที่ยอมให้ {rail['post']['allowable_mpa']:.0f} MPa "
                    "แผ่นฐานยึดข้างท้องบันได เพราะเสาห่างขอบขั้นเพียง 25 มม." if rail else
                    f"ลูกกรงขั้นละต้น เว้น {row['rail']['gap_mm']:.0f} มม. และราวไม่ต่อกันที่ชานพัก ยังไม่มีชนิดเหล็ก แผ่นฐาน หรือสมอ"))
    if rail:
        notes.append("แรงที่ราว 0.89 kN หรือ 0.73 kN/m ตาม ASCE 7 เพราะกฎกระทรวง 2566 ไม่ได้กำหนดค่านี้")
    if head["measured_mm"] is not None:
        notes.append(f"ระยะศีรษะต่ำสุด {head['measured_mm']:.0f} มม. เทียบเกณฑ์ในแบบ {head['minimum_mm']:.0f} มม. "
                     "ไม่รวมฝ้าหรืองานระบบที่ยังไม่มีในข้อมูล")
    notes.append(f"ใต้ชานพักสูง {row['under_landing_mm'] / 1000:.2f} ม. ต้องกั้นหรือปิดไม่ให้เดินเข้า")
    notes.append(f"ปริมาณตามแบบ ลูกนอน {quantity['tread_m2']:.2f} ลูกตั้ง {quantity['riser_m2']:.2f} "
                 f"ชานพัก {quantity['landing_m2']:.2f} ม² "
                 + (f"คอนกรีตบันได {design['concrete_m3']:.2f} ม³ อยู่ใน BOQ แล้ว ท้องบันได {row['waist_mm']:.0f} และชาน "
                    f"{row['landing_mm']:.0f} มม. เหล็ก {', '.join(design['bars'])} สองหน้า รับด้วยคาน {', '.join(design['beam_codes'])} "
                    "เป็นผลคำนวณเบื้องต้น" if design.get("passed") else
                    f"ยังไม่อยู่ใน BOQ ท้องบันได {WAIST:.0f} และชาน {LANDING_SLAB:.0f} มม. เป็นค่าของภาพ 3 มิติ"))
    return notes


def _wall_cuts(view: DetailView, row: Row, middle: float) -> None:
    """Walls across the stair at the cut line, with the openings that the line passes through."""
    low, high = row["bottom_mm"], row["top_mm"] + GUARD_DRAFT
    openings = [*row["windows"], *({**p, "sill_mm": p["level_mm"], "head_mm": None} for p in row["passages"])]
    for wall in row["walls"]:
        line = local_shape(row, wall["line"])
        (ax, ay), (bx, by) = line.coords[0], line.coords[-1]
        if abs(ax - bx) > 1 or not min(ay, by) < middle < max(ay, by):
            continue
        half = wall["thick"] / 2
        view.pen(INK_PRIMARY, 0.6)
        view.box(ax - half, max(wall["base"], low), ax + half, min(wall["top"], high), WALL)
        for opening in openings:
            (px, py), (qx, qy) = local_shape(row, LineString(opening["line_mm"])).coords
            head = min(opening["head_mm"] or wall["top"], high)
            if (abs(px - ax) > 1 or not min(py, qy) < middle < max(py, qy) or opening["sill_mm"] >= head
                    or not wall["base"] <= opening["sill_mm"] < wall["top"]):
                continue
            view.box(ax - half, opening["sill_mm"], ax + half, head, white)
            if opening["head_mm"]:
                view.pen(WATER, 0.9)
                view.line((ax, opening["sill_mm"]), (ax, head))
                view.pen(INK_PRIMARY, 0.6)


def _section(view: DetailView, row: Row, length: float) -> None:
    c, stair = view.c, row["stair"]
    going, turn, top, bottom = row["going_mm"], row["turn_mm"], row["top_mm"], row["bottom_mm"]
    flights, landings = stair["flights"], {r["id"]: r for r in stair["landings"]}
    turn_s = _plan_points(row, landings["LANDING-TURN"]["vertices_mm"]).bounds
    top_s = _plan_points(row, landings["LANDING-TOP"]["vertices_mm"]).bounds
    first = _plan_points(row, flights[0]["treads"][0]["vertices_mm"]).bounds
    middle = (first[1] + first[3]) / 2
    _wall_cuts(view, row, middle)
    view.pen(INK_PRIMARY, 0.7)
    view.box(-150, bottom - FLOOR_SLAB, length + 150, bottom, CONCRETE)
    view.box(top_s[0], top - FLOOR_SLAB, top_s[2], top, CONCRETE)
    view.box(turn_s[0], turn - row["landing_mm"], turn_s[2], turn, CONCRETE)
    slope = math.hypot(going, row["rise_mm"])
    drop = row["waist_mm"] * slope / going
    for index, flight in ((1, flights[1]), (0, flights[0])):
        points: list[tuple[float, float]] = []
        for riser in flight["risers"]:
            s = _station(row, riser["vertices_mm"][0])
            low, high = min(p[2] for p in riser["vertices_mm"]), max(p[2] for p in riser["vertices_mm"])
            points += [(s, low), (s, high)]
        head, foot = points[-2], points[0]
        under = [(head[0], head[1] - drop), (foot[0], max(bottom, foot[1] - drop))]
        view.shape([*points[:-1], *under], CONCRETE if index == 0 else PALE)
        rail = [(_station(row, p), p[2]) for p in flight["outer_rail_centreline_mm"]]
        view.pen(ACCENT_NAVY, 1.1)
        view.line(*rail)
        view.pen(INK_SECONDARY, 0.3)
        for s, z in rail:
            view.line((s, z), (s, z - row["rail"]["height_mm"]))
        view.pen(INK_PRIMARY, 0.7)
        for riser, step in zip(flight["risers"], [s for s in row["steps"] if s["flight"] == flight["id"]]):
            if step["surface_id"].startswith("LANDING"):
                continue
            s = _station(row, riser["vertices_mm"][0])
            forward = 1 if index == 0 else -1
            view.text(s + forward * going / 2, step["level_mm"], str(step["number"]), side="centre", shift=(0, 2.6))
    # Draft guards: seen along the open edge of the top landing, and in front of a low window.
    for edge in row["edges"]:
        guard = edge.get("guard")
        ink, dash, name = (ACCENT_NAVY, (), f"{guard['code']} ") if guard else (DRAFT, (3, 2), "ราว ")
        points = [(p[0], p[1]) for p in _guard_line(guard)] if guard else edge["line_mm"]
        (a, _), (b, _) = local_shape(row, LineString(points)).coords
        base = edge["level_mm"]
        view.pen(ink, 0.8, dash)
        view.line((a, base), (a, base + GUARD_DRAFT), (b, base + GUARD_DRAFT), (b, base))
        view.text((a + b) / 2, base + GUARD_DRAFT / 2, f"{name}{GUARD_DRAFT:.0f}", colour=ink, side="centre")
    low = [w for w in row["windows"] if w["above_landing_mm"] < GUARD_DRAFT]
    if low:
        guard = low[0].get("guard")
        ink, dash, name = (ACCENT_NAVY, (), f"{guard['code']} ") if guard else (DRAFT, (3, 2), "ราว ")
        s = _station(row, _guard_line(guard)[0]) if guard else turn_s[2] - 60
        view.pen(ink, 0.8, dash)
        view.line((s, turn), (s, turn + GUARD_DRAFT))
        view.text(s, turn + GUARD_DRAFT, f"{name}{GUARD_DRAFT:.0f}", colour=ink, side="right", shift=(4, 4))
    lowest = row["headroom"]["lowest"]
    if lowest:
        z = next((x["level_mm"] for x in row["steps"] if x["surface_id"] == lowest["surface_id"]), bottom)
        s = min(max(_station(row, lowest["xyz_mm"]), 250), length - 250)
        view.pen(DRAFT, 0.5)
        view.line((s, z), (s, z + lowest["clear_mm"]))
        kind = {"beam": "ใต้คาน", "slab": "ใต้พื้น", "roof": "ใต้หลังคา", "ceiling": "ใต้ฝ้า"}.get(lowest["kind"], "")
        view.text(s, z + lowest["clear_mm"] / 2, f"{lowest['clear_mm']:.0f} {kind}".strip(), shift=(3, 0))
    c.setDash()
    for level, name in ((bottom, "พื้นล่าง"), (turn, "ชานพัก"), (top, "พื้นบน")):
        view.pen(INK_SECONDARY, 0.35, (5, 2))
        view.line((length + 100, level), (length + 420, level))
        view.text(length + 440, level, level_text(level), shift=(0, 1))
        view.text(length + 440, level, name, shift=(0, -view.size - 1), colour=INK_SECONDARY)
    foot = first[0]
    view.dimension((foot, bottom - FLOOR_SLAB), (turn_s[0], bottom - FLOOR_SLAB), -13,
                   f"{len(flights[0]['treads'])} × {going:.0f} = {turn_s[0] - foot:.0f}")
    view.dimension((turn_s[0], bottom - FLOOR_SLAB), (turn_s[2], bottom - FLOOR_SLAB), -13, f"{turn_s[2] - turn_s[0]:.0f}")
    view.dimension((-150, bottom), (-150, turn), -14, f"{flights[0]['riser_count']} × {row['rise_mm']:.1f}")
    view.dimension((-150, turn), (-150, top), -14, f"{flights[1]['riser_count']} × {row['rise_mm']:.1f}")


def _plan(view: DetailView, row: Row, length: float, width: float) -> None:
    stair = row["stair"]
    for floor in (row["bottom_mm"], row["top_mm"]):
        for wall in row["walls"]:
            if wall["base"] == floor:
                shape = local_shape(row, wall["band"]).intersection(Polygon(
                    [(-150, -150), (length + 150, -150), (length + 150, width + 150), (-150, width + 150)]))
                if not shape.is_empty and shape.geom_type == "Polygon":
                    view.pen(INK_PRIMARY, 0.5)
                    view.shape(list(shape.exterior.coords), WALL)
    for passage in row["passages"]:
        (ax, ay), (bx, by) = local_shape(row, LineString(passage["line_mm"])).coords
        dx, dy = (80, 0) if abs(ax - bx) < 1 else (0, 80)
        view.box(min(ax, bx) - dx, min(ay, by) - dy, max(ax, bx) + dx, max(ay, by) + dy, white, stroke=False)
    for window in row["windows"]:
        view.pen(WATER, 1.2)
        view.line(*local_shape(row, LineString(window["line_mm"])).coords)
    view.pen(INK_PRIMARY, 0.6)
    for landing in stair["landings"]:
        view.shape(list(_plan_points(row, landing["vertices_mm"]).exterior.coords), white)
    for flight in stair["flights"]:
        for tread in flight["treads"]:
            shape = _plan_points(row, tread["vertices_mm"])
            view.pen(INK_PRIMARY, 0.45)
            view.shape(list(shape.exterior.coords), white)
            view.text(shape.centroid.x, shape.centroid.y, str(tread["riser_index"]), side="centre", shift=(0, -2.4))
        for name in ("outer_rail_centreline_mm", "inner_rail_centreline_mm"):
            if flight.get(name):
                view.pen(ACCENT_NAVY, 1.0)
                view.line(*local_shape(row, LineString([p[:2] for p in flight[name]])).coords)
    for landing, text in zip(stair["landings"], ("ขึ้น", "ชานพัก", "ลง")):
        middle = _plan_points(row, landing["vertices_mm"]).centroid
        view.text(middle.x, middle.y, text, side="centre", shift=(0, 2))
        view.text(middle.x, middle.y, level_text(landing["level_mm"]), side="centre", shift=(0, -view.size))
    for edge in (*row["edges"], *(w for w in row["windows"] if "guard" in w)):
        guard = edge.get("guard")
        view.pen(ACCENT_NAVY if guard else DRAFT, 1.4, () if guard else (3, 2))
        shape = local_shape(row, LineString([p[:2] for p in _guard_line(guard)] if guard else edge["line_mm"]))
        view.line(*shape.coords)
        if guard:
            # A window guard is long, so its code goes to the end, clear of the landing text.
            low = min(y for _, y in shape.coords) if "sill_mm" in edge else shape.centroid.y
            view.text(shape.centroid.x, low, guard["code"], colour=ACCENT_NAVY, side="right", shift=(-3, 3 if "sill_mm" in edge else -2))
    view.c.setDash()
    view.dimension((0, width + 75), (length, width + 75), 11, f"{length:.0f}")
    view.dimension((-75, 0), (-75, width), -11, f"{width:.0f}")


def _rail_foot(view: DetailView, row: Row) -> None:
    """Two treads with the seated posts of the model. The fixing is shown as missing, not as a design."""
    going, rise, height, rail = row["going_mm"], row["rise_mm"], 420.0, row["rail"].get("guard")
    view.pen(INK_PRIMARY, 0.7)
    view.shape([(0, 0), (0, rise), (going, rise), (going, 2 * rise), (2 * going, 2 * rise), (2 * going, rise * .6),
                (going * .5, -rise * .5), (0, -rise * .5)], CONCRETE)
    for index in (0, 1):
        x, z = index * going + 25, (index + 1) * rise
        for extra in range((rail["infill"]["between"] if rail else 0) + 1):
            at = x + extra * going / (rail["infill"]["between"] + 1 if rail else 1)
            view.box(at - 10, z, at + 10, z + height, ACCENT_NAVY)
        if rail:
            continue
        view.pen(DRAFT, 0.7, (2, 1.5))
        view.box(x - 25, z - 90, x + 25, z)
        view.pen(INK_PRIMARY, 0.7)
    pitch = going / (rail["infill"]["between"] + 1) if rail else going
    view.dimension((35, rise + height), (pitch + 15, rise + height), 6, f"{row['rail']['gap_mm']:.0f}")
    if rail:
        view.pen(ACCENT_NAVY, 0.7)
        view.box(-50, -20, 100, 130, white)
        for px, pz in ((-25, 5), (75, 5), (-25, 105), (75, 105)):
            view.box(px - 6, pz - 6, px + 6, pz + 6, ACCENT_NAVY)
    view.dimension((0, 0), (0, rise), -8, f"{rise:.1f}")
    if rail:
        view.text(0, -rise * .5, f"แผ่นข้าง {rail['anchors'][0]['plate_mm']:.0f}x{rail['anchors'][0]['plate_mm']:.0f}", colour=ACCENT_NAVY, shift=(0, -12))
        view.text(0, -rise * .5, f"{rail['anchors'][0]['bars']} ฝัง {rail['anchors'][0]['embedment_needed_mm']:.0f}", colour=ACCENT_NAVY,
                  shift=(0, -12 - view.size * 1.2))
    else:
        view.text(0, -rise * .5, "ฐานยึด ยังไม่ออกแบบ", colour=DRAFT, shift=(0, -12))


def _level_rows(steps: list[Row]) -> list[tuple[str, ...]]:
    """The schedule in two halves side by side: step, level and headroom."""
    cells = [(str(s["number"]), level_text(s["level_mm"]),
              "-" if s["headroom_mm"] is None else f"{s['headroom_mm'] / 1000:.2f}") for s in steps]
    half = math.ceil(len(cells) / 2)
    cells += [("", "", "")] * (2 * half - len(cells))
    return [(*cells[i], *cells[i + half]) for i in range(half)]


def draw_stair_sheets(c: pdf_canvas.Canvas, size: tuple[float, float], audit_tag: str, stairs: list[Row], *,
                      project_name: str | None, project_code: str | None, first_page: int,
                      locator_ctx: HouseLocatorContext | None = None,
                      locator_receipts: list[dict[str, Any]] | None = None) -> list[Row]:
    """One sheet per stair. Returns what each page shows."""
    pages: list[Row] = []
    plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm("A3", "landscape", plan_width_ratio=PLAN_RATIO)
    for row in stairs:
        page = first_page + len(pages)
        ring = _plan_points(row, row["stair"]["upper_void_vertices_mm"]).union(
            _plan_points(row, row["stair"]["landings"][-1]["vertices_mm"]))
        _, _, length, width = ring.bounds
        plan_scale = fit_scale(length + 300, width + 300, (plan_w * 0.60) * mm, 66 * mm)
        low_h = (width + 300) / plan_scale + 14
        tall = row["top_mm"] - row["bottom_mm"] + FLOOR_SLAB + GUARD_DRAFT
        scale = fit_scale(length + 300, tall, (plan_w - 44) * mm, (plan_h - low_h - 28) * mm)
        area, side, typo = detail_sheet(c, size, audit_tag, page, ("แบบขยายบันไดและราวกันตก", "STAIR SECTION AND LEVELS"),
                                        f"1:{scale} / 1:{plan_scale} / 1:15", project_name, project_code)
        x, y, full, height = area
        c.saveState()
        draw_go_eng_view_title(c, x, y + height, "รูปตัดบันได", "STAIR SECTION", f"1:{scale}", typo, max_width=full)
        base = y + height - 13 * mm - (tall - FLOOR_SLAB) * mm / scale
        _section(DetailView(c, typo, (x + 16 * mm, base), (-150, row["bottom_mm"]), scale), row, length)
        draw_go_eng_view_title(c, x, y + (low_h + 9) * mm, "แปลนบันได", "STAIR PLAN", f"1:{plan_scale}", typo,
                               max_width=full * .55)
        _plan(DetailView(c, typo, (x + 14 * mm, y + 2 * mm), (-150, -150), plan_scale), row, length, width)
        draw_go_eng_view_title(c, x + full * .66, y + (low_h + 9) * mm, "ฐานราว", "RAIL FOOT", "1:15", typo,
                               max_width=full * .34)
        _rail_foot(DetailView(c, typo, (x + full * .66 + 12 * mm, y + 16 * mm), (0, 0), 15), row)
        c.restoreState()
        found = [r for r in row["open"] if r["code"] not in REGISTER_ONLY]
        free = detail_panel(c, side, typo, [
            {"section_title": "ระดับรายขั้น (ม.)", "headers": ("ขั้น", "ระดับ", "ศีรษะ", "ขั้น", "ระดับ", "ศีรษะ"),
             "col_ratios": (0.12, 0.21, 0.17, 0.12, 0.21, 0.17), "rows": _level_rows(row["steps"])},
            *([{"section_title": "จุดที่ต้องแก้ในแบบ", "headers": ("รายการ", "ค่า", "ต้องทำ"), "col_ratios": (0.40, 0.20, 0.40),
             "rows": [(OPEN_TEXT[r["code"]][0], "-" if r["value"] is None else f"{round(r['value'], 2):g} {UNITS[r['unit']]}",
                       OPEN_TEXT[r["code"]][1]) for r in found]}] if found else [])], stair_notes(row))
        if locator_ctx is not None:
            # The side column is mostly empty below the notes, so the key plan there is large enough to read.
            place: Any = {"sheet_no": f"A-11/{page}", "floor_number": 1, "target_codes": [str(row["shaft_id"])]}
            receipt = (draw_house_locator(c, (side[0], side[1], side[2], min(free, KEY_PLAN)), locator_ctx, **place)
                       if free > 30 * mm else draw_chrome_house_locator(c, size, locator_ctx, **place))
            if locator_receipts is not None:
                locator_receipts.append(receipt)
        pages.append({"page": page, "scale": scale, "plan_scale": plan_scale, **{k: row[k] for k in (
            "shaft_id", "geometry_sha256", "steps", "edges", "windows", "passages", "headroom", "rail", "quantity", "open")}})
    return pages
