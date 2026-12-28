"""What each door and window of a frozen Run needs on site: its number, hand, swing room, lintel and posts.

Every value comes from the opening, its host wall and the rooms, walls and columns beside it. ``lintel_design`` sizes
the lintel and the posts from the wall that is left above and the wind. Nothing here moves an opening.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

from shapely.geometry import LineString, Polygon

from app.services.calculators.lintel_design import PRESSURE, bars_kg, design_end_tie, design_lintel, design_post
from app.services.calculators.roof_support_register import openings_under_ring, roof_tie_beams
from app.services.opening_register import (
    classify_openings,
    door_hand,
    numbers_on_walls,
    opening_marks,
    opening_schedule_type,
)

Row = dict[str, Any]
BEARING = 300
POST = 100
LINTEL_DEPTH = 150
SILL_DEPTH = 100
WAY_REVIEW = 600
GLASS_REVIEW = 800
UPPER_SILL_REVIEW = 900
PASSAGE_HEAD = 2000  # The usual door height. A lower beam over a stair passage stays a conflict.
WALKWAYS = frozenset({"hallway", "corridor", "foyer"})
OPEN_ROOMS = frozenset({"parking", "carport", "terrace", "balcony"})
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


def _lintel(row: Row, wall_height: float, sides: list[Row], exterior: bool, wind_kpa: float) -> Row | None:
    above = round(min(wall_height - row["head_mm"], row["over"]["clear_mm"] if row["over"] else math.inf))
    if above < LINTEL_DEPTH:
        return None
    bearing = [min(BEARING, side["room_mm"]) for side in sides]
    length = row["width_mm"] + sum(bearing)
    checks = []
    design = design_lintel(width_mm=row["width_mm"], height_mm=row["height_mm"], above_mm=above, wall_mm=row["wall_mm"],
                           bearing_mm=bearing, exterior=exterior, filled=row["type"] != "opening",
                           wind_kpa=wind_kpa)
    stand = row["head_mm"] + above
    beside = max(side["room_mm"] for side in sides)
    post = design_post(width_mm=row["width_mm"], beside_mm=beside, height_mm=stand, wall_mm=row["wall_mm"],
                       exterior=exterior, wind_kpa=wind_kpa) if beside >= POST else None
    # A side that ends at a column before the post fits is tied to that column instead.
    posts = sum(side["room_mm"] >= post["section_mm"][0] for side in sides) if post else 0
    post = post if posts else None
    # Every end with less than the usual bearing names what holds it.
    ties: list[Row | None] = []
    for side in sides:
        held = side["to"] == "column" or (post is not None and side["room_mm"] >= post["section_mm"][0])
        if side["room_mm"] >= BEARING or not design["bars"] or not held:
            ties.append(None)
        else:
            ties.append(design_end_tie(design, None if side["to"] == "column" else post))
    if any(tie is None and side["room_mm"] < BEARING for side, tie in zip(sides, ties, strict=True)):
        checks.append("short_bearing")
    checks += [f"tie_to_{kind}" for kind in ("post", "column") if any(tie and tie["to"] == kind for tie in ties)]
    if not design["passed"] or (post and not post["passed"]) or any(tie and not tie["passed"] for tie in ties):
        checks.append("strength")
    if row["subtype"] == "fixed_circular_infill":
        checks.append("round")
    sill = row["sill_mm"] > POST
    b, h = design["section_mm"]
    volume = length * b * (h + (SILL_DEPTH if sill else 0))
    steel = bars_kg(design, length, 2, bearing) + (bars_kg({**design, "bar_mm": 10, "section_mm": [b, SILL_DEPTH],
                                                           "link_spacing_mm": 200}, length, 2) if sill else 0.0)
    if post:
        volume += posts * post["section_mm"][0] * post["section_mm"][1] * stand
        steel += posts * bars_kg(post, stand, 4)
    volume /= 1e9
    steel += sum(tie["steel_kg"] for tie in ties if tie)
    return {"design": design, "post": post, "wind_kpa": wind_kpa, "steel_kg": round(steel, 2),
            "wall_above_mm": above, "bearing_mm": bearing, "length_mm": round(length), "sill_beam": sill, "posts": posts,
            "end_ties": ties,
            "post_height_mm": round(stand), "concrete_m3": round(volume, 4), "checks": checks}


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
    ancillary = geometry.get("ancillary_geometry") or {}
    columns = ancillary.get("columns_v2") or []
    wind_kpa = float((ancillary.get("roof_structure_v2") or {}).get("wall_wind_kpa", PRESSURE["outside"]))
    frames = {str(o["id"]): _frame(walls[str(o["wall_segment_id"])], o) for o in openings}
    floors = {str(o["id"]): levels[str(walls[str(o["wall_segment_id"])]["floor_id"])] for o in openings}
    types = {str(o["id"]): opening_schedule_type(o) for o in openings}
    for o in openings:
        frames[str(o["id"])]["head"] = _mm(o.get("sill_height_m")) + _mm(o["height_m"])
    over = _beams_over(geometry, frames, floors)
    marks = opening_marks([t for t in types.values() if t is not None])
    numbers = numbers_on_walls(geometry)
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
        # A window, and a wall beside the carport or the terrace, meets the weather although a room stands behind it.
        beyond = {str(rooms.get(str(o.get(k)), {}).get("room_type")) for k in ("room_id", "connects_to_room_id")}
        outside = bool(wall.get("is_exterior")) or row["type"] == "window" or bool(beyond & OPEN_ROOMS)
        row["lintel"] = _lintel(row, _mm(wall["height_m"]), sides, outside, wind_kpa)
        if row["over"] and row["over"]["clear_mm"] < 0:
            # A stair passage has no frame and is stored at the full wall height, so the beam itself ends it.
            net = sill + height + row["over"]["clear_mm"]
            row["over"]["ends_at_beam"] = row["subtype"] == "stair_passage" and net >= PASSAGE_HEAD
            row["checks"].append("head_at_beam" if row["over"]["ends_at_beam"] else "head_in_beam")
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
    for prefix, part in (("L", "design"), ("P", "post")):
        made = [r["lintel"][part] for r in rows if r["lintel"] and r["lintel"][part]]
        kinds = sorted({(*d["section_mm"], d["bars"] or "", d["links"] or "") for d in made})
        for d in made:
            d["code"] = f"{prefix}{kinds.index((*d['section_mm'], d['bars'] or '', d['links'] or '')) + 1}"
    doors = [(r, Polygon(r["swing"]["sweep"])) for r in rows if r["swing"]]
    for i, (row, sweep) in enumerate(doors):
        for other, area in doors[i + 1:]:
            if row["floor"] == other["floor"] and sweep.intersection(area).area > 1000:
                row["checks"].append(f"door:{other['number']}")
                other["checks"].append(f"door:{row['number']}")
    return sorted(rows, key=lambda r: (r["floor"], r["number"]))


def lintel_members(geometry: Mapping[str, Any]) -> list[Row]:
    """Each lintel, sill beam and post of A-24 as a box in metres, for the 3D model and the IFC.

    The boxes add up to the concrete of the same opening in the quantity books. They stand inside the wall.
    """
    # A plan sketch without wall and opening heights has no lintel yet.
    if not geometry.get("floors") or any(row.get("height_m") is None for key in ("walls", "openings")
                                         for row in geometry.get(key) or []):
        return []
    levels = {str(f["id"]): _mm(f["level_z_m"]) for f in geometry["floors"]}
    members: list[Row] = []
    for row in opening_details(geometry):
        lintel = row["lintel"]
        if not lintel:
            continue
        # The bearings and sides read left to right, or bottom to top, whichever way the wall was drawn.
        first, last = sorted((row["a_mm"], row["b_mm"]), key=lambda p: p[0] + p[1])
        span = math.dist(first, last)
        along = ((last[0] - first[0]) / span, (last[1] - first[1]) / span)
        design, post, bearing = lintel["design"], lintel["post"], lintel["bearing_mm"]
        parts = [("lintel", design, -bearing[0], span + bearing[1], design["section_mm"][0], row["head_mm"],
                  design["section_mm"][1])]
        if lintel["sill_beam"]:
            parts.append(("sill_beam", design, -bearing[0], span + bearing[1], design["section_mm"][0],
                          row["sill_mm"] - SILL_DEPTH, SILL_DEPTH))
        if post:
            wide, deep = post["section_mm"]
            for side, start in zip(row["sides"], (-wide, span), strict=True):
                if side["room_mm"] >= wide:
                    parts.append(("lintel_post", post, start, start + wide, deep, 0, lintel["post_height_mm"]))
        for index, (kind, source, start, stop, wide, low, high) in enumerate(parts):
            ends = [[round((first[i] + along[i] * at) / 1000, 4) for i in (0, 1)] for at in (start, stop)]
            members.append({
                "id": f"{kind}:{row['id']}" + (f":{index}" if kind == "lintel_post" else ""), "kind": kind,
                "code": source["code"], "opening_id": row["id"], "number": row["number"], "floor_id": row["floor_id"],
                "start_m": ends[0], "end_m": ends[1], "length_m": round((stop - start) / 1000, 4),
                "width_m": round(wide / 1000, 4), "z_bottom_m": round((levels[row["floor_id"]] + low) / 1000, 4),
                "height_m": round(high / 1000, 4),
                "bars": "2-DB10" if kind == "sill_beam" else source["bars"],
                "links": "RB6@200" if kind == "sill_beam" else source["links"], "checks": lintel["checks"]})
    return members
