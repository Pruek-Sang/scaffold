"""
Generic Base Repository — type-parametrized CRUD over AsyncSession.
====================================================================

Pattern:
  - Concrete repositories inherit BaseRepository[ModelType] and add
    custom query methods.
  - All write operations call session.commit() — the caller (service)
    is responsible for rollback on error.
  - get_multi supports offset/limit pagination; override for filtered
    listing.

Usage:
    class ProjectRepo(BaseRepository[Project]):
        pass

    repo = ProjectRepo(Project, db)
"""
from __future__ import annotations

import uuid
from typing import Generic, Optional, Sequence, TypeVar

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import SQLAlchemyBase

ModelType = TypeVar("ModelType", bound=SQLAlchemyBase)


class BaseRepository(Generic[ModelType]):
    """Generic repository providing standard CRUD operations."""

    def __init__(self, model: type[ModelType], db: AsyncSession) -> None:
        self.model = model
        self.db = db

    async def get_by_id(self, id: uuid.UUID) -> Optional[ModelType]:
        """Fetch a single record by UUID primary key."""
        stmt = select(self.model).where(self.model.id == id)  # type: ignore[arg-type]
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_multi(
        self, *, offset: int = 0, limit: int = 100
    ) -> tuple[Sequence[ModelType], int]:
        """Fetch paginated records. Returns (items, total_count)."""
        # Total count
        count_stmt = select(func.count()).select_from(self.model)
        count_result = await self.db.execute(count_stmt)
        total: int = count_result.scalar_one()

        # Paginated rows
        stmt = (
            select(self.model)
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        items = result.scalars().all()
        return items, total

    async def create(self, **kwargs) -> ModelType:
        """Create and return a new record."""
        instance = self.model(**kwargs)
        self.db.add(instance)
        await self.db.commit()
        await self.db.refresh(instance)
        return instance

    async def update(
        self, instance: ModelType, **kwargs
    ) -> ModelType:
        """Apply partial updates to an existing record and return it.

        NOTE: The caller (route layer) uses exclude_unset=True so *only*
        explicitly-provided fields reach here.  We set *all* of them —
        including explicit None — so that a caller may clear a nullable
        column by sending ``{"field": None}``.
        """
        for field, value in kwargs.items():
            setattr(instance, field, value)
        await self.db.commit()
        await self.db.refresh(instance)
        return instance

    async def delete(self, instance: ModelType) -> None:
        """Delete a record."""
        await self.db.delete(instance)
        await self.db.commit()
