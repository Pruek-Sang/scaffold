"""Preliminary load path of the six-face HIP from the drawn members to the upper columns.

Every step is statically determinate, so force and moment balance are checked without a frame analysis:
cover and purlins -> rafters -> perimeter beam on the column line, or the hip, valley and ridge lines ->
the column under each hip or valley, or a ridge node -> a post on the beams of one column bay -> four columns.
A ridge that crosses a beam between two columns also stands on a post there, which shortens its span.
The posts, their beams and every connection are sized by roof_structure from the same loads, not here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

from shapely.geometry import LineString, Polygon, box

from app.services.calculators.roof_site_wind import RoofWind
from app.services.calculators.roof_draft_design import (
    ROOF_ACTION_CASES,
    RoofTransferError,
    _accumulate,
    _dead_action,
    _distribute_line_to_stations,
    _distribute_point_to_stations,
    _member_weight_kn,
    _scaled,
    roof_surface_loads,
    surface_actions,
    transfer_record,
)

ON_LINE_MM = 0.05
MOMENT_LIMIT_KN_M = 0.005
Actions = dict[str, float]
Point2 = tuple[float, float]


@dataclass
class _Seam:
    """One hip, valley, ridge or eave member with the loads along its plan length."""

    id: str
    role: str
    faces: set[str]
    start: Point2
    end: Point2
    weight_kn: float
    loads: list[tuple[float, Actions]] = field(default_factory=list)

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)

    def locate(self, point: Point2) -> tuple[float, float]:
        """Return the distance along the plan line and the distance away from the segment."""
        dx, dy = ((b - a) / self.length for a, b in zip(self.start, self.end, strict=True))
        px, py = point[0] - self.start[0], point[1] - self.start[1]
        along = px * dx + py * dy
        beyond = max(-along, along - self.length, 0.0)
        return along, math.hypot(px * dy - py * dx, beyond)


@dataclass
class _Rafter:
    id: str
    u: float
    low: float
    high: float
    low_point: Point2
    high_point: Point2
    weight_kn: float
    loads: list[tuple[float, Actions]] = field(default_factory=list)


class _Face:
    """Plan coordinates u along the eave and v uphill from it."""

    def __init__(self, face: dict[str, Any], eave_mm: float) -> None:
        self.id = str(face["id"])
        self.dx, self.dy = (float(round(v, 9)) for v in face["fall_direction_xy"])
        vertices = [(float(p[0]), float(p[1]), float(p[2])) for p in face["vertices_mm"]]
        origin = min(p for p in vertices if math.isclose(p[2], eave_mm, abs_tol=0.001))
        self.ox, self.oy = origin[0], origin[1]
        self.polygon = Polygon([self.uv((p[0], p[1])) for p in vertices])
        self.rafters: list[_Rafter] = []

    def uv(self, point: Point2) -> Point2:
        x, y = point[0] - self.ox, point[1] - self.oy
        return -x * self.dy + y * self.dx, -x * self.dx - y * self.dy

    def xy(self, u: float, v: float) -> Point2:
        return self.ox - self.dy * u - self.dx * v, self.oy + self.dx * u - self.dy * v

    def slice(self, u: float, v: float) -> Point2:
        """Return the two ends of the face on the level line through one point."""
        u0, _, u1, _ = self.polygon.bounds
        cut = self.polygon.intersection(LineString([(u0 - 1.0, v), (u1 + 1.0, v)]))
        spans = [(part.bounds[0], part.bounds[2]) for part in getattr(cut, "geoms", [cut])
                 if part.geom_type == "LineString"]
        for first, last in spans:
            if first - ON_LINE_MM <= u <= last + ON_LINE_MM:
                return first, last
        raise RoofTransferError(f"Face {self.id} has no cover line at one load point")


def _plan(member: dict[str, Any]) -> tuple[Point2, Point2]:
    first, last = member["axis_mm"]
    return (float(first[0]), float(first[1])), (float(last[0]), float(last[1]))


def _pair(loads: list[tuple[float, Actions]], first: float, second: float) -> tuple[Actions, Actions]:
    """Reactions of a member with two supports. Loads outside the supports act on a cantilever."""
    if abs(second - first) < 1.0:
        raise RoofTransferError("A roof member has no length between its supports")
    stations = sorted((first, second))
    near = stations.index(first)
    result = _dead_action(0.0), _dead_action(0.0)
    for position, actions in loads:
        shares = _distribute_point_to_stations(position, stations, 1.0)
        _accumulate(result[0], actions, shares[near])
        _accumulate(result[1], actions, shares[1 - near])
    return result


def hip_load_transfer(
    solved: dict[str, Any], members: list[dict[str, Any]], columns: list[list[Any]], gravity: dict[str, float],
    *, ridge_on_beams: bool = False, trace: dict[str, Any] | None = None, wind: RoofWind | None = None,
    member_wind: bool = False,
) -> dict[str, Any]:
    """Trace the drawn HIP members to the eligible upper columns, given as ID, x and y in mm.

    Runs stored before the ridge stood on the column-line beams replay without ``ridge_on_beams``.

    A given trace receives every point load on the column-line beams and the full loading of each carrier.
    ``member_wind`` takes the local wind of the rafters in place of the wind of the main members.
    """
    loads = roof_surface_loads(gravity, wind)
    position = {str(row[0]): (float(row[1]), float(row[2])) for row in columns}
    reactions = {key: _dead_action(0.0) for key in position}
    carriers: dict[str, set[str]] = {key: set() for key in position}
    points: list[tuple[float, float, Actions]] = []
    weight = {str(m["id"]): _member_weight_kn(m) for m in members}

    def bear(column: str, carrier: str, actions: Actions, share: float = 1.0) -> None:
        _accumulate(reactions[column], actions, share)
        carriers[column].add(carrier)

    seams = [_Seam(str(m["id"]), str(m["role"]), set(str(m["face"]).split("/")), *_plan(m), weight[str(m["id"])])
             for m in members if m["role"] in {"eave", "hip", "valley", "ridge"}]
    eaves = {next(iter(seam.faces)): seam for seam in seams if seam.role == "eave"}
    lines = [seam for seam in seams if seam.role != "eave"]
    faces = {str(face["id"]): _Face(face, float(solved["eave_elevation_mm"])) for face in solved["faces"]}
    if set(eaves) != set(faces):
        raise RoofTransferError("Each HIP face needs one eave member")
    cover = math.fsum(face.polygon.area for face in faces.values())
    surface_m2, plan_m2 = float(solved["surface_area_m2"]), float(solved["plan_area_m2"])

    def onto_line(face: _Face, point: Point2, actions: Actions) -> None:
        """Load the hip, valley or ridge that closes this face at one point."""
        options = [(seam.locate(point), seam) for seam in lines if face.id in seam.faces]
        (along, away), seam = min(options, key=lambda row: (row[0][1], row[1].id))
        if away > ON_LINE_MM:
            raise RoofTransferError(f"Face {face.id} has a member end without a carrier")
        seam.loads.append((along, actions))

    def onto_rafters(face: _Face, u: float, v: float, actions: Actions) -> None:
        """Share one load on a level purlin line between the two nearest supports on that line."""
        points.append((*face.xy(u, v), actions))
        first, last = face.slice(u, v)
        crossed = [r for r in face.rafters if first + ON_LINE_MM < r.u < last - ON_LINE_MM
                   and r.low - ON_LINE_MM <= v <= r.high + ON_LINE_MM]
        stations = [first, *(r.u for r in crossed), last]
        for index, share in enumerate(_distribute_point_to_stations(u, stations, 1.0)):
            if not share:
                continue
            part = _scaled(actions, share)
            if 0 < index < len(stations) - 1:
                crossed[index - 1].loads.append((v, part))
            else:
                onto_line(face, face.xy(stations[index], v), part)

    for face in faces.values():
        for member in (m for m in members if m["role"] == "rafter" and m["face"] == face.id):
            ends = sorted(((face.uv(p), p) for p in _plan(member)), key=lambda row: row[0][1])
            (u, low), (_, high) = ends[0][0], ends[1][0]
            face.rafters.append(_Rafter(str(member["id"]), u, low, high, ends[0][1], ends[1][1],
                                        weight[str(member["id"])]))
        face.rafters.sort(key=lambda r: (r.u, r.low))
        purlins = [(m, min(map(face.uv, _plan(m))), max(map(face.uv, _plan(m))))
                   for m in members if m["role"] == "purlin" and m["face"] == face.id]
        if not face.rafters or not purlins:
            raise RoofTransferError(f"Face {face.id} has no rafters or purlins")
        u0, _, u1, v1 = face.polygon.bounds
        cuts = [u0, *sorted({r.u for r in face.rafters}), u1]
        strips = len({round(start[1], 3) for _, start, _ in purlins})
        for row in range(strips):
            for left, right in zip(cuts, cuts[1:]):
                panel = face.polygon.intersection(box(left, row * v1 / strips, right, (row + 1) * v1 / strips))
                for part in getattr(panel, "geoms", [panel]):
                    if part.geom_type != "Polygon" or part.is_empty:
                        continue
                    # All faces share one slope, so the stored roof areas divide in plan proportion.
                    if wind is not None and member_wind:
                        down, up = wind.at(*face.xy(part.centroid.x, part.centroid.y))
                        loads = {**loads, "wind_down_kpa": down, "wind_uplift_kpa": up}
                    onto_rafters(face, part.centroid.x, part.centroid.y,
                                 surface_actions(loads, surface_m2 * part.area / cover, plan_m2 * part.area / cover))
        for member, start, stop in purlins:
            inner = [u for u in cuts if start[0] + ON_LINE_MM < u < stop[0] - ON_LINE_MM]
            for left, right in zip([start[0], *inner], [*inner, stop[0]]):
                share = (right - left) / (stop[0] - start[0])
                onto_rafters(face, (left + right) / 2, start[1], _dead_action(weight[str(member["id"])] * share))
        for rafter in face.rafters:
            middle, own = (rafter.low + rafter.high) / 2, _dead_action(rafter.weight_kn)
            points.append((*face.xy(rafter.u, middle), own))
            rafter.loads.append((middle, own))

    for face in faces.values():
        eave = eaves[face.id]
        rows: dict[float, list[tuple[float, str]]] = {}
        for key, point in position.items():
            u, v = face.uv(point)
            if v > ON_LINE_MM:
                rows.setdefault(round(v, 1), []).append((u, key))
        supported = sorted(v for v, row in rows.items() if len(row) > 1)
        if not supported:
            raise RoofTransferError(f"Face {face.id} has no column line behind its eave")
        beam = sorted(rows[supported[0]])
        beam_v = math.fsum(face.uv(position[key])[1] for _, key in beam) / len(beam)
        # A rafter bears on the column line when its back span is at least as long as its tail.
        # A shorter corner rafter spans from the eave member to the hip.
        bearing = [r for r in face.rafters if r.low <= ON_LINE_MM and r.high >= 2 * beam_v]
        for rafter in face.rafters:
            if rafter.low <= ON_LINE_MM and rafter.high >= 2 * beam_v:
                continue
            lower, upper = _pair(rafter.loads, rafter.low, rafter.high)
            if trace is not None:
                trace.setdefault("rafters", {})[rafter.id] = _rafter_row(rafter, (rafter.low, rafter.high))
            onto_line(face, rafter.high_point, upper)
            if rafter.low <= ON_LINE_MM:
                eave.loads.append((eave.locate(rafter.low_point)[0], lower))
            else:
                onto_line(face, rafter.low_point, lower)
        tails = sorted(((eave.locate(r.low_point)[0], r) for r in bearing), key=lambda row: row[0])
        stations = [0.0, *(along for along, _ in tails), eave.length]
        held = [_dead_action(0.0) for _ in stations]
        for along, actions in eave.loads:
            for total, share in zip(held, _distribute_point_to_stations(along, stations, 1.0), strict=True):
                _accumulate(total, actions, share)
        own = _dead_action(eave.weight_kn)
        points.append(((eave.start[0] + eave.end[0]) / 2, (eave.start[1] + eave.end[1]) / 2, own))
        for total, share in zip(held, _distribute_line_to_stations(0.0, eave.length, stations, 1.0), strict=True):
            _accumulate(total, own, share)
        onto_line(face, eave.start, held[0])
        onto_line(face, eave.end, held[-1])
        for (_, rafter), actions in zip(tails, held[1:-1], strict=True):
            rafter.loads.append((0.0, actions))
        for rafter in bearing:
            lower, upper = _pair(rafter.loads, beam_v, rafter.high)
            if trace is not None:
                trace.setdefault("rafters", {})[rafter.id] = _rafter_row(rafter, (beam_v, rafter.high))
            onto_line(face, rafter.high_point, upper)
            shares = _distribute_point_to_stations(rafter.u, [u for u, _ in beam], 1.0)
            for (_, key), share in zip(beam, shares, strict=True):
                if share:
                    bear(key, f"roof_beam:{face.id}", lower, share)
            if trace is not None:
                trace.setdefault("beam_points", []).append(
                    {"source": rafter.id, "at_mm": face.xy(rafter.u, beam_v), "actions_kn": lower})

    tips = {(round(p[0], 3), round(p[1], 3)) for seam in eaves.values() for p in (seam.start, seam.end)}
    nodes: dict[Point2, tuple[Point2, Actions, set[str]]] = {}
    beam_lines = _beam_lines(position) if ridge_on_beams else []
    on_beam: dict[Point2, tuple[str, str]] = {}

    def onto_node(point: Point2, carrier: str, actions: Actions) -> None:
        key = (round(point[0], 3), round(point[1], 3))
        _, total, owners = nodes.setdefault(key, (point, _dead_action(0.0), set()))
        _accumulate(total, actions)
        owners.add(carrier)

    for seam in lines:
        own = _dead_action(seam.weight_kn)
        points.append(((seam.start[0] + seam.end[0]) / 2, (seam.start[1] + seam.end[1]) / 2, own))
        seam.loads.append((seam.length / 2, own))
        free = [(round(p[0], 3), round(p[1], 3)) in tips for p in (seam.start, seam.end)]
        if all(free):
            raise RoofTransferError(f"{seam.id} has no upper support")
        if not any(free):
            spots: dict[float, Point2] = {0.0: seam.start, seam.length: seam.end}
            if seam.role == "ridge":
                for pair in beam_lines:
                    spot = _crossing(seam, position[pair[0]], position[pair[1]])
                    if spot is not None:
                        spots[seam.locate(spot)[0]] = spot
                        on_beam[round(spot[0], 3), round(spot[1], 3)] = pair
            stops = sorted(spots)
            if trace is not None:
                trace.setdefault("carriers", {})[seam.id] = {
                    "length_mm": seam.length, "supports_mm": tuple(stops), "loads": list(seam.loads)}
            if len(stops) == 2:
                for point, actions in zip((seam.start, seam.end), _pair(seam.loads, 0.0, seam.length), strict=True):
                    onto_node(point, seam.id, actions)
                continue
            held = [_dead_action(0.0) for _ in stops]
            for along, actions in seam.loads:
                for total, share in zip(held, _distribute_point_to_stations(along, stops, 1.0), strict=True):
                    _accumulate(total, actions, share)
            for along, actions in zip(stops, held, strict=True):
                onto_node(spots[along], seam.id, actions)
            continue
        tip, upper_at, upper_point = (0.0, seam.length, seam.end) if free[0] else (seam.length, 0.0, seam.start)
        under = sorted((abs(seam.locate(point)[0] - tip), key) for key, point in position.items()
                       if seam.locate(point)[1] <= ON_LINE_MM)
        if not under:
            raise RoofTransferError(f"{seam.id} has no column under its line")
        column = under[0][1]
        lower, upper = _pair(seam.loads, seam.locate(position[column])[0], upper_at)
        if trace is not None:
            trace.setdefault("carriers", {})[seam.id] = {
                "length_mm": seam.length, "supports_mm": (seam.locate(position[column])[0], upper_at),
                "loads": list(seam.loads), "column_id": column, "column_actions_kn": lower}
        bear(column, seam.id, lower)
        onto_node(upper_point, seam.id, upper)

    posts = []
    for number, spot in enumerate(sorted(nodes), 1):
        point, actions, owners = nodes[spot]
        bay = _line_shares(point, position, on_beam[spot]) if spot in on_beam else _bay_shares(point, position)
        posts.append({"id": f"RN-{number:02}", "x_mm": spot[0], "y_mm": spot[1], "source_member_ids": sorted(owners),
                      "column_ids": sorted(bay),
                      "actions_kn": {case: round(actions[case], 9) + 0.0 for case in ROOF_ACTION_CASES}})
        for column, share in bay.items():
            for owner in owners:
                carriers[column].add(owner)
            _accumulate(reactions[column], actions, share)

    record = transfer_record(
        loads=loads, surface_m2=surface_m2, plan_m2=plan_m2, steel_kn=math.fsum(weight.values()),
        points=points, columns=position, reactions=reactions, carriers=carriers, moment_limit_kn_m=MOMENT_LIMIT_KN_M,
        member_wind=wind is not None and member_wind,
    )
    return {
        "schema": record.pop("schema"),
        "candidate_upper_column_ids": record.pop("candidate_column_ids"),
        "bearing_upper_column_ids": record.pop("bearing_column_ids"),
        **record,
        "node_posts": posts,
        "assumption": (
            "Each ridge node stands on a post on a tie beam across one column bay. A ridge over a column-line beam "
            "has one more post there. roof_structure sizes the posts, beams and connections." if ridge_on_beams else
            "Each ridge node stands on a post carried by the beams of one column bay. "
            "The posts, bay beams and connections are not sized here."),
    }


def _rafter_row(rafter: _Rafter, supports: tuple[float, float]) -> dict[str, Any]:
    return {"length_mm": rafter.high - rafter.low, "supports_mm": tuple(v - rafter.low for v in supports),
            "loads": [(v - rafter.low, actions) for v, actions in rafter.loads]}


def _beam_lines(position: dict[str, Point2]) -> list[tuple[str, str]]:
    """Neighbouring columns on one grid line."""
    pairs = []
    for axis in (0, 1):
        rows: dict[float, list[tuple[float, str]]] = {}
        for key, point in position.items():
            rows.setdefault(round(point[1 - axis], 1), []).append((point[axis], key))
        for row in rows.values():
            order = [key for _, key in sorted(row)]
            pairs += list(zip(order, order[1:]))
    return sorted(pairs)


def _crossing(seam: _Seam, first: Point2, second: Point2) -> Point2 | None:
    """The inner point where a ridge passes over one beam line."""
    hit = LineString([seam.start, seam.end]).intersection(LineString([first, second]))
    if hit.geom_type != "Point":
        return None
    along = seam.locate((hit.x, hit.y))[0]
    return (hit.x, hit.y) if 500.0 < along < seam.length - 500.0 else None


def _line_shares(point: Point2, position: dict[str, Point2], pair: tuple[str, str]) -> dict[str, float]:
    first, second = position[pair[0]], position[pair[1]]
    along = math.dist(first, point) / math.dist(first, second)
    return {pair[0]: 1.0 - along, pair[1]: along}


def _bay_shares(point: Point2, position: dict[str, Point2]) -> dict[str, float]:
    """Share a node between the four columns of the smallest bay around it."""
    for key, column in position.items():
        if math.dist(point, column) <= ON_LINE_MM:
            return {key: 1.0}
    at = {(round(x, 1), round(y, 1)): key for key, (x, y) in position.items()}
    xs, ys = (sorted({corner[axis] for corner in at}) for axis in (0, 1))
    bays = [((x1 - x0) * (y1 - y0), x0, x1, y0, y1)
            for x0 in xs for x1 in xs for y0 in ys for y1 in ys
            if x0 < x1 and y0 < y1 and x0 <= point[0] <= x1 and y0 <= point[1] <= y1
            and all((x, y) in at for x in (x0, x1) for y in (y0, y1))]
    if not bays:
        raise RoofTransferError("A ridge node stands outside every four-column bay")
    _, x0, x1, y0, y1 = min(bays)
    first, second = position[at[x0, y0]], position[at[x1, y1]]
    right, back = ((point[axis] - first[axis]) / (second[axis] - first[axis]) for axis in (0, 1))
    return {at[x0, y0]: (1 - right) * (1 - back), at[x1, y0]: right * (1 - back),
            at[x0, y1]: (1 - right) * back, at[x1, y1]: right * back}
