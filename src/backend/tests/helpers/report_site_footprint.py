"""Independent source-ring and actual-PDF coverage oracles, not product models."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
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
        assert len(document) == 1
        page = document[0]
        drawings = page.get_drawings()
        filled = [r for r in drawings if r.get("fill") is not None
                  and all(abs(a-b) < 1e-5 for a, b in zip(r["fill"], (.85, .85, .88), strict=True))]
        assert len(filled) > 0, "FP_ACTUAL_PDF_COVERAGE_MISSING"
        shapes = [fill_geometry(r) for r in filled]
        observed_float32 = unary_union(shapes)
        precise, precise_boundary = precise_site_vectors(content)
        assert len(precise) == len(filled), "FP_SERIALIZED_AND_RENDERED_PATH_COUNT"
        observed = unary_union([fill_geometry(row) for row in precise])
        assert observed.boundary.hausdorff_distance(observed_float32.boundary)*25.4/72. < .01, "FP_PDF_READERS_DISAGREE"
        # Anchor to actual site-boundary ink; infer no building origin or fit scale.
        site = sorted(architecture["ancillary_geometry"]["site_boundary_vertices"], key=lambda v: v["vertex_order"])
        boundary = [r for r in drawings if r.get("color") is not None
                    and all(abs(a-.05) < 1e-5 for a in r["color"])
                    and math.isclose(r["width"], 1., abs_tol=1e-5)
                    and len(r["items"]) == 1 and r["items"][0][0] == "l"
                    and abs(r["items"][0][1]-r["items"][0][2]) > 100.]
        assert len(boundary) == len(site) == 4, "FP_ACTUAL_SITE_ANCHOR"
        assert len(precise_boundary) == len(site), "FP_SERIALIZED_SITE_ANCHOR"
        anchor_x, anchor_y = precise_boundary[0][0]
        factor = 1000./50.*72./25.4
        expected_paper = affine_transform(expected, [factor, 0., 0., -factor,
            anchor_x-site[0]["x_m"]*factor, anchor_y+site[0]["y_m"]*factor])
        area_error_m2 = observed.symmetric_difference(expected_paper).area/factor**2
        distance_mm = observed.boundary.hausdorff_distance(expected_paper.boundary)*25.4/72.
        assert area_error_m2 < 1e-4 and distance_mm < .01, ("FP_ACTUAL_PDF_SOURCE_COVERAGE", area_error_m2, distance_mm)
        assert all(page.rect.contains(r["rect"]) for r in filled), "FP_ACTUAL_PDF_CLIPPED"
        text = page.get_text()
        assert "SCALE 1:50" in text
        if require_notes:
            assert "PARTIAL SOURCE" in text and "wall enclosure" in text, "FP_MISSING_SOURCE_NOTES"
    return {"floor_id": floor["id"], "source_room_ids": owners, "projected_room_area_m2": expected.area,
        "pdf_source_area_error_m2": area_error_m2, "paper_hausdorff_mm": distance_mm,
        "pdf_components": len(shapes), "scope": "SOURCE_GROUND_ROOM_COVERAGE_NOT_COMPLETE_BUILDING_OR_NATIVE_ACCEPTANCE"}
