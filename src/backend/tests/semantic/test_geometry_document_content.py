"""
Semantic tests for geometry-based document content (A6, A7, C4, X3).

Tests that generated PDF exports contain the expected geometry-derived text
labels: section IDs, floor elevations, slope angles, ridge elevations,
grid labels, footing dimensions, site boundary, setback labels.

Uses the canonical geometry fixture and runs generators directly without
DB/API dependencies — pure unit-level PDF content validation.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader

from app.services.generators.base import GeneratorInput
from app.services.generators.foundation_plan_generator import (
    FoundationPlanGenerator,
)
from app.services.generators.geometry_loader import load_geometry
from app.services.generators.roof_plan_generator import RoofPlanGenerator
from app.services.generators.section_generator import SectionGenerator
from app.services.generators.site_plan_generator import SitePlanGenerator

pytestmark = [
    pytest.mark.current,
]

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "geometry_cases"
CANONICAL_FIXTURE = FIXTURE_DIR / "geometry_case_a_canonical.json"

# Shared test UUIDs (stable for deterministic generation)
_PROJECT_ID = "aaaaaaaa-0001-0001-0001-00000000000a"
_DESIGN_RUN_ID = "bbbbbbbb-0000-0000-0000-000000000000"


def _load_fixture_json() -> dict[str, Any]:
    """Load the canonical geometry fixture as a dict."""
    import json

    with open(CANONICAL_FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def _build_generator_input(
    spec_json: dict[str, Any] | None = None,
) -> GeneratorInput:
    """Build a GeneratorInput suitable for geometry-based generators.

    Sets the spec_json directly so geometry data flows through to generators.
    """
    import uuid

    if spec_json is None:
        fixture = _load_fixture_json()
        spec_json = fixture

    return GeneratorInput(
        project_id=uuid.UUID(_PROJECT_ID),
        project_name="Test Case A Canonical",
        project_code="GEOM-CASE-A",
        design_run_id=uuid.UUID(_DESIGN_RUN_ID),
        spec_version=1,
        spec_json=spec_json or {},
    )


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract all text from a PDF using pypdf."""
    reader = PdfReader(BytesIO(pdf_bytes))
    text_parts: list[str] = []
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            text_parts.append(page_text)
    return "\n".join(text_parts)


def _extract_pdf_metadata(pdf_bytes: bytes) -> dict[str, Any]:
    """Extract PDF metadata dict."""
    reader = PdfReader(BytesIO(pdf_bytes))
    return dict(reader.metadata) if reader.metadata else {}


def _generate_pdf_bytes(generator_class: Any, gen_input: GeneratorInput) -> bytes:
    """Run a generator synchronously and return PDF bytes."""
    import asyncio

    gen = generator_class()
    result = asyncio.run(gen.generate(gen_input))
    return result.content


def _generate_result(generator_class: Any, gen_input: GeneratorInput) -> Any:
    """Run a generator synchronously and return the full GeneratorResult."""
    import asyncio

    gen = generator_class()
    return asyncio.run(gen.generate(gen_input))


def _attach_geometry_with_statuses(
    gen_input: GeneratorInput,
    statuses: dict[str, str],
) -> None:
    """Normalize the fixture geometry before applying DB source provenance."""
    gen_input.geometry_data = load_geometry(gen_input.spec_json)
    gen_input.geometry_data.source_status = "needs_data"
    gen_input.geometry_data.db_row_statuses = statuses
    gen_input.geometry_data.is_db_backed = True


# ── Test: A6 Building Sections PDF ───────────────────────────────────────────


class TestA6SectionPDF:
    """Validate A6 Section PDF contains section cuts and floor levels."""

    def _make_input(self) -> GeneratorInput:
        fixture = _load_fixture_json()
        return _build_generator_input(spec_json=fixture)

    def test_a6_section_pdf_has_section_cut_and_floor_levels(self) -> None:
        """A6 PDF must contain section ID and floor elevation text."""
        gen_input = self._make_input()
        content = _generate_pdf_bytes(SectionGenerator, gen_input)

        assert len(content) > 1000, (
            f"A6 PDF too small ({len(content)} bytes) — likely empty"
        )
        assert content[:5] == b"%PDF-", (
            f"A6 PDF does not start with PDF header: {content[:20]!r}"
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # Section ID must appear
        assert "a-a" in text_lower, (
            f"Expected section ID 'A-A' in A6 PDF, got:\n{text[:1000]}"
        )

        # Floor elevations must appear
        assert "ffl" in text_lower or "+0.00" in text or "+3.20" in text, (
            f"Expected floor elevation labels (FFL) in A6 PDF, got:\n{text[:1000]}"
        )

        # Building sections title
        assert "building sections" in text_lower, (
            "Expected 'BUILDING SECTIONS' title in A6 PDF"
        )

        # PRELIMINARY watermark
        assert "preliminary" in text_lower, (
            "Expected 'PRELIMINARY' watermark in A6 PDF (LOD < 300)"
        )

        # PDF metadata
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text, (
            "Expected 'SCAFFOLD' in A6 PDF metadata"
        )

        # A3 landscape
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 1190.55) < 1.0, (
                f"Expected A3 landscape width ~1190.55, got {w}"
            )
            assert abs(h - 841.89) < 1.0, (
                f"Expected A3 landscape height ~841.89, got {h}"
            )

    def test_a6_source_data_contract_requires_real_geometry(self) -> None:
        """A6 cannot claim source proof from labels alone."""
        result = _generate_result(SectionGenerator, self._make_input())
        contract = result.metadata.get("source_data_contract", {})

        assert contract["document_code"] == "A6"
        assert contract["data_present"] is True
        assert contract["source_status"] != "needs_data"
        required = contract["required_sources"]
        for key in ("section_lines", "floors", "exterior_walls", "openings", "roof_planes"):
            assert required[key] > 0, f"A6 missing required source group: {key}"

    def test_a6_ignores_unrelated_needs_data_but_not_wall_needs_data(self) -> None:
        gen_input = self._make_input()
        _attach_geometry_with_statuses(
            gen_input,
            {
                "section_lines": "derived_preliminary",
                "floors": "derived_preliminary",
                "wall_segments": "derived_preliminary",
                "openings": "derived_preliminary",
                "roof_planes": "derived_preliminary",
                "pipe_routes": "needs_data",
            },
        )
        assert gen_input.geometry_data is not None
        contract = _generate_result(SectionGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "preliminary"

        gen_input.geometry_data.db_row_statuses["wall_segments"] = "needs_data"
        contract = _generate_result(SectionGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "needs_data"

        del gen_input.geometry_data.db_row_statuses["wall_segments"]
        contract = _generate_result(SectionGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "needs_data"

        gen_input.geometry_data.db_row_statuses = {}
        contract = _generate_result(SectionGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "needs_data"


# ── Test: A7 Roof Plan PDF ───────────────────────────────────────────────────


class TestA7RoofPlanPDF:
    """Validate A7 Roof Plan PDF contains slope and ridge information."""

    def _make_input(self) -> GeneratorInput:
        fixture = _load_fixture_json()
        return _build_generator_input(spec_json=fixture)

    def test_a7_roof_plan_pdf_has_slope_and_ridge(self) -> None:
        """A7 PDF must contain slope angle and ridge elevation text."""
        gen_input = self._make_input()
        content = _generate_pdf_bytes(RoofPlanGenerator, gen_input)

        assert len(content) > 1000, (
            f"A7 PDF too small ({len(content)} bytes) — likely empty"
        )
        assert content[:5] == b"%PDF-", (
            f"A7 PDF does not start with PDF header: {content[:20]!r}"
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # Slope angle must appear
        assert "25" in text or "slope" in text_lower, (
            f"Expected slope angle/label in A7 PDF, got:\n{text[:1000]}"
        )

        # Ridge elevation
        assert "7.55" in text or "ridge" in text_lower, (
            f"Expected ridge elevation in A7 PDF, got:\n{text[:1000]}"
        )

        # Roof plan title
        assert "roof plan" in text_lower, (
            "Expected 'ROOF PLAN' title in A7 PDF"
        )

        # Plane label
        assert "r1" in text_lower, (
            "Expected roof plane label 'R1' in A7 PDF"
        )

        # PRELIMINARY watermark
        assert "preliminary" in text_lower, (
            "Expected 'PRELIMINARY' watermark in A7 PDF"
        )

        # PDF metadata
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text

        # A3 landscape
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 1190.55) < 1.0
            assert abs(h - 841.89) < 1.0

    def test_a7_source_data_contract_requires_roof_boundaries(self) -> None:
        """A7 cannot pass on roof labels without roof plane vertices."""
        result = _generate_result(RoofPlanGenerator, self._make_input())
        contract = result.metadata.get("source_data_contract", {})

        assert contract["document_code"] == "A7"
        assert contract["data_present"] is True
        assert contract["source_status"] != "needs_data"
        required = contract["required_sources"]
        assert required["roof_planes"] > 0
        assert required["roof_plane_boundary_vertices"] > 0

    def test_a7_uses_only_roof_source_statuses(self) -> None:
        gen_input = self._make_input()
        _attach_geometry_with_statuses(
            gen_input,
            {
                "roof_planes": "derived_preliminary",
                "roof_plane_boundary_vertices": "derived_preliminary",
                "electrical_device_placements": "needs_data",
            },
        )
        assert gen_input.geometry_data is not None
        contract = _generate_result(RoofPlanGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "preliminary"

        gen_input.geometry_data.db_row_statuses[
            "roof_plane_boundary_vertices"
        ] = "needs_data"
        contract = _generate_result(RoofPlanGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "needs_data"

        del gen_input.geometry_data.db_row_statuses[
            "roof_plane_boundary_vertices"
        ]
        contract = _generate_result(RoofPlanGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "needs_data"


# ── Test: C4 Foundation Plan PDF ──────────────────────────────────────────────


class TestC4FoundationPlanPDF:
    """Validate C4 Foundation Plan PDF contains grid and footing labels."""

    def _make_input(self) -> GeneratorInput:
        fixture = _load_fixture_json()
        return _build_generator_input(spec_json=fixture)

    def test_c4_foundation_plan_pdf_has_grids_and_footings(self) -> None:
        """C4 PDF must contain grid labels and footing dimensions."""
        gen_input = self._make_input()
        content = _generate_pdf_bytes(FoundationPlanGenerator, gen_input)

        assert len(content) > 1000, (
            f"C4 PDF too small ({len(content)} bytes) — likely empty"
        )
        assert content[:5] == b"%PDF-", (
            f"C4 PDF does not start with PDF header: {content[:20]!r}"
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # Grid labels — must have at least one axis label from fixture
        assert "A" in text or "Grid" in text or "Axis" in text, (
            f"Expected grid axis label ('A', 'Grid', or 'Axis') in C4 PDF, got:\n{text[:1000]}"
        )

        # Footing tags — must have F1 from fixture
        assert "F1" in text, (
            f"Expected footing label 'F1' in C4 PDF, got:\n{text[:1000]}"
        )

        # Footing dimensions from fixture (1.2m x 1.2m)
        assert "1.2" in text, (
            f"Expected footing dimension '1.2' in C4 PDF, got:\n{text[:1000]}"
        )

        # Bearing capacity
        assert "kpa" in text_lower or "150" in text, (
            f"Expected bearing capacity in C4 PDF, got:\n{text[:1000]}"
        )

        # Foundation plan title
        assert "foundation plan" in text_lower, (
            "Expected 'FOUNDATION PLAN' title in C4 PDF"
        )

        # PRELIMINARY watermark
        assert "preliminary" in text_lower, (
            "Expected 'PRELIMINARY' watermark in C4 PDF"
        )

        # PDF metadata
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text

        # A3 landscape
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 1190.55) < 1.0
            assert abs(h - 841.89) < 1.0

    def test_c4_source_data_contract_requires_structural_sources(self) -> None:
        """C4 cannot pass on schedule labels without grid and footing data."""
        result = _generate_result(FoundationPlanGenerator, self._make_input())
        contract = result.metadata.get("source_data_contract", {})

        assert contract["document_code"] == "C4"
        assert contract["data_present"] is True
        assert contract["source_status"] != "needs_data"
        required = contract["required_sources"]
        assert required["structural_grids"] > 0
        assert required["footings"] > 0
        assert required["bearing_capacity"] > 0

    def test_c4_uses_only_structural_source_statuses(self) -> None:
        gen_input = self._make_input()
        _attach_geometry_with_statuses(
            gen_input,
            {
                "structural_grids": "derived_preliminary",
                "columns": "derived_preliminary",
                "footings": "derived_preliminary",
                "plumbing_segments": "needs_data",
            },
        )
        assert gen_input.geometry_data is not None
        contract = _generate_result(FoundationPlanGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "preliminary"

        gen_input.geometry_data.db_row_statuses["columns"] = "needs_data"
        contract = _generate_result(FoundationPlanGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "needs_data"

        gen_input.geometry_data.db_row_statuses["columns"] = "derived_preliminary"
        gen_input.geometry_data.db_row_statuses["footings"] = "needs_data"
        contract = _generate_result(FoundationPlanGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "needs_data"

        del gen_input.geometry_data.db_row_statuses["footings"]
        contract = _generate_result(FoundationPlanGenerator, gen_input).metadata[
            "source_data_contract"
        ]
        assert contract["source_status"] == "needs_data"


# ── Test: X3 Site Plan PDF ────────────────────────────────────────────────────


class TestX3SitePlanPDF:
    """Validate X3 Site Plan PDF contains boundary and setback labels."""

    def _make_input(self) -> GeneratorInput:
        fixture = _load_fixture_json()
        return _build_generator_input(spec_json=fixture)

    def test_x3_site_plan_pdf_has_boundary_and_setbacks(self) -> None:
        """X3 PDF must contain site boundary and setback labels."""
        gen_input = self._make_input()
        content = _generate_pdf_bytes(SitePlanGenerator, gen_input)

        assert len(content) > 1000, (
            f"X3 PDF too small ({len(content)} bytes) — likely empty"
        )
        assert content[:5] == b"%PDF-", (
            f"X3 PDF does not start with PDF header: {content[:20]!r}"
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # Site boundary / building footprint
        assert "building footprint" in text_lower, (
            f"Expected 'BUILDING FOOTPRINT' label in X3 PDF, got:\n{text[:1000]}"
        )

        # Setback labels
        assert "setback" in text_lower, (
            f"Expected setback labels in X3 PDF, got:\n{text[:1000]}"
        )

        # Site plan title
        assert "site plan" in text_lower, (
            "Expected 'SITE PLAN' title in X3 PDF"
        )

        # Lot dimensions
        assert "lot" in text_lower, (
            f"Expected lot dimension labels in X3 PDF, got:\n{text[:1000]}"
        )

        # PRELIMINARY watermark
        assert "preliminary" in text_lower, (
            "Expected 'PRELIMINARY' watermark in X3 PDF"
        )

        # North arrow — now draws "North" label, not just "N"
        assert "north" in text_lower, (
            f"Expected 'North' north arrow label in X3 PDF, got:\n{text[:1000]}"
        )

        # PDF metadata
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text

        # Preserve1:50 and fit the canonical16x20m site on standard A1.
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 841.0*72/25.4) < 1.0
            assert abs(h - 594.0*72/25.4) < 1.0
            assert "SCALE 1:50" in page.extract_text()
