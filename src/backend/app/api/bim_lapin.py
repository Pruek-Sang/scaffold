"""Additive One-Way Lapin 3D BIM Export API Routes (`/api/v1/design-runs/{id}/bim/...`).

Completely isolated from the 27-document `exports.py` contract so users can download
3D IFC4 + Lapin Parametric Intent immediately after a DesignRun finishes without
waiting for or modifying the 27-document batch pipeline.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project
from app.models.discipline import PlumbingSegment
from app.models.run_results import DesignRun
from app.security.project_access import AccessPolicy, require_design_run_access
from app.services.bim_lapin import (
    build_lapin_intent_payload,
    build_lapin_package_zip,
    compile_bim_3d_scene,
    render_ifc4_step,
)
from app.services.design_runs import get_calc_results_for_run
from app.services.house_source_ledger import _build_sanitary_ledger

router = APIRouter(tags=["BIM Lapin 3D Bridge"])


async def _build_scene_for_run(db: AsyncSession, run: DesignRun) -> tuple[dict[str, Any], str]:
    if run.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"DesignRun {run.id} is {run.status}; 3D Lapin export requires a completed run.",
        )
    proj = (await db.execute(select(Project).where(Project.id == run.project_id))).scalars().first()
    project_name = proj.name if proj is not None else "SCAFFOLD Project"
    project_code = proj.code if proj is not None else "SCAFFOLD"

    calc_rows = await get_calc_results_for_run(db, run.id)
    by_discipline = {row.discipline: row.output_data for row in calc_rows if isinstance(row.output_data, dict)}
    civil_calc = by_discipline.get("civil")
    electrical_calc = by_discipline.get("electrical") or {}

    snapshot = run.input_snapshot if isinstance(run.input_snapshot, dict) else {}
    try:
        sanitary = by_discipline.get("sanitary")
        routes = None
        if sanitary and sanitary.get("route_measurements"):
            result = await db.execute(select(PlumbingSegment).where(
                PlumbingSegment.design_run_id == run.id, PlumbingSegment.project_id == run.project_id,
            ))
            segments = list(result.scalars().all())
            routes = _build_sanitary_ledger(by_discipline, snapshot, {"plumbing_segments": segments}).pipe_routes
            if len(routes) != len(segments):
                raise ValueError("Duplicate or unbound sanitary segment")
        scene = compile_bim_3d_scene(
            sanitary_calc=sanitary,
            sanitary_routes=routes,
            design_run_id=str(run.id),
            project_name=project_name,
            project_code=project_code,
            spec_id=str(run.spec_id or ""),
            input_snapshot=snapshot,
            civil_calc=civil_calc,
            electrical_devices=electrical_calc.get("coordination_devices"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return scene, project_code


@router.get(
    "/design-runs/{design_run_id}/bim/lapin.ifc",
    summary="Download pure-Python IFC4 3D model for Lapin",
)
async def download_lapin_ifc(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    scene, project_code = await _build_scene_for_run(db, run)
    ifc_bytes = render_ifc4_step(scene).encode("utf-8")
    return Response(
        content=ifc_bytes,
        media_type="application/x-step",
        headers={
            "Content-Disposition": f'attachment; filename="{project_code}-BIM-MODEL.ifc"',
            "Content-Length": str(len(ifc_bytes)),
            "Cache-Control": "private, no-store",
        },
    )


@router.get(
    "/design-runs/{design_run_id}/bim/lapin-intent.json",
    summary="Download Lapin parametric centerline/grid intent recipe (JSON)",
)
async def download_lapin_intent(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    scene, _ = await _build_scene_for_run(db, run)
    payload = build_lapin_intent_payload(scene)
    return JSONResponse(content=payload)


@router.get(
    "/design-runs/{design_run_id}/bim/lapin-package.zip",
    summary="Download bundled Lapin 3D package (BIM-MODEL.ifc + LAPIN-INTENT.json + README)",
)
async def download_lapin_package(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    scene, project_code = await _build_scene_for_run(db, run)
    zip_bytes = build_lapin_package_zip(scene)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{project_code}-LAPIN-3D.zip"',
            "Content-Length": str(len(zip_bytes)),
            "Cache-Control": "private, no-store",
        },
    )
