"""Explicit per-Room ceiling design source shared by CAD and PDF renderers."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
import math
import re
from typing import Any, SupportsFloat, SupportsIndex
import uuid

from typing_extensions import Buffer

from shapely import affinity
from shapely.geometry import LineString, Polygon

SCHEMA = "scaffold.ceiling_finish/1"
MAX_GRID_LINES = 10000
SOURCE_STATUSES = frozenset({"preliminary", "derived_preliminary", "explicit_design_input",
                             "user_provided", "profile_default"})
Point = tuple[float, float]
Segment = tuple[Point, Point]


def _value(row: object, key: str, default: Any = None) -> Any:
    return row.get(key, default) if isinstance(row, Mapping) else getattr(row, key, default)


def _error(field: str, identity: object) -> ValueError:
    return ValueError(f"CEILING_FINISH_{field}: room={identity}")


def _number(value: object, field: str, identity: object, *, positive: bool = False) -> float:
    try:
        if not isinstance(value, (str, Buffer, SupportsFloat, SupportsIndex)):
            raise TypeError("unsupported numeric source")
        number = float(value) if not isinstance(value, bool) else math.nan
    except (TypeError, ValueError, OverflowError):
        raise _error(field, identity) from None
    if not math.isfinite(number) or (positive and number <= 0):
        raise _error(field, identity)
    return number


def _identity(value: object, field: str, room_id: object) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        raise _error(field, room_id) from None


@dataclass(frozen=True)
class CeilingDrop:
    """A lowered strip below one named beam. The room keeps a single finish ID."""
    drop_id: str
    beam_id: str
    beam_code: str
    height_mm: float
    outline_mm: tuple[Point, ...]


@dataclass(frozen=True)
class CeilingFinish:
    finish_id: str
    room_id: str
    floor_id: str
    height_mm: float
    material_ref: str
    source_status: str
    source_id: str
    source_path: str
    kind: str
    module_x_mm: float | None = None
    module_y_mm: float | None = None
    origin_mm: Point | None = None
    rotation_deg: float | None = None
    voids_mm: tuple[tuple[Point, ...], ...] = ()
    drops: tuple[CeilingDrop, ...] = ()

    @property
    def label(self) -> str:
        return f"CLG {self.height_mm / 1000:.2f}m / {self.material_ref}"

    @property
    def source_tags(self) -> tuple[str, ...]:
        return (f"finish_id={self.finish_id}", f"room_id={self.room_id}",
                f"height_above_floor_mm={self.height_mm}", f"material_ref={self.material_ref}",
                f"source_status={self.source_status}", f"source_id={self.source_id}",
                f"source_path={self.source_path}", f"finish_pattern={self.kind}")


def read_ceiling_finish(room: Mapping[str, Any], floor_id: object, *, spec_id: object = None) -> CeilingFinish | None:
    raw = room.get("ceiling_finish")
    if raw is None:
        return None
    identity = str(room.get("id") or "")
    if not isinstance(raw, Mapping) or raw.get("schema") != SCHEMA:
        raise _error("SCHEMA", identity)
    room_id = _identity(raw.get("room_id"), "ROOM_ID", identity)
    source_floor_id = _identity(raw.get("floor_id"), "FLOOR_ID", identity)
    if room_id != identity or source_floor_id != str(floor_id):
        raise _error("OWNERSHIP", identity)
    finish_id = _identity(raw.get("finish_id"), "ID", identity)
    height = _number(raw.get("height_above_floor_mm"), "HEIGHT", identity, positive=True)
    material = raw.get("material_ref")
    if not isinstance(material, str) or not material.strip() or any(c in material for c in "\r\n\x00"):
        raise _error("MATERIAL", identity)
    status = raw.get("source_status")
    if not isinstance(status, str) or status not in SOURCE_STATUSES:
        raise _error("STATUS", identity)
    source_ref = raw.get("source_ref")
    if not isinstance(source_ref, Mapping):
        raise _error("SOURCE_REF", identity)
    source_id = _identity(source_ref.get("source_id"), "SOURCE_REF", identity)
    path = source_ref.get("source_path")
    if not isinstance(path, str) or re.fullmatch(r"architecture\.ceiling_finishes(?:\[\d+\])?", path) is None:
        raise _error("SOURCE_REF", identity)
    if spec_id is not None and source_id != str(spec_id):
        raise _error("SPEC_CONFLICT", identity)
    pattern = raw.get("pattern")
    if (not isinstance(pattern, Mapping) or not isinstance(pattern.get("kind"), str)
            or pattern["kind"] not in {"plain", "rectangular_grid"}):
        raise _error("PATTERN", identity)
    kind = str(pattern["kind"])
    grid: dict[str, Any] = {}
    if kind == "rectangular_grid":
        origin = pattern.get("origin_mm")
        if not isinstance(origin, (tuple, list)) or len(origin) != 2:
            raise _error("GRID_ORIGIN", identity)
        grid = dict(
            module_x_mm=_number(pattern.get("module_x_mm"), "GRID_MODULE", identity, positive=True),
            module_y_mm=_number(pattern.get("module_y_mm"), "GRID_MODULE", identity, positive=True),
            origin_mm=tuple(_number(v, "GRID_ORIGIN", identity) for v in origin),
            rotation_deg=_number(pattern.get("rotation_deg"), "GRID_ROTATION", identity),
        )
    elif set(pattern) != {"kind"}:
        raise _error("PLAIN_PATTERN_CONFLICT", identity)
    voids = raw.get("voids_mm", [])
    if not isinstance(voids, (tuple, list)):
        raise _error("VOID", identity)
    rings = []
    for ring in voids:
        if not isinstance(ring, (list, tuple)) or len(ring) < 3:
            raise _error("VOID", identity)
        points = []
        for point in ring:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise _error("VOID", identity)
            points.append((_number(point[0], "VOID", identity), _number(point[1], "VOID", identity)))
        rings.append(tuple(points))
    return CeilingFinish(finish_id, room_id, source_floor_id, height, material.strip(),
                         str(status), source_id, path, kind, **grid, voids_mm=tuple(rings),
                         drops=_read_drops(raw.get("beam_drops", []), height, identity))


def _read_drops(rows: object, height: float, identity: str) -> tuple[CeilingDrop, ...]:
    if not isinstance(rows, (tuple, list)):
        raise _error("DROP", identity)
    drops: list[CeilingDrop] = []
    for row in rows:
        if not isinstance(row, Mapping):
            raise _error("DROP", identity)
        drop_id = _identity(row.get("drop_id"), "DROP_ID", identity)
        beam_id = _identity(row.get("beam_id"), "DROP_BEAM", identity)
        level = _number(row.get("height_above_floor_mm"), "DROP_HEIGHT", identity, positive=True)
        ring = row.get("polygon_mm")
        if level >= height or drop_id in {d.drop_id for d in drops}:
            raise _error("DROP_HEIGHT" if level >= height else "DROP_ID", identity)
        if (not isinstance(ring, (tuple, list)) or len(ring) < 3
                or any(not isinstance(p, (tuple, list)) or len(p) != 2 for p in ring)):
            raise _error("DROP", identity)
        drops.append(CeilingDrop(drop_id, beam_id, str(row.get("beam_code") or ""), level, tuple(
            (_number(p[0], "DROP", identity), _number(p[1], "DROP", identity)) for p in ring)))
    return tuple(drops)


def validate_ceiling_finishes(floors: Sequence[object], *, spec_id: object = None,
                             spec_json: Mapping[str, Any] | None = None) -> dict[str, CeilingFinish]:
    result: dict[str, CeilingFinish] = {}
    identities: set[str] = set()
    raw_by_room: dict[str, Mapping[str, Any]] = {}
    for floor in floors:
        for room in _value(floor, "rooms", []):
            finish = read_ceiling_finish(room, _value(floor, "floor_id"), spec_id=spec_id)
            if finish is None:
                continue
            if finish.room_id in result or finish.finish_id in identities:
                raise _error("DUPLICATE", finish.room_id)
            wall_heights = [_number(_value(wall, "height_mm"), "HOST_HEIGHT", finish.room_id, positive=True)
                            for wall in _value(floor, "wall_segments", [])
                            if str(_value(wall, "room_id", "")) == finish.room_id
                            and _value(wall, "height_mm") is not None]
            if wall_heights and finish.height_mm > min(wall_heights) + 1e-6:
                raise _error("HEIGHT_EXCEEDS_HOST", finish.room_id)
            result[finish.room_id] = finish
            raw_by_room[finish.room_id] = room["ceiling_finish"]
            identities.add(finish.finish_id)
    if spec_json is not None:
        architecture = spec_json.get("architecture", {})
        rows = architecture.get("ceiling_finishes", []) if isinstance(architecture, Mapping) else []
        if not isinstance(rows, list):
            raise _error("SPEC_ROWS", "")
        declared: set[str] = set()
        for index, row in enumerate(rows):
            identity = str(_value(row, "room_id", ""))
            if (not isinstance(row, Mapping) or identity in declared
                    or identity not in raw_by_room or dict(row) != dict(raw_by_room[identity])):
                raise _error("SPEC_CONFLICT", identity)
            declared.add(identity)
            path = result[identity].source_path
            if "[" in path and path != f"architecture.ceiling_finishes[{index}]":
                raise _error("SOURCE_PATH", identity)
        if declared != set(result):
            raise _error("SPEC_SOURCE_MISSING", sorted(set(result) - declared))
        geometry = spec_json.get("architecture_geometry")
        if isinstance(geometry, Mapping) and any(finish.drops for finish in result.values()):
            validate_beam_drops(result, geometry)
    return result


def bind_exposed_areas(floors: Sequence[object], spec: Mapping[str, Any]) -> None:
    """Bind the two unlined zones only when the terrace and carport really share a slab."""
    if spec.get("hip_ceiling_review_version") != 1:
        return
    from app.services.calculators.floor_plate_source import read_floor_plate_region_mm
    from app.services.hip_preliminary import review

    geom = spec["architecture_geometry"]
    pilot = geom["pilot_layout"]
    if pilot.get("archetype_id") != "SC-2F-HIP" or pilot.get("frame_study") != "fixed-frame-1217-v1":
        raise _error("EXPOSURE_PILOT", "")
    expected = review(geom, spec["architecture"]["ceiling_finishes"])
    if spec.get("hip_ceiling_review") != expected:
        raise _error("EXPOSURE_REGISTER", "")
    pair = {r["room_type"]: r for r in expected if r["decision"] in ("EXPOSED_SLAB_REVIEW", "OPEN_TERRACE_REVIEW")}
    if set(pair) != {"parking", "terrace"}:
        return
    owner = {str(room["id"]): (floor, room) for floor in floors for room in _value(floor, "rooms", [])}
    lower, parking = owner[pair["parking"]["room_id"]]
    upper, terrace = owner[pair["terrace"]["room_id"]]
    if (_value(lower, "floor_number") != 1 or _value(upper, "floor_number") != 2
            or parking.get("room_type") != "parking" or terrace.get("room_type") != "terrace"
            or any(room.get("ceiling_finish") is not None for room in (parking, terrace))):
        raise _error("EXPOSURE_OWNERSHIP", "")
    outline = Polygon(terrace["boundary_vertices"])
    slab = _value(upper, "floor_plate_source")
    if not slab or not outline.is_valid or outline.is_empty or not outline.equals(Polygon(parking["boundary_vertices"])):
        return
    upper_id = str(_value(upper, "floor_id"))
    plate = read_floor_plate_region_mm(slab, floor_id=upper_id, floor_number=2)
    if outline.difference(plate).area > 1e-6:
        return
    edges = [op for op in _value(upper, "openings", []) if str(op.get("room_id")) == str(terrace["id"])
             and op.get("opening_subtype") == "terrace_open_side"
             and (op.get("properties") or {}).get("source_rule") == "SC-2F-HIP/terrace-glass-balcony-v2"]
    if len(edges) != 2:
        return
    for floor, room in ((lower, parking), (upper, terrace)):
        room["ceiling_exposure"] = {**pair[room["room_type"]], "slab_id": upper_id,
                                    "profile_sha256": slab["profile_sha256"], "source_id": geom["spec_id"],
                                    "edge_ids": sorted(str(op["id"]) for op in edges),
                                    "source_status": "derived_preliminary"}


def ceiling_tags(finishes: Mapping[str, CeilingFinish]) -> dict[str, str]:
    """Short code of each ceiling material, the same on E3 and on the floor plan."""
    return {material: f"CF{number}" for number, material in enumerate(
        sorted({finish.material_ref for finish in finishes.values()}), 1)}


def exposure_label(room: Mapping[str, Any]) -> str:
    item = room.get("ceiling_exposure")
    if item is None:
        return ""
    kind = str(room.get("room_type") or "")
    expected = {"parking": "EXPOSED_SLAB_REVIEW", "terrace": "OPEN_TERRACE_REVIEW"}.get(kind)
    if (not isinstance(item, Mapping) or not expected or item.get("decision") != expected
            or item.get("room_id") != str(room.get("id")) or item.get("room_type") != kind
            or item.get("floor_id") != str(room.get("floor_id")) or room.get("ceiling_finish") is not None
            or item.get("source_id") != str(room.get("source_spec_id")) or not item.get("slab_id")
            or item.get("source_status") != "derived_preliminary" or item.get("finish_id") is not None
            or len(set(item.get("edge_ids", []))) != 2 or not re.fullmatch("[0-9a-f]{64}", str(item.get("profile_sha256")))):
        raise _error("EXPOSURE_SOURCE", room.get("id"))
    return "EXPOSED SLAB" if kind == "parking" else "OPEN TERRACE"


def bind_spec_ceiling_finishes(floors: Sequence[object], spec_json: Mapping[str, Any], *, spec_id: object) -> None:
    architecture = spec_json.get("architecture", {})
    if not isinstance(architecture, Mapping) or "ceiling_finishes" not in architecture:
        return
    rows = architecture["ceiling_finishes"]
    if not isinstance(rows, list):
        raise _error("SPEC_ROWS", "")
    rooms = {str(room["id"]): (floor, room) for floor in floors for room in _value(floor, "rooms", [])}
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping) or str(row.get("room_id")) not in rooms:
            raise _error("OWNERSHIP", _value(row, "room_id"))
        identity = str(row["room_id"])
        if identity in seen:
            raise _error("DUPLICATE", identity)
        seen.add(identity)
        floor, room = rooms[identity]
        if room.get("ceiling_finish") is not None and room["ceiling_finish"] != row:
            raise _error("SOURCE_CONFLICT", identity)
        candidate = {**room, "ceiling_finish": deepcopy(dict(row))}
        read_ceiling_finish(candidate, _value(floor, "floor_id"), spec_id=spec_id)
        room["ceiling_finish"] = candidate["ceiling_finish"]
    validate_ceiling_finishes(floors, spec_id=spec_id)


def finish_surface(finish: CeilingFinish, points: Sequence[Point]) -> Polygon:
    polygon = Polygon(points)
    holes = [Polygon(ring) for ring in finish.voids_mm]
    if (not polygon.is_valid or polygon.area <= 0
            or any(not hole.is_valid or hole.area <= 0 or not polygon.contains(hole) for hole in holes)
            or any(a.intersects(b) for i, a in enumerate(holes) for b in holes[i+1:])):
        raise _error("SURFACE", finish.room_id)
    return Polygon(polygon.exterior.coords, [hole.exterior.coords for hole in holes])


def board_areas_m2(finish: CeilingFinish, points: Sequence[Point]) -> dict[str, float]:
    """One takeoff per finish. Lower strips replace, never add to, plan area."""
    levels, faces = finish_levels(finish, points)
    flat = sum(part.area for part, _, _ in levels) / 1_000_000
    return {"horizontal_m2": flat, "vertical_m2": faces / 1_000_000, "total_m2": flat + faces / 1_000_000}


def finish_levels(
    finish: CeilingFinish, points: Sequence[Point],
) -> tuple[list[tuple[Any, float, CeilingDrop | None]], float]:
    """Split one room into level boards. Return the vertical board area separately, in mm2."""
    levels, edges = finish_parts(finish, points)
    return levels, sum(edge.length * (high - low) for _, edge, low, high in edges)


def finish_parts(
    finish: CeilingFinish, points: Sequence[Point],
) -> tuple[list[tuple[Any, float, CeilingDrop | None]], list[tuple[str, LineString, float, float]]]:
    from app.services.calculators.clearance_geometry import ceiling_parts

    surface = finish_surface(finish, points)
    shapes = [Polygon(drop.outline_mm) for drop in finish.drops]
    # Outlines are stored to 0.001 mm. Wider mismatches belong to another room or beam.
    allowed = surface.buffer(0.01, join_style="mitre")
    if (any(not shape.is_valid or shape.area <= 0 or not allowed.covers(shape) for shape in shapes)
            or any(a.intersection(b).area > 10. for i, a in enumerate(shapes) for b in shapes[i+1:])):
        raise _error("DROP_SURFACE", finish.room_id)
    main, faces = ceiling_parts(surface, [
        {"drop_id": d.drop_id, "polygon_mm": d.outline_mm, "height_above_floor_mm": d.height_mm}
        for d in finish.drops], finish.height_mm)
    levels: list[tuple[Any, float, CeilingDrop | None]] = [
        (part, finish.height_mm, None) for part in getattr(main, "geoms", [main])
        if part.geom_type == "Polygon" and part.area > 0]
    levels.extend((shape, drop.height_mm, drop) for shape, drop in zip(shapes, finish.drops, strict=True))
    return levels, faces


def finish_height_at(finish: CeilingFinish, point: Point) -> tuple[float, str]:
    """The board a device meets at this plan point, with the ID of a drop when it stands in one."""
    from shapely.geometry import Point as PlanPoint

    spot = PlanPoint(point)
    under = [(d.height_mm, d.drop_id) for d in finish.drops if Polygon(d.outline_mm).covers(spot)]
    return min(under) if under else (finish.height_mm, finish.finish_id)


def validate_beam_drops(finishes: Mapping[str, CeilingFinish], geometry: Mapping[str, Any]) -> None:
    """Every lowered strip must follow the actual floor or roof beam over that floor in this run."""
    from app.services.calculators.roof_beam_boxes import roof_beam_bodies, wall_footprint

    ancillary = geometry.get("ancillary_geometry") or {}
    beams = {str(b["id"]): b for b in (ancillary.get("beams_v2") or ancillary.get("beams") or [])}
    roof: set[str] = set()
    if any(drop.beam_id not in beams for finish in finishes.values() for drop in finish.drops):
        bodies = {b["id"]: b for b in roof_beam_bodies(geometry)}
        roof = set(bodies)
        beams.update(bodies)
    floors = {str(f["id"]): f for f in geometry.get("floors") or []}
    for finish in finishes.values():
        for drop in finish.drops:
            beam, floor = beams.get(drop.beam_id), floors.get(finish.floor_id)
            if (beam is None or floor is None
                    or drop.beam_code != str(beam.get("beam_code") or "")
                    or int(beam["floor_number"]) != int(floor["floor_number"]) + 1):
                raise _error("DROP_BEAM", finish.room_id)
            soffit = (beam["top_z_m"] - beam["depth_m"] - floor["level_z_m"]) * 1000
            axis = LineString([(beam["start_x_m"] * 1000, beam["start_y_m"] * 1000),
                               (beam["end_x_m"] * 1000, beam["end_y_m"] * 1000)])
            # Board and fixing gap never take more than 60 mm on each side of the beam.
            strip = axis.buffer(beam["width_m"] * 500 + 60., cap_style="flat")
            if drop.beam_id in roof:
                # The box of a roof beam may run on inside a wall, where nobody sees it.
                strip = strip.union(wall_footprint(geometry, finish.floor_id))
            if (not 0 < soffit - drop.height_mm <= 60.
                    or Polygon(drop.outline_mm).difference(strip).area > 10.):
                raise _error("DROP_BEAM", finish.room_id)


def finish_grid_segments(finish: CeilingFinish, points: Sequence[Point]) -> tuple[Segment, ...]:
    surface = finish_surface(finish, points)
    if finish.kind == "plain":
        return ()
    assert finish.origin_mm is not None and finish.rotation_deg is not None
    assert finish.module_x_mm is not None and finish.module_y_mm is not None
    local = affinity.rotate(surface, -finish.rotation_deg, origin=finish.origin_mm)
    x0, y0, x1, y1 = local.bounds
    ranges = []
    for low, high, origin, module in ((x0, x1, finish.origin_mm[0], finish.module_x_mm),
                                      (y0, y1, finish.origin_mm[1], finish.module_y_mm)):
        lo, hi = (low-origin)/module, (high-origin)/module
        if not math.isfinite(lo) or not math.isfinite(hi) or hi-lo > MAX_GRID_LINES:
            raise _error("GRID_CAPACITY", finish.room_id)
        ranges.append(range(math.ceil(lo), math.floor(hi)+1))
    if sum(len(indices) for indices in ranges) > MAX_GRID_LINES:
        raise _error("GRID_CAPACITY", finish.room_id)
    segments: list[Segment] = []
    for axis, indices in enumerate(ranges):
        module = finish.module_x_mm if axis == 0 else finish.module_y_mm
        for index in indices:
            value = finish.origin_mm[axis] + index * module
            line = LineString(((value, y0), (value, y1)) if axis == 0 else ((x0, value), (x1, value)))
            clipped = local.intersection(line)
            for part in (clipped.geoms if hasattr(clipped, "geoms") else (clipped,)):
                if part.geom_type != "LineString" or part.length <= 1e-8:
                    continue
                rotated = affinity.rotate(part, finish.rotation_deg, origin=finish.origin_mm)
                segments.append((tuple(rotated.coords[0]), tuple(rotated.coords[-1])))
    return tuple(segments)
