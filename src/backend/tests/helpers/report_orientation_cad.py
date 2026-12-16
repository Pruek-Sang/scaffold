"""Actual site/facade compass consistency, not final package WCS/native proof."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
import math
from pathlib import Path
from typing import Any

import ezdxf
from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.floor_plate_source import read_floor_plate_region_mm
from app.services.generators.base import DXFCompositionInput, DXFSiteBoundaryInput
from app.services.generators.cad_truth_gate import (
    _read_wall_head_source,
    _reader_elevation_regions,
    _reader_region_rings,
)
from app.services.generators.dxf_architectural_views import draw_site_plan_view
from app.services.generators.dxf_generator import CompositeAssembler
from app.services.generators.dxf_section_elevation_views import draw_elevation_views
from tests.helpers.report_rcp_cad import data, markers


COMPASS = {"north": (0., 1.), "east": (1., 0.), "south": (0., -1.), "west": (-1., 0.)}


def render_actual_orientation(composition: DXFCompositionInput, orientation: str, directory: Path):
    before = deepcopy(composition)
    assembler = CompositeAssembler()
    ground = min(composition.floors, key=lambda row: row.floor_number)
    site = draw_site_plan_view(assembler.msp, composition.site_boundary, ground,
        offset_x=0, offset_y=0, audit_tag="LOCAL_ORIENTATION_COMPONENT_NOT_FULL_EXPORT", orientation=orientation)
    elevations = draw_elevation_views(assembler.msp, composition.floors, composition.roof,
        offset_x=30000, offset_y=0, audit_tag="LOCAL_ORIENTATION_COMPONENT_NOT_FULL_EXPORT",
        front_orientation=orientation, site_boundary=composition.site_boundary, stair_shafts=composition.stair_sources)
    assert site is not None and len(elevations) == 4 and composition == before
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"actual-site-facades-{orientation}.dxf"
    assembler.doc.saveas(path)
    return ezdxf.readfile(path)


def _close(actual: Any, expected: Any, reason: str) -> None:
    assert len(actual) == len(expected) and all(math.isclose(float(a), float(b), abs_tol=1e-7)
                                               for a, b in zip(actual, expected, strict=True)), (reason, actual, expected)


def expected_site_orientation(site: DXFSiteBoundaryInput, orientation: str) -> tuple[tuple[float, float], dict[str, str]]:
    front = COMPASS[orientation]
    polygon = Polygon(site.vertices)
    access_edges = []
    for access in site.access_points:
        point = Point(access["x_mm"], access["y_mm"])
        for index, first in enumerate(site.vertices):
            second = site.vertices[(index + 1) % len(site.vertices)]
            if LineString([first, second]).distance(point) <= .01:
                dx, dy = second[0] - first[0], second[1] - first[1]
                length = math.hypot(dx, dy)
                normal = (-dy / length, dx / length)
                middle = ((first[0] + second[0]) / 2, (first[1] + second[1]) / 2)
                if polygon.contains(Point(middle[0] + normal[0], middle[1] + normal[1])):
                    normal = (-normal[0], -normal[1])
                access_edges.append(normal)
    assert access_edges and all(math.dist(row, access_edges[0]) < 1e-8 for row in access_edges)
    source_front = access_edges[0]
    delta = math.atan2(front[1], front[0]) - math.atan2(source_front[1], source_front[0])
    bearings = ("north", "east", "south", "west")
    directions = ("NORTH", "EAST", "SOUTH", "WEST")
    normals = ((0., 1.), (1., 0.), (0., -1.), (-1., 0.))
    primary = next(index for index, normal in enumerate(normals) if math.dist(normal, source_front) < 1e-8)
    roles = {direction: (("FRONT", "LEFT", "REAR", "RIGHT")[(index - primary) % 4], (index - primary) % 4)
             for index, direction in enumerate(directions)}
    return (math.sin(delta), math.cos(delta)), {
        direction: f"{role} ELEVATION - {bearings[(bearings.index(orientation) + offset) % 4].upper()}"
        for direction, (role, offset) in roles.items()
    }


def verify_orientation_controls(document: Any, composition: DXFCompositionInput, orientation: str) -> dict[str, Any]:
    space = list(document.modelspace())
    site = composition.site_boundary
    assert site is not None
    boundary = [row for row in space if "SITE_BOUNDARY" in markers(row) and row.dxftype() == "LWPOLYLINE"]
    assert len(boundary) == 1
    actual_points = list(boundary[0].get_points("xy"))
    assert len(actual_points) == len(site.vertices)
    for actual, expected in zip(actual_points, site.vertices, strict=True):
        _close(actual, expected, "R16-ORIENTATION_SITE_BOUNDARY")
    site_width = max(point[0] for point in site.vertices) - min(point[0] for point in site.vertices)
    site_depth = max(point[1] for point in site.vertices) - min(point[1] for point in site.vertices)
    dimension_text = [row.dxf.text for row in space if "SITE_DIMENSION" in markers(row) and row.dxftype() == "TEXT"]
    assert sorted(dimension_text) == sorted([f"{site_width / 1000:.2f} m", f"{site_depth / 1000:.2f} m"]), (
        "R16-ORIENTATION_SITE_DIMENSION", dimension_text, site_width, site_depth)
    arrow, = [row for row in space if "SITE_NORTH" in markers(row) and row.dxftype() == "LINE"]
    dx, dy = arrow.dxf.end.x - arrow.dxf.start.x, arrow.dxf.end.y - arrow.dxf.start.y
    length = math.hypot(dx, dy)
    assert length > 0
    north = (dx / length, dy / length)
    expected_north, expected_titles = expected_site_orientation(site, orientation)
    _close(north, expected_north, "R16-ORIENTATION_NORTH_VECTOR")
    titles = [row for row in space if "ELEVATION_TITLE" in markers(row) and row.dxftype() == "TEXT"]
    assert len(titles) == 4 and {data(row)["direction"] for row in titles} == set(expected_titles)
    for title in titles:
        expected = expected_titles[data(title)["direction"]]
        assert title.dxf.text == expected, ("R16-ORIENTATION_FACADE_TITLE", title.dxf.text, expected)
    walls = {str(wall["id"]): (floor, wall) for floor in composition.floors for wall in floor.wall_segments}
    points = [(float(wall[key + "_x_mm"]), float(wall[key + "_y_mm"]))
              for _floor, wall in walls.values() for key in ("start", "end")]
    # Datum follows real floor exteriors, not the narrower wall centreline box.
    for floor in composition.floors:
        points.extend(floor.footprint)
        profile = floor.floor_plate_source
        if profile is not None:
            read_floor_plate_region_mm(profile, floor_id=str(floor.floor_id), floor_number=floor.floor_number)
            points.extend((float(point[0]) * 1000., float(point[1]) * 1000.)
                          for region in profile["regions"] for point in region["exterior_m"])
    assert points and all(math.isfinite(value) for point in points for value in point), (
        "R16-ORIENTATION_INVALID_SOURCE_DATUM")
    minima = (min(point[0] for point in points), min(point[1] for point in points))
    maxima = (max(point[0] for point in points), max(point[1] for point in points))
    grounds = [row for row in space if "ELEVATION_GROUND" in markers(row)]
    ground_lines = {data(row)["direction"]: row for row in grounds}
    assert len(grounds) == len(ground_lines) == len(expected_titles) and set(ground_lines) == set(expected_titles)
    for direction, line in ground_lines.items():
        axis = 0 if direction in {"NORTH", "SOUTH"} else 1
        _close((line.dxf.end.x - line.dxf.start.x, line.dxf.start.y, line.dxf.end.y),
               (maxima[axis] - minima[axis], 0, 0), "R16-ORIENTATION_FACADE_BASELINE")
    # Independent depth-ray cell arrangement is separate from the rendering
    # subtraction/projection implementation; retain every visible contour.
    floor_rows = [asdict(floor) for floor in composition.floors]
    # A projecting slab contact can occlude a wall on a different storey.
    by_floor = {str(floor["floor_id"]): floor for floor in floor_rows}
    heads = {
        str(wall["id"]): _read_wall_head_source(floor, wall, by_floor, 1.0)
        for floor in floor_rows for wall in floor["wall_segments"]
        if wall.get("is_exterior") and wall.get("wall_head_assembly") is not None
    }
    remaining = {}
    for direction in expected_titles:
        axis = 0 if direction in {"NORTH", "SOUTH"} else 1
        regions = _reader_elevation_regions(floor_rows, axis=axis, reverse=direction in {"NORTH", "WEST"},
            view_min=minima[axis], view_max=maxima[axis], nearest_max=direction in {"NORTH", "EAST"},
            wall_heads=heads)
        regions = {key: value for key, value in regions.items() if not key.startswith("head:")}
        remaining[direction] = {identity: _reader_region_rings(region) for identity, region in regions.items()}
        actual_ids = {data(row).get("wall_id") for row in space if "ELEVATION_WALL" in markers(row)
                      and data(row).get("direction") == direction}
        assert actual_ids == set(regions), ("R16-ORIENTATION_FACADE_WALL_INVENTORY", direction,
                                            sorted(set(regions) - actual_ids), sorted(actual_ids - set(regions)))
    projected = []
    for entity in space:
        if "ELEVATION_WALL" not in markers(entity):
            continue
        info = data(entity)
        floor, _wall = walls[info["wall_id"]]
        assert str(floor.floor_id) == info["floor_id"], ("R16-ORIENTATION_FACADE_WALL_SOURCE", info)
        direction = info["direction"]
        assert info.get("sheet_layout") == f"ELEV-{direction}", ("R16-ORIENTATION_FACADE_WALL_SOURCE", info)
        assert entity.dxftype() == "LWPOLYLINE" and entity.closed, (
            "R16-ORIENTATION_FACADE_WALL_PROJECTION", info)
        origin = ground_lines[direction].dxf.start.x
        coords = list(entity.get_points("xy"))
        assert len(coords) >= 3 and Polygon(coords).is_valid and all(
            abs(point[2]) <= 1e-9 for point in entity.get_points("xyb")), (
                "R16-ORIENTATION_FACADE_WALL_PROJECTION", info)
        observed_line = LineString([(x - origin, y) for x, y in [*coords, coords[0]]])
        rings = remaining[direction][info["wall_id"]]
        matched = next((index for index, (points, hole) in enumerate(rings)
                        if info.get("visibility_ring", "outer") == ("hole" if hole else "outer")
                        and observed_line.hausdorff_distance(LineString([*points, points[0]])) <= 1e-7
                        and abs(observed_line.length - LineString([*points, points[0]]).length) <= 1e-7), None)
        assert matched is not None, ("R16-ORIENTATION_FACADE_WALL_PROJECTION", info, coords)
        rings.pop(matched)
        observed = (min(p[0] for p in coords), min(p[1] for p in coords), max(p[0] for p in coords), max(p[1] for p in coords))
        projected.append({"wall_id": info["wall_id"], "direction": direction,
                          "handle": entity.dxf.handle, "observed_bounds_model_mm": observed})
    assert all(not rings for rows in remaining.values() for rings in rows.values()), (
        "R16-ORIENTATION_FACADE_WALL_INVENTORY", remaining)
    assert {row["direction"] for row in projected} == set(expected_titles)
    return {"orientation": orientation, "north_vector_local": north,
            "titles": {data(row)["direction"]: row.dxf.text for row in titles},
            "projected_walls": projected, "site_points_mm": actual_points,
            "site_dimension_text": dimension_text}


def frontage_compass_readback(document: Any, composition: DXFCompositionInput, orientation: str) -> dict[str, Any]:
    controls = verify_orientation_controls(document, composition, orientation)
    space = list(document.modelspace())
    site = composition.site_boundary
    assert site is not None
    polygon = Polygon(site.vertices)
    assert polygon.is_valid and polygon.area > 0
    expected_edges = [(int(row["start_vertex_index"]), int(row["end_vertex_index"])) for row in site.road_frontages]
    if not expected_edges:
        expected_edges = list(site.road_frontage_edges)
    roads = [row for row in space if "ROAD_FRONTAGE" in markers(row) and row.dxftype() == "LINE"]
    actual_edges = [tuple(map(int, data(row)["edge"].split("-"))) for row in roads]
    assert sorted(actual_edges) == sorted(expected_edges), "R16-ORIENTATION_ROAD_INVENTORY"
    for road, pair in zip(roads, actual_edges, strict=True):
        _close(tuple(road.dxf.start)[:2], site.vertices[pair[0]], "R16-ORIENTATION_ROAD_GEOMETRY")
        _close(tuple(road.dxf.end)[:2], site.vertices[pair[1]], "R16-ORIENTATION_ROAD_GEOMETRY")
    access = [row for row in space if "SITE_ACCESS" in markers(row) and row.dxftype() == "CIRCLE"]
    source_access = {str(row["feature_id"]): row for row in site.access_points}
    assert len(source_access) == len(access) > 0
    assert {data(row)["feature_id"] for row in access} == set(source_access)
    north = controls["north_vector_local"]
    east = (north[1], -north[0])
    rows = []
    for marker in access:
        source = source_access[data(marker)["feature_id"]]
        point = tuple(marker.dxf.center)[:2]
        _close(point, (source["x_mm"], source["y_mm"]), "R16-ORIENTATION_ACCESS_GEOMETRY")
        matches = [road for road in roads if LineString([tuple(road.dxf.start)[:2], tuple(road.dxf.end)[:2]])
                   .distance(Point(point)) <= .01]
        assert len(matches) == 1, ("R16-ORIENTATION_ACCESS_FRONTAGE_AMBIGUOUS", point, len(matches))
        road = matches[0]
        first, second = tuple(road.dxf.start)[:2], tuple(road.dxf.end)[:2]
        edge_x, edge_y = second[0] - first[0], second[1] - first[1]
        length = math.hypot(edge_x, edge_y)
        assert length > 0
        normal = (-edge_y / length, edge_x / length)
        middle = ((first[0] + second[0]) / 2, (first[1] + second[1]) / 2)
        if polygon.contains(Point(middle[0] + .1 * normal[0], middle[1] + .1 * normal[1])):
            normal = (-normal[0], -normal[1])
        assert not polygon.contains(Point(middle[0] + .1 * normal[0], middle[1] + .1 * normal[1]))
        assert polygon.contains(Point(middle[0] - .1 * normal[0], middle[1] - .1 * normal[1]))
        world = (sum(a * b for a, b in zip(normal, east, strict=True)),
                 sum(a * b for a, b in zip(normal, north, strict=True)))
        dot = sum(a * b for a, b in zip(world, COMPASS[orientation], strict=True))
        rows.append({"access_id": data(marker)["feature_id"], "access_handle": marker.dxf.handle,
                     "access_point_model_mm": point, "road_handle": road.dxf.handle,
                     "road_edge": data(road)["edge"], "outward_vector_local": normal,
                     "outward_compass_east_north": world,
                     "declared_front_east_north": COMPASS[orientation],
                     "front_angular_error_deg": math.degrees(math.acos(max(-1., min(1., dot)))),
                     "frontage_matches_front": bool(dot >= 1 - 1e-8)})
    return {"controls": controls, "frontages": rows,
            "scope": "ACTUAL_LOCAL_CONTRIBUTOR_COMPASS_NOT_FINAL_PACKAGE_WCS_OR_NATIVE"}
