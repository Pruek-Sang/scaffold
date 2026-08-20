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
from typing import Any, Generic, Optional, Sequence, TypeVar

from sqlalchemy import Select, String, select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import asc, desc

from app.models.base import SQLAlchemyBase

ModelType = TypeVar("ModelType", bound=SQLAlchemyBase)


class BaseRepository(Generic[ModelType]):
    """Generic repository providing standard CRUD operations."""

    def __init__(self, model: type[ModelType], db: AsyncSession) -> None:
        self.model = model
        self.db = db

    async def get_by_id(self, id: uuid.UUID) -> Optional[ModelType]:
        """Fetch a single record by UUID primary key."""
        stmt = select(self.model).where(self.model.id == id)  # type: ignore[arg-type, attr-defined]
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

    # ── Filtering / Sorting / Filtered Pagination ────────────────────────

    def apply_filters(
        self,
        stmt: Select,
        filters: dict[str, Any],
    ) -> Select:
        """Apply filter conditions to a SELECT statement.

        ``filters`` is a ``{column_name: value}`` dict.  ``None`` values
        are silently skipped.

        * String values on string columns → ILIKE substring match (case-insensitive).
        * String values on non-string columns (UUID, int, etc.) → exact equality.
        * Non-string values → exact equality match.
        """
        from sqlalchemy import String

        for field, value in filters.items():
            if value is None:
                continue
            column = getattr(self.model, field, None)
            if column is None:
                continue
            if isinstance(value, str) and isinstance(column.type, String):
                stmt = stmt.where(column.ilike(f"%{value}%"))
            else:
                stmt = stmt.where(column == value)
        return stmt

    def apply_sort(
        self,
        stmt: Select,
        sort_by: str,
        order: str = "asc",
    ) -> Select:
        """Apply an ORDER BY clause to a SELECT statement.

        ``sort_by`` must be a column name on the model.  If the column
        does not exist the statement is returned unchanged.
        """
        column = getattr(self.model, sort_by, None)
        if column is None:
            return stmt
        # PostgreSQL database collations vary by deployment image. Use the
        # code-point collation for user-visible strings so pagination order is
        # deterministic across local, CI, and production databases.
        sort_expression = (
            column.collate("C") if isinstance(column.type, String) else column
        )
        if order == "desc":
            stmt = stmt.order_by(desc(sort_expression))
        else:
            stmt = stmt.order_by(asc(sort_expression))
        return stmt

    async def get_multi_filtered(
        self,
        offset: int = 0,
        limit: int = 100,
        filters: Optional[dict[str, Any]] = None,
        sort_by: Optional[str] = None,
        order: str = "asc",
    ) -> tuple[Sequence[ModelType], int]:
        """Fetch paginated records with optional filtering and sorting.

        Returns ``(items, total_count)`` where ``total_count`` reflects
        the filtered set (pre-pagination).

        Usage from a route::

            items, total = await repo.get_multi_filtered(
                offset=params.offset,
                limit=params.limit,
                filters={"kind": "load", "is_active": True},
                sort_by="code",
                order="asc",
            )
        """
        # Base query
        stmt = select(self.model)

        # Apply filters
        if filters:
            stmt = self.apply_filters(stmt, filters)

        # Apply sort
        if sort_by:
            stmt = self.apply_sort(stmt, sort_by, order)

        # Count total matching rows (same filters, no pagination)
        count_stmt = select(func.count()).select_from(self.model)
        if filters:
            count_stmt = self.apply_filters(count_stmt, filters)
        count_result = await self.db.execute(count_stmt)
        total: int = count_result.scalar_one()

        # Apply pagination
        stmt = stmt.offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        items: Sequence[ModelType] = result.scalars().all()

        return items, total

    async def delete(self, instance: ModelType) -> None:
        """Delete a record."""
        await self.db.delete(instance)
        await self.db.commit()
