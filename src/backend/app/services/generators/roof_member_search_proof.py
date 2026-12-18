"""Self-contained candidate-search source bound to delivered CAD geometry."""
from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from typing import Any, NoReturn

SCHEMA = "scaffold.roof_member_search_delivery/1"
BINDING = "member_search_sha256"
PROOF_MEMBER = "proofs/roof_member_search.json"
SCOPE = "declared_member_bounds_only"


def member_search_digest(search: dict[str, Any]) -> str:
    """Hash selection meaning; the proof separately binds Run/export ownership."""
    return hashlib.sha256(json.dumps(search, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def build_member_search_proof(snapshot: Any, lineage: dict[str, str]) -> dict[str, Any] | None:
    from app.services.calculators.roof_framing_draft import KEY, read_roof_framing_basis

    if not isinstance(snapshot, dict) or "candidate_search" not in (snapshot.get(KEY) or {}):
        return None
    basis = read_roof_framing_basis(snapshot)
    assert basis is not None
    _check_lineage(snapshot, lineage)
    return {"schema": SCHEMA, "scope": basis["candidate_search"]["scope"], "lineage": dict(lineage),
            "basis_sha256": basis["basis_sha256"], "architecture_snapshot": deepcopy(snapshot)}


def _check_lineage(snapshot: dict[str, Any], lineage: dict[str, str]) -> None:
    if (set(lineage) != {"project_id", "spec_id", "design_run_id", "export_id"}
            or any(not isinstance(value, str) or not value for value in lineage.values())):
        raise ValueError("ROOF_MEMBER_SEARCH_PROOF: complete export lineage required")
    for key in ("project_id", "spec_id", "design_run_id"):
        if snapshot.get(key) != lineage[key]:
            raise ValueError("ROOF_MEMBER_SEARCH_PROOF: snapshot "+key+" differs from export")


def verify_member_search_proof(
    proof: dict[str, Any], composition: dict[str, Any], lineage: dict[str, str],
) -> dict[str, Any]:
    """Recompute all candidates, then bind actual delivered roofs and supports."""
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions, read_roof_framing_basis,
    )

    def fail(message: str) -> NoReturn:
        raise ValueError("ROOF_MEMBER_SEARCH_PROOF: "+message)

    fields = {"schema", "scope", "lineage", "basis_sha256", "architecture_snapshot"}
    from app.services.calculators.roof_framing_search import ASSEMBLY_SCOPE, DRAFT_SCOPE

    if set(proof) != fields or proof["schema"] != SCHEMA or proof["scope"] not in (SCOPE, ASSEMBLY_SCOPE, DRAFT_SCOPE):
        fail("invalid delivery schema/scope")
    if proof["lineage"] != lineage:
        fail("export lineage differs")
    snapshot = proof["architecture_snapshot"]
    if not isinstance(snapshot, dict):
        fail("frozen architecture snapshot required")
    _check_lineage(snapshot, lineage)
    basis = read_roof_framing_basis(snapshot)
    if (basis is None or "candidate_search" not in basis or basis["basis_sha256"] != proof["basis_sha256"]
            or basis["candidate_search"]["scope"] != proof["scope"]):
        fail("recomputed candidate search differs from declared basis")

    def inventory(rows: Any, key: str, label: str) -> dict[str, dict[str, Any]]:
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            fail(label+" inventory required")
        identities = [row.get(key) for row in rows]
        if any(not isinstance(identity, str) or not identity for identity in identities):
            fail(label+" identities required")
        if len(identities) != len(set(identities)):
            fail(label+" duplicate identities")
        return dict(zip(identities, rows, strict=True))

    source_floors = inventory(snapshot["floors"], "id", "source floors")
    actual_floors = inventory(composition["floors"], "floor_id", "delivered floors")
    if source_floors.keys() != actual_floors.keys():
        fail("delivered floor inventory differs")
    for identity, floor in source_floors.items():
        expected = float(floor["level_z_m"])*1000
        observed = actual_floors[identity]["level_z_mm"]
        if isinstance(observed, bool) or not math.isclose(observed, expected, rel_tol=0., abs_tol=1e-6):
            fail("delivered floor elevation differs: "+identity)
    source_columns = inventory(snapshot["ancillary_geometry"]["columns"], "id", "source columns")
    actual_columns = inventory(composition["columns"], "id", "delivered columns")
    if source_columns.keys() != actual_columns.keys():
        fail("delivered column inventory differs")
    pairs = (("x_m", "x_mm"), ("y_m", "y_mm"), ("section_width_m", "width_mm"),
             ("section_depth_m", "depth_mm"), ("height_m", "height_mm"))
    for identity, column in source_columns.items():
        actual = actual_columns[identity]
        if actual["floor_id"] != column["floor_id"]:
            fail("delivered column floor differs: "+identity)
        for source_key, actual_key in pairs:
            observed = actual[actual_key]
            if (isinstance(observed, bool) or not isinstance(observed, (int, float))
                    or not math.isclose(observed, float(column[source_key])*1000, rel_tol=0., abs_tol=1e-6)):
                fail("delivered column geometry differs: "+identity+":"+actual_key)
    roofs = inventory(snapshot["ancillary_geometry"]["roof_planes"], "id", "source roofs")
    delivered = inventory(composition["roof"]["planes"], "id", "delivered roofs")
    if roofs.keys() != delivered.keys():
        fail("delivered roof inventory differs")
    reports = calculate_draft_gravity_reactions(snapshot, basis)
    project_wind = basis["candidate_search"]["declaration"].get("project_wind")
    for identity, roof in roofs.items():
        props, actual = roof["properties"], delivered[identity]
        actual_props = actual["properties"]
        if (actual.get("floor_id") != roof["floor_id"]
                or actual_props.get(BINDING) != member_search_digest(basis["candidate_search"])):
            fail("delivered roof owner/basis differs: "+identity)
        for key in ("solved_geometry", "structure_layout", "structure_bearings", "frame_analysis"):
            if actual_props.get(key) != props[key]:
                fail("delivered roof "+key+" differs: "+identity)
        if actual_props.get("frame_analysis_report") != reports[identity]:
            fail("delivered selected frame result differs: "+identity)
        if project_wind is not None:
            from app.services.calculators.roof_load_review_scope import wind_enclosure_digest

            if wind_enclosure_digest(actual, composition, actual_props["frame_analysis"]) != project_wind["geometry_sha256"]:
                fail("delivered enclosure differs from the project wind source")
    search: dict[str, Any] = basis["candidate_search"]
    return deepcopy(search)


def check_member_search_bundle(
    manifest: dict[str, Any], bundle: dict[str, bytes], composition: dict[str, Any],
) -> dict[str, Any] | None:
    """A source binding requires an actual hashed proof, not just a receipt."""
    planes = (composition.get("roof") or {}).get("planes", [])
    bindings = [plane.get("properties", {}).get(BINDING) for plane in planes]
    claimed = any(binding is not None for binding in bindings)
    reference = manifest.get("roof_member_search")
    if not claimed and reference is None:
        return None
    if not claimed or any(not isinstance(binding, str) or not binding for binding in bindings):
        raise ValueError("ROOF_MEMBER_SEARCH_PROOF: incomplete roof search binding")
    if (not isinstance(reference, dict) or set(reference) != {"schema", "proof", "sha256"}
            or reference["schema"] != SCHEMA or reference["proof"] != PROOF_MEMBER):
        raise ValueError("ROOF_MEMBER_SEARCH_PROOF: missing complete delivery proof reference")
    body = bundle.get(PROOF_MEMBER)
    if body is None or hashlib.sha256(body).hexdigest() != reference["sha256"]:
        raise ValueError("ROOF_MEMBER_SEARCH_PROOF: missing or changed delivery proof bytes")
    proof = json.loads(body)
    if not isinstance(proof, dict):
        raise ValueError("ROOF_MEMBER_SEARCH_PROOF: delivery object required")
    return verify_member_search_proof(proof, composition,
                                    {key: str(manifest[key]) for key in ("project_id", "spec_id", "design_run_id", "export_id")})
