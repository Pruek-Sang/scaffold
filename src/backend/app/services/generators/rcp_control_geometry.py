"""Deterministic source-contained symbolic switch controls, not cable routing."""

import math
from typing import Any, Mapping, Sequence

from ezdxf.entities import LWPolyline
from ezdxf.path import make_path
import networkx as nx
from shapely.geometry import LineString, Point as ShapePoint, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.prepared import prep


Point = tuple[float, float]
BulgedVertex = tuple[float, float, float]
RCP_LIGHT_RADIUS_MM = 120.
RCP_SWITCH_RADIUS_MM = 100.
CONTROL_ROOM_TOLERANCE_MM = 1.
CONTROL_SYMBOL_CLEARANCE_MM = 25.
CONTROL_FLATTENING_MM = .25
CONTROL_BULGES = (.25, -.25, .125, -.125, .5, -.5, .0625, -.0625, .75, -.75, .03125, -.03125)
CONTROL_RECIPE = "source_room_symbolic_arc_v1"


def control_curve_vertices(
    start: Point, end: Point, boundary: Sequence[Point], *,
    protected_symbols: Sequence[tuple[Point, float]] = (),
) -> tuple[BulgedVertex, ...]:
    if (len(boundary) < 3 or not all(math.isfinite(value) for point in (start, end, *boundary) for value in point)
            or math.dist(start, end) <= 1e-6):
        raise ValueError("RCP_CONTROL_CURVE_INVALID_SOURCE")
    room = Polygon(boundary)
    if not room.is_valid or room.is_empty or room.area <= 0:
        raise ValueError("RCP_CONTROL_ROOM_POLYGON_INVALID")
    allowed = room.buffer(CONTROL_ROOM_TOLERANCE_MM)
    if not allowed.covers(ShapePoint(start)) or not allowed.covers(ShapePoint(end)):
        raise ValueError("RCP_CONTROL_ANCHOR_OUTSIDE_SOURCE_ROOM")
    if not all(math.isfinite(radius) and radius > 0 and all(math.isfinite(v) for v in point)
               for point, radius in protected_symbols):
        raise ValueError("RCP_CONTROL_SYMBOL_SOURCE_INVALID")

    def admitted(a: Point, b: Point) -> tuple[float, float] | None:
        for bulge in CONTROL_BULGES:
            entity = LWPolyline.new()
            entity.set_points([(*a, bulge), (*b, 0.)], format="xyb")
            ink = LineString([tuple(point)[:2] for point in make_path(entity).flattening(CONTROL_FLATTENING_MM)])
            if (allowed.covers(ink) and all(ink.distance(ShapePoint(point)) >= radius
                    + CONTROL_SYMBOL_CLEARANCE_MM + CONTROL_FLATTENING_MM for point, radius in protected_symbols)):
                return bulge, ink.length
        return None

    direct = admitted(start, end)
    if direct is not None:
        return ((*start, direct[0]), (*end, 0.))
    # Concave rooms use a finite source-bound graph, not a new raster/A* budget.
    nodes = sorted({start, end, *(tuple(point) for point in room.exterior.coords[:-1])})
    graph = nx.Graph()
    graph.add_nodes_from(nodes)
    for index, a in enumerate(nodes):
        for b in nodes[index+1:]:
            option = admitted(a, b)
            if option is not None:
                graph.add_edge(a, b, weight=option[1], forward_start=a, bulge=option[0])
    if not nx.has_path(graph, start, end):
        raise ValueError("RCP_CONTROL_CURVE_NEEDS_SOURCE_DETAIL")
    path = nx.shortest_path(graph, start, end, weight="weight")
    vertices = []
    for a, b in zip(path, path[1:], strict=False):
        edge = graph[a][b]
        vertices.append((*a, edge["bulge"] if edge["forward_start"] == a else -edge["bulge"]))
    vertices.append((*end, 0.))
    candidate = LWPolyline.new()
    candidate.set_points(vertices, format="xyb")
    if not LineString([tuple(point)[:2] for point in make_path(candidate).flattening(CONTROL_FLATTENING_MM)]).is_simple:
        raise ValueError("RCP_CONTROL_CURVE_SELF_INTERSECTION")
    return tuple(vertices)


DOOR_CONTROL_RECIPE = "source_room_door_clear_symbolic_v1"
DOOR_CONTROL_CLEARANCE_MM = 12.
CONTROL_ROUTING_GRID_MM = 65.


def saved_control_vertices(
    properties: Mapping[str, Any], controlled_id: str, start: Point, end: Point,
) -> tuple[BulgedVertex, ...] | None:
    """Read the same checked geometry from both projections; legacy Runs have no entry."""
    paths = properties.get("door_clear_control_paths")
    if not isinstance(paths, dict) or controlled_id not in paths:
        return None
    rows = paths[controlled_id]
    if not rows:
        return ()
    vertices = tuple((float(x), float(y), float(bulge)) for x, y, bulge in rows)
    if (len(vertices) < 2 or not all(math.isfinite(value) for row in vertices for value in row)
            or math.dist(vertices[0][:2], start) > .2 or math.dist(vertices[-1][:2], end) > .2):
        raise ValueError("RCP_SAVED_CONTROL_ANCHOR_MISMATCH")
    return vertices


def door_clear_control_vertices(
    start: Point, end: Point, boundary: Sequence[Point], *,
    sweeps: Sequence[BaseGeometry], protected_symbols: Sequence[tuple[Point, float]],
    relocate_light: bool = False,
) -> tuple[BulgedVertex, ...]:
    """Keep the original curved link when clear, otherwise find a path within the source room."""
    room = Polygon(boundary)
    exclusion = unary_union([sweep.buffer(DOOR_CONTROL_CLEARANCE_MM) for sweep in sweeps])
    allowed = prep(room.buffer(CONTROL_ROOM_TOLERANCE_MM).difference(exclusion))
    symbol_points = [(ShapePoint(point), radius) for point, radius in protected_symbols]

    def clear(line: LineString) -> bool:
        return allowed.covers(line) and all(
            line.distance(point) >= radius + CONTROL_SYMBOL_CLEARANCE_MM + CONTROL_FLATTENING_MM
            for point, radius in symbol_points
        )

    def curved_route(route: Sequence[Point]) -> tuple[BulgedVertex, ...]:
        # A door may block only the first arc. Test both bend directions and
        # recheck the entire projected path, including any grid detour.
        segments = sorted(range(len(route) - 1),
                          key=lambda i: math.dist(route[i], route[i + 1]), reverse=True)
        for index in segments:
            if math.dist(route[index], route[index + 1]) <= 1e-6:
                continue
            for bulge in CONTROL_BULGES:
                candidate = tuple((*point, bulge if i == index else 0.) for i, point in enumerate(route))
                entity = LWPolyline.new()
                entity.set_points(candidate, format="xyb")
                ink = LineString([tuple(p)[:2] for p in make_path(entity).flattening(CONTROL_FLATTENING_MM)])
                if ink.is_simple and clear(ink):
                    return candidate
        return ()

    target = ShapePoint(end)
    start_point = ShapePoint(start)
    if not allowed.covers(start_point):
        return ()
    goal_clear = allowed.covers(target) and (not sweeps or target.distance(exclusion) >= RCP_LIGHT_RADIUS_MM)
    if goal_clear:
        try:
            arc = control_curve_vertices(start, end, boundary, protected_symbols=protected_symbols)
        except ValueError:
            arc = ()
        if arc:
            entity = LWPolyline.new()
            entity.set_points(arc, format="xyb")
            if clear(LineString([tuple(p)[:2] for p in make_path(entity).flattening(CONTROL_FLATTENING_MM)])):
                return arc
        alternative = curved_route((start, end))
        if alternative:
            return alternative
    elif not relocate_light:
        return ()

    x0, y0, x1, y1 = room.bounds
    grid_mm = max(CONTROL_ROUTING_GRID_MM, math.sqrt((x1 - x0) * (y1 - y0) / 16000))
    inner = prep(room.buffer(-18).difference(exclusion.buffer(8)))
    # Batch the same GEOS predicates. Keep the insertion order of the scalar
    # traversal because NetworkX uses it to resolve equal-length paths.
    import shapely

    coordinates = {
        (i, j): (round(x0 + 29 + i * grid_mm, 1), round(y0 + 29 + j * grid_mm, 1))
        for i in range(1, math.ceil((x1 - x0) / grid_mm))
        for j in range(1, math.ceil((y1 - y0) / grid_mm))
    }
    if not coordinates:
        return ()
    inside = shapely.covers(inner.context, shapely.points(list(coordinates.values())))
    nodes = {key: pt for (key, pt), keep in zip(coordinates.items(), inside, strict=True) if keep}
    graph = nx.Graph()
    graph.add_nodes_from([start, *nodes.values()])
    edges: list[tuple[Point, Point]] = []

    def add_clear_edges() -> None:
        if not edges:
            return
        lines = shapely.linestrings(edges)
        valid = shapely.covers(allowed.context, lines)
        for symbol, radius in symbol_points:
            valid &= shapely.distance(lines, symbol) >= radius + CONTROL_SYMBOL_CLEARANCE_MM + CONTROL_FLATTENING_MM
        for (a, b), keep in zip(edges, valid, strict=True):
            if keep:
                graph.add_edge(a, b, weight=math.dist(a, b))
        edges.clear()

    for (i, j), point in nodes.items():
        for di, dj in ((1, 0), (0, 1), (1, 1), (1, -1)):
            other = nodes.get((i + di, j + dj))
            if other is not None:
                edges.append((point, other))
        if point != start:
            edges.append((start, point))
        if goal_clear and point != end:
            edges.append((end, point))
        if len(edges) >= 4096:
            add_clear_edges()
    add_clear_edges()
    lengths, paths = nx.single_source_dijkstra(graph, start, weight="weight")
    destination = end
    if end not in paths or not goal_clear:
        if not relocate_light:
            return ()
        light_area = prep(room.buffer(-160).difference(exclusion.buffer(RCP_LIGHT_RADIUS_MM)))
        feasible = [point for point in paths if point != start and light_area.covers(ShapePoint(point))
                    and math.dist(start, point) >= RCP_LIGHT_RADIUS_MM + RCP_SWITCH_RADIUS_MM
                    + 2 * CONTROL_SYMBOL_CLEARANCE_MM and all(
                        ShapePoint(point).distance(symbol) >= RCP_LIGHT_RADIUS_MM + radius + CONTROL_SYMBOL_CLEARANCE_MM
                        for symbol, radius in symbol_points)]
        if not feasible:
            return ()
        destination = min(feasible, key=lambda point: (math.dist(point, end), lengths[point], point))
    path = paths[destination]
    route = [path[0]]
    next_index = 0
    while next_index < len(path) - 1:
        next_index = max(index for index in range(next_index + 1, len(path))
                         if clear(LineString([route[-1], path[index]])))
        route.append(path[next_index])
    return curved_route(route)
