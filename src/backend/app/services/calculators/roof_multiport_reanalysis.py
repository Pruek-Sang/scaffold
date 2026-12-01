"""Physical cut-body beam + externally condensed elastic hub replay.

Reuse existing PyNite and unilateral plate/column stack coupling. Matrix
algebra/geometry checks reject stale or incompatible data, but do not prove
the supplied material, constitutive model, mesh or fabrication. This
explicit diagnostic cannot substitute for an issued resistance rating.
"""
from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from itertools import pairwise
from typing import Any, NoReturn

import numpy as np
from scipy.linalg import null_space
from scipy.sparse import coo_matrix

from app.services.calculators.roof_normal_pressure_transfer import INSET_SCHEMAS

SCHEMA = "scaffold.roof_physical_multiport_replay/1"
L0 = 100.
TRANSFORM = np.array([.001,.001,.001,.01,.01,.01])
ACTIONS = ("FX","FY","FZ","MX","MY","MZ")
DOFS = ("DX","DY","DZ","RX","RY","RZ")


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_MULTIPORT_REPLAY: "+message)


def digest(x: Any) -> str:
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def physical_source_digest(raw: dict[str,Any]) -> str:
    # The profile fingerprint is incorporated in the two outer hashes.
    # Both are independently checked by the original frame validator.
    # Omitting those two self-referential IDs does not omit physical
    # receiver/cut/member/seat/stack/pressure/load or material sources.
    return digest({k:v for k,v in raw.items() if k not in (
        "multiport_joint_stiffness","structure_layout_sha256","bearing_source_sha256",
        "multiport_qualification_catalog","level2_assembly_evidence")})


def rebind_lower_stack_resize(previous: dict[str, Any], candidate: dict[str, Any],
                              declaration: dict[str, Any]) -> dict[str, Any]:
    """Reuse the exact same *local* elastic matrices after lower-column resizing.

    Only the dimensions of already-existing lower square columns may change.
    Both frames must be freshly built from their respective compositions and
    independently validated before use. This does not approve the new global
    actions or any resistance rating; the caller must replay the entire frame.
    """
    if (not isinstance(declaration, dict) or declaration.get("schema") != SCHEMA
            or declaration.get("physical_source_sha256") != physical_source_digest(previous)
            or "multiport_joint_stiffness" in candidate
            or any("joint_assessment" in raw for raw in (previous, candidate))):
        fail("exact prior unrated matrix binding required for lower stack resize")
    old, new = deepcopy(previous), deepcopy(candidate)
    chains = []
    for raw in (old, new):
        for key in ("structure_layout_sha256", "bearing_source_sha256", "multiport_joint_stiffness"):
            raw.pop(key, None)
        coupling = raw.get("coupled_plate_contacts")
        if not isinstance(coupling, dict) or coupling.get("schema") != "scaffold.roof_coupled_plate_contacts/3":
            fail("actual coupled column stack required")
        stack = coupling.pop("column_stacks", None)
        if not isinstance(stack, dict) or not stack:
            fail("complete actual stack inventory required")
        chains.append(stack)
    if old != new:
        fail("local matrix or roof load basis changed; rebuild port matrices")
    before, after = chains
    if set(before) != set(after):
        fail("support inventory changed")
    changed = False
    for bid in sorted(before):
        a, b = before[bid], after[bid]
        if not isinstance(a, list) or not isinstance(b, list) or len(a) != len(b) or len(a) < 2:
            fail("existing aligned stack required")
        if a[0] != b[0]:
            fail("upper column or head changed; rebuild physical source")
        for lo, hi in zip(a[1:], b[1:], strict=True):
            fields = {"width_mm", "depth_mm"}
            if (not isinstance(lo, dict) or not isinstance(hi, dict)
                    or not fields <= lo.keys() or not fields <= hi.keys()
                    or {k: v for k, v in lo.items() if k not in fields}
                    != {k: v for k, v in hi.items() if k not in fields}):
                fail("lower column identity, position or length changed")
            for row in (lo, hi):
                width, depth = row["width_mm"], row["depth_mm"]
                if (type(width) not in (int, float) or type(depth) not in (int, float)
                        or not math.isfinite(width) or not math.isfinite(depth)
                        or not 100. <= width == depth <= 1200.):
                    fail("bounded existing square column required")
            if hi["width_mm"] < lo["width_mm"]:
                fail("lower stack resize must not reduce existing section")
            changed |= hi["width_mm"] != lo["width_mm"]
    if not changed:
        fail("lower stack resize did not change actual dimensions")
    return {**deepcopy(declaration), "physical_source_sha256": physical_source_digest(candidate)}


def bind_resized_shell_matrices(previous: dict[str, Any], candidate: dict[str, Any],
                                declaration: dict[str, Any], replacement: dict[str, Any]) -> dict[str, Any]:
    """Bind new local elastic data only for changed nonbearing shells.

    Compare the whole freshly generated sources and the exact permitted
    shell/body mass delta. Require independent, current matrix rows for
    every changed body. Do not reuse previous *global* forces or capacities.
    Source validation here is not independent matrix/mesh qualification.
    """
    if (declaration.get("schema") != SCHEMA
            or declaration.get("physical_source_sha256") != physical_source_digest(previous)
            or "multiport_joint_stiffness" in candidate
            or set(replacement) != {"schema", "physical_source_sha256", "rows"}
            or replacement["schema"] != "scaffold.roof_shell_matrix_replacement/1"
            or replacement["physical_source_sha256"] != physical_source_digest(candidate)
            or any("joint_assessment" in v for v in (previous, candidate))):
        fail("exact previous and resized shell source binding required")
    old, new = deepcopy(previous), deepcopy(candidate)
    for raw in (old, new):
        for key in ("multiport_joint_stiffness", "structure_layout_sha256", "bearing_source_sha256",
                    "multiport_qualification_catalog"):
            raw.pop(key, None)
    a, b = old["all_receiver_hubs"]["by_node"], new["all_receiver_hubs"]["by_node"]
    if set(a) != set(b):
        fail("actual shell inventory changed")
    changed = set()
    for nid in a:
        first, second = a[nid], b[nid]
        if first == second:
            continue
        t0, t1 = first["wall_thickness_mm"], second["wall_thickness_mm"]
        if (not 6. <= t0 < t1 <= 30.
                or {k:v for k,v in first.items() if k!="wall_thickness_mm"}
                != {k:v for k,v in second.items() if k!="wall_thickness_mm"}):
            fail("only internal thickness may change at a nonbearing shell")
        changed.add(nid)
        second["wall_thickness_mm"] = t0
    old_rows = {r["node_id"]:r for r in declaration["rows"]}
    rows = replacement["rows"]
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        fail("replacement matrix inventory required")
    new_rows = {r.get("node_id"):r for r in rows}
    if (not changed or set(new_rows) != changed or len(rows) != len(new_rows)
            or set(old_rows) != set(a) or len(old_rows) != len(declaration["rows"])
            or any(any(n.endswith(":SHAFT") for n in old_rows[nid]["port_names"]) for nid in changed)):
        fail("fresh local matrix required exactly for every resized nonbearing shell")
    old_mass = {r["node_id"]:r for r in old["joint_self_weight"]["joints"]}
    new_mass = {r["node_id"]:r for r in new["joint_self_weight"]["joints"]}
    from app.services.calculators.roof_receiver_geometry import shell_geometry

    for nid in changed:
        r0, r1 = old_rows[nid], new_rows[nid]
        if (r0["port_names"] != r1.get("port_names") or r0["points_mm"] != r1.get("points_mm")
                or r0["K_n_mm"] == r1.get("K_n_mm") or r0["gravity_n"] == r1.get("gravity_n")):
            fail("resized shell must have new stiffness and gravity at identical actual ports")
        c0, = (c for c in old_mass[nid]["components"] if c["id"]==nid+":net-miter-hub")
        c1, = (c for c in new_mass[nid]["components"] if c["id"]==nid+":net-miter-hub")
        physical = candidate["all_receiver_hubs"]["by_node"][nid]
        origin = np.asarray(physical["point_mm"])
        verts = np.vstack([np.asarray(f["corners_mm"])-origin for f in physical["receiving_faces"]])
        volume, center, _ = shell_geometry(verts, physical["wall_thickness_mm"])
        if (not math.isclose(c1["volume_mm3"], volume, rel_tol=1e-9)
                or not np.allclose(c1["centroid_mm"], origin+center, atol=1e-6, rtol=0.)
                or c1["volume_mm3"]<=c0["volume_mm3"]):
            fail("resized shell mass or centroid differs from actual body")
        validate_port(r1, dict(zip(r0["port_names"],r0["points_mm"],strict=True)), origin,
                      c1["volume_mm3"]*c1["density_kn_m3"]/1e6,c1["centroid_mm"])
        c1["volume_mm3"], c1["centroid_mm"] = c0["volume_mm3"], c0["centroid_mm"]
    if old != new:
        fail("other geometry, load, material or weight changed; rebuild source")
    return {**deepcopy(declaration),
            "physical_source_sha256": physical_source_digest(candidate),
            "rows": [deepcopy(new_rows.get(r["node_id"],r)) for r in declaration["rows"]]}


def prepare_serviceability_diagnostics(snapshot: dict[str, Any],
                                       profile: dict[str, Any]) -> dict[str, Any]:
    """Opt in on a new diagnostic candidate without remeshing unchanged steel.

    Only the output request is added. Verify both rebuilt physical sources
    exactly, then rebind the unchanged unqualified local matrices. Never
    reuse old global forces or ratings or mutate a frozen profile.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing

    seed = deepcopy(profile)
    g = seed["gravity_analysis"]
    matrices = g.pop("multiport_joint_stiffness_by_roof", None)
    qualification_catalog = g.pop("multiport_qualification_catalog", None)
    if (not isinstance(matrices, dict) or not matrices or "relative_deflection_diagnostics" in g
            or any(k in g for k in ("joint_assessments_by_roof", "joint_rating_catalog",
                                   "joint_qualification_catalog", "contact_qualification_catalog",
                                   "contact_envelopes_by_column", "vertical_contact_ratings_by_column"))):
        fail("new unrated physical diagnostic candidate required")
    old = propose_roof_framing(snapshot, seed)
    candidate = deepcopy(seed)
    diagnostic = {"schema": "scaffold.roof_relative_deflection_diagnostics/1",
                  "basis_ref": "Lapin MemberCaseDeflections chord reference; actual polynomial extrema; no project limit approval"}
    candidate["gravity_analysis"]["relative_deflection_diagnostics"] = diagnostic
    new = propose_roof_framing(snapshot, candidate)
    def frames(proposal: dict[str, Any]) -> dict[str, Any]:
        return {roof["id"]: roof["properties"]["frame_analysis"]
                for roof in proposal["ancillary_geometry"]["roof_planes"]}
    before, after = frames(old), frames(new)
    if set(before) != set(after) or set(before) != set(matrices):
        fail("complete unchanged physical diagnostic roof inventory required")
    result = {}
    for rid in sorted(before):
        a, b = before[rid], after[rid]
        if matrices[rid].get("physical_source_sha256") != physical_source_digest(a):
            fail("stale original matrix binding")
        if b.get("relative_deflection_diagnostics") != diagnostic:
            fail("missing exact diagnostic request")
        unchanged = {k: v for k, v in b.items() if k != "relative_deflection_diagnostics"}
        if physical_source_digest(a) != physical_source_digest(unchanged):
            fail("diagnostic opt-in changed physical source")
        result[rid] = {**deepcopy(matrices[rid]), "physical_source_sha256": physical_source_digest(b)}
    candidate["gravity_analysis"]["multiport_joint_stiffness_by_roof"] = result
    if qualification_catalog is not None:
        candidate["gravity_analysis"]["multiport_qualification_catalog"] = qualification_catalog
    return candidate


def outboard_port_demands(positions: dict[str, Any], translations: dict[str, Any],
                          roots: dict[str, str]) -> dict[str, Any]:
    """Actual physical port demands outside axis-aligned bearing extents.

    Report signed vertical motion relative to each actual extremal bearing
    port, not a fictitious fixed cantilever root. These extents are NOT a
    verified structural cantilever length, roof-cover edge, or SLS limit.
    """
    if (not positions or set(positions) != set(translations)
            or not roots or len(set(roots.values())) != len(roots)
            or not set(roots.values()) <= set(positions)):
        fail("complete physical ports and bearing roots required")
    points = {n: array(v, (3,)) for n, v in positions.items()}
    motion = {n: array(v, (3,)) for n, v in translations.items()}
    result = {}
    for i, axis in enumerate(("x", "y")):
        for side in (-1., 1.):
            label = axis+("_min" if side < 0 else "_max")
            edge = max(side*points[n][i] for n in roots.values())
            root_names = sorted(n for n in roots.values()
                                if abs(side*points[n][i]-edge) <= 1e-6)
            outside = sorted(n for n in points if side*points[n][i] > edge+1e-6)
            if not outside:
                continue
            projection, farthest = max((float(side*points[n][i]-edge), n) for n in outside)
            absolute, absolute_port = max((abs(float(motion[n][2])), n) for n in outside)
            relative, relative_port, root = max(
                (abs(float(motion[n][2]-motion[r][2])), n, r)
                for n in outside for r in root_names)
            result[label] = {"bearing_axis_mm": float(side*edge),
                             "root_ports": root_names, "outboard_port_count": len(outside),
                             "maximum_port_projection_mm": projection, "farthest_port": farthest,
                             "maximum_absolute_vertical_mm": absolute, "absolute_port": absolute_port,
                             "maximum_root_relative_vertical_mm": relative,
                             "relative_port": relative_port, "relative_root_port": root}
    return result


def rigid_ports(points: np.ndarray) -> np.ndarray:
    blocks = []
    for x,y,z in points:
        skew = np.array([[0.,-z,y],[z,0.,-x],[-y,x,0.]])
        blocks.append(np.block([[np.eye(3),-skew/L0],[np.zeros((3,3)),np.eye(3)]]))
    return np.vstack(blocks)


def array(x: Any, shape: tuple[int,...]) -> np.ndarray:
    try:
        a=np.asarray(x,dtype=float)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError("ROOF_MULTIPORT_REPLAY: invalid numeric matrix") from exc
    if a.shape!=shape or not np.isfinite(a).all():
        fail("finite bounded matrix shape required")
    return a


def validate_port(row: dict[str,Any], expected: dict[str,list[float]], origin: Any,
                  weight_n: float, centroid: Any) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    """Validate work-conjugate port identities and all six free rigid modes."""
    fields={"node_id","port_names","points_mm","K_n_mm","gravity_n","mesh_size_mm","minimum_sicn"}
    if not isinstance(row,dict) or set(row)!=fields or not isinstance(row["port_names"],list):
        fail("complete explicit port matrix source required")
    names=row["port_names"]
    n=len(names)
    if not 2<=n<=8 or len(set(names))!=n or set(names)!=set(expected):
        fail("every actual incident end and bearing port must occur exactly once")
    if (type(row["mesh_size_mm"]) not in (int,float) or not 5.<=row["mesh_size_mm"]<=80.
            or type(row["minimum_sicn"]) not in (int,float) or not 1e-5<row["minimum_sicn"]<=1.):
        fail("bounded declared mesh metadata required")
    p=array(row["points_mm"],(n,3))
    if not np.allclose(p,[expected[name] for name in names],rtol=0.,atol=1e-6):
        fail("port position differs from actual fitted receiving face")
    q=rigid_ports(p-np.asarray(origin))
    k=array(row["K_n_mm"],(6*n,6*n))
    g=array(row["gravity_n"],(6*n,))
    scale=float(np.max(abs(k)))
    if not 0.<scale<1e12 or not np.allclose(k,k.T,rtol=1e-8,atol=1e-7):
        fail("reciprocal elastic port stiffness required")
    k=(k+k.T)/2
    if np.max(abs(k@q))>max(2e-6,scale*1e-10):
        fail("port matrix must preserve all six rigid motions")
    z=null_space(q.T)
    eig=np.linalg.eigvalsh(z.T@k@z)
    if eig[0]<=scale*1e-10:
        fail("port deformational stiffness must be positive definite")
    f=np.array([0.,0.,-weight_n])
    expected_wrench=np.r_[f,np.cross(np.asarray(centroid)-origin,f)/L0]
    if not np.allclose(q.T@g,expected_wrench,rtol=1e-8,atol=1e-5):
        fail("condensed gravity differs from actual body mass and centroid")
    return k,g,q


def replay(raw: dict[str,Any], report: dict[str,Any], layout: Any,
           layout_source: dict[str,Any], *, recover_members: Any) -> dict[str,Any]:
    """Reanalyse complete physical cut members with all condensed hub ports."""
    from Pynite import Analysis, FEModel3D

    from app.services.calculators.roof_bearing_link_mechanics import (
        add_circular_link_segments,
        circular_link_resistance_case,
    )
    from app.services.calculators.roof_connection_welds import fillet_weld_group_checks
    from app.services.calculators.roof_contact_qualification import component_shortfalls
    from app.services.calculators.roof_embedded_anchor_contact import (
        assess_anchor_contact,
    )
    from app.services.calculators.roof_embedded_plate_fem import (
        contact_plate_models,
        recouple_frame_contacts,
    )
    from app.services.calculators.roof_support_stack_stiffness import SupportStack, floor_resultant_about_global_origin

    source=raw["multiport_joint_stiffness"]
    if (not isinstance(source,dict) or set(source)!={"schema","basis_ref","physical_source_sha256","rows"}
            or source["schema"]!=SCHEMA or not isinstance(source["basis_ref"],str)
            or not source["basis_ref"].strip() or len(source["basis_ref"])>1000
            or source["physical_source_sha256"]!=physical_source_digest(raw)):
        fail("exact current frame source and explicit port stiffness basis required")
    if ("joint_assessment" in raw or raw.get("bending_end_releases") or raw.get("member_loads")
            or "cut_end_load_transfer" in raw or "all_receiver_hubs" not in report
            or report.get("coupled_plate_contacts",{}).get("schema")!="scaffold.roof_coupled_plate_contacts/3"
            or report.get("roof_normal_pressure_transfer",{}).get("schema") not in INSET_SCHEMAS
            or raw.get("joint_self_weight",{}).get("schema")!="scaffold.roof_joint_self_weight/2"
            or any({"vertical_contact_rating","contact_envelope","contact_stiffness"} & s.keys() for s in raw["supports"])):
        fail("complete unrated raised receiver, physical weight, surface and stack source required")
    joints=report["fitted_joints"]["nodes"]
    bearings=report["bearing_nodes"]
    links=report["bearing_links"]
    if not 1<=len(joints)<=256 or not 1<=len(bearings)<=8 or set(bearings)!=set(links):
        fail("bounded complete actual physical inventory required")
    by_node={r["node_id"]:bid for bid,r in bearings.items()}
    if len(by_node)!=len(bearings):
        fail("one shaft per actual bearing hub required")
    rows=source["rows"]
    if not isinstance(rows,list) or len(rows)!=len(joints) or any(not isinstance(r,dict) for r in rows):
        fail("one matrix per actual joint required")
    matrices={r.get("node_id"):r for r in rows}
    if set(matrices)!=set(joints):
        fail("matrix inventory differs from actual joint inventory")
    joint_mass={r["node_id"]:r for r in raw["joint_self_weight"]["joints"]}
    members={r.id:r for r in layout.members}
    msource={r["member_id"]:r for r in raw["members"]}
    mreport={r["member_id"]:r for r in report["members"]}
    ss={r["bearing_id"]:r["bearing_link"] for r in raw["supports"]}
    cuts=raw["section_fit"]["cuts"]
    combinations=raw["load_combinations"]
    weight_case=raw["joint_self_weight"]["case"]
    if (weight_case!=raw["physical_member_self_weight"]["case"]
            or any(link["case"]!=weight_case for link in links.values())):
        fail("one actual component gravity case required")
    model=FEModel3D()
    verified={}
    port_ends={}
    by_member: dict[str, dict[str, str]] = {}
    components={}

    def add_load(name: str, action: Any, case: str) -> None:
        for axis,v in zip(ACTIONS,action,strict=True):
            if v:
                model.add_node_load(name,axis,float(v),case=case)

    def point_weight(name: str, comp: dict[str,Any]) -> None:
        node=model.nodes[name]
        p=np.array([node.X,node.Y,node.Z])
        f=np.array([0.,0.,-comp["volume_mm3"]*comp["density_kn_m3"]/1e9])
        add_load(name,np.r_[f,np.cross(np.asarray(comp["centroid_mm"])/1000.-p,f)],weight_case)

    for nid,joint in sorted(joints.items()):
        origin=joint["point_mm"]
        expected={}
        for end in joint["ends"]:
            mid=end["member_id"]
            name=nid+":"+mid
            expected[name]=end["face_mm"]
            port_ends[name]=(mid,end["end"],nid)
            by_member.setdefault(mid,{})[end["end"]]=name
        if nid in by_node:
            expected[nid+":SHAFT"]=links[by_node[nid]]["axis_point_mm"]
        cs=joint_mass[nid]["components"]
        hub,=[c for c in cs if c["id"]==nid+":net-miter-hub"]
        k,g,q=validate_port(matrices[nid],expected,origin,
                            hub["volume_mm3"]*hub["density_kn_m3"]/1e6,hub["centroid_mm"])
        names=matrices[nid]["port_names"]
        for name in names:
            model.add_node(name,*(np.asarray(expected[name])/1000.))
        for name,v in zip(names,g.reshape(-1,6),strict=True):
            add_load(name,v/(1e6*TRANSFORM),weight_case)
        verified[nid]=(names,k,g,q)
        components[nid]=[c for c in cs if c["id"]!=hub["id"]]
    if set(by_member)!=set(members) or any(set(r)!={"start","end"} for r in by_member.values()):
        fail("physical port topology differs from actual member layout")
    elements={}
    for i,mid in enumerate(sorted(members)):
        name=f"M{i:04d}"
        src=msource[mid]
        section=mreport[mid]["section"]
        e=src["E_mpa"]*1000.
        nu=src["nu"]
        rho=src["density_kn_m3"]
        model.add_material(name,e,e/(2*(1+nu)),nu,rho)
        model.add_section(name,section["area_m2"],section["iy_m4"],section["iz_m4"],section["j_m4"])
        ends=by_member[mid]
        model.add_member(name,ends["start"],ends["end"],name,name)
        el=model.members[name]
        up=np.asarray(mreport[mid]["section_depth_global"])
        t=el.T()
        el.rotation=math.degrees(math.atan2(float(up@t[2,:3]),float(up@t[1,:3])))
        if not np.allclose(el.T()[1,:3],up,rtol=0.,atol=1e-10):
            fail("physical cut member orientation differs")
        weight=report["physical_member_self_weight"]["members"][mid]
        if not math.isclose(el.L()*1000.,weight["body_length_mm"],rel_tol=0.,abs_tol=1e-6):
            fail("actual cut member span differs")
        model.add_member_dist_load(name,"FZ",-rho*section["area_m2"],-rho*section["area_m2"],case=weight_case)
        elements[mid]=el
    for a in report["roof_normal_pressure_transfer"]["attachments"]:
        mid=a["member_id"]
        el=elements[mid]
        x=(a["station_mm"]-cuts[mid]["start_mm"])/1000.
        if not 0.<x<el.L():
            fail("actual pressure attachment outside physical body")
        start=np.array([el.i_node.X,el.i_node.Y,el.i_node.Z])
        if not np.allclose((start+x*el.T()[0,:3])*1000.,a["axis_point_mm"],rtol=0.,atol=1e-6):
            fail("physical attachment position differs")
        for case,w in a["cases"].items():
            for axis,v in zip(ACTIONS,(*w["force_kn"],*w["moment_knm"]),strict=True):
                if v:
                    model.add_member_pt_load(el.name,axis,v,x,case=case)
    support_names={}
    link_elements={}
    contacts=[]
    stacks=[]
    coupling=report["coupled_plate_contacts"]
    for i,(bid,link) in enumerate(sorted(links.items())):
        nid=bearings[bid]["node_id"]
        head=f"HEAD{i:04d}"
        support_names[bid]=head
        model.add_node(head,*(np.asarray(link["contact_mm"])/1000.))
        d=ss[bid]
        parts=add_circular_link_segments(model,name=f"LINK{i:04d}",upper=nid+":SHAFT",lower=head,
                upper_mm=tuple(link["axis_point_mm"]),lower_mm=tuple(link["contact_mm"]),
                density_kn_m3=d["density_kn_m3"],nu=d["nu"],flexibility=link["end_flexibility"])
        link_elements[bid]=parts
        rate=link["weight_kn"]/(link["length_mm"]/1000.)
        for el in parts:
            model.add_member_dist_load(el.name,"FZ",-rate,-rate,case=weight_case)
        model.def_support(head,**{"support_"+dof:True for dof in DOFS})
        old=report["bearing_contact_demands"][bid]["anchor_contact_calculation"]
        fit=report["bearing_contact_demands"][bid]["seat_footprint"]["embedded_plate"]["anchor_fit"]
        plate=contact_plate_models(old["basis"],fit,d)[-1]
        contacts.append((head,plate,weight_case))
        stacks.append(SupportStack(raw["coupled_plate_contacts"]["support_stack"],
                                   coupling["column_stacks"][bid],plate,link["contact_mm"]))
    for nid,cs in components.items():
        for c in cs:
            application=c["load_application"]
            if application["kind"]=="bearing_contact":
                name=support_names[application["bearing_id"]]
            elif c["id"].endswith(":proposed-stem-fillet-upper"):
                name=nid+":SHAFT"
            else:
                matches=[p for p in verified[nid][0] if c["id"].startswith(p+":")]
                if len(matches)!=1:
                    fail("component weight lacks its actual receiving port")
                name=matches[0]
            point_weight(name,c)
    for case,factors in sorted(combinations.items()):
        model.add_load_combo(case,dict(sorted(factors.items())))
    Analysis._prepare_model(model)
    if any(len(e.sub_members)!=1 for e in model.members.values()):
        fail("unexpected intermediate analytical nodes in physical cut body")
    nd=6*len(model.nodes)
    extra_rows: list[np.intp] = []
    extra_cols: list[np.intp] = []
    extra_values: list[float] = []
    for names,k,_,_ in verified.values():
        ids=np.concatenate([6*model.nodes[name].ID+np.arange(6) for name in names])
        t=np.tile(TRANSFORM,len(names))
        extra_rows.extend(np.repeat(ids,len(ids)))
        extra_cols.extend(np.tile(ids,len(ids)))
        extra_values.extend((k/1e6/t[:,None]/t[None,:]).ravel())
    extra=coo_matrix((extra_values,(extra_rows,extra_cols)),shape=(nd,nd)).tocsr()
    solved=recouple_frame_contacts(model,contacts,combinations,stacks=stacks,extra_stiffness=extra)
    k=model.Ke(next(iter(combinations)),False,True,True).tocsr()+extra
    all_actions: dict[str, dict[str, list[float]]] = {name: {} for name in port_ends}
    shaft_actions: dict[str, dict[str, dict[str, Any]]] = {bid: {} for bid in links}
    contact_actions: dict[str, dict[str, dict[str, Any]]] = {bid: {} for bid in links}
    joint_actions: dict[str, dict[str, dict[str, Any]]] = {nid: {} for nid in joints}
    cases={}
    qualification_states: dict[str, dict[str, dict[str, Any]]] | None = (
        {bid: {} for bid in links} if "multiport_qualification_catalog" in raw else None
    )
    diagnostics: dict[str, dict[str, Any]] | None = {} if "relative_deflection_diagnostics" in raw else None
    if diagnostics is not None:
        positions = {name: [1000.*model.nodes[name].X, 1000.*model.nodes[name].Y,
                            1000.*model.nodes[name].Z]
                     for names, _, _, _ in verified.values() for name in names}
        root_names = {bid: bearings[bid]["node_id"]+":SHAFT" for bid in links}
    for case in sorted(combinations):
        factor=combinations[case].get(weight_case,0.)
        motions={name:np.array([getattr(node,dof)[case] for dof in DOFS])
                 for name,node in model.nodes.items()}
        disp=np.zeros(nd)
        for name,node in model.nodes.items():
            disp[6*node.ID:6*node.ID+6]=motions[name]
        loads=(model.P(case)-model.FER(case)).ravel()
        residual=k@disp-loads
        free,_,_=Analysis._partition_D(model)
        if np.max(abs(residual[free]))>2e-6:
            fail("physical multiport global free-node equilibrium failed")
        # Separate force and moment equilibrium with the original full load
        # surface and all independently reconstructed component masses.
        whole=np.zeros(6)
        base_reaction=np.zeros(6)
        for name,node in model.nodes.items():
            w=loads[6*node.ID:6*node.ID+6]
            whole+=np.r_[w[:3],w[3:]+np.cross([node.X,node.Y,node.Z],w[:3])]
        old=report["equilibrium"][case]
        if not np.allclose(whole,[*old["applied_force_kn"],*old["applied_moment_knm"]],rtol=1e-8,atol=2e-6):
            fail("physical cut-port load wrench differs from original full surface and weight")
        for bid,name in support_names.items():
            node=model.nodes[name]
            reaction=residual[6*node.ID:6*node.ID+6]
            independently=np.array([getattr(node,"Rxn"+axis)[case] for axis in ACTIONS])
            if not np.allclose(reaction,independently,rtol=1e-8,atol=2e-6):
                fail("physical contact reaction differs from independent beam recovery")
            action=-reaction
            contact=report["bearing_contact_demands"][bid]
            arm=(np.asarray(links[bid]["contact_mm"])-contact["seat_footprint"]["embedded_plate"]["bottom_centroid_mm"])/1000.
            contact_actions[bid][case]={"force_kn":action[:3].tolist(),
                                      "moment_knm":(action[3:]+np.cross(arm,action[:3])).tolist()}
            stack=solved[case]["column_stack_replay"][name]
            if qualification_states is not None:
                qualification_states[bid][case] = {
                    "top_actions_kn_knm": action.tolist(),
                    "contact_motion_m_rad": motions[name].tolist(),
                    "column_stack_replay": stack}
            plate=contacts[list(support_names).index(bid)][1]
            plate_weight=-plate.gravity.sum()/1000.*factor
            expected=action.copy()
            expected[2]-=plate_weight
            if not np.allclose(expected,stack["top_action_kn_knm"],rtol=1e-7,atol=2e-6):
                fail("physical contact and independent column wrench differ")
            total_weight=plate_weight+stack["net_concrete_self_weight_kn"]*factor
            f=np.array([0.,0.,-total_weight])
            whole+=np.r_[f,np.cross(np.asarray(links[bid]["contact_mm"])/1000.,f)]
            if "floor_transfer" in stack:
                whole += floor_resultant_about_global_origin(stack)
            br=np.asarray(stack["base_reaction_kn_knm"])
            base_reaction+=np.r_[br[:3],br[3:]+np.cross(np.asarray(stack["base_point_mm"])/1000.,br[:3])]
            parts=[-next(iter(e.sub_members.values())).F(case).reshape(2,6) for e in link_elements[bid]]
            if any(not np.allclose(a[1]+b[0],0.,atol=1e-7,rtol=0.) for a,b in pairwise(parts)):
                fail("physical shaft internal equilibrium failed")
            shaft_actions[bid][case]=circular_link_resistance_case(
                ss[bid],parts[0][0].tolist(),parts[-1][1].tolist(),
                length_mm=links[bid]["length_mm"],lower_landing=links[bid].get("lower_weld_landing"))
        if not np.allclose(whole+base_reaction,0.,rtol=0.,atol=1e-5):
            fail("whole roof/plate/column base wrench equilibrium failed")
        for mid,el in elements.items():
            end=-next(iter(el.sub_members.values())).F(case).reshape(2,6)
            for idx,endname in enumerate(("start","end")):
                all_actions[by_member[mid][endname]][case]=end[idx].tolist()
        maxmotion=0.
        max_nonrigid=0.
        max_tip=0.
        xmax=max(r["point_mm"][0] for r in joints.values())
        for nid,(names,km,gm,q) in verified.items():
            motion=np.concatenate([motions[name]/TRANSFORM for name in names])
            generalized=np.linalg.pinv(q)@motion
            nonrigid=motion-q@generalized
            max_nonrigid=max(max_nonrigid,float(np.max(abs(nonrigid))))
            maxmotion=max(maxmotion,max(float(np.linalg.norm(motions[name][:3])*1000.) for name in names))
            if joints[nid]["point_mm"][0]==xmax:
                max_tip=max(max_tip,max(abs(float(motions[name][2]*1000.)) for name in names))
            port_force=(km@motion-factor*gm).reshape(-1,6)
            joint_actions[nid][case]={"port_motion_mm_100rad":motion.reshape(-1,6).tolist(),
                                     "elastic_body_port_actions_n_nmm_per_100":port_force.tolist(),
                                     "rigid_reference_motion_mm_100rad":generalized.tolist()}
        cases[case]={"max_port_translation_mm":maxmotion,"max_tip_port_vertical_mm":max_tip,
                     "max_nonrigid_port_motion_mm_or_100rad":max_nonrigid,
                     "whole_equilibrium_residual_kn_knm":(whole+base_reaction).tolist(),
                     "max_free_residual":float(np.max(abs(residual[free]))),
                     "iterations":solved[case]["iterations"]}
        if diagnostics is not None:
            supports = {}
            for bid, name in sorted(support_names.items()):
                column = array(solved[case]["substrate_motion_m_rad"][name], (6,))
                plate_motion = array(solved[case]["relative_plate_motion_m_rad"][name], (6,))
                if not np.allclose(column+plate_motion, motions[name], rtol=1e-7, atol=2e-9):
                    fail("support displacement decomposition differs from actual solver")
                top = motions[root_names[bid]]
                supports[bid] = {"column_top_translation_mm": (1000.*column[:3]).tolist(),
                                 "column_top_rotation_rad": column[3:].tolist(),
                                 "plate_relative_translation_mm": (1000.*plate_motion[:3]).tolist(),
                                 "plate_relative_rotation_rad": plate_motion[3:].tolist(),
                                 "contact_translation_mm": (1000.*motions[name][:3]).tolist(),
                                 "shaft_upper_translation_mm": (1000.*top[:3]).tolist(),
                                 "shaft_end_translation_difference_mm": (1000.*(top[:3]-motions[name][:3])).tolist()}
            diagnostics[case] = {
                "supports": supports,
                "outboard_ports": outboard_port_demands(
                    positions, {n: 1000.*motions[n][:3] for n in positions}, root_names)}
    # Reuse the already-validated section/stability/deflection methods with
    # the actual cut-body force and displacement fields, no new formulas.
    member_results=recover_members(elements)
    if {r["member_id"] for r in member_results}!=set(members):
        fail("physical member check inventory differs")
    # Reuse existing resistance checks on NEW simultaneous physical actions.
    detail={(tuple(r["point_mm"]),r["member_id"]):r for r in raw["connection_end_details"]}
    welds={}
    bad_welds=[]
    for name,(mid,end,nid) in sorted(port_ends.items()):
        el=elements[mid]
        node=model.nodes[name]
        d=detail[(tuple(joints[nid]["point_mm"]),mid)]
        catalog=layout_source.get("catalog_sections_by_member",{}).get(mid,layout_source.get("catalog_section"))
        check=fillet_weld_group_checks(d["fillet_weld_group"],member=members[mid],
            section=msource[mid]["section"],catalog=catalog,
            origin_mm=(node.X*1000.,node.Y*1000.,node.Z*1000.),toward_mm=tuple(d["toward_mm"]),
            depth_direction=el.T()[1,:3].tolist(),actions=all_actions[name])
        welds[name]=check
        for case,row in check["combinations"].items():
            if row["utilization"]>1.:
                bad_welds.append([name,case])
    contact_checks={}
    bad_contacts: list[list[str]] = []
    for bid,actions in sorted(contact_actions.items()):
        contact=report["bearing_contact_demands"][bid]
        basis=contact["anchor_contact_calculation"]["basis"]
        fit=contact["seat_footprint"]["embedded_plate"]["anchor_fit"]
        check=assess_anchor_contact(basis,fit,actions,bearing_link=ss[bid],
                                   weight_factors={case:combos.get(weight_case,0.) for case,combos in combinations.items()})
        for case,row in check["cases"].items():
            motion=np.asarray(row["flexible_plate_check"]["top_work_conjugate_motion_mm_rad"])
            expected_motion=np.asarray(solved[case]["relative_plate_motion_m_rad"][support_names[bid]])
            expected_motion[:3]*=1000.
            if not np.allclose(motion,expected_motion,rtol=2e-6,atol=2e-7):
                fail("physical contact independent plate motion mismatch")
            bad_contacts.extend([bid,case,reason] for reason in component_shortfalls(check,case))
        contact_checks[bid]=check
    # New V4 declarations add a real solid-pocket upper landing check.
    # Legacy V3 replay is byte-for-byte unchanged.
    from app.services.calculators.roof_link_design import V4, upper_annular_weld_landing

    solids = {h["column_id"]: h for h in report.get("solid_bearing_hubs", {}).get("hubs", [])}
    for bid, rows in shaft_actions.items():
        if ss[bid]["schema"] == V4:
            binding = report["bearing_nodes"][bid]
            if binding["column_id"] not in solids:
                fail("extended physical shaft requires actual solid-pocket upper receiver")
            landing = upper_annular_weld_landing(ss[bid], solids[binding["column_id"]],
                                                 links[bid]["axis_point_mm"])
            for row in rows.values():
                row["upper_weld_landing"] = landing
                row["within_component_bounds"] = bool(row["within_component_bounds"] and landing["within_bound"])
    bad_links=[[bid,case] for bid,rows in shaft_actions.items() for case,row in rows.items() if not row["within_component_bounds"]]
    thai_sls = {}
    if raw.get("relative_deflection_diagnostics", {}).get("schema") == "scaffold.roof_relative_deflection_diagnostics/2":
        from app.services.calculators.roof_thai_sls import (
            assess_direct_longitudinal_paths,
        )

        thai_sls = {"thai_2567_serviceability": assess_direct_longitudinal_paths(
            raw["relative_deflection_diagnostics"], joints, bearings, elements, by_member, model)}
    elif raw.get("relative_deflection_diagnostics", {}).get("schema") in (
            "scaffold.roof_relative_deflection_diagnostics/3", "scaffold.roof_relative_deflection_diagnostics/4"):
        from app.services.calculators.roof_thai_grid_sls import assess_grid_paths, wind_increment_pairs

        increments = None
        if raw["relative_deflection_diagnostics"]["schema"].endswith("/4"):
            increments = wind_increment_pairs(raw)
            if increments is None:
                fail("V4 grid diagnostics require frozen declared wind basis")
        thai_sls = {"thai_2567_serviceability": assess_grid_paths(
            raw["relative_deflection_diagnostics"], joints, bearings, elements, by_member, model, layout_source,
            wind_increments=increments)}
    stability = {}
    if raw.get("calculated_local_interface_resistance", {}).get("schema") in (
        "scaffold.roof_calculated_local_interface_resistance/4",
        "scaffold.roof_calculated_local_interface_resistance/5",
        "scaffold.roof_calculated_local_interface_resistance/6",
        "scaffold.roof_calculated_local_interface_resistance/7",
    ):
        from app.services.calculators.roof_elastic_stability import assess

        stability = {"nominal_coupled_elastic_stability": assess(
            model,k,contacts,stacks,solved,contact_actions,combinations,support_names)}
    return {"schema":SCHEMA,"source_sha256":digest(source),"scope":"physical_cut_port_elastic_reanalysis_unverified_matrix_source",
            **stability,
            "node_count":len(joints),"member_count":len(elements),"port_count":sum(len(v[0]) for v in verified.values()),
            "cases":cases,"members":member_results,"ports_by_node":{nid:v[0] for nid,v in verified.items()},
            "joint_actions":joint_actions,"member_end_actions":all_actions,"weld_checks":welds,
            "link_checks":shaft_actions,"contact_demands":contact_actions,"contact_checks":contact_checks,
            "shortfalls":{"welds":bad_welds,"links":bad_links,"contacts":bad_contacts},
            **thai_sls,
            **({"qualification_support_states": qualification_states}
               if qualification_states is not None else {}),
            **({"serviceability_diagnostics": {
                "schema": "scaffold.roof_split_serviceability_diagnostics/1",
                "scope": "actual_port_and_support_demands_not_project_serviceability_verdict",
                "cases": diagnostics, "capacity_approval": False}}
               if diagnostics is not None else {}),
            "unverified":["independent_port_matrix_and_mesh_qualification","full_joint_resistance_and_stability",
                          "shaft_end_and_contact_failure_modes","full_building_actions_and_design_wind",
                          "member_restraint_and_stability_basis_independent_qualification",
                          "column_reinforcement_and_foundation","automatic_regeneration_after_resize"],
            "capacity_approval":False}
