"""Source-owned ground-room coverage, not an inferred complete building/slab."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math
from typing import Any

from shapely import normalize, polygonize_full, union_all
from shapely.errors import GEOSException
from shapely.geometry import LineString, Polygon

Point = tuple[float, float]


@dataclass(frozen=True)
class FootprintRegion:
    exterior_m: tuple[Point, ...]
    holes_m: tuple[tuple[Point, ...], ...]
    label_point_m: Point


@dataclass(frozen=True)
class SiteFootprintModel:
    floor_id: str | None = None
    floor_number: int | None = None
    regions: tuple[FootprintRegion, ...] = ()
    source_room_ids: tuple[str, ...] = ()
    source_boundary_ids: tuple[str, ...] = ()
    source_wall_ids: tuple[str, ...] = ()
    gaps: tuple[str, ...] = ()
    basis: str = "ground_floor_room_boundaries_not_complete_building"


class FootprintSourceError(ValueError):
    """A specific source defect that must remain visible, never repaired by fill."""


def _rows(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    rows = data.get(key, [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise FootprintSourceError(f"FP_INVALID_ROWS:{key}")
    return rows


def _id(row: dict[str, Any], key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip() or value == "None":
        raise FootprintSourceError(f"FP_MISSING_ID:{key}")
    return value


def _number(row: dict[str, Any], key: str) -> float:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)) or not math.isfinite(value):
        raise FootprintSourceError(f"FP_NONFINITE_OR_MISSING_NUMBER:{key}")
    return float(value)


def simple_region(points: list[Point]) -> FootprintRegion:
    """Validate an explicitly ordered legacy ring; never sort or mend endpoints."""
    if len(points) < 3 or any(not all(math.isfinite(v) for v in point) for point in points):
        raise FootprintSourceError("FP_INVALID_LEGACY_RING")
    polygon = Polygon(points)
    if not polygon.is_valid or polygon.area <= 0:
        raise FootprintSourceError("FP_INVALID_LEGACY_RING")
    return _region(normalize(polygon))


def _region(polygon: Polygon) -> FootprintRegion:
    point = polygon.representative_point()
    return FootprintRegion(tuple(polygon.exterior.coords)[:-1],
        tuple(sorted(tuple(ring.coords)[:-1] for ring in polygon.interiors)), (point.x, point.y))


def legacy_vertices(model: SiteFootprintModel) -> list[Point]:
    """Old consumers cannot express holes/components; never flatten those away."""
    if len(model.regions) == 1 and not model.regions[0].holes_m:
        return list(model.regions[0].exterior_m)
    return []


def build_site_footprint(data: dict[str, Any]) -> SiteFootprintModel:
    floor_id, floor_number = None, None
    try:
        floors: dict[str, int] = {}
        for row in _rows(data, "floors"):
            identity = _id(row, "id")
            number = _number(row, "floor_number")
            if not number.is_integer() or identity in floors or int(number) in floors.values():
                raise FootprintSourceError("FP_AMBIGUOUS_FLOOR")
            floors[identity] = int(number)
        if not floors:
            raise FootprintSourceError("FP_FLOOR_SOURCE_MISSING")
        floor_id = min(floors, key=lambda key: floors[key])
        floor_number = floors[floor_id]
        groups: dict[str, list[dict[str, Any]]] = {}
        owner_floors: dict[str, str] = {}
        seen: set[str] = set()
        for row in _rows(data, "room_boundary_vertices"):
            owner, owner_floor, identity = _id(row, "room_id"), _id(row, "floor_id"), _id(row, "id")
            if owner_floor not in floors or owner_floors.get(owner, owner_floor) != owner_floor or identity in seen:
                raise FootprintSourceError("FP_BOUNDARY_OWNERSHIP_CONFLICT")
            owner_floors[owner] = owner_floor
            seen.add(identity)
            if owner_floor == floor_id:
                groups.setdefault(owner, []).append(row)
        inventory = _rows(data, "rooms")
        if inventory:
            room_owners: dict[str, str] = {}
            for row in inventory:
                owner, owner_floor = _id(row, "id"), _id(row, "floor_id")
                if owner in room_owners or owner_floor not in floors:
                    raise FootprintSourceError("FP_ROOM_OWNERSHIP_CONFLICT")
                room_owners[owner] = owner_floor
            if any(room_owners.get(owner) != level for owner, level in owner_floors.items()):
                raise FootprintSourceError("FP_BOUNDARY_ROOM_INVENTORY_CONFLICT")
            if set(groups) != {key for key, value in room_owners.items() if value == floor_id}:
                raise FootprintSourceError("FP_GROUND_ROOM_BOUNDARY_MISSING")
        if not groups:
            raise FootprintSourceError("FP_GROUND_ROOM_BOUNDARY_MISSING")
        polygons: list[Polygon] = []
        boundary_ids: list[str] = []
        for owner in sorted(groups):
            rows = groups[owner]
            orders = [_number(row, "vertex_order") for row in rows]
            if (len(rows) < 3 or any(not order.is_integer() for order in orders)
                    or len(set(orders)) != len(rows)
                    or sorted(orders) != list(range(int(min(orders)), int(min(orders))+len(rows)))):
                raise FootprintSourceError("FP_BOUNDARY_VERTEX_ORDER")
            rows = sorted(rows, key=lambda row: row["vertex_order"])
            if any(row.get("is_arc_midpoint") for row in rows):
                raise FootprintSourceError("FP_CURVED_BOUNDARY_UNSUPPORTED")
            polygon = Polygon([(_number(row, "x_m"), _number(row, "y_m")) for row in rows])
            if not polygon.is_valid or polygon.area <= 0:
                raise FootprintSourceError(f"FP_INVALID_ROOM_RING:{owner}")
            polygons.append(polygon)
            boundary_ids.extend(_id(row, "id") for row in rows)
        coverage = normalize(union_all(polygons))
        if coverage.is_empty or not coverage.is_valid or coverage.geom_type not in ("Polygon", "MultiPolygon"):
            raise FootprintSourceError("FP_INVALID_COVERAGE")
        components = [coverage] if isinstance(coverage, Polygon) else list(coverage.geoms)
        regions = tuple(sorted((_region(polygon) for polygon in components), key=lambda region: region.exterior_m))

        lines, wall_ids = [], []
        for row in _rows(data, "wall_segments"):
            if _id(row, "floor_id") != floor_id:
                continue
            wall_ids.append(_id(row, "id"))
            if row.get("is_exterior"):
                lines.append(LineString([(_number(row, "start_x_m"), _number(row, "start_y_m")),
                    (_number(row, "end_x_m"), _number(row, "end_y_m"))]))
        gaps = ["FP_NON_ROOM_FLOOR_SURFACE_GAP"]
        # Closed linework is evidence, not permission to join dangling walls.
        if lines:
            enclosed, cuts, dangles, invalid = polygonize_full(lines)
            if (enclosed.is_empty or not cuts.is_empty or not dangles.is_empty or not invalid.is_empty
                    or not union_all(list(enclosed.geoms)).equals(coverage)):
                gaps.append("FP_WALL_ENCLOSURE_SOURCE_GAP")
        else:
            gaps.append("FP_WALL_ENCLOSURE_SOURCE_GAP")
        return SiteFootprintModel(floor_id, floor_number, regions, tuple(sorted(groups)),
            tuple(sorted(boundary_ids)), tuple(sorted(wall_ids)), tuple(sorted(gaps)))
    except FootprintSourceError as exc:
        return SiteFootprintModel(floor_id=floor_id, floor_number=floor_number, gaps=(str(exc),))
    except GEOSException as exc:
        return SiteFootprintModel(floor_id=floor_id, floor_number=floor_number,
            gaps=(f"FP_TOPOLOGY_ENGINE_ERROR:{type(exc).__name__}:{exc}",))
