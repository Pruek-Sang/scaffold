"""Descriptive review status for a numerically checked but unqualified roof.

This does not change the CAD oracle, waive source requirements, grant
engineering ratings, or approve a design for construction.
"""
from __future__ import annotations

import json
from io import StringIO
from typing import Any

import ezdxf

from app.services.calculators.roof_multiport_qualification import current_design_qualification
from app.services.calculators.roof_multiport_reanalysis import digest


def preliminary_roof_review(
    manifest: dict[str, Any], bundle: dict[str, bytes],
    checks: list[dict[str, Any]], local_errors: list[str],
    cross_verdict: str | None,
) -> dict[str, Any] | None:
    """Expose the narrow, independently replayed draft scope, not a PASS."""
    try:
        if cross_verdict not in {"PASS", "NEEDS_EVIDENCE"}:
            return None
        local = [r for r in checks if r["check"] == "drawing_sheet_scorecard_local_contract"]
        if len(local) != 1 or local[0]["pass"] is not False:
            return None
        if any(r.get("pass") is not True for r in checks if r["check"] not in {
                "drawing_sheet_scorecard_local_contract", "cross_artifact_floor_plan_pdf"}):
            return None
        required = {"drawing_set_model_hash", "drawing_set_semantic_hash",
                    "drawing_sheet_scorecard_anti_forgery", "drawing_sheet_scorecard_hash"}
        if not required <= {r["check"] for r in checks if r.get("pass") is True}:
            return None
        failed = local[0]["failed_sheets"]
        details = local[0]["failed_sheet_details"]
        if (not failed or len(set(failed)) != len(failed)
                or [row["layout_name"] for row in details] != failed
                or local_errors != ["Auxiliary sheets below local Phase 28 contract: " + ", ".join(failed)]):
            return None
        model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
        plane, = model["composition"]["roof"]["planes"]
        props = plane["properties"]
        report = props["frame_analysis_report"]
        raw = props["frame_analysis"]
        if (report["roof_plane_id"] != str(plane["id"])
                or report["source_sha256"] != digest(raw)
                or report["capacity_approval"] is not False
                or report["whole_roof_approval"] is not False):
            return None
        q = report["multiport_qualification"]
        physical = report["multiport_reanalysis"]
        if any(physical["shortfalls"].values()):
            return None
        basic = q["basic_component_screen"]
        if (basic["all_component_screens_pass"] is not True
                or basic["capacity_approval"] is not False
                or not basic["items"]
                or set(basic["items"]) != set(q["items"])
                or any(row["status"] != "PASS" for row in basic["items"].values())):
            return None
        kinds = ("whole_joint", "bearing_link", "bearing_contact")
        counts = basic["counts"]
        if set(counts) != set(kinds):
            return None
        for kind in kinds:
            expected = sum(row["kind"] == kind for row in q["items"].values())
            if not expected or counts[kind] != {
                    "required": expected, "pass": expected, "fail": 0, "incomplete": 0}:
                return None

        # Only disclosed roof-structure gaps are within this draft scope.
        # Generic elevation markers must also identify the actual gap code.
        for row in details:
            layout = row["layout_name"]
            marker = "ROOF_STRUCTURE_NEEDS_DATA" if layout == "ROOF-PLAN" else "ELEVATION_ROOF_SOURCE_GAP"
            if layout not in {"ROOF-PLAN", "ELEV-SOUTH", "ELEV-NORTH", "ELEV-EAST", "ELEV-WEST"}:
                return None
            if set(row["hard_failures"]) - {"unresolved_source_markers", "unresolved_entity_source_status"}:
                return None
            criterion, = row["failed_criteria"]
            if criterion["name"] != "no_unresolved_source_markers":
                return None
            evidence = criterion["evidence"]
            if evidence["missing_data_markers"] != [marker]:
                return None
            if layout != "ROOF-PLAN":
                document = ezdxf.read(StringIO(bundle[row["dxf_file"]].decode("utf-8-sig")))
                if not evidence["unresolved_entities"]:
                    return None
                for entity in evidence["unresolved_entities"]:
                    if entity["marker"] != marker or entity["source_status"] != "needs_engineer_input":
                        return None
                    tags = {tag.value for tag in document.entitydb[entity["handle"]].get_xdata("SCAFFOLD")}
                    if not {marker, "gap_code=ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT",
                            "roof_plane_id=" + str(plane["id"])} <= tags:
                        return None
            elif evidence["unresolved_entities"]:
                return None
        design = current_design_qualification(q)
        if design is not None and any(row["status"] == "FAIL" for row in design["items"].values()):
            return None
        if any(row["shortfalls"] for row in q["counts"].values()):
            return None
        return {
            "schema": "scaffold.cad_preliminary_roof_review/1",
            "status": "COMPONENT_SCREEN_COMPLETE_ENGINEERING_PENDING",
            "roof_plane_id": str(plane["id"]),
            "frame_source_sha256": report["source_sha256"],
            "basic_component_counts": counts,
            "engineering_rating_counts": (design["counts"] if design is not None else q["counts"]),
            "load_basis_status": "INCOMPLETE" if q["load_basis"] is None else "REVIEWED",
            "wind_basis_kind": raw["roof_normal_pressure_transfer"].get("wind_design_basis", {}).get("basis_kind"),
            "unresolved_sheets": failed,
            "cross_artifact_verdict": cross_verdict,
            "capacity_approval": False,
            "construction_approval": False,
            "strict_acceptance_changed": False,
        }
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, ezdxf.DXFError):
        return None
