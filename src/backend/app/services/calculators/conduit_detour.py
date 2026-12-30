"""Move a drafted conduit clear of beams, columns, water pipes, stairs and the vehicle lane.

A clear path is returned unchanged. Otherwise the path dips under a beam or steps beside a pipe and then
goes back to its run level. It stays over the finished ceiling of each room wherever that can be done, so a
lowered strip hides only what runs over that strip. It goes around a room under the open sky in the same way, and
enters it only for a device there. No hole through a beam is ever assumed. When no clear way exists the drafted
path stays, so the clearance review still reports it.
"""
from __future__ import annotations

import heapq
import math
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from itertools import pairwise
from typing import Any

SCHEMA = "scaffold.branch_obstacles/4"
THIRD_SCHEMA = "scaffold.branch_obstacles/3"  # Earlier Runs passed through the beams under the roof.
SECOND_SCHEMA = "scaffold.branch_obstacles/2"  # Earlier Runs crossed a terrace in the open air.
FIRST_SCHEMA = "scaffold.branch_obstacles/1"  # The first Runs were routed without the ceilings too.
COVERS: dict[str, set[str]] = {
    SCHEMA: {"ceilings", "open_air"}, THIRD_SCHEMA: {"ceilings", "open_air"}, SECOND_SCHEMA: {"ceilings"}, FIRST_SCHEMA: set()}
SKY_MM = 10_000.0  # Nothing stands over an open room, so its box reaches above every run level.
Point = tuple[int, int, int]
Box = tuple[int, int, int, int, int, int]  # Low corner, then high corner, in ticks of 0.1 mm.
Area = tuple[int, int, int, int]
TICKS_PER_MM = 10

# The conduit product is not selected. This envelope covers every nominal size up to 25 mm, so a later
# change of wire or conduit size does not move the route.
ENVELOPE_MM = 32.0
GAP_MM = 8.0
RADIUS = round(ENVELOPE_MM / 2 * TICKS_PER_MM)
KEEP_OFF = RADIUS + round(GAP_MM * TICKS_PER_MM)
# A level piece off the run height, or beside the drafted plan line, is only worth it to pass an obstacle.
# It costs more the lower it lies, so a step stays in the ceiling lining and not at the device.
LOW_COST, ASIDE_COST = 20, 4
BEND_COST = 3000  # The same as 0.3 m of conduit.
# A level piece inside a room below its ceiling. Not forbidden, because a pipe over a device may leave no other
# way, but dearer than any detour that stays covered. A drop to a device passes the room anyway.
SHOWN_COST = 1000
MAX_ROUNDS = 24
LANDING_BODY_M, TREAD_BODY_M = 0.15, 0.35  # Reserved under each walking surface of a stair.


def _hits(a: Point, b: Point, box: Box) -> bool:
    """True when an axis-parallel leg passes through the open interior of the box."""
    return all(min(a[i], b[i]) < box[i + 3] and max(a[i], b[i]) > box[i] for i in range(3))


def drafted(a: Point, b: Point, run: int) -> tuple[Point, ...]:
    """Up to the run, along X, along Y and down, without repeated points."""
    stops = [a, (a[0], a[1], run), (b[0], a[1], run), (b[0], b[1], run), b]
    return tuple(p for i, p in enumerate(stops) if i == 0 or p != stops[i - 1])


def shown(p: Sequence[int], q: Sequence[int], box: Box) -> bool:
    """True when a level leg runs in the open room of the box, below the board of its ceiling."""
    return p[2] == q[2] and _hits((p[0], p[1], p[2]), (q[0], q[1], q[2]), box)


def _search(a: Point, b: Point, run: int, boxes: Sequence[Box], area: Area | None,
            rooms: Sequence[Box] = ()) -> tuple[Point, ...] | None:
    """The cheapest path on the lines of the ends and of the bodies that were met so far."""
    # Never above the run or below both ends, and never outside the house unless an end stands there.
    low = [min(a[0], b[0]), min(a[1], b[1]), min(a[2], b[2], run)]
    high = [max(a[0], b[0]), max(a[1], b[1]), max(a[2], b[2], run)]
    for i in range(2):
        low[i] = min(low[i], area[i]) if area else -10**12
        high[i] = max(high[i], area[i + 2]) if area else 10**12
    lines = [sorted({a[i], b[i], *((run,) if i == 2 else ()),
                     *(v for box in (*boxes, *rooms) for v in (box[i], box[i + 3]) if low[i] <= v <= high[i])}) for i in range(3)]

    # Mark the legs inside each body once, as one run of bytes along Z for every X and Y.
    deep, wide = len(lines[2]), len(lines[1])
    shut = [bytearray(deep * wide * len(lines[0])) for _ in range(3)]
    bare = [bytearray(deep * wide * len(lines[0])) for _ in range(3)] if rooms else []
    for box, marks in (*((box, shut) for box in boxes), *((box, bare) for box in rooms)):
        inner = [(bisect_right(lines[i], box[i]), bisect_left(lines[i], box[i + 3])) for i in range(3)]
        for k in range(3):
            # A leg starts on the line before the body too, because its far end is already inside.
            first, stop = zip(*((max(lo - 1, 0), hi) if i == k else (lo, hi) for i, (lo, hi) in enumerate(inner)), strict=True)
            if first[2] < stop[2]:
                ink = b"\1" * (stop[2] - first[2])
                for x in range(first[0], stop[0]):
                    for y in range(first[1], stop[1]):
                        at = (x * wide + y) * deep
                        marks[k][at + first[2]:at + stop[2]] = ink

    def spot(node: Sequence[int]) -> Point:
        return lines[0][node[0]], lines[1][node[1]], lines[2][node[2]]

    def ahead(p: Point, axis: int) -> int:
        """The least cost from here: the open distance, the climb to the run and the bends still needed."""
        level, rise = abs(p[0] - b[0]) + abs(p[1] - b[1]), abs(p[2] - b[2])
        if level:
            rise = min(rise + level * (LOW_COST - 1), abs(p[2] - run) + abs(b[2] - run))
        turns = [i for i in range(3) if p[i] != b[i]]
        return level + rise + BEND_COST * (len(turns) - (axis in turns))

    start, goal = (tuple(lines[i].index(p[i]) for i in range(3)) for p in (a, b))
    queue: list[tuple[int, int, int, int, Any, int]] = [(0, 0, 0, 0, start, -1)]
    best: dict[Any, tuple[int, int]] = {(start, -1): (0, 0)}
    came: dict[Any, Any] = {}
    order = 0
    while queue:
        _, drift, cost, _, node, axis = heapq.heappop(queue)
        state = (node, axis)
        if best[state] != (cost, drift):
            continue
        if node == goal:
            path = [spot(node)]
            while state in came:
                last, state = state[1], came[state]
                if state[1] != last:
                    path.append(spot(state[0]))
            return tuple(reversed(path))
        here = spot(node)
        for k in range(3):
            for step in (-1, 1):
                at = node[k] + step
                if not 0 <= at < len(lines[k]):
                    continue
                after = (*node[:k], at, *node[k + 1:])
                there = spot(after)
                x, y, z = node if step > 0 else after
                spot_index = (x * wide + y) * deep + z
                if shut[k][spot_index]:
                    continue
                size = abs(there[k] - here[k])
                rate = (1 if k == 2 else LOW_COST + abs(here[2] - run) // 1000 if here[2] != run
                        else 1 if here[1 - k] == (a[1] if k == 0 else b[0]) else ASIDE_COST)
                if k < 2 and rooms and bare[k][spot_index]:
                    rate += SHOWN_COST
                # Among equal ways the X leg next to the source comes first, as in the drafted layout.
                new = (cost + size * rate + (BEND_COST if axis not in (-1, k) else 0),
                       drift + (size * abs(here[1] - a[1]) if k == 0 else 0))
                key = (after, k)
                if key not in best or new < best[key]:
                    best[key] = new
                    came[key] = state
                    order += 1
                    heapq.heappush(queue, (new[0] + ahead(there, k), new[1], new[0], order, *key))
    return None


@lru_cache(maxsize=4096)
def clear_path(a: Point, b: Point, run: int, bodies: tuple[Box, ...], area: Area | None = None,
               rooms: tuple[Box, ...] = ()) -> tuple[Point, ...]:
    """The drafted path, or a short one that keeps the envelope and gap away from every body.

    Each box of `rooms` is the open room up to the top of its ceiling board, where a conduit would be seen.
    """
    path = base = drafted(a, b, run)
    boxes: list[Box] = []
    for body in bodies:
        # An end that already stands close to a body keeps the largest distance that still leaves it free.
        for need in (KEEP_OFF, RADIUS, 0):
            box = (body[0] - need, body[1] - need, body[2] - need, body[3] + need, body[4] + need, body[5] + need)
            if not any(_hits(p, p, box) for p in (a, b)):
                boxes.append(box)
                break
    known: list[Box] = []
    seen: list[Box] = []
    covered = None
    for _ in range(MAX_ROUNDS):
        legs = list(pairwise(path))
        new = [box for box in boxes if box not in known and any(_hits(p, q, box) for p, q in legs)]
        bare = [box for box in rooms if box not in seen and any(shown(p, q, box) for p, q in legs)]
        if not new:
            covered = path  # Clear of every body. What is left can only be better hidden.
            if not bare:
                return path
        known += new
        seen += bare
        found = _search(a, b, run, known, area, seen)
        if found is None:
            break
        path = found
    return covered or base


def bodies_crossed(path: Sequence[Sequence[float]], frozen: Mapping[str, Any] | None) -> list[dict[str, str]]:
    """The recorded bodies that a path in metres still passes through, for a drawing to report."""
    legs = [(tuple(map(_ticks, p)), tuple(map(_ticks, q))) for p, q in pairwise(path)]
    return [{"kind": row["kind"], "id": row["id"]} for row in (frozen or {}).get("rows") or []
            if any(_hits((a[0], a[1], a[2]), (b[0], b[1], b[2]), tuple(row["box"])) for a, b in legs)]


def _ticks(metres: float) -> int:
    return round(float(metres) * 1000 * TICKS_PER_MM)


def _row(kind: str, key: Any, low: Sequence[float], high: Sequence[float]) -> dict[str, Any]:
    return {"kind": kind, "id": str(key), "box": [*map(_ticks, low), *map(_ticks, high)]}


def structure_rows(geometry: Mapping[str, Any], roof: bool = True) -> list[dict[str, Any]]:
    """Boxes around every beam and column, and the height kept free over stairs and the vehicle lane.

    `roof` adds the ring beams and steel tie beams under the roof. The records before SCHEMA do not hold them.
    """
    from app.services.calculators.clearance_geometry import VEHICLE_CLEAR_MM, hip_vehicle_route
    from app.services.calculators.roof_beam_boxes import roof_beam_bodies

    ancillary = geometry.get("ancillary_geometry") or {}
    rows = []
    for kind, beam in (*(("beam", b) for b in ancillary.get("beams_v2") or []),
                       *(("roof_beam", b) for b in (roof_beam_bodies(geometry) if roof else []))):
        ends = [(float(beam[f"{k}_x_m"]), float(beam[f"{k}_y_m"])) for k in ("start", "end")]
        (x0, y0), (x1, y1) = ends
        length = math.hypot(x1 - x0, y1 - y0)
        half, top = float(beam["width_m"]) / 2, float(beam["top_z_m"])
        across = (half * abs(y1 - y0) / length, half * abs(x1 - x0) / length)
        rows.append(_row(kind, beam["id"],
                         (min(x0, x1) - across[0], min(y0, y1) - across[1], top - float(beam["depth_m"])),
                         (max(x0, x1) + across[0], max(y0, y1) + across[1], top)))
    sizes = ("x_m", "y_m", "z_bottom_m", "height_m", "section_width_m", "section_depth_m")
    for column in ancillary.get("columns_v2") or []:
        if any(column.get(k) is None for k in sizes):
            continue  # An earlier column source without levels cannot be a body.
        x, y, bottom = (float(column[k]) for k in ("x_m", "y_m", "z_bottom_m"))
        w, d = float(column["section_width_m"]) / 2, float(column["section_depth_m"]) / 2
        rows.append(_row("column", column["id"], (x - w, y - d, bottom),
                         (x + w, y + d, bottom + float(column["height_m"]))))
    for shaft in ancillary.get("stair_shafts") or []:
        stair = (shaft.get("properties") or {}).get("stair_geometry")
        if not stair:
            continue
        head = float(stair["headroom"]["minimum_mm"]) / 1000
        walks = [(row, LANDING_BODY_M) for row in stair["landings"]]
        walks += [(tread, TREAD_BODY_M) for flight in stair["flights"] for tread in flight["treads"]]
        for walk, body in walks:
            xs, ys, zs = ([p[i] / 1000 for p in walk["vertices_mm"]] for i in range(3))
            rows.append(_row("stair", f"{shaft['id']}:{walk['id']}", (min(xs), min(ys), min(zs) - body),
                             (max(xs), max(ys), max(zs) + head)))
    lane = hip_vehicle_route(geometry) if geometry.get("rooms") and geometry.get("openings") else None
    if lane:
        level = next(float(f["level_z_m"]) for f in geometry["floors"] if f["id"] == lane["floor_id"])
        for part in lane["segments"]:
            xs, ys = ([p[i] / 1000 for p in part["polygon_mm"]] for i in (0, 1))
            rows.append(_row("vehicle_lane", part["id"], (min(xs), min(ys), level),
                             (max(xs), max(ys), level + VEHICLE_CLEAR_MM / 1000)))
    return rows


def pipe_rows(pipes: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One box for each straight leg of a measured pipe, at its outside size."""
    rows = []
    for pipe in pipes:
        radius = float(pipe["outside_mm"]) / 2000
        for a, b in pairwise(pipe["points"]):
            rows.append(_row("pipe", pipe["id"], [min(p, q) - radius for p, q in zip(a, b, strict=True)],
                             [max(p, q) + radius for p, q in zip(a, b, strict=True)]))
    return rows


def conduit_rows(circuits: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One box for each straight leg of the power conduits, at the envelope that covers every conduit size."""
    rows = []
    for circuit in circuits:
        route = circuit.get("branch_route")
        if not route:
            continue
        if route["ticks_per_m"] != 1000 * TICKS_PER_MM:
            raise ValueError(f"Unknown unit of the conduit route {circuit['circuit_id']}")
        rows += [{"kind": "conduit", "id": str(circuit["circuit_id"]),
                  "box": [*(v - RADIUS for v in leg["from"]), *(v + RADIUS for v in leg["to"])]}
                 for leg in route["segments"]]
    return rows


def house_area(geometry: Mapping[str, Any]) -> list[int] | None:
    """The plan extent of the rooms. A detour never leaves it."""
    corners = [(float(v["x_m"]), float(v["y_m"])) for v in geometry.get("boundaries") or []]
    if not corners:
        return None
    xs, ys = zip(*corners, strict=True)
    return [_ticks(v) for v in (min(xs), min(ys), max(xs), max(ys))]


def _rectangles(shape: Any) -> list[Area]:
    """A plan shape with square corners, in millimetres, as rectangles in ticks."""
    from shapely.geometry import box

    rings = [ring for part in getattr(shape, "geoms", [shape]) for ring in (part.exterior, *part.interiors)]
    xs, ys = (sorted({round(p[i] * TICKS_PER_MM) for ring in rings for p in ring.coords}) for i in (0, 1))
    found: list[Area] = []
    for y0, y1 in pairwise(ys):
        start = None
        for x0, x1 in pairwise(xs):
            middle = box(x0 / TICKS_PER_MM, y0 / TICKS_PER_MM, x1 / TICKS_PER_MM, y1 / TICKS_PER_MM).centroid
            inside = shape.contains(middle)
            if inside and start is None:
                start = x0
            if start is not None and (not inside or x1 == xs[-1]):
                found.append((start, y0, x1 if inside else x0, y1))
                start = None
    return found


def open_air_rows(geometry: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The space over every room under the open sky, with the walls around it."""
    from app.services.calculators.terrace_deck import open_to_sky, wall_line

    rows = []
    for room in open_to_sky(dict(geometry)):
        around = [500 * float(w.get("thickness_m") or 0) for w in geometry.get("walls") or []
                  if str(w.get("floor_id")) == room["floor_id"]
                  and wall_line(w).intersection(room["room"].boundary.buffer(1)).length > 100]
        # A conduit beside the terrace stays inside the house, not in the wall between them.
        shape = room["room"].buffer(max(around, default=0.0) + KEEP_OFF / TICKS_PER_MM, join_style="mitre")
        low, high = (round(v * TICKS_PER_MM) for v in (room["level_mm"], room["level_mm"] + SKY_MM))
        rows += [{"id": f"{room['room_id']}:{n}", "room_id": room["room_id"], "box": [x0, y0, low, x1, y1, high]}
                 for n, (x0, y0, x1, y1) in enumerate(_rectangles(shape), start=1)]
    return rows


def ceiling_rows(geometry: Mapping[str, Any], finishes: Iterable[Mapping[str, Any]],
                 parameters: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The open room under every ceiling level, from the floor to the top of the board.

    A room comes in rectangles because the router works along X and Y. A ceiling without a board thickness or
    with a slanted edge has no row, and `rooms_without_ceiling_rows` names it.
    """
    from shapely.geometry import Polygon

    from app.services.calculators.clearance_geometry import ceiling_room_geometry

    boards = {row.get("finish_id"): (row.get("catalog_source") or {}).get("board_thickness_mm") for row in parameters}
    rows = []
    for finish in finishes:
        board = boards.get(finish.get("finish_id"))
        if not isinstance(board, (int, float)) or isinstance(board, bool) or board <= 0:
            continue
        room = ceiling_room_geometry(geometry, finish)
        found = []
        for region in room["regions"]:
            shape = Polygon(region["polygon_mm"], region["holes_mm"])
            rings = [shape.exterior, *shape.interiors]
            if any(min(abs(p[0] - q[0]), abs(p[1] - q[1])) > 0.05 for ring in rings for p, q in pairwise(ring.coords)):
                break
            low, high = (round(v * TICKS_PER_MM) for v in (region["floor_z_mm"], region["ceiling_z_mm"] + board))
            found += [{"id": region["id"], "room_id": room["room_id"], "beam_id": region["beam_id"],
                       "board_mm": board, "box": [x0, y0, low, x1, y1, high]} for x0, y0, x1, y1 in _rectangles(shape)]
        else:
            rows += found
    return rows


def freeze_obstacles(geometry: Mapping[str, Any], pipes: Iterable[Mapping[str, Any]],
                     finishes: Sequence[Mapping[str, Any]] = (),
                     parameters: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """What the conduits of one Run were routed around, kept with the routes for replay.

    The ceilings must be the final ones, after the beams of the frame lowered their strips.
    """
    ceilings = ceiling_rows(geometry, finishes, parameters)
    held = {row["room_id"] for row in ceilings}
    return {"schema": SCHEMA, "ticks_per_mm": TICKS_PER_MM, "envelope_mm": ENVELOPE_MM, "gap_mm": GAP_MM,
            "area": house_area(geometry), "rows": [*structure_rows(geometry), *pipe_rows(pipes)], "ceilings": ceilings,
            "open_air": open_air_rows(geometry),
            "rooms_without_ceiling_rows": sorted({str(f.get("room_id")) for f in finishes} - held)}


def read_rooms(frozen: Mapping[str, Any] | None) -> tuple[Box, ...]:
    """Where a conduit axis would be seen: the open rooms, with half the envelope and the board of a step."""
    boxes: list[Box] = []
    for row in (frozen or {}).get("ceilings") or []:
        x0, y0, z0, x1, y1, z1 = row["box"]
        if any(type(v) is not int for v in row["box"]) or not (x0 < x1 and y0 < y1 and z0 < z1):
            raise ValueError(f"Invalid ceiling of the conduit record {row['id']}")
        side = RADIUS + round(row["board_mm"] * TICKS_PER_MM)
        boxes.append((x0 - side, y0 - side, z0, x1 + side, y1 + side, z1 + RADIUS))
    return tuple(boxes)


def read_open_air(frozen: Mapping[str, Any] | None) -> tuple[Box, ...]:
    """The boxes over the rooms under the open sky. They already hold the walls and the envelope."""
    boxes: list[Box] = []
    for row in (frozen or {}).get("open_air") or []:
        x0, y0, z0, x1, y1, z1 = row["box"]
        if any(type(v) is not int for v in row["box"]) or not (x0 < x1 and y0 < y1 and z0 < z1):
            raise ValueError(f"Invalid open room of the conduit record {row['id']}")
        boxes.append((x0, y0, z0, x1, y1, z1))
    return tuple(boxes)


def read_obstacles(frozen: Mapping[str, Any] | None) -> tuple[tuple[Box, ...], Area | None]:
    """The boxes for the router. A Run without the record keeps its drafted layout."""
    if frozen is None:
        return (), None
    if (COVERS.get(str(frozen.get("schema"))) != {"ceilings", "open_air"} & frozen.keys()
            or frozen["ticks_per_mm"] != TICKS_PER_MM
            or frozen["envelope_mm"] != ENVELOPE_MM or frozen["gap_mm"] != GAP_MM):
        raise ValueError("Unknown conduit obstacle record")
    boxes: list[Box] = []
    for row in frozen["rows"]:
        x0, y0, z0, x1, y1, z1 = row["box"]
        if any(type(v) is not int for v in row["box"]) or not (x0 < x1 and y0 < y1 and z0 < z1):
            raise ValueError(f"Invalid conduit obstacle {row['id']}")
        boxes.append((x0, y0, z0, x1, y1, z1))
    area = frozen["area"]
    return tuple(boxes), (area[0], area[1], area[2], area[3]) if area else None
