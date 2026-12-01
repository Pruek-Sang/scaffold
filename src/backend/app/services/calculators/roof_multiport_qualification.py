"""Replay independently issued physical assembly envelopes on fresh cut-port actions.

The existing curated engineering-document archive is the trust boundary.
This module never issues capacities, writes documents or certifies that an
archived document is professionally adequate. It checks exact applicability
and the existing signed simultaneous envelope methods.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, NoReturn

import numpy as np

from app.services.calculators import roof_fitted_joints as archive
from app.services.calculators.roof_multiport_reanalysis import digest

CATALOG = "multiport_qualification_catalog"
SCHEMA = "scaffold.roof_physical_assembly_qualification/1"
LOAD_BASIS_SCHEMA = "scaffold.roof_physical_load_basis/1"
PORTABLE_LOAD_SCHEMA = "scaffold.roof_physical_load_basis/2"
PRELIMINARY_LOAD_BASIS_SCHEMA = "scaffold.roof_preliminary_design_load_basis/1"
JOINT_GAPS = {
    "material_thickness_and_applicable_design_resistance",
    "body_yield_fracture_and_local_instability",
    "seams_welds_parent_wall_and_receiving_face_resistance",
    "independent_mesh_and_multiport_stiffness_verification",
    "fabrication_tolerance_and_assembly_fit",
}
LINK_GAPS = {
    "material_and_complete_shaft_strength_and_stability",
    "upper_and_lower_weld_and_receiving_plate_failure_modes",
    "independent_end_flexibility_and_motion_verification",
    "fabrication_tolerance_and_assembly_fit",
}
CONTACT_GAPS = {
    "actual_column_stack_strength_stiffness_foundation_and_other_actions",
    "independent_support_stiffness_verification",
}


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_PHYSICAL_QUALIFICATION: " + message)


def validate_catalog(value: Any) -> None:
    if (not isinstance(value, list) or len(value) > 256
            or any(not isinstance(v, str) or len(v) != 64
                   or any(c not in "0123456789abcdef" for c in v) for v in value)
            or len(set(value)) != len(value)):
        fail("distinct curated qualification document digests required")


def frame_basis(raw: dict[str, Any]) -> str:
    return digest({k:v for k,v in raw.items() if k not in (CATALOG, "level2_assembly_evidence")})


def _values(row: Any, length: int) -> list[float]:
    if (not isinstance(row, list) or len(row) != length
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in row)):
        fail("complete finite physical action or motion vector required")
    return list(row)


def _case_vectors(table: Any, cases: set[str]) -> dict[str, list[float]]:
    if not isinstance(table, dict) or set(table) != cases:
        fail("complete actual simultaneous action cases required")
    return {c:_values(table[c],6) for c in sorted(cases)}


def _wrench(row: dict[str, Any]) -> list[float]:
    return _values(row["force_kn"],3)+_values(row["moment_knm"],3)


def _item(basis: str, kind: str, identity: str, geometry: dict[str, Any],
          demand: dict[str, Any], gaps: set[str], shortfalls: list[Any]) -> dict[str, Any]:
    return {"kind":kind, "identity":identity,
            "application_sha256":digest({"frame_basis_sha256":basis,
                "kind":kind,"identity":identity,"geometry":geometry}),
            "demand_sha256":digest(demand),
            "geometry":geometry,"demand":demand,
            "required_gap_evidence":sorted(gaps),"component_shortfalls":shortfalls}


def build_inventory(raw: dict[str, Any], report: dict[str, Any],
                    physical: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Build exact demand packets for every real joint, link and contact.

    Called only after the canonical physical solve. Do not translate legacy
    centre-axis member actions into purported physical qualification actions.
    """
    from app.services.calculators.roof_contact_qualification import component_shortfalls

    basis=frame_basis(raw)
    if (report.get("source_sha256") != digest(raw)
            or physical.get("source_sha256") != digest(raw["multiport_joint_stiffness"])):
        fail("actual current frame and stiffness report binding required")
    cases=set(raw["load_combinations"])
    nodes=report["fitted_joints"]["nodes"]
    bearings=report["bearing_nodes"]
    links=report["bearing_links"]
    contacts=report["bearing_contact_demands"]
    matrices={r["node_id"]:r for r in raw["multiport_joint_stiffness"]["rows"]}
    support_states=physical["qualification_support_states"]
    if (not cases or set(physical["cases"]) != cases
            or set(physical["joint_actions"]) != set(nodes)
            or set(physical["ports_by_node"]) != set(nodes)
            or set(matrices) != set(nodes)
            or set(bearings) != set(links) or set(bearings) != set(contacts)
            or set(bearings) != set(physical["link_checks"])
            or set(bearings) != set(physical["contact_checks"])
            or set(bearings) != set(physical["contact_demands"])
            or set(bearings) != set(support_states)):
        fail("complete actual physical assembly inventory required")
    by_node={v["node_id"]:bid for bid,v in bearings.items()}
    if len(by_node)!=len(bearings):
        fail("one physical bearing shaft per bearing node required")
    items={}
    all_member_ports: set[str] = set()
    for nid,node in sorted(nodes.items()):
        port_names=physical["ports_by_node"][nid]
        expected={nid+":"+e["member_id"]:e["face_mm"] for e in node["ends"]}
        all_member_ports.update(expected)
        if nid in by_node:
            expected[nid+":SHAFT"]=links[by_node[nid]]["axis_point_mm"]
        if (len(port_names)!=len(expected) or set(port_names)!=set(expected)
                or port_names!=matrices[nid]["port_names"]
                or not np.allclose(matrices[nid]["points_mm"],[expected[p] for p in port_names],
                                   atol=1e-6,rtol=0.)):
            fail("qualification interfaces differ from actual receiving faces")
        actual=physical["joint_actions"][nid]
        if set(actual)!=cases:
            fail("complete physical joint load combinations required")
        actions: dict[str, dict[str, list[float]]] = {p: {} for p in port_names}
        motions={}
        for case,row in sorted(actual.items()):
            w=row["elastic_body_port_actions_n_nmm_per_100"]
            q=row["port_motion_mm_100rad"]
            if len(w)!=len(port_names) or len(q)!=len(port_names):
                fail("complete physical port actions and motions required")
            for p,v in zip(port_names,w,strict=True):
                # Work-conjugate [N,Nmm/100] -> global [kN,kNm].
                v=_values(v,6)
                actions[p][case]=[*(x/1000. for x in v[:3]),*(x/10000. for x in v[3:])]
            motions[case]={"port_motion_mm_100rad":[_values(v,6) for v in q],
                           "rigid_reference_motion_mm_100rad":_values(row["rigid_reference_motion_mm_100rad"],6)}
        member_ports=[p for p in port_names if not p.endswith(":SHAFT")]
        demand={"body_port_actions_kn_knm":actions,"port_motion":motions,
                "member_end_actions_kn_knm":{p:_case_vectors(physical["member_end_actions"][p],cases)
                                             for p in member_ports},
                "weld_checks":{p:physical["weld_checks"][p] for p in member_ports}}
        geom={"port_names":port_names,"port_points_mm":matrices[nid]["points_mm"],
              "matrix_sha256":digest(matrices[nid]),
              "action_datum":"actual_continuum_receiving_face_global"}
        shortfalls=[r for r in physical["shortfalls"]["welds"] if r[0] in member_ports]
        items["whole_joint:"+nid]=_item(basis,"whole_joint",nid,geom,demand,JOINT_GAPS,shortfalls)
    if (set(physical["member_end_actions"])!=all_member_ports
            or set(physical["weld_checks"])!=all_member_ports):
        fail("every physical member end must occur exactly once")

    for bid,link in sorted(links.items()):
        state=support_states[bid]
        checks=physical["link_checks"][bid]
        calc=physical["contact_checks"][bid]
        bottom=physical["contact_demands"][bid]
        if any(set(v)!=cases for v in (state,checks,calc["cases"],bottom)):
            fail("complete simultaneous physical support cases required")
        top={c:state[c]["top_actions_kn_knm"] for c in sorted(cases)}
        top=_case_vectors(top,cases)
        contact_motion=_case_vectors({c:v["contact_motion_m_rad"] for c,v in state.items()},cases)
        upper=_case_vectors({c:v["upper"]["action_kn_knm"] for c,v in checks.items()},cases)
        lower=_case_vectors({c:v["lower"]["action_kn_knm"] for c,v in checks.items()},cases)
        seat=contacts[bid]["seat_footprint"]
        origin=np.asarray(seat["embedded_plate"]["top_centroid_mm"])
        bottom_origin=np.asarray(seat["embedded_plate"]["bottom_centroid_mm"])
        if not np.allclose(origin,link["contact_mm"],atol=1e-6,rtol=0.):
            fail("actual shaft lower contact datum differs from plate top")
        for case in cases:
            v=np.asarray(top[case])
            w=np.r_[v[:3],v[3:]+np.cross((origin-bottom_origin)/1000.,v[:3])]
            if not np.allclose(w,_wrench(bottom[case]),atol=2e-7,rtol=1e-8):
                fail("physical top and bottom plate wrenches disagree")
        geom={"axis_point_mm":link["axis_point_mm"],"contact_top_mm":link["contact_mm"],
              "link_source_sha256":link["source_sha256"]}
        demand={"upper_actions_kn_knm":upper,"lower_shaft_actions_kn_knm":lower,
                "contact_top_actions_kn_knm":top,"contact_motion_m_rad":contact_motion,
                "component_checks":checks}
        bad=[r for r in physical["shortfalls"]["links"] if r[0]==bid]
        items["bearing_link:"+bid]=_item(basis,"bearing_link",bid,geom,demand,LINK_GAPS,bad)
        geom={"column_id":bearings[bid]["column_id"],"plate_top_mm":origin.tolist(),
              "plate_bottom_mm":bottom_origin.tolist(),
              "seat_geometry_sha256":seat["geometry_source_sha256"]}
        demand={"contact_top_actions_kn_knm":top,"contact_bottom_actions":bottom,
                "contact_motion_m_rad":contact_motion,"anchor_contact_calculation":calc,
                "column_stack_replay":{c:v["column_stack_replay"] for c,v in sorted(state.items())}}
        bad=[[bid,c,reason] for c in sorted(cases) for reason in component_shortfalls(calc,c)]
        gaps=set(calc["unverified"])|CONTACT_GAPS
        items["bearing_contact:"+bid]=_item(basis,"bearing_contact",bid,geom,demand,gaps,bad)
    return items


def _read_record(ref: str, verified: set[str]) -> dict[str, Any]:
    archive._verify_rating_document(ref,verified)
    raw=(archive.RATING_SCHEDULES/"documents"/ref).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ref:
        fail("issued record changed during read")
    try:
        row=json.loads(raw)
    except (ValueError,UnicodeError) as exc:
        raise ValueError("ROOF_PHYSICAL_QUALIFICATION: invalid issued record") from exc
    # A shared load record carries no assembly capacity. It uses the same
    # curated archive and exact frame binding as existing issued ratings.
    if isinstance(row,dict) and row.get("schema")==LOAD_BASIS_SCHEMA:
        if (set(row)!={"schema","frame_basis_sha256","load_basis"}
                or not isinstance(row["frame_basis_sha256"],str)
                or len(row["frame_basis_sha256"])!=64
                or any(c not in "0123456789abcdef" for c in row["frame_basis_sha256"])):
            fail("complete standalone physical load basis record required")
        return row
    if isinstance(row,dict) and row.get("schema")==PORTABLE_LOAD_SCHEMA:
        if (set(row)!={"schema","load_scope_sha256","load_basis"}
                or not isinstance(row["load_scope_sha256"],str)
                or len(row["load_scope_sha256"])!=64
                or any(c not in "0123456789abcdef" for c in row["load_scope_sha256"])):
            fail("complete reusable load review record required")
        return row
    keys={"schema","frame_basis_sha256","kind","identity","application_sha256",
          "demand_sha256","load_basis","gap_evidence","rating"}
    if (not isinstance(row,dict) or set(row)!=keys or row["schema"]!=SCHEMA
            or row["kind"] not in ("whole_joint","bearing_link","bearing_contact")
            or not isinstance(row["identity"],str) or not row["identity"]
            or any(not isinstance(row[k],str) or len(row[k])!=64
                   or any(c not in "0123456789abcdef" for c in row[k])
                   for k in ("frame_basis_sha256","application_sha256","demand_sha256"))):
        fail("complete issued physical qualification record required")
    return row


def has_portable_load_review(catalog):
    validate_catalog(catalog)
    verified=set()
    return any(_read_record(ref,verified)["schema"]==PORTABLE_LOAD_SCHEMA for ref in sorted(catalog))


def portable_load_catalog(catalog):
    """Only load-only records can cross a candidate geometry revision."""
    validate_catalog(catalog)
    verified=set()
    if any(_read_record(ref,verified)["schema"]!=PORTABLE_LOAD_SCHEMA for ref in sorted(catalog)):
        fail("assembly ratings and frame-bound load records may not be inherited")
    return list(catalog)


def _validate_load_basis(raw: dict[str, Any], load: Any) -> None:
    fields={"load_basis_document_sha256","coefficient_domain_document_sha256",
            "site_ref","standard_ref","pressure_source_sha256","combinations_sha256",
            "strength_combinations","serviceability_combinations",
            "wind_strength_combinations","wind_serviceability_combinations"}
    from app.services.calculators.roof_wind_profile import THAI_WIND_BASIS_SCHEMAS

    modern=(raw["roof_normal_pressure_transfer"].get("wind_design_basis",{}).get("schema")
            in THAI_WIND_BASIS_SCHEMAS)
    if modern and isinstance(load,dict) and "comparison_combinations" in load:
        fields.add("comparison_combinations")
    if not isinstance(load,dict) or set(load)!=fields:
        fail("independent project load and wind basis required")
    for k in ("site_ref","standard_ref"):
        if not isinstance(load[k],str) or not load[k].strip():
            fail("actual site and applicable design standard required")
    source=raw["roof_normal_pressure_transfer"]
    if (load["pressure_source_sha256"]!=digest(source)
            or load["combinations_sha256"]!=digest(raw["load_combinations"])):
        fail("load basis differs from actual pressure or combination source")
    # Explicit source declarations of a diagnostic pressure cannot be silently
    # reclassified as design wind even by attaching a checksum.
    if source.get("wind_design_basis", {}).get("basis_kind") == "synthetic_qa":
        fail("explicitly diagnostic wind source cannot qualify the actual design")
    refs=[source["transfer_basis_ref"]]+[r["basis_ref"] for r in source["cases"].values()]
    if any("diagnostic" in s.lower() or "not a design case" in s.lower()
           or "design wind unverified" in s.lower() or "synthetic" in s.lower() for s in refs):
        fail("explicitly diagnostic wind source cannot qualify the actual design")
    cases=set(raw["load_combinations"])
    def subset(k):
        v=load[k]
        if (not isinstance(v,list) or not v or any(not isinstance(c,str) for c in v)
                or len(set(v))!=len(v) or not set(v)<=cases):
            fail("complete classified design combinations required")
        return set(v)
    strength,service=subset("strength_combinations"),subset("serviceability_combinations")
    comparison=set()
    if "comparison_combinations" in load:
        v=load["comparison_combinations"]
        if (not isinstance(v,list) or any(not isinstance(k,str) for k in v)
                or len(set(v))!=len(v) or not set(v)<=cases):
            fail("explicit comparison combination inventory required")
        comparison=set(v)
    if strength|service|comparison!=cases:
        fail("every actual combination must be classified")
    if modern:
        if strength&service or comparison&(strength|service):
            fail("modern limit-state and comparison classifications must be disjoint")
        diagnostic={k for k,v in raw["load_combinations"].items() if v.get("UPLIFT",0.)!=0.}
        if not diagnostic<=comparison:
            fail("diagnostic uplift must remain a comparison combination")
    ws,wl=subset("wind_strength_combinations"),subset("wind_serviceability_combinations")
    if not ws<=strength or not wl<=service:
        fail("wind combination classification differs")
    wind=set(source["cases"])
    if any(not any(raw["load_combinations"][c].get(k,0.)!=0. for k in wind)
           for c in ws|wl):
        fail("declared wind design combination has no actual surface wind action")


def _validate_shared_load_basis(raw: dict[str, Any], load: Any,
                                catalog: list[str], verified: set[str]) -> None:
    """Verify one independent design-load basis without requiring an item rating.

    This replays reviewed evidence, not a certificate generator. In particular
    a diagnostic QA load or a declared-project flag alone is never sufficient.
    The canonical frame validator has already checked geometry and wind height.
    """
    from app.services.calculators.roof_wind_profile import (
        THAI_WIND_BASIS_SCHEMAS,
        thai_strength_rows,
        validate_compiled_wind_basis,
    )

    _validate_load_basis(raw,load)
    source=raw["roof_normal_pressure_transfer"]
    packet=source.get("wind_design_basis")
    if (not isinstance(packet,dict) or packet.get("basis_kind")!="declared_project"
            or packet.get("schema") not in THAI_WIND_BASIS_SCHEMAS
            or packet.get("site_ref")!=load["site_ref"]):
        fail("shared load basis requires actual declared site and Thai strength method")
    validate_compiled_wind_basis(source)
    from app.services.calculators.roof_load_review_scope import ROOF_LIVE_MIN_KN_M2

    if -source["projected_vertical_kn_m2_by_case"]["ROOF_LIVE"]<ROOF_LIVE_MIN_KN_M2:
        fail("declared ordinary roof live load is below clause 11 minimum")
    combos=raw["load_combinations"]
    required=thai_strength_rows(source,packet)
    if any(combos.get(k)!=v for k,v in required.items()):
        fail("shared load basis differs from required strength combinations")
    if not set(required)<=set(load["strength_combinations"]):
        fail("shared load basis omits required strength combinations")
    classes=packet["classifications"]
    actual={k:v for k,v in combos.items() if set(v)&set(packet["cases"])}
    if actual!=packet["combinations"]:
        fail("shared load basis differs from actual wind combinations")
    for state,kind,full in (
            ("ULS","wind_strength_combinations","strength_combinations"),
            ("SLS","wind_serviceability_combinations","serviceability_combinations")):
        expected={k for k,v in classes.items() if v==state}
        if set(load[kind])!=expected or not expected<=set(load[full]):
            fail("shared load basis omits or misclassifies actual wind combinations")
    for evidence in (load["load_basis_document_sha256"],load["coefficient_domain_document_sha256"]):
        if evidence in catalog:
            fail("a qualification record cannot substitute for independent evidence")
        archive._verify_rating_document(evidence,verified)


def _envelope(item: dict[str, Any], rating: Any, cases: set[str], verified: set[str]) -> dict[str, Any]:
    d=item["demand"]
    app=item["application_sha256"]
    if item["kind"]=="bearing_link":
        link={"axis_actions":d["upper_actions_kn_knm"],
              "contact_node":{"displacements":d["contact_motion_m_rad"]}}
        contact={"combinations":{c:{"force_kn":v[:3],"moment_knm":v[3:]}
                                 for c,v in d["contact_top_actions_kn_knm"].items()}}
        return archive._bearing_link_utilizations(app,link,contact,rating,cases,verified,coupled=True)
    if item["kind"]=="whole_joint":
        interfaces=d["body_port_actions_kn_knm"]
    else:
        interfaces={"embedded_plate_top":d["contact_top_actions_kn_knm"]}
    node={"application_sha256":app,
          "ends":[{"member_id":p,"end":"physical","actions":a} for p,a in interfaces.items()]}
    # Reuse the existing simultaneous signed L1 envelope method. The exact
    # interface name in the issued record is '<physical port>:physical'.
    return archive._joint_utilizations(node,rating,verified)


def basic_component_screen(inventory: dict[str, Any], cases: set[str]) -> dict[str, Any]:
    """Report actual numerical component checks, never assembly qualification.

    A PASS means only that the existing nominal component criteria were met
    for every declared case. Diagnostic wind and material assumptions remain
    diagnostic. Missing numerical checks must not appear as a PASS.
    """
    from app.services.calculators.roof_contact_qualification import (
        component_shortfalls,
        flexible_contact_case_bounds,
    )

    results = {}
    for key, item in sorted(inventory.items()):
        ratios: dict[str, float] = {}
        failed = bool(item["component_shortfalls"])
        incomplete = not cases
        d = item["demand"]

        def add(name, value, passed=True):
            nonlocal failed, incomplete
            if (type(value) not in (float, int) or not math.isfinite(value)
                    or value < 0. or type(passed) is not bool):
                incomplete = True
                return
            ratios[name] = value
            failed = failed or not passed or value > 1.

        try:
            if item["kind"] == "whole_joint":
                welds = d["weld_checks"]
                if not welds or set(welds) != set(d["member_end_actions_kn_knm"]):
                    incomplete = True
                for port, weld in sorted(welds.items()):
                    if (weld.get("schema") != "scaffold.roof_connection_fillet_weld_report/2"
                            or set(weld["combinations"]) != cases):
                        incomplete = True
                        continue
                    for case, row in sorted(weld["combinations"].items()):
                        add(f"{port}:{case}:weld", row["utilization"], row["passes"])
            elif item["kind"] == "bearing_link":
                checks = d["component_checks"]
                if set(checks) != cases:
                    incomplete = True
                for case, row in sorted(checks.items()):
                    for end in ("upper", "lower"):
                        for mode in ("section", "weld"):
                            r = row[end][mode]
                            add(f"{case}:{end}:{mode}", r["utilization_upper_bound"], r["within_bound"])
                    if "shaft_buckling_check" in row:
                        buckling = row["shaft_buckling_check"]
                        add(f"{case}:shaft_buckling", buckling["utilization"], buckling["within_bound"])
                        for end in ("upper", "lower"):
                            landing = row[end+"_weld_landing"]
                            add(f"{case}:{end}_landing", landing["required_radial_mm"]/landing["available_radial_mm"],
                                landing["within_bound"])
                    failed = failed or row["within_component_bounds"] is False
                    if type(row["within_component_bounds"]) is not bool:
                        incomplete = True
            elif item["kind"] == "bearing_contact":
                calc = d["anchor_contact_calculation"]
                if (calc.get("schema") != "scaffold.roof_embedded_anchor_contact_calculation/3"
                        or set(calc["cases"]) != cases):
                    incomplete = True
                for case, row in sorted(calc["cases"].items()):
                    for mode, ratio in flexible_contact_case_bounds(row).items():
                        add(f"{case}:{mode}", ratio)
                    failed = failed or bool(component_shortfalls(calc, case))
            else:
                incomplete = True
        except (KeyError, TypeError, ValueError, ZeroDivisionError, AttributeError):
            incomplete = True

        governing = max(ratios, key=ratios.__getitem__) if ratios else None
        results[key] = {
            "status": "FAIL" if failed else "INCOMPLETE" if incomplete or not ratios else "PASS",
            "checked_ratios": len(ratios),
            "governing_check": governing,
            "maximum_utilization": ratios[governing] if governing is not None else None,
        }
    counts = {}
    for kind in ("whole_joint", "bearing_link", "bearing_contact"):
        rows = [results[k] for k, item in inventory.items() if item["kind"] == kind]
        counts[kind] = {"required": len(rows), **{
            status.lower(): sum(r["status"] == status for r in rows)
            for status in ("PASS", "FAIL", "INCOMPLETE")}}
    return {
        "schema": "scaffold.roof_basic_component_screen/1",
        "scope": "nominal_weld_shaft_and_contact_components_only_not_assembly_or_design_basis",
        "declared_combinations": sorted(cases),
        "counts": counts,
        "items": results,
        "all_component_screens_pass": bool(results) and all(r["status"] == "PASS" for r in results.values()),
        "capacity_approval": False,
    }


def replay(raw: dict[str, Any], report: dict[str, Any], physical: dict[str, Any], *, plane=None, composition=None) -> dict[str, Any]:
    catalog=raw[CATALOG]
    validate_catalog(catalog)
    inventory=build_inventory(raw,report,physical)
    basis=frame_basis(raw)
    verified: set[str] = set()
    matches={}
    load=None
    load_record=None
    portable_scope=None
    for ref in sorted(catalog):
        row=_read_record(ref,verified)
        if row["schema"]==PORTABLE_LOAD_SCHEMA:
            from app.services.calculators.roof_load_review_scope import load_scope

            if plane is None or composition is None:
                fail("reusable load review requires actual enclosure context")
            current=load_scope(plane,composition,raw)
            if row["load_scope_sha256"]!=current:
                continue
            portable_scope=current
        elif row["frame_basis_sha256"]!=basis:
            continue
        if row["schema"] in (LOAD_BASIS_SCHEMA,PORTABLE_LOAD_SCHEMA):
            if load_record is not None:
                fail("ambiguous shared load basis revision")
            _validate_shared_load_basis(raw,row["load_basis"],catalog,verified)
            if load is not None and load!=row["load_basis"]:
                fail("issued physical load bases disagree")
            load=row["load_basis"]
            load_record=ref
            continue
        key=row["kind"]+":"+row["identity"]
        if key not in inventory or key in matches:
            fail("unknown physical assembly or ambiguous issued revision")
        item=inventory[key]
        if any(row[k]!=item[k] for k in ("application_sha256","demand_sha256")):
            fail("issued qualification differs from actual application or demand")
        # Modern compiled Thai wind must have the same reviewed common basis
        # whether the record is shared or issued with a single assembly.
        # Legacy uncompiled archive records retain their existing validation.
        from app.services.calculators.roof_wind_profile import THAI_WIND_BASIS_SCHEMAS

        packet=raw["roof_normal_pressure_transfer"].get("wind_design_basis", {})
        if packet.get("schema") in THAI_WIND_BASIS_SCHEMAS:
            _validate_shared_load_basis(raw,row["load_basis"],catalog,verified)
        else:
            _validate_load_basis(raw,row["load_basis"])
        if load is not None and load!=row["load_basis"]:
            fail("issued physical load bases disagree")
        load=row["load_basis"]
        gaps=row["gap_evidence"]
        if not isinstance(gaps,dict) or set(gaps)!=set(item["required_gap_evidence"]):
            fail("issued record must cover every independent failure-mode gap")
        rating=row["rating"]
        if not isinstance(rating,dict):
            fail("issued signed assembly envelope required")
        for evidence in [load["load_basis_document_sha256"],load["coefficient_domain_document_sha256"],
                         rating.get("source_document_sha256"),*gaps.values()]:
            if evidence in catalog:
                fail("a qualification record cannot substitute for independent evidence")
            archive._verify_rating_document(evidence,verified)
        values=_envelope(item,rating,set(raw["load_combinations"]),verified)
        ok=(set(values)==set(raw["load_combinations"]) and not item["component_shortfalls"]
            and all(v is not None and math.isfinite(v) and 0.<=v<=1. for v in values.values()))
        matches[key]={"qualification_sha256":ref,"utilization_by_combination":values,
                      "gap_evidence":gaps,"within_issued_envelope":ok}
    counts={}
    for kind in ("whole_joint","bearing_link","bearing_contact"):
        keys=[k for k,v in inventory.items() if v["kind"]==kind]
        counts[kind]={"required":len(keys),
                      "within_issued_envelope":sum(bool(matches.get(k,{}).get("within_issued_envelope")) for k in keys),
                      "unrated":sorted(k for k in keys if k not in matches),
                      "shortfalls":sorted(k for k in keys if k in matches and not matches[k]["within_issued_envelope"])}
    complete=(bool(inventory) and len(matches)==len(inventory)
              and all(v["within_issued_envelope"] for v in matches.values()))
    schedule={}
    if complete:
        # Compile a deterministic receipt from the independently issued
        # documents, not new resistance values generated from the demand.
        schedule={"schema":"scaffold.roof_physical_assembly_rating_schedule/1",
                  "frame_basis_sha256":basis,"load_basis":load,
                  "records":{k:{"qualification_sha256":matches[k]["qualification_sha256"],
                                "application_sha256":inventory[k]["application_sha256"],
                                "demand_sha256":inventory[k]["demand_sha256"]}
                             for k in sorted(inventory)}}
    calc_load=None
    if load is None and plane is not None and composition is not None:
        from app.services.calculators.roof_preliminary_wind_basis import verify_preliminary_load_basis

        calc_load=verify_preliminary_load_basis(plane,composition,raw,report)
    return {"schema":SCHEMA,"frame_basis_sha256":basis,"load_basis":load,
            **({"load_basis_record_sha256":load_record} if load_record is not None else {}),
            **({"load_basis_scope_sha256":portable_scope} if portable_scope is not None else {}),
            **({"calculated_load_basis":calc_load,"calculated_load_basis_sha256":digest(calc_load)}
               if calc_load is not None else {}),
            "items":inventory,"issued_checks":matches,"counts":counts,
            "basic_component_screen":basic_component_screen(inventory,set(raw["load_combinations"])),
            "all_items_within_issued_envelopes":complete,
            **({"rating_schedule":schedule,"rating_schedule_sha256":digest(schedule)} if schedule else {}),
            "scope":"actual_physical_envelope_replay_not_whole_roof_or_construction_approval",
            "capacity_approval":False}

# Versioned extension of the existing inventory, not an archive issuer.
DESIGN_SCHEMA = "scaffold.roof_physical_design_qualification/1"
_KINDS = ("whole_joint", "bearing_link", "bearing_contact")


def _design_counts(items):
    counts = {}
    for kind in _KINDS:
        rows = [v for v in items.values() if v["kind"]==kind]
        counts[kind] = {"required":len(rows), **{
            status.lower():sum(v["status"]==status for v in rows)
            for status in ("PASS","FAIL","INCOMPLETE")}}
    return counts


def _resolve_design_item(item, basic, issued, checks, covered, load_qualified):
    """Internal resolver: only code-owned methods may supply covered gaps.

    The archive is an alternative complete evidence path, not a second
    mandatory certificate. A known applicable failure vetoes either path.
    Incomplete methods never erase a valid archive or create a rating.
    """
    required=set(item["required_gap_evidence"])
    if not covered<=required or any(v["status"] not in ("PASS","FAIL","INCOMPLETE")
                                    for v in checks.values()):
        fail("unsupported calculated gap or check status")
    unresolved=sorted(required-covered)
    archive_pass=load_qualified and issued is not None and issued["within_issued_envelope"] is True
    failed=(basic["status"]=="FAIL" or bool(item["component_shortfalls"])
            or (issued is not None and issued["within_issued_envelope"] is not True)
            or any(v["status"]=="FAIL" for v in checks.values()))
    calculated_pass=(bool(checks) and bool(required) and not unresolved and load_qualified
                     and basic["status"]=="PASS"
                     and all(v["status"]=="PASS" for v in checks.values()))
    status="FAIL" if failed else "PASS" if archive_pass or calculated_pass else "INCOMPLETE"
    return {"kind":item["kind"],"identity":item["identity"],
            "application_sha256":item["application_sha256"],"demand_sha256":item["demand_sha256"],
            "status":status,
            "rating_source":(("issued_and_calculated" if calculated_pass else "issued_archive")
                             if archive_pass else "calculated_design") if status=="PASS" else None,
            "basic_component_check":basic,
            "issued_check":issued,
            "calculated_checks":checks,
            "calculated_covered_gaps":sorted(covered),
            "calculated_unresolved_gaps":unresolved,
            "unresolved_gaps":[] if archive_pass else unresolved,
            "design_load_basis_verified":load_qualified}


def _rating_records(items):
    return {key:{"application_sha256":row["application_sha256"],
                 "demand_sha256":row["demand_sha256"],
                 "rating_source":row["rating_source"],"evidence_sha256":digest(row)}
            for key,row in sorted(items.items()) if row["status"]=="PASS"}


def _verified_calculated_load_basis(qualification, raw=None):
    calc_load=qualification.get("calculated_load_basis")
    if calc_load is None:
        if "calculated_load_basis_sha256" in qualification:
            fail("calculated load basis checksum present without record")
        return None
    if (not isinstance(calc_load,dict)
            or calc_load.get("schema")!=PRELIMINARY_LOAD_BASIS_SCHEMA
            or calc_load.get("status")!="PASS"
            or calc_load.get("load_basis_source")!="calculated_preliminary_design"
            or calc_load.get("frame_basis_sha256")!=qualification["frame_basis_sha256"]
            or calc_load.get("capacity_approval") is not False
            or qualification.get("calculated_load_basis_sha256")!=digest(calc_load)):
        fail("inconsistent calculated load basis receipt")
    if raw is not None:
        if (calc_load.get("pressure_source_sha256")!=digest(raw["roof_normal_pressure_transfer"])
                or calc_load.get("combinations_sha256")!=digest(raw["load_combinations"])):
            fail("calculated load basis differs from actual pressure or combination source")
    return calc_load


def _partial_rating_schedule(design, qualification):
    """Receipt for individual completed items, never whole-roof acceptance."""
    effective_load=qualification["load_basis"] if qualification["load_basis"] is not None else _verified_calculated_load_basis(qualification)
    if (design["all_items_pass"] or design["load_basis_status"]!="PASS"
            or effective_load is None):
        return None
    records=_rating_records(design["items"])
    if not records:
        return None
    return {"schema":"scaffold.roof_partial_design_rating_schedule/1",
            "frame_basis_sha256":design["frame_basis_sha256"],
            "physical_response_sha256":design["physical_response_sha256"],
            "load_basis_sha256":digest(effective_load),
            "records":records,
            "unrated_items":sorted(set(design["items"])-set(records)),
            "all_items_pass":False,"capacity_approval":False}


def attach_calculated_design(raw, report, physical):
    """Extend the canonical replay with fresh, source-bound calculated evidence.

    Called only by the original frame validator after local calculations.
    No persisted user-supplied PASS or arbitrary evidence selector is accepted.
    Reuse the exact inventory and checks already evaluated by that validator.
    """
    from app.services.calculators.roof_calculated_link_rating import (
        SCHEMA as LINK_SCHEMA,
    )
    from app.services.calculators.roof_calculated_local_resistance import (
        KEY,
        SCHEMA3,
        SCHEMA4,
        SCHEMA5,
        SCHEMA6,
        SCHEMA7,
    )
    from app.services.calculators.roof_multiport_reanalysis import (
        physical_source_digest,
    )

    q=report["multiport_qualification"]
    local=report[KEY]
    source=physical_source_digest(raw)
    response=digest(physical)
    if (raw[KEY]["schema"] not in (SCHEMA3,SCHEMA4,SCHEMA5,SCHEMA6,SCHEMA7) or local["schema"]!=raw[KEY]["schema"]
            or report["source_sha256"]!=digest(raw)
            or q["frame_basis_sha256"]!=frame_basis(raw)
            or physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"])
            or local["source_sha256"]!=source or local["physical_response_sha256"]!=response):
        fail("calculated qualification belongs to a different actual source")
    links=local["link_component_ratings"]
    if (links["schema"]!=LINK_SCHEMA or links["source_sha256"]!=source
            or links["response_sha256"]!=response):
        fail("calculated shaft evidence belongs to a different actual source")
    inventory=q["items"]
    basic=q["basic_component_screen"]["items"]
    issued=q["issued_checks"]
    expected={k for k,v in inventory.items() if v["kind"] in ("whole_joint","bearing_link")}
    expected_links={v["identity"] for v in inventory.values() if v["kind"]=="bearing_link"}
    if (not inventory or set(basic)!=set(inventory) or not set(issued)<=set(inventory)
            or set(local["items"])!=expected or set(links["links"])!=expected_links):
        fail("complete calculated and issued assembly inventory required")
    # Accept either a curated reviewed archive load basis OR an independently
    # verified calculation-owned preliminary load basis. A bare declared_project
    # flag or synthetic_qa source is never sufficient.
    calc_load=_verified_calculated_load_basis(q,raw)
    archive_load=q["load_basis"] is not None
    load_qualified=archive_load or calc_load is not None
    packet=raw.get("roof_normal_pressure_transfer",{}).get("wind_design_basis",{})
    if packet.get("basis_kind")=="synthetic_qa" and load_qualified:
        fail("synthetic wind cannot have a qualified design load basis")
    cases=set(raw["load_combinations"])
    stability=physical.get("nominal_coupled_elastic_stability")
    if raw[KEY]["schema"] in (SCHEMA4,SCHEMA5,SCHEMA6,SCHEMA7):
        if (not stability or set(stability["cases"])!=cases or stability["capacity_approval"] is not False):
            fail("complete current nominal coupled stability evidence required")
    local_stability=None
    if raw[KEY]["schema"] in (SCHEMA5,SCHEMA6,SCHEMA7):
        from app.services.calculators.roof_shaft_local_stability import SCHEMA as LOCAL_STABILITY_SCHEMA

        local_stability=local["independent_local_shaft_stability"]
        if (local_stability["schema"]!=LOCAL_STABILITY_SCHEMA
                or local_stability["frame_source_sha256"]!=digest(raw)
                or local_stability["physical_response_sha256"]!=response
                or set(local_stability["items"])!=expected_links
                or local_stability["capacity_approval"] is not False):
            fail("complete current independent local shaft stability required")
    fit=None
    if raw[KEY]["schema"] in (SCHEMA6,SCHEMA7):
        fit=report["all_receiver_hubs"]["declared_lateral_link_fit"]
        if (fit["schema"]!="scaffold.roof_declared_lateral_link_fit/1"
                or fit["capacity_approval"] is not False or set(fit["items"])!=expected_links):
            fail("complete actual lateral fit evidence required")
    l2=None
    if raw[KEY]["schema"]==SCHEMA7:
        from app.services.calculators.roof_level2_assembly_evidence import RESULT_SCHEMA as L2_SCHEMA

        l2=report.get("level2_assembly_evidence")
        if l2 is not None:
            if (l2.get("schema")!=L2_SCHEMA or l2.get("frame_source_sha256")!=digest(raw)
                    or l2.get("physical_source_sha256")!=source
                    or l2.get("physical_response_sha256")!=response
                    or l2.get("capacity_approval") is not False):
                fail("level2 assembly evidence differs from current solved source")
    items={}
    for key,item in sorted(inventory.items()):
        checks={}
        covered=set()
        kind=item["kind"]
        if kind in ("whole_joint","bearing_link"):
            row=local["items"][key]
            if row["kind"]!=kind:
                fail("calculated assembly kind differs")
            checks["local_interface"]={"status":row["status"],"evidence_sha256":digest(row),
                                       "method":local["basis_ref"]}
        if kind=="bearing_link":
            row=links["links"][item["identity"]]
            if not cases or set(row["cases"])!=cases:
                fail("complete simultaneous link cases required")
            modes=("shaft_section","lower_weld","upper_weld") if "upper_weld" in row else ("shaft_section","lower_weld")
            for mode in modes:
                states=[v[mode+"_status"] for v in row["cases"].values()]
                if any(s not in ("PASS","FAIL","INCOMPLETE") for s in states):
                    fail("unknown calculated component status")
                checks[mode]={"status":"FAIL" if "FAIL" in states else
                             "PASS" if all(s=="PASS" for s in states) else "INCOMPLETE",
                             "maximum_utilization":max(v[mode+"_utilization"] for v in row["cases"].values()),
                             "evidence_sha256":digest(row["cases"]),"method":links["policy"]["basis_ref"]}
            motions={c:v["end_motion"] for c,v in sorted(row["cases"].items())}
            motion_pass=all(v["within_numerical_bound"] is True for v in motions.values())
            checks["independent_end_motion"]={"status":"PASS" if motion_pass else "INCOMPLETE",
                "evidence_sha256":digest(motions),"method":"analytic Timoshenko endpoint equilibrium and motion"}
            if motion_pass:
                covered.add("independent_end_flexibility_and_motion_verification")
            if local_stability is not None:
                independent=local_stability["items"][item["identity"]]
                if set(independent["cases"])!=cases:
                    fail("complete local shaft stability cases required")
                checks["independent_local_shaft_stability"]={
                    "status":independent["status"],
                    "maximum_compression_ratio":independent["max_compression_ratio"],
                    "maximum_section_utilization":independent["max_section_utilization"],
                    "method":local_stability["basis_ref"],"evidence_sha256":digest(independent)}
            if fit is not None:
                fr=fit["items"][item["identity"]]
                if (fr["node_id"]!=report["bearing_nodes"][item["identity"]]["node_id"]
                        or fr["axis_point_mm"]!=item["geometry"]["axis_point_mm"]
                        or fr["contact_mm"]!=item["geometry"]["contact_top_mm"]
                        or fr["status"]!="PASS" or fr["capacity_approval"] is not False):
                    fail("lateral fit belongs to a different actual bearing")
                checks["declared_lateral_assembly_fit"]={
                    "status":"PASS","upper_margin_mm":fr["upper_margin_mm"],
                    "lower_combined_margin_mm":fr["lower_combined_margin_mm"],
                    "method":fit["scope"],"evidence_sha256":digest(fr)}
        if stability is not None and kind in ("bearing_link","whole_joint"):
            checks["nominal_coupled_stability"]={
                "status":"PASS" if stability["all_cases_within_nominal_first_order_threshold"] else "INCOMPLETE",
                "method":stability["basis_ref"],"evidence_sha256":digest(stability)}
        if l2 is not None:
            if kind=="bearing_link":
                bid=item["identity"]
                nid=report["bearing_nodes"][bid]["node_id"]
                lp_row=l2["lower_receiver_plates"]["items"][bid]
                head_row=l2["body_stress"]["items"][nid]
                off_row=l2["link_lateral_offsets"]["items"][bid]
                fit_row=l2["link_fit_and_access"]["items"][bid]
                checks["lower_receiver_plate"]={
                    "status":lp_row["status"],
                    "maximum_utilization":lp_row["maximum_utilization"],
                    "governing_thickness_mm":lp_row["governing_thickness_mm"],
                    "method":"min/nominal/max flexible plate solid-hex two-mesh review",
                    "evidence_sha256":digest(lp_row)}
                checks["upper_solid_head_body_stress"]={
                    "status":head_row["status"],
                    "maximum_utilization":head_row["stress_utilization"],
                    "peak_vm_mpa":head_row["peak_vm_mpa"],
                    "method":"3D Tet10 elastic stress on actual solid head",
                    "evidence_sha256":digest(head_row)}
                checks["link_lateral_offsets"]={
                    "status":off_row["status"],
                    "method":"fixed-wrench lateral offset interaction bounds",
                    "evidence_sha256":digest(off_row)}
                checks["shaft_axial_cut_and_weld_tool_access"]={
                    "status":fit_row["status"],
                    "radial_clearance_margin_mm":fit_row["radial_clearance_margin_mm"],
                    "method":"axial cut-length window and 3D annular weld-tool sweep",
                    "evidence_sha256":digest(fit_row)}
                if (checks["shaft_section"]["status"]=="PASS"
                        and checks.get("independent_local_shaft_stability",{}).get("status")=="PASS"
                        and checks.get("nominal_coupled_stability",{}).get("status")=="PASS"):
                    covered.add("material_and_complete_shaft_strength_and_stability")
                if (checks.get("upper_weld",{}).get("status")=="PASS"
                        and checks["lower_weld"]["status"]=="PASS"
                        and lp_row["status"]=="PASS" and head_row["status"]=="PASS"):
                    covered.add("upper_and_lower_weld_and_receiving_plate_failure_modes")
                if (checks.get("declared_lateral_assembly_fit",{}).get("status")=="PASS"
                        and off_row["status"]=="PASS" and fit_row["status"]=="PASS"):
                    covered.add("fabrication_tolerance_and_assembly_fit")
            elif kind=="whole_joint":
                nid=item["identity"]
                mc_row=l2["mesh_convergence"]["checks"][nid]
                bs_row=l2["body_stress"]["items"][nid]
                mc_pass=bool(mc_row["within_declared_tolerances"])
                checks["per_joint_3d_fem_mesh_convergence"]={
                    "status":"PASS" if mc_pass else "FAIL",
                    "max_relative_energy_change":mc_row["max_relative_energy_change"],
                    "relative_gravity_change":mc_row["relative_gravity_change"],
                    "method":"per-joint 3D Tet10 two-mesh deformational energy convergence",
                    "evidence_sha256":digest(mc_row)}
                checks["per_joint_3d_fem_body_stress_and_slenderness"]={
                    "status":bs_row["status"],
                    "maximum_utilization":bs_row["stress_utilization"],
                    "peak_vm_mpa":bs_row["peak_vm_mpa"],
                    "method":"per-joint 3D Tet10 elastic von Mises and EC3 plate slenderness",
                    "evidence_sha256":digest(bs_row)}
                fit_ok=bool(report.get("section_fit_check",{}).get("passes"))
                checks["section_and_receiver_fit"]={
                    "status":"PASS" if fit_ok else "FAIL",
                    "method":"section cut fit and verified nonoverlapping receiver geometry",
                    "evidence_sha256":digest(report.get("section_fit_check",{}))}
                if checks["local_interface"]["status"]=="PASS" and basic[key]["status"]=="PASS":
                    covered.add("material_thickness_and_applicable_design_resistance")
                if bs_row["status"]=="PASS" and checks.get("nominal_coupled_stability",{}).get("status")=="PASS":
                    covered.add("body_yield_fracture_and_local_instability")
                if (checks["local_interface"]["status"]=="PASS" and bs_row["status"]=="PASS"
                        and not item["component_shortfalls"]):
                    covered.add("seams_welds_parent_wall_and_receiving_face_resistance")
                if mc_pass:
                    covered.add("independent_mesh_and_multiport_stiffness_verification")
                if fit_ok:
                    covered.add("fabrication_tolerance_and_assembly_fit")
            elif kind=="bearing_contact":
                bid=item["identity"]
                lp_row=l2["lower_receiver_plates"]["items"][bid]
                cr_row=l2["contact_rc_and_foundation"]["items"][bid]
                stab_ok=bool(stability is not None and stability["all_cases_within_nominal_first_order_threshold"])
                checks["lower_receiver_plate_thickness_envelope"]={
                    "status":lp_row["status"],
                    "maximum_utilization":lp_row["maximum_utilization"],
                    "method":"min/nominal/max flexible plate solid-hex two-mesh review",
                    "evidence_sha256":digest(lp_row)}
                checks["rc_column_stack_cages"]={
                    "status":"PASS" if cr_row["stack_cages_pass"] else "FAIL",
                    "method":"Lapin biaxial RC upper and auto-selected lower cages",
                    "evidence_sha256":digest(cr_row["columns"])}
                checks["rc_column_stack_shear"]={
                    "status":"PASS" if cr_row["stack_shear_pass"] else "FAIL",
                    "method":"EN 1992-1-1 6.2.2-6.2.3 RC column shear check",
                    "evidence_sha256":digest({k:v.get("shear") for k,v in cr_row["columns"].items()})}
                checks["splitting_reinforcement_and_sls_crack_width"]={
                    "status":"PASS" if (cr_row["splitting_reinforcement_pass"] and cr_row["sls_crack_width_pass"]) else "FAIL",
                    "method":"EN 1992-4 splitting U-bars and EN 1992-1-1 7.3.4 SLS crack width",
                    "evidence_sha256":digest(cr_row["sls_crack_width_check"])}
                checks["edge_tolerance_envelope"]={
                    "status":"PASS" if cr_row["edge_tolerance_pass"] else "FAIL",
                    "method":"EN 1992-4 aligned edge tolerance interval bound",
                    "evidence_sha256":digest({"edge_tolerance_pass":cr_row["edge_tolerance_pass"],"bid":bid})}
                checks["stud_flush_interface"]={
                    "status":"PASS" if cr_row["stud_interface_pass"] else "FAIL",
                    "method":"flush embedded plate stud geometry and steel/pullout checks",
                    "evidence_sha256":digest({"stud_interface_pass":cr_row["stud_interface_pass"],"bid":bid})}
                checks["preliminary_spread_footing"]={
                    "status":"PASS" if cr_row["preliminary_foundation_pass"] else "FAIL",
                    "selected_width_m":cr_row["preliminary_foundation"]["selected_width_m"],
                    "soil_test_required":True,
                    "method":cr_row["preliminary_foundation"]["basis_ref"],
                    "evidence_sha256":digest(cr_row["preliminary_foundation"])}
                checks["coupled_support_stiffness_and_stability"]={
                    "status":"PASS" if (stab_ok and not any(physical["shortfalls"].values())) else "INCOMPLETE",
                    "method":stability["basis_ref"] if stability is not None else "unavailable",
                    "evidence_sha256":digest(stability) if stability is not None else digest({})}
                if basic[key]["status"]=="PASS" and lp_row["status"]=="PASS":
                    covered.add("verified_flexible_plate_springs_mesh_and_local_stress")
                    covered.add("independent_support_stiffness_verification")
                if cr_row["stud_interface_pass"] and basic[key]["status"]=="PASS":
                    covered.add("stud_weld_lever_arm_and_actual_plate_concrete_interface")
                if cr_row["splitting_reinforcement_pass"] and cr_row["sls_crack_width_pass"]:
                    covered.add("splitting_rebar_anchorage_and_crack_control")
                if cr_row["edge_tolerance_pass"]:
                    covered.add("edge_resistance_actual_detail_and_tolerance_qualification")
                if cr_row["component_shortfalls_empty"] and lp_row["status"]=="PASS":
                    covered.add("tolerance_bound_resistance_and_combined_concrete_actions")
                if load_qualified and basic[key]["status"]=="PASS":
                    covered.add("actual_product_material_exposure_and_national_basis")
                if cr_row["stack_cages_pass"] and cr_row["stack_shear_pass"]:
                    covered.add("actual_support_own_weight_and_column_load_path")
                if stab_ok and not any(physical["shortfalls"].values()):
                    covered.add("recoupled_full_support_and_assembly_stiffness")
                if cr_row["stack_cages_pass"] and cr_row["stack_shear_pass"] and cr_row["preliminary_foundation_pass"]:
                    covered.add("actual_column_stack_strength_stiffness_foundation_and_other_actions")
        items[key]=_resolve_design_item(item,basic[key],issued.get(key),checks,covered,load_qualified)
    counts=_design_counts(items)
    complete=all(v["status"]=="PASS" for v in items.values())
    design={"schema":DESIGN_SCHEMA,"frame_basis_sha256":q["frame_basis_sha256"],
            "physical_response_sha256":response,
            "load_basis_status":"PASS" if load_qualified else "INCOMPLETE",
            **({"load_basis_source":"issued_archive" if archive_load else "calculated_preliminary_design"}
               if calc_load is not None else {}),
            "load_basis_kind":packet.get("basis_kind"),
            "load_basis_unverified":[] if load_qualified else ["applicable_design_loads_and_coefficient_domain"],
            "items":items,"counts":counts,"all_items_pass":complete,
            "scope":"level_2_assembly_design_not_whole_roof_or_construction_approval",
            **({"review_status":"PENDING",
                "engineer_review_required":list(l2["engineer_review_required"]),
                "level2_assembly_evidence_sha256":digest(l2)}
               if l2 is not None else {}),
            "capacity_approval":False}
    if complete:
        schedule={"schema":"scaffold.roof_physical_design_rating_schedule/1",
                  "frame_basis_sha256":q["frame_basis_sha256"],
                  "records":{k:{"application_sha256":v["application_sha256"],
                                "demand_sha256":v["demand_sha256"],
                                "rating_source":v["rating_source"],"evidence_sha256":digest(v)}
                             for k,v in items.items()}}
        design["rating_schedule"]=schedule
        design["rating_schedule_sha256"]=digest(schedule)
    partial=_partial_rating_schedule(design,q)
    if partial is not None:
        design["partial_rating_schedule"]=partial
        design["partial_rating_schedule_sha256"]=digest(partial)
    q["engineering_design"]=design
    q["engineering_design_sha256"]=digest(design)


def current_design_qualification(qualification):
    """Shared consumer view of the optional new rating; old replay stays intact."""
    design=qualification.get("engineering_design")
    if design is None:
        return None
    if (design["schema"]!=DESIGN_SCHEMA or design["frame_basis_sha256"]!=qualification["frame_basis_sha256"]
            or digest(design)!=qualification["engineering_design_sha256"]
            or set(design["items"])!=set(qualification["items"])
            or design["counts"]!=_design_counts(design["items"])
            or design["all_items_pass"]!=(bool(design["items"]) and
                                           all(v["status"]=="PASS" for v in design["items"].values()))):
        fail("inconsistent current engineering qualification")
    for key,row in design["items"].items():
        item=qualification["items"][key]
        if any(row[k]!=item[k] for k in ("kind","identity","application_sha256","demand_sha256")):
            fail("current engineering qualification item differs from actual inventory")
    calc_load=_verified_calculated_load_basis(qualification)
    archive_load=qualification["load_basis"] is not None
    load_verified=archive_load or calc_load is not None
    expected_source=("issued_archive" if archive_load else "calculated_preliminary_design") if calc_load is not None else None
    if (design["load_basis_status"]!=("PASS" if load_verified else "INCOMPLETE")
            or design.get("load_basis_source")!=expected_source
            or design["capacity_approval"] is not False
            or load_verified and design["load_basis_kind"]=="synthetic_qa"):
        fail("inconsistent current engineering load basis")
    for key,row in design["items"].items():
        expected=_resolve_design_item(
            qualification["items"][key],qualification["basic_component_screen"]["items"][key],
            qualification["issued_checks"].get(key),row["calculated_checks"],
            set(row["calculated_covered_gaps"]),load_verified)
        if row!=expected:
            fail("inconsistent current engineering item resolution")
    partial=_partial_rating_schedule(design,qualification)
    if ("partial_rating_schedule" in design or "partial_rating_schedule_sha256" in design):
        if (partial is None or design.get("partial_rating_schedule")!=partial
                or design.get("partial_rating_schedule_sha256")!=digest(partial)):
            fail("inconsistent partial engineering rating schedule")
    if design["all_items_pass"]:
        expected={"schema":"scaffold.roof_physical_design_rating_schedule/1",
                  "frame_basis_sha256":design["frame_basis_sha256"],
                  "records":_rating_records(design["items"])}
        if (design.get("rating_schedule")!=expected
                or design.get("rating_schedule_sha256")!=digest(expected)):
            fail("inconsistent full engineering rating schedule")
    elif "rating_schedule" in design or "rating_schedule_sha256" in design:
        fail("incomplete engineering design cannot have a full rating schedule")
    return design
