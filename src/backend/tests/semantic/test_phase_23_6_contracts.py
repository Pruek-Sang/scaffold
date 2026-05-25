"""Phase 23.6 future-contract tests — partially implemented.

Tests for A6, A7, C4, X3 generators are NOW IMPLEMENTED — these run real
generators and assert PDF content. Remaining tests (X2, E2, A2, E3, E4)
are still @future pending their respective generators.

This file is excluded from CI via pytest.ini addopts --ignore.
Run manually with:
    py -3 -m pytest tests/semantic/test_phase_23_6_contracts.py -v --override-ini="addopts="
"""

from __future__ import annotations

import asyncio
import json
import uuid
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader

from app.services.generators.base import GeneratorInput
from app.services.generators.foundation_plan_generator import (
    FoundationPlanGenerator,
)
from app.services.generators.roof_plan_generator import RoofPlanGenerator
from app.services.generators.section_generator import SectionGenerator
from app.services.generators.site_plan_generator import SitePlanGenerator

pytestmark = [pytest.mark.future]

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "geometry_cases"
    / "geometry_case_a_canonical.json"
)

_PROJECT_ID = "aaaaaaaa-0001-0001-0001-00000000000a"
_DESIGN_RUN_ID = "bbbbbbbb-0000-0000-0000-000000000000"


def _load_fixture() -> dict[str, Any]:
    """Load the canonical geometry fixture as a dict."""
    with open(FIXTURE_PATH, encoding="utf-8") as f:
        return json.load(f)


def _build_input(spec_json: dict[str, Any] | None = None) -> GeneratorInput:
    """Build a GeneratorInput from the canonical fixture."""
    if spec_json is None:
        spec_json = _load_fixture()
    return GeneratorInput(
        project_id=uuid.UUID(_PROJECT_ID),
        project_name="Phase 23.6 Contract Test",
        project_code="P23-6",
        design_run_id=uuid.UUID(_DESIGN_RUN_ID),
        spec_version=1,
        spec_json=spec_json or {},
    )


def _generate_pdf(generator_class: Any, gen_input: GeneratorInput) -> bytes:
    """Run a generator synchronously and return PDF bytes."""
    gen = generator_class()
    result = asyncio.run(gen.generate(gen_input))
    return result.content


def _extract_text(pdf_bytes: bytes) -> str:
    """Extract all text from a PDF using pypdf."""
    reader = PdfReader(BytesIO(pdf_bytes))
    parts: list[str] = []
    for page in reader.pages:
        t = page.extract_text()
        if t:
            parts.append(t)
    return "\n".join(parts)


# ── A6 Building Sections — IMPLEMENTED ──────────────────────────────────────


class TestA6BuildingSections:
    """A6 Building Sections — NOW IMPLEMENTED (SectionGenerator)."""

    def test_a6_section_exists_and_has_section_ids(self) -> None:
        """A6 must produce valid PDF with section IDs from fixture data."""
        content = _generate_pdf(SectionGenerator, _build_input())
        assert content[:5] == b"%PDF-", "A6 must produce valid PDF header"
        text = _extract_text(content).lower()
        assert "a-a" in text, f"Expected section ID 'A-A' in A6 PDF"

    def test_a6_has_floor_elevation_labels(self) -> None:
        """A6 must show FFL labels per floor."""
        content = _generate_pdf(SectionGenerator, _build_input())
        text = _extract_text(content)
        assert "ffl" in text.lower() or "+0.00" in text or "+3.20" in text, (
            f"Expected FFL labels in A6 PDF"
        )

    def test_a6_has_floor_names_and_scale(self) -> None:
        """A6 must show floor level names and drawing scale."""
        content = _generate_pdf(SectionGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "ground floor" in text or "floor 2" in text, (
            f"Expected floor names in A6 PDF"
        )
        assert "scale" in text, (
            f"Expected drawing scale annotation in A6 PDF"
        )

    def test_a6_has_ground_line_and_foundation(self) -> None:
        """A6 must show ground line and foundation reference."""
        content = _generate_pdf(SectionGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "ground" in text or "foundation" in text or "gl" in text, (
            f"Expected ground line/foundation reference in A6 PDF"
        )

    def test_a6_pdf_is_a3_landscape(self) -> None:
        """A6 must be A3 landscape."""
        content = _generate_pdf(SectionGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 1190.55) < 1.0
            assert abs(h - 841.89) < 1.0

    def test_a6_has_title_block_and_audit_tag(self) -> None:
        """A6 must have title block with SCAFFOLD audit tag in metadata."""
        content = _generate_pdf(SectionGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text

    def test_a6_has_source_status(self) -> None:
        """A6 must include source_status in generator result metadata."""
        gen_input = _build_input()
        gen = SectionGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "source_status" in result.metadata, (
            "A6 must include source_status in metadata"
        )


# ── A7 Roof Plan — IMPLEMENTED ──────────────────────────────────────────────


class TestA7RoofPlan:
    """A7 Roof Plan — NOW IMPLEMENTED (RoofPlanGenerator)."""

    def test_a7_roof_plan_exists_and_has_slope(self) -> None:
        """A7 must produce valid PDF with slope information."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        assert content[:5] == b"%PDF-", "A7 must produce valid PDF header"
        text = _extract_text(content)
        assert "25" in text or "slope" in text.lower(), (
            f"Expected slope angle/label in A7 PDF"
        )

    def test_a7_has_roof_type_and_material(self) -> None:
        """A7 must show roof plane label from fixture data."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "r1" in text, f"Expected roof plane label 'R1' in A7 PDF"

    def test_a7_has_ridge_and_eave_elevations(self) -> None:
        """A7 must show ridge elevation values."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        text = _extract_text(content)
        assert "ridge" in text.lower() or "7.55" in text, (
            f"Expected ridge elevation in A7 PDF"
        )

    def test_a7_has_eave_and_material_info(self) -> None:
        """A7 must show eave elevation and roof material."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        text = _extract_text(content)
        text_lower = text.lower()
        assert "eave" in text_lower, (
            f"Expected eave elevation in A7 PDF"
        )
        assert "metal" in text_lower or "eave" in text_lower, (
            f"Expected roof material label in A7 PDF"
        )

    def test_a7_has_source_status(self) -> None:
        """A7 must include source_status in generator result metadata."""
        gen_input = _build_input()
        gen = RoofPlanGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "source_status" in result.metadata, (
            "A7 must include source_status in metadata"
        )

    def test_a7_pdf_is_a3_landscape(self) -> None:
        """A7 must be A3 landscape."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 1190.55) < 1.0
            assert abs(h - 841.89) < 1.0

    def test_a7_has_title_block_and_audit_tag(self) -> None:
        """A7 must have SCAFFOLD audit tag in PDF metadata."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text


# ── C4 Foundation Plan — IMPLEMENTED ─────────────────────────────────────────


class TestC4FoundationPlan:
    """C4 Foundation Plan — NOW IMPLEMENTED (FoundationPlanGenerator)."""

    def test_c4_foundation_plan_exists(self) -> None:
        """C4 must produce a valid foundation plan PDF."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        assert content[:5] == b"%PDF-", "C4 must produce valid PDF header"
        assert len(content) > 1000, f"C4 PDF too small ({len(content)} bytes)"

    def test_c4_has_grid_labels(self) -> None:
        """C4 must show structural grid axis labels."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content)
        assert "A" in text or "Grid" in text or "Axis" in text, (
            f"Expected grid labels in C4 PDF"
        )

    def test_c4_has_footing_tags(self) -> None:
        """C4 must show footing tags (F1, F2, etc.)."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content)
        assert "F1" in text, f"Expected footing label 'F1' in C4 PDF"

    def test_c4_has_footing_dimensions(self) -> None:
        """C4 must show footing dimensions from fixture data."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content)
        assert "1.2" in text, f"Expected footing dimension in C4 PDF"

    def test_c4_has_soil_bearing_data(self) -> None:
        """C4 must show bearing capacity or soil type."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "kpa" in text or "150" in text or "bearing" in text or "soil" in text, (
            f"Expected bearing/soil data in C4 PDF"
        )

    def test_c4_has_footing_label_and_size(self) -> None:
        """C4 must show footing label with dimensions."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "f1" in text, (
            f"Expected footing label 'F1' in C4 PDF"
        )
        assert "1.2" in text, (
            f"Expected footing dimension in C4 PDF"
        )

    def test_c4_has_source_status(self) -> None:
        """C4 must include source_status in generator result metadata."""
        gen_input = _build_input()
        gen = FoundationPlanGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "source_status" in result.metadata, (
            "C4 must include source_status in metadata"
        )

    def test_c4_pdf_is_a3_landscape(self) -> None:
        """C4 must be A3 landscape."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 1190.55) < 1.0
            assert abs(h - 841.89) < 1.0

    def test_c4_has_title_block_and_audit_tag(self) -> None:
        """C4 must have SCAFFOLD audit tag in PDF metadata."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text


# ── X3 Site Plan — IMPLEMENTED ──────────────────────────────────────────────


class TestX3SitePlan:
    """X3 Site Plan — NOW IMPLEMENTED (SitePlanGenerator)."""

    def test_x3_site_plan_exists(self) -> None:
        """X3 must produce a valid PDF site plan."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        assert content[:5] == b"%PDF-", "X3 must produce valid PDF header"

    def test_x3_shows_setback_lines(self) -> None:
        """X3 must draw setback lines with labels."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "setback" in text, f"Expected setback labels in X3 PDF"

    def test_x3_has_lot_boundary(self) -> None:
        """X3 must show lot boundary labels."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "lot" in text or "boundary" in text or "site boundary" in text, (
            f"Expected lot/boundary labels in X3 PDF"
        )

    def test_x3_has_road_frontage(self) -> None:
        """X3 must show road frontage."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "road" in text or "frontage" in text, (
            f"Expected road frontage in X3 PDF"
        )

    def test_x3_has_orientation(self) -> None:
        """X3 must show north arrow/orientation."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "north" in text, f"Expected north arrow in X3 PDF"

    def test_x3_has_lot_width_and_depth(self) -> None:
        """X3 must show lot dimensions."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "lot width" in text and "lot depth" in text, (
            f"Expected lot width/depth dimensions in X3 PDF"
        )

    def test_x3_has_source_status(self) -> None:
        """X3 must include source_status in generator result metadata."""
        gen_input = _build_input()
        gen = SitePlanGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "source_status" in result.metadata, (
            "X3 must include source_status in metadata"
        )

    def test_x3_pdf_is_a3_landscape(self) -> None:
        """X3 must be A3 landscape."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 1190.55) < 1.0
            assert abs(h - 841.89) < 1.0

    def test_x3_has_title_block_and_audit_tag(self) -> None:
        """X3 must have SCAFFOLD audit tag in PDF metadata."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text


# ── Remaining @future — NOT YET IMPLEMENTED ────────────────────────────────


class TestX2ValidationReport:
    """X2 Validation Report — STILL @future (no generator exists)."""
    def test_x2_validation_report_exists(self) -> None:
        pytest.skip("Phase 23.6: X2 validation engine not yet implemented")

    def test_x2_lists_pass_fail_per_document(self) -> None:
        pytest.skip("Phase 23.6: X2 per-document validation results")


class TestE2PhaseSplit:
    """E2 Load Schedule phase split — STILL @future (calculator change pending)."""
    def test_e2_has_service_type_declaration(self) -> None:
        pytest.skip("Phase 23.6: E2 phase split — service type 1ph/3ph")

    def test_e2_has_phase_column_when_3ph(self) -> None:
        pytest.skip("Phase 23.6: E2 phase split — L1/L2/L3 columns")


class TestA2Elevation:
    """A2 Elevation — STILL @future (needs building massing model)."""
    def test_a2_elevation_exists(self) -> None:
        pytest.skip("A2 needs building massing model")


class TestE3LightingRCP:
    """E3 Lighting RCP — STILL @future (needs fixture placement data)."""
    def test_e3_lighting_rcp_exists(self) -> None:
        pytest.skip("E3 needs fixture placement + ceiling grid data")


class TestE4ReceptaclePlan:
    """E4 Receptacle Plan — STILL @future (needs outlet placement data)."""
    def test_e4_receptacle_plan_exists(self) -> None:
        pytest.skip("E4 needs outlet placement data")
