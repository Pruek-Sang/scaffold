"""Declared two orthogonal U-bar candidate at an actual cast-in head.
Geometry and nominal splitting area, bond and bend screens only.
"""
from __future__ import annotations

import math
from typing import Any, NoReturn

import numpy as np
from scipy.spatial import cKDTree

from app.services.calculators.civil import (
    ec2_headed_anchor_splitting_area,
    ec2_rebar_anchorage,
    ec2_rebar_bend_check,
)


def _fail(message: str) -> NoReturn:
    raise ValueError("ROOF_ANCHOR_CALCULATION: splitting reinforcement " + message)


def _num(value: Any) -> float:
    if type(value) not in (int, float) or not 0. < value <= 10000.:
        _fail("finite positive bounded dimension required")
    return float(value)


def _path(x: float, z: float, r: float, end: float, swap: bool) -> np.ndarray:
    # Arc-length spacing <= 1 mm, including straight legs.
    def line(a, b):
        return np.linspace(a, b, math.ceil(math.dist(a, b))+1)

    n = math.ceil(math.pi*r/2)
    def arc(t, c):
        return np.column_stack((c+r*np.cos(t), np.zeros(len(t)), z+r+r*np.sin(t)))

    p = np.vstack((
        line([-x,0.,end],[-x,0.,z+r]),
        arc(np.linspace(math.pi,1.5*math.pi,n+1),-x+r)[1:],
        line([-x+r,0.,z],[x-r,0.,z])[1:],
        arc(np.linspace(-math.pi/2,0.,n+1),x-r)[1:],
        line([x,0.,z+r],[x,0.,end])[1:],
    ))
    return p[:,[1,0,2]] if swap else p


def splitting_reinforcement_geometry(source: Any, fit: dict[str, Any],
                                     layout: dict[str, Any]) -> dict[str, Any]:
    fields = {"schema","basis_ref","diameter_mm","mandrel_mm","halfspan_mm",
              "top_depths_mm","end_depth_mm","position_tolerance_mm",
              "load_transfer_end_depth_mm","fctd_mpa","fcd_mpa","ab_mm",
              "eta1","gamma_s","minimum_parallel_clearance_mm"}
    if (not isinstance(source,dict) or set(source)!=fields
            or source["schema"]!="scaffold.roof_orthogonal_splitting_ubars/1"
            or not isinstance(source["basis_ref"],str) or not source["basis_ref"].strip()
            or len(source["basis_ref"])>512):
        _fail("requires complete explicit U-bar source")
    v = {k:_num(source[k]) for k in fields-{"schema","basis_ref","top_depths_mm"}}
    depths = source["top_depths_mm"]
    if not isinstance(depths,list) or len(depths)!=2:
        _fail("requires two actual bar depths")
    z1,z2 = map(_num,depths)
    d,m,x,end,tol = (v[k] for k in ("diameter_mm","mandrel_mm","halfspan_mm",
                                      "end_depth_mm","position_tolerance_mm"))
    r = (m+d)/2
    transfer = v["load_transfer_end_depth_mm"]
    cw,cd,ch = fit["column_mm"]
    pt = fit["plate_mm"][2]
    if not (fit["plate_offset_mm"]==[0.,0.] and cw==cd
            and fit["status"]=="within_declared_geometry_bounds"
            and d<=16. and r<x<cw/2 and 0.<z1<z2
            and z2+r<transfer<end<=min(ch,3000.)
            and v["fctd_mpa"]<=1.2 and v["fcd_mpa"]<=25./1.5
            and v["eta1"]==.7 and 1.15<=v["gamma_s"]<=3.
            and v["minimum_parallel_clearance_mm"]>=max(25.,d)):
        _fail("outside centred C25/30 U-bar calculation domain")
    t=layout["tolerances_mm"]
    tg=fit["tie_geometry_mm"]
    world=t["cage_placement"]+tol
    stud_tol=t["stud_location"]+t["stud_straightness"]+t["plate_placement"]+world
    p,q=_path(x,z1,r,end,False),_path(x,z2,r,end,True)
    # Every curve point is within 0.5 mm arc length of a sample; subtract
    # 1 mm to obtain a lower bound on the continuous two-curve distance.
    dist=max(0.,float(cKDTree(p).query(q)[0].min())-1.)
    corner=fit["longitudinal_bars"]
    clearances={
        "stud_envelope_clearance_mm":min(abs(st["xy_mm"][i])-stud_tol-st["head_diameter_mm"]/2-d/2
                                          for st in fit["studs"] for i in (0,1)),
        "plate_clearance_mm":z1-world-d/2-pt,
        "surface_cover_mm":min(z1,cw/2-x,ch-end)-world-d/2,
        "orthogonal_u_clearance_mm":dist-d-2*math.sqrt(3)*tol,
        "closed_tie_clearance_mm":min(tg["centreline_half_spans"])-x-d/2-tg["diameter"]/2-math.sqrt(3)*tol,
        "longitudinal_bar_clearance_mm":min(abs(row["xy_mm"][i])-d/2-row["diameter_mm"]/2-tol
                                            for row in corner for i in (0,1)),
    }
    legs=np.array([[-x,0.],[x,0.],[0.,-x],[0.,x]])
    clearances["parallel_vertical_bar_spacing_mm"]=min(
        min(float(np.linalg.norm(a-b))-d-2*math.sqrt(2)*tol
            for i,a in enumerate(legs) for b in legs[i+1:]),
        min(float(np.linalg.norm(a-row["xy_mm"]))-d/2-row["diameter_mm"]/2-math.sqrt(2)*tol
            for a in legs for row in corner))
    limits=dict.fromkeys(clearances,float(layout["minimum_metal_clearance_mm"]))
    limits["surface_cover_mm"]=float(layout["cage"]["required_cover_mm"])
    limits["parallel_vertical_bar_spacing_mm"]=v["minimum_parallel_clearance_mm"]
    ab_limit=min(min(abs(row["xy_mm"][i])-tol for row in corner for i in (0,1))/2,
                 (dist-2*math.sqrt(3)*tol)/2,clearances["surface_cover_mm"]+d/2)
    failures=sorted(k for k in clearances if clearances[k]<limits[k])
    if v["ab_mm"]>ab_limit:
        failures.append("declared_bend_ab_exceeds_geometry_bound")
    available=end-transfer-2*tol
    if available<=0.:
        failures.append("no_straight_bond_length")
    lengths=[2*(end-z-r)+2*(x-r)+math.pi*r for z in (z1,z2)]
    return {"scope":"conditional_ubars_geometry_only","declaration":source.copy(),
            "geometry_clearances_mm":clearances,"geometry_limits_mm":limits,
            "geometry_failures":failures,"within_geometry_bounds":not failures,
            "bend_ab_upper_mm":ab_limit,"available_straight_length_mm":max(0.,available),
            "bar_area_mm2":math.pi*d*d/4,"centreline_lengths_mm":lengths,
            "steel_volume_mm3":sum(lengths)*math.pi*d*d/4,"capacity_approval":False}


def splitting_reinforcement_case(geometry: dict[str, Any], tension_kn: float,
                                  fyk_mpa: float) -> dict[str, Any]:
    s=geometry["declaration"]
    area=geometry["bar_area_mm2"]
    required=ec2_headed_anchor_splitting_area(tension_kn,fyk_mpa,s["gamma_s"])
    force=.5*tension_kn
    bond=ec2_rebar_anchorage(s["diameter_mm"],fyk_mpa/s["gamma_s"],s["fctd_mpa"],s["eta1"],
                            geometry["available_straight_length_mm"])
    bend=ec2_rebar_bend_check(s["diameter_mm"],s["mandrel_mm"],force,s["ab_mm"],s["fcd_mpa"])
    return {"scope":"conditional_splitting_area_bond_bend_only",
            "required_per_direction_mm2":required,"provided_per_direction_mm2":area,
            "steel_stress_mpa":force*1000/area,"steel_utilization":required/area,
            "straight_full_yield_anchorage":bond,"bend_check":bend,
            "within_component_bounds":bool(geometry["within_geometry_bounds"] and required<=area
                                            and bond["within_length"] and bend["within_bound"]),
            "splitting_verified":False,"capacity_approval":False}
