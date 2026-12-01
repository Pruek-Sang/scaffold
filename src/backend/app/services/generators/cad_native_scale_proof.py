"""Measure paper bars and source-wall projection on bound AutoCAD PDF pages."""

from __future__ import annotations

import hashlib
import io
import math
from typing import Any

import ezdxf
import pymupdf

from app.services.generators.cad_native_line_pattern import (
    match_native_dash_projection, resolve_simple_paper_dash_pattern,
)


_WALL_VIEWS = {"floor_plan", "power_plan", "sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}


def _clip_linear_edge(
    a: tuple[float, float], b: tuple[float, float], bounds: tuple[float, float, float, float],
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Intersect a straight edge with a rectangular crop, without fitting scale."""
    low, high = 0.0, 1.0
    for axis in range(2):
        delta = b[axis] - a[axis]
        if abs(delta) < 1e-12:
            if not bounds[axis] <= a[axis] <= bounds[axis + 2]:
                return None
            continue
        enter = (bounds[axis] - a[axis]) / delta
        leave = (bounds[axis + 2] - a[axis]) / delta
        low, high = max(low, min(enter, leave)), min(high, max(enter, leave))
        if low > high:
            return None
    return ((a[0] + low * (b[0] - a[0]), a[1] + low * (b[1] - a[1])),
            (a[0] + high * (b[0] - a[0]), a[1] + high * (b[1] - a[1])))


def _native_wall_measurement(
    document: Any, viewport: Any, sheet: dict[str, Any], page: pymupdf.Page,
    source_bars: list[Any], native_bars: list[pymupdf.Rect], denominator: float,
    *, geometry_kind: str = "WALL",
) -> dict[str, Any]:
    """Use paper-bar origin for translation only, never fit model scale or rotation."""
    identity = str(sheet["sheet_id"])
    tolerance = 0.05
    ppm = 72.0 / 25.4
    failures = []
    if not source_bars or not native_bars:
        return {"sheet_id": identity, "pass": False, "errors": [
            f"CAD_NATIVE_MODEL_REGISTRATION: {identity}: missing paper origin"]}
    first = min(source_bars, key=lambda e: min(x for x, _ in e.get_points("xy")))
    vertices = list(first.get_points("xy"))
    origin = min(native_bars, key=lambda rect: rect.x0)
    dx = origin.x0 / ppm - min(x for x, _ in vertices)
    dy = page.rect.height / ppm - origin.y1 / ppm - min(y for _, y in vertices)
    theta = math.radians(float(viewport.dxf.view_twist_angle))
    target, center, view = viewport.dxf.view_target_point, viewport.dxf.center, viewport.dxf.view_center_point
    if (tuple(viewport.dxf.view_direction_vector) != (0, 0, 1)
            or int(viewport.dxf.flags) & (1 | 65536)
            or not any(math.isclose(theta, angle, abs_tol=1e-9) for angle in (0, math.pi / 2))):
        return {"sheet_id": identity, "pass": False, "errors": [
            f"CAD_NATIVE_MODEL_VIEWPORT: {identity}: unsupported projection/clipping"]}

    def paper(point: Any) -> tuple[float, float]:
        x, y = point[0] - target.x, point[1] - target.y
        return (center.x + (x * math.cos(theta) - y * math.sin(theta) - view.x) / denominator,
                center.y + (x * math.sin(theta) + y * math.cos(theta) - view.y) / denominator)

    bounds = (center.x - float(viewport.dxf.width) / 2, center.y - float(viewport.dxf.height) / 2,
              center.x + float(viewport.dxf.width) / 2, center.y + float(viewport.dxf.height) / 2)
    expected = []
    source_patterns = {}
    source_spans = {}
    active_layers = set(sheet.get("active_layers") or ())
    frozen_layers = set(viewport.frozen_layers)
    def selected(layer: str) -> bool:
        if geometry_kind == "STAIR_OVERHEAD":
            return "A-STAIR-OVERHEAD" in layer
        if geometry_kind == "STAIR_SECTION":
            return "A-STAIR" in layer and "OVERHEAD" not in layer
        return geometry_kind in layer and (geometry_kind != "STAIR" or "OVERHEAD" not in layer)

    for entity in document.modelspace().query("LINE LWPOLYLINE"):
        layer = entity.dxf.layer
        if not selected(layer) or layer not in active_layers or layer in frozen_layers:
            continue
        try:
            pattern = resolve_simple_paper_dash_pattern(document, entity, denominator)
        except ValueError as exc:
            failures.append(f"CAD_NATIVE_MODEL_PATTERN: {identity}: handle={entity.dxf.handle}: {exc}")
            continue
        if entity.dxftype() == "LINE":
            segments = [(entity.dxf.start, entity.dxf.end)]
        else:
            vertices = list(entity.get_points("xyb"))
            if any(vertex[2] for vertex in vertices):
                failures.append(f"CAD_NATIVE_MODEL_GEOMETRY: {identity}: handle={entity.dxf.handle}: "
                                "curved polyline requires independent arc metrology")
                continue
            segments = list(zip(vertices, vertices[1:] + (vertices[:1] if entity.closed else [])))
        for index, (start, end) in enumerate(segments):
            visible = _clip_linear_edge(paper(start), paper(end), bounds)
            minimum_length = .75 if geometry_kind.startswith("STAIR") else 5
            if visible is None or math.dist(*visible) < minimum_length:
                continue
            # Retain the editable source identity even for multiple polyline edges.
            handle = entity.dxf.handle if entity.dxftype() == "LINE" else f"{entity.dxf.handle}:{index}"
            expected.append((handle, layer, *visible))
            source_patterns[handle] = pattern
            source_spans[handle] = (paper(start), paper(end))
    observed = []
    clips: list[tuple[int, pymupdf.Rect, bool]] = []
    for draw in page.get_drawings(extended=True):
        level = int(draw.get("level", 0))
        clips = [row for row in clips if row[0] < level]
        if draw["type"] == "clip":
            items = draw["items"]
            rectangular = len(items) == 1 and (items[0][0] == "re" or (
                items[0][0] == "qu" and items[0][1].is_rectangular))
            clips.append((level, draw["scissor"], rectangular))
            continue
        if draw.get("layer") not in active_layers or not selected(str(draw.get("layer"))):
            continue
        if any(not rectangular for _, _, rectangular in clips):
            failures.append(f"CAD_NATIVE_MODEL_CLIP: {identity}: nonrectangular native clipping")
            continue
        stroke = ("s" in draw["type"] and draw.get("stroke_opacity", 1) >= 0.9
                  and draw.get("color") not in {(1.0, 1.0, 1.0), None})
        fill = ("f" in draw["type"] and draw.get("fill_opacity", 1) >= 0.9
                and draw.get("fill") not in {(1.0, 1.0, 1.0), None})
        if not (stroke or fill):
            continue
        edges = []
        for item in draw["items"]:
            if item[0] == "l":
                edges.append((item[1], item[2]))
            elif item[0] in {"re", "qu"}:
                shape = item[1]
                corners = ([shape.tl, shape.tr, shape.br, shape.bl] if item[0] == "re"
                           else [shape.ul, shape.ur, shape.lr, shape.ll])
                edges.extend(zip(corners, corners[1:] + corners[:1]))
        for a, b in edges:
            visible = ((a.x, a.y), (b.x, b.y))
            for _, crop, _ in clips:
                visible = _clip_linear_edge(*visible, (crop.x0, crop.y0, crop.x1, crop.y1)) if visible is not None else None
            if visible is None:
                continue
            (ax, ay), (bx, by) = visible
            observed.append((draw["layer"],
                             (ax / ppm - dx, page.rect.height / ppm - ay / ppm - dy),
                             (bx / ppm - dx, page.rect.height / ppm - by / ppm - dy)))
    measurements, matched_edges = [], []
    for handle, layer, a, b in expected:
        pattern = source_patterns[handle]
        pattern_proof: dict[str, Any] | None = None
        if pattern is not None:
            dash_match = match_native_dash_projection(a, b,
                [(c, d) for native_layer, c, d in observed if native_layer == layer], pattern, tolerance,
                source_extent=source_spans[handle])
            match = ((dash_match.endpoint_error_mm, dash_match.start, dash_match.end)
                     if dash_match.start is not None and dash_match.end is not None else None)
            measured = dash_match.measured_length_mm
            passed = dash_match.passed
            pattern_proof = {"source_dash_mm": pattern[0], "source_gap_mm": pattern[1],
                             "source_intervals_mm": dash_match.expected_intervals_mm,
                             "endpoint_basis": "source_visible_ink",
                             "expected_ink_envelope_length_mm": (
                                 dash_match.expected_intervals_mm[-1][1]-dash_match.expected_intervals_mm[0][0]
                                 if dash_match.expected_intervals_mm else None),
                             "native_intervals_mm": dash_match.intervals_mm, "errors": dash_match.error_codes}
        else:
            candidates = [(max(math.dist(a, c), math.dist(b, d)), c, d)
                          for native_layer, c, d in observed if native_layer == layer]
            candidates += [(max(math.dist(a, d), math.dist(b, c)), d, c)
                           for native_layer, c, d in observed if native_layer == layer]
            match = min(candidates, key=lambda row: row[0]) if candidates else None
            measured = math.dist(match[1], match[2]) if match else None
            passed = match is not None and measured is not None and match[0] <= tolerance and abs(measured - math.dist(a, b)) <= tolerance
        length = math.dist(a, b)
        measurements.append({"source_handle": handle, "layer": layer, "expected_length_mm": length,
                             "source_start_mm": list(a), "source_end_mm": list(b),
                             "native_start_mm": list(match[1]) if match else None,
                             "native_end_mm": list(match[2]) if match else None,
                             "measured_length_mm": measured, "endpoint_error_mm": match[0] if match else None,
                             "pass": passed, **({"line_pattern": pattern_proof} if pattern_proof is not None else {})})
        matched_edges.append((handle, layer, a, b, match))
        if not passed:
            failures.append(f"CAD_NATIVE_MODEL_{geometry_kind}: {identity}: handle={handle}, layer={layer}, "
                            f"expected={length:.6g} mm, measured={measured}, "
                            f"endpoint_error={match[0] if match else None}"
                            f"{'; pattern_errors='+','.join(pattern_proof['errors']) if pattern_proof is not None else ''}")
    # Both planar directions are required; a lone intact edge is not scale proof.
    cross_axis = any(abs((b[0]-a[0])*(d[1]-c[1]) - (b[1]-a[1])*(d[0]-c[0])) > 1
                     for _, _, a, b in expected for _, _, c, d in expected)
    parallel_wall_constraints = []
    if geometry_kind == "WALL" and not cross_axis:
        # Cropping can leave only parallel real wall faces. Their source spacing,
        # not the viewport span or a room outline, constrains the transverse axis.
        for index, (handle, layer, a, b, match) in enumerate(matched_edges):
            length = math.dist(a, b)
            normal = (-(b[1] - a[1]) / length, (b[0] - a[0]) / length)
            for other_handle, other_layer, c, d, other_match in matched_edges[index + 1:]:
                if other_layer != layer:
                    continue
                separation = float(abs(sum(normal[i] * ((c[i] + d[i] - a[i] - b[i]) / 2) for i in range(2))))
                if separation < 5:
                    continue
                cross_axis = True
                measured_separation = (float(abs(sum(normal[i] * (
                    (other_match[1][i] + other_match[2][i] - match[1][i] - match[2][i]) / 2
                ) for i in range(2)))) if match and other_match else None)
                passed = measured_separation is not None and abs(measured_separation - separation) <= tolerance
                parallel_wall_constraints.append({
                    "source_handles": [handle, other_handle], "layer": layer,
                    "expected_separation_mm": separation, "measured_separation_mm": measured_separation,
                    "tolerance_mm": tolerance, "pass": passed,
                })
                if not passed:
                    failures.append(f"CAD_NATIVE_MODEL_WALL_SEPARATION: {identity}: handles={handle}/{other_handle}, "
                                    f"layer={layer}, expected={separation:.6g} mm, measured={measured_separation}")
    if geometry_kind == "STAIR_SECTION" and not cross_axis:
        # A transverse cut legitimately contains only horizontal tread traces.
        # Two separately located traces still constrain both plotted axes:
        # endpoint matching above tests their lengths AND vertical separation.
        points = [p for _, _, a, b in expected for p in (a, b)]
        cross_axis = (len(expected) >= 2 and all(
            max(p[i] for p in points)-min(p[i] for p in points) >= 5 for i in range(2)))
    if not cross_axis:
        failures.append(f"CAD_NATIVE_MODEL_INVENTORY: {identity}: insufficient independent {geometry_kind.lower()} axis constraints")
    return {"sheet_id": identity, "check": f"native_model_{geometry_kind.lower()}_projection", "tolerance_mm": tolerance,
            "translation_only_mm": [dx, dy], "measurements": measurements,
            "parallel_wall_constraints": parallel_wall_constraints,
            "pass": not failures, "errors": failures}


def build_native_scale_report(
    dxf_bytes: bytes, pdf_bytes: bytes, sheets: list[dict[str, Any]],
) -> dict[str, Any]:
    """Measure paper scale and applicable model walls; not complete source/detail proof."""
    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8", errors="strict")))
    sheet_ids = [str(sheet["sheet_id"]) for sheet in sheets]
    if document.layouts.names_in_taborder()[1:] != sheet_ids or not sheet_ids:
        raise ValueError("CAD_NATIVE_SCALE_INVENTORY: DXF tab order differs")
    checks, errors, model_checks = [], [], []
    points_per_mm = 72.0 / 25.4
    # Native vector coordinates are rounded to about 0.02 mm; do not fit scale.
    tolerance_mm = 0.05
    page_tolerance_mm = 0.25
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        if len(pdf) != len(sheets):
            raise ValueError("CAD_NATIVE_SCALE_INVENTORY: PDF page count differs")
        for index, sheet in enumerate(sheets):
            identity = sheet_ids[index]
            page = pdf[index]
            layout = document.layout(identity)
            size_mm = [page.rect.width / points_per_mm, page.rect.height / points_per_mm]
            from app.services.generators.cad_truth_gate import expected_sheet_paper_contract

            expected_paper = expected_sheet_paper_contract(sheet)
            expected_size = expected_paper[0] if expected_paper is not None else (0., 0.)
            page_ok = expected_paper is not None and page.rotation == 0 and all(
                abs(actual - expected) <= page_tolerance_mm
                for actual, expected in zip(size_mm, expected_size, strict=True)
            ) and all(abs(actual - expected) <= 1e-6 for actual, expected in zip(
                (float(layout.dxf.paper_width), float(layout.dxf.paper_height)), expected_size, strict=True))
            if not page_ok:
                errors.append(f"CAD_NATIVE_PAGE_SIZE: {identity}: measured {size_mm} mm, expected {expected_paper}")
            viewports = [v for v in layout.query("VIEWPORT")
                         if int(v.dxf.id) > 1 and int(v.dxf.status) > 0]
            if len(viewports) != 1 or float(viewports[0].dxf.height) <= 0:
                errors.append(f"CAD_NATIVE_SCALE_VIEWPORT: {identity}: expected one active viewport")
                continue
            denominator = float(viewports[0].dxf.view_height) / float(viewports[0].dxf.height)
            declared = str(sheet.get("viewport_scale", ""))
            if (not declared.startswith("1:") or not math.isfinite(denominator)
                    or denominator <= 0 or not math.isclose(
                        denominator, float(declared[2:]), rel_tol=1e-9, abs_tol=1e-6)):
                errors.append(f"CAD_NATIVE_SCALE_VIEWPORT: {identity}: declared {declared}, measured {denominator}")
                continue
            source_bars = list(layout.query('LWPOLYLINE[layer=="X-SCBAR"]'))
            # Count visible closed rectangular strokes, not SHX text outlines.
            native_bars = [draw["rect"] for draw in page.get_drawings()
                           if draw.get("layer") == "X-SCBAR" and draw["type"] in {"s", "fs"}
                           and draw.get("stroke_opacity", 1) >= 0.9
                           and draw.get("color") not in {(1.0, 1.0, 1.0), None}
                           and len(draw["items"]) == 1
                           and (draw["items"][0][0] == "re" or (
                               draw["items"][0][0] == "qu" and draw["items"][0][1].is_rectangular))
                           and draw["rect"].width > points_per_mm
                           and draw["rect"].height > points_per_mm]
            nts = sheet.get("display_scale") == "NTS"
            expected_width = 5000.0 / denominator
            passed = page_ok
            measured_width = None
            if nts:
                passed = passed and not source_bars and not native_bars
            else:
                native_bars.sort(key=lambda rect: rect.x0)
                if len(source_bars) != 5 or len(native_bars) != 5:
                    passed = False
                else:
                    measured_width = (native_bars[-1].x1 - native_bars[0].x0) / points_per_mm
                    for source, native in zip(source_bars, native_bars, strict=True):
                        vertices = list(source.get_points("xy"))
                        width = max(x for x, _ in vertices) - min(x for x, _ in vertices)
                        height = max(y for _, y in vertices) - min(y for _, y in vertices)
                        passed = passed and source.closed and all(math.isfinite(v) for v in native)
                        passed = passed and abs(width - expected_width / 5) <= 1e-6
                        passed = passed and not any(p[2] for p in source.get_points("xyb"))
                        passed = passed and page.rect.contains(native)
                        passed = passed and abs(native.width / points_per_mm - expected_width / 5) <= tolerance_mm
                        passed = passed and abs(native.height / points_per_mm - height) <= tolerance_mm
                    passed = passed and abs(measured_width - expected_width) <= tolerance_mm
                    for left, right in zip(native_bars, native_bars[1:]):
                        passed = passed and abs(left.x1 - right.x0) / points_per_mm <= tolerance_mm
                        passed = passed and abs(left.y0 - right.y0) / points_per_mm <= tolerance_mm
                        passed = passed and abs(left.y1 - right.y1) / points_per_mm <= tolerance_mm
            checks.append({"sheet_id": identity, "page_index": index,
                           "check": "native_five_metre_scale_bar", "nts": nts,
                           "viewport_denominator": denominator, "expected_width_mm": expected_width,
                           "measured_width_mm": measured_width, "native_segment_count": len(native_bars),
                           "page_size_mm": size_mm, "tolerance_mm": tolerance_mm, "pass": bool(passed)})
            if not passed:
                errors.append(f"CAD_NATIVE_SCALE_BAR: {identity}: expected {expected_width:.6g} mm/5 segments, "
                              f"observed {measured_width} mm/{len(native_bars)} segments; NTS={nts}")
            if (sheet.get("model_kind") in _WALL_VIEWS
                    or identity.startswith(("A-20", "E-20", "P-20", "P-21", "P-70"))):
                model = _native_wall_measurement(document, viewports[0], sheet, page,
                                                source_bars, native_bars, denominator)
                missing_axis = f"CAD_NATIVE_MODEL_INVENTORY: {identity}: insufficient independent wall axis constraints"
                wall_measurements = model.get("measurements", [])
                distinct_wall_edges = {
                    tuple(sorted((tuple(row["source_start_mm"]), tuple(row["source_end_mm"]))))
                    for row in wall_measurements
                }
                if (model["errors"] == [missing_axis] and sheet.get("viewport_crop_mode") == "source_plan_zone"
                        and len(wall_measurements) >= 2 and len(distinct_wall_edges) == len(wall_measurements)
                        and all(row["pass"] for row in wall_measurements)):
                    from app.services.generators.cad_native_grid_proof import build_native_grid_axis_report

                    grid = build_native_grid_axis_report(document, viewports[0], sheet, page,
                                                         model["translation_only_mm"])
                    model = {**model, "check": "native_model_wall_and_source_grid_projection",
                             "wall_only_report": model, "source_grid_axis_proof": grid,
                             "pass": grid["verdict"] == "PASS",
                             "errors": [] if grid["verdict"] == "PASS" else [*model["errors"], *grid["errors"]]}
                model_checks.append(model)
                errors.extend(model["errors"])
                for kind, applicable in (
                    ("STAIR", any("A-STAIR" in layer and "OVERHEAD" not in layer
                                  for layer in sheet.get("active_layers", []))),
                    ("STAIR_OVERHEAD", any("A-STAIR-OVERHEAD" in layer
                                           for layer in sheet.get("active_layers", []))),
                ):
                    if not applicable:
                        continue
                    stair_model = _native_wall_measurement(
                        document, viewports[0], sheet, page, source_bars, native_bars,
                        denominator, geometry_kind=kind,
                    )
                    model_checks.append(stair_model)
                    errors.extend(stair_model["errors"])
            if sheet.get("model_kind") == "building_section" and any(
                    "A-STAIR" in layer for layer in sheet.get("active_layers", [])):
                stair_model = _native_wall_measurement(
                    document, viewports[0], sheet, page, source_bars, native_bars,
                    denominator, geometry_kind="STAIR_SECTION",
                )
                model_checks.append(stair_model)
                errors.extend(stair_model["errors"])
    return {"schema": "scaffold.native_scale_bar/2", "verdict": "FAIL" if errors else "PASS",
            "source_dxf_sha256": hashlib.sha256(dxf_bytes).hexdigest(),
            "native_pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest(), "checks": checks,
            "model_checks": model_checks, "errors": errors}
