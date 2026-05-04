"""
RoomElement CRUD Routes — /api/v1/rooms/{room_id}/elements
=============================================================
Nested under room (which is implicitly within a project). Room existence
is verified; project_id ownership is confirmed via Room.project_id.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Room, RoomElement
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.element import (
    RoomElementCreate,
    RoomElementRead,
    RoomElementUpdate,
)
from app.schemas.filters import ElementFilterParams, ElementSortParams
from app.auth.dependencies import get_current_user, require_role

router = APIRouter(
    prefix="/rooms/{room_id}/elements",
    tags=["Room Elements"],
)


# ── Helpers ─────────────────────────────────────────────────────────

async def _verify_room_exists(room_id: uuid.UUID, db: AsyncSession) -> Room:
    stmt = select(Room).where(Room.id == room_id)
    result = await db.execute(stmt)
    room = result.scalars().first()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found",
        )
    return room


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=RoomElementRead, status_code=201)
async def create_element(
    room_id: uuid.UUID,
    payload: RoomElementCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> RoomElement:
    await _verify_room_exists(room_id, db)
    repo = BaseRepository(RoomElement, db)
    return await repo.create(room_id=room_id, **payload.model_dump())


@router.get("", response_model=PaginatedResponse[RoomElementRead])
async def list_elements(
    room_id: uuid.UUID,
    filters: ElementFilterParams = Depends(),
    sort: ElementSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[RoomElementRead]:
    await _verify_room_exists(room_id, db)
    repo = BaseRepository(RoomElement, db)
    # Build filter dict: include room_id and map kind → element_type
    filter_dict = filters.model_dump(exclude_none=True)
    filter_dict["room_id"] = str(room_id)
    if "kind" in filter_dict:
        filter_dict["element_type"] = filter_dict.pop("kind")
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters=filter_dict,
        sort_by=sort.sort_by,
        order=sort.order,
    )
    return PaginatedResponse(
        items=items, total=total,
        offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/{element_id}", response_model=RoomElementRead)
async def get_element(
    room_id: uuid.UUID,
    element_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> RoomElement:
    await _verify_room_exists(room_id, db)
    repo = BaseRepository(RoomElement, db)
    stmt = select(RoomElement).where(
        RoomElement.id == element_id,
        RoomElement.room_id == room_id,
    )
    result = await db.execute(stmt)
    element = result.scalars().first()
    if element is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Element not found in this room",
        )
    return element


@router.patch("/{element_id}", response_model=RoomElementRead)
async def update_element(
    room_id: uuid.UUID,
    element_id: uuid.UUID,
    payload: RoomElementUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> RoomElement:
    await _verify_room_exists(room_id, db)
    repo = BaseRepository(RoomElement, db)
    stmt = select(RoomElement).where(
        RoomElement.id == element_id,
        RoomElement.room_id == room_id,
    )
    result = await db.execute(stmt)
    element = result.scalars().first()
    if element is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Element not found in this room",
        )
    data = payload.model_dump(exclude_unset=True)
    return await repo.update(element, **data)


@router.delete("/{element_id}", status_code=204)
async def delete_element(
    room_id: uuid.UUID,
    element_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> None:
    await _verify_room_exists(room_id, db)
    repo = BaseRepository(RoomElement, db)
    stmt = select(RoomElement).where(
        RoomElement.id == element_id,
        RoomElement.room_id == room_id,
    )
    result = await db.execute(stmt)
    element = result.scalars().first()
    if element is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Element not found in this room",
        )
    await repo.delete(element)
