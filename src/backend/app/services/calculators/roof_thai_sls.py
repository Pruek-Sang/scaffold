"""Bounded Thai Table 1 checks on actual direct longitudinal roof load paths.

Not a whole-roof or issued SLS qualification. Other members, support drift,
ceiling/covering, vibration, and actual wind must be resolved independently.
"""
from __future__ import annotations

import math
from copy import deepcopy
from itertools import pairwise
from typing import Any

import numpy as np
from numpy.polynomial import Polynomial

from app.services.calculators.civil import thai_2567_roof_deflection_limit_mm

V1 = "scaffold.roof_relative_deflection_diagnostics/1"
V2 = "scaffold.roof_relative_deflection_diagnostics/2"
V3 = "scaffold.roof_relative_deflection_diagnostics/3"
V4 = "scaffold.roof_relative_deflection_diagnostics/4"
BASIS = "MOI notification 30 Aug 2567 clause 8 Table 1 p43 https://ratchakitcha.soc.go.th/documents/40514.pdf"


def fail(message: str) -> None:
    raise ValueError("ROOF_FRAME_ANALYSIS:relative_deflection_diagnostics:" + message)


def validate_request(request: Any, combinations: Any) -> None:
    if not isinstance(request, dict):
        fail("explicit diagnostic source required")
    if request.get("schema") == V1 and set(request) == {"schema", "basis_ref"}:
        return
    if (set(request) != {"schema", "basis_ref", "ceiling", "total_case", "dead_case"}
            or request.get("schema") not in (V2, V3, V4) or request["basis_ref"] != BASIS
            or request["ceiling"] not in ("plastered", "unplastered", "none")
            or not isinstance(combinations, dict)):
        fail("explicit Thai Table 1 basis required")
    total, dead = request["total_case"], request["dead_case"]
    if not isinstance(total, str) or not isinstance(dead, str) or total == dead:
        fail("distinct actual service load combinations required")
    factors = combinations.get(total)
    if (not isinstance(factors, dict)
            or set(factors) not in ({"SELF_WEIGHT", "COVERING_DEAD", "ROOF_LIVE"},
                                     {"SELF_WEIGHT", "COVERING_DEAD", "ROOF_LIVE", "EQUIPMENT"})
            or any(type(v) not in (int, float) or v != 1 for v in factors.values())
            or combinations.get(dead) != {k: v for k, v in factors.items() if k != "ROOF_LIVE"}):
        fail("total and independently solved dead-only cases must differ only by full roof live load")


def prepare_candidate(snapshot: dict, profile: dict, *, ceiling: str, total_case: str = "G") -> dict:
    """Add an independent dead-only solve, without changing actual local matrices."""
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_multiport_reanalysis import (
        physical_source_digest,
    )

    seed = deepcopy(profile)
    g = seed["gravity_analysis"]
    matrices = g.pop("multiport_joint_stiffness_by_roof", None)
    qualification_catalog = g.pop("multiport_qualification_catalog", None)
    if (not isinstance(matrices, dict) or not matrices
            or g.get("relative_deflection_diagnostics", {}).get("schema") != V1
            or any(k in g for k in ("joint_assessments_by_roof", "joint_rating_catalog",
                                    "joint_qualification_catalog", "contact_qualification_catalog",
                                    "contact_envelopes_by_column", "vertical_contact_ratings_by_column"))):
        fail("unrated physical candidate with v1 diagnostics required")
    old = propose_roof_framing(snapshot, seed)
    result = deepcopy(seed)
    ng = result["gravity_analysis"]
    name = "SLS_DEAD"
    if name in ng["combinations"] or total_case not in ng["combinations"]:
        fail("new distinct dead case required")
    ng["combinations"][name] = {k:v for k,v in ng["combinations"][total_case].items() if k != "ROOF_LIVE"}
    req = {"schema": V2, "basis_ref": BASIS, "ceiling": ceiling,
           "total_case": total_case, "dead_case": name}
    ng["relative_deflection_diagnostics"] = req
    validate_request(req, ng["combinations"])
    new = propose_roof_framing(snapshot, result)

    def frames(p):
        return {r["id"]:r["properties"]["frame_analysis"] for r in p["ancillary_geometry"]["roof_planes"]}

    a,b = frames(old),frames(new)
    if set(a) != set(b) or set(a) != set(matrices):
        fail("same physical roof inventory required")
    rebound = {}
    for rid in sorted(a):
        if matrices[rid]["physical_source_sha256"] != physical_source_digest(a[rid]):
            fail("stale original matrix binding")
        restored = deepcopy(b[rid])
        restored["relative_deflection_diagnostics"] = deepcopy(a[rid]["relative_deflection_diagnostics"])
        del restored["load_combinations"][name]
        if physical_source_digest(restored) != physical_source_digest(a[rid]):
            fail("other physical inputs changed")
        rebound[rid] = {**deepcopy(matrices[rid]), "physical_source_sha256": physical_source_digest(b[rid])}
    ng["multiport_joint_stiffness_by_roof"] = rebound
    if qualification_catalog is not None:
        ng["multiport_qualification_catalog"] = qualification_catalog
    return result


def assess_direct_longitudinal_paths(request, joints, bearings, elements, by_member, model):
    """Two-bearing, straight horizontal X chains; evaluate actual beam fields.
    Reference vertical settlement chord between shafts or single cantilever root.
    No extrapolation to unsupported transverse lines or interior hub continuum.
    """
    from app.services.calculators.roof_frame_analysis import (
        _displacement_curve,
        _load_intervals,
    )

    total, dead = request["total_case"], request["dead_case"]
    root_nodes = {r["node_id"] for r in bearings.values()}
    points = {n: np.asarray(j["point_mm"], dtype=float) for n,j in joints.items()}
    lines = {}
    for n in sorted(root_nodes):
        p=points[n]
        lines.setdefault(tuple(p[1:]), []).append(n)
    checks=[]
    covered=set()

    def uz(name, effect):
        node=model.nodes[name]
        value=node.DZ[total]
        if effect=="live":
            value-=node.DZ[dead]
        return float(value)*1000.

    for yz, roots in sorted(lines.items()):
        if len(roots)!=2:
            fail("exact two direct longitudinal bearings required")
        chain=sorted((n for n,p in points.items() if np.allclose(p[1:],yz,rtol=0,atol=1e-6)),
                     key=lambda n:points[n][0])
        roots.sort(key=lambda n:points[n][0])
        r0,r1=map(chain.index,roots)
        edges={}
        for mid,ends in by_member.items():
            ni,nj=(ends[k].split(":")[0] for k in ("start","end"))
            if ni in chain and nj in chain:
                key=frozenset((ni,nj))
                if key in edges:
                    fail("ambiguous parallel longitudinal member")
                edges[key]=mid
        if set(edges)!={frozenset(pair) for pair in pairwise(chain)}:
            fail("direct longitudinal chain not contiguous")
        for start,stop,kind in ((0,r0,"cantilever"),(r0,r1,"supported"),(r1,len(chain)-1,"cantilever")):
            if start==stop:
                continue
            x0,x1=(float(points[chain[k]][0]) for k in (start,stop))
            length=x1-x0
            ref_nodes=([chain[stop]] if stop==r0 else [chain[start]]) if kind=="cantilever" else roots
            for effect in ("dead_plus_live","live"):
                left=uz(ref_nodes[0]+":SHAFT",effect)
                slope=(uz(ref_nodes[1]+":SHAFT",effect)-left)/length if len(ref_nodes)==2 else 0.

                def ref(x, start=x0, base=left, gradient=slope):
                    return base+gradient*(x-start)

                values=[]
                mids=[]
                for pair in pairwise(chain[start:stop+1]):
                    mid=edges[frozenset(pair)]
                    mids.append(mid)
                    el=elements[mid]
                    if len(el.sub_members)!=1:
                        fail("one physical cut body per chain edge required")
                    part,=el.sub_members.values()
                    direction=part.T()[:3,:3]
                    for lo,hi in _load_intervals(part,True):
                        poly=Polynomial([0.],domain=[0.,1.],window=[-1.,1.])
                        for idx,axis in enumerate(("dx","dy","dz")):
                            if abs(direction[idx,2])<1e-12:
                                continue
                            curve,_,_=_displacement_curve(part,axis,total,mid,lo,hi)
                            if effect=="live":
                                d,_,_=_displacement_curve(part,axis,dead,mid,lo,hi)
                                curve=curve-d
                            poly=poly+curve*(1000.*direction[idx,2])
                        xi=part.i_node.X*1000.
                        dx=(part.j_node.X-part.i_node.X)*1000.
                        if min(xi,xi+dx)<x0-1e-6 or max(xi,xi+dx)>x1+1e-6:
                            fail("cut body beyond its actual structural span")
                        poly=poly-Polynomial.fit([0.,1.],[ref(xi+dx*lo),ref(xi+dx*hi)],1,domain=[0.,1.])
                        stations=[0.,1.]
                        for rt in poly.deriv().roots():
                            rt=complex(rt)
                            if abs(rt.imag)<=1e-9 and 0<rt.real<1:
                                stations.append(rt.real)
                        values.extend(abs(float(poly(t))) for t in stations)
                    for name in by_member[mid].values():
                        values.append(abs(uz(name,effect)-ref(model.nodes[name].X*1000.)))
                if not values or not all(map(math.isfinite,values)):
                    fail("missing finite chain deflection")
                covered.update(mids)
                limit=thai_2567_roof_deflection_limit_mm(length,request["ceiling"],effect,cantilever=kind=="cantilever")
                peak=max(values)
                checks.append({"support_line_yz_mm":list(yz),"interval_mm":[x0,x1],"kind":kind,
                               "member_ids":mids,"effect":effect,"actual_span_mm":length,
                               "limit_mm":limit,"demand_mm":peak,"utilization":peak/limit})
    if not checks:
        fail("no supported longitudinal path")
    return {"schema":"scaffold.roof_thai_2567_direct_path_serviceability/1","basis_ref":BASIS,
            "ceiling_assumption":request["ceiling"],"total_case":total,"dead_case":dead,
            "checks":checks,"max_utilization":max(r["utilization"] for r in checks),
            "covered_member_ids":sorted(covered),"unassessed_member_ids":sorted(set(elements)-covered),
            "scope":"direct_longitudinal_beam_fields_and_end_ports_only",
            "unverified":["ceiling_applicability","actual_wind","other_roof_paths","hub_interior_deflection",
                          "covering_and_support_drift","vibration"],"capacity_approval":False}
