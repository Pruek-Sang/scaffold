"""
Room CRUD Routes — /api/v1/projects/{project_id}/rooms
=======================================================
Nested under project. Verifies both project existence and room ownership.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Floor, Project, ProjectSpec, Room
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.room import RoomCreate, RoomRead, RoomUpdate
from app.schemas.filters import RoomFilterParams, RoomSortParams
from app.auth.dependencies import require_role
from app.services.protected_layout_source import is_protected
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)

router = APIRouter(
    prefix="/projects/{project_id}/rooms",
    tags=["Rooms"],
)


# ── Helpers ─────────────────────────────────────────────────────────

async def _verify_floor_belongs_to_project(
    floor_id: uuid.UUID, project_id: uuid.UUID, db: AsyncSession
) -> Floor:
    """Fetch floor and verify it belongs to the given project. Raises 404."""
    stmt = select(Floor).where(
        Floor.id == floor_id,
        Floor.project_id == project_id,
    )
    result = await db.execute(stmt)
    floor = result.scalars().first()
    if floor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Floor not found for this project",
        )
    return floor


async def _verify_room_belongs_to_project(
    room_id: uuid.UUID, project_id: uuid.UUID, db: AsyncSession
) -> Room:
    """Fetch room and verify it belongs to the given project. Raises 404."""
    stmt = select(Room).where(
        Room.id == room_id,
        Room.project_id == project_id,
    )
    result = await db.execute(stmt)
    room = result.scalars().first()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found for this project",
        )
    return room


async def _require_direct_room_edits(project_id: uuid.UUID, db: AsyncSession, room: Room | None = None) -> None:
    """A reviewed layout changes through a spec revision, so walls, MEP and BOQ follow it."""
    specs = (await db.execute(select(ProjectSpec.spec_json).where(
        ProjectSpec.project_id == project_id, ProjectSpec.is_latest.is_(True),
    ))).scalars().all()
    configs = [spec.get("brief_configuration") for spec in specs if isinstance(spec, dict)]
    if (room is not None and is_protected(room)) or any(
        isinstance(config, dict) and config.get("pilot_layout") for config in configs
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "LAYOUT_EDIT_REQUIRES_REVISION",
                "message": "Change this plan through a layout commit or a new spec revision.",
            },
        )


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=RoomRead, status_code=201)
async def create_room(
    payload: RoomCreate,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Room:
    await _verify_floor_belongs_to_project(payload.floor_id, project.id, db)
    await _require_direct_room_edits(project.id, db)
    repo = BaseRepository(Room, db)
    return await repo.create(
        project_id=project.id,
        **payload.model_dump(),
    )


@router.get("", response_model=PaginatedResponse[RoomRead])
async def list_rooms(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    filters: RoomFilterParams = Depends(),
    sort: RoomSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[RoomRead]:
    repo = BaseRepository(Room, db)
    # Include project_id filter in addition to any query-param filters
    filter_dict = filters.model_dump(exclude_none=True)
    filter_dict["project_id"] = str(project.id)
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters=filter_dict,
        sort_by=sort.sort_by,
        order=sort.order,
    )
    return PaginatedResponse(
        items=items, total=total,  # type: ignore[arg-type]
        offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/{room_id}", response_model=RoomRead)
async def get_room(
    room_id: uuid.UUID,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Room:
    return await _verify_room_belongs_to_project(room_id, project.id, db)


@router.patch("/{room_id}", response_model=RoomRead)
async def update_room(
    room_id: uuid.UUID,
    payload: RoomUpdate,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Room:
    room = await _verify_room_belongs_to_project(room_id, project.id, db)
    await _require_direct_room_edits(project.id, db, room)
    data = payload.model_dump(exclude_unset=True)
    # If floor_id is being updated, validate the new floor belongs to this project
    if "floor_id" in data and data["floor_id"] is not None:
        await _verify_floor_belongs_to_project(data["floor_id"], project.id, db)
    repo = BaseRepository(Room, db)
    return await repo.update(room, **data)


@router.delete("/{room_id}", status_code=204)
async def delete_room(
    room_id: uuid.UUID,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> None:
    room = await _verify_room_belongs_to_project(room_id, project.id, db)
    await _require_direct_room_edits(project.id, db, room)
    repo = BaseRepository(Room, db)
    await repo.delete(room)
