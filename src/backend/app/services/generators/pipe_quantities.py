"""Floor takeoff for the printed sanitary route register. No purchase allowance."""

import math
from typing import Any


def floor_span(floor: Any, start: Any, end: Any) -> tuple[int, int]:
    """Single-floor routes acquire explicit endpoints when read from storage."""
    for value in (start, end, floor):
        if value is not None and type(value) is not int:
            raise ValueError("Sanitary floor references must be integers")
    if start is None and end is None and isinstance(floor, int):
        return floor, floor
    if not isinstance(start, int) or not isinstance(end, int):
        raise ValueError("Sanitary route needs two assigned endpoints")
    if floor is not None and floor not in (start, end):
        raise ValueError("Sanitary route is assigned to a different floor")
    return start, end


def takeoff_floor(row: dict[str, Any]) -> int:
    return min(floor_span(row.get("floor"), row.get("from_floor"), row.get("to_floor")))


def route_quantities(register: dict[str, Any]) -> dict[tuple[int, str, int, str], tuple[int, float]]:
    """Group rounded XYZ axes once. Withhold summaries from legacy XY registers."""
    if not register.get("designed_terminal"):
        return {}
    axes: dict[tuple[int, str, int, str], list[float]] = {}
    seen: set[str] = set()
    for row in register["rows"]:
        identity = row["segment_id"]
        length = row.get("length_m")
        if (not identity or identity in seen or row.get("length_basis") != "source_xyz_centerline"
                or row.get("missing_z") != 0 or type(length) not in (int, float)
                or not math.isfinite(length) or length <= 0):
            raise ValueError(f"Incomplete or duplicate sanitary XYZ axis {identity}")
        seen.add(identity)
        key = takeoff_floor(row), row["system"], row["diameter_mm"], row["slope"] or "—"
        axes.setdefault(key, []).append(length)
    return {key: (len(values), round(math.fsum(values), 3)) for key, values in sorted(axes.items())}


def wall_crossings(
    geometry: dict[str, Any], routes: dict[str, list[tuple[float, float, float]]],
) -> list[dict[str, Any]]:
    """Intersect plan axes and interpolate the saved level. These are review points, not holes."""
    from itertools import pairwise

    from shapely.geometry import LineString, Point

    floors = {str(r["id"]): r for r in geometry["floors"]}
    openings: dict[str, list[dict[str, Any]]] = {}
    for item in geometry.get("openings", []):
        host = str(item.get("wall_segment_id") or item.get("host_wall_segment_id"))
        openings.setdefault(host, []).append(item)
    walls = []
    for wall in geometry["walls"]:
        floor = floors[str(wall["floor_id"])]
        axis = LineString([(wall["start_x_m"], wall["start_y_m"]), (wall["end_x_m"], wall["end_y_m"])])
        base = float(floor["level_z_m"])
        top = base + float(wall["height_m"])
        if not axis.is_valid or not math.isfinite(top) or not top > base:
            raise ValueError("Invalid source wall for the sanitary review")
        walls.append((str(wall["id"]), floor["floor_number"], base, top, axis))

    hits: dict[tuple[Any, ...], dict[str, Any]] = {}
    for pipe, points in sorted(routes.items()):
        if len(points) < 2 or not all(type(v) in (int, float) and math.isfinite(v)
                                      for p in points for v in p):
            raise ValueError(f"Unmeasured pipe in wall review: {pipe}")
        for a, b in pairwise(points):
            upright = a[:2] == b[:2]
            leg = Point(a[:2]) if upright else LineString([a[:2], b[:2]])
            for host_id, level, base, top, axis in walls:
                if max(a[2], b[2]) < base or min(a[2], b[2]) > top or not leg.intersects(axis):
                    continue
                crossing = leg.intersection(axis)
                if upright or crossing.length > 0:
                    # Mark the middle of the overlap inside this storey, even
                    # for a sloping segment which crosses a floor datum.
                    lo, hi = (0., 1.) if upright else sorted(
                        leg.project(Point(p), normalized=True) for p in crossing.coords
                    )
                    if a[2] != b[2]:
                        zmin, zmax = sorted((z - a[2]) / (b[2] - a[2]) for z in (base, top))
                        lo, hi = max(lo, zmin), min(hi, zmax)
                    if lo > hi:
                        continue
                    fraction, kind = (lo + hi) / 2, "along"
                else:
                    fraction = leg.project(crossing, normalized=True)
                    kind = "wall" if leg.crosses(axis) else "contact"
                x, y, z = (u + fraction * (v - u) for u, v in zip(a, b, strict=True))
                if not base <= z <= top:
                    continue
                if kind == "wall":
                    station = axis.project(Point(x, y))
                    for opening in openings.get(host_id, []):
                        sill = opening.get("sill_height_m")
                        start = opening.get("position_along_wall_m")
                        if (sill is not None and start is not None
                                and start < station < start + opening["width_m"]
                                and sill < z - base < sill + opening["height_m"]):
                            kind = "opening"
                            break
                # A shared wall may have two oppositely oriented room edges.
                key = (pipe, level, round(x, 6), round(y, 6), round(z, 6))
                hit = hits.setdefault(key, dict(pipe=pipe, level=level, x=x, y=y, z=z, kind=kind, walls=[]))
                if host_id not in hit["walls"]:
                    hit["walls"].append(host_id)
                if kind == "opening" or (kind == "wall" and hit["kind"] == "contact"):
                    hit["kind"] = kind
    return list(hits.values())
