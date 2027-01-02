"""
Export Service — Document Generation Pipeline
===============================================
Orchestrates document generation for all document types, persists export
records to the `bim.exports` table, and provides download capabilities.

Phase 7B-lite changes:
  - Removed ExportStorage (in-memory dict) in favour of BYTEA column on
    bim.exports.content.
  - generate_all() loads data once and renders off the API event loop.
  - generate_one() saves content directly to the Export.content BYTEA column.

Usage:
    service = ExportService()
    results = await service.generate_all(db, design_run_id)
    export = await service.generate_one(db, design_run_id, "BOQ-ARCH")
    exports = await service.list_exports(db, design_run_id)
    content = await service.download(db, export_id)
"""

from __future__ import annotations

import asyncio
import ctypes
import gc
import hashlib
import json
import logging
import math
import sys
import uuid
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from copy import deepcopy
from dataclasses import replace
from functools import partial
from typing import Any

from sqlalchemy import and_, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from app.core import database
from app.models.bim_core import Project
from app.models.drawing_export import Export, ExportBatch
from app.models.layout_draft import LayoutDraft
from app.models.run_results import BOQItem, CalcResult, DesignRun
from app.services.calculators.engineering_adjudication_register import COMPARED_DOCUMENTS
from app.services.spec_version import verified_spec_version
from app.services.worker_lease import WORKER_LEASE, renewed
from app.services.generators import (
    GeneratorInput,
    generate_arch_boq,
    generate_elec_boq,
    generate_san_boq,
    generate_concrete_boq,
    generate_door_window_boq,
    OwnerSummaryGenerator,
    ScheduleGenerator,
    DoorWindowScheduleGenerator,
    StructuralCalcGenerator,
    PumpCalcGenerator,
    SLDGenerator,
    FloorPlanPDFGenerator,
    DXFGenerator,
    PipeLayoutGenerator,
    SectionGenerator,
    RoofPlanGenerator,
    FoundationPlanGenerator,
    SitePlanGenerator,
    ValidationReportGenerator,
    ElevationGenerator,
    LightingRCPGenerator,
    ReceptaclePlanGenerator,
    LoadCombinationGenerator,
    CoverIndexGenerator,
    Arch3DSheetsGenerator,
    OpeningDetailSheetGenerator,
    StandardLintelDetailGenerator,
)
from app.services.generators.drawing_conventions import safe_float
from app.services.generators.bim_model_generator import BIMModelGenerator
from app.services.generators.assumption_register_generator import AssumptionRegisterGenerator
from app.services.generators.base import source_feature_flag
from app.services.generators.cover_sheet_content import issued_sheets
from app.services.generators.artifact_render import artifact_render_scope, design_run_source_time
from app.services.design_runs import get_calc_results_for_run
from app.services.document_quality_contracts import (
    contract_payload_for_document,
    document_quality_contract_payloads,
)
from app.services.house_source_ledger import (
    aggregate_geometry_source_status,
    bind_export_to_house_manifest,
    build_house_manifest,
    build_house_source_ledger,
    export_file_hash,
    summarize_house_source_ledger,
)
from app.services.architecture_snapshot import (
    load_architecture_geometry_snapshot,
)
from app.services import export_store
from app.services.calculators.site_setting_out import align_site_access
from app.services.calculators.wire_sizer import select_protective_conductor_size

logger = logging.getLogger("scaffold.services.exports")

MIN_EXPORT_CONTENT_BYTES = 100


def _resolve_dxf_conductor_profile(
    circuit: Any | None,
    result_json: dict[str, Any],
) -> tuple[int | None, float | None]:
    """Carry persisted conductor evidence into DXF, including legacy rows."""

    if circuit is None:
        return None, None

    poles = int(getattr(circuit, "poles", None) or result_json.get("poles") or 1)
    raw_count = result_json.get("conductor_count")
    conductor_count = int(raw_count) if raw_count is not None else (5 if poles == 3 else 3)

    raw_ground = getattr(circuit, "ground_size_mm2", None)
    if raw_ground is None:
        raw_ground = result_json.get("ground_wire_mm2")
    if raw_ground is not None:
        return conductor_count, float(raw_ground)

    raw_wire = getattr(circuit, "wire_size_mm2", None)
    if raw_wire is None:
        raw_wire = result_json.get("wire_mm2")
    ground_wire_mm2 = (
        select_protective_conductor_size(float(raw_wire))
        if raw_wire is not None
        else None
    )
    return conductor_count, ground_wire_mm2


async def _load_geometry_rows(
    db: AsyncSession,
    model: Any,
    design_run: DesignRun,
    *order_by: Any,
) -> list[Any]:
    """Load only geometry materialized for this exact design run."""
    run_stmt = select(model).where(
        and_(
            model.project_id == design_run.project_id,
            model.design_run_id == design_run.id,
        )
    )
    if order_by:
        run_stmt = run_stmt.order_by(*order_by)
    run_result = await db.execute(run_stmt)
    return list(run_result.scalars().all())


async def _load_child_geometry_rows(
    db: AsyncSession,
    model: Any,
    parent_column: Any,
    parent_rows: Sequence[Any],
    *order_by: Any,
) -> list[Any]:
    """Load abbreviated-lineage child rows through their selected parents.

    Roof-plane boundary vertices and route vertices intentionally do not carry
    project/spec/run columns.  Applying ``_load_geometry_rows`` to them raises
    before later structural sources can load, so their lineage must come from
    the already selected parent rows.
    """
    parent_ids = [row.id for row in parent_rows if getattr(row, "id", None)]
    if not parent_ids:
        return []
    stmt = select(model).where(parent_column.in_(parent_ids))
    if order_by:
        stmt = stmt.order_by(*order_by)
    result = await db.execute(stmt)
    return list(result.scalars().all())


def _lost_source_rows(
    calc_count: Any, priced_count: Any, mep_counts: Any,
    calc_results: Sequence[Any], boq_items: Sequence[Any], geom_data: dict[str, Any],
) -> list[str]:
    """Report shortfalls against the rows saved when the run finished."""
    recorded = mep_counts if isinstance(mep_counts, dict) else {}
    pairs = [
        ("calculation results", calc_count, len(calc_results)),
        # Only priced rows were persisted. The full BOQ count includes items awaiting rates.
        ("priced BOQ rows", priced_count, len(boq_items)),
    ]
    pairs += [(label, recorded.get(key), len(geom_data.get(table) or [])) for label, key, table in (
        ("electrical circuits", "electrical_circuits", "electrical_circuits"),
        ("electrical devices", "electrical_devices", "electrical_device_placements"),
        ("sanitary fixtures", "sanitary_fixtures", "plumbing_fixture_placements"),
        ("sanitary segments", "sanitary_segments", "plumbing_segments"),
    )]
    # An older run without a count proves nothing, so it is never refused here.
    return [f"{label} {found}/{count}" for label, count, found in pairs
            if type(count) is int and found < count]


def _export_content_bytes(
    content: bytes | bytearray | memoryview | None,
) -> bytes | None:
    if content is None:
        return None
    return bytes(content)


def _export_content_length_integrity_error(
    *,
    content_length: int | None,
    doc_code: str,
    export_id: uuid.UUID | None = None,
    file_size_bytes: int | None = None,
    generator_metadata: dict[str, Any] | None = None,
) -> str | None:
    export_label = f"export {export_id}" if export_id else f"document {doc_code}"
    if content_length is None:
        return f"{export_label} content not available"
    if content_length <= MIN_EXPORT_CONTENT_BYTES:
        return (
            f"{export_label} content is too small "
            f"({content_length} bytes <= {MIN_EXPORT_CONTENT_BYTES})"
        )
    if file_size_bytes is not None and file_size_bytes != content_length:
        return (
            f"{export_label} file_size_bytes mismatch "
            f"(metadata={file_size_bytes}, actual={content_length})"
        )
    required_model_hash = {
        "SLD": "topology_model_hash",
        "PIPE-LAYOUT": "route_model_hash",
        "LOAD-SCHEDULE": "panel_schedule_model_hash",
    }.get(doc_code)
    if generator_metadata is not None and required_model_hash:
        if not str(generator_metadata.get(required_model_hash) or "").strip():
            return f"{export_label} is missing {required_model_hash} lineage"
    return None


def _export_content_integrity_error(
    *,
    content: bytes | bytearray | memoryview | None,
    doc_code: str,
    export_id: uuid.UUID | None = None,
    file_size_bytes: int | None = None,
    generator_metadata: dict[str, Any] | None = None,
) -> str | None:
    content_bytes = _export_content_bytes(content)
    return _export_content_length_integrity_error(
        content_length=len(content_bytes) if content_bytes is not None else None,
        doc_code=doc_code,
        export_id=export_id,
        file_size_bytes=file_size_bytes,
        generator_metadata=generator_metadata,
    )


# ── Document registry: all available generators ────────────────────────────


class _BOQFnAdapter:
    """Adapter wrapping a free async BOQ generator function into a BaseGenerator-compatible interface.

    The BOQ generator functions (generate_arch_boq, etc.) are plain async functions
    that take GeneratorInput and return GeneratorResult — they are NOT instances
    of BaseGenerator. This adapter provides the .generate() method and metadata
    so the ExportService pipeline can call gen.generate(input) uniformly.
    """

    def __init__(
        self, fn: Any, doc_code: str, doc_name: str, fmt: str = "xlsx"
    ) -> None:
        self._fn = fn
        self._doc_code = doc_code
        self._doc_name = doc_name
        self._fmt = fmt

    def document_code(self) -> str:
        return self._doc_code

    def document_name(self) -> str:
        return self._doc_name

    def file_format(self) -> str:
        return self._fmt

    async def generate(self, input_data: GeneratorInput) -> Any:
        return await self._fn(input_data)


DOCUMENT_GENERATORS: dict[str, Any] = {
    # BOQ documents
    "BOQ-ARCH": lambda: _BOQFnAdapter(
        generate_arch_boq, "BOQ-ARCH", "BOQ สถาปัตยกรรม (Architecture)"
    ),
    "BOQ-ELEC": lambda: _BOQFnAdapter(
        generate_elec_boq, "BOQ-ELEC", "BOQ ไฟฟ้า (Electrical)"
    ),
    "BOQ-SAN": lambda: _BOQFnAdapter(
        generate_san_boq, "BOQ-SAN", "BOQ สุขาภิบาล (Sanitary)"
    ),
    "BOQ-CONC": lambda: _BOQFnAdapter(
        generate_concrete_boq, "BOQ-CONC", "BOQ คอนกรีต/โครงสร้าง (Concrete/Structure)"
    ),
    "BOQ-DW": lambda: _BOQFnAdapter(
        generate_door_window_boq, "BOQ-DW", "BOQ ประตู-หน้าต่าง (Door/Window)"
    ),
    # Schedule documents
    "LOAD-SCHEDULE": lambda: ScheduleGenerator("LOAD-SCHEDULE"),
    "FIXTURE-SCHEDULE": lambda: ScheduleGenerator("FIXTURE-SCHEDULE"),
    "REBAR-SCHEDULE": lambda: ScheduleGenerator("REBAR-SCHEDULE"),
    "A3": lambda: DoorWindowScheduleGenerator("A3"),
    "A4": lambda: DoorWindowScheduleGenerator("A4"),
    # Summary document
    "OWNER-SUMMARY": lambda: OwnerSummaryGenerator(),
    # Engineering calculations
    "STR-CALC": lambda: StructuralCalcGenerator(),
    "PUMP-CALC": lambda: PumpCalcGenerator(),
    "SLD": lambda: SLDGenerator(),
    # CAD / Advanced
    "FLR-PLAN-PDF": lambda: FloorPlanPDFGenerator(),
    "FLR-PLAN-DXF": lambda: DXFGenerator(),
    "PIPE-LAYOUT": lambda: PipeLayoutGenerator(),
    # Construction document generators (Phase 7C)
    "A6": lambda: SectionGenerator(),
    "A7": lambda: RoofPlanGenerator(),
    "C4": lambda: FoundationPlanGenerator(),
    "X3": lambda: SitePlanGenerator(),
    "A2": lambda: ElevationGenerator(),
    "C3": lambda: LoadCombinationGenerator(),
    # Electrical document generators (Phase 23.6)
    "E3": lambda: LightingRCPGenerator(),
    "E4": lambda: ReceptaclePlanGenerator(),
    # Validation report
    "X2": lambda: ValidationReportGenerator(),
    # Thai BIM Sweet-Spot Presentation & Detail Sheets (Phase 4)
    "BIM-MODEL": lambda: BIMModelGenerator(),
    "A-00": lambda: CoverIndexGenerator(),
    "A-11": lambda: OpeningDetailSheetGenerator(),
    "A-12": lambda: Arch3DSheetsGenerator(),
    "A-24": lambda: StandardLintelDetailGenerator(),
    "ASSUMPTION-REGISTER": lambda: AssumptionRegisterGenerator(),
}


class ExportNotFoundError(Exception):
    """Raised when the requested export is not found."""

    pass


def _named_feature_rows(raw: Any) -> list[tuple[str, dict[str, Any]]]:
    """Return structured site feature rows without inventing coordinates."""
    if isinstance(raw, list):
        return [
            (str(index + 1), dict(item))
            for index, item in enumerate(raw)
            if isinstance(item, dict)
        ]
    if not isinstance(raw, dict):
        return []
    if any(key in raw for key in ("x_m", "x_mm", "points", "vertices")):
        return [(str(raw.get("id") or raw.get("name") or "1"), dict(raw))]
    return [
        (str(name), dict(item)) for name, item in raw.items() if isinstance(item, dict)
    ]


def _site_point_mm(raw: Any) -> tuple[float, float] | None:
    if isinstance(raw, dict):
        x_mm = _extract_optional_float(raw.get("x_mm"))
        y_mm = _extract_optional_float(raw.get("y_mm"))
        if x_mm is not None and y_mm is not None:
            return (x_mm, y_mm)
        x_m = _extract_optional_float(raw.get("x_m"))
        y_m = _extract_optional_float(raw.get("y_m"))
        if x_m is not None and y_m is not None:
            return (x_m * 1000.0, y_m * 1000.0)
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        x_value = _extract_optional_float(raw[0])
        y_value = _extract_optional_float(raw[1])
        if x_value is not None and y_value is not None:
            return (x_value * 1000.0, y_value * 1000.0)
    return None


def _normalise_site_features(
    sources: Sequence[tuple[str, Any]],
    *,
    keys: tuple[str, ...],
    category: str,
) -> list[dict[str, Any]]:
    """Normalize persisted/spec site features into millimetre drawing inputs."""
    features: list[dict[str, Any]] = []
    seen: set[str] = set()
    for source_path, container in sources:
        if not isinstance(container, dict):
            continue
        for key in keys:
            for name, row in _named_feature_rows(container.get(key)):
                feature_id = str(row.get("id") or row.get("feature_id") or name)
                identity = f"{category}:{feature_id}:{source_path}"
                if identity in seen:
                    continue
                seen.add(identity)
                feature: dict[str, Any] = {
                    "feature_id": feature_id,
                    "feature_type": str(
                        row.get("type") or row.get("feature_type") or name
                    ),
                    "label": str(row.get("label") or row.get("name") or name),
                    "source_status": str(row.get("source_status") or "brief_derived"),
                    "source_ref": {
                        "source_path": f"{source_path}.{key}",
                        "source_id": feature_id,
                    },
                }
                if category == "access" and row.get("requested_side_from_road"):
                    feature["requested_side_from_road"] = str(row["requested_side_from_road"])
                point = _site_point_mm(row)
                if point is not None:
                    feature["x_mm"], feature["y_mm"] = point
                raw_points = row.get("points", row.get("vertices", []))
                points = (
                    [
                        point_value
                        for item in raw_points
                        if (point_value := _site_point_mm(item)) is not None
                    ]
                    if isinstance(raw_points, list)
                    else []
                )
                if points:
                    feature["points"] = points
                if category == "drainage" and len(points) < 2:
                    continue
                if category != "drainage" and point is None:
                    continue
                features.append(feature)
    return features


def _normalise_road_frontages(
    sources: Sequence[tuple[str, Any]],
    *,
    fallback_edges: Sequence[tuple[int, int]],
    vertex_count: int,
) -> list[dict[str, Any]]:
    roads: list[dict[str, Any]] = []
    seen_edges: set[tuple[int, int]] = set()
    for source_path, raw in sources:
        for name, row in _named_feature_rows(raw):
            start = int(row.get("start_vertex_index", -1))
            end = int(row.get("end_vertex_index", -1))
            if start < 0 or end < 0 or start >= vertex_count or end >= vertex_count:
                continue
            edge = (start, end)
            if edge in seen_edges:
                continue
            seen_edges.add(edge)
            roads.append(
                {
                    "road_id": str(row.get("id") or name),
                    "start_vertex_index": start,
                    "end_vertex_index": end,
                    "road_name": str(
                        row.get("road_name") or row.get("name") or "ROAD FRONTAGE"
                    ),
                    "road_width_m": _extract_optional_float(row.get("road_width_m")),
                    "source_status": str(row.get("source_status") or "brief_derived"),
                    "source_ref": {
                        "source_path": source_path,
                        "source_id": str(row.get("id") or name),
                        **({"input_path": row["source_path"]} if row.get("source_path") else {}),
                    },
                }
            )
    for start, end in fallback_edges:
        if (start, end) in seen_edges:
            continue
        roads.append(
            {
                "road_id": f"edge-{start}-{end}",
                "start_vertex_index": int(start),
                "end_vertex_index": int(end),
                "road_name": "ROAD FRONTAGE",
                "road_width_m": None,
                "source_status": "needs_data",
                "source_ref": {"source_path": "site_boundary.road_frontage_edges"},
            }
        )
    return roads


def _map_dxf_composition(
    design_run: DesignRun,
    project: Any,
    rooms: Sequence[Any],
    geom_data: dict[str, Any] | None,
    spec_json: dict[str, Any] | None = None,
) -> Any:
    from app.services.generators.base import (
        DXFCompositionInput,
        DXFFloorInput,
        DXFDeviceInput,
        DXFFixtureInput,
        DXFRouteInput,
        DXFSiteBoundaryInput,
        DXFRoofInput,
        DXFFootingInput,
        DXFSectionLineInput,
        DXFColumnInput,
    )
    import uuid

    geom_data = geom_data or {}

    # 1. Map floors
    floor_map: dict[uuid.UUID, dict[str, Any]] = {}
    for r in rooms:
        if str(r.get("source_spec_id")) != str(design_run.spec_id):
            raise ValueError(
                f"Room {r.get('id')} is outside DesignRun {design_run.id} spec lineage"
            )
        if str(r.get("floor_source_spec_id")) != str(design_run.spec_id):
            raise ValueError(
                f"Floor for room {r.get('id')} is outside DesignRun {design_run.id} spec lineage"
            )
        floor_number: int = int(r.get("floor_number", 1))
        f_id_raw = r.get("floor_id")
        if not f_id_raw:
            raise ValueError(f"Room {r.get('id')} has no floor_id for DXF composition")
        f_id = f_id_raw if isinstance(f_id_raw, uuid.UUID) else uuid.UUID(str(f_id_raw))
        floor_map.setdefault(
            f_id,
            {
                "floor_id": f_id,
                "floor_number": floor_number,
                "level_z_mm": float(
                    r.get("_floor_level_z_m")
                    if r.get("_floor_level_z_m") is not None
                    else (floor_number - 1) * 3.0
                )
                * 1000.0,
                "slab_thickness_mm": (
                    float(r.get("_floor_slab_thickness_m")) * 1000.0
                    if r.get("_floor_slab_thickness_m") is not None
                    else None
                ),
                "rooms": [],
                "wall_segments": [],
                "openings": [],
            },
        )
        floor_map[f_id]["rooms"].append(deepcopy(r))

    # Group room boundary vertices
    room_verts_map: dict[Any, list[dict[str, Any]]] = {}
    for v in geom_data.get("room_boundary_vertices", []):
        room_verts_map.setdefault(v.room_id, []).append(
            {
                "x_mm": float(v.x_m) * 1000.0,
                "y_mm": float(v.y_m) * 1000.0,
                "order": v.vertex_order,
                "status": getattr(v, "status", None),
            }
        )

    # Set room boundary vertices
    for floor_entry in floor_map.values():
        for r in floor_entry["rooms"]:
            r_id = r.get("id")
            if r_id in room_verts_map:
                verts = sorted(room_verts_map[r_id], key=lambda x: x["order"])
                boundary_vertices = [(v["x_mm"], v["y_mm"]) for v in verts]
                r["boundary_vertices"] = boundary_vertices
                xs = [point[0] for point in boundary_vertices]
                ys = [point[1] for point in boundary_vertices]
                r["x"] = min(xs) / 1000.0
                r["y"] = min(ys) / 1000.0
                r["width_m"] = (max(xs) - min(xs)) / 1000.0
                r["length_m"] = (max(ys) - min(ys)) / 1000.0
                signed_area_mm2 = (
                    sum(
                        (x1 * y2) - (x2 * y1)
                        for (x1, y1), (x2, y2) in zip(
                            boundary_vertices,
                            boundary_vertices[1:] + boundary_vertices[:1],
                            strict=True,
                        )
                    )
                    / 2.0
                )
                r["area_m2"] = abs(signed_area_mm2) / 1_000_000.0
                r["source_ref"] = {
                    "source_table": "bim.room_boundary_vertices",
                    "source_id": str(r_id),
                    "source_field": "boundary/geometry",
                    "source_status": aggregate_geometry_source_status(verts),
                }
            else:
                r["boundary_vertices"] = []

    # Map wall segments
    from app.services.calculators.wall_datum_source import read_wall_head_assemblies

    architecture = (spec_json or {}).get("architecture_geometry")
    head_assemblies = {
        head["wall_id"]: head for head in read_wall_head_assemblies(architecture)
    } if isinstance(architecture, dict) else {}
    for wall in geom_data.get("wall_segments", []):
        if wall.floor_id in floor_map:
            floor_map[wall.floor_id]["wall_segments"].append(
                {
                    "id": wall.id,
                    "room_id": getattr(wall, "room_id", None),
                    "floor_id": wall.floor_id,
                    "segment_order": int(getattr(wall, "segment_order", 0)),
                    "start_x_mm": float(wall.start_x_m) * 1000.0,
                    "start_y_mm": float(wall.start_y_m) * 1000.0,
                    "end_x_mm": float(wall.end_x_m) * 1000.0,
                    "end_y_mm": float(wall.end_y_m) * 1000.0,
                    "thickness_mm": float(wall.thickness_m) * 1000.0
                    if wall.thickness_m
                    else 200.0,
                    "height_mm": float(wall.height_m) * 1000.0,
                    "wall_type_code": getattr(wall, "wall_type_code", None),
                    "is_exterior": bool(wall.is_exterior),
                    "is_structural": bool(getattr(wall, "is_structural", False)),
                    "adjacent_wall_segment_id": getattr(
                        wall, "adjacent_wall_segment_id", None
                    ),
                    "source_spec_id": getattr(wall, "source_spec_id", None),
                    "design_run_id": getattr(wall, "design_run_id", None),
                    "status": getattr(wall, "status", "needs_data"),
                    "source": getattr(wall, "source", "unknown"),
                    **(
                        {"wall_head_assembly": head_assemblies[str(wall.id)]}
                        if str(wall.id) in head_assemblies else {}
                    ),
                }
            )

    # Map openings
    for op in geom_data.get("openings", []):
        if op.floor_id in floor_map:
            floor_map[op.floor_id]["openings"].append(
                {
                    "id": op.id,
                    "room_id": getattr(op, "room_id", None),
                    "floor_id": op.floor_id,
                    "opening_type": op.opening_type,
                    "opening_subtype": getattr(op, "opening_subtype", None),
                    "width_mm": float(op.width_m) * 1000.0,
                    "height_mm": float(op.height_m) * 1000.0,
                    "sill_height_mm": float(getattr(op, "sill_height_m", 0.0)) * 1000.0,
                    "host_wall_segment_id": op.wall_segment_id,
                    "position_along_wall_mm": float(op.position_along_wall_m) * 1000.0,
                    "swing_direction": getattr(op, "swing_direction", None),
                    "swing_side": getattr(op, "swing_side", None),
                    "connects_to_room_id": getattr(op, "connects_to_room_id", None),
                    "source_spec_id": getattr(op, "source_spec_id", None),
                    "design_run_id": getattr(op, "design_run_id", None),
                    "status": getattr(op, "status", "needs_data"),
                    "source": getattr(op, "source", "unknown"),
                    "properties": dict(getattr(op, "properties", None) or {}),
                }
            )

    from app.services.opening_register import classify_openings
    for floor in floor_map.values():
        floor["openings"] = classify_openings(floor["openings"], floor["rooms"])

    frozen_profiles: dict[str, dict[str, object]] = {}
    run_snapshot = getattr(design_run, "input_snapshot", None)
    architecture = run_snapshot.get("architecture_geometry") if isinstance(run_snapshot, dict) else None
    if isinstance(architecture, dict) and isinstance(architecture.get("floors"), list):
        from app.services.calculators.floor_plate_source import validate_floor_plate_sources

        profiles = validate_floor_plate_sources(architecture)
        if profiles is not None:
            for key, expected in (("project_id", design_run.project_id), ("spec_id", design_run.spec_id),
                                  ("design_run_id", design_run.id)):
                if architecture.get(key) != str(expected):
                    raise ValueError(f"FLOOR_PLATE_SOURCE: export {key} differs from selected run")
            frozen_profiles = {str(profile["floor_id"]): profile for profile in profiles}
            if set(frozen_profiles) != {str(identity) for identity in floor_map}:
                raise ValueError("FLOOR_PLATE_SOURCE: export floor inventory differs from frozen source")

    floors_input = []
    for f_data in sorted(floor_map.values(), key=lambda x: int(x["floor_number"])):
        profile = frozen_profiles.get(str(f_data["floor_id"]))
        footprint = []
        if profile is not None:
            regions = profile["regions"]
            assert isinstance(regions, list)
            if len(regions) == 1 and not regions[0]["holes_m"]:
                footprint = [(float(x)*1000.0, float(y)*1000.0) for x,y in regions[0]["exterior_m"]]
        floors_input.append(
            DXFFloorInput(
                floor_id=uuid.UUID(str(f_data["floor_id"])),
                floor_number=int(f_data["floor_number"]),
                level_z_mm=float(f_data["level_z_mm"]),
                footprint=footprint,
                rooms=list(f_data["rooms"]),
                wall_segments=list(f_data["wall_segments"]),
                openings=list(f_data["openings"]),
                slab_thickness_mm=f_data.get("slab_thickness_mm"),
                floor_plate_source=deepcopy(profile),
            )
        )

    floor_num_map: dict[uuid.UUID, int] = {
        f_id: int(f_data["floor_number"]) for f_id, f_data in floor_map.items()
    }

    # 2. Devices. Circuit rows carry the semantic ID and calculator evidence;
    # placement rows only carry physical coordinates.
    electrical_circuit_by_id = {
        str(circuit.id): circuit for circuit in geom_data.get("electrical_circuits", [])
    }
    devices = []
    for dev in geom_data.get("electrical_device_placements", []):
        f_num: int = int(floor_num_map.get(dev.floor_id, 1))
        circuit = electrical_circuit_by_id.get(str(dev.circuit_id))
        result_json = dict(getattr(circuit, "result_json", None) or {})
        lineage = dict(result_json.get("lineage") or {})
        dev_properties = dict(getattr(dev, "properties", None) or {})
        conductor_count, ground_wire_mm2 = _resolve_dxf_conductor_profile(
            circuit,
            result_json,
        )
        devices.append(
            DXFDeviceInput(
                id=dev.id,
                device_type=dev.device_type,
                mounting=dev.mounting,
                x_mm=float(dev.x_m) * 1000.0,
                y_mm=float(dev.y_m) * 1000.0,
                z_mm=float(dev.z_m) * 1000.0 if dev.z_m is not None else None,
                label=dev.label,
                floor_number=f_num,
                source_status=str(getattr(dev, "status", None) or "needs_data"),
                circuit_id=(
                    str(circuit.circuit_label)
                    if circuit is not None
                    else str(dev_properties.get("circuit_id") or "") or None
                ),
                phase=str(getattr(circuit, "phase", "") or "") or None,
                breaker_a=(
                    float(circuit.breaker_amps)
                    if circuit is not None and circuit.breaker_amps is not None
                    else None
                ),
                wire_size_mm2=(
                    float(circuit.wire_size_mm2)
                    if circuit is not None and circuit.wire_size_mm2 is not None
                    else None
                ),
                conductor_count=conductor_count,
                ground_wire_mm2=ground_wire_mm2,
                load_va=(
                    float(circuit.connected_load_va)
                    if circuit is not None and circuit.connected_load_va is not None
                    else None
                ),
                room_id=str(dev.room_id) if dev.room_id is not None else None,
                # The live wall row may belong to a newer layout. The frozen property keeps the host.
                host_wall_segment_id=(
                    str(dev.host_wall_segment_id)
                    if dev.host_wall_segment_id is not None
                    else dev_properties.get("host_wall_segment_id")
                    if getattr(dev, "position_along_wall_m", None) is not None
                    else None
                ),
                mounting_height_mm=(
                    float(dev.mounting_height_m) * 1000.0
                    if dev.mounting_height_m is not None
                    else None
                ),
                catalog_ref=(
                    str(dev.catalog_ref) if dev.catalog_ref is not None else None
                ),
                properties=dev_properties,
                source_ref={
                    "source_table": "bim.electrical_device_placements",
                    "source_id": str(dev.id),
                    "source_field": (
                        "circuit_id/device_type/mounting/x_m/y_m/room_id/"
                        "host_wall_segment_id/mounting_height_m/catalog_ref/properties"
                    ),
                    "source_model_hash": lineage.get("source_model_hash"),
                },
            )
        )

    # 3. Plumbing fixtures and routes
    fixtures = []
    for fixture in geom_data.get("plumbing_fixture_placements", []):
        fixture_floor = int(floor_num_map.get(fixture.floor_id, 1))
        properties = dict(getattr(fixture, "properties", None) or {})
        fixtures.append(
            DXFFixtureInput(
                id=fixture.id,
                fixture_id=str(properties.get("fixture_id") or fixture.id),
                fixture_type=str(fixture.fixture_type),
                x_mm=float(fixture.x_m) * 1000.0,
                y_mm=float(fixture.y_m) * 1000.0,
                rotation_deg=float(fixture.rotation_deg or 0.0),
                floor_number=fixture_floor,
                room_id=str(fixture.room_id),
                plumbing_fixture_id=(
                    str(fixture.plumbing_fixture_id)
                    if fixture.plumbing_fixture_id is not None
                    else None
                ),
                catalog_ref=getattr(fixture, "catalog_ref", None),
                supply_type=getattr(fixture, "supply_type", None),
                presentation=dict(properties.get("presentation") or {}),
                installation_evidence=properties.get("installation_evidence"),
                drain_size_mm=(
                    float(fixture.drain_size_mm)
                    if fixture.drain_size_mm is not None
                    else None
                ),
                source_status=str(
                    getattr(fixture, "status", None)
                    or getattr(fixture, "source", None)
                    or "needs_data"
                ),
                source_ref={
                    "source_table": "bim.plumbing_fixture_placements",
                    "source_id": str(fixture.id),
                    "source_field": (
                        "fixture_type/x_m/y_m/rotation_deg/catalog_ref/"
                        "supply_type/drain_size_mm"
                    ),
                    "source_model_hash": (
                        properties.get("lineage", {}).get("source_model_hash")
                        if isinstance(properties.get("lineage"), dict)
                        else None
                    ),
                },
            )
        )

    routes = []
    linked_segment_ids: set[str] = set()
    route_vertices_by_id: dict[str, list[Any]] = {}
    for vertex in geom_data.get("route_vertices", []):
        route_vertices_by_id.setdefault(str(vertex.pipe_route_id), []).append(vertex)
    for pipe in geom_data.get("pipe_routes", []):
        f_num_pipe: int = int(floor_num_map.get(pipe.floor_id, 1))
        properties = dict(getattr(pipe, "properties", {}) or {})
        flow_basis = dict(getattr(pipe, "flow_basis", {}) or {})
        linked_segment_id = getattr(pipe, "plumbing_segment_id", None)
        if linked_segment_id is not None:
            linked_segment_ids.add(str(linked_segment_id))
        route_vertices = sorted(
            route_vertices_by_id.get(str(pipe.id), []),
            key=lambda vertex: int(vertex.vertex_order),
        )
        vertices = [
            {
                "role": str(getattr(vertex, "role", "") or "turn"),
                "x_mm": float(vertex.x_m) * 1000.0,
                "y_mm": float(vertex.y_m) * 1000.0,
                **({"z_mm": float(vertex.z_m) * 1000.0} if vertex.z_m is not None else {}),
            }
            for vertex in route_vertices
        ]
        if len(vertices) < 2:
            vertices = [
                {
                    "role": "start",
                    "x_mm": float(pipe.start_x_m) * 1000.0,
                    "y_mm": float(pipe.start_y_m) * 1000.0,
                    "z_mm": float(pipe.start_z_m) * 1000.0,
                },
                {
                    "role": "end",
                    "x_mm": float(pipe.end_x_m) * 1000.0,
                    "y_mm": float(pipe.end_y_m) * 1000.0,
                    "z_mm": float(pipe.end_z_m) * 1000.0,
                },
            ]
        routes.append(
            DXFRouteInput(
                route_id=pipe.id,
                source_route_id=str(properties.get("segment_id") or pipe.id),
                route_type=pipe.route_type,
                diameter_mm=float(pipe.diameter_mm),
                slope_percent=float(pipe.slope_percent)
                if pipe.slope_percent is not None
                else None,
                material=getattr(pipe, "material", None),
                vertices=vertices,
                floor_number=f_num_pipe,
                label=str(
                    properties.get("label")
                    or properties.get("segment_id")
                    or pipe.route_type
                ),
                fixture_id=(
                    str(properties["fixture_id"])
                    if properties.get("fixture_id") is not None
                    else None
                ),
                direction_label=str(
                    properties.get("direction_label")
                    or properties.get("direction")
                    or flow_basis.get("direction")
                    or ""
                )
                or None,
                start_floor_number=(
                    int(properties["start_floor_number"])
                    if properties.get("start_floor_number") is not None
                    else None
                ),
                end_floor_number=(
                    int(properties["end_floor_number"])
                    if properties.get("end_floor_number") is not None
                    else None
                ),
                source_status=str(
                    getattr(pipe, "status", None)
                    or getattr(pipe, "source", None)
                    or "needs_data"
                ),
                source_ref={
                    "source_table": "bim.pipe_routes",
                    "source_id": str(pipe.id),
                    "source_field": "route_type/geometry/diameter/slope",
                    "source_model_hash": (
                        properties.get("lineage", {}).get("source_model_hash")
                        if isinstance(properties.get("lineage"), dict)
                        else None
                    ),
                },
            )
        )

    # The source-driven route model is persisted as plumbing_segments. Include
    # those polylines when no explicit PipeRoute row owns the segment so the
    # PIPE-LAYOUT PDF and canonical DXF consume the same calculated route.
    for segment in geom_data.get("plumbing_segments", []):
        if str(segment.id) in linked_segment_ids:
            continue
        properties = dict(getattr(segment, "properties", {}) or {})
        flow_basis = dict(getattr(segment, "flow_basis", {}) or {})
        raw_points = properties.get("points")
        if not isinstance(raw_points, list) or len(raw_points) < 2:
            continue
        valid_points = [
            point
            for point in raw_points
            if isinstance(point, dict)
            and point.get("x_m") is not None
            and point.get("y_m") is not None
        ]
        vertices = [
            {
                "role": (
                    "start"
                    if index == 0
                    else "end"
                    if index == len(valid_points) - 1
                    else "turn"
                ),
                "x_mm": float(point["x_m"]) * 1000.0,
                "y_mm": float(point["y_m"]) * 1000.0,
                **({"z_mm": float(point["z_m"]) * 1000.0} if point.get("z_m") is not None else {}),
            }
            for index, point in enumerate(valid_points)
        ]
        if len(vertices) < 2:
            continue
        raw_floor_number = properties.get("floor_number")
        floor_number = (
            int(raw_floor_number)
            if raw_floor_number is not None
            else int(floor_num_map.get(segment.floor_id, 1))
        )
        routes.append(
            DXFRouteInput(
                route_id=segment.id,
                source_route_id=str(properties.get("segment_id") or segment.id),
                route_type=str(segment.segment_type),
                diameter_mm=float(segment.diameter_mm),
                slope_percent=(
                    float(segment.slope_percent)
                    if segment.slope_percent is not None
                    else None
                ),
                vertices=vertices,
                floor_number=floor_number,
                material=str(getattr(segment, "pipe_material", "") or "") or None,
                label=str(
                    properties.get("label")
                    or properties.get("segment_id")
                    or segment.segment_type
                ),
                fixture_id=(
                    str(properties["fixture_id"])
                    if properties.get("fixture_id") is not None
                    else None
                ),
                direction_label=str(
                    properties.get("direction_label")
                    or properties.get("direction")
                    or flow_basis.get("direction")
                    or ""
                )
                or None,
                start_floor_number=(
                    int(properties["start_floor_number"])
                    if properties.get("start_floor_number") is not None
                    else None
                ),
                end_floor_number=(
                    int(properties["end_floor_number"])
                    if properties.get("end_floor_number") is not None
                    else None
                ),
                source_status=str(segment.source_status),
                source_ref={
                    "source_table": "bim.plumbing_segments",
                    "source_id": str(segment.id),
                    "source_field": "segment_type/properties.points/diameter/slope",
                    "source_model_hash": (
                        properties.get("lineage", {}).get("source_model_hash")
                        if isinstance(properties.get("lineage"), dict)
                        else None
                    ),
                },
            )
        )

    # 4. Site boundary
    # Snapshot rows can originate from legacy queries without ORDER BY. Polygon
    # order is semantic: sorting by the persisted vertex order prevents a valid
    # rectangular lot from becoming a self-intersecting/zero-area boundary.
    site_rows = sorted(
        geom_data.get("site_boundary_vertices", []),
        key=lambda row: int(getattr(row, "vertex_order", 0)),
    )
    site_verts = []
    road_frontage_edges: list[tuple[int, int]] = []
    site_vertex_properties: list[dict[str, Any]] = []
    for index, v in enumerate(site_rows):
        site_verts.append((float(v.x_m) * 1000.0, float(v.y_m) * 1000.0))
        properties = dict(getattr(v, "properties", None) or {})
        site_vertex_properties.append(properties)
        if properties.get("is_road_frontage") is True and len(site_rows) >= 2:
            road_frontage_edges.append((index, (index + 1) % len(site_rows)))
    site_spec = (spec_json or {}).get("site", {})
    if not isinstance(site_spec, dict):
        site_spec = {}
    project_properties = dict(getattr(project, "properties", None) or {})
    setback_rules: dict[str, float] = {}
    setback_sources = {
        "front_m": ("setback_front", "front_setback_m", "setback_front_m"),
        "rear_m": ("setback_rear", "back_setback_m", "setback_rear_m"),
        "left_m": ("setback_side", "side_setback_m", "setback_left_m"),
        "right_m": ("setback_side", "side_setback_m", "setback_right_m"),
    }
    explicit_setbacks = dict(project_properties.get("setback_rules") or {})
    persisted_setbacks = next(
        (
            dict(props["setback_rules"])
            for props in site_vertex_properties
            if isinstance(props.get("setback_rules"), dict)
        ),
        {},
    )
    for target, keys in setback_sources.items():
        value = _extract_optional_float(explicit_setbacks.get(target))
        if value is None:
            value = _extract_optional_float(persisted_setbacks.get(target))
        if value is None:
            for key in keys:
                value = _extract_optional_float(site_spec.get(key))
                if value is not None:
                    break
        if value is not None:
            setback_rules[target] = value

    detailed_road_sources: list[tuple[str, Any]] = [
        ("project.properties.road_frontage", project_properties.get("road_frontage")),
        ("spec_json.site.road_frontage", site_spec.get("road_frontage")),
    ]
    detailed_road_sources.extend(
        (
            f"bim.site_boundary_vertices[{index}].properties.road_frontage",
            props.get("road_frontage"),
        )
        for index, props in enumerate(site_vertex_properties)
        if props.get("road_frontage") is not None
    )
    road_frontages = _normalise_road_frontages(
        detailed_road_sources,
        fallback_edges=road_frontage_edges,
        vertex_count=len(site_verts),
    )

    site_feature_sources = [
        ("project.properties", project_properties),
        ("spec_json.site", site_spec),
        *(
            (f"bim.site_boundary_vertices[{index}].properties", props)
            for index, props in enumerate(site_vertex_properties)
        ),
    ]
    utility_connections = _normalise_site_features(
        site_feature_sources,
        keys=("utility_connections", "utilities"),
        category="utility",
    )
    access_points = _normalise_site_features(
        site_feature_sources,
        keys=("access_points", "access"),
        category="access",
    )
    drainage_routes = _normalise_site_features(
        site_feature_sources,
        keys=("drainage_routes", "site_drainage"),
        category="drainage",
    )
    site_boundary = (
        DXFSiteBoundaryInput(
            vertices=site_verts,
            road_frontage_edges=road_frontage_edges,
            road_frontages=road_frontages,
            utility_connections=utility_connections,
            access_points=access_points,
            drainage_routes=drainage_routes,
            setback_rules=setback_rules,
            source_status=str(aggregate_geometry_source_status(site_rows)),
            source_ref={
                "source_table": "bim.site_boundary_vertices",
                "source_ids": [
                    str(getattr(v, "id", getattr(v, "vertex_order", index)))
                    for index, v in enumerate(site_rows)
                ],
                "source_field": (
                    "x_m/y_m/properties.is_road_frontage/road_frontage/"
                    "utility_connections/access_points/drainage_routes"
                ),
            },
        )
        if site_verts
        else None
    )

    transfer_by_roof: dict[str, list[dict[str, Any]]] = {}
    member_search_sha256: str | None = None
    if isinstance(architecture, dict) and "roof_framing_draft_basis" in architecture:
        from app.services.calculators.roof_framing_draft import read_roof_framing_basis

        framing_basis = read_roof_framing_basis(architecture)
        if framing_basis is not None:
            if "candidate_search" in framing_basis:
                from app.services.generators.roof_member_search_proof import member_search_digest

                member_search_sha256 = member_search_digest(framing_basis["candidate_search"])
            for key, expected in (("project_id", design_run.project_id), ("spec_id", design_run.spec_id),
                                  ("design_run_id", design_run.id)):
                if framing_basis[key] != str(expected):
                    raise ValueError(f"ROOF_FRAMING_DRAFT: export {key} differs from selected run")
            transfer_by_roof = {row["roof_plane_id"]: row["transfer_geometry"] for row in framing_basis["roofs"]
                                if row.get("transfer_geometry")}

    # 5. Roof planes
    roof_planes = []
    roof_verts_map: dict[Any, list[dict[str, Any]]] = {}
    for v in geom_data.get("roof_plane_boundary_vertices", []):
        roof_verts_map.setdefault(v.roof_plane_id, []).append(
            {
                "x_mm": float(v.x_m) * 1000.0,
                "y_mm": float(v.y_m) * 1000.0,
                "order": v.vertex_order,
            }
        )
    for plane in geom_data.get("roof_planes", []):
        verts = sorted(roof_verts_map.get(plane.id, []), key=lambda x: x["order"])
        # Keep solved faces and trim independent of mutable rows and sibling exports.
        properties = deepcopy(getattr(plane, "properties", None) or {})
        if member_search_sha256 is not None:
            from app.services.generators.roof_member_search_proof import BINDING

            properties[BINDING] = member_search_sha256
        roof_planes.append(
            {
                "id": plane.id,
                "floor_id": str(plane.floor_id) if getattr(plane, "floor_id", None) is not None else None,
                "label": plane.plane_label,
                "roof_type_code": str(getattr(plane, "roof_type_code", None) or "roof"),
                "slope_deg": float(plane.slope_deg),
                "slope_direction_deg": float(plane.slope_direction_deg),
                "ridge_elevation_mm": float(plane.ridge_elevation_m) * 1000.0,
                "eave_elevation_mm": float(plane.eave_elevation_m) * 1000.0,
                "overhang_mm": float(plane.overhang_m) * 1000.0,
                "material": plane.material,
                "properties": properties,
                "downspout_positions": [
                    (float(item["x_m"]) * 1000.0, float(item["y_m"]) * 1000.0)
                    for item in properties.get("downspout_positions", [])
                    if isinstance(item, dict) and "x_m" in item and "y_m" in item
                ],
                "source_status": str(getattr(plane, "status", None) or "needs_data"),
                "source_ref": {
                    "source_table": "bim.roof_planes",
                    "source_id": str(plane.id),
                    "source_field": "roof_type/slope/material/overhang/boundary",
                    **({"transfer_geometry": deepcopy(transfer_by_roof[str(plane.id)])}
                       if str(plane.id) in transfer_by_roof else {}),
                },
                "vertices": [(v["x_mm"], v["y_mm"]) for v in verts],
            }
        )
    roof = DXFRoofInput(planes=roof_planes) if roof_planes else None

    # 6. Footings
    footings_list = []
    for ft in geom_data.get("footings", []):
        properties = dict(getattr(ft, "properties", None) or {})

        def footing_dimension_mm(attribute: str) -> float:
            direct_value = getattr(ft, attribute, None)
            property_value = properties.get(attribute)
            raw_value = direct_value if direct_value is not None else property_value
            return float(raw_value) * 1000.0 if raw_value is not None else 0.0

        footings_list.append(
            {
                "id": ft.id,
                "footing_type": ft.footing_type,
                "column_id": ft.column_id,
                "wall_segment_id": ft.wall_segment_id,
                "x_mm": float(ft.x_m) * 1000.0,
                "y_mm": float(ft.y_m) * 1000.0,
                "width_mm": footing_dimension_mm("width_m"),
                "length_mm": footing_dimension_mm("length_m"),
                "depth_mm": footing_dimension_mm("depth_m"),
                "source_status": str(getattr(ft, "status", None) or "needs_data"),
            }
        )
    footings = DXFFootingInput(footings=footings_list) if footings_list else None

    # 7. Persisted section cuts. Section/elevation renderers consume these
    # coordinates directly; they must not invent a cut line in paper space.
    section_lines = [
        DXFSectionLineInput(
            section_id=str(section.section_id),
            start_x_mm=float(section.start_x_m) * 1000.0,
            start_y_mm=float(section.start_y_m) * 1000.0,
            end_x_mm=float(section.end_x_m) * 1000.0,
            end_y_mm=float(section.end_y_m) * 1000.0,
            view_direction=str(section.view_direction or "unspecified"),
            source_status=str(
                getattr(section, "status", None)
                or getattr(section, "source", None)
                or "needs_data"
            ),
            source_ref={
                "source_table": "bim.section_lines",
                "source_id": str(getattr(section, "id", None) or section.section_id),
                "source_field": (
                    "section_id/start_x_m/start_y_m/end_x_m/end_y_m/view_direction"
                ),
            },
        )
        for section in geom_data.get("section_lines", [])
    ]

    stairs = _map_dxf_stair_shafts(design_run, geom_data.get("stair_shafts", []))

    # Check source data completeness
    has_geom = (
        len(geom_data.get("room_boundary_vertices", [])) > 0
        or len(geom_data.get("wall_segments", [])) > 0
        or len(geom_data.get("openings", [])) > 0
        or len(geom_data.get("electrical_device_placements", [])) > 0
        or len(geom_data.get("plumbing_fixture_placements", [])) > 0
        or len(geom_data.get("pipe_routes", [])) > 0
        or len(geom_data.get("plumbing_segments", [])) > 0
        or len(geom_data.get("structural_grids", [])) > 0
        or len(geom_data.get("columns", [])) > 0
        or len(geom_data.get("footings", [])) > 0
        or len(geom_data.get("site_boundary_vertices", [])) > 0
        or len(geom_data.get("roof_planes", [])) > 0
        or len(geom_data.get("section_lines", [])) > 0
        or bool(stairs)
    )
    # Source status: "verified" requires dim_id XDATA + locked DIMSTYLE + dim_source_map.
    # Until Batch D completes full source data population, maximum honest value is
    # "preliminary" when geometry exists, "needs_data" when not.
    source_status = "preliminary" if has_geom else "needs_data"

    building_id = design_run.project_id
    spec_json = {}
    if hasattr(design_run, "input_snapshot") and design_run.input_snapshot:
        spec_json = design_run.input_snapshot
    elif hasattr(design_run, "spec_json"):
        spec_json = design_run.spec_json
    profile = spec_json.get("profile", "simple_house")

    from app.services.generators.ceiling_finish_model import bind_exposed_areas, bind_spec_ceiling_finishes

    bind_spec_ceiling_finishes(floors_input, spec_json, spec_id=design_run.spec_id)
    # The CAD floor carries the slab profile, ordered boundaries and open terrace edges.
    # The shared finish reader also serves room-only quantities without this geometry.
    bind_exposed_areas(floors_input, spec_json)
    align_site_access(site_boundary, floors_input)

    return DXFCompositionInput(
        building_id=building_id,
        profile=profile,
        floor_count=len(floors_input),
        stair_shaft=deepcopy(stairs[0]) if stairs else None,
        riser_zones=[],
        source_status=source_status,
        floors=floors_input,
        devices=devices,
        fixtures=fixtures,
        routes=routes,
        site_boundary=site_boundary,
        roof=roof,
        footings=footings,
        columns=[DXFColumnInput(
            id=column.id, floor_id=column.floor_id, column_label=column.column_label,
            x_mm=float(column.x_m)*1000.0, y_mm=float(column.y_m)*1000.0,
            width_mm=float(column.section_width_m)*1000.0,
            depth_mm=float(column.section_depth_m)*1000.0,
            height_mm=float(column.height_m)*1000.0,
            source_status=str(getattr(column, "status", None) or "needs_data"),
            source_ref={"source_table": "bim.columns", "source_id": str(column.id),
                        "source_spec_id": str(getattr(column, "source_spec_id", None) or ""),
                        "source_field": "floor_id/x_m/y_m/section_width_m/section_depth_m/height_m"},
        ) for column in geom_data.get("columns", [])
            if getattr(column, "id", None) is not None and getattr(column, "floor_id", None) is not None],
        section_lines=section_lines,
        stair_shafts=stairs,
    )


def _map_dxf_stair_shafts(design_run: DesignRun, rows: Sequence[Any]) -> list[dict[str, Any]]:
    """Carry frozen shaft geometry, never synthesize flights or design dimensions."""
    result: list[dict[str, Any]] = []
    for row in rows:
        source_id = str(row.id)
        prefix = f"Stair {source_id}"
        if str(row.project_id) != str(design_run.project_id):
            raise ValueError(f"{prefix}: project_id is outside the selected project")
        spec_id = getattr(row, "source_spec_id", None)
        if spec_id is not None and str(spec_id) != str(design_run.spec_id):
            raise ValueError(f"{prefix}: source_spec_id is outside the selected spec")
        dimensions: dict[str, float] = {}
        for key in ("x_m", "y_m", "width_m", "length_m"):
            raw = getattr(row, key, None)
            try:
                number = float(raw) if raw is not None and not isinstance(raw, bool) else math.nan
            except (TypeError, ValueError, OverflowError):
                number = math.nan
            if not math.isfinite(number) or (key in {"width_m", "length_m"} and number <= 0):
                raise ValueError(f"{prefix}: {key} requires a finite source value"
                                 + (" greater than zero" if key in {"width_m", "length_m"} else ""))
            millimetres = number * 1000.0
            if not math.isfinite(millimetres):
                raise ValueError(f"{prefix}: {key} overflows millimetre coordinates")
            dimensions[key.replace("_m", "_mm")] = millimetres
        levels: dict[str, int] = {}
        for key in ("bottom_floor_number", "top_floor_number"):
            raw = getattr(row, key, None)
            try:
                number = float(raw) if raw is not None and not isinstance(raw, bool) else math.nan
            except (TypeError, ValueError, OverflowError):
                number = math.nan
            if not math.isfinite(number) or not number.is_integer() or number < 1:
                raise ValueError(f"{prefix}: {key} requires a positive integral source floor")
            levels[key] = int(number)
        if levels["top_floor_number"] <= levels["bottom_floor_number"]:
            raise ValueError(f"{prefix}: top_floor_number must exceed bottom_floor_number")
        result.append({
            "id": source_id, "floor_id": str(row.floor_id), "shaft_label": row.shaft_label,
            **levels, **dimensions, "properties": deepcopy(row.properties or {}),
            "source_status": str(getattr(row, "status", None) or "needs_data"),
            "source": str(getattr(row, "source", None) or "unknown"),
            "source_ref": {
                "source_table": "bim.stair_shafts", "source_id": source_id,
                "source_field": "floor_id/bottom_floor_number/top_floor_number/x_m/y_m/width_m/length_m/properties",
                "source_spec_id": str(spec_id) if spec_id is not None else None,
                "design_run_id": str(row.design_run_id) if row.design_run_id is not None else None,
            },
        })
    return sorted(result, key=lambda item: (
        item["bottom_floor_number"], item["top_floor_number"], item["shaft_label"],
        item["x_mm"], item["y_mm"], item["id"],
    ))


def _source_value(value: Any, default: Any = None) -> Any:
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value if value is not None else default


def _loaded_geometry_source_status(geom_data: dict[str, Any]) -> str:
    rows_with_status: list[Any] = []
    for rows in geom_data.values():
        if not isinstance(rows, list):
            continue
        for row in rows:
            rows_with_status.append(row)
    return str(aggregate_geometry_source_status(rows_with_status))


def _loaded_geometry_statuses_by_table(
    geom_data: dict[str, Any],
) -> dict[str, str]:
    """Preserve source certainty per geometry table for document-scoped gates."""
    return {
        table: aggregate_geometry_source_status(rows)
        for table, rows in geom_data.items()
        if isinstance(rows, list) and rows
    }


def _geometry_payload_from_loaded_rows(
    rooms_list: list[dict[str, Any]],
    spec_json: dict[str, Any],
    geom_data: dict[str, Any],
) -> dict[str, Any]:
    """Convert loaded ORM rows into the dict shape consumed by load_geometry."""

    floors_by_number: dict[int, dict[str, Any]] = {}
    for room in rooms_list:
        floor_number = int(room.get("floor_number", 1) or 1)
        floor_level_z_m = safe_float(
            room.get("_floor_level_z_m"),
            (floor_number - 1) * 3.0,
        )
        floors_by_number.setdefault(
            floor_number,
            {
                "id": str(room.get("floor_id")) if room.get("floor_id") is not None else None,
                "floor_number": floor_number,
                "name": room.get("floor_name") or f"Floor {floor_number}",
                "properties": {
                    "z_top_mm": floor_level_z_m * 1000.0,
                    "z_bottom_mm": (
                        floor_level_z_m
                        - safe_float(room.get("_floor_slab_thickness_m"), 0.0)
                    )
                    * 1000.0,
                    "slab_thickness_mm": float(
                        room.get("_floor_slab_thickness_m") or 0.0
                    )
                    * 1000.0,
                },
            },
        )

    roof_boundaries = [
        {
            "roof_plane_id": str(vertex.roof_plane_id),
            "vertex_order": vertex.vertex_order,
            "x_m": float(vertex.x_m),
            "y_m": float(vertex.y_m),
            "z_m": float(vertex.z_m or 0.0),
        }
        for vertex in geom_data.get("roof_plane_boundary_vertices", [])
    ]
    payload: dict[str, Any] = {
        "floors": list(floors_by_number.values()),
        "rooms": [{"id": str(room["id"]), "floor_id": str(room["floor_id"])}
                  for room in rooms_list],
        "room_boundary_vertices": [
            {
                "id": str(v.id),
                "floor_id": str(v.floor_id),
                "room_id": str(v.room_id),
                "vertex_order": v.vertex_order,
                "is_arc_midpoint": bool(getattr(v, "is_arc_midpoint", False)),
                "x_m": float(v.x_m),
                "y_m": float(v.y_m),
            }
            for v in geom_data.get("room_boundary_vertices", [])
        ],
        "wall_segments": [
            {
                "id": str(w.id),
                "floor_id": str(w.floor_id),
                "room_id": str(w.room_id) if getattr(w, "room_id", None) is not None else None,
                "start_x_m": float(w.start_x_m),
                "start_y_m": float(w.start_y_m),
                "end_x_m": float(w.end_x_m),
                "end_y_m": float(w.end_y_m),
                "thickness_m": float(w.thickness_m),
                "height_m": float(w.height_m),
                "is_exterior": bool(w.is_exterior),
            }
            for w in geom_data.get("wall_segments", [])
        ],
        "openings": [
            {
                "width_m": float(o.width_m),
                "height_m": float(o.height_m),
                "sill_height_m": float(o.sill_height_m),
                "position_along_wall_m": float(o.position_along_wall_m),
                "opening_type": o.opening_type,
            }
            for o in geom_data.get("openings", [])
        ],
        "section_lines": [
            {
                "section_id": sl.section_id,
                "start_point": {"x_m": float(sl.start_x_m), "y_m": float(sl.start_y_m)},
                "end_point": {"x_m": float(sl.end_x_m), "y_m": float(sl.end_y_m)},
                "view_direction": sl.view_direction,
            }
            for sl in geom_data.get("section_lines", [])
        ],
        "roof_planes": [
            {
                "id": str(rp.id),
                "plane_label": rp.plane_label,
                "roof_type_code": rp.roof_type_code,
                "slope_deg": float(rp.slope_deg),
                "slope_direction_deg": float(rp.slope_direction_deg),
                "ridge_elevation_m": float(rp.ridge_elevation_m),
                "eave_elevation_m": float(rp.eave_elevation_m),
                "overhang_m": float(rp.overhang_m),
                "material": rp.material or "metal_sheet",
                "properties": rp.properties or {},
            }
            for rp in geom_data.get("roof_planes", [])
        ],
        "roof_plane_boundary_vertices": roof_boundaries,
        "site_boundary_vertices": [
            {
                "vertex_order": v.vertex_order,
                "x_m": float(v.x_m),
                "y_m": float(v.y_m),
                "properties": v.properties or {},
            }
            for v in sorted(
                geom_data.get("site_boundary_vertices", []),
                key=lambda row: int(getattr(row, "vertex_order", 0)),
            )
        ],
        "structural_grids": [
            {
                "axis_label": g.axis_label,
                "axis_direction": g.axis_direction,
                "position_m": float(g.position_m),
            }
            for g in geom_data.get("structural_grids", [])
        ],
        "columns": [
            {
                "id": str(c.id) if getattr(c, "id", None) is not None else None,
                "floor_id": str(c.floor_id) if getattr(c, "floor_id", None) is not None else None,
                "column_label": c.column_label,
                "x_m": float(c.x_m),
                "y_m": float(c.y_m),
                "section_width_m": float(c.section_width_m),
                "section_depth_m": float(c.section_depth_m),
                "height_m": float(c.height_m) if getattr(c, "height_m", None) is not None else None,
                "source_status": str(getattr(c, "status", None) or "needs_data"),
                "source_ref": {"source_table": "bim.columns", "source_id": str(getattr(c, "id", None) or ""),
                               "source_spec_id": str(getattr(c, "source_spec_id", None) or "")},
            }
            for c in geom_data.get("columns", [])
        ],
        "footings": [
            {
                "footing_type_code": f.footing_type_code,
                "x_m": float(f.x_m),
                "y_m": float(f.y_m),
                "width_m": float(f.width_m),
                "length_m": float(f.length_m),
                "depth_m": float(f.depth_m),
                "bearing_capacity_kpa": float(f.bearing_capacity_kpa or 0.0),
                "properties": f.properties or {},
            }
            for f in geom_data.get("footings", [])
        ],
        "grade_beams": [
            {
                "start_x_m": float(gb.start_x_m),
                "start_y_m": float(gb.start_y_m),
                "end_x_m": float(gb.end_x_m),
                "end_y_m": float(gb.end_y_m),
                "width_m": float(gb.width_m),
                "height_m": float(gb.depth_m),
            }
            for gb in geom_data.get("grade_beams", [])
        ],
    }
    site = spec_json.get("site", {})
    setback_rules: dict[str, float] = {}
    if isinstance(site, dict):
        for source_key, target_key in (
            ("setback_front", "front_m"),
            ("setback_rear", "rear_m"),
            ("setback_side", "left_m"),
            ("setback_side", "right_m"),
        ):
            value = _extract_optional_float(site.get(source_key))
            if value is not None:
                setback_rules[target_key] = value
    road_frontage = [
        {
            "start_vertex_index": int(vertex.properties["start_vertex_index"]),
            "end_vertex_index": int(vertex.properties["end_vertex_index"]),
            "road_name": str(vertex.properties["road_name"]),
            "road_width_m": float(vertex.properties["road_width_m"]),
        }
        for vertex in geom_data.get("site_boundary_vertices", [])
        if isinstance(getattr(vertex, "properties", None), dict)
        and all(
            key in vertex.properties
            for key in (
                "start_vertex_index",
                "end_vertex_index",
                "road_name",
                "road_width_m",
            )
        )
    ]
    payload["project"] = {
        "properties": {
            "setback_rules": setback_rules,
            "road_frontage": road_frontage,
        }
    }
    return payload


def _extract_optional_float(value: Any) -> float | None:
    raw = _source_value(value)
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _room_program_source_status(room: Any, has_dimensions: bool) -> str:
    source = str(getattr(room, "source", "") or "").lower()
    status = str(getattr(room, "status", "") or "").lower()
    if not has_dimensions:
        return "needs_data"
    if status in {"verified", "approved", "accepted"}:
        return "engineer_verified"
    if source in {"user", "owner", "engineer"}:
        return "user_provided"
    if source in {"ai", "derived", "system"} or status in {
        "preliminary",
        "draft",
    }:
        return "derived_preliminary"
    return "needs_data"


def _build_generator_input(
    design_run: DesignRun,
    project: Any,
    rooms: Sequence[Any],
    calc_results: Sequence[CalcResult],
    boq_items: Sequence[BOQItem],
    geom_data: dict[str, Any] | None = None,
    bound_spec_version: int | None = None,
) -> GeneratorInput:
    """Build a GeneratorInput from database objects."""
    calc_results_dict: dict[str, Any] = {}
    for cr in calc_results:
        calc_results_dict[cr.discipline] = cr.output_data

    boq_items_list: list[dict[str, Any]] = []
    for index, b in enumerate(boq_items, start=1):
        raw_item_id = getattr(b, "id", None)
        raw_catalog_entry_id = getattr(b, "catalog_entry_id", None)
        raw_source_id = getattr(b, "source_id", None)
        raw_snapshot = getattr(b, "price_snapshot", None)
        price_snapshot = dict(raw_snapshot) if isinstance(raw_snapshot, dict) else {}
        item: dict[str, Any] = {
            "item_id": str(raw_item_id or f"legacy-boq-{index:03d}"),
            "discipline": b.discipline,
            "section": b.section or "",
            "description": b.description,
            "quantity": b.quantity,
            "unit": b.unit,
            "unit_price_thb": b.unit_price_thb,
            "total_price_thb": b.total_price_thb,
            "catalog_entry_id": (
                str(raw_catalog_entry_id)
                if raw_catalog_entry_id is not None
                else None
            ),
            "source_table": getattr(b, "source_table", None),
            "source_id": str(raw_source_id) if raw_source_id is not None else None,
            "price_snapshot": price_snapshot,
        }
        item["quantity_evidence_id"] = item["price_snapshot"].get(
            "quantity_evidence_id"
        )
        item["quantity_source_status"] = item["price_snapshot"].get(
            "quantity_source_status",
            "needs_data",
        )
        if hasattr(b, "quantity_traces") and b.quantity_traces:
            item["quantity_trace"] = {
                str(qt.room_id): qt.quantity for qt in b.quantity_traces
            }
        boq_items_list.append(item)

    rooms_list: list[dict[str, Any]] = []
    for r in rooms:
        width_m = float(r.width_m) if r.width_m is not None else None
        length_m = float(r.length_m) if r.length_m is not None else None
        area_sqm = (
            float(r.area_sqm)
            if getattr(r, "area_sqm", None) is not None
            else (
                width_m * length_m
                if width_m is not None and length_m is not None
                else None
            )
        )
        room_id = str(r.id)
        rooms_list.append(
            {
                "id": r.id,
                "name": r.name,
                "type": r.room_type,
                "room_type": r.room_type,
                "width_m": width_m,
                "length_m": length_m,
                "area_m2": area_sqm,
                "floor_id": r.floor_id,
                "floor_name": (
                    str(getattr(r, "_floor_name", "") or "")
                    or f"Floor {getattr(r, '_floor_number', 1) or 1}"
                ),
                "floor_number": int(getattr(r, "_floor_number", 1) or 1),
                "source_spec_id": r.source_spec_id,
                "floor_source_spec_id": getattr(r, "_floor_source_spec_id", None),
                "source_status": r.status,
                "_floor_level_z_m": (
                    float(getattr(r, "_floor_level_z_m"))
                    if getattr(r, "_floor_level_z_m", None) is not None
                    else None
                ),
                "_floor_slab_thickness_m": (
                    float(getattr(r, "_floor_slab_thickness_m"))
                    if getattr(r, "_floor_slab_thickness_m", None) is not None
                    else None
                ),
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": room_id,
                    "source_field": "program",
                    "source_status": _room_program_source_status(
                        r,
                        width_m is not None and length_m is not None,
                    ),
                },
            }
        )

    spec_json: dict[str, Any] = {}
    if hasattr(design_run, "input_snapshot") and design_run.input_snapshot:
        spec_json = design_run.input_snapshot
    elif hasattr(design_run, "spec_json"):
        spec_json = design_run.spec_json

    # Offline callers need an explicit frozen pin. Database reads always supply
    # the version of this run's exact (project_id, spec_id) pair.
    spec_version = verified_spec_version(
        spec_json, bound_spec_version if bound_spec_version is not None else spec_json.get("version")
    )
    spec_json = {**spec_json, "version": spec_version}

    # Map geometry payload if available
    dxf_comp = _map_dxf_composition(
        design_run,
        project,
        rooms_list,
        geom_data,
        spec_json,
    )

    # Build GeometryData for construction-grade pipeline
    from app.services.generators.geometry_loader import (
        GeometryData,
        load_geometry as _load_geom,
    )

    geo: GeometryData | None = None
    if geom_data:
        has_db_geometry = any(
            len(v) > 0
            for k, v in geom_data.items()
            if k
            in (
                "wall_segments",
                "footings",
                "roof_planes",
                "site_boundary_vertices",
                "structural_grids",
                "section_lines",
            )
        )
        if has_db_geometry:
            geometry_payload = _geometry_payload_from_loaded_rows(
                rooms_list, spec_json, geom_data
            )
            geo = _load_geom(geometry_payload)
            geo.db_row_statuses = _loaded_geometry_statuses_by_table(geom_data)
            geo.db_row_statuses["floors"] = aggregate_geometry_source_status(
                [
                    {"status": getattr(room, "_floor_status", "needs_data")}
                    for room in rooms
                ]
            )
            geo.source_status = _loaded_geometry_source_status(geom_data)
            geo.is_db_backed = True

    project_id = project.id if hasattr(project, "id") else design_run.project_id
    project_name = project.name if hasattr(project, "name") else ""
    project_code = project.code if hasattr(project, "code") else ""
    from app.services.mep_geometry_enrichment import (
        enrich_mep_calculations_with_geometry,
    )

    calc_results_dict = enrich_mep_calculations_with_geometry(
        calc_results_dict,
        rooms=rooms_list,
        geom_data=geom_data,
    )
    if spec_json.get("branch_route_version") in (1, 2):
        from app.services.calculators.branch_route import verify_branch_routes

        if (spec_json["branch_route_version"] == 2
                and (calc_results_dict["electrical"].get("branch_route_version") != 2 or
                     calc_results_dict["electrical"].get("unresolved_terminals") != spec_json.get("unresolved_terminals"))):
            raise ValueError("Missing complete branch inventory")
        verify_branch_routes(calc_results_dict["electrical"], spec_json["architecture_geometry"], spec_json)
    design_source_time = design_run_source_time(
        getattr(design_run, "created_at", None), getattr(design_run, "finished_at", None),
    )
    source_timestamp = design_source_time.isoformat() if design_source_time is not None else None
    house_ledger = build_house_source_ledger(
        project_id=project_id,
        spec_id=design_run.spec_id,
        project_name=project_name,
        project_code=project_code,
        design_run_id=design_run.id,
        spec_version=spec_version,
        rooms=rooms_list,
        calc_results=calc_results_dict,
        boq_items=boq_items_list,
        spec_json=spec_json,
        geom_data=geom_data,
        source_timestamp=source_timestamp,
    )
    house_manifest = build_house_manifest(
        project_id=project_id,
        spec_id=design_run.spec_id,
        project_name=project_name,
        project_code=project_code,
        design_run_id=design_run.id,
        spec_version=spec_version,
        house_ledger=house_ledger,
        source_timestamp=source_timestamp,
    )

    generator_input = GeneratorInput(
        project_id=project_id,
        project_name=project_name,
        project_code=project_code,
        design_run_id=design_run.id,
        spec_version=spec_version,
        spec_id=design_run.spec_id,
        design_source_time=design_source_time,
        rooms=rooms_list,
        calc_results=calc_results_dict,
        boq_items=boq_items_list,
        has_solar=source_feature_flag(spec_json.get("has_solar", False), field_name="has_solar"),
        has_ev=source_feature_flag(spec_json.get("has_ev", False), field_name="has_ev"),
        spec_json=spec_json,
        dxf_composition=dxf_comp,
        geometry_data=geo,
        document_contracts=document_quality_contract_payloads(),
        house_ledger=house_ledger,
        house_manifest=house_manifest,
        mep_design_basis=(
            dict(design_run.input_snapshot.get("mep_design_basis", {}))
            if isinstance(design_run.input_snapshot, dict)
            else {}
        ),
    )
    from app.services.generators.mep_dxf_mapper import (
        synchronize_dxf_composition_with_mep,
    )

    return replace(
        generator_input,
        dxf_composition=synchronize_dxf_composition_with_mep(generator_input),
    )


def _phase27_quality_metadata(
    *,
    generator_input: GeneratorInput,
    doc_code: str,
    export_id: uuid.UUID,
    file_format: str,
    content: bytes | bytearray | memoryview | None,
    generator_metadata: dict[str, Any],
) -> dict[str, Any]:
    """Build non-certifying Phase 27 quality metadata for one export."""
    content_hash = export_file_hash(content)
    design_basis = generator_input.mep_design_basis or {
        "spec_version": generator_input.spec_version,
        "electrical": generator_input.spec_json.get("electrical", {}),
        "sanitary": generator_input.spec_json.get("sanitary", {}),
        "solar": generator_input.spec_json.get("solar", {}),
        "ev": generator_input.spec_json.get("ev", {}),
        "has_solar": generator_input.has_solar,
        "has_ev": generator_input.has_ev,
    }
    design_basis_hash = str(
        design_basis.get("design_basis_hash")
        or hashlib.sha256(
            json.dumps(
                design_basis, sort_keys=True, default=str, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest()
    )
    source_model_hash = (
        generator_metadata.get("topology_model_hash")
        or generator_metadata.get("panel_schedule_model_hash")
        or generator_metadata.get("route_model_hash")
        or generator_metadata.get("pump_calculation_model_hash")
        or generator_input.house_ledger.get("ledger_hash")
    )
    return {
        "document_quality_contract": contract_payload_for_document(doc_code),
        "house_ledger_summary": summarize_house_source_ledger(
            generator_input.house_ledger
        ),
        "design_basis_hash": design_basis_hash,
        "source_model_hash": source_model_hash,
        "requires_engineer_signoff": True,
        "engineer_signoff_status": "pending",
        "source_status_summary": generator_input.house_ledger.get(
            "source_status_summary", {}
        ),
        "house_manifest": bind_export_to_house_manifest(
            generator_input.house_manifest,
            doc_code=doc_code,
            export_id=export_id,
            file_format=file_format,
            file_hash_sha256=content_hash,
        ),
    }


# CAD/PDF generators use process-wide fonts and replay caches. A single lane also
# prevents a burst of individual requests from running alongside a full batch.
_RENDER_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="export-render")
_EXPORT_LEASE = WORKER_LEASE
# A document that stops the server this many times in a row is given up, so the others can finish.
MAX_BATCH_ATTEMPTS = 3
_STOPPED = f"เซิร์ฟเวอร์หยุดทำงาน {MAX_BATCH_ATTEMPTS} ครั้งขณะสร้างเอกสารนี้ ลองสร้างใหม่ภายหลัง"


def unfinished_batch() -> Any:
    """Match a batch whose list of waiting documents is its own and not empty."""
    return ((ExportBatch.status == "processing") & (ExportBatch.pending_codes != [])
            & (ExportBatch.pending_batch_id == ExportBatch.batch_id))


class BatchSupersededError(RuntimeError):
    """Another worker owns this batch now, so this one must not write to it."""


def _document_order() -> list[str]:
    """Fast owner and engineer documents first, heavy CAD late, and the index of all of them last."""
    priority_order = (
        "OWNER-SUMMARY",
        "BOQ-ARCH",
        "BOQ-CONC",
        "BOQ-DW",
        "BOQ-ELEC",
        "BOQ-SAN",
        "C3",
        "C4",
        "STR-CALC",
        "REBAR-SCHEDULE",
        "A3",
        "A4",
        "LOAD-SCHEDULE",
        "FIXTURE-SCHEDULE",
        "PUMP-CALC",
        "X3",
        "SLD",
        "FLR-PLAN-PDF",
        "PIPE-LAYOUT",
        "A6",
        "A7",
        "A2",
        "E3",
        "E4",
        "A-11",
        "A-12",
        "A-24",
        "ASSUMPTION-REGISTER",
        "BIM-MODEL",
        "X2",  # It opens the files above and compares them.
        "FLR-PLAN-DXF",
    )
    codes = [code for code in priority_order if code in DOCUMENT_GENERATORS] + [
        code for code in DOCUMENT_GENERATORS if code not in priority_order
    ]
    if "A-00" in codes:
        codes.remove("A-00")
        codes.append("A-00")
    return codes


def _work_order(pending: Iterable[str]) -> list[str]:
    """Waiting documents in the order that the batch asked for. X2 follows the files it compares. The index comes last."""
    codes = sorted((str(code) for code in pending if code in DOCUMENT_GENERATORS), key=lambda code: code == "A-00")
    if "X2" in codes and (sources := [code for code in codes if code in COMPARED_DOCUMENTS]):
        codes.remove("X2")
        codes.insert(codes.index(sources[-1]) + 1, "X2")
    return codes


def _return_memory() -> None:
    """Give the memory of a finished document back, so the next one starts from a low level.

    Drawing files are cyclic objects and the C allocator keeps freed blocks. Both wait for a
    cleanup that may come only after the server passed its memory limit.
    """
    gc.collect()
    if sys.platform == "linux":
        with suppress(OSError, AttributeError):
            ctypes.CDLL(None).malloc_trim(0)


def _render_export(
    source: GeneratorInput, doc_code: str, export_id: uuid.UUID,
) -> tuple[Any, bytes, dict[str, Any]]:
    try:
        return _render_document(source, doc_code, export_id)
    finally:
        _return_memory()


def _render_document(
    source: GeneratorInput, doc_code: str, export_id: uuid.UUID,
) -> tuple[Any, bytes, dict[str, Any]]:
    generator_factory = DOCUMENT_GENERATORS.get(doc_code)
    if generator_factory is None:
        raise ValueError(f"Unknown document code: {doc_code}")
    generator = generator_factory()
    document = replace(
        source,
        export_id=export_id,
        document_contract=contract_payload_for_document(doc_code),
        house_manifest=bind_export_to_house_manifest(
            source.house_manifest, doc_code=doc_code, export_id=export_id,
        ),
    )
    with artifact_render_scope(document.design_source_time, export_id):
        result = asyncio.run(generator.generate(document))
    content = _export_content_bytes(getattr(result, "content", None))
    error = _export_content_integrity_error(
        content=content,
        generator_metadata=result.metadata,
        doc_code=doc_code,
        file_size_bytes=getattr(result, "file_size_bytes", None),
    )
    if error:
        raise ValueError(error)
    assert content is not None
    metadata = {
        "document_code": doc_code,
        "document_name": result.document_name,
        "issued_sheets": issued_sheets(content, result.file_format),
        **result.metadata,
        **_phase27_quality_metadata(
            generator_input=document,
            doc_code=doc_code,
            export_id=export_id,
            file_format=result.file_format,
            content=content,
            generator_metadata=result.metadata,
        ),
    }
    return result, content, metadata


def _new_batch(codes: Sequence[str]) -> dict[str, Any]:
    """Columns of a batch that waits for its first worker."""
    new_id = uuid.uuid4()
    return {
        "batch_id": new_id, "pending_batch_id": new_id, "status": "processing",
        "expires_at": func.now() + _EXPORT_LEASE,
        "failed_codes": [], "pending_codes": list(codes), "attempts": 0, "worker_id": None, "failure": None,
    }


class ExportService:
    """Service for generating and managing document exports."""

    async def queue_documents(self, db: AsyncSession, run_id: uuid.UUID) -> None:
        """Ask for every document of a new run in the transaction that completes it.

        The caller commits. The run and its request for documents are then saved together or not at
        all, so a server that stops right after the commit leaves a batch that recovery continues.
        """
        await db.execute(insert(ExportBatch).values(
            design_run_id=run_id, **_new_batch(_document_order())).on_conflict_do_nothing(
                index_elements=[ExportBatch.design_run_id]))

    async def claim_batch(
        self, db: AsyncSession, run_id: uuid.UUID, codes: Sequence[str] | None = None,
    ) -> tuple[uuid.UUID, bool]:
        """Ask for documents of a run. Return their batch and whether it still needs a worker.

        A run has one batch at a time. A request that meets a live batch joins it, so the same
        document is never made twice. A batch whose worker stopped keeps its finished files.
        """
        unknown = sorted(set(codes or ()) - DOCUMENT_GENERATORS.keys())
        if unknown:
            raise ValueError(f"Unknown document code: {', '.join(unknown)}")
        wanted = _document_order() if codes is None else list(dict.fromkeys(codes))
        fresh = _new_batch(wanted)
        created = await db.scalar(insert(ExportBatch).values(design_run_id=run_id, **fresh).on_conflict_do_nothing(
            index_elements=[ExportBatch.design_run_id]).returning(ExportBatch.batch_id))
        if created is not None:
            await db.commit()
            return created, True
        found = (await db.execute(select(
            ExportBatch, (ExportBatch.expires_at > func.now()).label("live"),
        ).where(ExportBatch.design_run_id == run_id).with_for_update().execution_options(
            populate_existing=True))).one_or_none()
        if found is None:
            raise RuntimeError("Export batch claim returned no attempt")
        row, live = found
        if row.status in {"completed", "failed"} and await self._is_under_review(db, run_id):
            # The check of a draft reads this batch. A new one would hide its files, or its failures.
            batch_id = row.batch_id
            await db.rollback()
            return batch_id, False
        # An older server leaves no list of its own, so its stopped batch starts again.
        tracked = row.pending_batch_id == row.batch_id
        if row.status != "processing" or not (live or (tracked and row.pending_codes)):
            for name, value in fresh.items():
                setattr(row, name, value)
            await db.commit()
            return fresh["batch_id"], True
        batch_id = row.batch_id
        if not tracked:
            # The older server that works on it makes every document.
            await db.rollback()
            return batch_id, False
        issued = set(await db.scalars(select(Export.export_metadata["document_code"].astext).where(
            Export.design_run_id == run_id, Export.export_metadata["batch_id"].astext == str(batch_id))))
        added = [code for code in wanted if code not in row.pending_codes and code not in issued]
        if added:
            row.pending_codes = [*row.pending_codes, *added]
            row.failed_codes = [code for code in row.failed_codes if code not in added]
        if codes is not None:
            urgent = [code for code in wanted if code != "A-00" and code in row.pending_codes]
            if urgent:
                rest = [code for code in row.pending_codes if code not in urgent and code != "A-00"]
                tail = ["A-00"] if "A-00" in row.pending_codes else []
                row.pending_codes = [*urgent, *rest, *tail]
        if not live:
            row.attempts, row.worker_id, row.expires_at = 0, None, func.now() + _EXPORT_LEASE
        await db.commit()
        return batch_id, not live

    async def _is_under_review(self, db: AsyncSession, run_id: uuid.UUID) -> bool:
        """Tell whether a draft is being checked against the finished batch of its run."""
        checked = await db.scalar(select(LayoutDraft.id).where(
            LayoutDraft.design_run_id == run_id, LayoutDraft.status == "checking").limit(1))
        return checked is not None and await self.batch_covers_run(db, run_id)

    async def open_batch(self, db: AsyncSession, batch_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID] | None:
        """Become the only worker of a waiting batch. Return its run and the new worker, or None.

        The attempt counts until the source is loaded, and again while a document is made. A server
        that stops while this batch only waits for the renderer says nothing about its documents.
        """
        worker_id = uuid.uuid4()
        opened = (await db.execute(update(ExportBatch).where(
            ExportBatch.batch_id == batch_id, unfinished_batch(),
            or_(ExportBatch.worker_id.is_(None), ExportBatch.expires_at <= func.now()),
        ).values(
            worker_id=worker_id, attempts=ExportBatch.attempts + 1, expires_at=func.now() + _EXPORT_LEASE,
        ).returning(ExportBatch.design_run_id, ExportBatch.attempts).execution_options(
            synchronize_session=False))).one_or_none()
        await db.commit()
        if opened is None:
            return None
        run_id, attempts = opened
        if attempts <= MAX_BATCH_ATTEMPTS:
            return run_id, worker_id
        row = await self._owned_batch(db, run_id, batch_id, worker_id)
        if row is None:
            await db.rollback()
            return None
        # The first waiting document was being made each time. One more try without it shows
        # whether the others can finish.
        waiting = _work_order(row.pending_codes)
        given_up = waiting[:1] if attempts == MAX_BATCH_ATTEMPTS + 1 else waiting
        logger.error("Export batch %s gave up %s after %d attempts", batch_id, given_up, attempts - 1)
        row.failed_codes, row.failure = [*row.failed_codes, *given_up], _STOPPED
        row.pending_codes = [code for code in waiting if code not in given_up]
        if not row.pending_codes:
            # The check of a draft counts its own attempts here, from zero.
            row.status, row.worker_id, row.attempts = "failed", None, 0
        ended = row.status == "failed"
        await db.commit()
        return None if ended else (run_id, worker_id)

    async def batch_covers_run(self, db: AsyncSession, run_id: uuid.UUID) -> bool:
        """Tell whether the last batch of a run ended after it tried every document."""
        row = (await db.execute(select(
            ExportBatch.batch_id, ExportBatch.status, ExportBatch.failed_codes,
        ).where(ExportBatch.design_run_id == run_id))).one_or_none()
        if row is None or row.status not in {"completed", "failed"}:
            return False
        issued = await db.scalars(select(Export.export_metadata["document_code"].astext).where(
            Export.design_run_id == run_id, Export.export_metadata["batch_id"].astext == str(row.batch_id)))
        return set(DOCUMENT_GENERATORS) <= {*issued, *row.failed_codes}

    async def _owned_batch(
        self, db: AsyncSession, run_id: uuid.UUID, batch_id: uuid.UUID, worker_id: uuid.UUID,
    ) -> ExportBatch | None:
        """Lock the batch while this worker still owns it."""
        return await db.scalar(select(ExportBatch).where(
            ExportBatch.design_run_id == run_id, ExportBatch.batch_id == batch_id,
            ExportBatch.worker_id == worker_id, ExportBatch.status == "processing",
        ).with_for_update().execution_options(populate_existing=True))

    async def _count_attempt(
        self, run_id: uuid.UUID, batch_id: uuid.UUID, worker_id: uuid.UUID, change: int,
    ) -> None:
        """Count one attempt, or take it back. A worker that lost its batch stops here.

        A database that does not answer says nothing about the document, so the work goes on.
        """
        try:
            async with asyncio.timeout(30), database._get_session_factory()() as db:
                counted = await db.scalar(update(ExportBatch).where(
                    ExportBatch.design_run_id == run_id, ExportBatch.batch_id == batch_id,
                    ExportBatch.worker_id == worker_id, ExportBatch.status == "processing",
                ).values(attempts=func.greatest(ExportBatch.attempts + change, 0)).returning(
                    ExportBatch.batch_id).execution_options(synchronize_session=False))
                await db.commit()
        except Exception as exc:
            logger.warning("An attempt of batch %s was not counted: %s", batch_id, type(exc).__name__)
            return
        if counted is None:
            raise BatchSupersededError("Export batch was superseded during rendering")

    async def _next_code(
        self, db: AsyncSession, run_id: uuid.UUID, batch_id: uuid.UUID, worker_id: uuid.UUID,
    ) -> str | None:
        """Return the next waiting document. End the batch in the same step when none is left."""
        row = await self._owned_batch(db, run_id, batch_id, worker_id)
        if row is None:
            await db.rollback()
            raise BatchSupersededError("Export batch was superseded during rendering")
        for code in _work_order(row.pending_codes):
            await db.rollback()
            return code
        row.status, row.pending_codes, row.worker_id = "failed" if row.failed_codes else "completed", [], None
        row.attempts = 0
        await db.commit()
        return None

    async def _settle_code(
        self, db: AsyncSession, run_id: uuid.UUID, batch_id: uuid.UUID, worker_id: uuid.UUID, doc_code: str,
        *, export: Export | None = None, error: str | None = None,
    ) -> None:
        """Save a file, or its failure, together with the progress. Only the owner can do it, and once."""
        row = await self._owned_batch(db, run_id, batch_id, worker_id)
        if row is None or doc_code not in row.pending_codes:
            await db.rollback()
            raise BatchSupersededError("Export batch was superseded during rendering")
        row.pending_codes = [code for code in row.pending_codes if code != doc_code]
        row.attempts = 0
        if export is not None:
            db.add(export)
        else:
            row.failed_codes = [*row.failed_codes, doc_code]
            row.failure = f"{doc_code}: {error}"[:500]
        await db.commit()

    async def hand_over(self, db: AsyncSession, batch_id: uuid.UUID, worker_id: uuid.UUID) -> bool:
        """Let another worker continue at once. Return False when the batch already ended."""
        released = await db.scalar(update(ExportBatch).where(
            ExportBatch.batch_id == batch_id, ExportBatch.worker_id == worker_id,
            ExportBatch.status == "processing",
        ).values(worker_id=None, expires_at=func.now() + _EXPORT_LEASE).returning(
            ExportBatch.batch_id).execution_options(synchronize_session=False))
        await db.commit()
        return released is not None

    async def _batch_index(
        self, db: AsyncSession, run_id: uuid.UUID, batch_id: uuid.UUID,
    ) -> tuple[tuple[tuple[str, str], ...], dict[str, Any]]:
        """List the files that the drawing index names, also when an earlier worker made them."""
        from app.services.package_bundles import _load_export_index

        issued = await _load_export_index(db, run_id, batch_id=batch_id)
        failed = await db.scalar(select(ExportBatch.failed_codes).where(ExportBatch.batch_id == batch_id))
        if not set(DOCUMENT_GENERATORS) - {"A-00"} <= {*issued, *(failed or [])}:
            # Only some documents were asked for. The index still covers everything this run issued.
            issued = await _load_export_index(db, run_id)
        await db.rollback()
        files = tuple(
            (code, issued[code].file_path.rsplit("/", 1)[-1])
            for code in _document_order() if code in issued and code != "A-00")
        return files + (("A-00", "A-00.pdf"),), {code: row.sheets for code, row in issued.items()}

    async def _files_for_comparison(
        self, db: AsyncSession, run_id: uuid.UUID, batch_id: uuid.UUID | None, made: dict[str, bytes],
    ) -> dict[str, bytes]:
        """The issued files that X2 compares. A file that was not issued or cannot be read is left out, never replaced."""
        from app.services.package_bundles import _load_export_index

        files = dict(made)
        if set(COMPARED_DOCUMENTS) <= set(files):
            return files
        issued = await _load_export_index(db, run_id, batch_id=batch_id) if batch_id is not None else {}
        failed = set(await db.scalar(select(ExportBatch.failed_codes).where(
            ExportBatch.batch_id == batch_id)) or ()) if batch_id is not None else set()
        earlier = await _load_export_index(db, run_id)
        for code in COMPARED_DOCUMENTS:
            row = issued.get(code) or (None if code in failed else earlier.get(code))
            if code in files or row is None:
                continue
            try:
                files[code] = (await self.download(db, row.id))[0]
            except (ExportNotFoundError, export_store.ExportStorageUnavailableError) as exc:
                logger.warning("X2 cannot open %s of run %s: %s", code, run_id, exc)
        return files

    async def _finish_batch(
        self, db: AsyncSession, run_id: uuid.UUID, batch_id: uuid.UUID,
        *, status: str, failed_codes: list[str],
    ) -> bool:
        finished = await db.scalar(update(ExportBatch).where(
            ExportBatch.design_run_id == run_id, ExportBatch.batch_id == batch_id,
            ExportBatch.status == "processing",
        ).values(
            status=status, failed_codes=failed_codes, pending_codes=[], worker_id=None, attempts=0,
        ).returning(ExportBatch.batch_id))
        return finished is not None

    async def fail_batch(
        self, db: AsyncSession, run_id: uuid.UUID, batch_id: uuid.UUID, *,
        worker_id: uuid.UUID | None = None, reason: str | None = None,
    ) -> None:
        """End a batch that cannot continue. A worker that lost the batch changes nothing."""
        owner = () if worker_id is None else (ExportBatch.worker_id == worker_id,)
        await db.execute(update(ExportBatch).where(
            ExportBatch.design_run_id == run_id, ExportBatch.batch_id == batch_id,
            ExportBatch.status == "processing", *owner,
        ).values(
            status="failed", pending_codes=[], worker_id=None, attempts=0,
            failure=reason[:500] if reason else None,
        ).execution_options(synchronize_session=False))
        await db.commit()

    async def current_batch(self, db: AsyncSession, run_id: uuid.UUID) -> dict[str, Any] | None:
        """Name the batch of a run, for a reader that did not start it."""
        row = (await db.execute(select(
            ExportBatch.batch_id, ExportBatch.pending_codes, ExportBatch.failed_codes,
            (ExportBatch.pending_batch_id == ExportBatch.batch_id).label("tracked"),
        ).where(ExportBatch.design_run_id == run_id))).one_or_none()
        if row is None:
            return None
        status = await self.batch_status(db, run_id, row.batch_id)
        if status is None:  # Another request replaced the batch between the two reads.
            return None
        issued = set(await db.scalars(select(Export.export_metadata["document_code"].astext).where(
            Export.design_run_id == run_id, Export.export_metadata["batch_id"].astext == str(row.batch_id))))
        # The older server makes every document and keeps no list.
        codes = issued.union(row.pending_codes, row.failed_codes) if row.tracked else set(DOCUMENT_GENERATORS)
        return {**status, "document_count": len(codes)}

    async def batch_status(
        self, db: AsyncSession, run_id: uuid.UUID, batch_id: uuid.UUID,
    ) -> dict[str, Any] | None:
        row = (await db.execute(select(
            ExportBatch.status, ExportBatch.failed_codes, ExportBatch.failure,
            (ExportBatch.expires_at <= func.now()).label("expired"),
            (ExportBatch.pending_batch_id == ExportBatch.batch_id).label("tracked"),
            func.coalesce(unfinished_batch(), False).label("resumable"),
        ).where(ExportBatch.design_run_id == run_id, ExportBatch.batch_id == batch_id))).one_or_none()
        if row is None:
            return None
        stopped = row.status == "processing" and row.expired
        return {
            "batch_id": str(batch_id),
            # A stopped batch that knows what is left continues with the next worker.
            "status": "expired" if stopped and not row.resumable else row.status,
            "failed_codes": row.failed_codes,
            "reason": row.failure if row.tracked else None,
            "needs_worker": stopped and row.resumable,
        }

    async def _load_generation_data(
        self,
        db: AsyncSession,
        design_run_id: uuid.UUID,
        *,
        authorized_run: DesignRun | None = None,
    ) -> tuple[
        DesignRun,
        Any,
        Sequence[Any],
        Sequence[CalcResult],
        Sequence[BOQItem],
        dict[str, Any],
        int,
    ]:
        """Load all data needed for generation in one pass.

        Returns:
            Tuple of (design_run, project, rooms_with_floors, calc_results, boq_items, geom_data, spec_version).
        """
        from app.models.bim_core import Project, ProjectSpec

        # The BOQ endpoint already holds the frozen run from its scoped access check.
        design_run: DesignRun | None
        if authorized_run is not None:
            if authorized_run.id != design_run_id:
                raise ValueError("Mismatched design run")
            design_run = authorized_run
        else:
            stmt = select(DesignRun).where(DesignRun.id == design_run_id).options(
                load_only(
                    DesignRun.id, DesignRun.project_id, DesignRun.spec_id, DesignRun.status,
                    DesignRun.input_snapshot, DesignRun.created_at, DesignRun.finished_at,
                    raiseload=True,
                )
            )
            result = await db.execute(stmt)
            design_run = result.scalars().first()
        if design_run is None:
            raise ValueError(f"DesignRun {design_run_id} not found")
        if design_run.status != "completed":
            raise ValueError(
                f"DesignRun {design_run.id} is {design_run.status}; "
                "exports require a completed run"
            )

        # Load project
        project_stmt = select(Project).where(Project.id == design_run.project_id)
        project_result = await db.execute(project_stmt)
        project = project_result.scalars().first()
        if project is None:
            raise ValueError(f"Project {design_run.project_id} not found")
        if design_run.spec_id is None:
            raise ValueError(
                f"DesignRun {design_run.id} has no spec_id; source lineage cannot be verified"
            )

        # Read only identity metadata. Never use latest, spec_json or live geometry.
        version = await db.scalar(
            select(ProjectSpec.version).where(
                ProjectSpec.id == design_run.spec_id,
                ProjectSpec.project_id == design_run.project_id,
            )
        )
        spec_version = verified_spec_version(design_run.input_snapshot or {}, version)

        # Exports are reproducible run artifacts. Mutable spec rows are never a
        # fallback for a completed run.
        try:
            run_geometry_snapshot = load_architecture_geometry_snapshot(
                design_run.input_snapshot,
                project_id=design_run.project_id,
                spec_id=design_run.spec_id,
                design_run_id=design_run.id,
            )
        except ValueError as exc:
            raise ValueError(
                f"DesignRun {design_run.id} has invalid architecture snapshot: {exc}"
            ) from exc
        if run_geometry_snapshot is None:
            raise ValueError(
                f"DesignRun {design_run.id} has no immutable architecture snapshot; "
                "create a new design run before generating exports"
            )

        rooms = list(run_geometry_snapshot.rooms)
        floors = list(run_geometry_snapshot.floors)

        # Enrich rooms with floor info
        floor_map = {f.id: f for f in floors}
        for r in rooms:
            if r.floor_id not in floor_map:
                raise ValueError(
                    f"Room {r.id} references a floor outside design-run spec {design_run.spec_id}"
                )
            floor = floor_map[r.floor_id]
            r._floor_name = floor.name  # type: ignore[attr-defined]
            r._floor_number = floor.floor_number  # type: ignore[attr-defined]
            r._floor_status = floor.status  # type: ignore[attr-defined]
            r._floor_level_z_m = floor.level_z_m  # type: ignore[attr-defined]
            r._floor_slab_thickness_m = floor.slab_thickness_m  # type: ignore[attr-defined]
            r._floor_source_spec_id = floor.source_spec_id  # type: ignore[attr-defined]

        # Load calc results and BOQ (eagerly load quantity_traces)
        calc_results = await get_calc_results_for_run(db, design_run_id)
        from sqlalchemy import select as _select
        from app.models.run_results import BOQItem as _BOQItem

        _stmt = (
            _select(_BOQItem)
            .where(_BOQItem.design_run_id == design_run_id)
            .options(selectinload(_BOQItem.quantity_traces))
            .order_by(_BOQItem.discipline, _BOQItem.created_at)
        )
        _result = await db.execute(_stmt)
        boq_items = _result.scalars().all()

        # Load all geometry/layout tables for DXF Composition
        from app.models.geometry_runtime import (
            ElectricalDevicePlacement,
            PlumbingFixturePlacement,
            PipeRoute,
            RouteVertex,
        )

        geom_data: dict[str, list[Any]] = {
            "room_boundary_vertices": [],
            "wall_segments": [],
            "openings": [],
            "electrical_device_placements": [],
            "electrical_circuits": [],
            "plumbing_fixture_placements": [],
            "pipe_routes": [],
            "plumbing_segments": [],
            "site_boundary_vertices": [],
            "roof_planes": [],
            "roof_plane_boundary_vertices": [],
            "structural_grids": [],
            "columns": [],
            "footings": [],
            "grade_beams": [],
            "section_lines": [],
            "stair_shafts": [],
            "riser_zones": [],
            "route_vertices": [],
        }

        geom_data["room_boundary_vertices"] = run_geometry_snapshot.boundaries
        geom_data["wall_segments"] = run_geometry_snapshot.walls
        geom_data["openings"] = run_geometry_snapshot.openings
        for key, rows in run_geometry_snapshot.ancillary_geometry.items():
            geom_data[key] = list(rows)

        from app.models.discipline import ElectricalCircuit, PlumbingSegment

        geom_data["electrical_circuits"] = await _load_geometry_rows(
            db,
            ElectricalCircuit,
            design_run,
            ElectricalCircuit.circuit_label,
        )

        geom_data["electrical_device_placements"] = await _load_geometry_rows(
            db, ElectricalDevicePlacement, design_run
        )
        geom_data["plumbing_fixture_placements"] = await _load_geometry_rows(
            db, PlumbingFixturePlacement, design_run
        )
        geom_data["pipe_routes"] = await _load_geometry_rows(db, PipeRoute, design_run)

        res_ps = await db.execute(
            select(PlumbingSegment).where(
                PlumbingSegment.design_run_id == design_run.id
            )
        )
        geom_data["plumbing_segments"] = list(res_ps.scalars().all())

        geom_data["route_vertices"] = await _load_child_geometry_rows(
            db,
            RouteVertex,
            RouteVertex.pipe_route_id,
            geom_data["pipe_routes"],
            RouteVertex.pipe_route_id,
            RouteVertex.vertex_order,
        )

        return design_run, project, rooms, calc_results, boq_items, geom_data, spec_version

    async def _refuse_lost_source_rows(
        self, db: AsyncSession, run_id: uuid.UUID,
        calc_results: Sequence[CalcResult], boq_items: Sequence[BOQItem], geom_data: dict[str, Any],
    ) -> None:
        """Check every new export, including draft review, without changing access to issued files."""
        recorded = (await db.execute(select(
            DesignRun.result_summary["calc_result_count"].label("calc_count"),
            DesignRun.result_summary["boq_priced_row_count"].label("priced_count"),
            DesignRun.result_summary["mep_materialized"].label("mep_counts"),
        ).where(DesignRun.id == run_id))).one_or_none()
        if recorded is None:
            # The run disappeared between loading its sources and checking its summary.
            raise ValueError(f"DesignRun {run_id} not found")
        lost = _lost_source_rows(
            recorded.calc_count, recorded.priced_count, recorded.mep_counts, calc_results, boq_items, geom_data,
        )
        if lost:
            raise ValueError(
                f"RUN_SOURCE_ROWS_LOST: DesignRun {run_id} no longer has all of its saved rows "
                f"({', '.join(lost)}). A new file would be incomplete. Use the files already issued for this run."
            )

    async def generate_all(
        self,
        db: AsyncSession,
        design_run_id: uuid.UUID,
        *,
        batch_id: uuid.UUID | None = None,
        release_read_transaction: bool = False,
        worker_id: uuid.UUID | None = None,
        deadline: float | None = None,
    ) -> list[dict[str, Any]]:
        """Render a run off the API event loop and persist one coherent batch.

        With a worker from ``open_batch`` only the waiting documents are made. At the event loop
        time ``deadline`` the worker stops between two documents and leaves the rest waiting.
        """
        batch_id = batch_id or uuid.uuid4()
        # A server that dies here stops renewing, and the batch can be started again soon after.
        async with renewed(update(ExportBatch).where(
            ExportBatch.design_run_id == design_run_id, ExportBatch.batch_id == batch_id,
            ExportBatch.status == "processing",
            *(() if worker_id is None else (ExportBatch.worker_id == worker_id,)),
        ).values(expires_at=func.now() + _EXPORT_LEASE)):
            return await self._render_batch(
                db, design_run_id, batch_id=batch_id, release_read_transaction=release_read_transaction,
                worker_id=worker_id, deadline=deadline)

    async def _render_batch(
        self,
        db: AsyncSession,
        design_run_id: uuid.UUID,
        *,
        batch_id: uuid.UUID,
        release_read_transaction: bool,
        worker_id: uuid.UUID | None = None,
        deadline: float | None = None,
    ) -> list[dict[str, Any]]:
        mark = asyncio.get_running_loop().time()
        loaded = await self._load_generation_data(db, design_run_id)
        await self._refuse_lost_source_rows(db, design_run_id, loaded[3], loaded[4], loaded[5])
        load_seconds = asyncio.get_running_loop().time() - mark
        project_id = loaded[0].project_id
        source = _build_generator_input(*loaded)
        if release_read_transaction:
            # The background entrypoint owns this read-only transaction.
            await db.rollback()

        loop = asyncio.get_running_loop()
        if worker_id is not None:
            await self._count_attempt(design_run_id, batch_id, worker_id, -1)

        def render(doc_code: str, export_id: uuid.UUID) -> Any:
            """Run in the render thread, so the attempt counts only once this document has its turn."""
            if worker_id is not None:
                asyncio.run_coroutine_threadsafe(
                    self._count_attempt(design_run_id, batch_id, worker_id, 1), loop).result(60)
            return _render_export(source, doc_code, export_id)

        errors: list[dict[str, Any]] = []
        exports: list[Export] = []
        issued_index_files: list[tuple[str, str]] = []
        compared: dict[str, bytes] = {}
        export_summaries: list[dict[str, Any]] = []
        # Streaming per-file commits make the first exports usable within seconds.
        ordered_codes = _document_order()
        cancelled = False
        unclaimed = iter(ordered_codes)
        while True:
            if worker_id is None:
                doc_code = next(unclaimed, None)
            elif deadline is not None and loop.time() >= deadline and (exports or errors):
                break
            else:
                doc_code = await self._next_code(db, design_run_id, batch_id, worker_id)
            if doc_code is None:
                break
            if release_read_transaction:
                project_status = await db.scalar(
                    select(Project.status).where(Project.id == project_id)
                )
                await db.rollback()
                if project_status is None or project_status == "archived":
                    logger.info(
                        "Stopping background export batch=%s for archived/missing project %s before %s",
                        batch_id,
                        project_id,
                        doc_code,
                    )
                    await self._finish_batch(
                        db,
                        design_run_id,
                        batch_id,
                        status="cancelled",
                        failed_codes=[row["document_code"] for row in errors],
                    )
                    await db.commit()
                    cancelled = True
                    break
            if doc_code == "A-00":
                source.drawing_index_files = tuple(issued_index_files) + (("A-00", "A-00.pdf"),)
                source.drawing_index_sheets = {
                    row["document_code"]: row["metadata"].get("issued_sheets") for row in export_summaries
                }
                if worker_id is not None:
                    source.drawing_index_files, source.drawing_index_sheets = await self._batch_index(
                        db, design_run_id, batch_id)
            if doc_code == "X2":
                source.issued_files = dict(compared)
                if worker_id is not None:
                    source.issued_files = await self._files_for_comparison(db, design_run_id, batch_id, compared)
                    await db.rollback()
            export_id = uuid.uuid4()
            started = loop.time()
            try:
                result, content, metadata = await loop.run_in_executor(
                    _RENDER_EXECUTOR, render, doc_code, export_id,
                )
            except BatchSupersededError:
                raise
            except Exception as exc:
                logger.error("Failed to generate %s for batch %s: %s", doc_code, batch_id, exc)
                errors.append({"document_code": doc_code, "status": "error", "error": str(exc)})
                if worker_id is not None:
                    await self._settle_code(
                        db, design_run_id, batch_id, worker_id, doc_code, error=str(exc) or type(exc).__name__)
                continue
            logger.info("Render %s batch=%s elapsed=%.3fs", doc_code, batch_id, loop.time() - started)
            file_name = f"{doc_code}.{result.file_format}"
            export_metadata = {**metadata, "batch_id": str(batch_id)}
            stored_content: bytes | None = content
            r2_mode = export_store.should_write_r2(doc_code, result.file_format)
            if r2_mode is not None:
                backend = "r2" if r2_mode == "r2_primary" else "dual"
                mime = _export_mime_type(result.file_format)
                storage_meta = await loop.run_in_executor(
                    _RENDER_EXECUTOR,
                    partial(
                        export_store.write_document,
                        project_id=project_id,
                        design_run_id=design_run_id,
                        export_id=export_id,
                        spec_version=source.spec_version,
                        document_code=str(export_metadata["document_code"]),
                        file_format=result.file_format,
                        content=content,
                        content_type=mime,
                        backend=backend,
                    ),
                )
                if storage_meta is not None:
                    export_metadata[export_store.STORAGE_METADATA_KEY] = storage_meta
                    if r2_mode == "r2_primary":
                        stored_content = None
                elif r2_mode == "r2_primary":
                    logger.error(
                        "R2 primary write failed for %s batch=%s; withholding unverified export",
                        doc_code,
                        batch_id,
                    )
                    errors.append(
                        {
                            "document_code": doc_code,
                            "status": "error",
                            "error": "Object storage write verification failed",
                        }
                    )
                    if worker_id is not None:
                        await self._settle_code(
                            db, design_run_id, batch_id, worker_id, doc_code,
                            error="Object storage write verification failed")
                    continue
            export_row = Export(
                id=export_id,
                project_id=project_id,
                design_run_id=design_run_id,
                format=result.file_format,
                file_path=f"exports/{design_run_id}/{file_name}",
                file_size_bytes=len(content),
                content=stored_content,
                export_metadata=export_metadata,
            )
            if worker_id is not None:
                await self._settle_code(db, design_run_id, batch_id, worker_id, doc_code, export=export_row)
            exports.append(export_row)
            if doc_code in COMPARED_DOCUMENTS:
                compared[doc_code] = content
            elif doc_code == "X2":
                compared, source.issued_files = {}, {}
            if doc_code != "A-00":
                issued_index_files.append((str(export_metadata["document_code"]), file_name))
            export_summaries.append(
                {
                    "id": str(export_id),
                    "document_code": export_metadata["document_code"],
                    "document_name": export_metadata["document_name"],
                    "file_format": result.file_format,
                    "file_size_bytes": len(content),
                    "metadata": export_store.sanitize_public_export_metadata(export_metadata),
                    "status": "ok",
                }
            )
            if release_read_transaction and worker_id is None:
                db.add(export_row)
                await db.commit()

        # Keep the database connection free while queued or rendering.
        started = loop.time()
        if not cancelled and worker_id is None:
            if release_read_transaction:
                if not await self._finish_batch(
                    db, design_run_id, batch_id, status="failed" if errors else "completed",
                    failed_codes=[row["document_code"] for row in errors],
                ):
                    raise RuntimeError("Export batch was superseded during rendering")
                await db.commit()
            else:
                db.add_all(exports)
                await db.flush()
                await db.commit()
        logger.info(
            "Generated %d/%d documents for run %s batch=%s load=%.3fs write=%.3fs",
            len(exports), len(DOCUMENT_GENERATORS), design_run_id, batch_id, load_seconds,
            loop.time() - started,
        )
        return errors + export_summaries

    async def render_package_index(
        self, db: AsyncSession, run_id: uuid.UUID, export_id: uuid.UUID,
        files: tuple[tuple[str, str], ...],
    ) -> bytes:
        """Issue the drawing index for these package members using the frozen Run."""
        source = _build_generator_input(*await self._load_generation_data(db, run_id))
        from app.services.package_bundles import _load_export_index

        source.drawing_index_files = files
        source.drawing_index_sheets = {
            code: row.sheets for code, row in (await _load_export_index(db, run_id)).items()
        }
        _, content, _ = await asyncio.get_running_loop().run_in_executor(
            _RENDER_EXECUTOR, _render_export, source, "A-00", export_id,
        )
        return content

    async def generate_one(
        self,
        db: AsyncSession,
        design_run_id: uuid.UUID,
        doc_code: str,
    ) -> dict[str, Any]:
        """Generate a single document type.

        Args:
            db: Database session.
            design_run_id: Design run UUID.
            doc_code: Document code (e.g. "BOQ-ARCH", "SLD", "FLR-PLAN-DXF").

        Returns:
            Export metadata dict with id, document_code, file_format, etc.
        """
        if doc_code not in DOCUMENT_GENERATORS:
            raise ValueError(
                f"Unknown document code: {doc_code}. "
                f"Available: {list(DOCUMENT_GENERATORS.keys())}"
            )

        # Load all data using shared helper
        (
            design_run,
            project,
            rooms,
            calc_results,
            boq_items,
            geom_data,
            spec_version,
        ) = await self._load_generation_data(
            db,
            design_run_id,
        )
        await self._refuse_lost_source_rows(db, design_run_id, calc_results, boq_items, geom_data)

        # Build input
        generator_input = _build_generator_input(
            design_run,
            project,
            rooms,
            calc_results,
            boq_items,
            geom_data,
            spec_version,
        )

        if doc_code == "A-00":
            from app.services.package_bundles import _load_export_index

            issued = await _load_export_index(db, design_run_id)
            generator_input.drawing_index_files = tuple(
                (code, row.file_path.rsplit("/", 1)[-1]) for code, row in sorted(issued.items())
                if code != "A-00"
            ) + (("A-00", "A-00.pdf"),)
            generator_input.drawing_index_sheets = {code: row.sheets for code, row in issued.items()}

        project_id, run_id = design_run.project_id, design_run.id
        if doc_code == "X2":
            generator_input.issued_files = await self._files_for_comparison(db, run_id, None, {})
        # A drawing can take minutes. The database closes a transaction that stays idle for five,
        # and the finished file would be lost.
        await db.commit()
        export_id = uuid.uuid4()
        gen_result, content_bytes, metadata = await asyncio.get_running_loop().run_in_executor(
            _RENDER_EXECUTOR, _render_export, generator_input, doc_code, export_id,
        )
        stored_content: bytes | None = content_bytes
        r2_mode = export_store.should_write_r2(doc_code, gen_result.file_format)
        if r2_mode is not None:
            backend = "r2" if r2_mode == "r2_primary" else "dual"
            mime = _export_mime_type(gen_result.file_format)
            storage_meta = await asyncio.get_running_loop().run_in_executor(
                _RENDER_EXECUTOR,
                partial(
                    export_store.write_document,
                    project_id=project_id,
                    design_run_id=run_id,
                    export_id=export_id,
                    spec_version=spec_version,
                    document_code=doc_code,
                    file_format=gen_result.file_format,
                    content=content_bytes,
                    content_type=mime,
                    backend=backend,
                ),
            )
            if storage_meta is not None:
                metadata = {**metadata, export_store.STORAGE_METADATA_KEY: storage_meta}
                if r2_mode == "r2_primary":
                    stored_content = None
            elif r2_mode == "r2_primary":
                raise export_store.ExportStorageUnavailableError(
                    f"R2 primary write failed for {doc_code}; export not committed"
                )
        export = Export(
            id=export_id,
            project_id=project_id,
            design_run_id=run_id,
            format=gen_result.file_format,
            file_path=f"exports/{design_run_id}/{doc_code}.{gen_result.file_format}",
            file_size_bytes=len(content_bytes),
            content=stored_content,
            export_metadata=metadata,
        )
        db.add(export)
        await db.commit()
        await db.refresh(export, attribute_names=["exported_at", "project_id", "design_run_id"])

        logger.info(
            "Generated %s for run %s: %d bytes",
            doc_code,
            design_run_id,
            len(content_bytes),
        )

        return {
            "id": str(export_id),
            "project_id": str(export.project_id),
            "design_run_id": str(export.design_run_id),
            "document_code": doc_code,
            "document_name": gen_result.document_name,
            "file_format": gen_result.file_format,
            "file_size_bytes": len(content_bytes),
            "exported_at": export.exported_at.isoformat() if export.exported_at else "",
            "metadata": export_store.sanitize_public_export_metadata(metadata),
            "status": "ok",
        }

    async def list_exports(
        self,
        db: AsyncSession,
        design_run_id: uuid.UUID,
        *,
        batch_id: uuid.UUID | None = None,
    ) -> list[dict[str, Any]]:
        """List all exports for a design run without transferring BYTEA payloads."""
        stmt = (
            select(
                Export.id,
                Export.project_id,
                Export.format,
                Export.file_size_bytes,
                # Polls need the status labels and storage check only. Preserve defaults
                # for absent legacy keys without fetching the full generator trace.
                func.jsonb_build_object(
                    "document_code", func.coalesce(
                        Export.export_metadata["document_code"], func.to_jsonb(Export.format),
                    ),
                    "document_name", func.coalesce(
                        Export.export_metadata["document_name"], func.to_jsonb(literal("")),
                    ),
                    "batch_id", Export.export_metadata["batch_id"],
                    export_store.STORAGE_METADATA_KEY, Export.export_metadata[export_store.STORAGE_METADATA_KEY],
                ).label("export_metadata"),
                Export.exported_at,
                func.octet_length(Export.content).label("content_length"),
            )
            .where(Export.design_run_id == design_run_id)
            .order_by(Export.exported_at)
        )
        if batch_id is not None:
            stmt = stmt.where(Export.export_metadata["batch_id"].astext == str(batch_id))
        result = await db.execute(stmt)
        exports = result.all()

        rows: list[dict[str, Any]] = []
        for e in exports:
            metadata = e.export_metadata or {}
            doc_code = str(metadata.get("document_code", e.format))
            content_length = (
                int(e.content_length) if e.content_length is not None else None
            )
            storage_ref = export_store.DocumentRef.from_storage_metadata(
                metadata.get(export_store.STORAGE_METADATA_KEY),
                expected_export_id=e.id,
                expected_design_run_id=design_run_id,
                expected_project_id=getattr(e, "project_id", ""),
                expected_format=e.format,
                expected_size_bytes=e.file_size_bytes,
                min_bytes=MIN_EXPORT_CONTENT_BYTES,
            )
            if content_length is None and storage_ref is not None:
                content_length = storage_ref.size_bytes
            error = _export_content_length_integrity_error(
                content_length=content_length,
                doc_code=doc_code,
                export_id=e.id,
                file_size_bytes=e.file_size_bytes,
            )
            if error:
                logger.warning("Ignoring invalid export content: %s", error)
                continue
            assert content_length is not None
            rows.append(
                {
                    "id": str(e.id),
                    "document_code": doc_code,
                    "document_name": metadata.get("document_name", ""),
                    "file_format": e.format,
                    "file_size_bytes": content_length,
                    "batch_id": metadata.get("batch_id"),
                    "exported_at": e.exported_at.isoformat() if e.exported_at else "",
                }
            )
        return rows

    async def download(
        self,
        db: AsyncSession,
        export_id: uuid.UUID,
    ) -> tuple[bytes, str, str]:
        """Download an export file from R2 (without reading DB BYTEA) or legacy DB storage."""
        if export_store.configured():
            meta_stmt = select(
                Export.project_id,
                Export.design_run_id,
                Export.format,
                Export.file_size_bytes,
                Export.export_metadata["document_code"].astext.label("document_code"),
                Export.export_metadata[export_store.STORAGE_METADATA_KEY].label("storage"),
            ).where(Export.id == export_id)
            meta_row = (await db.execute(meta_stmt)).first()
            if meta_row is None:
                raise ExportNotFoundError(f"Export {export_id} not found")
            storage_dict = meta_row.storage if isinstance(meta_row.storage, dict) else None
            storage_ref = export_store.DocumentRef.from_storage_metadata(
                storage_dict,
                expected_export_id=export_id,
                expected_design_run_id=meta_row.design_run_id,
                expected_project_id=meta_row.project_id,
                expected_format=meta_row.format,
                expected_size_bytes=meta_row.file_size_bytes,
                min_bytes=MIN_EXPORT_CONTENT_BYTES,
            )
            if storage_ref is not None:
                loop = asyncio.get_running_loop()
                try:
                    content = await loop.run_in_executor(_RENDER_EXECUTOR, export_store.read_document, storage_ref)
                except export_store.ExportStorageUnavailableError:
                    if storage_dict and storage_dict.get("backend") == "dual":
                        fallback = await db.scalar(select(Export.content).where(Export.id == export_id))
                        verified = export_store.verify_fallback_copy(fallback, storage_ref)
                        if verified is not None:
                            return (
                                verified,
                                f"{meta_row.document_code or 'export'}.{meta_row.format}",
                                _export_mime_type(meta_row.format),
                            )
                    raise
                if content is None:
                    if storage_dict and storage_dict.get("backend") == "dual":
                        fallback = await db.scalar(select(Export.content).where(Export.id == export_id))
                        verified = export_store.verify_fallback_copy(fallback, storage_ref)
                        if verified is not None:
                            return (
                                verified,
                                f"{meta_row.document_code or 'export'}.{meta_row.format}",
                                _export_mime_type(meta_row.format),
                            )
                    raise ExportNotFoundError(
                        f"Export {export_id} object missing or failed SHA-256 verification"
                    )
                return (
                    content,
                    f"{meta_row.document_code or 'export'}.{meta_row.format}",
                    _export_mime_type(meta_row.format),
                )
            if storage_dict is not None:
                raise ExportNotFoundError(
                    f"Export {export_id} storage record is incomplete or unverified"
                )

        stmt = select(
            Export.format, Export.file_size_bytes, Export.content,
            Export.export_metadata["document_code"].astext.label("document_code"),
        ).where(Export.id == export_id)
        export = (await db.execute(stmt)).first()
        if export is None:
            raise ExportNotFoundError(f"Export {export_id} not found")

        content = _export_content_bytes(export.content)
        error = _export_content_integrity_error(
            content=content, doc_code=export.document_code or export.format,
            export_id=export_id, file_size_bytes=export.file_size_bytes,
        )
        if error or content is None:
            logger.warning("Ignoring invalid export content: %s", error)
            raise ExportNotFoundError(
                f"Export {export_id} content not available, empty, or corrupt"
            )

        mime = _export_mime_type(export.format)
        filename = f"{export.document_code or 'export'}.{export.format}"

        return content, filename, mime


def _export_mime_type(file_format: str) -> str:
    mime_map: dict[str, str] = {
        "pdf": "application/pdf",
        "dxf": "application/dxf",
        "ifc": "application/x-step",
        "zip": "application/zip",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "lsp": "text/plain",
    }
    return mime_map.get(file_format, "application/octet-stream")
