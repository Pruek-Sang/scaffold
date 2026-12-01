"""One source-frontage frame for local drawings and final WCS projection."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
import math
from typing import Any

from shapely.geometry import LineString, Point, Polygon

from app.services.generators.base import DXFSiteBoundaryInput
from app.services.generators.drawing_conventions import normalize_orientation


BEARINGS = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
LOCAL_NORMALS = {"NORTH": (0., 1.), "EAST": (1., 0.), "SOUTH": (0., -1.), "WEST": (-1., 0.)}


@dataclass(frozen=True)
class DrawingOrientation:
    orientation: str
    local_front_vector: tuple[float, float]
    frontage_edge: tuple[int, int] | None
    basis: str

    @property
    def building_rotation_deg(self) -> float:
        """Clockwise local-to-WCS rotation, including the actual frontage datum."""
        x, y = self.local_front_vector
        return (BEARINGS.index(self.orientation) * 45. + math.degrees(math.atan2(y, x)) - 90.) % 360.

    @property
    def north_arrow_deg(self) -> float:
        return (90. + self.building_rotation_deg) % 360.

    def facade_title(self, direction: str) -> str:
        x, y = LOCAL_NORMALS[direction]
        bearing = (math.degrees(math.atan2(x, y)) + self.building_rotation_deg) % 360.
        fx, fy = self.local_front_vector
        delta = (math.degrees(math.atan2(x, y) - math.atan2(fx, fy))) % 360.
        role = ("FRONT", "LEFT", "REAR", "RIGHT")[int((delta + 45.) // 90.) % 4]
        nearest = round(bearing / 45.)
        label = (BEARINGS[nearest % 8].upper() if abs(bearing - nearest * 45.) <= 1e-7
                 else f"BEARING {bearing:.6f} DEG")
        return f"{role} ELEVATION - {label}"


def resolve_drawing_orientation(
    orientation: str, site: DXFSiteBoundaryInput | Mapping[str, Any] | None = None,
) -> DrawingOrientation:
    """Select source access/frontage without moving any model coordinates."""
    normalized = normalize_orientation(orientation)
    payload = asdict(site) if isinstance(site, DXFSiteBoundaryInput) else site
    if not payload:
        return DrawingOrientation(normalized, (0., 1.), None, "legacy_positive_y")
    roads = payload.get("road_frontages") or []
    pairs = [(row["start_vertex_index"], row["end_vertex_index"]) for row in roads]
    if not pairs:
        pairs = list(payload.get("road_frontage_edges") or [])
    access = payload.get("access_points") or []
    if not pairs and not access:
        return DrawingOrientation(normalized, (0., 1.), None, "legacy_positive_y")
    vertices = [(float(p[0]), float(p[1])) for p in payload.get("vertices", [])]
    if len(vertices) < 3 or not all(math.isfinite(v) for p in vertices for v in p):
        raise ValueError("ORIENTATION_FRONTAGE_INVALID_BOUNDARY")
    polygon = Polygon(vertices)
    if not polygon.is_valid or polygon.area <= 0:
        raise ValueError("ORIENTATION_FRONTAGE_INVALID_BOUNDARY")
    boundary_pairs = {frozenset((i, (i + 1) % len(vertices))): (i, (i + 1) % len(vertices))
                      for i in range(len(vertices))}
    edges = set()
    for pair in pairs:
        if len(pair) != 2 or any(type(i) is not int for i in pair) or frozenset(pair) not in boundary_pairs:
            raise ValueError("ORIENTATION_FRONTAGE_INVALID_EDGE")
        edges.add(boundary_pairs[frozenset(pair)])
    selected = set()
    for row in access:
        point = Point(float(row["x_mm"]), float(row["y_mm"]))
        if not math.isfinite(point.x) or not math.isfinite(point.y):
            raise ValueError("ORIENTATION_FRONTAGE_INVALID_ACCESS")
        matches = {edge for edge in edges if LineString([vertices[i] for i in edge]).distance(point) <= .01}
        if not matches:
            raise ValueError("ORIENTATION_FRONTAGE_ACCESS_OFF_ROAD")
        selected.update(matches)
    if not access:
        selected = edges
    if len(selected) != 1:
        raise ValueError("ORIENTATION_FRONTAGE_AMBIGUOUS")
    edge, = selected
    first, second = (vertices[i] for i in edge)
    dx, dy = second[0] - first[0], second[1] - first[1]
    length = math.hypot(dx, dy)
    if length <= 0:
        raise ValueError("ORIENTATION_FRONTAGE_INVALID_EDGE")
    # A CCW polygon's interior is on each edge's left; outward is right.
    sign = 1. if polygon.exterior.is_ccw else -1.
    normal = (sign * dy / length, -sign * dx / length)
    return DrawingOrientation(normalized, normal, edge,
                              "source_access_frontage" if access else "source_single_frontage")
