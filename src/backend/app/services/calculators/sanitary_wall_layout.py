"""Place wet-room fixtures against their wall, with room to use them.

The first placement rule put each symbol at a fixed fraction of the room. Toilets, basins and sinks then stood
away from every wall, and a toilet could face the shower. This rule backs them onto the +Y wall that both fixed
pilots use as their wet wall, and chooses positions that leave the clearances below. A new Run opts in through
`layout_rule` in its frozen spatial source. A Run without that key keeps the first rule and its coordinates.

The clearances are design targets, not Thai law: 381 mm beside a toilet and 533 mm in front come from IPC 405.3.1.
The smallest shower side of 762 mm comes from IPC 417.4.
The 600 mm target in front is a comfort value. The 25 mm finish is a draft allowance until the site is measured.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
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
    "dry_entry_target_mm": 600,  # Preliminary target for an open shower.
    "front_code_minimum_mm": 533,
    "basin_edge_mm": 50,
    "door_gap_mm": 20,
    # A shower zone may shrink to this side so that a door does not swing over it.
    "shower_min_side_mm": 762,
    "shower_basis": "IPC 417.4",
    # Space beside the service wall for the soil stack and the vent riser of these pilots.
    "service_strip_mm": 250,
    "counter_depth_mm": 600,
    # Clear floor inside a kitchen door, as the plan furniture keeps it.
    "door_approach_mm": 650,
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
ASSUMED_TOILET_INLET_LATERAL_MM = 180.0
# Free distance from a pipe axis in the wet wall to the side of a column. It covers the pipe body and 10 mm.
COLUMN_KEEP_MM = {"supply": 25.0, "drain": 40.0}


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
        product = size.get("connection_reference") or size.get("product") or {}
        if "soil_from_finished_wall_mm" not in product:
            return {}
        # Without a published inlet the offset is an assumption, like the basin offsets above.
        lateral = float(product.get("supply_lateral_mm", ASSUMED_TOILET_INLET_LATERAL_MM))
        return points((x, face - float(product["soil_from_finished_wall_mm"]) / 1000), (x - lateral / 1000, face))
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


def beside_columns(kind: str, size: Mapping[str, Any], columns_m: Sequence[tuple[float, float, float, float]],
                   room_m: tuple[float, float, float, float], half_wall_m: float,
                   rule: Mapping[str, Any] = RULE) -> list[tuple[float, float]]:
    """World X ranges of a fixture centre that put one of its wall connections in front of a column.

    `columns_m` gives the plan bounds of each column. Only columns at the back wall of the room count. A mixer also
    needs the place of its hot connection, the mirror of the cold one.
    """
    if kind not in {*WALL_HUNG, "kitchen_sink"}:
        return []
    face = room_m[3] - half_wall_m - float(rule["wall_finish_mm"]) / 1000
    blocked = []
    ports = [(name, x, y) for name, (x, y) in draft_ports(kind, (0.0, 0.0), size, room_m, half_wall_m, rule).items()]
    if kind != "water_closet":
        ports += [(name, -x, y) for name, x, y in ports if name == "supply"]
    for name, x, y in ports:
        if kind == "water_closet" and name == "drain":
            continue  # The soil outlet stands on the floor in front of the wall.
        keep = COLUMN_KEEP_MM[name] / 1000
        blocked += [(x0 - keep - x, x1 + keep - x) for x0, y0, x1, y1 in columns_m
                    if y0 - keep < min(y, face) + 1e-6 and y1 > face and x1 > room_m[0] and x0 < room_m[2]]
    return blocked


def draft_body(kind: str, size: Mapping[str, Any], centre_m: tuple[float, float]) -> list[float]:
    """Return the world rectangle of the product, or of its reservation when no product body is known."""
    x, y = centre_m
    width, depth = float(size["width_mm"]) / 1000, float(size["depth_mm"]) / 1000
    back = y + depth / 2
    product = size.get("product") or {}
    if product and kind == "floor_drain":
        width, depth = float(product["width_mm"]) / 1000, float(product["depth_mm"]) / 1000
        back = y + depth / 2  # A drain stays on the centre of its reservation.
    elif product:
        width, rear = float(product["width_mm"]) / 1000, float(product["rear_mm"]) / 1000
        depth, back = float(product["depth_mm"]) / 1000, back - rear
    return [round(v, 4) for v in (x - width / 2, back - depth, x + width / 2, back)]


def kitchen_counters(room_m: Sequence[float], sink_m: Sequence[float], zones: Sequence[Polygon],
                     rule: Mapping[str, Any] = RULE) -> dict[str, Any]:
    """Return the counter behind the sink, a return counter and the hob centre, all clear of the door zones."""
    x0, y0, x1, y1 = room_m
    depth, hob_reach = float(rule["counter_depth_mm"]) / 1000, 0.21
    front = y1 - depth

    def back(low: float, high: float) -> Polygon:
        return box(low, front, high, y1)

    def shorten(low: float, high: float, keep: float, axis: int, shape: Callable[[float, float], Polygon]) -> tuple[float, float]:
        """Cut a counter to the part around `keep` that no zone crosses."""
        for zone in zones:
            cut = zone.intersection(shape(low, high))
            if cut.is_empty or cut.area < 1e-6:
                continue
            start, end = cut.bounds[axis], cut.bounds[axis + 2]
            if end <= keep:
                low = max(low, end)
            elif start >= keep:
                high = min(high, start)
            else:
                return keep, keep
        return low, high

    left, right = shorten(x0, x1, (sink_m[0] + sink_m[2]) / 2, 0, back)
    left, right = min(left, sink_m[0]), max(right, sink_m[2])
    # The return counter takes the side wall farther from the sink.
    a, b = (x0, x0 + depth) if sink_m[0] - x0 > x1 - sink_m[2] else (x1 - depth, x1)
    side = hob = None
    # A corner column may trim the back while the return remains clear.
    # Keep the return only if the joint still spans the full width of the hob.
    hob_x = (a + b) / 2
    if left <= hob_x - hob_reach + 1e-9 and right >= hob_x + hob_reach - 1e-9:
        low, high = shorten(y0, front, front, 1, lambda p, q: box(a, p, b, q))
        if high - low >= 0.6:
            side = [a, low, b, high]
            hob = [hob_x, high - 0.3]
    if hob is None:
        span = max((left, sink_m[0]), (sink_m[2], right), key=lambda s: s[1] - s[0])
        if span[1] - span[0] >= 2 * hob_reach + 0.2:
            hob = [(span[0] + span[1]) / 2, front + depth / 2]

    def clean(values: Sequence[float] | None) -> list[float] | None:
        return [round(v, 4) for v in values] if values else None

    return {"back": clean([left, front, right, y1]), "side": clean(side), "hob": clean(hob)}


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
    blocked: Mapping[str, Sequence[tuple[float, float]]] | None = None,
) -> dict[str, Any] | None:
    """Return local centres and measured clearances, or None when the fixtures cannot stand in the room.

    `sizes` gives the drawn reservation of each kind and, where one is known, its product body. Door sweeps use
    the same local axes. For a kitchen they also hold the clear floor at each door. `blocked` gives the centre positions whose
    pipes would meet a column. The order of preference is fixed: clearances, the template order of basin and toilet, no pipe at a column,
    riser space, no door sweep over the shower floor, a full shower, then the distance to the template anchors.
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

    def at_column(kind: str, u: float) -> bool:
        return any(low + 1e-6 < u < high - 1e-6 for low, high in (blocked or {}).get(kind, ()))

    def swept(rect: Rect) -> float:
        shape = box(*rect)
        return max((door.intersection(shape).area for door in doors), default=0.0)

    if set(sizes) == {"kitchen_sink"}:
        w, d = reserve("kitchen_sink")
        v = room.v1 - float(rule["counter_depth_mm"]) / 2
        spots = [u for u in _ticks(room.u0 + w / 2, room.u1 - w / 2, step)
                 if swept(_around(u, v, w, float(rule["counter_depth_mm"]))) <= 1e-3]
        if not spots or v - d / 2 < room.v0:
            return None
        u = min(spots, key=lambda s: (at_column("kitchen_sink", s), abs(s - target("kitchen_sink")[0]), s))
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
    if sw > room.u1 - room.u0 + 1e-6 or sd > room.v1 - room.v0 + 1e-6:
        return None
    least = float(rule["shower_min_side_mm"])

    def corner(right: bool, back: bool, w: float, d: float) -> Rect:
        return Rect(room.u1 - w if right else room.u0, room.v1 - d if back else room.v0,
                    room.u1 if right else room.u0 + w, room.v1 if back else room.v0 + d)

    showers = []
    for right, back in product((False, True), repeat=2):
        zone = corner(right, back, sw, sd)
        if swept(zone) > 1e-6:
            # Keep the most floor that the door leaves free, but not less than the smallest shower.
            shorter = [corner(right, back, sw, d) for d in _ticks(least, sd, 1.0)]
            narrower = [corner(right, back, w, sd) for w in _ticks(least, sw, 1.0)]
            clear = [z for z in (*shorter, *narrower) if swept(z) <= 1e-3]
            zone = max(clear, key=lambda z: (z.u1 - z.u0) * (z.v1 - z.v0), default=zone)
        showers.append(((zone.u0 + zone.u1) / 2, (zone.v0 + zone.v1) / 2, zone, swept(zone)))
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
        floor = (zone.u1 - zone.u0) * (zone.v1 - zone.v0)
        columns = at_column("water_closet", toilet[0]) + at_column("lavatory", basin[0])
        key = (round(short, 1), turned, columns, round(strip, 1), round(shower[3]), -round(floor), round(far, 1),
               toilet[0], basin[0], shower[0], shower[1])
        if best is None or key < best[0]:
            best = key, toilet, basin, shower, facts
    if best is None:
        return None
    _, toilet, basin, shower, facts = best
    gw, gd = reserve("floor_drain")
    gu, gv = target("floor_drain")
    grate = min((
        (round(swept(_around(u, v, gw, gd))), abs(u - gu) + abs(v - gv), u, v)
        for u in _ticks(room.u0 + gw / 2, room.u1 - gw / 2, step) for v in _ticks(room.v0 + gd / 2, room.v1 - gd / 2, step)
        if not any(_around(u, v, gw, gd).overlaps(o) for o in (toilet[2], basin[2], shower[2]))
    ), default=None)
    if grate is None:
        return None
    return {
        "centres": {"water_closet": toilet[:2], "lavatory": basin[:2], "shower": shower[:2], "floor_drain": grate[2:]},
        "sizes": {"shower": (round(shower[2].u1 - shower[2].u0, 1), round(shower[2].v1 - shower[2].v0, 1))},
        "check": {**{key: round(value, 1) for key, value in facts.items()},
                  "door_over_shower_m2": round(shower[3] / 1e6, 4),
                  "meets_targets": best[0][0] == 0},
    }
