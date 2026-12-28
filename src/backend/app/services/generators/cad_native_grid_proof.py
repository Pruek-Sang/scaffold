"""Independent source-phase grid metrology for cropped native CAD pages."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Sequence

from ezdxf import bbox
from shapely.geometry import LineString, box


Point = tuple[float, float]
Interval = tuple[float, float]


def _tags(entity: Any) -> tuple[str, ...]:
    return tuple(str(tag.value) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000) if entity.has_xdata("SCAFFOLD") else ()


def _value(entity: Any, key: str) -> str:
    prefix = key + "="
    values = [tag[len(prefix):] for tag in _tags(entity) if tag.startswith(prefix)]
    return values[0] if len(values) == 1 else ""


def resolve_numeric_paper_pattern(document: Any, entity: Any, denominator: float) -> tuple[float, ...] | None:
    name = str(entity.dxf.get("linetype", "BYLAYER")).upper()
    if name == "BYLAYER":
        name = str(document.layers.get(entity.dxf.layer).dxf.linetype).upper()
    if name == "CONTINUOUS":
        return None
    if name == "BYBLOCK" or name not in document.linetypes:
        raise ValueError(f"unresolved source linetype {name}")
    tags = document.linetypes.get(name).pattern_tags.tags
    signed = tuple(float(tag.value) for tag in tags if tag.code == 49)
    if (not 2 <= len(signed) <= 12 or len(signed) % 2
            or any(not math.isfinite(value) or (value <= 0 if i % 2 == 0 else value >= 0)
                   for i, value in enumerate(signed))
            or any(tag.code == 74 and tag.value != 0 or tag.code == 72 and tag.value != 65 for tag in tags)):
        raise ValueError(f"unsupported source numeric A-pattern {name}:{signed}")
    paper_scale = int(document.header.get("$PSLTSCALE", 1))
    factors = (float(document.header.get("$LTSCALE", 1.)), float(entity.dxf.get("ltscale", 1.)))
    if (paper_scale not in {0, 1} or not math.isfinite(denominator) or denominator <= 0
            or any(not math.isfinite(value) or value <= 0 for value in factors)):
        raise ValueError("invalid source pattern scale")
    factor = math.prod(factors) / (denominator if paper_scale == 0 else 1.)
    return tuple(value * factor for value in signed)


def aligned_numeric_intervals(full_length: float, offset: float, length: float,
                              pattern: tuple[float, ...] | None, *, max_count: int) -> list[Interval]:
    """A-phase is derived from full source endpoints, never native stroke fitting."""
    if (not all(math.isfinite(value) for value in (full_length, offset, length))
            or full_length <= 0 or offset < -1e-8 or length <= 0 or offset + length > full_length + 1e-8
            or type(max_count) is not int or max_count < 1):
        raise ValueError("invalid source interval extent")
    if pattern is None:
        return [(0., length)]
    if (not 2 <= len(pattern) <= 12 or len(pattern) % 2
            or any(not math.isfinite(value) or (value <= 0 if i % 2 == 0 else value >= 0)
                   for i, value in enumerate(pattern))):
        raise ValueError("unsupported numeric A-pattern")
    period = sum(abs(value) for value in pattern)
    ratio = (full_length + 1e-9) / period
    if not math.isfinite(ratio):
        raise ValueError("source pattern work exceeds finite inventory")
    cycles = math.floor(ratio)
    if cycles == 0:
        return [(0., length)]
    terminal = (full_length - cycles * period + pattern[0]) / 2
    candidates = [(0., terminal), (full_length - terminal, full_length)]
    bases = [(terminal + period - pattern[0], pattern[0], cycles - 2)]
    cursor = terminal
    for i, value in enumerate(pattern[1:], 1):
        if i % 2 == 0:
            bases.append((cursor, value, cycles - 1))
        cursor += abs(value)
    for base, dash, last_cycle in bases:
        low = max(0, math.floor((offset - base - dash) / period))
        high = min(last_cycle, math.ceil((offset + length - base) / period))
        if high - low + 1 > max_count:
            raise ValueError("source pattern exceeds native stroke inventory")
        candidates.extend((base + i * period, base + i * period + dash) for i in range(low, high + 1))
    result = sorted((max(start - offset, 0.), min(end - offset, length)) for start, end in candidates
                    if min(end - offset, length) > max(start - offset, 0.))
    if len(result) > max_count:
        raise ValueError("source pattern exceeds native stroke inventory")
    return result


def subtract_intervals(intervals: Sequence[Interval], masks: Sequence[Interval]) -> list[Interval]:
    result = list(intervals)
    for low, high in masks:
        pieces = []
        for start, end in result:
            if high <= start or low >= end:
                pieces.append((start, end))
            else:
                if start < low:
                    pieces.append((start, low))
                if high < end:
                    pieces.append((high, end))
        result = pieces
    return result


def _canonical_intervals(intervals: Sequence[Interval], tolerance: float) -> tuple[list[Interval], bool]:
    merged: list[Interval] = []
    duplicate = False
    for start, end in sorted(intervals):
        if end - start <= 1e-9:
            continue
        if merged and start <= merged[-1][1] + tolerance:
            duplicate |= start < merged[-1][1] - tolerance
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged, duplicate


def match_axis_intervals(expected: Sequence[Interval], actual: Sequence[Interval],
                         visible_bounds: Interval, tolerance: float) -> tuple[bool, list[Interval]]:
    if (not math.isfinite(tolerance) or tolerance <= 0 or visible_bounds[0] >= visible_bounds[1]
            or not all(math.isfinite(value) for value in visible_bounds)
            or any(not all(math.isfinite(value) for value in interval) or interval[0] >= interval[1]
                   for interval in (*expected, *actual))):
        raise ValueError("invalid native interval measurement")
    cursor = 0
    unresolved = []
    for start, end in expected:
        if cursor < len(actual):
            low, high = actual[cursor]
            if max(abs(start-low), abs(end-high), abs((end-start)-(high-low))) <= tolerance:
                cursor += 1
                continue
        # A source dash clipped below the existing metrology resolution is
        # not axis evidence. Interior and resolved strokes remain mandatory.
        if end-start <= tolerance and (abs(start-visible_bounds[0]) <= 1e-9
                                       or abs(end-visible_bounds[1]) <= 1e-9):
            unresolved.append((start, end))
            continue
        return False, unresolved
    return cursor == len(actual), unresolved


@dataclass
class _GridAxis:
    layer: str
    coordinate: int
    fixed: float
    expected: list[Interval] = field(default_factory=list)
    owners: set[str] = field(default_factory=set)
    handles: list[str] = field(default_factory=list)


def build_native_grid_axis_report(document: Any, viewport: Any, sheet: dict[str, Any], page: Any,
                                  translation_only_mm: Sequence[float]) -> dict[str, Any]:
    from app.services.generators.cad_rendered_drafting_gate import _source_crop_bounds

    identity = str(sheet["sheet_id"])
    tolerance = .05
    errors: list[str] = []
    checks: list[dict[str, Any]] = []
    owned = [entity for entity in document.modelspace() if _value(entity, "cad_sheet_id") == identity]
    if (sheet.get("viewport_crop_mode") != "source_plan_zone"
            or _source_crop_bounds(sheet=sheet, viewport=viewport, entities=owned) is None
            or len(translation_only_mm) != 2 or not all(math.isfinite(v) for v in translation_only_mm)):
        return {"verdict": "FAIL", "errors": [f"CAD_NATIVE_GRID_SOURCE: {identity}: unproven crop/origin"], "axes": []}
    denominator = float(viewport.dxf.view_height) / float(viewport.dxf.height)
    theta = math.radians(float(viewport.dxf.view_twist_angle))
    target, center, view = viewport.dxf.view_target_point, viewport.dxf.center, viewport.dxf.view_center_point
    if (tuple(viewport.dxf.view_direction_vector) != (0, 0, 1) or int(viewport.dxf.flags) & (1 | 65536)
            or not any(math.isclose(theta, angle, abs_tol=1e-9) for angle in (0., math.pi/2))):
        return {"verdict": "FAIL", "errors": [f"CAD_NATIVE_GRID_VIEW: {identity}: unsupported projection"], "axes": []}

    def project(point: Sequence[float]) -> Point:
        x, y = point[0] - target.x, point[1] - target.y
        return (center.x + (x*math.cos(theta)-y*math.sin(theta)-view.x)/denominator,
                center.y + (x*math.sin(theta)+y*math.cos(theta)-view.y)/denominator)

    viewport_bounds = (center.x-viewport.dxf.width/2, center.y-viewport.dxf.height/2,
                       center.x+viewport.dxf.width/2, center.y+viewport.dxf.height/2)
    active = set(sheet.get("active_layers") or ()) - set(viewport.frozen_layers)
    from app.services.generators.cad_truth_gate import _plan_symbol_parts

    grids: list[Any] = []
    for entity in owned:
        if _value(entity, "source_layer") != "A-GRID" and not str(entity.dxf.layer).startswith("A-GRID"):
            continue
        parts = _plan_symbol_parts(entity)
        if entity.dxftype() == "INSERT":
            for index, part in enumerate(parts):
                part.dxf.handle = f"{entity.dxf.handle}.{index}"
        grids.extend(parts)
    native: list[tuple[str, Point, Point]] = []
    clips: list[tuple[int, Any, bool]] = []
    ppm = 72/25.4
    dx, dy = translation_only_mm
    for drawing in page.get_drawings(extended=True):
        level = int(drawing.get("level", 0))
        clips = [row for row in clips if row[0] < level]
        if drawing["type"] == "clip":
            items = drawing["items"]
            rectangular = len(items) == 1 and (items[0][0] == "re" or items[0][0] == "qu" and items[0][1].is_rectangular)
            clips.append((level, drawing["scissor"], rectangular))
            continue
        layer = str(drawing.get("layer"))
        if layer not in active or not any(str(entity.dxf.layer) == layer for entity in grids):
            continue
        if any(not rectangular for _, _, rectangular in clips):
            errors.append(f"CAD_NATIVE_GRID_CLIP: {identity}: nonrectangular native clip")
            continue
        if ("s" not in drawing["type"] or drawing.get("stroke_opacity", 1) < .9
                or drawing.get("color") in {(1., 1., 1.), None}):
            continue
        for item in drawing["items"]:
            if item[0] != "l":
                continue
            line = LineString([(item[1].x, item[1].y), (item[2].x, item[2].y)])
            for _, crop, _ in clips:
                line = line.intersection(box(*tuple(crop)))
            if line.is_empty or line.geom_type != "LineString":
                continue
            a, b = line.coords[0], line.coords[-1]
            native.append((layer, (a[0]/ppm-dx, page.rect.height/ppm-a[1]/ppm-dy),
                           (b[0]/ppm-dx, page.rect.height/ppm-b[1]/ppm-dy)))
    axes: dict[tuple[str, int, float], _GridAxis] = {}
    annotations = []
    for entity in grids:
        layer = document.layers.get(entity.dxf.layer)
        if (_value(entity, "source_layer") != "A-GRID" or "GRID" not in _tags(entity)
                or not _value(entity, "axis") or entity.dxf.layer not in active
                or entity.dxf.get("invisible", 0) or layer.is_off() or layer.is_frozen() or not layer.dxf.get("plot", 1)):
            errors.append(f"CAD_NATIVE_GRID_SOURCE: {identity}: hidden/unowned grid {entity.dxf.handle}")
            continue
        if entity.dxftype() in {"CIRCLE", "TEXT", "MTEXT", "ATTRIB"}:
            entity_bounds = bbox.extents((entity,), fast=False)
            corners = [project((x, y)) for x in (entity_bounds.extmin.x, entity_bounds.extmax.x)
                       for y in (entity_bounds.extmin.y, entity_bounds.extmax.y)]
            annotations.append((str(entity.dxf.layer), _value(entity, "axis"), entity.dxf.handle,
                                (min(p[0] for p in corners), min(p[1] for p in corners),
                                 max(p[0] for p in corners), max(p[1] for p in corners))))
            continue
        if entity.dxftype() != "LINE":
            errors.append(f"CAD_NATIVE_GRID_SOURCE: {identity}: unsupported grid {entity.dxftype()}")
            continue
        a, b = project(entity.dxf.start), project(entity.dxf.end)
        coordinate = 0 if abs(a[1]-b[1]) < 1e-6 else 1 if abs(a[0]-b[0]) < 1e-6 else -1
        if coordinate == -1:
            errors.append(f"CAD_NATIVE_GRID_SOURCE: {identity}: nonorthogonal grid {entity.dxf.handle}")
            continue
        fixed = (a[1-coordinate]+b[1-coordinate])/2
        low, high = max(min(a[coordinate], b[coordinate]), viewport_bounds[coordinate]), min(
            max(a[coordinate], b[coordinate]), viewport_bounds[coordinate+2])
        if not viewport_bounds[1-coordinate] <= fixed <= viewport_bounds[3-coordinate] or high-low <= tolerance:
            continue
        key = (str(entity.dxf.layer), coordinate, round(fixed, 8))
        axis = axes.setdefault(key, _GridAxis(key[0], coordinate, fixed))
        axis.owners.add(_value(entity, "axis"))
        axis.handles.append(entity.dxf.handle)
        direction = 1. if b[coordinate] > a[coordinate] else -1.
        offset = low-a[coordinate] if direction > 0 else a[coordinate]-high
        try:
            intervals = aligned_numeric_intervals(math.dist(a, b), offset, high-low,
                resolve_numeric_paper_pattern(document, entity, denominator), max_count=max(len(native)*2, 1))
        except ValueError as error:
            errors.append(f"CAD_NATIVE_GRID_PATTERN: {identity}: {entity.dxf.handle}: {error}")
            continue
        axis.expected.extend((low+start, low+end) if direction > 0 else (high-end, high-start)
                             for start, end in intervals)
    annotation_checks = []
    source_annotations = annotations
    annotations = []
    by_handle = {entity.dxf.handle: entity for entity in grids}
    visible_annotations = [row for row in source_annotations
                           if all(row[3][i] <= viewport_bounds[i+2] and row[3][i+2] >= viewport_bounds[i]
                                  for i in (0, 1))]
    for owner_layer, owner, handle, bounds in visible_annotations:
        entity = by_handle[handle]
        if entity.dxftype() != "CIRCLE":
            continue
        centre = project(entity.dxf.center)
        radius = float(entity.dxf.radius)/denominator
        samples = {tuple(round(value, 6) for value in point)
                   for native_layer, a, b in native if native_layer == owner_layer for point in (a, b)
                   if abs(math.dist(point, centre)-radius) <= tolerance}
        angles = sorted((math.atan2(p[1]-centre[1], p[0]-centre[0])+2*math.pi) % (2*math.pi) for p in samples)
        quadrants = {min(int(angle/(math.pi/2)), 3) for angle in angles}
        largest_gap = max((b-a for a, b in zip(angles, angles[1:]+[angles[0]+2*math.pi])), default=2*math.pi) if angles else 2*math.pi
        matched = radius > tolerance and len(samples) >= 12 and quadrants == {0, 1, 2, 3} and largest_gap <= math.pi/2
        annotation_checks.append({"source_handle": handle, "axis_owner": owner, "source_radius_mm": radius,
                                  "source_center_mm": centre, "native_radial_sample_count": len(samples),
                                  "native_quadrants": sorted(quadrants), "largest_angular_gap_rad": largest_gap,
                                  "pass": matched, "used_as_axis_evidence": False})
        if matched:
            annotations.append((owner_layer, owner, handle, bounds))
        else:
            errors.append(f"CAD_NATIVE_GRID_ANNOTATION: {identity}: unverified source bubble {handle}")
    for owner_layer, owner, handle, bounds in visible_annotations:
        if by_handle[handle].dxftype() == "CIRCLE":
            continue
        if not any(layer == owner_layer and circle_owner == owner
                   and all(circle[i]-tolerance <= bounds[i] and bounds[i+2] <= circle[i+2]+tolerance for i in (0, 1))
                   for layer, circle_owner, _, circle in annotations):
            errors.append(f"CAD_NATIVE_GRID_ANNOTATION: {identity}: label outside verified source bubble {handle}")
    for layer, a, b in native:
        if math.dist(a, b) <= 1e-9:
            continue
        if any(layer == axis.layer and max(abs(p[1-axis.coordinate]-axis.fixed) for p in (a, b)) <= tolerance
               for axis in axes.values()):
            continue
        if any(layer == owner_layer and all(bounds[0]-tolerance <= p[0] <= bounds[2]+tolerance
                                            and bounds[1]-tolerance <= p[1] <= bounds[3]+tolerance for p in (a, b))
               for owner_layer, _, _, bounds in annotations):
            continue
        errors.append(f"CAD_NATIVE_GRID_UNOWNED_INK: {identity}: {layer}: {a}/{b}")
    for axis in axes.values():
        coordinate = axis.coordinate
        masks = [(bounds[coordinate]-tolerance, bounds[coordinate+2]+tolerance)
                 for layer, owner, _, bounds in annotations if layer == axis.layer and owner in axis.owners
                 and bounds[1-coordinate]-tolerance <= axis.fixed <= bounds[3-coordinate]+tolerance]
        observed = [(max(min(a[coordinate], b[coordinate]), viewport_bounds[coordinate]),
                     min(max(a[coordinate], b[coordinate]), viewport_bounds[coordinate+2]))
                    for layer, a, b in native if layer == axis.layer
                    and max(abs(p[1-coordinate]-axis.fixed) for p in (a, b)) <= tolerance]
        expected, duplicate_source = _canonical_intervals(subtract_intervals(axis.expected, masks), tolerance)
        actual, duplicate_native = _canonical_intervals(subtract_intervals(observed, masks), tolerance)
        matches, unresolved = match_axis_intervals(expected, actual,
            (viewport_bounds[coordinate], viewport_bounds[coordinate+2]), tolerance)
        support = sum(end-start for start, end in expected) - sum(end-start for start, end in unresolved)
        passed = matches and support >= 5. and not duplicate_source and not duplicate_native
        checks.append({"layer": axis.layer, "coordinate": coordinate, "fixed_paper_mm": axis.fixed,
                       "source_handles": axis.handles, "source_axes": sorted(axis.owners),
                       "source_annotation_masks_mm": masks, "source_intervals_mm": expected,
                       "native_intervals_mm": actual, "unmasked_source_ink_mm": support,
                       "subresolution_native_intervals_mm": [(a, b) for a, b in observed if 0 < b-a <= tolerance],
                       "unresolved_viewport_boundary_intervals_mm": unresolved,
                       "duplicate_source": duplicate_source, "duplicate_native": duplicate_native,
                       "tolerance_mm": tolerance, "pass": passed})
        if not passed:
            errors.append(f"CAD_NATIVE_GRID_INK: {identity}: {axis.layer} axis={coordinate} "
                          f"source/native={len(expected)}/{len(actual)} support={support:.6g} "
                          f"duplicates={duplicate_source}/{duplicate_native}")
    if {axis.coordinate for axis in axes.values()} != {0, 1} or not checks:
        errors.append(f"CAD_NATIVE_GRID_AXES: {identity}: two independent source axes required")
    return {"schema": "scaffold.native_source_grid_axes/1", "verdict": "FAIL" if errors else "PASS",
            "errors": errors, "axes": checks, "annotation_checks": annotation_checks,
            "translation_only_mm": list(translation_only_mm)}
