"""Physical fitted receiver inventory. Recompute all geometry and nominal mass.

The bounded family uses convex steel outer hulls, 12-ish mm inset shell walls
at nonbearing nodes and solid clear-pocket bodies at bearing nodes. The
calculation establishes nominal geometric fit and weight only. It cannot
certify weld execution, stiffness, instability, or joint resistance.
"""
from __future__ import annotations

import math
from itertools import combinations, product
from typing import Any, NoReturn

import numpy as np
from scipy.spatial import ConvexHull, QhullError

from app.services.calculators.roof_bearing_hub_refit import (
    clipped_volume_moment,
    convex_volume_moment,
    solid_pocket_geometry,
)
from app.services.calculators.roof_section_fit import _box, member_cut_offsets

SCHEMA = "scaffold.roof_all_receiver_hubs/1"
EPS = 1e-6


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_RECEIVER_GEOMETRY: " + message)


def numeric(value: Any, low: float, high: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        fail("numeric value outside bounded receiver family")
    return float(value)


def vector(value: Any, shape: tuple[int, ...]) -> np.ndarray:
    try:
        array = np.asarray(value, dtype=float)
    except (ValueError, TypeError) as exc:
        raise ValueError("ROOF_RECEIVER_GEOMETRY: invalid coordinates") from exc
    if array.shape != shape or not np.isfinite(array).all():
        fail("finite actual coordinates required")
    return array


def axes(point: Any, toward: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = np.asarray(toward, dtype=float)-point
    n /= np.linalg.norm(n)
    up = np.array([0., 0., 1.])-n*n[2]
    up /= np.linalg.norm(up)
    return n, up, np.cross(n, up)


def corners(center: np.ndarray, up: np.ndarray, side: np.ndarray,
            h: float, w: float) -> np.ndarray:
    return np.array([center+i*h*up+j*w*side for i, j in product((-1., 1.), repeat=2)])


def same_points(a: np.ndarray, b: np.ndarray) -> bool:
    return a.shape == b.shape and bool(np.all(
        (np.linalg.norm(a[:, None, :]-b[None, :, :], axis=2) <= EPS).sum(axis=0) == 1)
        and np.all((np.linalg.norm(a[:, None, :]-b[None, :, :], axis=2) <= EPS).sum(axis=1) == 1))


def hull_planes(vertices: np.ndarray) -> np.ndarray:
    try:
        planes = ConvexHull(vertices).equations
    except QhullError as exc:
        raise ValueError("ROOF_RECEIVER_GEOMETRY: receiver hull is degenerate") from exc
    return np.array([p for i, p in enumerate(planes)
                     if not any(np.allclose(p, q, rtol=0., atol=1e-8) for q in planes[:i])])


def shell_geometry(vertices: np.ndarray, thickness: float) -> tuple[float, np.ndarray, np.ndarray]:
    eq = hull_planes(vertices)
    outer, om = convex_volume_moment(vertices)
    inner, im = clipped_volume_moment(eq+np.array([0., 0., 0., thickness]))
    if not 0. < inner < outer:
        fail("actual receiver shell must enclose a nonzero internal cavity")
    net = outer-inner
    return net, (om-im)/net, eq


def check_mass(row: Any, identity: str, volume: float, center: Any,
               density: float, application: dict[str, Any]) -> None:
    if (not isinstance(row, dict) or row.get("id") != identity
            or not math.isclose(numeric(row.get("volume_mm3"), 1e-9, 1e12), volume, rel_tol=1e-9)
            or not np.allclose(vector(row.get("centroid_mm"), (3,)), center, rtol=0., atol=EPS)
            or not math.isclose(numeric(row.get("density_kn_m3"), 75., 79.), density, rel_tol=1e-12)
            or row.get("load_application") != application):
        fail("component mass, centroid or routing differs: "+identity)


def declared_lateral_link_fit(link, seat, hub):
    """Bound the existing radial weld-position and plate tolerances.

    Geometry only, with parallel shaft/plate datums. No stress or eccentric
    load-path, axial fit, tilt, weld execution or fabrication approval.
    """
    from app.services.calculators.roof_bearing_link_mechanics import lower_annular_weld_landing
    from app.services.calculators.roof_link_design import upper_annular_weld_landing

    if (link.get("schema") != "scaffold.roof_vertical_bearing_link/4"
            or seat.get("schema") != "scaffold.roof_fitted_assembly_seat/4"):
        fail("raised V4 link and seat required for declared lateral fit")
    allowance = numeric(link["lower_weld_position_allowance_mm"], 0., 25.)
    tol = seat["anchor_fit"]["tolerances_mm"]
    placement = numeric(tol["plate_placement"], 0., 25.)
    dimension = numeric(tol["plate_dimension"], 0., 25.)
    top = vector(seat["plate_top_corners_mm"], (4, 3))
    bottom = vector(seat["plate_bottom_corners_mm"], (4, 3))
    axis = vector(hub["point_mm"], (3,))
    contact = top.mean(axis=0)
    if (not np.allclose(top[:, 2], contact[2], rtol=0., atol=EPS)
            or not np.allclose(bottom[:, :2], top[:, :2], rtol=0., atol=EPS)
            or not np.allclose(bottom[:, 2], contact[2]-seat["embedded_plate_thickness_mm"],
                               rtol=0., atol=EPS)
            or not np.allclose(contact[:2], axis[:2], rtol=0., atol=EPS)
            or axis[2] <= contact[2]):
        fail("actual horizontal plate and coaxial raised shaft required")
    upper = upper_annular_weld_landing(link, hub, axis.tolist())
    lower = lower_annular_weld_landing(link, top, tuple(contact))
    # Plate placement and half-dimension shrink are independent of shaft
    # position. Add adverse shifts, not a root-sum-square estimate.
    lower_margin = lower["margin_mm"]-placement-dimension/2.
    radius = max(upper["required_radial_mm"], lower["required_radial_mm"])
    if (not upper["within_bound"] or lower_margin < 0. or not math.isfinite(radius)
            or radius <= 0.):
        fail("declared lateral link fit lacks upper or lower weld land")
    # The bounding square encloses every circular section and weld at any
    # lateral offset within the declared radial allowance.
    low = contact-np.array([radius,radius,0.])
    high = axis+np.array([radius,radius,0.])
    vertices = np.array(list(product(*zip(low,high,strict=True))))
    return {
        "scope": "declared_lateral_weld_and_steel_clearance_only",
        "status": "PASS",
        "shaft_position_allowance_mm": allowance,
        "plate_placement_allowance_mm": placement,
        "plate_half_dimension_allowance_mm": dimension/2.,
        "upper_margin_mm": upper["margin_mm"],
        "lower_combined_margin_mm": lower_margin,
        "envelope_half_width_mm": radius,
        "axis_point_mm": axis.tolist(),
        "contact_mm": contact.tolist(),
        "unverified": ["axial_fit_and_angular_tolerance", "weld_access_and_execution",
                       "offset_strength_and_stiffness", "actual_fabrication"],
        "capacity_approval": False,
    }, vertices


def verify_receivers(plane: dict[str, Any], layout: Any, raw: dict[str, Any],
                     solid_report: dict[str, Any] | None, *,
                     check_lateral_fit: bool = False,
                     weld_tool_sweep_boxes_mm: dict[str, tuple[list[float], list[float]]] | None = None) -> dict[str, Any]:
    """Rebuild every physical body from actual cut faces; reject any missing port."""
    source = raw.get("all_receiver_hubs")
    if (not isinstance(source, dict) or set(source) != {"schema", "by_node", "steel_density_kn_m3"}
            or source["schema"] != SCHEMA or not isinstance(source["by_node"], dict)):
        fail("complete versioned receiver inventory required")
    density = numeric(source["steel_density_kn_m3"], 75., 79.)
    points = sorted({p for m in layout.members for p in (m.start_mm, m.end_mm)})
    ids = {p: f"N{i:04d}" for i, p in enumerate(points)}
    if len(points) > 256 or set(source["by_node"]) != set(ids.values()):
        fail("receiver inventory must cover every actual joint exactly once")
    cuts = raw["section_fit"]["cuts"]
    ledger = raw.get("joint_self_weight") or {}
    if ledger.get("schema") != "scaffold.roof_joint_self_weight/2":
        fail("routed physical component weight source required")
    weights = {row["node_id"]: row for row in ledger["joints"]}
    if set(weights) != set(ids.values()) or len(weights) != len(ledger["joints"]):
        fail("actual joint mass inventory differs")
    details = {(tuple(row["point_mm"]), row["member_id"]): row
               for row in raw.get("connection_end_details", [])}
    if len(details) != 2*len(layout.members) or len(raw["connection_end_details"]) != len(details):
        fail("complete actual member-end weld inventory required")
    incident: dict[str, dict[str, Any]] = {nid: {} for nid in ids.values()}
    for member in layout.members:
        for key, point, toward in (("start", member.start_mm, member.end_mm),
                                   ("end", member.end_mm, member.start_mm)):
            incident[ids[point]][member.id] = (member, key, toward)
    solids = {r["node_id"]: r for r in (solid_report or {}).get("hubs", [])}
    bearing_rows = {row["assembly_seat"]["plate_id"].split(":")[0]: row
                    for row in plane["properties"]["structure_bearings"]["bearings"]}
    if set(bearing_rows) != set(solids):
        fail("solid recessed body required at each actual bearing")
    support_rows = {row["bearing_id"]: row for row in raw["supports"]}
    raised_columns = []
    for bearing in bearing_rows.values():
        seat = bearing["assembly_seat"]
        if seat["schema"] == "scaffold.roof_fitted_assembly_seat/4":
            column = bearing["seat_footprint"]["embedded_plate"]["column_geometry_mm"]
            raised_columns.append((np.asarray(column["head_centroid"]),
                                   np.array([column["width"],column["depth"]])/2.,
                                   seat["minimum_head_clearance_mm"]))
    if raised_columns and len(raised_columns) != len(bearing_rows):
        fail("mixed raised and recessed bearing family unsupported")
    solved = plane["properties"]["solved_geometry"]
    # This family is rectangular gable only, so the roof solid is the
    # intersection of both sloping upper halfspaces and the projected box.
    from shapely.geometry import Polygon, box
    cover = Polygon([v[:2] for v in solved["boundary_mm"]])
    if not cover.equals(box(*cover.bounds)) or len(solved["faces"]) != 2:
        fail("rectangular two-face roof required")
    xylo = np.array(cover.bounds[:2])
    xyhi = np.array(cover.bounds[2:])

    def check_cover(vertices: np.ndarray, identity: str) -> None:
        if np.any(vertices[:, :2] < xylo-EPS) or np.any(vertices[:, :2] > xyhi+EPS):
            fail("physical body outside actual roof projection: "+identity)
        for face in solved["faces"]:
            normal = np.asarray(face["normal"])
            if normal[2] <= 0. or np.max((vertices-np.asarray(face["vertices_mm"][0]))@normal) > EPS:
                fail("physical body above actual gable cover: "+identity)

    def check_column_clearance(vertices: np.ndarray, identity: str) -> None:
        # Convex hull vertices of each individual body or weld prism.
        # Intersect the actual column plan extended to its required clearance
        # height. The separate vertical stems are intentionally excluded.
        for head, half, clearance in raised_columns:
            low, high = head[:2]-half, head[:2]+half
            if (np.any(vertices[:,:2].max(axis=0) <= low+EPS)
                    or np.any(vertices[:,:2].min(axis=0) >= high-EPS)
                    or vertices[:,2].min() >= head[2]+clearance-EPS):
                continue
            local = vertices-head
            eq = hull_planes(local)
            q = np.vstack((eq, [[1.,0.,0.,-half[0]],[-1.,0.,0.,-half[0]],
                                [0.,1.,0.,-half[1]],[0.,-1.,0.,-half[1]],
                                [0.,0.,1.,-clearance]]))
            volume, _ = clipped_volume_moment(q)
            if volume > 1e-3:
                fail("raised physical body intersects actual column clearance: "+identity)

    bodies = {}
    for member in layout.members:
        body = _box(member, *member_cut_offsets(member, cuts[member.id]))
        verts = np.array([body.center+(np.asarray(signs)*body.half)@body.axes
                          for signs in product((-1., 1.), repeat=3)])
        check_cover(verts, member.id)
        check_column_clearance(verts, member.id)
        normals = np.vstack((body.axes, -body.axes))
        limits = normals@body.center+np.tile(body.half, 2)
        bodies[member.id] = (verts, np.column_stack((normals, -limits)))

    result = {}
    hulls = {}
    stems = {}
    fit_stems = {}
    fit_rows = {}
    weld_solids = {}
    if check_lateral_fit and not raised_columns:
        fail("complete raised bearing geometry required for lateral fit")
    for point, nid in sorted(ids.items()):
        origin = np.asarray(point)
        row = source["by_node"][nid]
        if (not isinstance(row, dict) or set(row) != {"point_mm", "receiving_faces", "wall_thickness_mm"}
                or not np.allclose(vector(row["point_mm"], (3,)), origin, rtol=0., atol=EPS)
                or not isinstance(row["receiving_faces"], list)):
            fail("actual node and receiving faces required: "+nid)
        thickness = numeric(row["wall_thickness_mm"], 6., 30.)
        faces = row["receiving_faces"]
        if (len(faces) != len(incident[nid]) or
                {f.get("member_id") for f in faces if isinstance(f, dict)} != set(incident[nid])):
            fail("receiving faces must match every physical incident end: "+nid)
        components = {c["id"]: c for c in weights[nid]["components"]}
        if len(components) != len(weights[nid]["components"]):
            fail("duplicate joint component: "+nid)
        mapped = {nid+":net-miter-hub"}
        vertices: list[np.ndarray] = []
        prisms, ports = [], []
        deposit_vertices: list[np.ndarray] = []
        for face in faces:
            if set(face) != {"member_id", "end", "corners_mm"}:
                fail("complete physical receiving face required")
            mid = face["member_id"]
            member, end, toward = incident[nid][mid]
            if end != face["end"]:
                fail("receiving face end differs")
            n, up, side = axes(origin, toward)
            cut = cuts[mid][end+"_mm"]
            center = origin+cut*n
            patch = vector(face["corners_mm"], (4, 3))
            rel = patch-center
            h = float(np.max(abs(rel@up)))
            w = float(np.max(abs(rel@side)))
            if (not same_points(patch, corners(center, up, side, h, w))
                    or h < member.depth_mm/2-EPS or w < member.width_mm/2-EPS):
                fail("receiver rectangle differs from actual cut and section: "+mid)
            body_face = corners(center, up, side, member.depth_mm/2, member.width_mm/2)
            prisms.append(np.vstack((body_face-origin, body_face-origin-thickness*n)))
            vertices.extend(patch-origin)
            ports.append((center-origin, n))
            detail = details.get((point, mid))
            group = (detail or {}).get("fillet_weld_group") or {}
            if detail is None or tuple(detail["toward_mm"]) != toward:
                fail("weld source must belong to actual incident end")
            radius = numeric(group.get("outer_corner_radius_mm"), 2., 100.)
            throat = numeric(group.get("throat_mm"), 3., 15.)
            leg = math.sqrt(2.)*throat
            wall = numeric(group.get("wall_thickness_mm"), 2., 25.)
            if (leg > wall or min(h-member.depth_mm/2, w-member.width_mm/2) < leg-EPS
                    or radius >= min(member.depth_mm, member.width_mm)/2):
                fail("nominal flat weld does not fit receiver land")
            segments = group.get("segments_mm")
            if not isinstance(segments, list) or len(segments) != 4:
                fail("four distinct full flat welds required")
            seen = set()
            for segment in segments:
                a = vector(segment["points_mm"], (2, 3))
                matches = []
                for i, (fixed, swept, half, run) in enumerate((
                        (up, side, member.depth_mm/2, member.width_mm/2),
                        (side, up, member.width_mm/2, member.depth_mm/2))):
                    for sign in (-1., 1.):
                        p = center+sign*half*fixed
                        ends = np.array([p-(run-radius)*swept, p+(run-radius)*swept])
                        if same_points(a, ends):
                            matches.append((i, sign, fixed, ends))
                if len(matches) != 1 or matches[0][:2] in seen:
                    fail("weld does not cover actual flat face: "+mid)
                i, sign, fixed, ends = matches[0]
                seen.add((i, sign))
                identity = f'{nid}:{mid}:{segment["id"]}:nominal-deposit'
                if identity in mapped:
                    fail("duplicate weld mass")
                mapped.add(identity)
                center_of_mass = ends.mean(axis=0)+leg/3*(n+sign*fixed)
                check_mass(components.get(identity), identity, throat**2*math.dist(*ends),
                           center_of_mass, density, {"kind": "joint_axis"})
                deposit = np.vstack((ends, ends+leg*n, ends+leg*sign*fixed))
                check_column_clearance(deposit, identity)
                deposit_vertices.extend(deposit)
                if check_lateral_fit:
                    weld_solids[identity] = (deposit, hull_planes(deposit))
        verts = np.asarray(vertices)
        eq = hull_planes(verts)
        for center, n in ports:
            if np.max((verts-center)@n) > EPS:
                fail("receiver face is not an exterior hull plane: "+nid)
        if any(np.max(prism@eq[:, :3].T+eq[:, 3]) > EPS for prism in prisms):
            fail("full receiving thickness not contained in hull: "+nid)
        if nid in solids:
            bearing = bearing_rows[nid]
            seat = bearing["assembly_seat"]
            if faces != seat["receiving_faces"] or thickness != seat["receiving_plate_thickness_mm"]:
                fail("receiver body differs from actual bearing seat")
            relief = solids[nid].get("faceted_corner_relief_mm", 0.)
            geom = solid_pocket_geometry(faces, list(point), seat["recess_width_mm"]/2,
                                         seat["recess_depth_mm"]/2, relief_mm=relief)
            volume = geom["net_hub_volume_mm3"]
            center = geom["net_hub_centroid_mm"]
            link = support_rows[bearing["id"]]["bearing_link"]
            top = np.asarray(seat["plate_top_corners_mm"])
            contact = top.mean(axis=0)
            if not np.allclose(contact[:2], origin[:2], rtol=0., atol=EPS):
                fail("vertical shaft must be centered at actual bearing")
            if raised_columns:
                r = link["diameter_mm"]/2.+math.sqrt(2.)*max(
                    x["throat_mm"] for x in link["strength_basis"]["welds"].values())
                low = contact-np.array([r,r,0.])
                high = origin+np.array([r,r,0.])
                vs = np.array(list(product(*zip(low,high,strict=True))))
                stems[nid] = (vs,hull_planes(vs))
                if check_lateral_fit:
                    row, expanded = declared_lateral_link_fit(link, seat, {**geom, "point_mm": list(point)})
                    fit_stems[nid] = (expanded, hull_planes(expanded))
                    fit_rows[bearing["id"]] = {"node_id":nid, **row}
            for end, z, direction, application in (
                    ("upper", origin[2], -1., {"kind": "joint_axis"}),
                    ("lower", contact[2], 1., {"kind": "bearing_contact", "bearing_id": bearing["id"]})):
                throat = link["strength_basis"]["welds"][end]["throat_mm"]
                leg = math.sqrt(2.)*throat
                radius = link["diameter_mm"]/2
                outer_r = radius+leg
                square = np.array([[x, y, 0.] for x, y in product((-outer_r, outer_r), repeat=2)])
                if end == "upper":
                    # The entire enclosing square must be on solid cap plane
                    # at the top of the actual clear pocket.
                    cap = np.vstack((square, square+np.array([0.,0.,thickness]))) if relief or raised_columns else square
                    if (np.max(cap@eq[:, :3].T+eq[:, 3]) > EPS
                            or outer_r > min(seat["recess_width_mm"], seat["recess_depth_mm"])/2):
                        fail("upper shaft weld has no complete nominal solid landing")
                elif np.any(contact[:2]-outer_r < top[:, :2].min(axis=0)-EPS) or np.any(
                        contact[:2]+outer_r > top[:, :2].max(axis=0)+EPS):
                    fail("lower shaft weld has no complete nominal plate landing")
                identity = nid+":proposed-stem-fillet-"+end
                mapped.add(identity)
                check_mass(components.get(identity), identity, math.pi*leg**2*(radius+leg/3),
                           [origin[0], origin[1], z+direction*leg/3],
                           link["density_kn_m3"], application)
        else:
            volume, local_center, _ = shell_geometry(verts, thickness)
            center = origin+local_center
        check_mass(components.get(nid+":net-miter-hub"), nid+":net-miter-hub",
                   volume, center, density, {"kind": "joint_axis"})
        if mapped != set(components):
            fail("unbound or missing physical components at "+nid)
        global_vertices = verts+origin
        check_cover(global_vertices, nid)
        check_column_clearance(global_vertices, nid)
        check_cover(np.asarray(deposit_vertices), nid+" welds")
        global_eq = eq.copy()
        global_eq[:, 3] -= global_eq[:, :3]@origin
        hulls[nid] = (global_vertices, global_eq)
        result[nid] = {"receiver_count": len(faces), "net_volume_mm3": volume,
                       "centroid_mm": np.asarray(center).tolist(), "nominal_component_count": len(mapped),
                       "scope": "nominal_geometry_and_mass_only"}

    def check_overlap(a: tuple[np.ndarray, np.ndarray], b: tuple[np.ndarray, np.ndarray],
                      label: str) -> None:
        v, eq = a
        w, eq2 = b
        if np.any(v.max(axis=0) <= w.min(axis=0)+EPS) or np.any(w.max(axis=0) <= v.min(axis=0)+EPS):
            return
        if np.any(np.min(w@eq[:, :3].T+eq[:, 3], axis=0) >= -EPS) or np.any(
                np.min(v@eq2[:, :3].T+eq2[:, 3], axis=0) >= -EPS):
            return
        # Translate the halfspaces to local coordinates for numeric accuracy.
        origin = v.mean(axis=0)
        q = np.vstack((eq, eq2))
        q[:, 3] += q[:, :3]@origin
        volume, _ = clipped_volume_moment(q)
        if volume > 1e-3:
            fail("physical receiver envelope intersects "+label)

    for nid, hub in hulls.items():
        for mid, member_body in bodies.items():
            check_overlap(hub, member_body, nid+" / "+mid)
    for first_id, second_id in combinations(hulls, 2):
        check_overlap(hulls[first_id], hulls[second_id], first_id+" / "+second_id)
    for nid, stem in stems.items():
        for mid, member_body in bodies.items():
            check_overlap(stem,member_body,nid+" stem / "+mid)
        for other, hub in hulls.items():
            if other != nid:
                check_overlap(stem,hub,nid+" stem / "+other)
    if check_lateral_fit:
        if set(fit_stems) != set(stems) or len(fit_rows) != len(bearing_rows):
            fail("complete actual lateral link inventory required")
        for nid, stem in fit_stems.items():
            for mid, member_body in bodies.items():
                check_overlap(stem, member_body, nid+" tolerance stem / "+mid)
            for other, hub in hulls.items():
                if other != nid:
                    check_overlap(stem, hub, nid+" tolerance stem / "+other)
            for identity, weld in weld_solids.items():
                check_overlap(stem, weld, nid+" tolerance stem / "+identity)
        for first_id, second_id in combinations(fit_stems, 2):
            check_overlap(fit_stems[first_id], fit_stems[second_id], first_id+" / "+second_id+" tolerance stems")
    if weld_tool_sweep_boxes_mm is not None:
        if not check_lateral_fit or set(weld_tool_sweep_boxes_mm) != set(bearing_rows):
            fail("tool sweep requires complete verified bearing and shaft inventory")
        for nid, (lower, upper) in sorted(weld_tool_sweep_boxes_mm.items()):
            lo, hi = vector(lower, (3,)), vector(upper, (3,))
            if np.any(lo >= hi):
                fail("positive tool sweep enclosure required")
            verts = np.array(list(product(*zip(lo, hi, strict=True))))
            box = (verts, hull_planes(verts))
            for inventory in (bodies, hulls, weld_solids, fit_stems):
                for identity, obstacle in inventory.items():
                    # The calling calculation checks the exact clear pocket
                    # and its own shaft and seats as an annulus, not a box.
                    if identity != nid:
                        check_overlap(box, obstacle, nid+" weld tool / "+identity)
    return {"schema": SCHEMA, "nodes": result, "receiver_count": sum(r["receiver_count"] for r in result.values()),
            "scope": "all_receiver_geometry_and_nominal_mass_not_resistance_or_stiffness",
            **({"declared_lateral_link_fit": {
                "schema":"scaffold.roof_declared_lateral_link_fit/1",
                "scope":"actual_nominal_steel_envelopes_and_declared_lateral_tolerance_only",
                "items":fit_rows,"capacity_approval":False}}
               if check_lateral_fit else {}),
            "capacity_approval": False}


def refit_inset_candidate(snapshot: dict[str, Any], seed: dict[str, Any],
                          receiver_source: dict[str, Any], inset_mm: float, *,
                          lift_mm: float | None = None, shaft_diameter_mm: float | None = None,
                          shaft_pocket_mm: float | None = None) -> dict[str, Any]:
    """Move exterior axes inwards or raise an inset frame; remap every physical port.

    This only supports the same topology and unchanged member directions.
    Original receiving dimensions and cuts are retained, but their physical
    locations, weight centroids, catalog bindings and attachment stations are
    regenerated. The resulting full candidate must pass independent replay.
    """
    from copy import deepcopy

    from app.services.calculators.roof_framing_draft import propose_roof_framing

    raised = lift_mm is not None
    if (seed.get("station_layout") != "subdivide_between_anchors"
            or seed.get("frame_axis_lift_mm")
            or (raised and seed.get("edge_axis_inset_mm") != inset_mm)
            or (not raised and seed.get("edge_axis_inset_mm"))
            or any(row.get("schema") != "scaffold.roof_solid_bearing_hubs/1"
                   for row in seed.get("gravity_analysis", {}).get("solid_bearing_hubs_by_roof", {}).values())):
        fail("one original anchor-subdivision layout required")
    if raised:
        lift_mm = numeric(lift_mm,150.,350.)
        shaft_diameter_mm = numeric(shaft_diameter_mm,50.,100.)
        shaft_pocket_mm = numeric(shaft_pocket_mm,120.,300.)
    elif shaft_diameter_mm is not None or shaft_pocket_mm is not None:
        fail("shaft redesign requires explicit raised frame")
    if seed.get("bearing_geometry") != "fitted_assembly_plate_overlap":
        fail("actual fitted assembly seat required")
    inset = numeric(inset_mm, 25., 300.)
    p = deepcopy(seed)
    g = p["gravity_analysis"]
    if ({"joint_assessments_by_roof", "contact_envelopes_by_column", "vertical_contact_ratings_by_column",
         "bending_end_releases_by_roof", "cut_end_load_transfer"} & g.keys()):
        fail("fixed ratings/releases or duplicate line load sources cannot be inherited")
    bare = {k: deepcopy(v) for k, v in p.items() if k not in (
        "gravity_analysis", "member_sections_by_role", "bearing_geometry")}
    old = propose_roof_framing(snapshot, bare)
    new = propose_roof_framing(snapshot, {**bare, "edge_axis_inset_mm": inset,
                                        **({"frame_axis_lift_mm": lift_mm} if raised else {})})
    old_roofs = old["ancillary_geometry"]["roof_planes"]
    new_roofs = new["ancillary_geometry"]["roof_planes"]
    if len(old_roofs) != 1 or len(new_roofs) != 1:
        fail("one explicit rectangular fitted roof per inset design supported")
    old_roof, = old_roofs
    new_roof, = new_roofs
    rid = old_roof["id"]
    if new_roof["id"] != rid:
        fail("roof owner changed")
    old_members = old_roof["properties"]["structure_layout"]["members"]
    new_members = new_roof["properties"]["structure_layout"]["members"]
    old_points = sorted({tuple(q) for m in old_members for q in m["axis_mm"]})
    new_points = sorted({tuple(q) for m in new_members for q in m["axis_mm"]})
    if len(old_points) != len(new_points) or len(old_members) != len(new_members):
        fail("inset changes topology, rebuild candidate explicitly")
    old_index = {q: i for i, q in enumerate(old_points)}
    new_index = {q: i for i, q in enumerate(new_points)}

    def key(member: dict[str, Any], index: dict[Any, int]) -> tuple[Any, ...]:
        return member["role"], *(index[tuple(q)] for q in member["axis_mm"])

    new_by_key = {key(m, new_index): m for m in new_members}
    mapped: dict[str, dict[str, Any]] = {}
    for original_member in old_members:
        mapped_member = new_by_key.get(key(original_member, old_index))
        if mapped_member is None:
            fail("inset does not preserve complete member adjacency")
        mapped[original_member["id"]] = mapped_member
    if len({m["id"] for m in mapped.values()}) != len(old_members):
        fail("inset does not preserve complete member adjacency")
    old_by_id = {m["id"]: m for m in old_members}
    old_cuts = g["section_fit_by_roof"][rid]["cuts"]
    if set(old_cuts) != set(mapped):
        fail("old cuts do not match actual original topology")
    cuts = {mapped[mid]["id"]: deepcopy(row) for mid, row in old_cuts.items()}
    for mid, member in mapped.items():
        a, b = member["axis_mm"]
        old_a, old_b = old_by_id[mid]["axis_mm"]
        n, _, _ = axes(a, b)
        old_n, _, _ = axes(old_a, old_b)
        if not np.allclose(n, old_n, rtol=0., atol=1e-10):
            fail("inset changes actual member direction")
        if sum(cuts[member["id"]].values()) >= math.dist(a, b)-EPS:
            fail("inset consumes physical cut member")
    g["section_fit_by_roof"][rid]["cuts"] = cuts
    g["section_fit_by_roof"][rid]["basis_ref"] = "Inset refitted actual receiver geometry and unchanged cut depths"
    source = deepcopy(receiver_source)
    if source.get("schema") != SCHEMA or set(source.get("by_node", {})) != {
            f"N{i:04d}" for i in range(len(old_points))}:
        fail("one explicit receiver source per original joint required")
    density = numeric(source["steel_density_kn_m3"], 75., 79.)
    weights = {j["node_id"]: j for j in g["joint_self_weight_by_roof"][rid]["joints"]}
    seats = g["assembly_seats_by_roof"][rid]
    head_seats = {seat["plate_id"].split(":")[0]: seat for seat in seats.values()}
    links_by_node = {seat["plate_id"].split(":")[0]: g["bearing_links_by_roof"][rid][cid]
                     for cid, seat in seats.items()} if raised else {}
    if set(weights) != set(source["by_node"]):
        fail("actual original mass inventory differs")
    details = {(tuple(r["point_mm"]), r["member_id"]): r for r in g["connection_end_details"]}
    if len(details) != 2*len(old_members):
        fail("actual member end source incomplete")
    used = set()
    for i, (old_point, new_point) in enumerate(zip(old_points, new_points, strict=True)):
        nid = f"N{i:04d}"
        row = source["by_node"][nid]
        origin, old_origin = np.asarray(new_point), np.asarray(old_point)
        shift = origin-old_origin
        if not np.allclose(row["point_mm"], old_origin, rtol=0., atol=EPS):
            fail("old receiver point differs from actual original topology")
        weight = weights[nid]
        if tuple(weight["point_mm"]) != old_point:
            fail("old weight point differs")
        row["point_mm"] = list(new_point)
        weight["point_mm"] = list(new_point)
        components = {c["id"]: c for c in weight["components"]}
        new_faces = []
        for face in row["receiving_faces"]:
            mid, end = face["member_id"], face["end"]
            member = old_by_id[mid]
            target = mapped[mid]
            if end not in ("start", "end") or tuple(member["axis_mm"][end == "end"]) != old_point:
                fail("old receiving face does not match actual end")
            toward = target["axis_mm"][end == "start"]
            if tuple(target["axis_mm"][end == "end"]) != new_point:
                fail("new member endpoint differs from mapped receiver")
            dkey = (old_point, mid)
            detail = details.get(dkey)
            if detail is None or dkey in used:
                fail("old physical end weld missing or duplicate")
            used.add(dkey)
            new_mid = target["id"]
            new_faces.append({"member_id": new_mid, "end": end,
                              "corners_mm": (np.asarray(face["corners_mm"])+shift).tolist()})
            detail["point_mm"] = list(new_point)
            detail["toward_mm"] = list(toward)
            detail["member_id"] = new_mid
            detail["detail_ref"] = "Actual inset cut-face weld; nominal geometry, resistance and execution unqualified"
            group = detail["fillet_weld_group"]
            for segment in group["segments_mm"]:
                segment["points_mm"] = (np.asarray(segment["points_mm"])+shift).tolist()
                old_id = f'{nid}:{mid}:{segment["id"]}:nominal-deposit'
                comp = components.get(old_id)
                if comp is None:
                    fail("actual old weld deposit missing")
                comp["id"] = f'{nid}:{new_mid}:{segment["id"]}:nominal-deposit'
                comp["centroid_mm"] = (np.asarray(comp["centroid_mm"])+shift).tolist()
                comp["density_kn_m3"] = density
        row["receiving_faces"] = new_faces
        hub = components.get(nid+":net-miter-hub")
        if hub is None:
            fail("old hub mass missing")
        if nid in head_seats:
            expected_shift = np.array([0.,0.,lift_mm if raised else 0.])
            if not np.allclose(shift,expected_shift,rtol=0.,atol=EPS):
                fail("refit moves a locked actual column bearing horizontally")
            seat = head_seats[nid]
            if raised:
                assert shaft_diameter_mm is not None
                if seat["schema"] != "scaffold.roof_fitted_assembly_seat/3":
                    fail("original embedded seat required")
                link = links_by_node[nid]
                if link["schema"] != "scaffold.roof_vertical_bearing_link/3":
                    fail("original circular shaft strength source required")
                seat.update(schema="scaffold.roof_fitted_assembly_seat/4",
                            minimum_head_clearance_mm=10.,recess_width_mm=shaft_pocket_mm,
                            recess_depth_mm=shaft_pocket_mm)
                seat["assembly_ref"] = "Raised solid receiver and separate finite shaft; unqualified"
                weight["assembly_ref"] = seat["assembly_ref"]
                old_d = link["diameter_mm"]
                for end, direction in (("upper",-1.),("lower",1.)):
                    comp = components[nid+":proposed-stem-fillet-"+end]
                    a = link["strength_basis"]["welds"][end]["throat_mm"]
                    leg = math.sqrt(2.)*a
                    if not math.isclose(comp["volume_mm3"],math.pi*leg**2*(old_d/2+leg/3),rel_tol=1e-9):
                        fail("original shaft weld mass inconsistent")
                    z = new_point[2] if end == "upper" else float(np.mean(seat["plate_top_corners_mm"],axis=0)[2])
                    comp.update(volume_mm3=math.pi*leg**2*(shaft_diameter_mm/2+leg/3),
                                centroid_mm=[new_point[0],new_point[1],z+direction*leg/3],
                                material_basis_ref="Resized actual shaft annular deposit; nominal only")
                link["diameter_mm"] = shaft_diameter_mm
                link["basis_ref"] = "Raised and resized finite circular shaft; actual qualification required"
                link["strength_basis"]["fy_mpa"] = min(315.,link["strength_basis"]["fy_mpa"])
                link["strength_basis"]["basis_ref"] = "Conditional 315 MPa trial yield cap; actual stock grade and resistance unqualified"
            seat["receiving_faces"] = deepcopy(new_faces)
            geom = solid_pocket_geometry(new_faces, list(new_point), seat["recess_width_mm"]/2,
                                         seat["recess_depth_mm"]/2)
            volume, center = geom["net_hub_volume_mm3"], geom["net_hub_centroid_mm"]
        else:
            verts = np.vstack([np.asarray(f["corners_mm"])-origin for f in new_faces])
            volume, local_center, _ = shell_geometry(verts, row["wall_thickness_mm"])
            center = (origin+local_center).tolist()
        hub.update(volume_mm3=volume, centroid_mm=center, density_kn_m3=density,
                   material_basis_ref="Recomputed inset receiver hull and nominal cavity; no resistance qualification")
    if used != set(details):
        fail("unmapped physical end in original source")
    g["all_receiver_hubs_by_roof"] = {rid: source}
    pressure = g["normal_pressure_transfer_by_roof"][rid]
    if pressure["schema"] != ("scaffold.roof_normal_pressure_transfer/4" if raised
                              else "scaffold.roof_normal_pressure_transfer/3"):
        fail("actual zoned pressure cases required for refitted transfer")
    stations = {}
    for mid, positions in pressure["stations_mm_by_member"].items():
        new_member = mapped[mid]
        old_body = math.dist(*old_by_id[mid]["axis_mm"])-sum(old_cuts[mid].values())
        new_body = math.dist(*new_member["axis_mm"])-sum(cuts[new_member["id"]].values())
        fractions = [(x-old_cuts[mid]["start_mm"])/old_body for x in positions]
        if not all(0. < x < 1. for x in fractions):
            fail("old attachment station outside actual cut body")
        stations[new_member["id"]] = [cuts[new_member["id"]]["start_mm"]+f*new_body for f in fractions]
    pressure["stations_mm_by_member"] = stations
    pressure["schema"] = "scaffold.roof_normal_pressure_transfer/4"
    pressure["projected_vertical_kn_m2_by_case"] = {
        "COVERING_DEAD": -g["projected_dead_kn_m2"], "ROOF_LIVE": -g["projected_live_kn_m2"],
        **{k: row["upward_kn_m2"] for k, row in g.get("additional_vertical_pressures", {}).items()}}
    if not raised:
        pressure["transfer_basis_ref"] = "Actual full-surface inset attachment wrench; attachment and design wind unverified"
    p["edge_axis_inset_mm"] = inset
    if raised:
        p["frame_axis_lift_mm"] = lift_mm
        p["profile_id"] += "--raised-"+str(lift_mm)+"-shaft-"+str(shaft_diameter_mm)+"-pocket-"+str(shaft_pocket_mm)
    else:
        p["profile_id"] += "--inset-"+str(inset)
    return p

def resize_receiver_shells(profile: dict[str, Any], sizes_by_roof: dict[str, Any]) -> dict[str, Any]:
    """Create an unrated trial with thicker *internal* shell walls only.

    Actual faces, end cuts, weld land, footprint, solid heads and members
    stay fixed. Recompute net steel volume and centroid, discard every
    prior global stiffness/rating binding. The caller must supply newly
    condensed matrices for changed bodies and replay the whole assembly.
    """
    from copy import deepcopy

    candidate = deepcopy(profile)
    g = candidate.get("gravity_analysis", {})
    receivers = g.get("all_receiver_hubs_by_roof")
    if (not isinstance(receivers, dict) or not receivers
            or not isinstance(sizes_by_roof, dict) or not sizes_by_roof
            or not set(sizes_by_roof) <= set(receivers)
            or any(k in g for k in ("joint_assessments_by_roof", "joint_rating_catalog",
                                   "joint_qualification_catalog", "contact_qualification_catalog",
                                   "vertical_contact_ratings_by_column", "contact_envelopes_by_column"))):
        fail("bounded unrated shell-only resize required")
    g.pop("multiport_joint_stiffness_by_roof", None)
    # Geometry-only trial cannot carry qualification selectors before new
    # matrices have been bound. Search restores the independent catalog only
    # after exact new source checks, never an old selected rating.
    g.pop("multiport_qualification_catalog", None)
    count = 0
    for rid, sizes in sorted(sizes_by_roof.items()):
        inventory = receivers[rid]["by_node"]
        heads = {s["plate_id"].split(":")[0] for s in g["assembly_seats_by_roof"][rid].values()}
        if (not isinstance(sizes, dict) or not sizes or not set(sizes) <= set(inventory)-heads):
            fail("only actual nonbearing shells may be enlarged")
        ledger = {j["node_id"]: j for j in g["joint_self_weight_by_roof"][rid]["joints"]}
        for nid, value in sorted(sizes.items()):
            row = inventory[nid]
            old = row["wall_thickness_mm"]
            thickness = numeric(value, old, 30.)
            if thickness <= old:
                fail("shell trial must strictly increase existing thickness")
            origin = vector(row["point_mm"], (3,))
            vertices = np.vstack([vector(f["corners_mm"], (4, 3))-origin for f in row["receiving_faces"]])
            v0, c0, _ = shell_geometry(vertices, old)
            hub, = (c for c in ledger[nid]["components"] if c["id"] == nid+":net-miter-hub")
            check_mass(hub, nid+":net-miter-hub", v0, origin+c0,
                       receivers[rid]["steel_density_kn_m3"], {"kind": "joint_axis"})
            v, c, eq = shell_geometry(vertices, thickness)
            # Precheck the full receiving thickness using the actual existing
            # member footprints in the later canonical verify_receivers pass.
            if not v > v0 or not np.isfinite(eq).all():
                fail("shell resize must add actual steel with finite geometry")
            row["wall_thickness_mm"] = thickness
            hub.update(volume_mm3=v, centroid_mm=(origin+c).tolist())
            count += 1
    if not 1 <= count <= 16:
        fail("bounded shell resize inventory required")
    return candidate
