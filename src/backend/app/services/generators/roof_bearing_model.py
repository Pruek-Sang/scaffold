"""Validate declared bearing alignment, not connection design or capacity."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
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
ASSEMBLY_SEAT_SCHEMA = "scaffold.roof_structure_bearings/3"
ASSEMBLY_SEAT_METHOD = "fitted_assembly_plate_overlap"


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


def fitted_assembly_seat_footprint(
    members: tuple[RoofMemberAxis, ...],
    eave_ids: set[str],
    node: Point3,
    column: tuple[float, float, float, float, float],
    cuts: dict[str, Any],
    source: Any,
    *,
    column_height_mm: float | None = None,
) -> tuple[str, int, dict[str, Any]]:
    """Replay a declared recessed assembly's gross plate contact geometry.

    Version 3 describes a flush cast-in plate belonging to the support.
    Roof demand acts on its top surface at the column head. The buried
    underside is a separate reference datum, not a second roof support.

    The convex receiving envelope is a geometry screen only: neither a
    solid hub, plate thickness, weld resistance nor anchorage is inferred.
    The member ID returned is an analytical endpoint, not direct bearing.
    """
    import numpy as np
    from scipy.spatial import ConvexHull, QhullError

    from app.services.calculators.roof_section_fit import member_cut_offsets

    def fail(message: str) -> NoReturn:
        raise ValueError("ROOF_BEARING_SOURCE: fitted assembly seat: "+message)

    def number(value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            fail("finite numeric geometry required")
        try:
            result = float(value)
        except OverflowError:
            fail("finite numeric geometry required")
        if not math.isfinite(result):
            fail("finite numeric geometry required")
        return result

    def corners(value: Any) -> Any:
        if (not isinstance(value, list) or len(value) != 4
                or any(not isinstance(row, list) or len(row) != 3 for row in value)):
            fail("four explicit 3D corners required")
        return np.array([[number(v) for v in row] for row in value])

    def same_corners(actual: Any, expected: Any) -> bool:
        # A four-corner bijection, with no reliance on winding or array order.
        return bool(np.all(np.sum(np.linalg.norm(actual[:, None, :]-expected[None, :, :], axis=2)
                                  <= AXIS_TOLERANCE_MM, axis=0) == 1)
                    and np.all(np.sum(np.linalg.norm(actual[:, None, :]-expected[None, :, :], axis=2)
                                      <= AXIS_TOLERANCE_MM, axis=1) == 1))

    fields = {"schema", "assembly_ref", "plate_id", "plate_bottom_corners_mm",
              "recess_width_mm", "recess_depth_mm", "receiving_faces"}
    if not isinstance(source, dict) or source.get("schema") not in (
            "scaffold.roof_fitted_assembly_seat/1", "scaffold.roof_fitted_assembly_seat/2",
            "scaffold.roof_fitted_assembly_seat/3", "scaffold.roof_fitted_assembly_seat/4"):
        fail("complete declared assembly contact source required")
    raised = source["schema"] == "scaffold.roof_fitted_assembly_seat/4"
    embedded = raised or source["schema"] == "scaffold.roof_fitted_assembly_seat/3"
    if raised:
        fields.add("minimum_head_clearance_mm")
    thick_receivers = source["schema"] != "scaffold.roof_fitted_assembly_seat/1"
    if thick_receivers:
        fields.update(("receiving_plate_thickness_mm", "minimum_recess_land_mm"))
    if embedded:
        fields.update(("plate_top_corners_mm", "embedded_plate_thickness_mm", "embedded_plate_basis_ref"))
        if "anchor_fit" in source:
            fields.add("anchor_fit")
            if "anchor_calculation" in source:
                fields.add("anchor_calculation")
    if set(source) != fields:
        fail("complete declared assembly contact source required")
    thickness = number(source["receiving_plate_thickness_mm"]) if thick_receivers else 0.
    recess_land = number(source["minimum_recess_land_mm"]) if thick_receivers else 0.
    if thick_receivers and (thickness <= 0. or recess_land < 0.):
        fail("positive receiving plate thickness and nonnegative recess land required")
    for key in ("assembly_ref", "plate_id"):
        value = source[key]
        if not isinstance(value, str) or not value.strip() or value != value.strip() or any(ord(c)<32 for c in value):
            fail("nonempty assembly and plate identity required")
    cx, cy, width, depth, head_z = column
    recess = np.array([number(source["recess_width_mm"]), number(source["recess_depth_mm"])])
    if raised:
        if not np.all((recess >= 120.) & (recess <= 300.)):
            fail("bounded raised shaft pocket required")
        clearance = number(source["minimum_head_clearance_mm"])
        if not 10. <= clearance <= 100.:
            fail("bounded positive clearance above actual column head required")
    elif np.any(recess < np.array([width, depth])):
        fail("recess does not contain the actual column head")
    plate = corners(source["plate_top_corners_mm"] if embedded else source["plate_bottom_corners_mm"])
    xmin, ymin, _ = plate.min(axis=0)
    xmax, ymax, _ = plate.max(axis=0)
    if (xmax-xmin <= AXIS_TOLERANCE_MM or ymax-ymin <= AXIS_TOLERANCE_MM
            or xmin < cx-width/2-AXIS_TOLERANCE_MM or xmax > cx+width/2+AXIS_TOLERANCE_MM
            or ymin < cy-depth/2-AXIS_TOLERANCE_MM or ymax > cy+depth/2+AXIS_TOLERANCE_MM
            or not same_corners(plate, np.array([[x, y, head_z] for x in (xmin,xmax) for y in (ymin,ymax)]))):
        fail("plate contact surface must be a positive horizontal rectangle wholly on the actual head"
             if embedded else "plate bottom must be a positive horizontal rectangle wholly on the actual head")
    embedded_plate: dict[str, Any] | None = None
    if embedded:
        plate_thickness = number(source["embedded_plate_thickness_mm"])
        basis = source["embedded_plate_basis_ref"]
        if not isinstance(basis, str) or not basis.strip() or basis != basis.strip() or any(ord(c)<32 for c in basis):
            fail("embedded plate source basis required")
        if column_height_mm is None or not 0. < plate_thickness < number(column_height_mm):
            fail("embedded plate must fit within the actual column height")
        bottom = corners(source["plate_bottom_corners_mm"])
        if not same_corners(bottom, plate-np.array([0.,0.,plate_thickness])):
            fail("embedded plate underside differs from the flush top and declared thickness")
        area = float((xmax-xmin)*(ymax-ymin))
        volume = area*plate_thickness
        if not math.isfinite(volume) or volume <= 0.:
            fail("finite embedded plate volume required")
        embedded_plate = {
            "basis_ref": basis, "thickness_mm": plate_thickness, "volume_mm3": volume,
            "top_centroid_mm": [float((xmin+xmax)/2),float((ymin+ymax)/2),head_z],
            "bottom_centroid_mm": [float((xmin+xmax)/2),float((ymin+ymax)/2),head_z-plate_thickness],
            "column_geometry_mm": {"head_centroid": [cx,cy,head_z], "width": width, "depth": depth,
                                   "height": column_height_mm},
            "scope": "flush_plate_geometry_only_not_concrete_or_anchor_qualification",
            "weight_ownership": "support_design_not_roof_joint_self_weight",
        }
        if "anchor_fit" in source:
            from app.services.calculators.roof_embedded_anchor_fit import assess_embedded_anchor_fit

            fit = assess_embedded_anchor_fit(
                source["anchor_fit"], column_mm=(width, depth, column_height_mm),
                plate_mm=(float(xmax-xmin), float(ymax-ymin), plate_thickness),
                plate_offset_mm=(float((xmin+xmax)/2-cx), float((ymin+ymax)/2-cy)),
            )
            if fit["status"] != "within_declared_geometry_bounds":
                fail("embedded anchor geometry shortfall: "+", ".join(fit["failed_checks"]))
            embedded_plate["anchor_fit"] = fit
            if "anchor_calculation" in source:
                from app.services.calculators.roof_embedded_anchor_contact import anchor_calculation_basis

                embedded_plate["anchor_calculation_basis"] = anchor_calculation_basis(
                    source["anchor_calculation"],fit,source["anchor_fit"],
                )
    incident = {m.id: m for m in members if node in (m.start_mm,m.end_mm)}
    anchors = sorted((m.id, int(node == m.end_mm)) for m in incident.values()
                     if m.id in eave_ids and abs(m.start_mm[2]-m.end_mm[2]) <= AXIS_TOLERANCE_MM)
    if not anchors:
        fail("actual shared horizontal eave node required")
    rows = source["receiving_faces"]
    if not isinstance(rows, list) or len(rows) != len(incident):
        fail("one receiving face for every incident physical member end required")
    seen: set[str] = set()
    patches = []
    face_planes = []
    receiver_prisms = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"member_id", "end", "corners_mm"}:
            fail("complete receiving face record required")
        identity = row["member_id"]
        if not isinstance(identity,str) or identity not in incident or identity in seen:
            fail("distinct actual incident member required")
        seen.add(identity)
        member = incident[identity]
        end = "start" if node == member.start_mm else "end"
        if row["end"] != end:
            fail("receiving face is not the actual connected end")
        start_cut,end_cut = member_cut_offsets(member,cuts.get(identity))
        cut = start_cut if end == "start" else end_cut
        other = member.end_mm if end == "start" else member.start_mm
        normal = (np.array(other)-node)/math.dist(other,node)
        up = np.array([0.,0.,1.])-normal*normal[2]
        up /= np.linalg.norm(up)
        side = np.cross(normal,up)
        centre = np.asarray(node)+normal*cut
        patch = corners(row["corners_mm"])
        relative = patch-centre
        half_depth = float(np.max(np.abs(relative@up)))
        half_width = float(np.max(np.abs(relative@side)))
        expected = np.array([centre+su*half_depth*up+sv*half_width*side
                             for su in (-1.,1.) for sv in (-1.,1.)])
        if (half_depth < member.depth_mm/2-AXIS_TOLERANCE_MM
                or half_width < member.width_mm/2-AXIS_TOLERANCE_MM
                or not same_corners(patch,expected)):
            fail("receiving rectangle differs from the actual cut face")
        # The complete face and outward body must remain beyond one side
        # of the head recess; a centre-point-only check is insufficient.
        relative_xy = patch[:,:2]-np.array([cx,cy])
        if not any(sign*normal[axis]>0. and
                   np.min(sign*relative_xy[:,axis]) >= recess[axis]/2-AXIS_TOLERANCE_MM
                   for axis in (0,1) for sign in (-1.,1.)):
            fail("receiving face or outgoing body enters the column recess")
        if thick_receivers:
            # A plate extends inwards from its actual cut face. Check the
            # entire prism, not just the outside face, against a single
            # separating side of the declared recess. The declared land is
            # additional to the recess itself, not a resistance allowance.
            prism = np.vstack((patch, patch-thickness*normal))
            inward_xy = prism[:,:2]-np.array([cx,cy])
            if not any(sign*normal[axis]>0.
                       and np.min(sign*inward_xy[:,axis]) >= recess[axis]/2+recess_land-AXIS_TOLERANCE_MM
                       for axis in (0,1) for sign in (-1.,1.)):
                fail("receiving plate thickness enters the column recess or its declared land")
            # Mitred outer panel edges may be trimmed. Full thickness behind
            # the actual connected RHS envelope must still fit inside the
            # convex assembly envelope; do not count a truncated receiver
            # as a full-thickness interface.
            body_face = np.array([centre+su*member.depth_mm/2*up+sv*member.width_mm/2*side
                                  for su in (-1.,1.) for sv in (-1.,1.)])
            receiver_prisms.append(np.vstack((body_face, body_face-thickness*normal)))
        patches.append(patch)
        face_planes.append((centre,normal))
    vertices = np.vstack(patches)
    for centre,normal in face_planes:
        if np.max((vertices-centre)@normal) > AXIS_TOLERANCE_MM:
            fail("receiving face is not an exterior plane of the declared assembly envelope")
    try:
        envelope = ConvexHull(vertices)
    except QhullError:
        fail("receiving faces do not enclose a three-dimensional assembly envelope")
    if raised:
        if np.min(vertices[:,2]) < head_z+clearance-AXIS_TOLERANCE_MM:
            fail("raised receiver body does not clear actual column head")
    elif np.max(plate@envelope.equations[:,:3].T+envelope.equations[:,3]) > AXIS_TOLERANCE_MM:
        fail("declared plate is outside the receiving envelope")
    if any(np.max(prism@envelope.equations[:,:3].T+envelope.equations[:,3]) > AXIS_TOLERANCE_MM
           for prism in receiver_prisms):
        fail("full-thickness RHS receiving footprint extends outside the assembly envelope")
    member_id, station = anchors[0]
    return member_id,station,{
        "method": ASSEMBLY_SEAT_METHOD, "scope": (
            "declared_flush_plate_top_contact_and_receiving_thickness_geometry_only" if embedded else
            "declared_plate_contact_and_receiving_thickness_geometry_only" if thick_receivers
            else "declared_plate_contact_geometry_only"),
        **({"receiving_plate_thickness_mm": thickness, "minimum_recess_land_mm": recess_land}
           if thick_receivers else {}),
        "assembly_ref": source["assembly_ref"], "plate_id": source["plate_id"],
        **({"embedded_plate": embedded_plate} if embedded else {}),
        "geometry_source_sha256": hashlib.sha256(json.dumps(
            source,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest(),
        **({"minimum_head_clearance_mm": clearance} if raised else {}),
        "member_ids": sorted(incident), "gross_overlap_mm2": float((xmax-xmin)*(ymax-ymin)),
        "column_head_mm2": float(width*depth),
        "centroid_mm": [float((xmin+xmax)/2),float((ymin+ymax)/2),head_z],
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
    if not isinstance(raw, dict) or raw.get("schema") not in (SCHEMA, HORIZONTAL_SEAT_SCHEMA, ASSEMBLY_SEAT_SCHEMA):
        fail("schema", "unsupported bearing schema")
    physical = raw["schema"] == HORIZONTAL_SEAT_SCHEMA
    assembly = raw["schema"] == ASSEMBLY_SEAT_SCHEMA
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
    section_fit = frame.get("section_fit") if (physical or assembly) and isinstance(frame, dict) else None
    if section_fit is not None and (not isinstance(section_fit, dict) or not isinstance(section_fit.get("cuts"), dict)):
        fail("seat_footprint", "physical eave seats require valid declared body cuts")
    cuts = section_fit["cuts"] if section_fit is not None else None
    if assembly and (section_fit is None or section_fit.get("schema") != "scaffold.roof_member_section_fit/2"):
        fail("seat_footprint", "fitted assembly seats require the canonical fitted-face source")
    contacts = []
    identities: set[str] = set()
    member_contacts: set[tuple[str, str, float]] = set()
    assembly_plates: set[str] = set()
    assembly_columns: set[str] = set()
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
        if assembly:
            if station not in (0., 1.) or cuts is None:
                fail(station_field, "assembly seat requires an actual end node and cuts")
            node = member.start_mm if station == 0 else member.end_mm
            assembly_candidate = fitted_assembly_seat_footprint(structure.members,eave_ids,node,
                (cx,cy,width,depth,top),cuts,row.get("assembly_seat"),column_height_mm=height)
            if assembly_candidate[:2] != (member_id,station) or assembly_candidate[2] != row.get("seat_footprint"):
                fail(base+".seat_footprint", "assembly plate contact differs from frozen geometry")
            footprint = assembly_candidate[2]
            if footprint["plate_id"] in assembly_plates or column_id in assembly_columns:
                fail(base+".seat_footprint", "each assembly plate and column must be distinct")
            assembly_plates.add(footprint["plate_id"])
            assembly_columns.add(column_id)
        elif physical:
            if "assembly_seat" in row:
                fail(base,"assembly seat requires its own schema")
            if station not in (0., 1.):
                fail(station_field, "physical eave seat must use a member end node")
            node = member.start_mm if station == 0. else member.end_mm
            candidate = horizontal_seat_footprint(structure.members, eave_ids, node,
                                                  (cx, cy, width, depth, top), cuts)
            if candidate is None or candidate[:2] != (member_id, station) or candidate[2] != row.get("seat_footprint"):
                fail(base+".seat_footprint", "physical eave seat differs from the frozen section and column head")
            footprint = candidate[2]
        elif "seat_footprint" in row or "assembly_seat" in row:
            fail(base+".seat_footprint", "physical seat footprint requires its declared bearing schema")
        contacts.append(RoofBearing(identity, member_id, column_id, (x, y, z),
                                    label(row.get("evidence_ref"), f"{base}.evidence_ref"), footprint))
    return tuple(contacts)
