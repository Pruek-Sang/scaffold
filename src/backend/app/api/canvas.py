"""
Canvas Data API Routes — /api/v1/projects/{project_id}/canvas-data
===================================================================
Endpoints:
  GET /projects/{project_id}/canvas-data?run_id={optional}

Returns positioned floor layouts with room geometry for the Konva.js
frontend. Uses the layout engine to compute x/y coordinates from room
dimensions stored in the DB and calc results from the latest design run.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Floor, Project, ProjectSpec, Room
from app.models.geometry_runtime import RoomBoundaryVertex
from app.models.run_results import CalcResult, DesignRun
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)
from app.schemas.canvas import (
    CanvasDataDTO,
    FloorLayoutDTO,
    RoomLayoutDTO,
)
from app.services.calculators.layout_engine import (
    generate_layout,
    generate_layout_from_boundaries,
    select_layout_variant,
)

logger = logging.getLogger("scaffold.api.canvas")

router = APIRouter(tags=["Canvas"])


@router.get(
    "/projects/{project_id}/canvas-data",
    response_model=CanvasDataDTO,
    summary="Get canvas layout data for a project",
    description=(
        "Returns positioned floor layouts with room geometry. "
        "If run_id is provided, uses calc results from that run; "
        "otherwise uses the latest completed design run."
    ),
)
async def get_canvas_data(
    run_id: uuid.UUID | None = Query(
        default=None, description="Optional: specific design run to use"
    ),
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CanvasDataDTO:
    """Get positioned floor layouts for the Konva.js frontend.

    Merges DB rooms geometry (width_m, length_m) with calc results
    (calculated area_m2) and runs the layout engine for x/y coordinates.
    """
    project_id = project.id

    # ── 2. Load floors ───────────────────────────────────────────────────
    floors_stmt = (
        select(Floor)
        .where(Floor.project_id == project_id)
        .order_by(Floor.floor_number)
    )
    floors_result = await db.execute(floors_stmt)
    floors = floors_result.scalars().all()

    if not floors:
        return CanvasDataDTO(
            project_id=project.id,
            project_name=project.name,
            floors=[],
            spec_version=1,
            run_id=None,
        )

    # ── 3. Load rooms ────────────────────────────────────────────────────
    rooms_stmt = (
        select(Room)
        .where(Room.project_id == project_id)
        .order_by(Room.sort_order)
    )
    rooms_result = await db.execute(rooms_stmt)
    rooms = rooms_result.scalars().all()

    # ── 4. Determine target design run ───────────────────────────────────
    target_run: DesignRun | None = None
    spec_version: int = 1
    selected_spec: ProjectSpec | None = None

    if run_id is not None:
        run_stmt = select(DesignRun).where(
            DesignRun.id == run_id,
            DesignRun.project_id == project_id,
        )
        run_result = await db.execute(run_stmt)
        target_run = run_result.scalars().first()
        if target_run is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"DesignRun {run_id} not found",
            )
        spec_result = await db.execute(
            select(ProjectSpec).where(ProjectSpec.id == target_run.spec_id)
        )
        selected_spec = spec_result.scalars().first()
    else:
        # Get latest completed design run for the current latest spec.  A spec
        # revision must not leave Canvas showing a stale completed run.
        latest_spec_stmt = (
            select(ProjectSpec)
            .where(ProjectSpec.project_id == project_id)
            .where(ProjectSpec.is_latest.is_(True))
            .order_by(ProjectSpec.version.desc())
            .limit(1)
        )
        latest_spec_result = await db.execute(latest_spec_stmt)
        latest_spec = latest_spec_result.scalars().first()
        selected_spec = latest_spec
        if latest_spec is not None:
            spec_version = latest_spec.version
        latest_stmt = (
            select(DesignRun)
            .where(DesignRun.project_id == project_id)
            .where(DesignRun.status == "completed")
            .order_by(desc(DesignRun.created_at))
            .limit(1)
        )
        if latest_spec is not None:
            latest_result = await db.execute(
                latest_stmt.where(DesignRun.spec_id == latest_spec.id)
            )
            target_run = latest_result.scalars().first()

    # ── 5. Load calc results (architecture discipline) for area data ─────
    calc_area_map: dict[str, float] = {}  # room name → area_m2
    calc_rooms: list[dict[str, Any]] = []

    if target_run is not None:
        # Determine spec_version from the run's spec
        spec_stmt = select(ProjectSpec).where(
            ProjectSpec.id == target_run.spec_id
        )
        spec_result = await db.execute(spec_stmt)
        spec_orm = spec_result.scalars().first()
        if spec_orm is not None:
            spec_version = spec_orm.version
            selected_spec = spec_orm

        calc_stmt = (
            select(CalcResult)
            .where(CalcResult.design_run_id == target_run.id)
            .where(CalcResult.discipline == "architecture")
        )
        calc_result = await db.execute(calc_stmt)
        arch_calc = calc_result.scalars().first()

        if arch_calc is not None:
            output_data = arch_calc.output_data or {}
            arch_rooms: list[dict[str, Any]] = output_data.get("rooms", [])
            for r in arch_rooms:
                rname = str(r.get("name", ""))
                area = float(r.get("area_m2", 0.0))
                if rname:
                    calc_area_map[rname] = area
            calc_rooms = arch_rooms

    # ── 6. Merge DB rooms with calc results and build floor layouts ──────
    boundary_rows: list[RoomBoundaryVertex] = []
    if target_run is not None:
        run_boundary_result = await db.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.project_id == project_id)
            .where(RoomBoundaryVertex.design_run_id == target_run.id)
            .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
        )
        boundary_rows = list(run_boundary_result.scalars().all())
    if not boundary_rows and selected_spec is not None:
        spec_boundary_result = await db.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.project_id == project_id)
            .where(RoomBoundaryVertex.design_run_id.is_(None))
            .where(RoomBoundaryVertex.source_spec_id == selected_spec.id)
            .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
        )
        boundary_rows = list(spec_boundary_result.scalars().all())
    boundaries_by_room: dict[str, list[tuple[float, float]]] = {}
    for vertex in boundary_rows:
        boundaries_by_room.setdefault(str(vertex.room_id), []).append(
            (float(vertex.x_m), float(vertex.y_m))
        )
    layout_variant = select_layout_variant(
        selected_spec.spec_json if selected_spec is not None else {},
        project_id,
    )

    floor_layouts: list[FloorLayoutDTO] = []

    # Build a lookup: floor_id → list of room dicts
    floor_rooms_map: dict[uuid.UUID, list[dict[str, Any]]] = {
        f.id: [] for f in floors
    }

    for room in rooms:
        # Prefer calc area if available, else use DB geometry
        db_width = float(room.width_m) if room.width_m else 3.0
        db_length = float(room.length_m) if room.length_m else 4.0
        db_area = float(room.area_sqm) if room.area_sqm else (db_width * db_length)

        # Try to find calc area by name match
        calc_area = calc_area_map.get(room.name, db_area)

        # Try to find width_m/length_m from calc rooms
        for cr in calc_rooms:
            if cr.get("name") == room.name:
                calc_w = float(cr.get("width_m", 0.0))
                calc_l = float(cr.get("length_m", 0.0))
                if calc_w > 0:
                    db_width = calc_w
                if calc_l > 0:
                    db_length = calc_l
                break

        room_dict: dict[str, Any] = {
            "id": room.id,
            "name": room.name,
            "width_m": round(db_width, 2),
            "length_m": round(db_length, 2),
            "area_m2": round(calc_area, 2),
            "type": room.room_type,
        }

        if room.floor_id in floor_rooms_map:
            floor_rooms_map[room.floor_id].append(room_dict)
        else:
            floor_rooms_map[room.floor_id] = [room_dict]

    # Generate layout for each floor
    for floor in floors:
        floor_rooms = floor_rooms_map.get(floor.id, [])

        if not floor_rooms:
            # Empty floor — still emit a layout with 0 rooms
            floor_layouts.append(
                FloorLayoutDTO(
                    floor_id=floor.id,
                    floor_name=floor.name,
                    floor_number=floor.floor_number,
                    rooms=[],
                    total_width=0.0,
                    total_length=0.0,
                    layout_variant=layout_variant,
                    layout_source_status="persisted_geometry",
                )
            )
            continue

        has_complete_boundaries = all(
            len(boundaries_by_room.get(str(room["id"]), [])) >= 3
            for room in floor_rooms
        )
        if has_complete_boundaries:
            floor_layout = generate_layout_from_boundaries(
                rooms=floor_rooms,
                boundary_vertices_by_room=boundaries_by_room,
                floor_id=floor.id,
                floor_name=floor.name,
                floor_number=floor.floor_number,
                variant=layout_variant,
            )
        else:
            logger.warning(
                "Canvas fallback layout: project=%s floor=%s missing persisted boundaries",
                project_id,
                floor.id,
            )
            floor_layout = generate_layout(
                rooms=floor_rooms,
                floor_id=floor.id,
                floor_name=floor.name,
                floor_number=floor.floor_number,
                variant=layout_variant,
            )

        floor_layouts.append(
            FloorLayoutDTO(
                floor_id=floor_layout.floor_id,
                floor_name=floor_layout.floor_name,
                floor_number=floor_layout.floor_number,
                rooms=[
                    RoomLayoutDTO(
                        room_id=r.room_id,
                        name=r.name,
                        x=r.x,
                        y=r.y,
                        width=r.width,
                        length=r.length,
                        area_m2=r.area_m2,
                        room_type=r.room_type,
                    )
                    for r in floor_layout.rooms
                ],
                total_width=floor_layout.total_width,
                total_length=floor_layout.total_length,
                layout_variant=floor_layout.layout_variant,
                layout_source_status=floor_layout.source_status,
            )
        )

    return CanvasDataDTO(
        project_id=project.id,
        project_name=project.name,
        floors=floor_layouts,
        spec_version=spec_version,
        run_id=target_run.id if target_run else None,
    )
