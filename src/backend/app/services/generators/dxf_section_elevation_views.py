"""Source-driven section and elevation contributors for the DXF package.

The functions in this module project the canonical drawing handoff into
editable model-space entities. They do not infer room programs or engineering
values, and every derived profile remains explicitly preliminary.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

from ezdxf.enums import TextEntityAlignment
from ezdxf.layouts import Modelspace
from ezdxf.math import Vec2

from app.services.generators.base import (
    DXFFloorInput,
    DXFFootingInput,
    DXFRoofInput,
    DXFSectionLineInput,
)
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    xdata_strings,
)
from app.services.generators.dxf_architectural_views import ArchitecturalSheetView


def _value(item: object, key: str, default: object = None) -> object:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _number(value: object, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default


def _room_points(room: object) -> list[tuple[float, float]]:
    raw = _value(room, "boundary_vertices", [])
    points: list[tuple[float, float]] = []
    if isinstance(raw, Iterable) and not isinstance(raw, (str, bytes)):
        for point in raw:
            if isinstance(point, dict):
                points.append(
                    (
                        _number(point.get("x_mm", point.get("x"))),
                        _number(point.get("y_mm", point.get("y"))),
                    )
                )
            elif isinstance(point, (list, tuple)) and len(point) >= 2:
                points.append((_number(point[0]), _number(point[1])))
    if len(points) >= 3:
        return points
    width_m = _number(_value(room, "width_m", _value(room, "width")))
    length_m = _number(_value(room, "length_m", _value(room, "length")))
    if width_m <= 0 or length_m <= 0:
        return []
    x = _number(_value(room, "x")) * 1000.0
    y = _number(_value(room, "y")) * 1000.0
    return [
        (x, y),
        (x + width_m * 1000.0, y),
        (x + width_m * 1000.0, y + length_m * 1000.0),
        (x, y + length_m * 1000.0),
    ]


def _wall_points(wall: object) -> tuple[tuple[float, float], tuple[float, float]]:
    return (
        (
            _number(_value(wall, "start_x_mm")),
            _number(_value(wall, "start_y_mm")),
        ),
        (
            _number(_value(wall, "end_x_mm")),
            _number(_value(wall, "end_y_mm")),
        ),
    )


def _cross(
    first: tuple[float, float],
    second: tuple[float, float],
) -> float:
    return first[0] * second[1] - first[1] * second[0]


def _segment_intersection(
    first_start: tuple[float, float],
    first_end: tuple[float, float],
    second_start: tuple[float, float],
    second_end: tuple[float, float],
) -> tuple[float, float] | None:
    first_vector = (
        first_end[0] - first_start[0],
        first_end[1] - first_start[1],
    )
    second_vector = (
        second_end[0] - second_start[0],
        second_end[1] - second_start[1],
    )
    denominator = _cross(first_vector, second_vector)
    if math.isclose(denominator, 0.0, abs_tol=1e-9):
        return None
    delta = (
        second_start[0] - first_start[0],
        second_start[1] - first_start[1],
    )
    first_ratio = _cross(delta, second_vector) / denominator
    second_ratio = _cross(delta, first_vector) / denominator
    if not (0.0 <= first_ratio <= 1.0 and 0.0 <= second_ratio <= 1.0):
        return None
    return (
        first_start[0] + first_ratio * first_vector[0],
        first_start[1] + first_ratio * first_vector[1],
    )


def _projection_distance(
    point: tuple[float, float],
    origin: tuple[float, float],
    unit: tuple[float, float],
) -> float:
    return (point[0] - origin[0]) * unit[0] + (point[1] - origin[1]) * unit[1]


def _distance_to_line(
    point: tuple[float, float],
    origin: tuple[float, float],
    unit: tuple[float, float],
) -> float:
    return abs((point[0] - origin[0]) * unit[1] - (point[1] - origin[1]) * unit[0])


def _status(values: Iterable[str]) -> str:
    classes = {str(value or "needs_data").casefold() for value in values}
    if classes and classes <= {"verified", "engineer_verified"}:
        return "verified"
    if "needs_data" in classes or "unknown" in classes:
        return "needs_data"
    return "preliminary"


def _add_rectangle(
    msp: Modelspace,
    bounds: tuple[float, float, float, float],
    *,
    layer: str,
    xdata: list[tuple[int, str]],
) -> None:
    min_x, min_y, max_x, max_y = bounds
    entity = msp.add_lwpolyline(
        [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)],
        close=True,
        dxfattribs={"layer": layer},
    )
    entity.set_xdata(APPID_SCAFFOLD, xdata)


def _roof_levels(roof: DXFRoofInput | None) -> tuple[float, float] | None:
    if roof is None or not roof.planes:
        return None
    eaves = [
        _number(plane.get("eave_elevation_mm"))
        for plane in roof.planes
        if _number(plane.get("eave_elevation_mm")) > 0
    ]
    ridges = [
        _number(plane.get("ridge_elevation_mm"))
        for plane in roof.planes
        if _number(plane.get("ridge_elevation_mm")) > 0
    ]
    if not eaves or not ridges:
        return None
    return min(eaves), max(ridges)


def draw_section_views(
    msp: Modelspace,
    floors: list[DXFFloorInput],
    roof: DXFRoofInput | None,
    footings: DXFFootingInput | None,
    section_lines: list[DXFSectionLineInput],
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
) -> list[ArchitecturalSheetView]:
    """Project persisted section cuts through the canonical wall handoff."""

    views: list[ArchitecturalSheetView] = []
    cursor_x = offset_x
    roof_levels = _roof_levels(roof)
    footing_rows = footings.footings if footings is not None else []

    for section_index, section in enumerate(section_lines, start=1):
        start = (section.start_x_mm, section.start_y_mm)
        end = (section.end_x_mm, section.end_y_mm)
        length = math.dist(start, end)
        if length <= 1.0:
            continue
        unit = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
        lowest_foundation = min(
            (
                -_number(_value(footing, "depth_mm"))
                for footing in footing_rows
                if _number(_value(footing, "depth_mm")) > 0
            ),
            default=-500.0,
        )
        max_wall_top = max(
            (
                floor.level_z_mm + _number(_value(wall, "height_mm"), 2800.0)
                for floor in floors
                for wall in floor.wall_segments
            ),
            default=3000.0,
        )
        max_z = max(max_wall_top, roof_levels[1] if roof_levels else max_wall_top)
        base_y = offset_y - lowest_foundation
        entity_count = 0
        statuses = [section.source_status]
        source_refs = [str(section.source_ref.get("source_id") or section.section_id)]
        cut_walls: dict[str, tuple[float, DXFFloorInput, object]] = {}
        rendered_opening_ids: set[str] = set()
        rendered_footing_ids: set[str] = set()
        projected_opening_candidates: list[
            tuple[float, float, DXFFloorInput, dict[str, Any], float, float]
        ] = []

        ground_xdata = xdata_strings(
            "SECTION_GROUND",
            f"sheet_layout=SECTION-{section.section_id}",
            f"section_id={section.section_id}",
            audit_tag,
        )
        ground = msp.add_line(
            (cursor_x, base_y),
            (cursor_x + length, base_y),
            dxfattribs={"layer": "A-ELEV"},
        )
        ground.set_xdata(APPID_SCAFFOLD, ground_xdata)
        entity_count += 1

        for floor in floors:
            level_y = base_y + floor.level_z_mm
            floor_xdata = xdata_strings(
                "SECTION_LEVEL",
                f"sheet_layout=SECTION-{section.section_id}",
                f"section_id={section.section_id}",
                f"floor_id={floor.floor_id}",
                f"level_z_mm={floor.level_z_mm:g}",
                audit_tag,
            )
            level = msp.add_line(
                (cursor_x, level_y),
                (cursor_x + length, level_y),
                dxfattribs={"layer": "A-ELEV"},
            )
            level.set_xdata(APPID_SCAFFOLD, floor_xdata)
            label = msp.add_text(
                f"FFL F{floor.floor_number} {floor.level_z_mm / 1000.0:+.2f}m",
                dxfattribs={"layer": "A-ANNO", "height": 150.0},
            )
            label.set_placement(Vec2(cursor_x + 120.0, level_y + 120.0))
            label.set_xdata(APPID_SCAFFOLD, floor_xdata)
            entity_count += 2
            if floor.slab_thickness_mm and floor.slab_thickness_mm > 0:
                _add_rectangle(
                    msp,
                    (
                        cursor_x,
                        level_y - floor.slab_thickness_mm,
                        cursor_x + length,
                        level_y,
                    ),
                    layer="A-WALL",
                    xdata=xdata_strings(
                        "SECTION_SLAB",
                        f"sheet_layout=SECTION-{section.section_id}",
                        f"floor_id={floor.floor_id}",
                        f"thickness_mm={floor.slab_thickness_mm:g}",
                        "source_status=derived_preliminary",
                        audit_tag,
                    ),
                )
                entity_count += 1

            for wall in floor.wall_segments:
                wall_start, wall_end = _wall_points(wall)
                intersection = _segment_intersection(start, end, wall_start, wall_end)
                if intersection is None:
                    continue
                wall_id = str(_value(wall, "id", ""))
                distance = _projection_distance(intersection, start, unit)
                thickness = max(_number(_value(wall, "thickness_mm")), 100.0)
                wall_height = _number(_value(wall, "height_mm"), 2800.0)
                wall_status = str(
                    _value(
                        wall,
                        "source_status",
                        _value(wall, "status", "needs_data"),
                    )
                )
                statuses.append(wall_status)
                cut_walls[wall_id] = (distance, floor, wall)
                wall_xdata = xdata_strings(
                    "SECTION_WALL",
                    f"sheet_layout=SECTION-{section.section_id}",
                    f"section_id={section.section_id}",
                    f"wall_id={wall_id}",
                    f"source_status={wall_status}",
                    audit_tag,
                )
                _add_rectangle(
                    msp,
                    (
                        cursor_x + distance - thickness / 2.0,
                        level_y,
                        cursor_x + distance + thickness / 2.0,
                        level_y + wall_height,
                    ),
                    layer="A-WALL",
                    xdata=wall_xdata,
                )
                entity_count += 1

            wall_by_id = {
                str(_value(wall, "id", "")): wall for wall in floor.wall_segments
            }
            for opening in floor.openings:
                wall_id = str(_value(opening, "host_wall_segment_id", ""))
                host_wall = wall_by_id.get(wall_id)
                if host_wall is None:
                    continue
                wall_start, wall_end = _wall_points(host_wall)
                wall_length = math.dist(wall_start, wall_end)
                if wall_length <= 1.0:
                    continue
                position = _number(_value(opening, "position_along_wall_mm"))
                ratio = min(max(position / wall_length, 0.0), 1.0)
                center = (
                    wall_start[0] + (wall_end[0] - wall_start[0]) * ratio,
                    wall_start[1] + (wall_end[1] - wall_start[1]) * ratio,
                )
                opening_width = _number(_value(opening, "width_mm"))
                offset_from_cut = _distance_to_line(center, start, unit)
                distance = _projection_distance(center, start, unit)
                projected_opening_candidates.append(
                    (
                        offset_from_cut,
                        distance,
                        floor,
                        opening,
                        level_y,
                        opening_width,
                    )
                )
                if offset_from_cut > opening_width / 2.0:
                    continue
                sill = _number(_value(opening, "sill_height_mm"))
                height = _number(_value(opening, "height_mm"))
                opening_type = str(_value(opening, "opening_type", "opening"))
                opening_status = str(
                    _value(
                        opening,
                        "source_status",
                        _value(opening, "status", "needs_data"),
                    )
                )
                statuses.append(opening_status)
                opening_id = str(_value(opening, "id", ""))
                _add_rectangle(
                    msp,
                    (
                        cursor_x + distance - opening_width / 2.0,
                        level_y + sill,
                        cursor_x + distance + opening_width / 2.0,
                        level_y + sill + height,
                    ),
                    layer="A-DOOR" if "door" in opening_type.casefold() else "A-WIND",
                    xdata=xdata_strings(
                        "SECTION_OPENING",
                        f"sheet_layout=SECTION-{section.section_id}",
                        f"opening_id={opening_id}",
                        f"wall_id={wall_id}",
                        "projection_status=cut",
                        f"source_status={opening_status}",
                        audit_tag,
                    ),
                )
                rendered_opening_ids.add(opening_id)
                entity_count += 1

        # A section may legitimately miss every opening. Show the nearest
        # persisted opening in projection and label that fact instead of
        # inventing an opening on the cut plane.
        if not rendered_opening_ids and projected_opening_candidates:
            (
                offset_from_cut,
                distance,
                floor,
                opening,
                level_y,
                opening_width,
            ) = min(projected_opening_candidates, key=lambda row: row[0])
            opening_id = str(_value(opening, "id", ""))
            sill = _number(_value(opening, "sill_height_mm"))
            height = _number(_value(opening, "height_mm"))
            opening_type = str(_value(opening, "opening_type", "opening"))
            opening_status = str(
                _value(
                    opening,
                    "source_status",
                    _value(opening, "status", "needs_data"),
                )
            )
            statuses.append(opening_status)
            _add_rectangle(
                msp,
                (
                    cursor_x + distance - opening_width / 2.0,
                    level_y + sill,
                    cursor_x + distance + opening_width / 2.0,
                    level_y + sill + height,
                ),
                layer="A-DOOR" if "door" in opening_type.casefold() else "A-WIND",
                xdata=xdata_strings(
                    "SECTION_OPENING",
                    f"sheet_layout=SECTION-{section.section_id}",
                    f"opening_id={opening_id}",
                    f"wall_id={_value(opening, 'host_wall_segment_id', '')}",
                    "projection_status=projected",
                    f"offset_from_cut_mm={offset_from_cut:.1f}",
                    f"source_status={opening_status}",
                    audit_tag,
                ),
            )
            projection_note = msp.add_text(
                "OPENING IN PROJECTION",
                dxfattribs={"layer": "A-ANNO", "height": 200.0},
            )
            projection_note.set_placement(
                Vec2(
                    cursor_x + distance - opening_width / 2.0,
                    level_y + sill + height + 100.0,
                )
            )
            projection_note.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "SECTION_NOTE",
                    f"sheet_layout=SECTION-{section.section_id}",
                    f"opening_id={opening_id}",
                    "projection_status=projected",
                    audit_tag,
                ),
            )
            rendered_opening_ids.add(opening_id)
            entity_count += 2

        for footing in footing_rows:
            footing_id = str(_value(footing, "id", ""))
            wall_id = str(_value(footing, "wall_segment_id", ""))
            cut = cut_walls.get(wall_id)
            width = _number(_value(footing, "width_mm"))
            length_mm = _number(_value(footing, "length_mm"), width)
            depth = _number(_value(footing, "depth_mm"))
            projection_status = "cut"
            offset_from_cut = 0.0
            if cut is not None:
                distance, floor, _wall = cut
                level_z_mm = floor.level_z_mm
            elif (
                _value(footing, "x_mm") is not None
                and _value(footing, "y_mm") is not None
            ):
                center = (
                    _number(_value(footing, "x_mm")),
                    _number(_value(footing, "y_mm")),
                )
                offset_from_cut = _distance_to_line(center, start, unit)
                if offset_from_cut > max(width, length_mm) / 2.0:
                    continue
                distance = _projection_distance(center, start, unit)
                level_z_mm = min((floor.level_z_mm for floor in floors), default=0.0)
            else:
                continue
            _add_rectangle(
                msp,
                (
                    cursor_x + distance - width / 2.0,
                    base_y + level_z_mm - depth,
                    cursor_x + distance + width / 2.0,
                    base_y + level_z_mm,
                ),
                layer="C-FOOT",
                xdata=xdata_strings(
                    "SECTION_FOOTING",
                    f"sheet_layout=SECTION-{section.section_id}",
                    f"footing_id={footing_id}",
                    f"wall_id={wall_id}",
                    f"projection_status={projection_status}",
                    f"offset_from_cut_mm={offset_from_cut:.1f}",
                    f"source_status={_value(footing, 'source_status', 'needs_data')}",
                    audit_tag,
                ),
            )
            rendered_footing_ids.add(footing_id)
            entity_count += 1

        if not rendered_footing_ids:
            coordinate_footings = [
                footing
                for footing in footing_rows
                if _value(footing, "x_mm") is not None
                and _value(footing, "y_mm") is not None
            ]
            if coordinate_footings:
                footing = min(
                    coordinate_footings,
                    key=lambda item: _distance_to_line(
                        (
                            _number(_value(item, "x_mm")),
                            _number(_value(item, "y_mm")),
                        ),
                        start,
                        unit,
                    ),
                )
                center = (
                    _number(_value(footing, "x_mm")),
                    _number(_value(footing, "y_mm")),
                )
                distance = _projection_distance(center, start, unit)
                offset_from_cut = _distance_to_line(center, start, unit)
                width = _number(_value(footing, "width_mm"))
                depth = _number(_value(footing, "depth_mm"))
                footing_id = str(_value(footing, "id", ""))
                level_z_mm = min(
                    (floor.level_z_mm for floor in floors),
                    default=0.0,
                )
                _add_rectangle(
                    msp,
                    (
                        cursor_x + distance - width / 2.0,
                        base_y + level_z_mm - depth,
                        cursor_x + distance + width / 2.0,
                        base_y + level_z_mm,
                    ),
                    layer="C-FOOT",
                    xdata=xdata_strings(
                        "SECTION_FOOTING",
                        f"sheet_layout=SECTION-{section.section_id}",
                        f"footing_id={footing_id}",
                        "projection_status=projected",
                        f"offset_from_cut_mm={offset_from_cut:.1f}",
                        f"source_status={_value(footing, 'source_status', 'needs_data')}",
                        audit_tag,
                    ),
                )
                projection_note = msp.add_text(
                    "FOUNDATION IN PROJECTION",
                    dxfattribs={"layer": "A-ANNO", "height": 200.0},
                )
                projection_note.set_placement(
                    Vec2(
                        cursor_x + distance - width / 2.0,
                        base_y + level_z_mm - depth - 180.0,
                    )
                )
                projection_note.set_xdata(
                    APPID_SCAFFOLD,
                    xdata_strings(
                        "SECTION_NOTE",
                        f"sheet_layout=SECTION-{section.section_id}",
                        f"footing_id={footing_id}",
                        "projection_status=projected",
                        audit_tag,
                    ),
                )
                rendered_footing_ids.add(footing_id)
                entity_count += 2

        if roof_levels:
            eave, ridge = roof_levels
            roof_xdata = xdata_strings(
                "SECTION_ROOF_PROFILE",
                f"sheet_layout=SECTION-{section.section_id}",
                f"eave_elevation_mm={eave:g}",
                f"ridge_elevation_mm={ridge:g}",
                "source_status=derived_preliminary",
                audit_tag,
            )
            points = [
                (cursor_x, base_y + eave),
                (cursor_x + length / 2.0, base_y + ridge),
                (cursor_x + length, base_y + eave),
            ]
            roof_line = msp.add_lwpolyline(points, dxfattribs={"layer": "A-ROOF"})
            roof_line.set_xdata(APPID_SCAFFOLD, roof_xdata)
            entity_count += 1

        title = msp.add_text(
            f"SECTION {section.section_id} / {section.view_direction}",
            dxfattribs={"layer": "A-ANNO", "height": 220.0},
        )
        title.set_placement(
            Vec2(cursor_x + length / 2.0, base_y + max_z + 600.0),
            align=TextEntityAlignment.CENTER,
        )
        title.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "SECTION_TITLE",
                f"sheet_layout=SECTION-{section.section_id}",
                f"section_id={section.section_id}",
                audit_tag,
            ),
        )
        entity_count += 1
        views.append(
            ArchitecturalSheetView(
                layout_name=f"SECTION-{section.section_id}",
                drawing_title=f"BUILDING SECTION {section.section_id}",
                sheet_number=f"A3-{section_index:02d}",
                bounds=(
                    cursor_x - 700.0,
                    offset_y - 700.0,
                    cursor_x + length + 700.0,
                    base_y + max_z + 1100.0,
                ),
                entity_count=entity_count,
                source_status=_status(statuses),
                source_refs=tuple(source_refs),
                model_kind="building_section",
            )
        )
        cursor_x += length + 5000.0

    return views


def _building_bounds(
    floors: list[DXFFloorInput],
) -> tuple[float, float, float, float] | None:
    footprint_points = [point for floor in floors for point in floor.footprint]
    wall_points = [
        point
        for floor in floors
        for wall in floor.wall_segments
        for point in _wall_points(wall)
    ]
    points = [*footprint_points, *wall_points]
    if not points:
        points = [
            point
            for floor in floors
            for room in floor.rooms
            for point in _room_points(room)
        ]
    if not points:
        return None
    return (
        min(point[0] for point in points),
        min(point[1] for point in points),
        max(point[0] for point in points),
        max(point[1] for point in points),
    )


def draw_elevation_views(
    msp: Modelspace,
    floors: list[DXFFloorInput],
    roof: DXFRoofInput | None,
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
) -> list[ArchitecturalSheetView]:
    """Create four source-driven facade projections from exterior walls."""

    bounds = _building_bounds(floors)
    if bounds is None:
        return []
    min_x, min_y, max_x, max_y = bounds
    roof_levels = _roof_levels(roof)
    max_wall_top = max(
        (
            floor.level_z_mm + _number(_value(wall, "height_mm"), 2800.0)
            for floor in floors
            for wall in floor.wall_segments
        ),
        default=3000.0,
    )
    max_z = max(max_wall_top, roof_levels[1] if roof_levels else max_wall_top)
    definitions = (
        ("SOUTH", "FRONT ELEVATION", "y", min_y, "x", False),
        ("NORTH", "REAR ELEVATION", "y", max_y, "x", True),
        ("WEST", "LEFT ELEVATION", "x", min_x, "y", True),
        ("EAST", "RIGHT ELEVATION", "x", max_x, "y", False),
    )
    views: list[ArchitecturalSheetView] = []
    cursor_x = offset_x

    for index, (
        direction,
        title_text,
        face_axis,
        face_value,
        view_axis,
        reverse,
    ) in enumerate(
        definitions,
        start=1,
    ):
        selected: list[tuple[DXFFloorInput, object]] = []
        for floor in floors:
            for wall in floor.wall_segments:
                if not bool(_value(wall, "is_exterior", False)):
                    continue
                start, end = _wall_points(wall)
                coordinate_index = 0 if face_axis == "x" else 1
                if (
                    max(
                        abs(start[coordinate_index] - face_value),
                        abs(end[coordinate_index] - face_value),
                    )
                    <= 250.0
                ):
                    selected.append((floor, wall))
        if not selected:
            continue
        view_min = min_x if view_axis == "x" else min_y
        view_max = max_x if view_axis == "x" else max_y
        width = view_max - view_min
        if width <= 1.0:
            continue
        statuses: list[str] = []
        source_refs: list[str] = []
        entity_count = 0
        selected_ids = {str(_value(wall, "id", "")) for _floor, wall in selected}

        def project(coordinate: float) -> float:
            ratio = (coordinate - view_min) / width
            if reverse:
                ratio = 1.0 - ratio
            return cursor_x + ratio * width

        ground = msp.add_line(
            (cursor_x, offset_y),
            (cursor_x + width, offset_y),
            dxfattribs={"layer": "A-ELEV"},
        )
        ground.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ELEVATION_GROUND",
                f"sheet_layout=ELEV-{direction}",
                f"direction={direction}",
                audit_tag,
            ),
        )
        entity_count += 1

        for selected_floor, selected_wall in selected:
            wall_start, wall_end = _wall_points(selected_wall)
            first = wall_start[0] if view_axis == "x" else wall_start[1]
            second = wall_end[0] if view_axis == "x" else wall_end[1]
            wall_min = min(project(first), project(second))
            wall_max = max(project(first), project(second))
            if math.isclose(wall_min, wall_max, abs_tol=1.0):
                continue
            wall_id = str(_value(selected_wall, "id", ""))
            wall_status = str(
                _value(
                    selected_wall,
                    "source_status",
                    _value(selected_wall, "status", "needs_data"),
                )
            )
            statuses.append(wall_status)
            source_refs.append(wall_id)
            _add_rectangle(
                msp,
                (
                    wall_min,
                    offset_y + selected_floor.level_z_mm,
                    wall_max,
                    offset_y
                    + selected_floor.level_z_mm
                    + _number(_value(selected_wall, "height_mm"), 2800.0),
                ),
                layer="A-WALL",
                xdata=xdata_strings(
                    "ELEVATION_WALL",
                    f"sheet_layout=ELEV-{direction}",
                    f"direction={direction}",
                    f"wall_id={wall_id}",
                    f"source_status={wall_status}",
                    audit_tag,
                ),
            )
            entity_count += 1

        wall_by_id = {
            str(_value(selected_wall, "id", "")): (selected_floor, selected_wall)
            for selected_floor, selected_wall in selected
        }
        for floor in floors:
            for opening in floor.openings:
                wall_id = str(_value(opening, "host_wall_segment_id", ""))
                source = wall_by_id.get(wall_id)
                if source is None or wall_id not in selected_ids:
                    continue
                wall_floor, opening_wall = source
                wall_start, wall_end = _wall_points(opening_wall)
                wall_length = math.dist(wall_start, wall_end)
                if wall_length <= 1.0:
                    continue
                ratio = min(
                    max(
                        _number(_value(opening, "position_along_wall_mm"))
                        / wall_length,
                        0.0,
                    ),
                    1.0,
                )
                coordinate_index = 0 if view_axis == "x" else 1
                center_coordinate = (
                    wall_start[coordinate_index]
                    + (wall_end[coordinate_index] - wall_start[coordinate_index])
                    * ratio
                )
                center = project(center_coordinate)
                opening_width = _number(_value(opening, "width_mm"))
                sill = _number(_value(opening, "sill_height_mm"))
                height = _number(_value(opening, "height_mm"))
                opening_type = str(_value(opening, "opening_type", "opening"))
                opening_status = str(
                    _value(
                        opening,
                        "source_status",
                        _value(opening, "status", "needs_data"),
                    )
                )
                statuses.append(opening_status)
                _add_rectangle(
                    msp,
                    (
                        center - opening_width / 2.0,
                        offset_y + wall_floor.level_z_mm + sill,
                        center + opening_width / 2.0,
                        offset_y + wall_floor.level_z_mm + sill + height,
                    ),
                    layer="A-DOOR" if "door" in opening_type.casefold() else "A-WIND",
                    xdata=xdata_strings(
                        "ELEVATION_OPENING",
                        f"sheet_layout=ELEV-{direction}",
                        f"direction={direction}",
                        f"opening_id={_value(opening, 'id', '')}",
                        f"wall_id={wall_id}",
                        f"source_status={opening_status}",
                        audit_tag,
                    ),
                )
                entity_count += 1

        for floor in floors:
            level_y = offset_y + floor.level_z_mm
            level = msp.add_line(
                (cursor_x, level_y),
                (cursor_x + width, level_y),
                dxfattribs={"layer": "A-ELEV"},
            )
            level.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "ELEVATION_LEVEL",
                    f"sheet_layout=ELEV-{direction}",
                    f"floor_id={floor.floor_id}",
                    f"level_z_mm={floor.level_z_mm:g}",
                    audit_tag,
                ),
            )
            entity_count += 1

        if roof_levels:
            eave, ridge = roof_levels
            roof_profile = msp.add_lwpolyline(
                [
                    (cursor_x, offset_y + eave),
                    (cursor_x + width / 2.0, offset_y + ridge),
                    (cursor_x + width, offset_y + eave),
                ],
                dxfattribs={"layer": "A-ROOF"},
            )
            roof_profile.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "ELEVATION_ROOF_PROFILE",
                    f"sheet_layout=ELEV-{direction}",
                    f"direction={direction}",
                    f"eave_elevation_mm={eave:g}",
                    f"ridge_elevation_mm={ridge:g}",
                    "source_status=derived_preliminary",
                    audit_tag,
                ),
            )
            entity_count += 1

        label = msp.add_text(
            title_text,
            dxfattribs={"layer": "A-ANNO", "height": 400.0},
        )
        label.set_placement(
            Vec2(cursor_x + width / 2.0, offset_y + max_z + 600.0),
            align=TextEntityAlignment.CENTER,
        )
        label.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ELEVATION_TITLE",
                f"sheet_layout=ELEV-{direction}",
                f"direction={direction}",
                audit_tag,
            ),
        )
        entity_count += 1
        views.append(
            ArchitecturalSheetView(
                layout_name=f"ELEV-{direction}",
                drawing_title=title_text,
                sheet_number=f"A4-{index:02d}",
                bounds=(
                    cursor_x - 700.0,
                    offset_y - 700.0,
                    cursor_x + width + 700.0,
                    offset_y + max_z + 1100.0,
                ),
                entity_count=entity_count,
                source_status=_status(statuses),
                source_refs=tuple(source_refs),
                model_kind="building_elevation",
            )
        )
        cursor_x += width + 5000.0

    return views
