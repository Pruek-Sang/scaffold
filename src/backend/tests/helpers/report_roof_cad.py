"""Independent actual roof contributor readback, not host/structural approval."""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
from typing import Any

import ezdxf
from ezdxf import bbox
from shapely.geometry import LineString, Polygon, box

from app.services.generators.base import DXFRoofInput
from app.services.generators.dxf_architectural_views import draw_roof_plan_view
from app.services.generators.dxf_generator import CompositeAssembler
from tests.helpers.report_rcp_cad import data, markers


def render_actual_roof(roof: DXFRoofInput, directory: Path) -> Any:
    before = deepcopy(roof)
    assembler = CompositeAssembler()
    result = draw_roof_plan_view(assembler.msp, roof, offset_x=0, offset_y=0,
                                 audit_tag="LOCAL_ROOF_COMPONENT_NOT_FULL_EXPORT")
    assert result is not None and roof == before
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "actual-roof.dxf"
    assembler.doc.saveas(path)
    return ezdxf.readfile(path)


def _surface_area(points: list[list[float]]) -> float:
    # Area vector of a planar closed polygon; independent of the roof solver.
    vector = [sum(point[(axis+1) % 3] * points[(index+1) % len(points)][(axis+2) % 3]
                  - point[(axis+2) % 3] * points[(index+1) % len(points)][(axis+1) % 3]
                  for index, point in enumerate(points)) for axis in range(3)]
    return math.sqrt(sum(value*value for value in vector)) / 2 / 1_000_000


def verify_roof_source(document: Any, roof: DXFRoofInput) -> dict[str, Any]:
    entities = list(document.modelspace())
    plane_ids = [str(plane["id"]) for plane in roof.planes]
    assert plane_ids and len(set(plane_ids)) == len(plane_ids)
    actual_planes = [row for row in entities if "ROOF_PLANE" in markers(row)]
    assert sorted(data(row)["roof_plane_id"] for row in actual_planes) == sorted(plane_ids), "R16-ROOF_PLANE_INVENTORY"
    records = []
    for plane in roof.planes:
        identity = str(plane["id"])
        solved = plane["properties"]["solved_geometry"]
        group = [row for row in entities if data(row).get("roof_plane_id") == identity]
        assert group and all(data(row)["geometry_sha256"] == solved["geometry_sha256"] for row in group)
        boundary = Polygon([point[:2] for point in plane["vertices"]])
        assert boundary.is_valid and boundary.area > 0
        shape = next(row for row in group if "ROOF_PLANE" in markers(row))
        actual_boundary = Polygon(list(shape.get_points("xy")))
        assert shape.closed and actual_boundary.hausdorff_distance(boundary) < 1e-6, "R16-ROOF_BOUNDARY"
        actual_faces = [row for row in group if "ROOF_FACE" in markers(row)]
        expected = {str(face["id"]): face for face in solved["faces"]}
        assert len(expected) == len(solved["faces"]) and sorted(data(row)["roof_face_id"] for row in actual_faces) == sorted(expected), "R16-ROOF_FACE_INVENTORY"
        face_rows = []
        for entity in actual_faces:
            face = expected[data(entity)["roof_face_id"]]
            projected = Polygon([point[:2] for point in face["vertices_mm"]])
            actual = Polygon(list(entity.get_points("xy")))
            assert projected.is_valid and actual.is_valid and entity.closed
            assert projected.hausdorff_distance(actual) < 1e-6 and abs(projected.area-actual.area) < 1e-4, "R16-ROOF_FACE_GEOMETRY"
            plan_m2 = projected.area / 1_000_000
            surface_m2 = _surface_area(face["vertices_mm"])
            assert abs(plan_m2 - face["plan_area_m2"]) < 1e-8, "R16-ROOF_PLAN_AREA"
            assert abs(surface_m2 - face["surface_area_m2"]) < 1e-8, "R16-ROOF_SURFACE_AREA"
            face_rows.append({"face_id": str(face["id"]), "handle": entity.dxf.handle,
                              "plan_area_m2": plan_m2, "surface_area_m2": surface_m2})
        assert abs(sum(row["plan_area_m2"] for row in face_rows) - solved["plan_area_m2"]) < 1e-8
        assert abs(sum(row["surface_area_m2"] for row in face_rows) - solved["surface_area_m2"]) < 1e-8
        edge_rows = []
        for key, marker in (("ridges", "ROOF_RIDGE"), ("hips", "ROOF_HIP"),
                            ("eaves", "ROOF_EAVE"), ("verges", "ROOF_VERGE")):
            actual_edges = [row for row in group if marker in markers(row)]
            assert len(actual_edges) == len(solved[key]), ("R16-ROOF_EDGE_INVENTORY", key)
            remaining = [LineString([start[:2], end[:2]]) for start, end in solved[key]]
            for entity in actual_edges:
                assert entity.dxftype() == "LINE"
                line = LineString([tuple(entity.dxf.start)[:2], tuple(entity.dxf.end)[:2]])
                matches = [index for index, source in enumerate(remaining) if line.hausdorff_distance(source) < 1e-6
                           and abs(line.length-source.length) < 1e-6]
                assert len(matches) == 1, ("R16-ROOF_EDGE_GEOMETRY", key, entity.dxf.handle)
                remaining.pop(matches[0])
                edge_rows.append({"kind": key, "handle": entity.dxf.handle, "length_mm": line.length})
            assert remaining == []
        min_x, min_y, max_x, max_y = boundary.bounds
        width, depth = max_x-min_x, max_y-min_y
        dimensions = [row for row in group if "ROOF_DIMENSION" in markers(row)]
        labels = [row for row in dimensions if row.dxftype() == "TEXT"]
        lines = [row for row in dimensions if row.dxftype() == "LINE"]
        assert len(labels) == 2 and sorted(row.dxf.text for row in labels) == sorted(
            [f"{width/1000:.2f} m", f"{depth/1000:.2f} m"]), "R16-ROOF_DIMENSION_VALUE"
        for key, measured in (("width_mm", width), ("depth_mm", depth)):
            main_lines = [row for row in lines if key in data(row) and abs(row.dxf.start.distance(row.dxf.end)-measured) < 1e-6]
            assert len(main_lines) == 1, ("R16-ROOF_DIMENSION_MEASUREMENT", key, measured)
            assert all(abs(float(data(row)[key])-measured) < 1e-6 for row in dimensions if key in data(row))
        label_rows, collisions = [], []
        for label in labels:
            limits = bbox.extents([label], fast=False)
            assert limits.has_data
            bounds = (limits.extmin.x, limits.extmin.y, limits.extmax.x, limits.extmax.y)
            label_rows.append({"text": label.dxf.text, "handle": label.dxf.handle, "bounds_model_mm": bounds})
            for line in lines:
                start, end = tuple(line.dxf.start)[:2], tuple(line.dxf.end)[:2]
                inside = LineString([start, end]).intersection(box(*bounds)).length
                if inside > 1e-6:
                    collisions.append({"roof_plane_id": identity, "text": label.dxf.text,
                                       "text_handle": label.dxf.handle, "line_handle": line.dxf.handle,
                                       "bounds_model_mm": bounds, "line_start_mm": start, "line_end_mm": end,
                                       "length_inside_text_bounds_mm": inside})
        records.append({"roof_plane_id": identity, "geometry_sha256": solved["geometry_sha256"],
                        "source_width_mm": width, "source_depth_mm": depth, "source_gaps": plane["properties"]["gaps"],
                        "faces": face_rows, "edges": edge_rows, "labels": label_rows, "collisions": collisions})
    return {"scope": "ACTUAL_ROOF_MODELSPACE_NOT_HOST_STRUCTURAL_PAPER_OR_NATIVE_PROOF", "planes": records}
