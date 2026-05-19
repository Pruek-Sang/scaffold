"""
Validation API Routes — /api/v1/projects/{project_id}/validation
=================================================================
Provides endpoints to trigger full and diff validation runs against
project specs, and to retrieve validation results.

All routes require role-based access control (RBAC).
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec
from app.models.run_results import DesignRun, ValidationResult
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)
from app.services.validation import ValidationEngine

router = APIRouter(
    prefix="/projects/{project_id}/validation",
    tags=["Validation"],
)


# ── Schemas ────────────────────────────────────────────────────────────────

class DiffValidationRequest(BaseModel):
    """Request body for diff validation — specifies which fields changed."""
    changed_fields: list[str] = Field(
        ..., min_length=1,
        description="List of field paths that changed (e.g. ['floor_count', 'rooms.0.area'])",
    )


class ValidationResultRead(BaseModel):
    """Read schema for a validation result."""
    model_config = {"from_attributes": True}

    id: uuid.UUID
    design_run_id: uuid.UUID
    project_id: uuid.UUID
    validation_rule_id: uuid.UUID
    result: str
    source_table: str
    source_id: uuid.UUID
    details: dict[str, Any]
    created_at: Any


# ── Helpers ────────────────────────────────────────────────────────────────

async def _verify_project_exists(
    project_id: uuid.UUID, db: AsyncSession,
) -> None:
    """Verify project exists, raise 404 if not."""
    stmt = select(Project).where(Project.id == project_id)
    result = await db.execute(stmt)
    if result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


async def _verify_spec_exists(
    project_id: uuid.UUID, spec_id: uuid.UUID, db: AsyncSession,
) -> ProjectSpec:
    """Verify spec exists and belongs to project, raise 404 if not."""
    stmt = select(ProjectSpec).where(
        ProjectSpec.id == spec_id,
        ProjectSpec.project_id == project_id,
    )
    result = await db.execute(stmt)
    spec = result.scalars().first()
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Spec version not found in this project",
        )
    return spec


async def _get_or_create_design_run(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    db: AsyncSession,
    current_user: User | None = None,
) -> DesignRun:
    """Get the latest pending design run for a project+spec,
    or create a new one if none exists.

    Uses the first active standard profile available. If none found,
    creates a transient run without a profile link.
    """
    # Try to find an existing pending run
    stmt = (
        select(DesignRun)
        .where(
            DesignRun.project_id == project_id,
            DesignRun.spec_id == spec_id,
            DesignRun.status == "pending",
        )
        .order_by(DesignRun.created_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    existing_run = result.scalars().first()
    if existing_run is not None:
        return existing_run

    # Find first active standard profile; fallback to any profile
    from app.models.catalog import StandardProfile

    profile_stmt = (
        select(StandardProfile)
        .where(StandardProfile.is_active.is_(True))
        .limit(1)
    )
    profile_result = await db.execute(profile_stmt)
    profile = profile_result.scalars().first()

    if profile is None:
        any_stmt = select(StandardProfile).limit(1)
        any_result = await db.execute(any_stmt)
        profile = any_result.scalars().first()

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No standard profile found — seed data required to create a design run",
        )

    run = DesignRun(
        project_id=project_id,
        spec_id=spec_id,
        standard_profile_id=profile.id,
        status="pending",
        input_snapshot={},
        created_by=current_user.id if current_user else None,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return run


# ── Routes ─────────────────────────────────────────────────────────────────

@router.post("/specs/{spec_id}/validate", status_code=200)
async def run_full_validation(
    spec_id: uuid.UUID,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> dict[str, Any]:
    """Run ALL active validation rules against a project spec.

    Creates a new design run (or reuses a pending one) and evaluates
    every active validation rule against the spec's ``spec_json``.
    Results are persisted to ``validation_results``.

    Returns a summary with total rules, pass/fail/skipped/error counts,
    and the list of results.
    """
    await _verify_spec_exists(project.id, spec_id, db)

    design_run = await _get_or_create_design_run(
        project.id, spec_id, db, current_user,
    )

    engine = ValidationEngine(db)
    results = await engine.run_full_validation(
        project_id=project.id,
        spec_id=spec_id,
        design_run_id=design_run.id,
    )

    return _build_validation_response(results, design_run.id)


@router.post("/specs/{spec_id}/validate-diff", status_code=200)
async def run_diff_validation(
    spec_id: uuid.UUID,
    payload: DiffValidationRequest,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> dict[str, Any]:
    """Run only validation rules whose fields intersect ``changed_fields``.

    Useful for incremental validation after a spec update. Deletes old
    results for the affected rules and persists new ones.

    Returns a summary with affected rule count and results.
    """
    await _verify_spec_exists(project.id, spec_id, db)

    design_run = await _get_or_create_design_run(
        project.id, spec_id, db, current_user,
    )

    engine = ValidationEngine(db)
    results = await engine.run_diff_validation(
        project_id=project.id,
        spec_id=spec_id,
        design_run_id=design_run.id,
        changed_fields=set(payload.changed_fields),
    )

    return _build_validation_response(results, design_run.id)


@router.get("/results", response_model=PaginatedResponse[ValidationResultRead])
async def list_validation_results(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[ValidationResultRead]:
    """List validation results for a project.

    Supports standard pagination. Results are ordered by creation date
    descending (most recent first).
    """
    repo = BaseRepository(ValidationResult, db)
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters={"project_id": str(project.id)},
        sort_by="created_at",
        order="desc",
    )
    return PaginatedResponse(
        items=items,  # type: ignore[arg-type]
        total=total,
        offset=pagination.offset,
        limit=pagination.limit,
    )


# ── Response builder ───────────────────────────────────────────────────────

def _build_validation_response(
    results: list[ValidationResult],
    design_run_id: uuid.UUID,
) -> dict[str, Any]:
    """Build a structured response summary from a list of results."""
    counts: dict[str, int] = {"pass": 0, "fail": 0, "warning": 0, "error": 0, "skipped": 0}
    for r in results:
        key = r.result if r.result in counts else "error"
        counts[key] += 1

    return {
        "design_run_id": str(design_run_id),
        "total": len(results),
        "counts": counts,
        "results": [
            {
                "id": str(r.id),
                "validation_rule_id": str(r.validation_rule_id),
                "result": r.result,
                "details": r.details,
                "created_at": str(r.created_at) if r.created_at else None,
            }
            for r in results
        ],
    }
