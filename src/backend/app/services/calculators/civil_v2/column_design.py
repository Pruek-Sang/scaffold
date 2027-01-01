"""Section and bars of every column segment for its own load. ACI 318-19 Chapters 6, 10 and 22.

Vertical load is checked with the minimum eccentricity. The forces of the whole-building lateral analysis are then
checked together with it, in bending both ways and in shear. Every result stays preliminary for the engineer.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

import numpy as np
from shapely.affinity import scale
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from .cz_purlin_dsm import PURLIN_CATALOG
from .foundation_levels import MIN_PEDESTAL_RATIO, pedestal_side_m
from .load_combinations import evaluate_member_combinations
from .rc_detailing import hook_tie_pitch_mm

Row = dict[str, Any]
SECTIONS_MM = (200, 250, 300, 350, 400)
LONG_SIDES_MM = (450, 500, 550, 600)  # Only for a column that cannot grow on both sides.
HEAD_DROP_MM = 100.0  # A column head may stop this far below the top of the 300 mm ring beam that runs over it.
LEAST_SIDE_RATIO = 0.4  # Short side over long side.
BARS = ((4, 12), (4, 16), (4, 20), (4, 25))  # Corner bars only, so one closed tie holds every bar.
STEEL_RATIO = (0.01, 0.04)
LEAST_BEAM_DEPTH_MM = 350  # Least depth of the beam design. Less room than this needs another opening.
PASSAGE_HEADROOM_M = 2.10  # Same draft limit as the stair flights and the pilot area ledger.
HELP_LIMIT = 1.25  # A column above this demand over strength needs another position, not stiffer neighbours.
MAX_SECOND_ORDER = 1.4  # 6.2.5.3 limit on the total moment over the first-order moment.
STATUS = "PRELIMINARY_ENGINEER_VERIFY"


def _area(dia: float) -> float:
    return math.pi * dia ** 2 / 4


@lru_cache(maxsize=4096)
def _interaction(side: int, count: int, dia: int, fc: float, fy: float, cover: float, tie: int, breadth: int) -> tuple[tuple[float, float], ...]:
    """Design strength points (phi Pn kN, phi Mn kNm) of a section bent over its side, from strain compatibility."""
    edge = cover + tie + dia / 2
    layers = [(edge, count // 2), (side - edge, count // 2)]
    steel = count * _area(dia)
    beta = min(0.85, max(0.65, 0.85 - 0.05 * (fc - 28) / 7))
    top = 0.65 * 0.80 * (0.85 * fc * (side * breadth - steel) + fy * steel) / 1000
    points = [(top, 0.0)]
    for step in range(400, 9, -5):
        c = side * step / 200
        a = min(side, beta * c)
        force = 0.85 * fc * a * breadth
        moment = force * (side - a) / 2
        tension = 0.0
        for depth, bars in layers:
            strain = 0.003 * (c - depth) / c
            stress = max(-fy, min(fy, strain * 200_000))
            if depth < a:
                stress -= 0.85 * fc
            force += stress * bars * _area(dia)
            moment += stress * bars * _area(dia) * (side / 2 - depth)
            tension = max(tension, -strain)
        yield_strain = fy / 200_000
        phi = 0.65 + 0.25 * min(1.0, max(0.0, (tension - yield_strain) / 0.003))
        points.append((min(top, phi * force / 1000), phi * moment / 1e6))
    points.append((-0.90 * steel * fy / 1000, 0.0))
    return tuple(points)


def _moment_strength(points: tuple[tuple[float, float], ...], axial: float) -> float:
    """Largest design moment at one axial load, zero outside the axial range."""
    best = 0.0
    for (p1, m1), (p2, m2) in zip(points, points[1:], strict=False):
        lo, hi = min(p1, p2), max(p1, p2)
        if lo <= axial <= hi:
            best = max(best, m1 if hi - lo < 1e-9 else m1 + (m2 - m1) * (axial - p1) / (p2 - p1))
    return best


def _check(side: int, count: int, dia: int, cases: list[Row], clear_mm: float, material: Row, cover: float, tie: int,
           breadth: int | None = None) -> Row:
    """Worst load case for bending over one side. A square section has the same answer both ways."""
    breadth = breadth or side
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    points = _interaction(side, count, dia, fc, fy, cover, tie, breadth)
    gross, steel = side * breadth, count * _area(dia)
    nominal = (0.85 * fc * (gross - steel) + fy * steel) / 1000
    inertia, elastic = breadth * side ** 3 / 12, 4700 * math.sqrt(fc)
    slender = clear_mm / (0.3 * side)
    worst: Row = {}
    for case in cases:
        axial = case["p_kn"]
        first = max(axial, 0.0) * (15 + 0.03 * side) / 1000
        sustained = min(1.0, max(0.0, case["sustained_kn"] / axial)) if axial > 0 else 0.0
        share = 0.0 if axial <= 0 else (0.80 + 25 * steel / gross) * (1 - (15 + 0.03 * side) / side - 0.5 * axial / nominal)
        stiffness = max(0.40, min(0.875, max(0.35, share))) * elastic * inertia / (1 + sustained)
        critical = math.pi ** 2 * stiffness / clear_mm ** 2 / 1000
        room = 1 - axial / (0.75 * critical)
        magnifier = 1.0 if slender <= 22 or axial <= 0 else 1 / room if room > 0 else math.inf
        demand = first * max(1.0, magnifier)
        strength = _moment_strength(points, axial)
        axial_use = axial / points[0][0] if axial > 0 else axial / points[-1][0]
        moment_use = demand / strength if strength > 0 else 0.0 if demand == 0 and axial_use <= 1 else math.inf
        use = max(axial_use, moment_use)
        if not worst or use > worst["utilization"]:
            worst = {"combo_id": case["combo_id"], "pu_kn": round(axial, 3), "mu_knm": round(demand, 3) if math.isfinite(demand) else None,
                     "magnifier": round(magnifier, 3) if math.isfinite(magnifier) else None,
                     "phi_pn_max_kn": round(points[0][0], 3), "phi_mn_knm": round(strength, 3), "utilization": use,
                     "slenderness": round(slender, 2),
                     "passed": use <= 1 and magnifier <= MAX_SECOND_ORDER}
    worst["utilization"] = round(worst["utilization"], 4) if math.isfinite(worst["utilization"]) else None
    return worst


@lru_cache(maxsize=4096)
def _strength_curve(side: int, count: int, dia: int, fc: float, fy: float, cover: float, tie: int, breadth: int) -> tuple[Any, Any]:
    """Axial strengths in rising order with the largest moment at each, ready for interpolation."""
    best: dict[float, float] = {}
    for axial, moment in _interaction(side, count, dia, fc, fy, cover, tie, breadth):
        best[axial] = max(best.get(axial, 0.0), moment)
    order = sorted(best)
    return np.array(order), np.array([best[p] for p in order])


def moment_strength_knm(side: int, count: int, dia: int, axial_kn: float, material: Row, cover: float, tie: int) -> float:
    """Design moment of a square section at one axial load, zero outside its axial range."""
    axials, moments = _strength_curve(side, count, dia, float(material["fc_mpa"]), float(material["fy_main_mpa"]), cover, tie, side)
    return float(np.interp(axial_kn, axials, moments, left=0.0, right=0.0))


def seismic_tie_pitch_mm(width: int, depth: int, bar: int, tie: int) -> int:
    """มยผ. 1301/1302-61 clause 5.2.7.4.1, used over the whole height so that one pitch is built."""
    return 5 * math.floor(min(8 * bar, 24 * tie, min(width, depth) / 2, 300) / 5)


def _tie_pitch(width: int, depth: int, bar: int, tie: int, seismic: bool) -> int:
    pitch = min(150, 25 * math.floor(min(16 * bar, 48 * tie, width, depth) / 25))
    return min(pitch, seismic_tie_pitch_mm(width, depth, bar, tie)) if seismic else pitch


def _check_lateral(width: int, depth: int, count: int, dia: int, cases: list[Row], material: Row, cover: float, tie: int,
                   clear_mm: float, seismic: bool) -> Row:
    """Bending both ways added linearly, with the minimum eccentricity on the axis that bends more, then shear."""
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    axial = np.array([case["p_kn"] for case in cases])
    uses: list[Any] = []
    strengths: list[Any] = []
    floors: list[Any] = []
    elastic = 4700 * math.sqrt(fc)
    for side, breadth, key in ((width, depth, "mx_knm"), (depth, width, "my_knm")):
        axials, moments = _strength_curve(side, count, dia, fc, fy, cover, tie, breadth)
        strength = np.interp(axial, axials, moments, left=0.0, right=0.0)
        critical = math.pi ** 2 * 0.40 * elastic * breadth * side ** 3 / 12 / 2 / clear_mm ** 2 / 1000
        room = 1 - np.maximum(axial, 0.0) / (0.75 * critical)
        slender = clear_mm / (0.3 * side) > 22
        magnifier = np.where(room > 0, 1 / np.maximum(room, 1e-9), np.inf) if slender else np.ones(len(cases))
        demand = np.array([case[key] for case in cases])
        safe = np.where(strength > 0, strength, np.nan)
        uses.append(np.nan_to_num(demand / safe, nan=np.inf, posinf=np.inf))
        floors.append(np.nan_to_num(np.maximum(axial, 0.0) * (15 + 0.03 * side) / 1000 * magnifier / safe, nan=np.inf, posinf=np.inf))
        strengths.append(strength)
    bending = np.maximum(uses[0] + floors[0] + uses[1], uses[0] + uses[1] + floors[1])
    pitch = _tie_pitch(width, depth, dia, tie, seismic)
    shears = []
    for side, breadth, key in ((width, depth, "vx_kn"), (depth, width, "vy_kn")):
        effective = side - cover - tie - dia / 2
        # A tie leg on each side of the bars. Concrete without axial compression is the safe value.
        steel = min(2 * _area(tie) * float(material["fy_tie_mpa"]) * effective / pitch, 0.66 * math.sqrt(fc) * breadth * effective)
        strength_kn = 0.75 * (0.17 * math.sqrt(fc) * breadth * effective + steel) / 1000
        shears.append(np.array([case[key] for case in cases]) / strength_kn)
    shear = shears[0] + shears[1]
    at, cut = int(np.argmax(bending)), int(np.argmax(shear))
    use, shear_use = float(bending[at]), float(shear[cut])
    return {
        "combo_id": cases[at]["combo_id"], "pu_kn": round(float(axial[at]), 3), "mux_knm": round(cases[at]["mx_knm"], 3),
        "muy_knm": round(cases[at]["my_knm"], 3), "phi_mnx_knm": round(float(strengths[0][at]), 3),
        "phi_mny_knm": round(float(strengths[1][at]), 3), "utilization": round(use, 4) if math.isfinite(use) else None,
        "shear_combo_id": cases[cut]["combo_id"], "shear_utilization": round(shear_use, 4),
        "passed": use <= 1 and shear_use <= 1,
    }


def _worst_use(trial: Row) -> float:
    """Largest demand over strength of one trial section. An unstable one counts as infinite."""
    sway = trial.get("lateral")
    uses = [trial["utilization"], *([sway["utilization"], sway["shear_utilization"]] if sway else [])]
    return max(math.inf if use is None else float(use) for use in uses)


def columns_to_help(column_designs: list[Row]) -> frozenset[str]:
    """Columns that can take load from a neighbour that is a little too weak for the sway and cannot grow."""
    floors = {row["floor_number"] for row in column_designs
              if not row["passed"] and row.get("lateral") and 1 < _worst_use(row) <= HELP_LIMIT}
    return frozenset(row["column_id"] for row in column_designs if row["floor_number"] in floors and row["passed"] and row.get("lateral"))


def segment_actions(framing: Row) -> dict[str, Row]:
    """Unfactored load at the foot of each column segment, from the frozen beam reactions above it."""
    ground = min(int(c["floor_number"]) for c in framing["columns"])
    stacks = {str(r["stack_id"]): r["components"] for r in framing["column_reactions"]}
    result = {}
    for column in framing["columns"]:
        number, stack = int(column["floor_number"]), str(column["stack_id"])
        above = [b for b in framing["beams"] if int(b["floor_number"]) > number and stack in b["support_stack_ids"]]
        roof = stacks[stack]
        dead = sum(b["end_reactions_kn"][b["support_stack_ids"].index(stack)]["dead"] for b in above)
        live = sum(b["end_reactions_kn"][b["support_stack_ids"].index(stack)]["live"] for b in above)
        dead += sum(c["self_weight_kn"] for c in framing["columns"]
                    if c["stack_id"] == stack and int(c["floor_number"]) >= number) + roof["dead_roof_equip_kn"]
        depths = [float(b["depth_m"]) for b in above if int(b["floor_number"]) == number + 1]
        result[str(column["id"])] = {
            "dead_kn": dead, "live_kn": live, "roof_live_kn": roof["roof_live_kn"],
            "wind_down_kn": roof["wind_down_kn"], "wind_uplift_kn": roof["wind_uplift_kn"],
            "clear_m": float(column["height_m"]) - (min(depths) if depths else 0.0), "ground": number == ground,
        }
    return result


def _opening_line(item: Row, geometry: Row) -> Any | None:
    """The line of an opening on its wall, or None when the source has no position or width."""
    wall = next((w for w in geometry.get("walls") or () if str(w["id"]) == str(item.get("wall_segment_id"))), None)
    if wall is None or item.get("position_along_wall_m") is None or not item.get("width_m"):
        return None
    line = LineString([(float(wall["start_x_m"]), float(wall["start_y_m"])), (float(wall["end_x_m"]), float(wall["end_y_m"]))])
    first = float(item["position_along_wall_m"])
    return LineString([line.interpolate(first), line.interpolate(first + float(item["width_m"]))])


def _parking_zones(geometry: Row) -> dict[str, list[Any]]:
    """Clear parking floor inside the wall faces, by floor. A column that grows may not reach further into it.

    The way of the car behind the open front is a second zone. A column that already stands proud of a wall may
    slide along that wall, but not into this way.
    """
    zones: dict[str, list[Any]] = {}
    walls: dict[str, list[Any]] = {}
    for w in geometry.get("walls") or ():
        line = LineString([(float(w["start_x_m"]), float(w["start_y_m"])), (float(w["end_x_m"]), float(w["end_y_m"]))])
        if line.length > 0:
            walls.setdefault(str(w.get("floor_id")), []).append(line.buffer(float(w.get("thickness_m") or 0.0) / 2 + 1e-9, cap_style="square"))
    for room in geometry.get("rooms") or ():
        if str(room.get("room_type") or "").lower() != "parking":
            continue
        ring = [(float(v["x_m"]), float(v["y_m"])) for v in sorted(
            (v for v in geometry.get("boundaries") or () if v["room_id"] == room["id"]), key=lambda v: int(v["vertex_order"]))]
        if len(ring) >= 3:
            floor = str(room["floor_id"])
            clear = Polygon(ring).difference(unary_union(walls.get(floor, [])))
            zones.setdefault(floor, []).append(clear)
            for front in geometry.get("openings") or ():
                if front.get("opening_subtype") == "vehicle_open_front" and front.get("room_id") == room["id"]:
                    line = _opening_line(front, geometry)
                    if line is not None:
                        zones[floor].append(clear.intersection(line.buffer(clear.length, cap_style="flat")))
    return zones


def _opening_zones(geometry: Row) -> dict[str, list[Any]]:
    """Line of each door, window and passage, by floor. A column that grows may not stand in one."""
    walls = {str(w["id"]): w for w in geometry.get("walls") or ()}
    zones: dict[str, list[Any]] = {}
    for item in geometry.get("openings") or ():
        wall = walls.get(str(item.get("wall_segment_id")))
        if wall is None or item.get("position_along_wall_m") is None or not item.get("width_m"):
            continue
        line = LineString([(float(wall["start_x_m"]), float(wall["start_y_m"])), (float(wall["end_x_m"]), float(wall["end_y_m"]))])
        first = float(item["position_along_wall_m"])
        span = LineString([line.interpolate(first), line.interpolate(first + float(item["width_m"]))])
        if span.length > 0:
            zones.setdefault(str(wall.get("floor_id") or item.get("floor_id")), []).append(span)
    return zones


def _roof_steel(geometry: Row) -> list[tuple[Any, Any, float]]:
    """Plan body in metres, level, and allowed head drop of each roof member drafted before the columns got their size."""
    from app.services.calculators.roof_support_register import _Bar

    found = []
    for plane in (geometry.get("ancillary_geometry") or {}).get("roof_planes") or ():
        for member in ((plane.get("properties") or {}).get("draft_design") or {}).get("members") or ():
            section = PURLIN_CATALOG[member["section"]]
            bar = _Bar(member, float(section.depth_mm), "")
            body = bar.line.buffer(section.flange_mm * int(member["plies"]) / 2, cap_style="flat")
            # Carport steel frames into the side of a column, so that head cannot stop below it.
            found.append((scale(body, .001, .001, origin=(0, 0)), bar, 1.0 if "canopy" in bar.role else HEAD_DROP_MM))
    return found


def deepest_beams_mm(beams: list[Row], geometry: Row) -> dict[str, int]:
    """Largest depth in 50 mm steps that keeps each beam above the openings under it."""
    levels = {str(f["id"]): float(f.get("level_z_m") or 0.0) for f in geometry.get("floors") or ()}
    walls = {str(w["id"]): w for w in geometry.get("walls") or ()}
    heads = []
    for item in geometry.get("openings") or ():
        wall = walls.get(str(item.get("wall_segment_id")))
        if (wall is None or item.get("position_along_wall_m") is None or not item.get("width_m") or not item.get("height_m")
                or str(wall.get("floor_id")) not in levels):
            continue
        line = LineString([(float(wall["start_x_m"]), float(wall["start_y_m"])), (float(wall["end_x_m"]), float(wall["end_y_m"]))])
        first = float(item["position_along_wall_m"])
        sill = levels[str(wall["floor_id"])] + float(item.get("sill_height_m") or 0.0)
        # A frameless stair passage is as high as its wall. It keeps the headroom of the stair flights.
        height = PASSAGE_HEADROOM_M if item.get("opening_subtype") == "stair_passage" else float(item["height_m"])
        heads.append((LineString([line.interpolate(first), line.interpolate(first + float(item["width_m"]))]), sill, sill + height))
    result: dict[str, int] = {}
    for beam in beams:
        top = float(beam["top_z_m"])
        body = LineString([(beam["start_x_m"], beam["start_y_m"]), (beam["end_x_m"], beam["end_y_m"])]).buffer(
            float(beam["width_m"]) / 2, cap_style="flat")
        room = [50 * math.floor((top - head) / 0.05 + 1e-6) for span, sill, head in heads
                if top > sill + 1e-6 and span.intersection(body).length > 1e-6]
        if room and min(room) >= LEAST_BEAM_DEPTH_MM:
            result[str(beam["id"])] = min(room)
    return result


def _sections(start: tuple[int, int], taken: Any) -> list[tuple[int, int]]:
    """Square sections first. Where a square would stand in the parking bay or an opening, only one side grows."""
    base = taken(start)
    result: list[tuple[int, int]] = []

    def free(pair: tuple[int, int]) -> bool:
        return bool(taken(pair) <= base + 1e-6)

    for side in (s for s in (*SECTIONS_MM, *LONG_SIDES_MM) if s > min(start)):
        square = (max(side, start[0]), max(side, start[1]))
        options = [square] if free(square) else [
            pair for pair in ((start[0], square[1]), (square[0], start[1])) if pair != start and free(pair)]
        if side > SECTIONS_MM[-1]:
            options = [pair for pair in options if pair != square and min(pair) >= LEAST_SIDE_RATIO * max(pair)]
        result += [pair for pair in options if pair not in result]
    return [start, *result]


def design_columns(framing: Row, combinations: Row, profile: Row, geometry: Row | None = None, *,
                   lateral: Row | None = None, grow: frozenset[str] = frozenset(),
                   least: dict[str, tuple[int, int]] | None = None, hook_bar_mm: dict[str, int] | None = None) -> list[Row]:
    """The smallest section, then the least steel, that carries each segment. Upper segments never grow.

    ``lateral`` holds the factored lateral cases per column. The columns in ``grow`` start one section larger.
    ``least`` is the section that the hooks of the edge beams ask for. It applies where the plan and the drafted roof
    steel leave room, on both sides or on one.
    ``hook_bar_mm`` is the smallest hooked beam bar at each column. The ties of that column confine the hook.
    """
    lateral_cases = (lateral or {}).get("column_cases") or {}
    seismic = bool((((lateral or {}).get("record") or {}).get("seismic") or {}).get("applied"))
    zones, cuts = _parking_zones(geometry or {}), _opening_zones(geometry or {})
    steel = _roof_steel(geometry or {}) if least else []
    material = profile["materials"]
    cover, tie = float(profile["covers_mm"]["beam_column"]), 9
    actions = segment_actions(framing)
    rows = []
    stacks: dict[str, list[Row]] = {}
    for column in framing["columns"]:
        stacks.setdefault(str(column["stack_id"]), []).append(column)
    for stack, columns in stacks.items():
        minimum = (0, 0)
        for column in sorted(columns, key=lambda c: -int(c["floor_number"])):
            action, number = actions[str(column["id"])], int(column["floor_number"])
            found = evaluate_member_combinations(
                combinations_bundle=combinations, dead_kn=action["dead_kn"], live_kn=action["live_kn"],
                roof_live_kn=action["roof_live_kn"], wind_down_kn=action["wind_down_kn"], wind_uplift_kn=action["wind_uplift_kn"])
            factors = {c["id"]: c["factors"] for c in combinations["combinations"]}
            cases = [{"combo_id": c["combo_id"], "p_kn": c["p_kn"], "sustained_kn": factors[c["combo_id"]]["D"] * action["dead_kn"]}
                     for c in found["uls_cases"]]
            start = (max(minimum[0], round(1000 * float(column["section_width_m"]))),
                     max(minimum[1], round(1000 * float(column["section_depth_m"]))))
            # The segments below are never smaller, so an upper one also keeps clear of the openings and parking under it.
            under = {str(c["floor_id"]) for c in columns if int(c["floor_number"]) <= number}
            doors = [cut for floor in sorted(under) for cut in cuts.get(floor, [])]
            bays = [bay for floor in sorted(under) for bay in zones.get(floor, [])]
            x, y = float(column["x_m"]), float(column["y_m"])

            def taken(pair: tuple[int, int], bays: list[Any] = bays, doors: list[Any] = doors, x: float = x, y: float = y) -> float:
                body = box(x - pair[0] / 2000, y - pair[1] / 2000, x + pair[0] / 2000, y + pair[1] / 2000)
                # How far the body reaches out of the walls into the bay, then the length of opening it covers.
                reach: list[float] = []
                for bay in bays:
                    shared = body.intersection(bay)
                    if shared.area > 0:
                        x0, y0, x1, y1 = shared.bounds
                        reach.append(min(x1 - x0, y1 - y0))
                return math.fsum(reach) + math.fsum(body.intersection(door).length for door in doors)

            head_mm = 1000 * (float(column["z_bottom_m"]) + float(column["height_m"])) if steel else 0.0

            def in_steel(pair: tuple[int, int], x: float = x, y: float = y, head_mm: float = head_mm) -> float:
                """Plan area of the column head inside roof members that it cannot stop below."""
                body = box(x - pair[0] / 2000, y - pair[1] / 2000, x + pair[0] / 2000, y + pair[1] / 2000)
                area = 0.0
                for plan, bar, drop_mm in steel:
                    shared = body.intersection(plan)
                    if shared.area > 1e-6 and min(
                            bar.under((1000 * u, 1000 * v)) for u, v in shared.exterior.coords) < head_mm - drop_mm:
                        area += shared.area
                return area

            wanted = (least or {}).get(str(column["id"]))
            refused = False
            if wanted:
                roomy = (max(start[0], wanted[0]), max(start[1], wanted[1]))
                before = taken(start), in_steel(start)
                # The roof is drafted on the first section, so a head that grows for a hook may not enter its members.
                fits = next((pair for pair in (roomy, (roomy[0], start[1]), (start[0], roomy[1]))
                             if taken(pair) <= before[0] + 1e-6 and in_steel(pair) <= before[1] + 1e-6), start)
                refused, start = fits != roomy, fits
            choice: Row = {}
            # A curb stub carries only itself. It keeps the section of the policy.
            stub = bool((column.get("properties") or {}).get("terrace_curb_stub"))
            sway = lateral_cases.get(str(column["id"])) or []
            # Four corner bars reinforce a section only up to a certain area.
            most = max(count * _area(dia) for count, dia in BARS) / STEEL_RATIO[0]
            options = [start] if stub else [
                pair for pair in _sections(start, taken) if pair == start or pair[0] * pair[1] <= most]
            if str(column["id"]) in grow and len(options) > 1:
                options = options[1:]
            for width, depth in options:
                for count, dia in BARS:
                    ratio = count * _area(dia) / (width * depth)
                    enough = STEEL_RATIO[0] <= ratio <= STEEL_RATIO[1]
                    # A section that no bar set suits is still checked with the last one, and marked as failed.
                    if not enough and (choice or (count, dia) != BARS[-1]):
                        continue
                    starters = True
                    if action["ground"] and not stub:
                        # The same bars start in the pad, so they also have to be enough for the square pedestal.
                        side_m = pedestal_side_m(max(width, depth) / 1000, {"bar_count": count, "bar_diameter_mm": dia},
                                                 max(case["p_kn"] for case in [*cases, *sway]), material, profile["covers_mm"])
                        starters = count * _area(dia) >= MIN_PEDESTAL_RATIO * 1e6 * side_m ** 2
                    ways = [_check(h, count, dia, cases, 1000 * action["clear_m"], material, cover, tie, b)
                            for h, b in dict.fromkeys(((width, depth), (depth, width)))]
                    checked = max(ways, key=lambda way: (not way["passed"], way["utilization"] or math.inf))
                    trial = {"side_mm": (width, depth), "bar_count": count, "bar_diameter_mm": dia, "steel_ratio": round(ratio, 5), **checked}
                    trial["passed"] = checked["passed"] and starters and enough
                    if sway:
                        trial["lateral"] = _check_lateral(width, depth, count, dia, sway, material, cover, tie,
                                                          1000 * action["clear_m"], seismic)
                        trial["passed"] = trial["passed"] and trial["lateral"]["passed"]
                    # Without a passing section the largest one stays with its strongest bars, marked as failed.
                    if trial["passed"] or not choice or (width * depth, -_worst_use(trial)) > (
                            math.prod(choice["side_mm"]), -_worst_use(choice)):
                        choice = trial
                    if trial["passed"]:
                        break
                if choice.get("passed"):
                    break
            minimum = choice["side_mm"]
            dia = choice["bar_diameter_mm"]
            # A failed column whose square section would stand in the bay or an opening needs another position.
            blocked = not choice["passed"] and any(
                taken((side, side)) > taken(start) + 1e-6 for side in SECTIONS_MM if side > min(start))
            pitch = _tie_pitch(minimum[0], minimum[1], dia, tie, seismic and not stub)
            hooked = (hook_bar_mm or {}).get(str(column["id"]))
            rows.append({
                "column_id": str(column["id"]), "column_label": str(column["column_label"]), "stack_id": stack,
                "floor_number": number, "width_mm": minimum[0], "depth_mm": minimum[1],
                **{key: value for key, value in choice.items() if key != "side_mm"},
                **({"blocked_by_plan": True} if blocked else {}),
                **({"hook_side_blocked_mm": list(wanted)} if refused and wanted else {}),
                "tie_diameter_mm": tie, "tie_spacing_mm": min(pitch, hook_tie_pitch_mm(hooked)) if hooked else pitch,
                "clear_height_m": round(action["clear_m"], 3),
                "service_dead_kn": round(action["dead_kn"], 3), "service_live_kn": round(action["live_kn"], 3),
                "standard_ref": "ACI 318-19 6.6.4, 10.6, 22.4", "status": STATUS,
                "not_checked": (
                    ["infill walls and short columns"] if sway and seismic
                    else ["infill walls and short columns", "seismic detailing"] if sway
                    else ["lateral load and sway", "joint shear", "seismic ties"]),
            })
    return sorted(rows, key=lambda r: (r["floor_number"], r["column_label"]))
