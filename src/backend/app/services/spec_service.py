"""
SpecService — business logic for versioned BIM specs.

Handles:
- Spec version creation with is_latest management
- Immutability enforcement (only latest version editable)
- Engineer-only field checks on spec_json updates
- Event emission via EventBus
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.models.bim_core import Project, ProjectSpec, SignOff
from app.models.admin import User, UserRole
from app.repositories.base import BaseRepository
from app.constants.engineer_fields import is_engineer_only_field
from app.services.events import EventBus, SPEC_CREATED, SPEC_UPDATED, SPEC_FINALIZED


class SpecService:
    """Service layer for project spec operations.

    Encapsulates all business rules around spec versioning,
    immutability, engineer-only field enforcement, and events.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = BaseRepository(ProjectSpec, db)

    # ── Public API ─────────────────────────────────────────────────────

    async def create_spec(
        self,
        project_id: uuid.UUID,
        current_user: User,
        **kwargs: Any,
    ) -> ProjectSpec:
        """Create a new spec version.

        1. Verify project exists.
        2. Set all existing versions' ``is_latest`` to ``False``.
        3. Allocate next version number (with retry on IntegrityError).
        4. Create new spec with ``is_latest=True``.
        5. Emit ``SPEC_CREATED`` event.

        All mutations (mark-all-not-latest + insert) happen in a single
        transaction so a rollback on IntegrityError undoes *both* — no
        orphan "no latest version" window.

        Args:
            project_id: Target project UUID.
            current_user: The authenticated user creating the spec.
            **kwargs: Additional fields for the new ProjectSpec (e.g.
                      ``spec_json``, ``source_type``, ``source_message_id``).

        Returns:
            The newly created ProjectSpec.

        Raises:
            HTTPException 404: Project not found.
            HTTPException 409: Version allocation conflict (after retry).
        """
        await self._verify_project_exists(project_id)

        for _attempt in range(2):
            # Step 2: Mark all existing versions as not latest (flush, no commit)
            await self._mark_all_not_latest(project_id)

            # Step 3: Allocate next version
            version = await self._get_next_version(project_id)

            # Step 4: Create new spec with is_latest=True (manual add + atomic commit)
            try:
                spec = ProjectSpec(
                    project_id=project_id,
                    version=version,
                    is_latest=True,
                    created_by=current_user.id,
                    **kwargs,
                )
                self.db.add(spec)
                await self.db.commit()
                await self.db.refresh(spec)
            except IntegrityError:
                await self.db.rollback()
                continue

            # Step 5: Emit event
            await EventBus.emit(SPEC_CREATED, {
                "spec_id": str(spec.id),
                "project_id": str(project_id),
                "version": version,
                "created_by": str(current_user.id),
            })
            return spec

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not allocate spec version — please retry",
        )

    async def update_spec(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
        data: dict[str, Any],
        current_user: User,
    ) -> ProjectSpec:
        """Update a spec version.

        Enforces:
        1. Spec must exist and belong to the project.
        2. Only ``is_latest=True`` specs can be updated (immutability).
        3. If ``spec_json`` is changing, check engineer-only field access.

        Args:
            project_id: Target project UUID.
            spec_id: Spec version UUID to update.
            data: Dictionary of fields to update (exclude_unset).
            current_user: The authenticated user.

        Returns:
            The updated ProjectSpec.

        Raises:
            HTTPException 404: Spec not found in this project.
            HTTPException 409: Spec is not the latest version (immutable).
            HTTPException 403: Engineer-only field edited without engineer role.
        """
        spec = await self._get_spec_or_404(project_id, spec_id)

        # Immutability check
        if not spec.is_latest:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "E409002",
                    "message": "Cannot edit a previous spec version — only the latest version is mutable",
                },
            )

        # Engineer-only field check on spec_json changes
        if "spec_json" in data and data["spec_json"] is not None:
            await self._check_signed_locks(spec.id)
            await self._check_engineer_fields(
                data["spec_json"], current_user,
            )

        updated = await self.repo.update(spec, **data)

        await EventBus.emit(SPEC_UPDATED, {
            "spec_id": str(spec.id),
            "project_id": str(project_id),
            "updated_by": str(current_user.id),
        })

        return updated

    async def finalize_spec(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
        current_user: User,
    ) -> ProjectSpec:
        """Mark a spec as finalized (status = ``'finalized'``, immutable forever).

        Args:
            project_id: Target project UUID.
            spec_id: Spec version UUID to finalize.
            current_user: The authenticated user.

        Returns:
            The finalized ProjectSpec.

        Raises:
            HTTPException 404: Spec not found in this project.
            HTTPException 409: Spec is already finalized.
        """
        spec = await self._get_spec_or_404(project_id, spec_id)
        if spec.status == "finalized":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Spec is already finalized",
            )
        updated = await self.repo.update(spec, status="finalized")

        await EventBus.emit(SPEC_FINALIZED, {
            "spec_id": str(spec.id),
            "project_id": str(project_id),
            "finalized_by": str(current_user.id),
        })

        return updated

    # ── Internal helpers ───────────────────────────────────────────────

    async def _verify_project_exists(self, project_id: uuid.UUID) -> Project:
        """Verify project exists, raise 404 if not."""
        stmt = select(Project).where(Project.id == project_id)
        result = await self.db.execute(stmt)
        project = result.scalars().first()
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found",
            )
        return project

    async def _mark_all_not_latest(self, project_id: uuid.UUID) -> None:
        """Set ``is_latest = False`` for all specs of a project.

        Uses ``flush()`` — NOT ``commit()`` — so the caller (``create_spec``)
        can atomically commit both this update and the new spec insert
        together. If the insert fails, a single ``rollback()`` undoes both.
        """
        stmt = (
            update(ProjectSpec)
            .where(ProjectSpec.project_id == project_id)
            .values(is_latest=False)
        )
        await self.db.execute(stmt)
        # Do NOT commit here — the caller commits the whole transaction.

    async def _get_next_version(self, project_id: uuid.UUID) -> int:
        """Return ``max(version) + 1`` for a project's specs."""
        stmt = (
            select(func.coalesce(func.max(ProjectSpec.version), 0))
            .where(ProjectSpec.project_id == project_id)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one() + 1  # type: ignore[return-value]

    async def _get_spec_or_404(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
    ) -> ProjectSpec:
        """Fetch spec by id + project_id, or raise 404."""
        stmt = select(ProjectSpec).where(
            ProjectSpec.id == spec_id,
            ProjectSpec.project_id == project_id,
        )
        result = await self.db.execute(stmt)
        spec = result.scalars().first()
        if spec is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Spec version not found in this project",
            )
        return spec

    async def _check_engineer_fields(
        self,
        spec_json: dict[str, Any],
        current_user: User,
    ) -> None:
        """Check whether incoming ``spec_json`` contains engineer-only fields.

        If any top-level key in ``spec_json`` is engineer-only according to
        :func:`is_engineer_only_field`, this method verifies that the current
        user has a ``"Design Engineer"`` role. The role is fetched from the
        database via eager-loaded ``user_roles`` if not already loaded.

        Args:
            spec_json: The incoming ``spec_json`` dict to inspect.
            current_user: The authenticated user.

        Raises:
            HTTPException 403: Engineer-only fields found but user lacks
                               the Design Engineer role.
        """
        engineer_fields = {
            k for k in spec_json.keys() if is_engineer_only_field(k)
        }
        if not engineer_fields:
            return

        # Fetch user roles if not already loaded
        user_role_names = await self._get_user_role_names(current_user.id)

        if not {"Design Engineer", "Engineer"}.intersection(user_role_names):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "E403001",
                    "message": (
                        f"Engineer-only fields require Design Engineer role. "
                        f"Fields: {', '.join(sorted(engineer_fields))}"
                    ),
                },
            )

    async def _get_user_role_names(self, user_id: uuid.UUID) -> set[str]:
        """Fetch role names for a user, using joinedload for efficiency."""
        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(joinedload(User.user_roles).joinedload(UserRole.role))
        )
        result = await self.db.execute(stmt)
        user = result.unique().scalars().first()
        if user is None or user.user_roles is None:
            return set()
        return {ur.role.name for ur in user.user_roles if ur.role}

    async def _check_signed_locks(self, spec_id: uuid.UUID) -> None:
        """Reject spec_json edits when any discipline sign-off is approved."""
        stmt = (
            select(SignOff)
            .where(SignOff.project_spec_id == spec_id, SignOff.status == "approved")
            .limit(1)
        )
        result = await self.db.execute(stmt)
        signoff = result.scalars().first()
        if signoff is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "E409_SIGNED_DISCIPLINE_LOCK",
                    "message": (
                        "Spec has approved discipline sign-offs. "
                        "Create a new spec/revision before changing signed scope."
                    ),
                    "signoff_id": str(signoff.id),
                },
            )
