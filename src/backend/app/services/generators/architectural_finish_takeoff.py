"""Measure source-bound ceiling and roof coverings for the unpriced BOQ."""

from __future__ import annotations

import math
from itertools import combinations
from typing import Any

from shapely.geometry import Polygon

from app.services.generators.base import GeneratorInput
from app.services.generators.ceiling_finish_model import board_areas_m2, validate_ceiling_finishes
from app.services.generators.geometry_loader import validate_frozen_roof_geometry


def architectural_finish_takeoff(input_data: GeneratorInput) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    findings: list[str] = []
    source = input_data.dxf_composition
    if source is None:
        return {"rows": rows, "findings": ["Ceiling and roof covering geometry unavailable."]}

    finishes = validate_ceiling_finishes(source.floors, spec_id=input_data.spec_id, spec_json=input_data.spec_json)
    missing_ceilings = 0
    for floor in source.floors:
        for room in floor.rooms:
            finish = finishes.get(str(room.get("id")))
            if finish is None:
                missing_ceilings += 1
                continue
            points = room.get("boundary_vertices") or []
            if len(points) < 3:
                findings.append(f"Ceiling: {room['name']} requires a sourced room boundary.")
                continue
            # The persisted DXF transport supplies ordered vertices in millimetres.
            areas = board_areas_m2(finish, points)
            rows.append({
                "kind": "Ceiling finish", "label": room["name"], "floor_number": floor.floor_number,
                "material_ref": finish.material_ref, "area_m2": areas["total_m2"],
                **({"board_areas_m2": areas} if finish.drops else {}),
                "source_id": finish.finish_id, "room_id": finish.room_id, "floor_id": finish.floor_id,
                "spec_id": finish.source_id, "source_path": finish.source_path,
                "source_status": finish.source_status,
                "basis": ("Net ceiling and vertical beam returns" if finish.drops
                          else "Room boundary less declared ceiling voids"),
                "boundary_mm": points, "voids_mm": finish.voids_mm, "price_status": "UNPRICED",
            })
    if missing_ceilings:
        findings.append(f"Ceiling: {missing_ceilings} room(s) have no declared finish.")

    seen_roofs: set[str] = set()
    coverings = []
    for plane in source.roof.planes if source.roof else ():
        label = str(plane.get("label") or "Roof")
        identity = str(plane.get("id") or "")
        ref = plane.get("source_ref") or {}
        material = str(plane.get("material") or "").strip()
        vertices = plane.get("vertices") or []
        solved = (plane.get("properties") or {}).get("solved_geometry")
        if (not identity or ref.get("source_id") != identity or ref.get("source_table") != "bim.roof_planes"
                or not material or len(vertices) < 3 or solved is None):
            findings.append(f"Roof covering: {label} requires a sourced material and frozen roof surface.")
            continue
        if identity in seen_roofs:
            raise ValueError(f"Duplicate roof covering source {identity}")
        seen_roofs.add(identity)
        model = validate_frozen_roof_geometry(solved, vertices)
        area = model["surface_area_m2"]
        if type(area) not in (int, float) or not math.isfinite(area) or area <= 0:
            raise ValueError(f"Invalid roof covering surface area for {identity}")
        row = {
            "kind": "Roof covering", "label": label, "floor_id": plane.get("floor_id"),
            "material_ref": material, "area_m2": area, "source_id": identity,
            "source_table": ref["source_table"], "source_status": plane.get("source_status"),
            "geometry_sha256": model["geometry_sha256"], "price_status": "UNPRICED",
            "basis": "Gross sloped surface for this roof before intersections, laps and waste",
        }
        rows.append(row)
        footprint = Polygon([point[:2] for point in model["boundary_mm"]])
        coverings.append((row, footprint))
    overlaps: set[str] = set()
    for (left, a), (right, b) in combinations(coverings, 2):
        if a.is_valid and b.is_valid and a.intersection(b).area > 1.0:
            overlaps.update((left["source_id"], right["source_id"]))
    for covering, footprint in coverings:
        if footprint.is_valid and not footprint.is_empty and covering["source_id"] not in overlaps:
            covering["net_geometric_area_m2"] = covering["area_m2"]
            covering["basis"] = "Sloped surface of a non-overlapping frozen roof footprint before laps and waste"
    if not source.roof or not source.roof.planes:
        findings.append("Roof covering: frozen roof inventory unavailable.")
    return {"rows": rows, "findings": findings}
