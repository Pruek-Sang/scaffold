"""Artifact Orchestrator — Render all artifacts from CAIR.
===========================================================
Takes a CanonicalArtifactIR, translates it to GeneratorInput,
runs all applicable generators, and returns an ArtifactBundle.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import logging
from dataclasses import dataclass
from typing import Any

from app.services.artifacts.artifact_bundle import ArtifactBundle
from app.services.artifacts.cair_schema import CanonicalArtifactIR
from app.services.artifacts.cair_to_generator import cair_to_generator_input
from app.services.generators.base import GeneratorInput, GeneratorResult
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.sld_generator import SLDGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.boq_generator import BOQGenerator
from app.services.generators.autolisp_generator import AutoLISPGenerator
from app.services.generators.structural_calc_generator import StructuralCalcGenerator
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator

logger = logging.getLogger("scaffold.artifacts.orchestrator")


@dataclass(frozen=True)
class _GenerationAttempt:
    document_code: str
    result: GeneratorResult | None
    error_type: str = ""
    error_message: str = ""


class ArtifactOrchestrator:
    """Orchestrate all artifact generators for a single CAIR.

    Usage::

        orchestrator = ArtifactOrchestrator()
        bundle = await orchestrator.render(cair)
        # or synchronously:
        bundle = orchestrator.render_sync(cair)
    """

    def __init__(self) -> None:
        # (document_code, generator_instance)
        # file_format is determined by GeneratorResult.file_format at runtime,
        # not by a static tuple entry — DXFGenerator can return "zip" for multi-floor.
        self._generator_tasks: list[tuple[str, Any]] = [
            ("FLR-PLAN-DXF", DXFGenerator()),
            ("FLR-PLAN-PDF", FloorPlanPDFGenerator()),
            ("SLD", SLDGenerator()),
            ("LOAD-SCHEDULE", ScheduleGenerator("LOAD-SCHEDULE")),
            ("FIXTURE-SCHEDULE", ScheduleGenerator("FIXTURE-SCHEDULE")),
            ("REBAR-SCHEDULE", ScheduleGenerator("REBAR-SCHEDULE")),
            ("BOQ-ARCH", BOQGenerator("BOQ-ARCH")),
            ("BOQ-ELEC", BOQGenerator("BOQ-ELEC")),
            ("BOQ-SAN", BOQGenerator("BOQ-SAN")),
            ("BOQ-CONC", BOQGenerator("BOQ-CONC")),
            ("BOQ-DW", BOQGenerator("BOQ-DW")),
            ("AUTOLISP", AutoLISPGenerator()),
            ("STR-CALC", StructuralCalcGenerator()),
            ("PUMP-CALC", PumpCalcGenerator()),
            ("PIPE-LAYOUT", PipeLayoutGenerator()),
            ("OWNER-SUMMARY", OwnerSummaryGenerator()),
        ]

    async def render(self, cair: CanonicalArtifactIR) -> ArtifactBundle:
        """Render all artifacts from a CAIR instance.

        Parameters
        ----------
        cair : CanonicalArtifactIR
            The canonical intermediate representation to render.

        Returns
        -------
        ArtifactBundle
            Aggregated output from all generators that succeeded.
        """
        generator_input = cair_to_generator_input(cair)

        xlsx_bytes: dict[str, bytes] = {}
        pdf_bytes: dict[str, bytes] = {}
        dxf_bytes: bytes | None = None
        lsp_bytes: bytes | None = None
        gen_metadata: dict[str, Any] = {
            "project_id": str(generator_input.project_id),
            "project_name": generator_input.project_name,
            "project_code": generator_input.project_code,
            "spec_id": str(generator_input.spec_id),
            "design_run_id": str(generator_input.design_run_id),
            "spec_version": generator_input.spec_version,
            "cair_seed": cair.seed,
            "cair_brief_hash": cair.brief_hash,
            "cair_ir_version": cair.ir_version,
            "generator_results": {},
            "generation_failures": {},
        }

        # Run all generators concurrently
        results = await asyncio.gather(
            *(
                self._safe_generate(doc_code, gen, generator_input)
                for doc_code, gen in self._generator_tasks
            ),
            return_exceptions=True,
        )

        for result in results:
            if isinstance(result, Exception):
                gen_metadata["generation_failures"]["ORCHESTRATOR"] = {
                    "error_type": type(result).__name__,
                    "message": str(result),
                }
                continue
            if not isinstance(result, _GenerationAttempt):
                logger.warning(
                    "Unexpected result type %s: %s",
                    type(result).__name__,
                    result,
                )
                continue
            if result.result is None:
                gen_metadata["generation_failures"][result.document_code] = {
                    "error_type": result.error_type,
                    "message": result.error_message,
                }
                continue

            generated = result.result
            doc_code = generated.document_code
            fmt = generated.file_format
            content = generated.content

            gen_metadata["generator_results"][doc_code] = {
                "file_format": fmt,
                "file_size_bytes": generated.file_size_bytes,
                "metadata": generated.metadata,
            }

            if fmt == "dxf":
                dxf_bytes = content
            elif fmt == "zip":
                # Mode 1 multi-floor DXF returns ZIP containing per-floor DXFs
                dxf_bytes = content
            elif fmt == "lsp":
                lsp_bytes = content
            elif fmt == "xlsx":
                xlsx_bytes[doc_code] = content
            elif fmt == "pdf":
                pdf_bytes[doc_code] = content
            else:
                logger.warning("Unknown file format '%s' for doc %s", fmt, doc_code)

        return ArtifactBundle(
            dxf_bytes=dxf_bytes,
            lsp_bytes=lsp_bytes,
            xlsx_bytes=xlsx_bytes,
            pdf_bytes=pdf_bytes,
            metadata=gen_metadata,
        )

    def render_sync(self, cair: CanonicalArtifactIR) -> ArtifactBundle:
        """Synchronous convenience wrapper around :meth:`render`.

        Parameters
        ----------
        cair : CanonicalArtifactIR
            The canonical intermediate representation to render.

        Returns
        -------
        ArtifactBundle
            Aggregated output from all generators that succeeded.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop is not None and loop.is_running():
            # We are inside an async context — run in a separate thread
            # to avoid RuntimeError from nested event loops
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, self.render(cair)).result()
        else:
            return asyncio.run(self.render(cair))

    async def _safe_generate(
        self,
        doc_code: str,
        generator: Any,
        generator_input: GeneratorInput,
    ) -> _GenerationAttempt:
        """Run one generator and preserve a structured failure verdict.

        Exceptions are caught and logged — failure of one generator does
        not stop the rest.
        """
        try:
            result: GeneratorResult = await generator.generate(generator_input)  # type: ignore[assignment]
            return _GenerationAttempt(document_code=doc_code, result=result)
        except Exception as exc:
            logger.exception(
                "Generator '%s' failed — skipping",
                doc_code,
            )
            return _GenerationAttempt(
                document_code=doc_code,
                result=None,
                error_type=type(exc).__name__,
                error_message=str(exc),
            )
