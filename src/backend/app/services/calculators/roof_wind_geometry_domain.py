"""Geometric checks for direct use of DPT 1311-50 Appendix B.1 on a gable."""
from __future__ import annotations

import math
from itertools import pairwise
from typing import Any

from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize_full, unary_union

from app.services.calculators.roof_multiport_reanalysis import digest

METHOD = "dpt_1311_50_appendix_b1_gable"
REFERENCE = "DPT 1311-50 Appendix B.1, Table B-1 and Figures B.1, B.5 and B.9, printed pp. 54-58, 65-66, 73"


def _storey_shell(floor: dict[str, Any]):
    walls = [wall for wall in floor["walls"] if wall["is_exterior"]]
    lines = [
        LineString(((wall["start_x_mm"], wall["start_y_mm"]), (wall["end_x_mm"], wall["end_y_mm"])))
        for wall in walls
    ]
    network = unary_union(lines)
    rings, cuts, dangles, invalid = polygonize_full(network)
    centerline_bounds = list(network.bounds) if lines else None
    shell = None
    thicknesses = {wall["thickness_mm"] for wall in walls}
    if (len(rings.geoms) == 1 and cuts.is_empty and dangles.is_empty and invalid.is_empty
            and math.isclose(sum(line.length for line in lines), rings.geoms[0].length, rel_tol=0., abs_tol=1e-6)
            and rings.geoms[0].equals(box(*rings.geoms[0].bounds)) and len(thicknesses) == 1):
        min_x, min_y, max_x, max_y = rings.geoms[0].bounds
        half = next(iter(thicknesses)) / 2
        shell = box(min_x-half, min_y-half, max_x+half, max_y+half)
    return {
        "floor_id": floor["floor_id"],
        "exterior_wall_count": len(walls),
        "closed_wall_loop_count": len(rings.geoms),
        "centerline_bounds_mm": centerline_bounds,
        "outer_wall_bounds_mm": list(shell.bounds) if shell is not None else None,
    }, shell


def assess_dpt_gable_geometry(
    geometry: dict[str, Any], *, ground_elevation_mm: float | None = None,
) -> dict[str, Any]:
    """Screen the prismatic gable geometry only, with measured wall/roof provenance.

    The projected area outside the upper walls locates the roof underside
    exposed beyond that wall plan. It does not determine internal pressure,
    airtightness, coefficients or the availability of a complete load basis.
    """
    roof = geometry["roof_geometry"]
    if ground_elevation_mm is not None and (
            type(ground_elevation_mm) not in (int, float) or not math.isfinite(ground_elevation_mm)):
        raise ValueError("ROOF_WIND_GEOMETRY: finite ground elevation required")
    floors = sorted(geometry["floors"], key=lambda floor: (floor["level_z_mm"], floor["floor_id"]))
    if not floors or not roof["faces"]:
        raise ValueError("ROOF_WIND_GEOMETRY: actual exterior levels and roof faces required")
    shell_reports, shells = zip(*(_storey_shell(floor) for floor in floors), strict=True)
    top_shell = shells[-1]
    prisms_match = top_shell is not None and all(shell is not None and top_shell.equals(shell) for shell in shells)
    findings = []
    if not prisms_match:
        findings.append("single_rectangular_wall_enclosure_not_established_across_storeys")

    min_width = None
    if prisms_match:
        min_x, min_y, max_x, max_y = top_shell.bounds
        min_width = min(max_x-min_x, max_y-min_y)
    max_height = roof["ridge_elevation_mm"] - ground_elevation_mm if ground_elevation_mm is not None else None
    eave_height = roof["eave_elevation_mm"] - ground_elevation_mm if ground_elevation_mm is not None else None
    height_width = eave_height / min_width if eave_height is not None and min_width is not None else None
    reference_height = None
    if eave_height is None or max_height is None:
        findings.append("ground_datum_required")
    elif not 0. < eave_height <= max_height:
        findings.append("roof_eave_and_ground_elevations_inconsistent")
    elif eave_height > 23000. or (height_width is not None and height_width >= 1.):
        findings.append("appendix_b1_height_or_aspect_ratio_outside_limit")
    else:
        reference_height = max(6000., (eave_height + max_height) / 2.)
        if reference_height >= 23000.:
            findings.append("appendix_b1_reference_height_not_below_23m")

    faces = []
    projections = []
    for face in roof["faces"]:
        projection = Polygon([vertex[:2] for vertex in face["vertices_mm"]])
        if not projection.is_valid or projection.area <= 0.:
            raise ValueError("ROOF_WIND_GEOMETRY: positive actual projected face required")
        projections.append(projection)
        normal = face["normal"]
        pitch = math.degrees(math.atan2(math.hypot(*normal[:2]), normal[2]))
        outside = projection.difference(top_shell).area / 1e6 if top_shell is not None else None
        faces.append({"face_id": face["id"], "pitch_deg": pitch,
                      "area_outside_upper_wall_plan_m2": outside})
    if (roof["roof_family"] != "gable" or len(faces) != 2
            or any(not 7. < face["pitch_deg"] <= 45. for face in faces)):
        findings.append("pitched_gable_figure_b5_geometry_not_established")
    if any(face["area_outside_upper_wall_plan_m2"] is not None
           and face["area_outside_upper_wall_plan_m2"] > 1e-8 for face in faces):
        findings.append("roof_surface_beyond_upper_wall_plan_requires_underside_pressure_basis")
    projected_roof = unary_union(projections)
    if (top_shell is not None and top_shell.difference(projected_roof).area > 1e-3
            or abs(sum(face.area for face in projections) - projected_roof.area) > 1e-3):
        findings.append("roof_projection_does_not_partition_the_upper_enclosure")

    return {
        "schema": "scaffold.roof_wind_geometry_screen/1",
        "method": METHOD,
        "reference": REFERENCE,
        "geometry_sha256": digest(geometry),
        "status": "GEOMETRY_NOT_ESTABLISHED" if findings else "GEOMETRY_WITHIN_SCREEN",
        "eave_height_mm": eave_height,
        "ridge_height_mm": max_height,
        "gable_pressure_reference_height_mm": reference_height,
        "prismatic_outer_wall_min_width_mm": min_width,
        "eave_height_to_width": height_width,
        "storeys": list(shell_reports),
        "faces": faces,
        "findings": findings,
        "load_basis_qualified": False,
    }


def upper_roof_pressure_regions(geometry: dict[str, Any]) -> dict[str, Any]:
    """Partition sloping faces by the actual upper exterior wall planes.

    Interior, wall-band and outside projections carry different underside
    conditions. The source wall-to-roof gap is a geometry finding. It does
    not classify leakage or establish whether later closures are present.
    """
    roof = geometry["roof_geometry"]
    upper = max(geometry["floors"], key=lambda floor: floor["level_z_mm"])
    upper_report, outer = _storey_shell(upper)
    if outer is None or roof["roof_family"] != "gable" or len(roof["faces"]) != 2:
        raise ValueError("ROOF_WIND_GEOMETRY: two gable faces and a rectangular upper wall ring required")
    walls = [row for row in upper["walls"] if row["is_exterior"]]
    half = walls[0]["thickness_mm"] / 2
    x0, y0, x1, y1 = upper_report["centerline_bounds_mm"]
    if x1-x0 <= 2*half or y1-y0 <= 2*half:
        raise ValueError("ROOF_WIND_GEOMETRY: positive plan inside the upper wall faces required")
    inner = box(x0+half, y0+half, x1-half, y1-half)
    regions: list[dict[str, Any]] = []
    face_plans = []
    for face in sorted(roof["faces"], key=lambda row: row["id"]):
        vertices = face["vertices_mm"]
        normal = face["normal"]
        plan = Polygon([vertex[:2] for vertex in vertices])
        if (not plan.is_valid or plan.area <= 0 or not plan.equals(box(*plan.bounds))
                or normal[2] <= 0 or not math.isclose(math.hypot(*normal), 1., abs_tol=1e-9)):
            raise ValueError("ROOF_WIND_GEOMETRY: rectangular sloping faces and unit outward normals required")
        if any(not math.isclose(vertex[2], _roof_z_mm(face, *vertex[:2]), abs_tol=1e-4) for vertex in vertices):
            raise ValueError("ROOF_WIND_GEOMETRY: roof normal differs from the physical face")
        face_plans.append((face, plan))
        xmin, ymin, xmax, ymax = plan.bounds
        x_edges = [xmin, *sorted({v for shape in (inner, outer) for v in shape.bounds[::2] if xmin < v < xmax}), xmax]
        y_edges = [ymin, *sorted({v for shape in (inner, outer) for v in shape.bounds[1::2] if ymin < v < ymax}), ymax]
        start = len(regions)
        for left, right in pairwise(x_edges):
            for front, back in pairwise(y_edges):
                patch = box(left, front, right, back)
                side = "outside_upper_wall" if not outer.covers(patch) else (
                    "inside_upper_wall" if inner.covers(patch) else "above_wall_band"
                )
                x, y = (left+right)/2, (front+back)/2
                area = patch.area / 1e6
                regions.append({
                    "zone_id": f"{face['id']}-{len(regions)-start+1:02d}", "face_id": face["id"],
                    "projected_bounds_mm": [left, front, right, back], "underside_region": side,
                    "projected_area_m2": area, "sloping_area_m2": area / normal[2],
                    "centroid_mm": [x, y, _roof_z_mm(face, x, y)], "outward_normal": list(normal),
                })
    plans = [plan for _, plan in face_plans]
    projection = unary_union(plans)
    if (len({face["id"] for face, _ in face_plans}) != 2 or not projection.covers(outer)
            or not math.isclose(projection.area, sum(plan.area for plan in plans), abs_tol=1e-3, rel_tol=0.)):
        raise ValueError("ROOF_WIND_GEOMETRY: roof faces must cover the upper wall plan without overlap")

    wall_gaps = []
    for wall in sorted(walls, key=lambda row: row["id"]):
        line = LineString(((wall["start_x_mm"], wall["start_y_mm"]), (wall["end_x_mm"], wall["end_y_mm"])))
        wall_top = upper["level_z_mm"] + wall["height_mm"]
        length, area, largest_gap = 0., 0., 0.
        for face, plan in face_plans:
            part = line.intersection(plan)
            if part.length == 0.:
                continue
            left, right = sorted(_roof_z_mm(face, *point)-wall_top for point in (part.coords[0], part.coords[-1]))
            if right <= 0.:
                average_gap = 0.
            elif left >= 0.:
                average_gap = (left+right)/2
            else:
                average_gap = right**2/(2*(right-left))
            length += part.length
            area += part.length * average_gap
            largest_gap = max(largest_gap, right)
        if not math.isclose(length, line.length, abs_tol=1e-5, rel_tol=0.):
            raise ValueError("ROOF_WIND_GEOMETRY: upper wall roof intersections are ambiguous")
        wall_gaps.append({"wall_id": wall["id"], "vertical_gap_area_m2": area / 1e6,
                          "maximum_gap_mm": largest_gap})
    openings = [row for row in upper["openings"] if row["host"] in {wall["id"] for wall in walls}]
    return {
        "geometry_sha256": digest(geometry), "upper_floor_id": upper["floor_id"],
        "regions": regions, "wall_top_to_roof_gaps": wall_gaps,
        "modeled_exterior_opening_area_m2": math.fsum(row["width_mm"]*row["height_mm"] for row in openings)/1e6,
        "aerodynamic_closure_established": False,
    }


def _roof_z_mm(face: dict[str, Any], x: float, y: float) -> float:
    px, py, pz = face["vertices_mm"][0]
    nx, ny, nz = face["normal"]
    return float(pz - (nx*(x-px)+ny*(y-py))/nz)
