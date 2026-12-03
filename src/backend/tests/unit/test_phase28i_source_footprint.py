"""Portable actual-source coverage, ownership, void and invalid-input contracts."""
from __future__ import annotations

import asyncio
from copy import deepcopy
import math
import uuid

import pytest
import pymupdf
from shapely.geometry import Polygon
from shapely.ops import unary_union

from app.services.generators.base import GeneratorInput
from app.services.generators.geometry_loader import load_geometry
from app.services.generators.site_plan_generator import SitePlanGenerator
from tests.helpers.report_site_footprint import recorded_payload, expected_ground, verify_pdf_coverage, fill_geometry


def coverage_model(geo):
    model = getattr(geo, "site_footprint", None)
    assert model is not None, "FP_SOURCE_REGION_MODEL_MISSING"
    return model


def model_polygon(model):
    return unary_union([Polygon(r.exterior_m, r.holes_m) for r in model.regions])


def test_actual_adapter_retains_floor_boundary_and_wall_ownership():
    record, payload = recorded_payload()
    source = record["runtime_snapshot"]["architecture_geometry"]
    assert {f.get("id") for f in payload["floors"]} == {f["id"] for f in source["floors"]}, "FP_FLOOR_IDS_DROPPED"
    assert {v.get("id") for v in payload["room_boundary_vertices"]} == {v["id"] for v in source["boundaries"]}
    assert all(v.get("floor_id") and v.get("room_id") for v in payload["room_boundary_vertices"])
    assert {w.get("id") for w in payload["wall_segments"]} == {w["id"] for w in source["walls"]}
    assert all(w.get("floor_id") for w in payload["wall_segments"])


def test_actual_ground_coverage_is_valid_not_unordered_mixed_floor_endpoints():
    record, payload = recorded_payload()
    before = deepcopy(payload)
    geo = load_geometry(payload)
    # This first predicate detects the existing invalid polygon, not only a new field.
    polygon = Polygon(geo.building_footprint_vertices)
    assert polygon.is_valid and polygon.area > 0, "FP_MIXED_FLOOR_BOW_TIE"
    floor, owners, expected = expected_ground(record["runtime_snapshot"]["architecture_geometry"])
    assert polygon.symmetric_difference(expected).area < 1e-10
    model = coverage_model(geo)
    assert model.floor_id == floor["id"] and list(model.source_room_ids) == owners
    assert model_polygon(model).equals(expected)
    assert "FP_WALL_ENCLOSURE_SOURCE_GAP" in model.gaps
    assert "FP_NON_ROOM_FLOOR_SURFACE_GAP" in model.gaps
    assert payload == before


def test_actual_pdf_fill_matches_ground_source_and_preserves_gap_notes(tmp_path):
    record, payload = recorded_payload()
    source = GeneratorInput(project_id=uuid.UUID(record["provenance"]["project_id"]),
        design_run_id=uuid.UUID(record["provenance"]["design_run_id"]), project_name="Actual source footprint",
        project_code="SOURCE-FOOTPRINT", spec_version=1, spec_json=payload, geometry_data=load_geometry(payload))
    result = asyncio.run(SitePlanGenerator().generate(source))
    (tmp_path / "actual-ground-coverage.pdf").write_bytes(result.content)
    readback = verify_pdf_coverage(result.content, record["runtime_snapshot"]["architecture_geometry"])
    assert readback["projected_room_area_m2"] == 66.5
    assert result.metadata["site_footprint_source"]["floor_id"] == readback["floor_id"]
    assert set(result.metadata["site_footprint_source"]["source_room_ids"]) == set(readback["source_room_ids"])


def test_source_row_order_does_not_change_ground_regions():
    _, payload = recorded_payload()
    first = coverage_model(load_geometry(payload))
    changed = deepcopy(payload)
    for key in ("floors", "wall_segments", "room_boundary_vertices"):
        changed[key].reverse()
    second = coverage_model(load_geometry(changed))
    assert first == second


def test_upper_floor_geometry_cannot_change_ground_coverage():
    record, payload = recorded_payload()
    ground, _, _ = expected_ground(record["runtime_snapshot"]["architecture_geometry"])
    first = coverage_model(load_geometry(payload))
    changed = deepcopy(payload)
    for row in changed["room_boundary_vertices"]:
        if row.get("floor_id") != ground["id"]:
            row["x_m"] += 100.
            row["y_m"] += 50.
    second = coverage_model(load_geometry(changed))
    assert first.regions == second.regions and first.source_room_ids == second.source_room_ids


def source_regions(rectangles):
    floor = str(uuid.uuid5(uuid.NAMESPACE_URL, "footprint/input/floor"))
    vertices = []
    for index, (x, y, w, h) in enumerate(rectangles):
        owner = str(uuid.uuid5(uuid.NAMESPACE_URL, f"footprint/input/room/{index}"))
        for order, (px, py) in enumerate(((x, y), (x+w, y), (x+w, y+h), (x, y+h)), 1):
            vertices.append({"id": f"{owner}/{order}", "floor_id": floor, "room_id": owner,
                "vertex_order": order, "x_m": px, "y_m": py})
    return {"floors": [{"id": floor, "floor_number": 1}], "room_boundary_vertices": vertices}


@pytest.mark.parametrize("rectangles,area,components,holes", [
    ([(0, 0, 6, 2), (0, 4, 6, 2), (0, 2, 2, 2), (4, 2, 2, 2)], 32., 1, 1),
    ([(0, 0, 2, 2), (4, 0, 2, 2)], 8., 2, 0),
])
def test_real_input_voids_and_disconnected_regions_are_not_bbox_filled(rectangles, area, components, holes):
    payload = source_regions(rectangles)
    before = deepcopy(payload)
    model = coverage_model(load_geometry(payload))
    assert len(model.regions) == components and sum(len(r.holes_m) for r in model.regions) == holes
    assert math.isclose(model_polygon(model).area, area, abs_tol=1e-10)
    assert payload == before


@pytest.mark.parametrize("rectangles,area,components,holes", [
    ([(0, 0, 6, 2), (0, 4, 6, 2), (0, 2, 2, 2), (4, 2, 2, 2)], 32., 1, 1),
    ([(0, 0, 2, 2), (4, 0, 2, 2)], 8., 2, 0),
])
def test_actual_pdf_preserves_voids_and_disconnected_regions(rectangles, area, components, holes):
    payload = source_regions(rectangles)
    source = GeneratorInput(project_id=uuid.uuid4(), design_run_id=uuid.uuid4(),
        project_name="Source regions", project_code="REGIONS", spec_version=1,
        spec_json=payload, geometry_data=load_geometry(payload))
    result = asyncio.run(SitePlanGenerator().generate(source))
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        filled = [r for r in pdf[0].get_drawings() if r.get("fill") is not None
            and all(abs(a-b/255) < 1e-5 for a, b in zip(r["fill"], (226, 232, 240), strict=True))]
        shapes = [fill_geometry(row) for row in filled]
        assert len(shapes) == components
        assert sum(len(shape.interiors) for shape in shapes) == holes
        assert all(row["even_odd"] for row in filled), "FP_PDF_HOLE_FILL_RULE"
        scale = result.metadata["drawing_scale"]
        assert pdf[0].search_for(f"SCALE 1:{scale}")
        factor = 1000./scale*72./25.4
        assert math.isclose(sum(shape.area for shape in shapes)/factor**2, area, abs_tol=1e-4)


def test_site_bounded_source_keeps_serialized_vector_precision_on_large_paper():
    from app.services.calculators.layout_engine import LayoutReservation, generate_layout
    from app.services.calculators.room_program import build_residential_room_program

    floor = str(uuid.uuid4())
    program = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)[0]
    rooms = [{"id": uuid.uuid5(uuid.UUID(floor), row["room_code"]), "name": row["name"], "type": row["room_type"],
        "width_m": row["width_m"], "length_m": row["length_m"], "area_m2": row["width_m"]*row["length_m"]} for row in program]
    packed = generate_layout(rooms, uuid.UUID(floor), "Ground", 1, variant="wet_core_left", max_row_width_m=6.85,
        hard_bounds_m=(6.85, 14.85), reservations=[LayoutReservation("stair", 0, 0, 2.2, 4.08)])
    boundaries = []
    owners = []
    for room in packed.rooms:
        owner = str(room.room_id)
        owners.append({"id": owner, "floor_id": floor})
        x, y = room.x+2.075, room.y+3.075
        for order, (px, py) in enumerate(((x, y), (x+room.width, y), (x+room.width, y+room.length), (x, y+room.length)), 1):
            boundaries.append({"id": f"{owner}/{order}", "room_id": owner, "floor_id": floor,
                "vertex_order": order, "x_m": px, "y_m": py})
    site = [{"vertex_order": index, "x_m": x, "y_m": y} for index, (x, y) in enumerate(((0, 0), (11, 0), (11, 20), (0, 20)), 1)]
    payload = {"floors": [{"id": floor, "floor_number": 1}], "rooms": owners,
        "room_boundary_vertices": boundaries, "site_boundary_vertices": site}
    architecture = {"floors": payload["floors"], "rooms": owners, "boundaries": boundaries,
        "ancillary_geometry": {"site_boundary_vertices": site}}
    source = GeneratorInput(project_id=uuid.uuid4(), design_run_id=uuid.uuid4(), project_name="Bounded source",
        project_code="SOURCE-PRECISION", spec_version=1, spec_json=payload, geometry_data=load_geometry(payload))
    result = asyncio.run(SitePlanGenerator().generate(source))
    actual = verify_pdf_coverage(result.content, architecture)
    assert actual["projected_room_area_m2"] == 66.5


@pytest.mark.parametrize("kind", ["missing_floor", "mixed_owner", "duplicate_order", "nonfinite", "arc", "bow_tie"])
def test_invalid_source_does_not_become_a_plausible_filled_polygon(kind):
    payload = source_regions([(0, 0, 2, 2)])
    rows = payload["room_boundary_vertices"]
    if kind == "missing_floor":
        payload["floors"] = []
    elif kind == "mixed_owner":
        rows[0]["floor_id"] = "unrelated-floor"
    elif kind == "duplicate_order":
        rows[1]["vertex_order"] = rows[0]["vertex_order"]
    elif kind == "nonfinite":
        rows[0]["x_m"] = float("nan")
    elif kind == "arc":
        rows[0]["is_arc_midpoint"] = True
    else:
        rows[1]["x_m"], rows[1]["y_m"] = 2., 2.
        rows[2]["x_m"], rows[2]["y_m"] = 2., 0.
    model = coverage_model(load_geometry(payload))
    assert model.regions == () and model.gaps, "FP_INVALID_SOURCE_PAINTED"
