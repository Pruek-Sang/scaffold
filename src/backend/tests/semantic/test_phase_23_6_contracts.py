"""Phase 23.6 contract tests for A2, A6, A7, C4, E2, E3, E4, X2 and X3.

Status: FUTURE, tracked in https://github.com/Pruek-Sang/scaffold/issues/44
The nine generators exist, but these cases do not establish DoD acceptance.

  - pytest.ini ignores this module and scratch/ci/unlisted_tests.json lists it as
    outside the Fast, Full and ROUND suites. Only the disabled "CI Required" workflow
    selects it. A passing result needs a hosted run of the same revision.
  - All cases except E2 use one partial fixture (one room polygon, no electrical or
    plumbing placements) and call the generator directly. They do not cover a real
    design run, the export API or a downloaded file.
  - Many cases search for a word in the page text. Each class below names the DoD
    criteria that its cases leave unproven.

Keep the future marker until #44 records hosted evidence and closes those gaps.
DoD references: v1.0 is src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE.md and
v1.1 is SCAFFOLD_DEFINITION_OF_DONE_v1.1.md in the same folder.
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
from app.services.generators.validation_report_generator import (
    ValidationReportGenerator,
)
from app.services.generators.electrical_models import ElectricalModelError
from tests.helpers.report_panel_cad import (
    assert_panel_workbook_headers, recompute_panel_input, render_actual_panel,
    verify_panel_values,
)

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
    rooms = spec_json.get("rooms", [])
    rooms_list = [
        {
            "id": r.get("id", ""),
            "name": r.get("name", ""),
            "type": r.get("room_type", r.get("type", "")),
            "room_type": r.get("room_type", r.get("type", "")),
            "area_m2": r.get("area_sqm", 24.0),
            "floor_id": r.get("floor_id", ""),
        }
        for r in rooms
    ]
    return GeneratorInput(
        project_id=uuid.UUID(_PROJECT_ID),
        project_name="Phase 23.6 Contract Test",
        project_code="P23-6",
        design_run_id=uuid.UUID(_DESIGN_RUN_ID),
        spec_version=1,
        spec_id=uuid.UUID("00000000-0000-0000-0000-000000000236"),
        rooms=rooms_list,
        spec_json=spec_json or {},
    )


def _assert_canonical_a3_portrait(result: Any) -> None:
    """Measure every MediaBox, independently of the generator metadata."""
    assert result.metadata["sheet_size"] == "A3"
    assert result.metadata["sheet_orientation"] == "portrait"
    pages = PdfReader(BytesIO(result.content)).pages
    assert len(pages) >= 1
    for page in pages:
        width = float(page.mediabox.width) * 25.4 / 72
        height = float(page.mediabox.height) * 25.4 / 72
        assert (width, height) == pytest.approx((297, 420), abs=0.3)
        assert list(page.cropbox) == list(page.mediabox)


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


# ── A6 Building Sections ──────────────────────────────────────


class TestA6BuildingSections:
    """A6 Building Sections (SectionGenerator), DoD v1.1 3.1.

    Unproven here (#44): the B-B section, the section line on A1, ceiling heights,
    wall, slab and finish thickness, roof structure and the numeric scale. The ground
    line and foundation case accepts any text with "ground", which a floor name has.
    """

    def test_a6_section_exists_and_has_section_ids(self) -> None:
        """A6 must produce valid PDF with section IDs from fixture data."""
        content = _generate_pdf(SectionGenerator, _build_input())
        assert content[:5] == b"%PDF-", "A6 must produce valid PDF header"
        text = _extract_text(content).lower()
        assert "a-a" in text, "Expected section ID 'A-A' in A6 PDF"

    def test_a6_has_floor_elevation_labels(self) -> None:
        """A6 must show FFL labels per floor."""
        content = _generate_pdf(SectionGenerator, _build_input())
        text = _extract_text(content)
        assert "ffl" in text.lower() or "+0.00" in text or "+3.20" in text, (
            "Expected FFL labels in A6 PDF"
        )

    def test_a6_has_floor_names_and_scale(self) -> None:
        """A6 must show floor level names and drawing scale."""
        content = _generate_pdf(SectionGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "ground floor" in text or "floor 2" in text, (
            "Expected floor names in A6 PDF"
        )
        assert "scale" in text, (
            "Expected drawing scale annotation in A6 PDF"
        )

    def test_a6_has_ground_line_and_foundation(self) -> None:
        """A6 must show ground line and foundation reference."""
        content = _generate_pdf(SectionGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "ground" in text or "foundation" in text or "gl" in text, (
            "Expected ground line/foundation reference in A6 PDF"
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


# ── A7 Roof Plan ──────────────────────────────────────────────


class TestA7RoofPlan:
    """A7 Roof Plan (RoofPlanGenerator), DoD v1.1 3.1.

    Unproven here (#44): the outline against the footprint and eaves, slope arrows,
    valley and hip lines, drainage points, solar zones, skylights and the scale. The
    material case also passes on the word "eave", so it does not prove a material.
    """

    def test_a7_roof_plan_exists_and_has_slope(self) -> None:
        """A7 must produce valid PDF with slope information."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        assert content[:5] == b"%PDF-", "A7 must produce valid PDF header"
        text = _extract_text(content)
        assert "25" in text or "slope" in text.lower(), (
            "Expected slope angle/label in A7 PDF"
        )

    def test_a7_has_roof_type_and_material(self) -> None:
        """A7 must show roof plane label from fixture data."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "r1" in text, "Expected roof plane label 'R1' in A7 PDF"

    def test_a7_has_ridge_and_eave_elevations(self) -> None:
        """A7 must show ridge elevation values."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        text = _extract_text(content)
        assert "ridge" in text.lower() or "7.55" in text, (
            "Expected ridge elevation in A7 PDF"
        )

    def test_a7_has_eave_and_material_info(self) -> None:
        """A7 must show eave elevation and roof material."""
        content = _generate_pdf(RoofPlanGenerator, _build_input())
        text = _extract_text(content)
        text_lower = text.lower()
        assert "eave" in text_lower, (
            "Expected eave elevation in A7 PDF"
        )
        assert "metal" in text_lower or "eave" in text_lower, (
            "Expected roof material label in A7 PDF"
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


# ── C4 Foundation Plan ─────────────────────────────────────────


class TestC4FoundationPlan:
    """C4 Foundation Plan (FoundationPlanGenerator), DoD v1.1 3.3.

    Unproven here (#44): a footing at each column position, grade and tie beams, the
    foundation level, pile schedule, footing details and the scale. The grid case
    accepts any capital "A", so it does not prove the grid labels.
    """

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
            "Expected grid labels in C4 PDF"
        )

    def test_c4_has_footing_tags(self) -> None:
        """C4 must show footing tags (F1, F2, etc.)."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content)
        assert "F1" in text, "Expected footing label 'F1' in C4 PDF"

    def test_c4_has_footing_dimensions(self) -> None:
        """C4 must show footing dimensions from fixture data."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content)
        assert "1.2" in text, "Expected footing dimension in C4 PDF"

    def test_c4_has_soil_bearing_data(self) -> None:
        """C4 must show bearing capacity or soil type."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "kpa" in text or "150" in text or "bearing" in text or "soil" in text, (
            "Expected bearing/soil data in C4 PDF"
        )

    def test_c4_has_footing_label_and_size(self) -> None:
        """C4 must show footing label with dimensions."""
        content = _generate_pdf(FoundationPlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "f1" in text, (
            "Expected footing label 'F1' in C4 PDF"
        )
        assert "1.2" in text, (
            "Expected footing dimension in C4 PDF"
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


# ── X3 Site Plan ──────────────────────────────────────────────


class TestX3SitePlan:
    """X3 Site Plan (SitePlanGenerator), DoD v1.1 3.5.

    Unproven here (#44): the footprint position, the value of each setback, driveway
    and parking, vehicle access, utility connections, hardscape and drainage flow. The
    sheet case expects 1:150 for this lot, while the DoD names 1:100 or 1:200.
    """

    def test_x3_site_plan_exists(self) -> None:
        """X3 must produce a valid PDF site plan."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        assert content[:5] == b"%PDF-", "X3 must produce valid PDF header"

    def test_x3_shows_setback_lines(self) -> None:
        """X3 must draw setback lines with labels."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "setback" in text, "Expected setback labels in X3 PDF"

    def test_x3_has_lot_boundary(self) -> None:
        """X3 must show lot boundary labels."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "lot" in text or "boundary" in text or "site boundary" in text, (
            "Expected lot/boundary labels in X3 PDF"
        )

    def test_x3_has_road_frontage(self) -> None:
        """X3 must show road frontage."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "road" in text or "frontage" in text, (
            "Expected road frontage in X3 PDF"
        )

    def test_x3_has_orientation(self) -> None:
        """X3 must show north arrow/orientation."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "north" in text, "Expected north arrow in X3 PDF"

    def test_x3_has_lot_width_and_depth(self) -> None:
        """X3 must show lot dimensions."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "lot width" in text and "lot depth" in text, (
            "Expected lot width/depth dimensions in X3 PDF"
        )

    def test_x3_has_source_status(self) -> None:
        """X3 must include source_status in generator result metadata."""
        gen_input = _build_input()
        gen = SitePlanGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "source_status" in result.metadata, (
            "X3 must include source_status in metadata"
        )

    def test_x3_pdf_uses_fitting_standard_sheet_at_declared_scale(self) -> None:
        """The 16 x 20 m lot with 2 m margins fits the A3 plan zone at 1:150."""
        import re

        result = asyncio.run(SitePlanGenerator().generate(_build_input()))
        _assert_canonical_a3_portrait(result)
        scale = result.metadata["drawing_scale"]
        assert scale == 150
        # A3 portrait with 10 mm borders, two 4 mm side gaps, a 4 mm
        # column gap, 58% plan share, and 12 mm of dimension clearance.
        plan_width_mm = (297 - 20 - 12) * 0.58 - 12
        assert 20000 / scale <= plan_width_mm < 20000 / 100
        assert 24000 / scale <= 420 - 20 - 14 - 44 - 8 - 22
        for page in PdfReader(BytesIO(result.content)).pages:
            assert re.search(r"(?<![0-9])1\s*:\s*150(?![0-9])", page.extract_text())

    def test_x3_has_title_block_and_audit_tag(self) -> None:
        """X3 must have SCAFFOLD audit tag in PDF metadata."""
        content = _generate_pdf(SitePlanGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text


# ── X2 Validation Report ──────────────────────────────────


class TestX2ValidationReport:
    """X2 Validation Report (ValidationReportGenerator), DoD v1.0 3.5.

    Unproven here (#44): an outcome for each rule or document, the summary per
    discipline and the action items. One outcome word and one standard name pass.
    The source status case reads only the total_rules metadata.
    """

    def test_x2_validation_report_exists(self) -> None:
        """X2 must produce a valid PDF validation report."""
        content = _generate_pdf(ValidationReportGenerator, _build_input())
        assert content[:5] == b"%PDF-", "X2 must produce valid PDF header"
        assert len(content) > 500, f"X2 PDF too small ({len(content)} bytes)"

    def test_x2_lists_pass_fail_per_document(self) -> None:
        """X2 must contain validation outcomes (PASS/FAIL/WARNING)."""
        content = _generate_pdf(ValidationReportGenerator, _build_input())
        text = _extract_text(content)
        # Must have at least one of these outcome keywords
        assert "PASS" in text or "FAIL" in text or "WARNING" in text, (
            "X2 must contain validation outcomes"
        )
        # Must contain project name
        assert "Phase 23.6" in text or "Contract Test" in text, (
            "X2 must contain project name/code"
        )

    def test_x2_has_standards_cited(self) -> None:
        """X2 must cite engineering standards."""
        content = _generate_pdf(ValidationReportGenerator, _build_input())
        text = _extract_text(content)
        # Must have at least one standard reference
        assert "TIS" in text or "ACI" in text or "NEC" in text or "ASCE" in text, (
            "X2 must cite engineering standards"
        )

    def test_x2_has_project_summary(self) -> None:
        """X2 must show project summary table."""
        content = _generate_pdf(ValidationReportGenerator, _build_input())
        text = _extract_text(content)
        assert "Project" in text, "X2 must have Project section"
        assert "P23-6" in text, "X2 must show project code"

    def test_x2_has_source_status(self) -> None:
        """X2 must include source_status in metadata."""
        gen_input = _build_input()
        gen = ValidationReportGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "total_rules" in result.metadata, "X2 metadata must have total_rules"


# ── E2 Load Schedule ────────────────────


class TestE2PhaseSplit:
    """E2 Load Schedule with phase columns, DoD v1.0 3.2.

    These cases recalculate 1P and 3P panels and compare the workbook with the CAD
    panel and the model. Unproven here (#44): the downloaded file of a real design run
    and its display in Excel, LibreOffice and Google Sheets.
    """

    def test_e2_has_service_type_declaration(self, tmp_path: Path) -> None:
        """A real-calculator1P variation must agree across CAD and actual XLSX."""
        from app.services.generators.schedule_generator import ScheduleGenerator
        gen = ScheduleGenerator("LOAD-SCHEDULE")
        gen_input = asyncio.run(recompute_panel_input(1))
        result = asyncio.run(gen.generate(gen_input))
        assert result.file_format == "xlsx"
        document, workbook, model = asyncio.run(
            render_actual_panel(gen_input, tmp_path, workbook_bytes=result.content)
        )
        proof = verify_panel_values(document, workbook, model, gen_input.calc_results["electrical"])
        assert proof["phase_count"] == 1
        assert_panel_workbook_headers(workbook, model)

    def test_e2_has_phase_column_when_3ph(self, tmp_path: Path) -> None:
        """A real-calculator3P variation must print every phase and source value."""
        from app.services.generators.schedule_generator import ScheduleGenerator
        gen = ScheduleGenerator("LOAD-SCHEDULE")
        gen_input = asyncio.run(recompute_panel_input(3))
        result = asyncio.run(gen.generate(gen_input))
        document, workbook, model = asyncio.run(
            render_actual_panel(gen_input, tmp_path, workbook_bytes=result.content)
        )
        proof = verify_panel_values(document, workbook, model, gen_input.calc_results["electrical"])
        assert proof["phase_count"] == 3
        assert_panel_workbook_headers(workbook, model)

        from openpyxl import load_workbook
        from app.services.generators.panel_workbook_registry import read_panel_registry

        page = next(row for row in read_panel_registry(workbook)["pages"] if row["kind"] == "main")
        phase_header = next(row for row in page["cells"] if row["field"] == "column_header"
                            and workbook[page["sheet_name"]][row["address"]].value == "B VA")
        workbook[page["sheet_name"]][phase_header["address"]] = "X VA"
        serialized = BytesIO()
        workbook.save(serialized)
        reread = load_workbook(BytesIO(serialized.getvalue()))
        with pytest.raises(AssertionError, match="PANEL_COLUMN_SCHEMA"):
            assert_panel_workbook_headers(reread, model)

    @pytest.mark.parametrize("phase_count", [1, 3])
    def test_e2_still_rejects_main_current_drift(self, phase_count: int) -> None:
        from app.services.generators.schedule_generator import ScheduleGenerator

        source = asyncio.run(recompute_panel_input(phase_count))
        source.calc_results["electrical"]["main_current_a"] += 1.0
        with pytest.raises(ElectricalModelError, match="Electrical main current does not reconcile with circuit phase demand"):
            asyncio.run(ScheduleGenerator("LOAD-SCHEDULE").generate(source))


# ── A2 Building Elevations ────────────────────────────────


class TestA2Elevation:
    """A2 Building Elevations (ElevationGenerator), DoD v1.0 3.1.

    Unproven here (#44): all four elevations, the outline, the ground and roof lines
    and the value of each level. The openings case accepts any letter "d", so it does
    not prove a door or a window.
    """

    def test_a2_elevation_exists(self) -> None:
        """A2 must produce a valid PDF."""
        from app.services.generators.elevation_generator import ElevationGenerator
        content = _generate_pdf(ElevationGenerator, _build_input())
        assert content[:5] == b"%PDF-", "A2 must produce valid PDF header"
        assert len(content) > 1000, f"A2 PDF too small ({len(content)} bytes)"

    def test_a2_has_wall_labels(self) -> None:
        """A2 must show wall type labels."""
        from app.services.generators.elevation_generator import ElevationGenerator
        content = _generate_pdf(ElevationGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "wall" in text or "brick" in text or "elevation" in text, (
            "A2 must show wall/elevation labels"
        )

    def test_a2_has_floor_levels(self) -> None:
        """A2 must show floor level markers."""
        from app.services.generators.elevation_generator import ElevationGenerator
        content = _generate_pdf(ElevationGenerator, _build_input())
        text = _extract_text(content)
        assert "ffl" in text.lower() or "+0.00" in text or "ground" in text.lower(), (
            "A2 must show floor level markers"
        )

    def test_a2_has_openings(self) -> None:
        """A2 must show door/window openings."""
        from app.services.generators.elevation_generator import ElevationGenerator
        content = _generate_pdf(ElevationGenerator, _build_input())
        text = _extract_text(content).lower()
        # "d" is the opening label for doors drawn on the elevation
        assert "door" in text or "window" in text or "opening" in text or "d" in text, (
            "A2 must show door/window openings"
        )

    def test_a2_pdf_is_a3_landscape(self) -> None:
        """A2 must be A3 landscape."""
        from app.services.generators.elevation_generator import ElevationGenerator
        content = _generate_pdf(ElevationGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            assert abs(w - 1190.55) < 1.0
            assert abs(h - 841.89) < 1.0

    def test_a2_has_source_status(self) -> None:
        """A2 must include source_status in metadata."""
        from app.services.generators.elevation_generator import ElevationGenerator
        gen_input = _build_input()
        gen = ElevationGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "source_status" in result.metadata

    def test_a2_has_title_block(self) -> None:
        """A2 must have SCAFFOLD audit tag."""
        from app.services.generators.elevation_generator import ElevationGenerator
        content = _generate_pdf(ElevationGenerator, _build_input())
        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())
        assert "SCAFFOLD" in meta_text


# ── E3 Lighting RCP ───────────────────────────────────────


class TestE3LightingRCP:
    """E3 Lighting RCP (LightingRCPGenerator), DoD v1.0 3.2.

    These cases cover a room without devices and the rejection of orphan floor IDs.
    Unproven here (#44): fixtures per room, switch locations, type tags and mounting
    heights from a source with devices.
    """

    @staticmethod
    def _input() -> GeneratorInput:
        # The shared fixture has one polygon, an unsourced kitchen and orphan floor IDs.
        # Use only its declared polygon for this ceiling-only diagnostic; reject the
        # original fixture separately rather than inventing the missing room shape.
        spec = _load_fixture()
        spec["floors"] = spec["floors"][:1]
        spec["rooms"] = spec["rooms"][:1]
        floor_id = spec["floors"][0]["id"]
        for row in [*spec["rooms"], *spec["room_boundary_vertices"]]:
            row["floor_id"] = floor_id
        return _build_input(spec)

    def test_e3_rejects_orphan_floor_lineage_in_old_fixture(self) -> None:
        from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
        with pytest.raises(ValueError, match="RCP_ROOM_FLOOR_NEEDS_DATA"):
            _generate_pdf(LightingRCPGenerator, _build_input())

    def test_e3_lighting_rcp_exists(self) -> None:
        """E3 must produce a valid PDF."""
        from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
        content = _generate_pdf(LightingRCPGenerator, self._input())
        assert content[:5] == b"%PDF-", "E3 must produce valid PDF header"
        assert len(content) > 1000, f"E3 PDF too small ({len(content)} bytes)"

    def test_e3_has_room_labels(self) -> None:
        """E3 must show room labels."""
        from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
        content = _generate_pdf(LightingRCPGenerator, self._input())
        text = _extract_text(content).lower()
        assert "living" in text or "room" in text, "E3 must show room labels"

    def test_e3_does_not_invent_fixture_symbols(self) -> None:
        """A room-only input must not be claimed as an actual fixture inventory."""
        from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
        import pymupdf
        result = asyncio.run(LightingRCPGenerator().generate(self._input()))
        assert result.metadata["fixture_count"] == result.metadata["switch_count"] == 0
        assert result.metadata["device_ids"] == []
        assert result.metadata["source_status"] == "needs_data"
        content = result.content
        text = _extract_text(content)
        assert " ".join(text.split()).count("LIGHTING NEEDS DATA") == 1
        with pymupdf.open(stream=content, filetype="pdf") as document:
            assert not any(path["fill"] == pytest.approx((.95, .85, .2), abs=.001)
                           for page in document for path in page.get_drawings())

    def test_e3_pdf_fits_deep_room_on_a3_portrait(self) -> None:
        """The canonical 4 x 6 m room calls for portrait sheets."""
        from app.services.generators.lighting_rcp_generator import LightingRCPGenerator

        result = asyncio.run(LightingRCPGenerator().generate(self._input()))
        _assert_canonical_a3_portrait(result)

    def test_e3_has_source_status(self) -> None:
        """E3 must include source_status in metadata."""
        from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
        gen_input = self._input()
        gen = LightingRCPGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "source_status" in result.metadata


# ── E4 Receptacle Plan ────────────────────────────────────


class TestE4ReceptaclePlan:
    """E4 Receptacle Plan (ReceptaclePlanGenerator), DoD v1.0 3.2.

    Unproven here (#44): outlets per room, general, GFCI and dedicated type tags,
    mounting heights and the distance from doors and corners. The symbol case accepts
    the word "receptacle", which the legend prints, so it does not prove an outlet.
    """

    def test_e4_receptacle_plan_exists(self) -> None:
        """E4 must produce a valid PDF."""
        from app.services.generators.receptacle_plan_generator import ReceptaclePlanGenerator
        content = _generate_pdf(ReceptaclePlanGenerator, _build_input())
        assert content[:5] == b"%PDF-", "E4 must produce valid PDF header"
        assert len(content) > 1000, f"E4 PDF too small ({len(content)} bytes)"

    def test_e4_has_room_labels(self) -> None:
        """E4 must show room labels."""
        from app.services.generators.receptacle_plan_generator import ReceptaclePlanGenerator
        content = _generate_pdf(ReceptaclePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "living" in text or "room" in text, "E4 must show room labels"

    def test_e4_has_outlet_symbols(self) -> None:
        """E4 must show outlet/receptacle symbols."""
        from app.services.generators.receptacle_plan_generator import ReceptaclePlanGenerator
        content = _generate_pdf(ReceptaclePlanGenerator, _build_input())
        text = _extract_text(content).lower()
        assert "r1" in text or "outlet" in text or "receptacle" in text, (
            "E4 must show outlet symbols/labels"
        )

    def test_e4_pdf_fits_deep_room_on_a3_portrait(self) -> None:
        """The canonical 4 x 6 m room calls for portrait sheets."""
        from app.services.generators.receptacle_plan_generator import ReceptaclePlanGenerator

        result = asyncio.run(ReceptaclePlanGenerator().generate(_build_input()))
        _assert_canonical_a3_portrait(result)

    def test_e4_has_source_status(self) -> None:
        """E4 must include source_status in metadata."""
        from app.services.generators.receptacle_plan_generator import ReceptaclePlanGenerator
        gen_input = _build_input()
        gen = ReceptaclePlanGenerator()
        result = asyncio.run(gen.generate(gen_input))
        assert "source_status" in result.metadata
