"""
Export API Routes — /api/v1/design-runs/{id}/exports
=====================================================
Endpoints:
  POST   /design-runs/{id}/exports              — Generate all documents (background)
  POST   /design-runs/{id}/exports/{doc_code}   — Generate single document (synchronous)
  GET    /design-runs/{id}/exports              — List all exports
  GET    /exports/{id}/download                 — Download export file
  GET    /exports/available                     — List all supported document codes
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project
from app.models.drawing_export import Export
from app.models.run_results import DesignRun
from app.repositories.auth import UserRepository
from app.security.project_access import (
    AccessPolicy,
    require_design_run_access,
    require_export_access,
    require_project_access,
)
from app.services import document_jobs
from app.services.export_store import ExportStorageUnavailableError, sanitize_public_export_metadata
from app.services.exports import (
    DOCUMENT_GENERATORS,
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
    {"code": "A2", "name": "Building Elevations PDF"},
    {"code": "A3", "name": "Door Schedule (XLSX)"},
    {"code": "A4", "name": "Window Schedule (XLSX)"},
    {"code": "A6", "name": "Building Sections PDF"},
    {"code": "A7", "name": "Roof Plan PDF"},
    {"code": "C3", "name": "Load Combinations PDF"},
    {"code": "C4", "name": "Foundation Plan PDF"},
    {"code": "E3", "name": "Lighting & RCP Plan PDF"},
    {"code": "E4", "name": "Power & Receptacle Plan PDF"},
    {"code": "X2", "name": "Validation Report PDF"},
    {"code": "X3", "name": "Site Plan PDF"},
    {"code": "A-00", "name": "3D Project Cover & Drawing Index PDF"},
    {"code": "A-11", "name": "Door & Window Graphic Schedule PDF"},
    {"code": "A-12", "name": "3D Cutaway Plans & Stair Diagram PDF"},
    {"code": "A-24", "name": "Standard Stiffener Column & Lintel Detail PDF"},
    {"code": "ASSUMPTION-REGISTER", "name": "Assumptions & Price Sources PDF"},
    {"code": "BIM-MODEL", "name": "3D BIM Model (IFC4)"},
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
    background_tasks: BackgroundTasks,
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, metadata_only=True)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Generate all documents for a design run in the background.

    Returns 202 Accepted immediately. The stored batch is the job, so another
    server can finish it when this one stops.
    """
    design_run_id = run.id
    batch_id, claimed = await export_service.claim_batch(db, design_run_id)
    if claimed and not await document_jobs.hand_off("export", batch_id):
        background_tasks.add_task(document_jobs.run, "export", batch_id)

    return {
        "status": "processing",
        "design_run_id": str(design_run_id),
        "batch_id": str(batch_id),
        "document_count": len(DOCUMENT_GENERATORS),
        "message": "Generation started. Poll GET endpoint to check progress.",
    }


@router.post(
    "/design-runs/{design_run_id}/exports/{doc_code}",
    summary="Generate a single document",
    description=(
        "Generates a single document type for the given design run. Runs synchronously. "
        "With wait=false it returns 202 and a batch to poll, because a drawing can take longer "
        "than a proxy waits."
    ),
    response_model=None,
)
async def generate_single_export(
    doc_code: str,
    background_tasks: BackgroundTasks,
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, metadata_only=True)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    wait: bool = True,
) -> dict | JSONResponse:
    """Generate a single document type, now or as a stored job."""
    if not wait:
        run_id = run.id
        try:
            batch_id, claimed = await export_service.claim_batch(db, run_id, [doc_code])
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        if claimed and not await document_jobs.hand_off("export", batch_id):
            background_tasks.add_task(document_jobs.run, "export", batch_id)
        return JSONResponse(status_code=status.HTTP_202_ACCEPTED, background=background_tasks, content={
            "status": "processing", "design_run_id": str(run_id), "batch_id": str(batch_id),
            "document_code": doc_code,
        })
    try:
        result = await export_service.generate_one(db, run.id, doc_code)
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
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, metadata_only=True)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    batch_id: uuid.UUID | None = None,
) -> list[dict]:
    """List all exports for a design run."""
    if batch_id is None:
        return await export_service.list_exports(db, run.id)
    return await export_service.list_exports(db, run.id, batch_id=batch_id)


@router.get("/design-runs/{design_run_id}/exports/batches")
async def export_batches(
    background_tasks: BackgroundTasks,
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, metadata_only=True)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List the batch of a run, so a page can follow documents that it did not ask for."""
    batch = await export_service.current_batch(db, run.id)
    if batch is None:
        return []
    if batch.pop("needs_worker") and not await document_jobs.hand_off("export", uuid.UUID(batch["batch_id"])):
        background_tasks.add_task(document_jobs.run, "export", uuid.UUID(batch["batch_id"]))
    return [batch]


@router.get("/design-runs/{design_run_id}/exports/batches/{batch_id}")
async def export_batch_status(
    batch_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, metadata_only=True)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await export_service.batch_status(db, run.id, batch_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Export batch not found")
    # A reader who waits for a stopped worker also brings the next one.
    if result.pop("needs_worker") and not await document_jobs.hand_off("export", batch_id):
        background_tasks.add_task(document_jobs.run, "export", batch_id)
    return result


@router.get(
    "/projects/{project_id}/packages/{audience}.zip",
    summary="Download an audience package",
    description="Downloads a preliminary preview of available files, or an owner, engineer, or contractor ZIP.",
)
async def download_project_package(
    audience: str,
    run_id: uuid.UUID | None = None,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    role_names = await _get_user_role_names(db, current_user)
    try:
        package = await build_project_package(db, project.id, audience, role_names, run_id)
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
    export: Export = Depends(require_export_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Download an export file."""
    try:
        content, filename, mime_type = await export_service.download(db, export.id)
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
    except ExportStorageUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )


@router.get("/exports/{export_id}/metadata", summary="Read how an export was made")
async def read_export_metadata(
    export: Export = Depends(require_export_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return what a synchronous request answers, for a document that was made as a stored job."""
    # The access check loads the ids only.
    metadata = await db.scalar(select(Export.export_metadata).where(Export.id == export.id))
    return {
        "id": str(export.id), "design_run_id": str(export.design_run_id),
        "metadata": sanitize_public_export_metadata(metadata),
    }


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
