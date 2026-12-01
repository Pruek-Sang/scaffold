"""Independently classify saved annotation paths; never waive wires or overlaps."""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import LineString, Point

from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.cad_package_contract import annotation_leader_crossings_allowed


ANNOTATION_ROLES = frozenset({
    "SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT", "SANITARY_ROOM_CALLOUT",
    "RCP_DEVICE_LEADER", "RCP_DEVICE_CALLOUT", "POWER_DEVICE_CALLOUT",
    "RCP_ROOM_CALLOUT", "ARCH_ROOM_CALLOUT",
})


def inspect_actual_annotation_crossings(document: Any, sheet: dict[str, Any],
                                      metrics: dict[str, Any]) -> dict[str, Any]:
    """Use Shapely saved segments rather than the routing/gate predicates."""
    identity = sheet["sheet_id"]
    layout = document.layout(identity)
    viewport = gate._active_viewport(layout)
    paths, errors = [], []
    for paper, entities in ((False, gate._visible_viewport_entities(document, viewport)), (True, layout)):
        for entity in entities:
            roles = ANNOTATION_ROLES.intersection(gate._xdata_values(entity))
            if not roles or entity.dxftype() not in {"LWPOLYLINE", "ARC"}:
                continue
            data = gate._xdata_mapping(entity)
            source = next((data[key] for key in ("fixture_id", "route_id", "device_id", "room_id") if data.get(key)), None)
            if not source or data.get("cad_sheet_id") != identity:
                errors.append(f"ANNOTATION_SOURCE_SCOPE:{identity}:{entity.dxf.handle}")
                continue
            if entity.dxftype() != "LWPOLYLINE" or entity.has_arc or entity.closed:
                errors.append(f"ANNOTATION_PATH_RECIPE:{identity}:{source}")
                continue
            points = [(float(x), float(y)) for x, y in entity.get_points("xy")]
            if paper:
                points = [gate._paper_to_model(viewport, point) for point in points]
            if len(points) < 2 or any(not math.isfinite(value) for point in points for value in point):
                errors.append(f"ANNOTATION_PATH_POINTS:{identity}:{source}")
                continue
            path = LineString(points)
            if not path.is_simple:
                errors.append(f"ANNOTATION_SELF_INTERSECTION:{identity}:{source}")
            paths.append({"source": source, "roles": sorted(roles), "path": path, "points": points})
    crossings = []
    for index, left in enumerate(paths):
        for right in paths[index+1:]:
            pair = f"{left['source']} <> {right['source']}"
            if left["source"] == right["source"]:
                errors.append(f"ANNOTATION_DUPLICATE_SOURCE:{identity}:{pair}")
            shared = left["path"].intersection(right["path"])
            if shared.length > 1e-6:
                errors.append(f"ANNOTATION_SHARED_TRUNK:{identity}:{pair}:length_mm={shared.length}")
            points = set()
            for a, b in zip(left["points"], left["points"][1:]):
                for c, d in zip(right["points"], right["points"][1:]):
                    intersection = LineString((a, b)).intersection(LineString((c, d)))
                    if isinstance(intersection, Point) and min(
                        intersection.distance(Point(endpoint)) for endpoint in (a, b, c, d)
                    ) > 1.0:
                        points.add((round(intersection.x, 8), round(intersection.y, 8)))
            if points:
                crossings.append({"left": left["source"], "right": right["source"],
                                  "left_roles": left["roles"], "right_roles": right["roles"],
                                  "points_model_mm": sorted(points)})
    allowed = annotation_leader_crossings_allowed(sheet)
    if crossings and not allowed:
        errors.append(f"ANNOTATION_CROSSING_NOT_AUTHORIZED:{identity}:count={len(crossings)}")
    if metrics["leader_intersection_count"] != len(crossings):
        errors.append(f"ANNOTATION_INTERSECTION_COUNT:{identity}:measured={len(crossings)}:metric={metrics['leader_intersection_count']}")
    expected_approved = len(crossings) if allowed else 0
    if metrics["approved_leader_crossing_count"] != expected_approved:
        errors.append(f"ANNOTATION_APPROVAL_COUNT:{identity}:measured={expected_approved}:metric={metrics['approved_leader_crossing_count']}")
    for key in ("leader_self_intersection_count", "leader_overlap_count", "parallel_leader_ink_violation_count",
                "leader_text_clearance_violation_count", "collision_pair_count", "dimension_geometry_collision_count"):
        if metrics[key] != 0:
            errors.append(f"ANNOTATION_CRITICAL_INK:{identity}:{key}={metrics[key]}")
    return {"sheet_id": identity, "model_kind": sheet["model_kind"], "allowed": allowed,
            "path_count": len(paths), "crossings": crossings, "errors": errors}


def assert_actual_annotation_crossing_contract(document: Any, sheet: dict[str, Any],
                                              metrics: dict[str, Any]) -> dict[str, Any]:
    report = inspect_actual_annotation_crossings(document, sheet, metrics)
    assert report["errors"] == [], report
    return report
