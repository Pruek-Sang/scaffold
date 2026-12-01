"""Deterministic calculated resistance of actual circular shaft components.

A strength envelope is derived from design material and section before
demand is read. It is not a fitted six-axis envelope or an issued assembly
certificate. Combined resistance uses the same conservative elastic bounds
as the independently tested Civil kernels. The receiver and global
restraint obligations remain explicit; a component rating is not one of
the 50 complete assembly qualifications.
"""
from __future__ import annotations

import math
from copy import deepcopy

import numpy as np

from app.services.calculators.civil import (
    annular_fillet_weld_check,
    circular_section_elastic_check,
    circular_shaft_compression_buckling_check,
)
from app.services.calculators.roof_bearing_link_mechanics import (
    circular_end_flexibility,
    relative_end_motion,
)
from app.services.calculators.roof_multiport_reanalysis import (
    digest,
    physical_source_digest,
)

from app.services.calculators.roof_material_catalog import (
    DILLINGER_REFERENCE, OVAKO_REFERENCE, legacy_s355j2_comparison_minima,
    s355j2_plate_reference,
)

SCHEMA = "scaffold.roof_calculated_link_component_rating/1"
MATERIAL = "EN10025-2:2019 S355J2 hot rolled structural steel"
SOURCE = OVAKO_REFERENCE
BASIS = "EN1993-1-1:2005 6.2.1, 6.3.1; EN1993-1-8:2005 4.5.3.3, 4.6; Cowper 1966"
POLICY = {"schema": SCHEMA, "shaft_material": MATERIAL, "lower_plate_material": MATERIAL,
          "basis_ref": BASIS, "material_reference": SOURCE}


_HEAD_REFERENCE = s355j2_plate_reference(400.)
HEAD_STOCK = {"material":"EN10025-2:2019 S355J2 hot rolled plate",
              "nominal_stock_mm":400.,"fy_mpa":_HEAD_REFERENCE["fy_min_mpa"],
              "fu_mpa":_HEAD_REFERENCE["fu_min_mpa"],"reference":DILLINGER_REFERENCE,
              "page":2,"rolling_thickness_direction":"actual_longitudinal_axis"}
POLICY_WITH_HEAD = {**POLICY,"solid_head_stock":HEAD_STOCK}


def fail(message):
    raise ValueError("ROOF_CALCULATED_LINK_RATING: "+message)


def material_strength(size_mm):
    """Bounded material catalogue: nominal size of chosen unmachined stock."""
    try:
        fy,fu=legacy_s355j2_comparison_minima(size_mm)
    except ValueError:
        fail("stock size outside reviewed S355J2 material domain")
    return {"material":MATERIAL,"reference":SOURCE,"nominal_stock_size_mm":size_mm,
            "fy_mpa":fy,"fu_mpa":fu}


def validate_policy(policy):
    if policy not in (POLICY,POLICY_WITH_HEAD):
        fail("explicit reviewed nominal design material and method required")


def shaft_capacities(declaration, length_mm):
    """Resistance values independent of the applied load, no rounded limits."""
    d = declaration["diameter_mm"]
    mat = material_strength(d)
    basis, stability = declaration["strength_basis"], declaration["stability_basis"]
    if (declaration["schema"]!="scaffold.roof_vertical_bearing_link/4"
            or basis["fy_mpa"]!=mat["fy_mpa"] or basis["gamma_m0"]!=1.
            or stability["gamma_m1"]!=1.):
        fail("actual shaft source differs from reviewed material or factor policy")
    if declaration["E_mpa"]!=210000. or declaration["nu"]!=.3:
        fail("actual shaft elastic constants differ from chosen method")
    # Compute the one-resultant intercepts of the actual elastic interaction
    # directly from unit actions, not from the solved frame demand.
    limits={}
    for label,index in (("axial_kn",2),("shear_kn",0),("bending_knm",3),("torsion_knm",5)):
        w=[0.]*6
        w[index]=1.
        u=circular_section_elastic_check(d,mat["fy_mpa"],basis["gamma_m0"],
                                        declaration["nu"],w)["utilization_upper_bound"]
        limits[label]=1./u
    buckling=circular_shaft_compression_buckling_check(d,length_mm,stability["effective_length_mm"],
                  declaration["E_mpa"],mat["fy_mpa"],stability["gamma_m1"],0.)
    return {"material":mat,"geometry":{"diameter_mm":d,"length_mm":length_mm},
            "basis_ref":BASIS,"gamma_m0":basis["gamma_m0"],"gamma_m1":stability["gamma_m1"],
            "pure_resistances":limits,"buckling_resistance_kn":buckling["resistance_kn"],
            "euler_critical_kn":buckling["euler_critical_kn"],
            "local_buckling_exemption_compression_kn":.04*buckling["euler_critical_kn"],
            "relative_slenderness":buckling["relative_slenderness"],
            "effective_length_mm":stability["effective_length_mm"],
            "restraint_basis_ref":stability["basis_ref"],
            "interaction":"hypot(abs(N)/NRd + norm(Mxy)/MRd, norm(Vxy)/VRd + abs(T)/TRd)"}


def lower_weld_capacities(declaration, plate_basis):
    mat=material_strength(declaration["diameter_mm"])
    t_min,t_max=plate_basis["declaration"]["plate_thickness_bounds_mm"]
    plate=material_strength(t_max)
    # Cross-check the conditional plate strengths against the plate-only
    # reference. Keep the old receipt/provenance unchanged for replay.
    plate_ref=s355j2_plate_reference(t_max)
    if (plate["fy_mpa"],plate["fu_mpa"])!=(plate_ref["fy_min_mpa"],plate_ref["fu_min_mpa"]):
        fail("legacy plate comparison differs from plate reference")
    fp=plate_basis["declaration"]["flexible_plate"]
    if not (0.<t_min<=t_max and fp["steel_fy_mpa"]==plate["fy_mpa"] and fp["gamma_m0"]==1.):
        fail("actual plate thickness/material differs from reviewed design basis")
    w=declaration["strength_basis"]["welds"]["lower"]
    fu=min(mat["fu_mpa"],plate["fu_mpa"])
    if (w["weaker_part_fu_mpa"]!=fu or w["beta_w"]!=.9 or w["gamma_m2"]!=1.25
            or math.sqrt(2.)*w["throat_mm"]>t_min):
        fail("lower weld weaker material, throat or safety factors differ")
    d=declaration["diameter_mm"]
    a=w["throat_mm"]
    limits={}
    for label,index in (("axial_kn",2),("shear_kn",0),("bending_knm",3),("torsion_knm",5)):
        q=[0.]*6
        q[index]=1.
        u=annular_fillet_weld_check(d,a,fu,w["beta_w"],w["gamma_m2"],q)["utilization_upper_bound"]
        limits[label]=1./u
    return {"parent_materials":[mat,plate],"plate_thickness_bounds_mm":[t_min,t_max],
            "throat_mm":a,"weaker_part_fu_mpa":fu,"beta_w":w["beta_w"],"gamma_m2":w["gamma_m2"],
            "pure_resistances":limits,"basis_ref":BASIS,
            "interaction":"hypot(abs(N)/NRd + norm(Mxy)/MRd, norm(Vxy)/VRd + abs(T)/TRd)"}


def upper_weld_capacities(declaration, hub, head_source, axis_point_mm, policy):
    """Nominal thickness-dependent upper weld; no receiver-body qualification.

    The block is machined from an explicitly selected 400 mm plate in the
    declared longitudinal direction. The actual hull must fit that stock.
    Strength data alone do not establish brittle fracture, lamellar tearing,
    load transfer into the thick block, or weld execution suitability.
    """
    from app.services.calculators.roof_link_design import upper_annular_weld_landing

    if policy != POLICY_WITH_HEAD:
        fail("explicit reviewed head stock required")
    mat=material_strength(declaration["diameter_mm"])
    head=deepcopy(policy["solid_head_stock"])
    axis=head_source["longitudinal_axis"]
    v=np.asarray(hub["outer_vertices_mm"],dtype=float)
    if (type(axis) is not int or axis not in (0,1) or v.ndim!=2 or v.shape[1]!=3
            or len(v)<4 or not np.isfinite(v).all()):
        fail("actual head stock orientation and finite solid hull required")
    width=float(np.ptp(v[:,axis]))
    cut=head_source["longitudinal_cut_mm"]
    if (not 0.<width<=head["nominal_stock_mm"]
            or not math.isclose(width,2.*cut,rel_tol=0.,abs_tol=1e-6)):
        fail("actual head does not fit declared stock")
    landing=upper_annular_weld_landing(declaration,hub,axis_point_mm)
    w=declaration["strength_basis"]["welds"]["upper"]
    fu=min(mat["fu_mpa"],head["fu_mpa"])
    a=w["throat_mm"]
    if (w["weaker_part_fu_mpa"]!=fu or w["beta_w"]!=.9 or w["gamma_m2"]!=1.25
            or not landing["within_bound"] or math.sqrt(2.)*a>landing["minimum_material_above_disk_mm"]):
        fail("upper weld material, throat or solid landing differs")
    limits={}
    for label,index in (("axial_kn",2),("shear_kn",0),("bending_knm",3),("torsion_knm",5)):
        q=[0.]*6
        q[index]=1.
        u=annular_fillet_weld_check(declaration["diameter_mm"],a,fu,w["beta_w"],w["gamma_m2"],q)
        limits[label]=1./u["utilization_upper_bound"]
    return {"parent_materials":[mat,head],"actual_width_mm":width,
            "stock_axis":axis,"throat_mm":a,"weaker_part_fu_mpa":fu,
            "beta_w":w["beta_w"],"gamma_m2":w["gamma_m2"],"landing":landing,
            "pure_resistances":limits,"basis_ref":BASIS,
            "scope":"nominal_weld_resistance_not_receiver_body_or_fracture_qualification"}


def interaction(wrench, capacity):
    if len(wrench)!=6 or any(type(x) not in (int,float) or not math.isfinite(x) for x in wrench):
        fail("finite physical wrench required")
    fx,fy,n,mx,my,t=wrench
    p=capacity["pure_resistances"]
    return math.hypot(abs(n)/p["axial_kn"]+math.hypot(mx,my)/p["bending_knm"],
                      math.hypot(fx,fy)/p["shear_kn"]+abs(t)/p["torsion_knm"])


def end_motion(declaration, link, top, bottom, upper_wrench, lower_wrench, weight_factor):
    """Independent analytic Timoshenko end-displacement recovery.

    Interface action signs are forces BY the shaft, and all motions are
    expressed in one global frame; rigid movement of the bottom is removed.
    No stiffness or demand is changed by this comparison.
    """
    L=link["length_mm"]/1000.
    flex=circular_end_flexibility(L,declaration["diameter_mm"],
                                   declaration["E_mpa"]*1000.,declaration["nu"])
    if flex!=link["end_flexibility"]:
        fail("stored shaft compliance differs from analytic properties")
    a,b,u,v=(np.asarray(x,dtype=float) for x in (top,bottom,upper_wrench,lower_wrench))
    if any(x.shape!=(6,) or not np.isfinite(x).all() for x in (a,b,u,v)):
        fail("complete finite shaft action and motion data required")
    delta=np.asarray(link["axis_point_mm"])-np.asarray(link["contact_mm"])
    if not np.allclose(delta,[0.,0.,link["length_mm"]],atol=1e-8,rtol=0.):
        fail("vertical prismatic shaft datum required")
    g=-link["weight_kn"]*weight_factor
    force=u[:3]+v[:3]-[0.,0.,g]
    moment=u[3:]+v[3:]+np.cross([0.,0.,L],u[:3])
    if not np.allclose(np.r_[force,moment],0.,atol=1e-6,rtol=0.):
        fail("shaft force or moment equilibrium differs")
    expected=np.asarray(relative_end_motion(flex,(-u[:3]).tolist(),(-u[3:]).tolist(),g))
    observed=np.r_[a[:3]-b[:3]-np.cross(b[3:],[0.,0.,L]),a[3:]-b[3:]]
    residual=observed-expected
    if not np.allclose(observed,expected,rtol=1e-7,atol=1e-9):
        fail("independent analytic shaft end motion differs")
    return {"actual_relative_m_rad":observed.tolist(),"analytical_relative_m_rad":expected.tolist(),
            "residual_m_rad":residual.tolist(),"force_moment_residual_kn_knm":np.r_[force,moment].tolist(),
            "within_numerical_bound":True}


def calculate(raw, report, physical):
    """Real per-link resistance records from exact current canonical frame."""
    if (report["source_sha256"]!=digest(raw)
            or physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"])):
        fail("current physical source required")
    supports={v["bearing_id"]:v["bearing_link"] for v in raw["supports"]}
    links=report["bearing_links"]
    states=physical["qualification_support_states"]
    checks=physical["link_checks"]
    contacts=physical["contact_checks"]
    if not links or not set(links)==set(supports)==set(states)==set(checks)==set(contacts):
        fail("actual complete shaft and receiving interface inventory required")
    policy=raw.get("calculated_local_interface_resistance",{}).get("link_rating",POLICY)
    validate_policy(policy)
    with_head="solid_head_stock" in policy
    if with_head:
        hubs=report["solid_bearing_hubs"]["hubs"]
        by_column={h["column_id"]:h for h in hubs}
        declared=raw["solid_bearing_hubs"]["by_column"]
        columns={report["bearing_nodes"][bid]["column_id"] for bid in links}
        if len(by_column)!=len(hubs) or set(by_column)!=set(declared) or set(declared)!=columns:
            fail("complete actual solid head inventory required")
    results={}
    combos=raw["load_combinations"]
    for bid,link in sorted(links.items()):
        declaration=supports[bid]
        shaft=shaft_capacities(declaration,link["length_mm"])
        lower=lower_weld_capacities(declaration,contacts[bid]["basis"])
        if set(checks[bid])!=set(states[bid]) or set(checks[bid])!=set(combos):
            fail("complete actual simultaneous case inventory required")
        nid=report["bearing_nodes"][bid]["node_id"]
        idx=physical["ports_by_node"][nid].index(nid+":SHAFT")
        if with_head:
            cid=report["bearing_nodes"][bid]["column_id"]
            hub=by_column[cid]
            if hub["node_id"]!=nid:
                fail("solid head identity differs from actual shaft")
            upper=upper_weld_capacities(declaration,hub,declared[cid],link["axis_point_mm"],policy)
            expected={p.split(":",1)[1] for p in physical["ports_by_node"][nid] if not p.endswith(":SHAFT")}
            details=[d for d in raw["connection_end_details"] if d["point_mm"]==hub["point_mm"]]
            if (len(details)!=len(expected) or {d["member_id"] for d in details}!=expected
                    or any(not 0.<d["fillet_weld_group"]["weaker_part_fu_mpa"]<=policy["solid_head_stock"]["fu_mpa"]
                           for d in details)):
                fail("actual head member welds exceed weaker stock strength or have missing ends")
        rows={}
        for case,row in sorted(checks[bid].items()):
            uw,lw=(row[end]["action_kn_knm"] for end in ("upper","lower"))
            section=max(interaction(uw,shaft),interaction(lw,shaft))
            weld=interaction(lw,lower)
            if not (math.isclose(section,row["shaft_utilization_upper_bound"],rel_tol=1e-12,abs_tol=1e-12)
                    and math.isclose(weld,row["lower"]["weld"]["utilization_upper_bound"],rel_tol=1e-12,abs_tol=1e-12)):
                fail("resistance interaction differs from canonical Civil kernels")
            n=max(0.,uw[2],-lw[2])
            exempt=shaft["relative_slenderness"]<=.2 or n<=shaft["local_buckling_exemption_compression_kn"]
            upper_motion=(np.asarray(physical["joint_actions"][nid][case]["port_motion_mm_100rad"][idx])*
                          [.001,.001,.001,.01,.01,.01]).tolist()
            motion=end_motion(declaration,link,upper_motion,states[bid][case]["contact_motion_m_rad"],
                              uw,lw,combos[case].get(link["case"],0.))
            rows[case]={"shaft_section_utilization":section,"lower_weld_utilization":weld,
                        "compression_utilization":n/shaft["buckling_resistance_kn"],
                        "local_buckling_exemption":exempt,"end_motion":motion,
                        "shaft_section_status":"FAIL" if section>1. or n>shaft["buckling_resistance_kn"]
                            else "PASS" if exempt else "INCOMPLETE",
                        "lower_weld_status":"PASS" if weld<=1. else "FAIL"}
            if with_head:
                u=interaction(uw,upper)
                if (not math.isclose(u,row["upper"]["weld"]["utilization_upper_bound"],rel_tol=1e-12,abs_tol=1e-12)
                        or row["upper_weld_landing"]!=upper["landing"]):
                    fail("upper weld resistance or landing differs from canonical replay")
                rows[case].update(upper_weld_utilization=u,upper_weld_status="PASS" if u<=1. else "FAIL")
        results[bid]={"shaft":shaft,"lower_weld":lower,"cases":rows,
                      "unverified":["upper_receiver_material_and_strength","upper_weld_applicability",
                          "lower_receiving_plate_and_support_load_path","actual_global_restraint_and_design_load_basis"],
                      "assembly_status":"FAIL" if any(r["shaft_section_status"]=="FAIL" or r["lower_weld_status"]=="FAIL"
                                                      for r in rows.values()) else "INCOMPLETE"}
        if with_head:
            results[bid]["upper_weld"]=upper
            results[bid]["unverified"][0:2]=["upper_receiver_strength_fracture_and_through_thickness_applicability"]
            if any(r["upper_weld_status"]=="FAIL" for r in rows.values()):
                results[bid]["assembly_status"]="FAIL"
    return {"schema":SCHEMA,"scope":"calculated_nominal_component_resistance_not_full_assembly_rating",
            "policy":deepcopy(policy),"source_sha256":physical_source_digest(raw),
            "response_sha256":digest(physical),"links":results,
            "full_assembly_ratings":0,"capacity_approval":False}

def plate_bottom_wrench(top, thickness_mm):
    """Transport the SAME applied top wrench to the varied plate bottom."""
    v=np.asarray(top,dtype=float)
    if (v.shape!=(6,) or not np.isfinite(v).all()
            or type(thickness_mm) not in (int,float)
            or not math.isfinite(thickness_mm) or thickness_mm<=0.):
        fail("finite top wrench and positive plate thickness required")
    m=v[3:]+np.cross([0.,0.,thickness_mm/1000.],v[:3])
    return {"force_kn":v[:3].tolist(),"moment_knm":m.tolist()}


def review_lower_receiver_plates(raw, report, physical, *, on_bearing=None):
    """Source-bound lower receiver thickness sensitivity at fixed top actions.

    Evaluate the declared minimum/nominal/maximum thicknesses on both
    existing elastic solid meshes. This is NOT an interval stress bound:
    contact branches, stress concentration, stiffness redistribution,
    actual eccentricity and independently applicable loads remain open.
    This on-demand review does not rewrite a saved frame or issue ratings.
    """
    from app.services.calculators.roof_embedded_plate_fem import flexible_plate_contact_cases
    from app.services.calculators.roof_multiport_qualification import current_design_qualification

    q=report["multiport_qualification"]
    design=current_design_qualification(q)
    if (report["source_sha256"]!=digest(raw)
            or physical!=report["multiport_reanalysis"]
            or physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"])
            or design is None or design["physical_response_sha256"]!=digest(physical)):
        fail("current source-bound physical response required")
    supports={v["bearing_id"]:v["bearing_link"] for v in raw["supports"]}
    if (not supports or len(supports)!=len(raw["supports"])
            or set(supports)!=set(report["bearing_links"])
            or set(supports)!=set(physical["contact_checks"])
            or set(supports)!=set(physical["qualification_support_states"])
            or set(supports)!=set(physical["contact_demands"])):
        fail("complete actual plate/link inventory required")
    cases=set(raw["load_combinations"])
    if not cases:
        fail("complete physical load cases required")
    results={}
    for bid,link in sorted(supports.items()):
        seat=report["bearing_contact_demands"][bid]["seat_footprint"]["embedded_plate"]
        fit=seat["anchor_fit"]
        calc=physical["contact_checks"][bid]
        basis=calc["basis"]
        if (calc["schema"]!="scaffold.roof_embedded_anchor_contact_calculation/3"
                or basis["plate_mm"]!=fit["plate_mm"]
                or set(calc["cases"])!=cases
                or set(physical["qualification_support_states"][bid])!=cases
                or set(physical["contact_demands"][bid])!=cases):
            fail("actual receiving plate and complete case data required")
        mat=lower_weld_capacities(link,basis)
        lo,hi=mat["plate_thickness_bounds_mm"]
        pw,pd,t=fit["plate_mm"]
        if not 0.<lo<=t<=hi:
            fail("actual nominal plate outside declared thickness range")
        if (seat["top_centroid_mm"]!=report["bearing_links"][bid]["contact_mm"]
                or not np.allclose(np.asarray(seat["top_centroid_mm"])-
                                   np.asarray(seat["bottom_centroid_mm"]),[0.,0.,t],
                                   rtol=0.,atol=1e-8)):
            fail("receiving plate datums differ from physical link")
        states=physical["qualification_support_states"][bid]
        actions={c:states[c]["top_actions_kn_knm"] for c in sorted(cases)}
        factors={c:raw["load_combinations"][c].get("SELF_WEIGHT",0.) for c in sorted(cases)}
        for c,w in actions.items():
            actual=physical["contact_demands"][bid][c]
            expected=plate_bottom_wrench(w,t)
            if (not np.allclose(expected["force_kn"]+expected["moment_knm"],
                                actual["force_kn"]+actual["moment_knm"],rtol=1e-8,atol=2e-7)
                    or factors[c]!=calc["cases"][c]["flexible_plate_check"]["plate_weight_factor"]):
                fail("nominal plate wrench or own-weight factor differs")
        by_thickness={}
        for sample in sorted({lo,t,hi}):
            sampled_fit=deepcopy(fit)
            sampled_fit["plate_mm"]=[pw,pd,sample]
            demands={c:plate_bottom_wrench(w,sample) for c,w in actions.items()}
            solved=flexible_plate_contact_cases(basis,sampled_fit,link,demands,factors)
            rows={}
            for c,row in solved.items():
                fy=row["plate_yield_limit_mpa"]
                coarse=row["coarse_plate_elastic_vm_corner_bound_mpa"]
                fine=row["plate_elastic_vm_corner_bound_mpa"]
                if (fy!=mat["parent_materials"][1]["fy_mpa"]
                        or not all(math.isfinite(v) and v>=0. for v in (coarse,fine))):
                    fail("sampled plate material or stress result differs")
                u=max(coarse,fine)/fy
                if sample==t:
                    old=calc["cases"][c]["flexible_plate_check"]
                    if not all(math.isclose(row[k],old[k],rel_tol=1e-7,abs_tol=1e-7)
                               for k in ("plate_elastic_vm_corner_bound_mpa",
                                         "coarse_plate_elastic_vm_corner_bound_mpa",
                                         "plate_weight_kn")):
                        fail("nominal plate screen does not replay")
                rows[c]={"coarse_vm_mpa":coarse,"fine_vm_mpa":fine,
                         "yield_limit_mpa":fy,"utilization":u,
                         "bottom_wrench":demands[c],"plate_weight_kn":row["plate_weight_kn"]}
            if set(rows)!=cases:
                fail("complete sampled plate cases required")
            controlling=max(rows,key=lambda c:rows[c]["utilization"])
            by_thickness[str(sample)]={"thickness_mm":sample,"cases":rows,
                "maximum_utilization":rows[controlling]["utilization"],
                "governing_case":controlling}
        controlling=max(by_thickness,key=lambda k:by_thickness[k]["maximum_utilization"])
        u=by_thickness[controlling]["maximum_utilization"]
        results[bid]={"node_id":report["bearing_nodes"][bid]["node_id"],
                      "thickness_samples":by_thickness,
                      "maximum_utilization":u,"governing_thickness_mm":float(controlling),
                      "status":"PASS" if u<=1. else "FAIL",
                      "capacity_approval":False}
        if on_bearing is not None:
            on_bearing(bid,results[bid])
    return {"schema":"scaffold.roof_lower_receiver_plate_review/1",
            "scope":"fixed_top_wrench_discrete_thickness_samples_two_meshes_only",
            "frame_source_sha256":digest(raw),"physical_response_sha256":digest(physical),
            "load_basis_kind":design["load_basis_kind"],
            "load_basis_status":design["load_basis_status"],"items":results,
            "unverified":["continuous_thickness_interval","actual_footprint_offset_and_tilt",
                          "recoupled_frame_stiffness_and_actions","local_stress_convergence",
                          "actual_anchor_concrete_support_and_load_basis"],
            "capacity_approval":False,"assembly_rating":False}

def lateral_offset_interaction_bound(wrench, capacity, allowance_mm):
    """Bound fixed-wrench interaction for a lateral datum shift.

    M' = M - delta x F, with ||delta_xy|| <= allowance. This is an
    adverse triangle-inequality bound, not a recoupled frame solution.
    """
    nominal=interaction(wrench,capacity)
    if (type(allowance_mm) not in (int,float) or not math.isfinite(allowance_mm)
            or not 0.<=allowance_mm<=50.):
        fail("finite bounded lateral offset required")
    fx,fy,n,mx,my,t=wrench
    p=capacity["pure_resistances"]
    e=allowance_mm/1000.
    shear=math.hypot(fx,fy)
    bound=math.hypot(
        abs(n)/p["axial_kn"]+(math.hypot(mx,my)+e*abs(n))/p["bending_knm"],
        shear/p["shear_kn"]+(abs(t)+e*shear)/p["torsion_knm"])
    if not math.isfinite(bound) or not 0.<=nominal<=bound:
        fail("invalid lateral offset interaction")
    return bound


def review_fixed_wrench_offsets(raw,report):
    """Current source-bound V6 link comparison; no assembly rating."""
    from app.services.calculators.roof_multiport_qualification import current_design_qualification

    physical=report["multiport_reanalysis"]
    design=current_design_qualification(report["multiport_qualification"])
    local=report["calculated_local_interface_resistance"]["link_component_ratings"]
    fit=report["all_receiver_hubs"]["declared_lateral_link_fit"]
    if (design is None or report["source_sha256"]!=digest(raw)
            or physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"])
            or design["physical_response_sha256"]!=digest(physical)
            or local["source_sha256"]!=physical_source_digest(raw)
            or local["response_sha256"]!=digest(physical)
            or fit["schema"]!="scaffold.roof_declared_lateral_link_fit/1"
            or fit["capacity_approval"] is not False):
        fail("current source-bound link fit and response required")
    supports={v["bearing_id"]:v["bearing_link"] for v in raw["supports"]}
    links=local["links"]
    cases=set(raw["load_combinations"])
    if (not cases or not links or len(supports)!=len(raw["supports"])
            or not set(links)==set(supports)==set(fit["items"])==set(physical["link_checks"])
            ==set(report["bearing_links"])==set(report["bearing_nodes"])):
        fail("complete actual link and case inventory required")
    results={}
    for bid,r in sorted(links.items()):
        link=report["bearing_links"][bid]
        f=fit["items"][bid]
        declaration=supports[bid]
        e=declaration["lower_weld_position_allowance_mm"]
        # The canonical fit result retains the original declaration's tolerance;
        # the derived anchor fit summary intentionally does not copy it.
        ep=f["plate_placement_allowance_mm"]
        fit_check=design["items"]["bearing_link:"+bid]["calculated_checks"]["declared_lateral_assembly_fit"]
        if fit_check["evidence_sha256"]!=digest(f) or fit_check["status"]!="PASS":
            fail("lateral fit evidence differs from current design check")
        if (f["status"]!="PASS" or f["capacity_approval"] is not False
                or f["node_id"]!=report["bearing_nodes"][bid]["node_id"]
                or f["axis_point_mm"]!=link["axis_point_mm"] or f["contact_mm"]!=link["contact_mm"]
                or f["shaft_position_allowance_mm"]!=e
                or type(ep) not in (int,float) or not 0.<=ep<=25.
                or not set(r["cases"])==cases==set(physical["link_checks"][bid])):
            fail("actual fitted link datums and declared tolerances required")
        rows={}
        for case,a in sorted(physical["link_checks"][bid].items()):
            uw,lw=(a[end]["action_kn_knm"] for end in ("upper","lower"))
            before=r["cases"][case]
            for mode,ratio in (
                ("shaft_section",max(interaction(uw,r["shaft"]),interaction(lw,r["shaft"]))),
                ("upper_weld",interaction(uw,r["upper_weld"])),
                ("lower_weld",interaction(lw,r["lower_weld"]))):
                if not math.isclose(ratio,before[mode+"_utilization"],rel_tol=1e-12,abs_tol=1e-12):
                    fail("nominal interaction must replay before offset bound")
            rows[case]={
                "shaft_section":max(lateral_offset_interaction_bound(uw,r["shaft"],e),
                                    lateral_offset_interaction_bound(lw,r["shaft"],e)),
                "upper_weld":lateral_offset_interaction_bound(uw,r["upper_weld"],e),
                "lower_weld":lateral_offset_interaction_bound(lw,r["lower_weld"],e+ep)}
        maxima={k:{"utilization":max(v[k] for v in rows.values()),
                   "governing_case":max(rows,key=lambda c:rows[c][k])}
                for k in ("shaft_section","upper_weld","lower_weld")}
        results[bid]={"node_id":f["node_id"],"shaft_offset_mm":e,
                      "lower_offset_mm":e+ep,"cases":rows,"maxima":maxima,
                      "status":"PASS" if all(v["utilization"]<=1. for v in maxima.values()) else "FAIL"}
    return {"schema":"scaffold.roof_link_fixed_wrench_offset_review/1",
            "scope":"lateral_datum_transport_at_fixed_nominal_actions_only",
            "frame_source_sha256":digest(raw),"physical_response_sha256":digest(physical),
            "load_basis_kind":design["load_basis_kind"],"items":results,
            "unverified":["recoupled_actions_and_stiffness","actual_axial_and_angular_fit",
                          "receiving_body_offset_stress","applicable_design_loads"],
            "capacity_approval":False,"assembly_rating":False}
