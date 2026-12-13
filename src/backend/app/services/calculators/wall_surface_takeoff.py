"""Preliminary wall finish areas from frozen wall and opening geometry."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from typing import Any

from shapely.geometry import LineString, box
from shapely.geometry.base import BaseGeometry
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

    def strip(self, left: float, right: float, thickness: float) -> BaseGeometry:
        dx = (self.end[0] - self.start[0]) / self.length
        dy = (self.end[1] - self.start[1]) / self.length
        return LineString([
            (self.start[0] + dx * distance, self.start[1] + dy * distance)
            for distance in (left, right)
        ]).buffer(thickness / 2, cap_style=2)


@dataclass(frozen=True)
class WallPrism:
    height: float
    footprint: BaseGeometry
    apertures: tuple[tuple[float, float, BaseGeometry], ...]


def _measure_wall_prisms(prisms: list[WallPrism]) -> tuple[float, float, float]:
    """Integrate the union of solid footprints between changes in vertical geometry."""
    breaks = {0.0, *(prism.height for prism in prisms)}
    for prism in prisms:
        for bottom, top, _ in prism.apertures:
            breaks.update((bottom, top))

    gross_volume = net_volume = 0.0
    boundaries = sorted(breaks)
    for bottom, top in zip(boundaries, boundaries[1:]):
        level = (bottom + top) / 2
        active = [prism for prism in prisms if level < prism.height]
        full = unary_union([prism.footprint for prism in active])
        remaining = unary_union([
            prism.footprint.difference(unary_union([
                region for start, end, region in prism.apertures if start < level < end
            ]))
            for prism in active
        ])
        gross_volume += full.area * (top - bottom)
        net_volume += remaining.area * (top - bottom)
    net_volume = min(net_volume, gross_volume)
    return round(gross_volume, 6), round(gross_volume - net_volume, 6), round(net_volume, 6)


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


def _uncut_overlap(
    pair: tuple[str, str],
    walls: dict[str, dict[str, Any]],
    bases: dict[str, WallBasis],
    neighbours: dict[str, set[str]],
    hosted: dict[str, list[tuple[str, tuple[float, float, float, float]]]],
    openings: dict[str, dict[str, Any]],
) -> float | None:
    """Recognise a solid union at a single 0.0001 m source-grid step, never an aligned host."""
    first, second = pair
    a, b = walls[first], walls[second]
    if a.get("adjacent_wall_segment_id") != second or b.get("adjacent_wall_segment_id") != first:
        return None
    if any(wall.get("source") != "ai" or wall.get("status") != "preliminary"
           or wall.get("wall_type_code") != "wall_brick_150_nonbearing"
           or wall.get("is_structural") is not False or wall.get("thickness_m") != .15
           or wall.get("source_geometry_design_run_id") is not None for wall in (a, b)):
        return None
    left, right = bases[first], bases[second]
    if left.height != right.height:
        return None
    # Only axis-aligned source coordinates on this exact grid are eligible.
    from decimal import Decimal

    for axis in (0, 1):
        if left.start[axis] == left.end[axis] and right.start[axis] == right.end[axis]:
            coords = [Decimal(str(w.start[axis])) for w in (left, right)]
            if any(x != x.quantize(Decimal(".0001")) for x in coords) or abs(coords[0] - coords[1]) != Decimal(".0001"):
                return None
            break
    else:
        return None
    common = left.strip(0, left.length, .15).intersection(right.strip(0, right.length, .15))
    if common.area <= 0:
        return None
    # Never infer an opening across the offset. Check the whole connected cut inventory.
    for owner in pair:
        for host in {owner, *neighbours[owner]}:
            basis = bases[host]
            for opening_id, (start, _, end, _) in hosted[host]:
                if basis.strip(start, end, .15).intersects(common):
                    return None
                if host == owner:
                    destination = openings[opening_id].get("connects_to_room_id")
                    if not destination or not any(
                        walls[key].get("room_id") == destination
                        and bases[key].strip(0, bases[key].length, .15).buffer(GEOMETRY_TOLERANCE_M).covers(
                            basis.strip(start, end, .15)
                        )
                        for key in neighbours[host]
                    ):
                        return None
    return .0001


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
    offset_pairs: set[tuple[str, str]] = set()
    unions: list[dict[str, Any]] = []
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
            offset_pairs.add((min(wall_id, adjacent), max(wall_id, adjacent)))
            continue
        neighbours[wall_id].add(adjacent)
        neighbours[adjacent].add(wall_id)

    for pair in sorted(offset_pairs):
        offset = _uncut_overlap(pair, walls, bases, neighbours, hosted, openings)
        if offset is None:
            for member in pair:
                findings[member].add("Adjacent wall alignment unresolved")
        else:
            unions.append({"wall_ids": list(pair), "axis_offset_m": offset, "basis": "uncut_prism_union"})

    rows = []
    floor_prisms: dict[str, list[WallPrism]] = defaultdict(list)
    volume_wall_ids: dict[str, list[str]] = defaultdict(list)
    volume_opening_ids: dict[str, set[str]] = defaultdict(set)
    volume_findings: dict[str, list[str]] = defaultdict(list)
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
        floor_id = str(row.get("floor_id") or "")
        volume_wall_ids[floor_id].append(wall_id)
        volume_opening_ids[floor_id].update(cuts)
        try:
            thickness = _number(row.get("thickness_m"))
        except ValueError:
            thickness = 0.0
        if issues or basis is None:
            volume_findings[floor_id].append(f"Wall {wall_id}: incomplete geometry or opening source")
        elif thickness <= GEOMETRY_TOLERANCE_M or not math.isfinite(basis.length * basis.height * thickness):
            volume_findings[floor_id].append(f"Wall {wall_id}: valid modeled thickness required")
        else:
            floor_prisms[floor_id].append(WallPrism(
                basis.height, basis.strip(0.0, basis.length, thickness),
                tuple((bottom, top, basis.strip(left, right, thickness))
                      for left, bottom, right, top in cuts.values()),
            ))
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
    assembly_volumes: list[dict[str, Any]] = []
    for floor_id, source_ids in volume_wall_ids.items():
        volume_issues = volume_findings[floor_id]
        if unbound_openings:
            volume_issues.append("Opening inventory contains unbound hosts")
        volume, removed, solid = (None, None, None) if volume_issues else _measure_wall_prisms(floor_prisms[floor_id])
        assembly_volumes.append({
            "floor_id": floor_id,
            "floor_number": floors.get(floor_id, {}).get("floor_number"),
            "wall_ids": source_ids,
            "opening_ids": sorted(volume_opening_ids[floor_id]),
            "gross_volume_m3": volume,
            "opening_volume_m3": removed,
            "net_volume_m3": solid,
            "price_status": "NEEDS_EVIDENCE" if volume_issues else "UNPRICED",
            "findings": volume_issues,
        })
    assembly_volumes.sort(key=lambda row: (
        row["floor_number"] if type(row["floor_number"]) is int else 0, row["floor_id"],
    ))
    return {
        "schema": "scaffold.wall_surface_takeoff/1",
        "scope": "nominal_wall_face_area_unpriced",
        "source_geometry_sha256": sha256(json.dumps(geometry, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "rows": rows,
        "wall_assembly_volumes": assembly_volumes,
        "unbound_opening_ids": sorted(unbound_openings),
        **({"offset_wall_unions": unions} if unions else {}),
        "separate_wall_links": [{"wall_ids": list(pair), "face_clearance_m": clearance}
                                for pair, clearance in sorted(separations.items())],
    }
