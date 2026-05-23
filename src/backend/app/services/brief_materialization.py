"""
Brief Materialization Service — Wave 2 Data Contract
=====================================================
Async service that materialises a ``ProjectSpec`` into ``Floor`` and
``Room`` rows in the database.

Logic:
  1. Extract ``floor_count`` and ``bedroom_count`` from ``spec_json``.
  2. Select room layout template from ``DEFAULT_ROOM_LAYOUTS``.
  3. Create ``Floor`` rows if missing (idempotent by project_id + floor_number).
  4. Create ``Room`` rows if missing (idempotent by floor_id + room_code).
  5. Do NOT overwrite rooms with ``status="confirmed"``.
  6. Tag new rows: ``status="preliminary"``, ``source="ai"``,
     ``source_spec_id=project_spec.id``.

Design:
  - Uses ``AsyncSession`` + ``select()`` — NO ``db.query()``.
  - All tables in ``bim`` schema.
  - Idempotent: safe to re-run with the same ProjectSpec.

References:
  - ADR-011: Room as primary BIM unit
  - ADR-002: project_specs as source of truth
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import Floor, Project, ProjectSpec, Room, Assumption, MissingInput
from app.models.geometry_runtime import RoomBoundaryVertex, WallSegment, Opening


class MaterializationSummary(BaseModel):
    """Summary of what happened during materialization.

    Attributes:
        floors_created: Number of Floor rows inserted.
        rooms_created: Number of Room rows inserted.
        rooms_preserved: Number of existing Room rows skipped (confirmed).
    """

    floors_created: int = Field(default=0, ge=0)
    rooms_created: int = Field(default=0, ge=0)
    rooms_preserved: int = Field(default=0, ge=0)


ROOM_TYPE_DIMENSIONS: dict[str, tuple[float, float]] = {
    "living_room": (4.0, 5.0),
    "kitchen": (3.0, 3.0),
    "bedroom": (4.0, 4.0),
    "bathroom": (2.0, 2.5),
    "dining_room": (3.0, 4.0),
    "utility": (2.0, 2.0),
    "parking": (5.0, 6.0),
    "hallway": (1.5, 4.0),
    "family_room": (4.0, 4.0),
}


# ── Default room layouts per floor count ────────────────────────────────────
# Based on standard Thai residential design patterns (มยผ. ส่วนที่ 2 §1).
DEFAULT_ROOM_LAYOUTS: dict[int, list[dict[str, Any]]] = {
    1: [
        {"room_code": "R01", "name": "Living Room", "room_type": "living_room", "sort_order": 1},
        {"room_code": "R02", "name": "Kitchen", "room_type": "kitchen", "sort_order": 2},
        {"room_code": "R03", "name": "Bedroom 1", "room_type": "bedroom", "sort_order": 3},
        {"room_code": "R04", "name": "Bathroom 1", "room_type": "bathroom", "sort_order": 4},
        {"room_code": "R05", "name": "Dining Room", "room_type": "dining_room", "sort_order": 5},
        {"room_code": "R06", "name": "Utility Room", "room_type": "utility", "sort_order": 6},
    ],
    2: [
        # Ground floor
        {"room_code": "G01", "name": "Living Room", "room_type": "living_room", "sort_order": 1},
        {"room_code": "G02", "name": "Kitchen", "room_type": "kitchen", "sort_order": 2},
        {"room_code": "G03", "name": "Bathroom 1", "room_type": "bathroom", "sort_order": 3},
        {"room_code": "G04", "name": "Dining Room", "room_type": "dining_room", "sort_order": 4},
        {"room_code": "G05", "name": "Utility Room", "room_type": "utility", "sort_order": 5},
        {"room_code": "G06", "name": "Parking", "room_type": "parking", "sort_order": 6},
        # Second floor
        {"room_code": "S01", "name": "Bedroom 1", "room_type": "bedroom", "sort_order": 7},
        {"room_code": "S02", "name": "Bedroom 2", "room_type": "bedroom", "sort_order": 8},
        {"room_code": "S03", "name": "Bedroom 3", "room_type": "bedroom", "sort_order": 9},
        {"room_code": "S04", "name": "Bathroom 2", "room_type": "bathroom", "sort_order": 10},
        {"room_code": "S05", "name": "Hallway", "room_type": "hallway", "sort_order": 11},
    ],
    3: [
        # Ground floor
        {"room_code": "G01", "name": "Living Room", "room_type": "living_room", "sort_order": 1},
        {"room_code": "G02", "name": "Kitchen", "room_type": "kitchen", "sort_order": 2},
        {"room_code": "G03", "name": "Bathroom 1", "room_type": "bathroom", "sort_order": 3},
        {"room_code": "G04", "name": "Dining Room", "room_type": "dining_room", "sort_order": 4},
        {"room_code": "G05", "name": "Guest Room", "room_type": "bedroom", "sort_order": 5},
        {"room_code": "G06", "name": "Parking", "room_type": "parking", "sort_order": 6},
        # Second floor
        {"room_code": "S01", "name": "Bedroom 1", "room_type": "bedroom", "sort_order": 7},
        {"room_code": "S02", "name": "Bedroom 2", "room_type": "bedroom", "sort_order": 8},
        {"room_code": "S03", "name": "Bathroom 2", "room_type": "bathroom", "sort_order": 9},
        {"room_code": "S04", "name": "Family Room", "room_type": "family_room", "sort_order": 10},
        # Third floor
        {"room_code": "T01", "name": "Bedroom 3", "room_type": "bedroom", "sort_order": 11},
        {"room_code": "T02", "name": "Bathroom 3", "room_type": "bathroom", "sort_order": 12},
        {"room_code": "T03", "name": "Laundry Room", "room_type": "utility", "sort_order": 13},
    ],
}


def _extract_scalar(spec_json: dict[str, Any], *path: str, default: int | float | str | None = 1) -> Any:
    """Extract a scalar value from nested spec_json, handling provenanced leaf dicts.

    Accepts both canonical SpecCompiler format (leaf dict with ``value`` key)
    and bare scalar values for backward compatibility.

    Args:
        spec_json: The nested spec dict.
        *path: Keys to traverse (e.g. ``"program", "floor_count"``).
        default: Fallback value if the path is missing.

    Returns:
        The extracted scalar value, or *default* if not found.
    """
    current: Any = spec_json
    for key in path:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
    if isinstance(current, dict) and "value" in current:
        return current["value"]
    if current is not None and not isinstance(current, dict):
        return current
    return default


def _select_layout(
    floor_count: int,
    bedroom_count: int,
) -> list[dict[str, Any]]:
    """Select a room layout template based on floor and bedroom count.

    Falls back to the closest matching layout. If the requested
    floor count is not in the map, returns the 2-floor layout as
    the most common default.

    Args:
        floor_count: Number of floors.
        bedroom_count: Number of bedrooms (informational, not used
            for template selection in this version).

    Returns:
        List of room dicts for the selected layout.
    """
    # Find closest layout: exact match or nearest lower, else nearest higher
    available = sorted(DEFAULT_ROOM_LAYOUTS.keys())
    if floor_count in available:
        return DEFAULT_ROOM_LAYOUTS[floor_count]
    # Nearest lower
    lower = [k for k in available if k <= floor_count]
    if lower:
        return DEFAULT_ROOM_LAYOUTS[lower[-1]]
    # Nearest higher (defensive — unlikely since we always have 1)
    return DEFAULT_ROOM_LAYOUTS[available[0]]


def _split_rooms_by_floor(
    layout: list[dict[str, Any]],
    floor_count: int,
) -> list[list[dict[str, Any]]]:
    """Split a flat room layout list into per-floor groups.

    Uses a simple heuristic: rooms are split evenly across floors,
    with the ground floor getting the utility/parking rooms.

    Args:
        layout: Flat list of room dicts.
        floor_count: How many floors to split across.

    Returns:
        List of room lists, one per floor (index 0 = ground floor).
    """
    if floor_count <= 1:
        return [layout]

    per_floor: list[list[dict[str, Any]]] = [[] for _ in range(floor_count)]
    # Ground floor: rooms up to index that contains "parking" or first ~40%
    cutoff = max(1, len(layout) // 2)
    for i, room_def in enumerate(layout):
        if i < cutoff or room_def["room_type"] in ("parking", "living_room", "kitchen", "dining_room"):
            per_floor[0].append(room_def)
        else:
            per_floor[min(1, floor_count - 1)].append(room_def)

    # Distribute remaining rooms to upper floors if more than 2 floors
    if floor_count > 2 and len(per_floor[1]) > 0:
        upper_rooms = per_floor[1]
        per_floor[1] = []
        split_point = len(upper_rooms) // (floor_count - 1) + 1
        for fi in range(1, floor_count):
            start = (fi - 1) * split_point
            end = start + split_point if fi < floor_count - 1 else len(upper_rooms)
            per_floor[fi] = upper_rooms[start:end]

    return per_floor


def _coerce_int_field(
    spec_json: dict[str, Any],
    path: list[str],
    default_val: int,
) -> tuple[int, list[dict[str, Any]], list[dict[str, Any]]]:
    """Coerces a brief field to integer. Logs assumptions/missing inputs.
    Raises ValueError("NEEDS_CLARIFICATION: ...") if invalid or ambiguous.
    """
    val = _extract_scalar(spec_json, *path, default=None)
    field_name = ".".join(path)

    assumptions = []
    missing_inputs = []

    if val is None:
        assumptions.append({
            "field_path": field_name,
            "assumption_text": f"Assumed {path[-1]} is {default_val} because it was missing in the brief.",
            "confidence": 0.5,
            "source": "default"
        })
        missing_inputs.append({
            "field_path": field_name,
            "reason": f"Missing {path[-1]} in project spec. Using default of {default_val}.",
            "severity": "warning"
        })
        return default_val, assumptions, missing_inputs

    if isinstance(val, int):
        return val, assumptions, missing_inputs
    if isinstance(val, float):
        return int(val), assumptions, missing_inputs

    if isinstance(val, str):
        val_clean = val.strip()
        if val_clean.isdigit():
            return int(val_clean), assumptions, missing_inputs

        import re
        m = re.match(r"^(\d+)\s*(floor|bedroom|bed|story|stories|storey|storeys)s?$", val_clean.lower())
        if m:
            return int(m.group(1)), assumptions, missing_inputs

        raise ValueError(f"NEEDS_CLARIFICATION: Ambiguous or invalid value '{val}' for field '{field_name}'.")

    raise ValueError(f"NEEDS_CLARIFICATION: Invalid type {type(val)} for field '{field_name}'.")


async def materialize_brief_to_rooms(
    *,
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None = None,
) -> MaterializationSummary:
    """Materialise a ProjectSpec into Floor and Room rows.

    Idempotent: looks up existing rows by (project_id, floor_number)
    for floors and (floor_id, room_code) for rooms. Only inserts
    rows that don't exist yet.

    Does NOT overwrite rooms with ``status="confirmed"``.

    Args:
        db: Database session.
        project: The Project ORM object.
        project_spec: The ProjectSpec ORM object with ``.spec_json``.
        source_mapping_run_id: Optional BriefMappingRun UUID for provenance.

    Returns:
        MaterializationSummary with counts.
    """
    spec_json: dict[str, Any] = project_spec.spec_json or {}

    # ── 1. Extract floor/bedroom count from spec_json ─────────────────────
    floor_count, floor_assumptions, floor_missing = _coerce_int_field(spec_json, ["program", "floor_count"], default_val=1)
    bedroom_count, bed_assumptions, bed_missing = _coerce_int_field(spec_json, ["program", "bedroom_count"], default_val=3)

    # Persist assumptions and missing inputs if any
    for item in (floor_assumptions + bed_assumptions):
        stmt_exist = select(Assumption).where(
            Assumption.project_spec_id == project_spec.id,
            Assumption.field_path == item["field_path"]
        )
        res_exist = await db.execute(stmt_exist)
        if res_exist.scalars().first() is None:
            ass_obj = Assumption(
                project_spec_id=project_spec.id,
                field_path=item["field_path"],
                assumption_text=item["assumption_text"],
                confidence=item["confidence"],
                source=item["source"],
                status="unknown"
            )
            db.add(ass_obj)
            
    for item in (floor_missing + bed_missing):
        mi_stmt_exist = select(MissingInput).where(
            MissingInput.project_spec_id == project_spec.id,
            MissingInput.field_path == item["field_path"]
        )
        res_exist = await db.execute(mi_stmt_exist)
        if res_exist.scalars().first() is None:
            mi_obj = MissingInput(
                project_spec_id=project_spec.id,
                field_path=item["field_path"],
                reason=item["reason"],
                severity=item["severity"]
            )
            db.add(mi_obj)
            
    await db.flush()

    # ── 2. Select layout template ─────────────────────────────────────────
    layout = _select_layout(floor_count, bedroom_count)
    per_floor_rooms = _split_rooms_by_floor(layout, floor_count)

    # Ensure at least one floor
    if floor_count < 1:
        floor_count = 1

    floors_created = 0
    rooms_created = 0
    rooms_preserved = 0

    # ── 3. Create/ensure Floor rows ───────────────────────────────────────
    for floor_num in range(1, floor_count + 1):
        # Idempotent lookup
        stmt = select(Floor).where(
            Floor.project_id == project.id,
            Floor.floor_number == floor_num,
        )
        result = await db.execute(stmt)
        existing_floor = result.scalars().first()

        if existing_floor is None:
            floor_name = f"Floor {floor_num}" if floor_num > 1 else "Ground Floor"
            floor = Floor(
                project_id=project.id,
                floor_number=floor_num,
                name=floor_name,
                status="preliminary",
                source_spec_id=project_spec.id,
            )
            db.add(floor)
            await db.flush()
            floors_created += 1
        else:
            floor = existing_floor

        # ── 4. Create/ensure Room rows for this floor ─────────────────────
        room_defs = per_floor_rooms[floor_num - 1] if floor_num - 1 < len(per_floor_rooms) else []

        for room_def in room_defs:
            room_code: str = room_def["room_code"]

            # Idempotent lookup
            room_stmt = select(Room).where(
                Room.floor_id == floor.id,
                Room.room_code == room_code,
            )
            room_result = await db.execute(room_stmt)
            existing_room = room_result.scalars().first()

            if existing_room is not None:
                if existing_room.status == "confirmed":
                    rooms_preserved += 1
                    continue
                # If not confirmed, skip — don't overwrite preliminary either
                # (idempotent re-run safety)
                continue

            width, length = ROOM_TYPE_DIMENSIONS.get(room_def["room_type"], (4.0, 4.0))
            room = Room(
                floor_id=floor.id,
                project_id=project.id,
                room_code=room_code,
                name=room_def["name"],
                room_type=room_def["room_type"],
                sort_order=room_def["sort_order"],
                width_m=Decimal(str(width)),
                length_m=Decimal(str(length)),
                area_sqm=Decimal(str(width * length)),
                status="preliminary",
                source="ai",
                source_spec_id=project_spec.id,
                source_mapping_run_id=source_mapping_run_id,
            )
            db.add(room)
            await db.flush()
            rooms_created += 1

            # Auto-generate RoomBoundaryVertex, WallSegment, and Opening
            # Lay out rooms side-by-side on X-axis:
            layout_idx = room_defs.index(room_def)
            start_x = Decimal(str(layout_idx * 10.0))
            end_x = start_x + Decimal(str(width))
            start_y = Decimal("0.0")
            end_y = Decimal(str(length))

            # 1. 4 Vertices
            vertices = [
                (1, start_x, start_y),
                (2, end_x, start_y),
                (3, end_x, end_y),
                (4, start_x, end_y),
            ]
            for order, vx, vy in vertices:
                vertex_obj = RoomBoundaryVertex(
                    room_id=room.id,
                    project_id=project.id,
                    floor_id=floor.id,
                    vertex_order=order,
                    x_m=vx,
                    y_m=vy,
                    is_arc_midpoint=False,
                    source_spec_id=project_spec.id,
                    design_run_id=source_mapping_run_id,
                    status="preliminary",
                    source="ai"
                )
                db.add(vertex_obj)

            # 2. 4 Wall Segments
            walls = [
                (1, start_x, start_y, end_x, start_y, True),
                (2, end_x, start_y, end_x, end_y, False),
                (3, end_x, end_y, start_x, end_y, True),
                (4, start_x, end_y, start_x, start_y, False),
            ]
            wall_ids = []
            for order, sx, sy, ex, ey, ext in walls:
                wall_obj = WallSegment(
                    room_id=room.id,
                    project_id=project.id,
                    floor_id=floor.id,
                    segment_order=order,
                    start_x_m=sx,
                    start_y_m=sy,
                    end_x_m=ex,
                    end_y_m=ey,
                    thickness_m=Decimal("0.15"),
                    height_m=Decimal("2.80"),
                    is_exterior=ext,
                    is_structural=False,
                    source_spec_id=project_spec.id,
                    design_run_id=source_mapping_run_id,
                    status="preliminary",
                    source="ai"
                )
                db.add(wall_obj)
                await db.flush()
                wall_ids.append(wall_obj.id)

            # 3. 1 Door and 1 Window
            door_obj = Opening(
                wall_segment_id=wall_ids[0],
                room_id=room.id,
                project_id=project.id,
                floor_id=floor.id,
                opening_type="door",
                opening_subtype="single_swing",
                width_m=Decimal("0.900"),
                height_m=Decimal("2.000"),
                sill_height_m=Decimal("0.000"),
                position_along_wall_m=Decimal("1.0000"),
                properties={},
                source_spec_id=project_spec.id,
                design_run_id=source_mapping_run_id,
                status="preliminary",
                source="ai"
            )
            db.add(door_obj)

            window_obj = Opening(
                wall_segment_id=wall_ids[2],
                room_id=room.id,
                project_id=project.id,
                floor_id=floor.id,
                opening_type="window",
                opening_subtype="sliding",
                width_m=Decimal("1.200"),
                height_m=Decimal("1.500"),
                sill_height_m=Decimal("0.900"),
                position_along_wall_m=Decimal("2.0000"),
                properties={},
                source_spec_id=project_spec.id,
                design_run_id=source_mapping_run_id,
                status="preliminary",
                source="ai"
            )
            db.add(window_obj)

    await db.flush()
    return MaterializationSummary(
        floors_created=floors_created,
        rooms_created=rooms_created,
        rooms_preserved=rooms_preserved,
    )
