"""Whole-building wind and seismic analysis of the concrete frame, from the province of the Brief.

The beams and columns of the frozen frame form a space frame with a rigid floor at every level. Seismic force is the
equivalent static force of DPT 1301/1302-61, wind is the reference pressure on the projected walls and roof. The
footings turn freely, so the grade beams and the pedestals carry the moment at the foot of each column and every pad
stays concentric. Lengths are metres and forces kN. An engineer has to confirm every result.
"""
from __future__ import annotations

import math
from itertools import product
from typing import Any

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from app.services.calculators.foundation_source import PEDESTAL_MIN_SIZE_M
from app.services.calculators.sway_review import WIND_DRIFT_REVIEW

from .column_design import segment_actions

Row = dict[str, Any]
SCHEMA = "scaffold.lateral_analysis/1"
STATUS = "PRELIMINARY_ENGINEER_VERIFY"
STANDARD = "มยผ. 1301/1302-61 ฉบับปรับปรุงครั้งที่ 1"
# Table 2.3-1, reinforced concrete moment frame of intermediate ductility.
RESPONSE_R, OVERSTRENGTH, DRIFT_CD, IMPORTANCE = 5.0, 3.0, 4.5, 1.0
CATEGORY_D_MEMBER_FACTOR = 1.4  # Clause 2.3.1.2 for this frame in category ง.
SHEAR_FACTOR = 2.0  # Clause 5.2.7.2.2.
STOREY_DRIFT = 0.020  # Table 2.11-1, importance I and II.
MIN_CS = 0.01
CRACKED_BEAM, CRACKED_COLUMN = 0.35, 0.70  # Clause 2.8.3.
SLIDING_FRICTION, PASSIVE_KP, SOIL_KN_M3 = 0.30, 3.0, 18.0  # Table 2.12-1, silty clay. Kp and weight are assumed.
WIND_SLIDING_SAFETY = 1.5
PILE_TENSION_SHARE = 0.30  # ASSUMED share of the safe pile load in tension until a pile test.
ASSUMED_ROOF_RISE_M = 1.5
DEMAND_STEP = 0.5  # kN or kNm. Beam demands are rounded up, so the design settles.
JOINT_FACTOR = {1: 1.0, 2: 1.0, 3: 1.25, 4: 1.7}  # Clause 5.2.7.5.3.
ASSUMPTIONS = (
    "แผ่นพื้นและแนวคานรัดหัวเสาถือเป็นแผ่นแข็งในระนาบ โครงหลังคาต้องมีค้ำยันในระนาบ",
    "หัวเสาชั้นบนสุดไม่รับโมเมนต์จากคานรัดหัวเสา",
    "ฐานรากหมุนได้ คานคอดินและตอม่อรับโมเมนต์โคนเสา",
    "ผนังก่อไม่ช่วยรับแรงด้านข้าง และไม่ได้ตรวจผลของผนังที่ทำให้เสาสั้นหรือชั้นอ่อน",
    "แรงลมบนหลังคากระทำที่ระดับหัวเสา",
)


class _Frame:
    """Stiffness of the bare frame. Each joint has two rotations and a vertical movement, each level moves as one."""

    def __init__(self, centre: tuple[float, float], levels: int) -> None:
        self.centre, self.levels = centre, levels
        self.joints: dict[tuple[str, int], int] = {}
        self.members: list[Row] = []

    def joint(self, stack: str, level: int) -> int:
        return self.joints.setdefault((stack, level), len(self.joints))

    def _size(self) -> int:
        return 3 * self.levels + 3 * len(self.joints)

    def _turn(self, joint: int, axis: int) -> int:
        return 3 * self.levels + 3 * joint + axis

    def _drop(self, joint: int) -> int:
        return 3 * self.levels + 3 * joint + 2

    def _sway(self, level: int, axis: int, x: float, y: float) -> list[tuple[int, float]]:
        arm = -(y - self.centre[1]) if axis == 0 else x - self.centre[0]
        return [(3 * level + axis, 1.0), (3 * level + 2, arm)]

    def column(self, key: str, stack: str, level: int | None, x: float, y: float, length: float,
               stiff: tuple[float, float], axial: float) -> None:
        """A segment from ``level`` to the next one, or a pedestal on its free-turning pad when ``level`` is None."""
        top = self.joint(stack, 0 if level is None else level + 1)
        foot = None if level is None else self.joint(stack, level)
        self.members.append({"kind": "column", "key": key, "foot": foot, "top": top, "level": level, "x": x, "y": y,
                             "length": length, "stiff": stiff, "axial": axial})

    def beam(self, key: str, level: int, axis: int, ends: tuple[str, str], length: float, stiff: float) -> None:
        self.members.append({"kind": "beam", "key": key, "axis": axis, "length": length, "stiff": stiff,
                             "ends": tuple(self.joint(stack, level) for stack in ends)})

    def _parts(self, member: Row) -> list[tuple[str, Any, list[list[tuple[int, float]]]]]:
        """Local stiffness of a member and the global movements behind each local one."""
        length = member["length"]

        def bending(stiff: float) -> Any:
            a, b, c, d = 12 * stiff / length ** 3, 6 * stiff / length ** 2, 4 * stiff / length, 2 * stiff / length
            return np.array([[a, b, -a, b], [b, c, -b, d], [-a, -b, a, -b], [b, d, -b, c]])

        if member["kind"] == "beam":
            first, last = member["ends"]
            axis = member["axis"]
            return [("m", bending(member["stiff"]), [[(self._drop(first), 1.0)], [(self._turn(first, axis), 1.0)],
                                                     [(self._drop(last), 1.0)], [(self._turn(last, axis), 1.0)]])]
        parts = []
        foot, top, level = member["foot"], member["top"], member["level"]
        upper = 0 if level is None else level + 1
        for axis, name in ((0, "x"), (1, "y")):
            head = [self._sway(upper, axis, member["x"], member["y"]), [(self._turn(top, axis), -1.0)]]
            stiff = member["stiff"][axis]
            if foot is None:
                a = 3 * stiff / length ** 3
                local = np.zeros((4, 4))
                local[2:, 2:] = [[a, -a * length], [-a * length, a * length ** 2]]
                local[0, 2:], local[2:, 0], local[0, 0] = [-a, a * length], [-a, a * length], a
                parts.append((name, local, [[], [], *head]))
            else:
                base = [self._sway(level, axis, member["x"], member["y"]), [(self._turn(foot, axis), -1.0)]]
                parts.append((name, bending(stiff), [*base, *head]))
        k = member["axial"] / length
        parts.append(("n", np.array([[k, -k], [-k, k]]), [[] if foot is None else [(self._drop(foot), 1.0)], [(self._drop(top), 1.0)]]))
        return parts

    def solve(self, cases: dict[str, list[tuple[int, float, float, float]]]) -> tuple[dict[str, Any], dict[str, dict[str, Row]]]:
        """Movements and member forces of each case. A load is (level, Fx, Fy, moment about the frame centre)."""
        size = self._size()
        matrix = np.zeros((size, size))
        pieces = [(member, name, local, links) for member in self.members for name, local, links in self._parts(member)]
        for _, _, local, links in pieces:
            for i, j in product(range(len(links)), repeat=2):
                for (p, a), (q, b) in product(links[i], links[j]):
                    matrix[p, q] += a * b * local[i, j]
        names = list(cases)
        loads = np.zeros((size, len(names)))
        for column, name in enumerate(names):
            for level, *forces in cases[name]:
                loads[3 * level:3 * level + 3, column] += forces
        moves = np.linalg.solve(matrix, loads)
        # A frame that only stands by rounding error is a mechanism, not a result.
        if not np.all(np.isfinite(moves)) or np.abs(moves).max(initial=0.0) > 5.0:
            raise np.linalg.LinAlgError("unstable frame")
        found: dict[str, dict[str, Row]] = {name: {} for name in names}
        for member, part, local, links in pieces:
            for column, name in enumerate(names):
                held = np.array([math.fsum(a * moves[p, column] for p, a in link) for link in links])
                force = local @ held
                row = found[name].setdefault(member["key"], {})
                # Bending at the two ends with the same sign on one face, then the shear. Compression is positive.
                row[part] = float(force[0]) if part == "n" else (float(-force[1]), float(force[3]), float(force[0]))
        return {name: moves[:, column] for column, name in enumerate(names)}, found

    def drift(self, moves: Any, level: int, axis: int, corners: list[tuple[float, float]]) -> list[float]:
        """Movement of a level over the one below at the plan corners."""
        return [abs(math.fsum(a * moves[p] for p, a in self._sway(level, axis, x, y))
                    - math.fsum(a * moves[p] for p, a in self._sway(level - 1, axis, x, y))) for x, y in corners]


def design_category(sds: float, sd1: float, period_s: float, basin: bool) -> str:
    """Tables 1.6-1 and 1.6-2 for importance I and II, with the rules for a short period."""
    def grade(value: float, limits: tuple[float, float, float]) -> int:
        return sum(value >= limit for limit in limits)

    short, long = grade(sds, (0.167, 0.33, 0.50)), grade(sd1, (0.067, 0.133, 0.20))
    if basin:
        level = short if period_s <= 0.5 else long
    else:
        level = short if sds > 0 and period_s < 0.8 * sd1 / sds else max(short, long)
    return "กขคง"[level]


def spectral_g(seismic: Row, period_s: float) -> float:
    """Design spectrum of the static method, from the basin table or from SDS and SD1."""
    if seismic.get("spectrum"):
        return float(np.interp(period_s, [p[0] for p in seismic["spectrum"]], [p[1] for p in seismic["spectrum"]]))
    sds, sd1 = float(seismic["sds_g"]), float(seismic["sd1_g"])
    return min(sds, sd1 / period_s) if period_s > 0 else sds


def _outlines(geometry: Row, columns: list[Row]) -> dict[int, tuple[float, float, float, float]]:
    """Plan bounds of the rooms of each floor. A floor without room outlines takes its columns."""
    number = {str(f["id"]): int(f["floor_number"]) for f in geometry["floors"]}
    room_floor = {str(r["id"]): number.get(str(r.get("floor_id"))) for r in geometry.get("rooms") or ()}
    spots: dict[int, list[tuple[float, float]]] = {}
    for corner in geometry.get("boundaries") or ():
        floor = room_floor.get(str(corner.get("room_id")))
        if floor is not None:
            spots.setdefault(floor, []).append((float(corner["x_m"]), float(corner["y_m"])))
    for floor in number.values():
        if floor not in spots:
            spots[floor] = [(float(c["x_m"]), float(c["y_m"])) for c in columns if int(c["floor_number"]) == floor]
    return {floor: (min(x for x, _ in rows), min(y for _, y in rows), max(x for x, _ in rows), max(y for _, y in rows))
            for floor, rows in spots.items() if rows}


def _roof_faces(geometry: Row, axis: int) -> tuple[float, float] | None:
    """Area of the roof seen along an axis and the plan position of its middle, or None without a solved roof."""
    shapes = []
    for plane in (geometry.get("ancillary_geometry") or {}).get("roof_planes") or ():
        solved = (plane.get("properties") or {}).get("solved_geometry") or {}
        for face in solved.get("faces") or ():
            ring = [(float(p[1 - axis]) / 1000, float(p[2]) / 1000) for p in face.get("vertices_mm") or ()]
            if len(ring) >= 3 and (shape := Polygon(ring).buffer(0)).area > 1e-6:
                shapes.append(shape)
    if not shapes:
        return None
    seen = unary_union(shapes)
    return float(seen.area), float(seen.centroid.x)


def _wind_loads(geometry: Row, plans: dict[int, tuple[float, float, float, float]], floors: list[int],
                heights: list[float], pressure: float) -> tuple[list[Row], list[str]]:
    """Force of the wind on each level along X and along Y, with the line it acts on."""
    rows = [{"level": level, "fx_kn": 0.0, "fy_kn": 0.0, "at_y_m": 0.0, "at_x_m": 0.0} for level in range(len(floors) + 1)]
    gaps = []

    def push(level: int, axis: int, area: float, at: float) -> None:
        force, line = ("fx_kn", "at_y_m") if axis == 0 else ("fy_kn", "at_x_m")
        total = rows[level][force] + pressure * area
        if total > 0:
            rows[level][line] = (rows[level][line] * rows[level][force] + at * pressure * area) / total
        rows[level][force] = total

    for storey, floor in enumerate(floors):
        x0, y0, x1, y1 = plans[floor]
        for axis, width, middle in ((0, y1 - y0, (y0 + y1) / 2), (1, x1 - x0, (x0 + x1) / 2)):
            push(storey, axis, width * heights[storey] / 2, middle)
            push(storey + 1, axis, width * heights[storey] / 2, middle)
    x0, y0, x1, y1 = plans[floors[-1]]
    for axis, width, middle in ((0, y1 - y0, (y0 + y1) / 2), (1, x1 - x0, (x0 + x1) / 2)):
        seen = _roof_faces(geometry, axis)
        if seen is None:
            seen = (width * ASSUMED_ROOF_RISE_M, middle)
            gaps.append(f"ไม่มีรูปทรงหลังคาที่คำนวณแล้ว ใช้ความสูงหลังคาสมมติ {ASSUMED_ROOF_RISE_M:g} ม. รับลม")
        push(len(floors), axis, *seen)
    return rows, sorted(set(gaps))


def _weights(framing: Row, floors: list[int], plans: dict[int, tuple[float, float, float, float]]) -> list[list[tuple[float, float, float]]]:
    """Dead load that sways with each level above the ground, as (weight, x, y). Walls and columns go half up, half down."""
    level_of = {floor: level for level, floor in enumerate(floors)}
    items: list[list[tuple[float, float, float]]] = [[] for _ in range(len(floors) + 1)]
    place = {str(c["stack_id"]): (float(c["x_m"]), float(c["y_m"])) for c in framing["columns"]}
    for beam in framing["beams"]:
        level = level_of[int(beam["floor_number"])]
        own = max(level, 1) if beam.get("role") == "half landing" else level
        for stack, end in zip(beam["support_stack_ids"], beam["end_reactions_kn"], strict=True):
            if stack:
                items[own].append((end["dead"], *place[str(stack)]))
        wall = float(beam["wall_dead_kn"]) / 2
        if wall:
            middle = ((beam["start_x_m"] + beam["end_x_m"]) / 2, (beam["start_y_m"] + beam["end_y_m"]) / 2)
            items[level].append((-wall, *middle))
            items[level + 1].append((wall, *middle))
    for room in framing["room_loads"]:
        wall = float(room.get("provisional_wall_dead_kn") or 0.0) / 2
        if wall:
            level = level_of[int(room["floor_number"])]
            x0, y0, x1, y1 = plans[int(room["floor_number"])]
            items[level].append((-wall, (x0 + x1) / 2, (y0 + y1) / 2))
            items[level + 1].append((wall, (x0 + x1) / 2, (y0 + y1) / 2))
    for column in framing["columns"]:
        level, half = level_of[int(column["floor_number"])], float(column["self_weight_kn"]) / 2
        for at in (level, level + 1):
            items[at].append((half, float(column["x_m"]), float(column["y_m"])))
    for row in framing["column_reactions"]:
        items[-1].append((row["components"]["dead_roof_equip_kn"], float(row["x_m"]), float(row["y_m"])))
    items[0] = []  # The ground floor moves with the soil.
    return items


def _combinations(combinations: Row, wind: bool, seismic: bool, both_ways: bool, member_factor: float) -> list[Row]:
    """Every sign of the lateral cases with the vertical factors of its load combination."""
    factors = {row["id"]: row["factors"] for row in combinations["combinations"]}
    result = []
    if wind:
        for name, limit, scale in (("S3", "SLS", 0.75), ("S4", "SLS", 1.0), ("U3", "ULS", 1.6), ("U4", "ULS", 1.6)):
            for axis, sign in product("XY", (1, -1)):
                result.append({"combo_id": f"{name} {'+' if sign > 0 else '-'}W{axis}", "limit_state": limit, "kind": "wind",
                               "vertical": factors[name], "cases": {f"W{axis}": sign * scale}, "shear": 1.0})
    if seismic:
        # Clause 2.5.2.
        for name, limit, vertical, scale in (
                ("E1", "SLS", {"D": 1.0}, 0.7), ("E2", "SLS", {"D": 1.0, "L": 0.75}, 0.525), ("E3", "SLS", {"D": 0.6}, 0.7),
                ("U5", "ULS", {"D": 1.05, "L": 1.275}, member_factor), ("U6", "ULS", {"D": 0.9}, member_factor)):
            for axis, sign, turn in product("XY", (1, -1), (1, -1)):
                other = "Y" if axis == "X" else "X"
                for cross in ((0.3, -0.3) if both_ways else (0.0,)):
                    cases = {f"E{axis}": sign * scale, f"T{axis}": turn * scale}
                    label = f"{name} {'+' if sign > 0 else '-'}E{axis}"
                    if cross:
                        cases |= {f"E{other}": cross * scale, f"T{other}": math.copysign(cross, turn) * scale}
                        label += f"{'+' if cross > 0 else '-'}0.3E{other}"
                    result.append({"combo_id": label, "limit_state": limit, "kind": "seismic", "vertical": vertical,
                                   "cases": cases, "shear": SHEAR_FACTOR / member_factor})
    return result


def _vertical(factors: Row, action: Row) -> float:
    wind = float(factors.get("W", 0.0))
    return float(float(factors.get("D", 0.0)) * action["dead_kn"] + float(factors.get("L", 0.0)) * action["live_kn"]
                 + float(factors.get("Lr", 0.0)) * action["roof_live_kn"]
                 + wind * abs(action["wind_uplift_kn"] if wind < 0 else action["wind_down_kn"]))


def analyse_lateral(*, framing: Row, profile: Row, combinations: Row, geometry: Row, wind_kpa: float,
                    pad_arms_m: dict[str, float]) -> Row:
    """Loads, frame forces and checks of one design pass. ``pad_arms_m`` is the depth of the pad underside per stack."""
    floors = sorted({int(f["floor_number"]) for f in geometry["floors"]})
    level_of = {floor: level for level, floor in enumerate(floors)}
    real = [c for c in framing["columns"] if not (c.get("properties") or {}).get("terrace_curb_stub")]
    beams = [b for b in framing["beams"] if all(b["support_stack_ids"]) and b.get("role") != "half landing"]
    reached = {(str(s), int(b["floor_number"])) for b in beams for s in b["support_stack_ids"]}
    standing = {(str(c["stack_id"]), int(c["floor_number"])) for c in real}
    # A post that no beam or upper column reaches stands alone and carries no share of the building.
    active = [c for c in real if int(c["floor_number"]) == floors[-1] or any(
        (str(c["stack_id"]), floors[level_of[int(c["floor_number"])] + 1]) in group for group in (reached, standing))]
    # A post planted on a beam has no line of columns down to its pad, so it stays out as well.
    for level, floor in enumerate(floors[1:], start=1):
        below = {str(c["stack_id"]) for c in active if int(c["floor_number"]) == floors[level - 1]}
        active = [c for c in active if int(c["floor_number"]) != floor or str(c["stack_id"]) in below]
    held_up = {(str(c["stack_id"]), level_of[int(c["floor_number"])] + 1) for c in active}
    held_up |= {(str(c["stack_id"]), 0) for c in real if int(c["floor_number"]) == floors[0]}
    beams = [b for b in beams if all((str(s), level_of[int(b["floor_number"])]) in held_up for s in b["support_stack_ids"])]
    reached = {(str(s), int(b["floor_number"])) for b in beams for s in b["support_stack_ids"]}
    alone = sorted(str(c["column_label"]) for c in real if c not in active)
    plans = _outlines(geometry, framing["columns"])
    heights = []
    for floor in floors:
        tall = [float(c["height_m"]) for c in active if int(c["floor_number"]) == floor]
        heights.append(math.fsum(tall) / len(tall) if tall else 0.0)
    result: Row = {"schema": SCHEMA, "status": STATUS, "standard": STANDARD, "assumptions": list(ASSUMPTIONS),
                   "storey_heights_m": [round(h, 3) for h in heights], "columns_outside_frame": alone, "gaps": [], "passed": False}
    empty: Row = {"record": result, "column_cases": {}, "foot_cases": {}, "beam_demand": {}, "grow": set()}
    if not active or not all(heights) or any(floor not in plans for floor in floors):
        result["gaps"].append("โครงไม่มีเสาต่อเนื่องครบทุกชั้น วิศวกรต้องวิเคราะห์แรงด้านข้างเอง")
        return empty

    material = profile["materials"]
    elastic = 4700 * math.sqrt(float(material["fc_mpa"])) * 1000
    spots = [(float(c["x_m"]), float(c["y_m"])) for c in active]
    box = (min(x for x, _ in spots), min(y for _, y in spots), max(x for x, _ in spots), max(y for _, y in spots))
    centre = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    corners = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]
    frame = _Frame(centre, len(floors) + 1)

    def stiffness(wide: float, deep: float) -> tuple[tuple[float, float], float]:
        return ((CRACKED_COLUMN * elastic * deep * wide ** 3 / 12, CRACKED_COLUMN * elastic * wide * deep ** 3 / 12),
                elastic * wide * deep)

    base: dict[str, Row] = {}
    for column in active:
        wide, deep = float(column["section_width_m"]), float(column["section_depth_m"])
        bend, axial = stiffness(wide, deep)
        stack, level = str(column["stack_id"]), level_of[int(column["floor_number"])]
        frame.column(str(column["id"]), stack, level, float(column["x_m"]), float(column["y_m"]), float(column["height_m"]), bend, axial)
        if level == 0:
            base[stack] = column
    for column in real:
        stack = str(column["stack_id"])
        if int(column["floor_number"]) == floors[0] and (stack in base or (stack, floors[0]) in reached):
            base[stack] = column
            post = max(float(column["section_width_m"]), float(column["section_depth_m"]), PEDESTAL_MIN_SIZE_M)
            frame.column(f"foot:{stack}", stack, None, float(column["x_m"]), float(column["y_m"]), pad_arms_m[stack], *stiffness(post, post))
    for beam in beams:
        inertia = float(beam["width_m"]) * float(beam["depth_m"]) ** 3 / 12
        frame.beam(str(beam["id"]), level_of[int(beam["floor_number"])], "XY".index(beam["axis"]),
                   (str(beam["support_stack_ids"][0]), str(beam["support_stack_ids"][1])), float(beam["center_length_m"]),
                   CRACKED_BEAM * elastic * inertia)

    # ── Loads ──
    cases: dict[str, list[tuple[int, float, float, float]]] = {}
    wind_rows, gaps = _wind_loads(geometry, plans, floors, heights, wind_kpa)
    result["gaps"] += gaps if wind_kpa > 0 else []
    cases["WX"] = [(r["level"], r["fx_kn"], 0.0, -r["fx_kn"] * (r["at_y_m"] - centre[1])) for r in wind_rows]
    cases["WY"] = [(r["level"], 0.0, r["fy_kn"], r["fy_kn"] * (r["at_x_m"] - centre[0])) for r in wind_rows]
    seismic = profile["seismic"]
    items = _weights(framing, floors, plans)
    weights = [math.fsum(w for w, _, _ in rows) for rows in items]
    total = math.fsum(weights)
    rise = [math.fsum(heights[:level]) for level in range(len(floors) + 1)]
    period = 0.02 * rise[-1]  # Eq. 3.3-1 for a concrete frame.
    applied = seismic.get("sds_g") is not None and str(seismic.get("status")) in {"PRELIMINARY_PROVINCE_BASIS", "SITE_SPECIFIED"}
    quake: Row = {"applied": applied, "status": str(seismic.get("status")), "province": seismic.get("province"),
                  "period_s": round(period, 3), "effective_weight_kn": round(total, 3)}
    category = ""
    if applied:
        sds, sd1 = float(seismic["sds_g"]), float(seismic["sd1_g"])
        category = design_category(sds, sd1, period, bool(seismic.get("spectrum")))
        cs = max(MIN_CS, spectral_g(seismic, period) * IMPORTANCE / RESPONSE_R)
        shear = cs * total
        power = 1.0 if period <= 0.5 else min(2.0, 1.0 + (period - 0.5) / 2.0)
        share = [w * z ** power for w, z in zip(weights, rise, strict=True)]
        forces = [shear * part / math.fsum(share) for part in share]
        middles = [(math.fsum(w * x for w, x, _ in rows) / weight, math.fsum(w * y for w, _, y in rows) / weight) if weight > 0 else centre
                   for rows, weight in zip(items, weights, strict=True)]
        cases["EX"] = [(n, f, 0.0, -f * (middles[n][1] - centre[1])) for n, f in enumerate(forces)]
        cases["EY"] = [(n, 0.0, f, f * (middles[n][0] - centre[0])) for n, f in enumerate(forces)]
        # Clause 3.5.2, five percent of the plan size across the force.
        spans = [plans[floors[max(0, n - 1)]] for n in range(len(floors) + 1)]
        cases["TX"] = [(n, 0.0, 0.0, 0.05 * (spans[n][3] - spans[n][1]) * f) for n, f in enumerate(forces)]
        cases["TY"] = [(n, 0.0, 0.0, 0.05 * (spans[n][2] - spans[n][0]) * f) for n, f in enumerate(forces)]
        quake.update(
            sds_g=sds, sd1_g=sd1, design_category=category, response_factor=RESPONSE_R, overstrength=OVERSTRENGTH,
            deflection_factor=DRIFT_CD, importance=IMPORTANCE, cs=round(cs, 4), base_shear_kn=round(shear, 3),
            member_factor=CATEGORY_D_MEMBER_FACTOR if category == "ง" else 1.0,
            directions="100% + 30%" if category == "ง" else "แยกทิศ",
            levels=[{"level": n, "height_m": round(rise[n], 3), "weight_kn": round(weights[n], 3), "force_kn": round(forces[n], 3)}
                    for n in range(1, len(forces))])
        if len(floors) > 2 and category == "ง":
            result["gaps"].append("อาคารเกิน 2 ชั้นในประเภท ง วิศวกรต้องยืนยันว่าใช้วิธีแรงสถิตเทียบเท่าได้")
    result["seismic"] = quake
    try:
        moves, forces_by_case = frame.solve(cases)
    except np.linalg.LinAlgError:
        result["gaps"].append("โครงไม่มั่นคงทางด้านข้าง ต้องเพิ่มคานหรือเสาแล้วให้วิศวกรวิเคราะห์ใหม่")
        return empty

    # ── Movement of each storey, torsion and second-order effect ──
    actions = segment_actions(framing)
    grow: set[str] = set()
    amplify = {name: 1.0 for name in cases}
    storeys = []
    twist = 1.0
    for level in range(1, len(floors) + 1):
        height = heights[level - 1]
        held = [c for c in active if int(c["floor_number"]) == floors[level - 1]]
        gravity = math.fsum(actions[str(c["id"])]["dead_kn"] + actions[str(c["id"])]["live_kn"] for c in held)
        for axis, name in enumerate("XY"):
            row: Row = {"storey": level, "axis": name, "height_m": round(height, 3)}
            push = math.fsum(load[1 + axis] for load in cases[f"W{name}"] if load[0] >= level)
            if push > 0:
                move = max(frame.drift(moves[f"W{name}"], level, axis, corners))
                theta = gravity * move / (push * height)
                row.update(wind_shear_kn=round(push, 3), wind_drift_mm=round(1000 * move, 2),
                           # Rounded down, so h/399.6 is not stored as h/400.
                           wind_drift_ratio=math.floor(height / move + 1e-9) if move > 0 else None)
                amplify[f"W{name}"] = max(amplify[f"W{name}"], 1 / (1 - theta) if theta < 0.9 else 10.0)
            if applied:
                push = math.fsum(load[1 + axis] for load in cases[f"E{name}"] if load[0] >= level)
                worst, ratio = 0.0, 1.0
                for turn in (1, -1):
                    shape = frame.drift(moves[f"E{name}"] + turn * moves[f"T{name}"], level, axis, corners)
                    worst, mean = max(worst, *shape), math.fsum(shape) / len(shape)
                    ratio = max(ratio, max(shape) / mean if mean > 0 else 1.0)
                if category in "คง" and ratio > 1.2:
                    twist = max(twist, min(3.0, (ratio / 1.2) ** 2))  # Clause 3.5.3.
                theta = gravity * worst / (push * height) if push > 0 else 0.0
                drift = DRIFT_CD * worst / IMPORTANCE
                limit = min(0.5 / DRIFT_CD, 0.25)
                ok = drift <= STOREY_DRIFT * height and theta <= limit
                row.update(seismic_shear_kn=round(push, 3), seismic_drift_mm=round(1000 * drift, 2),
                           seismic_drift_limit_mm=round(1000 * STOREY_DRIFT * height, 2), torsion_ratio=round(ratio, 3),
                           stability=round(theta, 4), stability_limit=round(limit, 4), passed=ok)
                if not ok:
                    grow |= {str(c["id"]) for c in held}
                for case in (f"E{name}", f"T{name}"):
                    amplify[case] = max(amplify[case], 1 / (1 - theta) if theta < 0.9 else 10.0)
            storeys.append(row)
    if applied:
        for name in "XY":
            amplify[f"T{name}"] *= twist
        quake["torsion_amplification"] = round(twist, 3)
    result["storeys"] = storeys

    combos = _combinations(combinations, wind_kpa > 0, applied, category == "ง", quake.get("member_factor", 1.0))

    def total_of(combo: Row, key: str, part: str, index: int | None = None) -> float:
        values = ((scale * amplify[case], forces_by_case[case][key][part]) for case, scale in combo["cases"].items())
        return math.fsum(scale * (value if index is None else value[index]) for scale, value in values)

    # ── Column segments. A ground segment also covers its pedestal, which holds the same bars ──
    deep_above: dict[tuple[str, int], dict[str, float]] = {}
    ground_soffit: dict[tuple[str, str], float] = {}
    for beam in beams:
        for stack in beam["support_stack_ids"]:
            found = deep_above.setdefault((str(stack), int(beam["floor_number"])), {})
            found[beam["axis"]] = min(found.get(beam["axis"], math.inf), float(beam["depth_m"]))
            if int(beam["floor_number"]) == floors[0]:
                under = (str(stack), str(beam["axis"]))
                drop = float(base[str(stack)]["z_bottom_m"]) - float(beam["top_z_m"]) + float(beam["depth_m"])
                ground_soffit[under] = min(ground_soffit.get(under, math.inf), drop)
    column_cases: dict[str, list[Row]] = {}
    for column in active:
        key, stack, level = str(column["id"]), str(column["stack_id"]), level_of[int(column["floor_number"])]
        height = float(column["height_m"])
        above = deep_above.get((stack, floors[level + 1]), {}) if level + 1 < len(floors) else {}
        rows = []
        for combo in combos:
            if combo["limit_state"] != "ULS":
                continue
            row = {"combo_id": combo["combo_id"], "kind": combo["kind"],
                   "p_kn": _vertical(combo["vertical"], actions[key]) + total_of(combo, key, "n"),
                   "sustained_kn": float(combo["vertical"]["D"]) * actions[key]["dead_kn"]}
            for way in "xy":
                foot, head, shear = (total_of(combo, key, way, i) for i in range(3))
                face = max(0.0, 1 - above.get(way.upper(), 0.0) / height)
                moment = max(abs(foot), abs(foot + (head - foot) * face))
                if level == 0:
                    push = total_of(combo, f"foot:{stack}", way, 2)
                    arm = max(0.0, pad_arms_m[stack] - ground_soffit.get((stack, way.upper()), 0.0))
                    moment, shear = max(moment, abs(push) * arm), max(abs(shear), abs(push))
                row[f"m{way}_knm"], row[f"v{way}_kn"] = moment, abs(shear) * combo["shear"]
            rows.append(row)
        column_cases[key] = rows

    foot_cases = {str(base[stack]["column_label"]): [
        {"combo_id": combo["combo_id"], "limit_state": combo["limit_state"], "kind": combo["kind"], "vertical": combo["vertical"],
         "p_lateral_kn": total_of(combo, f"foot:{stack}", "n"),
         **{f"v{axis}_kn": total_of(combo, f"foot:{stack}", axis, 2) for axis in "xy"},
         # Bending of the pedestal at the underside of the grade beam.
         **{f"m{axis}_knm": abs(total_of(combo, f"foot:{stack}", axis, 2))
            * max(0.0, pad_arms_m[stack] - ground_soffit.get((stack, axis.upper()), 0.0)) for axis in "xy"}}
        for combo in combos] for stack in base}

    # ── Beams. The largest end moment, end shear and moment at the middle of any case ──
    demand: dict[str, Row] = {}
    side = {(str(c["stack_id"]), int(c["floor_number"])): (float(c["section_width_m"]), float(c["section_depth_m"])) for c in framing["columns"]}
    for beam in beams:
        key, length = str(beam["id"]), float(beam["center_length_m"])
        bearing = max(floors[0], floors[max(0, level_of[int(beam["floor_number"])] - 1)])
        faces = [side[str(stack), bearing]["XY".index(beam["axis"])] / 2 / length for stack in beam["support_stack_ids"]]
        peak = {"end_knm": 0.0, "mid_knm": 0.0, "shear_kn": 0.0}
        for combo in combos:
            if combo["limit_state"] != "ULS":
                continue
            first, last, shear = (total_of(combo, key, "m", i) for i in range(3))
            at = [first + (last - first) * where for where in (faces[0], 1 - faces[1])]
            peak["end_knm"] = max(peak["end_knm"], *map(abs, at))
            peak["mid_knm"] = max(peak["mid_knm"], abs(math.fsum(at)) / 2)
            peak["shear_kn"] = max(peak["shear_kn"], abs(shear) * combo["shear"])
        demand[key] = {**{name: round(DEMAND_STEP * math.ceil(value / DEMAND_STEP - 1e-9), 3) for name, value in peak.items()},
                       "seismic": applied}

    # ── Balance of the solved frame with its loads ──
    errors = []
    for case, way, index in (("WX", "x", 1), ("WY", "y", 2), *((("EX", "x", 1), ("EY", "y", 2)) if applied else ())):
        load = math.fsum(row[index] for row in cases[case])
        # The pedestal shear acts on the pad, so it points against the load.
        errors.append(abs(load + math.fsum(forces_by_case[case][f"foot:{stack}"][way][2] for stack in base)))
        tilt = math.fsum(row[index] * (rise[row[0]]) for row in cases[case])
        result.setdefault("overturning_knm", {})[case] = round(tilt, 3)
    if max(errors) > 1e-6 * max(1.0, total):
        raise RuntimeError(f"Lateral frame does not balance its loads: {max(errors):.6f} kN")
    result["wind"] = {
        "applied": wind_kpa > 0, "pressure_kpa": wind_kpa, "basis": "แรงดันอ้างอิงผนังและโครงหลัก คูณพื้นที่ผนังและหลังคาที่มองเห็น",
        "base_shear_x_kn": round(math.fsum(r["fx_kn"] for r in wind_rows), 3), "base_shear_y_kn": round(math.fsum(r["fy_kn"] for r in wind_rows), 3),
        "levels": [{"level": r["level"], "fx_kn": round(r["fx_kn"], 3), "fy_kn": round(r["fy_kn"], 3)} for r in wind_rows]}
    if not wind_kpa > 0:
        result["gaps"].append("ไม่มีแรงดันลมในรอบนี้ ยังไม่ได้ตรวจการเซจากลม")
    slack = [r["wind_drift_ratio"] for r in storeys if r.get("wind_drift_ratio") is not None]
    if slack and min(slack) < WIND_DRIFT_REVIEW:
        result["gaps"].append(f"โครงเปล่าเซจากลม h/{min(slack)} มากกว่า h/{WIND_DRIFT_REVIEW} วิศวกรต้องตรวจผนังและช่องเปิด")
    result["balance_error_kn"] = round(max(errors), 6)
    # The pipeline sets the verdict once the members, joints and footings are checked too. Until then it stays False.
    return {"record": result, "column_cases": column_cases, "foot_cases": foot_cases, "beam_demand": demand, "grow": grow}


def joint_checks(framing: Row, beam_designs: list[Row], material: Row) -> list[Row]:
    """Horizontal shear of the beam and column joints above the ground, clause 5.2.7.5.

    The beams at both sides yield the same way. The column shear that goes with their nominal moments works against
    that force, fig. 5.2-5. Its lever arm is taken as 0.8 of the beam depth, which keeps the deduction small.
    """
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    bars = {str(row["beam_id"]): row for row in beam_designs if row.get("passed")}
    floors = sorted({int(c["floor_number"]) for c in framing["columns"]})
    meeting: dict[tuple[str, int], list[Row]] = {}
    for beam in framing["beams"]:
        for stack in beam["support_stack_ids"]:
            if stack and str(beam["id"]) in bars and beam.get("role") != "half landing":
                meeting.setdefault((str(stack), int(beam["floor_number"])), []).append(beam)
    tall = {(str(c["stack_id"]), int(c["floor_number"])): float(c["height_m"]) for c in framing["columns"]}
    rows = []
    for column in framing["columns"]:
        higher = [floor for floor in floors if floor > int(column["floor_number"])]
        around = meeting.get((str(column["stack_id"]), higher[0]), []) if higher else []
        wide, deep = 1000 * float(column["section_width_m"]), 1000 * float(column["section_depth_m"])
        deepest = max((float(b["depth_m"]) for b in around), default=0.0)
        confining = sum(1000 * float(b["width_m"]) >= 0.75 * (deep if b["axis"] == "X" else wide)
                        and float(b["depth_m"]) >= 0.75 * deepest for b in around)
        stack = str(column["stack_id"])
        storey = max(tall[stack, int(column["floor_number"])], tall.get((stack, higher[0]), 0.0) if higher else 0.0)
        for axis in "XY":
            steel = [tuple(bars[str(b["id"])][name] * math.pi * bars[str(b["id"])]["main_bar_diameter_mm"] ** 2 / 4
                           for name in ("top_bar_count", "bottom_bar_count")) for b in around if b["axis"] == axis]
            shallow = min((float(b["depth_m"]) for b in around if b["axis"] == axis), default=0.0)
            if not steel:
                continue
            pull = max(map(max, steel)) if len(steel) == 1 else max(a[0] + b[1] for a in steel for b in steel if a is not b)
            strength = 0.85 * JOINT_FACTOR.get(min(4, confining), 1.0) * math.sqrt(fc) * wide * deep / 1000
            tension = pull * fy / 1000
            column_shear = tension * 0.8 * shallow / storey
            force = tension - column_shear
            rows.append({"column_id": str(column["id"]), "column_label": str(column["column_label"]), "axis": axis,
                         "column_shear_kn": round(column_shear, 3), "vj_kn": round(force, 3), "phi_vn_kn": round(strength, 3), "passed": force <= strength})
    return rows


def tie_beam_checks(framing: Row, beam_designs: list[Row], column_designs: list[Row], sds: float, material: Row) -> list[Row]:
    """Clause 2.12.3. Each grade beam ties its two footings for 0.10 SDS of the larger factored column load."""
    ground = min(int(c["floor_number"]) for c in framing["columns"])
    loads = {str(row["stack_id"]): max(row["pu_kn"], (row.get("lateral") or {}).get("pu_kn", 0.0))
             for row in column_designs if int(row["floor_number"]) == ground}
    bars = {str(row["beam_id"]): row for row in beam_designs if row.get("passed")}
    rows = []
    for beam in framing["beams"]:
        design = bars.get(str(beam["id"]))
        if int(beam["floor_number"]) != ground or design is None or not all(beam["support_stack_ids"]) or beam.get("role") == "half landing":
            continue
        pull = 0.10 * sds * max(loads[str(stack)] for stack in beam["support_stack_ids"])
        steel = (design["top_bar_count"] + design["bottom_bar_count"]) * math.pi * design["main_bar_diameter_mm"] ** 2 / 4
        strength = 0.9 * steel * float(material["fy_main_mpa"]) / 1000
        rows.append({"beam_code": str(beam["beam_code"]), "tie_kn": round(pull, 3), "phi_tn_kn": round(strength, 3), "passed": pull <= strength})
    return rows


def sliding_check(record: Row, reactions: list[Row], foundations: list[Row], pile_cap: bool) -> Row:
    """Clause 2.12.2.2. Seismic shear carries the overstrength factor, wind a safety factor of 1.5."""
    dead = 0.9 * math.fsum(r["dead_kn"] for r in reactions)
    weight = 0.9 * 24.0 * math.fsum(float(f["concrete_volume_m3"]) for f in foundations)
    passive = 0.0
    for pad in foundations:
        deep = 0.5 + float(pad["depth_m"])
        passive += 0.5 * PASSIVE_KP * SOIL_KN_M3 * (deep ** 2 - 0.5 ** 2) * min(float(pad["width_m"]), float(pad["length_m"]))
    friction = 0.0 if pile_cap else SLIDING_FRICTION * (dead + weight)
    wind = record["wind"]
    demands = {"wind_kn": WIND_SLIDING_SAFETY * max(wind["base_shear_x_kn"], wind["base_shear_y_kn"]) if wind["applied"] else 0.0,
               "seismic_kn": OVERSTRENGTH * record["seismic"].get("base_shear_kn", 0.0)}
    capacity = friction + passive
    row = {**{key: round(value, 3) for key, value in demands.items()}, "friction_kn": round(friction, 3), "passive_kn": round(passive, 3),
           "capacity_kn": round(capacity, 3), "friction_factor": SLIDING_FRICTION, "passive_kp": PASSIVE_KP,
           "soil_status": "ASSUMED", "passed": max(demands.values()) <= capacity}
    if pile_cap:
        # The lateral strength of a pile needs its own data, so a shortfall stays open instead of failing.
        row["passed"] = True if row["passed"] else None
        piles = sum(int(f.get("pile_count") or 0) for f in foundations)
        row["shear_per_pile_kn"] = round(max(0.0, max(demands.values()) - passive) / piles, 3) if piles else None
    return row


__all__ = ["PILE_TENSION_SHARE", "CATEGORY_D_MEMBER_FACTOR", "SCHEMA", "analyse_lateral", "design_category", "joint_checks", "sliding_check", "spectral_g", "tie_beam_checks"]
