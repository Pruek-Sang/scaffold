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
from app.models.run_results import DesignRun
from app.services.exports import (
    DOCUMENT_GENERATORS,
    ExportNotFoundError,
    ExportService,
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
    # Verify design run exists first (fast synchronous check)
    stmt = select(DesignRun).where(DesignRun.id == design_run_id)
    result = await db.execute(stmt)
    design_run = result.scalars().first()
    if design_run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"DesignRun {design_run_id} not found",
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
    return await export_service.list_exports(db, design_run_id)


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
