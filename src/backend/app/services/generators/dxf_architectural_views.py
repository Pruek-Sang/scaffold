"""Source-driven auxiliary architectural views for the editable DXF package.

These contributors only translate persisted/Brief-derived geometry into CAD
entities.  They never upgrade preliminary geometry to engineer-verified data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from ezdxf.enums import TextEntityAlignment
from ezdxf.layouts import Modelspace
from ezdxf.math import Vec2

from app.services.generators.base import (
    DXFDeviceInput,
    DXFFloorInput,
    DXFRoofInput,
    DXFRouteInput,
    DXFSiteBoundaryInput,
)
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    north_arrow_rotation_deg,
    xdata_strings,
)


@dataclass(frozen=True)
class ArchitecturalSheetView:
    """Paper-space contract for a model-space auxiliary view."""

    layout_name: str
    drawing_title: str
    sheet_number: str
    bounds: tuple[float, float, float, float]
    entity_count: int
    source_status: str
    source_refs: tuple[str, ...]
    model_kind: str


def _value(item: object, key: str, default: object = None) -> object:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _number(value: object, default: float = 0.0) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default


def _integer(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _vertical_riser_floors(route: DXFRouteInput) -> tuple[int, int] | None:
    """Return the persisted inter-floor span for a sanitary riser."""
    start_floor = _integer(route.start_floor_number)
    end_floor = _integer(route.end_floor_number)
    direction = (route.direction_label or "").strip().lower()
    if direction != "vertical riser" or start_floor is None or end_floor is None:
        return None
    if start_floor == end_floor:
        return None
    return (min(start_floor, end_floor), max(start_floor, end_floor))


def _sanitary_sheet_status(routes: list[DXFRouteInput]) -> str:
    statuses = {(route.source_status or "needs_data").lower() for route in routes}
    if statuses and statuses <= {"verified", "engineer_verified"}:
        return "verified"
    if statuses and statuses <= {
        "verified",
        "engineer_verified",
        "preliminary",
        "derived_preliminary",
        "profile_default",
        "calculated",
        "user_provided",
    }:
        return "preliminary"
    return "needs_data"


def _sanitary_pipe_type(route_type: str) -> str:
    normalized = route_type.strip().lower().replace("-", "_").replace(" ", "_")
    if "vent" in normalized:
        return "VT"
    if normalized in {"supply", "cold_water", "coldwater", "water_supply", "cw"}:
        return "CW"
    if normalized in {"hot_water", "hotwater", "supply_hot", "hw"}:
        return "HW"
    if normalized in {"drain", "drainage", "soil", "waste", "sanitary", "dr"}:
        return "DR"
    return "UNKNOWN"


def _room_points(room: object) -> list[tuple[float, float]]:
    vertices = _value(room, "boundary_vertices", []) or []
    points: list[tuple[float, float]] = []
    if isinstance(vertices, Iterable) and not isinstance(vertices, (str, bytes)):
        for vertex in vertices:
            if isinstance(vertex, dict):
                points.append(
                    (
                        _number(vertex.get("x_mm", vertex.get("x", 0.0))),
                        _number(vertex.get("y_mm", vertex.get("y", 0.0))),
                    )
                )
            elif isinstance(vertex, (list, tuple)) and len(vertex) >= 2:
                points.append((_number(vertex[0]), _number(vertex[1])))
    if len(points) >= 3:
        return points

    width_m = _number(_value(room, "width_m", _value(room, "width", 0.0)))
    length_m = _number(_value(room, "length_m", _value(room, "length", 0.0)))
    if width_m <= 0 or length_m <= 0:
        return []
    x_mm = _number(_value(room, "x", 0.0)) * 1000.0
    y_mm = _number(_value(room, "y", 0.0)) * 1000.0
    return [
        (x_mm, y_mm),
        (x_mm + width_m * 1000.0, y_mm),
        (x_mm + width_m * 1000.0, y_mm + length_m * 1000.0),
        (x_mm, y_mm + length_m * 1000.0),
    ]


def _bounds(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    return (
        min(point[0] for point in points),
        min(point[1] for point in points),
        max(point[0] for point in points),
        max(point[1] for point in points),
    )


def _point_in_polygon(point: tuple[float, float], polygon: list[tuple[float, float]]) -> bool:
    x, y = point
    inside = False
    previous = polygon[-1]
    for current in polygon:
        x1, y1 = previous
        x2, y2 = current
        crosses = (y1 > y) != (y2 > y)
        if crosses:
            intersection_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < intersection_x:
                inside = not inside
        previous = current
    return inside


def _scanline_segments(
    polygon: list[tuple[float, float]],
    coordinate: float,
    *,
    vertical: bool,
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    intersections: list[float] = []
    previous = polygon[-1]
    for current in polygon:
        px, py = previous
        cx, cy = current
        start = px if vertical else py
        end = cx if vertical else cy
        if min(start, end) <= coordinate < max(start, end) and start != end:
            ratio = (coordinate - start) / (end - start)
            other = py + ratio * (cy - py) if vertical else px + ratio * (cx - px)
            intersections.append(other)
        previous = current
    intersections.sort()
    segments = []
    for index in range(0, len(intersections) - 1, 2):
        first = intersections[index]
        second = intersections[index + 1]
        if vertical:
            segments.append(((coordinate, first), (coordinate, second)))
        else:
            segments.append(((first, coordinate), (second, coordinate)))
    return segments


def _add_light_symbol(
    msp: Modelspace,
    point: tuple[float, float],
    label: str,
    xdata: list[tuple[int, str]],
) -> int:
    x, y = point
    circle = msp.add_circle((x, y), radius=120.0, dxfattribs={"layer": "E-LIGHT"})
    circle.set_xdata(APPID_SCAFFOLD, xdata)
    for start, end in [((x - 85.0, y - 85.0), (x + 85.0, y + 85.0)), ((x - 85.0, y + 85.0), (x + 85.0, y - 85.0))]:
        line = msp.add_line(start, end, dxfattribs={"layer": "E-LIGHT"})
        line.set_xdata(APPID_SCAFFOLD, xdata)
    text = msp.add_text(label, dxfattribs={"layer": "E-TEXT", "height": 110.0})
    text.set_placement(Vec2(x + 160.0, y + 100.0), align=TextEntityAlignment.LEFT)
    text.set_xdata(APPID_SCAFFOLD, xdata)
    return 4


def draw_reflected_ceiling_view(
    msp: Modelspace,
    floor: DXFFloorInput,
    devices: list[DXFDeviceInput],
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
    ceiling_height_m: float | None,
) -> ArchitecturalSheetView | None:
    """Draw an RCP baseline from room polygons and persisted light placements."""

    layout_name = f"RCP-F{floor.floor_number}"
    room_polygons = [(_value(room, "id", ""), _value(room, "name", "Room"), _room_points(room)) for room in floor.rooms]
    room_polygons = [item for item in room_polygons if len(item[2]) >= 3]
    if not room_polygons:
        return None

    all_points = [point for _room_id, _room_name, polygon in room_polygons for point in polygon]
    min_x, min_y, max_x, max_y = _bounds(all_points)
    floor_devices = [
        device
        for device in devices
        if device.floor_number in {None, floor.floor_number}
        and any(token in device.device_type.casefold() for token in ("light", "lamp", "ceiling"))
    ]
    entity_count = 0
    derived_fixture_count = 0
    actual_fixture_count = 0
    actual_fixture_statuses: list[str] = []

    for room_id, room_name, polygon in room_polygons:
        shifted = [(x + offset_x, y + offset_y) for x, y in polygon]
        room_xdata = xdata_strings(
            "RCP_ROOM",
            f"sheet_layout={layout_name}",
            f"room_id={room_id}",
            "source_status=preliminary",
            audit_tag,
        )
        boundary = msp.add_lwpolyline(shifted, close=True, dxfattribs={"layer": "A-CEIL"})
        boundary.set_xdata(APPID_SCAFFOLD, room_xdata)
        entity_count += 1

        room_min_x, room_min_y, room_max_x, room_max_y = _bounds(polygon)
        # Scanline clipping keeps the 600 mm ceiling module inside non-rectangular rooms.
        grid_x = math.ceil(room_min_x / 600.0) * 600.0
        while grid_x < room_max_x:
            for start, end in _scanline_segments(polygon, grid_x, vertical=True):
                line = msp.add_line(
                    (start[0] + offset_x, start[1] + offset_y),
                    (end[0] + offset_x, end[1] + offset_y),
                    dxfattribs={"layer": "A-CEIL"},
                )
                line.set_xdata(APPID_SCAFFOLD, room_xdata)
                entity_count += 1
            grid_x += 600.0
        grid_y = math.ceil(room_min_y / 600.0) * 600.0
        while grid_y < room_max_y:
            for start, end in _scanline_segments(polygon, grid_y, vertical=False):
                line = msp.add_line(
                    (start[0] + offset_x, start[1] + offset_y),
                    (end[0] + offset_x, end[1] + offset_y),
                    dxfattribs={"layer": "A-CEIL"},
                )
                line.set_xdata(APPID_SCAFFOLD, room_xdata)
                entity_count += 1
            grid_y += 600.0

        room_devices = [
            device
            for device in floor_devices
            if _point_in_polygon((device.x_mm, device.y_mm), polygon)
        ]
        fixture_points: list[tuple[float, float, str, str]] = []
        for device in room_devices:
            fixture_points.append(
                (
                    device.x_mm,
                    device.y_mm,
                    device.label or f"L-{str(device.id)[:6]}",
                    device.source_status,
                )
            )
            actual_fixture_count += 1
            actual_fixture_statuses.append(device.source_status)

        if not fixture_points:
            area_m2 = abs(
                sum(
                    polygon[index][0] * polygon[(index + 1) % len(polygon)][1]
                    - polygon[(index + 1) % len(polygon)][0] * polygon[index][1]
                    for index in range(len(polygon))
                )
            ) / 2_000_000.0
            target_count = max(1, min(12, math.ceil(area_m2 / 9.0)))
            columns = max(1, math.ceil(math.sqrt(target_count)))
            rows = max(1, math.ceil(target_count / columns))
            for index in range(target_count):
                column = index % columns
                row = index // columns
                point = (
                    room_min_x + (column + 1) * (room_max_x - room_min_x) / (columns + 1),
                    room_min_y + (row + 1) * (room_max_y - room_min_y) / (rows + 1),
                )
                if _point_in_polygon(point, polygon):
                    fixture_points.append((point[0], point[1], f"LT{index + 1}", "derived_preliminary"))
                    derived_fixture_count += 1

        for x_mm, y_mm, fixture_label, source_status in fixture_points:
            entity_count += _add_light_symbol(
                msp,
                (x_mm + offset_x, y_mm + offset_y),
                fixture_label,
                xdata_strings(
                    "RCP_LIGHT",
                    f"sheet_layout={layout_name}",
                    f"room_id={room_id}",
                    f"source_status={source_status}",
                    audit_tag,
                ),
            )

        room_label = msp.add_text(
            f"{room_name} / CLG {ceiling_height_m:.2f}m" if ceiling_height_m else f"{room_name} / CLG VERIFY",
            dxfattribs={"layer": "A-ANNO", "height": 150.0},
        )
        room_label.set_placement(
            Vec2(room_min_x + offset_x + 180.0, room_max_y + offset_y - 260.0),
            align=TextEntityAlignment.LEFT,
        )
        room_label.set_xdata(APPID_SCAFFOLD, room_xdata)
        entity_count += 1

    note = msp.add_text(
        "RCP BASELINE - VERIFY SWITCHING, CIRCUITS, CEILING LEVELS AND COORDINATION",
        dxfattribs={"layer": "A-ANNO", "height": 180.0},
    )
    note.set_placement(Vec2(min_x + offset_x, max_y + offset_y + 500.0))
    note.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "RCP_NOTE",
            f"sheet_layout={layout_name}",
            "source_status=preliminary",
            audit_tag,
        ),
    )
    entity_count += 1

    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title=f"REFLECTED CEILING PLAN - FLOOR {floor.floor_number}",
        sheet_number=f"A2-{3 + floor.floor_number:02d}",
        bounds=(min_x + offset_x - 500.0, min_y + offset_y - 500.0, max_x + offset_x + 1000.0, max_y + offset_y + 1000.0),
        entity_count=entity_count,
        source_status=(
            "verified"
            if not derived_fixture_count
            and actual_fixture_statuses
            and all(
                status in {"verified", "engineer_verified"}
                for status in actual_fixture_statuses
            )
            else "preliminary"
        ),
        source_refs=(
            f"bim.rooms:floor-{floor.floor_number}",
            f"bim.electrical_device_placements:{actual_fixture_count}",
            f"derived_light_fixtures:{derived_fixture_count}",
        ),
        model_kind="reflected_ceiling_plan",
    )


def draw_sanitary_riser_view(
    msp: Modelspace,
    routes: list[DXFRouteInput],
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
) -> ArchitecturalSheetView | None:
    """Draw inter-floor sanitary routes as an editable schematic sheet.

    A vertical riser has no valid two-dimensional floor-plan extent. Keeping it
    in the plan viewport would either crop the plan or silently change its
    scale, so this view preserves the same route IDs on a dedicated sheet.
    """
    layout_name = "SAN-RISER"
    risers = [
        (route, floors)
        for route in routes
        if (floors := _vertical_riser_floors(route)) is not None
    ]
    if not risers:
        return None

    floor_numbers = sorted(
        {
            floor_number
            for _route, (start_floor, end_floor) in risers
            for floor_number in (start_floor, end_floor)
        }
    )
    floor_step_mm = 3000.0
    baseline_y = offset_y + 700.0
    first_x = offset_x + 700.0
    riser_spacing_mm = 1400.0
    final_x = first_x + max(len(risers) - 1, 0) * riser_spacing_mm
    grid_end_x = final_x + 1000.0
    entity_count = 0

    for floor_number in floor_numbers:
        y = baseline_y + (floor_number - floor_numbers[0]) * floor_step_mm
        level_xdata = xdata_strings(
            "SAN_RISER_LEVEL",
            f"sheet_layout={layout_name}",
            f"floor_number={floor_number}",
            audit_tag,
        )
        level_line = msp.add_line(
            (first_x - 350.0, y),
            (grid_end_x, y),
            dxfattribs={"layer": "A-GRID", "linetype": "DASHED"},
        )
        level_line.set_xdata(APPID_SCAFFOLD, level_xdata)
        level_label = msp.add_text(
            f"FLOOR {floor_number}",
            dxfattribs={"layer": "S-TEXT", "height": 130.0},
        )
        level_label.set_placement(Vec2(first_x - 600.0, y + 90.0))
        level_label.set_xdata(APPID_SCAFFOLD, level_xdata)
        entity_count += 2

    source_refs: list[str] = []
    for index, (route, (start_floor, end_floor)) in enumerate(risers):
        x = first_x + index * riser_spacing_mm
        start_y = baseline_y + (start_floor - floor_numbers[0]) * floor_step_mm
        end_y = baseline_y + (end_floor - floor_numbers[0]) * floor_step_mm
        pipe_layer = (
            "S-VENT"
            if "vent" in route.route_type.strip().lower()
            else "S-PIPE"
        )
        semantic_id = route.source_route_id or str(route.route_id)
        source_ref = route.source_ref if isinstance(route.source_ref, dict) else {}
        source_refs.append(
            str(source_ref.get("source_id") or route.route_id)
        )
        pipe_type = _sanitary_pipe_type(route.route_type)
        xdata = xdata_strings(
            "SANITARY_RISER",
            f"sheet_layout={layout_name}",
            f"route_id={semantic_id}",
            f"persisted_route_id={route.route_id}",
            f"pipe_type={pipe_type}",
            f"start_floor_number={start_floor}",
            f"end_floor_number={end_floor}",
            "direction=vertical riser",
            f"diameter_mm={route.diameter_mm:g}",
            f"source_status={route.source_status}",
            f"source_table={source_ref.get('source_table', '')}",
            f"source_id={source_ref.get('source_id', route.route_id)}",
            f"source_model_hash={source_ref.get('source_model_hash', '') or ''}",
            audit_tag,
        )
        pipe = msp.add_line(
            (x, start_y),
            (x, end_y),
            dxfattribs={"layer": pipe_layer},
        )
        pipe.set_xdata(APPID_SCAFFOLD, xdata)
        for y in (start_y, end_y):
            penetration = msp.add_circle(
                (x, y),
                95.0,
                dxfattribs={"layer": "S-RISER"},
            )
            penetration.set_xdata(APPID_SCAFFOLD, xdata)
        route_label = msp.add_text(
            f"{route.route_type.upper()} RISER DN{route.diameter_mm:g} F{start_floor}-F{end_floor}",
            dxfattribs={"layer": "S-TEXT", "height": 120.0},
        )
        route_label.set_placement(Vec2(x + 130.0, (start_y + end_y) / 2.0))
        route_label.set_xdata(APPID_SCAFFOLD, xdata)
        entity_count += 4

    note_xdata = xdata_strings(
        "SAN_RISER_NOTE",
        f"sheet_layout={layout_name}",
        "source_status=preliminary",
        audit_tag,
    )
    note = msp.add_text(
        "SANITARY RISER DIAGRAM - PRELIMINARY; VERIFY PENETRATIONS AND COORDINATION",
        dxfattribs={"layer": "S-TEXT", "height": 150.0},
    )
    note.set_placement(
        Vec2(first_x - 300.0, baseline_y - 450.0),
        align=TextEntityAlignment.LEFT,
    )
    note.set_xdata(APPID_SCAFFOLD, note_xdata)
    entity_count += 1

    top_y = baseline_y + (floor_numbers[-1] - floor_numbers[0]) * floor_step_mm
    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title="SANITARY RISER DIAGRAM",
        sheet_number="S1-01",
        bounds=(
            first_x - 800.0,
            baseline_y - 750.0,
            grid_end_x + 1700.0,
            top_y + 500.0,
        ),
        entity_count=entity_count,
        source_status=_sanitary_sheet_status([route for route, _floors in risers]),
        source_refs=tuple(source_refs),
        model_kind="sanitary_riser_diagram",
    )


def draw_roof_plan_view(
    msp: Modelspace,
    roof: DXFRoofInput | None,
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
) -> ArchitecturalSheetView | None:
    """Draw roof outline and editable preliminary ridge/drainage evidence."""

    layout_name = "ROOF-PLAN"
    if roof is None:
        return None
    valid_planes = [plane for plane in roof.planes if len(plane.get("vertices", [])) >= 3]
    if not valid_planes:
        return None
    all_points = [
        (_number(point[0]), _number(point[1]))
        for plane in valid_planes
        for point in plane["vertices"]
    ]
    min_x, min_y, max_x, max_y = _bounds(all_points)
    entity_count = 0
    source_refs: list[str] = []
    statuses: list[str] = []

    for plane in valid_planes:
        points = [
            (float(point[0]) + offset_x, float(point[1]) + offset_y)
            for point in plane["vertices"]
        ]
        status = str(plane.get("source_status") or "preliminary")
        statuses.append(status)
        source_ref = plane.get("source_ref") or {}
        source_refs.append(str(source_ref.get("source_id") or plane.get("id") or plane.get("label") or "roof"))
        xdata = xdata_strings(
            "ROOF_PLANE",
            f"sheet_layout={layout_name}",
            f"roof_plane_id={source_refs[-1]}",
            f"source_status={status}",
            audit_tag,
        )
        boundary = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "A-ROOF"})
        boundary.set_xdata(APPID_SCAFFOLD, xdata)
        entity_count += 1

        plane_min_x, plane_min_y, plane_max_x, plane_max_y = _bounds(points)
        center_x = (plane_min_x + plane_max_x) / 2.0
        center_y = (plane_min_y + plane_max_y) / 2.0
        roof_type = str(plane.get("roof_type_code") or "roof").replace("_", " ").upper()
        slope = float(plane.get("slope_deg") or 0.0)
        material = str(plane.get("material") or "VERIFY MATERIAL").replace("_", " ").upper()
        overhang = float(plane.get("overhang_mm") or 0.0)

        # Ridge/hip geometry is an editable drafting baseline derived from the persisted plane boundary.
        width = plane_max_x - plane_min_x
        height = plane_max_y - plane_min_y
        if width >= height:
            ridge_start = (plane_min_x + width * 0.25, center_y)
            ridge_end = (plane_max_x - width * 0.25, center_y)
        else:
            ridge_start = (center_x, plane_min_y + height * 0.25)
            ridge_end = (center_x, plane_max_y - height * 0.25)
        ridge = msp.add_line(ridge_start, ridge_end, dxfattribs={"layer": "A-ROOF"})
        ridge.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ROOF_RIDGE",
                f"sheet_layout={layout_name}",
                "source_status=derived_preliminary",
                audit_tag,
            ),
        )
        entity_count += 1
        if "hip" in roof_type.casefold() or "ปั้นหยา" in roof_type:
            for corner in [(plane_min_x, plane_min_y), (plane_max_x, plane_min_y), (plane_max_x, plane_max_y), (plane_min_x, plane_max_y)]:
                target = ridge_start if math.dist(corner, ridge_start) <= math.dist(corner, ridge_end) else ridge_end
                hip = msp.add_line(corner, target, dxfattribs={"layer": "A-ROOF"})
                hip.set_xdata(
                    APPID_SCAFFOLD,
                    xdata_strings(
                        "ROOF_HIP",
                        f"sheet_layout={layout_name}",
                        "source_status=derived_preliminary",
                        audit_tag,
                    ),
                )
                entity_count += 1

        direction = math.radians(float(plane.get("slope_direction_deg") or 90.0))
        arrow_length = min(width, height) * 0.22
        arrow_end = (center_x + math.cos(direction) * arrow_length, center_y + math.sin(direction) * arrow_length)
        arrow = msp.add_line((center_x, center_y), arrow_end, dxfattribs={"layer": "A-ROOF"})
        arrow.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ROOF_SLOPE",
                f"sheet_layout={layout_name}",
                f"slope_deg={slope:g}",
                audit_tag,
            ),
        )
        entity_count += 1

        annotation = msp.add_text(
            f"{roof_type} / SLOPE {slope:g} DEG / {material} / OVERHANG {overhang / 1000.0:.2f}m",
            dxfattribs={"layer": "A-ANNO", "height": 170.0},
        )
        annotation.set_placement(Vec2(plane_min_x + 250.0, center_y + 350.0))
        annotation.set_xdata(APPID_SCAFFOLD, xdata)
        entity_count += 1

        for index, point in enumerate(plane.get("downspout_positions", []), start=1):
            downspout = msp.add_circle(
                (float(point[0]) + offset_x, float(point[1]) + offset_y),
                radius=120.0,
                dxfattribs={"layer": "A-ROOF"},
            )
            downspout.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "ROOF_DOWNSPOUT",
                    f"sheet_layout={layout_name}",
                    f"downspout_id=DP-{index}",
                    f"source_status={status}",
                    audit_tag,
                ),
            )
            entity_count += 1

    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title="ROOF PLAN",
        sheet_number="A2-06",
        bounds=(min_x + offset_x - 700.0, min_y + offset_y - 700.0, max_x + offset_x + 1200.0, max_y + offset_y + 1200.0),
        entity_count=entity_count,
        source_status="verified" if statuses and all(status in {"verified", "engineer_verified"} for status in statuses) else "preliminary",
        source_refs=tuple(source_refs),
        model_kind="roof_plan",
    )


def _polygon_area(points: list[tuple[float, float]]) -> float:
    return abs(
        sum(
            points[index][0] * points[(index + 1) % len(points)][1]
            - points[(index + 1) % len(points)][0] * points[index][1]
            for index in range(len(points))
        )
    ) / 2.0


def draw_site_plan_view(
    msp: Modelspace,
    site: DXFSiteBoundaryInput | None,
    ground_floor: DXFFloorInput,
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
    orientation: str,
) -> ArchitecturalSheetView | None:
    """Draw cadastral baseline from persisted lot vertices and building rooms."""

    layout_name = "SITE-PLAN"
    if site is None or len(site.vertices) < 3:
        return None
    points = [(x + offset_x, y + offset_y) for x, y in site.vertices]
    min_x, min_y, max_x, max_y = _bounds(points)
    entity_count = 0
    xdata = xdata_strings(
        "SITE_BOUNDARY",
        f"sheet_layout={layout_name}",
        f"source_status={site.source_status}",
        f"source_table={site.source_ref.get('source_table', 'bim.site_boundary_vertices')}",
        audit_tag,
    )
    boundary = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "C-SITE"})
    boundary.set_xdata(APPID_SCAFFOLD, xdata)
    entity_count += 1

    for start_index, end_index in site.road_frontage_edges:
        if start_index >= len(points) or end_index >= len(points):
            continue
        road = msp.add_line(points[start_index], points[end_index], dxfattribs={"layer": "C-ROAD"})
        road.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ROAD_FRONTAGE",
                f"sheet_layout={layout_name}",
                f"edge={start_index}-{end_index}",
                audit_tag,
            ),
        )
        entity_count += 1

    front_m = max(0.0, site.setback_rules.get("front_m", 0.0))
    rear_m = max(0.0, site.setback_rules.get("rear_m", 0.0))
    left_m = max(0.0, site.setback_rules.get("left_m", 0.0))
    right_m = max(0.0, site.setback_rules.get("right_m", 0.0))
    setback_min_x = min_x + left_m * 1000.0
    setback_max_x = max_x - right_m * 1000.0
    setback_min_y = min_y + front_m * 1000.0
    setback_max_y = max_y - rear_m * 1000.0
    if (
        site.setback_rules
        and any(value > 0.0 for value in (front_m, rear_m, left_m, right_m))
        and setback_min_x < setback_max_x
        and setback_min_y < setback_max_y
    ):
        setback_xdata = xdata_strings(
            "SITE_SETBACK",
            f"sheet_layout={layout_name}",
            f"front_m={front_m:g}",
            f"rear_m={rear_m:g}",
            f"left_m={left_m:g}",
            f"right_m={right_m:g}",
            "source_status=brief_derived",
            audit_tag,
        )
        envelope = msp.add_lwpolyline(
            [
                (setback_min_x, setback_min_y),
                (setback_max_x, setback_min_y),
                (setback_max_x, setback_max_y),
                (setback_min_x, setback_max_y),
            ],
            close=True,
            dxfattribs={"layer": "C-SETBACK"},
        )
        envelope.set_xdata(APPID_SCAFFOLD, setback_xdata)
        setback_label = msp.add_text(
            f"SETBACK F{front_m:g} R{rear_m:g} L{left_m:g} R{right_m:g} m",
            dxfattribs={"layer": "C-TEXT", "height": 160.0},
        )
        setback_label.set_placement(
            Vec2(setback_min_x + 200.0, setback_min_y + 200.0)
        )
        setback_label.set_xdata(APPID_SCAFFOLD, setback_xdata)
        entity_count += 2

    for room in ground_floor.rooms:
        polygon = _room_points(room)
        if len(polygon) < 3:
            continue
        footprint = msp.add_lwpolyline(
            [(x + offset_x, y + offset_y) for x, y in polygon],
            close=True,
            dxfattribs={"layer": "A-WALL"},
        )
        footprint.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "SITE_BUILDING_ROOM",
                f"sheet_layout={layout_name}",
                f"room_id={_value(room, 'id', '')}",
                "source_status=preliminary",
                audit_tag,
            ),
        )
        entity_count += 1

    area_m2 = _polygon_area(site.vertices) / 1_000_000.0
    width_m = (max(point[0] for point in site.vertices) - min(point[0] for point in site.vertices)) / 1000.0
    depth_m = (max(point[1] for point in site.vertices) - min(point[1] for point in site.vertices)) / 1000.0
    label = msp.add_text(
        f"LOT {width_m:.2f} x {depth_m:.2f}m / {area_m2:.2f}m2 / {area_m2 / 4.0:.2f} sq.wah",
        dxfattribs={"layer": "C-TEXT", "height": 180.0},
    )
    label.set_placement(Vec2(min_x, max_y + 500.0))
    label.set_xdata(APPID_SCAFFOLD, xdata)
    entity_count += 1

    angle = math.radians(north_arrow_rotation_deg(orientation))
    north_origin = (max_x - 600.0, max_y - 600.0)
    north_end = (north_origin[0] + math.cos(angle) * 600.0, north_origin[1] + math.sin(angle) * 600.0)
    arrow = msp.add_line(north_origin, north_end, dxfattribs={"layer": "C-TEXT"})
    arrow.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "SITE_NORTH",
            f"sheet_layout={layout_name}",
            f"orientation={orientation}",
            audit_tag,
        ),
    )
    north = msp.add_text("N", dxfattribs={"layer": "C-TEXT", "height": 220.0})
    north.set_placement(Vec2(north_end[0] + 80.0, north_end[1] + 80.0))
    north.set_xdata(APPID_SCAFFOLD, xdata)
    entity_count += 2

    note = msp.add_text(
        "SITE BASELINE - VERIFY SURVEY, SETBACKS, ROAD LEVELS AND SERVICES",
        dxfattribs={"layer": "A-ANNO", "height": 180.0},
    )
    note.set_placement(Vec2(min_x, min_y - 500.0))
    note.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "SITE_NOTE",
            f"sheet_layout={layout_name}",
            "source_status=preliminary",
            audit_tag,
        ),
    )
    entity_count += 1

    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title="SITE PLAN",
        sheet_number="A2-01",
        bounds=(min_x - 900.0, min_y - 900.0, max_x + 900.0, max_y + 1200.0),
        entity_count=entity_count,
        source_status="verified" if site.source_status in {"verified", "engineer_verified"} else "preliminary",
        source_refs=(
            str(site.source_ref.get("source_table", "bim.site_boundary_vertices")),
        )
        + (("brief.site.setbacks",) if site.setback_rules else ()),
        model_kind="site_plan",
    )
