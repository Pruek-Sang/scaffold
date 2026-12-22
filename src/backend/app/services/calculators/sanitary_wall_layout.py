"""Place wet-room fixtures against their wall, with room to use them.

The first placement rule put each symbol at a fixed fraction of the room. Toilets, basins and sinks then stood
away from every wall, and a toilet could face the shower. This rule backs them onto the +Y wall that both fixed
pilots use as their wet wall, and chooses positions that leave the clearances below. A new Run opts in through
`layout_rule` in its frozen spatial source. A Run without that key keeps the first rule and its coordinates.

The clearances are design targets, not Thai law: 381 mm beside a toilet and 533 mm in front come from IPC 405.3.1.
The 600 mm target in front is a comfort value. The 25 mm finish is a draft allowance until the site is measured.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import product
from typing import Any, NamedTuple

from shapely.geometry import Polygon, box

RULE: dict[str, Any] = {
    "rule_id": "residential-sanitary-wall-layout/1",
    "back_wall": "+y",
    "grid_mm": 25,
    "wall_finish_mm": 25,
    "wall_finish_status": "ASSUMED",
    "side_clear_mm": 381,
    "side_basis": "IPC 405.3.1",
    "front_clear_mm": 600,
    "front_code_minimum_mm": 533,
    "basin_edge_mm": 50,
    "door_gap_mm": 20,
    # Space beside the service wall for the soil stack and the vent riser of these pilots.
    "service_strip_mm": 250,
    "counter_depth_mm": 600,
    # Draft connection points. The toilet values come from its product drawing. The rest are drafting assumptions.
    "ports": {
        "status": "ASSUMED",
        "toilet_supply_side": "left_facing_wall",
        "basin_supply_offset_mm": 100,
        "sink_supply_offset_mm": 100,
        "shower_supply_offset_mm": 75,
        "wall_drop_from_finish_mm": 50,
    },
}
WALL_HUNG = ("water_closet", "lavatory")


def draft_ports(kind: str, centre_m: tuple[float, float], size: Mapping[str, Any], room_m: tuple[float, float, float, float],
                half_wall_m: float, rule: Mapping[str, Any] = RULE) -> dict[str, list[float]]:
    """Return world XY where the draft pipes meet one placed fixture. These are not coring coordinates.

    Cold water is on the right of a person facing the wall, so a hot line can take the left. The product is never
    mirrored with the house. Only the toilet inlet is on the left, as its drawing is read here.
    """
    x, y = centre_m
    x0, _, x1, y1 = room_m
    ports, finish = rule["ports"], float(rule["wall_finish_mm"]) / 1000
    face = y1 - half_wall_m - finish
    drop = face - float(ports["wall_drop_from_finish_mm"]) / 1000

    def points(drain: tuple[float, float], cold: tuple[float, float] | None) -> dict[str, list[float]]:
        named = {"drain": drain, **({"supply": cold} if cold else {})}
        return {key: [round(a, 4), round(b, 4)] for key, (a, b) in named.items()}

    if kind == "water_closet":
        product = size.get("connection_reference")
        if not product:
            return {}
        return points((x, face - float(product["soil_from_finished_wall_mm"]) / 1000),
                      (x - float(product["supply_lateral_mm"]) / 1000, face))
    if kind == "lavatory":
        return points((x, drop), (x + float(ports["basin_supply_offset_mm"]) / 1000, face))
    if kind == "kitchen_sink":
        return points((x, drop), (x + float(ports["sink_supply_offset_mm"]) / 1000, face))
    if kind == "shower":
        # The mixer stands on the nearer side wall. Facing -X, the right hand is +Y. Facing +X, it is -Y.
        offset = float(ports["shower_supply_offset_mm"]) / 1000
        west = x - x0 <= x1 - x
        return points((x, y), (x0 + half_wall_m + finish, y + offset) if west else (x1 - half_wall_m - finish, y - offset))
    return points((x, y), None)


def draft_body(size: Mapping[str, Any], centre_m: tuple[float, float]) -> list[float]:
    """Return the world rectangle of the product, or of its reservation when no product body is known."""
    x, y = centre_m
    width, depth = float(size["width_mm"]) / 1000, float(size["depth_mm"]) / 1000
    back = y + depth / 2
    product = size.get("product") or {}
    if product:
        width, rear = float(product["width_mm"]) / 1000, float(product["rear_mm"]) / 1000
        depth, back = float(product["depth_mm"]) / 1000, back - rear
    return [round(v, 4) for v in (x - width / 2, back - depth, x + width / 2, back)]


class Rect(NamedTuple):
    """An axis-aligned plan rectangle in room-local mm. U follows the template hand and V follows +Y."""

    u0: float
    v0: float
    u1: float
    v1: float

    def overlaps(self, other: Rect) -> bool:
        return min(self.u1, other.u1) - max(self.u0, other.u0) > 1e-6 and min(self.v1, other.v1) - max(self.v0, other.v0) > 1e-6


def _around(u: float, v: float, width: float, depth: float) -> Rect:
    return Rect(u - width / 2, v - depth / 2, u + width / 2, v + depth / 2)


def _ticks(low: float, high: float, step: float) -> list[float]:
    """Grid positions measured from the wall, with both ends."""
    if high < low - 1e-6:
        return []
    values = [low + i * step for i in range(int((high - low) / step + 1e-6) + 1)]
    return sorted({round(v, 1) for v in (*values, high)})


def _front(body: Rect, obstacles: Sequence[Rect], room: Rect) -> float:
    """Free floor in front of a body, measured over its own width."""
    faced = [o.v1 for o in obstacles if min(o.u1, body.u1) - max(o.u0, body.u0) > 1e-6 and o.v1 <= body.v0 + 1e-6]
    return body.v0 - max([room.v0, *faced])


def layout_room(
    sizes: Mapping[str, Mapping[str, Any]], width_mm: float, depth_mm: float, half_wall_mm: float,
    doors: Sequence[Polygon], anchors: Mapping[str, Sequence[float]], rule: Mapping[str, Any] = RULE,
) -> dict[str, Any] | None:
    """Return local centres and measured clearances, or None when the fixtures cannot stand in the room.

    `sizes` gives the drawn reservation of each kind and, where one is known, its product body. Door sweeps use
    the same local axes. The order of preference is fixed: clearances, the template order of basin and toilet,
    riser space, the door sweep over the open shower floor, then the distance to the template anchors.
    """
    finish = float(rule["wall_finish_mm"])
    room = Rect(half_wall_mm + finish, half_wall_mm + finish, width_mm - half_wall_mm - finish, depth_mm - half_wall_mm - finish)
    step, side, front = float(rule["grid_mm"]), float(rule["side_clear_mm"]), float(rule["front_clear_mm"])
    gap = float(rule["door_gap_mm"])

    def reserve(kind: str) -> tuple[float, float]:
        return float(sizes[kind]["width_mm"]), float(sizes[kind]["depth_mm"])

    def target(kind: str) -> tuple[float, float]:
        u, v = anchors[kind]
        return u * width_mm, v * depth_mm

    def swept(rect: Rect) -> float:
        shape = box(*rect)
        return max((door.intersection(shape).area for door in doors), default=0.0)

    if set(sizes) == {"kitchen_sink"}:
        w, d = reserve("kitchen_sink")
        v = room.v1 - float(rule["counter_depth_mm"]) / 2
        spots = [u for u in _ticks(room.u0 + w / 2, room.u1 - w / 2, step) if swept(_around(u, v, w, d)) <= 1e-6]
        if not spots or v - d / 2 < room.v0:
            return None
        u = min(spots, key=lambda s: (abs(s - target("kitchen_sink")[0]), s))
        return {"centres": {"kitchen_sink": (u, v)}, "check": {
            "counter_depth_mm": rule["counter_depth_mm"], "front_mm": round(v - float(rule["counter_depth_mm"]) / 2 - room.v0, 1)}}
    if set(sizes) != {*WALL_HUNG, "shower", "floor_drain"}:
        return None

    def standing(kind: str) -> list[tuple[float, float, Rect, Rect]]:
        """Positions on the finished wall face: centre, drawn reservation and physical body."""
        w, d = reserve(kind)
        real = sizes[kind].get("product") or {}
        bw, rear = float(real.get("width_mm", w)), float(real.get("rear_mm", 0.0))
        bd = float(real.get("depth_mm", d - rear))
        v = room.v1 - d / 2
        rows = []
        for u in _ticks(room.u0 + w / 2, room.u1 - w / 2, step):
            body = Rect(u - bw / 2, room.v1 - rear - bd, u + bw / 2, room.v1 - rear)
            if body.v0 >= room.v0 and all(door.distance(box(*body)) >= gap for door in doors):
                rows.append((u, v, _around(u, v, w, d), body))
        return rows

    sw, sd = reserve("shower")
    corners = [(u, v) for u in (room.u0 + sw / 2, room.u1 - sw / 2) for v in (room.v0 + sd / 2, room.v1 - sd / 2)]
    if sw > room.u1 - room.u0 + 1e-6 or sd > room.v1 - room.v0 + 1e-6:
        return None
    showers = [(u, v, zone, swept(zone)) for u, v in corners for zone in (_around(u, v, sw, sd),)]
    best: tuple[Any, ...] | None = None
    for toilet, basin, shower in product(standing("water_closet"), standing("lavatory"), showers):
        body, bowl, zone = toilet[3], basin[3], shower[2]
        if toilet[2].overlaps(basin[2]) or toilet[2].overlaps(zone) or basin[2].overlaps(zone):
            continue
        facts = {
            "toilet_side_mm": min(toilet[0] - room.u0, room.u1 - toilet[0]),
            "toilet_to_basin_mm": max(bowl.u0 - toilet[0], toilet[0] - bowl.u1),
            "toilet_front_mm": _front(body, (zone,), room),
            "basin_front_mm": _front(bowl, (zone,), room),
            "basin_edge_mm": min(bowl.u0 - room.u0, room.u1 - bowl.u1),
        }
        short = (max(0.0, side - facts["toilet_side_mm"]) + max(0.0, side - facts["toilet_to_basin_mm"])
                 + max(0.0, front - facts["toilet_front_mm"]) + max(0.0, front - facts["basin_front_mm"])
                 + max(0.0, float(rule["basin_edge_mm"]) - facts["basin_edge_mm"]))
        strip = max(0.0, float(rule["service_strip_mm"]) - min(body.u0, bowl.u0))
        # Keep the basin on the service side, as the template draws it, so both hands and both floors match.
        turned = (toilet[0] > basin[0]) != (target("water_closet")[0] > target("lavatory")[0])
        far = sum(abs(p[0] - target(kind)[0]) for kind, p in (("water_closet", toilet), ("lavatory", basin)))
        key = (round(short, 1), turned, round(strip, 1), round(shower[3]), round(far, 1), toilet[0], basin[0], shower[0], shower[1])
        if best is None or key < best[0]:
            best = key, toilet, basin, shower, facts
    if best is None:
        return None
    _, toilet, basin, shower, facts = best
    gw, gd = reserve("floor_drain")
    gu, gv = target("floor_drain")
    grate = min((
        (abs(u - gu) + abs(v - gv), u, v)
        for u in _ticks(room.u0 + gw / 2, room.u1 - gw / 2, step) for v in _ticks(room.v0 + gd / 2, room.v1 - gd / 2, step)
        if not any(_around(u, v, gw, gd).overlaps(o) for o in (toilet[2], basin[2], shower[2]))
    ), default=None)
    if grate is None:
        return None
    return {
        "centres": {"water_closet": toilet[:2], "lavatory": basin[:2], "shower": shower[:2], "floor_drain": grate[1:]},
        "check": {**{key: round(value, 1) for key, value in facts.items()},
                  "door_over_shower_m2": round(shower[3] / 1e6, 4),
                  "meets_targets": best[0][0] == 0},
    }
