"""Preliminary wall finish areas from frozen wall and opening geometry."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from typing import Any

from shapely.geometry import box
from shapely.ops import unary_union


GEOMETRY_TOLERANCE_M = 1e-6


@dataclass(frozen=True)
class WallBasis:
    start: tuple[float, float]
    end: tuple[float, float]
    length: float
    height: float

    def project(self, point: tuple[float, float]) -> tuple[float, float]:
        """Return signed distance along and perpendicular to the source wall."""
        ux = (self.end[0] - self.start[0]) / self.length
        uy = (self.end[1] - self.start[1]) / self.length
        dx, dy = point[0] - self.start[0], point[1] - self.start[1]
        return dx * ux + dy * uy, dx * uy - dy * ux


def _number(value: Any) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Finite geometry measurement required.")
    return float(value)


def _indexed_rows(geometry: dict[str, Any], name: str) -> dict[str, dict[str, Any]]:
    rows = geometry.get(name)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"Wall takeoff {name} inventory is invalid.")
    indexed = {str(row.get("id") or ""): row for row in rows}
    if "" in indexed or len(rows) != len(indexed):
        raise ValueError(f"Wall takeoff {name} IDs are missing or duplicated.")
    return indexed


def _separate_wall_clearance(
    wall: dict[str, Any],
    adjacent: dict[str, Any],
    offsets: tuple[float, float],
    openings: dict[str, list[dict[str, Any]]],
    rooms: dict[str, dict[str, Any]],
) -> float | None:
    first, second = offsets
    if abs(first - second) > GEOMETRY_TOLERANCE_M:
        return None
    try:
        widths = [_number(row.get("thickness_m")) for row in (wall, adjacent)]
    except ValueError:
        return None
    clearance = min(abs(first), abs(second)) - sum(widths) / 2
    if min(widths) <= 0 or clearance <= GEOMETRY_TOLERANCE_M:
        return None

    for source, other in ((wall, adjacent), (adjacent, wall)):
        for opening in openings.get(str(source["id"]), ()):
            destination = str(opening.get("connects_to_room_id") or "")
            # CAD also projects apertures along the declared edge. If the
            # model draws a cut here or its connection is unknown, withhold it.
            if (source.get("adjacent_wall_segment_id") == other["id"]
                    or destination == other.get("room_id")
                    or rooms.get(destination, {}).get("floor_id") != source["floor_id"]):
                return None
    return clearance


def wall_surface_takeoff(geometry: Any, *, lineage: dict[str, str]) -> dict[str, Any] | None:
    """Measure each declared face once and deduct the union of sourced apertures."""
    if not isinstance(geometry, dict) or geometry.get("schema") != "scaffold.architecture_geometry_snapshot/2":
        return None
    for key, identifier in lineage.items():
        if str(geometry.get(key) or "") != identifier:
            raise ValueError(f"Wall takeoff {key} differs from the export Run.")

    walls = _indexed_rows(geometry, "walls")
    rooms = _indexed_rows(geometry, "rooms")
    openings = _indexed_rows(geometry, "openings")
    floors = _indexed_rows(geometry, "floors")
    bases: dict[str, WallBasis] = {}
    findings: dict[str, set[str]] = defaultdict(set)
    neighbours: dict[str, set[str]] = defaultdict(set)
    hosted: dict[str, list[tuple[str, tuple[float, float, float, float]]]] = defaultdict(list)
    raw_hosted: dict[str, list[dict[str, Any]]] = defaultdict(list)
    separations: dict[tuple[str, str], float] = {}
    unbound_openings: list[str] = []

    for wall_id, row in walls.items():
        try:
            start = (_number(row.get("start_x_m")), _number(row.get("start_y_m")))
            end = (_number(row.get("end_x_m")), _number(row.get("end_y_m")))
            length = math.dist(start, end)
            height = _number(row.get("height_m"))
        except ValueError:
            findings[wall_id].add("Wall dimensions incomplete")
            continue
        if not math.isfinite(length * height) or min(length, height) <= GEOMETRY_TOLERANCE_M:
            findings[wall_id].add("Wall dimensions invalid")
            continue
        floor = floors.get(str(row.get("floor_id")))
        room = rooms.get(str(row.get("room_id")))
        if floor is None or room is None or str(room.get("floor_id")) != str(row.get("floor_id")):
            findings[wall_id].add("Room or floor source incomplete")
        bases[wall_id] = WallBasis(start, end, length, height)

    for opening_id, row in openings.items():
        host = str(row.get("wall_segment_id") or "")
        if host not in walls:
            unbound_openings.append(opening_id)
            continue
        raw_hosted[host].append(row)
        basis = bases.get(host)
        try:
            left = _number(row.get("position_along_wall_m"))
            width = _number(row.get("width_m"))
            bottom = _number(row.get("sill_height_m"))
            height = _number(row.get("height_m"))
        except ValueError:
            findings[host].add(f"Opening {opening_id} dimensions incomplete")
            continue
        right, top = left + width, bottom + height
        if (basis is None or left < 0 or bottom < 0 or width <= 0 or height <= 0
                or right > basis.length + GEOMETRY_TOLERANCE_M or top > basis.height + GEOMETRY_TOLERANCE_M
                or any(str(row.get(key)) != str(walls[host].get(key)) for key in ("floor_id", "room_id"))):
            findings[host].add(f"Opening {opening_id} does not fit its source wall")
            continue
        hosted[host].append((opening_id, (left, bottom, min(right, basis.length), min(top, basis.height))))

    for wall_id, row in walls.items():
        adjacent = str(row.get("adjacent_wall_segment_id") or "")
        if not adjacent:
            continue
        basis, other = bases.get(wall_id), bases.get(adjacent)
        if (wall_id == adjacent or basis is None or other is None
                or str(row.get("floor_id")) != str(walls[adjacent].get("floor_id"))
                or str(row.get("room_id")) == str(walls[adjacent].get("room_id"))):
            findings[wall_id].add("Adjacent wall source incomplete")
            continue
        first, offset_a = basis.project(other.start)
        second, offset_b = basis.project(other.end)
        overlap = min(basis.length, max(first, second)) - max(0.0, min(first, second))
        if max(abs(offset_a), abs(offset_b)) > GEOMETRY_TOLERANCE_M or overlap <= GEOMETRY_TOLERANCE_M:
            clearance = _separate_wall_clearance(row, walls[adjacent], (offset_a, offset_b), raw_hosted, rooms)
            if overlap > GEOMETRY_TOLERANCE_M and clearance is not None:
                wall_pair = (min(wall_id, adjacent), max(wall_id, adjacent))
                separations[wall_pair] = round(clearance, 6)
                continue
            findings[wall_id].add("Adjacent wall alignment unresolved")
            findings[adjacent].add("Adjacent wall alignment unresolved")
            continue
        neighbours[wall_id].add(adjacent)
        neighbours[adjacent].add(wall_id)

    rows = []
    for wall_id, row in sorted(walls.items()):
        basis = bases.get(wall_id)
        cuts = dict(hosted[wall_id])
        if basis is not None:
            for adjacent in sorted(neighbours[wall_id]):
                other = bases[adjacent]
                a, _ = basis.project(other.start)
                b, _ = basis.project(other.end)
                direction = (b - a) / other.length
                for opening_id, (left, bottom, right, top) in hosted[adjacent]:
                    projected_start, projected_end = sorted((a + left * direction, a + right * direction))
                    bounds = (max(0.0, projected_start), bottom, min(basis.length, projected_end), min(basis.height, top))
                    if bounds[2] - bounds[0] > GEOMETRY_TOLERANCE_M and bounds[3] > bounds[1]:
                        cuts[opening_id] = bounds
        issues = set(findings[wall_id])
        if any(any(item.startswith("Opening ") for item in findings[other]) for other in neighbours[wall_id]):
            issues.add("Adjacent opening source incomplete")
        gross = basis.length * basis.height if basis is not None else None
        opening_area = unary_union([box(*bounds) for bounds in cuts.values()]).area
        net = round(max(0.0, gross - opening_area), 6) if gross is not None and not issues and not unbound_openings else None
        room = rooms.get(str(row.get("room_id")), {})
        face_codes = [("Room side", row.get("finish_interior"))]
        if row.get("is_exterior") is True:
            face_codes.append(("Exterior side", row.get("finish_exterior")))
        for face, finish in face_codes:
            rows.append({
                "wall_id": wall_id,
                "room": str(room.get("name") or "Room source missing"),
                "floor_number": floors.get(str(row.get("floor_id")), {}).get("floor_number"),
                "face": face,
                "wall_type_code": row.get("wall_type_code"),
                "finish_code": finish,
                "price_status": "UNPRICED" if net is not None else "NEEDS_EVIDENCE",
                "gross_area_m2": round(gross, 6) if gross is not None else None,
                "opening_area_m2": round(opening_area, 6),
                "net_area_m2": net,
                "opening_ids": sorted(cuts),
                "source_status": row.get("status"),
                "findings": sorted(issues),
            })
    return {
        "schema": "scaffold.wall_surface_takeoff/1",
        "scope": "nominal_wall_face_area_unpriced",
        "source_geometry_sha256": sha256(json.dumps(geometry, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "rows": rows,
        "unbound_opening_ids": sorted(unbound_openings),
        "separate_wall_links": [{"wall_ids": list(pair), "face_clearance_m": clearance}
                                for pair, clearance in sorted(separations.items())],
    }
