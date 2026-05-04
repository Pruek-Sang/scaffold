"""
CatalogEntry CRUD Routes — /api/v1/catalog
===========================================
Global (not project-scoped). Supports filtering by kind.
"""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.catalog import CatalogEntry
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.catalog import (
    CatalogEntryCreate,
    CatalogEntryRead,
    CatalogEntryUpdate,
)
from app.auth.dependencies import get_current_user, require_role

router = APIRouter(prefix="/catalog", tags=["Catalog"])


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=CatalogEntryRead, status_code=201)
async def create_catalog_entry(
    payload: CatalogEntryCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> CatalogEntry:
    repo = BaseRepository(CatalogEntry, db)
    return await repo.create(**payload.model_dump())


@router.get("", response_model=PaginatedResponse[CatalogEntryRead])
async def list_catalog_entries(
    kind: Optional[str] = Query(default=None, description="Filter by entry kind"),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[CatalogEntryRead]:
    repo = BaseRepository(CatalogEntry, db)

    # Build filtered query
    base_filter = []
    if kind is not None:
        base_filter.append(CatalogEntry.kind == kind)

    count_stmt = select(func.count()).select_from(CatalogEntry)
    if base_filter:
        count_stmt = count_stmt.where(*base_filter)
    count_result = await db.execute(count_stmt)
    total: int = count_result.scalar_one()

    stmt = select(CatalogEntry)
    if base_filter:
        stmt = stmt.where(*base_filter)
    stmt = stmt.offset(pagination.offset).limit(pagination.limit)
    result = await db.execute(stmt)
    items = result.scalars().all()

    return PaginatedResponse(
        items=items, total=total,
        offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/{entry_id}", response_model=CatalogEntryRead)
async def get_catalog_entry(
    entry_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> CatalogEntry:
    repo = BaseRepository(CatalogEntry, db)
    entry = await repo.get_by_id(entry_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Catalog entry not found",
        )
    return entry


@router.patch("/{entry_id}", response_model=CatalogEntryRead)
async def update_catalog_entry(
    entry_id: uuid.UUID,
    payload: CatalogEntryUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> CatalogEntry:
    repo = BaseRepository(CatalogEntry, db)
    entry = await repo.get_by_id(entry_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Catalog entry not found",
        )
    data = payload.model_dump(exclude_unset=True)
    return await repo.update(entry, **data)


@router.delete("/{entry_id}", status_code=204)
async def delete_catalog_entry(
    entry_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> None:
    repo = BaseRepository(CatalogEntry, db)
    entry = await repo.get_by_id(entry_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Catalog entry not found",
        )
    await repo.delete(entry)
