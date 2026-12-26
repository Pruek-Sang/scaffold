"""What a utility room of one frozen Run holds, and whether a washing machine would have a place in it.

The machine size is an assumption for this check only. The Run has no machine, tap or floor outlet in the
room, so none is added to the model, the pipe routes or the bill. Lengths are millimetres.
"""
from __future__ import annotations

from typing import Any

from shapely.affinity import scale
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

from app.services.calculators.terrace_deck import opening_line, room_rings, wall_line

Row = dict[str, Any]
MACHINE_WIDTH = 600.0
MACHINE_DEPTH = 650.0  # 600 body and 50 behind it for the hoses.
FRONT_CLEAR = 600.0
DOOR_CLEAR = 650.0
STEP = 25
SYSTEMS = {"supply_cold": "supply", "drainage": "drain"}


def _is_utility(room: Row) -> bool:
    return any(word in str(room.get("room_type") or "").casefold() for word in ("utility", "laundry"))


def _points(route: Row) -> list[tuple[float, float]]:
    points = [(float(p["x_mm"]), float(p["y_mm"])) for p in route.get("vertices") or []]
    return [p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]


def _tap_order(pipe: Row) -> tuple[float, float, str]:
    return pipe["distance_mm"], -pipe["dn_mm"], pipe["route_id"]


def _pipes(ring: Polygon, floor_number: int, routes: list[Row]) -> tuple[list[Row], list[Row]]:
    """Closest cold supply and drain on this storey, and the runs that cross the room."""
    nearest: dict[str, Row] = {}
    crossing = []
    for route in routes:
        system = SYSTEMS.get(str(route.get("route_type")))
        points = _points(route)
        if system is None or route.get("floor_number") != floor_number or not points:
            continue
        shape = LineString(points) if len(points) > 1 else Point(points[0])
        gap = shape.distance(ring)
        row = {"system": system, "route_id": str(route["route_id"]), "dn_mm": float(route["diameter_mm"]),
               "distance_mm": round(gap, 1), "point_mm": [round(v, 1) for v in nearest_points(shape, ring)[0].coords[0]]}
        kept = nearest.get(system)
        # Several pipes may cross the room. The largest is the one to tap, whatever the ids of this Run are.
        if kept is None or _tap_order(row) < _tap_order(kept):
            nearest[system] = row
        inside = shape.intersection(ring)
        for part in getattr(inside, "geoms", [inside]):
            if part.geom_type == "LineString" and part.length > 1:
                crossing.append({"system": system, "route_id": row["route_id"], "dn_mm": row["dn_mm"],
                                 "line_mm": [list(p) for p in part.coords]})
    return [nearest[key] for key in sorted(nearest)], sorted(crossing, key=lambda r: (r["route_id"], r["line_mm"]))


def _machine(clear: Polygon, blocked: list[Any], solid: list[Any]) -> Row:
    """Deepest place for the assumed width against any wall. The person in front may stand in a door swing."""
    x0, y0, x1, y1 = clear.bounds
    best: Row = {"depth_mm": 0.0, "wall": None, "box_mm": None}
    walls: dict[str, tuple[float, Any]] = {
        "y_max": (x1 - x0, lambda t, d, e: box(x0 + t, y1 - d - e, x0 + t + MACHINE_WIDTH, y1 - e)),
        "y_min": (x1 - x0, lambda t, d, e: box(x0 + t, y0 + e, x0 + t + MACHINE_WIDTH, y0 + d + e)),
        "x_min": (y1 - y0, lambda t, d, e: box(x0 + e, y0 + t, x0 + d + e, y0 + t + MACHINE_WIDTH)),
        "x_max": (y1 - y0, lambda t, d, e: box(x1 - d - e, y0 + t, x1 - e, y0 + t + MACHINE_WIDTH))}
    stops, bodies = unary_union(blocked + solid), unary_union(solid) if solid else Polygon()
    room = clear.buffer(0.5)
    for wall, (length, place) in walls.items():
        for t in range(0, int(length - MACHINE_WIDTH) + 1, STEP):
            for depth in range(int(MACHINE_DEPTH), 0, -STEP):
                if depth <= best["depth_mm"]:
                    break
                body, front = place(t, depth, 0), place(t, FRONT_CLEAR, depth)
                if (room.covers(body) and room.covers(front) and body.intersection(stops).area < 1
                        and front.intersection(bodies).area < 1):
                    best = {"depth_mm": float(depth), "wall": wall, "box_mm": [round(v, 1) for v in body.bounds]}
                    break
    return {**best, "fits": best["depth_mm"] >= MACHINE_DEPTH, "short_mm": round(MACHINE_DEPTH - best["depth_mm"], 1)}


def utility_rooms(geometry: Row, devices: list[Row], routes: list[Row]) -> list[Row]:
    """One row per utility or laundry room, from the frozen geometry, devices and pipe routes."""
    # Loaded here because this package and the generators import each other.
    from app.services.generators.arch_furniture_layout import build_room_furniture_layout, furniture_opening_clearance

    floors = {str(f["id"]): f for f in geometry.get("floors") or []}
    walls = {str(w["id"]): w for w in geometry.get("walls") or []}
    rings, found = room_rings(geometry), []
    for room in geometry.get("rooms") or []:
        key = str(room["id"])
        floor, ring = floors.get(str(room.get("floor_id"))), rings.get(key)
        if not _is_utility(room) or floor is None or ring is None:
            continue
        number = int(floor["floor_number"])
        around = unary_union([wall_line(w).buffer(500 * float(w.get("thickness_m") or 0), cap_style="square")
                              for w in walls.values() if str(w.get("floor_id")) == str(floor["id"])])
        clear = max(getattr(rest := ring.difference(around), "geoms", [rest]), key=lambda g: g.area).simplify(0.5)
        openings, blocked = [], []
        for opening in geometry.get("openings") or []:
            wall = walls.get(str(opening.get("wall_segment_id")))
            if (wall is None or opening.get("position_along_wall_m") is None
                    or key not in {str(opening.get("room_id")), str(opening.get("connects_to_room_id"))}):
                continue
            line, kind = opening_line(wall, opening), str(opening["opening_type"])
            row: Row = {"id": str(opening["id"]), "kind": kind, "line_mm": [list(p) for p in line.coords],
                        "width_mm": round(line.length, 1), "wall_mm": 1000 * float(wall.get("thickness_m") or 0),
                        "sill_mm": 1000 * float(opening.get("sill_height_m") or 0),
                        "height_mm": 1000 * float(opening["height_m"]), "swing_mm": None}
            if kind == "door":
                (ax, ay), (bx, by) = line.coords
                middle = line.interpolate(0.5, normalized=True)
                swing = furniture_opening_clearance(
                    kind, str(opening.get("opening_subtype") or ""), (middle.x, middle.y), line.length,
                    ((bx - ax) / line.length, (by - ay) / line.length), str(opening.get("swing_side") or ""),
                    str(opening.get("swing_direction") or ""))
                blocked.append(line.buffer(DOOR_CLEAR + row["wall_mm"] / 2, cap_style="flat"))
                if swing is not None:
                    blocked.append(swing)
                    row["swing_mm"] = [list(p) for p in swing.exterior.coords]
                    row["opens_here"] = swing.intersection(clear).area > 0.5 * swing.area
            openings.append(row)
        x0, y0, x1, y1 = (v / 1000 for v in ring.bounds)
        counters: list[Row] = []
        for piece in build_room_furniture_layout(
                room_id=key, room_type=str(room["room_type"]), x_m=x0, y_m=y0, width_m=x1 - x0, depth_m=y1 - y0,
                door_sweeps_m=[scale(zone, 0.001, 0.001, origin=(0, 0)) for zone in blocked]):
            left, low = 1000 * piece.x_m, 1000 * piece.y_m
            counters.append({"id": piece.item_id, "height_mm": 1000 * piece.height_m, "box_mm": [
                round(v, 1) for v in (left, low, left + 1000 * piece.width_m, low + 1000 * piece.depth_m)]})
        points: list[Row] = []
        for device in devices:
            if str(device.get("room_id")) != key or device.get("x_mm") is None:
                continue
            height = device.get("mounting_height_mm")
            hidden = height is not None and any(
                c["box_mm"][0] <= device["x_mm"] <= c["box_mm"][2] and device["y_mm"] >= c["box_mm"][1]
                and height < c["height_mm"] for c in counters)
            points.append({"id": str(device["id"]), "label": str(device.get("label") or "-"),
                           "kind": str(device["device_type"]), "x_mm": float(device["x_mm"]), "y_mm": float(device["y_mm"]),
                           "height_mm": height, "behind_counter": hidden})
        nearest, crossing = _pipes(ring, number, routes)
        solid = [box(*c["box_mm"]) for c in counters]
        found.append({
            "room_id": key, "name": str(room["name"]), "floor_number": number, "level_mm": 1000 * float(floor["level_z_m"]),
            "ring_mm": [list(p[:2]) for p in ring.exterior.coords[:-1]],
            "clear_mm": [list(p[:2]) for p in clear.exterior.coords[:-1]], "clear_m2": round(clear.area / 1e6, 3),
            "openings": sorted(openings, key=lambda o: o["id"]), "counters": counters,
            "devices": sorted(points, key=lambda d: d["label"]), "nearest_pipes": nearest, "pipes": crossing,
            "machine": {"with_counter": _machine(clear, blocked, solid), "without_counter": _machine(clear, blocked, [])},
        })
    return sorted(found, key=lambda r: (r["floor_number"], r["room_id"]))
