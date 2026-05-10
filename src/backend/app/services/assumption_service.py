"""
Assumption service — CRUD operations + lifecycle state machine enforcement.
===========================================================================

Coordinates the ``Assumption`` model with the state machine from
:mod:`app.services.spec_lifecycle` and emits events on status transitions.

Usage::

    service = AssumptionService(db)
    assumption = await service.create(spec_id, field_path="foo.bar", ...)
    await service.transition(assumption.id, "confirmed")
"""

from __future__ import annotations

import uuid
from typing import Any, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import Assumption, ProjectSpec
from app.repositories.base import BaseRepository
from app.services.spec_lifecycle import validate_transition
from app.services.events import ASSUMPTION_CHANGED, EventBus


class AssumptionService:
    """Assumption business logic — CRUD + lifecycle enforcement."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = BaseRepository(Assumption, db)

    # ── CRUD ──────────────────────────────────────────────────────────

    async def create(self, project_spec_id: uuid.UUID, **kwargs: Any) -> Assumption:
        """Create a new assumption for the given spec.

        Status defaults to ``"unknown"`` (set at the DB column default);
        callers should not supply a status in ``kwargs``.

        Args:
            project_spec_id: The parent spec UUID.
            **kwargs: Assumption fields (field_path, assumption_text, etc.).

        Returns:
            The newly created :class:`Assumption` instance.

        Raises:
            ValueError: If the parent spec does not exist.
        """
        # Verify the parent spec exists
        stmt = select(ProjectSpec).where(ProjectSpec.id == project_spec_id)
        result = await self.db.execute(stmt)
        if result.scalars().first() is None:
            raise ValueError(f"ProjectSpec {project_spec_id} not found")

        return await self.repo.create(project_spec_id=project_spec_id, **kwargs)

    async def get_by_id(self, assumption_id: uuid.UUID) -> Optional[Assumption]:
        """Fetch a single assumption by its UUID.

        Returns:
            The :class:`Assumption` instance, or ``None`` if not found.
        """
        return await self.repo.get_by_id(assumption_id)

    async def list_for_spec(
        self,
        project_spec_id: uuid.UUID,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[Sequence[Assumption], int]:
        """List assumptions belonging to a spec, with pagination.

        Returns:
            A tuple ``(items, total_count)``.
        """
        return await self.repo.get_multi_filtered(
            offset=offset,
            limit=limit,
            filters={"project_spec_id": str(project_spec_id)},
        )

    async def update(
        self, assumption_id: uuid.UUID, **kwargs: Any
    ) -> Assumption:
        """Update assumption text/confidence/source.

        Does **not** change the ``status`` field — use
        :meth:`transition` for status changes.

        Args:
            assumption_id: The assumption UUID to update.
            **kwargs: Fields to update (assumption_text, confidence, source).

        Returns:
            The updated :class:`Assumption` instance.

        Raises:
            ValueError: If the assumption is not found.
        """
        assumption = await self.get_by_id(assumption_id)
        if assumption is None:
            raise ValueError(f"Assumption {assumption_id} not found")

        return await self.repo.update(assumption, **kwargs)

    # ── Lifecycle (status transitions) ────────────────────────────────

    async def transition(
        self, assumption_id: uuid.UUID, target_status: str
    ) -> Assumption:
        """Transition an assumption to a new status.

        Validates the transition against the state machine in
        :func:`app.services.spec_lifecycle.validate_transition`.

        On success, emits an ``ASSUMPTION_CHANGED`` event.

        Args:
            assumption_id: The assumption UUID to transition.
            target_status: The desired new status (e.g. ``"confirmed"``).

        Returns:
            The updated :class:`Assumption` instance with the new status.

        Raises:
            ValueError: If the assumption is not found or the transition
                        is not allowed.
        """
        assumption = await self.get_by_id(assumption_id)
        if assumption is None:
            raise ValueError(f"Assumption {assumption_id} not found")

        old_status = assumption.status

        validate_transition(old_status, target_status)

        updated = await self.repo.update(assumption, status=target_status)

        # Fire-and-forget event — handler exceptions are logged, not raised
        await EventBus.emit(
            ASSUMPTION_CHANGED,
            {
                "assumption_id": str(updated.id),
                "project_spec_id": str(updated.project_spec_id),
                "field_path": updated.field_path,
                "old_status": old_status,
                "new_status": target_status,
            },
        )

        return updated
