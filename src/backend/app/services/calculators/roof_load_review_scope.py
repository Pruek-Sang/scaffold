"""Reuse reviewed external loads without reissuing assembly resistance.

Scope is the actual single-roof enclosure, support geometry and unchanged
external load declaration. This is a provenance key, not an aerodynamic
method or a design load generator. Every candidate still solves anew.
"""
from __future__ import annotations

import math
from uuid import UUID

from shapely.geometry import Polygon

from app.services.calculators.roof_multiport_reanalysis import digest


def fail(message):
    raise ValueError("ROOF_LOAD_REVIEW_SCOPE: "+message)


def identity(v):
    if isinstance(v,UUID):
        v=str(v)
    if not isinstance(v,str) or not v.strip():
        fail("actual source identity required")
    return v


def number(v, *, positive=False):
    if type(v) not in (float,int) or not math.isfinite(v) or positive and v<=0.:
        fail("finite actual geometry required")
    return float(v)


def inventory(rows, key):
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):
        fail("complete actual geometry inventory required")
    out={identity(r[key]):r for r in rows}
    if len(out)!=len(rows):
        fail("ambiguous actual geometry identity")
    return out


def normalized_json(v):
    if isinstance(v,UUID):
        return str(v)
    if type(v) in (list,tuple):
        return [normalized_json(x) for x in v]
    if type(v) is dict:
        if any(type(k) is not str for k in v):
            fail("explicit source property keys required")
        return {k:normalized_json(x) for k,x in v.items()}
    if type(v) in (str,int,bool) or v is None:
        return v
    if type(v) is float:
        return number(v)
    fail("unsupported opening source property")


def load_scope_payload(plane, composition, raw):
    """Compute from canonical current geometry, never from saved PASS flags.

    Initially restricted to one actual roof and explicit single floor polygons.
    Multi-region floors or missing enclosure data require another reviewed path.
    The complete pressure/combination packet (including attachment stations)
    remains exact, as do all column positions and sizes. Only internal steel
    and anchor detailing that does not alter this scope can reuse the record.
    """
    try:
        roof_id=identity(plane["id"])
        roofs=inventory(composition["roof"]["planes"],"id")
        if set(roofs)!={roof_id} or raw["roof_plane_id"]!=roof_id:
            fail("one actual owning roof required")
        solved=plane["properties"]["solved_geometry"]
        roof=roofs[roof_id]
        if (roof["properties"]["solved_geometry"]!=solved
                or roof["material"]!=plane["material"]
                or raw["roof_normal_pressure_transfer"]["roof_geometry_sha256"]!=solved["geometry_sha256"]):
            fail("actual roof geometry differs")
        floors=inventory(composition["floors"],"floor_id")
        if not floors:
            fail("complete actual floor inventory required")
        result=[]
        for fid,floor in sorted(floors.items()):
            if not isinstance(floor["footprint"],list) or any(not isinstance(p,(list,tuple)) or len(p)!=2 for p in floor["footprint"]):
                fail("explicit two-dimensional floor footprint required")
            pts=[[number(p[0]),number(p[1])] for p in floor["footprint"]]
            plate=floor.get("floor_plate_source")
            if plate is not None:
                regions=plate["regions"]
                if len(regions)!=1 or regions[0]["holes_m"]:
                    fail("single explicit floor polygon required")
                if Polygon([[1000.*x,1000.*y] for x,y in regions[0]["exterior_m"]]).equals(Polygon(pts)) is False:
                    fail("floor plate differs from actual footprint")
            poly=Polygon(pts)
            if len(pts)<3 or not poly.is_valid or poly.area<=0.:
                fail("explicit actual single floor polygon required")
            # Keep actual polygon order and all wall/door/window geometry.
            # A missing wall list is not equivalent to an open building.
            walls=inventory(floor["wall_segments"],"id")
            openings=inventory(floor["openings"],"id")
            if not walls or not any(w["is_exterior"] is True for w in walls.values()):
                fail("explicit exterior wall source required")
            ws=[]
            for wid,w in sorted(walls.items()):
                if identity(w.get("floor_id",fid))!=fid or type(w["is_exterior"]) is not bool:
                    fail("wall belongs to a different floor")
                dims={k:number(w[k],positive=k in ("thickness_mm","height_mm")) for k in
                      ("start_x_mm","start_y_mm","end_x_mm","end_y_mm","thickness_mm","height_mm")}
                if (dims["start_x_mm"],dims["start_y_mm"])==(dims["end_x_mm"],dims["end_y_mm"]):
                    fail("zero wall length")
                ws.append({"id":wid,"is_exterior":w["is_exterior"],"wall_type_code":w.get("wall_type_code"),
                           "room_id":normalized_json(w.get("room_id")),
                           "adjacent_wall_segment_id":normalized_json(w.get("adjacent_wall_segment_id")),**dims})
            os=[]
            for oid,o in sorted(openings.items()):
                host=identity(o["host_wall_segment_id"])
                if identity(o.get("floor_id",fid))!=fid or host not in walls:
                    fail("opening host differs from actual floor walls")
                dims={k:number(o[k],positive=k in ("width_mm","height_mm")) for k in
                      ("width_mm","height_mm","sill_height_mm","position_along_wall_mm")}
                if min(dims["sill_height_mm"],dims["position_along_wall_mm"])<0.:
                    fail("invalid opening elevation or offset")
                os.append({"id":oid,"host":host,"opening_type":identity(o["opening_type"]),
                           "opening_subtype":o.get("opening_subtype"),
                           "swing_direction":o.get("swing_direction"),"swing_side":o.get("swing_side"),
                           "connects_to_room_id":normalized_json(o.get("connects_to_room_id")),
                           "properties":normalized_json(o.get("properties",{})),**dims})
            result.append({"floor_id":fid,"level_z_mm":number(floor["level_z_mm"]),
                           "slab_thickness_mm":number(floor["slab_thickness_mm"],positive=True),
                           "footprint":pts,"walls":ws,"openings":os})
        cols=[]
        for cid,c in sorted(inventory(composition["columns"],"id").items()):
            fid=identity(c["floor_id"])
            if fid not in floors:
                fail("column owning floor missing")
            cols.append({"id":cid,"floor_id":fid,**{k:number(c[k],positive=k in ("width_mm","depth_mm","height_mm"))
                        for k in ("x_mm","y_mm","width_mm","depth_mm","height_mm")}})
        if not cols:
            fail("actual support inventory required")
        floor_transfer = raw.get("coupled_plate_contacts", {}).get("support_stack", {}).get("floor_transfer")
        return {"schema":"scaffold.roof_load_review_scope/1","roof_id":roof_id,
                "roof_geometry":solved,"roof_material":identity(plane["material"]),
                "floors":result,"columns":cols,
                "pressure":raw["roof_normal_pressure_transfer"],
                "load_cases":raw["load_cases"],"combinations":raw["load_combinations"],
                "member_loads":raw["member_loads"],
                **({"floor_transfer": floor_transfer} if floor_transfer is not None else {})}
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("ROOF_LOAD_REVIEW_SCOPE: missing actual enclosure or load source") from exc


def load_scope(plane, composition, raw):
    """Exact existing portable review digest; unchanged archive contract."""
    return digest(load_scope_payload(plane,composition,raw))


def _wind_geometry(scope):
    return {key: scope[key] for key in ("roof_id", "roof_geometry", "roof_material", "floors", "columns")}


def wind_enclosure_geometry(plane, composition, raw):
    """Return the exact geometry used by the wind request and intake."""
    return _wind_geometry(load_scope_payload(plane, composition, raw))


def wind_enclosure_digest(plane, composition, raw):
    """Bind only the geometry in the wind request, regardless of pressure revision."""
    return digest(wind_enclosure_geometry(plane, composition, raw))


def project_wind_review_request(plane,composition,raw):
    """Export the exact geometry for a new external wind review.

    The current diagnostic load fingerprint is provenance only. Never copy
    a QA site or pressure coefficient into the requested project inputs.
    No archive record or design acceptance is issued by this function.
    """
    from copy import deepcopy
    from app.services.calculators.roof_wind_profile import (
        THAI_WIND_BASIS_SCHEMA, validate_frame_wind_basis,
    )

    scope=load_scope_payload(plane,composition,raw)
    pressure=scope["pressure"]
    packet=pressure["wind_design_basis"]
    if (packet["schema"]!=THAI_WIND_BASIS_SCHEMA
            or packet["basis_kind"]!="synthetic_qa"):
        fail("current diagnostic Thai V2 source required for new review request")
    validate_frame_wind_basis(plane,raw)
    geometry=deepcopy(_wind_geometry(scope))
    return {"schema":"scaffold.roof_project_wind_review_request/1",
            "status":"PENDING_EXTERNAL_REVIEW",
            "geometry":geometry,"geometry_sha256":digest(geometry),
            "diagnostic_load_scope_sha256":digest(scope),
            "diagnostic_frame_source_sha256":digest(raw),
            "declared_projected_vertical_kn_m2_by_case":deepcopy(pressure["projected_vertical_kn_m2_by_case"]),
            "attachment_stations_mm_by_member":deepcopy(pressure["stations_mm_by_member"]),
            "required_submission":{
                "site_ref":None,"coefficient_domain_ref":None,"ground_elevation_mm":None,
                "site":{"v50_m_s":None,"typhoon_factor":None,"importance":None,"terrain":None,
                        "building_height_m":None,"upstream_fetch_m":None,
                        "topography_pressure_multiplier":None},
                "cases":None,"service_combinations":None},
            "review_requirements":[
                "confirm actual site, ground datum, terrain and importance",
                "confirm applicability to the actual stepped enclosure and extended roof",
                "supply complete signed directional ULS and SLS zone cases for both roof surfaces",
                "confirm covering, equipment, roof use and other applicable actions",
                "confirm service combinations, ceiling and remaining serviceability obligations",
                "document applicable load and coefficient domain evidence for the new source"],
            "load_basis_qualified":False,"capacity_approval":False}


def draft_context(snapshot, supports):
    """Map the same actual snapshot wall/opening and floor-plate data as CAD."""
    from app.services.calculators.floor_plate_source import validate_floor_plate_sources

    plates=validate_floor_plate_sources(snapshot)
    if plates is None:
        fail("frozen actual floor plate source required")
    profiles={p["floor_id"]:p for p in plates}
    walls=inventory(snapshot["walls"],"id")
    openings=inventory(snapshot["openings"],"id")
    floors=[]
    for f in snapshot["floors"]:
        fid=identity(f["id"])
        regions=profiles[fid]["regions"]
        if len(regions)!=1 or regions[0]["holes_m"]:
            fail("single explicit floor polygon required")
        w=[{"id":k,"floor_id":fid,"is_exterior":r["is_exterior"],"wall_type_code":r["wall_type_code"],
            "room_id":r.get("room_id"),"adjacent_wall_segment_id":r.get("adjacent_wall_segment_id"),
            **{s+"_mm":1000.*r[s+"_m"] for s in ("start_x","start_y","end_x","end_y","height","thickness")}}
           for k,r in walls.items() if r["floor_id"]==fid]
        o=[{"id":k,"floor_id":fid,"host_wall_segment_id":r["wall_segment_id"],
            "opening_type":r["opening_type"],"opening_subtype":r["opening_subtype"],"properties":r["properties"],
            "swing_direction":r.get("swing_direction"),"swing_side":r.get("swing_side"),
            "connects_to_room_id":r.get("connects_to_room_id"),
            **{s+"_mm":1000.*r[s+"_m"] for s in ("width","height","sill_height","position_along_wall")}}
           for k,r in openings.items() if r["floor_id"]==fid]
        floors.append({"floor_id":fid,"level_z_mm":1000.*f["level_z_m"],
                       "slab_thickness_mm":1000.*f["slab_thickness_m"],
                       "footprint":[[1000.*x,1000.*y] for x,y in regions[0]["exterior_m"]],
                       "wall_segments":w,"openings":o})
    if set(profiles)!={f["floor_id"] for f in floors}:
        fail("actual floor plate inventory differs")
    if any(r["floor_id"] not in profiles for r in (*walls.values(),*openings.values())):
        fail("orphan wall or opening")
    return {**supports,"floors":floors,"roof":{"planes":snapshot["ancillary_geometry"]["roof_planes"]}}

# 50 kg/m2 at standard gravity (50 * 9.80665 / 1000).
# This is the ordinary roof minimum, not an occupied roof/deck criterion.
ROOF_LIVE_MIN_KN_M2=0.4903325


def review_preliminary_gravity(plane,raw,report):
    """Independent statics of the actual ordinary-roof gravity combination.

    Reconcile the projected surface load and every roof steel/plate/link
    weight with the current frame equilibrium. This is a bounded load-basis
    subcase, NOT project wind, full-building loading or a resistance approval.
    Permanent covering/equipment magnitudes remain declared assumptions.
    """
    import numpy as np
    from app.services.calculators.roof_normal_pressure_transfer import INSET_SCHEMAS
    from app.services.calculators.roof_wind_profile import (
        THAI_WIND_BASIS_SCHEMAS, thai_strength_rows, validate_frame_wind_basis,
    )

    source=raw["roof_normal_pressure_transfer"]
    packet=source["wind_design_basis"]
    if (packet["schema"] not in THAI_WIND_BASIS_SCHEMAS
            or source["schema"] not in INSET_SCHEMAS
            or report["source_sha256"]!=digest(raw)
            or report["roof_plane_id"]!=identity(plane["id"])
            or raw["roof_plane_id"]!=identity(plane["id"])
            or raw["member_loads"]):
        fail("current bounded cut-body and surface-only frame required")
    validate_frame_wind_basis(plane,raw)
    case="THAI7_GRAVITY"
    combo=thai_strength_rows(source,packet)[case]
    if raw["load_combinations"][case]!=combo:
        fail("ordinary roof gravity combination differs")
    solved=plane["properties"]["solved_geometry"]
    transfer=report["roof_normal_pressure_transfer"]
    vertical=source["projected_vertical_kn_m2_by_case"]
    if (source["roof_geometry_sha256"]!=solved["geometry_sha256"]
            or transfer["source_sha256"]!=digest(source)
            or transfer["roof_geometry_sha256"]!=solved["geometry_sha256"]
            or transfer["projected_vertical_kn_m2_by_case"]!=vertical):
        fail("current actual pressure transfer required")
    if -vertical["ROOF_LIVE"]<ROOF_LIVE_MIN_KN_M2:
        fail("declared ordinary roof live load is below clause 11 minimum")
    faces=[]
    for face in solved["faces"]:
        coords=face["vertices_mm"]
        poly=Polygon([[number(x)/1000.,number(y)/1000.] for x,y,z in coords])
        if (not poly.is_valid or poly.area<=0.
                or not math.isclose(poly.area,number(face["plan_area_m2"]),rel_tol=1e-10,abs_tol=1e-9)):
            fail("roof face projected area differs")
        faces.append(poly)
    from shapely.ops import unary_union

    area=math.fsum(poly.area for poly in faces)
    if not faces or not math.isclose(unary_union(faces).area,area,rel_tol=1e-10,abs_tol=1e-9):
        fail("actual roof projected faces must not overlap")
    def force_at_point(force,point,moment=(0.,0.,0.)):
        f=np.asarray(force,dtype=float)
        p=np.asarray(point,dtype=float)
        m=np.asarray(moment,dtype=float)
        if any(v.shape!=(3,) or not np.isfinite(v).all() for v in (f,p,m)):
            fail("finite actual force, moment and datum required")
        return np.r_[f,m+np.cross(p/1000.,f)]

    resultants={}
    for action in ("COVERING_DEAD","EQUIPMENT","ROOF_LIVE"):
        q=vertical[action]
        # Vertical force's moment is independent of the chosen Z datum.
        expected=sum((force_at_point([0.,0.,q*poly.area],
                      [poly.centroid.x*1000.,poly.centroid.y*1000.,0.])
                      for poly in faces),np.zeros(6))
        actual=transfer["surface_resultants"][action]
        if not np.allclose(expected,actual["force_kn"]+actual["moment_knm"],rtol=1e-10,atol=1e-8):
            fail("actual roof projected gravity resultant differs")
        resultants[action]=expected

    members=report["physical_member_self_weight"]
    joints=report["joint_self_weight"]
    links=report["bearing_links"]
    if (members["case"]!="SELF_WEIGHT" or joints["case"]!="SELF_WEIGHT"
            or members["source_sha256"]!=digest({
                "declaration":raw["physical_member_self_weight"],
                "structure_layout_sha256":raw["structure_layout_sha256"],
                "section_fit":raw["section_fit"],"members":raw["members"]})
            or joints["source_sha256"]!=digest(raw["joint_self_weight"])
            or set(members["members"])!={m["member_id"] for m in raw["members"]}
            or set(joints["nodes"])!=set(report["fitted_joints"]["nodes"])
            or set(joints["bearing_contacts"])!=set(links)
            or set(links)!={v["bearing_id"] for v in raw["supports"]}
            or not links):
        fail("complete current self-weight inventory required")
    member_weight=np.zeros(6)
    for row in members["members"].values():
        member_weight+=force_at_point([0.,0.,-number(row["weight_kn"],positive=True)],row["centroid_mm"])
    joint_weight=np.zeros(6)
    for row in joints["nodes"].values():
        joint_weight+=force_at_point([0.,0.,-number(row["weight_kn"],positive=True)],
                                     row["point_mm"],row["moment_at_node_knm"])
    for row in joints["bearing_contacts"].values():
        joint_weight+=force_at_point([0.,0.,-number(row["weight_kn"],positive=True)],
                                     row["point_mm"],row["moment_at_contact_knm"])
    if (not math.isclose(-member_weight[2],members["total_weight_kn"],rel_tol=1e-10,abs_tol=1e-8)
            or not math.isclose(-joint_weight[2],joints["total_weight_kn"],rel_tol=1e-10,abs_tol=1e-8)):
        fail("self-weight totals differ from actual ledgers")
    link_weight=np.zeros(6)
    for row in links.values():
        if row["case"]!="SELF_WEIGHT":
            fail("actual link gravity action differs")
        midpoint=(np.asarray(row["axis_point_mm"])+np.asarray(row["contact_mm"]))/2.
        link_weight+=force_at_point([0.,0.,-number(row["weight_kn"],positive=True)],midpoint)
    resultants["SELF_WEIGHT"]=member_weight+joint_weight+link_weight
    total=sum((factor*resultants[k] for k,factor in combo.items()),np.zeros(6))
    observed=report["equilibrium"][case]
    if not np.allclose(total,observed["applied_force_kn"]+observed["applied_moment_knm"],
                       rtol=1e-9,atol=1e-7):
        fail("independent gravity force or moment differs from frame")
    residual=np.asarray(observed["residual_force_kn"]+observed["residual_moment_knm"],dtype=float)
    physical=report["multiport_reanalysis"]
    if (physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"])
            or set(physical["cases"])!=set(raw["load_combinations"])):
        fail("current physical response required")
    full=np.asarray(physical["cases"][case]["whole_equilibrium_residual_kn_knm"],dtype=float)
    if any(v.shape!=(6,) or not np.isfinite(v).all() or np.max(abs(v))>1e-5 for v in (residual,full)):
        fail("gravity equilibrium outside numerical tolerance")

    from app.services.calculators.roof_preliminary_wind_basis import COEFFICIENT_DOMAIN_REF

    is_prelim_wind=(packet["basis_kind"]=="declared_project"
                    and packet.get("coefficient_domain_ref")==COEFFICIENT_DOMAIN_REF)
    wind=set(packet["combinations"])
    wind_classes=packet.get("classifications",{})
    required=thai_strength_rows(source,packet)
    classifications={}
    for name,factors in sorted(raw["load_combinations"].items()):
        if name==case:
            classification="GRAVITY_CODE_ULS"
        elif name in wind:
            if packet["basis_kind"]=="synthetic_qa":
                classification="DIAGNOSTIC_WIND"
            elif is_prelim_wind:
                classification=("PRELIMINARY_CODE_WIND_ULS" if wind_classes.get(name)=="ULS"
                                else "PRELIMINARY_CODE_WIND_SLS")
            else:
                classification="DECLARED_WIND_PENDING_DOMAIN_REVIEW"
        elif any(factors.get(k,0.)!=0. for k in packet["cases"]):
            fail("unclassified wind combination")
        elif factors.get("UPLIFT",0.)!=0.:
            classification="DIAGNOSTIC_UPLIFT"
        elif factors==dict.fromkeys(resultants,1.) or factors==dict.fromkeys(
                ("COVERING_DEAD","EQUIPMENT","SELF_WEIGHT"),1.):
            classification="GRAVITY_SERVICE_REFERENCE"
        else:
            classification="GRAVITY_COMPARISON"
        classifications[name]={"classification":classification,
                               "required_thai_clause_7":name in required,
                               "factors":factors}
    return {"schema":"scaffold.roof_preliminary_gravity_basis_review/1",
            "status":"PASS","scope":"ordinary_roof_declared_gravity_only",
            "frame_source_sha256":digest(raw),"physical_response_sha256":digest(physical),
            "pressure_source_sha256":digest(source),
            "combinations_sha256":digest(raw["load_combinations"]),
            "reference":"Thai structural design Ministerial Regulation 2566, Gazette pp8,14-15, clauses 7(1),11-13",
            "roof_live_min_kn_m2":ROOF_LIVE_MIN_KN_M2,
            "roof_live_declared_kn_m2":-vertical["ROOF_LIVE"],
            "projected_area_m2":area,"case":case,"combination":combo,
            "nominal_action_wrenches_kn_knm":{k:v.tolist() for k,v in resultants.items()},
            "weight_kn":{"members":float(-member_weight[2]),"joints_and_plates":float(-joint_weight[2]),
                         "links":float(-link_weight[2])},
            "factored_wrench_kn_knm":total.tolist(),
            "frame_equilibrium_residual_kn_knm":residual.tolist(),
            "physical_equilibrium_residual_kn_knm":full.tolist(),
            "case_classifications":classifications,"wind_basis_kind":packet["basis_kind"],
            "unverified":["actual_covering_equipment_and_local_loads","ordinary_roof_use_confirmation",
                          "project_site_and_applicable_wind_coefficients","other_applicable_actions",
                          "whole_building_and_assembly_strength"],
            "full_load_basis_qualified":False,"capacity_approval":False}
