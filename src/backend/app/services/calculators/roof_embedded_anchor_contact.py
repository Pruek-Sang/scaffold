"""Source-bound preliminary concrete contact calculations, not a head rating.

Restricted to a centred square cast-in plate with four equal headed
anchors, a declared cracked-concrete trial, rigid plane compatibility and
zero friction. EN 1992-4:2018 7.2.1.4 cone equations, 7.2.1.7 splitting
reinforcement demand, 7.2.1.8 blow-out applicability, 7.2.2.4 pry-out,
7.2.2.5 embedded plate applicability. No concrete edge resistance,
splitting crack-width verification, real plate rigidity or certified
support stiffness is inferred. The fit source and demand stay bound to
the existing bearing and report. Never an issued rating or approval.
"""
from __future__ import annotations

import math
from itertools import combinations
from typing import Any, NoReturn

import numpy as np
from shapely.geometry import box
from shapely.ops import unary_union


def _fail(message: str) -> NoReturn:
    raise ValueError("ROOF_ANCHOR_CALCULATION: " + message)


def _positive(value: Any, key: str) -> float:
    if type(value) not in (int, float):
        _fail(key + ": explicit finite positive value required")
    try:
        n = float(value)
    except OverflowError:
        _fail(key + ": finite value required")
    if not math.isfinite(n) or n <= 0.:
        _fail(key + ": finite positive value required")
    return n


def _bounds(value: Any, nominal: float, key: str) -> list[float]:
    if not isinstance(value, list) or len(value) != 2:
        _fail(key + ": explicit lower and upper fabrication bounds required")
    lo, hi = [_positive(v, key) for v in value]
    if not lo <= nominal <= hi:
        _fail(key + ": nominal dimension must lie in the bounds")
    return [lo, hi]


def anchor_calculation_basis(source: Any, fit: dict[str, Any],
                             layout: dict[str, Any]) -> dict[str, Any]:
    """Bind assumptions and applicability to actual source geometry.

    ETA values are used as a CONDITIONAL D10 W1-W5 comparison only.
    No declaration of product approval, verified material, or suitability.
    """
    fields = {"schema", "basis_ref", "head_thickness_mm", "head_thickness_bounds_mm",
              "plate_thickness_bounds_mm", "concrete_fck_mpa", "concrete_E_mpa",
              "anchor_E_mpa", "reinforcement_fyk_mpa"}
    flexible = isinstance(source, dict) and source.get("schema") == "scaffold.roof_embedded_anchor_calculation/3"
    if flexible:
        fields.add("flexible_plate")
        if "splitting_reinforcement" in source:
            fields.add("splitting_reinforcement")
        if "edge_tolerance_screen" in source:
            fields.add("edge_tolerance_screen")
            if source["edge_tolerance_screen"] != "aligned_grid_interval_v1":
                _fail("unsupported edge tolerance screen")
    if (not isinstance(source, dict) or set(source) != fields
            or source["schema"] not in ("scaffold.roof_embedded_anchor_calculation/1",
                                         "scaffold.roof_embedded_anchor_calculation/2",
                                         "scaffold.roof_embedded_anchor_calculation/3")):
        _fail("complete trial basis required")
    version2 = source["schema"] != "scaffold.roof_embedded_anchor_calculation/1"
    if flexible:
        from app.services.calculators.roof_embedded_plate_fem import (
            validate_plate_basis,
        )

        validate_plate_basis(source["flexible_plate"])
    reference = source["basis_ref"]
    if not isinstance(reference, str) or not reference.strip() or len(reference) > 512:
        _fail("explicit trial basis required")
    if fit["status"] != "within_declared_geometry_bounds":
        _fail("compatible declared anchor geometry required")
    width, depth, height = fit["column_mm"]
    pw, pd, pt = fit["plate_mm"]
    if (pw != pd or fit["plate_offset_mm"] != [0., 0.]
            or len(fit["studs"]) != 4 or any(row["shaft_diameter_mm"] != 10.
                                           for row in fit["studs"])):
        _fail("only centred square plate and four D10 anchors supported")
    if layout["stud_grid_mm"][0] != layout["stud_grid_mm"][1]:
        _fail("only square anchor grid supported")
    head = _positive(source["head_thickness_mm"], "head thickness")
    hb = _bounds(source["head_thickness_bounds_mm"], head, "head thickness")
    pb = _bounds(source["plate_thickness_bounds_mm"], pt, "plate thickness")
    fck = _positive(source["concrete_fck_mpa"], "fck")
    ec = _positive(source["concrete_E_mpa"], "concrete E")
    es = _positive(source["anchor_E_mpa"], "anchor E")
    fyk = _positive(source["reinforcement_fyk_mpa"], "reinforcement fyk")
    if fck != 25. or not 0. < fyk <= 600. or es <= ec:
        _fail("only declared cracked C25/30 and conventional reinforcement modulus scope")
    if any(row["head_diameter_mm"] < 19. for row in fit["studs"]):
        _fail("D10 comparison requires declared head envelope at least nominal 19 mm")
    total = float(layout["total_depth_mm"])
    dt = float(layout["tolerances_mm"]["total_depth"])
    # Total depth is from the flush top to the far head face, whereas
    # effective embedment is measured to the load-bearing head face.
    hef = total-head
    lo, hi = total-dt-hb[1], total+dt-hb[0]
    if not pb[1] < lo <= hef <= hi < height:
        _fail("effective anchor embedment must extend beyond the actual plate")
    edge = float(fit["minimum_axis_edge_mm"])
    # No formula extrapolation: near-edge applicability requires strict
    # inequality across the declared tolerance bounds.
    near_edge = edge <= max(10*hi,60*10.)
    edge_domain = not near_edge or pb[1] < .25*lo
    blowout_required = edge <= .5*hi
    spacing_ok = fit["minimum_axis_spacing_mm"] >= 4*10.
    maximum_plate_fit = None
    if version2:
        from app.services.calculators.roof_embedded_anchor_fit import (
            assess_embedded_anchor_fit,
        )

        maximum_plate_fit = assess_embedded_anchor_fit(
            layout, column_mm=(width,depth,height), plate_mm=(pw,pd,pb[1]),
            plate_offset_mm=fit["plate_offset_mm"],
        )
        if maximum_plate_fit["status"] != "within_declared_geometry_bounds":
            _fail("maximum plate thickness has a declared anchor/cage geometry shortfall")
    splitting = None
    if "splitting_reinforcement" in source:
        assert maximum_plate_fit is not None
        from app.services.calculators.roof_splitting_reinforcement import (
            splitting_reinforcement_geometry,
        )

        splitting = splitting_reinforcement_geometry(source["splitting_reinforcement"], maximum_plate_fit, layout)
    edge_interval = None
    if "edge_tolerance_screen" in source:
        from app.services.calculators.civil import ec2_aligned_edge_interval_bound

        if width != depth or not edge_domain or not spacing_ok:
            _fail("edge interval requires a square head in the verified edge formula domain")
        tol = layout["tolerances_mm"]
        try:
            edge_interval = ec2_aligned_edge_interval_bound(
                width, height, float(layout["stud_grid_mm"][0]), 10.,
                float(tol["stud_location"])+float(tol["stud_straightness"]),
                float(tol["plate_placement"]), lo, hi, fck)
        except ValueError as exc:
            if not str(exc).startswith("CIVIL_RESISTANCE:"):
                raise
            _fail(str(exc))
        if not math.isclose(edge_interval["minimum_lateral_edge_mm"], edge, abs_tol=1e-8):
            _fail("edge tolerance bound differs from actual fit")
    return {
        "schema": f"scaffold.roof_embedded_anchor_calculation_basis/{3 if flexible else 2 if version2 else 1}",
        **({"edge_tolerance_geometry": edge_interval} if edge_interval is not None else {}),
        **({"splitting_reinforcement_geometry": splitting} if splitting is not None else {}),
        **({"maximum_plate_thickness_geometry": maximum_plate_fit} if version2 else {}),
        "scope": "conditional_cracked_concrete_nominal_calculation_not_issued_product",
        "declaration": source.copy(), "column_mm": [width,depth,height], "plate_mm": [pw,pd,pt],
        "hef_nominal_mm": hef, "hef_bounds_mm": [lo,hi],
        "near_edge": near_edge, "edge_formula_thickness_limit_mm": .25*lo,
        "edge_formula_geometry_domain": bool(edge_domain and spacing_ok),
        "blowout_verification_required": blowout_required,
        "material_reference": "ETA-16/0430 2026-02-18 Annex A2/C1/C2, D10 conditional comparison",
        "standard_reference": "EN 1992-4:2018 7.2.1.4, 7.2.1.7, 7.2.1.8, 7.2.2.4, 7.2.2.5",
        "capacity_approval": False,
    }


def _strain_row(point: np.ndarray) -> np.ndarray:
    return np.array([1.,point[1],-point[0]])


_RECT = [np.array(p) for p in ((-1.,-1.),(1.,-1.),(1.,1.),(-1.,1.))]


def _compressed_integral(eps: np.ndarray, half: float) -> tuple[np.ndarray,float]:
    polygon = []
    for a,b in zip(_RECT,_RECT[1:]+_RECT[:1],strict=True):
        fa,fb = float(_strain_row(a)@eps),float(_strain_row(b)@eps)
        if fa <= 0.:
            polygon.append(a)
        if (fa<0.<fb) or (fb<0.<fa):
            polygon.append(a+(b-a)*fa/(fa-fb))
    gram = np.zeros((3,3))
    area = 0.
    for i in range(1,len(polygon)-1):
        a,b,c = polygon[0],polygon[i],polygon[i+1]
        v,w = b-a,c-a
        ar = abs(float(v[0]*w[1]-v[1]*w[0]))/2*half**2
        area += ar
        for x,y,z in ((2/3,1/6,1/6),(1/6,2/3,1/6),(1/6,1/6,2/3)):
            r = _strain_row(x*a+y*b+z*c)
            gram += ar/3*np.outer(r,r)
    return gram,area


def _distribute(force: Any, moment: Any, xy: np.ndarray, half: float,
                ec: float, es: float, *, anchor_axial_rigidity_n: float | None = None) -> dict[str, Any]:
    """Exact piecewise strain equilibrium under the stated rigid hypothesis."""
    f, m = np.asarray(force,dtype=float), np.asarray(moment,dtype=float)
    if f.shape != (3,) or m.shape != (3,) or not np.isfinite(np.r_[f,m]).all():
        _fail("finite signed roof contact wrench required")
    a = np.array([_strain_row(p/half) for p in xy])
    s = (es*math.pi*10.**2/4. if anchor_axial_rigidity_n is None
         else _positive(anchor_axial_rigidity_n, "anchor axial rigidity"))
    target = np.array([f[2]*1000,m[0]*1e6/half,m[1]*1e6/half])

    def response(eps: np.ndarray) -> tuple[np.ndarray,np.ndarray,float,np.ndarray,np.ndarray,float]:
        gram,area = _compressed_integral(eps,half)
        strain = a@eps
        t = s*np.maximum(strain,0.)
        c = ec*gram@eps
        k = ec*gram+s*a[strain>0].T@a[strain>0]
        return c+a.T@t,k,float(.5*(ec*eps@gram@eps+s*np.sum(np.maximum(strain,0.)**2))),c,t,area

    eps = np.linalg.solve(ec*np.diag([4*half**2,4*half**2/3,4*half**2/3])+s*a.T@a,target)
    for iteration in range(100):
        r,k,energy,*_ = response(eps)
        residual = r-target
        if np.linalg.norm(residual,np.inf) <= 1e-6:
            break
        try:
            step = np.linalg.solve(k,-residual)
        except np.linalg.LinAlgError:
            _fail("singular unilateral strain equilibrium")
        slope = float(residual@step)
        if slope >= 0.:
            _fail("non-descent unilateral equilibrium")
        for j in range(50):
            alpha = .5**j
            trial = eps+alpha*step
            if response(trial)[2]-target@trial <= energy-target@eps+1e-4*alpha*slope+1e-11:
                break
        else:
            _fail("unilateral equilibrium line search failed")
        eps = trial
    else:
        _fail("unilateral equilibrium did not converge")
    r,_,energy,c,t,area = response(eps)
    shear = f[:2]/4+m[2]*1000*np.column_stack((-xy[:,1],xy[:,0]))/float(np.sum(xy**2))
    residual = np.r_[r-target, (shear.sum(axis=0)-f[:2])*1000,
                     np.sum(xy[:,0]*shear[:,1]-xy[:,1]*shear[:,0])-m[2]*1000]
    if (not np.isfinite(residual).all() or max(abs(residual)) > 1e-6
            or not math.isclose(2*energy,float(eps@target),abs_tol=1e-9,rel_tol=1e-8)
            or min(t)<0 or c[0]>1e-7):
        _fail("unilateral equilibrium or energy check failed")
    return {
        "anchor_tensions_kn": (t/1000).tolist(), "anchor_shears_kn": shear.tolist(),
        "concrete_compression_kn": float(-c[0]/1000),
        "compression_area_mm2": area,
        "peak_concrete_compression_mpa": max(0.,*(-ec*float(_strain_row(p)@eps) for p in _RECT)),
        "equilibrium_residual_scaled": residual.tolist(), "iterations": iteration+1,
    }


def cone_group(xy: np.ndarray, tensions_kn: np.ndarray, column_mm: list[float],
               hef_mm: float, *, fck_mpa: float=25., worst_eccentricity: bool=False,
               cone_factor: float=8.9, gamma_mc: float=1.5) -> dict[str, Any]:
    """Nominal cone projection; no beneficial moment or rebar credit."""
    n0 = _positive(cone_factor, "cone factor")*math.sqrt(_positive(fck_mpa,"fck"))*_positive(hef_mm,"hef")**1.5/1000.
    return _projected_tension_group(xy,tensions_kn,column_mm,hef_mm,1.5*hef_mm,n0,
                                    gamma_mc=gamma_mc,worst_eccentricity=worst_eccentricity)


def _projected_tension_group(xy: np.ndarray, tensions_kn: np.ndarray, column_mm: list[float],
                             hef_mm: float, radius: float, n0: float, *,
                             gamma_mc: float, worst_eccentricity: bool=False,
                             thickness_factor: float=1.) -> dict[str, Any]:
    """Nominal projected concrete cone, no beneficial moment/rebar credit.

    Input xy contains exactly the anchors considered in the failure body.
    Tension magnitudes are separate from resistance. Optional eccentricity
    bound encloses every possible weighted centroid of the selected group.
    """
    if xy.ndim != 2 or xy.shape[1] != 2 or not 1 <= len(xy) <= 4 or tensions_kn.shape != (len(xy),):
        _fail("one to four explicit anchors and tensions required")
    if not np.isfinite(xy).all() or not np.isfinite(tensions_kn).all() or np.any(tensions_kn < 0):
        _fail("finite nonnegative tension actions required")
    hw,hd = column_mm[0]/2,column_mm[1]/2
    c = float(min(np.min(hw-abs(xy[:,0])),np.min(hd-abs(xy[:,1]))))
    if c<=0 or hef_mm<=0 or tensions_kn.sum()<=0:
        _fail("valid concrete cone geometry and nonzero group action required")
    radius = _positive(radius,"critical projection radius")
    n0 = _positive(n0,"unbounded characteristic tension resistance")
    gamma_mc = _positive(gamma_mc,"concrete partial factor")
    if gamma_mc < 1.:
        _fail("concrete partial factor below one")
    if np.ptp(xy,axis=0).max() > 2*radius:
        _fail("nonoverlapping groups require separate concrete failure analysis")
    domain = box(-hw,-hd,hw,hd)
    ac = float(unary_union([box(x-radius,y-radius,x+radius,y+radius).intersection(domain)
                           for x,y in xy]).area)
    ac0 = (2*radius)**2
    if worst_eccentricity:
        ecc = np.max(abs(xy-xy.mean(axis=0)),axis=0)
    else:
        ecc = abs(np.average(xy,axis=0,weights=tensions_kn)-xy.mean(axis=0))
    psi_s = min(1.,.7+.3*c/radius)
    psi_re = min(1.,.5+hef_mm/200.)
    psi_ec = float(np.prod(1/(1+ecc/radius)))
    nrk = n0*ac/ac0*psi_s*psi_re*psi_ec*thickness_factor
    nrd = nrk/gamma_mc
    if not math.isfinite(nrd) or nrd<=0.:
        _fail("invalid cone resistance")
    demand = float(tensions_kn.sum())
    return {"projected_area_mm2": ac,"reference_area_mm2": ac0,"minimum_edge_mm": c,
            "eccentricity_mm": ecc.tolist(),"psi_s": psi_s,"psi_re": psi_re,"psi_ec": psi_ec,
            "psi_m": 1.,"characteristic_kn": nrk,"design_kn": nrd,
            "demand_kn": demand,"utilization": demand/nrd}



def _edge_failure_bounds(basis: dict[str, Any], xy: np.ndarray,
                         shear: np.ndarray, opposing: bool, *, flexible: bool = False,
                         diameter_mm: float=10., gamma_mc: float=1.5) -> dict[str, Any] | None:
    """Nominal geometry, conservative shear allocation to the nearest row.

    EN 1992-4:2018 6.2.2.2, Fig. 6.5 and 7.2.2.5 Eq. 7.40-7.47.
    The full perpendicular component towards the edge is allocated to
    the closest pair, the parallel component is shared by all four.
    Absolute torsion contributions prevent beneficial cancellation.
    No directional, reinforcement or narrow-member resistance uplift.
    Not a tolerance-bound demand or actual plate-rigidity verification.
    """
    if not basis["edge_formula_geometry_domain"]:
        return None
    sizes=np.array(basis["column_mm"][:2],dtype=float)
    h=float(basis["column_mm"][2])
    fck=float(basis["declaration"]["concrete_fck_mpa"])
    lf=min(float(basis["hef_nominal_mm"]),12*diameter_mm)
    total=shear.sum(axis=0)
    torsion=shear-total/4.
    checks={}
    for axis in (0,1):
        parallel=1-axis
        for sign in (-1.,1.):
            signed=sign*xy[:,axis]
            near=np.flatnonzero(signed==signed.max())
            if len(near)!=2:
                _fail("edge calculation requires an aligned nearest anchor pair")
            c1=float(sizes[axis]/2-signed.max())
            lateral=xy[near,parallel]
            c2=float(sizes[parallel]/2-max(abs(lateral)))
            spacing=float(np.ptp(lateral))
            if min(c1,c2,spacing,h,lf)<=0. or spacing>3*c1:
                _fail("edge calculation requires an overlapping nearest pair")
            outward=max(0.,float(sign*total[axis]))
            normal=outward/2+abs(torsion[near,axis])
            tangent=abs(float(total[parallel]))/4+abs(torsion[near,parallel])
            demand=float(np.hypot(normal,tangent).sum())
            if flexible:
                # Do not presume the elastic plate distributes the direct
                # shear equally. Bound the entire outward and absolute
                # parallel action, without cancellation, by a single
                # weakest nearest-row anchor as well as the group.
                normal=np.maximum(0.,sign*shear[:,axis])
                tangent=abs(shear[:,parallel])
                demand=float(normal.sum()+tangent.sum())
            # The projected edge rectangle is clipped by the real side
            # edges and member depth; nominal nearest-pair projections
            # overlap in the explicitly checked domain.
            left=max(-sizes[parallel]/2,float(lateral.min())-1.5*c1)
            right=min(sizes[parallel]/2,float(lateral.max())+1.5*c1)
            area=float((right-left)*min(h,1.5*c1))
            area0=4.5*c1*c1
            alpha=.1*math.sqrt(lf/c1)
            beta=.1*(diameter_mm/c1)**.2
            v0=1.7*diameter_mm**alpha*lf**beta*math.sqrt(fck)*c1**1.5/1000.
            psi_s=min(1.,.7+.3*c2/(1.5*c1))
            # Retain 1 rather than beneficial correction for a thin member.
            psi_h=1.
            # No credit for favorable shear angle and no credit for an
            # optimistically centered resultant. This bounds eccentricity
            # of positive same-edge actions from the closest pair.
            psi_ec=1./(1.+spacing/(3*c1))
            torsion_factor=.8 if opposing else 1.
            design=v0*(area/area0)*psi_s*psi_h*psi_ec*torsion_factor/gamma_mc
            extra={}
            if flexible:
                single_area=min(
                    (min(sizes[parallel]/2,float(pos)+1.5*c1)
                     -max(-sizes[parallel]/2,float(pos)-1.5*c1))*min(h,1.5*c1)
                    for pos in lateral)
                single_design=v0*(single_area/area0)*psi_s*psi_h*torsion_factor/gamma_mc
                extra={"group_design_kn":design,"single_anchor_design_kn":single_design,
                       "single_anchor_projected_area_mm2":single_area,
                       "action_allocation":"sum_absolute_parallel_and_positive_outward_all_anchors",
                       "action_anchor_indices":list(range(len(xy)))}
                design=min(design,single_design)
            if not math.isfinite(design) or design<=0.:
                _fail("invalid edge resistance")
            checks[("x","y")[axis]+("+" if sign>0 else "-")]={
                "scope":("nominal_flexible_plate_edge_absolute_action_bound" if flexible
                         else "nominal_edge_conservative_action_allocation"),
                **extra,
                "nearest_anchor_indices":near.tolist(),"c1_mm":c1,"c2_mm":c2,
                "projected_area_mm2":area,"reference_area_mm2":area0,
                "effective_length_mm":lf,"alpha":alpha,"beta":beta,
                "initial_characteristic_kn":v0,
                "psi_s":psi_s,"psi_h":psi_h,"psi_ec":psi_ec,
                "psi_alpha":1.,"psi_re":1.,"torsion_interaction_factor":torsion_factor,
                "per_anchor_normal_bound_kn":normal.tolist(),
                "per_anchor_parallel_bound_kn":tangent.tolist(),
                "demand_bound_kn":demand,"design_kn":design,"utilization":demand/design,
            }
    return checks


def _virtual_pryout(basis: dict[str, Any], xy: np.ndarray,
                    shear: np.ndarray, opposing: bool, *, pryout_factor: float=2.,
                    cone_factor: float=8.9, gamma_mc: float=1.5) -> list[dict[str, Any]]:
    """Opposing shear: divide the projected body at virtual mid-edges.

    EN 1992-4:2018 7.2.2.4(4), Figure 7.11. This version is restricted
    to four square-grid fasteners in a centred rectangular column.
    Concrete cone factors use physical edge distance; virtual boundaries
    restrict the projected area. No favorable supplementary reinforcement.
    """
    if not opposing:
        return []
    hw,hd=[float(v)/2 for v in basis["column_mm"][:2]]
    hef=float(basis["hef_nominal_mm"])
    radius=1.5*hef
    result=[]
    for i,(x,y) in enumerate(xy):
        demand=float(np.linalg.norm(shear[i]))
        if demand==0.:
            continue
        if x==0. or y==0.:
            _fail("virtual-edge check requires four square-grid anchors")
        cell=box(0. if x>0. else -hw,0. if y>0. else -hd,
                 hw if x>0. else 0.,hd if y>0. else 0.)
        projected=box(x-radius,y-radius,x+radius,y+radius).intersection(cell).area
        cone=cone_group(xy[i:i+1],np.array([demand]),basis["column_mm"],hef,
                        fck_mpa=float(basis["declaration"]["concrete_fck_mpa"]),
                        cone_factor=cone_factor,gamma_mc=gamma_mc)
        # Cone strength from the physical edge with the explicitly
        # reduced projection. k8=2 for this conditional ETA comparison.
        design=pryout_factor*float(cone["design_kn"])*float(projected)/float(cone["projected_area_mm2"])
        if not math.isfinite(design) or design<=0.:
            _fail("invalid virtual-edge pryout resistance")
        result.append({
            "anchor_index":i,"scope":"nominal_opposing_shear_virtual_edge",
            "projected_area_mm2":float(projected),
            "physical_projected_area_mm2":cone["projected_area_mm2"],
            "minimum_virtual_edge_mm":float(min(abs(x),abs(y))),
            "demand_kn":demand,"design_kn":design,"utilization":demand/design,
        })
    return result


def _extended_concrete_modes(basis: dict[str, Any], xy: np.ndarray,
                             rows: dict[str, Any]) -> list[str]:
    """Known nominal modes only: splitting and actual detail remain open."""
    gaps=[]
    for row in rows.values():
        shear=np.array(row["anchor_shears_kn"],dtype=float)
        opposing=bool(row["opposing_shear_requires_virtual_edge_check"])
        edges=_edge_failure_bounds(basis,xy,shear,opposing,
                                   flexible=basis["schema"]=="scaffold.roof_embedded_anchor_calculation_basis/3")
        virtual=_virtual_pryout(basis,xy,shear,opposing)
        row["edge_failure_checks"]=edges
        row["pryout_virtual_edge_checks"]=virtual
        row["known_concrete_interaction"]=None
        if edges is None:
            continue
        pryout=row["pryout_group"]
        pryout_ratio=max((v["utilization"] for v in virtual),default=0.)
        if pryout is not None:
            pryout_ratio=max(pryout_ratio,pryout["utilization"])
        beta_n=max(row["maximum_cone_utilization"],max(row["conditional_pullout_utilization"]))
        if "edge_tolerance_geometry" in basis:
            lower = basis["edge_tolerance_geometry"]["design_resistance_lower_kn"]
            # Demand is from the actual nominal flexible plate solution,
            # not an interval bound on redistribution under tolerances.
            ratios = {key: v["demand_bound_kn"]/lower for key,v in edges.items()}
            maximum = max(ratios.values())
            interaction_upper = beta_n**1.5+max(maximum,pryout_ratio)**1.5
            row["edge_tolerance_check"] = {
                "scope":"nominal_demand_vs_aligned_geometry_resistance_lower_bound",
                "per_edge_utilization":ratios,"maximum_utilization":maximum,
                "interaction_with_nominal_cone_pullout_pryout":interaction_upper,
                "within_component_bounds":maximum<=1. and interaction_upper<=1.,
                "demand_tolerance_verified":False,"capacity_approval":False}
        beta_v=max(pryout_ratio,max(v["utilization"] for v in edges.values()))
        interaction=beta_n**1.5+beta_v**1.5
        row["known_concrete_interaction"]={
            "scope":"known_nominal_modes_only_not_full_verification",
            "tension_ratio":beta_n,"shear_ratio":beta_v,
            "maximum_edge_ratio":max(v["utilization"] for v in edges.values()),
            "maximum_pryout_ratio":pryout_ratio,
            "interaction_1_5":interaction,
            "within_conservative_known_mode_screen":beta_n<=1. and beta_v<=1. and interaction<=1.,
        }
    if not basis["edge_formula_geometry_domain"]:
        gaps.append("edge_formula_outside_geometry_domain")
    else:
        gaps.append("edge_resistance_actual_detail_and_tolerance_qualification")
    return gaps


def assess_anchor_contact(basis: dict[str, Any], fit: dict[str, Any],
                          demands: dict[str, Any], *,
                          bearing_link: dict[str, Any] | None = None,
                          weight_factors: dict[str, float] | None = None) -> dict[str, Any]:
    """Compute actual roof-only contact action cases, with explicit gaps."""
    from app.services.calculators.civil import ec2_headed_anchor_splitting_area

    d = basis["declaration"]
    xy = np.array([a["xy_mm"] for a in fit["studs"]])
    half = fit["plate_mm"][0]/2
    hef = basis["hef_nominal_mm"]
    # Conditional product reference only. Not an issued capacity source.
    steel_n,steel_v,pullout = 35./1.54,21./1.29,31.*1.25/1.5
    flexible = basis["schema"] == "scaffold.roof_embedded_anchor_calculation_basis/3"
    plate_cases = {}
    if flexible:
        from app.services.calculators.roof_embedded_plate_fem import (
            flexible_plate_contact_cases,
        )

        if bearing_link is None or weight_factors is None:
            _fail("flexible plate requires the actual link and load-combination factors")
        plate_cases = flexible_plate_contact_cases(basis,fit,bearing_link,demands,weight_factors)
    rows = {}
    for case,action in sorted(demands.items()):
        rigid = _distribute(action["force_kn"],action["moment_knm"],xy,half,
                            d["concrete_E_mpa"],d["anchor_E_mpa"])
        if flexible:
            plate = plate_cases[case]
            r = {key:plate[key] for key in rigid}
        else:
            r = rigid
        t = np.array(r["anchor_tensions_kn"])
        v = np.array(r["anchor_shears_kn"])
        magnitudes = np.linalg.norm(v,axis=1)
        active = np.flatnonzero(t>0.).tolist()
        cone = []
        # Actual positive-tension groups; keep all subgroups as additional
        # nominal screens instead of hiding a controlling individual anchor.
        for count in range(1,len(active)+1):
            for group in combinations(active,count):
                ids = list(group)
                cone.append({"anchor_indices":ids,**cone_group(xy[ids],t[ids],basis["column_mm"],hef)})
        pryout = None
        opposing = any(float(v[i,k]*v[j,k])<0.
                       for i,j in combinations(range(4),2) for k in range(2))
        if float(magnitudes.sum())>0. and not opposing:
            shear_ids = np.flatnonzero(magnitudes>0.)
            p = cone_group(xy[shear_ids],magnitudes[shear_ids],basis["column_mm"],hef,worst_eccentricity=True)
            # ETA k8=2, no supplementary anchor reinforcement credited.
            pryout = {"scope":"same-direction group nominal conservative norm/eccentricity screen",
                       "design_kn":2*p["design_kn"],"demand_kn":float(magnitudes.sum()),
                       "utilization":float(magnitudes.sum())/(2*p["design_kn"])}
        rows[case] = {
            **r,
            **({"flexible_plate_check":plate_cases[case],"roof_only_rigid_reference":rigid} if flexible else {}),
            "cone_groups":cone,"maximum_cone_utilization":max((x["utilization"] for x in cone),default=0.),
            "conditional_steel_interaction": (t/steel_n+magnitudes/steel_v).tolist(),
            "conditional_pullout_utilization": (t/pullout).tolist(),
            "required_splitting_rebar_area_mm2": ec2_headed_anchor_splitting_area(float(t.sum()),d["reinforcement_fyk_mpa"],1.15),
            "splitting_verified": False,"pryout_group":pryout,
            "opposing_shear_requires_virtual_edge_check":opposing,
        }
    if "splitting_reinforcement_geometry" in basis:
        from app.services.calculators.roof_splitting_reinforcement import (
            splitting_reinforcement_case,
        )

        for row in rows.values():
            row["splitting_reinforcement_check"] = splitting_reinforcement_case(
                basis["splitting_reinforcement_geometry"], sum(row["anchor_tensions_kn"]),
                d["reinforcement_fyk_mpa"])
    gaps = ["actual_product_material_exposure_and_national_basis",
            "verified_plate_rigidity_and_contact_stiffness",
            "splitting_rebar_anchorage_and_crack_control",
            "actual_support_own_weight_and_column_load_path",
            "tolerance_bound_resistance_and_combined_concrete_actions",
            "concrete_edge_resistance" if basis["edge_formula_geometry_domain"] else "edge_formula_outside_geometry_domain"]
    if basis["blowout_verification_required"]:
        gaps.append("concrete_blowout_resistance")
    version2=basis["schema"] in ("scaffold.roof_embedded_anchor_calculation_basis/2",
                                  "scaffold.roof_embedded_anchor_calculation_basis/3")
    if flexible:
        gaps.remove("verified_plate_rigidity_and_contact_stiffness")
        gaps.extend(("verified_flexible_plate_springs_mesh_and_local_stress",
                     "stud_weld_lever_arm_and_actual_plate_concrete_interface",
                     "recoupled_full_support_and_assembly_stiffness"))
    if version2:
        # Only the new explicit source version acquires these additional
        # calculations. Previously frozen /1 reports are byte-stable.
        gaps.remove("concrete_edge_resistance" if basis["edge_formula_geometry_domain"]
                    else "edge_formula_outside_geometry_domain")
        gaps.extend(_extended_concrete_modes(basis,xy,rows))
    elif any(r["opposing_shear_requires_virtual_edge_check"] for r in rows.values()):
        gaps.append("pryout_opposing_shear_virtual_edges")
    if (version2 and basis["blowout_verification_required"]
            and "concrete_blowout_resistance" not in gaps):
        gaps.append("concrete_blowout_resistance")
    return {"schema":f"scaffold.roof_embedded_anchor_contact_calculation/{3 if flexible else 2 if version2 else 1}",
            "scope":("declared_elastic_spring_plate_and_conditional_concrete_components" if flexible
                     else "nominal_rigid_plane_roof_only_demands_and_conditional_concrete_components"),
            "basis":basis,"cases":rows,"unverified":gaps,
            "status":"incomplete","capacity_approval":False,"preliminary_source_complete":False}

def splitting_group(xy: np.ndarray, tensions_kn: np.ndarray, column_mm: list[float],
                    hef_mm: float, critical_radius_mm: float, hmin_mm: float,
                    characteristic_kn: float, *, gamma_mc: float) -> dict[str, Any]:
    """EN 1992-4:2018 7.2.1.7(2)c, (7.23)-(7.24).

    Actual product c_cr,sp and hmin, no supplementary reinforcement credit.
    The caller supplies N0_Rk,sp or the permitted conservative
    min(N_Rk,p, N0_Rk,c). Same projected geometry as the cone check.
    """
    hmin=_positive(hmin_mm,"splitting hmin")
    hef=_positive(hef_mm,"hef")
    radius=_positive(critical_radius_mm,"splitting critical radius")
    if len(column_mm)!=3:
        _fail("three positive concrete dimensions required")
    dimensions=[_positive(v,"concrete dimension") for v in column_mm]
    height=dimensions[2]
    if height<hmin:
        _fail("concrete thinner than product minimum")
    if not isinstance(xy,np.ndarray) or xy.ndim!=2 or xy.shape[1]!=2 or not 1<=len(xy)<=4:
        _fail("one to four explicit anchors required")
    c=float(min(np.min(dimensions[0]/2-abs(xy[:,0])),
                np.min(dimensions[1]/2-abs(xy[:,1]))))
    if not math.isfinite(c) or c<=0.:
        _fail("invalid splitting edge")
    psi_h=min((height/hmin)**(2/3),max(1.,((hef+1.5*c)/hmin)**(2/3)),2.)
    result=_projected_tension_group(xy,tensions_kn,dimensions,hef,radius,characteristic_kn,
                                    gamma_mc=gamma_mc,thickness_factor=psi_h)
    return {**result,"psi_h_sp":psi_h,"critical_radius_mm":radius,
            "unbounded_characteristic_kn":characteristic_kn,"product_hmin_mm":hmin}


def assess_screw_candidate(product: dict[str, Any], *, column_mm: list[float],
                           plate_mm: list[float], grid_mm: float, fck_mpa: float,
                           concrete_e_mpa: float, deformation_depth_mm: float,
                           demands_at_top: dict[str, Any], coordinate_tolerance_mm: float,
                           thickness_tolerance_mm: float) -> dict[str, Any]:
    """Conditional four-screw sizing on a centred square flush fixture.

    Product values must be transcribed from an actual assessed product
    row. No credit for splitting reinforcement, no favorable cone moment
    factor, no national-basis adoption or proof of screw/fixture/column
    compatibility. The prescribed common concrete strain depth and
    tabulated anchor secant are explicit trial hypotheses, not a measured
    support law. Never returns a contact rating.
    """
    import re

    fields={"reference","source_sha256","diameter_mm","nominal_embedment_mm","hef_mm",
            "minimum_thickness_mm","minimum_edge_mm","minimum_spacing_mm","maximum_fixture_mm",
            "maximum_hole_mm","cone_factor","splitting_radius_mm","installation_factor",
            "steel_tension_rk_kn","steel_shear_rk_kn","pullout_rk_kn","pryout_factor",
            "tension_reference_kn","tension_displacement_mm"}
    if not isinstance(product,dict) or set(product)!=fields:
        _fail("exact screw product row required")
    if (not isinstance(product["reference"],str) or not product["reference"].strip()
            or not isinstance(product["source_sha256"],str)
            or re.fullmatch("[0-9a-f]{64}",product["source_sha256"]) is None):
        _fail("product source required")
    p={k:_positive(v,k) for k,v in product.items() if k not in ("reference","source_sha256")}
    if len(column_mm)!=3 or len(plate_mm)!=3:
        _fail("three explicit column and plate dimensions")
    cw,cd,ch=(_positive(v,"column") for v in column_mm)
    pw,pd,pt=(_positive(v,"plate") for v in plate_mm)
    g=_positive(grid_mm,"grid")
    fck=_positive(fck_mpa,"concrete strength")
    ec=_positive(concrete_e_mpa,"concrete modulus")
    depth=_positive(deformation_depth_mm,"trial strain depth")
    for tolerance in (coordinate_tolerance_mm,thickness_tolerance_mm):
        if type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<0.:
            _fail("finite nonnegative tolerance required")
    tol=float(coordinate_tolerance_mm)
    tt=float(thickness_tolerance_mm)
    d=p["diameter_mm"]
    hef=p["hef_mm"]
    h=ch-pt-tt
    # Gross concrete top considered planar at underside in this trial.
    # The actual recess lip and fixture must be designed independently.
    edge=min(cw,cd)/2-g/2-tol
    spacing=g-2*tol
    if (cw!=cd or pw!=pd or pw>cw or pt<=tt or not 20.<=fck<=50.
            or p["installation_factor"]<1. or hef>=p["nominal_embedment_mm"]
            or p["splitting_radius_mm"]<1.5*hef
            or pt+tt>p["maximum_fixture_mm"] or h<p["minimum_thickness_mm"]
            or edge<p["minimum_edge_mm"] or spacing<p["minimum_spacing_mm"]
            or pw/2-g/2-tol<=p["maximum_hole_mm"]/2
            or spacing<4*d or pt+tt>=.25*hef):
        _fail("screw candidate outside declared geometry or edge formula domain")
    if g>3*(cw/2-g/2) or g>3*hef:
        _fail("screw candidate outside overlapping nominal group domain")
    if not isinstance(demands_at_top,dict) or not demands_at_top:
        _fail("all actual demand cases required")
    xy=np.array([[x*g/2,y*g/2] for x in (-1.,1.) for y in (-1.,1.)])
    gamma=1.5*p["installation_factor"]
    n0=p["cone_factor"]*math.sqrt(fck)*hef**1.5/1000.
    split0=min(n0,p["pullout_rk_kn"])
    rigidity=p["tension_reference_kn"]*1000/p["tension_displacement_mm"]*depth
    concrete=[cw,cd,h]
    basis={"edge_formula_geometry_domain":True,"column_mm":concrete,
           "declaration":{"concrete_fck_mpa":fck},"hef_nominal_mm":hef}
    cases={}
    for case,action in sorted(demands_at_top.items()):
        f=np.asarray(action["force_kn"],dtype=float)
        m=np.asarray(action["moment_knm"],dtype=float)
        if f.shape!=(3,) or m.shape!=(3,) or not np.isfinite(np.r_[f,m]).all():
            _fail("finite actual top wrench required")
        m=m+np.cross(np.array([0.,0.,pt/1000.]),f)
        r=_distribute(f,m,xy,pw/2,ec,1.,anchor_axial_rigidity_n=rigidity)
        t=np.array(r["anchor_tensions_kn"])
        shear=np.array(r["anchor_shears_kn"])
        v=np.linalg.norm(shear,axis=1)
        active=np.flatnonzero(t>0.).tolist()
        cones=[]
        splits=[]
        for count in range(1,len(active)+1):
            for group in combinations(active,count):
                indices=list(group)
                cones.append({"indices":indices,**cone_group(
                    xy[indices],t[indices],concrete,hef,fck_mpa=fck,
                    cone_factor=p["cone_factor"],gamma_mc=gamma)})
                splits.append({"indices":indices,**splitting_group(
                    xy[indices],t[indices],concrete,hef,p["splitting_radius_mm"],
                    p["minimum_thickness_mm"],split0,gamma_mc=gamma)})
        opposing=any(float(shear[i,k]*shear[j,k])<0.
                     for i,j in combinations(range(4),2) for k in range(2))
        edges=_edge_failure_bounds(basis,xy,shear,opposing,diameter_mm=d,gamma_mc=gamma)
        virtual=_virtual_pryout(basis,xy,shear,opposing,pryout_factor=p["pryout_factor"],
                                cone_factor=p["cone_factor"],gamma_mc=gamma)
        pry=max((a["utilization"] for a in virtual),default=0.)
        if not opposing and float(v.sum())>0.:
            shear_indices=np.flatnonzero(v>0.)
            c=cone_group(xy[shear_indices],v[shear_indices],concrete,hef,fck_mpa=fck,
                         worst_eccentricity=True,cone_factor=p["cone_factor"],gamma_mc=gamma)
            pry=float(v.sum())/(p["pryout_factor"]*c["design_kn"])
        beta_n=max(max((x["utilization"] for x in cones),default=0.),
                   max((x["utilization"] for x in splits),default=0.),
                   float(t.max())/(p["pullout_rk_kn"]/gamma))
        assert edges is not None
        beta_v=max(pry,max(x["utilization"] for x in edges.values()))
        steel=float(np.max(t/(p["steel_tension_rk_kn"]/1.4)+v/(p["steel_shear_rk_kn"]/1.5)))
        concrete_interaction=beta_n**1.5+beta_v**1.5
        cases[case]={**r,"bottom_force_kn":f.tolist(),"bottom_moment_knm":m.tolist(),
                     "cone_groups":cones,"splitting_groups":splits,"edge_checks":edges,
                     "pryout_ratio":pry,"steel_linear_ratio":steel,
                     "concrete_tension_ratio":beta_n,"concrete_shear_ratio":beta_v,
                     "concrete_interaction_1_5":concrete_interaction,
                     "within_nominal_anchor_screen":max(steel,beta_n,beta_v,concrete_interaction)<=1.}
    return {"schema":"scaffold.roof_screw_candidate_screen/1",
            "scope":"conditional_nominal_anchor_screen_not_fixture_or_assembly_design",
            "product":product.copy(),"geometry":{"column_mm":[cw,cd,ch],"plate_mm":[pw,pd,pt],
                "grid_mm":g,"minimum_axis_edge_mm":edge,"minimum_axis_spacing_mm":spacing,
                "coordinate_tolerance_mm":tol,"thickness_tolerance_mm":tt},
            "trial_material":{"fck_mpa":fck,"concrete_e_mpa":ec,"deformation_depth_mm":depth,
                "anchor_axial_rigidity_n":rigidity,"gamma_mc":gamma},
            "cases":cases,"all_nominal_anchor_checks_within_bounds":
                all(r["within_nominal_anchor_screen"] for r in cases.values()),
            "unverified":["actual_product_and_design_basis","hole_head_bearing_and_tool_clearance",
                "rebar_clearances_and_recess_concrete_failure_geometry",
                "plate_strength_rigidity_and_shear_transfer_without_lever_arm",
                "tolerance_bound_resistance_and_actual_contact_stiffness",
                "complete_load_basis_column_foundation_and_coupled_reanalysis"],
            "status":"incomplete","capacity_approval":False,"preliminary_source_complete":False}
