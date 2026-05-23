"""Future document-quality contracts from File 02.

The current suite already opens generated PDF, XLSX, DXF, and ZIP artifacts.
These cases capture the construction-ready semantic gates that are not yet safe
to make blocking in the current CI path.
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.future, pytest.mark.golden_full]


@pytest.mark.skip(reason="GitHub #43: PDF/A validation is not wired into exports yet.")
def test_pdf_exports_validate_against_pdfa_profile() -> None:
    """Every discipline PDF should pass the selected archival PDF profile."""

    raise AssertionError(
        "Run PDF/A validation for owner, engineer, and contractor PDF artifacts."
    )


@pytest.mark.skip(reason="M2 (2026-08-01): Door/window schedule exports depend on DB schema door/window placement data. GitHub #43.")
def test_architecture_door_and_window_schedules_match_brief() -> None:
    """Door and window schedule rows must match scenario room/program intent."""

    raise AssertionError(
        "Open schedule workbooks and compare door/window counts against scenarios.yaml."
    )


@pytest.mark.skip(reason="M2 (2026-08-01): BOQ XLSX formula-level assertions depend on formula engine. GitHub #43.")
def test_xlsx_exports_preserve_formulas_units_and_totals() -> None:
    """BOQ workbooks must preserve formulas, units, quantities, and totals."""

    raise AssertionError(
        "Load XLSX formulas and assert discipline totals reconcile to scenario outputs."
    )


@pytest.mark.skip(reason="GitHub #43: DXF round-trip CAD parser coverage is pending.")
def test_dxf_exports_round_trip_without_geometry_loss() -> None:
    """DXF files should reopen and retain layer, unit, and room geometry metadata."""

    raise AssertionError(
        "Reopen DXF output and compare geometry/layer counts to model-derived expectations."
    )


@pytest.mark.skip(reason="GitHub #43: current room model has no wall-face graph.")
def test_dxf_floor_plan_uses_two_face_wall_lines_from_wall_graph() -> None:
    """Construction DXF should draw both wall faces from canonical wall data."""

    raise AssertionError(
        "Generate A-WALL face lines from a wall graph, not room rectangle centerlines."
    )


@pytest.mark.skip(reason="GitHub #43: exterior wall loop model is not available yet.")
def test_dxf_exterior_wall_loop_is_closed_from_canonical_wall_model() -> None:
    """Exterior wall loop must close from canonical wall topology."""

    raise AssertionError(
        "Assert a closed exterior A-WALL loop after canonical walls are persisted."
    )


@pytest.mark.skip(reason="GitHub #43: RoomElement has no wall placement for openings yet.")
def test_dxf_door_and_window_blocks_carry_object_xdata() -> None:
    """Door/window blocks must include opening lineage and placement XDATA."""

    raise AssertionError(
        "Assert A-DOOR/A-WINDOW block inserts with source object XDATA."
    )


@pytest.mark.current
@pytest.mark.golden_fast
def test_pdf_font_helper_selects_sarabun_when_asset_exists() -> None:
    """Unit test: font infrastructure returns Sarabun when asset present, Helvetica otherwise.
    
    NOTE: This is unit coverage for the font *infrastructure* (pdf_fonts.py) only.
    It does NOT prove Thai text renders correctly in generated PDFs.
    Thai PDF DoD remains @future until a real Sarabun/Noto Sans Thai font asset
    is bundled and PDF parser/visual evidence proves Thai text renders.
    """
    from app.services.generators.pdf_fonts import get_pdf_font_name
    from unittest import mock
    from pathlib import Path
    from reportlab.pdfbase import pdfmetrics

    # Case 1: When no candidates exist, it should return Helvetica
    with mock.patch.object(Path, "exists", return_value=False):
        font_name = get_pdf_font_name(bold=False)
        assert font_name == "Helvetica"

    # Case 2: When candidate exists and is successfully registered
    with mock.patch.object(Path, "exists", return_value=True), \
         mock.patch.object(pdfmetrics, "registerFont") as mock_register, \
         mock.patch.object(pdfmetrics, "getRegisteredFontNames", return_value=[]), \
         mock.patch("app.services.generators.pdf_fonts.TTFont") as mock_ttfont:
        font_name = get_pdf_font_name(bold=False)
        assert font_name == "Sarabun"
        mock_register.assert_called_once()


@pytest.mark.skip(reason="M9 (2027-03-01) Font Asset Pipeline: real Sarabun/Noto Sans Thai asset must be bundled in Docker/runtime and generated PDFs must prove embedded Thai-readable text via parser/visual evidence. DoD v1.1 §10.1. F7.")
def test_pdf_floor_plan_embeds_sarabun_font_when_font_asset_exists() -> None:
    """Generated PDF artifacts must embed Sarabun/Noto Sans Thai and render Thai text correctly.
    
    This is the real DoD gate — not a mock test. Unblock when:
    - Sarabun or Noto Sans Thai .ttf is bundled in src/backend/app/assets/fonts/
    - Docker image includes the font asset
    - PDF parser extracts and proves Thai glyphs are embedded
    - Visual evidence confirms Thai text is readable in generated PDFs
    """

    raise AssertionError(
        "Generate a PDF with Thai text, parse it, and assert Sarabun font "
        "is embedded and Thai glyphs are present in the content stream."
    )


@pytest.mark.skip(reason="M5 (2026-11-01): ZIP manifest SHA-256 checksums depend on manifest checksum pipeline. v1.1 §4 format integrity. GitHub #43.")
def test_zip_manifest_hashes_match_archive_entries() -> None:
    """ZIP manifest checksums must match the bytes of every archived artifact."""

    raise AssertionError(
        "Read manifest hashes and compare them against SHA-256 of each ZIP entry."
    )
