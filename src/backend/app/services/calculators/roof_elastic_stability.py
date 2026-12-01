"""Nominal coupled-frame elastic stability under actual first-order forces.

Use the same physical cut bodies, condensed receivers, current unilateral
plate tangent and gross fixed-base column stacks as the solved frame.
Compression is bounded by each member's actual maximum and tension is
ignored. This is a discrete model sensitivity check, not an ultimate or
cracked-concrete stability approval.
"""
from __future__ import annotations

import math
from copy import deepcopy

import numpy as np
from scipy.linalg import eigh

BASIS = "EN1993-1-1:2005 5.2.1(3), Eq 5.1; frozen active-set nominal beam/receiver/plate/gross-RC tangent"


def fail(message):
    raise ValueError("ROOF_ELASTIC_STABILITY: " + message)


def critical_factor(k, g):
    """Largest geometric/elastic energy ratio, with no arbitrary clipping."""
    k, g = np.asarray(k, dtype=float), np.asarray(g, dtype=float)
    if (k.ndim != 2 or k.shape[0] != k.shape[1] or not k.size
            or g.shape != k.shape or not np.isfinite(k).all() or not np.isfinite(g).all()
            or not np.allclose(k,k.T,rtol=1e-9,atol=1e-7)
            or not np.allclose(g,g.T,rtol=1e-9,atol=1e-7)
            or np.min(np.diag(k)) <= 0.):
        fail("finite symmetric elastic and compression energy matrices required")
    scale = 1./np.sqrt(np.diag(k))
    a = ((k+k.T)/2)*scale[:,None]*scale[None,:]
    b = ((g+g.T)/2)*scale[:,None]*scale[None,:]
    if np.linalg.eigvalsh(b)[0] < -1e-10*max(1.,np.max(abs(b))):
        fail("compression-only geometric energy is negative")
    try:
        values, vectors = eigh(b,a,subset_by_index=[len(a)-1,len(a)-1],driver="gvx")
    except np.linalg.LinAlgError as exc:
        raise ValueError("ROOF_ELASTIC_STABILITY: elastic system not positive definite") from exc
    ratio = float(values[0])
    v = vectors[:,0]
    av,bv = a@v,b@v
    residual = float(np.linalg.norm(bv-ratio*av)/max(1e-15,np.linalg.norm(bv),abs(ratio)*np.linalg.norm(av)))
    if not math.isfinite(ratio) or ratio < 0. or residual > 1e-6:
        fail("generalized energy eigenpair not verified")
    return {"compression_energy_ratio":ratio,
            "elastic_critical_factor":1./ratio if ratio else None,
            "eigenpair_relative_residual":residual,
            "within_nominal_first_order_threshold":ratio<=.1}


def _ids(element):
    return [6*node.ID+i for node in (element.i_node,element.j_node) for i in range(6)]


def _compression_matrix(model,case):
    g=np.zeros((6*len(model.nodes),)*2)
    maxima={}
    for name,member in sorted(model.members.items()):
        subs=list(member.sub_members.values())
        if len(subs)!=1:
            fail("actual unsplit beam inventory required")
        el=subs[0]
        if any(el.Releases):
            fail("no released member geometric stiffness condensation assumed")
        force=float(el.max_axial(case))
        if not math.isfinite(force):
            fail("nonfinite actual axial maximum")
        p=max(0.,force)
        ids=_ids(el)
        g[np.ix_(ids,ids)]+=el.Kg(p)
        maxima[name]=p
    return g,maxima


def assess(model,roof_k,contacts,stacks,solved,actions,combos,support_names):
    """Assemble explicit stack DOFs and current contact tangents per case."""
    from Pynite import Analysis
    from app.services.calculators.roof_multiport_reanalysis import digest

    if (len(contacts)!=len(stacks) or set(support_names)!=set(actions)
            or set(solved)!=set(combos) or not combos
            or any(set(v)!=set(combos) for v in actions.values())):
        fail("complete current solved support and combination inventory required")
    names={name:bid for bid,name in support_names.items()}
    if set(names)!={name for name,_,_ in contacts}:
        fail("actual contact node inventory required")
    nd=6*len(model.nodes)
    blocks=[]
    offset=nd
    for (name,plate,weight_case),stack in zip(contacts,stacks,strict=True):
        m=stack.model
        free,known,_=Analysis._partition_D(m)
        if len(known)!=6 or set(known)!={6*m.nodes[stack.base].ID+i for i in range(6)}:
            fail("actual fixed base stack required")
        top=[free.index(6*m.nodes["TOP"].ID+i)+offset for i in range(6)]
        head=[6*model.nodes[name].ID+i for i in range(6)]
        sk=m.Ke("RC_WEIGHT",False,True,True).tocsr()[free][:,free].toarray()
        if not np.allclose(np.array([model.nodes[name].X,model.nodes[name].Y,model.nodes[name].Z]),
                           stack.top_mm/1000.,atol=1e-9,rtol=0.):
            fail("plate and stack top datums disagree")
        blocks.append((name,plate,weight_case,stack,free,offset,top,head,sk))
        offset+=len(free)
    kbase=np.zeros((offset,offset))
    kbase[:nd,:nd]=roof_k.toarray()
    for _,_,_,_,free,start,_,_,sk in blocks:
        kbase[start:start+len(free),start:start+len(free)]=sk
    rows={}
    for index,(case,factors) in enumerate(sorted(combos.items()),1):
        k=kbase.copy()
        g=np.zeros_like(k)
        g[:nd,:nd],roof_compression=_compression_matrix(model,case)
        column_compression={}
        plate_tangent={}
        for name,plate,weight_case,stack,free,start,top,head,_ in blocks:
            key="REPLAY_"+str(index)
            m=stack.model
            if key not in m.load_combos:
                fail("missing independent actual column case")
            ref=solved[case]["column_stack_replay"][name]
            q=np.array([getattr(m.nodes["TOP"],d)[key] for d in ("DX","DY","DZ","RX","RY","RZ")])
            if not np.allclose(q,ref["top_motion_m_rad"],atol=1e-9,rtol=1e-7):
                fail("actual stack case differs")
            sg,sc=_compression_matrix(m,key)
            g[start:start+len(free),start:start+len(free)]=sg[np.ix_(free,free)]
            column_compression[names[name]]=sc
            result=plate.solve(actions[names[name]][case],factors.get(weight_case,0.),
                               include_tangent=True)
            observed=np.array(result["top_work_conjugate_motion_mm_rad"])
            observed[:3]/=1000.
            if not np.allclose(observed,solved[case]["relative_plate_motion_m_rad"][name],atol=2e-9,rtol=2e-6):
                fail("tangent evaluated at different contact equilibrium")
            c=np.asarray(result["top_tangent_compliance_m_rad_per_kn_knm"])
            t=np.linalg.inv(c)
            k[np.ix_(head,head)]+=t
            k[np.ix_(top,top)]+=t
            k[np.ix_(head,top)]-=t
            k[np.ix_(top,head)]-=t
            plate_tangent[names[name]]=digest(result["top_tangent_compliance_m_rad_per_kn_knm"])
        result=critical_factor(k,g)
        rows[case]={**result,"roof_compression_kn":roof_compression,
                    "column_compression_kn":column_compression,"plate_tangent_sha256":plate_tangent}
    return {"schema":"scaffold.roof_nominal_coupled_elastic_stability/1","basis_ref":BASIS,
            "scope":"discrete_first_order_sensitivity_fixed_active_contact_set_gross_rc_only",
            "dof_count":offset,"cases":rows,
            "all_cases_within_nominal_first_order_threshold":all(
                row["within_nominal_first_order_threshold"] for row in rows.values()),
            "unverified":["cracked_rc_and_foundation_restraint","frame_imperfections_and_other_building_actions",
                          "local_receiver_and_member_buckling","nonlinear_contact_and_geometric_reanalysis"],
            "capacity_approval":False}


def prepare_profile(snapshot,profile):
    """Versioned opt-in, with identical physical geometry and local matrices."""
    from app.services.calculators.roof_calculated_local_resistance import KEY, SCHEMA3, SCHEMA4
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_multiport_reanalysis import physical_source_digest

    p=deepcopy(profile)
    g=p["gravity_analysis"]
    matrices=g.pop("multiport_joint_stiffness_by_roof",None)
    catalog=g.pop("multiport_qualification_catalog",None)
    if not matrices or catalog!=[] or g.get(KEY,{}).get("schema")!=SCHEMA3:
        fail("unrated integrated V3 physical seed required")
    def frames():
        return {r["id"]:r["properties"]["frame_analysis"] for r in
                propose_roof_framing(snapshot,p)["ancillary_geometry"]["roof_planes"]}
    before=frames()
    g[KEY]["schema"]=SCHEMA4
    after=frames()
    if not before or set(before)!=set(after) or set(before)!=set(matrices):
        fail("roof inventory changed")
    for rid,raw in after.items():
        restored={**raw,KEY:before[rid][KEY]}
        if (physical_source_digest(restored)!=physical_source_digest(before[rid])
                or matrices[rid]["physical_source_sha256"]!=physical_source_digest(before[rid])):
            fail("physical geometry or original matrix binding changed")
        matrices[rid]["physical_source_sha256"]=physical_source_digest(raw)
    g["multiport_joint_stiffness_by_roof"]=matrices
    g["multiport_qualification_catalog"]=[]
    return p
