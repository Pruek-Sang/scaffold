"""Inspect actual source roads and PDF vector ink; not native/Cloud proof."""
from __future__ import annotations

import math
import re

import pymupdf


_SITE_INK_RGB = (30, 36, 44)


def pdf_road_readback(content, geo):
    with pymupdf.open(stream=content, filetype="pdf") as document:
        # Page 1 is the lot and its setbacks. A Run with a frame adds the setting-out sheet.
        assert len(document) in (1, 2), "FRONTAGE_PDF_PAGES"
        page = document[0]
        scale = _declared_scale(page)
        drawings = [row for row in page.get_drawings() if row.get("color") is not None
                    and math.isclose(row["width"], 2.2, abs_tol=1e-5)
                    and all(abs(a-b/255.0) < 1e-5 for a, b in zip(row["color"], _SITE_INK_RGB, strict=True))]
        lengths = []
        for row in drawings:
            assert len(row["items"]) == 1 and row["items"][0][0] == "l", "FRONTAGE_PDF_EDGE_SHAPE"
            _, first, second = row["items"][0]
            lengths.append(math.hypot(second.x-first.x, second.y-first.y)*25.4/72.)
        expected = []
        for road in geo.road_frontages:
            first = geo.site_boundary[road.start_vertex_index]
            second = geo.site_boundary[road.end_vertex_index]
            expected.append(math.hypot(second.x_m-first.x_m, second.y_m-first.y_m)*1000./scale)
        assert len(lengths) == len(expected), ("FRONTAGE_PDF_INK_COUNT", lengths, expected)
        assert all(math.isclose(a, b, abs_tol=.001) for a, b in zip(sorted(lengths), sorted(expected), strict=True)), (
            "FRONTAGE_PDF_SCALE", lengths, expected)
        return {"road_paths": len(lengths), "paper_lengths_mm": lengths,
                "expected_paper_lengths_mm": expected, "scale": f"1:{scale}", "pages": len(document),
                "scope": "ACTUAL_PDF_VECTOR_NOT_NATIVE_PLOTTED_OR_FULL_GEOMETRY_ACCEPTANCE"}


def _declared_scale(page):
    matches = {int(value) for value in re.findall(r"(?:SCALE|มาตราส่วน)\s+1:(\d+)", page.get_text())}
    assert len(matches) == 1, ("FRONTAGE_PDF_DECLARED_SCALE", matches)
    return matches.pop()


def boundary_page_readback(content):
    with pymupdf.open(stream=content, filetype="pdf") as document:
        page = document[0]
        lines = [row for row in page.get_drawings() if row.get("color") is not None
                 and all(abs(a-b/255.0) < 1e-5 for a, b in zip(row["color"], _SITE_INK_RGB, strict=True))
                 and math.isclose(row["width"], 1.1, abs_tol=1e-5)
                 and len(row["items"]) == 1 and row["items"][0][0] == "l"
                 and abs(row["items"][0][1]-row["items"][0][2]) > 100.]
        assert len(lines) == 4, ("SITE_BOUNDARY_VECTOR_COUNT", len(lines))
        outside = [tuple(row["rect"]) for row in lines if not page.rect.contains(row["rect"])]
        assert outside == [], ("SITE_BOUNDARY_OFF_PAGE", outside, tuple(page.rect))
        lengths = [abs(row["items"][0][1]-row["items"][0][2])*25.4/72. for row in lines]
        return {"boundary_paths": 4, "page_mm": [page.rect.width*25.4/72., page.rect.height*25.4/72.],
                "boundary_lengths_mm": lengths, "scale": f"1:{_declared_scale(page)}",
                "boundary_bounds_pt": [list(row["rect"]) for row in lines]}
