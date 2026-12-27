"""Hot-water study of a new Run: draft pipe routes and a comparison of heater arrangements.

The study runs only when the Brief asks for it. It does not change the cold pipes, the BOQ, the panel or the
pump of the Run. It selects no heater, breaker or cable. Each arrangement lists the numbers that the makers have
not published, so a result without them is not a pass.

Arrangements:
- point_of_use: an open-outlet shower heater. It needs no hot pipe and cannot feed a mixer tap.
- multipoint: one closed-outlet heater in each wet room, with short hot pipes in that room.
- central: one storage tank in the utility room, with a hot main to every basin, shower and sink.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Mapping, Sequence
from dataclasses import replace
from itertools import pairwise
from typing import Any, cast

from shapely import unary_union
from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.equipment_selection import (
    SHOWER_LEVEL_M, SHOWER_PRESSURE_KPA, SHOWER_PRESSURE_SOURCE, SHOWER_REFERENCE,
)
from app.services.calculators.sanitary import hazen_williamns_head_loss
from app.services.generators.sanitary_route_model import SanitaryRouteModel, SanitarySegment
from app.services.sanitary_fixture_bodies import body_boxes
from app.services.sanitary_route_design import (
    CLEARANCE_M, NoRoute, _Pipe, _Router, _standing_bodies, _wall_points, hot_points,
)

SCHEMA = "scaffold.hot_water_study/1"
ARRANGEMENTS = ("point_of_use", "multipoint", "central")
HOT_KINDS = ("shower", "lavatory", "kitchen_sink")
WATER_J_PER_L_K = 4186.0
BORE_MM = {20: 13.2, 32: 21.2}  # PPR PN20 SDR6 wall 3.4 and 5.4 mm.
HEIGHT_STEPS_M = (0.0, 0.1, -0.1, 0.2, -0.2)
GRID_M, BEND_COST_M = 0.1, 0.25
LANES = 6  # Levels tried for a main beside the cold main.
PIPE_BASIS = "PPR PN20 SDR6, DN20 branches and DN32 central main"
ASSUMED: dict[str, float] = {
    "inlet_c": 25.0, "shower_c": 40.0, "tank_c": 60.0, "shower_l_per_person": 60.0, "voltage_ln": 230.0,
    "hazen_williams_c": 140.0, "local_loss_share": 0.30, "heater_level_m": 1.90, "tank_outlet_level_m": 1.60,
    "existing_shower_heater_w": 3500.0,
}


def flow_lpm(power_w: float, rise_k: float) -> float:
    """Most water that a heater can warm by `rise_k`, with no heat loss: Q = P / (c · ΔT)."""
    return power_w * 60 / (WATER_J_PER_L_K * rise_k)


def _segment(key: str, dn: int, floor: int, owner: str | None, label: str) -> SanitarySegment:
    return SanitarySegment(key, "supply_hot", label, [], dn, None, "to fixture", "PPR", owner, "derived_preliminary",
                           floor_number=floor, source_ref={"calculation": SCHEMA})


def _loaded_router(model: SanitaryRouteModel, scene: dict[str, Any], panel: dict[str, Any] | None) -> _Router:
    """The structure and every designed pipe of the Run are obstacles for the hot pipes."""
    router = _Router(scene, panel)
    router.standing = _standing_bodies(model)
    for segment in model.segments:
        if not segment.elevations_m or any(z is None for z in segment.elevations_m):
            raise NoRoute("The cold and drain pipes have no designed levels")
        points = [(x, y, float(z)) for (x, y), z in zip(segment.points, segment.elevations_m, strict=True) if z is not None]
        router.pipes.append(_Pipe(segment, segment.system_class, points, router.radius(segment)))
    return router


def _lanes(router: _Router, scene: dict[str, Any], floor: Mapping[str, Any]) -> list[float]:
    """Levels for a hot main on one floor: near the cold main, clear of the door heads."""
    level = float(floor["elevation_m"])
    heads = [o["z_bottom_m"] + o["height_m"] for o in scene["openings"]
             if o["floor_id"] == floor["id"] and o["opening_type"] == "door"]
    cold = [p for p in router.pipes if p.segment.segment_id.startswith("SUPPLY-MAIN")
            and level < p.points[0][2] <= level + float(floor["storey_height_m"]) + 1.0]
    if not cold or not heads:
        raise NoRoute(f"Floor {floor['floor_number']} has no cold main or door level")
    near = cold[0].points[0][2]
    lowest = max(heads) + CLEARANCE_M + 0.016
    return [z for z in (round(near + step * 0.05, 4) for step in sorted(range(-12, 13), key=lambda s: (abs(s), s)))
            if z >= lowest][:LANES]


def _boxes(layout: Mapping[str, Any], floors: Mapping[int, Mapping[str, Any]]) -> list[tuple[list[float], list[float]]]:
    """Low and high corner of every toilet, basin and sink body. A hot pipe must pass beside or below them."""
    result = []
    for row in layout["fixtures"]:
        if row["kind"] in ("water_closet", "lavatory", "kitchen_sink"):
            base = float(floors[row["floor_number"]]["elevation_m"])
            for _, (x0, y0, x1, y1), low, high in body_boxes(row):
                result.append(([x0, y0, base + low / 1000], [x1, y1, base + high / 1000]))
    return result


class _Grid:
    """Orthogonal search for one hot network on one floor.

    Lines lie 100 mm apart, with extra lines through each outlet and source, so the ends are exact. Above the doors
    a pipe may cross a room. Below that level it stays within 120 mm of a wall face. Every edge uses the same
    clearance check as the cold pipes.
    """

    def __init__(self, router: _Router, group: str, floor: Mapping[str, Any], rooms: Sequence[Mapping[str, Any]],
                 points: Sequence[tuple[float, float, float]], lanes: Sequence[float],
                 boxes: Sequence[tuple[list[float], list[float]]]) -> None:
        self.router, self.group = router, group
        self.others = [p for p in router.pipes if p.group != group]
        xs = [x for r in rooms for x, _ in r["polygon_m"]]
        ys = [y for r in rooms for _, y in r["polygon_m"]]

        def lines(low: float, high: float, exact: set[float]) -> list[float]:
            # Drop a grid line that would leave a sliver beside an exact one.
            grid = {round(low + 0.1 + k * GRID_M, 4) for k in range(int((high - low - 0.2) / GRID_M) + 1)}
            return sorted({v for v in grid if all(abs(v - e) >= 0.045 for e in exact)} | exact)

        self.x = lines(min(xs), max(xs), {round(p[0], 4) for p in points})
        self.y = lines(min(ys), max(ys), {round(p[1], 4) for p in points})
        self.z = sorted({round(p[2] + step, 4) for p in points for step in HEIGHT_STEPS_M} | set(lanes))
        self.free_above = min(lanes)
        self.walls = [(LineString([w["start_m"][:2], w["end_m"][:2]]), float(w["thickness_m"]) / 2)
                      for w in router.scene["walls"] if not w.get("floor_id") or w["floor_id"] == floor["id"]]
        self.bodies = router.standing.get(int(floor["floor_number"]), [])
        # A cabinet that holds its own connection does not block it.
        self.boxes = [(low, high) for low, high in boxes
                      if not any(all(low[k] < p[k] < high[k] for k in range(3)) for p in points)]
        self._near: dict[tuple[float, float], bool] = {}
        self._open: dict[Any, bool] = {}

    def on_wall(self, x: float, y: float) -> bool:
        if (x, y) not in self._near:
            point = Point(x, y)
            gaps = [line.distance(point) - half for line, half in self.walls]
            self._near[x, y] = bool(gaps) and 0.0 <= round(min(gaps), 4) <= 0.12 and all(
                b.distance(point) >= 0.0 and not b.contains(point) for b in self.bodies)
        return self._near[x, y]

    def allowed(self, p: tuple[float, float, float]) -> bool:
        return p[2] >= self.free_above or self.on_wall(p[0], p[1])

    def clear(self, a: tuple[float, float, float], b: tuple[float, float, float], radius: float) -> bool:
        if any(all(min(a[k], b[k]) - radius < high[k] - 1e-6 and max(a[k], b[k]) + radius > low[k] + 1e-6 for k in range(3))
               for low, high in self.boxes):
            return False
        key = (*min(a, b), *max(a, b), radius)
        if key not in self._open:
            kept, self.router.pipes = self.router.pipes, self.others
            self._open[key] = (a[2] < self.free_above + 0.5 or self.router.under_roof([a, b], radius)) and (
                self.router.blocked_by([a, b], radius, self.group) is None)
            self.router.pipes = kept
        return self._open[key]

    def route(self, start: tuple[float, float, float], goals: set[tuple[float, float, float]],
              radius: float) -> list[tuple[float, float, float]] | None:
        """Shortest path to any goal, with a price for each bend."""
        axes = (self.x, self.y, self.z)
        where = [{v: i for i, v in enumerate(axis)} for axis in axes]

        def rest(p: tuple[float, float, float]) -> float:
            return min(sum(abs(p[k] - g[k]) for k in range(3)) for g in goals)

        best = {(start, -1): 0.0}
        came: dict[Any, Any] = {}
        queue = [(rest(start), 0.0, start, -1)]
        while queue:
            _, cost, here, way = heapq.heappop(queue)
            if cost > best[here, way] + 1e-12:
                continue
            if here in goals:
                path, state = [here], (here, way)
                while state in came:
                    state = came[state]
                    path.append(state[0])
                return path[::-1]
            for axis in range(3):
                index = where[axis][here[axis]]
                for turn in (-1, 1):
                    if not 0 <= index + turn < len(axes[axis]):
                        continue
                    there = cast(tuple[float, float, float],
                                 tuple(axes[axis][index + turn] if k == axis else here[k] for k in range(3)))
                    price = cost + abs(there[axis] - here[axis]) + (BEND_COST_M if way not in (-1, axis) else 0.0)
                    if price >= best.get((there, axis), math.inf) - 1e-12:
                        continue
                    if (there not in goals and not self.allowed(there)) or not self.clear(here, there, radius):
                        continue
                    best[there, axis] = price
                    came[there, axis] = (here, way)
                    heapq.heappush(queue, (price + rest(there), price, there, axis))
        return None


def _bends(path: Sequence[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """Keep the ends and the corners."""
    result = [path[0]]
    for before, here, after in zip(path, path[1:], path[2:], strict=False):
        if sum(before[k] != after[k] for k in range(3)) > 1:
            result.append(here)
    return [*result, path[-1]]


def _tree(router: _Router, group: str, key: str, dn: int, floor: Mapping[str, Any], source: tuple[float, float, float],
          ends: Sequence[tuple[str, tuple[float, float, float], int]], rooms: Sequence[Mapping[str, Any]],
          lanes: Sequence[float], boxes: Sequence[tuple[list[float], list[float]]]) -> None:
    """Join every outlet to one source. The furthest comes first in the full size and forms the main."""
    number = int(floor["floor_number"])
    source = cast(tuple[float, float, float], tuple(round(v, 4) for v in source))
    grid = _Grid(router, group, floor, rooms, [source, *(p for _, p, _ in ends)], lanes, boxes)
    network = {source}
    order = sorted(ends, key=lambda e: (-round(math.dist(e[1], source), 4), e[0]))
    for index, (owner, end, size) in enumerate(order):
        dn_here = dn if index == 0 else size
        own = None if owner == "RISER" else owner
        name = f"HOT-MAIN-{key}" if own is None else f"HOT-{owner}"
        segment = _segment(name, dn_here, number, own, f"Hot water DN{dn_here}")
        radius = router.radius(segment)
        goals = set(network)
        while goals:
            path = grid.route(end, goals, radius)
            if path is None:
                raise NoRoute(f"{key}: no clear hot path to {owner}")
            points, joint = _bends(path)[::-1], path[-1]
            if len(points) > 1 and router.blocked_by(points[::-1], radius, group, joint) is None:
                break
            goals.discard(joint)
        else:
            raise NoRoute(f"{key}: no clear joint for {owner}")
        if index:
            router.add(segment, group, points, joint)
        else:
            router.pipes.append(_Pipe(segment, group, points, radius))
        network.update(path)


def _heater_spot(router: _Router, room: Mapping[str, Any], anchor: tuple[float, float], floor: int, radius: float,
                 level: float) -> tuple[float, float]:
    """The nearest place on a wall of the room where the outlet of a heater and 300 mm above it are clear."""
    for x, y in _wall_points(router, anchor, [dict(room)], floor=floor, radius=radius, on_wall=True):
        if router.blocked_by([(x, y, level), (x, y, level + 0.3)], radius, "heater") is None:
            return x, y
    raise NoRoute(f"No clear wall place in {room.get('name')}")


def _hot_pipes(router: _Router) -> list[dict[str, Any]]:
    return [{"id": p.segment.segment_id, "system": "supply_hot", "material": "PPR", "dn_mm": p.segment.diameter_mm,
             "floor_number": p.segment.floor_number, "fixture_id": p.segment.fixture_id,
             "points": [list(point) for point in p.points],
             "length_m": round(sum(math.dist(a, b) for a, b in pairwise(p.points)), 3)}
            for p in router.pipes if p.group.startswith("hot")]


def _paths(pipes: list[dict[str, Any]], source: tuple[float, ...]) -> dict[str, list[tuple[int, float]]]:
    """Pipe size and length of each leg from the source to every fixture, read from the drawn network."""
    graph: dict[tuple[float, ...], list[tuple[tuple[float, ...], int, float]]] = {}
    ends: dict[str, tuple[float, ...]] = {}

    def key(point: Sequence[float]) -> tuple[float, ...]:
        return tuple(round(v, 3) for v in point)

    for pipe in pipes:
        for a, b in pairwise(pipe["points"]):
            graph.setdefault(key(a), []).append((key(b), pipe["dn_mm"], math.dist(a, b)))
            graph.setdefault(key(b), []).append((key(a), pipe["dn_mm"], math.dist(a, b)))
        if pipe["fixture_id"]:
            ends[pipe["fixture_id"]] = max((key(pipe["points"][0]), key(pipe["points"][-1])), key=lambda p: -p[2])
    reach: dict[tuple[float, ...], list[tuple[int, float]]] = {key(source): []}
    queue = [key(source)]
    while queue:
        here = queue.pop(0)
        for there, dn, length in graph.get(here, []):
            if there not in reach:
                reach[there] = [*reach[here], (dn, length)]
                queue.append(there)
    if missing := [owner for owner, point in ends.items() if point not in reach]:
        raise NoRoute(f"Hot network does not reach {missing}")
    return {owner: reach[point] for owner, point in ends.items()}


def _hydraulics(path: Sequence[tuple[int, float]], flow: float) -> dict[str, float]:
    length = sum(d for _, d in path)
    friction = sum(hazen_williamns_head_loss(flow, BORE_MM[dn], d, ASSUMED["hazen_williams_c"]) for dn, d in path)
    volume = sum(math.pi * (BORE_MM[dn] / 2000) ** 2 * d * 1000 for dn, d in path)
    return {"length_m": round(length, 2), "flow_lpm": round(flow, 2),
            "pipe_loss_m": round(friction * (1 + ASSUMED["local_loss_share"]), 2),
            "standing_water_l": round(volume, 2), "wait_s": round(volume / flow * 60, 1)}


def _heaters() -> list[dict[str, Any]]:
    from app.services.sanitary_products import catalogue_rows

    return [row for row in catalogue_rows() if row["data"]["category"] == "water_heater"]


def _panel_basis(electrical: Mapping[str, Any]) -> dict[str, Any]:
    """Demand of each phase without the shower heaters that the load schedule reserves today."""
    currents = {str(k): float(v) for k, v in electrical["phase_demand_currents_a"].items()}
    volts = float(electrical.get("voltage_ln") or ASSUMED["voltage_ln"])
    connected_va = electrical.get("phase_totals_va") or {}
    connected = None
    if volts > 0 and currents and set(connected_va) == set(currents) and all(
        isinstance(x, (int, float)) and math.isfinite(x) and x >= 0 for x in connected_va.values()
    ):
        connected = {k: round(float(connected_va[k]) / volts, 2) for k in currents}
    heaters: dict[str, float] = dict.fromkeys(currents, 0.0)
    for row in electrical["circuits"]:
        if row.get("load_type") == "water_heater":
            amps = float(row["demand_load_va"]) / volts
            phases = [row["phase"]] if row.get("phase") in heaters else list(heaters)  # A three-phase load uses all.
            for phase in phases:
                heaters[phase] += amps / len(phases)
    return {"main_a": float(electrical["main_breaker_a"]), "demand_a": currents,
            "connected_a": connected, "voltage_ln": volts,
            "reserved_heaters_a": {k: round(v, 2) for k, v in heaters.items()},
            "without_heaters_a": {k: round(currents[k] - heaters[k], 2) for k in currents}}


def _shower_inlet(*, head_m: float, loss_m: float | None, rise_m: float) -> dict[str, Any]:
    """Compare design head at a draft fixture datum. Never infer a static maximum or acceptance."""
    low, high = SHOWER_PRESSURE_KPA
    result: dict[str, Any] = {"rise_m": round(rise_m, 4), "inlet_kpa": None, "screen": "NEEDS_DATA"}
    if (loss_m is None or not all(math.isfinite(v) for v in (head_m, loss_m, rise_m))
            or head_m <= 0 or loss_m < 0):
        return result
    actual = (head_m - loss_m - rise_m) * 9.80665
    result.update(inlet_kpa=round(actual, 2),
                  screen="LOW" if actual < low else "HIGH" if actual > high else "WITHIN_REFERENCE_ONLY")
    return result


def _spread(base: Mapping[str, float], loads: Sequence[float]) -> dict[str, float]:
    """Put each heater on the phase with the least current. This is a check, not a circuit layout."""
    total = dict(base)
    for load in sorted(loads, reverse=True):
        phase = min(total, key=lambda k: (total[k], k))
        total[phase] += load
    return {k: round(v, 2) for k, v in total.items()}


def study(choice: str, layout: Mapping[str, Any], model: SanitaryRouteModel, scene: dict[str, Any],
          electrical: Mapping[str, Any], pump: Mapping[str, Any], occupants: int,
          panel: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compare the chosen arrangements for one Run. The caller stores the result beside the cold routes."""
    if choice != "compare" and choice not in ARRANGEMENTS:
        raise ValueError(f"Unknown hot-water study {choice}")
    if layout["design_run_id"] != (scene.get("lineage") or {}).get("design_run_id"):
        raise ValueError("Hot-water study belongs to another run")
    rows = [r for r in layout["fixtures"] if r["kind"] in HOT_KINDS]
    if any("supply" not in r["ports_m"] for r in rows):
        raise ValueError("Hot-water study needs draft connection points")
    floors = {s["floor_number"]: s for s in scene["storeys"]}
    spaces = {s["room_id"]: s for s in scene["spaces"]}
    board = _panel_basis(electrical)
    # The design head is what the pump sheet promises. The curve head of the reference pump is only shown.
    pump_head, cold_loss = float(pump["head_m"]), pump.get("cold_loss_m")
    curve_head = (pump.get("duty") or {}).get("available_head_m")
    ground = min(float(s["elevation_m"]) for s in scene["storeys"])
    result: dict[str, Any] = {
        "schema": SCHEMA, "design_run_id": layout["design_run_id"], "choice": choice,
        "status": "PRELIMINARY / NOT FOR CONSTRUCTION", "selection": "NONE_SELECTED", "assumed": {**ASSUMED, "pipe": PIPE_BASIS},
        "panel": board, "pump": {"design_head_m": round(pump_head, 2), "reference_pump_head_m": curve_head,
                 "cold_loss_m": None if cold_loss is None else round(float(cold_loss), 2)},
        "outlets": {kind: sum(r["kind"] == kind for r in rows) for kind in HOT_KINDS}, "arrangements": {},
    }

    boxes = _boxes(layout, floors)
    outlets = hot_points(model, scene)
    if set(outlets) != {r["fixture_id"] for r in rows}:
        raise ValueError("The pipe model and the fixture layout name different hot outlets")

    def ends(group: Sequence[Mapping[str, Any]]) -> list[tuple[str, tuple[float, float, float], int]]:
        return [(r["fixture_id"], outlets[r["fixture_id"]], 20) for r in group]

    def inlet_bar(level: float) -> float | None:
        """Pressure at a heater or tank at the design flow, before its own loss."""
        if cold_loss is None:
            return None
        return round((pump_head - float(cold_loss) - max(0.0, level - ground)) * 9.80665 / 100, 2)

    for name in (ARRANGEMENTS if choice == "compare" else (choice,)):
        entry: dict[str, Any] = {"mixer_taps": name != "point_of_use", "routes": [], "rooms": {}, "missing": []}
        result["arrangements"][name] = entry
        rise = ASSUMED["shower_c"] - ASSUMED["inlet_c"]
        if name == "point_of_use":
            showers = [r for r in rows if r["kind"] == "shower"]
            power = ASSUMED["existing_shower_heater_w"]
            entry["reference"] = {
                "model": SHOWER_REFERENCE, "status": "PROVISIONAL_MODEL",
                "inlet_range_kpa": list(SHOWER_PRESSURE_KPA), "source": SHOWER_PRESSURE_SOURCE,
                "level_above_floor_m": SHOWER_LEVEL_M, "rated_voltage_v": 220,
                "basis": "design head minus shared cold loss and elevation to assumed unit datum",
                "inlets": {r["tag"]: _shower_inlet(
                    head_m=pump_head, loss_m=None if cold_loss is None else float(cold_loss),
                    rise_m=float(floors[r["floor_number"]]["elevation_m"]) - ground + SHOWER_LEVEL_M,
                ) for r in showers},
            }
            entry.update(
                hot_outlets=len(showers), cold_only=[r["tag"] for r in rows if r["kind"] != "shower"],
                electricity={"units": len(showers), "power_w": power, "phase_a": board["demand_a"], "main_a": board["main_a"],
                             "within_main": max(board["demand_a"].values()) <= board["main_a"],
                             "phase_margin_a": {k: round(board["main_a"] - a, 2) for k, a in board["demand_a"].items()},
                             "basis": "the circuits already in the load schedule"},
                flow_at_40c_lpm=round(flow_lpm(power, rise), 2),
                missing=["ยืนยันรุ่นและระดับน้ำเข้า", "วัดแรงดันขณะใช้งานพร้อมกันและเมื่อหยุดไหล",
                         "ทวนแรงดันไฟและเมนกับวิศวกร"])
            continue
        try:
            router = _loaded_router(model, scene, panel)
            hot_radius = router.radius(_segment("HOT", 20, 1, None, ""))
            if name == "multipoint":
                sources: dict[str, tuple[float, ...]] = {}
                for room_id in sorted({r["room_id"] for r in rows}, key=lambda k: min(r["tag"] for r in rows if r["room_id"] == k)):
                    group = [r for r in rows if r["room_id"] == room_id]
                    floor = floors[group[0]["floor_number"]]
                    basin = next(r for r in group if r["kind"] != "shower")
                    level = round(float(floor["elevation_m"]) + ASSUMED["heater_level_m"], 4)
                    lanes = _lanes(router, scene, floor)
                    anchor = (basin["x_m"], basin["ports_m"]["supply"][1])
                    spot = _heater_spot(router, spaces[room_id], anchor, floor["floor_number"], hot_radius, level)
                    label = spaces[room_id]["name"]
                    _tree(router, f"hot {label}", label.upper().replace(" ", "-"), 20, floor, (*spot, level), ends(group), [spaces[room_id]], lanes, boxes)
                    sources[room_id] = (*spot, level)
                pipes = _hot_pipes(router)
                owners = {r["fixture_id"]: r for r in rows}
                for room_id, source in sources.items():
                    mine = {r["fixture_id"] for r in rows if r["room_id"] == room_id}
                    label = spaces[room_id]["name"].upper().replace(" ", "-")
                    network = [p for p in pipes if p["fixture_id"] in mine or p["id"].endswith(f"-{label}")]
                    entry["rooms"][spaces[room_id]["name"]] = {
                        "heater_m": [round(v, 4) for v in source], "inlet_bar": inlet_bar(source[2]),
                        "paths": {owners[k]["tag"]: _hydraulics(path, flow_lpm(6000, rise)) for k, path in _paths(network, source).items()}}
                options = []
                for heater in _heaters():
                    values = heater["data"]["values"]
                    current = values.get("current_a_230v") or values.get("current_a")
                    amps = float(current["value"]) if current else values["power_w"]["value"] / values["power_w"].get("at_v", 220)
                    phases = _spread(board["without_heaters_a"], [amps] * len(sources))
                    at_once = next(k for k in range(len(sources), -1, -1) if k == 0 or max(
                        _spread(board["without_heaters_a"], [amps] * k).values()) <= board["main_a"])
                    options.append({
                        "model": heater["model"], "code": heater["code"], "units": len(sources), "current_a": round(amps, 2),
                        "flow_at_40c_lpm": round(flow_lpm(values["power_w"]["value"], rise), 2), "phase_a": phases,
                        "main_a": board["main_a"], "within_main": max(phases.values()) <= board["main_a"],
                        "units_at_once": at_once,
                        "starting_flow_lpm": values.get("starting_flow_lpm", {}).get("value"),
                        "shutdown_flow_lpm": values.get("shutdown_flow_lpm", {}).get("value"),
                        "min_inlet_bar": values["min_pressure_bar"]["value"],
                        "inlet_pressure_ok": None if cold_loss is None or not entry["rooms"] else all(
                            r["inlet_bar"] >= values["min_pressure_bar"]["value"] for r in entry["rooms"].values()),
                        "missing": list(heater["data"]["gaps"])})
                entry["electricity"] = {"options": options, "simultaneous_use": "ALL_UNITS_ON", "basis": "reserved shower heaters removed"}
                entry["missing"] = ["pressure drop through each heater", "cold branch to each heater",
                                    "diversity of use accepted by an electrical engineer"]
            else:
                pipes = _central(router, rows, floors, spaces, scene, ends, entry, boxes)
                entry["inlet_bar"] = inlet_bar(entry["tank_m"][2])
                spare = {k: round(board["main_a"] - v, 2) for k, v in board["without_heaters_a"].items()}
                people = max(1, int(occupants))
                hot_share = rise / (ASSUMED["tank_c"] - ASSUMED["inlet_c"])
                entry["storage"] = {"occupants": people, "hot_water_l": round(people * ASSUMED["shower_l_per_person"] * hot_share, 1),
                                    "formula": "people × litres at 40 °C × (40 − inlet) / (tank − inlet), one shower each, no reheating"}
                entry["electricity"] = {
                    "spare_a": spare, "largest_single_phase_heater_w": round(max(spare.values()) * ASSUMED["voltage_ln"]),
                    "main_a": board["main_a"], "basis": "reserved shower heaters removed, no change of the main breaker"}
                entry["missing"] = ["tank or heat pump model, volume and power", "pressure drop of that model", "expansion vessel and relief valve sizes",
                                    "insulation thickness", "return loop decision",
                                    "cold branch to the tank", "floor load of a full tank"]
            if cold_loss is None:
                entry["missing"].append("cold-water pressure loss")
            entry.update(routes=pipes, pipe_length_m=round(sum(p["length_m"] for p in pipes), 2), route_status="DESIGNED_DRAFT",
                         hot_outlets=len(rows), cold_only=[])
        except NoRoute as reason:
            entry.update(route_status="NOT_DESIGNED", route_finding=str(reason), routes=[])
    return result


def _central(router: _Router, rows: Sequence[Mapping[str, Any]], floors: Mapping[int, Mapping[str, Any]],
             spaces: Mapping[str, dict[str, Any]], scene: dict[str, Any], ends: Any, entry: dict[str, Any],
             boxes: Sequence[tuple[list[float], list[float]]]) -> list[dict[str, Any]]:
    """Route from one tank in the ground-floor utility room, with one riser to the upper floor."""
    lower = floors[min(floors)]
    utility = next((s for s in spaces.values() if s["floor_id"] == lower["id"] and s["room_type"] in ("utility", "laundry")), None)
    if utility is None:
        raise NoRoute("No ground-floor utility room for the tank")
    ground_rooms = [s for s in spaces.values() if s["floor_id"] == lower["id"]]
    radius = router.radius(_segment("HOT", 32, 1, None, ""))
    level = round(float(lower["elevation_m"]) + ASSUMED["tank_outlet_level_m"], 4)
    lanes = _lanes(router, scene, lower)
    xs, ys = zip(*utility["polygon_m"], strict=True)
    anchor = ((min(xs) + max(xs)) / 2, max(ys) - 0.1)
    tank = _heater_spot(router, utility, anchor, lower["floor_number"], radius, level)
    first = ends([r for r in rows if r["floor_number"] == lower["floor_number"]])
    upper_rows = [r for r in rows if r["floor_number"] != lower["floor_number"]]
    if not upper_rows:
        _tree(router, "hot", "GROUND", 32, lower, (*tank, level), first, _span(ground_rooms), lanes, boxes)
    else:
        upper = floors[max(floors)]
        upper_rooms = [s for s in spaces.values() if s["floor_id"] == upper["id"]]
        high_lanes = _lanes(router, scene, upper)
        cold = next(p for p in router.pipes if p.segment.is_interfloor_riser and p.group == "supply").points[0][:2]
        kept = [(p, list(p.points)) for p in router.pipes]
        failed = NoRoute("No clear hot riser through both floors")
        for riser in _riser_places(router, cold, ground_rooms, upper_rooms, (lower, upper), radius):
            axis = [(*riser, lanes[0]), (*riser, high_lanes[0])]
            if router.blocked_by(axis, radius, "hot"):
                continue
            router.pipes = [replace(p, points=list(points)) for p, points in kept]
            try:
                _tree(router, "hot", "GROUND", 32, lower, (*tank, level), [*first, ("RISER", axis[0], 32)],
                      _span(ground_rooms), lanes, boxes)
                axis[0] = _foot(router, axis[0])
                if reason := router.blocked_by(axis[::-1], radius, "hot", axis[0]):
                    raise NoRoute(f"hot riser meets {reason}")
                stem = _segment("HOT-RISER-F01-F02", 32, int(lower["floor_number"]), None, "Hot riser DN32")
                router.pipes.append(_Pipe(stem, "hot", axis, radius))
                _tree(router, "hot", "UPPER", 32, upper, axis[1], ends(upper_rows), _span(upper_rooms), high_lanes, boxes)
                break
            except NoRoute as reason:
                failed = reason
        else:
            raise failed
    pipes = _hot_pipes(router)
    entry["tank_m"] = [round(v, 4) for v in (*tank, level)]
    tags = {r["fixture_id"]: r["tag"] for r in rows}
    entry["paths"] = {tags[k]: _hydraulics(path, 8.0) for k, path in _paths(pipes, (*tank, level)).items()}
    entry["path_flow_basis"] = "8 L/min at one open outlet, ASSUMED"
    return pipes


def _foot(router: _Router, base: tuple[float, float, float]) -> tuple[float, float, float]:
    """Start the riser where the main arrives. A last drop along the riser axis would be a dead end."""
    main = next(p for p in router.pipes if p.segment.segment_id == "HOT-MAIN-GROUND")
    if len(main.points) < 3 or math.dist(main.points[-1], base) > 1e-6 or main.points[-2][:2] != base[:2]:
        return base
    top = cast(tuple[float, float, float], main.points[-2])
    if top[2] <= base[2]:
        return base
    if any(p is not main and any(q[:2] == base[:2] and base[2] <= q[2] < top[2] for q in p.points)
           for p in router.pipes if p.group == main.group):
        raise NoRoute("A hot branch joins below the riser foot")
    main.points = main.points[:-1]
    return top


def _span(rooms: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rooms that a hot main may cross: the service rooms and the halls between them."""
    return [s for s in rooms if s["room_type"] in ("bathroom", "kitchen", "utility", "laundry")]


def _riser_places(router: _Router, near: tuple[float, float], ground_rooms: Sequence[dict[str, Any]],
                  upper_rooms: Sequence[dict[str, Any]], floors: Sequence[Mapping[str, Any]],
                  radius: float) -> list[tuple[float, float]]:
    """Places beside the cold riser, over a service or wet room and under a bathroom, clear of the drawn fixtures."""
    below, above = (unary_union([Polygon(s["polygon_m"]).buffer(-0.1 - radius) for s in rooms if s["room_type"] in kinds])
                    for rooms, kinds in ((ground_rooms, ("bathroom", "utility", "laundry")), (upper_rooms, ("bathroom",))))
    bodies = [b for f in floors for b in router.standing.get(int(f["floor_number"]), [])]
    steps = [k * 0.05 for k in range(-14, 15)]
    found = {(round(near[0] + dx, 4), round(near[1] + dy, 4)) for dx in steps for dy in steps}
    clear = [p for p in found if below.covers(Point(p)) and above.covers(Point(p))
             and all(b.distance(Point(p)) >= radius for b in bodies)]
    return sorted(clear, key=lambda p: (round(math.dist(p, near), 4), p))


def table(result: Mapping[str, Any]) -> list[list[Any]]:
    """Rows for the fixture workbook: one line for each arrangement or heater, with what is still unknown."""
    names = {"point_of_use": "เครื่องทำน้ำอุ่นเฉพาะฝักบัว", "multipoint": "เครื่องทำน้ำร้อนแยกห้อง", "central": "ถังน้ำร้อนรวม"}
    rows: list[list[Any]] = [
        ["PRELIMINARY / NOT FOR CONSTRUCTION · ยังไม่เลือกเครื่อง สายไฟ หรือเบรกเกอร์"],
        [f"Run {result['design_run_id']} · เฮดออกแบบ {result['pump']['design_head_m']:g} ม."],
        ["แบบ", "ท่อน้ำร้อนร่าง", "น้ำและแรงดัน", "ไฟฟ้าเทียบเมนเดิม", "ข้อมูลที่ยังขาด"],
    ]
    def pressure(value: float | None) -> str:
        return f"{value:g} bar" if value is not None else "รอข้อมูลการสูญเสียแรงดันน้ำเย็น"

    for name, row in result["arrangements"].items():
        missing = " · ".join(row["missing"])
        if row.get("route_status") == "NOT_DESIGNED":
            rows.append([names[name], f"ยังหาแนวท่อไม่ได้: {row['route_finding']}", "", "", missing])
            continue
        power = row["electricity"]
        if name == "point_of_use":
            # Old frozen studies lack these fields. Do not retrofit a model to them.
            flow = f"{row['flow_at_40c_lpm']:g} ล./นาที ที่ 40 °C"
            load = f"โหลดตามความต้องการสูงสุด {max(power['phase_a'].values()):g} จากเมน {power['main_a']:g} A"
            ref = row.get("reference")
            if ref:
                low, high = ref["inlet_range_kpa"]
                flow += f" · {ref['model']} เกณฑ์ {low:g}–{high:g} kPa"
                for tag, inlet in ref["inlets"].items():
                    if inlet["inlet_kpa"] is None:
                        flow += f" · {tag} รอข้อมูลการสูญเสียแรงดันน้ำเย็น"
                    else:
                        note = {"HIGH": " สูงกว่าเกณฑ์", "LOW": " ต่ำกว่าเกณฑ์"}.get(inlet["screen"], "")
                        flow += f" · {tag} ร่าง {inlet['inlet_kpa']:g} kPa{note}"
                margins = power["phase_margin_a"]
                margin = min(margins.values())
                load += f" · ต่างจากพิกัด {margin:+.2f} A · ป้าย {ref['rated_voltage_v']} V"
                load += f" / แบบ {result['panel']['voltage_ln']:g} V"
                connected = result["panel"].get("connected_a")
                if connected:
                    peak = max(connected.values())
                    load += f" · โหลดติดตั้งพร้อมกันสูงสุด {peak:g} A"
                    if peak > power["main_a"]:
                        load += " เกินพิกัด · ทวนการใช้พร้อมกัน"
                else:
                    load += " · รอโหลดติดตั้งรายเฟส"
            rows.append([names[name], "ไม่ต้องเดินท่อน้ำร้อน ใช้กับก๊อกผสมไม่ได้", flow, load, missing])
        elif name == "multipoint":
            pressures = [r["inlet_bar"] for r in row["rooms"].values()]
            low = min(pressures) if pressures and None not in pressures else None
            for option in power["options"]:
                start, stop = option.get("starting_flow_lpm"), option.get("shutdown_flow_lpm")
                limits = f" · เริ่ม {start:g} / หยุด {stop:g} ล./นาที" if start is not None and stop is not None else ""
                verdict = "ไม่เกิน" if option["within_main"] else "เกิน"
                rows.append([f"{names[name]} {option['model']} × {option['units']}", f"{row['pipe_length_m']:g} ม.",
                             f"{option['flow_at_40c_lpm']:g} ล./นาที ที่ 40 °C · เข้าเครื่อง {pressure(low)}{limits}",
                             f"เปิดพร้อมกัน {max(option['phase_a'].values()):g} A {verdict}เมน {option['main_a']:g} A · ไม่เกินเมนเมื่อเปิดพร้อมกันสูงสุด {option['units_at_once']} เครื่อง",
                             " · ".join([*option["missing"], *row["missing"]])])
        else:
            rows.append([names[name], f"{row['pipe_length_m']:g} ม. รอน้ำร้อนนานสุด {max(p['wait_s'] for p in row['paths'].values()):g} วินาที",
                         f"น้ำร้อน 60 °C {row['storage']['hot_water_l']:g} ล. สำหรับ {row['storage']['occupants']} คน · เข้าถัง {pressure(row['inlet_bar'])}",
                         f"กำลังคงเหลือโดยประมาณ 1 เฟส {power['largest_single_phase_heater_w']:,} W รอทวนโหลด", missing])
    return rows
