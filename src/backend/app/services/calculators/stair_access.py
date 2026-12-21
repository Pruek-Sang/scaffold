"""Source-owned open passages to actual stair landings; never exterior doors."""
from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
import math
from typing import Any, Mapping, Sequence, SupportsFloat, SupportsIndex
import uuid

from typing_extensions import Buffer

from shapely.geometry import LineString, Polygon, box
from shapely import set_precision

from app.services.calculators.opening_layout import CIRCULATION_TYPES, PRIVATE_TRANSIT_TYPES
from app.services.stair_surface_source import validate_stair_surfaces


RULE = "SCAFFOLD-PUBLIC-STAIR-PASSAGE/1"
_COMPARISON_GRID_MM = 0.0001
STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM = 50.0


def validate_stair_passage_drawing_sources(
    floors: Sequence[Mapping[str, Any]], stair_shafts: Sequence[Mapping[str, Any]],
) -> frozenset[str]:
    """Authenticate explicit unframed claims using actual frozen landing geometry.

    The adapter transports units/field names only. Missing joinery profiles on
    other opening types do not establish unframed intent or structural approval.
    """
    claims = [(floor, opening) for floor in floors for opening in floor.get("openings", ())
              if opening.get("opening_subtype") == "stair_passage"
              or (isinstance(opening.get("properties"), Mapping)
                  and ("stair_access" in opening["properties"] or opening["properties"].get("source_rule") == RULE))]
    if not claims:
        return frozenset()
    identities = ",".join(str(opening.get("id")) for _floor, opening in claims)
    try:
        for floor, opening in claims:
            properties = opening.get("properties")
            if (not isinstance(properties, Mapping) or opening.get("opening_type") != "opening"
                    or opening.get("opening_subtype") != "stair_passage"
                    or properties.get("source_rule") != RULE
                    or not isinstance(properties.get("stair_access"), Mapping)
                    or str(opening.get("floor_id")) != str(floor["floor_id"])):
                raise ValueError(f"{opening.get('id')}: incomplete or contradictory explicit passage provenance")
            if any(properties.get(key) is not None for key in ("assembly_profile", "section_assembly_profile")):
                raise ValueError(f"{opening.get('id')}: physical assembly contradicts explicit unframed passage")

        room_rows = [row for floor in floors for row in floor.get("rooms", ())]
        wall_rows = [row for floor in floors for row in floor.get("wall_segments", ())]
        for kind, rows, key in (("floor", floors, "floor_id"), ("room", room_rows, "id"),
                                ("wall", wall_rows, "id"), ("shaft", stair_shafts, "id"),
                                ("opening", [o for f in floors for o in f.get("openings", ())], "id")):
            ids = [str(uuid.UUID(str(row[key]))) for row in rows]
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate {kind} ownership")
        payload: dict[str, Any] = {
            "floors": [{"id": str(f["floor_id"]), "floor_number": f["floor_number"],
                        "level_z_m": _number(f["level_z_mm"])/1000} for f in floors],
            "rooms": [{**deepcopy(r), "id": str(r["id"]), "floor_id": str(r["floor_id"])} for r in room_rows],
            "walls": [{**deepcopy(w), "id": str(w["id"]), "floor_id": str(w["floor_id"]),
                       "room_id": str(w["room_id"]), **{key+"_m": _number(w[key+"_mm"])/1000
                        for key in ("start_x", "start_y", "end_x", "end_y", "height")}} for w in wall_rows],
            "openings": [{**deepcopy(o), "floor_id": str(o["floor_id"]), "room_id": str(o["room_id"]),
                          "wall_segment_id": str(o["host_wall_segment_id"]),
                          **{key+"_m": _number(o[key+"_mm"])/1000 for key in
                             ("width", "height", "sill_height", "position_along_wall")}} for _f, o in claims],
            "ancillary_geometry": {"stair_shafts": [{**deepcopy(s),
                **{key+"_m": _number(s[key+"_mm"])/1000 for key in ("x", "y", "width", "length")}}
                for s in stair_shafts]},
        }
        validate_stair_access_snapshot(payload)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"STAIR_ACCESS_SOURCE: {identities}: {exc}") from exc
    return frozenset(str(opening["id"]) for _floor, opening in claims)


@dataclass(frozen=True)
class StairAccessOpening:
    room_id: str
    host_wall_id: str
    wall_order: int
    width_mm: float
    height_mm: float
    position_along_wall_mm: float
    properties: dict[str, Any]


def _number(raw: object) -> float:
    try:
        if not isinstance(raw, (str, Buffer, SupportsFloat, SupportsIndex)):
            raise TypeError("unsupported numeric source")
        result = float(raw) if not isinstance(raw, bool) else math.nan
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("NEEDS_ENGINEER_INPUT: invalid stair access source dimension") from exc
    if not math.isfinite(result):
        raise ValueError("NEEDS_ENGINEER_INPUT: nonfinite stair access source dimension")
    return result


def _lines(geometry: Any) -> list[LineString]:
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry]
    return [line for child in getattr(geometry, "geoms", ()) for line in _lines(child)]


def derive_stair_access_openings(*, floor_id: str, floor_number: int, level_z_mm: float,
        rooms: Sequence[Mapping[str, Any]], walls: Sequence[Mapping[str, Any]],
        shafts: Sequence[Mapping[str, Any]],
        access_room_id: str | None = None,
        columns: Sequence[Mapping[str, Any]] = ()) -> tuple[list[StairAccessOpening], dict[str, list[tuple[float, float]]]]:
    """Derive complete host intervals from frozen geometry, not a drawn shortcut."""
    identity = str(uuid.UUID(str(floor_id)))
    if type(floor_number) is not int or floor_number < 1:
        raise ValueError("NEEDS_ENGINEER_INPUT: invalid stair access floor")
    level_z_mm = _number(level_z_mm)
    room_by_id = {str(uuid.UUID(str(row["id"]))): row for row in rooms}
    if len(room_by_id) != len(rooms):
        raise ValueError("NEEDS_ENGINEER_INPUT: duplicate stair access Room source")
    hosts = []
    for wall in walls:
        if str(wall["floor_id"]) != identity or str(wall["room_id"]) not in room_by_id:
            raise ValueError("NEEDS_ENGINEER_INPUT: stair access wall ownership mismatch")
        points = [(_number(wall["start_x_mm"]), _number(wall["start_y_mm"])),
                  (_number(wall["end_x_mm"]), _number(wall["end_y_mm"]))]
        line = LineString(points)
        if line.length <= .01:
            raise ValueError("NEEDS_ENGINEER_INPUT: zero stair access host span")
        hosts.append((wall, line))
    reserved: dict[str, list[tuple[float, float]]] = {}
    passages = []
    for shaft in sorted(shafts, key=lambda row: (row["bottom_floor_number"], row["top_floor_number"], str(row["id"]))):
        if floor_number not in (shaft["bottom_floor_number"], shaft["top_floor_number"]):
            continue
        raw = (shaft.get("properties") or {}).get("stair_geometry") or {}
        geometry = validate_stair_surfaces(shaft, bottom_level_mm=raw.get("bottom_level_mm"),
                                          top_level_mm=raw.get("top_level_mm"))
        if geometry is None:
            raise ValueError("NEEDS_ENGINEER_INPUT: missing actual stair access surfaces")
        provenance = (shaft.get("properties") or {}).get("input_provenance") or {}
        expected_floor = provenance.get("bottom_floor_id" if floor_number == shaft["bottom_floor_number"] else "top_floor_id")
        if str(expected_floor) != identity:
            raise ValueError("NEEDS_ENGINEER_INPUT: stair access served-floor ownership mismatch")
        landings = [row for row in geometry["landings"] if row["role"] == "floor_access"
                    and abs(row["level_mm"]-level_z_mm) <= .01]
        if len(landings) != 1:
            raise ValueError("NEEDS_ENGINEER_INPUT: ambiguous stair access landing level")
        landing = landings[0]
        polygon = Polygon([point[:2] for point in landing["vertices_mm"]])
        rectangle = geometry["reservation_mm"]
        envelope = box(rectangle["x"], rectangle["y"], rectangle["x"]+rectangle["width"], rectangle["y"]+rectangle["length"])
        # Apply the readback precision before intersection as well. Stored
        # metres can turn 12655.1 mm into its adjacent float after conversion.
        landing_boundary = set_precision(polygon.boundary, _COMPARISON_GRID_MM)
        compared_envelope = set_precision(envelope, _COMPARISON_GRID_MM)
        width = float(math.ceil(_number(geometry["profile"]["clear_width_mm"])-1e-7))
        candidates = []
        for wall, line in hosts:
            if wall.get("wall_type_code") == "stairwell_exterior_enclosure":
                continue
            wall_id = str(wall["id"])
            compared_line = set_precision(line, _COMPARISON_GRID_MM)
            for overlap in _lines(compared_line.intersection(compared_envelope)):
                low, high = sorted(line.project(point) for point in (overlap.boundary.geoms))
                if high-low > .01:
                    reserved.setdefault(wall_id, []).append((low, high))
            room = room_by_id[str(wall["room_id"])]
            kind = str(room.get("room_type", room.get("type", ""))).lower()
            if kind in PRIVATE_TRANSIT_TYPES or (
                    access_room_id is not None and str(wall["room_id"]) != access_room_id):
                continue
            for contact in _lines(compared_line.intersection(landing_boundary)):
                low, high = sorted(line.project(point) for point in contact.boundary.geoms)
                if high-low+1e-7 < width:
                    continue
                minimum, maximum = math.ceil((low-1e-7)*10), math.floor((high-width+1e-7)*10)
                if minimum > maximum:
                    continue
                offset = min(max(round((low+high-width)*5), minimum), maximum)/10
                if columns and maximum > minimum:
                    offset = _best_column_clear_offset(
                        line=line, width=width, minimum=minimum, maximum=maximum,
                        preferred=offset, columns=columns,
                    )
                candidates.append((int(kind not in CIRCULATION_TYPES), -(high-low), str(room.get("name", "")),
                    tuple(line.coords), wall, offset))
        if not candidates:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: no public wall can host the actual stair access width")
        *_rank, wall, offset = min(candidates, key=lambda row: row[:4])
        if wall.get("is_structural") is True:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: structural stair access host must not be cut automatically")
        height = _number(wall["height_mm"])
        if height <= 0 or abs(height-round(height)) > 1e-7:
            raise ValueError("NEEDS_ENGINEER_INPUT: stair passage height exceeds persisted millimetre precision")
        passages.append(StairAccessOpening(str(wall["room_id"]), str(wall["id"]), int(wall["segment_order"]),
            width, height, offset, {"source_rule": RULE, "source_status": "derived_preliminary", "stair_access": {
                "schema": "scaffold.stair_access_opening/1", "stair_shaft_id": str(shaft["id"]),
                "landing_id": landing["id"], "served_floor_id": identity,
                "stair_geometry_sha256": geometry["geometry_sha256"], "profile_id": geometry["profile_id"],
                "width_basis": "actual_stair_clear_width", "height_basis": "full_source_host_wall",
                "review_status": "needs_engineer_review", "structural_approval": "not_provided"}}))
    return passages, {key: sorted(set(values)) for key, values in sorted(reserved.items())}


def validate_stair_access_snapshot(payload: Mapping[str, Any]) -> None:
    """Bind optional versioned passages to actual frozen hosts/landings, not tags alone."""
    openings = [row for row in payload.get("openings", ()) if "stair_access" in (row.get("properties") or {})]
    if not openings:
        return
    floors = {str(row["id"]): row for row in payload["floors"]}
    rooms = {str(row["id"]): row for row in payload["rooms"]}
    walls = {str(row["id"]): row for row in payload["walls"]}
    shafts = {str(row["id"]): row for row in payload["ancillary_geometry"]["stair_shafts"]}
    for opening in openings:
        try:
            properties = opening["properties"]
            metadata = properties["stair_access"]
            if (not isinstance(metadata, Mapping) or metadata.get("schema") != "scaffold.stair_access_opening/1"
                    or properties.get("source_rule") != RULE or opening["opening_type"] != "opening"
                    or opening.get("connects_to_room_id") or opening.get("swing_direction") or opening.get("swing_side")):
                raise ValueError("invalid passage recipe or fabricated Room/exterior destination")
            shaft = shafts[str(metadata["stair_shaft_id"])]
            floor = floors[str(opening["floor_id"])]
            room = rooms[str(opening["room_id"])]
            wall = walls[str(opening["wall_segment_id"])]
            number = floor["floor_number"]
            if (number not in (shaft["bottom_floor_number"], shaft["top_floor_number"])
                    or str(metadata["served_floor_id"]) != str(floor["id"])
                    or wall["floor_id"] != floor["id"] or room["floor_id"] != floor["id"]
                    or wall["room_id"] != room["id"] or room["room_type"].lower() in PRIVATE_TRANSIT_TYPES
                    or wall.get("is_structural") is True):
                raise ValueError("host/public Room/served floor ownership mismatch or structural host")
            raw = shaft["properties"]["stair_geometry"]
            canonical = {**shaft, **{key+"_mm": _number(shaft[key+"_m"])*1000 for key in ("x", "y", "width", "length")}}
            geometry = validate_stair_surfaces(canonical, bottom_level_mm=raw["bottom_level_mm"], top_level_mm=raw["top_level_mm"])
            if (geometry is None or metadata["stair_geometry_sha256"] != geometry["geometry_sha256"]
                    or metadata["profile_id"] != geometry["profile_id"]):
                raise ValueError("stair geometry/profile hash mismatch")
            provenance = shaft["properties"].get("input_provenance") or {}
            key = "bottom_floor_id" if number == shaft["bottom_floor_number"] else "top_floor_id"
            if str(provenance.get(key)) != str(floor["id"]):
                raise ValueError("actual shaft floor provenance mismatch")
            landings = [row for row in geometry["landings"] if row["role"] == "floor_access"
                and row["id"] == metadata["landing_id"] and abs(row["level_mm"]-_number(floor["level_z_m"])*1000) <= .001]
            if len(landings) != 1:
                raise ValueError("missing actual served floor landing")
            width, height, sill, offset = (_number(opening[key+"_m"])*1000 for key in
                ("width", "height", "sill_height", "position_along_wall"))
            expected_width = math.ceil(geometry["profile"]["clear_width_mm"]-1e-7)
            if (abs(width-expected_width) > .001 or abs(height-_number(wall["height_m"])*1000) > .001
                    or abs(sill) > .001 or metadata.get("height_basis") != "full_source_host_wall"
                    or metadata.get("width_basis") != "actual_stair_clear_width"):
                raise ValueError("aperture dimensions differ from actual source recipe")
            line = LineString([(_number(wall["start_x_m"])*1000, _number(wall["start_y_m"])*1000),
                               (_number(wall["end_x_m"])*1000, _number(wall["end_y_m"])*1000)])
            if offset < 0 or width <= 0 or offset+width > line.length+.001:
                raise ValueError("passage span outside actual source host")
            aperture = LineString([line.interpolate(offset), line.interpolate(offset+width)])
            landing = Polygon([point[:2] for point in landings[0]["vertices_mm"]])
            # Comparison grid only:0.0001mm eliminates binary m/mm conversion
            # noise, far below persisted0.1mm coordinates. Source bytes unchanged.
            overlap = set_precision(aperture, _COMPARISON_GRID_MM).intersection(
                set_precision(landing.boundary, _COMPARISON_GRID_MM)).length
            if abs(overlap-width) > .001:
                raise ValueError("passage is not continuously on its real landing boundary")
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError(f"STAIR_ACCESS_SOURCE: {opening.get('id')}: {exc}") from exc


def _column_boxes_mm(columns: Sequence[Mapping[str, Any]]) -> list[tuple[str, Polygon]]:
    boxes: list[tuple[str, Polygon]] = []
    for idx, col in enumerate(columns):
        raw_cx = col.get("x_mm")
        raw_cy = col.get("y_mm")
        cx = _number(raw_cx) if raw_cx is not None else (
            _number(col["x_m"]) * 1000.0 if col.get("x_m") is not None else None
        )
        cy = _number(raw_cy) if raw_cy is not None else (
            _number(col["y_m"]) * 1000.0 if col.get("y_m") is not None else None
        )
        raw_w = col.get("width_mm")
        raw_d = col.get("depth_mm")
        w = _number(raw_w) if raw_w is not None else (
            _number(col["section_width_m"]) * 1000.0 if col.get("section_width_m") is not None else 200.0
        )
        d = _number(raw_d) if raw_d is not None else (
            _number(col["section_depth_m"]) * 1000.0 if col.get("section_depth_m") is not None else 200.0
        )
        if cx is None or cy is None:
            continue
        label = str(col.get("column_label") or col.get("label") or col.get("id") or f"COL-{idx + 1}")
        boxes.append((label, box(cx - w / 2.0, cy - d / 2.0, cx + w / 2.0, cy + d / 2.0)))
    return boxes


def _best_column_clear_offset(
    *,
    line: LineString,
    width: float,
    minimum: int,
    maximum: int,
    preferred: float,
    columns: Sequence[Mapping[str, Any]],
) -> float:
    """Shift stair passage within landing bounds to maximize column clearance (>= 50 mm when feasible)."""
    col_boxes = _column_boxes_mm(columns)
    if not col_boxes:
        return preferred

    def _min_col_clearance(off_mm: float) -> float:
        aperture = LineString([line.interpolate(off_mm), line.interpolate(off_mm + width)])
        return min(float(aperture.distance(col_box)) for _, col_box in col_boxes)

    if _min_col_clearance(preferred) >= STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM:
        return preferred
    # Sample integer-mm candidates across [minimum/10, maximum/10] plus endpoints
    low_mm = minimum / 10.0
    high_mm = maximum / 10.0
    step_mm = 10.0
    samples = [low_mm, high_mm, preferred]
    cur = math.ceil(low_mm / step_mm) * step_mm
    while cur < high_mm:
        samples.append(cur)
        cur += step_mm
    best_offset = preferred
    best_key = (_min_col_clearance(preferred), -abs(preferred - preferred))
    for candidate in samples:
        clearance = _min_col_clearance(candidate)
        # Prefer >= 50 mm closest to preferred center; otherwise maximize clearance.
        if clearance >= STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM:
            key = (STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM, -abs(candidate - preferred))
        else:
            key = (clearance, -abs(candidate - preferred))
        if key > best_key:
            best_key = key
            best_offset = round(candidate * 10) / 10.0
    return best_offset


def audit_stair_approach_column_clearance(
    *,
    passages: Sequence[StairAccessOpening],
    walls: Sequence[Mapping[str, Any]],
    columns: Sequence[Mapping[str, Any]],
    min_clearance_mm: float = STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM,
) -> list[dict[str, Any]]:
    """Report stair passages whose entry aperture sits closer than min_clearance_mm to a column."""
    walls_by_id = {str(w["id"]): w for w in walls if w.get("id") is not None}
    col_boxes = _column_boxes_mm(columns)
    findings: list[dict[str, Any]] = []
    if not col_boxes:
        return findings
    for passage in passages:
        wall = walls_by_id.get(passage.host_wall_id)
        if wall is None:
            continue
        line = LineString([
            (_number(wall["start_x_mm"]), _number(wall["start_y_mm"])),
            (_number(wall["end_x_mm"]), _number(wall["end_y_mm"])),
        ])
        aperture = LineString([
            line.interpolate(passage.position_along_wall_mm),
            line.interpolate(passage.position_along_wall_mm + passage.width_mm),
        ])
        for label, col_box in col_boxes:
            dist = round(float(aperture.distance(col_box)), 2)
            if dist < min_clearance_mm:
                findings.append({
                    "host_wall_id": passage.host_wall_id,
                    "landing_id": (passage.properties.get("stair_access") or {}).get("landing_id"),
                    "column_label": label,
                    "clearance_mm": dist,
                    "required_min_mm": float(min_clearance_mm),
                    "status": "NEEDS_ENGINEER_REVIEW",
                })
    return findings
