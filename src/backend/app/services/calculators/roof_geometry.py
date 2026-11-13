"""Versioned preliminary rectangular roof geometry, resolved before rendering.

No manufacturer geometry, structural design or drainage sizing is implied.
Unsupported footprints/pitches must not become a guessed rectangular roof.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Sequence
from typing import Any


SOLVER_ID = "SCAFFOLD-RECTANGULAR-ROOF/1"
FORMULA_ID = "ROOF-PLANAR-FACE-CROSS-PRODUCT/1"
EDGE_TRIM_PROFILE_ID = "SCAFFOLD-PRELIMINARY-VERTICAL-FASCIA/1"
EDGE_TRIM_DEFAULT_DROP_MM = 200.0
Point3 = tuple[float, float, float]


class RoofGeometryInputError(ValueError):
    """Expected roof-input limitation, distinct from an internal programming error."""


def _finite(value: float, field: str) -> float:
    if isinstance(value, bool):
        raise RoofGeometryInputError(
            f"NEEDS_ENGINEER_INPUT: {field} must be finite numeric input"
        )
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise RoofGeometryInputError(f"NEEDS_ENGINEER_INPUT: invalid {field}") from exc
    if not math.isfinite(number):
        raise RoofGeometryInputError(f"NEEDS_ENGINEER_INPUT: invalid {field}")
    return number


def _cross(a: Point3, b: Point3) -> Point3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _subtract(a: Point3, b: Point3) -> Point3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _ordered_sum(values: Iterable[float]) -> float:
    # Frozen v1 hashes require its original binary addition order, including
    # on Python 3.12+, where built-in sum uses a different float algorithm.
    total = 0.0
    for value in values:
        total += value
    return total


def _face(face_id: str, vertices: list[Point3]) -> dict[str, Any]:
    vectors: list[Point3] = []
    for i in range(1, len(vertices) - 1):
        a = _subtract(vertices[i], vertices[0])
        b = _subtract(vertices[i + 1], vertices[0])
        vectors.append(_cross(a, b))
    normal = tuple(_ordered_sum(vector[j] for vector in vectors) for j in range(3))
    magnitude = math.hypot(*normal)
    if not math.isfinite(magnitude) or magnitude == 0 or normal[2] <= 0:
        raise RoofGeometryInputError(
            "NEEDS_ENGINEER_INPUT: degenerate or non-finite roof face"
        )
    unit = [value / magnitude for value in normal]
    horizontal = math.hypot(unit[0], unit[1])
    if horizontal == 0:
        raise RoofGeometryInputError(
            "NEEDS_ENGINEER_INPUT: pitch is below geometric precision"
        )
    return {
        "id": face_id,
        "vertices_mm": [list(point) for point in vertices],
        "normal": unit,
        "fall_direction_xy": [unit[0] / horizontal, unit[1] / horizontal],
        "plan_area_m2": normal[2] / 2e6,
        "surface_area_m2": magnitude / 2e6,
    }


def solve_rectangular_roof(
    *,
    footprint_mm: Sequence[tuple[float, float]],
    roof_type: str,
    slope_deg: float,
    eave_elevation_mm: float,
    overhang_mm: float,
    slope_direction_deg: float = 90.0,
) -> dict[str, Any]:
    """Resolve equal-pitch gable/hip or cardinal mono-pitch roof faces in WCS.

    The input is an ordered, axis-aligned rectangle, not its arbitrary bbox.
    Eave elevation is the low roof edge; pitch run includes the overhang.
    Gable/hip ridges follow the longer plan axis (X on a square).
    Angles are mathematical degrees: 0=+X, 90=+Y, increasing CCW.
    """
    families = {
        "gable_roof": "gable",
        "gable": "gable",
        "hip_roof": "hip",
        "hip": "hip",
        "mono_pitch": "mono_pitch",
        "mono_pitch_roof": "mono_pitch",
    }
    if roof_type not in families:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: unsupported roof family")
    family = families[roof_type]
    pitch = _finite(slope_deg, "slope_deg")
    eave = _finite(eave_elevation_mm, "eave_elevation_mm")
    overhang = _finite(overhang_mm, "overhang_mm")
    direction = _finite(slope_direction_deg, "slope_direction_deg") % 360.0
    if (
        not 0.0 < pitch < 90.0
        or overhang < 0.0
        or direction not in (0.0, 90.0, 180.0, 270.0)
    ):
        raise RoofGeometryInputError(
            "NEEDS_ENGINEER_INPUT: unsupported pitch, overhang or direction"
        )
    if (
        not isinstance(footprint_mm, (list, tuple))
        or len(footprint_mm) != 4
        or any(
            not isinstance(point, (list, tuple)) or len(point) != 2
            for point in footprint_mm
        )
    ):
        raise RoofGeometryInputError(
            "NEEDS_ENGINEER_INPUT: footprint must be an ordered rectangle"
        )
    points = [
        (_finite(point[0], "footprint.x"), _finite(point[1], "footprint.y"))
        for point in footprint_mm
    ]
    xs, ys = [point[0] for point in points], [point[1] for point in points]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    corners = {(x0, y0), (x1, y0), (x1, y1), (x0, y1)}
    if (
        x0 == x1
        or y0 == y1
        or set(points) != corners
        or any(
            points[i][0] != points[(i + 1) % 4][0]
            and points[i][1] != points[(i + 1) % 4][1]
            for i in range(4)
        )
    ):
        raise RoofGeometryInputError(
            "NEEDS_ENGINEER_INPUT: unsupported non-rectangular footprint"
        )
    x0, y0, x1, y1 = x0 - overhang, y0 - overhang, x1 + overhang, y1 + overhang
    a, b, c, d = (x0, y0, eave), (x1, y0, eave), (x1, y1, eave), (x0, y1, eave)
    width, depth = x1 - x0, y1 - y0
    tangent = math.tan(math.radians(pitch))
    ridges: list[list[Point3]] = []
    hips: list[list[Point3]] = []
    eaves: list[list[Point3]]
    verges: list[list[Point3]]
    faces: list[dict[str, Any]]
    boundary = [a, b, c, d]
    if family == "mono_pitch":

        def height(x: float, y: float) -> float:
            run = {0.0: x1 - x, 90.0: y1 - y, 180.0: x - x0, 270.0: y - y0}[direction]
            return eave + run * tangent

        boundary = [
            (point[0], point[1], height(point[0], point[1])) for point in boundary
        ]
        faces = [_face("F1", boundary)]
        edges = [[boundary[i], boundary[(i + 1) % 4]] for i in range(4)]
        eaves = [edge for edge in edges if all(point[2] == eave for point in edge)]
        verges = [edge for edge in edges if edge not in eaves]
    else:
        along_x = width >= depth
        short = depth if along_x else width
        ridge_z = eave + short / 2 * tangent
        inset = short / 2 if family == "hip" else 0.0
        r0 = (
            (x0 + inset, (y0 + y1) / 2, ridge_z)
            if along_x
            else ((x0 + x1) / 2, y0 + inset, ridge_z)
        )
        r1 = (
            (x1 - inset, (y0 + y1) / 2, ridge_z)
            if along_x
            else ((x0 + x1) / 2, y1 - inset, ridge_z)
        )
        if r0 != r1:
            ridges = [[r0, r1]]
        if family == "gable":
            polygons = (
                [[a, b, r1, r0], [r0, r1, c, d]]
                if along_x
                else [[a, r0, r1, d], [r0, b, c, r1]]
            )
            eaves = [[a, b], [c, d]] if along_x else [[b, c], [d, a]]
            verges = (
                [[a, r0], [r0, d], [b, r1], [r1, c]]
                if along_x
                else [[a, r0], [r0, b], [d, r1], [r1, c]]
            )
        else:
            polygons = (
                [[a, b, r1, r0], [b, c, r1], [c, d, r0, r1], [d, a, r0]]
                if along_x
                else [[a, b, r0], [b, c, r1, r0], [c, d, r1], [d, a, r0, r1]]
            )
            hips = (
                [[a, r0], [b, r1], [c, r1], [d, r0]]
                if along_x
                else [[a, r0], [b, r0], [c, r1], [d, r1]]
            )
            eaves = [[a, b], [b, c], [c, d], [d, a]]
            verges = []
        # A square hip collapses the ridge to one apex, not a degenerate face.
        faces = [
            _face(f"F{i + 1}", list(dict.fromkeys(polygon)))
            for i, polygon in enumerate(polygons)
        ]
    result: dict[str, Any] = {
        "schema_version": 1,
        "solver_id": SOLVER_ID,
        "source_status": "derived_preliminary",
        "roof_family": family,
        "units": {"coordinates": "mm", "area": "m2", "angle": "deg"},
        "angle_convention": "CCW_FROM_POSITIVE_X",
        "inputs": {
            "footprint_mm": [list(point) for point in points],
            "slope_deg": pitch,
            "eave_elevation_mm": eave,
            "overhang_mm": overhang,
            "slope_direction_deg": direction,
        },
        "faces": faces,
        "boundary_mm": [list(point) for point in boundary],
        "ridges": [[list(point) for point in edge] for edge in ridges],
        "hips": [[list(point) for point in edge] for edge in hips],
        "eaves": [[list(point) for point in edge] for edge in eaves],
        "verges": [[list(point) for point in edge] for edge in verges],
        "eave_elevation_mm": eave,
        "ridge_elevation_mm": max(
            point[2] for face in faces for point in face["vertices_mm"]
        ),
        "plan_area_m2": _ordered_sum(face["plan_area_m2"] for face in faces),
        "plan_dimensions_mm": [width, depth],
        "surface_area_m2": _ordered_sum(face["surface_area_m2"] for face in faces),
        "calculation_evidence": {
            "formula_id": FORMULA_ID,
            "formula_version": 1,
            "input_units": ["mm", "deg"],
            "output_units": ["mm", "m2"],
            "rounding_profile": "UNROUNDED_MODEL_DISPLAY_ONLY",
            "authority_status": "ANALYTIC_GEOMETRY_NOT_STRUCTURAL_APPROVAL",
            "authority_clause": None,
        },
        "gaps": [
            "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT",
            "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT",
        ],
    }
    result["geometry_sha256"] = hashlib.sha256(
        json.dumps(
            result, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("ascii")
    ).hexdigest()
    return result


def build_roof_edge_trim(
    solved: dict[str, Any], *, fascia_drop_mm: float, source_status: str,
) -> dict[str, Any]:
    """Resolve vertical fascia faces and net takeoff from the frozen outer edges.

    Drop is vertical, including on a sloping verge; no board thickness, soffit,
    fixing, waste allowance or manufacturer suitability is inferred.
    """
    drop = _finite(fascia_drop_mm, "fascia_drop_mm")
    if drop <= 0:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: fascia drop must be positive")
    if source_status not in (
        "explicit_design_input", "profile_default", "derived_preliminary",
    ):
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: invalid edge trim source status")
    try:
        expected_roof = solve_rectangular_roof(
            roof_type=solved["roof_family"], **solved["inputs"],
        )
    except (KeyError, TypeError) as exc:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: invalid edge trim roof source") from exc
    if solved != expected_roof:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: edge trim roof source drift")
    boundary = solved["boundary_mm"]
    centre = [_ordered_sum(point[i] for point in boundary) / len(boundary) for i in (0, 1)]
    faces = []
    length_m = area_m2 = 0.0
    for kind in ("eaves", "verges"):
        for index, (a, b) in enumerate(solved[kind], 1):
            dx, dy = b[0] - a[0], b[1] - a[1]
            horizontal = math.hypot(dx, dy)
            if horizontal <= 0:
                raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: degenerate edge trim")
            nx, ny = -dy / horizontal, dx / horizontal
            if nx * ((a[0] + b[0]) / 2 - centre[0]) + ny * ((a[1] + b[1]) / 2 - centre[1]) < 0:
                nx, ny = -nx, -ny
            faces.append({
                "id": f"{kind.upper()}-{index}", "edge_kind": kind,
                "vertices_mm": [list(a), list(b),
                                [b[0], b[1], b[2] - drop],
                                [a[0], a[1], a[2] - drop]],
                "outward_normal_xy": [nx, ny],
            })
            length_m += math.dist(a, b) / 1000.0
            area_m2 += horizontal * drop / 1e6
    result = {
        "schema": "scaffold.roof_edge_trim/1",
        "profile_id": EDGE_TRIM_PROFILE_ID, "source_status": source_status,
        "roof_geometry_sha256": solved["geometry_sha256"],
        "units": {"coordinates": "mm", "length": "m", "area": "m2"},
        "fascia_drop_mm": drop, "faces": faces,
        "quantities": {"fascia_length_m": length_m, "fascia_face_area_m2": area_m2},
        "calculation_evidence": {
            "formula_id": "FASCIA-OUTER-EDGE-LENGTH-AND-VERTICAL-FACE/1",
            "formula_version": 1, "input_units": ["mm"], "output_units": ["m", "m2"],
            "rounding_profile": "UNROUNDED_MODEL_DISPLAY_ONLY",
            "authority_status": "ANALYTIC_GEOMETRY_NOT_STRUCTURAL_APPROVAL",
            "authority_clause": None,
        },
        "gaps": ["FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT",
                 "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW",
                 "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT"],
    }
    result["checksum"] = hashlib.sha256(json.dumps(
        result, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("ascii")).hexdigest()
    return result


def validate_roof_edge_trim(trim: dict[str, Any], solved: dict[str, Any]) -> dict[str, Any]:
    """Reject changed source dimensions, faces, quantities or roof binding."""
    try:
        expected = build_roof_edge_trim(
            solved, fascia_drop_mm=trim["fascia_drop_mm"], source_status=trim["source_status"],
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: invalid edge trim contract") from exc
    if trim != expected:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: edge trim geometry or evidence drift")
    return trim
