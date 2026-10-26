"""Independent delivered-ink checks, shared by local and live file-open gates.

This reader does not call the stair solver, validator or placement renderer.
Source step edges are compared with actual editable DXF endpoints after the
declared rigid view transform, not accepted because their XDATA says so.
"""

from __future__ import annotations

import math
from typing import Any

from ezdxf import bbox


def _tags(entity: Any) -> list[str]:
    if not entity.has_xdata("SCAFFOLD"):
        return []
    return [str(tag.value) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000]


def check_stair_plan_ink(document: Any, shafts: list[dict[str, Any]], *, floor_number: int,
                         scale: float, sheet_id: str | None = None,
                         rotation_deg: float = 0, translation: tuple[float, float] = (0, 0),
                         active_layers: set[str] | None = None) -> list[str]:
    errors = []
    angle = math.radians(-rotation_deg)
    c, s = math.cos(angle), math.sin(angle)

    def project(point: Any) -> tuple[float, float]:
        return (point[0] * c - point[1] * s + translation[0],
                point[0] * s + point[1] * c + translation[1])

    for shaft in shafts:
        geometry = (shaft.get("properties") or {}).get("stair_geometry")
        if geometry is None or floor_number not in (shaft["bottom_floor_number"], shaft["top_floor_number"]):
            continue
        prefix = f"CAD_STAIR_PLAN: {sheet_id or f'floor-{floor_number}'} / {shaft['id']}"
        entities = [e for e in document.modelspace() if f"stair_id={shaft['id']}" in _tags(e)
                    and f"floor_number={floor_number}" in _tags(e)
                    and (sheet_id is None or f"cad_sheet_id={sheet_id}" in _tags(e))]
        if not entities:
            errors.append(f"{prefix}: missing actual stair ink")
            continue
        for e in entities:
            if active_layers is not None and e.dxf.layer not in active_layers:
                errors.append(f"{prefix}: entity {e.dxf.handle} is not on a visible sheet layer")
            layer = document.layers.get(e.dxf.layer)
            if layer.is_off() or layer.is_frozen() or not layer.dxf.get("plot", 1) or e.dxf.get("invisible", 0):
                errors.append(f"{prefix}: entity {e.dxf.handle} is hidden/nonplotting")
        for flight in geometry["flights"]:
            for riser in flight["risers"]:
                edges = [e for e in entities if e.dxftype() == "LINE" and f"surface_id={riser['id']}" in _tags(e)]
                expected = sorted({project(p) for p in riser["vertices_mm"]})
                actual = (sorted([(edges[0].dxf.start.x, edges[0].dxf.start.y),
                                  (edges[0].dxf.end.x, edges[0].dxf.end.y)]) if len(edges) == 1 else [])
                if len(edges) != 1:
                    errors.append(f"{prefix} / {riser['id']}: expected one editable step edge; got {len(edges)}")
                elif len(expected) != 2 or any(math.dist(a, b) > 0.01 for a, b in zip(actual, expected, strict=True)):
                    errors.append(f"{prefix} / {riser['id']}: endpoint/width differs from actual source (0.01mm tolerance)")
        surfaces = [*(t for flight in geometry["flights"] for t in flight["treads"]), *geometry["landings"]]
        if floor_number == shaft["top_floor_number"]:
            surfaces.append({"id": "VOID-RESERVATION", "vertices_mm": geometry["upper_void_vertices_mm"]})
        for surface in surfaces:
            candidates = [e for e in entities if e.dxftype() == "LINE" and f"surface_id={surface['id']}" in _tags(e)]
            vertices = [project(p) for p in surface["vertices_mm"]]
            for a, b in zip(vertices, [*vertices[1:], vertices[0]], strict=True):
                dx, dy = b[0] - a[0], b[1] - a[1]
                length = math.hypot(dx, dy)
                intervals = []
                if length <= 0:
                    errors.append(f"{prefix} / {surface['id']}: zero-length source boundary")
                    continue
                for edge in candidates:
                    p, q = edge.dxf.start, edge.dxf.end
                    if all(abs((v.x - a[0]) * dy - (v.y - a[1]) * dx) / length <= 0.01 for v in (p, q)):
                        distances = [((v.x - a[0]) * dx + (v.y - a[1]) * dy) / length for v in (p, q)]
                        intervals.append(sorted(distances))
                end = 0.0
                for low, high in sorted(intervals):
                    if low > end + 0.01:
                        break
                    end = max(end, high)
                if end < length - 0.01:
                    errors.append(f"{prefix} / {surface['id']}: missing actual surface boundary")
        direction = "DN" if floor_number == shaft["top_floor_number"] else "UP"
        labels = [e for e in entities if "stair_role=direction_label" in _tags(e)]
        landing = geometry["landings"][2 if direction == "DN" else 0]
        if len(labels) != 1 or labels[0].dxftype() != "TEXT" or labels[0].dxf.text != direction:
            errors.append(f"{prefix}: missing/wrong {direction} label")
        else:
            label = labels[0]
            if scale <= 0 or label.dxf.height / scale < 2.5 - 1e-6 or abs(label.dxf.rotation) > 1e-6:
                errors.append(f"{prefix}: label must be horizontal and at least 2.5mm plotted")
            bounds = bbox.extents([label], fast=False)
            if not bounds.has_data:
                errors.append(f"{prefix}: direction label has no measurable font bounds")
            else:
                xs = [p[0] for p in landing["vertices_mm"]]
                ys = [p[1] for p in landing["vertices_mm"]]
                for px, py in ((bounds.extmin.x, bounds.extmin.y), (bounds.extmax.x, bounds.extmin.y),
                               (bounds.extmax.x, bounds.extmax.y), (bounds.extmin.x, bounds.extmax.y)):
                    dx, dy = px - translation[0], py - translation[1]
                    x, y = dx * c + dy * s, -dx * s + dy * c
                    if not (min(xs) + 0.01 < x < max(xs) - 0.01 and min(ys) + 0.01 < y < max(ys) - 0.01):
                        errors.append(f"{prefix}: direction text overlaps step/landing boundary")
                        break
        arrows = [e for e in entities if "stair_role=travel_arrow" in _tags(e)]
        if len(arrows) != 1 or arrows[0].dxftype() != "LWPOLYLINE":
            errors.append(f"{prefix}: missing editable travel arrow")
        else:
            observed = list(arrows[0].get_points("xy"))
            low = geometry["flights"][0]["risers"][0]["vertices_mm"]
            high = geometry["flights"][-1]["risers"][-1]["vertices_mm"]
            source_path = list(geometry["travel_path_mm"])
            source_path[0] = tuple(sum(p[i] for p in low) / 4 for i in range(2))
            source_path[-1] = tuple(sum(p[i] for p in high) / 4 for i in range(2))
            path = [project(p) for p in source_path]
            expected_path = [p for index, p in enumerate(path)
                             if index == 0 or math.dist(p, path[index - 1]) > 0.001]
            if direction == "DN":
                expected_path.reverse()
            if (len(observed) != len(expected_path) or arrows[0].closed
                    or any(abs(p[4]) > 1e-9 for p in arrows[0].get_points())
                    or any(math.dist(a, b) > 0.01 for a, b in zip(observed, expected_path))):
                errors.append(f"{prefix}: travel arrow vertices/direction differ from source flights/landings")
            heads = [e for e in entities if "stair_role=arrowhead" in _tags(e)]
            if len(heads) != 2 or any(e.dxftype() != "LINE" for e in heads) or len(observed) < 2:
                errors.append(f"{prefix}: expected two editable arrowhead strokes")
            else:
                # Check attachment and direction independently; do not import
                # the renderer's arrow-size recipe to validate its own output.
                start, tip = observed[-2:]
                ux, uy = tip[0] - start[0], tip[1] - start[1]
                direction_length = math.hypot(ux, uy)
                sides = []
                for head in heads:
                    a, b = head.dxf.start, head.dxf.end
                    vx, vy = b.x - tip[0], b.y - tip[1]
                    along = (vx * ux + vy * uy) / direction_length if direction_length else 0
                    across = (ux * vy - uy * vx) / direction_length if direction_length else 0
                    sides.append(across)
                    if (math.dist((a.x, a.y), tip) > 0.01 or along >= -0.01
                            or not 0.25 * scale <= math.hypot(vx, vy) <= 3.0 * scale
                            or abs(across) <= 0.01):
                        errors.append(f"{prefix}: arrowhead is detached, reversed or unreadable")
                if sides[0] * sides[1] >= 0:
                    errors.append(f"{prefix}: arrowhead strokes do not straddle the travel direction")
    return errors
