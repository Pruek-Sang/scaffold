"""Future document-quality contracts from File 02.

The current suite already opens generated PDF, XLSX, DXF, and ZIP artifacts.
These cases capture the construction-ready semantic gates that are not yet safe
to make blocking in the current CI path.
"""

from __future__ import annotations

from io import BytesIO
import uuid

import openpyxl
import pytest

pytestmark = [pytest.mark.future, pytest.mark.golden_full]


@pytest.mark.skip(reason="GitHub #43: PDF/A validation is not wired into exports yet.")
def test_pdf_exports_validate_against_pdfa_profile() -> None:
    """Every discipline PDF should pass the selected archival PDF profile."""

    raise AssertionError(
        "Run PDF/A validation for owner, engineer, and contractor PDF artifacts."
    )


@pytest.mark.asyncio
async def test_architecture_door_and_window_schedules_match_brief() -> None:
    """A3/A4 rows must be emitted from the geometry selected for this run."""
    from app.services.generators.base import (
        DXFCompositionInput,
        DXFFloorInput,
        GeneratorInput,
    )
    from app.services.generators.door_window_schedule_generator import (
        DoorWindowScheduleGenerator,
    )

    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    wall_id = uuid.uuid4()
    door_id = uuid.uuid4()
    window_id = uuid.uuid4()
    source_openings = [
        {
            "id": door_id,
            "room_id": room_id,
            "opening_type": "door",
            "opening_subtype": "entry_single_swing",
            "width_mm": 900,
            "height_mm": 2100,
            "sill_height_mm": 0,
            "position_along_wall_mm": 1250,
            "host_wall_segment_id": wall_id,
            "swing_direction": "inward",
            "swing_side": "right",
            "status": "preliminary",
        },
        {
            "id": window_id,
            "room_id": room_id,
            "opening_type": "window",
            "opening_subtype": "sliding",
            "width_mm": 1500,
            "height_mm": 1200,
            "sill_height_mm": 900,
            "position_along_wall_mm": 2500,
            "host_wall_segment_id": wall_id,
            "status": "preliminary",
        },
    ]
    generator_input = GeneratorInput(
        project_id=project_id,
        project_name="Geometry Scenario House",
        project_code="GEO-01",
        design_run_id=run_id,
        spec_id=spec_id,
        spec_version=1,
        dxf_composition=DXFCompositionInput(
            building_id=project_id,
            profile="architectural_baseline",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0,
                    footprint=[],
                    rooms=[{"id": room_id, "name": "Living Room"}],
                    wall_segments=[
                        {
                            "id": wall_id,
                            "segment_order": 1,
                            "wall_type_code": "EXT",
                        }
                    ],
                    openings=source_openings,
                )
            ],
        ),
    )

    for document_code, expected_id, expected_width in (
        ("A3", str(door_id), 900),
        ("A4", str(window_id), 1500),
    ):
        result = await DoorWindowScheduleGenerator(document_code).generate(
            generator_input
        )
        workbook = openpyxl.load_workbook(BytesIO(result.content), data_only=False)
        worksheet = workbook.active
        data_rows = [
            row
            for row in worksheet.iter_rows(min_row=6, values_only=True)
            if row[0] and row[0] != "TOTAL OPENINGS"
        ]
        assert len(data_rows) == 1
        assert data_rows[0][5] == expected_width
        assert data_rows[0][11] == expected_id
        assert result.metadata["opening_ids"] == [expected_id]

    source_openings[0]["width_mm"] = 1050
    changed = await DoorWindowScheduleGenerator("A3").generate(generator_input)
    changed_sheet = openpyxl.load_workbook(BytesIO(changed.content)).active
    assert changed_sheet.cell(row=6, column=6).value == 1050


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
    with mock.patch.object(Path, "exists", return_value=False), \
         mock.patch.object(pdfmetrics, "getRegisteredFontNames", return_value=[]):
        font_name = get_pdf_font_name(bold=False)
        assert font_name == "Helvetica"

    # Case 2: When candidate exists and is successfully registered
    with mock.patch.object(Path, "exists", return_value=True), \
         mock.patch.object(pdfmetrics, "registerFont") as mock_register, \
         mock.patch.object(pdfmetrics, "getRegisteredFontNames", return_value=[]), \
         mock.patch("app.services.generators.pdf_fonts.TTFont"):
        font_name = get_pdf_font_name(bold=False)
        assert font_name == "Sarabun"
        mock_register.assert_called_once()


def test_pdf_floor_plan_embeds_sarabun_font_when_font_asset_exists() -> None:
    """Generated PDF artifacts must embed Sarabun when Thai text appears.
    
    DoD v1.1 §10.1: Thai PDF must use Sarabun, not Helvetica fallback.
    Font assets are now bundled in src/backend/app/assets/fonts/.
    Docker image copies them via Dockerfile.backend.
    """
    from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
    from app.services.generators.base import GeneratorInput
    import io
    import uuid

    gen = FloorPlanPDFGenerator()
    test_input = GeneratorInput(
        project_id=uuid.uuid4(),
        project_name="ทดสอบฟอนต์ไทย",
        project_code="FONT-TEST",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        rooms=[{"name": "ห้องนอน", "x": 0, "y": 0, "width_m": 4, "length_m": 5}],
        calc_results={"architecture": {"rooms": [{"name": "ห้องนอน", "x": 0, "y": 0, "width_m": 4, "length_m": 5}]}},
        spec_json={
            "rooms": [{"name": "ห้องนอน", "x": 0, "y": 0, "width": 4, "length": 5, "floor": "ชั้น 1", "room_id": "R1"}],
        },
    )
    import asyncio
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            result = pool.submit(asyncio.run, gen.generate(test_input)).result()
    else:
        result = asyncio.run(gen.generate(test_input))
    assert result.file_format == "pdf"
    assert len(result.content) > 1000

    # Parse PDF and check font embedding
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(result.content))
    assert len(reader.pages) > 0

    font_found = False
    for page in reader.pages:
        resources = page.get("/Resources", {})
        fonts = resources.get("/Font", {})
        if fonts:
            for font_ref in fonts.values():
                font_obj = font_ref.get_object() if hasattr(font_ref, "get_object") else font_ref
                if isinstance(font_obj, dict):
                    base_font = str(font_obj.get("/BaseFont", ""))
                    if "sarabun" in base_font.lower() or "thsarabun" in base_font.lower():
                        font_found = True
                        break
        if font_found:
            break

    assert font_found, (
        "PDF must embed Sarabun font for Thai text. "
        "Helvetica fallback is NOT acceptable per DoD v1.1 §10.1. "
        "Check that src/backend/app/assets/fonts/Sarabun-Regular.ttf exists."
    )


@pytest.mark.skip(reason="M5 (2026-11-01): ZIP manifest SHA-256 checksums depend on manifest checksum pipeline. v1.1 §4 format integrity. GitHub #43.")
def test_zip_manifest_hashes_match_archive_entries() -> None:
    """ZIP manifest checksums must match the bytes of every archived artifact."""

    raise AssertionError(
        "Read manifest hashes and compare them against SHA-256 of each ZIP entry."
    )
