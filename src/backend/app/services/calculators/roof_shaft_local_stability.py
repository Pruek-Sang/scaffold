"""Independent conservative local Timoshenko shaft buckling bound.

For a perturbation of the shaft with its lower port motion removed, the
rotation theta vanishes at z=0. Poincare gives ||theta|| <= 2L/pi ||theta'||.
Writing v'=theta+gamma and applying weighted Cauchy-Schwarz gives
||v'||^2 <= (4L^2/(pi^2 EI)+1/(kGA))*integral(EI theta'^2+kGA gamma^2).
With a nonnegative compressive force bounded everywhere by Nmax, this
proves a lower bound on the local flexural critical load. It is valid also
for zero-motion perturbations at both ports; no favorable upper restraint
is needed. It does not bound a mechanism involving moving/rotating ports,
global sway, weld end fields, concrete or support instability.

This is a code-owned analytical resistance verification, not a demand-fitted
effective length, numerical refinement or construction certificate.
"""
from __future__ import annotations

import math

from app.services.calculators.roof_bearing_link_mechanics import circular_end_flexibility
from app.services.calculators.roof_calculated_link_rating import shaft_capacities
from app.services.calculators.roof_multiport_reanalysis import digest

SCHEMA = "scaffold.roof_local_shaft_stability_bound/1"
BASIS = ("Timoshenko elastic energy; one-end-zero rotation Poincare and "
         "weighted Cauchy-Schwarz; EN1993-1-1:2005 6.3.1.2(4) local-mode exemption")


def fail(message):
    raise ValueError("ROOF_LOCAL_SHAFT_STABILITY: "+message)


def lower_critical_bound(diameter_mm, length_mm, E_mpa, nu):
    vals=(diameter_mm,length_mm,E_mpa,nu)
    if (any(type(x) not in (int,float) or not math.isfinite(x) for x in vals)
            or min(vals[:3])<=0. or not 0.<=nu<.5):
        fail("positive finite prismatic circular elastic geometry required")
    flex=circular_end_flexibility(length_mm/1000.,diameter_mm,E_mpa*1000.,nu)
    area=flex["area_m2"]
    inertia=flex["inertia_m4"]
    ei=flex["E_kn_m2"]*inertia
    kga=flex["shear_coefficient"]*flex["G_kn_m2"]*area
    euler=math.pi**2*ei/(4.*flex["length_m"]**2)
    bound=1./(1./euler+1./kga)
    if not math.isfinite(bound) or not 0.<bound<euler:
        fail("positive conservative shear-flexible critical bound required")
    return {"critical_lower_bound_kn":bound,"euler_cantilever_kn":euler,
            "shear_rigidity_kn":kga,"length_mm":length_mm,"diameter_mm":diameter_mm,
            "E_mpa":E_mpa,"nu":nu,"local_mode":"relative_shaft_deformation_lower_port_rotation_zero"}


def check_case(declaration, length_mm, row, weight_kn, factor):
    cap=shaft_capacities(declaration,length_mm)
    bound=lower_critical_bound(declaration["diameter_mm"],length_mm,
                               declaration["E_mpa"],declaration["nu"])
    if (type(weight_kn) not in (float,int) or not math.isfinite(weight_kn)
            or weight_kn<0. or type(factor) not in (float,int)
            or not math.isfinite(factor) or factor<0.):
        fail("actual shaft self-weight and combination factor required")
    upper=row["upper"]["action_kn_knm"]
    lower=row["lower"]["action_kn_knm"]
    if any(not isinstance(w,list) or len(w)!=6 or any(
            type(v) not in (float,int) or not math.isfinite(v) for v in w) for w in (upper,lower)):
        fail("actual simultaneous end wrenches required")
    L=length_mm/1000.
    # Forces exerted BY the shaft. Verify affine internal force distribution
    # under only coaxial gravity; no assumed unreported lateral line load.
    eq=[upper[i]+lower[i]+(weight_kn*factor if i==2 else 0.) for i in range(3)]
    eq += [upper[3]+lower[3]-L*upper[1],
           upper[4]+lower[4]+L*upper[0],upper[5]+lower[5]]
    if max(map(abs,eq))>1e-6:
        fail("shaft equilibrium differs from actual coaxial self-weight")
    from app.services.calculators.roof_calculated_link_rating import interaction
    u=max(interaction(upper,cap),interaction(lower,cap))
    if not math.isclose(u,row["shaft_utilization_upper_bound"],rel_tol=1e-12,abs_tol=1e-12):
        fail("section resistance differs from canonical current physical check")
    n=max(0.,upper[2],-lower[2])
    ratio=n/bound["critical_lower_bound_kn"]
    # This is a sufficient, not necessary, condition for the code's local
    # exemption. A non-exempt case needs a more complete stability method.
    exempt=ratio<=.04
    return {"compression_kn":n,"compression_to_local_critical_lower_bound":ratio,
            "section_utilization":u,"local_buckling_exempt":exempt,
            "force_moment_equilibrium_residual_kn_knm":eq,
            "status":"FAIL" if u>1. else "PASS" if exempt else "INCOMPLETE"}


def calculate(raw,report,physical):
    from app.services.calculators.roof_multiport_reanalysis import physical_source_digest
    if (report["source_sha256"]!=digest(raw)
            or physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"])
            or raw["multiport_joint_stiffness"]["physical_source_sha256"]!=physical_source_digest(raw)):
        fail("exact actual frame, matrix and current physical result required")
    declarations={v["bearing_id"]:v["bearing_link"] for v in raw["supports"]}
    links=report["bearing_links"]
    checks=physical["link_checks"]
    cases=raw["load_combinations"]
    if not links or not cases or len(declarations)!=len(raw["supports"]):
        fail("complete actual shaft inventory required")
    if set(links)!=set(declarations) or set(links)!=set(checks):
        fail("complete actual shaft inventory required")
    items={}
    for bid,link in sorted(links.items()):
        d=declarations[bid]
        L=link["length_mm"]
        flex=circular_end_flexibility(L/1000.,d["diameter_mm"],d["E_mpa"]*1000.,d["nu"])
        if (flex!=link["end_flexibility"]
                or link["section"]["diameter_mm"]!=d["diameter_mm"]
                or set(checks[bid])!=set(cases)
                or link["case"]!="SELF_WEIGHT"):
            fail("actual prismatic shaft geometry, flexibility and load inventory required")
        a,b=link["axis_point_mm"],link["contact_mm"]
        if len(a)!=3 or len(b)!=3 or a[:2]!=b[:2] or not math.isclose(a[2]-b[2],L,abs_tol=1e-8,rel_tol=0.):
            fail("actual vertical shaft datums required")
        mass=flex["area_m2"]*flex["length_m"]*d["density_kn_m3"]
        if not math.isclose(mass,link["weight_kn"],rel_tol=1e-10,abs_tol=1e-10):
            fail("actual shaft gravity ledger differs")
        bounds=lower_critical_bound(d["diameter_mm"],L,d["E_mpa"],d["nu"])
        rows={c:check_case(d,L,v,mass,cases[c].get(link["case"],0.)) for c,v in sorted(checks[bid].items())}
        statuses={v["status"] for v in rows.values()}
        items[bid]={"geometry":bounds,"cases":rows,"status":"FAIL" if "FAIL" in statuses else
                    "PASS" if statuses=={"PASS"} else "INCOMPLETE",
                    "max_compression_ratio":max(v["compression_to_local_critical_lower_bound"] for v in rows.values()),
                    "max_section_utilization":max(v["section_utilization"] for v in rows.values())}
    return {"schema":SCHEMA,"basis_ref":BASIS,"frame_source_sha256":digest(raw),
            "physical_response_sha256":digest(physical),"items":items,
            "scope":"local_prismatic_shaft_section_and_relative_flexural_stability_only",
            "unverified":["global_restraint_and_sway","material_toughness_and_weld_end_fields",
                          "receiver_plate_strength_and_assembly_fit","applicable_project_load_basis"],
            "capacity_approval":False}
