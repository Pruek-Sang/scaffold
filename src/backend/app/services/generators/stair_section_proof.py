"""Independent rectangular source-face section oracle; no renderer/solver calls."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any


def expected_surface_cuts(source: dict[str, Any], start: tuple[float, float],
                          end: tuple[float, float]) -> dict[str, list[tuple[tuple[float, float], tuple[float, float]]]]:
    """Analytically clip station intervals to each source face's coordinate bounds."""
    length = math.dist(start, end)
    if length <= .001 or not all(math.isfinite(v) for p in (start, end) for v in p):
        raise ValueError("Invalid stair section cut")
    direction = tuple((end[i]-start[i])/length for i in range(2))
    faces = [*(r for f in source["flights"] for kind in ("risers", "treads") for r in f[kind]),
             *source["landings"]]
    expected = {}
    for row in faces:
        vertices = row["vertices_mm"]
        low = [min(p[i] for p in vertices) for i in range(3)]
        high = [max(p[i] for p in vertices) for i in range(3)]
        if not all(math.isfinite(v) for p in vertices for v in p):
            raise ValueError(f"Nonfinite stair surface {row['id']}")
        first, last = 0., length
        missed = False
        for axis in range(2):
            if abs(direction[axis]) <= 1e-9:
                missed |= not low[axis]-.001 <= start[axis] <= high[axis]+.001
            else:
                a, b = sorted(((low[axis]-start[axis])/direction[axis],
                               (high[axis]-start[axis])/direction[axis]))
                first, last = max(first, a), min(last, b)
        if missed or last < first-1e-6:
            continue
        if high[2]-low[2] <= .001:
            segments = [((first, low[2]), (last, low[2]))]
        elif last-first <= .001:
            segments = [((first, low[2]), (first, high[2]))]
        else:
            corners = [(first, low[2]), (last, low[2]), (last, high[2]), (first, high[2])]
            segments = list(zip(corners, corners[1:]+corners[:1]))
        segments = [(a, b) for a, b in segments if math.dist(a, b) > .001]
        if segments:
            expected[row["id"]] = segments
    return expected


def check_stair_section_ink(document: Any, composition: Mapping[str, Any], *, tolerance_mm: float,
                            plotted: Any) -> list[str]:
    """Require exact editable visible source cuts, including every face owner."""
    def tags(entity: Any) -> list[str]:
        return [str(t.value) for t in entity.get_xdata("SCAFFOLD") if t.code == 1000] if entity.has_xdata("SCAFFOLD") else []

    stairs = composition.get("stair_shafts") or ([composition["stair_shaft"]] if composition.get("stair_shaft") else [])
    sources = {str(shaft["id"]): shaft["properties"]["stair_geometry"] for shaft in stairs
               if (shaft.get("properties") or {}).get("stair_geometry")}
    sections = composition.get("section_lines") or []
    section_ids = {str(row["section_id"]) for row in sections}
    entities = list(document.modelspace())
    actual = [e for e in entities if "SECTION_STAIR_SURFACE" in tags(e)]
    errors = []
    for entity in actual:
        values = tags(entity)
        if (sum(f"section_id={s}" in values for s in section_ids) != 1
                or sum(f"stair_id={s}" in values for s in sources) != 1):
            errors.append("CAD_STAIR_SECTION: extra ink has unknown/multiple section or shaft owners")
    for section in sections:
        identity = str(section["section_id"])
        start = (float(section["start_x_mm"]), float(section["start_y_mm"]))
        end = (float(section["end_x_mm"]), float(section["end_y_mm"]))
        grounds = [e for e in entities if "SECTION_GROUND" in tags(e) and f"section_id={identity}" in tags(e)]
        if len(grounds) != 1 or grounds[0].dxftype() != "LINE" or not plotted(document, grounds[0]):
            errors.append(f"CAD_STAIR_SECTION: {identity}: missing/hidden editable section datum")
            continue
        datum = grounds[0].dxf.start
        occupied: dict[tuple[int, float], list[tuple[float, float]]] = {}
        for stair_id, source in sources.items():
            prefix = f"CAD_STAIR_SECTION: {identity} / {stair_id}"
            expected = expected_surface_cuts(source, start, end)
            by_face: dict[str, list[tuple[tuple[float, ...], tuple[float, ...]]]] = {
                face: [] for face in expected
            }
            ink = [e for e in actual if f"section_id={identity}" in tags(e) and f"stair_id={stair_id}" in tags(e)]
            for entity in ink:
                values = tags(entity)
                owners = [v.split("=", 1)[1] for v in values if v.startswith("surface_id=")]
                layer = document.layers.get(entity.dxf.layer)
                color = entity.dxf.get("color", 256)
                rgb = entity.dxf.get("true_color", layer.dxf.get("true_color", -1))
                alpha = entity.dxf.get("transparency", 0)
                if (not plotted(document, entity) or color in (0, 255) or (color == 256 and layer.dxf.color == 255)
                        or rgb == 0xFFFFFF or (alpha & 0x02000000 and alpha & 0xFF >= 250)
                        or (not alpha & 0x02000000 and layer.transparency >= .98)):
                    errors.append(f"{prefix}: {owners}: hidden/nonplot/outside/white/transparent ink")
                if (entity.dxftype() != "LINE" or not owners or len(owners) != len(set(owners))
                        or any(owner not in expected for owner in owners)
                        or f"geometry_sha256={source['geometry_sha256']}" not in values
                        or f"sheet_layout=SECTION-{identity}" not in values):
                    errors.append(f"{prefix}: {owners}: wrong editable entity, face owner, hash or sheet")
                    continue
                a, b = [tuple(float(p[i])-datum[i] for i in range(2)) for p in (entity.dxf.start, entity.dxf.end)]
                if (any(abs(p.z) > tolerance_mm for p in (entity.dxf.start, entity.dxf.end))
                        or not all(math.isfinite(v) for p in (a, b) for v in p) or math.dist(a, b) <= .001):
                    errors.append(f"{prefix}: {owners}: nonplanar/nonfinite/zero-length ink")
                    continue
                for owner in owners:
                    if owner not in expected:
                        continue
                    matched = False
                    for p, q in expected[owner]:
                        axis = 0 if abs(q[0]-p[0]) > .001 else 1
                        if (all(abs(v[1-axis]-p[1-axis]) <= tolerance_mm for v in (a, b))
                                and min(a[axis], b[axis]) >= min(p[axis], q[axis])-tolerance_mm
                                and max(a[axis], b[axis]) <= max(p[axis], q[axis])+tolerance_mm):
                            matched = True
                    if not matched:
                        errors.append(f"{prefix} / {owner}: actual edge lies outside its source cut")
                    by_face[owner].append((a, b))
                axis = 0 if abs(a[0]-b[0]) > .001 else 1
                key = (axis, round(a[1-axis], 5))
                low, high = sorted((a[axis], b[axis]))
                if any(min(high, right)-max(low, left) > tolerance_mm for left, right in occupied.get(key, [])):
                    errors.append(f"{prefix}: duplicated/overlapping section ink")
                occupied.setdefault(key, []).append((low, high))
            for owner, wanted in expected.items():
                for p, q in wanted:
                    axis = 0 if abs(q[0]-p[0]) > .001 else 1
                    intervals = [sorted((a[axis], b[axis])) for a, b in by_face[owner]
                                 if all(abs(v[1-axis]-p[1-axis]) <= tolerance_mm for v in (a, b))]
                    reached = min(p[axis], q[axis])
                    for low, high in sorted(intervals):
                        if low > reached+tolerance_mm:
                            break
                        reached = max(reached, high)
                    if reached < max(p[axis], q[axis])-tolerance_mm:
                        errors.append(f"{prefix} / {owner}: missing actual source cut edge")
    return errors
