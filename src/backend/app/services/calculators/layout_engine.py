"""Deterministic room layout and persisted-boundary projection."""

from __future__ import annotations

import uuid
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Mapping, Sequence

if TYPE_CHECKING:
    from app.services.calculators.protected_layout_constraints import ProtectedLayoutConstraints

MAX_ROW_WIDTH_M: float = 10.0
# Preliminary rooms share wall centrelines. A synthetic gap made the Canvas
# look like disconnected boxes and prevented the DXF wall de-duplicator from
# recognizing common walls.
ROOM_GAP_M: float = 0.0
ROW_GAP_M: float = 0.0

LayoutVariant = Literal["area_rows", "wet_core_left", "wet_core_right"]
SUPPORTED_LAYOUT_VARIANTS: tuple[LayoutVariant, ...] = (
    "area_rows",
    "wet_core_left",
    "wet_core_right",
)
WET_ROOM_TYPES = frozenset(
    {"bathroom", "toilet", "wc", "restroom", "kitchen", "pantry", "utility"}
)


@dataclass
class RoomLayout:
    """Positioned room within a floor layout."""

    room_id: uuid.UUID
    name: str
    x: float
    y: float
    width: float
    length: float
    area_m2: float
    room_type: str
    floor_id: uuid.UUID
    effective_width: float = 0.0


@dataclass(frozen=True)
class LayoutReservation:
    """A source-owned shaft/access rectangle; never a room or priced fixture."""

    source_id: str
    x: float
    y: float
    width: float
    length: float

    def __post_init__(self) -> None:
        for name in ("x", "y", "width", "length"):
            value = getattr(self, name)
            try:
                number = math.nan if isinstance(value, bool) else float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("NEEDS_ENGINEER_INPUT: invalid layout reservation") from exc
            if not math.isfinite(number):
                raise ValueError("NEEDS_ENGINEER_INPUT: invalid layout reservation")
            object.__setattr__(self, name, number)
        if (not isinstance(self.source_id, str) or not self.source_id.strip()
                or self.width <= 0 or self.length <= 0 or self.x < 0 or self.y < 0):
            raise ValueError("NEEDS_ENGINEER_INPUT: invalid layout reservation")


@dataclass
class FloorLayout:
    """Complete floor layout with source and variant lineage."""

    floor_id: uuid.UUID
    floor_name: str
    floor_number: int
    rooms: list[RoomLayout] = field(default_factory=list)
    total_width: float = 0.0
    total_length: float = 0.0
    layout_variant: str = "area_rows"
    source_status: str = "derived_preliminary"
    reservations: tuple[LayoutReservation, ...] = ()


@dataclass
class _PackingColumn:
    """One deterministic column in the preliminary room packing grid."""

    x: float
    width: float
    height: float = 0.0


def select_layout_variant(
    spec_json: Mapping[str, Any] | None,
    project_id: uuid.UUID,
) -> LayoutVariant:
    """Read frozen intent, retaining the old fallback for unversioned specs.

    New Brief specs record their profile default during compilation. UUID
    parity is compatibility-only: changing it here would repack legacy rooms.
    """
    program = spec_json.get("program", {}) if isinstance(spec_json, Mapping) else {}
    raw_value = program.get("layout_variant") if isinstance(program, Mapping) else None
    if isinstance(raw_value, Mapping):
        raw_value = raw_value.get("value")
    aliases: dict[str, LayoutVariant] = {
        "a": "wet_core_left",
        "left": "wet_core_left",
        "wet_core_left": "wet_core_left",
        "b": "wet_core_right",
        "right": "wet_core_right",
        "wet_core_right": "wet_core_right",
        "area_rows": "area_rows",
    }
    if raw_value is not None:
        normalized = aliases.get(str(raw_value).strip().lower())
        if normalized is None:
            raise ValueError(
                "program.layout_variant must be one of: "
                + ", ".join(SUPPORTED_LAYOUT_VARIANTS)
            )
        return normalized
    return "wet_core_left" if project_id.int % 2 == 0 else "wet_core_right"


def _room_uuid(raw_id: Any, *, floor_id: uuid.UUID, name: str, index: int) -> uuid.UUID:
    if isinstance(raw_id, uuid.UUID):
        return raw_id
    if raw_id not in (None, "", "unknown"):
        return uuid.UUID(str(raw_id))
    return uuid.uuid5(floor_id, f"{index}:{name}")


def _ordered_rooms(
    rooms: Sequence[dict[str, Any]],
    variant: LayoutVariant,
) -> list[dict[str, Any]]:
    if variant == "area_rows":
        return sorted(
            rooms,
            key=lambda room: (
                -float(room.get("area_m2", 0.0)),
                str(room.get("name", "")),
            ),
        )
    return sorted(
        rooms,
        key=lambda room: (
            0 if str(room.get("type", "")).lower() in WET_ROOM_TYPES else 1,
            -float(room.get("area_m2", 0.0)),
            str(room.get("name", "")),
        ),
    )


def generate_layout(
    rooms: list[dict[str, Any]],
    floor_id: uuid.UUID,
    floor_name: str,
    floor_number: int,
    *,
    variant: LayoutVariant = "area_rows",
    max_row_width_m: float = MAX_ROW_WIDTH_M,
    reservations: Sequence[LayoutReservation] = (),
    hard_bounds_m: tuple[float, float] | None = None,
    require_public_access: bool = False,
    protected_layout: ProtectedLayoutConstraints | None = None,
    parking_side: str | None = None,
) -> FloorLayout:
    """Pack rooms without overlap using one of the supported variants."""
    if variant not in SUPPORTED_LAYOUT_VARIANTS:
        raise ValueError(f"Unsupported layout variant: {variant}")
    sorted_rooms = _ordered_rooms(rooms, variant)
    layout_rooms: list[RoomLayout] = []
    wet_lane_width = (
        max(
            (
                float(room.get("width_m", 3.0))
                for room in sorted_rooms
                if str(room.get("type", "")).lower() in WET_ROOM_TYPES
            ),
            default=0.0,
        )
        if variant != "area_rows"
        else 0.0
    )
    wet_lane_height = 0.0
    dry_columns: list[_PackingColumn] = []

    for room_index, room in enumerate(sorted_rooms):
        width = max(float(room.get("width_m", 3.0)), 0.0)
        length = max(float(room.get("length_m", 4.0)), 0.0)
        area_m2 = float(room.get("area_m2", width * length))
        name = str(room.get("name", "unknown"))
        room_type = str(room.get("type", "unknown"))
        room_id = _room_uuid(
            room.get("id"), floor_id=floor_id, name=name, index=room_index
        )

        in_wet_lane = variant != "area_rows" and room_type.lower() in WET_ROOM_TYPES
        if in_wet_lane:
            room_x = 0.0
            room_y = wet_lane_height
            wet_lane_height += length + ROW_GAP_M
        else:
            lane_origin = wet_lane_width if variant != "area_rows" else 0.0
            lane_width = max(max_row_width_m - lane_origin, 0.0)
            used_width = sum(column.width for column in dry_columns)
            if not dry_columns or used_width + width + ROOM_GAP_M <= lane_width:
                column = _PackingColumn(
                    x=lane_origin + used_width + (
                        ROOM_GAP_M if dry_columns else 0.0
                    ),
                    width=width,
                )
                dry_columns.append(column)
            else:
                fitting_columns = [
                    column
                    for column in dry_columns
                    if column.width + 1e-6 >= width
                ]
                if fitting_columns:
                    column = min(
                        fitting_columns,
                        key=lambda candidate: (candidate.height, candidate.x),
                    )
                else:
                    # The row width is a soft preliminary-layout target. A room
                    # that cannot fit any existing column must remain full-size,
                    # so extend the footprint rather than rotate or shrink it.
                    column = _PackingColumn(
                        x=lane_origin + used_width + (
                            ROOM_GAP_M if dry_columns else 0.0
                        ),
                        width=width,
                    )
                    dry_columns.append(column)
            room_x = column.x
            room_y = column.height
            column.height += length + ROW_GAP_M

        layout_rooms.append(
            RoomLayout(
                room_id=room_id,
                name=name,
                x=room_x,
                y=room_y,
                width=width,
                length=length,
                area_m2=area_m2,
                room_type=room_type,
                floor_id=floor_id,
                effective_width=width,
            )
        )

    content_width = max(
        (room.x + room.width for room in layout_rooms),
        default=0.0,
    )
    if variant == "wet_core_right" and content_width > 0:
        for layout_room in layout_rooms:
            layout_room.x = round(
                content_width - (layout_room.x + layout_room.width), 4
            )

    # Reservations are WCS coordinates, so route around them after variant
    # mirroring. Propagate moved rooms as obstacles to avoid column overlaps.
    ordered_reservations = tuple(sorted(reservations, key=lambda r: (r.y, r.x, r.source_id)))
    occupied = list(ordered_reservations)
    for positioned_room in layout_rooms if ordered_reservations else []:
        while True:
            collisions = [obstacle for obstacle in occupied if (
                min(positioned_room.x + positioned_room.width, obstacle.x + obstacle.width) > max(positioned_room.x, obstacle.x) + 1e-8
                and min(positioned_room.y + positioned_room.length, obstacle.y + obstacle.length) > max(positioned_room.y, obstacle.y) + 1e-8
            )]
            if not collisions:
                break
            positioned_room.y = max(obstacle.y + obstacle.length for obstacle in collisions)
        occupied.append(LayoutReservation(str(positioned_room.room_id), positioned_room.x, positioned_room.y,
                                          positioned_room.width, positioned_room.length))

    content_width = max(content_width, max((r.x + r.width for r in ordered_reservations), default=0.0))
    content_length = max(
        (room.y + room.length for room in layout_rooms),
        default=0.0,
    )
    content_length = max(content_length, max((r.y + r.length for r in ordered_reservations), default=0.0))
    if require_public_access:
        from app.services.calculators.opening_layout import (
            derive_preliminary_openings, evaluate_derived_circulation,
            evaluate_public_circulation_connections,
        )

        def public_access_complete() -> bool:
            openings = derive_preliminary_openings(layout_rooms)
            return (evaluate_derived_circulation(layout_rooms, openings).status in {"complete", "empty"}
                and evaluate_public_circulation_connections(
                    {room.room_id: room.room_type for room in layout_rooms},
                    [(row.room_id, row.connects_to_room_id) for row in openings if row.opening_type == "door"],
                    floor_number=floor_number).status in {"complete", "empty"})

        needs_vehicle_reflow = floor_number == 1 and any(
            room.room_type.lower() in {"parking", "garage"} and abs(room.y) > 1e-8
            and (protected_layout is None or room.room_id not in protected_layout.fixed_rooms)
            for room in layout_rooms)
        needs_access_reflow = not public_access_complete() or needs_vehicle_reflow
    else:
        needs_access_reflow = False
    needs_parking_reflow = floor_number == 1 and parking_side in {"left", "right"} and any(
        room.room_type.lower() in {"parking", "garage"} for room in layout_rooms
    )
    if hard_bounds_m is not None or needs_access_reflow or protected_layout is not None or needs_parking_reflow:
        if hard_bounds_m is None:
            hard_bounds_m = (max(content_width, max_row_width_m), content_length)
        width_bound, length_bound = hard_bounds_m
        if any(isinstance(v, bool) or not math.isfinite(v) or v <= 0 for v in hard_bounds_m):
            raise ValueError("NEEDS_ENGINEER_INPUT: room/stair layout exceeds sourced hard bounds; no dimensions reduced")
        if (content_width > width_bound + 1e-8 or content_length > length_bound + 1e-8
                or needs_access_reflow or protected_layout is not None or needs_parking_reflow):
            from app.services.calculators.bounded_room_layout import place_fixed_rooms

            positions = place_fixed_rooms(layout_rooms, ordered_reservations, hard_bounds_m, variant, WET_ROOM_TYPES,
                public_access_floor=floor_number if require_public_access else None, protected_layout=protected_layout,
                parking_side=parking_side)
            for resolved_room, (x, y) in zip(layout_rooms, positions, strict=True):
                resolved_room.x, resolved_room.y = x, y
            content_width = max([r.x+r.width for r in layout_rooms]+[r.x+r.width for r in ordered_reservations], default=0.)
            content_length = max([r.y+r.length for r in layout_rooms]+[r.y+r.length for r in ordered_reservations], default=0.)
    if require_public_access and not public_access_complete():
        raise ValueError("NEEDS_ENGINEER_INPUT: public-access placement has no valid materialized door graph")
    return FloorLayout(
        floor_id=floor_id,
        floor_name=floor_name,
        floor_number=floor_number,
        rooms=layout_rooms,
        total_width=round(max(content_width, max_row_width_m), 2),
        total_length=round(content_length, 2),
        layout_variant=variant,
        source_status="derived_preliminary",
        reservations=ordered_reservations,
    )


def generate_layout_from_boundaries(
    rooms: list[dict[str, Any]],
    boundary_vertices_by_room: Mapping[str, Sequence[tuple[float, float]]],
    floor_id: uuid.UUID,
    floor_name: str,
    floor_number: int,
    *,
    variant: LayoutVariant,
) -> FloorLayout:
    """Project persisted room polygons to Canvas without repacking them."""
    layout_rooms: list[RoomLayout] = []
    for index, room_data in enumerate(rooms):
        room_id = _room_uuid(
            room_data.get("id"),
            floor_id=floor_id,
            name=str(room_data.get("name", "unknown")),
            index=index,
        )
        points = list(boundary_vertices_by_room.get(str(room_id), []))
        if len(points) < 3:
            raise ValueError(f"Room {room_id} has no complete persisted boundary")
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        width = max(max_x - min_x, 0.01)
        length = max(max_y - min_y, 0.01)
        layout_rooms.append(
            RoomLayout(
                room_id=room_id,
                name=str(room_data.get("name", "unknown")),
                x=round(min_x, 4),
                y=round(min_y, 4),
                width=round(width, 4),
                length=round(length, 4),
                area_m2=float(room_data.get("area_m2", width * length)),
                room_type=str(room_data.get("type", "unknown")),
                floor_id=floor_id,
                effective_width=round(width, 4),
            )
        )

    min_x = min((room.x for room in layout_rooms), default=0.0)
    min_y = min((room.y for room in layout_rooms), default=0.0)
    max_x = max((room.x + room.width for room in layout_rooms), default=0.0)
    max_y = max((room.y + room.length for room in layout_rooms), default=0.0)
    return FloorLayout(
        floor_id=floor_id,
        floor_name=floor_name,
        floor_number=floor_number,
        rooms=layout_rooms,
        total_width=round(max_x - min_x, 2),
        total_length=round(max_y - min_y, 2),
        layout_variant=variant,
        source_status="persisted_geometry",
    )
