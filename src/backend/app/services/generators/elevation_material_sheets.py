"""Material and opening views that pair with the four line elevations of A2 (BIM124 B12).

Walls, openings, slabs and roofs come from the same frozen composition as the
line elevations. The entry and the gable closure walls exist only in the 3D
scene, so they are read from that scene and marked when no quantity covers them.
"""
from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from app.services.calculators.entry_stair import read_basis as entry_stair_basis
from app.services.calculators.roof_draft_drainage import GUTTER_WIDTH, INVERT_BELOW_LIP
from app.services.calculators.roof_support_register import roof_tie_beams
from app.services.generators.architectural_plan_geometry import (
    ElevationFacade,
    ElevationSlabProfile,
    opening_endpoints,
    wall_geometry,
)
from app.services.generators.base import DXFFloorInput, GeneratorInput
from app.services.generators.opening_assembly_geometry import opening_facade_detail
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_SUBTLE,
    INK_PRIMARY,
    INK_SECONDARY,
    STATUS_PRELIM_FG,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.terrace_projection import terrace_elevation, terrace_parts
from app.services.opening_register import (
    classify_openings,
    opening_marks,
    opening_numbers,
    opening_schedule_type,
)
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from shapely import get_parts
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import polylabel, unary_union

logger = logging.getLogger(__name__)

SCALES = (50, 75, 100, 150, 200, 250, 500)
TEXT_MM = 2.6
VOID = "void"
SAME_PLANE_MM = 150.0
# Drawing band of the sheet, in paper millimetres.
_LEFT, _WIDTH, _GROUND_Y, _HEIGHT = 44.0, 262.0, 128.0, 135.0


@dataclass(frozen=True)
class Finish:
    code: str
    name: str
    reference: str
    tint: Color


FINISHES: dict[str, Finish] = {
    "roof": Finish("M1", "วัสดุมุงหลังคา", "A7", HexColor("#C9D3DE")),
    "fascia": Finish("M2", "เชิงชาย 200 มม.", "ARCH-FASCIA-8", HexColor("#8C9BAA")),
    "wall": Finish("M3", "ผนังฉาบเรียบ ทาสีภายนอก", "ARCH-PLAST-EXT", HexColor("#F6F1E6")),
    "gable": Finish("M4", "ผนังปิดหน้าจั่ว", "รอยืนยันราคา", HexColor("#EADFC4")),
    "edge": Finish("M5", "ขอบพื้นและคานชั้นล่าง คสล.", "งานโครงสร้าง", HexColor("#C8C8C4")),
    "cladding": Finish("M6", "ไม้ตกแต่งผนัง (จากภาพ 3 มิติ)", "ดูงบทั้งหลัง", HexColor("#D9AE7C")),
    "porch": Finish("M7", "ฐานทางเข้าและขั้น (จากภาพ 3 มิติ)", "ดูงบทั้งหลัง", HexColor("#B4B4AE")),
    "canopy": Finish("M8", "เสา คาน กันสาดทางเข้า (จากภาพ 3 มิติ)", "ดูงบทั้งหลัง", HexColor("#E3DACB")),
    "window": Finish("M9", "หน้าต่างอะลูมิเนียม กระจก", "A4, A-11", HexColor("#D5E8F0")),
    "door": Finish("M10", "ประตู", "A3, A-11", HexColor("#C79A6B")),
    "recess": Finish("M11", "ผนังด้านในที่จอดรถหรือเฉลียง", "ARCH-PLAST-INT", HexColor("#DDD8CC")),
    "gutter": Finish("M12", "รางน้ำฝน กว้าง 130 มม.", "ดูงบทั้งหลัง", HexColor("#A9BFC9")),
    "rain_pipe": Finish("M13", "ท่อน้ำฝน พีวีซี", "SAN-PVC-4", HexColor("#7FA0B5")),
    "roof_tie": Finish("M14", "คานรัดหัวเสา RB (รอวิศวกร)", "A7", HexColor("#AAB6AF")),
    "guard": Finish("M15", "ราวกันตกเฉลียง กรอบเหล็ก กระจกใส", "ดูงบทั้งหลัง", HexColor("#5B6770")),
}
_PORCH_FINISH = {"concrete": "porch", "stair": "porch", "door_leaf": "cladding"}
_ROOF_MATERIAL = {
    "metal_sheet": ("เมทัลชีท", "ARCH-ROOF-MS40"), "metal_sheet_solar_ready": ("เมทัลชีท", "ARCH-ROOF-MS40"),
    "concrete_tile": ("กระเบื้องคอนกรีต", "ARCH-ROOF-CPAC"),
}


@dataclass(frozen=True)
class Surface:
    """One finished face on the facade plane in millimetres. A larger depth is nearer to the viewer."""

    finish: str
    region: BaseGeometry
    depth: float
    source: str


def model_scene(source: GeneratorInput) -> dict[str, Any] | None:
    """Entry and gable closure as the 3D model of the same Run shows them."""
    spec = source.spec_json if isinstance(source.spec_json, dict) else {}
    geometry = spec.get("architecture_geometry")
    if not isinstance(geometry, dict) or not geometry.get("floors"):
        return None
    from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene

    civil = (source.calc_results or {}).get("civil")
    try:
        return compile_bim_3d_scene(
            input_snapshot=spec, civil_calc=civil if isinstance(civil, dict) else None,
            design_run_id=str(source.design_run_id),
            spec_id=str(geometry.get("spec_id") or source.spec_id or source.design_run_id),
            project_name=source.project_name, project_code=source.project_code)
    except (KeyError, TypeError, ValueError):
        # The sheet states that the entry is missing instead of drawing a guess.
        logger.exception("A2 material views have no 3D scene")
        return None


def entry_scene(source: GeneratorInput, scene: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The scene for the steps in a line elevation. A Run from before the entry step rule keeps its issued lines."""
    if not (isinstance(source.spec_json, dict) and entry_stair_basis(source.spec_json)):
        return None
    return scene or model_scene(source)


def numbered_openings(floors: Sequence[DXFFloorInput]) -> dict[str, tuple[str, str]]:
    """Number and type mark of every opening, as printed on A3, A4 and A-11."""
    places, types = {}, {}
    for floor in floors:
        walls = {str(wall["id"]): wall for wall in floor.wall_segments}
        for opening in classify_openings(floor.openings, floor.rooms):
            wall = walls.get(str(opening.get("host_wall_segment_id")))
            if wall is None:
                continue
            (ax, ay), (bx, by) = opening_endpoints(wall, opening)
            key = str(opening["id"])
            places[key] = (str(opening.get("opening_type") or ""), floor.floor_number, (ax + bx) / 2, (ay + by) / 2)
            types[key] = opening_schedule_type(opening)
    marks = opening_marks([kind for kind in types.values() if kind is not None])
    numbered = {}
    for key, number in opening_numbers(places).items():
        kind = types[key]
        numbered[key] = (number, marks[kind] if kind is not None else "-")
    return numbered


def _toward(facade: ElevationFacade) -> float:
    return 1.0 if facade.direction in {"NORTH", "EAST"} else -1.0


def _aperture(facade: ElevationFacade, floor: DXFFloorInput, wall: Mapping[str, Any],
              opening: Mapping[str, Any]) -> tuple[float, float, float, float]:
    ends = opening_endpoints(dict(wall), dict(opening))
    left, right = sorted(facade.project(point) for point in ends)
    bottom = floor.level_z_mm + float(opening.get("sill_height_mm") or 0)
    return left, bottom, right, bottom + float(opening["height_mm"])


@dataclass(frozen=True)
class FacadeWall:
    """A wall parallel to the side. ``inner`` is the part that shows only through an open area in front of it."""

    wall_id: str
    floor_id: str
    depth: float
    outer: BaseGeometry
    inner: BaseGeometry


def facade_walls(
    facade: ElevationFacade, floors: Sequence[DXFFloorInput],
) -> tuple[list[FacadeWall], dict[str, BaseGeometry]]:
    """Walls of one side with their open areas cut out, and the outline of each open area."""
    toward, across = _toward(facade), 1 - facade.axis
    whole: list[tuple[str, str, float, BaseGeometry]] = []
    voids: dict[str, BaseGeometry] = {}
    depth_of: dict[str, float] = {}
    host_of: dict[str, str] = {}
    outside: set[str] = set()
    for floor in floors:
        hosts = {str(wall["id"]): wall for wall in floor.wall_segments}
        for wall in floor.wall_segments:
            start, end, *_ = wall_geometry(wall)
            if abs(start[across] - end[across]) > 1 or not wall.get("height_mm"):
                continue
            key = str(wall["id"])
            left, right = sorted((facade.project(start), facade.project(end)))
            depth_of[key] = toward * start[across] + float(wall.get("thickness_mm") or 0) / 2
            if wall.get("is_exterior"):
                outside.add(key)
            whole.append((key, str(floor.floor_id), depth_of[key],
                          box(left, floor.level_z_mm, right, floor.level_z_mm + float(wall["height_mm"]))))
        for opening in floor.openings:
            host = str(opening.get("host_wall_segment_id"))
            if host in depth_of and str(opening.get("opening_type") or "").lower() not in {"door", "window"}:
                voids[str(opening["id"])] = box(*_aperture(facade, floor, hosts[host], opening))
                host_of[str(opening["id"])] = host
    result = []
    for key, floor_id, depth, region in whole:
        # Rooms on both sides draw their own copy of a shared wall, so an open area cuts every copy.
        own = unary_union([void for name, void in voids.items() if abs(depth_of[host_of[name]] - depth) < SAME_PLANE_MM])
        ahead = unary_union([void for name, void in voids.items()
                             if host_of[name] in outside and depth_of[host_of[name]] - depth >= SAME_PLANE_MM])
        outer = facade.wall_regions.get(key, Polygon()).difference(own)
        result.append(FacadeWall(key, floor_id, depth, outer, region.intersection(ahead).difference(own).difference(outer)))
    return result, voids


def facade_surfaces(
    facade: ElevationFacade, floors: Sequence[DXFFloorInput],
    slabs: Iterable[ElevationSlabProfile], roofs: Iterable[tuple[str, float, Iterable[Any], Iterable[Any]]],
    parapets: Iterable[tuple[str, BaseGeometry]], geometry: Mapping[str, Any], scene: Mapping[str, Any] | None,
) -> list[Surface]:
    """``roofs`` gives the plane label, its depth, the covering polygons and the fascia polygons of each roof."""
    toward, across = _toward(facade), 1 - facade.axis
    faces: list[Surface] = []
    front: dict[str, float] = {}
    walls, voids = facade_walls(facade, floors)
    hosts = {wall.wall_id: wall for wall in walls}
    for wall in walls:
        if wall.outer.area > 1:
            front[wall.floor_id] = max(front.get(wall.floor_id, -math.inf), wall.depth)
        faces.append(Surface("wall", wall.outer, wall.depth, wall.wall_id))
        faces.append(Surface("recess", wall.inner, wall.depth, wall.wall_id))
    for floor in floors:
        sources = {str(wall["id"]): wall for wall in floor.wall_segments}
        for opening in floor.openings:
            host = str(opening.get("host_wall_segment_id"))
            if host not in hosts:
                continue
            key = str(opening["id"])
            if key in voids:
                shown_in = facade.wall_regions.get(host, Polygon())
                faces.append(Surface(VOID, voids[key].intersection(shown_in), hosts[host].depth + 1, key))
                continue
            left, bottom, right, top = _aperture(facade, floor, sources[host], opening)
            shape: BaseGeometry = box(left, bottom, right, top)
            if opening.get("opening_subtype") == "fixed_circular_infill":
                shape = Point((left + right) / 2, (bottom + top) / 2).buffer(min(right - left, top - bottom) / 2, 32)
            faces.append(Surface(str(opening["opening_type"]).lower(), shape.intersection(
                unary_union([hosts[host].outer, hosts[host].inner])), hosts[host].depth + 1, key))
    # The frame of a terrace guard. Its glass is clear, so the door and wall behind it still show.
    for part, patch in terrace_elevation(terrace_parts({"architecture_geometry": dict(geometry)}), facade):
        if part.style != "glass":
            depth = max(toward * point[across] for point in part.footprint.exterior.coords)
            faces.append(Surface("guard", patch, max(depth, front.get(part.floor_id, depth) + 1.5), part.code))
    for slab in slabs:
        faces.append(Surface("edge", box(*slab.bounds), front.get(slab.floor_id, 0.0) + 2, f"slab:{slab.floor_id}"))
    lowest = min((floor.floor_number for floor in floors), default=1)
    for beam in (geometry.get("ancillary_geometry") or {}).get("beams_v2") or []:
        if beam.get("floor_number") != lowest or not beam.get("depth_m") or beam.get("top_z_m") is None:
            continue
        ends = [(1000 * float(beam[f"{end}_x_m"]), 1000 * float(beam[f"{end}_y_m"])) for end in ("start", "end")]
        left, right = sorted(facade.project(point) for point in ends)
        top = 1000 * float(beam["top_z_m"])
        if right - left > 500:
            faces.append(Surface("edge", box(left, top - 1000 * float(beam["depth_m"]), right, top),
                                 max(toward * point[across] for point in ends) + 500 * float(beam["width_m"]),
                                 str(beam["id"])))
    # A7 and the 3D model derive a separate ring at the eaves, not at the storey beam elevation.
    if geometry.get("floors") and geometry.get("ancillary_geometry"):
        for tie in roof_tie_beams(dict(geometry)):
            start, end = tie["start_mm"], tie["end_mm"]
            footprint = LineString([start, end]).buffer(500 * tie["width_m"], cap_style="flat")
            if footprint.is_empty:
                continue
            corners = list(footprint.exterior.coords)
            stations = [facade.project((x, y)) for x, y in corners]
            face = box(min(stations), 1000 * tie["bottom_m"], max(stations), 1000 * tie["top_m"])
            faces.append(Surface("roof_tie", face, max(toward * p[across] for p in corners), tie["code"]))
    for label, depth, coverings, fascia in roofs:
        faces.extend(Surface("roof", Polygon(ring).buffer(0), depth, label) for ring in coverings)
        faces.extend(Surface("fascia", Polygon(ring).buffer(0), depth + 1, label) for ring in fascia)
    nearest = max((face.depth for face in faces), default=0.0)
    faces.extend(Surface("wall", patch, nearest + 1, f"parapet:{part}") for part, patch in parapets)
    for wall in (scene or {}).get("gable_walls") or []:
        (ax, ay), (bx, by) = ([1000 * float(value) for value in wall[key]] for key in ("start_m", "end_m"))
        length = 1000 * float(wall["length_m"])
        base = 1000 * float(wall["z_bottom_m"])
        ring = [(facade.project((ax + (bx - ax) * 1000 * s / length, ay + (by - ay) * 1000 * s / length)), base + 1000 * z)
                for s, z in wall["profile_sz_m"]]
        ends_at = [toward * point[across] for point in ((ax, ay), (bx, by))]
        faces.append(Surface("gable", Polygon(ring).buffer(0), max(ends_at) + 500 * float(wall["thickness_m"]),
                             str(wall["id"])))
    for part in (scene or {}).get("entry_porch") or []:
        corners = _porch_ring(part)
        along = [facade.project(corner) for corner in corners]
        base = 1000 * float(part["z_bottom_m"])
        depth = max(toward * corner[across] for corner in corners)
        region: BaseGeometry = box(min(along), base, max(along), base + 1000 * float(part["height_m"]))
        if depth < nearest:
            # Behind the house: only what stands past its ends shows, not the part under the floor.
            region = region.difference(box(0, -1e6, facade.width_mm, min(floor.level_z_mm for floor in floors)))
        faces.append(Surface(_PORCH_FINISH.get(str(part.get("style_key")), "canopy"), region, depth, str(part["id"])))
    return [face for face in faces if face.region.area > 1]


def _porch_ring(part: Mapping[str, Any]) -> list[tuple[float, float]]:
    """Plan corners of one entry part, in order around it."""
    angle = math.radians(float(part["angle_deg"]))
    ux, uy = math.cos(angle), math.sin(angle)
    cx, cy = (1000 * float(value) for value in part["center_m"])
    w, d = 500 * float(part["width_m"]), 500 * float(part["depth_m"])
    return [(cx + ux * a * w - uy * b * d, cy + uy * a * w + ux * b * d) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _drainage(plane: Mapping[str, Any]) -> tuple[Mapping[str, Any], Mapping[str, Any]] | None:
    """Gutter layout and pipe network of a roof, or nothing when either was not designed."""
    properties = plane.get("properties") or {}
    layout, hydraulics = properties.get("drainage_layout"), properties.get("drainage_hydraulics")
    network = hydraulics.get("conveyance") if isinstance(hydraulics, Mapping) else None
    if not isinstance(layout, Mapping) or not isinstance(network, Mapping) or not network.get("run_paths"):
        return None
    return layout, network


def _pipe_segments(plane: Mapping[str, Any]) -> list[tuple[str, tuple[Any, Any], float]]:
    """Leader name, 3D ends and bore radius of every straight rainwater pipe."""
    drainage = _drainage(plane)
    if drainage is None:
        return []
    layout, network = drainage
    bore = {row["id"]: float(row["diameter_mm"]) / 2 for row in layout["outlets"]}
    following = {row["id"]: row.get("next_run_id") for row in network["runs"]}
    points = {row["id"]: row["points_mm"] for row in network["run_paths"]}
    segments: list[tuple[str, tuple[Any, Any], float]] = []
    for link in network["outlet_links"]:
        name, run = str(link["outlet_id"]).replace("DP-", "RW-", 1), link["run_id"]
        while run:
            segments.extend((name, ends, bore[link["outlet_id"]]) for ends in pairwise(points[run]))
            run = following[run]
    return segments


def drainage_surfaces(facade: ElevationFacade, plane: Mapping[str, Any], solved: Mapping[str, Any],
                      depth: float) -> list[Surface]:
    """Gutters and leaders of one roof whose own faces are drawn at ``depth``."""
    drainage = _drainage(plane)
    if drainage is None:
        return []
    layout, network = drainage
    toward, across, label = _toward(facade), 1 - facade.axis, str(plane.get("label") or "R")
    falls = {str(face["id"]): face["fall_direction_xy"] for face in solved["faces"]}
    owner = {flow["gutter_id"]: str(flow["roof_face_id"]) for flow in layout["flow_paths"]}
    levels = {row["id"]: row["endpoint_z_mm"] for row in network["gutter_grades"]}
    faces = []
    for gutter in layout["gutters"]:
        (left, z_left), (right, z_right) = sorted(
            (facade.project(point), float(z)) for point, z in zip(gutter["points_mm"], levels[gutter["id"]], strict=True))
        ring: BaseGeometry = Polygon([(left, z_left), (right, z_right), (right, z_right + INVERT_BELOW_LIP),
                                      (left, z_left + INVERT_BELOW_LIP)])
        if right - left < GUTTER_WIDTH:
            ring = box(left - GUTTER_WIDTH / 2, min(z_left, z_right), right + GUTTER_WIDTH / 2,
                       max(z_left, z_right) + INVERT_BELOW_LIP)
        # The roof is one layer here, so a gutter on its far side is the only one it hides.
        away = toward * falls[owner[gutter["id"]]][across] < -0.5
        behind = min(toward * point[across] for point in gutter["points_mm"])
        faces.append(Surface("gutter", ring, behind if away else depth + 2, f"{label}:{gutter['id']}"))
    for name, ends, radius in _pipe_segments(plane):
        line = LineString([(facade.project(point), point[2]) for point in ends])
        shape = line.buffer(radius, cap_style="flat") if line.length > 1 else Point(line.coords[0]).buffer(radius)
        faces.append(Surface("rain_pipe", shape, max(toward * point[across] for point in ends) + radius, f"{label}:{name}"))
    return faces


def rain_pipe_clashes(planes: Iterable[Mapping[str, Any]], scene: Mapping[str, Any] | None) -> list[str]:
    """Leaders that would pass through the entry canopy, its post, the landing or the steps."""
    parts = [(Polygon(_porch_ring(part)), 1000 * float(part["z_bottom_m"]),
              1000 * (float(part["z_bottom_m"]) + float(part["height_m"]))) for part in (scene or {}).get("entry_porch") or []]
    found = set()
    for plane in planes:
        for name, (start, end), radius in _pipe_segments(plane):
            for ring, low, high in parts:
                z0, z1 = start[2], end[2]
                if min(z0, z1) >= high or max(z0, z1) <= low:
                    continue
                cuts = [0.0, 1.0] if z0 == z1 else sorted(min(1.0, max(0.0, (z - z0) / (z1 - z0))) for z in (low, high))
                run = LineString([[start[i] + (end[i] - start[i]) * t for i in (0, 1)] for t in cuts])
                if run.distance(ring) < radius:
                    found.add(f"{name} ({plane.get('label') or 'R'})")
    return sorted(found)


def _exposed_run_mm(planes: Iterable[Mapping[str, Any]], ground_mm: float) -> float:
    """Longest plan length over which a leader's last run to its pit lies above the ground."""
    longest = 0.0
    last = {(id(plane), name): ends for plane in planes for name, ends, _radius in _pipe_segments(plane)}
    for start, end in last.values():
        share = min(1.0, max(0.0, (start[2] - ground_mm) / (start[2] - end[2]))) if start[2] > end[2] else 0.0
        longest = max(longest, share * math.dist(start[:2], end[:2]))
    return longest


def ground_level(scene: Mapping[str, Any] | None) -> float:
    """Site ground of the 3D model: its frozen level, else the underside of the entry steps, otherwise the datum."""
    if (scene or {}).get("ground_level_m") is not None:
        return round(1000 * float((scene or {})["ground_level_m"]), 1)
    return min([0.0, *(1000 * float(part["z_bottom_m"]) for part in (scene or {}).get("entry_porch") or [])])


def _nearest_first(face: Surface) -> tuple[float, bool, str]:
    """A ring beam is cast in the wall below it, so it shows where both faces are flush. Ids must not decide that."""
    return -round(face.depth, 1), face.finish != "roof_tie", face.source


def visible_surfaces(faces: Iterable[Surface], ground_mm: float) -> list[Surface]:
    """Cut away what the ground and nearer faces cover. Only an open area lets the faces behind it show."""
    result: list[Surface] = []
    covered: BaseGeometry = box(-1e6, -1e6, 1e6, ground_mm)
    for face in sorted(faces, key=_nearest_first):
        region = face.region.difference(covered)
        if region.area > 1:
            result.append(Surface(face.finish, region, face.depth, face.source))
        if face.finish != VOID:
            covered = covered.union(face.region)
    return result


def finish_areas(faces: Iterable[Surface]) -> dict[str, float]:
    areas: dict[str, float] = {}
    for face in faces:
        areas[face.finish] = areas.get(face.finish, 0.0) + face.region.area / 1e6
    return {key: round(value, 3) for key, value in areas.items()}


def opening_rows(
    facade: ElevationFacade, floors: Sequence[DXFFloorInput],
    faces: Iterable[Surface], numbers: Mapping[str, tuple[str, str]],
) -> list[dict[str, Any]]:
    """Openings that one side shows, in number order, with levels from the datum and how much of the head is hidden."""
    seen: dict[str, float] = {}
    for face in faces:
        if face.finish in {"door", "window", VOID}:
            seen[face.source] = max(seen.get(face.source, -math.inf), face.region.bounds[3])
    rows = []
    for floor in floors:
        walls = {str(wall["id"]): wall for wall in floor.wall_segments}
        for opening in floor.openings:
            key = str(opening["id"])
            if key not in numbers or key not in seen:
                continue
            wall = walls[str(opening["host_wall_segment_id"])]
            left, bottom, right, top = _aperture(facade, floor, wall, opening)
            hinge = None
            if str(opening.get("swing_side") or "") in {"left", "right"}:
                first, second = opening_endpoints(wall, opening)
                hinge = facade.project(second if opening["swing_side"] == "right" else first)
            rows.append({
                "id": key, "number": numbers[key][0], "mark": numbers[key][1], "floor": floor.floor_number,
                "type": str(opening.get("opening_type") or ""), "subtype": str(opening.get("opening_subtype") or ""),
                "left_mm": left, "right_mm": right, "bottom_mm": bottom, "top_mm": top, "hinge_mm": hinge,
                "recessed": str(opening.get("host_wall_segment_id")) not in facade.wall_regions,
                "head_hidden_mm": round(max(0.0, top - seen[key])),
                "opening": opening})
    return sorted(rows, key=lambda row: row["number"])


def level_marks(
    floors: Sequence[DXFFloorInput], roof_models: Iterable[tuple[Mapping[str, Any], Mapping[str, Any]]], ground_mm: float,
) -> list[dict[str, Any]]:
    """Ground, floors, fascia undersides, eaves and ridges. Equal levels share one mark."""
    found: dict[tuple[str, int], list[str]] = {("ดินอ้างอิง", round(ground_mm)): []}
    for floor in floors:
        found[(f"พื้นชั้น {floor.floor_number}", round(floor.level_z_mm))] = []
    for plane, solved in roof_models:
        label = str(plane.get("label") or "R")
        eave, ridge = (round(float(solved[key])) for key in ("eave_elevation_mm", "ridge_elevation_mm"))
        drop = ((plane.get("properties") or {}).get("edge_trim") or {}).get("fascia_drop_mm")
        for name, level in (("ท้องเชิงชาย", eave - round(float(drop)) if drop else None), ("ชายคา", eave), ("สัน", ridge)):
            if level is not None:
                found.setdefault((name, level), []).append(label)
    return [{"name": f"{name} {', '.join(labels)}".strip(), "level_mm": level}
            for (name, level), labels in sorted(found.items(), key=lambda item: item[0][1])]


def grid_positions(source: GeneratorInput, facade: ElevationFacade) -> list[tuple[str, float]]:
    spec = source.spec_json if isinstance(source.spec_json, dict) else {}
    ancillary = (spec.get("architecture_geometry") or {}).get("ancillary_geometry") or {}
    result = []
    for grid in ancillary.get("structural_grids_v2") or ancillary.get("structural_grids") or []:
        if str(grid.get("axis_direction") or "").upper() == "XY"[facade.axis] and grid.get("position_m") is not None:
            at = 1000 * float(grid["position_m"])
            if -500 <= facade.project((at, at)) <= facade.width_mm + 500:
                result.append((str(grid.get("axis_label") or ""), facade.project((at, at))))
    return sorted(result, key=lambda row: row[1])


class _View:
    def __init__(self, canvas: pdf_canvas.Canvas, origin: tuple[float, float], scale: int) -> None:
        self.c, self.origin, self.scale = canvas, origin, scale
        self.taken: list[BaseGeometry] = []

    def at(self, u: float, z: float) -> tuple[float, float]:
        return self.origin[0] + u / self.scale, self.origin[1] + z / self.scale

    def model(self, x: float, y: float) -> tuple[float, float]:
        return (x - self.origin[0]) * self.scale, (y - self.origin[1]) * self.scale

    def blocked(self) -> BaseGeometry:
        """Tags drawn so far, in facade millimetres."""
        return unary_union([box(*self.model(*tag.bounds[:2]), *self.model(*tag.bounds[2:])) for tag in self.taken])

    def line(self, *points: tuple[float, float]) -> None:
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            self.c.line(ax * mm, ay * mm, bx * mm, by * mm)

    def text(self, x: float, y: float, value: str, *, bold: bool = False, size: float = TEXT_MM, align: str = "left",
             colour: Any = INK_PRIMARY) -> None:
        self.c.setFont(get_pdf_font_name(bold=bold), size * mm)
        self.c.setFillColor(colour)
        draw = {"left": self.c.drawString, "right": self.c.drawRightString, "centre": self.c.drawCentredString}[align]
        draw(x * mm, y * mm, value)

    def region(self, region: BaseGeometry, tint: Any) -> None:
        self.c.setFillColor(tint)
        for part in get_parts(region):
            if part.geom_type != "Polygon" or part.area <= 1:
                continue
            path = self.c.beginPath()
            for ring in (part.exterior, *part.interiors):
                points = [self.at(*point) for point in ring.coords]
                path.moveTo(points[0][0] * mm, points[0][1] * mm)
                for x, y in points[1:]:
                    path.lineTo(x * mm, y * mm)
                path.close()
            self.c.drawPath(path, stroke=1, fill=1, fillMode=0)

    def tag(self, x: float, y: float, value: str, *, sides: int = 0, radius: float = 3.4, colour: Any = INK_PRIMARY) -> None:
        self.c.setFillColor(white)
        self.c.setStrokeColor(colour)
        self.c.setLineWidth(0.25 * mm)
        if sides:
            path = self.c.beginPath()
            for i in range(sides):
                px = (x + radius * math.cos(2 * math.pi * i / sides)) * mm
                py = (y + radius * 0.86 * math.sin(2 * math.pi * i / sides)) * mm
                (path.lineTo if i else path.moveTo)(px, py)
            path.close()
            self.c.drawPath(path, stroke=1, fill=1)
        else:
            self.c.circle(x * mm, y * mm, radius * mm, stroke=1, fill=1)
        self.text(x, y - TEXT_MM * 0.33, value, bold=True, align="centre", colour=colour)
        self.taken.append(box(x - radius, y - radius, x + radius, y + radius))


def _joinery(view: _View, row: Mapping[str, Any], shown: BaseGeometry) -> None:
    """Frame and panes, then how it opens: arrows for a slide, broken lines that meet at the hinge."""
    c = view.c
    left, bottom, right, top = (row[key] for key in ("left_mm", "bottom_mm", "right_mm", "top_mm"))
    detail = opening_facade_detail(row["opening"], (left, bottom, right, top))
    c.saveState()
    c.setStrokeColor(INK_SECONDARY)
    c.setLineWidth(0.13 * mm)
    path = c.beginPath()
    for part in get_parts(shown):
        if part.geom_type == "Polygon":
            points = [view.at(*point) for point in part.exterior.coords]
            path.moveTo(points[0][0] * mm, points[0][1] * mm)
            for x, y in points[1:]:
                path.lineTo(x * mm, y * mm)
            path.close()
    c.clipPath(path, stroke=0, fill=0)
    if row["subtype"] == "fixed_circular_infill":
        if detail is not None:
            radius = min(right - left, top - bottom) / 2 - float(detail.profile["frame_face_mm"])
            x, y = view.at((left + right) / 2, (bottom + top) / 2)
            c.circle(x * mm, y * mm, radius / view.scale * mm, stroke=1, fill=0)
    elif detail is not None:
        for marker, (x0, z0, x1, z1) in detail.contours:
            (ax, ay), (bx, by) = view.at(x0, z0), view.at(x1, z1)
            c.rect(ax * mm, ay * mm, (bx - ax) * mm, (by - ay) * mm, stroke=1, fill=0)
            if marker == "ELEVATION_PANE" and "sliding" in row["subtype"] and bx - ax > 5:
                middle, y = (ax + bx) / 2, ay + min(3.0, (by - ay) * 0.2)
                view.line((middle - 2, y), (middle + 2, y))
                tip = 2 if (x0 + x1) / 2 < (left + right) / 2 else -2
                view.line((middle + tip * 0.5, y + 0.6), (middle + tip, y), (middle + tip * 0.5, y - 0.6))
    if row["hinge_mm"] is not None:
        latch = right if abs(row["hinge_mm"] - left) < abs(row["hinge_mm"] - right) else left
        c.setDash(1.6 * mm, 0.9 * mm)
        middle_z = (bottom + top) / 2
        view.line(view.at(latch, top), view.at(row["hinge_mm"], middle_z), view.at(latch, bottom))
    c.restoreState()


def _string(view: _View, y: float, stops: Sequence[float], label: str, drop: float) -> list[float]:
    """One dimension string in metres. Narrow parts carry their value under the line."""
    points = sorted({round(stop) for stop in stops})
    c = view.c
    c.setStrokeColor(INK_SECONDARY)
    c.setLineWidth(0.13 * mm)
    xs = [view.at(point, 0)[0] for point in points]
    view.line((xs[0], y), (xs[-1], y))
    for x in xs:
        view.line((x - 0.6, y - 0.6), (x + 0.6, y + 0.6))
        view.line((x, y), (x, y + drop))
    size, low = TEXT_MM, False
    for a, b, x0, x1 in zip(points, points[1:], xs, xs[1:]):
        value = f"{(b - a) / 1000:.2f}"
        low = stringWidth(value, get_pdf_font_name(), size * mm) > (x1 - x0 - 0.6) * mm and not low
        view.text((x0 + x1) / 2, y - 2.5 if low else y + 0.7, value, size=size, align="centre")
    view.text(xs[0] - 4, y - 0.8, label, size=size, align="right", colour=INK_SECONDARY)
    return [(b - a) / 1000 for a, b in zip(points, points[1:])]


def _levels(view: _View, marks: Sequence[Mapping[str, Any]], edge: float) -> None:
    c = view.c
    last = -math.inf
    for mark in marks:
        y = view.at(0, mark["level_mm"])[1]
        shown = max(y, last + 4.0)
        last = shown
        c.setStrokeColor(INK_SECONDARY)
        c.setLineWidth(0.13 * mm)
        view.line((edge + 2, y), (edge + 13, y), (edge + 16, shown), (edge + 18, shown))
        view.text(edge + 19, shown - 0.9, f"{mark['name']}  {mark['level_mm'] / 1000:+.3f}")
    names = ("ดิน", "พื้น", "ชายคา", "สัน")
    main = sorted({mark["level_mm"] for mark in marks if mark["name"].startswith(names)})
    kept: list[float] = []
    for level in main:
        # Two roofs with nearly equal levels leave no room for a value between them.
        if not kept or level - kept[-1] >= 120:
            kept.append(level)
    x = edge + 8
    ys = [view.at(0, level)[1] for level in kept]
    if len(kept) < 2:
        return
    view.line((x, ys[0]), (x, ys[-1]))
    for y in ys:
        view.line((x - 0.6, y - 0.6), (x + 0.6, y + 0.6))
    for low, high, y0, y1 in zip(kept, kept[1:], ys, ys[1:]):
        if y1 - y0 < 8:
            continue
        c.saveState()
        c.translate((x - 0.8) * mm, (y0 + y1) / 2 * mm)
        c.rotate(90)
        view.text(0, 0, f"{(high - low) / 1000:.3f}", align="centre")
        c.restoreState()


def _leader(view: _View, *points: tuple[float, float]) -> None:
    view.c.setStrokeColor(ACCENT_NAVY)
    view.c.setFillColor(ACCENT_NAVY)
    view.c.setLineWidth(0.15 * mm)
    view.line(*points)
    view.c.circle(points[-1][0] * mm, points[-1][1] * mm, 0.5 * mm, stroke=0, fill=1)


def _finish_tags(view: _View, faces: Sequence[Surface], left: float, right: float) -> dict[str, int]:
    """Name each finish on its own face. A face too small for the tag gets a leader to the nearer margin."""
    count: dict[str, int] = {}
    queue: list[tuple[float, float, bool, str]] = []
    radius = 3.4 * view.scale
    for key, finish in FINISHES.items():
        whole = unary_union([face.region for face in faces if face.finish == key])
        parts = sorted((part for part in get_parts(whole) if part.geom_type == "Polygon" and part.area > 1),
                       key=lambda part: -part.area)
        if not parts:
            continue
        for part in parts[:1 if key in {"window", "door"} else 2]:
            blocked = view.blocked()
            open_part = max((p for p in get_parts(part.difference(blocked)) if p.geom_type == "Polygon"),
                            key=lambda p: p.area, default=None)
            spot = polylabel(open_part, tolerance=20) if open_part is not None and open_part.area > radius**2 else None
            if spot is not None and open_part is not None and open_part.boundary.distance(spot) > radius * 1.1:
                view.tag(*view.at(spot.x, spot.y), finish.code)
                count[key] = count.get(key, 0) + 1
            elif key not in count and all(row[3] != key for row in queue):
                x0, z0, x1, z1 = part.bounds
                on_right = 2 * view.at((x0 + x1) / 2, 0)[0] > left + right
                reach = 8 * view.scale
                near = part.intersection(box(max(x0, x1 - reach) if on_right else x0, z0,
                                             x1 if on_right else min(x1, x0 + reach), z1))
                anchor = (near if near.area > 1 else part).representative_point()
                queue.append((*view.at(anchor.x, anchor.y), on_right, key))
    busy = unary_union([face.region for face in faces if face.finish in {"window", "door", VOID}])
    base = view.at(0, min(face.region.bounds[1] for face in faces))[1] if faces else 0.0
    margin: list[tuple[float, float, bool, str]] = []
    for x, y, on_right, key in queue:
        leader = LineString([(x, y), (right + 6 if on_right else left - 6, y)])
        openings = LineString([view.model(*point) for point in leader.coords]).intersection(busy)
        if key in {"window", "door"}:
            openings = LineString()
        crossed = any(area.intersects(leader) for area in view.taken) or openings.length > radius
        # A leader that would run over an opening or a number stays short, beside the part itself.
        spot_at = next((
            (x + dx, y + dy) for dx, dy in (
                (9, 5), (-9, 5), (9, -5), (-9, -5), (13, 8), (-13, 8), (0, 11), (0, -11), (0, 14), (0, -14))
            if y + dy - 4 > base and not any(area.intersects(Point(x + dx, y + dy).buffer(4)) for area in view.taken)
            and not Point(*view.model(x + dx, y + dy)).buffer(radius * 1.1).intersects(busy)), None) if crossed else None
        if spot_at is None:
            margin.append((x, y, on_right, key))
            continue
        _leader(view, spot_at, (x, y))
        view.tag(*spot_at, FINISHES[key].code)
        count[key] = 1
    for on_right in (False, True):
        edge, out = (right, 1) if on_right else (left, -1)
        last = -math.inf
        for x, y, _side, key in sorted((row for row in margin if row[2] == on_right), key=lambda row: row[1]):
            shown = max(y, last + 7.4)
            last = shown
            _leader(view, (edge + 6 * out, shown), (edge + 3 * out, shown), (x, y))
            view.tag(edge + 9.4 * out, shown, FINISHES[key].code)
            count[key] = 1
    return count


def _leader_names(view: _View, faces: Sequence[Surface], base: float, several_roofs: bool) -> list[str]:
    """Name each rainwater leader whose foot shows, under the ground line. Neighbours share one line of text."""
    feet: dict[str, tuple[float, float]] = {}
    for face in faces:
        low = face.region.bounds
        if face.finish == "rain_pipe" and view.at(0, low[1])[1] - base < 300 / view.scale:
            if face.source not in feet or low[1] < feet[face.source][0]:
                feet[face.source] = low[1], view.at((low[0] + low[2]) / 2, 0)[0]
    groups: list[tuple[float, list[str]]] = []
    for source, (_low, x) in sorted(feet.items(), key=lambda row: row[1][1]):
        roof, name = source.rsplit(":", 1)
        text = f"{name} {roof.split('-')[0]}" if several_roofs else name
        if groups and x - groups[-1][0] < 16:
            groups[-1][1].append(text)
        else:
            groups.append((x, [text]))
    for x, names in groups:
        view.text(x, base - 5, ", ".join(names), align="centre", size=2.3, colour=ACCENT_NAVY)
    return sorted(feet)


def _tables(
    canvas: pdf_canvas.Canvas, card: tuple[float, float, float, float], areas: Mapping[str, float],
    roof_names: Sequence[str], roof_codes: Sequence[str], rows: Sequence[Mapping[str, Any]], notes: Sequence[str],
) -> None:
    """Finishes on the left, openings of this side on the right, in the space of the notes card."""
    x0, y0, width, height = (value / mm for value in card)
    view = _View(canvas, (0, 0), 1)
    step, top = 4.45, y0 + height - 5
    split = x0 + 128
    used = [key for key in FINISHES if areas.get(key)]
    view.text(x0 + 3, top, "วัสดุด้านนี้ (พื้นที่ที่เห็นในรูปด้าน ไม่ใช่ปริมาณสั่งของ)", bold=True, size=3.0, colour=ACCENT_NAVY)
    material_step = min(step, (height - 8) / (len(used) + 0.15))
    for index, key in enumerate(used):
        finish, y = FINISHES[key], top - material_step * (index + 1.15)
        name, code = finish.name, finish.reference
        if key == "roof":
            name = f"หลังคา{' / '.join(roof_names)}" if roof_names else name
            code = " / ".join(roof_codes) or code
        canvas.setFillColor(finish.tint)
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.4)
        canvas.rect((x0 + 3) * mm, (y - 0.7) * mm, 5 * mm, 3.1 * mm, stroke=1, fill=1)
        view.text(x0 + 10, y, finish.code, bold=True)
        view.text(x0 + 18, y, name)
        view.text(x0 + 100, y, f"{areas[key]:.2f} ม²", align="right")
        view.text(x0 + 103, y, code, colour=STATUS_PRELIM_FG if code == "รอยืนยันราคา" else INK_SECONDARY)
    canvas.setStrokeColor(BORDER_SUBTLE)
    canvas.line((split + 1) * mm, (y0 + 3) * mm, (split + 1) * mm, (y0 + height - 3) * mm)
    view.text(split + 4, top, "ช่องเปิดด้านนี้ (ระดับเทียบ ±0.000 หน่วย ม.)", bold=True, size=3.0, colour=ACCENT_NAVY)
    columns = ((4, "เลข", "left"), (18, "แบบ", "left"), (46, "กว้าง×สูง", "right"), (64, "ขอบล่าง", "right"),
               (81, "หัวช่อง", "right"), (113, "หมายเหตุ", "right"))
    y = top - step * 1.15
    for offset, title, align in columns:
        view.text(split + offset, y, title, bold=True, align=align, colour=INK_SECONDARY)
    room = int((y - y0 - 3 - step * len(notes)) / step)
    shown = list(rows[:room if len(rows) <= room else room - 1])
    for row in shown:
        y -= step
        hidden = "อยู่ด้านใน" if row["recessed"] else f"ชายคาบัง {row['head_hidden_mm'] / 1000:.2f}" if row["head_hidden_mm"] >= 5 else "-"
        size = f"{(row['right_mm'] - row['left_mm']) / 1000:.2f}×{(row['top_mm'] - row['bottom_mm']) / 1000:.2f}"
        for (offset, _title, align), value in zip(columns, (
                row["number"], row["mark"], size, f"{row['bottom_mm'] / 1000:+.3f}", f"{row['top_mm'] / 1000:+.3f}", hidden),
                strict=True):
            view.text(split + offset, y, value, align=align)
    if len(shown) < len(rows):
        y -= step
        view.text(split + 4, y, f"อีก {len(rows) - len(shown)} ช่อง ดูตาราง A3, A4 และ A-11")
    for index, note in enumerate(reversed(notes)):
        view.text(split + 4, y0 + 2.5 + step * index, note, colour=STATUS_PRELIM_FG)


def draw_material_view(
    canvas: pdf_canvas.Canvas, source: GeneratorInput, floors: Sequence[DXFFloorInput], facade: ElevationFacade,
    shown: Sequence[Surface], rows: Sequence[Mapping[str, Any]],
    roof_models: Sequence[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *, ground: float, scene: Mapping[str, Any] | None,
    frame: Callable[[int, Callable[[tuple[float, float, float, float]], None]], None],
    grid_bubbles: Callable[[float, float, float, float, int], None],
) -> dict[str, Any]:
    """Draw the visible faces of one side. ``frame`` prints the sheet around it and hands the notes card to the tables."""
    lowest = min(floor.level_z_mm for floor in floors)
    bounds = [face.region.bounds for face in shown] or [(0.0, lowest, facade.width_mm, lowest + 1)]
    low_x, high_x = min(0.0, *(b[0] for b in bounds)), max(facade.width_mm, *(b[2] for b in bounds))
    high_z = max(b[3] for b in bounds)
    scale = next((s for s in SCALES if (high_x - low_x) / s <= _WIDTH and (high_z - ground) / s <= _HEIGHT), None)
    if scale is None:
        raise ValueError("Material elevation exceeds the supported sheet scales")
    view = _View(canvas, (_LEFT + (_WIDTH - (high_x - low_x) / scale) / 2 - low_x / scale,
                          _GROUND_Y + (_HEIGHT - (high_z - ground) / scale) / 2 - ground / scale), scale)
    areas = finish_areas(shown)
    materials = [_ROOF_MATERIAL.get(str(plane.get("material") or "").strip().lower(), (str(plane.get("material") or "-"), "-"))
                 for plane, _solved in roof_models]
    # The slab runs a little past the beam at both ends, which is not a gap to close.
    under = box(300, ground, facade.width_mm - 300, max(lowest, ground + 1)).difference(
        unary_union([face.region for face in shown]))
    open_mm = max((part.bounds[3] - part.bounds[1] for part in get_parts(under) if part.area > 1000), default=0.0)
    gap_note = [f"ใต้คานชั้นล่างเปิดโล่งสูงสุด {open_mm / 1000:.2f} ม. ยังไม่มีแบบปิดข้าง"] if open_mm >= 10 else []
    notes = [*gap_note, *([] if scene is not None else ["ไม่มีข้อมูลทางเข้าและหน้าจั่วจากภาพ 3 มิติ"])]
    clashes = rain_pipe_clashes([plane for plane, _solved in roof_models], scene)
    if clashes:
        notes.append(f"ท่อน้ำฝน {', '.join(clashes)} ชนส่วนทางเข้า ต้องย้ายแนวก่อนใช้แบบ")
    exposed = _exposed_run_mm([plane for plane, _solved in roof_models], ground)
    if exposed >= 100:
        notes.append(f"ท่อน้ำฝนช่วงลงบ่อยังลอยเหนือดินยาวถึง {exposed / 1000:.2f} ม. รอระดับดินก่อนวางแนวฝัง")
    undrained = [str(plane.get("label") or "R") for plane, _solved in roof_models if _drainage(plane) is None]
    if undrained:
        notes.append(f"หลังคา {', '.join(undrained)} ยังไม่มีแนวรางและท่อน้ำฝน")
    if ground < -1:
        notes.append(f"ดินร่าง {ground / 1000:+.3f} ม. ใช้ค่าเดียวกับ A6 และ X3 ไม่ใช่ระดับรังวัด")
    frame(scale, lambda card: _tables(canvas, card, areas, list(dict.fromkeys(m[0] for m in materials)),
                                      list(dict.fromkeys(m[1] for m in materials)), rows, notes))
    canvas.saveState()
    left, right = view.at(low_x, 0)[0], view.at(high_x, 0)[0]
    base = view.at(0, ground)[1]
    canvas.setStrokeColor(INK_SECONDARY)
    canvas.setLineWidth(0.35 * mm)
    view.line((left - 8, base), (right + 4, base))
    canvas.setLineWidth(0.11 * mm)
    x = left - 6
    while x < right + 4:
        view.line((x, base), (x - 1.6, base - 1.8))
        x += 3.2
    canvas.setStrokeColor(INK_SECONDARY)
    canvas.setLineWidth(0.18 * mm)
    for finish in dict.fromkeys(face.finish for face in shown if face.finish != VOID):
        view.region(unary_union([face.region for face in shown if face.finish == finish]), FINISHES[finish].tint)
    by_source: dict[str, BaseGeometry] = {}
    for face in shown:
        if face.finish in {"door", "window", VOID}:
            by_source[face.source] = by_source.get(face.source, Polygon()).union(face.region)
    inside = unary_union([face.region for face in shown if face.finish == "recess"]).buffer(-1)
    for row in rows:
        region = by_source.get(row["id"])
        if region is None:
            continue
        _joinery(view, row, region)
        if row["type"] in {"door", "window"} or region.intersects(inside):
            continue
        # Nothing stands behind this area: one sees right through the house.
        x0, z0, x1, z1 = region.bounds
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.13 * mm)
        view.line(view.at(x0, z0), view.at(x1, z1))
        view.line(view.at(x0, z1), view.at(x1, z0))
    leaves = unary_union([face.region for face in shown if face.finish in {"door", "window"}])
    for row in sorted(rows, key=lambda row: row["type"] not in {"door", "window"}):
        region = by_source.get(row["id"])
        if region is None:
            continue
        if row["type"] not in {"door", "window"}:
            blocked = leaves.union(view.blocked())
            clear = max((p for p in get_parts(region.difference(blocked)) if p.geom_type == "Polygon"),
                        key=lambda p: p.area, default=None)
            spot = polylabel(clear, tolerance=20) if clear is not None else region.representative_point()
            x, y = view.at(spot.x, spot.y)
            view.tag(x, y, row["number"], radius=4.6)
            view.text(x, y - 8, "โล่ง", align="centre", colour=INK_SECONDARY)
            view.taken.append(box(x - 5, y - 9, x + 5, y - 5))
            continue
        x0, z0, x1, z1 = region.bounds
        (ax, ay), (bx, by) = view.at(x0, z0), view.at(x1, z1)
        spots = [((ax + bx) / 2, (ay + by) / 2), ((ax + bx) / 2, ay - 5), ((ax + bx) / 2, by + 5), (ax - 5.4, (ay + by) / 2),
                 (bx + 5.4, (ay + by) / 2)]
        narrow = {"window": min(bx - ax, by - ay) < 14, "door": bx - ax < 10}
        if narrow.get(row["type"], False):
            spots = [*spots[1:], spots[0]]
        x, y = next((s for s in spots if not any(area.intersects(box(s[0] - 4.6, s[1] - 4, s[0] + 4.6, s[1] + 4))
                                                 for area in view.taken)), spots[0])
        view.tag(x, y, row["number"], sides=6 if row["type"] == "window" else 0, radius=4.6,
                 colour=ACCENT_NAVY if row["type"] == "window" else INK_PRIMARY)
    tags = _finish_tags(view, shown, left, right)
    marks = level_marks(floors, roof_models, ground)
    _levels(view, marks, right + 14)
    strings: dict[str, list[float]] = {}
    leaders = _leader_names(view, shown, base, len(roof_models) > 1)
    y = base - (11.0 if leaders else 8.0)
    drop = 1.5
    grids = grid_positions(source, facade)
    fronts = [row for row in rows if not row["recessed"]]
    for floor in sorted({row["floor"] for row in fronts}):
        stops = [0.0, facade.width_mm]
        for row in fronts:
            if row["floor"] == floor:
                stops.extend((row["left_mm"], row["right_mm"]))
        strings[f"floor_{floor}"] = _string(view, y, stops, f"ช่องเปิดชั้น {floor}", drop)
        y -= 6.4
    if len(grids) > 1:
        strings["grid"] = _string(view, y, [at for _label, at in grids], "แนวเสา", drop)
        y -= 6.4
    # Overhangs are those of the house. Gutters and leaders reach further and are not part of them.
    body = [face.region.bounds for face in shown if face.finish not in {"gutter", "rain_pipe"}]
    reach = [min(0.0, *(b[0] for b in body)), max(facade.width_mm, *(b[2] for b in body))] if body else []
    strings["overall"] = _string(view, y, [0.0, facade.width_mm, *reach], "รวมและส่วนยื่น", drop)
    grid_bubbles(view.origin[0], view.origin[1], ground, high_z, scale)
    canvas.restoreState()
    return {
        "direction": facade.direction, "scale_denominator": scale, "ground_mm": round(ground),
        "visible_area_m2": areas, "finish_tags": tags, "levels": marks, "strings_m": strings,
        "visible_roof_ties": sorted({face.source for face in shown if face.finish == "roof_tie"}),
        "open_below_mm": round(open_mm), "rain_leaders": leaders, "rain_pipe_clashes": clashes,
        "rain_run_above_ground_mm": round(exposed),
        "grid": [label for label, _at in grids],
        "hull_mm": [round(value) for value in MultiPoint([(b[i], b[i + 1]) for b in bounds for i in (0, 2)]).bounds],
        "openings": [{key: value for key, value in row.items() if key != "opening"} for row in rows],
    }
