"""Calculated, source-bound local interface resistance (not full assembly ratings).

The local shaft buckling exemption follows EN 1993-1-1:2005 6.3.1.2(4).
The RHS parent-wall model transfers the verified elastic weld-root line
traction through the wall thickness on the actual end plane. Its nominal
combined stress follows 6.2.1; no credit for unconnected corner lengths.
Local bending, fracture, receiver face resistance and system stability
remain separate. No capacity may be fitted to the demand.
"""
from __future__ import annotations

import math
from copy import deepcopy

import numpy as np

from app.services.calculators.civil import (
    circular_section_elastic_check,
    circular_shaft_compression_buckling_check,
)
from app.services.calculators.roof_multiport_reanalysis import (
    digest,
    physical_source_digest,
)

KEY = "calculated_local_interface_resistance"
SCHEMA = "scaffold.roof_calculated_local_interface_resistance/1"
BASIS = "EN 1993-1-1:2005 6.2.1 Eq 6.1 and 6.3.1.2(4); nominal welded-wall transfer and local circular shaft screen"


def fail(message):
    raise ValueError("ROOF_LOCAL_INTERFACE_RESISTANCE: " + message)


SCHEMA2 = "scaffold.roof_calculated_local_interface_resistance/2"
SCHEMA3 = "scaffold.roof_calculated_local_interface_resistance/3"
SCHEMA4 = "scaffold.roof_calculated_local_interface_resistance/4"
SCHEMA5 = "scaffold.roof_calculated_local_interface_resistance/5"
SCHEMA6 = "scaffold.roof_calculated_local_interface_resistance/6"
SCHEMA7 = "scaffold.roof_calculated_local_interface_resistance/7"


def validate_policy(value):
    if value == {"schema": SCHEMA, "basis_ref": BASIS}:
        return
    if (isinstance(value,dict) and set(value)=={"schema","basis_ref","link_rating"}
            and value["schema"] in (SCHEMA2, SCHEMA3, SCHEMA4, SCHEMA5, SCHEMA6, SCHEMA7) and value["basis_ref"]==BASIS):
        from app.services.calculators.roof_calculated_link_rating import (
            validate_policy as validate_link_rating,
        )

        validate_link_rating(value["link_rating"])
        return
    fail("explicit supported calculation policy required")


def _vector(value, shape):
    a = np.asarray(value, dtype=float)
    if a.shape != shape or not np.isfinite(a).all():
        fail("complete finite geometry or wrench required")
    return a


def shaft_resistance(declaration, length, cases):
    """Check the local compression exemption and simultaneous elastic section.

    EN1993 6.3.1.2(4) only exempts local member buckling, conditional on
    the declared effective length and relevant mode. It does not prove
    the global sway/restraint model. For non-exempt cases return INCOMPLETE,
    even when each separate check is below one; do not extrapolate RHS
    Annex B coefficients to a solid round. Use the physical shaft section,
    never the numerical equivalent segment inertias.
    """
    from app.services.calculators.roof_link_design import V4

    if declaration.get("schema") != V4 or not cases:
        fail("V4 circular shaft with actual cases required")
    basis = declaration["strength_basis"]
    stable = declaration["stability_basis"]
    d, E, fy = declaration["diameter_mm"], declaration["E_mpa"], basis["fy_mpa"]
    le = stable["effective_length_mm"]
    if not (0. < length <= le and 0. <= declaration["nu"] < .5):
        fail("positive actual length and declared effective length required")
    rows = {}
    for name, row in sorted(cases.items()):
        upper, lower = (_vector(row[end]["action_kn_knm"], (6,)) for end in ("upper", "lower"))
        # Signs of the existing shaft interface convention: actions BY shaft.
        compression = max(0., float(upper[2]), float(-lower[2]))
        check = circular_shaft_compression_buckling_check(d, length, le, E, fy,
                                                           stable["gamma_m1"], compression)
        if check != {k: v for k, v in row["shaft_buckling_check"].items() if k != "basis_ref"}:
            fail("shaft stability kernel differs from actual replay")
        # Axial force, bending and shear/torsion resultants of this prismatic
        # bar under coaxial self-weight are affine. The existing nominal
        # elastic stress norm is convex, hence bounded by the two end bounds.
        sections = {end: circular_section_elastic_check(d, fy, basis["gamma_m0"],
                       declaration["nu"], w.tolist())
                    for end, w in (("upper", upper), ("lower", lower))}
        if any(sections[end] != row[end]["section"] for end in sections):
            fail("shaft section kernel differs from actual replay")
        ratio = compression/check["euler_critical_kn"]
        slender = check["relative_slenderness"]
        exempt = slender <= .2 or ratio <= .04
        u = max(r["utilization_upper_bound"] for r in sections.values())
        status = ("FAIL" if not check["within_bound"] or u > 1. else
                  "PASS" if exempt else "INCOMPLETE")
        rows[name] = {"compression_kn": compression, "euler_critical_kn": check["euler_critical_kn"],
                      "compression_to_euler": ratio, "relative_slenderness": slender,
                      "local_buckling_exempt": exempt, "section_utilization": u,
                      "local_axial_buckling_utilization": check["utilization"],
                      "status": status}
    return {"scope": "nominal_solid_shaft_section_with_conditional_local_buckling_exemption",
            "effective_length_mm": le, "restraint_basis_ref": stable["basis_ref"],
            "area_mm2": math.pi*d*d/4.,
            "elastic_section_modulus_mm3": math.pi*d**3/32.,
            "elastic_yield_limit_mpa": fy/basis["gamma_m0"],
            "cases": rows, "status": summarize(rows),
            "unverified": ["effective_length_and_global_sway", "end_disturbance_and_receiving_plates",
                           "actual_material_and_fabrication_basis"]}


def summarize(rows):
    values = [r["status"] for r in rows.values()]
    return "FAIL" if "FAIL" in values else "PASS" if values and all(v=="PASS" for v in values) else "INCOMPLETE"


def parent_wall_resistance(detail, member, origin, normal, weld, actions):
    """Compute nominal traction at the actual welded RHS wall.

    The affine vector traction on verified effective root segments is
    recovered from the same force and moment equilibrium as the weld
    group, then force per unit length is transferred into the parent wall.
    Stress normal to the cut and shear in its plane are combined; endpoint
    maxima are exact for this affine line field. This is NOT a model of
    stress concentration, through-thickness bending or weld toe fracture.
    """
    group = detail["fillet_weld_group"]
    basis = member["rhs_shear_basis"]
    t, a = group["wall_thickness_mm"], group["throat_mm"]
    fy, gamma = basis["yield_mpa"], basis["gamma_m0"]
    if (group["schema"]!="scaffold.roof_connection_fillet_welds/2"
            or weld["schema"]!="scaffold.roof_connection_fillet_weld_report/2"
            or member["material"]!=group["material"] or member["material"]!=basis["material"]
            or member["section"]["profile_id"]!=group["profile_id"]
            or group["profile_id"]!=basis["profile_id"]
            or not 0.<a<=t or not 0.<fy<=460. or not 1.<=gamma<=3.
            or set(actions)!=set(weld["combinations"])):
        fail("actual verified matching RHS weld and material sources required")
    p = _vector(origin, (3,))
    n = _vector(normal, (3,))
    if not math.isclose(float(np.linalg.norm(n)),1.,rel_tol=1e-9,abs_tol=1e-9):
        fail("unit physical member normal required")
    lines = []
    for w in weld["effective_welds"]:
        x,y = _vector(w["points_mm"], (2,3))
        length = float(np.linalg.norm(y-x))
        if (length <= 0. or not math.isclose(length,w["length_mm"],rel_tol=1e-9)
                or max(abs(float((z-p)@n)) for z in (x,y))>1e-6):
            fail("actual effective root segment must lie on the member end")
        lines.append((w["id"],x,y,length))
    if not lines or len({w[0] for w in lines})!=len(lines):
        fail("unique effective parent wall runs required")
    area = math.fsum(a*segment_length for _,_,_,segment_length in lines)
    c = sum((a*segment_length*(x+y)/2 for _,x,y,segment_length in lines),np.zeros(3))/area
    second = np.zeros((3,3))
    for _,x,y,segment_length in lines:
        m, delta = (x+y)/2-c,y-x
        second += a*segment_length*(np.outer(m,m)+np.outer(delta,delta)/12.)
    inertia = np.trace(second)*np.eye(3)-second
    if (not math.isclose(area,weld["area_mm2"],rel_tol=1e-10)
            or not np.allclose(c,weld["centroid_mm"],rtol=0.,atol=1e-6)
            or not np.allclose(inertia,weld["inertia_mm4"],rtol=1e-9,atol=1e-5)):
        fail("effective weld geometry differs from canonical calculation")
    rows = {}
    for case, action in sorted(actions.items()):
        w = _vector(action, (6,))
        F = w[:3]*1000.
        M = w[3:]*1e6+np.cross(p-c,F)
        rot = np.linalg.solve(inertia,M)
        candidates = []
        for identity,x,y,_ in lines:
            for point in (x,y):
                traction = (F/area+np.cross(rot,point-c))*a/t
                sn = float(traction@n)
                shear = float(np.linalg.norm(traction-sn*n))
                vm = math.hypot(sn,math.sqrt(3.)*shear)
                candidates.append((vm,identity,sn,shear,point.tolist()))
        vm,identity,sn,shear,point = max(candidates,key=lambda v:v[0])
        ratio = vm/(fy/gamma)
        if not math.isfinite(ratio):
            fail("nonfinite parent wall utilization")
        rows[case] = {"von_mises_mpa":vm,"normal_mpa":sn,"shear_mpa":shear,
                      "controlling_weld_id":identity,"point_mm":point,"utilization":ratio,
                      "status":"PASS" if ratio<=1. else "FAIL"}
    return {"scope":"nominal_weld_line_traction_transfer_into_actual_RHS_wall",
            "effective_parent_wall_area_mm2":area*t/a,"wall_thickness_mm":t,
            "yield_limit_mpa":fy/gamma,"cases":rows,"status":summarize(rows),
            "unverified":["local_wall_bending_and_stress_concentration","fracture_and_fatigue_as_applicable",
                          "receiving_face_body_and_seams","material_and_fabrication_basis"]}


def calculate(raw, report, physical):
    validate_policy(raw[KEY])
    if (report["source_sha256"]!=digest(raw)
            or physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"])):
        fail("exact current frame and physical response required")
    q = report["multiport_qualification"]
    cases = set(raw["load_combinations"])
    members = {r["member_id"]:r for r in raw["members"]}
    if len(members)!=len(raw["members"]):
        fail("duplicate member")
    nodes = report["fitted_joints"]["nodes"]
    detail_rows = raw["connection_end_details"]
    details = {(r["member_id"],tuple(r["point_mm"])):r for r in detail_rows}
    if len(details)!=len(detail_rows):
        fail("duplicate end details")
    supports = {r["bearing_id"]:r for r in raw["supports"]}
    if len(supports)!=len(raw["supports"]):
        fail("duplicate support")
    rows = {}
    used = set()
    for identity,item in sorted(q["items"].items()):
        kind = item["kind"]
        if kind=="whole_joint":
            nid=item["identity"]
            node=nodes[nid]
            checks={}
            for end in node["ends"]:
                mid=end["member_id"]
                port=nid+":"+mid
                key=(mid,tuple(node["point_mm"]))
                detail=details[key]
                origin=end["face_mm"]
                toward=_vector(detail["toward_mm"],(3,))-_vector(detail["point_mm"],(3,))
                normal=toward/np.linalg.norm(toward)
                actions=item["demand"]["member_end_actions_kn_knm"][port]
                if set(actions)!=cases or actions!=physical["member_end_actions"][port]:
                    fail("actual simultaneous member end actions required")
                checks[port]=parent_wall_resistance(detail,members[mid],origin,normal,
                    physical["weld_checks"][port],actions)
                used.add(key)
            if set(checks)!=set(item["demand"]["weld_checks"]):
                fail("complete actual parent wall inventory required")
            rows[identity]={"kind":kind,"status":summarize(checks),"checks":checks}
        elif kind=="bearing_link":
            bid=item["identity"]
            actions=physical["link_checks"][bid]
            if set(actions)!=cases or actions!=item["demand"]["component_checks"]:
                fail("complete simultaneous shaft checks required")
            checks=shaft_resistance(supports[bid]["bearing_link"],report["bearing_links"][bid]["length_mm"],actions)
            rows[identity]={"kind":kind,"status":checks["status"],"checks":checks}
    if used!=set(details) or not rows:
        fail("incomplete actual parent-wall details")
    counts={}
    for kind in ("whole_joint","bearing_link"):
        values=[v for v in rows.values() if v["kind"]==kind]
        counts[kind]={"required":len(values),**{s.lower():sum(r["status"]==s for r in values)
                                               for s in ("PASS","FAIL","INCOMPLETE")}}
    result={"schema":raw[KEY]["schema"],"basis_ref":BASIS,"source_sha256":physical_source_digest(raw),
            "physical_response_sha256":digest(physical),"counts":counts,"items":rows,
            "capacity_approval":False,"assembly_rating":False}
    if raw[KEY]["schema"] in (SCHEMA2, SCHEMA3, SCHEMA4, SCHEMA5, SCHEMA6, SCHEMA7):
        from app.services.calculators.roof_calculated_link_rating import (
            calculate as calculate_link_rating,
        )

        result["link_component_ratings"]=calculate_link_rating(raw,report,physical)
    if raw[KEY]["schema"] in (SCHEMA5, SCHEMA6, SCHEMA7):
        from app.services.calculators.roof_shaft_local_stability import calculate as local_stability

        result["independent_local_shaft_stability"]=local_stability(raw,report,physical)
    return result


def prepare_profile(snapshot, profile):
    """Opt-in calculated checks without changing actual local K or loads."""
    from app.services.calculators.roof_framing_draft import propose_roof_framing

    p=deepcopy(profile)
    g=p["gravity_analysis"]
    matrices=g.pop("multiport_joint_stiffness_by_roof",None)
    catalog=g.pop("multiport_qualification_catalog",None)
    if not matrices or catalog!=[] or KEY in g:
        fail("complete unrated physical seed required")
    def frames():
        return {r["id"]:r["properties"]["frame_analysis"] for r in
                propose_roof_framing(snapshot,p)["ancillary_geometry"]["roof_planes"]}
    before=frames()
    g[KEY]={"schema":SCHEMA,"basis_ref":BASIS}
    after=frames()
    if not before or set(before)!=set(after) or set(before)!=set(matrices):
        fail("actual roof inventory changed")
    for rid,raw in after.items():
        restored={k:v for k,v in raw.items() if k!=KEY}
        if (physical_source_digest(restored)!=physical_source_digest(before[rid])
                or matrices[rid]["physical_source_sha256"]!=physical_source_digest(before[rid])):
            fail("physical geometry or original matrix binding changed")
        matrices[rid]["physical_source_sha256"]=physical_source_digest(raw)
    g["multiport_joint_stiffness_by_roof"]=matrices
    g["multiport_qualification_catalog"]=[]
    return p

def prepare_link_rating_profile(snapshot, profile, *, integrated=False):
    """Opt in to new material-based resistance records; preserve old replay."""
    from app.services.calculators.roof_calculated_link_rating import POLICY
    from app.services.calculators.roof_framing_draft import propose_roof_framing

    p=deepcopy(profile)
    g=p["gravity_analysis"]
    matrices=g.pop("multiport_joint_stiffness_by_roof",None)
    catalog=g.pop("multiport_qualification_catalog",None)
    v1={"schema":SCHEMA,"basis_ref":BASIS}
    v2={"schema":SCHEMA2,"basis_ref":BASIS,"link_rating":POLICY}
    if (not matrices or catalog!=[] or
            g.get(KEY) not in ([v1,v2] if integrated else [v1])):
        fail("unrated V1 physical seed required (V2 also accepted for integrated upgrade)")
    def frames():
        return {r["id"]:r["properties"]["frame_analysis"] for r in
                propose_roof_framing(snapshot,p)["ancillary_geometry"]["roof_planes"]}
    before=frames()
    g[KEY]={"schema":SCHEMA3 if integrated else SCHEMA2,"basis_ref":BASIS,"link_rating":deepcopy(POLICY)}
    after=frames()
    if not before or set(before)!=set(after) or set(before)!=set(matrices):
        fail("actual roof inventory changed")
    for rid,raw in after.items():
        restored={**raw,KEY:before[rid][KEY]}
        if (physical_source_digest(restored)!=physical_source_digest(before[rid])
                or matrices[rid]["physical_source_sha256"]!=physical_source_digest(before[rid])):
            fail("physical geometry or original matrix binding changed")
        matrices[rid]["physical_source_sha256"]=physical_source_digest(raw)
    g["multiport_joint_stiffness_by_roof"]=matrices
    g["multiport_qualification_catalog"]=[]
    return p

def prepare_local_stability_profile(snapshot, profile):
    """V4 -> V5, resistance-only revision, no physical candidate changes."""
    return _upgrade_resistance_profile(snapshot, profile, SCHEMA4, SCHEMA5)


def prepare_lateral_fit_profile(snapshot, profile):
    """V5 -> V6, preserve the physical model and add declared lateral fit."""
    return _upgrade_resistance_profile(snapshot, profile, SCHEMA5, SCHEMA6)


def _upgrade_resistance_profile(snapshot, profile, previous, current):
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_multiport_qualification import portable_load_catalog

    p=deepcopy(profile)
    g=p["gravity_analysis"]
    matrices=g.pop("multiport_joint_stiffness_by_roof",None)
    catalog=g.pop("multiport_qualification_catalog",None)
    if not matrices or g.get(KEY,{}).get("schema")!=previous:
        fail("actual previous physical seed required")
    portable_load_catalog(catalog)
    def frames():
        return {r["id"]:r["properties"]["frame_analysis"] for r in
                propose_roof_framing(snapshot,p)["ancillary_geometry"]["roof_planes"]}
    before=frames()
    g[KEY]["schema"]=current
    after=frames()
    if not before or set(before)!=set(after) or set(before)!=set(matrices):
        fail("actual roof inventory changed")
    for rid,raw in after.items():
        restored={**raw,KEY:before[rid][KEY]}
        if (physical_source_digest(restored)!=physical_source_digest(before[rid])
                or matrices[rid]["physical_source_sha256"]!=physical_source_digest(before[rid])):
            fail("physical source or previous matrix binding changed")
        matrices[rid]["physical_source_sha256"]=physical_source_digest(raw)
    g["multiport_joint_stiffness_by_roof"]=matrices
    g["multiport_qualification_catalog"]=catalog
    return p
