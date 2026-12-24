"""Read serialized site vectors without MuPDF's float32 coordinate conversion."""
from __future__ import annotations

from copy import deepcopy
import io
import math

import numpy as np
from pypdf import PdfReader
from pypdf.generic import ContentStream


def precise_site_vectors(content, *, coverage_rgb, coverage_width, boundary_rgb, boundary_width):
    reader = PdfReader(io.BytesIO(content))
    assert len(reader.pages) in (1, 2)
    page = reader.pages[0]
    assert page.rotation == 0 and tuple(page.mediabox[:2]) == (0, 0), "FP_UNSUPPORTED_SERIALIZED_PAGE_FRAME"
    assert tuple(page.cropbox) == tuple(page.mediabox)
    height = float(page.mediabox.height)
    filled, boundary = [], []

    def matrix(values):
        a, b, c, d, e, f = map(float, values)
        return np.array(((a, c, e), (b, d, f), (0., 0., 1.)))

    def walk(stream, resources, initial, depth=0):
        assert depth < 12, "FP_PDF_FORM_RECURSION"
        state, stack, paths, curved = deepcopy(initial), [], [], False

        def point(x, y):
            px, py, _ = state["matrix"] @ np.array((float(x), float(y), 1.))
            return (float(px), height-float(py))

        for operands, operation in ContentStream(stream, reader).operations:
            if operation == b"q":
                stack.append(deepcopy(state))
            elif operation == b"Q":
                assert stack
                state = stack.pop()
            elif operation == b"cm":
                state["matrix"] = state["matrix"] @ matrix(operands)
            elif operation in (b"rg", b"RG"):
                state["fill" if operation == b"rg" else "stroke"] = tuple(map(float, operands))
            elif operation == b"w":
                state["width"] = float(operands[0])
            elif operation == b"m":
                paths.append([point(*operands)])
            elif operation == b"l":
                assert paths
                paths[-1].append(point(*operands))
            elif operation == b"h":
                assert paths
                if paths[-1][-1] != paths[-1][0]:
                    paths[-1].append(paths[-1][0])
            elif operation == b"re":
                x, y, w, h = map(float, operands)
                paths.append([point(x, y), point(x+w, y), point(x+w, y+h), point(x, y+h), point(x, y)])
            elif operation in (b"c", b"v", b"y"):
                curved = True
            elif operation == b"Do":
                obj = resources["/XObject"][operands[0]].get_object()
                if obj.get("/Subtype") == "/Form":
                    child = deepcopy(state)
                    child["matrix"] = state["matrix"] @ matrix(obj.get("/Matrix", (1, 0, 0, 1, 0, 0)))
                    walk(obj, obj.get("/Resources", resources), child, depth+1)
            elif operation in (b"S", b"s", b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*", b"n"):
                paints_fill = operation in (b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*")
                paints_stroke = operation in (b"S", b"s", b"B", b"B*", b"b", b"b*")
                scale = float(np.linalg.norm(state["matrix"][:2, 0]))
                width = state["width"] * scale
                if (paints_fill and paints_stroke and math.isclose(width, coverage_width, abs_tol=1e-7)
                        and all(abs(a-b) < 1e-6 for a, b in zip(state["fill"], coverage_rgb, strict=True))):
                    assert paths and not curved, "FP_SERIALIZED_COVERAGE_CURVE_UNSUPPORTED"
                    assert operation.endswith(b"*") or len(paths) == 1, "FP_UNSUPPORTED_NONZERO_HOLE_FILL"
                    items = []
                    for ring in paths:
                        if ring[-1] != ring[0]:
                            ring = [*ring, ring[0]]
                        items.extend(("l", first, second) for first, second in zip(ring, ring[1:]))
                    filled.append({"items": items, "even_odd": operation.endswith(b"*")})
                if (paints_stroke and not curved and math.isclose(width, boundary_width, abs_tol=1e-7)
                        and all(abs(a-b) < 1e-6 for a, b in zip(state["stroke"], boundary_rgb, strict=True))):
                    boundary.extend(path for path in paths if len(path) == 2)
                paths, curved = [], False
        assert not stack, "FP_UNBALANCED_PDF_GRAPHICS_STATE"

    walk(page.get_contents(), page["/Resources"], {"matrix": np.eye(3), "fill": (0., 0., 0.),
        "stroke": (0., 0., 0.), "width": 1.})
    return filled, boundary
