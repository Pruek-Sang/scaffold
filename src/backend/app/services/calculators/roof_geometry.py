"""Versioned preliminary rectangular roof geometry, resolved before rendering.

No manufacturer geometry, structural design or drainage sizing is implied.
Unsupported footprints/pitches must not become a guessed rectangular roof.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from shapely import get_coordinates, get_parts, line_merge, union_all
from shapely.errors import GEOSException
from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient


SOLVER_ID = "SCAFFOLD-RECTANGULAR-ROOF/1"
DECLARED_MONO_SOLVER_ID = "SCAFFOLD-DECLARED-MONO-ROOF/1"
DECLARED_GABLE_SOLVER_ID = "SCAFFOLD-DECLARED-GABLE-ROOF/1"
DECLARED_HIP_SOLVER_ID = "SCAFFOLD-DECLARED-HIP-ROOF/1"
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


def minimum_roof_elevation_mm(solved: dict[str, Any], plan_region: BaseGeometry) -> float | None:
    """Find the lowest point of the roof's control surface over a source plan region."""
    elevations = []
    for face in solved["faces"]:
        vertices = face["vertices_mm"]
        x, y, z = vertices[0]
        nx, ny, nz = face["normal"]
        footprint = Polygon([(px, py) for px, py, _ in vertices])
        for px, py in get_coordinates(footprint.intersection(plan_region)):
            elevations.append(z - (nx * (px - x) + ny * (py - y)) / nz)
    return float(min(elevations)) if elevations else None


def solve_rectangular_roof(
    *,
    footprint_mm: Sequence[tuple[float, float]],
    roof_type: str,
    slope_deg: float,
    eave_elevation_mm: float,
    overhang_mm: float,
    slope_direction_deg: float = 90.0,
    gable_ridge_axis: str | None = None,
    attached_verge_x_mm: float | None = None,
) -> dict[str, Any]:
    """Resolve equal-pitch gable/hip or cardinal mono-pitch roof faces in WCS.

    The input is an ordered, axis-aligned rectangle, not its arbitrary bbox.
    Eave elevation is the low roof edge; pitch run includes the overhang.
    By default ridges follow the longer axis. A reviewed gable may specify X or Y.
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
    if gable_ridge_axis is not None and (family != "gable" or gable_ridge_axis not in ("X", "Y")):
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: invalid gable ridge axis")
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
    if attached_verge_x_mm is not None:
        face = _finite(attached_verge_x_mm, "attached_verge_x_mm")
        if gable_ridge_axis != "X" or not (x0 <= face <= min(xs) or max(xs) <= face <= x1):
            raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: unsupported gable attachment face")
        if face <= min(xs):
            x0 = face
        else:
            x1 = face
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
        along_x = width >= depth if gable_ridge_axis is None else gable_ridge_axis == "X"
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
            **({"gable_ridge_axis": gable_ridge_axis} if gable_ridge_axis is not None else {}),
            **({"attached_verge_x_mm": face} if attached_verge_x_mm is not None else {}),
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


def _declared_outline(footprint_mm: Sequence[tuple[float,float]], overhang: float) -> tuple[
    list[tuple[float,float]], Polygon,
]:
    if (not isinstance(footprint_mm, (list, tuple)) or len(footprint_mm) < 3
            or any(not isinstance(point, (list, tuple)) or len(point) != 2 for point in footprint_mm)):
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: invalid declared roof outline")
    points = [(_finite(x,"footprint.x"),_finite(y,"footprint.y")) for x,y in footprint_mm]
    plan = Polygon(points)
    if not plan.is_valid or len(set(points)) != len(points) or plan.area <= 0.:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: declared roof outline must be a simple ring")
    try:
        cover = plan.buffer(overhang, join_style=2) if overhang else plan
    except GEOSException as exc:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: roof overhang cannot be offset") from exc
    if not isinstance(cover, Polygon) or not cover.is_valid or not cover.area or cover.interiors:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: unsupported offset roof topology")
    return points, cover


def _declared_ring(cover: Polygon) -> list[tuple[float,float]]:
    ring = list(orient(cover, sign=1.).exterior.coords)[:-1]
    first = min(range(len(ring)), key=ring.__getitem__)
    return ring[first:]+ring[:first]


def _declared_result(
    *, solver_id: str, family: str, inputs: dict[str, Any], boundary: list[Point3],
    faces: list[dict[str, Any]], ridges: list[list[Point3]], dimensions: list[float],
    hips: Sequence[Sequence[Point3]] = (),
) -> dict[str, Any]:
    eave = inputs["eave_elevation_mm"]
    edges = [[list(a),list(b)] for a,b in zip(boundary,boundary[1:]+boundary[:1],strict=True)]
    eaves = [edge for edge in edges if all(point[2] == eave for point in edge)]
    result = {
        "schema_version": 1, "solver_id": solver_id, "source_status": "derived_preliminary",
        "roof_family": family, "units": {"coordinates":"mm","area":"m2","angle":"deg"},
        "angle_convention": "CCW_FROM_POSITIVE_X",
        "inputs": inputs, "faces": faces, "boundary_mm": [list(point) for point in boundary],
        "ridges": [[list(p) for p in edge] for edge in ridges],
        "hips": [[list(p) for p in edge] for edge in hips],
        "eaves": eaves,
        "verges": [edge for edge in edges if edge not in eaves],
        "eave_elevation_mm":eave, "ridge_elevation_mm":max(p[2] for face in faces for p in face["vertices_mm"]),
        "plan_area_m2": math.fsum(face["plan_area_m2"] for face in faces), "plan_dimensions_mm": dimensions,
        "surface_area_m2":math.fsum(face["surface_area_m2"] for face in faces),
        "calculation_evidence":{"formula_id":FORMULA_ID,"formula_version":1,"input_units":["mm","deg"],
                                "output_units":["mm","m2"],"rounding_profile":"UNROUNDED_MODEL_DISPLAY_ONLY",
                                "authority_status":"ANALYTIC_GEOMETRY_NOT_STRUCTURAL_APPROVAL","authority_clause":None},
        "gaps":["ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT","ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"],
    }
    result["geometry_sha256"] = hashlib.sha256(json.dumps(
        result,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")).hexdigest()
    return result


def _declared_pitch_inputs(
    footprint_mm: Sequence[tuple[float,float]], slope_deg: float, eave_elevation_mm: float,
    overhang_mm: float, slope_direction_deg: float,
) -> tuple[dict[str, Any], Polygon]:
    pitch = _finite(slope_deg,"slope_deg")
    eave = _finite(eave_elevation_mm,"eave_elevation_mm")
    overhang = _finite(overhang_mm,"overhang_mm")
    direction = _finite(slope_direction_deg,"slope_direction_deg") % 360.
    if not 0. < pitch < 90. or overhang < 0. or direction not in (0.,90.,180.,270.):
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: unsupported pitch, overhang or direction")
    points,cover = _declared_outline(footprint_mm,overhang)
    return {"footprint_mm":[list(p) for p in points],"slope_deg":pitch,"eave_elevation_mm":eave,
            "overhang_mm":overhang,"slope_direction_deg":direction},cover


def solve_declared_mono_roof(
    *, footprint_mm: Sequence[tuple[float,float]], roof_type: str,
    slope_deg: float, eave_elevation_mm: float, overhang_mm: float, slope_direction_deg: float = 90.,
) -> dict[str, Any]:
    """Resolve a mono-pitch plane on an explicitly declared simple polygon."""
    if roof_type not in {"mono_pitch","mono_pitch_roof"}:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: expected a declared mono-pitch cover")
    inputs,cover = _declared_pitch_inputs(footprint_mm,slope_deg,eave_elevation_mm,overhang_mm,slope_direction_deg)
    x0,y0,x1,y1 = cover.bounds
    eave = inputs["eave_elevation_mm"]
    direction = inputs["slope_direction_deg"]
    pitch = math.tan(math.radians(inputs["slope_deg"]))
    boundary = [(x,y,eave+{0.:x1-x,90.:y1-y,180.:x-x0,270.:y-y0}[direction]*pitch)
                for x,y in _declared_ring(cover)]
    return _declared_result(solver_id=DECLARED_MONO_SOLVER_ID,family="mono_pitch",inputs=inputs,
        boundary=boundary,faces=[_face("F1",boundary)],ridges=[],dimensions=[x1-x0,y1-y0])


def solve_declared_gable_roof(
    *, footprint_mm: Sequence[tuple[float,float]], roof_type: str,
    slope_deg: float, eave_elevation_mm: float, overhang_mm: float, slope_direction_deg: float = 90.,
) -> dict[str, Any]:
    """Clip the two source-pitch planes to a declared roof outline."""
    if roof_type not in {"gable","gable_roof"}:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: expected a declared gable cover")
    inputs,cover = _declared_pitch_inputs(footprint_mm,slope_deg,eave_elevation_mm,overhang_mm,slope_direction_deg)
    points = inputs["footprint_mm"]
    footprint = Polygon(points)
    if len(points) == 4 and footprint.equals(box(*footprint.bounds)):
        return solve_rectangular_roof(roof_type=roof_type,**inputs)
    x0,y0,x1,y1 = cover.bounds
    width,depth = x1-x0,y1-y0
    across = 0 if width < depth else 1
    low,high = ((x0,x1) if across == 0 else (y0,y1))
    middle = (low+high)/2.
    pitch = math.tan(math.radians(inputs["slope_deg"]))
    eave = inputs["eave_elevation_mm"]

    def lift(p: tuple[float,float]) -> Point3:
        return p[0],p[1],eave+min(p[across]-low,high-p[across])*pitch

    def polygons(region: BaseGeometry) -> Iterable[Polygon]:
        if isinstance(region,Polygon) and not region.is_empty:
            yield region
        elif isinstance(region,(GeometryCollection,MultiPolygon)):
            for part in region.geoms:
                yield from polygons(part)

    parts = (box(x0,y0,middle,y1),box(middle,y0,x1,y1)) if across == 0 else (
             box(x0,y0,x1,middle),box(x0,middle,x1,y1))
    sides = [list(polygons(cover.intersection(part))) for part in parts]
    if (not all(sides) or any(poly.interiors for side in sides for poly in side)
            or not math.isclose(math.fsum(p.area for side in sides for p in side),
                                cover.area,rel_tol=1e-12,abs_tol=1e-6)):
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: unsupported gable plane topology")
    rings = sorted(_declared_ring(p) for side in sides for p in side)
    faces = [_face(f"F{index}",[lift(p) for p in ring]) for index,ring in enumerate(rings,1)]
    shared = line_merge(union_all(sides[0]).boundary.intersection(union_all(sides[1]).boundary))
    ridges = sorted([lift(min(segment.coords)),lift(max(segment.coords))]
                    for segment in get_parts(shared) if isinstance(segment,LineString) and segment.length > 1e-7)
    if not ridges:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: gable roof planes have no shared ridge")
    ring = _declared_ring(cover)
    boundary = []
    for a,b in zip(ring,ring[1:]+ring[:1],strict=True):
        boundary.append(lift(a))
        if min(a[across],b[across]) < middle < max(a[across],b[across]):
            fraction = (middle-a[across])/(b[across]-a[across])
            other = a[1-across]+fraction*(b[1-across]-a[1-across])
            boundary.append(lift((middle,other) if across == 0 else (other,middle)))
    return _declared_result(solver_id=DECLARED_GABLE_SOLVER_ID,family="gable",inputs=inputs,
        boundary=boundary,faces=faces,ridges=ridges,dimensions=[width,depth])


def solve_declared_hip_roof(
    *, footprint_mm: Sequence[tuple[float, float]], roof_type: str,
    slope_deg: float, eave_elevation_mm: float, overhang_mm: float, slope_direction_deg: float = 90.,
) -> dict[str, Any]:
    """Resolve an exact equal-pitch straight-skeleton hip roof on an orthogonal L-shaped footprint."""
    if roof_type not in {"hip", "hip_roof"}:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: expected a declared hip cover")
    inputs, cover = _declared_pitch_inputs(
        footprint_mm, slope_deg, eave_elevation_mm, overhang_mm, slope_direction_deg,
    )
    points = inputs["footprint_mm"]
    footprint = Polygon(points)
    if len(points) == 4 and footprint.equals(box(*footprint.bounds)):
        return solve_rectangular_roof(roof_type=roof_type, **inputs)

    raw_ring = _declared_ring(cover)
    ring: list[tuple[float, float]] = []
    n_raw = len(raw_ring)
    for i in range(n_raw):
        a, b, c = raw_ring[(i - 1) % n_raw], raw_ring[i], raw_ring[(i + 1) % n_raw]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cross) > 1e-6:
            ring.append((float(b[0]), float(b[1])))
    if len(ring) != 6 or any(
        abs(ring[i][0] - ring[(i + 1) % 6][0]) > 1e-6
        and abs(ring[i][1] - ring[(i + 1) % 6][1]) > 1e-6
        for i in range(6)
    ):
        raise RoofGeometryInputError(
            "NEEDS_ENGINEER_INPUT: declared hip solver requires an orthogonal L-shaped footprint"
        )
    xs = sorted({round(p[0], 6) for p in ring})
    ys = sorted({round(p[1], 6) for p in ring})
    if len(xs) != 3 or len(ys) != 3:
        raise RoofGeometryInputError(
            "NEEDS_ENGINEER_INPUT: declared hip footprint must define two orthogonal wings"
        )
    x0, xm, x1 = xs
    y0, ym, y1 = ys
    pts_set = {(round(p[0], 6), round(p[1], 6)) for p in ring}
    missing = [c for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)) if c not in pts_set]
    if len(missing) != 1:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: unsupported concave hip notch topology")

    notch = missing[0]
    flip_x = notch[0] == x1
    flip_y = notch[1] == y1
    cx = x1 + x0 - xm if flip_x else xm
    cy = y1 + y0 - ym if flip_y else ym

    d_a = y1 - cy
    w_b = x1 - cx
    swap_xy = d_a < w_b
    if swap_xy:
        sx0, sx1, scx = y0, y1, cy
        sy0, sy1, scy = x0, x1, cx
    else:
        sx0, sx1, scx = x0, x1, cx
        sy0, sy1, scy = y0, y1, cy

    h_a = (sy1 - scy) / 2.0
    h_b = (sx1 - scx) / 2.0
    if h_a <= 1e-6 or h_b <= 1e-6 or sx0 + h_a > sx1 - h_a + 1e-6:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: L-hip wing span cannot close ridge geometry")

    eave = inputs["eave_elevation_mm"]
    tan_p = math.tan(math.radians(inputs["slope_deg"]))

    def _to_world(px: float, py: float, pz: float) -> Point3:
        if swap_xy:
            px, py = py, px
        return (x1 + x0 - px if flip_x else px, y1 + y0 - py if flip_y else py, pz)

    def _dedup(pts: list[Point3]) -> list[Point3]:
        out: list[Point3] = []
        for pt in pts:
            if not out or math.dist(out[-1], pt) > 1e-7:
                out.append(pt)
        if len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-7:
            out.pop()
        return out

    v0 = (scx, sy0, eave)
    v1 = (sx1, sy0, eave)
    v2 = (sx1, sy1, eave)
    v3 = (sx0, sy1, eave)
    v4 = (sx0, scy, eave)
    v5 = (scx, scy, eave)
    p_front = (scx + h_b, sy0 + h_b, eave + h_b * tan_p)
    p_valley = (scx + h_b, scy + h_b, eave + h_b * tan_p)
    p_main = (sx1 - h_a, sy1 - h_a, eave + h_a * tan_p)
    p_west = (sx0 + h_a, sy1 - h_a, eave + h_a * tan_p)

    raw_faces = [
        _dedup([v0, v1, p_front]),
        _dedup([v1, v2, p_main, p_valley, p_front]),
        _dedup([v2, v3, p_west, p_main]),
        _dedup([v3, v4, p_west]),
        _dedup([v4, v5, p_valley, p_main, p_west]),
        _dedup([v5, v0, p_front, p_valley]),
    ]
    rev = flip_x ^ flip_y ^ swap_xy
    faces: list[dict[str, Any]] = []
    for index, poly in enumerate(raw_faces, 1):
        mapped = [_to_world(*pt) for pt in poly]
        if rev:
            mapped = list(reversed(mapped))
        faces.append(_face(f"F{index}", mapped))

    if not math.isclose(
        math.fsum(face["plan_area_m2"] for face in faces),
        cover.area / 1e6,
        rel_tol=1e-9,
        abs_tol=1e-6,
    ):
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: declared hip faces failed area conservation")

    raw_ridges = [[p_west, p_main], [p_front, p_valley]]
    ridges = [
        [_to_world(*a), _to_world(*b)]
        for a, b in raw_ridges
        if math.dist(a, b) > 1e-6
    ]
    raw_hips = [
        [v0, p_front],
        [v1, p_front],
        [v2, p_main],
        [v3, p_west],
        [v4, p_west],
        [p_valley, p_main],
    ]
    hips = [
        [_to_world(*a), _to_world(*b)]
        for a, b in raw_hips
        if math.dist(a, b) > 1e-6
    ]
    boundary: list[Point3] = [(p[0], p[1], eave) for p in raw_ring]
    return _declared_result(
        solver_id=DECLARED_HIP_SOLVER_ID,
        family="hip",
        inputs=inputs,
        boundary=boundary,
        faces=faces,
        ridges=ridges,
        hips=hips,
        dimensions=[x1 - x0, y1 - y0],
    )


DECLARED_ROOF_SOLVERS: dict[str, Callable[..., dict[str, Any]]] = {
    DECLARED_MONO_SOLVER_ID: solve_declared_mono_roof,
    DECLARED_GABLE_SOLVER_ID: solve_declared_gable_roof,
    DECLARED_HIP_SOLVER_ID: solve_declared_hip_roof,
}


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
        solver = DECLARED_ROOF_SOLVERS.get(solved.get("solver_id",""),solve_rectangular_roof)
        expected_roof = solver(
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
            if (solved["solver_id"] in DECLARED_ROOF_SOLVERS
                    or nx * ((a[0] + b[0]) / 2 - centre[0]) + ny * ((a[1] + b[1]) / 2 - centre[1]) < 0):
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


ROOF_OVERHANG_SETBACK_GAP = "ROOF_OVERHANG_ENCROACHES_SETBACK_NEEDS_REVIEW"


def check_roof_overhang_setback(
    solved_roof: dict[str, Any],
    site_boundary_m: tuple[float, float, float, float],
    *,
    min_eave_clearance_m: float = 0.0,
) -> dict[str, Any]:
    """Verify roof eave/overhang boundary stays inside declared site lot bounds (P-13).

    Args:
        solved_roof: Output dict from `solve_rectangular_roof` / `solve_declared_*_roof`.
        site_boundary_m: `(min_x_m, min_y_m, max_x_m, max_y_m)` of the parcel in WCS meters.
        min_eave_clearance_m: Required clearance from eave tip to parcel line (default 0.0 m = no trespass).

    Returns:
        Dict with `passed`, `encroachment_mm`, `min_margin_mm`, and `gaps`.
    """
    boundary = solved_roof.get("boundary_mm") or []
    if not boundary:
        return {"passed": True, "encroachment_mm": 0.0, "min_margin_mm": 0.0, "gaps": []}
    xs_mm = [float(pt[0]) for pt in boundary]
    ys_mm = [float(pt[1]) for pt in boundary]
    lot_min_x = site_boundary_m[0] * 1000.0 + min_eave_clearance_m * 1000.0
    lot_min_y = site_boundary_m[1] * 1000.0 + min_eave_clearance_m * 1000.0
    lot_max_x = site_boundary_m[2] * 1000.0 - min_eave_clearance_m * 1000.0
    lot_max_y = site_boundary_m[3] * 1000.0 - min_eave_clearance_m * 1000.0

    margins = [
        min(xs_mm) - lot_min_x,
        lot_max_x - max(xs_mm),
        min(ys_mm) - lot_min_y,
        lot_max_y - max(ys_mm),
    ]
    min_margin = min(margins)
    encroachment = max(0.0, -min_margin)
    passed = encroachment <= 1e-3
    return {
        "passed": passed,
        "encroachment_mm": round(encroachment, 2),
        "min_margin_mm": round(min_margin, 2),
        "gaps": [] if passed else [ROOF_OVERHANG_SETBACK_GAP],
    }
