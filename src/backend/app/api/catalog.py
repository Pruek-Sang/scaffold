"""
CatalogEntry CRUD Routes — /api/v1/catalog
===========================================
Global (not project-scoped). Supports filtering by kind.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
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
from app.schemas.filters import CatalogFilterParams, CatalogSortParams
from app.auth.dependencies import require_role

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
    filters: CatalogFilterParams = Depends(),
    sort: CatalogSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[CatalogEntryRead]:
    repo = BaseRepository(CatalogEntry, db)
    filter_dict = filters.model_dump(exclude_none=True)
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters=filter_dict if filter_dict else None,
        sort_by=sort.sort_by,
        order=sort.order,
    )
    return PaginatedResponse(
        items=items, total=total,  # type: ignore[arg-type]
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
