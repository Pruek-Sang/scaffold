"""First-order square RC stack cage sizing using actual multiport reactions.

The existing Lapin section comparison is retained, not promoted to a full
EC2 column design. Minimum longitudinal steel and transverse link detailing
use explicit EN1992-1-1:2004 recommended values (JRC EUR 26566, pp124-125).
A selected cage is a proposed detail, NOT proof of continuity or foundation.
"""
from __future__ import annotations

import math
from copy import deepcopy

from app.services.calculators.civil import lapin_rc_biaxial_screen
from app.services.calculators.roof_multiport_reanalysis import (
    digest,
    physical_source_digest,
)

SCHEMA = "scaffold.roof_rc_stack_cage_search/1"
REFERENCE = "JRC EUR 26566 EN (2014), pp124-125; EC2 2004 9.5.2-3 recommended values; Lapin section comparison"


def fail(message):
    raise ValueError("ROOF_RC_STACK_DESIGN: "+message)


def positive(value, name):
    if type(value) not in (float,int) or not math.isfinite(value) or value<=0.:
        fail("positive finite "+name+" required")
    return float(value)


def validate_policy(policy):
    fields={"schema","basis_ref","bar_catalog_mm","cover_mm","tie_diameter_mm",
            "tie_mandrel_mm","tie_spacing_mm","aggregate_mm"}
    if (not isinstance(policy,dict) or set(policy)!=fields or policy["schema"]!=SCHEMA
            or policy["basis_ref"]!=REFERENCE):
        fail("explicit bounded cage design policy required")
    bars=policy["bar_catalog_mm"]
    if (not isinstance(bars,list) or not bars or len(bars)>8
            or any(type(d) not in (int,float) or not 8.<=d<=32. for d in bars)
            or len(set(bars))!=len(bars)):
        fail("distinct bounded longitudinal bar catalog required")
    cover,tie,mandrel,spacing,agg=[positive(policy[k],k) for k in
        ("cover_mm","tie_diameter_mm","tie_mandrel_mm","tie_spacing_mm","aggregate_mm")]
    if not (20.<=cover<=100. and 6.<=tie<=16. and mandrel>=4*tie
            and 25.<=spacing<=400. and 5.<=agg<=40.):
        fail("cover, tie geometry or aggregate outside proposed cage family")
    return deepcopy(policy)


def proposed_cage(width, diameter, policy):
    """Four bars each enclosed in rounded tie corners, actual nominal geometry."""
    b=positive(width,"column width")
    d=positive(diameter,"bar diameter")
    tie=policy["tie_diameter_mm"]
    r=(policy["tie_mandrel_mm"]+tie)/2
    half=b/2-policy["cover_mm"]-tie/2
    inside=r-tie/2-d/2
    a=half-r+inside/math.sqrt(2)
    if not (inside>=0. and half>=r and a>d/2):
        return None
    area=math.pi*d*d
    clearance=2*a-d
    if (clearance<max(d,policy["aggregate_mm"]+5.,20.)
            or tie<max(6.,d/4)
            or policy["tie_spacing_mm"]>.6*min(20*d,b,400.)
            or area>.04*b*b):
        return None
    return {"bar_diameter_mm":d,"bar_area_mm2":area,"bar_axis_cover_mm":b/2-a,
            "bar_centres_mm":[[x,y] for x in (-a,a) for y in (-a,a)],
            "tie_diameter_mm":tie,"tie_mandrel_mm":policy["tie_mandrel_mm"],
            "tie_spacing_mm":policy["tie_spacing_mm"],"nominal_cover_mm":policy["cover_mm"],
            "clear_bar_spacing_mm":clearance}


def section_samples(actions, length, *, recess_depth_mm=0., removed_weight_kn=0., gross_weight_kn=None):
    """Physical first-order field including the actual plate recess load break."""
    if (not math.isfinite(recess_depth_mm) or not 0.<=recess_depth_mm<length
            or not math.isfinite(removed_weight_kn) or removed_weight_kn<0.
            or (recess_depth_mm==0. and removed_weight_kn!=0.)):
        fail("valid actual recess geometry and weight required")
    ends=actions["end_forces_on_member_kn_knm"]
    if (not isinstance(ends,list) or len(ends)!=2
            or any(len(v)!=6 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v)
                   for v in ends)):
        fail("complete actual global end wrenches required")
    top,bottom=ends
    a=[-top[2],top[3],top[4]]
    b=[bottom[2],-bottom[3],-bottom[4]]
    gross=b[0]-a[0]+removed_weight_kn
    if gross_weight_kn is not None and (not math.isfinite(gross_weight_kn)
            or gross_weight_kn<0. or not math.isclose(gross,gross_weight_kn,rel_tol=1e-8,abs_tol=1e-7)):
        fail("actual axial end forces differ from gross minus recess weight")
    def field(t):
        deduction=removed_weight_kn*min(1.,t*length/recess_depth_mm) if recess_depth_mm else 0.
        return [a[0]+gross*t-deduction,*[(1-t)*a[i]+t*b[i] for i in (1,2)]]
    mid=actions["midsection_actions"]
    expected=[mid["compression_positive_kn"],*mid["global_moments_knm"][:2]]
    if (not math.isclose(mid["depth_from_head_mm"],length/2,abs_tol=1e-6)
            or any(not math.isclose(x,z,rel_tol=1e-8,abs_tol=1e-7)
                   for x,z in zip(field(.5),expected,strict=True))):
        fail("actual independent midpoint differs from piecewise axial and affine moment field")
    stations={0.,.5,1.}
    if recess_depth_mm:
        stations.add(recess_depth_mm/length)
    return [(t,expected if t==.5 else field(t)) for t in sorted(stations)]


def evaluate_cage(cage, column, actions, material):
    b,h,L=(column[k] for k in ("width_mm","depth_mm","height_mm"))
    if b!=h:
        fail("square column required for this four-bar family")
    fc,fy,ac,gc,gs=material
    rows={}
    min_steel=max(.002*b*h, .1*max(0.,max(v[0] for s in actions.values() for _,v in s))*1000/(fy/gs))
    for case,samples in actions.items():
        rows[case]=[]
        for t,(n,mx,my) in samples:
            # Use absolute moment with a minimum nominal eccentricity in both
            # principal directions; not a second-order or whole-member check.
            e=max(20.,b/30.)
            mx=max(abs(mx),max(n,0.)*e/1000.)
            my=max(abs(my),max(n,0.)*e/1000.)
            result=lapin_rc_biaxial_screen(n,mx,my,b,h,cage["bar_axis_cover_mm"],
                cage["bar_area_mm2"],fc,fy,ac,gc,gs)
            rows[case].append({"depth_mm":t*L,**result})
    flat=[r for values in rows.values() for r in values]
    return {"cage":cage,"required_minimum_steel_mm2":min_steel,
            "within_minimum_steel":min_steel<=cage["bar_area_mm2"]<=.04*b*h,
            "checks":rows,"maximum_utilization":max((r["utilization"] for r in flat
                if r["utilization"] is not None),default=None),
            "within_reference_checks":bool(min_steel<=cage["bar_area_mm2"]<=.04*b*h
                and all(r["within_reference_section_screen"] for r in flat))}


def screen_physical_stack(raw, report, physical, policy):
    """Select the least-area proposed lower cage from explicit candidate sizes."""
    policy=validate_policy(policy)
    if (report["source_sha256"]!=digest(raw)
            or physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"])):
        fail("actual frame and physical matrix response required")
    coupling=raw["coupled_plate_contacts"]
    rc=coupling["support_stack"]["rc_section_screen"]
    stacks=coupling["column_stacks"]
    states=physical["qualification_support_states"]
    if not stacks or set(stacks)!=set(states) or set(states)!=set(physical["contact_checks"]):
        fail("actual complete column-stack inventory required")
    cases=set(raw["load_combinations"])
    out={}
    for bid,chain in sorted(stacks.items()):
        if set(states[bid])!=cases:
            fail("complete physical simultaneous cases required")
        fit=physical["contact_checks"][bid]["basis"]["maximum_plate_thickness_geometry"]
        bars=fit["longitudinal_bars"]
        if len(bars)!=4 or len({r["diameter_mm"] for r in bars})!=1:
            fail("actual symmetric four-corner upper cage required")
        material=physical["contact_checks"][bid]["basis"]["declaration"]
        mat=(material["concrete_fck_mpa"],material["reinforcement_fyk_mpa"],
             rc["alpha_cc"],rc["gamma_c"],rc["gamma_s"])
        for i,col in enumerate(chain):
            cid=col["column_id"]
            if cid in out:
                fail("duplicate actual column")
            samples={}
            for case in sorted(cases):
                stack=states[bid][case]["column_stack_replay"]
                replay=stack["columns"]
                if [r["column_id"] for r in replay]!=[r["column_id"] for r in chain]:
                    fail("actual physical stack order differs")
                factor=stack["weight_factor"]
                rho=coupling["support_stack"]["unit_weight_kn_m3"]
                pwidth,pdepth,pt=physical["contact_checks"][bid]["basis"]["plate_mm"]
                depth=pt if i==0 else 0.
                removed=rho*pwidth*pdepth*depth*factor/1e9
                gross=rho*col["width_mm"]*col["depth_mm"]*col["height_mm"]*factor/1e9
                samples[case]=section_samples(replay[i],col["height_mm"],recess_depth_mm=depth,
                                               removed_weight_kn=removed,gross_weight_kn=gross)
            if i==0:
                d=bars[0]["diameter_mm"]
                a=abs(bars[0]["xy_mm"][0])
                if (fit["column_mm"]!=[col["width_mm"],col["depth_mm"],col["height_mm"]]
                        or {tuple(r["xy_mm"]) for r in bars}!={(x,y) for x in (-a,a) for y in (-a,a)}):
                    fail("actual upper cage source differs")
                cage={"bar_diameter_mm":d,"bar_area_mm2":math.pi*d*d,
                      "bar_axis_cover_mm":col["width_mm"]/2-a,
                      "bar_centres_mm":[r["xy_mm"] for r in bars],
                      "tie_diameter_mm":fit["tie_geometry_mm"]["diameter"],
                      "tie_spacing_mm":fit["tie_geometry_mm"]["spacing"]}
                selected=evaluate_cage(cage,col,samples,mat)
                trials=[]
            else:
                trials=[]
                for d in sorted(policy["bar_catalog_mm"]):
                    cage=proposed_cage(col["width_mm"],d,policy)
                    if cage is not None:
                        trials.append(evaluate_cage(cage,col,samples,mat))
                    if trials and trials[-1]["within_reference_checks"]:
                        break
                selected=next((r for r in trials if r["within_reference_checks"]),None)
            out[cid]={"bearing_id":bid,"position":"upper" if i==0 else "lower",
                      "column_mm":[col["width_mm"],col["depth_mm"],col["height_mm"]],
                      "selected":selected,"trials":trials}
    return {"schema":SCHEMA,"basis_ref":REFERENCE,"physical_source_sha256":physical_source_digest(raw),
            "physical_response_sha256":digest(physical),"columns":out,
            "all_within_reference_checks":all(v["selected"] is not None and
                v["selected"]["within_reference_checks"] for v in out.values()),
            "unverified":["section_reference_not_independent_design_resistance","end_bar_development",
                "column_transition_and_foundation","other_building_actions","shear_and_torsion",
                "cracked_stiffness_and_second_order","crack_control","rebar_mass_and_recoupling"],
            "capacity_approval":False}


def prepare_stack_cage_profile(snapshot, profile, policy):
    from app.services.calculators.roof_framing_draft import propose_roof_framing

    policy=validate_policy(policy)
    candidate=deepcopy(profile)
    g=candidate["gravity_analysis"]
    matrices=g.pop("multiport_joint_stiffness_by_roof",None)
    catalog=g.pop("multiport_qualification_catalog",None)
    if not matrices or catalog!=[]:
        fail("complete unrated physical candidate required")
    def frames():
        return {r["id"]:r["properties"]["frame_analysis"] for r in
                propose_roof_framing(snapshot,candidate)["ancillary_geometry"]["roof_planes"]}
    before=frames()
    rc=g["coupled_plate_contacts"]["support_stack"]["rc_section_screen"]
    if "cage_search" in rc:
        fail("cage search already declared")
    rc["cage_search"]=policy
    after=frames()
    if set(before)!=set(after) or set(before)!=set(matrices):
        fail("roof inventory changed")
    for rid,raw in after.items():
        restored=deepcopy(raw)
        restored["coupled_plate_contacts"]["support_stack"]["rc_section_screen"].pop("cage_search")
        if (physical_source_digest(restored)!=physical_source_digest(before[rid])
                or matrices[rid]["physical_source_sha256"]!=physical_source_digest(before[rid])):
            fail("physical geometry or original binding changed")
        matrices[rid]["physical_source_sha256"]=physical_source_digest(raw)
    g["multiport_joint_stiffness_by_roof"]=matrices
    g["multiport_qualification_catalog"]=[]
    return candidate
