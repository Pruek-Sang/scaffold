"""Where the house stands on its lot: side distances, column points to set out and the way in for the car.

Everything is read from the Run in millimetres from the lot corner. Nothing here is a survey.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from itertools import combinations
from typing import Any

from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import unary_union

SIDES = ("front", "rear", "left", "right")
XY = tuple[float, float]


def _roof_outlines(ancillary: Mapping[str, Any]) -> list[Polygon]:
    """Outline of each roof plane, from its solved shape or its stored corners."""
    shapes = []
    for plane in ancillary.get("roof_planes") or []:
        solved = (plane.get("properties") or {}).get("solved_geometry") or {}
        ring = [tuple(point[:2]) for point in solved.get("boundary_mm") or []]
        if not ring:
            rows = sorted((row for row in ancillary.get("roof_plane_boundary_vertices") or []
                           if str(row["roof_plane_id"]) == str(plane["id"])), key=lambda row: row["vertex_order"])
            ring = [(1000 * float(row["x_m"]), 1000 * float(row["y_m"])) for row in rows]
        if len(ring) >= 3:
            shapes.append(Polygon(ring))
    return shapes


def _line(wall: Mapping[str, Any]) -> LineString:
    return LineString([(1000 * float(wall[f"{end}_x_m"]), 1000 * float(wall[f"{end}_y_m"])) for end in ("start", "end")])


def _walls(walls: Sequence[Mapping[str, Any]]) -> Any:
    return unary_union([_line(wall).buffer(500 * float(wall["thickness_m"]), cap_style="square") for wall in walls])


def _distances(lot: tuple[float, float, float, float], shape: Any) -> dict[str, float]:
    x0, y0, x1, y1 = shape.bounds
    return {side: round(value, 1) for side, value in
            zip(SIDES, (y0 - lot[1], lot[3] - y1, x0 - lot[0], lot[2] - x1), strict=True)}


def _corner_columns(columns: Sequence[Mapping[str, Any]], origin: XY) -> list[dict[str, Any]]:
    """Columns at the outer corners of the frame, anticlockwise from the front left."""
    names = {(round(1000 * float(row["x_m"]), 1), round(1000 * float(row["y_m"]), 1)): str(row.get("column_label") or "")
             for row in columns}
    hull = MultiPoint(list(names)).convex_hull
    if hull.geom_type != "Polygon":
        return []
    ring = [tuple(point) for point in Polygon(hull).exterior.coords[:-1]]
    if Polygon(ring).exterior.is_ccw is False:
        ring.reverse()
    first = min(range(len(ring)), key=lambda index: (ring[index][1], ring[index][0]))
    return [{"point": f"S{number}", "column": names[point], "x_mm": round(point[0] - origin[0], 1),
             "y_mm": round(point[1] - origin[1], 1)}
            for number, point in enumerate(ring[first:] + ring[:first], 1)]


def align_site_access(site: Any, floors: Sequence[Any]) -> None:
    """Put the drafted driveway marker on the road in front of the parking opening.

    A marker someone supplied, or one that would change to the wrong half of the frontage, stays.
    """
    ground = next((floor for floor in floors if floor.floor_number == 1), None)
    if site is None or ground is None:
        return
    openings = [row for row in ground.openings if row.get("opening_subtype") == "vehicle_open_front"]
    markers = [row for row in site.access_points or [] if row.get("feature_type") == "driveway_candidate"]
    if len(openings) != 1 or len(markers) != 1 or markers[0].get("source_status") != "derived_preliminary":
        return
    opening, marker = openings[0], markers[0]
    wall = next((row for row in ground.wall_segments
                 if str(row["id"]) == str(opening.get("host_wall_segment_id"))), None)
    xs = [float(vertex[0]) for vertex in site.vertices]
    front = min(float(vertex[1]) for vertex in site.vertices)
    if wall is None or marker.get("y_mm") is None or abs(float(marker["y_mm"]) - front) > 1:
        return
    ends = [(float(wall[f"{end}_x_mm"]), float(wall[f"{end}_y_mm"])) for end in ("start", "end")]
    if abs(ends[0][1] - ends[1][1]) > 1 or min(ends)[1] <= front:
        return
    middle = LineString(ends).interpolate(
        float(opening["position_along_wall_mm"]) + float(opening["width_mm"]) / 2).x
    centre, side = (min(xs) + max(xs)) / 2, marker.get("requested_side_from_road")
    if not min(xs) <= middle <= max(xs) or (side == "left" and middle > centre) or (side == "right" and middle < centre):
        return
    marker["x_mm"] = round(middle, 1)
    marker["source_ref"] = {**(marker.get("source_ref") or {}), "aligned_to_opening_id": str(opening["id"])}


def site_setting_out(
    geometry: Mapping[str, Any], entry: Sequence[tuple[str, Polygon]], ground_mm: float, site: Any,
) -> dict[str, Any] | None:
    """None when the lot is not a plain rectangle with its road along the front edge."""
    ring = [(float(x), float(y)) for x, y in site.vertices]
    if len(ring) < 3 or not Polygon(ring).is_valid:
        return None
    lot = Polygon(ring).bounds
    if not Polygon(ring).equals(box(*lot)):
        return None
    edges = [(row["start_vertex_index"], row["end_vertex_index"]) for row in site.road_frontages or []]
    edges = edges or [tuple(edge) for edge in site.road_frontage_edges or []]
    if len(edges) != 1 or any(abs(ring[index][1] - lot[1]) > 1 for index in edges[0]):
        return None
    floor = min(geometry["floors"], key=lambda row: row["floor_number"])
    ground_walls = [wall for wall in geometry["walls"] if str(wall["floor_id"]) == str(floor["id"])]
    ancillary = geometry.get("ancillary_geometry") or {}
    columns = [row for row in ancillary.get("columns_v2") or [] if int(row["floor_number"]) == int(floor["floor_number"])]
    if not ground_walls or not columns:
        return None
    walls, roof = _walls(geometry["walls"]), unary_union(_roof_outlines(ancillary))
    points = _corner_columns(columns, (lot[0], lot[1]))
    rules = dict(site.setback_rules or {})
    clear: dict[str, dict[str, float]] = {"wall": _distances(lot, walls)}
    if not roof.is_empty:
        clear["eave"] = _distances(lot, roof)
    if entry:
        front = unary_union([shape for _kind, shape in entry])
        clear["entry"] = {"front": _distances(lot, front)["front"]}
    limits = {side: 1000 * float(rules[f"{side}_m"]) for side in SIDES if rules.get(f"{side}_m") is not None}
    over = [{"part": part, "side": side, "clear_mm": value, "rule_mm": limits[side]}
            for part, sides in clear.items() for side, value in sides.items()
            if side in limits and value < limits[side] - 0.5]
    drives = []
    hosts = {str(wall["id"]): wall for wall in ground_walls}
    level = 1000 * float(floor["level_z_m"])
    for opening in geometry["openings"]:
        wall = hosts.get(str(opening["wall_segment_id"]))
        if wall is None or opening.get("opening_subtype") != "vehicle_open_front":
            continue
        axis, start = _line(wall), 1000 * float(opening["position_along_wall_m"])
        xs = sorted(axis.interpolate(value).x for value in (start, start + 1000 * float(opening["width_m"])))
        face = min(axis.coords[0][1], axis.coords[1][1]) - 500 * float(wall["thickness_m"])
        if abs(axis.coords[0][1] - axis.coords[1][1]) > 1 or face <= lot[1]:
            continue
        lane, run, rise = box(xs[0], lot[1], xs[1], face), face - lot[1], level - ground_mm
        drives.append({
            "opening_id": str(opening["id"]), "x_mm": [round(x, 1) for x in xs], "y_mm": [lot[1], round(face, 1)],
            "width_mm": round(xs[1] - xs[0], 1), "length_mm": round(run, 1), "rise_mm": round(rise, 1),
            "slope_percent": round(100 * rise / run, 1),
            "entry_overlap": any(lane.intersection(shape).area > 1 for _kind, shape in entry),
            "services_in_lane": [str(row["feature_id"]) for row in site.utility_connections or []
                                 if row.get("x_mm") is not None and lane.buffer(1).covers(Point(row["x_mm"], row["y_mm"]))],
        })
    # Doorways and open sides leave a gap in the drawn wall. Glazing does not.
    gaps = []
    for opening in geometry["openings"]:
        wall = hosts.get(str(opening["wall_segment_id"]))
        if wall is None or opening["opening_type"] == "window":
            continue
        axis, start = _line(wall), 1000 * float(opening["position_along_wall_m"])
        span = LineString([axis.interpolate(start), axis.interpolate(start + 1000 * float(opening["width_m"]))])
        gaps.append(span.buffer(500 * float(wall["thickness_m"]) + 1, cap_style="flat"))
    turn = None
    if len(points) > 1:
        a, b = points[0], points[1]
        turn = round(math.degrees(math.atan2(b["y_mm"] - a["y_mm"], b["x_mm"] - a["x_mm"])), 2) + 0.0
    return {
        "schema": "scaffold.site_setting_out/1", "lot_mm": [round(value, 1) for value in lot],
        "clear_mm": clear, "rule_mm": limits, "over_rule": over, "points": points,
        "checks_mm": {f"{a['point']}-{b['point']}": round(math.dist((a["x_mm"], a["y_mm"]), (b["x_mm"], b["y_mm"])))
                      for a, b in combinations(points, 2)},
        "drives": drives, "floor_level_mm": round(level, 1), "ground_level_mm": round(ground_mm, 1),
        "turn_deg": turn,
        "walls": _walls(ground_walls).difference(unary_union(gaps)), "roof": roof, "source_status": "LOCAL_DRAFT_NOT_SURVEYED",
    }
