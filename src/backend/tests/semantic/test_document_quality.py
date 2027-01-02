"""PDF/A, Thai fonts, engineering references, schedules and BOQ readback."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import uuid

import openpyxl
import pytest

from app.services.exports import DOCUMENT_GENERATORS
from tests.helpers.boq_workbook_readback import corrupt_workbook_cell, read_boq_workbook
from tests.helpers.pdfa_validator import validate_pdfa_file
from tests.semantic.test_future_document_quality import actual_document_source, captured_pdf_source

pytestmark = [pytest.mark.golden_full]

PDF_CODES = tuple(sorted(code for code, factory in DOCUMENT_GENERATORS.items()
                         if factory().file_format() == "pdf"))


@pytest.mark.current
@pytest.mark.parametrize("roof_source", ["legacy_absent", "explicit_layout"])
def test_captured_geometry_restoration_preserves_all_values_and_optional_roof_source(roof_source: str) -> None:
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = fixture.read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    payload = json.loads(raw)
    original_geometry = deepcopy(payload["geometry_data"])
    if roof_source == "explicit_layout":
        from tests.helpers.report_roof_drainage import explicit_plan_layout

        for row in payload["geometry_data"]["roof_planes"]:
            identity = str(uuid.uuid4())
            row["roof_plane_id"] = identity
            row["drainage_layout"] = explicit_plan_layout({"id": identity,
                "properties": {"solved_geometry": row["solved_geometry"]}})
    expected = deepcopy(payload["geometry_data"])
    for road in expected["road_frontages"]:
        road.setdefault("source_status", None)
    for row in expected["roof_planes"]:
        row.setdefault("roof_plane_id", None)
        row.setdefault("drainage_layout", None)
        row.setdefault("drainage_hydraulics", None)
    encoded = json.dumps(payload).encode()
    source = captured_pdf_source(encoded)
    assert json.dumps(asdict(source.geometry_data), sort_keys=True) == json.dumps(expected, sort_keys=True)
    assert fixture.read_bytes() == raw
    assert json.loads(raw)["geometry_data"] == original_geometry
    if roof_source == "explicit_layout":
        untouched = captured_pdf_source(encoded)
        source.geometry_data.roof_planes[0].drainage_layout["outlets"][0]["diameter_mm"] += 10
        assert json.dumps(asdict(untouched.geometry_data), sort_keys=True) == json.dumps(expected, sort_keys=True)


@pytest.mark.current
@pytest.mark.asyncio
@pytest.mark.parametrize("document_code", PDF_CODES)
async def test_pdf_exports_validate_against_pdfa_profile(document_code: str, tmp_path: Path) -> None:
    """Run actual registered PDF producers from an immutable real API capture."""
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = fixture.read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    source = captured_pdf_source(raw)
    before = asdict(source)
    result = await DOCUMENT_GENERATORS[document_code]().generate(source)
    assert result.document_code == document_code and result.file_format == "pdf"
    assert result.file_size_bytes == len(result.content)
    assert asdict(source) == before and fixture.read_bytes() == raw
    path = tmp_path / f"{document_code}.pdf"
    path.write_bytes(result.content)
    # The assumptions document carries its values as a JSON file, which only part 3 allows.
    validate_pdfa_file(path, part=3 if document_code == "ASSUMPTION-REGISTER" else 2)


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
        assert data_rows[0][11] == {"A3": "D01", "A4": "W01"}[document_code]
        assert result.metadata["opening_ids"] == [expected_id]

    source_openings[0]["width_mm"] = 1050
    changed = await DoorWindowScheduleGenerator("A3").generate(generator_input)
    changed_sheet = openpyxl.load_workbook(BytesIO(changed.content)).active
    assert changed_sheet.cell(row=6, column=6).value == 1050


@pytest.mark.current
@pytest.mark.asyncio
async def test_c3_uses_same_frozen_roof_reference_as_structural_report(actual_document_source):
    from pypdf import PdfReader

    from app.services.calculators.roof_design_first import resolve_residential_inputs
    from app.services.calculators.roof_parameter_register import KEY, build_roof_parameter_register

    source = actual_document_source
    geometry = source.spec_json["architecture_geometry"]
    roof = resolve_residential_inputs(
        geometry, {"wind_reference_kn_m2": {"value": 1.2, "source": "user"}},
        {"ground_elevation_mm": 0.0}, floor_count=2, structure_type="concrete_frame",
    )
    assert roof is not None and roof["wind_reference"]["value_kn_m2"] == 1.2
    source.spec_json["residential_roof_design_inputs"] = roof
    architecture = source.calc_results["architecture"]
    architecture["residential_roof_design_inputs"] = deepcopy(roof)
    architecture[KEY] = build_roof_parameter_register(roof, geometry, architecture.get("roof_design_first_report"))
    source.calc_results["civil"].update(roof_live_load_kn_m2=0.75, wind_load_kn_m2=0.8)

    c3 = await DOCUMENT_GENERATORS["C3"]().generate(source)
    structural = await DOCUMENT_GENERATORS["STR-CALC"]().generate(source)
    report = c3.metadata["roof_design_load_basis"]
    assert report["profile_id"] == roof["profile_id"]
    assert report["ordinary_roof_live_kn_m2"] == 1.0
    assert report["reference_wind_pressure_kn_m2"] == 1.2
    assert report["wind_reference_status"] == "INPUT_RESOLVED"
    for result in (c3, structural):
        text = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(result.content)).pages)
        assert "Reference wind pressure" in text and "1.2" in text
        assert "Ordinary Roof Live" in text


@pytest.mark.current
@pytest.mark.asyncio
async def test_owner_summary_preserves_explicit_runtime_budget_and_lot(actual_document_source):
    from pypdf import PdfReader

    source = actual_document_source
    source.spec_json["budget_thb"] = {"value": 2500000.0, "provenance": {"source": "user"}}
    source.spec_json["land_area_sqw"] = {"value": 50.0, "provenance": {"source": "user"}}
    result = await DOCUMENT_GENERATORS["OWNER-SUMMARY"]().generate(source)
    text = " ".join(" ".join((page.extract_text() or "").split()) for page in PdfReader(BytesIO(result.content)).pages)
    assert "2,500,000.00 THB" in text
    assert "ขนาดที่ดิน · Lot Area 50 sq.w. (200.00 m²) · 50 ตร.ว." in text


@pytest.mark.current
@pytest.mark.asyncio
async def test_x2_lists_every_note_and_keeps_circuit_failures(actual_document_source):
    from pypdf import PdfReader

    from app.services.calculators.rcd_checker import check_calculated_circuit_rcd

    source = actual_document_source
    source.calc_results["electrical"]["warnings"] = [f"Preliminary design note {index}" for index in range(20)]
    source.calc_results["rcd_compliance"] = check_calculated_circuit_rcd([
        {"circuit_id": circuit_id, "requires_rcd": True, "rcd_type": "RCBO 100mA"}
        for circuit_id in ("C-04", "C-06")
    ])
    result = await DOCUMENT_GENERATORS["X2"]().generate(source)
    text = " ".join(
        " ".join((page.extract_text() or "").split())
        for page in PdfReader(BytesIO(result.content)).pages
    )
    assert "2 circuits assessed / 2 findings" in text
    assert all(f"Preliminary design note {index} " in text for index in range(20))
    for circuit_id in ("C-04", "C-06"):
        assert re.search(rf"RCD violation \({circuit_id}\): [^:]+30 mA\. FAIL", text)


@pytest.mark.current
@pytest.mark.asyncio
async def test_e4_subtitles_count_ink_and_disclose_missing_room_geometry(actual_document_source):
    from pypdf import PdfReader
    from app.services.generators.lighting_rcp_generator import _short_room_caption

    source = actual_document_source
    assert source.dxf_composition is not None
    source.dxf_composition.floors[0].rooms.append({
        "id": "pending-outlets-control", "name": "Room Pending Geometry", "type": "bedroom", "area_m2": 24.0,
    })
    result = await DOCUMENT_GENERATORS["E4"]().generate(source)
    pages = PdfReader(BytesIO(result.content)).pages
    assert len(pages) == len(source.dxf_composition.floors)
    for page, floor in zip(pages, source.dxf_composition.floors, strict=True):
        lines = [line.strip() for line in page.extract_text().splitlines()]
        schedule_start = next(i for i, line in enumerate(lines)
                              if "RECEPTACLE SCHEDULE" in line or line.startswith("รายการเต้ารับ "))
        plan = " ".join(" ".join(lines[:schedule_start]).split())
        placed = re.findall(r"(?<!\S)R\d+(?!\S)", plan)
        devices = [device for device in source.dxf_composition.devices
                   if device.device_type == "receptacle" and device.floor_number == floor.floor_number]
        schedule = lines[schedule_start:]
        # A PDF reader can return one line per cell or a complete table row.
        # The printed tag and source label begin each row in either representation.
        rows = re.split(r"(?<!\S)(R\d+)\s+(?=R-C-)", " ".join(schedule))
        scheduled = rows[1::2]
        details = dict(zip(scheduled, rows[2::2], strict=True))
        assert placed and len(set(placed)) == len(placed) == len(devices)
        assert sorted(scheduled) == sorted(placed)
        rooms = {str(room["id"]): room["name"] for room in floor.rooms}
        ordered = sorted(devices, key=lambda d: (round(d.x_mm, 2), round(d.y_mm, 2), d.label or ""))
        for index, device in enumerate(ordered, start=1):
            row = " ".join(details[f"R{index}"].split())
            assert device.label and row.split()[0] == device.label
            room_name = rooms[device.room_id]
            assert re.search(rf"(?<!\S){re.escape(room_name)}(?!\S)", row), (device.label, room_name, row)
        for room in floor.rooms:
            count = sum(device.room_id == str(room["id"]) for device in devices)
            expected = f"{count} outlet" if count == 1 else f"{count} outlets"
            name = room["name"]
            # PDF extraction can concatenate adjacent captions at the same height.
            # Match the entire caption plus its own exact subtitle, including pluralization.
            captions = "|".join(re.escape(value) for value in (name, _short_room_caption(name)))
            notes = re.findall(rf"(?<!\S)(?:{captions})\s+(\d+ outlets?|Outlets pending)(?!\S)", plan)
            assert notes == [expected if count else "Outlets pending"], (name, notes, count)
        assert len(re.findall(r"(?<!\S)(?:\d+ outlets?|Outlets pending)(?!\S)", plan)) == len(floor.rooms)
        printed_source_labels = re.findall(r"(?<!\S)R-C-[^\s/]+", " ".join(schedule))
        assert sorted(printed_source_labels) == sorted(device.label for device in devices)


@pytest.mark.current
@pytest.mark.asyncio
async def test_e4_discloses_missing_placement_inventory(actual_document_source):
    from pypdf import PdfReader

    source = actual_document_source
    assert source.dxf_composition is not None
    source.dxf_composition.devices.clear()
    result = await DOCUMENT_GENERATORS["E4"]().generate(source)
    assert result.metadata["source_status"] == "needs_data"
    for page in PdfReader(BytesIO(result.content)).pages:
        lines = [line.strip() for line in page.extract_text().splitlines()]
        assert "Outlets pending" in lines
        assert not any(re.fullmatch(r"R\d+|\d+ outlets?", line) for line in lines)


@pytest.mark.current
@pytest.mark.asyncio
@pytest.mark.parametrize("document_code", ["BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC", "BOQ-DW"])
async def test_xlsx_exports_preserve_formulas_units_and_totals(actual_document_source, document_code: str) -> None:
    """Every persisted row/formula/unit/cache, not native Excel or price approval."""
    source = actual_document_source
    before = asdict(source)
    result = await DOCUMENT_GENERATORS[document_code]().generate(source)
    assert result.document_code == document_code and result.file_format == "xlsx"
    assert result.file_size_bytes == len(result.content) and asdict(source) == before
    receipt = read_boq_workbook(result.content, document_code, source.boq_items, {
        key: str(getattr(source, key)) for key in ("project_id", "spec_id", "design_run_id")
    }, expect_house_review=document_code == "BOQ-ARCH")
    assert receipt["rows"] == sum(item["discipline"] in {
        "BOQ-ARCH": {"architecture"}, "BOQ-ELEC": {"electrical"}, "BOQ-SAN": {"sanitary"},
        "BOQ-CONC": {"civil", "structural"}, "BOQ-DW": {"door_window"}}[document_code] for item in source.boq_items)


@pytest.mark.current
@pytest.mark.asyncio
@pytest.mark.parametrize("mutation,expected", [
    ("formula", "BOQ_FORMULA"), ("literal", "BOQ_FORMULA"),
    ("unit", "BOQ_UNIT_OR_SOURCE"), ("cache", "BOQ_CACHE"),
    ("total", "BOQ_TOTAL_FORMULA"), ("quantity", "BOQ_NUMERIC_SOURCE"),
])
async def test_actual_boq_reader_rejects_single_cell_corruption(actual_document_source, mutation: str, expected: str) -> None:
    source = actual_document_source
    result = await DOCUMENT_GENERATORS["BOQ-ARCH"]().generate(source)
    lineage = {key: str(getattr(source, key)) for key in ("project_id", "spec_id", "design_run_id")}
    # This frozen input contains a whole-house review but no later regional or budget books.
    receipt = read_boq_workbook(result.content, "BOQ-ARCH", source.boq_items, lineage, expect_house_review=True)
    row = receipt["data_rows"][0]
    coordinate, field, value = {
        "formula": (f"H{row}", "f", f"E{row}*G{row+1}"),
        "literal": (f"H{row}", "text", "1872"),
        "unit": (f"F{row}", "text", "wrong-unit"),
        "cache": (f"H{row}", "v", "999999"),
        "total": (receipt["total_cell"], "f", "SUM(H1:H1)"),
        "quantity": (f"E{row}", "v", "999999"),
    }[mutation]
    changed = corrupt_workbook_cell(result.content, coordinate, field, value)
    with pytest.raises(AssertionError, match=expected):
        read_boq_workbook(changed, "BOQ-ARCH", source.boq_items, lineage, expect_house_review=True)


@pytest.mark.current
@pytest.mark.golden_fast
def test_pdf_font_helper_selects_sarabun_when_asset_exists() -> None:
    """Verify fallback and the packaged Thai font registration path."""
    from unittest import mock

    from app.services.generators import pdf_fonts

    metrics = pdf_fonts.pdfmetrics
    with (mock.patch.object(metrics, "getRegisteredFontNames", return_value=[]),
          mock.patch.object(metrics, "registerFont") as register,
          mock.patch.object(pdf_fonts, "ThaiTTFont") as factory):
        with mock.patch.object(pdf_fonts, "THAI_FONT_CANDIDATES", ()):
            assert pdf_fonts.get_pdf_font_name() == "Helvetica"
        register.assert_not_called()
        factory.assert_not_called()

        packaged = pdf_fonts.APP_DIR / "assets" / "fonts" / "Sarabun-Regular.ttf"
        assert packaged.is_file()
        assert pdf_fonts.get_pdf_font_name() == "Sarabun"
        factory.assert_called_once_with("Sarabun", str(packaged))
        register.assert_called_once_with(factory.return_value)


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


@pytest.mark.current
def test_pv_ready_replay_requires_every_original_device_reference(actual_document_source) -> None:
    from app.services.generators.drawing_set_model import DrawingSetModelError, build_drawing_set_model
    from app.services.generators.electrical_models import build_electrical_models

    source = actual_document_source
    assert source.dxf_composition is not None
    devices = source.dxf_composition.devices
    pv, = [d for d in devices if d.topology_device_id == "PV-FUTURE"]
    expected = pv.source_ref["source_model_hash"]
    assert len(devices) == 80 and {d.source_ref["source_model_hash"] for d in devices} == {expected}
    before = asdict(source)
    model, _ = build_electrical_models(source)
    assert model.to_payload()["model_hash"] == expected
    assert asdict(source) == before
    fresh = deepcopy(source)
    fresh.dxf_composition = None
    current, _ = build_electrical_models(fresh)
    current_pv, = [d for d in current.devices if d.device_id == "PV-FUTURE"]
    assert current_pv.attributes["provision_status"] == "FUTURE_CONNECTION"
    assert current_pv.attributes["provision_reason"]
    assert current.to_payload()["model_hash"] != expected
    for key in ("provision_status", "provision_reason"):
        pv.properties[key] = current_pv.attributes[key]
        with pytest.raises(DrawingSetModelError, match="electrical_model_hash_mismatch"):
            build_drawing_set_model(source)
        del pv.properties[key]
    other = next(d for d in devices if d is not pv)
    other.source_ref["source_model_hash"] = current.to_payload()["model_hash"]
    with pytest.raises(DrawingSetModelError, match="electrical_model_hash_mismatch"):
        build_drawing_set_model(source)
