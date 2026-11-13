"""Actual site/facade compass consistency, not final package WCS/native proof."""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
from typing import Any

import ezdxf
from shapely.geometry import LineString, Point, Polygon

from app.services.generators.base import DXFCompositionInput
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
        front_orientation=orientation, stair_shafts=composition.stair_sources)
    assert site is not None and len(elevations) == 4 and composition == before
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"actual-site-facades-{orientation}.dxf"
    assembler.doc.saveas(path)
    return ezdxf.readfile(path)


def _close(actual: Any, expected: Any, reason: str) -> None:
    assert len(actual) == len(expected) and all(math.isclose(float(a), float(b), abs_tol=1e-7)
                                               for a, b in zip(actual, expected, strict=True)), (reason, actual, expected)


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
    arrows = [row for row in space if "SITE_NORTH" in markers(row) and row.dxftype() == "LINE"]
    assert len(arrows) == 1
    arrow = arrows[0]
    dx, dy = arrow.dxf.end.x - arrow.dxf.start.x, arrow.dxf.end.y - arrow.dxf.start.y
    length = math.hypot(dx, dy)
    assert length > 0
    north = (dx / length, dy / length)
    # In the canonical source frame local+Y is the building front.
    front = COMPASS[orientation]
    _close(north, (-front[0], front[1]), "R16-ORIENTATION_NORTH_VECTOR")
    titles = [row for row in space if "ELEVATION_TITLE" in markers(row) and row.dxftype() == "TEXT"]
    assert len(titles) == 4 and {data(row)["direction"] for row in titles} == {"NORTH", "SOUTH", "EAST", "WEST"}
    bearings = ("north", "east", "south", "west")
    roles = {"NORTH": ("FRONT", 0), "EAST": ("LEFT", 1), "SOUTH": ("REAR", 2), "WEST": ("RIGHT", 3)}
    for title in titles:
        role, offset = roles[data(title)["direction"]]
        expected = f"{role} ELEVATION - {bearings[(bearings.index(orientation) + offset) % 4].upper()}"
        assert title.dxf.text == expected, ("R16-ORIENTATION_FACADE_TITLE", title.dxf.text, expected)
    walls = {str(wall["id"]): (floor, wall) for floor in composition.floors for wall in floor.wall_segments}
    points = [(float(wall[key + "_x_mm"]), float(wall[key + "_y_mm"]))
              for _floor, wall in walls.values() for key in ("start", "end")]
    minima = (min(point[0] for point in points), min(point[1] for point in points))
    maxima = (max(point[0] for point in points), max(point[1] for point in points))
    ground_lines = {data(row)["direction"]: row for row in space if "ELEVATION_GROUND" in markers(row)}
    assert set(ground_lines) == set(roles)
    for direction, line in ground_lines.items():
        axis = 0 if direction in {"NORTH", "SOUTH"} else 1
        _close((line.dxf.end.x - line.dxf.start.x, line.dxf.start.y, line.dxf.end.y),
               (maxima[axis] - minima[axis], 0, 0), "R16-ORIENTATION_FACADE_BASELINE")
    projected = []
    for entity in space:
        if "ELEVATION_WALL" not in markers(entity):
            continue
        info = data(entity)
        floor, wall = walls[info["wall_id"]]
        assert str(floor.floor_id) == info["floor_id"] and entity.dxftype() == "LWPOLYLINE"
        direction = info["direction"]
        axis = 0 if direction in {"NORTH", "SOUTH"} else 1
        reverse = direction in {"NORTH", "WEST"}
        values = [float(wall[f"{key}_{'x' if axis == 0 else 'y'}_mm"]) for key in ("start", "end")]
        origin = ground_lines[direction].dxf.start.x
        left, right = sorted(origin + (maxima[axis] - value if reverse else value - minima[axis]) for value in values)
        coords = list(entity.get_points("xy"))
        observed = (min(p[0] for p in coords), min(p[1] for p in coords), max(p[0] for p in coords), max(p[1] for p in coords))
        expected = (left, floor.level_z_mm, right, floor.level_z_mm + float(wall["height_mm"]))
        _close(observed, expected, "R16-ORIENTATION_FACADE_WALL_PROJECTION")
        projected.append({"wall_id": info["wall_id"], "direction": direction,
                          "handle": entity.dxf.handle, "observed_bounds_model_mm": observed})
    assert {row["direction"] for row in projected} == set(roles)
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
