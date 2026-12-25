"""Immutable architectural geometry snapshots bound to a design run.

The editable Floor/Room tables represent the project's current Brief state.
Each completed design run therefore records the exact room program and
architectural geometry it consumed inside ``DesignRun.input_snapshot``.
Canvas and document exports can then reproduce an older run without reading a
newer mutable project layout.
"""

from __future__ import annotations

import uuid
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, Mapping, Sequence, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.geometry_selection import select_atomic_geometry_by_room

ARCHITECTURE_SNAPSHOT_KEY = "architecture_geometry"
ARCHITECTURE_SNAPSHOT_SCHEMA = "scaffold.architecture_geometry_snapshot/2"

ANCILLARY_GEOMETRY_FIELDS: dict[str, tuple[str, ...]] = {
    "site_boundary_vertices": (
        "id",
        "project_id",
        "vertex_order",
        "x_m",
        "y_m",
        "is_curved",
        "bearing_deg",
        "distance_to_next_m",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
    "roof_planes": (
        "id",
        "project_id",
        "floor_id",
        "roof_type_code",
        "plane_label",
        "slope_deg",
        "slope_direction_deg",
        "ridge_elevation_m",
        "eave_elevation_m",
        "overhang_m",
        "material",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
    "roof_plane_boundary_vertices": (
        "id",
        "roof_plane_id",
        "project_id",
        "vertex_order",
        "x_m",
        "y_m",
        "z_m",
        "status",
        "source",
        "confidence",
    ),
    "structural_grids": (
        "id",
        "project_id",
        "axis_label",
        "axis_direction",
        "position_m",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
    "columns": (
        "id",
        "project_id",
        "floor_id",
        "room_id",
        "grid_x_id",
        "grid_y_id",
        "x_m",
        "y_m",
        "column_label",
        "section_width_m",
        "section_depth_m",
        "section_type",
        "height_m",
        "material",
        "catalog_ref",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
    "footings": (
        "id",
        "project_id",
        "column_id",
        "wall_segment_id",
        "footing_type",
        "footing_type_code",
        "x_m",
        "y_m",
        "depth_m",
        "width_m",
        "length_m",
        "bearing_capacity_kpa",
        "material",
        "catalog_ref",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
    "grade_beams": (
        "id",
        "project_id",
        "floor_id",
        "start_x_m",
        "start_y_m",
        "end_x_m",
        "end_y_m",
        "width_m",
        "depth_m",
        "material",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
    "section_lines": (
        "id",
        "project_id",
        "section_id",
        "start_x_m",
        "start_y_m",
        "end_x_m",
        "end_y_m",
        "view_direction",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
    "stair_shafts": (
        "id",
        "project_id",
        "floor_id",
        "shaft_label",
        "bottom_floor_number",
        "top_floor_number",
        "x_m",
        "y_m",
        "width_m",
        "length_m",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
    "riser_zones": (
        "id",
        "project_id",
        "floor_id",
        "zone_label",
        "discipline",
        "x_m",
        "y_m",
        "width_m",
        "depth_m",
        "properties",
        "source_spec_id",
        "design_run_id",
        "status",
        "source",
        "confidence",
    ),
}

ANCILLARY_UUID_FIELDS = frozenset(
    {
        "id",
        "project_id",
        "floor_id",
        "room_id",
        "roof_plane_id",
        "grid_x_id",
        "grid_y_id",
        "column_id",
        "wall_segment_id",
        "source_spec_id",
        "design_run_id",
    }
)


@dataclass(frozen=True)
class ArchitectureGeometrySnapshot:
    floors: list[SimpleNamespace]
    rooms: list[SimpleNamespace]
    boundaries: list[SimpleNamespace]
    walls: list[SimpleNamespace]
    openings: list[SimpleNamespace]
    ancillary_geometry: dict[str, list[SimpleNamespace]]
    lineage_by_room: dict[uuid.UUID, str]


def _uuid_text(value: Any) -> str | None:
    return str(value) if value is not None else None


def _number(value: Any) -> float | None:
    return float(value) if value is not None else None


def _json_value(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _serialize_ancillary_row(row: Any, fields: Sequence[str]) -> dict[str, Any]:
    return {field: _json_value(getattr(row, field, None)) for field in fields}


def _hydrate_ancillary_row(row: dict[str, Any]) -> SimpleNamespace:
    values: dict[str, Any] = {}
    for field, value in row.items():
        if value is not None and field in ANCILLARY_UUID_FIELDS:
            values[field] = uuid.UUID(str(value))
        else:
            values[field] = deepcopy(value)
    return SimpleNamespace(**values)


async def load_architecture_ancillary_geometry(
    db: AsyncSession,
    *,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
) -> dict[str, list[Any]]:
    """Load spec-owned architecture rows before they can be mutated by a later Brief."""
    from app.models.geometry_runtime import (
        Footing,
        GradeBeamORM,
        RiserZone,
        RoofPlane,
        RoofPlaneBoundaryVertex,
        SectionLineORM,
        SiteBoundaryVertex,
        StairShaft,
        StructuralColumn,
        StructuralGrid,
    )

    model_by_key: dict[str, Any] = {
        "site_boundary_vertices": SiteBoundaryVertex,
        "roof_planes": RoofPlane,
        "structural_grids": StructuralGrid,
        "columns": StructuralColumn,
        "footings": Footing,
        "grade_beams": GradeBeamORM,
        "section_lines": SectionLineORM,
        "stair_shafts": StairShaft,
        "riser_zones": RiserZone,
    }
    rows_by_key: dict[str, list[Any]] = {key: [] for key in ANCILLARY_GEOMETRY_FIELDS}
    for key, model in model_by_key.items():
        result = await db.execute(
            select(model).where(
                model.project_id == project_id,
                model.source_spec_id == spec_id,
                model.design_run_id.is_(None),
            )
        )
        rows_by_key[key] = list(result.scalars().all())

    roof_ids = [row.id for row in rows_by_key["roof_planes"]]
    if roof_ids:
        result = await db.execute(
            select(RoofPlaneBoundaryVertex)
            .where(RoofPlaneBoundaryVertex.roof_plane_id.in_(roof_ids))
            .order_by(
                RoofPlaneBoundaryVertex.roof_plane_id,
                RoofPlaneBoundaryVertex.vertex_order,
            )
        )
        rows_by_key["roof_plane_boundary_vertices"] = list(result.scalars().all())
    return rows_by_key


def _serialize_floor(floor: Any) -> dict[str, Any]:
    return {
        "id": _uuid_text(floor.id),
        "project_id": _uuid_text(floor.project_id),
        "floor_number": int(floor.floor_number),
        "name": str(floor.name),
        "area_sqm": _number(getattr(floor, "area_sqm", None)),
        "level_z_m": _number(getattr(floor, "level_z_m", None)),
        "z_top_m": _number(getattr(floor, "z_top_m", None)),
        "slab_thickness_m": _number(getattr(floor, "slab_thickness_m", None)),
        "status": str(getattr(floor, "status", "preliminary")),
        "source_spec_id": _uuid_text(getattr(floor, "source_spec_id", None)),
    }


def _serialize_room(room: Any) -> dict[str, Any]:
    return {
        "id": _uuid_text(room.id),
        "project_id": _uuid_text(room.project_id),
        "floor_id": _uuid_text(room.floor_id),
        "room_code": str(room.room_code),
        "name": str(room.name),
        "room_type": str(room.room_type),
        "area_sqm": _number(getattr(room, "area_sqm", None)),
        "width_m": _number(getattr(room, "width_m", None)),
        "length_m": _number(getattr(room, "length_m", None)),
        "sort_order": int(getattr(room, "sort_order", 0)),
        "status": str(getattr(room, "status", "preliminary")),
        "source": str(getattr(room, "source", "ai")),
        "confidence": _number(getattr(room, "confidence", None)),
        "source_spec_id": _uuid_text(getattr(room, "source_spec_id", None)),
    }


def _serialize_boundary(row: Any) -> dict[str, Any]:
    return {
        "id": _uuid_text(row.id),
        "room_id": _uuid_text(row.room_id),
        "project_id": _uuid_text(row.project_id),
        "floor_id": _uuid_text(row.floor_id),
        "vertex_order": int(row.vertex_order),
        "x_m": float(row.x_m),
        "y_m": float(row.y_m),
        "is_arc_midpoint": bool(getattr(row, "is_arc_midpoint", False)),
        "source_spec_id": _uuid_text(getattr(row, "source_spec_id", None)),
        "source_geometry_design_run_id": _uuid_text(
            getattr(row, "design_run_id", None)
        ),
        "status": str(getattr(row, "status", "preliminary")),
        "source": str(getattr(row, "source", "ai")),
        "confidence": _number(getattr(row, "confidence", None)),
    }


def _serialize_wall(row: Any) -> dict[str, Any]:
    return {
        "id": _uuid_text(row.id),
        "room_id": _uuid_text(row.room_id),
        "project_id": _uuid_text(row.project_id),
        "floor_id": _uuid_text(row.floor_id),
        "segment_order": int(row.segment_order),
        "start_x_m": float(row.start_x_m),
        "start_y_m": float(row.start_y_m),
        "end_x_m": float(row.end_x_m),
        "end_y_m": float(row.end_y_m),
        "thickness_m": float(row.thickness_m),
        "height_m": float(row.height_m),
        "wall_type_code": getattr(row, "wall_type_code", None),
        "is_exterior": bool(getattr(row, "is_exterior", False)),
        "is_structural": bool(getattr(row, "is_structural", False)),
        "adjacent_wall_segment_id": _uuid_text(
            getattr(row, "adjacent_wall_segment_id", None)
        ),
        "finish_interior": getattr(row, "finish_interior", None),
        "finish_exterior": getattr(row, "finish_exterior", None),
        "source_spec_id": _uuid_text(getattr(row, "source_spec_id", None)),
        "source_geometry_design_run_id": _uuid_text(
            getattr(row, "design_run_id", None)
        ),
        "status": str(getattr(row, "status", "preliminary")),
        "source": str(getattr(row, "source", "ai")),
        "confidence": _number(getattr(row, "confidence", None)),
    }


def _serialize_opening(row: Any) -> dict[str, Any]:
    return {
        "id": _uuid_text(row.id),
        "wall_segment_id": _uuid_text(row.wall_segment_id),
        "room_id": _uuid_text(row.room_id),
        "project_id": _uuid_text(row.project_id),
        "floor_id": _uuid_text(row.floor_id),
        "opening_type": str(row.opening_type),
        "opening_subtype": getattr(row, "opening_subtype", None),
        "catalog_ref": getattr(row, "catalog_ref", None),
        "width_m": float(row.width_m),
        "height_m": float(row.height_m),
        "sill_height_m": float(row.sill_height_m),
        "position_along_wall_m": float(row.position_along_wall_m),
        "swing_direction": getattr(row, "swing_direction", None),
        "swing_side": getattr(row, "swing_side", None),
        "connects_to_room_id": _uuid_text(getattr(row, "connects_to_room_id", None)),
        "properties": deepcopy(dict(getattr(row, "properties", None) or {})),
        "source_spec_id": _uuid_text(getattr(row, "source_spec_id", None)),
        "source_geometry_design_run_id": _uuid_text(
            getattr(row, "design_run_id", None)
        ),
        "status": str(getattr(row, "status", "preliminary")),
        "source": str(getattr(row, "source", "ai")),
        "confidence": _number(getattr(row, "confidence", None)),
    }


def _validate_room_geometry_lineage(
    *,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    rooms: Sequence[Any],
    boundaries: Sequence[Any],
    walls: Sequence[Any],
    openings: Sequence[Any],
) -> None:
    """Reject orphan or misbound rows before Canvas/CAD can silently omit them."""
    room_by_id = {room.id: room for room in rooms}
    for room in rooms:
        floor = getattr(room, "floor", None)
        if (floor is None or floor.id != room.floor_id
                or floor.project_id != project_id or floor.source_spec_id != spec_id
                or room.project_id != project_id or room.source_spec_id != spec_id):
            raise ValueError(f"Architecture snapshot room {room.id} has inconsistent floor/project/spec lineage")
    for collection, rows in (("boundaries", boundaries), ("walls", walls), ("openings", openings)):
        for row in rows:
            room = room_by_id.get(row.room_id)
            if room is None:
                raise ValueError(f"Architecture snapshot {collection} row {row.id} has unknown room_id")
            for field, expected in (("project_id", project_id), ("source_spec_id", spec_id),
                                    ("floor_id", room.floor_id)):
                if getattr(row, field, None) != expected:
                    raise ValueError(
                        f"Architecture snapshot {collection} row {row.id} has inconsistent {field} "
                        f"for room {room.id}"
                    )


def build_architecture_geometry_snapshot(
    *,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    design_run_id: uuid.UUID,
    rooms: Sequence[Any],
    boundaries: Sequence[Any],
    walls: Sequence[Any],
    openings: Sequence[Any],
    lineage_by_room: dict[uuid.UUID, str],
    ancillary_geometry: Mapping[str, Sequence[Any]] | None = None,
    floor_plate_policy: str | None = None,
    wall_datum_policy: str | None = None,
    roof_storey_surfaces: dict[str, Any] | None = None,
    roof_framing_draft: dict[str, Any] | None = None,
    roof_eave_drainage_draft: dict[str, Any] | None = None,
    preliminary_wall_catalog: Sequence[Any] | None = None,
) -> dict[str, Any]:
    """Serialize a complete atomic room geometry set for one design run."""

    room_list = list(rooms)
    if not room_list:
        raise ValueError("Architecture snapshot requires at least one room")
    room_ids = {room.id for room in room_list}
    if set(lineage_by_room) != room_ids or any(
        lineage == "incomplete" for lineage in lineage_by_room.values()
    ):
        raise ValueError(
            "Architecture snapshot requires complete atomic geometry for every room"
        )
    if any(getattr(room, "source_spec_id", None) != spec_id for room in room_list):
        raise ValueError("Architecture snapshot room/spec lineage is inconsistent")

    floors_by_id = {room.floor.id: room.floor for room in room_list if room.floor}
    if len(floors_by_id) == 0:
        raise ValueError("Architecture snapshot rooms require persisted floors")
    if any(
        getattr(floor, "source_spec_id", None) != spec_id
        for floor in floors_by_id.values()
    ):
        raise ValueError("Architecture snapshot floor/spec lineage is inconsistent")

    _validate_room_geometry_lineage(project_id=project_id, spec_id=spec_id, rooms=room_list,
        boundaries=boundaries, walls=walls, openings=openings)

    ancillary_geometry = ancillary_geometry or {}
    normalized_ancillary: dict[str, list[dict[str, Any]]] = {}
    for key, fields in ANCILLARY_GEOMETRY_FIELDS.items():
        rows = list(ancillary_geometry.get(key, []))
        if key == "site_boundary_vertices":
            rows.sort(key=lambda row: int(getattr(row, "vertex_order", 0)))
        for row in rows:
            row_spec_id = getattr(row, "source_spec_id", spec_id)
            if row_spec_id is not None and row_spec_id != spec_id:
                raise ValueError(
                    f"Architecture snapshot {key} contains mixed spec lineage"
                )
            if getattr(row, "design_run_id", None) is not None:
                raise ValueError(
                    f"Architecture snapshot {key} must use editable spec rows"
                )
        normalized_ancillary[key] = [
            _serialize_ancillary_row(row, fields) for row in rows
        ]

    serialized_floors = [
        _serialize_floor(floor)
        for floor in sorted(floors_by_id.values(), key=lambda row: row.floor_number)
    ]
    payload: dict[str, Any] = {
        "schema": ARCHITECTURE_SNAPSHOT_SCHEMA,
        "project_id": str(project_id),
        "spec_id": str(spec_id),
        "design_run_id": str(design_run_id),
        "floors": serialized_floors,
        "rooms": [
            _serialize_room(room)
            for room in sorted(room_list, key=lambda row: row.sort_order)
        ],
        "boundaries": [_serialize_boundary(row) for row in boundaries],
        "walls": [_serialize_wall(row) for row in walls],
        "openings": [_serialize_opening(row) for row in openings],
        "ancillary_geometry": normalized_ancillary,
        "lineage_by_room": {
            str(room_id): lineage for room_id, lineage in lineage_by_room.items()
        },
    }
    from app.services.calculators.stair_access import validate_stair_access_snapshot

    validate_stair_access_snapshot(payload)
    if preliminary_wall_catalog is not None:
        from app.services.calculators.preliminary_wall_catalog import assign_preliminary_brick_types

        payload["preliminary_wall_catalog"] = assign_preliminary_brick_types(
            payload["walls"], preliminary_wall_catalog,
        )
    if floor_plate_policy is not None:
        from app.services.calculators.floor_plate_source import FLOOR_PLATE_RULE, derive_floor_plate_sources

        if floor_plate_policy != FLOOR_PLATE_RULE:
            raise ValueError("FLOOR_PLATE_SOURCE: unsupported explicit snapshot policy")
        profiles = {str(row["floor_id"]): row for row in derive_floor_plate_sources(payload)}
        for floor in serialized_floors:
            floor["floor_plate_source"] = deepcopy(profiles[floor["id"]])
    if wall_datum_policy is not None:
        from app.services.calculators.wall_datum_source import propose_wall_datum

        payload = propose_wall_datum(payload, wall_datum_policy)
    if floor_plate_policy is not None:
        from app.services.calculators.roof_coverage_source import freeze_roof_storey_coverage

        freeze_roof_storey_coverage(payload)
    if roof_storey_surfaces is not None:
        from app.services.calculators.roof_storey_surface_source import propose_storey_roof_surfaces

        payload = propose_storey_roof_surfaces(payload, roof_storey_surfaces)
    if roof_framing_draft is not None:
        from app.services.calculators.roof_framing_draft import propose_roof_framing

        payload = propose_roof_framing(payload, roof_framing_draft)
    if roof_eave_drainage_draft is not None:
        from app.services.calculators.roof_drainage_draft import freeze_eave_drainage

        payload = freeze_eave_drainage(payload, roof_eave_drainage_draft)
    return payload


def _required_uuid(row: dict[str, Any], field: str) -> uuid.UUID:
    value = row.get(field)
    if not value:
        raise ValueError(f"Architecture snapshot row is missing {field}")
    return uuid.UUID(str(value))


def _optional_uuid(row: dict[str, Any], field: str) -> uuid.UUID | None:
    value = row.get(field)
    return uuid.UUID(str(value)) if value else None


def _decimal(value: Any) -> Decimal | None:
    return Decimal(str(value)) if value is not None else None


def load_architecture_geometry_snapshot(
    input_snapshot: dict[str, Any] | None,
    *,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    design_run_id: uuid.UUID,
) -> ArchitectureGeometrySnapshot | None:
    """Hydrate and validate a run-bound architecture snapshot, if present."""

    if not isinstance(input_snapshot, dict):
        return None
    payload = input_snapshot.get(ARCHITECTURE_SNAPSHOT_KEY)
    if payload is None:
        return None
    if not isinstance(payload, dict):
        raise ValueError("Architecture snapshot payload must be an object")
    expected_lineage = {
        "schema": ARCHITECTURE_SNAPSHOT_SCHEMA,
        "project_id": str(project_id),
        "spec_id": str(spec_id),
        "design_run_id": str(design_run_id),
    }
    for key, expected in expected_lineage.items():
        if str(payload.get(key) or "") != expected:
            raise ValueError(
                f"Architecture snapshot {key} does not match design-run lineage"
            )

    floor_rows = payload.get("floors")
    room_rows = payload.get("rooms")
    boundary_rows = payload.get("boundaries")
    wall_rows = payload.get("walls")
    opening_rows = payload.get("openings")
    lineage_rows = payload.get("lineage_by_room")
    ancillary_rows = payload.get("ancillary_geometry")
    if (
        not isinstance(floor_rows, list)
        or not isinstance(room_rows, list)
        or not isinstance(boundary_rows, list)
        or not isinstance(wall_rows, list)
        or not isinstance(opening_rows, list)
        or not isinstance(lineage_rows, dict)
        or not isinstance(ancillary_rows, dict)
    ):
        raise ValueError("Architecture snapshot collections are malformed")
    legacy_keys = set(ANCILLARY_GEOMETRY_FIELDS)
    extension_keys = set(ancillary_rows) - legacy_keys
    if extension_keys:
        from app.services.calculators.civil_v2.profile_v2 import CIVIL_METHOD_VERSION_V2

        civil_v2_keys = {"structural_grids_v2", "columns_v2", "beams_v2", "foundations_v2"}
        if (
            input_snapshot.get("civil_method_version") != CIVIL_METHOD_VERSION_V2
            or extension_keys - {"guards_v2", "stair_structures_v2", "roof_structure_v2"} != civil_v2_keys
            or any(not isinstance(ancillary_rows[key], list) for key in extension_keys - {"roof_structure_v2"})
            or not isinstance(ancillary_rows.get("roof_structure_v2", {}), dict)
        ):
            raise ValueError("Architecture snapshot Civil V2 ancillary collections are malformed")
    if not legacy_keys.issubset(ancillary_rows):
        raise ValueError("Architecture snapshot ancillary collections are incomplete")

    from app.services.calculators.floor_plate_source import validate_floor_plate_sources
    from app.services.calculators.roof_coverage_source import validate_roof_storey_coverage
    from app.services.calculators.wall_datum_source import read_wall_datum_basis, read_wall_head_assemblies

    validated_profiles = validate_floor_plate_sources(payload)
    read_wall_datum_basis(payload)
    read_wall_head_assemblies(payload)
    validate_roof_storey_coverage(payload)
    from app.services.calculators.roof_drainage_draft import without_verified_eave_drainage

    without_verified_eave_drainage(payload)
    from app.services.calculators.roof_framing_draft import read_roof_framing_basis

    read_roof_framing_basis(payload)
    from app.services.calculators.roof_storey_surface_source import read_storey_roof_surface_basis

    read_storey_roof_surface_basis(payload)
    floor_profiles = {str(row["floor_id"]): row for row in validated_profiles or []}

    floors = [
        SimpleNamespace(
            id=_required_uuid(row, "id"),
            project_id=_required_uuid(row, "project_id"),
            floor_number=int(row["floor_number"]),
            name=str(row["name"]),
            area_sqm=_decimal(row.get("area_sqm")),
            level_z_m=_decimal(row.get("level_z_m")),
            z_top_m=_decimal(row.get("z_top_m")),
            slab_thickness_m=_decimal(row.get("slab_thickness_m")),
            status=str(row.get("status") or "preliminary"),
            source_spec_id=_required_uuid(row, "source_spec_id"),
            **({"floor_plate_source": deepcopy(floor_profiles[row["id"]])}
               if validated_profiles is not None else {}),
        )
        for row in floor_rows
    ]
    floor_by_id = {floor.id: floor for floor in floors}
    rooms = [
        SimpleNamespace(
            id=_required_uuid(row, "id"),
            project_id=_required_uuid(row, "project_id"),
            floor_id=_required_uuid(row, "floor_id"),
            room_code=str(row["room_code"]),
            name=str(row["name"]),
            room_type=str(row["room_type"]),
            area_sqm=_decimal(row.get("area_sqm")),
            width_m=_decimal(row.get("width_m")),
            length_m=_decimal(row.get("length_m")),
            sort_order=int(row.get("sort_order", 0)),
            status=str(row.get("status") or "preliminary"),
            source=str(row.get("source") or "ai"),
            confidence=_decimal(row.get("confidence")),
            source_spec_id=_required_uuid(row, "source_spec_id"),
            floor=floor_by_id.get(_required_uuid(row, "floor_id")),
        )
        for row in room_rows
    ]
    boundaries = [
        SimpleNamespace(
            id=_required_uuid(row, "id"),
            room_id=_required_uuid(row, "room_id"),
            project_id=_required_uuid(row, "project_id"),
            floor_id=_required_uuid(row, "floor_id"),
            vertex_order=int(row["vertex_order"]),
            x_m=Decimal(str(row["x_m"])),
            y_m=Decimal(str(row["y_m"])),
            is_arc_midpoint=bool(row.get("is_arc_midpoint", False)),
            source_spec_id=_required_uuid(row, "source_spec_id"),
            design_run_id=design_run_id,
            source_geometry_design_run_id=_optional_uuid(
                row, "source_geometry_design_run_id"
            ),
            status=str(row.get("status") or "preliminary"),
            source=str(row.get("source") or "ai"),
            confidence=_decimal(row.get("confidence")),
        )
        for row in boundary_rows
    ]
    walls = [
        SimpleNamespace(
            id=_required_uuid(row, "id"),
            room_id=_required_uuid(row, "room_id"),
            project_id=_required_uuid(row, "project_id"),
            floor_id=_required_uuid(row, "floor_id"),
            segment_order=int(row["segment_order"]),
            start_x_m=Decimal(str(row["start_x_m"])),
            start_y_m=Decimal(str(row["start_y_m"])),
            end_x_m=Decimal(str(row["end_x_m"])),
            end_y_m=Decimal(str(row["end_y_m"])),
            thickness_m=Decimal(str(row["thickness_m"])),
            height_m=Decimal(str(row["height_m"])),
            wall_type_code=row.get("wall_type_code"),
            is_exterior=bool(row.get("is_exterior", False)),
            is_structural=bool(row.get("is_structural", False)),
            adjacent_wall_segment_id=_optional_uuid(row, "adjacent_wall_segment_id"),
            finish_interior=row.get("finish_interior"),
            finish_exterior=row.get("finish_exterior"),
            source_spec_id=_required_uuid(row, "source_spec_id"),
            design_run_id=design_run_id,
            source_geometry_design_run_id=_optional_uuid(
                row, "source_geometry_design_run_id"
            ),
            status=str(row.get("status") or "preliminary"),
            source=str(row.get("source") or "ai"),
            confidence=_decimal(row.get("confidence")),
        )
        for row in wall_rows
    ]
    openings = [
        SimpleNamespace(
            id=_required_uuid(row, "id"),
            wall_segment_id=_required_uuid(row, "wall_segment_id"),
            room_id=_required_uuid(row, "room_id"),
            project_id=_required_uuid(row, "project_id"),
            floor_id=_required_uuid(row, "floor_id"),
            opening_type=str(row["opening_type"]),
            opening_subtype=row.get("opening_subtype"),
            catalog_ref=row.get("catalog_ref"),
            width_m=Decimal(str(row["width_m"])),
            height_m=Decimal(str(row["height_m"])),
            sill_height_m=Decimal(str(row["sill_height_m"])),
            position_along_wall_m=Decimal(str(row["position_along_wall_m"])),
            swing_direction=row.get("swing_direction"),
            swing_side=row.get("swing_side"),
            connects_to_room_id=_optional_uuid(row, "connects_to_room_id"),
            properties=deepcopy(dict(row.get("properties") or {})),
            source_spec_id=_required_uuid(row, "source_spec_id"),
            design_run_id=design_run_id,
            source_geometry_design_run_id=_optional_uuid(
                row, "source_geometry_design_run_id"
            ),
            status=str(row.get("status") or "preliminary"),
            source=str(row.get("source") or "ai"),
            confidence=_decimal(row.get("confidence")),
        )
        for row in opening_rows
    ]

    _validate_room_geometry_lineage(project_id=project_id, spec_id=spec_id, rooms=rooms,
        boundaries=boundaries, walls=walls, openings=openings)

    from app.services.calculators.stair_access import validate_stair_access_snapshot

    validate_stair_access_snapshot(payload)

    lineage_by_room = {
        uuid.UUID(str(room_id)): str(lineage)
        for room_id, lineage in lineage_rows.items()
    }
    room_ids = [room.id for room in rooms]
    if set(lineage_by_room) != set(room_ids):
        raise ValueError("Architecture snapshot room lineage is incomplete")
    allowed_lineages = {"run_scoped", "baseline_room_unit"}
    if any(lineage not in allowed_lineages for lineage in lineage_by_room.values()):
        raise ValueError("Architecture snapshot room lineage is invalid")

    # A baseline room unit may intentionally contain only persisted room dimensions.
    # When geometry rows exist, however, each room must still form one complete atomic
    # unit so a tampered or partially serialized snapshot cannot reach an export.
    for room_id in room_ids:
        room_boundaries = [row for row in boundaries if row.room_id == room_id]
        room_walls = [row for row in walls if row.room_id == room_id]
        room_openings = [row for row in openings if row.room_id == room_id]
        has_geometry_rows = bool(room_boundaries or room_walls or room_openings)
        if not has_geometry_rows:
            if lineage_by_room[room_id] != "baseline_room_unit":
                raise ValueError(
                    "Architecture snapshot contains incomplete room geometry"
                )
            continue

        validated = select_atomic_geometry_by_room(
            [room_id],
            cast(Any, room_boundaries),
            cast(Any, room_walls),
            cast(Any, room_openings),
            [],
            [],
            [],
        )
        if validated.lineage_by_room.get(room_id) != "run_scoped":
            raise ValueError("Architecture snapshot contains incomplete room geometry")
    ancillary_geometry = {
        key: [_hydrate_ancillary_row(row) for row in ancillary_rows[key]]
        for key in ANCILLARY_GEOMETRY_FIELDS
    }
    return ArchitectureGeometrySnapshot(
        floors=floors,
        rooms=rooms,
        boundaries=boundaries,
        walls=walls,
        openings=openings,
        ancillary_geometry=ancillary_geometry,
        lineage_by_room={room_id: "run_snapshot" for room_id in lineage_by_room},
    )


__all__ = [
    "ARCHITECTURE_SNAPSHOT_KEY",
    "ARCHITECTURE_SNAPSHOT_SCHEMA",
    "ArchitectureGeometrySnapshot",
    "build_architecture_geometry_snapshot",
    "load_architecture_geometry_snapshot",
]
