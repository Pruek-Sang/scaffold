"""Validate declared bearing alignment, not connection design or capacity."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, NoReturn

from app.services.generators.roof_structure_model import (
    AXIS_TOLERANCE_MM,
    Point3,
    RoofMemberAxis,
    RoofStructureLayout,
)

KEY = "structure_bearings"
SOURCE_PATH = f"properties.{KEY}"
SCHEMA = "scaffold.roof_structure_bearings/1"
HORIZONTAL_SEAT_SCHEMA = "scaffold.roof_structure_bearings/2"
HORIZONTAL_SEAT_METHOD = "horizontal_eave_bottom_overlap"


@dataclass(frozen=True)
class RoofBearing:
    id: str
    member_id: str
    column_id: str
    contact_mm: Point3
    evidence_ref: str
    seat_footprint: dict[str, Any] | None = None


def horizontal_seat_footprint(
    members: tuple[RoofMemberAxis, ...],
    eave_ids: set[str],
    node: Point3,
    column: tuple[float, float, float, float, float],
    cuts: dict[str, Any] | None,
) -> tuple[str, int, dict[str, Any]] | None:
    """Select a stable anchor and union the coplanar cut eave footprints."""
    from shapely import union_all
    from shapely.geometry import Polygon, box

    from app.services.calculators.roof_section_fit import member_cut_offsets

    cx, cy, width, depth, head_z = column
    head = box(cx-width/2, cy-depth/2, cx+width/2, cy+depth/2)
    faces = []
    for member in sorted(members, key=lambda row: (row.start_mm, row.end_mm, row.id)):
        if member.id not in eave_ids:
            continue
        start, end = member.start_mm, member.end_mm
        if (node not in (start, end) or abs(start[2]-end[2]) > AXIS_TOLERANCE_MM
                or abs(start[2]-member.depth_mm/2-head_z) > AXIS_TOLERANCE_MM
                or abs(end[2]-member.depth_mm/2-head_z) > AXIS_TOLERANCE_MM):
            continue
        length = math.hypot(end[0]-start[0], end[1]-start[1])
        start_cut, end_cut = (0., 0.) if cuts is None else member_cut_offsets(member, cuts.get(member.id))
        dx, dy = (end[0]-start[0])/length, (end[1]-start[1])/length
        ax, ay = start[0]+start_cut*dx, start[1]+start_cut*dy
        bx, by = end[0]-end_cut*dx, end[1]-end_cut*dy
        ox, oy = -dy*member.width_mm/2, dx*member.width_mm/2
        footprint = Polygon(((ax+ox, ay+oy), (bx+ox, by+oy), (bx-ox, by-oy), (ax-ox, ay-oy)))
        overlap = head.intersection(footprint)
        if overlap.area > AXIS_TOLERANCE_MM**2:
            faces.append((member.id, int(node == end), overlap))
    if not faces:
        return None
    member_id, station, _ = max(faces, key=lambda face: face[2].area)
    combined = union_all([overlap for _, _, overlap in faces])
    return member_id, station, {
        "method": HORIZONTAL_SEAT_METHOD,
        "member_ids": [identity for identity, _, _ in faces],
        "gross_overlap_mm2": float(combined.area),
        "column_head_mm2": float(head.area),
        "centroid_mm": [float(combined.centroid.x), float(combined.centroid.y), head_z],
    }


def validate_roof_bearings(
    plane: dict[str, Any],
    structure: RoofStructureLayout | None,
    composition: dict[str, Any],
) -> tuple[RoofBearing, ...]:
    props = plane.get("properties")
    if not isinstance(props, dict) or KEY not in props:
        return ()
    roof_id = str(plane.get("id") or "")

    def fail(field: str, message: str) -> NoReturn:
        raise ValueError(f"ROOF_BEARING_SOURCE:{roof_id}:{SOURCE_PATH}.{field}: {message}")

    def number(value: object, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            fail(field, "expected a finite number")
        try:
            result = float(value)
        except OverflowError:
            fail(field, "expected a finite number")
        if not math.isfinite(result):
            fail(field, "expected a finite number")
        return result

    def label(value: object, field: str) -> str:
        if (not isinstance(value, str) or not value or value.strip() != value
                or any(ord(character) < 32 for character in value)):
            fail(field, "expected nonempty source text")
        return value

    raw = props[KEY]
    if not isinstance(raw, dict) or raw.get("schema") not in (SCHEMA, HORIZONTAL_SEAT_SCHEMA):
        fail("schema", "unsupported bearing schema")
    physical = raw["schema"] == HORIZONTAL_SEAT_SCHEMA
    if raw.get("units") != "mm":
        fail("units", "expected millimetres")
    if not roof_id or raw.get("roof_plane_id") != roof_id:
        fail("roof_plane_id", "expected the owning roof")
    if structure is None or raw.get("structure_layout_sha256") != structure.layout_sha256:
        fail("structure_layout_sha256", "expected this roof's frozen member layout")
    rows = raw.get("bearings")
    if not isinstance(rows, list) or not rows:
        fail("bearings", "expected nonempty declared bearing inventory")

    def resolve(key: str, id_key: str, identity: str, field: str) -> dict[str, Any]:
        inventory = composition.get(key, [])
        if not isinstance(inventory, list):
            fail(field, f"invalid frozen {key} inventory")
        matches = [row for row in inventory if isinstance(row, dict) and str(row.get(id_key)) == identity]
        if len(matches) != 1:
            fail(field, f"expected exactly one frozen {key} record for {identity}")
        return matches[0]

    members = {member.id: member for member in structure.members}
    eave_ids = {row["id"] for row in props["structure_layout"]["members"] if row.get("role") == "eave_beam"}
    frame = props.get("frame_analysis")
    section_fit = frame.get("section_fit") if physical and isinstance(frame, dict) else None
    if section_fit is not None and (not isinstance(section_fit, dict) or not isinstance(section_fit.get("cuts"), dict)):
        fail("seat_footprint", "physical eave seats require valid declared body cuts")
    cuts = section_fit["cuts"] if section_fit is not None else None
    contacts = []
    identities: set[str] = set()
    member_contacts: set[tuple[str, str, float]] = set()
    for index, row in enumerate(rows):
        base = f"bearings[{index}]"
        if not isinstance(row, dict):
            fail(base, "expected a bearing record")
        identity = label(row.get("id"), f"{base}.id")
        if identity in identities:
            fail(f"{base}.id", "duplicate bearing ID")
        identities.add(identity)
        member_id = label(row.get("member_id"), f"{base}.member_id")
        member = members.get(member_id)
        if member is None:
            fail(f"{base}.member_id", "member is not in the referenced layout")
        station_field, seat_field = f"{base}.member_station", f"{base}.seat_below_axis_mm"
        station = number(row.get("member_station"), station_field)
        if not 0. <= station <= 1.:
            fail(station_field, "expected a normalized station from 0 to 1")
        seat = number(row.get("seat_below_axis_mm"), seat_field)
        if seat < 0.:
            fail(seat_field, "seat cannot be above the member axis")
        x, y, axis_z = (
            a+(b-a)*station for a, b in zip(member.start_mm, member.end_mm, strict=True)
        )
        z = axis_z-seat
        column_field = f"{base}.column_id"
        column_id = label(row.get("column_id"), column_field)
        contact_key = (column_id, member_id, station)
        if contact_key in member_contacts:
            fail(station_field, "duplicate contact between the same column and member")
        member_contacts.add(contact_key)
        column = resolve("columns", "id", column_id, column_field)
        floor_id = label(column.get("floor_id"), column_field)
        floor = resolve("floors", "floor_id", floor_id, column_field)
        cx, cy, width, depth, height = (
            number(column.get(key), column_field)
            for key in ("x_mm", "y_mm", "width_mm", "depth_mm", "height_mm")
        )
        if min(width, depth, height) <= 0.:
            fail(column_field, "column dimensions must be positive")
        top = number(floor.get("level_z_mm"), column_field)+height
        if abs(x-cx) > width/2+AXIS_TOLERANCE_MM or abs(y-cy) > depth/2+AXIS_TOLERANCE_MM:
            fail(column_field, "member seat lies outside the frozen column footprint")
        if not math.isfinite(z) or not math.isfinite(top) or abs(z-top) > AXIS_TOLERANCE_MM:
            fail(seat_field, "member seat level differs from the frozen column head")
        footprint = None
        if physical:
            if station not in (0., 1.):
                fail(station_field, "physical eave seat must use a member end node")
            node = member.start_mm if station == 0. else member.end_mm
            candidate = horizontal_seat_footprint(structure.members, eave_ids, node,
                                                  (cx, cy, width, depth, top), cuts)
            if candidate is None or candidate[:2] != (member_id, station) or candidate[2] != row.get("seat_footprint"):
                fail(base+".seat_footprint", "physical eave seat differs from the frozen section and column head")
            footprint = candidate[2]
        elif "seat_footprint" in row:
            fail(base+".seat_footprint", "physical seat footprint requires bearing schema 2")
        contacts.append(RoofBearing(identity, member_id, column_id, (x, y, z),
                                    label(row.get("evidence_ref"), f"{base}.evidence_ref"), footprint))
    return tuple(contacts)
