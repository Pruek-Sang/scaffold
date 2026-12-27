"""Versioned preliminary input register and calculation-owned review output.

An input preference is not a resistance, wind-zone calculation or approval.
The existing physical solver and frozen search replay remain authoritative.
"""
from copy import deepcopy
import math

from app.services.calculators.roof_material_catalog import residential_material_defaults
from app.services.calculators.roof_multiport_reanalysis import digest

PROFILE = "SCAFFOLD-RESIDENTIAL-2F-V1"
INPUT_SCHEMA = "scaffold.residential_roof_input_policy/1"
REPORT_SCHEMA = "scaffold.roof_design_first_report/1"


def _leaf(data,key):
    value=data.get(key)
    if isinstance(value,dict):
        return value.get("value"),value.get("source","declared")
    return value,"declared"


def residential_gravity_defaults() -> dict[str, float]:
    """kN/m² of sloping cover and horizontal plan respectively."""
    return {"covering_dead": .5, "permanent_equipment": .25, "ordinary_roof_live": 1.}


def resolve_residential_inputs(snapshot,roof,site,*,floor_count,structure_type):
    """Resolve input defaults, not geometry-dependent member or wind design."""
    if type(floor_count) is not int or floor_count!=2 or structure_type!="concrete_frame":
        return None
    if len(snapshot.get("floors",[]))!=2:
        return None
    planes=snapshot.get("ancillary_geometry",{}).get("roof_planes",[])
    if not planes:
        return None
    roof=roof if isinstance(roof,dict) else {}
    site=site if isinstance(site,dict) else {}
    exposure,exposure_source=_leaf(roof,"wind_exposure")
    pressure,pressure_source=_leaf(roof,"wind_reference_kn_m2")
    if exposure is None:
        exposure,exposure_source=_leaf(site,"wind_exposure")
    if exposure is None:
        exposure,exposure_source="urban_suburban","DEFAULT_ASSUMPTION"
    minima={"urban_suburban":.6,"open_coastal":1.}
    minimum=minima.get(exposure) if isinstance(exposure,str) else None
    ground,ground_source=_leaf(site,"ground_elevation_mm")
    issues=[]
    if ground is not None and (type(ground) not in (int,float) or not math.isfinite(ground)):
        ground=None
        issues.append("invalid_ground_datum")
    geometry={}
    try:
        for plane in planes:
            solved=plane["properties"]["solved_geometry"]
            z=max(float(v[2]) for face in solved["faces"] for v in face["vertices_mm"])
            if not math.isfinite(z):
                raise ValueError("nonfinite roof height")
            geometry[str(plane["id"])]={"geometry_sha256":solved["geometry_sha256"],
                                      "maximum_elevation_mm":z}
        if len(geometry)!=len(planes):
            raise ValueError("duplicate roof identity")
    except (KeyError,TypeError,ValueError,IndexError,OverflowError):
        issues.append("actual_roof_geometry_required")
    height=None
    if type(ground) in (int,float) and math.isfinite(ground) and geometry and not issues:
        height=(max(v["maximum_elevation_mm"] for v in geometry.values())-ground)/1000.
        if not 0.<height<=10.:
            issues.append("outside_simplified_height_domain")
    else:
        issues.append("ground_datum_and_height_domain_pending")
    if minimum is None:
        issues.append("unsupported_exposure")
    if pressure is None:
        pressure,pressure_source=minimum,"DEFAULT_ASSUMPTION" if exposure_source=="DEFAULT_ASSUMPTION" else "EXPOSURE_DEFAULT"
        from app.services.calculators.province_basis import reference_wind_kpa

        if minimum is not None and (raised := reference_wind_kpa(site,minimum))>minimum:
            pressure,pressure_source=raised,"PROVINCE_SPEED"
    if type(pressure) not in (int,float) or not math.isfinite(pressure) or pressure<=0:
        pressure=None
        issues.append("valid_positive_wind_reference_required")
    elif minimum is not None and pressure<minimum:
        issues.append("below_selected_exposure_reference_minimum")
    # Keep an explicit input visible even when out of scope; it is not applied.
    return {"schema":INPUT_SCHEMA,"profile_id":PROFILE,"profile_version":"1",
            "scope":"ordinary_two_storey_rc_residential_steel_roof_preliminary_inputs",
            "material_defaults":residential_material_defaults(),
            "gravity_defaults_kn_m2":residential_gravity_defaults(),
            "method_defaults":{"gamma_m0":1.,"gamma_m1":1.,"gamma_m2":1.25,"beta_w":.9,
                "alpha_cc":.85,"gamma_c":1.5,"gamma_s":1.15,"utilization_limit":1.},
            "wind_reference":{"value_kn_m2":pressure,"source":pressure_source,
                "exposure":exposure,"exposure_source":exposure_source,
                "ground_elevation_mm":ground,"ground_source":ground_source,"height_m":height,
                "reference_minimum_kn_m2":minimum,
                "scope":"main_structure_reference_input_only_not_roof_surface_pressure",
                "status":"INCOMPLETE" if issues else "INPUT_RESOLVED",
                "unresolved":issues+["applicable_shape_and_roof_pressure_method"],
                "applied_to_frame":False},
            "roof_geometry":geometry,"capacity_approval":False,"construction_approval":False}


def build_design_first_report(snapshot,basis,reports):
    """Reuse canonical solved evidence and classify every actual load case.

    Invoked only after read_roof_framing_basis and actual frame replay.
    The gravity receipt is produced by the code-owned independent statics
    check; unverified wind never becomes a complete load basis by default.
    """
    from app.services.calculators.roof_framing_search import DRAFT_SCOPE
    from app.services.calculators.roof_link_design import review_flat_shaft_end_fit
    from app.services.calculators.roof_load_review_scope import review_preliminary_gravity
    from app.services.calculators.roof_load_transfer_review import review_roof_load_transfer
    from app.services.calculators.roof_multiport_qualification import current_design_qualification
    from app.services.calculators.roof_wind_profile import THAI_WIND_BASIS_SCHEMAS

    search=basis.get("candidate_search",{})
    if search.get("scope")!=DRAFT_SCOPE:
        return None
    delivery=search["review_delivery"]
    planes={str(p["id"]):p for p in snapshot["ancillary_geometry"]["roof_planes"]}
    if not planes or set(planes)!=set(reports) or set(planes)!=set(delivery["frame_sources"]):
        raise ValueError("ROOF_DESIGN_FIRST: inconsistent draft roof inventory")
    rows={}
    for rid,plane in sorted(planes.items()):
        raw=plane["properties"]["frame_analysis"]
        report=reports[rid]
        q=report["multiport_qualification"]
        design=current_design_qualification(q)
        if (report["source_sha256"]!=digest(raw)
                or report["source_sha256"]!=delivery["frame_sources"][rid]["source_sha256"]
                or q["engineering_design_sha256"]!=delivery["frame_sources"][rid]["engineering_design_sha256"]
                or design is None):
            raise ValueError("ROOF_DESIGN_FIRST: stale draft evidence")
        packet=raw.get("roof_normal_pressure_transfer",{}).get("wind_design_basis",{})
        gravity=None
        load_transfer=None
        missing=["applicable_full_design_load_basis"]
        classifications={}
        classifications={k:{"classification":"UNCLASSIFIED_PENDING_METHOD","factors":deepcopy(v)}
                         for k,v in sorted(raw["load_combinations"].items())}
        if packet.get("schema") in THAI_WIND_BASIS_SCHEMAS:
            try:
                gravity=review_preliminary_gravity(plane,raw,report)
            except ValueError as exc:
                gravity={"status":"INCOMPLETE","reason":str(exc),"capacity_approval":False}
            if gravity["status"]=="PASS":
                if set(gravity["case_classifications"])!=set(raw["load_combinations"]):
                    raise ValueError("ROOF_DESIGN_FIRST: incomplete load classification")
                classifications=deepcopy(gravity["case_classifications"])
                load_transfer=review_roof_load_transfer(plane,raw,report,gravity)
        if design["load_basis_status"]=="PASS":
            missing=[]
        shaft_end_fit = None
        if "declared_lateral_link_fit" in report.get("all_receiver_hubs", {}):
            shaft_end_fit = review_flat_shaft_end_fit(raw, report)
        rows[rid]={"frame_source_sha256":report["source_sha256"],
                   "engineering_design_sha256":q["engineering_design_sha256"],
                   "load_basis":{"calculation_gravity":gravity,
                       **({"surface_load_transfer":load_transfer} if load_transfer is not None else {}),
                       **({"calculated_load_basis":deepcopy(q["calculated_load_basis"])}
                          if q.get("calculated_load_basis") is not None else {}),
                       "full_design_status":design["load_basis_status"],
                       "unresolved":missing,"case_classifications":classifications},
                   **({"shaft_end_fit":shaft_end_fit} if shaft_end_fit is not None else {}),
                   "basic_component_screen":deepcopy(q["basic_component_screen"]),
                   "engineering_design":deepcopy(design)}
    return {"schema":REPORT_SCHEMA,"framing_basis_sha256":basis["basis_sha256"],
            "delivery":deepcopy(delivery),"roofs":rows,
            "capacity_approval":False,"construction_approval":False}
