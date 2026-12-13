"""Stateless MCP transport for existing read-only design services."""

from __future__ import annotations

import json
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.admin import User
from app.models.run_results import DesignRun
from app.security.project_access import AccessPolicy, require_design_run_access
from app.services.calculators.roof_geometry import RoofGeometryInputError, solve_rectangular_roof


router = APIRouter(tags=["Read-only MCP"])
_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26")
_MAX_REQUEST_BYTES = 16_384
_read_run = require_design_run_access(AccessPolicy.READ)


class RunArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: UUID


class RoofPreviewArguments(RunArguments):
    pitch_deg: Annotated[float, Field(strict=True, gt=0, lt=90, allow_inf_nan=False)]


_TOOLS: dict[str, tuple[str, type[RunArguments]]] = {
    "get_design_run_summary": ("Read the status and preliminary results of an accessible design run.", RunArguments),
    "preview_roof_pitch": (
        "Use the existing roof geometry solver to preview a slope on an accessible frozen run. "
        "The result does not assess structural capacity or drainage.",
        RoofPreviewArguments,
    ),
}


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and (origin == "*" or origin not in settings.cors_origins_list):
        raise HTTPException(403, "Origin is not allowed")


def _error(request_id: int | str | None, code: int, message: str, status: int = 200) -> JSONResponse:
    return JSONResponse(
        {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}},
        status_code=status,
    )


def _result(request_id: int | str, result: dict[str, Any]) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": request_id, "result": result})


def _tool_result(result: dict[str, Any], *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
        "structuredContent": result,
        "isError": is_error,
    }


def _run_summary(run: DesignRun) -> dict[str, Any]:
    summary = run.result_summary or {}
    return {
        "run_id": str(run.id), "spec_id": str(run.spec_id), "status": run.status,
        "price_book_id": str(run.price_book_id) if run.price_book_id else None,
        "boq_priced_total_thb": summary.get("boq_grand_total_thb"),
        "area": summary.get("brief_area_basis"),
        "parking_clearance": summary.get("brief_parking_clearance"),
    }


def _preview_roof(run: DesignRun, args: RoofPreviewArguments) -> dict[str, Any]:
    snapshot = run.input_snapshot or {}
    geometry = snapshot.get("architecture_geometry", {}).get("ancillary_geometry", {})
    planes = geometry.get("roof_planes", [])
    if len(planes) != 1:
        raise RoofGeometryInputError("Preview requires one frozen roof plane")
    basis = (planes[0].get("properties") or {}).get("solved_geometry") or {}
    inputs = basis.get("inputs") or {}
    required = ("footprint_mm", "eave_elevation_mm", "overhang_mm", "slope_direction_deg")
    if any(field not in inputs for field in required) or not basis.get("geometry_sha256"):
        raise RoofGeometryInputError("Preview requires the frozen roof geometry inputs")
    solved = solve_rectangular_roof(
        roof_type=planes[0]["roof_type_code"], slope_deg=args.pitch_deg,
        **{field: inputs[field] for field in required},
    )
    return {
        "source_run_id": str(run.id), "source_geometry_sha256": basis["geometry_sha256"],
        "status": "PRELIMINARY_GEOMETRY_ONLY", "pitch_deg": args.pitch_deg,
        "plan_area_m2": solved["plan_area_m2"], "surface_area_m2": solved["surface_area_m2"],
        "eave_elevation_mm": solved["eave_elevation_mm"], "ridge_elevation_mm": solved["ridge_elevation_mm"],
    }


@router.get("/mcp")
async def read_only_mcp_stream(request: Request, _: User = Depends(get_current_user)) -> Response:
    _check_origin(request)
    return Response(status_code=405, headers={"Allow": "POST"})


@router.post("/mcp")
async def read_only_mcp(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    _check_origin(request)
    version_header = request.headers.get("mcp-protocol-version")
    if version_header is not None and version_header not in _PROTOCOLS:
        return _error(None, -32600, "Unsupported MCP protocol version", 400)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > _MAX_REQUEST_BYTES:
            return _error(None, -32600, "MCP request is too large", 413)
        raw.extend(chunk)
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return _error(None, -32700, "Invalid JSON", 400)
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Invalid JSON-RPC request", 400)
    method = payload.get("method")
    params = payload.get("params", {})
    if not isinstance(method, str) or not isinstance(params, dict):
        return _error(None, -32600, "Invalid JSON-RPC request", 400)
    if "id" not in payload and method in {"notifications/initialized", "notifications/cancelled"}:
        return Response(status_code=202)
    request_id = payload.get("id")
    if type(request_id) is not str and type(request_id) is not int:
        return _error(None, -32600, "Requests require a string or integer id", 400)

    if method == "initialize":
        preferred = params.get("protocolVersion")
        return _result(request_id, {
            "protocolVersion": preferred if preferred in _PROTOCOLS else _PROTOCOLS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "SCAFFOLD Read-only", "version": "1"},
        })
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": [
            {"name": name, "description": description, "inputSchema": model.model_json_schema(),
             "annotations": {"readOnlyHint": True}}
            for name, (description, model) in _TOOLS.items()
        ]})
    if method != "tools/call":
        return _error(request_id, -32601, "Method not found")

    name = params.get("name")
    if not isinstance(name, str) or name not in _TOOLS:
        return _error(request_id, -32602, "Tool is not available")
    try:
        args = _TOOLS[name][1].model_validate(params.get("arguments"))
    except ValidationError:
        return _error(request_id, -32602, "Invalid tool arguments")
    try:
        run = await _read_run(design_run_id=args.run_id, db=db, current_user=user)
    except HTTPException:
        # Do not disclose the existence of another account's run.
        return _result(request_id, _tool_result({"message": "Design run not found"}, is_error=True))
    if isinstance(args, RoofPreviewArguments):
        try:
            result = _preview_roof(run, args)
        except RoofGeometryInputError as error:
            return _result(request_id, _tool_result({"message": str(error)}, is_error=True))
    else:
        result = _run_summary(run)
    return _result(request_id, _tool_result(result))
