"""Replay independently issued contact evidence alongside numerical checks.

The existing engineering-document archive is a curated trust boundary, not
an upload or issuance API. A checksum alone does not certify engineering.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

SELECTOR = "scaffold.roof_bearing_contact_envelope/3"
SCHEMA = "scaffold.roof_bearing_contact_qualification/1"


def is_qualification_selector(value: Any) -> bool:
    return isinstance(value, dict) and value.get("schema") == SELECTOR


def physical_frame_digest(frame: dict[str, Any]) -> str:
    """Exclude only post-analysis qualification selectors, not physical inputs."""
    from app.services.calculators.roof_frame_analysis import _digest

    source = {k: v for k, v in frame.items() if k != "joint_assessment"}
    source["supports"] = [
        {k: v for k, v in row.items() if k != "contact_envelope"}
        if is_qualification_selector(row.get("contact_envelope")) else row
        for row in source["supports"]
    ]
    return _digest(source)


def flexible_contact_case_bounds(row: dict[str, Any]) -> dict[str, Any]:
    """Existing component-screen criteria, shared by replay and search."""
    plate = row["flexible_plate_check"]
    concrete = row["known_concrete_interaction"]
    ratio = max(plate["plate_elastic_utilization"],
                plate["coarse_plate_elastic_vm_corner_bound_mpa"]/plate["plate_yield_limit_mpa"])
    steel = max(row["conditional_steel_interaction"])
    pullout = max(row["conditional_pullout_utilization"])
    interaction = concrete["interaction_1_5"] if concrete is not None else None
    return {"plate": ratio, "steel": steel, "pullout": pullout, "concrete": interaction,
            **({"edge_tolerance": max(row["edge_tolerance_check"]["maximum_utilization"],
                                      row["edge_tolerance_check"]["interaction_with_nominal_cone_pullout_pryout"])}
               if "edge_tolerance_check" in row else {})}


def component_shortfalls(calc: dict[str, Any], case: str) -> list[str]:
    row = calc["cases"][case]
    ratios = flexible_contact_case_bounds(row)
    reasons = [key for key, value in ratios.items()
               if value is None or not math.isfinite(value) or value < 0. or value > 1.]
    if "splitting_reinforcement_geometry" in calc["basis"] and (
            not calc["basis"]["splitting_reinforcement_geometry"]["within_geometry_bounds"]
            or not row.get("splitting_reinforcement_check", {}).get("within_component_bounds")):
        reasons.append("splitting_reinforcement")
    if "edge_tolerance_geometry" in calc["basis"] and not row.get(
            "edge_tolerance_check", {}).get("within_component_bounds"):
        reasons.append("edge_tolerance")
    return sorted(set(reasons))


def _read_issued_manifest(digest: Any, verified: set[str]) -> dict[str, Any]:
    from app.services.calculators import roof_fitted_joints as joints

    joints._verify_rating_document(digest, verified)
    content = (joints.RATING_SCHEDULES / "documents" / digest).read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("ROOF_CONTACT_QUALIFICATION: issued manifest checksum mismatch")
    try:
        data = json.loads(content)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("ROOF_CONTACT_QUALIFICATION: invalid issued manifest") from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError("ROOF_CONTACT_QUALIFICATION: expected issued contact manifest")
    return data


def select_contact_qualifications(frame: dict[str, Any], catalog: list[str]) -> dict[str, dict[str, str]]:
    """Match archived evidence to the actual candidate, not to its profile name.

    An absent match is deliberately left unrated. A stale matching manifest,
    unknown bearing or duplicate revision is rejected, not silently skipped.
    The full evidence and independent calculation are checked in solver replay.
    """
    basis = physical_frame_digest(frame)
    verified: set[str] = set()
    matches: dict[str, dict[str, str]] = {}
    bearings = {row["bearing_id"] for row in frame["supports"]}
    for digest in sorted(catalog):
        data = _read_issued_manifest(digest, verified)
        if data.get("frame_basis_sha256") != basis:
            continue
        bid = data.get("bearing_id")
        if not isinstance(bid, str) or bid not in bearings or bid in matches:
            raise ValueError("ROOF_CONTACT_QUALIFICATION: unknown bearing or ambiguous issued revision")
        matches[bid] = {"schema": SELECTOR, "qualification_sha256": digest}
    return matches


def replay_contact_qualification(selector: Any, frame: dict[str, Any], bearing_id: str,
                                 column_id: str, contact: dict[str, Any]) -> dict[str, Any]:
    """Read a complete issued manifest; never infer limits from demand.

    A qualified external document must cover each explicitly open local
    calculation gap, including stiffness and full support load path. Known
    component shortfalls are still controlling. Keep the raw calculation
    and its incomplete scope unchanged.
    """
    from app.services.calculators import roof_fitted_joints as joints
    from app.services.calculators.roof_frame_analysis import _digest

    def fail(message: str) -> None:
        raise ValueError("ROOF_CONTACT_QUALIFICATION: " + message)

    if not is_qualification_selector(selector) or set(selector) != {"schema", "qualification_sha256"}:
        fail("expected a single issued qualification selector")
    calc = contact.get("anchor_contact_calculation") or {}
    if (calc.get("schema") != "scaffold.roof_embedded_anchor_contact_calculation/3"
            or frame.get("coupled_plate_contacts", {}).get("schema") not in (
                "scaffold.roof_coupled_plate_contacts/2", "scaffold.roof_coupled_plate_contacts/3")):
        fail("actual coupled flexible contact calculation required")
    cases = set(frame["load_combinations"])
    if not cases or set(calc["cases"]) != cases or set(contact["combinations"]) != cases:
        fail("complete actual load combinations required")
    verified: set[str] = set()
    digest = selector["qualification_sha256"]
    data = _read_issued_manifest(digest, verified)
    expected = {
        "schema": SCHEMA, "frame_basis_sha256": physical_frame_digest(frame),
        "bearing_id": bearing_id, "column_id": column_id, "action_datum": "embedded_plate_top",
        "application_sha256": contact["embedded_contact_application_sha256"],
        "geometry_source_sha256": contact["seat_footprint"]["geometry_source_sha256"],
        "calculation_sha256": _digest(calc),
    }
    fields = set(expected) | {"detail_ref", "basis_ref", "positive_limits", "negative_limits",
                              "source_document_sha256", "gap_evidence"}
    if (not isinstance(data, dict) or set(data) != fields
            or any(data.get(k) != v for k, v in expected.items())):
        fail("issued manifest differs from actual frame, geometry or calculated cases")
    gaps = data["gap_evidence"]
    if not isinstance(gaps, dict) or set(gaps) != set(calc["unverified"]):
        fail("issued evidence must address every calculation gap exactly")
    for ref in [data["source_document_sha256"], *gaps.values()]:
        if ref == digest:
            fail("manifest cannot serve as its own independent evidence")
        joints._verify_rating_document(ref, verified)
    # Return only the normal signed envelope shape plus a replay receipt.
    # Normal solver validation independently evaluates the limits.
    return {
        "envelope": {"schema": "scaffold.roof_bearing_contact_envelope/2",
                     **{k: data[k] for k in ("column_id", "detail_ref", "basis_ref",
                         "positive_limits", "negative_limits", "geometry_source_sha256",
                         "application_sha256", "action_datum", "source_document_sha256")}},
        "receipt": {"schema": SCHEMA, "qualification_sha256": digest,
                    "calculation_sha256": expected["calculation_sha256"],
                    "frame_basis_sha256": expected["frame_basis_sha256"],
                    "gap_evidence": gaps,
                    "component_shortfalls_by_case": {
                        case: component_shortfalls(calc, case) for case in sorted(cases)},
                    "capacity_approval": False},
    }
