"""Independent PDF vector, numeric trace and painted-ink dimension readback."""
from __future__ import annotations

import math
import re
from collections.abc import Sequence
from itertools import permutations
from typing import Any

from ezdxf.entities import Dimension


def verify_elevation_pdf_dimension_ink(
    page: Any, dimensions: Sequence[Any], *, ground_origin: tuple[float, float],
    cad_scale: float, pdf_scale: float, paper_origin: tuple[float, float],
) -> dict[str, Any]:
    """Use source-checked CAD endpoints and wall registration,never renderer maps."""
    import pymupdf

    point = 72 / 25.4
    report: dict[str, Any] = {"expected": len(dimensions), "dimensions": [], "issues": []}
    if not dimensions or not all(math.isfinite(s) and s > 0 for s in (cad_scale, pdf_scale)):
        report["issues"].append("PDF_DIMENSION_SOURCE_OR_SCALE_UNPROVEN")
        return report
    factor = point / pdf_scale
    paths = page.get_drawings()

    def dark(color: Any) -> bool:
        return color is not None and bool(color) and max(color) <= .25

    strokes = [(tuple(item[1]), tuple(item[2])) for path in paths
               if path["type"] in {"s", "fs"} and dark(path.get("color"))
               and path.get("stroke_opacity", 1) >= .99
               and .10 <= float(path.get("width") or 0)/point <= .20
               for item in path["items"] if item[0] == "l"]
    arrows = [tuple(tuple(item[1]) for item in path["items"]) for path in paths
              if path["type"] in {"f", "fs"} and dark(path.get("fill"))
              and path.get("fill_opacity", 1) >= .99 and len(path["items"]) == 3
              and all(item[0] == "l" for item in path["items"])
              and all(math.dist(tuple(path["items"][i][2]), tuple(path["items"][(i+1)%3][1])) <= .01*point
                      for i in range(3))]
    traces = [(span, "".join(chr(c[0]) for c in span["chars"]).strip()) for span in page.get_texttrace()]
    numerals = [(span, text) for span, text in traces if re.fullmatch(r"\d+", text)]
    if len(numerals) != len(dimensions):
        report["issues"].append(f"PDF_DIMENSION_NUMERIC_INVENTORY expected={len(dimensions)} actual={len(numerals)}")
    # Confirm that saved vector objects survive actual paint order and clipping.
    zoom = 3
    raster = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)

    def painted(position: tuple[float, float]) -> bool:
        x, y = round(position[0]*zoom-raster.x), round(position[1]*zoom-raster.y)
        return any(max(raster.pixel(x+dx, y+dy)[:3]) < 192
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                   if 0 <= x+dx < raster.width and 0 <= y+dy < raster.height)

    def segment_matches(actual: Any, target: Any) -> bool:
        return any(all(math.dist(a, b) <= factor for a, b in zip(order, target))
                   for order in (actual, actual[::-1]))

    def pdf_point(position: Any) -> tuple[float, float]:
        return (paper_origin[0]+(position.x-ground_origin[0])*factor,
                paper_origin[1]-(position.y-ground_origin[1])*factor)

    for dimension in dimensions:
        if not isinstance(dimension, Dimension):
            report["issues"].append("PDF_DIMENSION_NATIVE_PRIMITIVE_UNPROVEN")
            continue
        tags = dict(str(tag.value).split("=", 1) for tag in dimension.get_xdata("SCAFFOLD")
                    if tag.code == 1000 and "=" in str(tag.value))
        identity = tags.get("dim_id", dimension.dxf.handle)
        row: dict[str, Any] = {"dim_id": identity, "expected_mm": float(dimension.get_measurement()), "issues": []}
        issues = row["issues"]
        first, second = dimension.dxf.defpoint2, dimension.dxf.defpoint3
        a, b = pdf_point(first), pdf_point(second)
        lane = dimension.dxf.defpoint-first
        offset = (lane.x/cad_scale*point, -lane.y/cad_scale*point)
        start, end = (a[0]+offset[0], a[1]+offset[1]), (b[0]+offset[0], b[1]+offset[1])
        length = math.dist(start, end)
        if not math.isfinite(length) or length <= 0:
            issues.append("SOURCE_DIMENSION_LENGTH_INVALID")
            report["dimensions"].append(row)
            report["issues"].append(f"{identity}: {issues}")
            continue
        unit = ((end[0]-start[0])/length, (end[1]-start[1])/length)
        normal = (-unit[1], unit[0])
        midpoint = ((start[0]+end[0])/2, (start[1]+end[1])/2)
        targets = ((start, end), (a, start), (b, end))
        for index, target in enumerate(targets):
            matches = [stroke for stroke in strokes if segment_matches(stroke, target)]
            kind = "DIMENSION_LINE" if index == 0 else f"EXTENSION_{index}"
            if len(matches) != 1:
                issues.append(f"{kind}_COUNT expected=1 actual={len(matches)}")
                continue
            if index == 0:
                measured = math.dist(*matches[0])/factor
                row["measured_length_mm"] = measured
                if abs(measured-row["expected_mm"]) > 1:
                    issues.append(f"DIMENSION_LENGTH expected={row['expected_mm']} actual={measured}")
            witnesses = [(target[0][0]+(target[1][0]-target[0][0])*t,
                          target[0][1]+(target[1][1]-target[0][1])*t) for t in (.25, .5, .75)]
            if not all(painted(p) for p in witnesses):
                issues.append(f"{kind}_PAINT_MISSING")
        for index, (tip, sign) in enumerate(((start, 1), (end, -1)), 1):
            base = (tip[0]+sign*3*point*unit[0], tip[1]+sign*3*point*unit[1])
            target_arrow = (tip, (base[0]+.5*point*normal[0], base[1]+.5*point*normal[1]),
                            (base[0]-.5*point*normal[0], base[1]-.5*point*normal[1]))
            arrow_matches = [arrow for arrow in arrows if any(all(math.dist(a, b) <= .05*point
                       for a, b in zip(order, target_arrow)) for order in permutations(arrow))]
            if len(arrow_matches) != 1:
                issues.append(f"ARROW_{index}_GEOMETRY expected=1 actual={len(arrow_matches)}")
            elif not painted((tip[0]+sign*2*point*unit[0], tip[1]+sign*2*point*unit[1])):
                issues.append(f"ARROW_{index}_PAINT_MISSING")
        candidates = []
        for span, text in numerals:
            rect = pymupdf.Rect(span["bbox"])
            center = ((rect.x0+rect.x1)/2, (rect.y0+rect.y1)/2)
            delta = (center[0]-midpoint[0], center[1]-midpoint[1])
            along = delta[0]*unit[0]+delta[1]*unit[1]
            outward = -delta[0]*normal[0]-delta[1]*normal[1]
            if abs(along) <= 2*point and -2*point <= outward <= 8*point:
                candidates.append((span, text, rect, along))
        if len(candidates) != 1:
            issues.append(f"NUMERIC_LABEL_COUNT expected=1 actual={len(candidates)}")
        else:
            span, text, rect, along = candidates[0]
            row["observed_text"] = text
            if text != f"{row['expected_mm']:.0f}":
                issues.append(f"NUMERIC_VALUE expected={row['expected_mm']:.0f} actual={text}")
            if (span["type"] != 0 or span.get("opacity", 1) < .99 or not dark(span.get("color"))):
                issues.append("NUMERIC_LABEL_NOT_VISIBLE")
            if span["size"]/point < 2.5-1e-4:
                issues.append("NUMERIC_LABEL_BELOW_2_5_MM")
            if math.dist(tuple(span["dir"]), unit) > 1e-5:
                issues.append("NUMERIC_LABEL_ORIENTATION")
            if abs(along) > .05*point:
                issues.append("NUMERIC_LABEL_NOT_CENTERED")
            gap = min(-(p.x-midpoint[0])*normal[0]-(p.y-midpoint[1])*normal[1]
                      for p in (rect.tl, rect.tr, rect.br, rect.bl))/point
            row["text_line_gap_mm"] = gap
            if gap < 1-.01:
                issues.append(f"NUMERIC_TEXT_LINE_GAP expected>=1mm actual={gap}")
            if not page.rect.contains(rect):
                issues.append("NUMERIC_LABEL_OUTSIDE_PAGE")
            clip = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=rect, alpha=False)
            samples = clip.samples
            if not any(max(samples[i:i+3]) < 192 for i in range(0, len(samples), clip.n)):
                issues.append("NUMERIC_LABEL_PAINT_MISSING")
        report["dimensions"].append(row)
        report["issues"].extend(f"{identity}: {issue}" for issue in issues)
    return report
