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
import math
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import Floor, Project, ProjectSpec, Room, Assumption, MissingInput
from app.models.geometry_runtime import (
    Footing,
    Opening,
    RoofPlane,
    RoofPlaneBoundaryVertex,
    RoomBoundaryVertex,
    SectionLineORM,
    SiteBoundaryVertex,
    StructuralColumn,
    StructuralGrid,
    WallSegment,
)
from app.services.calculators.layout_engine import (
    generate_layout,
    select_layout_variant,
)


class MaterializationSummary(BaseModel):
    """Summary of what happened during materialization.

    Attributes:
        floors_created: Number of Floor rows inserted.
        rooms_created: Number of Room rows inserted.
        rooms_preserved: Number of existing Room rows skipped (confirmed).
    """

    floors_created: int = Field(default=0, ge=0)
    floors_updated: int = Field(default=0, ge=0)
    rooms_created: int = Field(default=0, ge=0)
    rooms_updated: int = Field(default=0, ge=0)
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


def _coerce_float_value(value: Any, default: float | None = None) -> float | None:
    if isinstance(value, dict) and "value" in value:
        value = value["value"]
    if value is None:
        return default
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return default
    return default


def _extract_float(spec_json: dict[str, Any], *path: str, default: float | None = None) -> float | None:
    return _coerce_float_value(_extract_scalar(spec_json, *path, default=None), default=default)


def _extract_slab_thickness_m(spec_json: dict[str, Any]) -> float:
    """Return structural slab thickness in meters from the current spec."""

    raw_value = (
        _extract_float(spec_json, "civil", "slab_thickness_m", default=None)
        or _extract_float(spec_json, "structure", "floor_thickness", default=None)
        or _extract_float(spec_json, "structure", "slab_thickness_mm", default=None)
        or 150.0
    )
    return raw_value if raw_value <= 1.0 else raw_value / 1000.0


def _derive_lot_dimensions(spec_json: dict[str, Any]) -> tuple[float | None, float | None, str]:
    width_m = (
        _extract_float(spec_json, "site", "lot_width")
        or _extract_float(spec_json, "site", "plot_width_m")
    )
    depth_m = (
        _extract_float(spec_json, "site", "lot_depth")
        or _extract_float(spec_json, "site", "plot_depth_m")
    )
    area_sqw = (
        _extract_float(spec_json, "site", "lot_area")
        or _extract_float(spec_json, "site", "area_sqwah")
        or _extract_float(spec_json, "site", "area_sqw")
        or _extract_float(spec_json, "site", "land_area_sqw")
    )
    if width_m and depth_m:
        return width_m, depth_m, "user_provided"
    if area_sqw:
        area_m2 = area_sqw * 4.0
        if width_m and not depth_m:
            return width_m, round(area_m2 / width_m, 3), "assumed_from_area"
        if depth_m and not width_m:
            return round(area_m2 / depth_m, 3), depth_m, "assumed_from_area"
        width_m = round(math.sqrt(area_m2 * 2.0 / 3.0), 3)
        return width_m, round(area_m2 / width_m, 3), "assumed_from_area"
    return None, None, "needs_data"


async def _project_wall_extent(
    db: AsyncSession,
    project_id: uuid.UUID,
) -> tuple[float, float, float, float] | None:
    result = await db.execute(select(WallSegment).where(WallSegment.project_id == project_id))
    walls = list(result.scalars().all())
    points: list[tuple[float, float]] = []
    for wall in walls:
        points.append((float(wall.start_x_m), float(wall.start_y_m)))
        points.append((float(wall.end_x_m), float(wall.end_y_m)))
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _fallback_building_extent(spec_json: dict[str, Any]) -> tuple[float, float, float, float]:
    width_m, depth_m, _status = _derive_lot_dimensions(spec_json)
    front = _extract_float(spec_json, "site", "setback_front", default=3.0) or 3.0
    side = _extract_float(spec_json, "site", "setback_side", default=2.0) or 2.0
    usable_width = max((width_m or 12.0) - (side * 2.0), 4.0)
    usable_depth = max((depth_m or 18.0) - (front + 2.0), 6.0)
    building_width = min(usable_width, 12.0)
    building_depth = min(usable_depth, 10.0)
    return side, front, side + building_width, front + building_depth


async def _ensure_site_boundary(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None,
) -> None:
    existing = await db.execute(
        select(SiteBoundaryVertex).where(SiteBoundaryVertex.project_id == project.id)
    )
    if existing.scalars().first() is not None:
        return

    width_m, depth_m, dimension_status = _derive_lot_dimensions(project_spec.spec_json or {})
    if not width_m or not depth_m:
        return

    vertices = [
        (1, 0.0, 0.0, True),
        (2, width_m, 0.0, True),
        (3, width_m, depth_m, False),
        (4, 0.0, depth_m, False),
    ]
    for order, x_m, y_m, is_road_frontage in vertices:
        db.add(SiteBoundaryVertex(
            project_id=project.id,
            vertex_order=order,
            x_m=Decimal(str(x_m)),
            y_m=Decimal(str(y_m)),
            distance_to_next_m=Decimal(str(width_m if order in (1, 3) else depth_m)),
            properties={
                "is_road_frontage": is_road_frontage,
                "dimension_status": dimension_status,
                "source_rule": "brief_materialization.site_rect",
            },
            source_spec_id=project_spec.id,
            # This geometry belongs to the spec.  BriefMappingRun ids are
            # provenance, not DesignRun ids; export loading treats NULL as the
            # immutable spec-level fallback for a later design run.
            design_run_id=None,
            status="preliminary",
            source="ai",
        ))


async def _ensure_section_lines(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None,
) -> None:
    extent = await _project_wall_extent(db, project.id) or _fallback_building_extent(project_spec.spec_json or {})
    min_x, min_y, max_x, max_y = extent
    width = max(max_x - min_x, 4.0)
    depth = max(max_y - min_y, 4.0)
    lines = [
        ("A-A", min_x, min_y + depth / 2.0, max_x, min_y + depth / 2.0, "looking_north"),
        ("B-B", min_x + width / 2.0, min_y, min_x + width / 2.0, max_y, "looking_east"),
    ]
    for section_id, sx, sy, ex, ey, direction in lines:
        existing = await db.execute(
            select(SectionLineORM).where(
                SectionLineORM.project_id == project.id,
                SectionLineORM.section_id == section_id,
            )
        )
        if existing.scalars().first() is not None:
            continue
        db.add(SectionLineORM(
            project_id=project.id,
            section_id=section_id,
            start_x_m=Decimal(str(round(sx, 4))),
            start_y_m=Decimal(str(round(sy, 4))),
            end_x_m=Decimal(str(round(ex, 4))),
            end_y_m=Decimal(str(round(ey, 4))),
            view_direction=direction,
            properties={
                "source_rule": "brief_materialization.wall_extent_section",
                "source_status": "preliminary",
            },
            source_spec_id=project_spec.id,
            design_run_id=None,
            status="preliminary",
            source="ai",
        ))


async def _ensure_roof_plane(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor_count: int,
    source_mapping_run_id: uuid.UUID | None,
) -> None:
    existing_plane = await db.execute(
        select(RoofPlane).where(
            RoofPlane.project_id == project.id,
            RoofPlane.plane_label == "R1",
        )
    )
    roof_plane = existing_plane.scalars().first()

    spec_json = project_spec.spec_json or {}
    extent = await _project_wall_extent(db, project.id) or _fallback_building_extent(spec_json)
    min_x, min_y, max_x, max_y = extent
    f2f = _extract_float(spec_json, "engineering", "floor_to_floor_m", default=3.0) or 3.0
    slope = _extract_float(spec_json, "roof", "slope", default=None)
    if slope is None:
        slope = _extract_float(spec_json, "roof", "roof_slope", default=25.0) or 25.0
    roof_type = str(_extract_scalar(spec_json, "roof", "type", default="gable_roof") or "gable_roof")
    material = str(_extract_scalar(spec_json, "roof", "material", default="metal_sheet") or "metal_sheet")
    eave_elevation = max(float(floor_count) * f2f, f2f)
    ridge_elevation = eave_elevation + max((max_y - min_y) / 2.0 * math.tan(math.radians(slope)), 0.6)

    if roof_plane is None:
        roof_plane = RoofPlane(
            project_id=project.id,
            floor_id=None,
            roof_type_code=roof_type,
            plane_label="R1",
            slope_deg=Decimal(str(round(slope, 2))),
            slope_direction_deg=Decimal("90.0"),
            ridge_elevation_m=Decimal(str(round(ridge_elevation, 3))),
            eave_elevation_m=Decimal(str(round(eave_elevation, 3))),
            overhang_m=Decimal("0.600"),
            material=material,
            properties={
                "drainage_type": "gutter_downspout",
                "downspout_positions": [
                    {"x_m": round(min_x, 3), "y_m": round(min_y, 3)},
                    {"x_m": round(max_x, 3), "y_m": round(max_y, 3)},
                ],
                "source_rule": "brief_materialization.roof_from_building_extent",
            },
            source_spec_id=project_spec.id,
            design_run_id=None,
            status="preliminary",
            source="ai",
        )
        db.add(roof_plane)
        await db.flush()

    existing_vertices = await db.execute(
        select(RoofPlaneBoundaryVertex).where(RoofPlaneBoundaryVertex.roof_plane_id == roof_plane.id)
    )
    if existing_vertices.scalars().first() is not None:
        return

    overhang = float(roof_plane.overhang_m or Decimal("0.600"))
    vertices = [
        (1, min_x - overhang, min_y - overhang, eave_elevation),
        (2, max_x + overhang, min_y - overhang, eave_elevation),
        (3, max_x + overhang, max_y + overhang, eave_elevation),
        (4, min_x - overhang, max_y + overhang, eave_elevation),
    ]
    for order, x_m, y_m, z_m in vertices:
        db.add(RoofPlaneBoundaryVertex(
            roof_plane_id=roof_plane.id,
            project_id=project.id,
            vertex_order=order,
            x_m=Decimal(str(round(x_m, 4))),
            y_m=Decimal(str(round(y_m, 4))),
            z_m=Decimal(str(round(z_m, 4))),
            status="preliminary",
            source="ai",
        ))


async def _ensure_foundation_sources(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None,
) -> None:
    """Create preliminary C4 source rows from the same runtime extent.

    This is still preliminary source data, not construction-grade signoff.
    It prevents C4 from passing on labels alone by giving the generator real
    structural grid, column, and footing rows to consume.
    """
    floor_result = await db.execute(
        select(Floor)
        .where(Floor.project_id == project.id)
        .order_by(Floor.floor_number)
    )
    first_floor = floor_result.scalars().first()
    if first_floor is None:
        return

    extent = await _project_wall_extent(db, project.id) or _fallback_building_extent(
        project_spec.spec_json or {}
    )
    min_x, min_y, max_x, max_y = extent
    grid_specs = [
        ("A", "X", min_x),
        ("B", "X", max_x),
        ("1", "Y", min_y),
        ("2", "Y", max_y),
    ]

    grid_by_key: dict[tuple[str, str], StructuralGrid] = {}
    existing_grid_result = await db.execute(
        select(StructuralGrid).where(StructuralGrid.project_id == project.id)
    )
    for grid in existing_grid_result.scalars().all():
        grid_by_key[(grid.axis_label, grid.axis_direction)] = grid

    for label, direction, position in grid_specs:
        key = (label, direction)
        if key in grid_by_key:
            continue
        grid = StructuralGrid(
            project_id=project.id,
            axis_label=label,
            axis_direction=direction,
            position_m=Decimal(str(round(position, 4))),
            properties={
                "source_rule": "brief_materialization.foundation_grid_from_extent",
            },
            source_spec_id=project_spec.id,
            design_run_id=None,
            status="preliminary",
            source="ai",
        )
        db.add(grid)
        await db.flush()
        grid_by_key[key] = grid

    existing_column_result = await db.execute(
        select(StructuralColumn).where(StructuralColumn.project_id == project.id)
    )
    columns = list(existing_column_result.scalars().all())
    if not columns:
        column_specs = [
            ("C-A1", min_x, min_y, ("A", "X"), ("1", "Y")),
            ("C-A2", min_x, max_y, ("A", "X"), ("2", "Y")),
            ("C-B1", max_x, min_y, ("B", "X"), ("1", "Y")),
            ("C-B2", max_x, max_y, ("B", "X"), ("2", "Y")),
        ]
        for label, x_m, y_m, grid_x_key, grid_y_key in column_specs:
            grid_x = grid_by_key.get(grid_x_key)
            grid_y = grid_by_key.get(grid_y_key)
            column = StructuralColumn(
                project_id=project.id,
                floor_id=first_floor.id,
                grid_x_id=grid_x.id if grid_x is not None else None,
                grid_y_id=grid_y.id if grid_y is not None else None,
                x_m=Decimal(str(round(x_m, 4))),
                y_m=Decimal(str(round(y_m, 4))),
                column_label=label,
                section_width_m=Decimal("0.200"),
                section_depth_m=Decimal("0.200"),
                section_type="rectangular",
                height_m=Decimal("2.80"),
                material="reinforced_concrete",
                properties={
                    "source_rule": "brief_materialization.foundation_column_from_grid",
                },
                source_spec_id=project_spec.id,
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
            db.add(column)
            await db.flush()
            columns.append(column)

    existing_footing_result = await db.execute(
        select(Footing).where(Footing.project_id == project.id)
    )
    if existing_footing_result.scalars().first() is not None:
        return

    for idx, column in enumerate(columns, start=1):
        db.add(Footing(
            project_id=project.id,
            column_id=column.id,
            footing_type="isolated",
            footing_type_code=f"F{idx}",
            x_m=Decimal(str(round(float(column.x_m) - 0.6, 4))),
            y_m=Decimal(str(round(float(column.y_m) - 0.6, 4))),
            depth_m=Decimal("0.300"),
            width_m=Decimal("1.200"),
            length_m=Decimal("1.200"),
            bearing_capacity_kpa=Decimal("150.00"),
            material="reinforced_concrete",
            properties={
                "soil_type": "assumed_stiff_clay",
                "source_rule": "brief_materialization.foundation_footing_from_column",
            },
            source_spec_id=project_spec.id,
            design_run_id=None,
            status="preliminary",
            source="ai",
        ))


async def _materialize_brief_geometry(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor_count: int,
    source_mapping_run_id: uuid.UUID | None,
) -> None:
    await _ensure_site_boundary(db, project, project_spec, source_mapping_run_id)
    await _ensure_section_lines(db, project, project_spec, source_mapping_run_id)
    await _ensure_roof_plane(db, project, project_spec, floor_count, source_mapping_run_id)
    await _ensure_foundation_sources(db, project, project_spec, source_mapping_run_id)


async def _upsert_rectangular_room_geometry(
    *,
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor: Floor,
    room: Room,
    x: float,
    y: float,
    width: float,
    length: float,
    layout_variant: str,
) -> None:
    """Move only preliminary geometry; confirmed or engineer rows stay fixed."""
    protected_statuses = {"confirmed", "verified"}
    protected_sources = {"engineer", "user"}
    start_x = Decimal(str(round(x, 4)))
    start_y = Decimal(str(round(y, 4)))
    end_x = Decimal(str(round(x + width, 4)))
    end_y = Decimal(str(round(y + length, 4)))

    vertex_result = await db.execute(
        select(RoomBoundaryVertex)
        .where(RoomBoundaryVertex.room_id == room.id)
        .order_by(RoomBoundaryVertex.vertex_order)
    )
    existing_vertices = list(vertex_result.scalars().all())
    wall_result = await db.execute(
        select(WallSegment)
        .where(WallSegment.room_id == room.id)
        .order_by(WallSegment.segment_order)
    )
    existing_walls = list(wall_result.scalars().all())

    # Geometry is one ownership unit. If either boundaries or walls were
    # confirmed by a person, leave the whole room untouched rather than
    # creating a mixed-source rectangle that downstream routes cannot trust.
    vertices_are_protected = any(
        vertex.status in protected_statuses or vertex.source in protected_sources
        for vertex in existing_vertices
    )
    walls_are_protected = any(
        wall.status in protected_statuses or wall.source in protected_sources
        for wall in existing_walls
    )
    if vertices_are_protected or walls_are_protected:
        return
    vertex_values = [
        (1, start_x, start_y),
        (2, end_x, start_y),
        (3, end_x, end_y),
        (4, start_x, end_y),
    ]
    vertices_by_order = {vertex.vertex_order: vertex for vertex in existing_vertices}
    for order, vertex_x, vertex_y in vertex_values:
        vertex = vertices_by_order.get(order)
        if vertex is None:
            vertex = RoomBoundaryVertex(
                room_id=room.id,
                project_id=project.id,
                floor_id=floor.id,
                vertex_order=order,
                is_arc_midpoint=False,
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
            db.add(vertex)
        vertex.x_m = vertex_x
        vertex.y_m = vertex_y
        vertex.source_spec_id = project_spec.id

    wall_values = [
        (1, start_x, start_y, end_x, start_y, True),
        (2, end_x, start_y, end_x, end_y, False),
        (3, end_x, end_y, start_x, end_y, True),
        (4, start_x, end_y, start_x, start_y, False),
    ]
    walls_by_order = {wall.segment_order: wall for wall in existing_walls}
    wall_ids: list[uuid.UUID] = []
    for order, wall_start_x, wall_start_y, wall_end_x, wall_end_y, exterior in wall_values:
        wall = walls_by_order.get(order)
        if wall is None:
            wall = WallSegment(
                room_id=room.id,
                project_id=project.id,
                floor_id=floor.id,
                segment_order=order,
                thickness_m=Decimal("0.15"),
                height_m=Decimal("2.80"),
                is_structural=False,
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
            db.add(wall)
        wall.start_x_m = wall_start_x
        wall.start_y_m = wall_start_y
        wall.end_x_m = wall_end_x
        wall.end_y_m = wall_end_y
        wall.is_exterior = exterior
        wall.source_spec_id = project_spec.id
        await db.flush()
        wall_ids.append(wall.id)

    opening_result = await db.execute(
        select(Opening).where(Opening.room_id == room.id)
    )
    existing_openings = list(opening_result.scalars().all())
    for opening in existing_openings:
        if opening.status not in protected_statuses and opening.source not in protected_sources:
            opening.source_spec_id = project_spec.id
            opening.position_along_wall_m = Decimal(
                str(
                    round(
                        min(
                            float(opening.position_along_wall_m or 0.5),
                            max(width - float(opening.width_m or 0.9), 0.1),
                        ),
                        4,
                    )
                )
            )
            opening.properties = {
                **dict(opening.properties or {}),
                "layout_variant": layout_variant,
                "source_status": "derived_preliminary",
            }
    if existing_openings:
        return

    db.add_all(
        [
            Opening(
                wall_segment_id=wall_ids[0],
                room_id=room.id,
                project_id=project.id,
                floor_id=floor.id,
                opening_type="door",
                opening_subtype="single_swing",
                width_m=Decimal("0.900"),
                height_m=Decimal("2.000"),
                sill_height_m=Decimal("0.000"),
                position_along_wall_m=Decimal(
                    str(round(min(1.0, max(width - 0.9, 0.1)), 4))
                ),
                properties={
                    "layout_variant": layout_variant,
                    "source_status": "derived_preliminary",
                },
                source_spec_id=project_spec.id,
                design_run_id=None,
                status="preliminary",
                source="ai",
            ),
            Opening(
                wall_segment_id=wall_ids[2],
                room_id=room.id,
                project_id=project.id,
                floor_id=floor.id,
                opening_type="window",
                opening_subtype="sliding",
                width_m=Decimal("1.200"),
                height_m=Decimal("1.500"),
                sill_height_m=Decimal("0.900"),
                position_along_wall_m=Decimal(
                    str(round(min(2.0, max(width - 1.2, 0.1)), 4))
                ),
                properties={
                    "layout_variant": layout_variant,
                    "source_status": "derived_preliminary",
                },
                source_spec_id=project_spec.id,
                design_run_id=None,
                status="preliminary",
                source="ai",
            ),
        ]
    )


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
    floor_to_floor_m = _extract_float(spec_json, "engineering", "floor_to_floor_m", default=3.0) or 3.0
    slab_thickness_m = _extract_slab_thickness_m(spec_json)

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
    layout_variant = select_layout_variant(spec_json, project.id)

    # Ensure at least one floor
    if floor_count < 1:
        floor_count = 1

    floors_created = 0
    floors_updated = 0
    rooms_created = 0
    rooms_updated = 0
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
                level_z_m=Decimal(str(round((floor_num - 1) * floor_to_floor_m, 3))),
                z_top_m=Decimal(str(round((floor_num - 1) * floor_to_floor_m, 3))),
                slab_thickness_m=Decimal(str(round(slab_thickness_m, 3))),
                status="preliminary",
                source_spec_id=project_spec.id,
            )
            db.add(floor)
            await db.flush()
            floors_created += 1
        else:
            floor = existing_floor
            next_level = Decimal(str(round((floor_num - 1) * floor_to_floor_m, 3)))
            next_slab = Decimal(str(round(slab_thickness_m, 3)))
            if floor.status != "confirmed":
                changed = False
                if floor.level_z_m != next_level:
                    floor.level_z_m = next_level
                    changed = True
                if floor.z_top_m != next_level:
                    floor.z_top_m = next_level
                    changed = True
                if floor.slab_thickness_m != next_slab:
                    floor.slab_thickness_m = next_slab
                    changed = True
                if floor.source_spec_id != project_spec.id:
                    floor.source_spec_id = project_spec.id
                    changed = True
                if changed:
                    floors_updated += 1
            else:
                if floor.level_z_m is None:
                    floor.level_z_m = next_level
                if floor.z_top_m is None:
                    floor.z_top_m = next_level
                if floor.slab_thickness_m is None:
                    floor.slab_thickness_m = next_slab

        # ── 4. Create/ensure Room rows for this floor ─────────────────────
        room_defs = per_floor_rooms[floor_num - 1] if floor_num - 1 < len(per_floor_rooms) else []

        planned_layout = generate_layout(
            [
                {
                    "id": uuid.uuid5(floor.id, room_def["room_code"]),
                    "name": room_def["name"],
                    "type": room_def["room_type"],
                    "width_m": ROOM_TYPE_DIMENSIONS.get(
                        room_def["room_type"], (4.0, 4.0)
                    )[0],
                    "length_m": ROOM_TYPE_DIMENSIONS.get(
                        room_def["room_type"], (4.0, 4.0)
                    )[1],
                    "area_m2": math.prod(
                        ROOM_TYPE_DIMENSIONS.get(room_def["room_type"], (4.0, 4.0))
                    ),
                }
                for room_def in room_defs
            ],
            floor.id,
            floor.name,
            floor.floor_number,
            variant=layout_variant,
        )
        planned_by_name = {room.name: room for room in planned_layout.rooms}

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
                room = existing_room
                changed = False
                if existing_room.source_spec_id != project_spec.id:
                    existing_room.source_spec_id = project_spec.id
                    changed = True
                if existing_room.source_mapping_run_id != source_mapping_run_id:
                    existing_room.source_mapping_run_id = source_mapping_run_id
                    changed = True
                if changed:
                    rooms_updated += 1
            else:
                width, length = ROOM_TYPE_DIMENSIONS.get(
                    room_def["room_type"], (4.0, 4.0)
                )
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

            planned_room = planned_by_name[room_def["name"]]
            await _upsert_rectangular_room_geometry(
                db=db,
                project=project,
                project_spec=project_spec,
                floor=floor,
                room=room,
                x=planned_room.x,
                y=planned_room.y,
                width=planned_room.width,
                length=planned_room.length,
                layout_variant=layout_variant,
            )

    await db.flush()
    await _materialize_brief_geometry(
        db,
        project,
        project_spec,
        floor_count,
        source_mapping_run_id,
    )
    await db.flush()
    return MaterializationSummary(
        floors_created=floors_created,
        floors_updated=floors_updated,
        rooms_created=rooms_created,
        rooms_updated=rooms_updated,
        rooms_preserved=rooms_preserved,
    )
