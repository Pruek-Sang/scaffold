"""Equivalent frame actions at the fitted interfaces of a square-cut roof."""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.services.generators.roof_structure_model import RoofMemberAxis

if TYPE_CHECKING:
    from app.services.generators.base import DXFCompositionInput


# Keep each issued engineering schedule available by digest for legacy replay.
RATING_SCHEDULES = Path(__file__).resolve().parents[2] / "assets" / "roof_joint_ratings"


def _rating_schedule(digest: Any) -> dict[str, Any]:
    if not isinstance(digest, str) or re.fullmatch("[0-9a-f]{64}", digest) is None:
        raise ValueError("ROOF_JOINT_ASSESSMENT: expected the SHA-256 of an issued rating schedule")
    path = RATING_SCHEDULES / (digest + ".json")
    if not path.is_file():
        raise ValueError("ROOF_JOINT_ASSESSMENT: issued rating schedule unavailable: " + digest)
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("ROOF_JOINT_ASSESSMENT: issued rating schedule checksum mismatch")
    data = json.loads(content)
    if not isinstance(data, dict) or data.get("schema") not in (
            "scaffold.roof_simultaneous_joint_envelopes/1", "scaffold.roof_simultaneous_joint_envelopes/2"):
        raise ValueError("ROOF_JOINT_ASSESSMENT: expected an issued simultaneous joint envelope schedule")
    return data


JOINT_QUALIFICATION_SCHEMA = "scaffold.roof_assembly_qualification_record/1"
JOINT_SELECTION_SCHEMA = "scaffold.roof_assembly_qualification_selection/1"


def _qualification_record(digest: Any) -> dict[str, Any]:
    # Same curated immutable archive as existing issued schedules. Read and
    # hash the exact bytes parsed, not a separately read checksum.
    _verify_rating_document(digest, set())
    content = (RATING_SCHEDULES / "documents" / digest).read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("ROOF_JOINT_ASSESSMENT: qualification record checksum mismatch")
    try:
        record = json.loads(content)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("ROOF_JOINT_ASSESSMENT: invalid issued qualification record") from exc
    fields = {"schema", "frame_basis_sha256", "kind", "identity", "load_basis", "rating"}
    if (not isinstance(record, dict) or set(record) != fields
            or record["schema"] != JOINT_QUALIFICATION_SCHEMA
            or record["kind"] not in ("whole_joint", "bearing_link")
            or not isinstance(record["identity"], str) or not record["identity"]
            or not isinstance(record["frame_basis_sha256"], str)
            or re.fullmatch("[0-9a-f]{64}", record["frame_basis_sha256"]) is None
            or not isinstance(record["rating"], dict)):
        raise ValueError("ROOF_JOINT_ASSESSMENT: invalid issued qualification record")
    return record


def select_joint_qualifications(frame: dict[str, Any], catalog: list[str]) -> dict[str, Any] | None:
    """Select independent records for this exact candidate, before replay."""
    from app.services.calculators.roof_frame_analysis import _digest

    basis = _digest(frame)
    matches = [digest for digest in sorted(catalog)
               if _qualification_record(digest)["frame_basis_sha256"] == basis]
    return {"schema": JOINT_SELECTION_SCHEMA, "documents": matches} if matches else None


def compile_joint_qualification_schedule(selection: Any, basis: str) -> dict[str, Any]:
    """Assemble existing issued envelope records, never create capacities.

    Independent load-basis and whole-assembly evidence is mandatory. All
    actual interfaces, demand combinations, motion limits and component
    shortfalls are still checked by assess_fitted_joints. Partial schedules
    preserve missing identities; the source archive is never written here.
    """
    if (not isinstance(selection, dict) or set(selection) != {"schema", "documents"}
            or selection["schema"] != JOINT_SELECTION_SCHEMA
            or not isinstance(selection["documents"], list)
            or not 1 <= len(selection["documents"]) <= 256
            or any(not isinstance(digest, str) for digest in selection["documents"])
            or len(set(selection["documents"])) != len(selection["documents"])):
        raise ValueError("ROOF_JOINT_ASSESSMENT: complete qualification selection required")
    nodes: dict[str, Any] = {}
    links: dict[str, Any] = {}
    common = None
    verified: set[str] = set()
    basis_fields = {"load_basis_ref", "load_basis_document_sha256", "strength_combinations",
                    "serviceability_combinations", "serviceability"}
    for digest in sorted(selection["documents"]):
        record = _qualification_record(digest)
        if record["frame_basis_sha256"] != basis:
            raise ValueError("ROOF_JOINT_ASSESSMENT: qualification record differs from actual frame")
        load = record["load_basis"]
        if not isinstance(load, dict) or set(load) != basis_fields:
            raise ValueError("ROOF_JOINT_ASSESSMENT: independent complete load basis required")
        if common is not None and load != common:
            raise ValueError("ROOF_JOINT_ASSESSMENT: qualification load bases disagree")
        common = load
        for source in (load["load_basis_document_sha256"], record["rating"].get("source_document_sha256")):
            if source == digest or source in selection["documents"]:
                raise ValueError("ROOF_JOINT_ASSESSMENT: record cannot substitute for independent engineering evidence")
            _verify_rating_document(source, verified)
        table = nodes if record["kind"] == "whole_joint" else links
        identity = record["identity"]
        if identity in table:
            raise ValueError("ROOF_JOINT_ASSESSMENT: ambiguous qualification revision")
        table[identity] = record["rating"]
    assert common is not None
    return {"schema": "scaffold.roof_simultaneous_joint_envelopes/2",
            "frame_basis_sha256": basis,
            **{key: value for key, value in common.items() if key != "load_basis_document_sha256"},
            "nodes": nodes, "bearing_links": links}


def select_joint_rating(frame: dict[str, Any], catalog: list[str]) -> str | None:
    from app.services.calculators.roof_frame_analysis import _digest

    basis = _digest(frame)
    matches = [digest for digest in catalog if _rating_schedule(digest).get("frame_basis_sha256") == basis]
    if len(matches) > 1:
        raise ValueError("ROOF_JOINT_ASSESSMENT: multiple issued schedules for the same frame; select a revision")
    return matches[0] if matches else None


def frame_context(composition: DXFCompositionInput) -> dict[str, Any]:
    context: dict[str, Any] = {"floors": [{"floor_id": str(row.floor_id), "level_z_mm": row.level_z_mm} for row in composition.floors],
             "columns": [{**asdict(row), "floor_id": str(row.floor_id)} for row in composition.columns]}
    if composition.roof is not None:
        from app.services.calculators.roof_multiport_qualification import has_portable_load_review
        from app.services.calculators.roof_preliminary_wind_basis import COEFFICIENT_DOMAIN_REF

        needs_enclosure = False
        for p in composition.roof.planes:
            fa = p.get("properties", {}).get("frame_analysis", {})
            if not isinstance(fa, dict):
                continue
            if (
                has_portable_load_review(fa.get("multiport_qualification_catalog", []))
                or "level2_assembly_evidence" in fa
                or fa.get("roof_normal_pressure_transfer", {})
                .get("wind_design_basis", {})
                .get("coefficient_domain_ref")
                == COEFFICIENT_DOMAIN_REF
            ):
                needs_enclosure = True
                break
        if needs_enclosure:
            context["floors"]=[{**asdict(row),"floor_id":str(row.floor_id)} for row in composition.floors]
            context["roof"]={"planes":composition.roof.planes}
    return context


def assessed_roofs(composition: DXFCompositionInput | None) -> dict[str, dict[str, Any]]:
    """Only opted-in roofs can resolve the structural gap; replay against actual supports."""
    from app.services.calculators.roof_frame_analysis import (
        validate_roof_frame_analysis,
    )

    reports = {}
    if composition is not None and composition.roof is not None:
        for plane in composition.roof.planes:
            analysis = (plane.get("properties") or {}).get("frame_analysis")
            if isinstance(analysis, dict) and (
                    "joint_assessment" in analysis or "multiport_qualification_catalog" in analysis):
                report = validate_roof_frame_analysis(plane, frame_context(composition))
                if report is not None:
                    reports[str(plane["id"])] = report
    return reports


def fitted_end(member: RoofMemberAxis, cuts: dict[str, float], point: tuple[float, ...],
               toward: tuple[float, ...], actions: dict[str, list[float]]) -> dict[str, Any]:
    import numpy as np

    if point == member.start_mm and toward == member.end_mm:
        end = "start"
    elif point == member.end_mm and toward == member.start_mm:
        end = "end"
    else:
        raise ValueError(f"ROOF_FITTED_JOINT:{member.id}: split at interior analytical nodes before assigning faces")
    offset = cuts[end+"_mm"]
    origin = np.asarray(point)
    arm = (np.asarray(toward) - origin) * (offset / math.dist(point, toward))
    # Move an equivalent wrench to a new datum. Frame loads and stiffness
    # still belong to the declared analytical model.
    translated = {case: [*values[:3], *(np.asarray(values[3:]) - np.cross(arm/1000., values[:3])).tolist()]
                  for case, values in actions.items()}
    return {"member_id": member.id, "end": end, "face_mm": (origin + arm).tolist(),
            "section": {"width_mm": member.width_mm, "depth_mm": member.depth_mm, "material": member.material},
            "offset_mm": offset, "toward_mm": list(toward), "actions": translated}


def _verify_rating_document(digest: Any, verified_documents: set[str]) -> None:
    if not isinstance(digest, str) or re.fullmatch("[0-9a-f]{64}", digest) is None:
        raise ValueError("ROOF_JOINT_ASSESSMENT: engineering document digest required")
    if digest not in verified_documents:
        path = RATING_SCHEDULES / "documents" / digest
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("ROOF_JOINT_ASSESSMENT: referenced engineering document unavailable or changed")
        verified_documents.add(digest)


def bearing_link_application_sha256(frame_basis: str, bearing_id: str, link: dict[str, Any]) -> str:
    """Bind an issued link envelope to the actual geometry, mass and restraint model."""
    from app.services.calculators.roof_frame_analysis import _digest

    return _digest({"frame_basis_sha256": frame_basis, "bearing_id": bearing_id,
                    "link": {key: value for key, value in link.items()
                             if key not in ("axis_actions", "contact_node", "shaft_contact_actions")}})


def _bearing_link_utilizations(
    application: str, link: dict[str, Any], contact: dict[str, Any],
    rating: Any, cases: set[str], verified_documents: set[str], *, coupled: bool = False,
) -> dict[str, float | None]:
    """Check the issued simultaneous signed wrench/motion envelope.

    Version 2 includes signed contact translations in metres, required
    for any mobile translational restraint. Version 1 remains applicable
    to contacts restrained in all three translational DOFs.

    This does not derive pin, anchor, plate, steel or concrete resistances.
    An issued document must qualify the exact assembly and restraint model;
    the solver only supplies its demand. Both interface actions retain
    their reported signs (link on roof, link on support).
    """
    from app.services.calculators.roof_framing_draft import _number, _text

    fields = {"schema", "application_sha256", "detail_ref", "rating_ref", "revision",
              "source_document_sha256", "assembly_materials_ref", "restraint_and_offset_model_ref",
              "interfaces", "contact_rotations"}
    schema = rating.get("schema") if isinstance(rating, dict) else None
    if schema == "scaffold.roof_bearing_link_envelope/2":
        fields.add("contact_translations")
    if (not isinstance(rating, dict) or set(rating) != fields
            or schema not in ("scaffold.roof_bearing_link_envelope/1", "scaffold.roof_bearing_link_envelope/2")
            or rating["application_sha256"] != application):
        raise ValueError("ROOF_JOINT_ASSESSMENT: bearing link rating differs from the actual application")
    # A legacy envelope is applicable only to a translationally restrained
    # contact. Zero movement in one load combination cannot qualify a free DOF.
    if schema == "scaffold.roof_bearing_link_envelope/1" and (
            coupled or "coupled_plate_contacts" in link or any(
                link["restraints_at_contact"][axis] is not True for axis in ("DX", "DY", "DZ"))):
        raise ValueError("ROOF_JOINT_ASSESSMENT: mobile bearing link requires signed translation limits")
    for key in ("detail_ref", "rating_ref", "revision", "assembly_materials_ref", "restraint_and_offset_model_ref"):
        _text(rating[key], "joint_assessment.bearing_link."+key)
    _verify_rating_document(rating["source_document_sha256"], verified_documents)
    interfaces = rating["interfaces"]
    if not isinstance(interfaces, dict) or set(interfaces) != {"axis_on_roof", "contact_on_support"}:
        raise ValueError("ROOF_JOINT_ASSESSMENT: both bearing link interfaces must be rated")
    axes = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
    motions = link["contact_node"]["displacements"]
    demands: list[tuple[tuple[str, ...], Any, Any]] = [
        (axes, interfaces["axis_on_roof"], link["axis_actions"]),
        (axes, interfaces["contact_on_support"], {
            case: [*row["force_kn"], *row["moment_knm"]] for case, row in contact["combinations"].items()}),
        (("rx_rad", "ry_rad", "rz_rad"), rating["contact_rotations"],
         {case: row[3:] for case, row in motions.items()}),
    ]
    if schema == "scaffold.roof_bearing_link_envelope/2":
        demands.append((("dx_m", "dy_m", "dz_m"), rating["contact_translations"],
                        {case: row[:3] for case, row in motions.items()}))
    terms: dict[str, list[float]] = {case: [] for case in sorted(cases)}
    for components, limits, actions in demands:
        if set(actions) != cases:
            raise ValueError("ROOF_JOINT_ASSESSMENT: bearing link demand cases differ from the actual frame")
        if not isinstance(limits, dict) or set(limits) != {"positive", "negative"}:
            raise ValueError("ROOF_JOINT_ASSESSMENT: bearing link signed limits required")
        for sign in limits.values():
            if not isinstance(sign, dict) or set(sign) != set(components):
                raise ValueError("ROOF_JOINT_ASSESSMENT: all bearing link action/motion limits required")
            for axis, value in sign.items():
                if _number(value, "joint_assessment.bearing_link."+axis, positive=False) < 0.:
                    raise ValueError("ROOF_JOINT_ASSESSMENT: negative bearing link limit magnitude")
        for case, values in actions.items():
            for axis, value in zip(components, values, strict=True):
                demand = _number(value, "joint_assessment.bearing_link.demand."+axis, positive=False)
                limit = limits["positive" if demand >= 0. else "negative"][axis]
                terms[case].append(abs(demand)/limit if limit else (math.inf if demand else 0.))
    result: dict[str, float | None] = {}
    for case, ratios in terms.items():
        try:
            total = math.fsum(ratios)
        except OverflowError:
            total = math.inf
        result[case] = total if math.isfinite(total) else None
    return result


def _joint_utilizations(node: dict[str, Any], rating: Any, verified_documents: set[str]) -> dict[str, float | None]:
    """Evaluate the *declared simultaneous* envelope across all interfaces."""
    from app.services.calculators.roof_framing_draft import _number, _text

    expected = {"application_sha256", "detail_ref", "rating_ref", "revision", "source_document_sha256",
                "assembly_materials_ref", "restraint_and_offset_model_ref", "interfaces"}
    if (not isinstance(rating, dict) or set(rating) != expected
            or rating["application_sha256"] != node["application_sha256"]):
        raise ValueError("ROOF_JOINT_ASSESSMENT: rating differs from the fitted assembly application")
    for key in ("detail_ref", "rating_ref", "revision", "assembly_materials_ref", "restraint_and_offset_model_ref"):
        _text(rating[key], "joint_assessment."+key)
    _verify_rating_document(rating["source_document_sha256"], verified_documents)
    interfaces = {f"{end['member_id']}:{end['end']}": end["actions"] for end in node["ends"]}
    bearing = node.get("bearing")
    if bearing:
        interfaces["bearing:"+bearing["bearing_id"]] = bearing["actions"]
    declared = rating["interfaces"]
    if not isinstance(declared, dict) or declared.keys() != interfaces.keys():
        raise ValueError("ROOF_JOINT_ASSESSMENT: rating must cover every connected interface exactly once")
    axes = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
    cases = tuple(next(iter(interfaces.values())))
    terms: dict[str, list[float]] = {case: [] for case in cases}
    for identity, actions in interfaces.items():
        limits = declared[identity]
        if not isinstance(limits, dict) or set(limits) != {"positive", "negative"}:
            raise ValueError("ROOF_JOINT_ASSESSMENT: signed resistance magnitudes required")
        for sign in limits.values():
            if not isinstance(sign, dict) or set(sign) != set(axes):
                raise ValueError("ROOF_JOINT_ASSESSMENT: six explicit resistance components required")
            for key, value in sign.items():
                if _number(value, "joint_assessment."+key, positive=False) < 0:
                    raise ValueError("ROOF_JOINT_ASSESSMENT: negative resistance magnitude")
        for case, values in actions.items():
            for axis, demand in zip(axes, values, strict=True):
                capacity = limits["positive" if demand >= 0 else "negative"][axis]
                terms[case].append(abs(demand)/capacity if capacity else (math.inf if demand else 0.))
    # A zero directional resistance with nonzero demand is a shortfall.
    result: dict[str, float | None] = {}
    for case, ratios in terms.items():
        try:
            total = math.fsum(ratios)
        except OverflowError:
            total = math.inf
        result[case] = total if math.isfinite(total) else None
    return result


def assess_fitted_joints(frame: dict[str, Any], report: dict[str, Any],
                         nodes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    from app.services.calculators.roof_frame_analysis import _digest
    from app.services.calculators.roof_framing_draft import _number, _text
    from app.services.calculators.roof_framing_search import _member_screen

    for bearing_id, binding in report["bearing_nodes"].items():
        contact = report["bearing_contact_demands"][bearing_id]
        # All actions in a joint rating are applied TO the joint: the bearing
        # acts on the joint with the opposite wrench to that on the support.
        link = report.get("bearing_links", {}).get(bearing_id)
        nodes[binding["node_id"]]["bearing"] = {
            "bearing_id": bearing_id, "column_id": binding["column_id"], "contact_mm": contact["contact_mm"],
            "seat_footprint": contact.get("seat_footprint"),
            "actions": (link["axis_actions"] if link is not None else
                        {case: [-v for v in (*row["force_kn"], *row["moment_knm"])]
                         for case, row in contact["combinations"].items()}),
            **({"link_source_sha256": link["source_sha256"], "action_datum_mm": link["axis_point_mm"]}
               if link is not None else {}),
        }
    basis = _digest({key: value for key, value in frame.items() if key != "joint_assessment"})
    for identity, node in nodes.items():
        node["application_sha256"] = _digest({"frame_sha256": basis, "node_id": identity,
            "point_mm": node["point_mm"], "faces": [
                {key: value for key, value in end.items() if key != "actions"} for end in node["ends"]],
            "bearing": {key: value for key, value in node.get("bearing", {}).items() if key != "actions"}})
    ratings = {}
    links = report.get("bearing_links", {})
    link_ratings: dict[str, Any] = {}
    member_check = None
    schedule: dict[str, Any] = {}
    selection = frame.get("joint_assessment")
    compiled = isinstance(selection, dict)
    if "joint_assessment" in frame:
        source = (compile_joint_qualification_schedule(selection, basis) if compiled
                  else _rating_schedule(selection))
        schedule = source
        fields = {"schema", "frame_basis_sha256", "load_basis_ref", "strength_combinations",
                  "serviceability_combinations", "serviceability", "nodes"}
        if source["schema"] == "scaffold.roof_simultaneous_joint_envelopes/2":
            fields.add("bearing_links")
        if (set(source) != fields or source["frame_basis_sha256"] != basis):
            raise ValueError("ROOF_JOINT_ASSESSMENT: invalid schema or stale frame basis")
        if "bearing_links" in source:
            link_ratings = source["bearing_links"]
            if not isinstance(link_ratings, dict) or not link_ratings.keys() <= links.keys():
                raise ValueError("ROOF_JOINT_ASSESSMENT: ratings must reference actual bearing links")
        _text(source["load_basis_ref"], "joint_assessment.load_basis_ref")
        classified: set[str] = set()
        for key in ("strength_combinations", "serviceability_combinations"):
            cases = source[key]
            if (not isinstance(cases, list) or not cases or any(not isinstance(case, str) for case in cases)
                    or len(set(cases)) != len(cases)):
                raise ValueError("ROOF_JOINT_ASSESSMENT: expected distinct classified combinations")
            classified.update(cases)
        if classified != frame["load_combinations"].keys():
            raise ValueError("ROOF_JOINT_ASSESSMENT: every actual combination must be classified")
        limits = source["serviceability"]
        if not isinstance(limits, dict) or set(limits) != {"basis_ref", "span_ratio", "maximum_displacement_mm"}:
            raise ValueError("ROOF_JOINT_ASSESSMENT: serviceability basis and limits required")
        _text(limits["basis_ref"], "joint_assessment.serviceability")
        for key in ("span_ratio", "maximum_displacement_mm"):
            _number(limits[key], "joint_assessment."+key)
        methods = {"linear_section_interaction", "rhs_shear_torsion_screen", "rhs_member_stability_check"}
        if all(methods <= member["combinations"][case].keys() for member in report["members"]
               for case in source["strength_combinations"]):
            member_check = _member_screen({frame["roof_plane_id"]: report}, source)
        ratings = source["nodes"]
        if (not isinstance(ratings, dict) or (not ratings and not (compiled and link_ratings))
                or not ratings.keys() <= nodes.keys()):
            raise ValueError("ROOF_JOINT_ASSESSMENT: ratings must reference actual nodes")
    shortfalls = []
    verified_documents: set[str] = set()
    for identity, rating in sorted(ratings.items()):
        values = _joint_utilizations(nodes[identity], rating, verified_documents)
        nodes[identity]["assembly_check"] = {"utilization_by_combination": values,
            "detail_ref": rating["detail_ref"], "rating_ref": rating["rating_ref"], "revision": rating["revision"]}
        if any(value is None or value > 1 for value in values.values()):
            shortfalls.append(identity)
    link_checks = {}
    link_shortfalls = []
    for bearing_id, rating in sorted(link_ratings.items()):
        application = bearing_link_application_sha256(basis, bearing_id, links[bearing_id])
        values = _bearing_link_utilizations(
            application, links[bearing_id], report["bearing_contact_demands"][bearing_id],
            rating, set(frame["load_combinations"]), verified_documents,
            coupled="coupled_plate_contacts" in frame)
        link_checks[bearing_id] = {
            "application_sha256": application, "utilization_by_combination": values,
            "detail_ref": rating["detail_ref"], "rating_ref": rating["rating_ref"], "revision": rating["revision"],
        }
        if any(value is None or value > 1. for value in values.values()):
            link_shortfalls.append(bearing_id)
    # A supplied component-bound calculation is a screening constraint,
    # never a substitute for an independently verified link rating.
    component_bound_links = {key: link["section_resistance_check"] for key, link in links.items()
                             if "section_resistance_check" in link}
    outside_component_bounds = sorted(
        key for key, check in component_bound_links.items()
        if any(not row["within_component_bounds"] for row in check["combinations"].values()))
    missing_links = sorted(links.keys() - link_ratings.keys())
    missing = sorted(nodes.keys() - ratings.keys())
    unrated = sorted(key for key, row in report["bearing_contact_demands"].items()
                     if "contact_envelope_check" not in row)
    missing_seats = sorted(key for key, row in report["bearing_contact_demands"].items()
                           if not row.get("seat_footprint"))
    bearing_shortfalls = sorted(key for key, row in report["bearing_contact_demands"].items()
                                if any(not check["passes"] for check in
                                       row.get("contact_envelope_check", {}).get("combinations", {}).values()))
    unverified_releases = sorted(f"{member_id}:{end}" for member_id, ends in
                                 report.get("bending_end_release_checks", {}).items() for end, row in ends.items()
                                 if "rotation_capacity_check" not in row)
    return {"scope": "preliminary_against_declared_assembly_envelopes", "frame_basis_sha256": basis,
            "rating_schedule_sha256": _digest(schedule) if compiled else selection,
            **({"rating_schedule_selection": selection} if compiled else {}),
            **({"rating_schedule": schedule} if schedule else {}),
            "nodes": nodes, "unrated_nodes": missing, "unrated_bearings": unrated, "joint_shortfalls": shortfalls,
            "unverified_seats": missing_seats, "bearing_shortfalls": bearing_shortfalls,
            "unrated_releases": unverified_releases, "member_check": member_check,
            **({"unverified_bearing_links": missing_links} if links else {}),
            **({"bearing_links_outside_component_bounds": outside_component_bounds}
               if component_bound_links else {}),
            **({"bearing_link_checks": link_checks, "bearing_link_shortfalls": link_shortfalls}
               if "bearing_links" in schedule and links else {}),
            "preliminary_source_complete": bool(nodes and member_check
                and member_check["status"] == "within_declared_member_bounds"
                and not (missing or unrated or shortfalls or missing_seats or bearing_shortfalls
                         or unverified_releases or missing_links or link_shortfalls
                         or outside_component_bounds))}
