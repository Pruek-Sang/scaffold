"""Necessary actual landing/surface contact, not complete physical walkability."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import ezdxf
from shapely import intersection
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from app.services.generators.base import DXFCompositionInput, DXFFloorInput
from app.services.generators.stair_plan_proof import check_stair_plan_ink
from app.services.generators.stair_presentation import draw_stair_plan
from tests.helpers.report_architectural_cad import render_architectural_probe


def _line_parts(geometry: Any) -> list[LineString]:
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry]
    return [line for child in getattr(geometry, "geoms", []) for line in _line_parts(child)]


def measure_landing_contact(landing: Polygon, rooms: dict[str, Polygon], required_width_mm: float) -> dict[str, Any]:
    """Measure sourced polygon contact along one edge, never sum separate touches."""
    assert landing.is_valid and landing.area > 0 and required_width_mm > 0
    assert rooms and all(shape.is_valid and shape.area > 0 for shape in rooms.values())
    surfaces = unary_union(list(rooms.values()))
    edges = list(landing.exterior.coords)
    # The model stores millimetres at 0.1 mm. Discard only binary conversion noise.
    contacts = [part for start, end in zip(edges, edges[1:])
                for part in _line_parts(intersection(LineString([start, end]), surfaces, grid_size=0.0001))]
    maximum = max((part.length for part in contacts), default=0.0)
    ordered = sorted((float(landing.distance(shape)), identity) for identity, shape in rooms.items())
    return {"nearest_public_room_id": ordered[0][1], "nearest_public_surface_gap_mm": ordered[0][0],
            "maximum_single_edge_contact_mm": float(maximum),
            "required_width_from_stair_profile_mm": float(required_width_mm),
            "candidate_room_ids": sorted(rooms),
            "has_necessary_surface_contact": bool(ordered[0][0] <= .01 and maximum + .01 >= required_width_mm)}


def stair_approach_readback(floor: DXFFloorInput, shafts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    before = deepcopy((floor, shafts))
    candidates = {}
    names = {}
    for room in floor.rooms:
        assert str(room["floor_id"]) == str(floor.floor_id)
        assert room["room_type"] == room["type"]
        if room["room_type"] in {"bedroom", "bathroom"}:
            continue
        identity = str(room["id"])
        assert identity not in candidates
        candidates[identity] = Polygon(room["boundary_vertices"])
        names[identity] = room["name"]
    assert candidates, "R16-STAIR_APPROACH_SOURCE: no sourced nonprivate floor polygons"
    result = []
    for shaft in shafts:
        if floor.floor_number not in (shaft["bottom_floor_number"], shaft["top_floor_number"]):
            continue
        source = shaft["properties"]["stair_geometry"]
        assert source["schema"] == "scaffold.stair_surface_source/1" and source["units"] == "mm"
        landing_rows = [row for row in source["landings"] if row["role"] == "floor_access"
                        and abs(float(row["level_mm"]) - floor.level_z_mm) <= .01]
        assert len(landing_rows) == 1, ("R16-STAIR_APPROACH_SOURCE_LEVEL", floor.floor_number, shaft["id"])
        for landing_row in landing_rows:
            vertices = landing_row["vertices_mm"]
            assert all(abs(float(point[2]) - floor.level_z_mm) <= .01 for point in vertices)
            measured = measure_landing_contact(Polygon([point[:2] for point in vertices]), candidates,
                                               float(source["profile"]["clear_width_mm"]))
            result.append({"floor_number": floor.floor_number, "floor_id": str(floor.floor_id),
                           "shaft_id": str(shaft["id"]), "landing_id": landing_row["id"],
                           "landing_vertices_mm": vertices, "level_z_mm": floor.level_z_mm,
                           "nearest_public_room_name": names[measured["nearest_public_room_id"]],
                           **measured, "scope": "NECESSARY_SOURCED_SURFACE_CONTACT_NOT_DOOR_OR_ROUTE_APPROVAL"})
    assert result and (floor, shafts) == before
    return result


def render_actual_stair_approach(composition: DXFCompositionInput, floor_number: int, directory: Path):
    before = deepcopy(composition)
    floor = next(row for row in composition.floors if row.floor_number == floor_number)
    document, _dimensions = render_architectural_probe(floor, directory)
    floors = {row.floor_number: row for row in composition.floors}
    shafts = composition.stair_sources
    assert shafts
    for shaft in shafts:
        if floor_number not in (shaft["bottom_floor_number"], shaft["top_floor_number"]):
            continue
        entities = draw_stair_plan(
            document.modelspace(), shaft, floor_number=floor_number,
            bottom_level_mm=floors[shaft["bottom_floor_number"]].level_z_mm,
            top_level_mm=floors[shaft["top_floor_number"]].level_z_mm,
            drawing_scale=50, audit_tag="LOCAL_STAIR_APPROACH_COMPONENT_NOT_FULL_EXPORT")
        assert entities, "R16-STAIR_PLAN_SOURCE: actual stair renderer emitted no surfaces"
    path = directory / f"actual-stair-approach-floor-{floor_number}.dxf"
    document.saveas(path)
    reopened = ezdxf.readfile(path)
    ink = check_stair_plan_ink(reopened, shafts, floor_number=floor_number, scale=50)
    rows = stair_approach_readback(floor, shafts)
    assert composition == before, "Stair approach contributors mutated immutable source"
    return reopened, {"floor_number": floor_number, "stair_ink_errors": ink, "approaches": rows}
