"""Additive One-Way Lapin 3D BIM Export API Routes (`/api/v1/design-runs/{id}/bim/...`).

Completely isolated from the 27-document `exports.py` contract so users can download
3D IFC4 + Lapin Parametric Intent immediately after a DesignRun finishes without
waiting for or modifying the 27-document batch pipeline.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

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
from app.services.bim_lapin import scene_store
from app.services.bim_lapin.preview_renderer import _build_scene_mesh
from app.services.bim_lapin.scene_compiler import coordination_layers
from app.services.calculators.stair_components import stair_part_codes
from app.services.design_runs import get_calc_results_for_run
from app.services.generators.artifact_render import design_run_source_time
from app.services.house_source_ledger import _build_sanitary_ledger

logger = logging.getLogger(__name__)
router = APIRouter(tags=["BIM Lapin 3D Bridge"])
_R2_ENABLED = scene_store.configured()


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
        from app.services.electrical_route_review import conduit_axes

        # A house takes seconds to compile. On the event loop that would stop every other request,
        # and those keep their database connections while they wait.
        scene = await run_in_threadpool(
            compile_bim_3d_scene,
            electrical_routes=conduit_axes(electrical_calc),
            sanitary_calc=sanitary,
            sanitary_routes=routes,
            design_run_id=str(run.id),
            project_name=project_name,
            project_code=project_code,
            spec_id=str(run.spec_id or ""),
            input_snapshot=snapshot,
            civil_calc=civil_calc,
            electrical_devices=electrical_calc.get("coordination_devices"),
            service_panel=electrical_calc.get("service_panel_placement"),
            cooling=(by_discipline.get("hvac") or {}).get("split_layout"),
            communication=electrical_calc.get("communication_layout"),
            surge=electrical_calc.get("surge_protection"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    if takeoff := await run_in_threadpool(_viewer_takeoff, by_discipline, snapshot.get("architecture_geometry")):
        scene["takeoff"] = takeoff
    scene["stair_codes"] = stair_part_codes(snapshot.get("architecture_geometry") or {}, scene)
    return scene, project_code


def _surface_lines(geometry: dict[str, Any]) -> list[dict[str, Any]]:
    """Walls and roof covering as the architecture BOQ measures them, from the frozen geometry."""
    from app.services.calculators.wall_surface_takeoff import wall_surface_takeoff
    from app.services.generators.architectural_finish_takeoff import architectural_finish_takeoff

    lines: list[dict[str, Any]] = []
    try:
        walls = wall_surface_takeoff(geometry, lineage={}) or {}
    except (KeyError, TypeError, ValueError):
        # A label without a quantity says that it is pending. It must not take the whole model down.
        logger.warning("3D wall quantities unavailable", exc_info=True)
        walls = {}
    volumes = walls.get("wall_assembly_volumes", [])
    # One storey without a volume would make the total of the house look complete.
    if all(row["net_volume_m3"] for row in volumes):
        for row in volumes:
            lines.append({"id": f"wall.volume.{row['floor_id']}", "section": "wall_volume",
                          "floor_id": row["floor_id"], "quantity": round(row["net_volume_m3"], 3), "unit": "m3"})
    ancillary = geometry.get("ancillary_geometry") or {}
    corners: dict[str, list[tuple[int, float, float]]] = {}
    for vertex in ancillary.get("roof_plane_boundary_vertices") or []:
        corners.setdefault(str(vertex["roof_plane_id"]), []).append(
            (vertex["vertex_order"], float(vertex["x_m"]) * 1000.0, float(vertex["y_m"]) * 1000.0))
    planes = [{
        "id": plane["id"], "label": plane.get("plane_label"), "material": plane.get("material"),
        "properties": plane.get("properties"), "source_ref": {"source_table": "bim.roof_planes", "source_id": plane["id"]},
        "vertices": [(x, y) for _, x, y in sorted(corners.get(str(plane["id"]), []))],
    } for plane in ancillary.get("roof_planes") or []]
    try:
        roof = architectural_finish_takeoff(SimpleNamespace(  # type: ignore[arg-type]
            spec_id=str(geometry.get("spec_id") or ""), spec_json={},
            dxf_composition=SimpleNamespace(floors=[], roof=SimpleNamespace(planes=planes)),
        ))["rows"]
        if len(roof) != len(planes):
            raise ValueError("A roof plane has no measured surface")
    except (KeyError, TypeError, ValueError):
        logger.warning("3D roof quantities unavailable", exc_info=True)
        roof = []
    lines += [{"id": f"finish.roof.{row['source_id']}", "section": "roof_covering", "floor_id": None,
               "quantity": round(row.get("net_geometric_area_m2") or row["area_m2"], 3), "unit": "m2"} for row in roof]
    return lines


def _viewer_takeoff(
    by_discipline: dict[str, dict[str, Any]], geometry: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Quantities of the frozen takeoff for the 3D labels. No price leaves this function."""
    civil = (by_discipline.get("civil") or {}).get("civil_v2")
    register = (civil if isinstance(civil, dict) else {}).get("rebar_takeoff") or {}
    members = [{
        "id": str(row["member_id"]), "category": str(row["category"]), "floor_number": row.get("floor_number"),
        "footing_code": row.get("footing_code"), "concrete_m3": float(row["net_volume_m3"]),
        "formwork_m2": float(row.get("formwork_m2") or 0),
    } for row in register.get("concrete_rows") or []]
    steel: dict[str, float] = {}
    for row in register.get("rebar_rows") or []:
        # Bar rows of beams and columns do not name a storey, so they stay totals of their category.
        steel[str(row["category"])] = steel.get(str(row["category"]), 0.0) + float(row["weight_kg"])
    lines = _surface_lines(geometry) if isinstance(geometry, dict) else []
    lines += [{
        "id": item.get("quantity_evidence_id"), "section": item.get("section"),
        # Masonry is the one line that the BOQ measures by storey, and its evidence ID names the storey.
        "floor_id": (str(item["quantity_evidence_id"]).removeprefix("boq.masonry.")
                     if str(item.get("quantity_evidence_id")).startswith("boq.masonry.") else None),
        "quantity": float(item["quantity"]), "unit": str(item["unit"]),
    } for item in (by_discipline.get("boq") or {}).get("items") or []
        if isinstance(item, dict) and item.get("quantity") is not None and item.get("unit")
        # The member register already holds the concrete, bars and formwork of these lines.
        and not (members and item.get("discipline") == "civil")]
    if not (members or steel or lines):
        return None
    return {"members": members, "steel_kg": {key: round(value, 2) for key, value in steel.items()}, "lines": lines}


def _part_marks(scene: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Codes that the drawings, schedules and quantity books print for the parts that can be picked in 3D."""
    marks = {str(row["id"]): {"mark": str(row[key])}
             for name, key in (("columns", "label"), ("pedestals", "label"), ("foundations", "code"))
             for row in scene.get(name) or [] if row.get("id") and row.get(key)}
    for row in scene.get("openings") or []:
        if row.get("number"):
            typed = str(row["opening_type"]) in {"door", "window"}
            marks[str(row["id"])] = {"mark": str(row["number"]), **({"type": str(row["code"])} if typed else {})}
    for part in scene.get("lintels") or []:
        marks[part["id"]] = {"mark": f"{part['code']} · {part['number']}"}
    for key, code in (scene.get("stair_codes") or {}).items():
        marks[key] = {"mark": code}
    return marks


def _viewer_response(scene: dict[str, Any], project_id: UUID) -> JSONResponse:
    """Reuse A-12's clipped openings and roof faces, without serializing the input snapshot."""
    # Fascia and gables share colours with window frames and exterior walls.
    # Group by source before tessellation so toggling the roof hides its trim too.
    roof = {k: scene.get(k, []) for k in (
        "gable_walls", "roof_planes", "roof_fascia", "roof_soffit", "parapet_walls", "roof_details",
    )}
    surfaces: dict[str, list[float]] = {}
    element_ranges: dict[str, list[dict[str, Any]]] = {}
    tri_counts: dict[str, int] = {}
    for model, is_roof in ((scene, False), (roof, True)):
        meta_by_oid: dict[int, dict[str, str | None]] = {}
        tris, _ = _build_scene_mesh(
            model,
            mode="cover_shaded",
            show_roof=is_roof,
            show_site=False,
            show_furniture=not is_roof,
            element_meta_out=meta_by_oid,
            stair_parts=True,
        )
        for a, b, c, style, _, oid in tris:
            key = f"roof/{style}" if is_roof else style
            tri_idx = tri_counts.get(key, 0)
            surfaces.setdefault(key, []).extend(float(v) for point in (a, b, c) for v in point)
            tri_counts[key] = tri_idx + 1
            meta = meta_by_oid.get(oid)
            if meta and meta.get("id"):
                ranges = element_ranges.setdefault(key, [])
                if (
                    ranges
                    and ranges[-1]["id"] == meta["id"]
                    and ranges[-1]["start"] + ranges[-1]["count"] == tri_idx
                ):
                    ranges[-1]["count"] += 1
                else:
                    ranges.append({
                        "start": tri_idx,
                        "count": 1,
                        "id": meta["id"],
                        "category": meta.get("category") or style,
                        "floor_id": meta.get("floor_id"),
                    })
    if not surfaces:
        raise ValueError("No renderable building geometry for this run")
    return JSONResponse(
        content={
            **{k: scene[k] for k in (
                "schema", "lineage", "coordinate_system", "units", "storeys", "walls",
                "foundations", "pedestals", "lintels",
            )},
            "project_id": str(project_id),
            **({"parking_side": scene["parking_side"]} if "parking_side" in scene else {}),
            **({"archetype_id": scene["archetype_id"]} if "archetype_id" in scene else {}),
            **{key: scene[key] for key in (
                "pipe_axis_study", "pipe_route_review", "beams", "piles", "ceilings", "takeoff",
            ) if key in scene},
            "surfaces": surfaces,
            "element_ranges": element_ranges,
            "part_marks": _part_marks(scene),
            "layers": coordination_layers(scene),
        },
        headers={"Cache-Control": "private, no-store"},
    )


def _plan_response(scene: dict[str, Any], project_id: UUID) -> JSONResponse:
    """The systems and structure of one run for the 2D plan, without tessellated surfaces."""
    return JSONResponse(
        content={
            **{k: scene[k] for k in (
                "lineage", "coordinate_system", "units", "storeys", "walls", "foundations",
                "grids", "columns", "beams",
            )},
            "schema": "scaffold.bim_plan/1",
            "project_id": str(project_id),
            "layers": coordination_layers(scene),
        },
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/projects/{project_id}/design-runs/{design_run_id}/bim/scene.json")
async def get_bim_scene(
    project_id: UUID,
    run: DesignRun = Depends(require_design_run_access(
        AccessPolicy.READ, snapshot_only=not _R2_ENABLED, scene_identity_only=_R2_ENABLED,
    )),
    db: AsyncSession = Depends(get_db),
    view: Literal["full", "plan"] = "full",
) -> Response:
    if project_id != run.project_id:
        raise HTTPException(status_code=404, detail="Design run not found for this project")
    ref = None
    if _R2_ENABLED and run.status == "completed":
        if view == "full":
            name, code = (await db.execute(
                select(Project.name, Project.code).where(Project.id == project_id)
            )).one()
            ref = scene_store.SceneRef.for_run(run, name, code)
            saved = await run_in_threadpool(scene_store.read_scene, ref)
            if saved is not None:
                return Response(saved, media_type="application/json",
                                headers={"Cache-Control": "private, no-store", "X-Scene-Source": "r2"})
        await db.refresh(run, attribute_names=["input_snapshot"])
    scene, _ = await _build_scene_for_run(db, run)
    try:
        if view == "plan":
            return await run_in_threadpool(_plan_response, scene, project_id)
        response = await run_in_threadpool(_viewer_response, scene, project_id)
        if ref is not None:
            stored = await run_in_threadpool(scene_store.write_scene, ref, bytes(response.body))
            response.headers["X-Scene-Source"] = "generated-stored" if stored else "generated-only"
        return response
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get(
    "/design-runs/{design_run_id}/bim/lapin.ifc",
    summary="Download pure-Python IFC4 3D model for Lapin",
)
async def download_lapin_ifc(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, snapshot_only=True)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    scene, project_code = await _build_scene_for_run(db, run)
    source_time = design_run_source_time(run.created_at, run.finished_at)
    ifc_bytes = (await run_in_threadpool(render_ifc4_step, scene, source_time=source_time)).encode("utf-8")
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
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, snapshot_only=True)),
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
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, snapshot_only=True)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    scene, project_code = await _build_scene_for_run(db, run)
    source_time = design_run_source_time(run.created_at, run.finished_at)
    zip_bytes = await run_in_threadpool(build_lapin_package_zip, scene, source_time=source_time)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{project_code}-LAPIN-3D.zip"',
            "Content-Length": str(len(zip_bytes)),
            "Cache-Control": "private, no-store",
        },
    )
