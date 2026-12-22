"""Check each sanitary fixture against the product selected for that exact point.

The placement row of a Run may carry `properties.installation_evidence`. Nothing else counts as evidence:
nominal footprints, catalogue labels, reservation profiles and routed XYZ points are drafting inputs. The
drawing producer and the saved-package reader both call this module on the frozen model, so neither has to
trust a status written by the other. A closed point is a source check, not an approval to core or install.

One record per fixture. Lengths are mm. At rotation 0 the back of the product faces +Y, as drawn:

    {"schema": "scaffold.sanitary_fixture_installation/1",
     "design_run_id", "fixture_id", "fixture_type", "room_id", "floor_number",
     "product": {"status": "SELECTED", "selected_by": "customer" | "engineer", "selection_ref",
                 "manufacturer", "model", "width_mm", "depth_mm", "rear_mm", "document"},
     "host": {"mounting": "floor" | "wall" | "counter", "wall_segment_id", "wall_finish_mm",
              "floor_finish_mm", "source_ref"},
     "setting_out": {"x_mm", "y_mm"},        # product centreline on the finished wall face, or its back edge
     "outlets": {"document", "points": [{"service", "across_mm", "front_mm", "above_floor_mm"}]},
     "clearance": {"document", "front_mm", "left_mm", "right_mm"}}

    document = {"title", "model", "sha256", "page"}
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from shapely import affinity
from shapely.errors import ShapelyError
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from app.services.sanitary_fixture_profile import canonical_fixture_type

SCHEMA = "scaffold.sanitary_fixture_installation/1"
HOST = "SANITARY_FIXTURE_HOST_SOURCE_GAP"
OUTLET = "SANITARY_FIXTURE_OUTLET_SOURCE_GAP"
CLEARANCE = "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP"
CODES = (HOST, OUTLET, CLEARANCE)
TOLERANCE_MM = 1.0
# Malformed evidence keeps its gap open. It never stops the drawing from being issued.
_UNREADABLE = (KeyError, TypeError, ValueError, IndexError, ShapelyError)
_WALL_FREE = {"shower", "floor_drain"}
_SERVICES = {"drainage", "supply_cold", "supply_hot"}

# A missing item is `key` or `key:detail`. The detail never carries a machine ID.
MISSING_TH = {
    "product": "ยังไม่เลือกยี่ห้อและรุ่น", "host": "ผนังหรือพื้นที่ใช้ยึด", "outlet_drawing": "แบบจุดต่อของผู้ผลิต",
    "clearance_drawing": "แบบระยะติดตั้งของผู้ผลิต", "wrong_run": "หลักฐานเป็นของ Run อื่น",
    "wrong_fixture": "หลักฐานเป็นของสุขภัณฑ์จุดอื่น", "wrong_room": "หลักฐานเป็นของห้องอื่น",
    "wrong_floor": "หลักฐานเป็นของชั้นอื่น", "wrong_type": "หลักฐานเป็นของสุขภัณฑ์ชนิดอื่น",
    "wrong_model": "เอกสารเป็นของรุ่นอื่น", "unreadable": "หลักฐานไม่ครบหรืออ่านไม่ได้",
    "setting_out": "จุดวางอยู่นอกห้องที่ระบุ", "drawn_footprint": "ตัวสินค้าไม่อยู่ในกรอบที่วาด ต้องแก้แบบ",
    "host_wall": "จุดวางไม่อยู่บนผิวผนังที่ระบุ", "host_wall_door": "จุดวางทับช่องประตูบนผนังที่ระบุ",
    "outlet": "ผู้ผลิตไม่ได้ระบุจุดต่อ", "pipe": "ไม่มีท่อมาถึงจุดนี้", "pipe_level": "ปลายท่อไม่มีระดับ Z",
    "pipe_off": "ปลายท่อไม่ตรงจุดต่อของรุ่น",
    "clear_wall": "ระยะติดตั้งชนผนัง", "clear_door": "ระยะติดตั้งชนวงเปิดประตู", "clear_column": "ระยะติดตั้งชนเสา",
    "clear_fixture": "ระยะติดตั้งชนสุขภัณฑ์อื่น", "door_swing": "ยังไม่ทราบทิศเปิดประตู",
}


@dataclass(frozen=True)
class InstallationPoint:
    fixture_id: str
    display_id: str
    fixture_type: str
    room_id: str
    room_name: str
    floor_number: int | None
    model: str | None
    host: tuple[str, ...]
    outlet: tuple[str, ...]
    clearance: tuple[str, ...]

    def missing(self, code: str) -> tuple[str, ...]:
        return {HOST: self.host, OUTLET: self.outlet, CLEARANCE: self.clearance}[code]


def missing_th(item: str) -> str:
    key, _, detail = item.partition(":")
    return MISSING_TH.get(key, key) + (f" ({detail})" if detail else "")


def pending(points: Sequence[InstallationPoint], code: str) -> list[InstallationPoint]:
    return [point for point in points if point.missing(code)]


def _rows(value: Any) -> list[Mapping[str, Any]]:
    return [row for row in value if isinstance(row, Mapping)] if isinstance(value, (list, tuple)) else []


def _number(row: Mapping[str, Any], key: str, minimum: float | None = None) -> float:
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(key)
    if minimum is not None and value < minimum:
        raise ValueError(key)
    return float(value)


def _text(row: Mapping[str, Any], key: str) -> str:
    value = row[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(key)
    return value.strip()


def _document(section: Mapping[str, Any], model: str) -> str | None:
    """Return a problem, or None for a page-exact reference to this model."""
    document = section["document"]
    _text(document, "title")
    if type(document["page"]) is not int or document["page"] < 1 or not re.fullmatch(r"[0-9a-f]{64}", document["sha256"]):
        raise ValueError("document")
    return None if _text(document, "model") == model else "wrong_model"


def _identity(record: Mapping[str, Any], fixture: Mapping[str, Any], run_id: str) -> str | None:
    kind = canonical_fixture_type(str(fixture.get("fixture_type") or ""))
    for key, expected, problem in (
        ("design_run_id", run_id, "wrong_run"), ("fixture_id", _fixture_id(fixture), "wrong_fixture"),
        ("fixture_type", kind, "wrong_type"), ("room_id", fixture.get("room_id"), "wrong_room"),
        ("floor_number", fixture.get("floor_number"), "wrong_floor"),
    ):
        if expected in (None, "") or str(record.get(key)) != str(expected):
            return problem
    return None


def _fixture_id(fixture: Mapping[str, Any]) -> str:
    return str(fixture.get("fixture_id") or fixture.get("id") or "")


def _label(fixture: Mapping[str, Any]) -> str:
    source = fixture.get("source_ref")
    label = source.get("display_id") if isinstance(source, Mapping) else None
    return str(label or f"{fixture.get('fixture_type')} F{fixture.get('floor_number')}")


def _place(shape: BaseGeometry, x: float, y: float, rotation: float) -> BaseGeometry:
    return affinity.translate(affinity.rotate(shape, rotation, origin=(0, 0)), x, y)


def _drawn(fixture: Mapping[str, Any]) -> BaseGeometry:
    shown = fixture["presentation"]
    w, d = _number(shown, "width_mm", 1) / 2, _number(shown, "depth_mm", 1) / 2
    return _place(box(-w, -d, w, d), _number(fixture, "x_mm"), _number(fixture, "y_mm"), _number(shown, "rotation_deg"))


def _axis(wall: Mapping[str, Any]) -> LineString:
    line = LineString([(_number(wall, "start_x_mm"), _number(wall, "start_y_mm")),
                       (_number(wall, "end_x_mm"), _number(wall, "end_y_mm"))])
    if line.length <= 0:
        raise ValueError("wall")
    return line


def _span(door: Mapping[str, Any], axis: LineString) -> LineString:
    start = _number(door, "position_along_wall_mm", 0)
    return LineString([axis.interpolate(start), axis.interpolate(start + _number(door, "width_mm", 1))])


def _doors(floor: Mapping[str, Any], walls: Mapping[str, Mapping[str, Any]], room_id: str) -> tuple[
        list[LineString], list[BaseGeometry], bool]:
    """Return door spans, swept areas, and whether a door of this room has no usable swing."""
    spans, sweeps, unknown = [], [], False
    for door in _rows(floor.get("openings")):
        if str(door.get("opening_type") or "").lower() != "door":
            continue
        span = _span(door, _axis(walls[str(door["host_wall_segment_id"])]))
        spans.append(span)
        side = str(door.get("swing_side") or "").strip().lower()
        direction = str(door.get("swing_direction") or "").strip().lower()
        direction = {"in": "inward", "out": "outward"}.get(direction, direction)
        if side not in {"left", "right"} or direction not in {"inward", "outward"}:
            sliding = "slid" in str(door.get("opening_subtype") or "").lower()
            unknown |= not sliding and room_id in {str(door.get("room_id")), str(door.get("connects_to_room_id"))}
            continue
        # Same convention as the drawn leaf: left hinges at the first end, inward opens to the wall's left.
        first, second = span.coords
        hinge, closed = (first, second) if side == "left" else (second, first)
        turn = 90.0 if (side == "left") == (direction == "inward") else -90.0
        edge = LineString([hinge, closed])
        arc = [affinity.rotate(edge, turn * step / 32, origin=hinge).coords[1] for step in range(33)]
        sweeps.append(Polygon([hinge, *arc]).buffer(TOLERANCE_MM))
    return spans, sweeps, unknown


def _host(record: Mapping[str, Any], fixture: Mapping[str, Any], floor: Mapping[str, Any], room: BaseGeometry,
          walls: Mapping[str, Mapping[str, Any]], body: BaseGeometry, spans: Sequence[LineString]) -> tuple[str, ...]:
    host, at = record["host"], record["setting_out"]
    _text(host, "source_ref")
    _number(host, "floor_finish_mm", 0)
    kind, mounting = canonical_fixture_type(str(fixture["fixture_type"])), host["mounting"]
    if mounting not in {"floor", "wall", "counter"}:
        raise ValueError("mounting")
    point, found = Point(_number(at, "x_mm"), _number(at, "y_mm")), []
    if not room.buffer(TOLERANCE_MM).covers(point):
        found.append("setting_out")
    if not _drawn(fixture).buffer(TOLERANCE_MM).covers(body):
        found.append("drawn_footprint")
    if kind in _WALL_FREE and mounting == "floor":
        return tuple(found)
    wall = walls.get(str(host.get("wall_segment_id")))
    if wall is None:
        return (*found, "host_wall")
    axis, half = _axis(wall), _number(wall, "thickness_mm", 1) / 2
    along = axis.project(point)
    foot = axis.interpolate(along)
    reach = half + _number(host, "wall_finish_mm", 0)
    angle = math.radians(_number(fixture["presentation"], "rotation_deg"))
    front = (math.sin(angle), -math.cos(angle))
    gap = (point.x - foot.x, point.y - foot.y)
    faces = gap[0] * front[0] + gap[1] * front[1] >= math.hypot(*gap) * math.cos(math.radians(0.5))
    if abs(math.hypot(*gap) - reach) > TOLERANCE_MM or not faces or not 0 < along < axis.length:
        found.append("host_wall")
    across = [axis.project(Point(corner)) for corner in body.boundary.coords]
    for span in spans:
        if all(axis.distance(Point(end)) <= half for end in span.coords):
            ends = [axis.project(Point(end)) for end in span.coords]
            if min(max(across), max(ends)) - max(min(across), min(ends)) > TOLERANCE_MM:
                found.append("host_wall_door")
                break
    return tuple(found)


def _outlets(record: Mapping[str, Any], fixture: Mapping[str, Any], floor: Mapping[str, Any],
             routes: Sequence[Mapping[str, Any]], model: str) -> tuple[str, ...]:
    section = record["outlets"]
    if problem := _document(section, model):
        return (problem,)
    if not isinstance(section["points"], (list, tuple)) or len(_rows(section["points"])) != len(section["points"]):
        raise ValueError("points")
    points = {row["service"]: row for row in section["points"]}
    if len(points) != len(section["points"]) or not points or not points.keys() <= _SERVICES:
        raise ValueError("service")
    needed = {name for name, key in (("drainage", "drain_size_mm"), ("supply_cold", "supply_size_mm"))
              if (fixture.get(key) or 0) > 0}
    found = [f"outlet:{service}" for service in sorted(needed - points.keys())]
    at, angle = record["setting_out"], math.radians(_number(fixture["presentation"], "rotation_deg"))
    finished = _number(floor, "level_z_mm") + _number(record["host"], "floor_finish_mm", 0)
    for service, row in sorted(points.items()):
        x, y = _number(row, "across_mm"), -_number(row, "front_mm")
        target = (_number(at, "x_mm") + x * math.cos(angle) - y * math.sin(angle),
                  _number(at, "y_mm") + x * math.sin(angle) + y * math.cos(angle),
                  finished + _number(row, "above_floor_mm"))
        drawn = [vertex for route in routes
                 if route.get("route_type") == service and str(route.get("fixture_id")) == _fixture_id(fixture)
                 for vertex in (route["vertices"][0], route["vertices"][-1])]
        ends = [tuple(_number(vertex, key) for key in ("x_mm", "y_mm", "z_mm")) for vertex in drawn
                if vertex.get("z_mm") is not None]
        if not ends:
            found.append(f"{'pipe_level' if drawn else 'pipe'}:{service}")
        elif (distance := min(math.dist(target, end) for end in ends)) > TOLERANCE_MM:
            found.append(f"pipe_off:{service} {distance:.0f} mm")
    return tuple(found)


def _clearances(record: Mapping[str, Any], fixture: Mapping[str, Any], composition: Mapping[str, Any],
                floor: Mapping[str, Any], room: BaseGeometry, walls: Mapping[str, Mapping[str, Any]],
                sweeps: Sequence[BaseGeometry], unknown_swing: bool, model: str) -> tuple[str, ...]:
    section, product, at = record["clearance"], record["product"], record["setting_out"]
    if problem := _document(section, model):
        return (problem,)
    half, rear = _number(product, "width_mm", 1) / 2, _number(product, "rear_mm", 0)
    front = rear + _number(product, "depth_mm", 1) + _number(section, "front_mm", 0)
    zone = _place(box(-half - _number(section, "left_mm", 0), -front, half + _number(section, "right_mm", 0), -rear),
                  _number(at, "x_mm"), _number(at, "y_mm"), _number(fixture["presentation"], "rotation_deg"))
    solid = unary_union([_axis(wall).buffer(_number(wall, "thickness_mm", 1) / 2, cap_style="flat")
                         for wall in walls.values()])
    core = zone.buffer(-TOLERANCE_MM)
    found = [] if room.covers(core) and not solid.intersects(core) else ["clear_wall"]
    if canonical_fixture_type(str(fixture["fixture_type"])) == "floor_drain":
        return tuple(found)  # A flush drain does not block a door or another fixture.
    if any(sweep.intersects(core) for sweep in sweeps):
        found.append("clear_door")
    if unknown_swing:
        found.append("door_swing")
    for column in _rows(composition.get("columns")):
        if str(column.get("floor_id")) == str(floor.get("floor_id")):
            x, y = _number(column, "x_mm"), _number(column, "y_mm")
            w, d = _number(column, "width_mm", 1) / 2, _number(column, "depth_mm", 1) / 2
            if box(x - w, y - d, x + w, y + d).intersects(core):
                found.append("clear_column")
                break
    # The drawn reservation is never smaller than an accepted product, so this comparison is conservative.
    found.extend(f"clear_fixture:{_label(other)}" for other in _rows(composition.get("fixtures"))
                 if _fixture_id(other) != _fixture_id(fixture) and other.get("room_id") == fixture.get("room_id")
                 and canonical_fixture_type(str(other["fixture_type"])) != "floor_drain"
                 and _drawn(other).intersects(core))
    return tuple(found)


def _check(fixture: Mapping[str, Any], composition: Mapping[str, Any], run_id: str) -> tuple[
        str | None, tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    record = fixture.get("installation_evidence")
    if record is None:
        return None, ("product", "host"), ("product", "outlet_drawing"), ("product", "clearance_drawing")

    def refuse(reason: str, model: str | None = None) -> tuple[str | None, tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
        return model, (reason,), (reason,), (reason,)

    if not isinstance(record, Mapping) or record.get("schema") != SCHEMA:
        return refuse("unreadable")
    if problem := _identity(record, fixture, run_id):
        return refuse(problem)
    product = record.get("product")
    # A candidate, an example or a priced allowance is not a selection.
    if (not isinstance(product, Mapping) or product.get("status") != "SELECTED"
            or product.get("selected_by") not in ("customer", "engineer")):
        return refuse("product")
    model: str | None = None
    try:
        _text(product, "selection_ref")
        _text(product, "manufacturer")
        model = _text(product, "model")
        if problem := _document(product, model):
            return refuse(problem, model)
        floor, = [row for row in _rows(composition.get("floors")) if row.get("floor_number") == fixture["floor_number"]]
        source, = [row for row in _rows(floor.get("rooms")) if str(row.get("id")) == str(fixture["room_id"])]
        room = Polygon(source["boundary_vertices"])
        walls = {str(row["id"]): row for row in _rows(floor.get("wall_segments"))}
        at, half, rear = record["setting_out"], _number(product, "width_mm", 1) / 2, _number(product, "rear_mm", 0)
        body = _place(box(-half, -rear - _number(product, "depth_mm", 1), half, -rear), _number(at, "x_mm"),
                      _number(at, "y_mm"), _number(fixture["presentation"], "rotation_deg"))
        spans, sweeps, unknown = _doors(floor, walls, str(fixture["room_id"]))
    except _UNREADABLE:
        return refuse("unreadable", model)
    selected = str(model)
    results: list[tuple[str, ...]] = []
    for check in (
        lambda: _host(record, fixture, floor, room, walls, body, spans),
        lambda: _outlets(record, fixture, floor, _rows(composition.get("routes")), selected),
        lambda: _clearances(record, fixture, composition, floor, room, walls, sweeps, unknown, selected),
    ):
        try:
            results.append(check())
        except _UNREADABLE:
            results.append(("unreadable",))
    host, outlet, clearance = results
    if host:
        # The product position is not settled, so points measured from it cannot close either.
        outlet, clearance = outlet or ("host",), clearance or ("host",)
    return model, host, outlet, clearance


def installation_points(composition: Mapping[str, Any], run_id: str) -> list[InstallationPoint]:
    """Read every fixture of the frozen model. A fixture without a record needs a product first."""
    names = {str(room.get("id")): str(room.get("name") or "") for floor in _rows(composition.get("floors"))
             for room in _rows(floor.get("rooms"))}
    points = []
    for fixture in _rows(composition.get("fixtures")):
        model, host, outlet, clearance = _check(fixture, composition, str(run_id))
        room_id = str(fixture.get("room_id") or "")
        points.append(InstallationPoint(
            _fixture_id(fixture), _label(fixture), str(fixture.get("fixture_type") or ""), room_id,
            names.get(room_id, ""), fixture.get("floor_number"), model, host, outlet, clearance))
    return sorted(points, key=lambda point: (point.floor_number or 0, point.display_id, point.fixture_id))


def gap_fixtures(points: Sequence[InstallationPoint], code: str) -> list[dict[str, Any]]:
    """List only the fixtures that still hold this code open, each with what it lacks."""
    return [{"fixture_id": p.fixture_id, "display_id": p.display_id, "fixture_type": p.fixture_type,
             "room_id": p.room_id, "room_name": p.room_name, "floor_number": p.floor_number, "model": p.model,
             "missing": list(p.missing(code))} for p in pending(points, code)]
