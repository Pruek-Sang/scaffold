"""Actual architectural contributors with independent emitted-geometry oracles.

Output is deliberately a partial modelspace DXF, not a complete export or a
paper/native scale acceptance packet. No calculator/router is replaced.
"""
from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
import re
from typing import Any
import uuid

from ezdxf.path import make_path
from shapely.geometry import Polygon

from app.models.bim_core import Project
from app.models.run_results import DesignRun
from app.services.architecture_snapshot import load_architecture_geometry_snapshot
from app.services.exports import _map_dxf_composition
from app.services.generators.base import DXFCompositionInput, DXFFloorInput
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_generator import (
    CompositeAssembler, DXFGenerator, OpeningContributor, WallContributor, architectural_door_sweeps,
)
from tests.helpers.cad_symbols import symbol_parts


def recorded_architecture_composition(record: dict[str, Any]) -> DXFCompositionInput:
    before = deepcopy(record)
    ids = {key: uuid.UUID(record["provenance"][key])
           for key in ("project_id", "spec_id", "design_run_id")}
    snapshot = load_architecture_geometry_snapshot(
        record["runtime_snapshot"], project_id=ids["project_id"],
        spec_id=ids["spec_id"], design_run_id=ids["design_run_id"],
    )
    assert snapshot is not None and len(snapshot.floors) == 2 and len(snapshot.rooms) == 11
    rooms = deepcopy(record["room_payload"])
    for room in rooms:
        room["id"] = uuid.UUID(room["id"])
    run = DesignRun(id=ids["design_run_id"], project_id=ids["project_id"],
                    spec_id=ids["spec_id"], input_snapshot=deepcopy(record["runtime_snapshot"]))
    # Real immutable-source hydration/transport only; no database/query/result stub.
    composition = _map_dxf_composition(run, Project(id=ids["project_id"]), rooms, {
        "room_boundary_vertices": snapshot.boundaries, "wall_segments": snapshot.walls,
        "openings": snapshot.openings, **snapshot.ancillary_geometry,
    })
    assert record == before, "Architecture replay changed the recorded source"
    assert {str(floor.floor_id) for floor in composition.floors} == {
        row["id"] for row in record["runtime_snapshot"]["architecture_geometry"]["floors"]}
    return composition


def render_architectural_probe(floor: DXFFloorInput, directory: Path) -> tuple[Any, list[dict[str, Any]]]:
    before = deepcopy(floor)
    assembler, generator = CompositeAssembler(), DXFGenerator()
    WallContributor().contribute(assembler.msp, floor.wall_segments, floor.openings, 0, 0,
                                 "PARTIAL_REPORT_ARCHITECTURAL_BASELINE")
    OpeningContributor().contribute(assembler.msp, floor.openings, floor.wall_segments, 0, 0,
                                    "PARTIAL_REPORT_ARCHITECTURAL_BASELINE")
    door_sweeps = architectural_door_sweeps(floor.openings, floor.wall_segments, 0, 0)
    for index, room in enumerate(floor.rooms, start=1):
        generator._draw_room(assembler.msp, room, index, 0, 0,
                            "PARTIAL_REPORT_ARCHITECTURAL_BASELINE", draw_wall_outline=False,
                            drawing_scale=50, grid_x_positions=(), door_sweeps_by_room=door_sweeps)
    points = [point for room in floor.rooms for point in room["boundary_vertices"]]
    bounds = (min(p[0] for p in points), min(p[1] for p in points),
              max(p[0] for p in points), max(p[1] for p in points))
    proof = generator._draw_floor_dimensions(assembler.msp, *bounds, floor.floor_number,
                                             "PARTIAL_REPORT_ARCHITECTURAL_BASELINE", 50, floor)
    assert floor == before, "Actual contributors mutated their immutable floor input"
    directory.mkdir(parents=True, exist_ok=True)
    assembler.doc.saveas(directory / f"partial-architecture-floor-{floor.floor_number}.dxf")
    (directory / "dimension-source-proof.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    return assembler.doc, proof


def _tags(entity: Any) -> dict[str, str]:
    values = [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000]
    return {key: value for text in values if "=" in text for key, value in [text.split("=", 1)]}


def kitchen_counter_door_collisions(document: Any, floor: DXFFloorInput) -> list[dict[str, Any]]:
    kitchens = {str(room["id"]) for room in floor.rooms if room["room_type"] == "kitchen"}
    assert len(kitchens) > 0
    openings = {str(row["id"]): row for row in floor.openings}
    counters = []
    for entity in symbol_parts(document.modelspace().query('INSERT LWPOLYLINE[layer=="A-FIXT"]')):
        tags = _tags(entity)
        if entity.dxftype() == "LWPOLYLINE" and entity.closed and tags.get("room_id") in kitchens and "presentation_fixture_type" not in tags:
            polygon = Polygon(list(entity.get_points("xy")))
            assert polygon.is_valid and polygon.area > 0
            counters.append((entity, tags["room_id"], polygon))
    assert len(counters) > 0, "Actual kitchen counter entities were not rendered"
    collisions = []
    doors_checked = 0
    for arc in symbol_parts(document.modelspace().query('INSERT ARC[layer=="A-DOOR"]')):
        if arc.dxftype() != "ARC":
            continue
        door_id = _tags(arc)["opening_id"]
        opening = openings[door_id]
        owners = {str(opening["room_id"]), str(opening.get("connects_to_room_id"))}
        if not owners.intersection(kitchens):
            continue
        doors_checked += 1
        assert opening["opening_type"] == "door" and opening["swing_direction"] in {"inward", "outward"}
        points = list(make_path(arc).flattening(distance=0.01))
        assert len(points) > 2 and float(arc.dxf.radius) > 0
        sweep = Polygon([(arc.dxf.center.x, arc.dxf.center.y), *((point.x, point.y) for point in points)])
        assert sweep.is_valid and sweep.area > 0
        for counter, room_id, polygon in counters:
            if room_id not in owners:
                continue
            overlap = polygon.intersection(sweep).area
            if overlap > 1.0:  # mm2 numerical noise only; not an installation clearance waiver.
                collisions.append({"room_id": room_id, "opening_id": door_id,
                                   "counter_handle": counter.dxf.handle, "arc_handle": arc.dxf.handle,
                                   "counter_bounds_mm": list(polygon.bounds),
                                   "door_radius_mm": float(arc.dxf.radius), "overlap_area_mm2": overlap})
    assert doors_checked > 0, "Actual source-backed kitchen door swing was not rendered"
    return collisions


def verify_dimension_source_endpoints(document: Any, floor: DXFFloorInput,
                                      proof: list[dict[str, Any]]) -> list[dict[str, Any]]:
    expected = {}
    all_points = []
    for index, room in enumerate(floor.rooms, start=1):
        points = room["boundary_vertices"]
        all_points.extend(points)
        x0, x1 = min(p[0] for p in points), max(p[0] for p in points)
        y0, y1 = min(p[1] for p in points), max(p[1] for p in points)
        expected[f"room-{index}-width"] = ((x0, y1), (x1, y1))
        expected[f"room-{index}-length"] = ((x0, y0), (x0, y1))
    x0, x1 = min(p[0] for p in all_points), max(p[0] for p in all_points)
    y0, y1 = min(p[1] for p in all_points), max(p[1] for p in all_points)
    expected[f"floor-{floor.floor_number}-overall-width"] = ((x0, y1), (x1, y1))
    expected[f"floor-{floor.floor_number}-overall-length"] = ((x0, y0), (x0, y1))
    dimensions = list(document.modelspace().query("DIMENSION"))
    assert len(dimensions) == len(expected), "R16-DIMENSION_COUNT: actual dimensions missing or duplicated"
    assert int(document.header["$INSUNITS"]) == 4
    rows = []
    seen = set()
    for dimension in dimensions:
        dim_id = _tags(dimension)["dim_id"]
        assert dim_id in expected and dim_id not in seen
        seen.add(dim_id)
        first, second = expected[dim_id]
        actual = tuple(dimension.dxf.defpoint2)[:2], tuple(dimension.dxf.defpoint3)[:2]
        assert all(math.dist(a, b) < 1e-6 for a, b in zip(actual, (first, second), strict=True)), (
            "R16-DIMENSION_ENDPOINT", dim_id, actual, (first, second))
        length = math.dist(first, second)
        override = dimension.dxf.get("text", "<>")
        assert override in ("", "<>") or (re.fullmatch(r"\d+(?:\.\d+)?", override)
            and abs(float(override) - length) < 0.01), ("R16-DIMENSION_OVERRIDE", dim_id, override, length)
        assert abs(float(dimension.get_measurement()) - length) < 1e-6, dim_id
        block = document.blocks.get(dimension.dxf.geometry)
        text = [entity.plain_text() for entity in block if entity.dxftype() == "MTEXT"]
        assert len(text) == 1 and re.fullmatch(r"\d+(?:\.\d+)?", text[0]), (dim_id, text)
        assert abs(float(text[0]) - length) < 0.01, ("R16-DIMENSION_DISPLAY", dim_id, text, length)
        style = document.dimstyles.get(dimension.dxf.dimstyle)
        assert style.dxf.dimscale == 50 and style.dxf.dimlfac == 1
        rows.append({"dim_id": dim_id, "endpoints_mm": actual, "measurement_mm": length, "display_text": text[0]})
    assert seen == set(expected)
    for row in proof:
        endpoints = expected[row["dim_id"]]
        assert row["source"] == "persisted_geometry" and row["source_path"]
        assert abs(float(row["expected_mm"]) - math.dist(*endpoints)) < 1e-6
    assert len(proof) == 2
    return rows
