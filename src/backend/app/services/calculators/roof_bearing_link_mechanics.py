"""Static, shear-flexible circular bearing links using public beam elements.

A symmetric three-segment Euler-Bernoulli compliance representation exactly
reproduces the *linear Timoshenko end flexibility* of a prismatic circular
shaft under end wrenches and coaxial distributed self-weight. The segment
inertias are numerical parameters, never physical sections or capacities.
No private solver hooks. No weld, cap, anchor, or support rigidity approval.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np


def circular_end_flexibility(length_m: float, diameter_mm: float,
                             E_kn_m2: float, nu: float) -> dict[str, Any]:
    """Return the exact end-compliance representation in kN/m units."""
    if (not all(math.isfinite(x) for x in (length_m,diameter_mm,E_kn_m2,nu))
            or min(length_m,diameter_mm,E_kn_m2)<=0. or not -1.<nu<.5):
        raise ValueError("ROOF_LINK_FLEXIBILITY: finite positive isotropic shaft required")
    radius=diameter_mm/2000.
    area=math.pi*radius**2
    inertia=math.pi*radius**4/4.
    shear_modulus=E_kn_m2/(2*(1+nu))
    # Cowper 1966, solid circular section, static shear coefficient.
    kappa=6*(1+nu)/(7+6*nu)
    # Dimensionless shear contribution to second compliance moment.
    q=E_kn_m2*inertia/(kappa*shear_modulus*area*length_m**2)
    outer=1+16*q
    middle=1-16*q
    # The particular three-segment representation has a finite positive
    # domain. Do not cap q or substitute a negative bending stiffness.
    if not math.isfinite(q) or middle<=.05:
        raise ValueError("ROOF_LINK_FLEXIBILITY: shaft outside positive three-segment compliance domain")
    inv_ei=1/(E_kn_m2*inertia)
    return {
        "schema":"scaffold.roof_circular_link_end_flexibility/1",
        "scope":"linear_prismatic_shaft_end_flexibility_only",
        "basis_ref":"Cowper 1966 J Appl Mech 33(2) 335-340; DOI 10.1115/1.3625046; exact static end compliance",
        "shear_coefficient":kappa,
        "length_m":length_m,"diameter_mm":diameter_mm,
        "E_kn_m2":E_kn_m2,"G_kn_m2":shear_modulus,
        "area_m2":area,"inertia_m4":inertia,"torsion_m4":2*inertia,
        "shear_dimensionless":q,
        "segments":[
            {"fraction":.25,"bending_inertia_m4":inertia/outer},
            {"fraction":.5,"bending_inertia_m4":inertia/middle},
            {"fraction":.25,"bending_inertia_m4":inertia/outer},
        ],
        "compliance":{"transverse_m_kn":length_m**3*inv_ei/3+length_m/(kappa*shear_modulus*area),
                      "bending_coupling_m_knm":length_m**2*inv_ei/2,
                      "bending_rotation_rad_knm":length_m*inv_ei,
                      "axial_m_kn":length_m/(E_kn_m2*area),
                      "torsion_rad_knm":length_m/(shear_modulus*2*inertia)},
        "capacity_approval":False,
    }


def add_circular_link_segments(model: Any, *, name: str, upper: str, lower: str,
                               upper_mm: tuple[float,...], lower_mm: tuple[float,...],
                               density_kn_m3: float, nu: float,
                               flexibility: dict[str, Any]) -> list[Any]:
    """Use ordinary public nodes/members; leave actual mass and EA/GJ intact."""
    start,end=np.array(upper_mm,dtype=float)/1000,np.array(lower_mm,dtype=float)/1000
    if (not np.array_equal(start[:2],end[:2]) or start[2]<=end[2]
            or not math.isclose(float(start[2]-end[2]),flexibility["length_m"],rel_tol=1e-12,abs_tol=1e-12)):
        raise ValueError("ROOF_LINK_FLEXIBILITY: actual vertical interface datums required")
    model.add_material(name,E=flexibility["E_kn_m2"],G=flexibility["G_kn_m2"],
                       nu=nu,rho=density_kn_m3)
    ids=[upper]
    for i,fraction in enumerate((.25,.75)):
        key=f"{name}_INTERNAL_{i}"
        model.add_node(key,*(start+(end-start)*fraction))
        ids.append(key)
    ids.append(lower)
    elements=[]
    for i,segment in enumerate(flexibility["segments"]):
        key=f"{name}_SEGMENT_{i}"
        inertia=segment["bending_inertia_m4"]
        model.add_section(key,A=flexibility["area_m2"],Iy=inertia,Iz=inertia,J=flexibility["torsion_m4"])
        model.add_member(key,ids[i],ids[i+1],name,key)
        elements.append(model.members[key])
    return elements


def relative_end_motion(flexibility: dict[str, Any], top_force_kn: list[float],
                        top_moment_knm: list[float], gravity_force_kn: float) -> list[float]:
    """Analytic top relative to rigid motion of base, including axial weight.

    Top wrench acts ON the shaft, global Z up. Gravity is signed along Z.
    """
    f,m=np.asarray(top_force_kn,dtype=float),np.asarray(top_moment_knm,dtype=float)
    if (f.shape!=(3,) or m.shape!=(3,) or not np.isfinite(np.r_[f,m,gravity_force_kn]).all()):
        raise ValueError("ROOF_LINK_FLEXIBILITY: finite interface action required")
    c=flexibility["compliance"]
    z=np.array([0.,0.,1.])
    lateral=f.copy()
    lateral[2]=0.
    bending=m.copy()
    bending[2]=0.
    translation=c["transverse_m_kn"]*lateral+c["bending_coupling_m_knm"]*np.cross(bending,z)
    translation[2]=c["axial_m_kn"]*(f[2]+gravity_force_kn/2)
    rotation=c["bending_rotation_rad_knm"]*bending+c["bending_coupling_m_knm"]*np.cross(z,lateral)
    rotation[2]=c["torsion_rad_knm"]*m[2]
    return [float(v) for v in np.r_[translation,rotation]]


def circular_link_resistance_case(declaration: dict[str, Any], upper: list[float],
                                  lower: list[float], *, length_mm: float | None = None,
                                  lower_landing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Adapt physical end wrenches to the shared Civil component kernels.

    Both ends are actual shaft interfaces, not total column reactions.
    Under coaxial self-weight, prismatic section force/moment resultants
    vary affinely; the convex nominal stress bound is bounded by the two
    end bounds. This is not a 3D end-field or stability verification.
    """
    from app.services.calculators.civil import (
        annular_fillet_weld_check, circular_section_elastic_check,
    )

    basis = declaration["strength_basis"]
    if (not isinstance(basis, dict) or set(basis) != {"schema", "basis_ref", "fy_mpa", "gamma_m0", "welds"}
            or basis["schema"] != "scaffold.civil.circular_link_resistance_basis/1"
            or not isinstance(basis["basis_ref"], str) or not basis["basis_ref"].strip()
            or len(basis["basis_ref"]) > 1000
            or not isinstance(basis["welds"], dict) or set(basis["welds"]) != {"upper", "lower"}):
        raise ValueError("ROOF_LINK_RESISTANCE: complete declared strength and weld basis required")
    result: dict[str, Any] = {}
    for end, wrench in (("upper", upper), ("lower", lower)):
        weld = basis["welds"][end]
        if not isinstance(weld, dict) or set(weld) != {
                "throat_mm", "weaker_part_fu_mpa", "beta_w", "gamma_m2"}:
            raise ValueError("ROOF_LINK_RESISTANCE: explicit full-ring weld basis required")
        d = declaration["diameter_mm"]
        result[end] = {
            "action_kn_knm": wrench,
            "section": circular_section_elastic_check(
                d, basis["fy_mpa"], basis["gamma_m0"], declaration["nu"], wrench),
            "weld": annular_fillet_weld_check(d, weld["throat_mm"], weld["weaker_part_fu_mpa"],
                                            weld["beta_w"], weld["gamma_m2"], wrench),
        }
    result["shaft_utilization_upper_bound"] = max(
        result[end]["section"]["utilization_upper_bound"] for end in ("upper", "lower"))
    result["weld_utilization_upper_bound"] = max(
        result[end]["weld"]["utilization_upper_bound"] for end in ("upper", "lower"))
    result["within_component_bounds"] = all(
        result[end][component]["within_bound"] for end in ("upper", "lower")
        for component in ("section", "weld"))
    if "stability_basis" in declaration:
        from app.services.calculators.civil import circular_shaft_compression_buckling_check

        stability = declaration["stability_basis"]
        if (length_mm is None or not isinstance(stability, dict)
                or set(stability) != {"basis_ref", "effective_length_mm", "gamma_m1"}
                or not isinstance(stability["basis_ref"], str) or not stability["basis_ref"].strip()
                or lower_landing is None):
            raise ValueError("ROOF_LINK_RESISTANCE: explicit stability basis and actual lower weld landing required")
        # End actions are forces exerted BY the shaft. At the upper end,
        # positive Z is compression; at the lower end negative Z is compression.
        # Axial force varies affinely under the existing coaxial self-weight.
        compression = max(0., upper[2], -lower[2])
        check = circular_shaft_compression_buckling_check(
            declaration["diameter_mm"], length_mm, stability["effective_length_mm"],
            declaration["E_mpa"], basis["fy_mpa"], stability["gamma_m1"], compression,
        )
        result["shaft_buckling_check"] = {**check, "basis_ref": stability["basis_ref"]}
        result["lower_weld_landing"] = lower_landing
        result["within_component_bounds"] = bool(result["within_component_bounds"]
            and check["within_bound"] and lower_landing["within_bound"])
    return result


def lower_annular_weld_landing(declaration: dict[str, Any], corners_mm: Any,
                               contact_mm: tuple[float, ...]) -> dict[str, Any]:
    """Check actual lower plate footprint against the full equal-leg weld.
    
    Does not qualify the upper receiver, welding access, plate strength,
    concrete or structural support. An explicit positional allowance is
    required; no implied fabrication tolerance.
    """
    from shapely.geometry import Point, Polygon
    tolerance = declaration.get("lower_weld_position_allowance_mm")
    if tolerance is None or type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance < 0.:
        raise ValueError("ROOF_LINK_RESISTANCE: explicit nonnegative lower weld allowance required")
    polygon = Polygon([(p[0], p[1]) for p in corners_mm])
    centre = Point(contact_mm[:2])
    if not polygon.is_valid or polygon.area <= 0. or not polygon.covers(centre):
        raise ValueError("ROOF_LINK_RESISTANCE: actual lower weld centre must lie on its plate")
    strength = declaration.get("strength_basis")
    welds = strength.get("welds") if isinstance(strength, dict) else None
    lower = welds.get("lower") if isinstance(welds, dict) else None
    throat = lower.get("throat_mm") if isinstance(lower, dict) else None
    if throat is None or type(throat) not in (int, float) or not math.isfinite(throat) or throat <= 0.:
        raise ValueError("ROOF_LINK_RESISTANCE: explicit finite lower weld throat required")
    radius = declaration["diameter_mm"]/2.+math.sqrt(2.)*throat+tolerance
    distance = polygon.boundary.distance(centre)
    return {"scope": "lower_plate_plan_weld_landing_only",
            "available_radial_mm": distance, "required_radial_mm": radius,
            "margin_mm": distance-radius, "within_bound": distance >= radius,
            "capacity_approval": False}
