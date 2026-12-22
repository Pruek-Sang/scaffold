"""Plane-specific notes for the editable roof plan, cuts and elevations."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import re
from typing import Any

from app.services.generators.roof_drainage_model import RoofDrainageHydraulics, roof_hydraulic_evidence
from app.services.generators.roof_structure_model import RoofStructureLayout


def roof_sheet_review(
    plane: dict[str, Any], hydraulics: RoofDrainageHydraulics | None,
    structure: RoofStructureLayout | None = None,
) -> dict[str, Any] | None:
    """Rebuild the draft from its delivered members. A screen never qualifies joints or outlets."""
    from app.services.calculators.roof_draft_design import read_draft_design
    from app.services.calculators.roof_geometry import DECLARED_HIP_SOLVER_ID

    draft = read_draft_design(plane)
    solved = plane["properties"]["solved_geometry"]
    if draft is None and (solved.get("solver_id") != DECLARED_HIP_SOLVER_ID
                          or structure is None or hydraulics is None):
        return None
    identity = str(plane["id"])
    geometry = solved["geometry_sha256"]
    if hydraulics is not None and (hydraulics.roof_plane_id != identity
                                   or hydraulics.roof_geometry_sha256 != geometry):
        raise ValueError(f"CAD roof review: foreign hydraulic report on {identity}")
    # Composition DXF carries "label", while the native run snapshot uses "plane_label".
    label = str(plane.get("label") or plane.get("plane_label") or "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,14}", label):
        label = geometry[:8]
    evidence = roof_hydraulic_evidence(hydraulics) if hydraulics else None
    if draft is None:
        # HIP's drawing model contains the validated axes, not the civil frame register.
        # Recompute a drawing digest without treating member references as frame checks.
        if structure is None or hydraulics is None or not structure.members:
            return None
        if structure.roof_plane_id != identity or structure.roof_geometry_sha256 != geometry:
            raise ValueError(f"CAD roof review: foreign structure layout on {identity}")
        digest = hashlib.sha256(json.dumps(
            [structure.layout_sha256, asdict(hydraulics)], sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        ).encode()).hexdigest()
        basis = {
            "source_scope": "hip_member_axes_and_drainage", "draft_sha256": digest,
            "structure_layout_sha256": structure.layout_sha256, "member_axes": len(structure.members),
            "drafted": [], "member_checks": None, "member_checks_passed": None,
        }
    else:
        basis = {
            "draft_sha256": draft["checksum"], "drafted": draft["drafted"],
            "member_checks": len(draft["checks"]),
            "member_checks_passed": sum(row["passes"] is True for row in draft["checks"]),
        }
    return {
        "roof_plane_id": identity, "label": label, "geometry_sha256": geometry,
        **basis,
        "drainage_layout_sha256": hydraulics.layout_sha256 if hydraulics else None,
        "missing": evidence["missing"] if evidence else {"hydraulics": [identity]},
        "shortfalls": evidence["shortfalls"] if evidence else {},
        "status": "PRELIMINARY", "construction_release": False,
    }


def review_text(review: dict[str, Any] | None, code: str, fallback: str) -> str:
    """Name the actual plane and the remaining checks, keeping the original gap code in XDATA."""
    if review is None:
        return fallback
    drafted = review["drafted"]
    messages = {}
    if "structure" in drafted and review["member_checks"]:
        messages["ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"] = (
            f"MEMBERS {review['member_checks_passed']}/{review['member_checks']} DRAFT - VERIFY FRAME")
    elif review.get("member_axes"):
        messages["ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"] = (
            f"{review['member_axes']} AXES ON PLAN - VERIFY FRAME")
    if review["shortfalls"]:
        messages["ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"] = "DRAINAGE SHORTFALL - REVISE"
    elif set(review["missing"]) == {"receiver_ratings"}:
        count = len(review["missing"]["receiver_ratings"])
        messages["ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"] = f"DRAINAGE - UNRATED RECEIVERS {count}"
    if "fascia" in drafted:
        messages["FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW"] = "FASCIA - VERIFY PRICE / BOQ"
        messages["FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT"] = "FASCIA - VERIFY MATERIAL / FIXING"
    if "footprint" in drafted:
        messages["ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT"] = "VERIFY DRAFT ROOF ENVELOPE"
    if "soffit" in drafted:
        messages["SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT"] = "VERIFY DRAFT SOFFIT ASSEMBLY"
    return f"{review['label']} / {messages.get(code, fallback)}"
