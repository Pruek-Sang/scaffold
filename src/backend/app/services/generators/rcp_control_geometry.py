"""Deterministic source-contained symbolic switch controls, not cable routing."""

import math
from typing import Sequence

from ezdxf.entities import LWPolyline
from ezdxf.path import make_path
import networkx as nx
from shapely.geometry import LineString, Point as ShapePoint, Polygon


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
