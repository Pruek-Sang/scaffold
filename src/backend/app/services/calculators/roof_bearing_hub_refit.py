"""Refit the actual bearing hubs with a wider longitudinal solid bridge.

Only the explicitly declared fitted, orthogonal, square-column pocket family
is supported. The actual outer convex hull and clear recess determine the
net solid geometry, volume and centroid, not the old reaction or a rating.
Move the receiving faces, member cuts and the attached weld deposits together.
No continuum strength, fabrication or whole-joint qualification is implied.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, NoReturn

import numpy as np
from scipy.optimize import linprog
from scipy.spatial import ConvexHull, HalfspaceIntersection

EPS = 1e-6


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_BEARING_HUB_REFIT: " + message)


def convex_volume_moment(points: Any) -> tuple[float, np.ndarray]:
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all():
        fail("finite three-dimensional vertices required")
    h = ConvexHull(p)
    center = p[h.vertices].mean(axis=0)
    triangles = p[h.simplices]
    volume = np.abs(np.linalg.det(triangles-center))/6.
    total = float(volume.sum())
    if not math.isclose(total, h.volume, rel_tol=1e-9, abs_tol=1e-5):
        fail("inconsistent convex volume")
    return total, volume @ ((center+triangles.sum(axis=1))/4.)


def clipped_volume_moment(planes: Any) -> tuple[float, np.ndarray]:
    q = np.asarray(planes, dtype=float)
    lp = linprog([0.,0.,0.,-1.], A_ub=np.column_stack((q[:,:3],np.ones(len(q)))),
                 b_ub=-q[:,3], bounds=[(None,None)]*3+[(0.,None)], method="highs")
    if lp.status == 2 or (lp.success and lp.x[3] <= EPS):
        return 0., np.zeros(3)
    if not lp.success:
        fail("convex clip interior unavailable")
    return convex_volume_moment(HalfspaceIntersection(q,lp.x[:3]).intersections)


SOLID_SCHEMA = "scaffold.roof_solid_bearing_hubs/1"
RELIEF_SCHEMA = "scaffold.roof_solid_bearing_hubs/2"


def pocket_planes(half_width: float, half_depth: float, relief_mm: float = 0.) -> np.ndarray:
    """Exact planar 16-sided relief, not a circular manufacturing radius.

    Each tangent halfspace contains the original clear square. The
    maximum extra cut beyond each original side is relief_mm. The diagonal
    faces run through the old square corners, eliminating its 90-degree
    vertical reentrant edges. No stress-reduction credit is assumed.
    """
    if not all(math.isfinite(x) and x > 0. for x in (half_width, half_depth)):
        fail("positive finite clear pocket required")
    if relief_mm == 0.:
        return np.array([[1.,0.,0.,-half_width],[-1.,0.,0.,-half_width],
                         [0.,1.,0.,-half_depth],[0.,-1.,0.,-half_depth],[0.,0.,1.,0.]])
    if (type(relief_mm) not in (float, int) or not math.isfinite(relief_mm)
            or not 5. <= relief_mm <= 18.
            or not math.isclose(half_width, half_depth, rel_tol=0., abs_tol=EPS)):
        fail("bounded explicit faceted relief on square clear pocket required")
    r = relief_mm/(1.-1./math.sqrt(2.))
    c = half_width-r/math.sqrt(2.)
    if c <= 0.:
        fail("faceted relief consumes clear pocket core")
    result = []
    for i in range(16):
        a = i*math.pi/8.
        nx, ny = math.cos(a), math.sin(a)
        if abs(nx) < 1.e-12:
            nx = 0.
        if abs(ny) < 1.e-12:
            ny = 0.
        distance = c*(abs(nx)+abs(ny))+r
        if distance+EPS < half_width*abs(nx)+half_depth*abs(ny):
            fail("relief clips mandatory column clearance")
        result.append([nx, ny, 0., -distance])
    return np.array([*result, [0.,0.,1.,0.]])


def solid_pocket_geometry(faces: list[dict[str, Any]], point: list[float],
                          half_width: float, half_depth: float, *,
                          relief_mm: float = 0.) -> dict[str, Any]:
    origin = np.asarray(point, dtype=float)
    vertices = np.vstack([np.asarray(r["corners_mm"])-origin for r in faces])
    hull = ConvexHull(vertices)
    eq = np.asarray([p for i,p in enumerate(hull.equations)
                     if not any(np.allclose(p,q,rtol=0.,atol=1e-8) for q in hull.equations[:i])])
    v,m = convex_volume_moment(vertices)
    # The retained assembly uses a vertical clear pocket below the actual
    # axis-level upper attachment, so the solid is O minus that pocket.
    pocket = pocket_planes(half_width, half_depth, relief_mm)
    pv,pm = clipped_volume_moment(np.vstack((eq,pocket)))
    net = v-pv
    if not 0. < net <= v or pv <= 0.:
        fail("positive solid and actual recessed volume required")
    return {"outer_vertices_mm": (vertices+origin).tolist(),
            "outer_planes_local": eq.tolist(), "net_hub_volume_mm3": net,
            "net_hub_centroid_mm": ((m-pm)/net+origin).tolist(),
            "outer_volume_mm3": v, "recess_removed_mm3": pv,
            "point_mm": list(point), "receiving_faces": deepcopy(faces),
            "recess_half_width_mm": half_width, "recess_half_depth_mm": half_depth,
            **({"faceted_corner_relief_mm": relief_mm, "pocket_planes_local": pocket.tolist()}
               if relief_mm else {})}


def refit_bearing_hubs(profile: dict[str, Any], longitudinal_cut_mm: float,
                       *, longitudinal_axis: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Rebuild actual solid support hubs; pass the returned profile to the real solver.

    Axis must be the actual horizontal eave direction, verified against the
    opposite horizontal end ports at every support. The existing source-bound
    bearing fit and body overlap checks independently reject any invalid fit.
    """
    if (type(longitudinal_cut_mm) not in (int,float) or not math.isfinite(longitudinal_cut_mm)
            or not 150. <= longitudinal_cut_mm <= 300.
            or type(longitudinal_axis) is not int or longitudinal_axis not in (0,1)):
        fail("explicit bounded longitudinal cut and horizontal axis required")
    p = deepcopy(profile)
    g = p["gravity_analysis"]
    if ({"joint_assessments_by_roof", "contact_envelopes_by_column",
         "vertical_contact_ratings_by_column", "bending_end_releases_by_roof"} & g.keys()
            or p.get("bearing_geometry") != "fitted_assembly_plate_overlap"):
        fail("fitted geometry and no fixed old ratings or releases required")
    cuts_by_roof = g["section_fit_by_roof"]
    seats_by_roof = g["assembly_seats_by_roof"]
    ledgers = g["joint_self_weight_by_roof"]
    if not cuts_by_roof.keys() == seats_by_roof.keys() == ledgers.keys() or len(ledgers)!=1:
        fail("one actual roof with complete physical inventories required")
    details = {(tuple(r["point_mm"]),r["member_id"]): r for r in g["connection_end_details"]}
    if len(details)!=len(g["connection_end_details"]):
        fail("distinct actual member ends required")
    results=[]
    for rid,seats in sorted(seats_by_roof.items()):
        fit=cuts_by_roof[rid]
        if fit["schema"]!="scaffold.roof_member_section_fit/2" or ledgers[rid]["schema"]!="scaffold.roof_joint_self_weight/2":
            fail("canonical fitted cut and routed weight sources required")
        joints={r["node_id"]:r for r in ledgers[rid]["joints"]}
        for cid,seat in sorted(seats.items()):
            if seat["schema"]!="scaffold.roof_fitted_assembly_seat/3":
                fail("actual embedded plate seat required")
            nid=seat["plate_id"].split(":")[0]
            joint=joints[nid]
            point=np.asarray(joint["point_mm"],dtype=float)
            hulls=[r for r in joint["components"] if r["id"]==nid+":net-miter-hub"]
            if len(hulls)!=1:
                fail("one existing actual shell mass component required")
            hub=hulls[0]
            eave=[]
            for face in seat["receiving_faces"]:
                mid=face["member_id"]
                detail=details[(tuple(point),mid)]
                d=np.asarray(detail["toward_mm"])-point
                normal=d/np.linalg.norm(d)
                if abs(normal[longitudinal_axis])<1.-1e-10:
                    continue
                direction=math.copysign(1.,normal[longitudinal_axis])
                eave.append(direction)
                key=face["end"]+"_mm"
                old=fit["cuts"][mid][key]
                if not old<longitudinal_cut_mm<np.linalg.norm(d):
                    fail("new port must extend the actual old cut without consuming member")
                corners=np.asarray(face["corners_mm"],dtype=float)
                if not np.allclose((corners-point)@normal,old,rtol=0.,atol=EPS):
                    fail("old receiving face differs from cut datum")
                shift=(longitudinal_cut_mm-old)*normal
                fit["cuts"][mid][key]=float(longitudinal_cut_mm)
                face["corners_mm"]=(corners+shift).tolist()
                group=detail["fillet_weld_group"]
                for line in group["segments_mm"]:
                    pts=np.asarray(line["points_mm"])
                    if not np.allclose((pts-point)@normal,old,rtol=0.,atol=EPS):
                        fail("weld trajectory not on old physical cut")
                    line["points_mm"]=(pts+shift).tolist()
                    deposit=[r for r in joint["components"] if
                             r["id"]==f'{nid}:{mid}:{line["id"]}:nominal-deposit']
                    if len(deposit)!=1:
                        fail("one actual nominal weld deposit required for every shifted weld")
                    deposit[0]["centroid_mm"]=(np.asarray(deposit[0]["centroid_mm"])+shift).tolist()
                detail["detail_ref"]="Longitudinal solid bridge refit; physical receiver strength unverified"
            if sorted(eave)!=[-1.,1.]:
                fail("two opposed actual longitudinal eave ports required")
            geom=solid_pocket_geometry(seat["receiving_faces"],joint["point_mm"],
                                       seat["recess_width_mm"]/2,seat["recess_depth_mm"]/2)
            geom.update(node_id=nid,column_id=cid,old_volume_mm3=hub["volume_mm3"],
                        longitudinal_cut_mm=longitudinal_cut_mm,longitudinal_axis=longitudinal_axis)
            if geom["net_hub_volume_mm3"]<=hub["volume_mm3"]:
                fail("solid bridge must replace the lighter shell")
            hub.update(volume_mm3=geom["net_hub_volume_mm3"],centroid_mm=geom["net_hub_centroid_mm"],
                       material_basis_ref="Solid recessed convex longitudinal bridge; nominal steel, strength unverified")
            joint["assembly_ref"]="Solid longitudinal bridge with actual square clear pocket; unqualified"
            seat["assembly_ref"]=joint["assembly_ref"]
            results.append(geom)
    g["solid_bearing_hubs_by_roof"] = {
        rid: {"schema": "scaffold.roof_solid_bearing_hubs/1",
              "by_column": {cid: {"longitudinal_axis": longitudinal_axis,
                                  "longitudinal_cut_mm": float(longitudinal_cut_mm)}
                            for cid in seats}}
        for rid, seats in seats_by_roof.items()}
    p["profile_id"] += "--solid-bridge-"+str(int(longitudinal_cut_mm))
    return p,results

def validate_refitted_hubs(plane: dict[str, Any], layout: Any, raw: dict[str, Any]) -> dict[str, Any]:
    """Recompute the declared solid bodies from frozen actual seats and cuts.

    The full convex outer envelope must clear every physical cut body.
    Existing seat validation independently checks the column recess.
    """
    from shapely.geometry import Point, Polygon

    from app.services.calculators.roof_section_fit import _box, member_cut_offsets

    source = raw.get("solid_bearing_hubs")
    if (not isinstance(source, dict) or set(source) != {"schema", "by_column"}
            or source["schema"] not in (SOLID_SCHEMA, RELIEF_SCHEMA)
            or not isinstance(source["by_column"], dict)):
        fail("complete versioned solid hub source required")
    relief = source["schema"] == RELIEF_SCHEMA
    if relief and "all_receiver_hubs" not in raw:
        fail("relief requires complete actual receiver verification")
    fields = {"longitudinal_axis", "longitudinal_cut_mm"}
    if relief:
        fields.add("faceted_corner_relief_mm")
    columns = {b["column_id"]: b for b in plane["properties"]["structure_bearings"]["bearings"]}
    if not columns or source["by_column"].keys() != columns.keys():
        fail("solid hub inventory must cover actual bearings")
    weight = raw.get("joint_self_weight")
    if (not isinstance(weight, dict) or weight.get("schema") != "scaffold.roof_joint_self_weight/2"
            or raw.get("section_fit", {}).get("schema") != "scaffold.roof_member_section_fit/2"):
        fail("actual routed weight and fitted cuts required")
    ledger = {j["node_id"]: j for j in weight["joints"]}
    cuts = raw["section_fit"]["cuts"]
    members = {m.id: m for m in layout.members}
    geometry: list[dict[str, Any]] = []
    solved = plane["properties"]["solved_geometry"]
    cover = Polygon([p[:2] for p in solved["boundary_mm"]])
    roof_faces = [(Polygon([p[:2] for p in r["vertices_mm"]]), np.asarray(r["normal"]),
                   np.asarray(r["vertices_mm"][0])) for r in solved["faces"]]
    for cid, row in sorted(source["by_column"].items()):
        if (not isinstance(row, dict) or set(row) != fields
                or type(row["longitudinal_axis"]) is not int or row["longitudinal_axis"] not in (0,1)
                or type(row["longitudinal_cut_mm"]) not in (float,int)
                or not 150. <= row["longitudinal_cut_mm"] <= 300.):
            fail("bounded actual longitudinal port cut required")
        seat = columns[cid].get("assembly_seat")
        if not isinstance(seat, dict) or seat.get("schema") not in (
                "scaffold.roof_fitted_assembly_seat/3","scaffold.roof_fitted_assembly_seat/4"):
            fail("actual embedded seat required")
        if seat["schema"].endswith("/4") and (relief or "all_receiver_hubs" not in raw):
            fail("raised solid body requires complete receiver replay")
        nid = seat["plate_id"].split(":")[0]
        joint = ledger.get(nid)
        if joint is None:
            fail("actual hub mass ledger missing")
        origin = np.asarray(joint["point_mm"])
        b = columns[cid]
        anchor = members[b["member_id"]]
        endpoint = anchor.start_mm if b["member_station"] == 0. else anchor.end_mm
        if not np.allclose(origin, endpoint, rtol=0., atol=EPS):
            fail("solid hub point differs from actual bearing")
        relief_mm = row["faceted_corner_relief_mm"] if relief else 0.
        if relief and (type(relief_mm) not in (int, float) or not 5. <= relief_mm <= 18.):
            fail("bounded positive faceted relief required")
        recess = pocket_planes(seat["recess_width_mm"]/2, seat["recess_depth_mm"]/2, relief_mm)
        signs = []
        for face in seat["receiving_faces"]:
            mid = face["member_id"]
            member = members[mid]
            a,z = np.asarray(member.start_mm), np.asarray(member.end_mm)
            direction = z-a if face["end"] == "start" else a-z
            direction /= np.linalg.norm(direction)
            if relief:
                patch = np.asarray(face["corners_mm"])-origin
                prism = np.vstack((patch, patch-seat["receiving_plate_thickness_mm"]*direction))
                # A single vertical facet must separate the ENTIRE receiving
                # prism with the original declared land. Conservative even
                # when portions of the prism are above the pocket ceiling.
                clearance = np.min(prism@recess[:-1,:3].T+recess[:-1,3], axis=0)
                if float(np.max(clearance)) < seat["minimum_recess_land_mm"]-EPS:
                    fail("faceted relief consumes actual receiving prism or land")
            ax = row["longitudinal_axis"]
            if abs(direction[ax]) > 1.-1e-10:
                signs.append(math.copysign(1., direction[ax]))
                if cuts[mid][face["end"]+"_mm"] != row["longitudinal_cut_mm"]:
                    fail("declared solid hub cut differs from actual physical end")
        if sorted(signs) != [-1.,1.]:
            fail("two opposed actual longitudinal receiving faces required")
        geom = solid_pocket_geometry(seat["receiving_faces"],joint["point_mm"],
                                     seat["recess_width_mm"]/2,seat["recess_depth_mm"]/2,
                                     relief_mm=relief_mm)
        hub = [r for r in joint["components"] if r["id"] == nid+":net-miter-hub"]
        if (len(hub)!=1 or not math.isclose(hub[0]["volume_mm3"],geom["net_hub_volume_mm3"],rel_tol=1e-9)
                or not np.allclose(hub[0]["centroid_mm"],geom["net_hub_centroid_mm"],rtol=0.,atol=EPS)):
            fail("solid hub mass or centroid differs from actual solid")
        verts = np.asarray(geom["outer_vertices_mm"])
        for v in verts:
            xy = Point(float(v[0]),float(v[1]))
            if not cover.buffer(EPS).covers(xy):
                fail("solid hub extends outside actual roof")
            heights = [datum[2]-(normal[0]*(v[0]-datum[0])+normal[1]*(v[1]-datum[1]))/normal[2]
                       for poly,normal,datum in roof_faces if poly.buffer(EPS).covers(xy)]
            if not heights or v[2] > min(heights)+EPS:
                fail("solid hub extends above actual roof surface")
        eq = np.asarray(geom["outer_planes_local"])
        for mid,member in members.items():
            body = _box(member,*member_cut_offsets(member,cuts[mid]))
            center = body.center-origin
            if np.any(verts.max(axis=0) <= body.center-body.aabb_radius+EPS) or np.any(
                    verts.min(axis=0) >= body.center+body.aabb_radius-EPS):
                continue
            if np.any(eq[:,:3]@center+eq[:,3] >=
                      body.half@abs(body.axes@eq[:,:3].T)-EPS):
                continue
            normals = np.vstack((body.axes,-body.axes))
            limits = normals@center+np.tile(body.half,2)
            volume,_ = clipped_volume_moment(np.vstack((eq,np.column_stack((normals,-limits)))))
            if volume > 1e-3:
                fail("solid hub outer envelope intersects actual cut member "+mid)
        geom.update(node_id=nid,column_id=cid)
        for other in geometry:
            v2=np.asarray(other["outer_vertices_mm"])
            if np.any(verts.max(axis=0)<=v2.min(axis=0)+EPS) or np.any(v2.max(axis=0)<=verts.min(axis=0)+EPS):
                continue
            eq2=np.asarray(other["outer_planes_local"])
            shift=origin-np.asarray(other["point_mm"])
            eq2[:,3]+=eq2[:,:3]@shift
            volume,_=clipped_volume_moment(np.vstack((eq,eq2)))
            if volume>1e-3:
                fail("solid bearing hubs intersect")
        geometry.append(geom)
    return {"schema":source["schema"],"scope":"actual_solid_geometry_and_mass_not_strength_or_stiffness",
            "hubs":geometry,"capacity_approval":False}

def refit_corner_relief(profile: dict[str, Any], relief_mm: float) -> dict[str, Any]:
    """Rebuild real hub void and mass, preserving every load, cut and support.

    The returned candidate must go through the normal fitted-frame solver
    and resistance/qualification checks. No trial results are inherited.
    """
    if type(relief_mm) not in (int, float) or not 5. <= relief_mm <= 18.:
        fail("bounded positive faceted relief required")
    p = deepcopy(profile)
    g = p["gravity_analysis"]
    if ({"joint_assessments_by_roof", "contact_envelopes_by_column",
         "vertical_contact_ratings_by_column", "bending_end_releases_by_roof"} & g.keys()
            or not g.get("all_receiver_hubs_by_roof")
            or p.get("bearing_geometry") != "fitted_assembly_plate_overlap"):
        fail("actual complete receiver source and no inherited fixed rating or release required")
    sources = g["solid_bearing_hubs_by_roof"]
    seats = g["assembly_seats_by_roof"]
    ledgers = g["joint_self_weight_by_roof"]
    if not sources or not sources.keys() == seats.keys() == ledgers.keys() == g["all_receiver_hubs_by_roof"].keys():
        fail("complete matched solid bearing inventory required")
    details = {(tuple(d["point_mm"]),d["member_id"]): d for d in g["connection_end_details"]}
    if len(details) != len(g["connection_end_details"]):
        fail("distinct actual weld ends required")
    for rid, source in sources.items():
        cuts = g["section_fit_by_roof"][rid]["cuts"]
        old_cuts = deepcopy(cuts)
        pressure = g["normal_pressure_transfer_by_roof"][rid]
        if pressure["schema"] != "scaffold.roof_normal_pressure_transfer/4":
            fail("complete physical attachment source required for relief refit")
        if source["schema"] != SOLID_SCHEMA or source["by_column"].keys() != seats[rid].keys():
            fail("original rectangular recess source required")
        joint_by_node = {j["node_id"]: j for j in ledgers[rid]["joints"]}
        for cid, row in source["by_column"].items():
            seat = seats[rid][cid]
            node = seat["plate_id"].split(":")[0]
            joint = joint_by_node[node]
            hub, = [c for c in joint["components"] if c["id"] == node+":net-miter-hub"]
            args = (seat["receiving_faces"], joint["point_mm"],
                    seat["recess_width_mm"]/2, seat["recess_depth_mm"]/2)
            old = solid_pocket_geometry(*args)
            if (not math.isclose(hub["volume_mm3"],old["net_hub_volume_mm3"],rel_tol=1e-9)
                    or not np.allclose(hub["centroid_mm"],old["net_hub_centroid_mm"],rtol=0.,atol=EPS)):
                fail("seed mass differs from actual original solid")
            origin = np.asarray(joint["point_mm"])
            faces = seat["receiving_faces"]
            receiver = g["all_receiver_hubs_by_roof"][rid]["by_node"][node]
            if receiver["receiving_faces"] != faces:
                fail("original receiver differs from actual seat")
            components = {c["id"]: c for c in joint["components"]}
            cut_axis = row["longitudinal_axis"]
            eave_cuts = []
            for face in faces:
                mid, end = face["member_id"], face["end"]
                detail = details[(tuple(origin),mid)]
                delta = np.asarray(detail["toward_mm"])-origin
                length = np.linalg.norm(delta)
                normal = delta/length
                i = int(np.argmax(abs(normal[:2])))
                if abs(normal[i]) < EPS or abs(normal[1-i]) > EPS:
                    fail("relief refit requires actual orthogonal projected port")
                sign = math.copysign(1.,normal[i])
                patch = np.asarray(face["corners_mm"])
                thickness = seat["receiving_plate_thickness_mm"]
                land = seat["minimum_recess_land_mm"]
                prism = np.vstack((patch,patch-thickness*normal))-origin
                available = float(np.min(prism[:,i]*sign))
                half = args[2+i]
                # Retain at least 1 mm extra nominal machining margin beyond
                # the declared land. No fabrication-tolerance qualification.
                shift_mm = max(0.,(half+relief_mm+land+1.-available)/abs(normal[i]))
                key = end+"_mm"
                cut = cuts[mid][key]
                if not np.allclose((patch-origin)@normal,cut,rtol=0.,atol=EPS):
                    fail("old physical receiving face differs from actual cut")
                if shift_mm > 50. or sum(cuts[mid].values())+shift_mm >= length-EPS:
                    fail("relief refit consumes available physical member span")
                if shift_mm:
                    shift = normal*shift_mm
                    cuts[mid][key] = cut+shift_mm
                    face["corners_mm"] = (patch+shift).tolist()
                    for segment in detail["fillet_weld_group"]["segments_mm"]:
                        pts = np.asarray(segment["points_mm"])
                        if not np.allclose((pts-origin)@normal,cut,rtol=0.,atol=EPS):
                            fail("old weld differs from actual fitted cut")
                        segment["points_mm"] = (pts+shift).tolist()
                        identity = f'{node}:{mid}:{segment["id"]}:nominal-deposit'
                        comp = components.get(identity)
                        if comp is None:
                            fail("missing actual relocated weld deposit")
                        comp["centroid_mm"] = (np.asarray(comp["centroid_mm"])+shift).tolist()
                    detail["detail_ref"] = "Faceted relief shifted actual receiving face; nominal weld unqualified"
                if i == cut_axis:
                    eave_cuts.append(cuts[mid][key])
            if (len(eave_cuts) != 2 or not math.isclose(eave_cuts[0],eave_cuts[1],rel_tol=0.,abs_tol=EPS)
                    or not 150. <= eave_cuts[0] <= 300.):
                fail("opposed matched longitudinal cuts required after relief refit")
            row["longitudinal_cut_mm"] = eave_cuts[0]
            receiver["receiving_faces"] = deepcopy(faces)
            new = solid_pocket_geometry(faces,joint["point_mm"],args[2],args[3],relief_mm=relief_mm)
            # Compare relief removal against the same expanded outer body,
            # not the prior smaller body. New weight may legitimately rise.
            square = solid_pocket_geometry(faces,joint["point_mm"],args[2],args[3])
            if new["net_hub_volume_mm3"] >= square["net_hub_volume_mm3"]:
                fail("faceted cut must actually remove material")
            row["faceted_corner_relief_mm"] = float(relief_mm)
            hub.update(volume_mm3=new["net_hub_volume_mm3"],centroid_mm=new["net_hub_centroid_mm"],
                       material_basis_ref="Nominal solid bridge with sixteen planar recess facets; strength unqualified")
            joint["assembly_ref"] = "Faceted clear-pocket solid bridge; unqualified"
            seat["assembly_ref"] = joint["assembly_ref"]
        # A moved cut must not strand the load attachment on a removed
        # interval. Keep its fractional position on the physical cut body.
        lengths: dict[str, float] = {}
        for detail in g["connection_end_details"]:
            mid = detail["member_id"]
            span = math.dist(detail["point_mm"],detail["toward_mm"])
            if mid in lengths and not math.isclose(lengths[mid],span,rel_tol=0.,abs_tol=EPS):
                fail("inconsistent actual member span")
            lengths[mid] = span
        for mid, stations in pressure["stations_mm_by_member"].items():
            if cuts[mid] == old_cuts[mid]:
                continue
            old_body = lengths[mid]-sum(old_cuts[mid].values())
            new_body = lengths[mid]-sum(cuts[mid].values())
            if min(old_body,new_body) <= EPS:
                fail("relief refit consumes actual attachment body")
            f = [(x-old_cuts[mid]["start_mm"])/old_body for x in stations]
            if not all(0. < x < 1. for x in f):
                fail("old attachment outside actual cut body")
            pressure["stations_mm_by_member"][mid] = [cuts[mid]["start_mm"]+x*new_body for x in f]
        source["schema"] = RELIEF_SCHEMA
    p["profile_id"] += "--relief-"+str(float(relief_mm))
    return p

def narrow_raised_solid_heads(profile, cut_mm, *, weaker_part_fu_mpa):
    """Resize actual raised solid heads without copying a previous rating.

    Move the two opposed longitudinal ports, member cuts, weld trajectories,
    deposit centroids and body mass together. Retain attachment locations
    by their fractional stations on the new clear member length. The
    canonical frame and local receiver validator must run after this step.
    The caller must regenerate changed local K/g rows before solving.
    """
    if (type(cut_mm) not in (int,float) or not math.isfinite(cut_mm)
            or not 150. <= cut_mm <= 200.
            or type(weaker_part_fu_mpa) not in (int,float)
            or not 0. < weaker_part_fu_mpa <= 470.):
        fail("bounded narrowed head and weaker material required")
    p=deepcopy(profile)
    g=p["gravity_analysis"]
    g.pop("multiport_joint_stiffness_by_roof",None)
    catalog=g.pop("multiport_qualification_catalog",None)
    if catalog not in (None,[]) or any(k in g for k in (
            "joint_assessments_by_roof","joint_rating_catalog","joint_qualification_catalog",
            "contact_qualification_catalog","contact_envelopes_by_column","vertical_contact_ratings_by_column")):
        fail("unrated raised solid head source required")
    seats_by_roof=g["assembly_seats_by_roof"]
    if (not seats_by_roof or set(seats_by_roof)!=set(g["solid_bearing_hubs_by_roof"])
            or set(seats_by_roof)!=set(g["all_receiver_hubs_by_roof"])):
        fail("complete actual head inventory required")
    details={(tuple(d["point_mm"]),d["member_id"]):d for d in g["connection_end_details"]}
    if len(details)!=len(g["connection_end_details"]):
        fail("distinct end details required")
    for rid,seats in sorted(seats_by_roof.items()):
        cuts=g["section_fit_by_roof"][rid]["cuts"]
        old_cuts=deepcopy(cuts)
        ledgers={j["node_id"]:j for j in g["joint_self_weight_by_roof"][rid]["joints"]}
        solid=g["solid_bearing_hubs_by_roof"][rid]
        if solid["schema"]!=SOLID_SCHEMA or set(solid["by_column"])!=set(seats):
            fail("unrelieved raised head inventory required")
        for cid,seat in sorted(seats.items()):
            if seat["schema"]!="scaffold.roof_fitted_assembly_seat/4":
                fail("actual raised bearing required")
            nid=seat["plate_id"].split(":")[0]
            joint=ledgers[nid]
            origin=np.asarray(joint["point_mm"],dtype=float)
            row=solid["by_column"][cid]
            axis=row["longitudinal_axis"]
            old_cut=row["longitudinal_cut_mm"]
            if axis not in (0,1) or not cut_mm < old_cut:
                fail("actual narrowed head must reduce its old longitudinal cut")
            comps={c["id"]:c for c in joint["components"]}
            eave=[]
            for face in seat["receiving_faces"]:
                mid,end=face["member_id"],face["end"]
                detail=details[(tuple(origin),mid)]
                delta=np.asarray(detail["toward_mm"])-origin
                length=np.linalg.norm(delta)
                if length<=0.:
                    fail("nonpositive member length")
                normal=delta/length
                group=detail["fillet_weld_group"]
                group["weaker_part_fu_mpa"]=min(group["weaker_part_fu_mpa"],weaker_part_fu_mpa)
                if abs(normal[axis])<1.-1e-10:
                    continue
                eave.append(math.copysign(1.,normal[axis]))
                k=end+"_mm"
                old=cuts[mid][k]
                if old!=old_cut:
                    fail("old longitudinal port differs from cut")
                patch=np.asarray(face["corners_mm"])
                if not np.allclose((patch-origin)@normal,old,rtol=0.,atol=EPS):
                    fail("old receiving face differs from cut datum")
                shift=(cut_mm-old)*normal
                face["corners_mm"]=(patch+shift).tolist()
                cuts[mid][k]=float(cut_mm)
                for line in group["segments_mm"]:
                    pts=np.asarray(line["points_mm"])
                    if not np.allclose((pts-origin)@normal,old,rtol=0.,atol=EPS):
                        fail("old weld trajectory differs from cut datum")
                    line["points_mm"]=(pts+shift).tolist()
                    comp=comps[f'{nid}:{mid}:{line["id"]}:nominal-deposit']
                    comp["centroid_mm"]=(np.asarray(comp["centroid_mm"])+shift).tolist()
                detail["detail_ref"]="Narrowed solid stock head, new physical solution required"
            if sorted(eave)!=[-1.,1.]:
                fail("two opposed actual longitudinal ports required")
            row["longitudinal_cut_mm"]=float(cut_mm)
            receiver=g["all_receiver_hubs_by_roof"][rid]["by_node"][nid]
            receiver["receiving_faces"]=deepcopy(seat["receiving_faces"])
            geom=solid_pocket_geometry(seat["receiving_faces"],joint["point_mm"],
                                      seat["recess_width_mm"]/2,seat["recess_depth_mm"]/2)
            comp=comps[nid+":net-miter-hub"]
            if not 0.<geom["net_hub_volume_mm3"]<comp["volume_mm3"]:
                fail("narrowed solid head must reduce net body volume")
            comp.update(volume_mm3=geom["net_hub_volume_mm3"],centroid_mm=geom["net_hub_centroid_mm"])
            weld=g["bearing_links_by_roof"][rid][cid]["strength_basis"]["welds"]["upper"]
            weld["weaker_part_fu_mpa"]=min(weld["weaker_part_fu_mpa"],weaker_part_fu_mpa)
        lengths={d["member_id"]:math.dist(d["point_mm"],d["toward_mm"]) for d in g["connection_end_details"]}
        pressure=g["normal_pressure_transfer_by_roof"][rid]
        for mid,stations in pressure["stations_mm_by_member"].items():
            if cuts[mid]==old_cuts[mid]:
                continue
            old_body=lengths[mid]-sum(old_cuts[mid].values())
            new_body=lengths[mid]-sum(cuts[mid].values())
            if min(old_body,new_body)<=0.:
                fail("positive old and new cut body required")
            f=[(x-old_cuts[mid]["start_mm"])/old_body for x in stations]
            if any(not 0.<x<1. for x in f):
                fail("actual clear-body load stations required")
            pressure["stations_mm_by_member"][mid]=[cuts[mid]["start_mm"]+x*new_body for x in f]
    p["profile_id"]+=f"--STOCK-W{2*cut_mm:g}"
    return p
