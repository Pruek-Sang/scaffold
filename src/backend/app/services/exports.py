"""
Export Service — Document Generation Pipeline
===============================================
Orchestrates document generation for all document types, persists export
records to the `bim.exports` table, and provides download capabilities.

Phase 7B-lite changes:
  - Removed ExportStorage (in-memory dict) in favour of BYTEA column on
    bim.exports.content.
  - generate_all() now loads data once and runs all 16 generators in
    parallel via asyncio.gather(return_exceptions=True).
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
import logging
import uuid
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.drawing_export import Export
from app.models.run_results import BOQItem, CalcResult, DesignRun
from app.services.generators import (
    GeneratorInput,
    generate_arch_boq,
    generate_elec_boq,
    generate_san_boq,
    generate_concrete_boq,
    generate_door_window_boq,
    OwnerSummaryGenerator,
    ScheduleGenerator,
    StructuralCalcGenerator,
    PumpCalcGenerator,
    SLDGenerator,
    FloorPlanPDFGenerator,
    DXFGenerator,
    PipeLayoutGenerator,
    AutoLISPGenerator,
    SectionGenerator,
    RoofPlanGenerator,
    FoundationPlanGenerator,
    SitePlanGenerator,
    ValidationReportGenerator,
)
from app.services.design_runs import get_calc_results_for_run

logger = logging.getLogger("scaffold.services.exports")

# ── Document registry: all available generators ────────────────────────────


class _BOQFnAdapter:
    """Adapter wrapping a free async BOQ generator function into a BaseGenerator-compatible interface.

    The BOQ generator functions (generate_arch_boq, etc.) are plain async functions
    that take GeneratorInput and return GeneratorResult — they are NOT instances
    of BaseGenerator. This adapter provides the .generate() method and metadata
    so the ExportService pipeline can call gen.generate(input) uniformly.
    """

    def __init__(self, fn: Any, doc_code: str, doc_name: str, fmt: str = "xlsx") -> None:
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
    "BOQ-ARCH": lambda: _BOQFnAdapter(generate_arch_boq, "BOQ-ARCH", "BOQ สถาปัตยกรรม (Architecture)"),
    "BOQ-ELEC": lambda: _BOQFnAdapter(generate_elec_boq, "BOQ-ELEC", "BOQ ไฟฟ้า (Electrical)"),
    "BOQ-SAN": lambda: _BOQFnAdapter(generate_san_boq, "BOQ-SAN", "BOQ สุขาภิบาล (Sanitary)"),
    "BOQ-CONC": lambda: _BOQFnAdapter(generate_concrete_boq, "BOQ-CONC", "BOQ คอนกรีต/โครงสร้าง (Concrete/Structure)"),
    "BOQ-DW": lambda: _BOQFnAdapter(generate_door_window_boq, "BOQ-DW", "BOQ ประตู-หน้าต่าง (Door/Window)"),
    # Schedule documents
    "LOAD-SCHEDULE": lambda: ScheduleGenerator("LOAD-SCHEDULE"),
    "FIXTURE-SCHEDULE": lambda: ScheduleGenerator("FIXTURE-SCHEDULE"),
    "REBAR-SCHEDULE": lambda: ScheduleGenerator("REBAR-SCHEDULE"),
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
    "AUTOLISP": lambda: AutoLISPGenerator(),
    # Construction document generators (Phase 7C)
    "A6": lambda: SectionGenerator(),
    "A7": lambda: RoofPlanGenerator(),
    "C4": lambda: FoundationPlanGenerator(),
    "X3": lambda: SitePlanGenerator(),
    # Validation report
    "X2": lambda: ValidationReportGenerator(),
}


class ExportNotFoundError(Exception):
    """Raised when the requested export is not found."""
    pass


def _build_generator_input(
    design_run: DesignRun,
    project: Any,
    rooms: Sequence[Any],
    calc_results: Sequence[CalcResult],
    boq_items: Sequence[BOQItem],
) -> GeneratorInput:
    """Build a GeneratorInput from database objects."""
    calc_results_dict: dict[str, Any] = {}
    for cr in calc_results:
        calc_results_dict[cr.discipline] = cr.output_data

    boq_items_list: list[dict[str, Any]] = []
    for b in boq_items:
        item: dict[str, Any] = {
            "discipline": b.discipline,
            "section": b.section or "",
            "description": b.description,
            "quantity": b.quantity,
            "unit": b.unit,
            "unit_price_thb": b.unit_price_thb,
            "total_price_thb": b.total_price_thb,
        }
        # Include quantity traceability if available (relationship may be lazy-loaded)
        if hasattr(b, "quantity_traces") and b.quantity_traces:
            item["quantity_trace"] = {
                str(qt.room_id): qt.quantity
                for qt in b.quantity_traces
            }
        boq_items_list.append(item)

    rooms_list: list[dict[str, Any]] = [
        {
            "id": r.id,
            "name": r.name,
            "type": r.room_type,
            "room_type": r.room_type,
            "width_m": float(r.width_m) if r.width_m else 3.0,
            "length_m": float(r.length_m) if r.length_m else 4.0,
            "area_m2": (
                float(r.area_sqm)
                if getattr(r, "area_sqm", None)
                else (
                    (float(r.width_m) if r.width_m else 3.0)
                    * (float(r.length_m) if r.length_m else 4.0)
                )
            ),
            "floor_id": r.floor_id,
            "floor_name": (
                str(getattr(r, "_floor_name", "") or "")
                or f"Floor {getattr(r, '_floor_number', 1) or 1}"
            ),
            "floor_number": int(getattr(r, "_floor_number", 1) or 1),
        }
        for r in rooms
    ]

    spec_json: dict[str, Any] = {}
    if hasattr(design_run, "input_snapshot") and design_run.input_snapshot:
        spec_json = design_run.input_snapshot
    elif hasattr(design_run, "spec_json"):
        spec_json = design_run.spec_json

    return GeneratorInput(
        project_id=project.id if hasattr(project, "id") else design_run.project_id,
        project_name=project.name if hasattr(project, "name") else "",
        project_code=project.code if hasattr(project, "code") else "",
        design_run_id=design_run.id,
        spec_version=spec_json.get("version", 1),
        rooms=rooms_list,
        calc_results=calc_results_dict,
        boq_items=boq_items_list,
        has_solar=spec_json.get("has_solar", False),
        has_ev=spec_json.get("has_ev", False),
        spec_json=spec_json,
    )


class ExportService:
    """Service for generating and managing document exports."""

    async def _load_generation_data(
        self,
        db: AsyncSession,
        design_run_id: uuid.UUID,
    ) -> tuple[DesignRun, Any, Sequence[Any], Sequence[CalcResult], Sequence[BOQItem]]:
        """Load all data needed for generation in one pass.

        Returns:
            Tuple of (design_run, project, rooms_with_floors, calc_results, boq_items).
        """
        from app.models.bim_core import Floor, Project, Room

        # Load design run
        stmt = select(DesignRun).where(DesignRun.id == design_run_id)
        result = await db.execute(stmt)
        design_run = result.scalars().first()
        if design_run is None:
            raise ValueError(f"DesignRun {design_run_id} not found")

        # Load project
        project_stmt = select(Project).where(Project.id == design_run.project_id)
        project_result = await db.execute(project_stmt)
        project = project_result.scalars().first()
        if project is None:
            raise ValueError(f"Project {design_run.project_id} not found")

        # Load rooms with floors
        rooms_stmt = (
            select(Room)
            .where(Room.project_id == design_run.project_id)
            .order_by(Room.sort_order)
        )
        rooms_result = await db.execute(rooms_stmt)
        rooms = rooms_result.scalars().all()

        # Load floors
        floors_stmt = (
            select(Floor)
            .where(Floor.project_id == design_run.project_id)
            .order_by(Floor.floor_number)
        )
        floors_result = await db.execute(floors_stmt)
        floors = floors_result.scalars().all()

        # Enrich rooms with floor info
        floor_map = {f.id: f for f in floors}
        for r in rooms:
            if r.floor_id in floor_map:
                floor = floor_map[r.floor_id]
                r._floor_name = floor.name  # type: ignore[attr-defined]
                r._floor_number = floor.floor_number  # type: ignore[attr-defined]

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

        return design_run, project, rooms, calc_results, boq_items

    async def generate_all(
        self,
        db: AsyncSession,
        design_run_id: uuid.UUID,
    ) -> list[dict[str, Any]]:
        """Generate ALL document types for a design run in parallel.

        Loads data once, runs all generators concurrently via asyncio.gather.
        Each generator task wraps both factory construction and generation
        in a _DocGenResult so that failures at either stage are isolated
        per-document (one failure does not stop others) and the originating
        doc_code is always preserved. Saves each result to the bim.exports
        table with content in the BYTEA column.

        Returns list of export metadata dicts.
        """
        # 1. Load data once
        design_run, project, rooms, calc_results, boq_items = await self._load_generation_data(
            db, design_run_id,
        )
        generator_input = _build_generator_input(
            design_run, project, rooms, calc_results, boq_items,
        )

        # 2. Run all generators in parallel — each task wraps BOTH factory
        #    construction AND generation so that failures at either stage
        #    are isolated per-document. The inner _safe_generate never
        #    raises; it returns a _DocGenResult with either a result or
        #    an error, preserving doc_code in both cases.

        class _DocGenResult:
            """Structured result preserving doc_code for both success and failure."""
            __slots__ = ("doc_code", "export_id", "result", "error")
            def __init__(
                self,
                doc_code: str,
                export_id: uuid.UUID,
                result: Any = None,
                error: Exception | None = None,
            ) -> None:
                self.doc_code = doc_code
                self.export_id = export_id
                self.result = result
                self.error = error

        async def _safe_generate(doc_code: str, factory: Any) -> _DocGenResult:
            export_id = uuid.uuid4()
            try:
                gen = factory()
                doc_input = replace(generator_input, export_id=export_id)
                gen_result = await gen.generate(doc_input)
                return _DocGenResult(doc_code=doc_code, export_id=export_id, result=gen_result)
            except Exception as exc:
                return _DocGenResult(doc_code=doc_code, export_id=export_id, error=exc)

        gather_tasks = [
            _safe_generate(code, factory)
            for code, factory in DOCUMENT_GENERATORS.items()
        ]
        raw_results: list[_DocGenResult] = await asyncio.gather(*gather_tasks)

        # 3. Create Export records and add to session
        error_records: list[dict[str, Any]] = []
        success_exports: list[tuple[str, Any, Any]] = []  # (doc_code, gen_result, export_orm)

        for gr in raw_results:
            if gr.error is not None:
                logger.error("Failed to generate %s: %s", gr.doc_code, gr.error)
                error_records.append({
                    "document_code": gr.doc_code,
                    "status": "error",
                    "error": str(gr.error),
                })
                continue

            doc_code = gr.doc_code
            result = gr.result

            export = Export(
                id=gr.export_id,
                project_id=design_run.project_id,
                design_run_id=design_run.id,
                format=result.file_format,
                file_path=(
                    f"exports/{design_run_id}/{doc_code}.{result.file_format}"
                ),
                file_size_bytes=result.file_size_bytes,
                content=result.content,
                export_metadata={
                    "document_code": doc_code,
                    "document_name": result.document_name,
                    **result.metadata,
                },
            )
            db.add(export)
            success_exports.append((doc_code, result, export))

        # 4. Flush to trigger server-side UUID generation (gen_random_uuid)
        await db.flush()

        # 5. Build export records — now export.id is populated by DB
        export_records: list[dict[str, Any]] = []
        export_records.extend(error_records)
        for doc_code, gen_result, export in success_exports:
            export_records.append({
                "id": str(export.id),
                "document_code": doc_code,
                "document_name": gen_result.document_name,
                "file_format": gen_result.file_format,
                "file_size_bytes": gen_result.file_size_bytes,
                "status": "ok",
            })

        await db.commit()

        logger.info(
            "Generated %d/%d documents for run %s (parallel)",
            sum(1 for r in export_records if r["status"] == "ok"),
            len(DOCUMENT_GENERATORS),
            design_run_id,
        )

        return export_records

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
            raise ValueError(f"Unknown document code: {doc_code}. "
                             f"Available: {list(DOCUMENT_GENERATORS.keys())}")

        # Load all data using shared helper
        design_run, project, rooms, calc_results, boq_items = await self._load_generation_data(
            db, design_run_id,
        )

        # Build input
        generator_input = _build_generator_input(
            design_run, project, rooms, calc_results, boq_items,
        )

        # Get generator instance
        gen_factory = DOCUMENT_GENERATORS[doc_code]
        gen = gen_factory()

        # Generate
        export_id = uuid.uuid4()
        generator_input = replace(generator_input, export_id=export_id)
        gen_result = await gen.generate(generator_input)

        # Create export record with content in BYTEA
        export = Export(
            id=export_id,
            project_id=design_run.project_id,
            design_run_id=design_run.id,
            format=gen_result.file_format,
            file_path=(
                f"exports/{design_run_id}/{doc_code}.{gen_result.file_format}"
            ),
            file_size_bytes=gen_result.file_size_bytes,
            content=gen_result.content,
            export_metadata={
                "document_code": doc_code,
                "document_name": gen_result.document_name,
                **gen_result.metadata,
            },
        )
        db.add(export)
        await db.commit()
        await db.refresh(export)

        logger.info(
            "Generated %s for run %s: %d bytes",
            doc_code, design_run_id, gen_result.file_size_bytes,
        )

        return {
            "id": str(export.id),
            "document_code": doc_code,
            "document_name": gen_result.document_name,
            "file_format": gen_result.file_format,
            "file_size_bytes": gen_result.file_size_bytes,
            "exported_at": export.exported_at.isoformat() if export.exported_at else "",
            "status": "ok",
        }

    async def list_exports(
        self,
        db: AsyncSession,
        design_run_id: uuid.UUID,
    ) -> list[dict[str, Any]]:
        """List all exports for a design run."""
        stmt = (
            select(Export)
            .where(Export.design_run_id == design_run_id)
            .order_by(Export.exported_at)
        )
        result = await db.execute(stmt)
        exports = result.scalars().all()

        return [
            {
                "id": str(e.id),
                "document_code": e.export_metadata.get("document_code", e.format),
                "document_name": e.export_metadata.get("document_name", ""),
                "file_format": e.format,
                "file_size_bytes": e.file_size_bytes,
                "exported_at": e.exported_at.isoformat() if e.exported_at else "",
            }
            for e in exports
        ]

    async def download(
        self,
        db: AsyncSession,
        export_id: uuid.UUID,
    ) -> tuple[bytes, str, str]:
        """Download an export file.

        Args:
            db: Database session.
            export_id: Export UUID.

        Returns:
            Tuple of (content_bytes, filename, mime_type).
        """
        stmt = select(Export).where(Export.id == export_id)
        result = await db.execute(stmt)
        export = result.scalars().first()
        if export is None:
            raise ExportNotFoundError(f"Export {export_id} not found")

        content = export.content
        if content is None:
            raise ExportNotFoundError(
                f"Export {export_id} content not available "
                f"(was created before Phase 7B-lite or was cleaned up?)"
            )

        mime_map: dict[str, str] = {
            "pdf": "application/pdf",
            "dxf": "application/dxf",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "lsp": "text/plain",
        }
        mime = mime_map.get(export.format, "application/octet-stream")
        filename = f"{export.export_metadata.get('document_code', 'export')}.{export.format}"

        return content, filename, mime
