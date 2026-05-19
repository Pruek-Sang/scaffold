"""
Export API Routes — /api/v1/design-runs/{id}/exports
=====================================================
Endpoints:
  POST   /design-runs/{id}/exports              — Generate all documents (background)
  POST   /design-runs/{id}/exports/{doc_code}   — Generate single document (synchronous)
  GET    /design-runs/{id}/exports              — List all exports
  GET    /exports/{id}/download                 — Download export file

Document codes:
  - BOQ-ARCH, BOQ-ELEC, BOQ-SAN, BOQ-CONC, BOQ-DW
  - LOAD-SCHEDULE, FIXTURE-SCHEDULE, REBAR-SCHEDULE
  - OWNER-SUMMARY, STR-CALC, PUMP-CALC, SLD
  - FLR-PLAN-PDF, FLR-PLAN-DXF, PIPE-LAYOUT, AUTOLISP
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import _get_session_factory, get_db
from app.models.admin import User
from app.models.bim_core import Project
from app.models.run_results import DesignRun
from app.repositories.auth import UserRepository
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)
from app.services.exports import (
    ExportNotFoundError,
    ExportService,
)
from app.services.package_bundles import (
    PackageBundleError,
    build_project_package,
    list_project_schedule,
)

logger = logging.getLogger("scaffold.api.exports")

router = APIRouter(tags=["Exports"])

export_service = ExportService()

# ── Available document types (for documentation) ───────────────────────────
AVAILABLE_DOCUMENTS: list[dict[str, str]] = [
    {"code": "BOQ-ARCH", "name": "BOQ สถาปัตยกรรม"},
    {"code": "BOQ-ELEC", "name": "BOQ ไฟฟ้า"},
    {"code": "BOQ-SAN", "name": "BOQ สุขาภิบาล"},
    {"code": "BOQ-CONC", "name": "BOQ คอนกรีต/โครงสร้าง"},
    {"code": "BOQ-DW", "name": "BOQ ประตู-หน้าต่าง"},
    {"code": "LOAD-SCHEDULE", "name": "Load Schedule"},
    {"code": "FIXTURE-SCHEDULE", "name": "Fixture Schedule"},
    {"code": "REBAR-SCHEDULE", "name": "Rebar Schedule"},
    {"code": "OWNER-SUMMARY", "name": "Owner Summary Report"},
    {"code": "STR-CALC", "name": "Structural Calculation"},
    {"code": "PUMP-CALC", "name": "Pump Calculation"},
    {"code": "SLD", "name": "Single Line Diagram"},
    {"code": "FLR-PLAN-PDF", "name": "Floor Plan PDF"},
    {"code": "FLR-PLAN-DXF", "name": "Floor Plan DXF"},
    {"code": "PIPE-LAYOUT", "name": "Pipe Layout"},
    {"code": "AUTOLISP", "name": "AutoLISP Script"},
]


async def _get_user_role_names(db: AsyncSession, user: User) -> set[str]:
    user_with_roles = await UserRepository(db).get_with_roles(user.id)
    if user_with_roles is None:
        return set()
    return {
        user_role.role.name
        for user_role in user_with_roles.user_roles
        if user_role.role and user_role.role.name
    }


# ── Background task helper ─────────────────────────────────────────────────


async def _generate_all_background(design_run_id: uuid.UUID) -> None:
    """Background task: generate all exports with its own DB session.

    Uses an independent session factory so the background task does not
    share or hold onto the request session (session safety).
    """
    factory = _get_session_factory()
    async with factory() as db:
        try:
            # generate_all() commits internally; rollback on any unexpected error.
            await export_service.generate_all(db, design_run_id)
        except Exception as exc:
            logger.error("Background export generation failed for run %s: %s", design_run_id, exc)
            await db.rollback()


# ── Endpoints ──────────────────────────────────────────────────────────────


@router.post(
    "/design-runs/{design_run_id}/exports",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Generate all documents for a design run (background)",
    description=(
        "Kicks off background generation of ALL document types. "
        "Returns 202 Accepted immediately. Poll GET endpoint to check progress."
    ),
)
async def generate_all_exports(
    design_run_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Generate all documents for a design run in the background.

    Returns 202 Accepted immediately. The actual generation runs as a
    FastAPI BackgroundTask with its own DB session.
    """
    # Verify design run exists and user has project access
    stmt = select(DesignRun).where(DesignRun.id == design_run_id)
    result = await db.execute(stmt)
    design_run = result.scalars().first()
    if design_run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"DesignRun {design_run_id} not found",
        )

    # Verify user has project-level access (not shared, direct check via
    # the dependency logic to avoid import loop)
    from app.models.bim_core import Project as BimProject

    proj_stmt = select(BimProject).where(BimProject.id == design_run.project_id)
    proj_result = await db.execute(proj_stmt)
    proj = proj_result.scalars().first()
    if proj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    if proj.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    # Schedule background generation
    background_tasks.add_task(_generate_all_background, design_run_id)

    return {
        "status": "processing",
        "design_run_id": str(design_run_id),
        "document_count": len(AVAILABLE_DOCUMENTS),
        "message": "Generation started. Poll GET endpoint to check progress.",
    }


@router.post(
    "/design-runs/{design_run_id}/exports/{doc_code}",
    summary="Generate a single document",
    description="Generates a single document type for the given design run. Runs synchronously.",
)
async def generate_single_export(
    design_run_id: uuid.UUID,
    doc_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Generate a single document type (synchronous)."""
    # Verify user has access to the design run's project
    from app.models.bim_core import Project as BimProject

    dr_stmt = select(DesignRun).where(DesignRun.id == design_run_id)
    dr_result = await db.execute(dr_stmt)
    design_run = dr_result.scalars().first()
    if design_run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="DesignRun not found",
        )
    proj_stmt = select(BimProject).where(BimProject.id == design_run.project_id)
    proj_result = await db.execute(proj_stmt)
    proj = proj_result.scalars().first()
    if proj is None or proj.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    try:
        result = await export_service.generate_one(db, design_run_id, doc_code)
        return result
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Export generation failed: {exc}",
        )


@router.get(
    "/design-runs/{design_run_id}/exports",
    summary="List all exports for a design run",
    description="Returns a list of all generated export records.",
)
async def list_exports(
    design_run_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    """List all exports for a design run."""
    # Verify user has access to the design run's project
    from app.models.bim_core import Project as BimProject

    dr_stmt = select(DesignRun).where(DesignRun.id == design_run_id)
    dr_result = await db.execute(dr_stmt)
    design_run = dr_result.scalars().first()
    if design_run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="DesignRun not found",
        )
    proj_stmt = select(BimProject).where(BimProject.id == design_run.project_id)
    proj_result = await db.execute(proj_stmt)
    proj = proj_result.scalars().first()
    if proj is None or proj.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    return await export_service.list_exports(db, design_run_id)


@router.get(
    "/projects/{project_id}/packages/{audience}.zip",
    summary="Download an audience package",
    description="Downloads an owner, engineer, or contractor ZIP assembled from bim.exports.content.",
)
async def download_project_package(
    audience: str,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    role_names = await _get_user_role_names(db, current_user)
    try:
        package = await build_project_package(db, project.id, audience, role_names)
    except PackageBundleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_detail()) from exc

    return Response(
        content=package.content,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{package.filename}"',
            "Content-Length": str(len(package.content)),
            "Cache-Control": "private, no-store",
        },
    )


@router.get(
    "/projects/{project_id}/schedule",
    summary="List project schedule rows",
    description="Returns room/floor/discipline schedule rows with export status.",
)
async def get_project_schedule(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    try:
        return await list_project_schedule(db, project.id)
    except PackageBundleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_detail()) from exc


@router.get(
    "/exports/{export_id}/download",
    summary="Download an export file",
    description="Downloads the export file by ID.",
)
async def download_export(
    export_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Download an export file."""
    try:
        content, filename, mime_type = await export_service.download(db, export_id)
        return Response(
            content=content,
            media_type=mime_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Length": str(len(content)),
            },
        )
    except ExportNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )


@router.get(
    "/exports/available",
    summary="List available document types",
    description="Returns the list of all document codes that can be generated.",
)
async def list_available_documents(
    current_user: User = Depends(get_current_user),
) -> list[dict[str, str]]:
    """List available document types."""
    return AVAILABLE_DOCUMENTS
