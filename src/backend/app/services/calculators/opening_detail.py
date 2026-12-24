"""What each door and window of a frozen Run needs on site: its number, hand, swing room, lintel and posts.

Every value comes from the opening, its host wall and the rooms, walls and columns beside it. The lintel and post
sizes are those of A-24. Nothing here moves an opening or enters a bill.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

from shapely.geometry import LineString, Polygon

from app.services.calculators.roof_support_register import openings_under_ring, roof_tie_beams
from app.services.opening_register import (
    classify_openings,
    door_hand,
    opening_marks,
    opening_numbers,
    opening_schedule_type,
)

Row = dict[str, Any]
BEARING = 300
POST = 100
LINTEL = (100, 150)
SILL_BEAM = (100, 100)
SPAN_REVIEW = 2000
WAY_REVIEW = 600
GLASS_REVIEW = 800
UPPER_SILL_REVIEW = 900
WALKWAYS = frozenset({"hallway", "corridor", "foyer"})
TOUCH = 10.0


def _mm(value: Any) -> float:
    return round(float(value or 0) * 1000, 3)


def _frame(wall: Row, opening: Row) -> Row:
    ax, ay, bx, by = (_mm(wall[k]) for k in ("start_x_m", "start_y_m", "end_x_m", "end_y_m"))
    length = math.dist((ax, ay), (bx, by))
    if length <= 0:
        raise ValueError(f"Wall {wall['id']} has no length")
    ux, uy = (bx - ax) / length, (by - ay) / length
    first = _mm(opening["position_along_wall_m"])
    last = first + _mm(opening["width_m"])
    return {"origin": (ax, ay), "u": (ux, uy), "first": first, "last": last,
            "a": (ax + ux * first, ay + uy * first), "b": (ax + ux * last, ay + uy * last)}


def _along(frame: Row, point: tuple[float, float]) -> tuple[float, float]:
    """Station along the host wall, and distance from its line."""
    dx, dy = point[0] - frame["origin"][0], point[1] - frame["origin"][1]
    ux, uy = frame["u"]
    return dx * ux + dy * uy, abs(dx * uy - dy * ux)


def door_sweep(frame: Row, side: str, direction: str) -> tuple[tuple[float, float], tuple[float, float], Polygon]:
    """Hinge, the unit direction the leaf opens to, and the quarter circle it needs."""
    hinge, latch = (frame["b"], frame["a"]) if side == "right" else (frame["a"], frame["b"])
    sign = 1 if direction == "inward" else -1
    normal = (-frame["u"][1] * sign, frame["u"][0] * sign)
    width = frame["last"] - frame["first"]
    closed = ((latch[0] - hinge[0]), (latch[1] - hinge[1]))
    arc = [(hinge[0] + closed[0] * math.cos(t) + normal[0] * width * math.sin(t),
            hinge[1] + closed[1] * math.cos(t) + normal[1] * width * math.sin(t))
           for t in (i * math.pi / 64 for i in range(33))]
    return hinge, normal, Polygon([hinge, *arc])


def _room_beside(frame: Row, walls: list[Row], frames: Mapping[str, Row], columns: list[Row], key: str) -> list[Row]:
    """Solid wall left on each side of an opening, up to a column, the next opening or the end of the wall line."""
    low, high = frame["first"], frame["last"]
    runs = []
    for wall in walls:
        ends = [_along(frame, (_mm(wall[f"{e}_x_m"]), _mm(wall[f"{e}_y_m"]))) for e in ("start", "end")]
        if all(off < TOUCH for _, off in ends):
            runs.append(sorted(s for s, _ in ends))
    grown = True
    while grown:
        grown = False
        for a, b in runs:
            if a < low - TOUCH and b >= low - TOUCH:
                low, grown = a, True
            if b > high + TOUCH and a <= high + TOUCH:
                high, grown = b, True
    sides: list[Row] = [{"room_mm": frame["first"] - low, "to": "wall_end"}, {"room_mm": high - frame["last"], "to": "wall_end"}]
    stops: list[tuple[float, float, str]] = []
    for other, item in frames.items():
        ends = [_along(frame, item[k]) for k in ("a", "b")]
        if other != key and all(off < TOUCH for _, off in ends):
            a, b = sorted(s for s, _ in ends)
            stops.append((a, b, "opening"))
    for column in columns:
        station, off = _along(frame, (_mm(column["x_m"]), _mm(column["y_m"])))
        across = abs(frame["u"][0]) >= abs(frame["u"][1])
        half = _mm(column["section_width_m" if across else "section_depth_m"]) / 2
        depth = _mm(column["section_depth_m" if across else "section_width_m"]) / 2
        if off < depth + 75:
            stops.append((station - half, station + half, "column"))
    middle = (frame["first"] + frame["last"]) / 2
    for a, b, kind in stops:
        index, room = (0, frame["first"] - b) if (a + b) / 2 < middle else (1, a - frame["last"])
        if room <= sides[index]["room_mm"]:
            sides[index] = {"room_mm": max(0.0, room), "to": kind}
    # Read as on the plan: left to right, or bottom to top.
    order = sides if frame["u"][0] + frame["u"][1] > 0 else sides[::-1]
    return [{"room_mm": round(side["room_mm"]), "to": side["to"]} for side in order]


def _set_out(frame: Row, walls: list[Row]) -> Row | None:
    """The nearer jamb, measured from the centreline of the nearest wall that crosses the host wall."""
    (ox, oy), (ux, uy) = frame["origin"], frame["u"]
    found: list[tuple[float, float, tuple[float, float]]] = []
    for wall in walls:
        ends = [(_mm(wall[f"{e}_x_m"]) - ox, _mm(wall[f"{e}_y_m"]) - oy) for e in ("start", "end")]
        stations = [x * ux + y * uy for x, y in ends]
        across = sorted(y * ux - x * uy for x, y in ends)
        reach = _mm(wall["thickness_m"]) / 2 + TOUCH
        if abs(stations[0] - stations[1]) > TOUCH or across[0] > reach or across[1] < -reach:
            continue
        at = sum(stations) / 2
        if at <= frame["first"] + TOUCH:
            found.append((max(0.0, frame["first"] - at), at, frame["a"]))
        elif at >= frame["last"] - TOUCH:
            found.append((max(0.0, at - frame["last"]), at, frame["b"]))
    if not found:
        return None
    offset, at, jamb = min(found, key=lambda item: (round(item[0], 1), item[1]))
    datum = (ox + ux * at, oy + uy * at)
    dx, dy = datum[0] - jamb[0], datum[1] - jamb[1]
    side = ("left" if dx < 0 else "right") if abs(dx) >= abs(dy) else ("below" if dy < 0 else "above")
    return {"offset_mm": round(offset), "from_mm": datum, "to_mm": jamb, "side": side}


def _beams_over(geometry: Mapping[str, Any], frames: Mapping[str, Row], floors: Mapping[str, int]) -> dict[str, Row]:
    """The lowest beam above each opening and the height left between them. The last storey has the ring beam."""
    ancillary = geometry.get("ancillary_geometry") or {}
    beams = ancillary.get("beams_v2") or []
    levels = {int(f["floor_number"]): _mm(f["level_z_m"]) for f in geometry["floors"]}
    found: list[tuple[str, str, float]] = []
    columns = ancillary.get("columns_v2") or []
    if beams and ancillary.get("roof_planes") and all("column_label" in c and "z_bottom_m" in c for c in columns):
        rows = openings_under_ring(dict(geometry), roof_tie_beams(dict(geometry)))
        found += [(r["id"], r["beam"], float(r["clear_mm"])) for r in rows]
    lines = [(b, LineString([(_mm(b["start_x_m"]), _mm(b["start_y_m"])), (_mm(b["end_x_m"]), _mm(b["end_y_m"]))]))
             for b in beams]
    for key, frame in frames.items():
        gap = LineString([frame["a"], frame["b"]])
        for beam, line in lines:
            if int(beam["floor_number"]) == floors[key] + 1 and int(beam["floor_number"]) in levels:
                cover = line.buffer(_mm(beam["width_m"]) / 2 + TOUCH, cap_style="flat")
                if cover.intersection(gap).length > gap.length / 2:
                    under = _mm(beam["top_z_m"]) - _mm(beam["depth_m"])
                    found.append((key, str(beam["beam_code"]), under - levels[floors[key]] - frame["head"]))
    result: dict[str, Row] = {}
    for key, code, clear in found:
        if key not in result or clear < result[key]["clear_mm"]:
            result[key] = {"beam": code, "clear_mm": round(clear)}
    return result


def _lintel(row: Row, wall_height: float, sides: list[Row]) -> Row | None:
    above = round(min(wall_height - row["head_mm"], row["over"]["clear_mm"] if row["over"] else math.inf))
    if above < LINTEL[1]:
        return None
    bearing = [min(BEARING, side["room_mm"]) for side in sides]
    # A side that ends at a column within the bearing length is tied to that column instead of a post.
    posts = sum(side["room_mm"] >= POST for side in sides)
    length = row["width_mm"] + sum(bearing)
    checks = []
    if any(side["to"] != "column" and side["room_mm"] < BEARING for side in sides):
        checks.append("short_bearing")
    if any(side["to"] == "column" and side["room_mm"] < BEARING for side in sides):
        checks.append("tie_to_column")
    if row["width_mm"] > SPAN_REVIEW:
        checks.append("long_span")
    if row["subtype"] == "fixed_circular_infill":
        checks.append("round")
    sill = row["sill_mm"] > POST
    volume = (length * LINTEL[0] * LINTEL[1] + (length * SILL_BEAM[0] * SILL_BEAM[1] if sill else 0)
              + posts * POST * POST * wall_height) / 1e9
    return {"wall_above_mm": above, "bearing_mm": bearing, "length_mm": round(length), "sill_beam": sill, "posts": posts,
            "post_height_mm": round(wall_height), "concrete_m3": round(volume, 4), "checks": checks}


def opening_details(geometry: Mapping[str, Any], panels: Iterable[Mapping[str, Any]] = ()) -> list[Row]:
    """One row per opening of the Run, in number order. ``panels`` are placement reviews with cabinet and work areas."""
    walls = {str(w["id"]): w for w in geometry.get("walls") or []}
    openings = [o for o in classify_openings(geometry.get("openings") or [], geometry.get("rooms") or [])
                if str(o.get("wall_segment_id")) in walls and o.get("position_along_wall_m") is not None]
    if not openings:
        return []
    levels = {str(f["id"]): int(f["floor_number"]) for f in geometry["floors"]}
    rooms = {str(r["id"]): r for r in geometry.get("rooms") or []}
    rings: dict[str, list[Row]] = {}
    for point in geometry.get("boundaries") or []:
        rings.setdefault(str(point["room_id"]), []).append(point)
    areas = {key: Polygon([(_mm(p["x_m"]), _mm(p["y_m"])) for p in sorted(points, key=lambda p: p["vertex_order"])])
             for key, points in rings.items() if len(points) >= 3}
    columns = (geometry.get("ancillary_geometry") or {}).get("columns_v2") or []
    frames = {str(o["id"]): _frame(walls[str(o["wall_segment_id"])], o) for o in openings}
    floors = {str(o["id"]): levels[str(walls[str(o["wall_segment_id"])]["floor_id"])] for o in openings}
    types = {str(o["id"]): opening_schedule_type(o) for o in openings}
    for o in openings:
        frames[str(o["id"])]["head"] = _mm(o.get("sill_height_m")) + _mm(o["height_m"])
    over = _beams_over(geometry, frames, floors)
    marks = opening_marks([t for t in types.values() if t is not None])
    numbers = opening_numbers({
        str(o["id"]): (str(o["opening_type"]), floors[str(o["id"])],
                       (frames[str(o["id"])]["a"][0] + frames[str(o["id"])]["b"][0]) / 2,
                       (frames[str(o["id"])]["a"][1] + frames[str(o["id"])]["b"][1]) / 2) for o in openings})
    zones = [(str(p.get("panel_id")), name, levels.get(str(p.get("floor_id"))),
              Polygon([(_mm(x), _mm(y)) for x, y in p[field]]))
             for p in panels for name, field in (("cabinet", "cabinet_xy_m"), ("working_space", "working_xy_m")) if p.get(field)]
    rows: list[Row] = []
    for o in openings:
        key, kind = str(o["id"]), types[str(o["id"])]
        wall, frame, floor = walls[str(o["wall_segment_id"])], frames[key], floors[key]
        width, height, sill = (round(_mm(o.get(k))) for k in ("width_m", "height_m", "sill_height_m"))
        beside = [w for w in walls.values() if w["floor_id"] == wall["floor_id"]]
        sides = _room_beside(frame, beside, {k: f for k, f in frames.items() if floors[k] == floor},
                             [q for q in columns if q["floor_number"] == floor], key)
        profiles = o.get("properties") or {}
        face, section = profiles.get("assembly_profile") or {}, profiles.get("section_assembly_profile") or {}
        row: Row = {
            "id": key, "number": numbers[key], "mark": marks[kind] if kind else None, "type": str(o["opening_type"]),
            "subtype": str(o.get("opening_subtype") or ""), "floor": floor,
            "floor_id": str(wall["floor_id"]),
            "room": str(rooms.get(str(o.get("room_id")), {}).get("name") or "-"),
            "a_mm": frame["a"], "b_mm": frame["b"], "wall_mm": round(_mm(wall["thickness_m"])), "width_mm": width,
            "height_mm": height, "sill_mm": sill, "head_mm": sill + height, "sides": sides,
            "set_out": _set_out(frame, beside), "face": face, "section": section,
            "over": over.get(key), "swing": None, "checks": []}
        row["lintel"] = _lintel(row, _mm(wall["height_m"]), sides)
        if row["over"] and row["over"]["clear_mm"] < 0:
            row["checks"].append("head_in_beam")
        side, direction = str(o.get("swing_side") or ""), str(o.get("swing_direction") or "")
        if row["type"] == "door" and side in {"left", "right"} and direction in {"inward", "outward"}:
            hinge, normal, sweep = door_sweep(frame, side, direction)
            into = str(o.get("room_id") if direction == "inward" else o.get("connects_to_room_id"))
            free = None
            if into in areas:
                middle = ((frame["a"][0] + frame["b"][0]) / 2, (frame["a"][1] + frame["b"][1]) / 2)
                ray = LineString([(middle[0] + normal[0], middle[1] + normal[1]),
                                  (middle[0] + normal[0] * 1e5, middle[1] + normal[1] * 1e5)]).intersection(areas[into])
                free = round(ray.length + 1 - row["wall_mm"] / 2 - width) if ray.length else None
            leaf = float(section.get("infill_depth_mm") or 0)
            row["swing"] = {
                "hand": door_hand(side, direction), "into": str(rooms.get(into, {}).get("name") or "ภายนอก"),
                "hinge_mm": hinge, "normal": normal, "past_leaf_mm": free,
                "clear_mm": round(width - 2 * float(face["frame_face_mm"]) - leaf) if face.get("frame_face_mm") else None,
                "sweep": [(x, y) for x, y in sweep.exterior.coords]}
            if free is not None and free < WAY_REVIEW and str(rooms.get(into, {}).get("room_type")) in WALKWAYS:
                row["checks"].append("leaf_in_way")
            for name, part, level, area in zones:
                if level == floor and sweep.intersection(area).area > 100:
                    row["checks"].append(f"panel:{name}:{part}")
        if row["type"] == "window":
            if sill < GLASS_REVIEW:
                row["checks"].append("low_glass")
            elif floor > 1 and sill < UPPER_SILL_REVIEW:
                row["checks"].append("low_sill")
        rows.append(row)
    doors = [(r, Polygon(r["swing"]["sweep"])) for r in rows if r["swing"]]
    for i, (row, sweep) in enumerate(doors):
        for other, area in doors[i + 1:]:
            if row["floor"] == other["floor"] and sweep.intersection(area).area > 1000:
                row["checks"].append(f"door:{other['number']}")
                other["checks"].append(f"door:{row['number']}")
    return sorted(rows, key=lambda r: (r["floor"], r["number"]))
