"""Preliminary places of the outdoor units of one Run, with their refrigerant and condensate pipes.

Everything is read from the rooms, walls and openings of the Run, so a room swap moves the units and
pipes with the rooms. Nothing here depends on the name of a house. A value that no source gives is
listed in ASSUMPTIONS, and a unit that cannot be solved keeps a stated reason.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import substring, unary_union

from app.services.exhaust_fans import stair_outlines

SCHEMA = "scaffold.split_ac_layout/1"
XY = tuple[float, float]
XYZ = tuple[float, float, float]

# Pipe sizes in mm and limits in m. Bodies come from the owner manual, the rest from the dealer table.
OUTDOOR: dict[str, dict[str, Any]] = {
    "RKQ09YV2S": {"size_mm": (695, 244, 418), "liquid_mm": 6.35, "gas_mm": 9.52, "max_run_m": 15.0, "max_rise_m": 12.0},
    "RKQ12YV2S": {"size_mm": (675, 284, 550), "liquid_mm": 6.35, "gas_mm": 9.52, "max_run_m": 15.0, "max_rise_m": 12.0},
    "RKQ15YV2S": {"size_mm": (675, 284, 550), "liquid_mm": 6.35, "gas_mm": 12.7, "max_run_m": 20.0, "max_rise_m": 15.0},
    "RKQ18YV2S": {"size_mm": (675, 284, 550), "liquid_mm": 6.35, "gas_mm": 12.7, "max_run_m": 30.0, "max_rise_m": 20.0},
    "RKQ24YV2S": {"size_mm": (845, 300, 595), "liquid_mm": 6.35, "gas_mm": 12.7, "max_run_m": 30.0, "max_rise_m": 20.0},
}
PRECHARGED_M = 15.0
SOURCES = {
    "outdoor_body": "https://daikin.co.th/assets/uploads/product/59/product_manual/FTKQ-Y.pdf#page=32",
    "pipe_limits": "https://ttair.co.th/product/daikin-wall-type-kq-series-ftkq-yv2s/",
    "clearance": "https://www.daikin.eu/content/dam/document-library/installation-manuals/ac/split/rxf-d/"
                 "RXF-D_Installation%20manual_3P645642-2E.pdf#page=6",
}
REAR_M, SIDE_M, FRONT_M = 0.10, 0.05, 0.35
PAD_M = 0.10
STAIR_WALL_M = 0.15
DOOR_ZONE_M = 1.00
STEP_M = 0.10
CONDENSATE_SLOPE = 0.01
# An upper wall must stand over the ground wall for pipes to drop on its face.
ALIGNED_M = 0.35
OPEN_ROOMS = frozenset({"parking", "carport", "terrace", "porch", "balcony"})
ASSUMPTIONS = {
    "outdoor_unit_base": f"concrete pad {PAD_M:g} m high beside the ground floor wall",
    "outdoor_unit_clearance_m": {"rear": REAR_M, "side": SIDE_M, "front": FRONT_M},
    "clearance_basis": "another Daikin R32 split series, confirm with the manual of the unit bought",
    "condensate": f"PVC DN20 with a fall of 1:{1 / CONDENSATE_SLOPE:g}, discharge point to be confirmed on site",
}
HOLDS = [
    "ยืนยันรุ่นที่ซื้อจริง คู่มือติดตั้ง ระยะเว้นรอบเครื่อง และขนาดท่อก่อนสั่งของ",
    "ยืนยันจุดปล่อยน้ำทิ้งแอร์และแนวท่อเจาะผนังที่หน้างาน",
    "วิศวกรเครื่องกลตรวจและลงนาม",
]


class LayoutInputMissing(ValueError):
    """The Run lacks an input that this draft must not guess."""


def _polygon(geometry: Mapping[str, Any], room_id: str) -> Polygon:
    rows = sorted((v for v in geometry["boundaries"] if v["room_id"] == room_id), key=lambda v: v["vertex_order"])
    shape = Polygon([(float(v["x_m"]), float(v["y_m"])) for v in rows]) if len(rows) > 2 else Polygon()
    if not shape.is_valid or shape.area <= 0:
        raise LayoutInputMissing(f"room {room_id} has no usable outline")
    return shape


def _host(opening: Mapping[str, Any]) -> str:
    return str(opening.get("wall_segment_id") or opening.get("host_wall_segment_id") or "")


def _wall_axis(wall: Mapping[str, Any]) -> tuple[XY, XY, float]:
    a = float(wall["start_x_m"]), float(wall["start_y_m"])
    dx, dy = float(wall["end_x_m"]) - a[0], float(wall["end_y_m"]) - a[1]
    length = math.hypot(dx, dy)
    if length <= 0:
        raise LayoutInputMissing(f"wall {wall['id']} has no length")
    return a, (dx / length, dy / length), length


def _outward(room: Polygon, a: XY, u: XY, length: float) -> XY:
    middle = a[0] + u[0] * length / 2, a[1] + u[1] * length / 2
    left = -u[1], u[0]
    inside = room.covers(Point(middle[0] + left[0] * 0.05, middle[1] + left[1] * 0.05))
    return (-left[0], -left[1]) if inside else left


class _Outline:
    """Outer face of the enclosed rooms and stairs of one floor, walked as a closed line."""

    def __init__(self, geometry: Mapping[str, Any], floor_id: str) -> None:
        kinds = {r["id"]: str(r["room_type"]).lower() for r in geometry["rooms"] if r["floor_id"] == floor_id}
        shapes = {key: _polygon(geometry, key) for key in kinds}
        walls = [(w["room_id"], LineString([(w["start_x_m"], w["start_y_m"]), (w["end_x_m"], w["end_y_m"])]).buffer(
            float(w["thickness_m"]) / 2, cap_style="square")) for w in geometry["walls"] if w["floor_id"] == floor_id]
        number, = (int(f["floor_number"]) for f in geometry["floors"] if f["id"] == floor_id)
        # Half a wall stands around a stair, as around a room.
        stairs = [Polygon(points).buffer(STAIR_WALL_M / 2, join_style="mitre")
                  for points in stair_outlines(geometry, number)]
        closed = unary_union([*stairs, *(
            shape for key, shape in [*shapes.items(), *walls] if kinds[key] not in OPEN_ROOMS)])
        parts = [closed] if closed.geom_type == "Polygon" else list(closed.geoms)
        if not parts or parts[0].is_empty:
            raise LayoutInputMissing(f"floor {floor_id} has no enclosed room")
        self.body = Polygon(max(parts, key=lambda p: p.area).exterior).simplify(1e-4)
        self.everything = unary_union([self.body, *shapes.values(), *(shape for _key, shape in walls)])
        self.ring = LineString(self.body.exterior.coords)

    def walk(self, start: float, end: float) -> list[XY]:
        """The shorter way round between two distances on the ring."""
        total = self.ring.length
        forward = (end - start) % total
        twice = LineString([*self.ring.coords, *list(self.ring.coords)[1:]])
        if forward <= total - forward:
            part = substring(twice, start, start + forward)
            points = list(part.coords)
        else:
            part = substring(twice, end, end + (total - forward))
            points = list(part.coords)[::-1]
        return [(float(x), float(y)) for x, y in points]


def _clean(points: Iterable[XYZ]) -> list[list[float]]:
    out: list[list[float]] = []
    for point in points:
        row = [round(v, 4) for v in point]
        if not out or math.dist(out[-1], row) > 1e-3:
            out.append(row)
    return out


def _length(points: Sequence[Sequence[float]]) -> float:
    return math.fsum(math.dist(a, b) for a, b in pairwise(points))


def _front_normal(rows: list[dict[str, Any]]) -> tuple[Polygon, XY]:
    rows = sorted(rows, key=lambda row: row["vertex_order"])
    points = [(float(r["x_m"]), float(r["y_m"])) for r in rows]
    front = [i for i, r in enumerate(rows) if (r.get("properties") or {}).get("is_road_frontage")]
    if len(points) < 3 or len(front) != 1:
        raise LayoutInputMissing("ไม่มีแนวเขตหรือด้านติดถนนเพียงด้านเดียว")
    site = Polygon(points)
    a, b = points[front[0]], points[(front[0] + 1) % len(points)]
    length = math.dist(a, b)
    if not site.is_valid or length <= 0:
        raise LayoutInputMissing("แนวเขตไม่สมบูรณ์")
    return site, _outward(site, a, ((b[0] - a[0]) / length, (b[1] - a[1]) / length), length)


def place_outdoor_units(
    geometry: Mapping[str, Any], units: Iterable[Mapping[str, Any]], site_rows: list[dict[str, Any]], *,
    occupied: Iterable[Any] = (), mirrored: bool = False,
) -> list[dict[str, Any]]:
    """Stand each outdoor unit on the ground beside the house and draw its pipes to the indoor unit.

    A unit row gives room_id, floor_id, outdoor, and the indoor point as x_m, y_m and height_m.
    """
    site, road = _front_normal(site_rows)
    floors = {f["id"]: f for f in geometry["floors"]}
    ground = min(floors.values(), key=lambda f: int(f["floor_number"]))
    base_z = float(ground["level_z_m"])
    outlines = {key: _Outline(geometry, key) for key in floors}
    lower = outlines[ground["id"]]
    taken = list(occupied)
    windows = []
    for opening in geometry["openings"]:
        wall, = (w for w in geometry["walls"] if w["id"] == _host(opening))
        if opening["floor_id"] != ground["id"] or not wall["is_exterior"]:
            continue
        zone = LineString(_span(wall, opening)).buffer(DOOR_ZONE_M, cap_style="flat")
        if opening["opening_type"] == "window" and float(opening["sill_height_m"]) > PAD_M + 0.60:
            windows.append(zone)
        else:
            taken.append(zone)

    def order(unit: Mapping[str, Any]) -> tuple[float, float, float]:
        x = float(unit["x_m"])
        return (int(floors[unit["floor_id"]]["floor_number"]), round(-x if mirrored else x, 3), round(float(unit["y_m"]), 3))

    result = []
    for unit in sorted(units, key=order):
        row: dict[str, Any] = {"id": f"CDU-{unit['room_id']}", "room_id": unit["room_id"], "model": unit["outdoor"],
                               "floor_id": ground["id"]}
        product = OUTDOOR.get(str(unit["outdoor"]))
        if product is None:
            result.append({**row, "status": "needs_data", "reason": f"ไม่มีขนาดเครื่องของรุ่น {unit['outdoor']}"})
            continue
        upper = outlines[unit["floor_id"]]
        level = float(floors[unit["floor_id"]]["level_z_m"])
        found = [option for option in _spots(lower, product, site, taken)
                 if Point(option["at"]).distance(upper.ring) <= ALIGNED_M]
        ranked = []
        for spot in found:
            route = _refrigerant_route(unit, upper, level, base_z, spot)
            run = _length(route)
            rise = abs(level + float(unit["height_m"]) - (base_z + PAD_M))
            if run > product["max_run_m"] or rise > product["max_rise_m"]:
                continue
            x, y = spot["centre"]
            facing = spot["normal"][0] * road[0] + spot["normal"][1] * road[1] > 0.5
            under = any(zone.intersects(spot["body"]) for zone in windows)
            ranked.append(((facing, under, round(run, 2), round(-x if mirrored else x, 3), round(y, 3)),
                           spot, route, run, rise))
        if not ranked:
            result.append({**row, "status": "needs_data",
                           "reason": "ไม่มีที่ว่างข้างบ้านที่พอระยะเว้นและความยาวท่อของรุ่นนี้"})
            continue
        _key, spot, route, run, rise = min(ranked, key=lambda item: item[0])
        taken.append(spot["envelope"])
        drain = _condensate_route(unit, upper, level, base_z)
        result.append({
            **row, "status": "derived_preliminary", "mark": f"CU-{len(result) + 1:02d}", "x_m": round(spot["centre"][0], 4),
            "y_m": round(spot["centre"][1], 4), "z_m": round(base_z + PAD_M, 4),
            "normal": [round(v, 6) for v in spot["normal"]], "size_mm": list(product["size_mm"]),
            "footprint": [[round(x, 4), round(y, 4)] for x, y in list(spot["body"].exterior.coords)[:-1]],
            "faces_road": bool(_key[0]), "below_window": bool(_key[1]),
            "refrigerant": {"points": route, "length_m": round(run, 3), "rise_m": round(rise, 3),
                            "liquid_mm": product["liquid_mm"], "gas_mm": product["gas_mm"],
                            "max_run_m": product["max_run_m"], "extra_charge": run > PRECHARGED_M},
            "condensate": {"points": drain, "length_m": round(_length(drain), 3), "nominal_mm": 20},
        })
    return result


def _span(wall: Mapping[str, Any], opening: Mapping[str, Any]) -> list[XY]:
    a, u, _length = _wall_axis(wall)
    start = float(opening["position_along_wall_m"])
    return [(a[0] + u[0] * at, a[1] + u[1] * at) for at in (start, start + float(opening["width_m"]))]


def _spots(outline: _Outline, product: Mapping[str, Any], site: Polygon, taken: Sequence[Any]) -> list[dict[str, Any]]:
    width, depth = product["size_mm"][0] / 1000, product["size_mm"][1] / 1000
    spots = []
    for a, b in pairwise(outline.ring.coords):
        length = math.dist(a, b)
        reach = length - width - 2 * SIDE_M
        if reach < 0:
            continue
        u = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        n = _outward(outline.body, a, u, length)
        steps = int(reach / 2 // STEP_M)
        for index in range(-steps, steps + 1):
            at = length / 2 + index * STEP_M
            face = a[0] + u[0] * at, a[1] + u[1] * at

            def slab(near: float, far: float, half: float, face: XY = face, u: XY = u, n: XY = n) -> Polygon:
                return Polygon([(face[0] + u[0] * s + n[0] * d, face[1] + u[1] * s + n[1] * d)
                                for s, d in ((-half, near), (half, near), (half, far), (-half, far))])

            body = slab(REAR_M, REAR_M + depth, width / 2)
            envelope = slab(REAR_M / 2, REAR_M + depth + FRONT_M, width / 2 + SIDE_M)
            if (not site.covers(envelope) or envelope.intersection(outline.everything).area > 1e-6
                    or any(envelope.intersects(other) for other in taken)):
                continue
            middle = REAR_M + depth / 2
            spots.append({"at": face, "normal": n, "body": body, "envelope": envelope,
                          "centre": (face[0] + n[0] * middle, face[1] + n[1] * middle)})
    return spots


def _exit(unit: Mapping[str, Any], outline: _Outline) -> tuple[list[XY], float]:
    """The square path from the indoor unit to the outer face of its floor."""
    start = float(unit["x_m"]), float(unit["y_m"])
    at = float(outline.ring.project(Point(start)))
    end = outline.ring.interpolate(at)
    return [start, (float(end.x), start[1]), (float(end.x), float(end.y))], at


def _refrigerant_route(unit: Mapping[str, Any], outline: _Outline, level: float, base_z: float,
                       spot: Mapping[str, Any]) -> list[list[float]]:
    inside, start = _exit(unit, outline)
    end = float(outline.ring.project(Point(spot["at"])))
    high = level + float(unit["height_m"])
    low = base_z + PAD_M + 0.15
    outside = outline.walk(start, end)
    path: list[XYZ] = [(x, y, high) for x, y in [*inside, *outside]]
    path += [(float(x), float(y), low) for x, y in (outside[-1], spot["at"], spot["centre"])]
    return _clean(path)


def _condensate_route(unit: Mapping[str, Any], outline: _Outline, level: float, base_z: float) -> list[list[float]]:
    inside, _at = _exit(unit, outline)
    z = level + float(unit["height_m"]) - 0.12
    path: list[XYZ] = [(*inside[0], z)]
    for a, b in pairwise(inside):
        z -= math.dist(a, b) * CONDENSATE_SLOPE
        path.append((*b, z))
    path.append((*inside[-1], base_z + 0.10))
    return _clean(path)


def site_obstacles(works: Mapping[str, Any] | None) -> list[Any]:
    """Bodies of the tanks, pump and chambers that an outdoor unit must keep clear of."""
    shapes = []
    for node in (works or {}).get("nodes") or []:
        side = max(float(node.get("side_m") or node.get("diameter_m") or 0.60), 0.30) / 2
        x, y = float(node["x_m"]), float(node["y_m"])
        shapes.append(box(x - side, y - side, x + side, y + side))
    return shapes


def split_ac_layout(
    geometry: Mapping[str, Any], indoor: Iterable[Any], ac_rooms: Iterable[Mapping[str, Any]],
    works: Mapping[str, Any] | None, *, run_id: str,
) -> dict[str, Any] | None:
    """Lay out the outdoor unit of every indoor unit that has a selected model and a level."""
    models = {str(r["room_id"]): r["reference_equipment"]["outdoor"] for r in ac_rooms if r.get("reference_equipment")}
    floors = {str(r["id"]): r["floor_id"] for r in geometry["rooms"]}
    units = [{"room_id": d.room_id, "floor_id": floors[d.room_id], "outdoor": models[d.room_id], "x_m": d.x_m,
              "y_m": d.y_m, "height_m": d.properties["mounting_height_m"]} for d in indoor
             if d.device_type == "air_conditioner" and d.room_id in models
             and d.properties.get("mounting_height_m") is not None]
    if not units:
        return None
    head = {"schema": SCHEMA, "run_id": run_id, "status": "PRELIMINARY", "installation_verified": False,
            "assumptions": ASSUMPTIONS, "holds": HOLDS, "sources": SOURCES}
    site = (geometry.get("ancillary_geometry") or {}).get("site_boundary_vertices") or []
    mirrored = (geometry.get("pilot_layout") or {}).get("mirror_x") is True
    try:
        rows = place_outdoor_units(geometry, units, site, occupied=site_obstacles(works), mirrored=mirrored)
    except LayoutInputMissing as error:
        return {**head, "units": [], "missing": str(error)}
    return {**head, "units": rows}
