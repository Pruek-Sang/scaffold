"""Resolve preliminary brick wall assignments without changing source geometry."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any


def assign_preliminary_brick_types(
    walls: list[dict[str, Any]], entries: Sequence[Any],
) -> dict[str, Any]:
    """Bind only an exact, unambiguous material/geometry match."""
    candidates: dict[Decimal, list[Any]] = {}
    for entry in entries:
        data = entry.data or {}
        thickness = data.get("thickness_mm")
        if (data.get("material") == "brick" and data.get("structural") is False
                and str(data.get("standard_ref") or "").strip()
                and type(thickness) is int and thickness > 0):
            candidates.setdefault(Decimal(thickness) / 1000, []).append(entry)

    parameters = []
    findings = []
    for wall in walls:
        if (wall.get("wall_type_code") or wall.get("is_structural") is not False
                or wall.get("source") != "ai" or wall.get("status") != "preliminary"
                or wall.get("source_geometry_design_run_id") is not None):
            continue
        thickness_m = Decimal(str(wall["thickness_m"]))
        matches = candidates.get(thickness_m, [])
        if len(matches) != 1:
            findings.append({
                "wall_id": wall["id"], "thickness_mm": float(thickness_m * 1000),
                "status": "NEEDS_EVIDENCE",
                "reason": "MISSING_EXACT_NONSTRUCTURAL_BRICK_TYPE" if not matches else "AMBIGUOUS_BRICK_TYPE",
            })
            continue
        entry, = matches
        wall["wall_type_code"] = entry.code
        parameters.append({
            "wall_id": wall["id"], "field": "wall_type_code", "value": entry.code,
            "unit": "catalog_code", "thickness_mm": entry.data["thickness_mm"],
            "catalog_entry_id": str(entry.id), "standard_ref": entry.data["standard_ref"],
            **({"catalog_source_url": entry.data["source_url"], "catalog_source_scope": entry.data["source_scope"]}
               if entry.data.get("source_url") and entry.data.get("source_scope") else {}),
            "source": "catalog_entries", "status": "PRELIMINARY",
            "review_status": "ENGINEER REVIEW REQUIRED",
            "method": "exact non-structural brick family and as-modeled thickness",
        })
    return {
        "schema": "scaffold.preliminary_wall_catalog/1",
        "parameters": sorted(parameters, key=lambda row: row["wall_id"]),
        "findings": sorted(findings, key=lambda row: row["wall_id"]),
    }
