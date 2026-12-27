"""Independent source-to-ink oracle; no generator geometry/selection helpers."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from io import StringIO
import json
import math
from typing import Any

import ezdxf
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize_full, unary_union

from tests.helpers.cad_archive_readback import read_bundle

TOL = 0.001  # Millimetres; floating-point serialization only, not a paper clearance.
PLAN_KINDS = {"floor_plan", "lighting_rcp", "power_plan", "sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}


def tags(entity: Any) -> dict[str, str]:
    values = [str(t.value) for t in entity.get_xdata("SCAFFOLD") if t.code == 1000] if entity.has_xdata("SCAFFOLD") else []
    result = {}
    for value in values:
        if "=" in value:
            key, text = value.split("=", 1)
            if ("WALL" in values or "OPENING" in values) and key in {"wall_id", "opening_id", "host_wall_id", "room_id", "adjacent_wall_id", "cad_sheet_id", "floor_scope", "coordinate_frame"}:
                assert key not in result or result[key] == text, f"PLAN_XDATA_CONFLICT:{entity.dxf.handle}:{key}"
            result[key] = text
        else:
            result[value] = ""
    return result


def _point(point: Any) -> tuple[float, float]:
    result = (float(point[0]), float(point[1]))
    assert all(math.isfinite(v) for v in result), f"PLAN_NONFINITE:{result}"
    return result


def _basis(wall: dict) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float], float, float]:
    start = _point((wall["start_x_mm"], wall["start_y_mm"]))
    end = _point((wall["end_x_mm"], wall["end_y_mm"]))
    length = math.dist(start, end)
    thickness = float(wall["thickness_mm"])
    assert length > TOL and math.isfinite(thickness) and thickness > 0, f"PLAN_SOURCE_WALL_INVALID:{wall['id']}"
    along = ((end[0]-start[0])/length, (end[1]-start[1])/length)
    return start, along, (-along[1], along[0]), length, thickness


def _local(wall: dict, distance: float, normal: float = 0.) -> tuple[float, float]:
    start, along, across, _, _ = _basis(wall)
    return (start[0]+along[0]*distance+across[0]*normal, start[1]+along[1]*distance+across[1]*normal)


def _aperture(opening: dict, walls: dict) -> tuple[tuple[float, float], tuple[float, float]]:
    identity = str(opening["host_wall_segment_id"])
    assert identity in walls, f"PLAN_OPENING_HOST_MISSING:{opening['id']}:{identity}"
    wall = walls[identity]
    _, _, _, length, _ = _basis(wall)
    offset, width = float(opening["position_along_wall_mm"]), float(opening["width_mm"])
    assert all(math.isfinite(v) for v in (offset, width)) and offset >= 0 and width > 0 and offset+width <= length+TOL, f"PLAN_OPENING_SOURCE_SPAN:{opening['id']}"
    return _local(wall, offset), _local(wall, offset+width)


def _material(wall: dict, walls: dict, openings: list[dict]) -> Any:
    """Boolean material subtraction is independent of producer interval merging."""
    start, along, _, length, thickness = _basis(wall)
    region = Polygon([_local(wall, 0, -thickness/2), _local(wall, length, -thickness/2),
                      _local(wall, length, thickness/2), _local(wall, 0, thickness/2)])
    apertures = []
    for opening in openings:
        host = walls[str(opening["host_wall_segment_id"])]
        if str(wall["id"]) not in {str(host["id"]), str(host.get("adjacent_wall_segment_id") or "")}:
            continue
        endpoints = _aperture(opening, walls)
        distances = sorted((p[0]-start[0])*along[0]+(p[1]-start[1])*along[1] for p in endpoints)
        lo, hi = max(0., distances[0]), min(length, distances[1])
        if hi <= lo:
            continue  # A shared partial wall need not extend as far as this aperture.
        apertures.append(Polygon([_local(wall, lo, -thickness), _local(wall, hi, -thickness),
                                 _local(wall, hi, thickness), _local(wall, lo, thickness)]))
    return region.difference(unary_union(apertures)) if apertures else region


def _edges(region: Any) -> list[tuple]:
    polygons = [region] if region.geom_type == "Polygon" else list(region.geoms)
    return [(a, b) for poly in polygons for ring in [poly.exterior, *poly.interiors]
            for a, b in zip(list(ring.coords), list(ring.coords)[1:]) if math.dist(a, b) > TOL]


def _line_key(a: Any, b: Any) -> tuple:
    return ("LINE", *sorted((tuple(round(v, 3) for v in _point(a)), tuple(round(v, 3) for v in _point(b)))))


@dataclass
class PlanView:
    name: str
    sheet: str
    floor: dict
    entities: list
    rotation: float = 0.
    translation: tuple = (0., 0.)
    crop: Any = None
    focus_room: str | None = None

    @property
    def label(self) -> str:
        return f"{self.name}:{self.sheet}:F{self.floor['floor_number']}"

    def source_point(self, point: Any) -> tuple[float, float]:
        x, y = _point(point)
        x, y = x-self.translation[0], y-self.translation[1]
        angle = math.radians(self.rotation)
        return (x*math.cos(angle)-y*math.sin(angle), x*math.sin(angle)+y*math.cos(angle))


def plan_views(content: bytes, source: dict) -> list[PlanView]:
    bundle = read_bundle(content)
    manifest = json.loads(bundle["manifest.json"])
    proof = json.loads(bundle["proofs/drawing_set_model.json"])
    floors = {int(f["floor_number"]): f for f in source["dxf_composition"]["floors"]}
    persisted = {int(f["floor_number"]): f for f in proof["composition"]["floors"]}
    assert floors.keys() == persisted.keys(), "PLAN_SOURCE_FLOOR_INVENTORY"
    for number, floor in floors.items():
        for key in ("floor_id", "wall_segments", "openings"):
            expected, actual = floor[key], persisted[number][key]
            if isinstance(expected, list):
                assert len(expected) == len({row["id"] for row in expected}) == len(actual) == len({row["id"] for row in actual}), f"PLAN_SOURCE_DUPLICATE:F{number}:{key}"
                expected, actual = ({row["id"]: row for row in rows} for rows in (expected, actual))
            assert expected == actual, f"PLAN_SOURCE_PROOF_MISMATCH:F{number}:{key}"
    contract = json.loads(bundle["proofs/cad_package_contract.json"])
    bearing = float(contract["coordinate_system"]["building_rotation_deg"])
    assert contract["coordinate_system"]["units"] == "millimeters"
    views = []
    for row in manifest["floors"]:
        name = row["dxf_file"]
        doc = ezdxf.read(StringIO(bundle[name].decode("utf-8")))
        assert doc.units == 4, f"PLAN_UNITS:{name}"
        views.append(PlanView(name, "standalone", floors[int(row["floor_number"])], list(doc.modelspace())))
    for file in manifest["cad_package_contract"]["discipline_files"]:
        rows = [s for s in file["sheets"] if s["model_kind"] in PLAN_KINDS]
        if not rows:
            continue
        name = file["file_name"]
        doc = ezdxf.read(StringIO(bundle[name].decode("utf-8")))
        assert doc.units == 4, f"PLAN_UNITS:{name}"
        grouped = defaultdict(list)
        for entity in doc.modelspace():
            grouped[tags(entity).get("cad_sheet_id")].append(entity)
        for row in rows:
            number = int(row["floor_number"])
            view = PlanView(name, row["sheet_id"], floors[number], grouped[row["sheet_id"]],
                            bearing, tuple(row["presentation_bay_translation_mm"]))
            assert view.entities, f"PLAN_SHEET_MISSING:{view.label}"
            if row["viewport_crop"]:
                bounds = row["viewport_crop"]["bounds_mm"]
                assert len(bounds) == 4 and bounds[2] > bounds[0] and bounds[3] > bounds[1], f"PLAN_CROP_INVALID:{view.label}"
                corners = [(bounds[0], bounds[1]), (bounds[2], bounds[1]), (bounds[2], bounds[3]), (bounds[0], bounds[3])]
                view.crop = Polygon([view.source_point(p) for p in corners])
                if row["model_kind"] == "wet_room_detail":
                    view.focus_room = row["viewport_crop_source_id"]
            views.append(view)
    assert len(views) == len(manifest["floors"]) + sum(s["model_kind"] in PLAN_KINDS for f in contract["files"] for s in f["sheets"]), "PLAN_VIEW_INVENTORY"
    return views


def _wall_groups(view: PlanView) -> tuple[dict, dict, dict]:
    walls = {str(w["id"]): w for w in view.floor["wall_segments"]}
    assert len(walls) == len(view.floor["wall_segments"]) and walls, f"PLAN_WALL_SOURCE_INVENTORY:{view.label}"
    groups, aliases, shapes = {}, {}, {}
    for identity, wall in walls.items():
        _basis(wall)
        shape = _material(wall, walls, view.floor["openings"])
        key = (*_line_key((wall["start_x_mm"], wall["start_y_mm"]), (wall["end_x_mm"], wall["end_y_mm"])), round(wall["thickness_mm"], 3))
        owner = groups.setdefault(key, identity)
        aliases[identity] = owner
        if owner in shapes:
            assert shapes[owner].symmetric_difference(shape).area <= TOL*TOL, f"PLAN_SOURCE_ALIAS_GAPS:{view.label}:{identity}:{owner}"
        else:
            shapes[owner] = shape
    return walls, aliases, shapes


def _wall_ink(view: PlanView, walls: dict, aliases: dict) -> dict:
    actual = defaultdict(list)
    for entity in view.entities:
        data = tags(entity)
        if "WALL" not in data:
            continue
        identity = data.get("wall_id")
        assert identity in walls and aliases[identity] == identity, f"PLAN_WALL_ID:{view.label}:{identity}"
        wall = walls[identity]
        assert data.get("room_id") == str(wall["room_id"]), f"PLAN_WALL_ROOM:{view.label}:{identity}"
        assert data.get("adjacent_wall_id") == str(wall.get("adjacent_wall_segment_id") or ""), f"PLAN_WALL_ADJACENCY:{view.label}:{identity}"
        assert data.get("source_status") == str(wall.get("source_status") or wall.get("status") or "needs_data"), f"PLAN_WALL_STATUS:{view.label}:{identity}"
        assert entity.dxftype() == "LINE" and str(entity.dxf.layer).startswith("A-WALL"), f"PLAN_WALL_ENTITY:{view.label}:{identity}"
        if view.sheet != "standalone":
            assert (data.get("floor_scope") == f"F{view.floor['floor_number']}" and data.get("coordinate_frame") == "WCS"
                    and math.isclose(float(data["wcs_rotation_deg"]), view.rotation, abs_tol=1e-9)
                    and data.get("wcs_rotation_applied") == "true"), f"PLAN_WALL_FRAME:{view.label}:{identity}"
        a, b = view.source_point(entity.dxf.start), view.source_point(entity.dxf.end)
        assert abs(entity.dxf.start.z) <= TOL and abs(entity.dxf.end.z) <= TOL, f"PLAN_WALL_Z:{view.label}:{identity}"
        actual[identity].append((a, b))
    return actual


def verify_wall_faces(content: bytes, source: dict) -> dict:
    receipts = []
    for view in plan_views(content, source):
        walls, aliases, shapes = _wall_groups(view)
        actual = _wall_ink(view, walls, aliases)
        checked = 0
        for identity, region in shapes.items():
            expected = _edges(region)
            ink = actual.get(identity, [])
            if view.crop is None:
                assert Counter(_line_key(a, b) for a, b in ink) == Counter(_line_key(a, b) for a, b in expected), f"PLAN_WALL_FACES:{view.label}:{identity}"
            else:
                # A viewport clips context; do not create a physical endcap at its cut.
                want = unary_union([LineString(edge) for edge in expected]).intersection(view.crop)
                have = unary_union([LineString(edge) for edge in ink]).intersection(view.crop)
                missing = want.difference(have.buffer(TOL)).length
                extra = have.difference(want.buffer(TOL)).length
                assert missing <= TOL and extra <= TOL, f"PLAN_WALL_VISIBLE:{view.label}:{identity}:missing={missing}:extra={extra}"
                assert len(ink) == len({_line_key(a, b) for a, b in ink}), f"PLAN_WALL_DUPLICATE:{view.label}:{identity}"
            checked += len(ink)
        assert checked > 0, f"PLAN_WALL_INK_EMPTY:{view.label}"
        receipts.append({"view": view.label, "source_walls": len(walls), "physical_walls": len(shapes), "lines": checked, "cropped": view.crop is not None})
    return {"verdict": "PASS", "archive_sha256": sha256(content).hexdigest(), "views": receipts}


def verify_wall_regions(content: bytes, source: dict) -> dict:
    receipts = []
    for view in plan_views(content, source):
        if view.crop is not None:
            continue  # Open viewport cuts are covered by source-visible faces, not physical closure.
        walls, aliases, shapes = _wall_groups(view)
        ink = _wall_ink(view, walls, aliases)
        for identity, region in shapes.items():
            polygons, cuts, dangles, invalid = polygonize_full([LineString(edge) for edge in ink.get(identity, [])])
            assert cuts.is_empty and dangles.is_empty and invalid.is_empty, f"PLAN_WALL_OPEN_REGION:{view.label}:{identity}"
            actual = unary_union(list(polygons.geoms))
            delta = actual.symmetric_difference(region).area
            assert delta <= TOL*TOL, f"PLAN_WALL_REGION_SOURCE:{view.label}:{identity}:area_delta={delta}"
        exterior = {aliases[k] for k, wall in walls.items() if wall["is_exterior"]}
        assert exterior, f"PLAN_EXTERIOR_SOURCE_MISSING:{view.label}"
        receipts.append({"view": view.label, "regions": len(shapes), "exterior_walls": len(exterior)})
    assert receipts, "PLAN_FULL_REGION_VIEWS_MISSING"
    return {"verdict": "PASS", "archive_sha256": sha256(content).hexdigest(), "views": receipts}


def _arc_key(center: Any, radius: float, first: Any, last: Any, midpoint: Any) -> tuple:
    return ("ARC", tuple(round(v, 3) for v in _point(center)), round(radius, 3),
            *sorted(tuple(round(v, 3) for v in _point(p)) for p in (first, last)), tuple(round(v, 3) for v in _point(midpoint)))


def _opening_parts(opening: dict, walls: dict) -> list[tuple]:
    first, last = _aperture(opening, walls)
    host = walls[str(opening["host_wall_segment_id"])]
    _, _, normal, _, thickness = _basis(host)
    kind = opening["opening_type"]
    if kind == "window":
        return [_line_key((first[0]+normal[0]*d, first[1]+normal[1]*d), (last[0]+normal[0]*d, last[1]+normal[1]*d))
                for d in (-thickness/3, 0., thickness/3)]
    if kind == "opening":
        return [_line_key((p[0]-normal[0]*thickness/2, p[1]-normal[1]*thickness/2),
                          (p[0]+normal[0]*thickness/2, p[1]+normal[1]*thickness/2)) for p in (first, last)]
    assert kind == "door", f"PLAN_OPENING_TYPE_UNSUPPORTED:{opening['id']}:{kind}"
    parts = [_line_key(first, last)]
    side = str(opening.get("swing_side") or "").lower()
    direction = str(opening.get("swing_direction") or "").lower()
    if side not in {"left", "right"} or direction not in {"in", "out", "inward", "outward"}:
        return parts
    hinge, shut = (last, first) if side == "right" else (first, last)
    radius = float(opening["width_mm"])
    sign = -1 if direction in {"out", "outward"} else 1
    leaf = (hinge[0]+normal[0]*radius*sign, hinge[1]+normal[1]*radius*sign)
    midpoint = (hinge[0]+((shut[0]-hinge[0])+(leaf[0]-hinge[0]))/math.sqrt(2),
                hinge[1]+((shut[1]-hinge[1])+(leaf[1]-hinge[1]))/math.sqrt(2))
    return [*parts, _line_key(hinge, leaf), _arc_key(hinge, radius, shut, leaf, midpoint)]


def verify_opening_geometry(content: bytes, source: dict) -> dict:
    receipts = []
    for view in plan_views(content, source):
        walls = {str(w["id"]): w for w in view.floor["wall_segments"]}
        openings = {str(o["id"]): o for o in view.floor["openings"]}
        assert len(openings) == len(view.floor["openings"]) and openings, f"PLAN_OPENING_SOURCE_INVENTORY:{view.label}"
        actual = defaultdict(list)
        for entity in view.entities:
            data = tags(entity)
            if "OPENING" not in data:
                continue
            identity = data.get("opening_id")
            assert identity in openings, f"PLAN_OPENING_ID:{view.label}:{identity}"
            opening = openings[identity]
            assert data.get("host_wall_id") == str(opening["host_wall_segment_id"]), f"PLAN_OPENING_HOST:{view.label}:{identity}"
            assert data.get("room_id") == str(opening["room_id"]), f"PLAN_OPENING_ROOM:{view.label}:{identity}"
            assert data.get("source_status") == str(opening.get("source_status") or opening.get("status") or "needs_data"), f"PLAN_OPENING_STATUS:{view.label}:{identity}"
            if opening["opening_type"] == "door":
                backed = len(_opening_parts(opening, walls)) == 3
                assert data.get("swing_status") == ("source_backed" if backed else "needs_engineer_input"), f"PLAN_OPENING_SWING_STATUS:{view.label}:{identity}"
            layer = "A-WIND" if opening["opening_type"] == "window" else "A-DOOR"
            assert entity.dxf.layer == layer or entity.dxf.layer.startswith(layer+"-F"), f"PLAN_OPENING_LAYER:{view.label}:{identity}"
            if view.sheet != "standalone":
                assert (data.get("floor_scope") == f"F{view.floor['floor_number']}" and data.get("coordinate_frame") == "WCS"
                        and math.isclose(float(data["wcs_rotation_deg"]), view.rotation, abs_tol=1e-9)
                        and data.get("wcs_rotation_applied") == "true"), f"PLAN_OPENING_FRAME:{view.label}:{identity}"
            primitives = entity.virtual_entities() if entity.dxftype() == "INSERT" else [entity]
            for primitive in primitives:
                if primitive.dxftype() == "LINE":
                    assert abs(primitive.dxf.start.z) <= TOL and abs(primitive.dxf.end.z) <= TOL, f"PLAN_OPENING_Z:{view.label}:{identity}"
                    part = _line_key(view.source_point(primitive.dxf.start), view.source_point(primitive.dxf.end))
                else:
                    assert primitive.dxftype() == "ARC", f"PLAN_OPENING_ENTITY:{view.label}:{identity}"
                    assert abs(primitive.dxf.center.z) <= TOL and primitive.dxf.extrusion.isclose((0., 0., 1.)), f"PLAN_OPENING_Z:{view.label}:{identity}"
                    span = (primitive.dxf.end_angle-primitive.dxf.start_angle) % 360
                    center, radius = primitive.dxf.center, float(primitive.dxf.radius)
                    middle = math.radians(primitive.dxf.start_angle+span/2)
                    midpoint = (center.x+radius*math.cos(middle), center.y+radius*math.sin(middle))
                    part = _arc_key(view.source_point(center), radius, view.source_point(primitive.start_point), view.source_point(primitive.end_point), view.source_point(midpoint))
                actual[identity].append(part)
        for identity, opening in openings.items():
            expected = _opening_parts(opening, walls)
            have = actual.get(identity, [])
            if view.crop is None:
                required = expected
            else:
                # A symbol is one block, so a room detail holds it whole or not at all. A neighboring
                # symbol that passes the frame may be omitted. Complete symbols and connected doors may not.
                def bounds(part: tuple) -> Any:
                    points = part[1:] if part[0] == "LINE" else (*part[3:5], part[5], part[1])
                    return box(min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points))
                visible = [part for part in expected if view.crop.intersects(bounds(part))]
                connected = view.focus_room in {str(opening["room_id"]), str(opening.get("connects_to_room_id") or "")}
                complete = all(view.crop.buffer(TOL).covers(bounds(part)) for part in expected)
                required = visible if not view.focus_room or connected or complete else []
            counts = Counter(have)
            assert not counts-Counter(expected), f"PLAN_OPENING_GEOMETRY:{view.label}:{identity}:unexpected={list((counts-Counter(expected)).elements())}"
            assert not Counter(required)-counts, f"PLAN_OPENING_MISSING:{view.label}:{identity}:missing={list((Counter(required)-counts).elements())}"
        receipts.append({"view": view.label, "source_openings": len(openings), "drawn_openings": len(actual), "parts": sum(map(len, actual.values()))})
    return {"verdict": "PASS", "archive_sha256": sha256(content).hexdigest(), "views": receipts}
