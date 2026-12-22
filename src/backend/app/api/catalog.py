"""
CatalogEntry CRUD Routes — /api/v1/catalog
===========================================
Global (not project-scoped). Supports filtering by kind.
"""
from __future__ import annotations

import uuid

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.catalog import CatalogEntry
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.catalog import (
    CatalogEntryCreate,
    CatalogEntryRead,
    CatalogPriceRead,
    CatalogEntryUpdate,
    PreliminaryCatalogRead,
    PreliminaryRateRead,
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
    code: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[CatalogEntryRead]:
    repo = BaseRepository(CatalogEntry, db)
    filter_dict = filters.model_dump(exclude_none=True)
    if code is not None:
        # Codes are identifiers, including leading zeroes. Never use substring matching.
        stmt = select(CatalogEntry).where(CatalogEntry.code == code)
        if filter_dict:
            stmt = repo.apply_filters(stmt, filter_dict)
        stmt = repo.apply_sort(stmt, sort.sort_by, sort.order)
        matches = (await db.execute(stmt)).scalars().all()
        return PaginatedResponse(
            items=[CatalogEntryRead.model_validate(row) for row in matches[pagination.offset:pagination.offset + pagination.limit]],
            total=len(matches), offset=pagination.offset, limit=pagination.limit,
        )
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


@router.get("/preliminary-prices", response_model=PreliminaryCatalogRead)
async def preliminary_prices(
    region_code: str,
    code: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PreliminaryCatalogRead:
    """Quote non-payable, ex-VAT reference rates without changing the active catalog."""
    from app.services.calculators.estimate_reference import (
        preliminary_catalog_items, resolve_preliminary_book,
    )

    try:
        book, origin = await resolve_preliminary_book(db, use_bundled=True)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="Preliminary price book verification failed") from exc
    if book is None:
        raise HTTPException(status_code=503, detail="Preliminary price book unavailable")
    if region_code not in book["factors"]:
        raise HTTPException(status_code=422, detail="Unknown preliminary region")
    if code is not None and code not in book["rates"]:
        raise HTTPException(status_code=404, detail="No exact preliminary catalog code")
    mf, lf = book["factors"][region_code]
    return PreliminaryCatalogRead(
        version=book["version"], status=book["status"], origin=origin, vat_basis=book["vat_basis"],
        region_code=region_code, material_factor=mf, labor_factor=lf,
        items=[PreliminaryRateRead(**row) for row in preliminary_catalog_items(book, region_code, code)],
    )


@router.get("/prices", response_model=list[CatalogPriceRead])
async def catalog_prices(
    code: Annotated[str, Query(min_length=1, max_length=100)],
    price_book_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> list[CatalogPriceRead]:
    """Look up exact stored THB rates by code, optionally in one edition."""
    from app.services.catalog_prices import prices_for_code

    return await prices_for_code(db, code, price_book_id)


@router.get("/sanitary-products/{code}")
async def sanitary_product(
    code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> dict[str, Any]:
    """One checked product with its sources. The form asks for it only after the owner picks it."""
    from app.services.sanitary_products import freeze_products, product_row

    row = product_row(code)
    if row is None:
        raise HTTPException(status_code=404, detail="Product not in the checked file")
    stored = (await db.execute(select(CatalogEntry).where(CatalogEntry.code == code))).scalars().all()
    try:
        frozen = freeze_products({row["data"]["category"]: code}, [
            {"code": e.code, "kind": e.kind, "is_active": e.is_active, "data": e.data} for e in stored])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="Catalogue row differs from the checked product file") from exc
    return {"name": row["name"], **frozen[row["data"]["category"]]}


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
