"""
Deterministic Room Layout Engine
=================================
Generates x/y coordinates for rooms using a row-packing algorithm.

Algorithm:
  1. Sort rooms by area descending (largest first).
  2. Pack rooms in rows left-to-right.
  3. When row exceeds max_row_width (10.0m), start a new row.
  4. Gap between rooms: 0.2m (wall thickness approximation).
  5. Gap between rows: 0.2m.

Input: list of room dicts with width_m, length_m, area_m2 from calc results.
Output: FloorLayout dataclass with x/y positions for every room.

อ้างอิง: -
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

# ── Constants ──────────────────────────────────────────────────────────────
MAX_ROW_WIDTH_M: float = 10.0
ROOM_GAP_M: float = 0.2
ROW_GAP_M: float = 0.2


@dataclass
class RoomLayout:
    """Positioned room within a floor layout."""

    room_id: uuid.UUID
    name: str
    x: float  # meters from origin
    y: float  # meters from origin
    width: float  # meters (original width_m from input)
    length: float  # meters (original length_m from input)
    area_m2: float
    room_type: str
    floor_id: uuid.UUID
    effective_width: float = 0.0  # Width used for packing (min of width/length)


@dataclass
class FloorLayout:
    """Complete floor layout with all positioned rooms."""

    floor_id: uuid.UUID
    floor_name: str
    floor_number: int
    rooms: list[RoomLayout] = field(default_factory=list)
    total_width: float = 0.0
    total_length: float = 0.0


def generate_layout(
    rooms: list[dict[str, Any]],
    floor_id: uuid.UUID,
    floor_name: str,
    floor_number: int,
) -> FloorLayout:
    """Deterministic row-packing layout generator.

    Args:
        rooms: List of room dicts, each containing:
            - id (uuid.UUID | str): room identifier
            - name (str): room name
            - width_m (float): room width in meters
            - length_m (float): room length in meters
            - area_m2 (float): room area in m²
            - type (str): room type classification
        floor_id: UUID of the floor these rooms belong to.
        floor_name: Human-readable floor name.
        floor_number: Integer floor number.

    Returns:
        FloorLayout with all rooms positioned.
    """
    # Sort rooms by area descending (largest first)
    sorted_rooms = sorted(
        rooms,
        key=lambda r: r.get("area_m2", 0.0),
        reverse=True,
    )

    layout_rooms: list[RoomLayout] = []
    current_row_x: float = 0.0
    current_row_y: float = 0.0
    current_row_height: float = 0.0
    max_row_width_used: float = 0.0

    for room in sorted_rooms:
        raw_width = float(room.get("width_m", 3.0))
        raw_length = float(room.get("length_m", 4.0))
        area_m2 = float(room.get("area_m2", raw_width * raw_length))
        name = str(room.get("name", "unknown"))
        room_type = str(room.get("type", "unknown"))

        # Determine room id
        raw_id = room.get("id")
        if raw_id is None or raw_id == "unknown":
            room_id = uuid.uuid4()
        elif isinstance(raw_id, uuid.UUID):
            room_id = raw_id
        else:
            room_id = uuid.UUID(str(raw_id))

        # Preserve original dimensions exactly. Use effective_width (min of
        # width/length) for row-packing width checks — this allows rooms to be
        # placed "rotated" in the row for tighter packing without mutating the
        # stored width and length that came from architecture calculations.
        width = raw_width
        length = raw_length
        effective_width = min(raw_width, raw_length)

        # Check if this room fits in the current row (use effective width for packing)
        if current_row_x + effective_width > MAX_ROW_WIDTH_M and current_row_x > 0.0:
            # Start a new row
            current_row_x = 0.0
            current_row_y += current_row_height + ROW_GAP_M
            current_row_height = 0.0

        # Place the room
        layout_rooms.append(
            RoomLayout(
                room_id=room_id,
                name=name,
                x=current_row_x,
                y=current_row_y,
                width=width,
                length=length,
                area_m2=area_m2,
                room_type=room_type,
                floor_id=floor_id,
                effective_width=effective_width,
            )
        )

        # Update row tracking (width advance uses effective_width for packing)
        current_row_x += effective_width + ROOM_GAP_M
        current_row_height = max(current_row_height, length + ROOM_GAP_M)
        max_row_width_used = max(max_row_width_used, current_row_x)

    total_width = max(max_row_width_used, MAX_ROW_WIDTH_M)
    total_length = current_row_y + current_row_height

    return FloorLayout(
        floor_id=floor_id,
        floor_name=floor_name,
        floor_number=floor_number,
        rooms=layout_rooms,
        total_width=round(total_width, 2),
        total_length=round(total_length, 2),
    )
