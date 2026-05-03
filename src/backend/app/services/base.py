"""
Generic Base Service — thin business logic layer over repositories.
===================================================================

Pattern:
  - Concrete services inherit BaseService[ModelType, CreateSchema, UpdateSchema].
  - Override hooks (pre_create, post_create, etc.) for project-specific
    business rules (e.g., spec version auto-increment).
  - Services raise HTTPException for business rule violations so route
    handlers don't need to repeat error logic.

Usage:
    class ProjectService(BaseService[Project, ProjectCreate, ProjectUpdate]):
        pass
"""
from __future__ import annotations

import uuid
from typing import Generic, Optional, Sequence, TypeVar

from fastapi import HTTPException, status

from app.repositories.base import BaseRepository
from app.models.base import SQLAlchemyBase

ModelType = TypeVar("ModelType", bound=SQLAlchemyBase)
CreateSchema = TypeVar("CreateSchema")
UpdateSchema = TypeVar("UpdateSchema")


class BaseService(Generic[ModelType, CreateSchema, UpdateSchema]):
    """Thin service layer delegating to a repository."""

    def __init__(self, repository: BaseRepository[ModelType]) -> None:
        self.repo = repository

    async def get_by_id(self, id: uuid.UUID) -> ModelType:
        """Fetch by primary key; raises 404 if not found."""
        instance = await self.repo.get_by_id(id)
        if instance is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{self.repo.model.__name__} not found",
            )
        return instance

    async def get_multi(
        self, *, offset: int = 0, limit: int = 100
    ) -> tuple[Sequence[ModelType], int]:
        """Paginated listing."""
        return await self.repo.get_multi(offset=offset, limit=limit)

    async def create(self, schema: CreateSchema) -> ModelType:
        """Create a record. Override pre_create for custom logic."""
        data = schema.model_dump()
        instance = await self.repo.create(**data)
        return instance

    async def update(self, id: uuid.UUID, schema: UpdateSchema) -> ModelType:
        """Update a record; raises 404 if not found."""
        instance = await self.get_by_id(id)
        data = schema.model_dump(exclude_unset=True)
        if not data:
            return instance
        instance = await self.repo.update(instance, **data)
        return instance

    async def delete(self, id: uuid.UUID) -> None:
        """Delete a record; raises 404 if not found."""
        instance = await self.get_by_id(id)
        await self.repo.delete(instance)
