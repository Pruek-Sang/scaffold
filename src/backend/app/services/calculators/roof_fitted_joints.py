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
    if not isinstance(data, dict) or data.get("schema") != "scaffold.roof_simultaneous_joint_envelopes/1":
        raise ValueError("ROOF_JOINT_ASSESSMENT: expected an issued simultaneous joint envelope schedule")
    return data


def select_joint_rating(frame: dict[str, Any], catalog: list[str]) -> str | None:
    from app.services.calculators.roof_frame_analysis import _digest

    basis = _digest(frame)
    matches = [digest for digest in catalog if _rating_schedule(digest).get("frame_basis_sha256") == basis]
    if len(matches) > 1:
        raise ValueError("ROOF_JOINT_ASSESSMENT: multiple issued schedules for the same frame; select a revision")
    return matches[0] if matches else None


def frame_context(composition: DXFCompositionInput) -> dict[str, Any]:
    return {"floors": [{"floor_id": str(row.floor_id), "level_z_mm": row.level_z_mm} for row in composition.floors],
            "columns": [{**asdict(row), "floor_id": str(row.floor_id)} for row in composition.columns]}


def assessed_roofs(composition: DXFCompositionInput | None) -> dict[str, dict[str, Any]]:
    """Only opted-in roofs can resolve the structural gap; replay against actual supports."""
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

    reports = {}
    if composition is not None and composition.roof is not None:
        for plane in composition.roof.planes:
            analysis = (plane.get("properties") or {}).get("frame_analysis")
            if isinstance(analysis, dict) and "joint_assessment" in analysis:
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


def _joint_utilizations(node: dict[str, Any], rating: Any, verified_documents: set[str]) -> dict[str, float | None]:
    """Evaluate the *declared simultaneous* envelope across all interfaces."""
    from app.services.calculators.roof_framing_draft import _text, _number

    expected = {"application_sha256", "detail_ref", "rating_ref", "revision", "source_document_sha256",
                "assembly_materials_ref", "restraint_and_offset_model_ref", "interfaces"}
    if (not isinstance(rating, dict) or set(rating) != expected
            or rating["application_sha256"] != node["application_sha256"]):
        raise ValueError("ROOF_JOINT_ASSESSMENT: rating differs from the fitted assembly application")
    for key in ("detail_ref", "rating_ref", "revision", "assembly_materials_ref", "restraint_and_offset_model_ref"):
        _text(rating[key], "joint_assessment."+key)
    digest = rating["source_document_sha256"]
    if not isinstance(digest, str) or re.fullmatch("[0-9a-f]{64}", digest) is None:
        raise ValueError("ROOF_JOINT_ASSESSMENT: engineering document digest required")
    if digest not in verified_documents:
        path = RATING_SCHEDULES / "documents" / digest
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("ROOF_JOINT_ASSESSMENT: referenced engineering document unavailable or changed")
        verified_documents.add(digest)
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
    member_check = None
    schedule: dict[str, Any] = {}
    if "joint_assessment" in frame:
        source = _rating_schedule(frame["joint_assessment"])
        schedule = source
        fields = {"schema", "frame_basis_sha256", "load_basis_ref", "strength_combinations",
                  "serviceability_combinations", "serviceability", "nodes"}
        if (not isinstance(source, dict) or set(source) != fields
                or source["schema"] != "scaffold.roof_simultaneous_joint_envelopes/1"
                or source["frame_basis_sha256"] != basis):
            raise ValueError("ROOF_JOINT_ASSESSMENT: invalid schema or stale frame basis")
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
        if not isinstance(ratings, dict) or not ratings or not ratings.keys() <= nodes.keys():
            raise ValueError("ROOF_JOINT_ASSESSMENT: ratings must reference actual nodes")
    shortfalls = []
    verified_documents: set[str] = set()
    for identity, rating in sorted(ratings.items()):
        values = _joint_utilizations(nodes[identity], rating, verified_documents)
        nodes[identity]["assembly_check"] = {"utilization_by_combination": values,
            "detail_ref": rating["detail_ref"], "rating_ref": rating["rating_ref"], "revision": rating["revision"]}
        if any(value is None or value > 1 for value in values.values()):
            shortfalls.append(identity)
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
            "rating_schedule_sha256": frame.get("joint_assessment"),
            **({"rating_schedule": schedule} if schedule else {}),
            "nodes": nodes, "unrated_nodes": missing, "unrated_bearings": unrated, "joint_shortfalls": shortfalls,
            "unverified_seats": missing_seats, "bearing_shortfalls": bearing_shortfalls,
            "unrated_releases": unverified_releases, "member_check": member_check,
            **({"unverified_bearing_links": sorted(report["bearing_links"])}
               if report.get("bearing_links") else {}),
            "preliminary_source_complete": bool(nodes and member_check and not report.get("bearing_links")
                and member_check["status"] == "within_declared_member_bounds"
                and not (missing or unrated or shortfalls or missing_seats or bearing_shortfalls or unverified_releases))}
