"""Bounded air-cavity geometry for a declared closed-envelope wind study."""

from __future__ import annotations

import math
from collections import Counter
from itertools import pairwise
from typing import Any

import numpy as np
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize_full, unary_union

from app.services.calculators.roof_wind_geometry_domain import upper_roof_pressure_regions

SCHEMA = "scaffold.roof_closed_upper_cavity_study/1"
Point2 = tuple[float, float]
Point3 = tuple[float, float, float]


def _study_wall_rings(floor: dict[str, Any]) -> list[tuple[Polygon, list[dict[str, Any]]]]:
    walls = sorted((wall for wall in floor["walls"] if wall["is_exterior"]), key=lambda row: row["id"])
    lines = [
        LineString(((wall["start_x_mm"], wall["start_y_mm"]), (wall["end_x_mm"], wall["end_y_mm"])))
        for wall in walls
    ]
    rings, cuts, dangles, invalid = polygonize_full(unary_union(lines))
    if (not rings.geoms or not cuts.is_empty or not dangles.is_empty or not invalid.is_empty
            or not math.isclose(sum(line.length for line in lines), sum(ring.length for ring in rings.geoms),
                                rel_tol=0.0, abs_tol=1e-6)):
        raise ValueError("ROOF_WIND_ENCLOSURE: complete independent exterior wall rings required")
    models = []
    for ring in sorted(rings.geoms, key=lambda item: item.bounds):
        members = [wall for wall, line in zip(walls, lines, strict=True) if ring.boundary.covers(line)]
        thicknesses = {wall["thickness_mm"] for wall in members}
        if (not ring.equals(box(*ring.bounds)) or len(members) != 4 or len(thicknesses) != 1
                or ring.interiors):
            raise ValueError("ROOF_WIND_ENCLOSURE: rectangular rings with uniform wall thickness required")
        half = thicknesses.pop() / 2
        if not math.isfinite(half) or half <= 0.0:
            raise ValueError("ROOF_WIND_ENCLOSURE: positive finite wall thickness required")
        left, bottom, right, top = ring.bounds
        models.append((box(left - half, bottom - half, right + half, top + half), members))
    shells = [shell for shell, _ in models]
    if any(a.intersects(b) for i, a in enumerate(shells) for b in shells[i+1:]):
        raise ValueError("ROOF_WIND_ENCLOSURE: exterior wall ring offsets overlap")
    return models


class _StudySurface:
    def __init__(self) -> None:
        self.vertices: list[Point3] = []
        self.indices: dict[Point3, int] = {}
        self.panels: list[dict[str, Any]] = []

    def add(self, role: str, source: str, polygon: list[Point3]) -> None:
        indices = []
        for point in dict.fromkeys(polygon):
            if point not in self.indices:
                self.indices[point] = len(self.vertices)
                self.vertices.append(point)
            indices.append(self.indices[point])
        if len(indices) >= 3:
            self.panels.append({"surface": role, "source_id": source,
                                "triangles": [[indices[0], a, b] for a, b in pairwise(indices[1:])]})

    def checked_volume(self) -> float:
        faces = [tuple(face) for panel in self.panels for face in panel["triangles"]]
        edge_count = Counter((a, b) for face in faces for a, b in zip(face, face[1:] + face[:1], strict=True))
        if not edge_count or any(count != 1 or edge_count[b, a] != 1 for (a, b), count in edge_count.items()):
            raise ValueError("ROOF_WIND_ENCLOSURE: exterior mesh has an open or inconsistent seam")
        xyz = np.asarray(self.vertices, dtype=float) / 1000.0
        a, b, c = xyz[faces, :].transpose((1, 0, 2))
        volume = float(np.einsum("ij,ij->", a, np.cross(b, c)) / 6.0)
        if not math.isfinite(volume) or volume <= 0.0 or np.any(np.linalg.norm(np.cross(b-a, c-a), axis=1) <= 0.0):
            raise ValueError("ROOF_WIND_ENCLOSURE: nondegenerate positive exterior volume required")
        return volume


def closed_stepped_exterior(geometry: dict[str, Any]) -> dict[str, Any]:
    """Close the two-level external wall body and retain the exposed roof as a separate skin."""
    partition = upper_roof_pressure_regions(geometry)
    floors = sorted(geometry["floors"], key=lambda floor: floor["level_z_mm"])
    if len(floors) != 2:
        raise ValueError("ROOF_WIND_ENCLOSURE: two exterior levels required")
    lower, upper = floors
    z0, z1 = float(lower["level_z_mm"]), float(upper["level_z_mm"])
    lower_top = z1 - float(upper["slab_thickness_mm"])
    upper_roof = geometry["roof_geometry"]
    if not z0 < lower_top < z1:
        raise ValueError("ROOF_WIND_ENCLOSURE: positive lower wall and closure band required")
    low_rings, upper_rings = _study_wall_rings(lower), _study_wall_rings(upper)
    if len(upper_rings) != 1 or any(
            not math.isclose(z0 + wall["height_mm"], lower_top, rel_tol=0.0, abs_tol=1e-6)
            for _, members in low_rings for wall in members):
        raise ValueError("ROOF_WIND_ENCLOSURE: actual lower wall tops must meet the upper slab soffit datum")
    low_shape = unary_union([shell for shell, _ in low_rings])
    high_shape, high_walls = upper_rings[0]
    if any(shell.intersection(high_shape).area <= 0.0 for shell, _ in low_rings):
        raise ValueError("ROOF_WIND_ENCLOSURE: each lower volume needs a positive interface with the upper volume")

    roof_faces = [(face, Polygon([point[:2] for point in face["vertices_mm"]])) for face in upper_roof["faces"]]
    extents = [shape.bounds for shape in [low_shape, high_shape, *(p for _, p in roof_faces)]]
    extents.extend(shell.bounds for shell, _ in low_rings)
    xs = sorted({coordinate for extent in extents for coordinate in extent[::2]})
    ys = sorted({coordinate for extent in extents for coordinate in extent[1::2]})
    lower_cells: set[tuple[int, int]] = set()
    upper_cells: set[tuple[int, int]] = set()
    cells = {}
    for i, (x0, x1) in enumerate(pairwise(xs)):
        for j, (y0, y1) in enumerate(pairwise(ys)):
            corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            shape = box(x0, y0, x1, y1)
            key = (i, j)
            if low_shape.covers(shape):
                lower_cells.add(key)
            if high_shape.covers(shape):
                upper_cells.add(key)
            owners = [face for face, projection in roof_faces if projection.covers(shape)]
            if len(owners) > 1 or (key in upper_cells and len(owners) != 1):
                raise ValueError("ROOF_WIND_ENCLOSURE: exterior roof cells do not match unique source faces")
            cells[key] = (corners, shape.area, owners[0] if owners else None)

    def roof_z(face: dict[str, Any], point: Point2) -> float:
        x, y = point
        ox, oy, oz = face["vertices_mm"][0]
        nx, ny, nz = face["normal"]
        return round(float(oz - (nx * (x - ox) + ny * (y - oy)) / nz), 6)

    def wall_for_edge(a: Point2, b: Point2, walls: list[dict[str, Any]]) -> dict[str, Any]:
        axis = 0 if a[0] == b[0] else 1
        across, along = ("x", "y")[axis], ("y", "x")[axis]
        midpoint = (a[1-axis] + b[1-axis]) / 2
        matched = []
        for wall in walls:
            start, end = sorted((wall[f"start_{along}_mm"], wall[f"end_{along}_mm"]))
            half = wall["thickness_mm"] / 2
            if (wall[f"start_{across}_mm"] == wall[f"end_{across}_mm"]
                    and math.isclose(abs(a[axis] - wall[f"start_{across}_mm"]), half, rel_tol=0.0, abs_tol=1e-6)
                    and start - half < midpoint < end + half):
                matched.append(wall)
        if len(matched) != 1:
            raise ValueError("ROOF_WIND_ENCLOSURE: ambiguous exterior wall source")
        return matched[0]

    model, overhang = _StudySurface(), _StudySurface()
    lower_walls = [wall for _, members in low_rings for wall in members]
    upper_volume = 0.0
    exposed_projection = 0.0
    for (i, j), (corners, area, face) in cells.items():
        key = (i, j)
        lower_present, upper_present = key in lower_cells, key in upper_cells
        top = [(x, y, roof_z(face, (x, y))) for x, y in corners] if face is not None else []
        if lower_present:
            model.add("assumed_base_at_lower_level", lower["floor_id"], [(x, y, z0) for x, y in reversed(corners)])
        if lower_present and not upper_present:
            model.add("assumed_exposed_lower_cap", lower["floor_id"], [(*p, z1) for p in corners])
        if upper_present and not lower_present:
            model.add("assumed_projecting_upper_soffit", upper["floor_id"], [(x, y, z1) for x, y in reversed(corners)])
        if face is not None:
            if upper_present:
                model.add("source_roof_above_exterior_walls", face["id"], top)
                upper_volume += area * (sum(p[2] for p in top) / 4.0 - z1)
            else:
                overhang.add("source_two_sided_roof_overhang", face["id"], top)
                exposed_projection += area
        for k, (a, b) in enumerate(pairwise([*corners, corners[0]])):
            neighbor = ((i, j-1), (i+1, j), (i, j+1), (i-1, j))[k]
            if lower_present and neighbor not in lower_cells:
                wall = wall_for_edge(a, b, lower_walls)
                model.add("source_lower_wall_closed_for_study", wall["id"], [(*a, z0), (*b, z0), (*b, lower_top), (*a, lower_top)])
                model.add("assumed_lower_cap_edge", upper["floor_id"], [(*a, lower_top), (*b, lower_top), (*b, z1), (*a, z1)])
            if upper_present and neighbor not in upper_cells:
                wall = wall_for_edge(a, b, high_walls)
                wall_top = z1 + wall["height_mm"]
                at, bt = top[k], top[(k+1) % 4]
                if wall_top <= z1 or min(at[2], bt[2]) < wall_top - 1e-6:
                    raise ValueError("ROOF_WIND_ENCLOSURE: source upper wall conflicts with actual roof")
                model.add("source_upper_wall_closed_for_study", wall["id"], [(*a, z1), (*b, z1), (*b, wall_top), (*a, wall_top)])
                model.add("assumed_upper_wall_infill", wall["id"], [(*a, wall_top), (*b, wall_top), bt, at])
    volume = model.checked_volume()
    if not math.isclose(volume, (low_shape.area * (z1-z0) + upper_volume) / 1e9, rel_tol=1e-10, abs_tol=1e-8):
        raise ValueError("ROOF_WIND_ENCLOSURE: exterior mesh volume differs from integrated source sections")
    overhang_area = exposed_projection / 1e6
    partition_area = sum(row["projected_area_m2"] for row in partition["regions"]
                         if row["underside_region"] == "outside_upper_wall")
    if not math.isclose(overhang_area, partition_area, rel_tol=1e-10, abs_tol=1e-8):
        raise ValueError("ROOF_WIND_ENCLOSURE: overhang skin differs from the source roof partition")
    lower_footprint = Polygon(lower["footprint"])
    if not lower_footprint.is_valid or lower_footprint.area <= 0.0:
        raise ValueError("ROOF_WIND_ENCLOSURE: positive source lower floor footprint required")
    lower_center = unary_union([shell.buffer(-walls[0]["thickness_mm"] / 2, join_style=2)
                                for shell, walls in low_rings])
    return {
        "schema": "scaffold.roof_closed_stepped_exterior_study/1",
        "geometry_sha256": partition["geometry_sha256"],
        "envelope_volume_m3": volume,
        "lower_wall_ring_count": len(low_rings),
        "source_lower_footprint_without_wall_ring_m2": lower_footprint.difference(lower_center).area / 1e6,
        "lower_to_upper_interface_m2": low_shape.intersection(high_shape).area / 1e6,
        "assumed_exposed_lower_cap_m2": low_shape.difference(high_shape).area / 1e6,
        "assumed_projecting_upper_soffit_m2": high_shape.difference(low_shape).area / 1e6,
        "closed_opening_study_ids": sorted(o["id"] for floor in floors for o in floor["openings"]
                                          if o["host"] in {wall["id"] for wall in [*lower_walls, *high_walls]}),
        "body": {"vertices_mm": model.vertices, "panels": model.panels},
        "roof_overhang": {"vertices_mm": overhang.vertices, "panels": overhang.panels,
                          "projected_area_m2": overhang_area,
                          "scope": "open_zero_thickness_skin_for_two_sided_flow_study"},
        "exterior_flow_domain_complete": False,
        "load_basis_qualified": False,
    }


def closed_upper_cavity(geometry: dict[str, Any]) -> dict[str, Any]:
    """Build a watertight study mesh from one rectangular upper wall ring.

    Explicit assumptions: walls continue up to the roof, all apertures are
    closed, and there is no air path across the upper floor. Window bounds
    are recorded separately as possible openings in another experiment.
    This meshes the upper air space, with no lower/exterior flow domain.
    """
    partition = upper_roof_pressure_regions(geometry)
    floor = next(row for row in geometry["floors"] if row["floor_id"] == partition["upper_floor_id"])
    walls = {row["id"]: row for row in floor["walls"] if row["is_exterior"]}
    if len(walls) != 4:
        raise ValueError("ROOF_WIND_ENCLOSURE: four complete upper wall sides required")
    floor_z = float(floor["level_z_mm"])
    panels: list[dict[str, Any]] = []
    vertices: list[Point3] = []
    vertex_indices: dict[Point3, int] = {}
    top_edges: dict[tuple[Point2, Point2], list[tuple[Point3, Point3]]] = {}
    interior = [row for row in partition["regions"] if row["underside_region"] == "inside_upper_wall"]

    def panel(role: str, source: str, polygon: list[Point3]) -> None:
        indices = []
        for point in polygon:
            if point not in vertex_indices:
                vertex_indices[point] = len(vertices)
                vertices.append(point)
            indices.append(vertex_indices[point])
        indices = list(dict.fromkeys(indices))
        if len(indices) >= 3:
            panels.append({"surface": role, "source_id": source,
                           "triangles": [[indices[0], a, b] for a, b in zip(indices[1:], indices[2:])]})

    for part in interior:
        left, front, right, back = part["projected_bounds_mm"]
        cx, cy, cz = part["centroid_mm"]
        nx, ny, nz = part["outward_normal"]
        corners = [(left, front), (right, front), (right, back), (left, back)]
        top = [(x, y, round(cz - (nx*(x-cx)+ny*(y-cy))/nz, 6)) for x, y in corners]
        panel("source_roof", part["face_id"], top)
        panel("assumed_closed_floor", floor["floor_id"], [(x, y, floor_z) for x, y in reversed(corners)])
        for a, b in zip(top, top[1:] + top[:1], strict=True):
            start, end = sorted((a[:2], b[:2]))
            top_edges.setdefault((start, end), []).append((a, b))

    # Each top and floor panel has the same split at the ridge. Use the
    # unshared roof edges to close the remaining side panels to that split.
    boundary_coordinates: dict[str, tuple[int, float]] = {}
    for edges in top_edges.values():
        if len(edges) == 2 and edges[0] == edges[1][::-1]:
            continue
        if len(edges) != 1:
            raise ValueError("ROOF_WIND_ENCLOSURE: roof patches have an inconsistent seam")
        a, b = edges[0]
        axis = 0 if a[0] == b[0] else 1
        line = a[axis]
        across = ("x", "y")[axis]
        along = ("y", "x")[axis]
        middle = (a[1-axis] + b[1-axis]) / 2
        matches = [row for row in walls.values()
                   if row[f"start_{across}_mm"] == row[f"end_{across}_mm"]
                   and math.isclose(abs(row[f"start_{across}_mm"]-line), row["thickness_mm"]/2, abs_tol=1e-6)
                   and min(row[f"start_{along}_mm"], row[f"end_{along}_mm"]) < middle
                   < max(row[f"start_{along}_mm"], row[f"end_{along}_mm"])]
        if len(matches) != 1:
            raise ValueError("ROOF_WIND_ENCLOSURE: each roof boundary edge requires its exact upper wall")
        wall = matches[0]
        boundary_coordinates[wall["id"]] = (axis, line)
        wall_top = floor_z + wall["height_mm"]
        if wall_top <= floor_z or min(a[2], b[2]) < wall_top - 1e-6:
            raise ValueError("ROOF_WIND_ENCLOSURE: source wall conflicts with roof height")
        a_top, b_top = (*a[:2], wall_top), (*b[:2], wall_top)
        panel("source_wall_closed_for_study", wall["id"], [(*a[:2], floor_z), (*b[:2], floor_z), b_top, a_top])
        panel("assumed_wall_to_roof_infill", wall["id"], [a_top, b_top, b, a])

    triangles = [tuple(indices) for row in panels for indices in row["triangles"]]
    directed = Counter((a, b) for tri in triangles for a, b in zip(tri, tri[1:] + tri[:1], strict=True))
    if not directed or any(n != 1 or directed[b, a] != 1 for (a, b), n in directed.items()):
        raise ValueError("ROOF_WIND_ENCLOSURE: study boundary is not a closed oriented surface")
    xyz = np.asarray(vertices, dtype=float) / 1000.
    a, b, c = xyz[triangles, :].transpose((1, 0, 2))
    area_m2 = np.linalg.norm(np.cross(b-a, c-a), axis=1) / 2.
    volume_m3 = float(np.einsum("ij,ij->", a, np.cross(b, c)) / 6.)
    if not (np.isfinite(xyz).all() and min(area_m2) > 0 and volume_m3 > 0):
        raise ValueError("ROOF_WIND_ENCLOSURE: nondegenerate positive cavity volume required")

    openings = []
    for opening in sorted(floor["openings"], key=lambda row: row["id"]):
        host = opening["host"]
        if host not in boundary_coordinates:
            continue
        wall = walls[host]
        axis, line = boundary_coordinates[host]
        along = ("y", "x")[axis]
        start, end = wall[f"start_{along}_mm"], wall[f"end_{along}_mm"]
        direction = 1. if end > start else -1.
        offset = opening["position_along_wall_mm"]
        width = opening["width_mm"]
        bottom = opening["sill_height_mm"]
        height = opening["height_mm"]
        half = wall["thickness_mm"] / 2.
        if not (width > 0 and height > 0 and half <= offset < offset+width <= abs(end-start)-half
                and 0 <= bottom < bottom+height <= wall["height_mm"]):
            raise ValueError("ROOF_WIND_ENCLOSURE: possible opening falls outside the interior host panel")
        bounds = [start + direction*offset, start + direction*(offset+width)]
        points = [(line, x, z) if axis == 0 else (x, line, z)
                  for x, z in ((bounds[0], floor_z+bottom), (bounds[1], floor_z+bottom),
                               (bounds[1], floor_z+bottom+height), (bounds[0], floor_z+bottom+height))]
        openings.append({"opening_id": opening["id"], "host_wall_id": host, "vertices_mm": points,
                         "area_m2": width*height/1e6, "study_state": "assumed_closed"})

    return {
        "schema": SCHEMA, "geometry_sha256": partition["geometry_sha256"],
        "scope": "closed_upper_cavity_assumption_for_wind_study",
        "vertices_mm": vertices, "panels": panels, "volume_m3": volume_m3,
        "possible_openings": openings, "exterior_flow_domain_complete": False,
        "load_basis_qualified": False,
    }
