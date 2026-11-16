"""Independent source roof sections/elevations and visible coordination gaps."""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path

import ezdxf
from shapely.geometry import LineString, MultiPoint, Polygon
from shapely.ops import unary_union

from app.services.calculators.floor_plate_source import read_floor_plate_region_mm
from app.services.generators.dxf_generator import CompositeAssembler
from app.services.generators.dxf_section_elevation_views import draw_elevation_views, draw_section_views
from tests.helpers.report_rcp_cad import data, markers


COORDINATION_GAPS = {"ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT", "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT",
                     "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT"}
EYES = {"NORTH": (0, 1), "SOUTH": (0, -1), "EAST": (1, 0), "WEST": (-1, 0)}


def render_actual_roof_views(composition, directory: Path):
    original = deepcopy(composition)
    assembler = CompositeAssembler()
    elevations = draw_elevation_views(assembler.msp, composition.floors, composition.roof,
        offset_x=0, offset_y=0, audit_tag="LOCAL_ROOF_VIEW_NOT_FULL_PACKAGE", front_orientation="north",
        stair_shafts=composition.stair_sources)
    sections = draw_section_views(assembler.msp, composition.floors, composition.roof, composition.footings,
        composition.section_lines, offset_x=0, offset_y=-30000,
        audit_tag="LOCAL_ROOF_VIEW_NOT_FULL_PACKAGE", stair_shafts=composition.stair_shafts)
    assert len(elevations) == 4 and len(sections) == len(composition.section_lines) and composition == original
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "actual-roof-views.dxf"
    assembler.doc.saveas(path)
    return ezdxf.readfile(path)


def _normal(vertices):
    first = [vertices[1][i]-vertices[0][i] for i in range(3)]
    second = [vertices[2][i]-vertices[0][i] for i in range(3)]
    vector = (first[1]*second[2]-first[2]*second[1], first[2]*second[0]-first[0]*second[2],
              first[0]*second[1]-first[1]*second[0])
    assert math.sqrt(sum(value*value for value in vector)) > 1e-7
    return vector if vector[2] > 0 else tuple(-value for value in vector)


def _section_expected(solved, section):
    start = (section.start_x_mm, section.start_y_mm)
    end = (section.end_x_mm, section.end_y_mm)
    line = LineString([start, end])
    length = line.length
    unit = ((end[0]-start[0])/length, (end[1]-start[1])/length)
    edges = []
    for face in solved["faces"]:
        vertices = face["vertices_mm"]
        cut = Polygon([point[:2] for point in vertices]).intersection(line)
        parts = list(cut.geoms) if hasattr(cut, "geoms") else [cut]
        normal = _normal(vertices)
        assert normal[2] > 1e-7
        plane = sum(normal[i]*vertices[0][i] for i in range(3))
        for part in parts:
            if part.geom_type != "LineString" or part.length <= 1e-7:
                continue
            projected = []
            for x, y in (part.coords[0], part.coords[-1]):
                station = (x-start[0])*unit[0]+(y-start[1])*unit[1]
                z = (plane-normal[0]*x-normal[1]*y)/normal[2]
                projected.append((station, z))
            edges.append(LineString(projected))
    return edges


def _actual_lines(entities, datum):
    result, seen = [], set()
    for entity in entities:
        assert entity.dxftype() == "LWPOLYLINE" and len(entity) == 2
        points = [(x-datum[0], y-datum[1]) for x, y in entity.get_points("xy")]
        assert all(math.isfinite(value) for point in points for value in point)
        key = tuple(sorted(tuple(round(value, 6) for value in point) for point in points))
        assert key not in seen, "R16-ROOF_VIEW_DUPLICATE_SEGMENT"
        seen.add(key)
        result.append(LineString(points))
    return result


def _same_ink(actual, expected, context):
    assert actual and expected, ("R16-ROOF_VIEW_MISSING_PROFILE", context)
    first, second = unary_union(actual), unary_union(expected)
    assert first.hausdorff_distance(second) < 1e-5 and abs(first.length-second.length) < 1e-4, (
        "R16-ROOF_VIEW_GEOMETRY", context, first.wkt, second.wkt)
    return {"actual_length_mm": first.length, "expected_length_mm": second.length,
            "bounds_source_station_z_mm": list(first.bounds)}


def verify_roof_view_geometry(document, composition):
    entities = list(document.modelspace())
    roof = composition.roof
    assert roof is not None and roof.planes
    planes = {str(row["id"]): row for row in roof.planes}
    assert len(planes) == len(roof.planes)
    roofs = [entity for entity in entities if markers(entity) & {"SECTION_ROOF_PROFILE", "ELEVATION_ROOF_PROFILE"}]
    assert roofs and all(data(entity).get("roof_plane_id") in planes for entity in roofs)
    for entity in roofs:
        plane = planes[data(entity)["roof_plane_id"]]
        assert data(entity).get("geometry_sha256") == plane["properties"]["solved_geometry"]["geometry_sha256"], "R16-ROOF_VIEW_SOURCE_HASH"
    # The view datum covers the supplied floor exterior, not just wall centrelines.
    source_points = []
    for floor in composition.floors:
        source_points.extend(floor.footprint)
        profile = floor.floor_plate_source
        if profile is not None:
            read_floor_plate_region_mm(profile, floor_id=str(floor.floor_id), floor_number=floor.floor_number)
            source_points.extend((point[0] * 1000., point[1] * 1000.)
                                 for region in profile["regions"] for point in region["exterior_m"])
        source_points.extend((wall[f"{end}_x_mm"], wall[f"{end}_y_mm"])
                             for wall in floor.wall_segments for end in ("start", "end"))
    assert source_points and all(math.isfinite(value) for point in source_points for value in point), (
        "R16-ROOF_VIEW_INVALID_SOURCE_DATUM")
    minima = tuple(min(point[i] for point in source_points) for i in range(2))
    maxima = tuple(max(point[i] for point in source_points) for i in range(2))
    rows = []
    for direction, eye in EYES.items():
        grounds = [row for row in entities if "ELEVATION_GROUND" in markers(row) and data(row)["direction"] == direction]
        assert len(grounds) == 1
        ground = grounds[0].dxf.start
        axis = 0 if direction in {"NORTH", "SOUTH"} else 1
        reverse = direction in {"NORTH", "WEST"}
        assert grounds[0].dxftype() == "LINE"
        ground_end = grounds[0].dxf.end
        assert abs(ground_end.y - ground.y) < 1e-5 and abs(
            ground_end.x - ground.x - (maxima[axis] - minima[axis])) < 1e-5, (
                "R16-ROOF_VIEW_GROUND_DATUM", direction)
        def project(point):
            return maxima[axis]-point[axis] if reverse else point[axis]-minima[axis]
        for identity, plane in planes.items():
            solved = plane["properties"]["solved_geometry"]
            points = [(project(vertex), vertex[2]) for face in solved["faces"] for vertex in face["vertices_mm"]]
            hull = MultiPoint(points).convex_hull
            expected = [hull.boundary if hull.geom_type == "Polygon" else hull]
            for face in solved["faces"]:
                normal = _normal(face["vertices_mm"])
                if normal[0]*eye[0]+normal[1]*eye[1] > 1e-7:
                    polygon = Polygon([(project(vertex), vertex[2]) for vertex in face["vertices_mm"]])
                    if polygon.area > 1e-6:
                        expected.append(polygon.boundary)
            selected = [row for row in roofs if "ELEVATION_ROOF_PROFILE" in markers(row)
                        and data(row).get("sheet_layout") == f"ELEV-{direction}" and data(row)["roof_plane_id"] == identity]
            actual = _actual_lines(selected, (ground.x, ground.y))
            measured = _same_ink(actual, expected, f"ELEV-{direction}/{identity}")
            trim = plane["properties"].get("edge_trim")
            fascia_count = 0
            if trim:
                faces = [face for face in trim["faces"] if sum(face["outward_normal_xy"][i]*eye[i] for i in range(2)) > 1e-9]
                actual_trim = [row for row in entities if "ELEVATION_FASCIA" in markers(row)
                               and data(row).get("sheet_layout") == f"ELEV-{direction}" and data(row).get("roof_plane_id") == identity]
                assert sorted(data(row)["edge_id"] for row in actual_trim) == sorted(face["id"] for face in faces)
                for entity in actual_trim:
                    face = next(face for face in faces if face["id"] == data(entity)["edge_id"])
                    expected_polygon = Polygon([(project(vertex), vertex[2]) for vertex in face["vertices_mm"]])
                    actual_polygon = Polygon([(x-ground.x, y-ground.y) for x, y in entity.get_points("xy")])
                    assert entity.closed and actual_polygon.hausdorff_distance(expected_polygon) < 1e-5, "R16-ROOF_FASCIA_GEOMETRY"
                    assert data(entity)["trim_checksum"] == trim["checksum"]
                fascia_count = len(actual_trim)
            rows.append({"view": f"ELEV-{direction}", "roof_id": identity, "fascia_count": fascia_count, **measured})
    for section in composition.section_lines:
        layout = f"SECTION-{section.section_id}"
        grounds = [row for row in entities if "SECTION_GROUND" in markers(row) and data(row).get("sheet_layout") == layout]
        assert len(grounds) == 1
        ground = grounds[0].dxf.start
        for identity, plane in planes.items():
            expected = _section_expected(plane["properties"]["solved_geometry"], section)
            actual_entities = [row for row in roofs if "SECTION_ROOF_PROFILE" in markers(row)
                               and data(row).get("sheet_layout") == layout and data(row)["roof_plane_id"] == identity]
            actual = _actual_lines(actual_entities, (ground.x, ground.y))
            if not expected:
                assert actual == [], "R16-ROOF_SECTION_FALSE_CUT"
                continue
            measured = _same_ink(actual, expected, f"{layout}/{identity}")
            rows.append({"view": layout, "roof_id": identity, **measured})
    return {"views": rows, "facade_source_bounds_mm": [*minima, *maxima],
            "scope": "EDITABLE_ROOF_SOURCE_XYZ_AND_FASCIA_NOT_BEARING_SLAB_OR_NATIVE_APPROVAL"}


def _visible_note(document, entity):
    layer = document.layers.get(entity.dxf.layer)
    color = entity.dxf.get("true_color", layer.dxf.get("true_color", -1))
    visible = not layer.is_off() and not layer.is_frozen() and bool(layer.dxf.get("plot", 1))
    alpha = entity.dxf.get("transparency", 0)
    transparent = bool(alpha & 0x02000000 and alpha & 0xFF >= 250) or (not alpha & 0x02000000 and layer.transparency >= .98)
    return (visible and color != 0xFFFFFF and not entity.dxf.get("invisible", 0)
            and not transparent and entity.dxf.get("color", 256) != 255 and layer.dxf.color != 255)


def roof_gap_readback(document, composition):
    entities = list(document.modelspace())
    layouts = [*(f"ELEV-{direction}" for direction in EYES), *(f"SECTION-{row.section_id}" for row in composition.section_lines)]
    sections = {f"SECTION-{row.section_id}": row for row in composition.section_lines}
    rows = []
    for plane in composition.roof.planes:
        gaps = sorted(COORDINATION_GAPS.intersection(plane["properties"].get("gaps", [])))
        assert gaps, "R16-ROOF_EXPECTED_SOURCE_COORDINATION_GAPS"
        for layout in layouts:
            if layout in sections and not _section_expected(plane['properties']['solved_geometry'], sections[layout]):
                continue
            for code in gaps:
                notes = [row for row in entities if row.dxftype() in {"TEXT", "MTEXT"}
                         and data(row).get("roof_plane_id") == str(plane["id"]) and data(row).get("sheet_layout") == layout
                         and (data(row).get("gap_code") == code or code in (row.dxf.text if row.dxftype() == "TEXT" else row.plain_text()))]
                visible = [row for row in notes if _visible_note(document, row)
                           and (row.dxf.height if row.dxftype() == "TEXT" else row.dxf.char_height) >= 125
                           and set(code.casefold().split("_")).issubset(set(
                               (row.dxf.text if row.dxftype() == "TEXT" else row.plain_text()).casefold().replace("_", " ").split()))]
                rows.append({"roof_id": str(plane["id"]), "view": layout, "gap_code": code,
                             "visible": bool(visible), "handles": [row.dxf.handle for row in visible],
                             "scope": "SOURCE_COMPONENT_NOTE_AT_NOMINAL_1_50_NOT_FINAL_VIEWPORT_OR_BEARING_PROOF"})
    return rows
