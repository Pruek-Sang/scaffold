"""Independent source-ring and actual-PDF coverage oracles, not product models."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re
import uuid

import pymupdf
from shapely.affinity import affine_transform
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.validation import explain_validity

from app.services.architecture_snapshot import load_architecture_geometry_snapshot
from app.services.exports import _geometry_payload_from_loaded_rows
from tests.helpers.pdf_site_vectors import precise_site_vectors


def recorded_payload():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    record = json.loads(raw)
    ids = {k: uuid.UUID(record["provenance"][k]) for k in ("project_id", "spec_id", "design_run_id")}
    snapshot = load_architecture_geometry_snapshot(record["runtime_snapshot"], **ids)
    assert snapshot is not None
    payload = _geometry_payload_from_loaded_rows(deepcopy(record["room_payload"]), record["runtime_snapshot"], {
        "room_boundary_vertices": snapshot.boundaries, "wall_segments": snapshot.walls,
        "openings": snapshot.openings, **snapshot.ancillary_geometry})
    return record, payload


def expected_ground(model):
    floor = min(model["floors"], key=lambda f: f["floor_number"])
    owners = sorted(r["id"] for r in model["rooms"] if r["floor_id"] == floor["id"])
    polygons = []
    for owner in owners:
        vertices = sorted((v for v in model["boundaries"] if v["room_id"] == owner), key=lambda v: v["vertex_order"])
        polygon = Polygon([(v["x_m"], v["y_m"]) for v in vertices])
        assert polygon.is_valid and polygon.area > 0, (owner, explain_validity(polygon))
        polygons.append(polygon)
    assert polygons
    return floor, owners, unary_union(polygons)


def fill_geometry(row):
    rings, points = [], []
    for item in row["items"]:
        if item[0] == "l":
            first, second = tuple(item[1]), tuple(item[2])
            if points and points[-1] != first:
                rings.append(points)
                points = []
            if not points:
                points.append(first)
            points.append(second)
        elif item[0] == "re":
            if points:
                rings.append(points)
                points = []
            rect = item[1]
            rings.append([tuple(rect.tl), tuple(rect.tr), tuple(rect.br), tuple(rect.bl)])
        else:
            raise AssertionError(f"FP_UNEXPECTED_PDF_PATH {item[0]}")
    if points:
        rings.append(points)
    result = Polygon()
    for ring in rings:
        polygon = Polygon(ring)
        assert polygon.is_valid and polygon.area > 0, ("FP_PDF_INVALID_RING", explain_validity(polygon))
        result = result.symmetric_difference(polygon)
    assert result.is_valid and not result.is_empty, "FP_PDF_EMPTY_OR_INVALID_COVERAGE"
    return result


def verify_pdf_coverage(content, architecture, *, require_notes=True):
    floor, owners, expected = expected_ground(architecture)
    with pymupdf.open(stream=content, filetype="pdf") as document:
        assert len(document) in (1, 2)  # The setting-out sheet follows the coverage page.
        page = document[0]
        drawings = page.get_drawings()
        coverage_rgb = (226 / 255, 232 / 255, 240 / 255)
        coverage_width = .8
        boundary_rgb = (30 / 255, 36 / 255, 44 / 255)
        boundary_width = 1.1
        filled = [r for r in drawings if r.get("fill") is not None
                  and all(abs(a-b) < 1e-5 for a, b in zip(r["fill"], coverage_rgb, strict=True))
                  and math.isclose(r.get("width") or 0, coverage_width, abs_tol=1e-5)]
        assert len(filled) > 0, "FP_ACTUAL_PDF_COVERAGE_MISSING"
        shapes = [fill_geometry(r) for r in filled]
        observed_float32 = unary_union(shapes)
        precise, precise_boundary = precise_site_vectors(
            content, coverage_rgb=coverage_rgb, coverage_width=coverage_width,
            boundary_rgb=boundary_rgb, boundary_width=boundary_width,
        )
        assert len(precise) == len(filled), "FP_SERIALIZED_AND_RENDERED_PATH_COUNT"
        observed = unary_union([fill_geometry(row) for row in precise])
        assert observed.boundary.hausdorff_distance(observed_float32.boundary)*25.4/72. < .01, "FP_PDF_READERS_DISAGREE"
        # Anchor to actual site-boundary ink; infer no building origin or fit scale.
        site = sorted(architecture["ancillary_geometry"]["site_boundary_vertices"], key=lambda v: v["vertex_order"])
        boundary = [r for r in drawings if r.get("color") is not None
                    and all(abs(a-b) < 1e-5 for a, b in zip(r["color"], boundary_rgb, strict=True))
                    and math.isclose(r["width"], boundary_width, abs_tol=1e-5)
                    and len(r["items"]) == 1 and r["items"][0][0] == "l"]
        assert len(boundary) == len(site) == 4, "FP_ACTUAL_SITE_ANCHOR"
        assert len(precise_boundary) == len(site), "FP_SERIALIZED_SITE_ANCHOR"
        text = page.get_text()
        left_labels = page.search_for("Left Setback")
        right_labels = page.search_for("Right Setback")
        assert len(left_labels) == len(right_labels) == 1, "FP_SIDE_SETBACK_LABEL_INVENTORY"
        assert not left_labels[0].intersects(right_labels[0]), "FP_SIDE_SETBACK_LABEL_OVERLAP"
        printed_scales = {int(scale) for scale in re.findall(r"(?m)^\s*1:(\d+)\s*$", text)}
        assert len(printed_scales) == 1 and min(printed_scales) > 0, "FP_ACTUAL_PDF_SCALE_LABEL"
        factor = 1000. / printed_scales.pop() * 72. / 25.4
        anchor_x, anchor_y = precise_boundary[0][0]
        for index, (first, last) in enumerate(precise_boundary):
            for point, vertex in ((first, site[index]), (last, site[(index + 1) % len(site)])):
                source_point = (anchor_x + (vertex["x_m"] - site[0]["x_m"]) * factor,
                                anchor_y - (vertex["y_m"] - site[0]["y_m"]) * factor)
                assert math.dist(point, source_point) * 25.4 / 72. < .01, "FP_ACTUAL_SITE_EDGE_SCALE"
        expected_paper = affine_transform(expected, [factor, 0., 0., -factor,
            anchor_x-site[0]["x_m"]*factor, anchor_y+site[0]["y_m"]*factor])
        area_error_m2 = observed.symmetric_difference(expected_paper).area/factor**2
        distance_mm = observed.boundary.hausdorff_distance(expected_paper.boundary)*25.4/72.
        assert area_error_m2 < 1e-4 and distance_mm < .01, ("FP_ACTUAL_PDF_SOURCE_COVERAGE", area_error_m2, distance_mm)
        assert all(page.rect.contains(r["rect"]) for r in filled), "FP_ACTUAL_PDF_CLIPPED"
        if require_notes:
            visible_text = " ".join(text.split())
            assert "Partial Source" in visible_text and "wall enclosure" in visible_text, "FP_MISSING_SOURCE_NOTES"
    return {"floor_id": floor["id"], "source_room_ids": owners, "projected_room_area_m2": expected.area,
        "pdf_source_area_error_m2": area_error_m2, "paper_hausdorff_mm": distance_mm,
        "pdf_components": len(shapes), "scope": "SOURCE_GROUND_ROOM_COVERAGE_NOT_COMPLETE_BUILDING_OR_NATIVE_ACCEPTANCE"}
