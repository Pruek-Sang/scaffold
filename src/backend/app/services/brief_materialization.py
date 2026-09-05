"""
Brief Materialization Service — Wave 2 Data Contract
=====================================================
Async service that materialises a ``ProjectSpec`` into a preliminary,
engineer-editable residential room program and persisted geometry.

Logic:
  1. Extract floor, bedroom, bathroom, and parking counts from ``spec_json``.
  2. Build a source-driven room program and select a stable layout variant.
  3. Create ``Floor`` rows if missing (idempotent by project_id + floor_number).
  4. Reconcile preliminary ``Room`` rows and remove stale preliminary output.
  5. Preserve confirmed or engineer-owned rooms and geometry.
  6. Persist boundaries, walls, and hosted openings for Canvas/PDF/DXF.
  7. Tag generated rows: ``status="preliminary"``, ``source="ai"``,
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

from app.models.bim_core import (
    Floor,
    Project,
    ProjectSpec,
    Room,
    Assumption,
    MissingInput,
)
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
    RoomLayout,
    generate_layout,
    select_layout_variant,
)
from app.services.calculators.opening_layout import (
    derive_preliminary_openings,
    derive_wall_adjacencies,
)
from app.services.calculators.room_program import (
    ROOM_DIMENSIONS_M,
    build_residential_room_program,
    normalize_room_dimension_overrides,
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


ROOM_TYPE_DIMENSIONS = ROOM_DIMENSIONS_M


def _extract_scalar(
    spec_json: dict[str, Any], *path: str, default: int | float | str | None = 1
) -> Any:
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


def _field_exists(spec_json: dict[str, Any], path: list[str]) -> bool:
    current: Any = spec_json
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return False
        current = current[key]
    if isinstance(current, dict) and "value" in current:
        return current["value"] is not None
    return current is not None and not isinstance(current, dict)


def _coerce_first_int_field(
    spec_json: dict[str, Any],
    paths: list[list[str]],
    default_val: int,
) -> tuple[int, list[dict[str, Any]], list[dict[str, Any]]]:
    """Read the first populated alias while recording one canonical fallback."""
    selected = next(
        (path for path in paths if _field_exists(spec_json, path)),
        paths[0],
    )
    return _coerce_int_field(spec_json, selected, default_val)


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
        assumptions.append(
            {
                "field_path": field_name,
                "assumption_text": f"Assumed {path[-1]} is {default_val} because it was missing in the brief.",
                "confidence": 0.5,
                "source": "default",
            }
        )
        missing_inputs.append(
            {
                "field_path": field_name,
                "reason": f"Missing {path[-1]} in project spec. Using default of {default_val}.",
                "severity": "warning",
            }
        )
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

        m = re.match(
            r"^(\d+)\s*(floor|bedroom|bed|bathroom|bath|parking|car|space|"
            r"story|stories|storey|storeys)s?$",
            val_clean.lower(),
        )
        if m:
            return int(m.group(1)), assumptions, missing_inputs

        raise ValueError(
            f"NEEDS_CLARIFICATION: Ambiguous or invalid value '{val}' for field '{field_name}'."
        )

    raise ValueError(
        f"NEEDS_CLARIFICATION: Invalid type {type(val)} for field '{field_name}'."
    )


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


def _extract_float(
    spec_json: dict[str, Any], *path: str, default: float | None = None
) -> float | None:
    return _coerce_float_value(
        _extract_scalar(spec_json, *path, default=None), default=default
    )


def _extract_slab_thickness_m(spec_json: dict[str, Any]) -> float:
    """Return structural slab thickness in meters from the current spec."""

    raw_value = (
        _extract_float(spec_json, "civil", "slab_thickness_m", default=None)
        or _extract_float(spec_json, "structure", "floor_thickness", default=None)
        or _extract_float(spec_json, "structure", "slab_thickness_mm", default=None)
        or 150.0
    )
    return raw_value if raw_value <= 1.0 else raw_value / 1000.0


def _derive_lot_dimensions(
    spec_json: dict[str, Any],
) -> tuple[float | None, float | None, str]:
    width_m = _extract_float(spec_json, "site", "lot_width") or _extract_float(
        spec_json, "site", "plot_width_m"
    )
    depth_m = _extract_float(spec_json, "site", "lot_depth") or _extract_float(
        spec_json, "site", "plot_depth_m"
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


def _site_design_intent(
    spec_json: dict[str, Any], width_m: float, depth_m: float
) -> dict[str, Any]:
    """Build traceable preliminary site intent from the Brief-owned lot rectangle."""

    def _first_site_value(*keys: str, default: float) -> float:
        for key in keys:
            value = _extract_float(spec_json, "site", key)
            if value is not None:
                return max(value, 0.0)
        return default

    front_m = _first_site_value(
        "setback_front", "front_setback_m", "setback_front_m", default=3.0
    )
    rear_m = _first_site_value(
        "setback_rear", "back_setback_m", "setback_rear_m", default=2.0
    )
    side_m = _first_site_value("setback_side", "side_setback_m", default=1.5)
    # Clamp the profile defaults so small lots still have a drawable envelope.
    front_m = min(front_m, max(depth_m * 0.3, 0.5))
    rear_m = min(rear_m, max(depth_m * 0.2, 0.5))
    side_m = min(side_m, max(width_m * 0.2, 0.5))

    source_status = "derived_preliminary"
    source_rule = "brief_materialization.site_design_intent/1"
    frontage_y = 0.0
    return {
        "setback_rules": {
            "front_m": round(front_m, 3),
            "rear_m": round(rear_m, 3),
            "left_m": round(side_m, 3),
            "right_m": round(side_m, 3),
        },
        "utility_connections": [
            {
                "id": "utility-water-candidate",
                "type": "water_service_candidate",
                "label": "PRELIMINARY WATER CONNECTION",
                "x_m": round(width_m * 0.15, 3),
                "y_m": frontage_y,
                "source_status": source_status,
                "source_rule": source_rule,
            },
            {
                "id": "utility-electrical-candidate",
                "type": "electrical_service_candidate",
                "label": "PRELIMINARY ELECTRICAL CONNECTION",
                "x_m": round(width_m * 0.85, 3),
                "y_m": frontage_y,
                "source_status": source_status,
                "source_rule": source_rule,
            },
        ],
        "access_points": [
            {
                "id": "frontage-access-candidate",
                "type": "driveway_candidate",
                "label": "PRELIMINARY SITE ACCESS",
                "x_m": round(width_m * 0.5, 3),
                "y_m": frontage_y,
                "source_status": source_status,
                "source_rule": source_rule,
            }
        ],
        "drainage_routes": [
            {
                "id": "site-drainage-candidate",
                "type": "surface_drainage_candidate",
                "label": "PRELIMINARY DRAINAGE - VERIFY GRADES",
                "points": [
                    {"x_m": round(width_m - side_m, 3), "y_m": round(depth_m - rear_m, 3)},
                    {"x_m": round(width_m - side_m, 3), "y_m": round(front_m, 3)},
                    {"x_m": round(width_m * 0.9, 3), "y_m": frontage_y},
                ],
                "source_status": source_status,
                "source_rule": source_rule,
            }
        ],
    }


async def _project_wall_extent(
    db: AsyncSession,
    project_id: uuid.UUID,
    source_spec_id: uuid.UUID,
) -> tuple[float, float, float, float] | None:
    result = await db.execute(
        select(WallSegment).where(
            WallSegment.project_id == project_id,
            WallSegment.source_spec_id == source_spec_id,
        )
    )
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


def _fallback_building_extent(
    spec_json: dict[str, Any],
) -> tuple[float, float, float, float]:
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
    width_m, depth_m, dimension_status = _derive_lot_dimensions(
        project_spec.spec_json or {}
    )
    if not width_m or not depth_m:
        return

    existing = await db.execute(
        select(SiteBoundaryVertex)
        .where(SiteBoundaryVertex.project_id == project.id)
        .order_by(SiteBoundaryVertex.vertex_order)
    )
    existing_vertices = list(existing.scalars().all())
    vertices = [
        (1, 0.0, 0.0, True),
        (2, width_m, 0.0, True),
        (3, width_m, depth_m, False),
        (4, 0.0, depth_m, False),
    ]
    design_intent = _site_design_intent(project_spec.spec_json or {}, width_m, depth_m)
    if existing_vertices:
        by_order = {vertex.vertex_order: vertex for vertex in existing_vertices}
        if set(by_order) != {1, 2, 3, 4}:
            return
        if any(
            vertex.source != "ai" or vertex.status != "preliminary"
            for vertex in existing_vertices
        ):
            return
        for order, x_m, y_m, is_road_frontage in vertices:
            vertex = by_order[order]
            vertex.x_m = Decimal(str(x_m))
            vertex.y_m = Decimal(str(y_m))
            vertex.distance_to_next_m = Decimal(
                str(width_m if order in (1, 3) else depth_m)
            )
            vertex.properties = {
                "is_road_frontage": is_road_frontage,
                "dimension_status": dimension_status,
                "source_rule": "brief_materialization.site_rect",
                **(design_intent if order == 1 else {}),
            }
            vertex.source_spec_id = project_spec.id
        return

    for order, x_m, y_m, is_road_frontage in vertices:
        db.add(
            SiteBoundaryVertex(
                project_id=project.id,
                vertex_order=order,
                x_m=Decimal(str(x_m)),
                y_m=Decimal(str(y_m)),
                distance_to_next_m=Decimal(
                    str(width_m if order in (1, 3) else depth_m)
                ),
                properties={
                    "is_road_frontage": is_road_frontage,
                    "dimension_status": dimension_status,
                    "source_rule": "brief_materialization.site_rect",
                    **(design_intent if order == 1 else {}),
                },
                source_spec_id=project_spec.id,
                # This geometry belongs to the spec.  BriefMappingRun ids are
                # provenance, not DesignRun ids; export loading treats NULL as the
                # immutable spec-level fallback for a later design run.
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
        )


async def _ensure_section_lines(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None,
) -> None:
    extent = await _project_wall_extent(
        db, project.id, project_spec.id
    ) or _fallback_building_extent(project_spec.spec_json or {})
    min_x, min_y, max_x, max_y = extent
    width = max(max_x - min_x, 4.0)
    depth = max(max_y - min_y, 4.0)
    lines = [
        (
            "A-A",
            min_x,
            min_y + depth / 2.0,
            max_x,
            min_y + depth / 2.0,
            "looking_north",
        ),
        ("B-B", min_x + width / 2.0, min_y, min_x + width / 2.0, max_y, "looking_east"),
    ]
    for section_id, sx, sy, ex, ey, direction in lines:
        existing = await db.execute(
            select(SectionLineORM).where(
                SectionLineORM.project_id == project.id,
                SectionLineORM.section_id == section_id,
            )
        )
        existing_line = existing.scalars().first()
        if existing_line is not None:
            if (
                existing_line.source == "ai"
                and existing_line.status == "preliminary"
                and existing_line.design_run_id is None
            ):
                existing_line.start_x_m = Decimal(str(round(sx, 4)))
                existing_line.start_y_m = Decimal(str(round(sy, 4)))
                existing_line.end_x_m = Decimal(str(round(ex, 4)))
                existing_line.end_y_m = Decimal(str(round(ey, 4)))
                existing_line.view_direction = direction
                existing_line.properties = {
                    "source_rule": "brief_materialization.wall_extent_section",
                    "source_status": "preliminary",
                }
                existing_line.source_spec_id = project_spec.id
            continue
        db.add(
            SectionLineORM(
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
            )
        )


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
    extent = await _project_wall_extent(
        db, project.id, project_spec.id
    ) or _fallback_building_extent(spec_json)
    min_x, min_y, max_x, max_y = extent
    f2f = (
        _extract_float(spec_json, "engineering", "floor_to_floor_m", default=3.0) or 3.0
    )
    slope = _extract_float(spec_json, "roof", "slope", default=None)
    if slope is None:
        slope = _extract_float(spec_json, "roof", "roof_slope", default=25.0) or 25.0
    roof_type = str(
        _extract_scalar(spec_json, "roof", "type", default="gable_roof") or "gable_roof"
    )
    material = str(
        _extract_scalar(spec_json, "roof", "material", default="metal_sheet")
        or "metal_sheet"
    )
    overhang = _extract_float(spec_json, "roof", "overhang_m", default=0.5) or 0.5
    if overhang <= 0:
        overhang = 0.5
    eave_elevation = max(float(floor_count) * f2f, f2f)
    ridge_elevation = eave_elevation + max(
        (max_y - min_y) / 2.0 * math.tan(math.radians(slope)), 0.6
    )

    roof_is_rebasable = bool(
        roof_plane is not None
        and roof_plane.source == "ai"
        and roof_plane.status == "preliminary"
        and roof_plane.design_run_id is None
    )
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
            overhang_m=Decimal(str(round(overhang, 3))),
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
        roof_is_rebasable = True
    elif roof_is_rebasable:
        roof_plane.roof_type_code = roof_type
        roof_plane.slope_deg = Decimal(str(round(slope, 2)))
        roof_plane.slope_direction_deg = Decimal("90.0")
        roof_plane.ridge_elevation_m = Decimal(str(round(ridge_elevation, 3)))
        roof_plane.eave_elevation_m = Decimal(str(round(eave_elevation, 3)))
        roof_plane.material = material
        roof_plane.overhang_m = Decimal(str(round(overhang, 3)))
        roof_plane.properties = {
            "drainage_type": "gutter_downspout",
            "downspout_positions": [
                {"x_m": round(min_x, 3), "y_m": round(min_y, 3)},
                {"x_m": round(max_x, 3), "y_m": round(max_y, 3)},
            ],
            "source_rule": "brief_materialization.roof_from_building_extent",
        }
        roof_plane.source_spec_id = project_spec.id
    else:
        return

    existing_vertices = await db.execute(
        select(RoofPlaneBoundaryVertex)
        .where(RoofPlaneBoundaryVertex.roof_plane_id == roof_plane.id)
        .order_by(RoofPlaneBoundaryVertex.vertex_order)
    )
    existing_vertex_rows = list(existing_vertices.scalars().all())
    overhang = float(roof_plane.overhang_m or Decimal("0.500"))
    vertices = [
        (1, min_x - overhang, min_y - overhang, eave_elevation),
        (2, max_x + overhang, min_y - overhang, eave_elevation),
        (3, max_x + overhang, max_y + overhang, eave_elevation),
        (4, min_x - overhang, max_y + overhang, eave_elevation),
    ]
    if existing_vertex_rows:
        by_order = {vertex.vertex_order: vertex for vertex in existing_vertex_rows}
        if set(by_order) != {1, 2, 3, 4}:
            return
        if any(
            vertex.source != "ai" or vertex.status != "preliminary"
            for vertex in existing_vertex_rows
        ):
            return
        for order, x_m, y_m, z_m in vertices:
            vertex = by_order[order]
            vertex.x_m = Decimal(str(round(x_m, 4)))
            vertex.y_m = Decimal(str(round(y_m, 4)))
            vertex.z_m = Decimal(str(round(z_m, 4)))
        return

    for order, x_m, y_m, z_m in vertices:
        db.add(
            RoofPlaneBoundaryVertex(
                roof_plane_id=roof_plane.id,
                project_id=project.id,
                vertex_order=order,
                x_m=Decimal(str(round(x_m, 4))),
                y_m=Decimal(str(round(y_m, 4))),
                z_m=Decimal(str(round(z_m, 4))),
                status="preliminary",
                source="ai",
            )
        )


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
        select(Floor).where(Floor.project_id == project.id).order_by(Floor.floor_number)
    )
    first_floor = floor_result.scalars().first()
    if first_floor is None:
        return

    extent = await _project_wall_extent(
        db, project.id, project_spec.id
    ) or _fallback_building_extent(project_spec.spec_json or {})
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
        existing_grid = grid_by_key.get(key)
        if existing_grid is not None:
            if (
                existing_grid.source == "ai"
                and existing_grid.status == "preliminary"
                and existing_grid.design_run_id is None
            ):
                existing_grid.position_m = Decimal(str(round(position, 4)))
                existing_grid.properties = {
                    "source_rule": "brief_materialization.foundation_grid_from_extent",
                }
                existing_grid.source_spec_id = project_spec.id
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
    column_specs = [
        ("C-A1", min_x, min_y, ("A", "X"), ("1", "Y")),
        ("C-A2", min_x, max_y, ("A", "X"), ("2", "Y")),
        ("C-B1", max_x, min_y, ("B", "X"), ("1", "Y")),
        ("C-B2", max_x, max_y, ("B", "X"), ("2", "Y")),
    ]
    columns_by_label = {column.column_label: column for column in columns}
    for label, x_m, y_m, grid_x_key, grid_y_key in column_specs:
        existing_column = columns_by_label.get(label)
        if existing_column is not None:
            if (
                existing_column.source == "ai"
                and existing_column.status == "preliminary"
                and existing_column.design_run_id is None
            ):
                grid_x = grid_by_key.get(grid_x_key)
                grid_y = grid_by_key.get(grid_y_key)
                existing_column.floor_id = first_floor.id
                existing_column.grid_x_id = grid_x.id if grid_x is not None else None
                existing_column.grid_y_id = grid_y.id if grid_y is not None else None
                existing_column.x_m = Decimal(str(round(x_m, 4)))
                existing_column.y_m = Decimal(str(round(y_m, 4)))
                existing_column.source_spec_id = project_spec.id
            continue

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
        columns_by_label[label] = column

    existing_footing_result = await db.execute(
        select(Footing).where(Footing.project_id == project.id)
    )
    existing_footings = list(existing_footing_result.scalars().all())
    footing_by_column_id = {
        footing.column_id: footing
        for footing in existing_footings
        if footing.column_id is not None
    }

    for idx, column in enumerate(columns, start=1):
        existing_footing = footing_by_column_id.get(column.id)
        if existing_footing is not None:
            if (
                existing_footing.source == "ai"
                and existing_footing.status == "preliminary"
                and existing_footing.design_run_id is None
            ):
                existing_footing.x_m = Decimal(str(round(float(column.x_m) - 0.6, 4)))
                existing_footing.y_m = Decimal(str(round(float(column.y_m) - 0.6, 4)))
                existing_footing.source_spec_id = project_spec.id
            continue
        db.add(
            Footing(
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
            )
        )


async def _materialize_brief_geometry(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor_count: int,
    source_mapping_run_id: uuid.UUID | None,
) -> None:
    await _ensure_site_boundary(db, project, project_spec, source_mapping_run_id)
    await _ensure_section_lines(db, project, project_spec, source_mapping_run_id)
    await _ensure_roof_plane(
        db, project, project_spec, floor_count, source_mapping_run_id
    )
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
        .where(
            RoomBoundaryVertex.room_id == room.id,
            RoomBoundaryVertex.design_run_id.is_(None),
        )
        .order_by(RoomBoundaryVertex.vertex_order)
    )
    existing_vertices = list(vertex_result.scalars().all())
    wall_result = await db.execute(
        select(WallSegment)
        .where(
            WallSegment.room_id == room.id,
            WallSegment.design_run_id.is_(None),
        )
        .order_by(WallSegment.segment_order)
    )
    existing_walls = list(wall_result.scalars().all())
    opening_result = await db.execute(
        select(Opening).where(
            Opening.room_id == room.id,
            Opening.design_run_id.is_(None),
        )
    )
    existing_openings = list(opening_result.scalars().all())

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
    openings_are_protected = any(
        opening.status in protected_statuses or opening.source in protected_sources
        for opening in existing_openings
    )
    if vertices_are_protected or walls_are_protected or openings_are_protected:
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
    for (
        order,
        wall_start_x,
        wall_start_y,
        wall_end_x,
        wall_end_y,
        exterior,
    ) in wall_values:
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

    # Openings are generated after every room on the floor has geometry. A
    # per-room default cannot distinguish an internal shared edge from an
    # exterior wall and was the source of generic/fake floor plans.


async def _rebase_protected_room_geometry(
    *,
    db: AsyncSession,
    room_id: uuid.UUID,
    project_spec_id: uuid.UUID,
) -> None:
    """Bind unchanged protected geometry to the latest equivalent room spec."""
    boundary_result = await db.execute(
        select(RoomBoundaryVertex).where(
            RoomBoundaryVertex.room_id == room_id,
            RoomBoundaryVertex.design_run_id.is_(None),
        )
    )
    for boundary in boundary_result.scalars().all():
        boundary.source_spec_id = project_spec_id

    wall_result = await db.execute(
        select(WallSegment).where(
            WallSegment.room_id == room_id,
            WallSegment.design_run_id.is_(None),
        )
    )
    for wall in wall_result.scalars().all():
        wall.source_spec_id = project_spec_id

    opening_result = await db.execute(
        select(Opening).where(
            Opening.room_id == room_id,
            Opening.design_run_id.is_(None),
        )
    )
    for opening in opening_result.scalars().all():
        opening.source_spec_id = project_spec_id


async def _refresh_preliminary_floor_openings(
    *,
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor: Floor,
    layout_variant: str,
) -> None:
    """Rebuild AI-owned openings from the complete floor topology."""
    protected_statuses = {"confirmed", "verified"}
    protected_sources = {"engineer", "user"}

    room_result = await db.execute(
        select(Room).where(Room.floor_id == floor.id).order_by(Room.sort_order)
    )
    rooms = list(room_result.scalars().all())
    vertex_result = await db.execute(
        select(RoomBoundaryVertex)
        .where(
            RoomBoundaryVertex.floor_id == floor.id,
            RoomBoundaryVertex.design_run_id.is_(None),
        )
        .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
    )
    vertices_by_room: dict[uuid.UUID, list[RoomBoundaryVertex]] = {}
    for vertex in vertex_result.scalars().all():
        vertices_by_room.setdefault(vertex.room_id, []).append(vertex)

    layouts: list[RoomLayout] = []
    for room in rooms:
        vertices = vertices_by_room.get(room.id, [])
        if len(vertices) < 3:
            continue
        xs = [float(vertex.x_m) for vertex in vertices]
        ys = [float(vertex.y_m) for vertex in vertices]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        layouts.append(
            RoomLayout(
                room_id=room.id,
                name=room.name,
                x=min_x,
                y=min_y,
                width=max(max_x - min_x, 0.01),
                length=max(max_y - min_y, 0.01),
                area_m2=float(room.area_sqm or ((max_x - min_x) * (max_y - min_y))),
                room_type=room.room_type,
                floor_id=floor.id,
            )
        )

    wall_result = await db.execute(
        select(WallSegment)
        .where(
            WallSegment.floor_id == floor.id,
            WallSegment.design_run_id.is_(None),
        )
        .order_by(WallSegment.room_id, WallSegment.segment_order)
    )
    walls = list(wall_result.scalars().all())
    walls_by_key = {(wall.room_id, wall.segment_order): wall for wall in walls}
    adjacencies = derive_wall_adjacencies(layouts)
    adjacency_by_key = {
        (adjacency.room_id, adjacency.wall_order): adjacency
        for adjacency in adjacencies
    }

    for wall in walls:
        if wall.status in protected_statuses or wall.source in protected_sources:
            continue
        adjacency = adjacency_by_key.get((wall.room_id, wall.segment_order))
        wall.is_exterior = adjacency is None
        adjacent_wall = (
            walls_by_key.get(
                (adjacency.neighbor_room_id, adjacency.neighbor_wall_order)
            )
            if adjacency is not None
            else None
        )
        wall.adjacent_wall_segment_id = (
            adjacent_wall.id if adjacent_wall is not None else None
        )
        wall.source_spec_id = project_spec.id

    protected_room_ids: set[uuid.UUID] = {
        room.id
        for room in rooms
        if str(getattr(room, "status", "") or "") in protected_statuses
        or str(getattr(room, "source", "") or "") in protected_sources
    }
    protected_room_ids.update(
        room_id
        for room_id, vertices in vertices_by_room.items()
        if any(
            vertex.status in protected_statuses or vertex.source in protected_sources
            for vertex in vertices
        )
    )
    protected_room_ids.update(
        wall.room_id
        for wall in walls
        if wall.status in protected_statuses or wall.source in protected_sources
    )

    opening_result = await db.execute(
        select(Opening).where(
            Opening.floor_id == floor.id,
            Opening.design_run_id.is_(None),
        )
    )
    existing_openings = list(opening_result.scalars().all())
    for opening in existing_openings:
        if (
            opening.room_id in protected_room_ids
            or opening.status in protected_statuses
            or opening.source in protected_sources
        ):
            protected_room_ids.add(opening.room_id)
            continue
        await db.delete(opening)
    await db.flush()

    for opening_spec in derive_preliminary_openings(layouts):
        if opening_spec.room_id in protected_room_ids:
            continue
        host_wall = walls_by_key.get((opening_spec.room_id, opening_spec.wall_order))
        if host_wall is None:
            continue
        db.add(
            Opening(
                wall_segment_id=host_wall.id,
                room_id=opening_spec.room_id,
                project_id=project.id,
                floor_id=floor.id,
                opening_type=opening_spec.opening_type,
                opening_subtype=opening_spec.opening_subtype,
                width_m=Decimal(str(opening_spec.width_m)),
                height_m=Decimal(str(opening_spec.height_m)),
                sill_height_m=Decimal(str(opening_spec.sill_height_m)),
                position_along_wall_m=Decimal(str(opening_spec.position_along_wall_m)),
                swing_direction=opening_spec.swing_direction,
                swing_side=opening_spec.swing_side,
                connects_to_room_id=opening_spec.connects_to_room_id,
                properties={
                    "layout_variant": layout_variant,
                    "source_status": "derived_preliminary",
                    "source_rule": opening_spec.source_rule,
                },
                source_spec_id=host_wall.source_spec_id or project_spec.id,
                design_run_id=None,
                status="preliminary",
                source="ai",
                confidence=Decimal("0.65"),
            )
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

    # ── 1. Extract the Brief-owned residential program ────────────────────
    floor_count, floor_assumptions, floor_missing = _coerce_int_field(
        spec_json, ["program", "floor_count"], default_val=1
    )
    bedroom_count, bed_assumptions, bed_missing = _coerce_int_field(
        spec_json, ["program", "bedroom_count"], default_val=3
    )
    bathroom_count, bath_assumptions, bath_missing = _coerce_int_field(
        spec_json, ["program", "bathroom_count"], default_val=2
    )
    car_count, car_assumptions, car_missing = _coerce_first_int_field(
        spec_json,
        [
            ["program", "parking_count"],
            ["program", "car_parking"],
            ["program", "car_count"],
            ["site", "car_count"],
            ["site", "car_parking"],
        ],
        default_val=1,
    )
    if floor_count < 1 or bedroom_count < 1 or bathroom_count < 1 or car_count < 0:
        raise ValueError(
            "NEEDS_CLARIFICATION: floor, bedroom, and bathroom counts must be "
            "positive; parking count cannot be negative."
        )
    floor_to_floor_m = (
        _extract_float(spec_json, "engineering", "floor_to_floor_m", default=3.0) or 3.0
    )
    slab_thickness_m = _extract_slab_thickness_m(spec_json)

    # Persist assumptions and missing inputs if any
    all_assumptions = (
        floor_assumptions + bed_assumptions + bath_assumptions + car_assumptions
    )
    all_missing = floor_missing + bed_missing + bath_missing + car_missing
    for item in all_assumptions:
        stmt_exist = select(Assumption).where(
            Assumption.project_spec_id == project_spec.id,
            Assumption.field_path == item["field_path"],
        )
        res_exist = await db.execute(stmt_exist)
        if res_exist.scalars().first() is None:
            ass_obj = Assumption(
                project_spec_id=project_spec.id,
                field_path=item["field_path"],
                assumption_text=item["assumption_text"],
                confidence=item["confidence"],
                source=item["source"],
                status="unknown",
            )
            db.add(ass_obj)

    for item in all_missing:
        mi_stmt_exist = select(MissingInput).where(
            MissingInput.project_spec_id == project_spec.id,
            MissingInput.field_path == item["field_path"],
        )
        res_exist = await db.execute(mi_stmt_exist)
        if res_exist.scalars().first() is None:
            mi_obj = MissingInput(
                project_spec_id=project_spec.id,
                field_path=item["field_path"],
                reason=item["reason"],
                severity=item["severity"],
            )
            db.add(mi_obj)

    await db.flush()
    if all_missing:
        missing_fields = ", ".join(
            sorted(str(item["field_path"]) for item in all_missing)
        )
        raise ValueError(
            "NEEDS_CLARIFICATION: required residential program fields are "
            f"missing ({missing_fields}); no default room program was persisted."
        )

    # ── 2. Build the room program; spatial packing remains a later step ───
    dimension_overrides = normalize_room_dimension_overrides(
        _extract_scalar(spec_json, "program", "room_dimensions", default=None)
    )
    per_floor_rooms = build_residential_room_program(
        floor_count=floor_count,
        bedroom_count=bedroom_count,
        bathroom_count=bathroom_count,
        car_count=car_count,
        dimension_overrides=dimension_overrides,
    )
    for room_def in (room for floor_rooms in per_floor_rooms for room in floor_rooms):
        if room_def["dimension_source"] != "standard_preliminary":
            continue
        field_path = f"program.rooms.{room_def['room_code']}.dimensions"
        existing_assumption = await db.execute(
            select(Assumption).where(
                Assumption.project_spec_id == project_spec.id,
                Assumption.field_path == field_path,
            )
        )
        if existing_assumption.scalars().first() is None:
            db.add(
                Assumption(
                    project_spec_id=project_spec.id,
                    field_path=field_path,
                    assumption_text=(
                        f"Preliminary {room_def['room_type']} dimensions "
                        f"{room_def['width_m']}m x {room_def['length_m']}m use "
                        f"rule {room_def['dimension_rule']} and require engineer review."
                    ),
                    confidence=Decimal("0.60"),
                    source="design_rule",
                    status="unknown",
                )
            )
    await db.flush()
    layout_variant = select_layout_variant(spec_json, project.id)

    floors_created = 0
    floors_updated = 0
    rooms_created = 0
    rooms_updated = 0
    rooms_preserved = 0

    existing_floor_result = await db.execute(
        select(Floor).where(Floor.project_id == project.id)
    )
    for stale_floor in existing_floor_result.scalars().all():
        if stale_floor.floor_number <= floor_count:
            continue
        if stale_floor.status == "confirmed":
            raise ValueError(
                "NEEDS_ENGINEER_RECONFIRMATION: latest Brief removes confirmed "
                f"floor {stale_floor.floor_number}; no mixed-spec plan was persisted."
            )
        await db.delete(stale_floor)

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
                confirmed_values = (
                    ("level_z_m", floor.level_z_m, next_level),
                    ("z_top_m", floor.z_top_m, next_level),
                    ("slab_thickness_m", floor.slab_thickness_m, next_slab),
                )
                conflicts = [
                    field_name
                    for field_name, current_value, next_value in confirmed_values
                    if current_value is not None and current_value != next_value
                ]
                if conflicts:
                    raise ValueError(
                        "NEEDS_ENGINEER_RECONFIRMATION: latest Brief changes "
                        f"confirmed floor {floor_num} fields ({', '.join(conflicts)})."
                    )
                floor.level_z_m = next_level
                floor.z_top_m = next_level
                floor.slab_thickness_m = next_slab
                floor.source_spec_id = project_spec.id

        # ── 4. Create/ensure Room rows for this floor ─────────────────────
        room_defs = (
            per_floor_rooms[floor_num - 1]
            if floor_num - 1 < len(per_floor_rooms)
            else []
        )

        planned_layout = generate_layout(
            [
                {
                    "id": uuid.uuid5(floor.id, room_def["room_code"]),
                    "name": room_def["name"],
                    "type": room_def["room_type"],
                    "width_m": room_def["width_m"],
                    "length_m": room_def["length_m"],
                    "area_m2": room_def["width_m"] * room_def["length_m"],
                }
                for room_def in room_defs
            ],
            floor.id,
            floor.name,
            floor.floor_number,
            variant=layout_variant,
        )
        planned_by_name = {room.name: room for room in planned_layout.rooms}
        existing_room_result = await db.execute(
            select(Room).where(Room.floor_id == floor.id)
        )
        existing_rooms = list(existing_room_result.scalars().all())
        existing_by_code = {room.room_code: room for room in existing_rooms}
        existing_by_identity = {
            (room.name, room.room_type): room for room in existing_rooms
        }
        target_room_ids: set[uuid.UUID] = set()

        for room_def in room_defs:
            room_code: str = room_def["room_code"]
            next_width = Decimal(str(room_def["width_m"]))
            next_length = Decimal(str(room_def["length_m"]))
            next_area = Decimal(str(room_def["width_m"] * room_def["length_m"]))
            existing_room = existing_by_code.get(room_code) or existing_by_identity.get(
                (room_def["name"], room_def["room_type"])
            )

            if existing_room is not None:
                if existing_room.status == "confirmed":
                    conflicts = [
                        field_name
                        for field_name, next_value in (
                            ("name", room_def["name"]),
                            ("room_type", room_def["room_type"]),
                            ("width_m", next_width),
                            ("length_m", next_length),
                            ("area_sqm", next_area),
                        )
                        if getattr(existing_room, field_name) != next_value
                    ]
                    if conflicts:
                        raise ValueError(
                            "NEEDS_ENGINEER_RECONFIRMATION: latest Brief changes "
                            f"confirmed room {existing_room.room_code} fields "
                            f"({', '.join(conflicts)})."
                        )
                    existing_room.source_spec_id = project_spec.id
                    # ``None`` means this reconciliation is repairing the
                    # current Brief-owned geometry, not deliberately erasing
                    # the mapping-run provenance captured when the room was
                    # first materialized.
                    if source_mapping_run_id is not None:
                        existing_room.source_mapping_run_id = source_mapping_run_id
                    await _rebase_protected_room_geometry(
                        db=db,
                        room_id=existing_room.id,
                        project_spec_id=project_spec.id,
                    )
                    target_room_ids.add(existing_room.id)
                    rooms_preserved += 1
                    continue
                room = existing_room
                changed = False
                for field_name, next_value in (
                    ("name", room_def["name"]),
                    ("room_type", room_def["room_type"]),
                    ("sort_order", room_def["sort_order"]),
                    ("width_m", next_width),
                    ("length_m", next_length),
                    ("area_sqm", next_area),
                ):
                    if getattr(existing_room, field_name) != next_value:
                        setattr(existing_room, field_name, next_value)
                        changed = True
                if existing_room.source_spec_id != project_spec.id:
                    existing_room.source_spec_id = project_spec.id
                    changed = True
                if (
                    source_mapping_run_id is not None
                    and existing_room.source_mapping_run_id != source_mapping_run_id
                ):
                    existing_room.source_mapping_run_id = source_mapping_run_id
                    changed = True
                if changed:
                    rooms_updated += 1
            else:
                width = room_def["width_m"]
                length = room_def["length_m"]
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

            target_room_ids.add(room.id)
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

        for stale_room in existing_rooms:
            if stale_room.id in target_room_ids:
                continue
            if stale_room.status == "confirmed":
                raise ValueError(
                    "NEEDS_ENGINEER_RECONFIRMATION: latest Brief removes "
                    f"confirmed room {stale_room.room_code}; no mixed-spec "
                    "plan was persisted."
                )
            await db.delete(stale_room)
        await db.flush()

        await _refresh_preliminary_floor_openings(
            db=db,
            project=project,
            project_spec=project_spec,
            floor=floor,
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
