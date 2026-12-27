"""
Unit tests for document generators (golden file approach).
===========================================================
Tests verify that:
  1. BOQ generators produce valid XLSX
  2. PDF generators produce valid PDFs
  3. DXF generator produces valid DXF
  4. AutoLISP generator produces valid LSP
  5. GeneratorInput building works correctly
"""

from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from copy import deepcopy
from types import SimpleNamespace
from typing import Any

import openpyxl
import ezdxf
import pytest
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.units import mm

from app.services.exports import _build_generator_input
from app.services.calculators.orchestrator import calculate_house
from app.services.design_runs import _attach_calculation_evidence
from app.services.mep_design_basis import build_mep_design_basis
from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFixtureInput,
    DXFFloorInput,
    DXFRoofInput,
    DXFRouteInput,
    DXFSiteBoundaryInput,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators import owner_summary_generator as owner_summary_pdf
from app.services.generators import floor_plan_pdf_generator as floor_plan_pdf
from app.services.generators import pump_calc_generator as pump_calc_pdf
from app.services.generators import sld_generator as sld_pdf
from app.services.generators import structural_calc_generator as structural_calc_pdf
from app.services.generators import validation_report_generator as validation_report_pdf
from app.services.generators.boq_generator import (
    BOQGenerator,
    generate_arch_boq,
    generate_elec_boq,
    generate_san_boq,
    generate_concrete_boq,
    generate_door_window_boq,
)
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.structural_calc_generator import StructuralCalcGenerator
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.sld_generator import SLDGenerator
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.drawing_conventions import (
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.autolisp_generator import (
    AutoLISPGenerator,
    build_autolisp_rooms,
)
from tests.helpers.format_validators import validate_xlsx_format
from tests.helpers.document_semantic_expectations import validate_document_semantics, panel_workbook_cells
from tests.helpers.cad_symbols import symbol_parts


# Override global seed_roles fixture — generator tests are pure Python (no DB)
@pytest.fixture(autouse=True)
def seed_roles():
    """No-op override: generator tests do not use DB."""
    return None


PRINT_FRIENDLY_PDF_MODULES = [
    owner_summary_pdf,
    structural_calc_pdf,
    sld_pdf,
    pump_calc_pdf,
    validation_report_pdf,
]


def _pdf_content_stream_text(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    chunks: list[str] = []
    for page in reader.pages:
        page_contents = page.get_contents()
        if page_contents is not None:
            chunks.append(page_contents.get_data().decode("latin-1", errors="replace"))
    return "\n".join(chunks)


def _pdf_text(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _pdf_vector_operator_count(content: bytes) -> int:
    stream_text = _pdf_content_stream_text(content)
    return sum(
        len(re.findall(rf"(?:^|\s){re.escape(operator)}(?:\s|$)", stream_text))
        for operator in ["m", "l", "re", "S", "c"]
    )


def _drawn_parts(entities: Any) -> list[Any]:
    """Open symbol blocks and give each drawn part the source data of its placement."""
    parts: list[Any] = []
    for entity in entities:
        if entity.dxftype() != "INSERT":
            parts.append(entity)
            continue
        for part in entity.virtual_entities():
            local = list(part.get_xdata("SCAFFOLD")) if part.has_xdata("SCAFFOLD") else []
            part.set_xdata("SCAFFOLD", [*entity.get_xdata("SCAFFOLD"), *local])
            parts.append(part)
    return parts


def _read_primary_dxf(
    result: GeneratorResult,
) -> tuple[ezdxf.document.Drawing, dict[str, Any] | None]:
    """Parse the first physical DXF from either supported delivery mode."""
    if result.file_format == "zip":
        with zipfile.ZipFile(io.BytesIO(result.content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            floor = manifest["floors"][0]
            content = bundle.read(floor["dxf_file"])
        return ezdxf.read(io.StringIO(content.decode("utf-8"))), manifest

    assert result.file_format == "dxf"
    return ezdxf.read(io.StringIO(result.content.decode("utf-8"))), None


def _with_truth_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Complete persisted BOQ fixtures; the renderer may not invent lineage."""
    completed: list[dict[str, Any]] = []
    for raw_row in rows:
        row = dict(raw_row)
        source_id = uuid.uuid4()
        unit_price = float(row["unit_price_thb"])
        row.update(
            {
                "item_id": str(uuid.uuid4()),
                "source_table": "calc_results",
                "source_id": str(source_id),
                "quantity_evidence_id": f"QTY-{source_id}",
                "quantity_source_status": "calculated",
                "price_snapshot": {
                    "price_source_status": "PROVISIONAL",
                    "unit_price": unit_price,
                    "currency": "THB",
                    "source_meta": {
                        "supplier": "Generator Test Catalog",
                        "source_url": "https://example.com/generator-test-catalog",
                        "captured_date": "2026-08-14",
                        "region": "TH",
                        "vat_basis": "VAT_INCLUDED",
                        "status": "PROVISIONAL",
                    },
                },
            }
        )
        completed.append(row)
    return completed


# ── Fixtures ───────────────────────────────────────────────────────────────


@pytest.fixture
def sample_input() -> GeneratorInput:
    """Create a standard GeneratorInput for testing."""
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    floor_id = uuid.uuid4()  # single floor for all rooms
    living_id = uuid.uuid4()
    master_id = uuid.uuid4()
    bathroom_id = uuid.uuid4()
    return GeneratorInput(
        project_id=project_id,
        project_name="Test House",
        project_code="TH-001",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        spec_id=spec_id,
        export_id=uuid.uuid4(),
        rooms=[
            {
                "id": living_id,
                "name": "Living",
                "width_m": 5.0,
                "length_m": 6.0,
                "type": "living_room",
                "area_m2": 30.0,
                "floor_id": floor_id,
                "floor_name": "Floor 1",
                "floor_number": 1,
                "source_spec_id": spec_id,
                "floor_source_spec_id": spec_id,
                "source_status": "user_provided",
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": str(living_id),
                    "source_field": "program",
                    "source_status": "user_provided",
                },
            },
            {
                "id": master_id,
                "name": "Master",
                "width_m": 4.0,
                "length_m": 5.0,
                "type": "master",
                "area_m2": 20.0,
                "floor_id": floor_id,
                "floor_name": "Floor 1",
                "floor_number": 1,
                "source_spec_id": spec_id,
                "floor_source_spec_id": spec_id,
                "source_status": "user_provided",
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": str(master_id),
                    "source_field": "program",
                    "source_status": "user_provided",
                },
            },
            {
                "id": bathroom_id,
                "name": "Bathroom",
                "width_m": 2.5,
                "length_m": 3.0,
                "type": "bathroom",
                "area_m2": 7.5,
                "floor_id": floor_id,
                "floor_name": "Floor 1",
                "floor_number": 1,
                "source_spec_id": spec_id,
                "floor_source_spec_id": spec_id,
                "source_status": "user_provided",
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": str(bathroom_id),
                    "source_field": "program",
                    "source_status": "user_provided",
                },
            },
        ],
        calc_results={
            "architecture": {
                "rooms": [
                    {
                        "name": "Living",
                        "width_m": 5.0,
                        "length_m": 6.0,
                        "area_m2": 30.0,
                        "type": "living_room",
                    },
                    {
                        "name": "Master",
                        "width_m": 4.0,
                        "length_m": 5.0,
                        "area_m2": 20.0,
                        "type": "master",
                    },
                    {
                        "name": "Bathroom",
                        "width_m": 2.5,
                        "length_m": 3.0,
                        "area_m2": 7.5,
                        "type": "bathroom",
                    },
                ],
                "gfa_m2": 57.5,
                "floor_count": 1,
                "total_nua_m2": 57.5,
            },
            "electrical": {
                "circuits": [
                    {
                        "name": "Living Power",
                        "type": "general",
                        "power_w": 2000,
                        "current_a": 9.1,
                        "wire_mm2": "2.5",
                        "mcb_a": 16,
                        "utilization_pct": 57,
                    },
                    {
                        "name": "Lighting",
                        "type": "lighting",
                        "power_w": 500,
                        "current_a": 2.3,
                        "wire_mm2": "1.5",
                        "mcb_a": 10,
                        "utilization_pct": 23,
                    },
                ],
                "main_breaker_a": 40,
                "total_demand_w": 2200,
                "total_demand_va": 2200,
                "demand_factor": 0.88,
                "spare_capacity_pct": 35,
            },
            "sanitary": {
                "source_status": "derived_preliminary",
                "daily_demand_l": 800,
                "demand_basis": {
                    "occupants": 4,
                    "demand_l_per_person_day": 200,
                    "special_demand_l": 0,
                    "formula": "Q_day_L=occupants*demand_L_per_person_day+special_demand_L",
                    "source_status": "calculated",
                },
                "tank": {
                    "volume_l": 960,
                    "recommended_tank_l": 1000,
                    "tank_unit_sizes_l": [1000],
                    "tank_count": 1,
                    "selection_status": "standard_single_tank",
                    "selection_method": "minimum_capacity_then_count",
                    "reserve_days": 1.0,
                    "safety_factor": 1.2,
                },
                "pump_power_w": 189.2,
                "pump_basis": {
                    "peak_flow_lpm": 40.5,
                    "calculation_peak_flow_lpm": 40.5039060888,
                    "flow_m3_s": 0.00067506510148,
                    "head_m": 20.0,
                    "efficiency": 0.70,
                    "fluid_density_kg_m3": 1000.0,
                    "gravity_m_s2": 9.81,
                    "hydraulic_power_formula": "P_W=rho_kg_m3*g_m_s2*Q_m3_s*H_m/eta",
                    "flow_input_precision": "unrounded_wsfu_demand_table_conversion",
                    "source_status": "calculated_from_preliminary_inputs",
                    "flow_formula_profile": "FRC-2017-P2903.6(1)-flush-tank/1",
                    "fixture_profile_id": "CPC-2016-T610.3-private/1",
                    "engineer_review_required": True,
                },
                "wsfu": {
                    "total_wsfu": 5.5,
                    "peak_flow_lpm": 40.5,
                    "calculation_peak_flow_lpm": 40.5039060888,
                    "peak_flow_gpm": 10.7,
                    "fixture_count": 4,
                    "fixture_profile_id": "CPC-2016-T610.3-private/1",
                    "demand_profile_id": "FRC-2017-P2903.6(1)-flush-tank/1",
                    "demand_lookup_method": "ceiling_table",
                },
                "fixture_count": 4,
                "dfu_total": 8.0,
                "route_constraints": {
                    "soil_diameter_mm": 100,
                    "waste_diameter_mm": 50,
                    "vent_diameter_mm": 50,
                    "supply_diameter_mm": 20,
                    "riser_supply_diameter_mm": 25,
                    "minimum_slope": "1:50",
                    "soil_slope_label": "1:100",
                    "slope_by_diameter_mm": {
                        "50": "1:50",
                        "75": "1:100",
                        "100": "1:100",
                    },
                    "drain_material": "PVC",
                    "vent_material": "PVC",
                    "supply_material": "PPR",
                    "sewer_destination": "septic_tank_or_public",
                    "cleanout_required": True,
                    "source_status": "profile_default",
                },
                "fixtures": [
                    {
                        "fixture_id": "FX-BATH-WC-01",
                        "room_id": str(bathroom_id),
                        "room_name": "Bathroom",
                        "fixture_type": "water_closet",
                        "floor_number": 1,
                        "quantity": 1,
                        "wsfu": 2.5,
                        "dfu": 3.0,
                        "drain_diameter_mm": 100,
                        "supply_diameter_mm": 20,
                        "vent_diameter_mm": 50,
                        "slope_label": "1:100",
                        "source_status": "calculated",
                    },
                    {
                        "fixture_id": "FX-BATH-LAV-01",
                        "room_id": str(bathroom_id),
                        "room_name": "Bathroom",
                        "fixture_type": "lavatory",
                        "floor_number": 1,
                        "quantity": 1,
                        "wsfu": 1.0,
                        "dfu": 1.0,
                        "drain_diameter_mm": 50,
                        "supply_diameter_mm": 20,
                        "vent_diameter_mm": 50,
                        "slope_label": "1:50",
                        "source_status": "calculated",
                    },
                    {
                        "fixture_id": "FX-BATH-SH-01",
                        "room_id": str(bathroom_id),
                        "room_name": "Bathroom",
                        "fixture_type": "shower",
                        "floor_number": 1,
                        "quantity": 1,
                        "wsfu": 2.0,
                        "dfu": 2.0,
                        "drain_diameter_mm": 50,
                        "supply_diameter_mm": 20,
                        "vent_diameter_mm": 50,
                        "slope_label": "1:50",
                        "source_status": "calculated",
                    },
                    {
                        "fixture_id": "FX-BATH-FD-01",
                        "room_id": str(bathroom_id),
                        "room_name": "Bathroom",
                        "fixture_type": "floor_drain",
                        "floor_number": 1,
                        "quantity": 1,
                        "wsfu": 0.0,
                        "dfu": 2.0,
                        "drain_diameter_mm": 50,
                        "supply_diameter_mm": 0,
                        "vent_diameter_mm": 50,
                        "slope_label": "1:50",
                        "source_status": "calculated",
                    },
                ],
            },
            "civil": {
                "slab_dead_load_kn_m2": 3.6,
                "total_dead_load_kn": 50.0,
                "total_live_load_kn": 30.0,
                "footing": {"required_area_m2": 1.5, "soil_bearing_kpa": 80.0},
            },
            "boq": {"items": []},
        },
        boq_items=_with_truth_rows(
            [
                {
                    "discipline": "architecture",
                    "section": "floor_finish",
                    "description": "Floor finish Living",
                    "quantity": 30.0,
                    "unit": "m²",
                    "unit_price_thb": 450.0,
                    "total_price_thb": 13500.0,
                },
                {
                    "discipline": "architecture",
                    "section": "floor_finish",
                    "description": "Floor finish Master",
                    "quantity": 20.0,
                    "unit": "m²",
                    "unit_price_thb": 450.0,
                    "total_price_thb": 9000.0,
                },
                {
                    "discipline": "electrical",
                    "section": "wiring",
                    "description": "Cable Living Power",
                    "quantity": 15.0,
                    "unit": "m",
                    "unit_price_thb": 85.0,
                    "total_price_thb": 1275.0,
                },
                {
                    "discipline": "sanitary",
                    "section": "fixture",
                    "description": "Water Closet",
                    "quantity": 2.0,
                    "unit": "ea",
                    "unit_price_thb": 3500.0,
                    "total_price_thb": 7000.0,
                },
                {
                    "discipline": "civil",
                    "section": "concrete",
                    "description": "Concrete floor slab",
                    "quantity": 8.5,
                    "unit": "m3",
                    "unit_price_thb": 2800.0,
                    "total_price_thb": 23800.0,
                },
                {
                    "discipline": "door_window",
                    "section": "doors",
                    "description": "D1 timber door",
                    "quantity": 3.0,
                    "unit": "ea",
                    "unit_price_thb": 5500.0,
                    "total_price_thb": 16500.0,
                },
                {
                    "discipline": "door_window",
                    "section": "windows",
                    "description": "W1 aluminium window",
                    "quantity": 5.0,
                    "unit": "ea",
                    "unit_price_thb": 4200.0,
                    "total_price_thb": 21000.0,
                },
            ]
        ),
        has_solar=False,
        has_ev=False,
        spec_json={
            "version": 1,
            "occupants": 4,
            "has_solar": False,
            "has_ev": False,
            "solar_intent": "none",
            "solar_system_type": "on_grid",
            "lod_level": 200,
        },
    )


# ── Test: GeneratorInput ──────────────────────────────────────────────────


class TestGeneratorInput:
    """Tests for GeneratorInput construction and from_dict."""

    def test_from_dict(self) -> None:
        """from_dict should reconstruct correctly."""
        data: dict[str, Any] = {
            "project_id": str(uuid.uuid4()),
            "spec_id": str(uuid.uuid4()),
            "project_name": "Test",
            "project_code": "T-001",
            "design_run_id": str(uuid.uuid4()),
            "spec_version": 2,
            "has_solar": True,
            "has_ev": False,
        }
        gi = GeneratorInput.from_dict(data)
        assert gi.project_name == "Test"
        assert str(gi.spec_id) == data["spec_id"]
        assert gi.spec_version == 2
        assert gi.has_solar is True
        assert gi.has_ev is False

    def test_export_service_propagates_design_run_spec_lineage(self) -> None:
        project_id = uuid.uuid4()
        spec_id = uuid.uuid4()
        design_run_id = uuid.uuid4()
        design_run = SimpleNamespace(
            id=design_run_id,
            project_id=project_id,
            spec_id=spec_id,
            input_snapshot={"version": 3, "lod_level": 200},
        )
        project = SimpleNamespace(
            id=project_id,
            name="Lineage house",
            code="LINEAGE-01",
        )

        generator_input = _build_generator_input(
            design_run,
            project,
            rooms=[],
            calc_results=[],
            boq_items=[],
        )

        assert generator_input.spec_id == spec_id
        assert generator_input.house_ledger["spec_id"] == str(spec_id)
        assert generator_input.house_manifest["spec_id"] == str(spec_id)


# ── Test: BOQ Generators ──────────────────────────────────────────────────


class TestBOQGenerators:
    """Tests for BOQ XLSX generators."""

    @pytest.mark.parametrize(
        "generator_fn,doc_code",
        [
            (generate_arch_boq, "BOQ-ARCH"),
            (generate_elec_boq, "BOQ-ELEC"),
            (generate_san_boq, "BOQ-SAN"),
            (generate_concrete_boq, "BOQ-CONC"),
            (generate_door_window_boq, "BOQ-DW"),
        ],
    )
    @pytest.mark.asyncio
    async def test_generates_valid_xlsx(
        self, generator_fn: Any, doc_code: str, sample_input: GeneratorInput
    ) -> None:
        """Each BOQ generator should produce valid XLSX content."""
        result = await generator_fn(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "xlsx"
        assert result.document_code == doc_code
        assert len(result.content) > 0
        assert result.file_size_bytes == len(result.content)

        # Verify it's valid XLSX (starts with PK\x03\x04)
        assert result.content[:4] == b"PK\x03\x04"
        wb = openpyxl.load_workbook(io.BytesIO(result.content), read_only=True)
        metadata = {
            str(key): str(value)
            for key, value in wb["metadata"].iter_rows(
                min_col=1,
                max_col=2,
                values_only=True,
            )
            if key is not None and value is not None
        }
        assert metadata["project_id"] == str(sample_input.project_id)
        assert metadata["spec_id"] == str(sample_input.spec_id)
        assert metadata["design_run_id"] == str(sample_input.design_run_id)

    @pytest.mark.asyncio
    async def test_boq_generator_with_solar_and_ev(
        self, sample_input: GeneratorInput
    ) -> None:
        """Calculated Solar and EV rows must route only to BOQ-ELEC."""
        solar_spec = {
            "floors": 1,
            "rooms": [
                {
                    "id": "living-1",
                    "name": "Living",
                    "type": "living_room",
                    "width": 5.0,
                    "length": 6.0,
                    "floor_number": 1,
                },
                {
                    "id": "bathroom-1",
                    "name": "Bathroom",
                    "type": "bathroom",
                    "width": 2.5,
                    "length": 3.0,
                    "floor_number": 1,
                },
            ],
            "occupants": 4,
            "has_ev": True,
            "has_water_tank": True,
            "has_solar": True,
            "solar_intent": "installed",
            "solar_system_type": "on_grid",
            "electrical": {
                "voltage": 230.0,
                "phases": 1,
                "loads": [
                    {
                        "id": "AC-LIVING",
                        "name": "AC Living",
                        "type": "air_conditioner",
                        "room_id": "living-1",
                        "power_w": 1800.0,
                        "quantity": 1,
                        "source": "user",
                    }
                ],
            },
            "solar": {
                "target_load_ids": ["AC-LIVING"],
                "ac_hours_per_day": {"AC-LIVING": 8.0},
                "ev_kwh_per_day": 14.0,
                "peak_sun_hours": 5.0,
                "derate": 0.8,
                "panel_watt": 550.0,
                "roof_area_m2": 40.0,
            },
            "ev": {"charger_power_kw": 7.0},
            "civil": {"soil_bearing_kpa": 80.0, "slab_thickness_m": 0.15},
        }
        calculated = await calculate_house(solar_spec)
        assert calculated.discipline_results["solar"] == "ok"

        installed = deepcopy(sample_input)
        installed.has_solar = True
        installed.has_ev = True
        installed.spec_json = solar_spec
        installed.calc_results = calculated.to_dict()
        calculated_electrical = [
            item
            for item in calculated.boq["items"]
            if item["discipline"] == "electrical"
        ]
        assert {item.get("system") for item in calculated_electrical} >= {
            "solar_installed",
            "ev",
        }
        installed.boq_items = _with_truth_rows(
            [
                {
                    **item,
                    "unit_price_thb": 1000.0,
                    "total_price_thb": float(item["quantity"]) * 1000.0,
                }
                for item in calculated_electrical
            ]
            + [
                item
                for item in sample_input.boq_items
                if item["discipline"] != "electrical"
            ]
        )

        result = await generate_arch_boq(installed)
        assert isinstance(result, GeneratorResult)
        assert len(result.content) > 0

        result_elec = await generate_elec_boq(installed)
        assert isinstance(result_elec, GeneratorResult)
        assert len(result_elec.content) > 0
        assert result.metadata["item_count"] == 2
        assert result_elec.metadata["item_count"] == len(calculated_electrical)


# ── Test: Schedule Generator ──────────────────────────────────────────────


class TestScheduleGenerator:
    """Tests for schedule XLSX generators."""

    @pytest.mark.parametrize(
        "schedule_type",
        [
            "LOAD-SCHEDULE",
            "FIXTURE-SCHEDULE",
            "REBAR-SCHEDULE",
        ],
    )
    @pytest.mark.asyncio
    async def test_generates_valid_xlsx(
        self, schedule_type: str, sample_input: GeneratorInput
    ) -> None:
        """Each schedule type should produce valid XLSX."""
        gen = ScheduleGenerator(schedule_type)
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "xlsx"
        assert result.document_code == schedule_type
        assert len(result.content) > 0
        assert result.content[:4] == b"PK\x03\x04"

    @pytest.mark.asyncio
    async def test_load_schedule_uses_panel_board_contract_and_source_numbers(
        self, sample_input: GeneratorInput
    ) -> None:
        """LOAD-SCHEDULE must be a panel schedule fed by calculated circuit values."""
        result = await ScheduleGenerator("LOAD-SCHEDULE").generate(sample_input)
        validate_xlsx_format(result.content)
        wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)
        ws = wb.active
        meta = wb["metadata"]

        all_values = [
            cell.value
            for row in ws.iter_rows()
            for cell in row
            if cell.value is not None
        ]
        all_text = " ".join(str(value) for value in all_values)

        assert "PANEL BOARD" in all_text and "SCHEDULE" in all_text
        assert ws["A1"].fill.fill_type == "solid"
        assert "CKT" in all_text
        assert "CAPACITY" in all_text
        assert "รอวิศวกรระบุ" in " ".join(panel_workbook_cells(wb, "header_capacity")[0].split())
        assert "VA" in all_text
        assert "AT A" in all_text
        assert "MAIN DEMAND CURRENT" in all_text
        assert "mm²" in all_text
        assert "SPARE" not in all_values  # No source-known installed spare device.
        assert " ".join(panel_workbook_cells(wb, "header_bus_rating_a")[0].split()) == "รอวิศวกรระบุ"
        assert "MCCB" not in all_text
        assert "Lighting" in all_text
        assert "Living Power" in all_text
        assert 2000 in all_values
        assert 500 in all_values
        assert 19090 not in all_values
        assert result.metadata["connected_load_va"] == 2500
        assert result.metadata["demand_load_va"] == 2200
        assert panel_workbook_cells(wb, "connected_load_va") == ["=SUM('PER-ROOM-LOAD'!E4:E5)"]
        assert panel_workbook_cells(wb, "demand_load_va") == ["=SUM('PER-ROOM-LOAD'!G4:G5)"]
        assert sum(wb['PER-ROOM-LOAD'].cell(row, 7).value for row in (4, 5)) / 2500 == pytest.approx(0.88)
        assert meta.sheet_state == "hidden"
        metadata = {
            str(key): value
            for key, value in meta.iter_rows(
                min_col=1,
                max_col=2,
                values_only=True,
            )
            if key is not None
        }
        assert metadata["project_id"] == str(sample_input.project_id)
        assert metadata["spec_id"] == str(sample_input.spec_id)
        assert metadata["design_run_id"] == str(sample_input.design_run_id)
        assert metadata["panel_schedule_model_hash"]
        assert metadata["circuit_ids"] and "C-01" in str(metadata["circuit_ids"])
        assert {
            "LOAD-SCHEDULE",
            "PER-ROOM-LOAD",
            "DEMAND-CALC",
            "VD-DETAIL",
            "COMPLIANCE",
            "metadata",
        }.issubset(set(wb.sheetnames))
        demand_formulas = [
            str(wb["DEMAND-CALC"].cell(row=row, column=column).value)
            for row in range(4, wb["DEMAND-CALC"].max_row + 1)
            for column in (2, 3, 4)
            if isinstance(wb["DEMAND-CALC"].cell(row=row, column=column).value, str)
            and str(wb["DEMAND-CALC"].cell(row=row, column=column).value).startswith(
                "="
            )
        ]
        assert demand_formulas
        assert all(
            "SUMIF" not in formula and "IF(" not in formula
            for formula in demand_formulas
        )
        assert any("'PER-ROOM-LOAD'!$E$" in formula for formula in demand_formulas)
        assert any("'PER-ROOM-LOAD'!$G$" in formula for formula in demand_formulas)
        per_room_text = " ".join(
            str(cell.value)
            for row in wb["PER-ROOM-LOAD"].iter_rows()
            for cell in row
            if cell.value is not None
        )
        assert "mm²" in per_room_text
        assert wb["PER-ROOM-LOAD"]["K3"].value == "Wire Size (mm²)"
        assert wb["PER-ROOM-LOAD"]["L3"].value == "Conduit Size (mm)"
        validate_document_semantics(result.content, "LOAD-SCHEDULE")

    @pytest.mark.asyncio
    async def test_xlsx_generation_fails_without_spec_lineage(self) -> None:
        missing_lineage = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Missing lineage",
            project_code="NO-SPEC",
            design_run_id=uuid.uuid4(),
            spec_version=1,
        )

        with pytest.raises(ValueError, match="spec_id is required"):
            await ScheduleGenerator("LOAD-SCHEDULE").generate(missing_lineage)
        with pytest.raises(ValueError, match="spec_id is required"):
            await BOQGenerator("BOQ-ARCH").generate(missing_lineage)

    @pytest.mark.asyncio
    async def test_load_schedule_semantics_fail_when_demand_sheet_contract_is_broken(
        self, sample_input: GeneratorInput
    ) -> None:
        result = await ScheduleGenerator("LOAD-SCHEDULE").generate(sample_input)
        wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)
        wb["DEMAND-CALC"]["A3"] = "Category"
        broken = io.BytesIO()
        wb.save(broken)

        with pytest.raises(AssertionError, match="invalid header row"):
            validate_document_semantics(broken.getvalue(), "LOAD-SCHEDULE")

    @pytest.mark.asyncio
    @pytest.mark.parametrize("sheet_name", ["DEMAND-CALC", "VD-DETAIL"])
    @pytest.mark.parametrize("sheet_state", ["missing", "hidden"])
    async def test_load_schedule_semantics_require_visible_supporting_sheets(
        self, sample_input: GeneratorInput, sheet_name: str, sheet_state: str
    ) -> None:
        result = await ScheduleGenerator("LOAD-SCHEDULE").generate(sample_input)
        wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)
        if sheet_state == "missing":
            del wb[sheet_name]
        else:
            wb[sheet_name].sheet_state = "hidden"
        broken = io.BytesIO()
        wb.save(broken)

        with pytest.raises(AssertionError, match="missing required visible sheets"):
            validate_document_semantics(broken.getvalue(), "LOAD-SCHEDULE")

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("sheet_name", "cell", "replacement"),
        [
            ("PER-ROOM-LOAD", "A3", "Identifier"),
            ("PER-ROOM-LOAD", "K3", "Wire Size"),
            ("VD-DETAIL", "F3", "Voltage Drop"),
        ],
    )
    async def test_load_schedule_semantics_reject_malformed_header_rows(
        self,
        sample_input: GeneratorInput,
        sheet_name: str,
        cell: str,
        replacement: str,
    ) -> None:
        result = await ScheduleGenerator("LOAD-SCHEDULE").generate(sample_input)
        wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)
        wb[sheet_name][cell] = replacement
        broken = io.BytesIO()
        wb.save(broken)

        with pytest.raises(AssertionError, match="invalid header row"):
            validate_document_semantics(broken.getvalue(), "LOAD-SCHEDULE")

    @pytest.mark.asyncio
    async def test_load_schedule_semantics_reject_missing_wire_units(
        self, sample_input: GeneratorInput
    ) -> None:
        result = await ScheduleGenerator("LOAD-SCHEDULE").generate(sample_input)
        wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)
        replacements = 0
        for sheet in wb:
            if sheet.title == "LOAD-SCHEDULE" or sheet.title.startswith("E-602"):
                for row in sheet.iter_rows():
                    for cell in row:
                        if isinstance(cell.value, str) and "mm²" in cell.value:
                            cell.value = cell.value.replace("mm²", "square-mm")
                            replacements += 1
        assert replacements > 0, "test setup must remove at least one wire unit label"
        broken = io.BytesIO()
        wb.save(broken)

        with pytest.raises(AssertionError, match="missing required units"):
            validate_document_semantics(broken.getvalue(), "LOAD-SCHEDULE")

    @pytest.mark.asyncio
    async def test_load_schedule_numbers_change_with_brief_calculation(
        self, sample_input: GeneratorInput
    ) -> None:
        """Changing calculated circuit loads must change workbook totals."""
        electrical = sample_input.calc_results["electrical"]
        electrical["circuits"][0]["power_w"] = 4200
        electrical["circuits"][0]["current_a"] = 19.1
        electrical["circuits"][0]["mcb_a"] = 25

        result = await ScheduleGenerator("LOAD-SCHEDULE").generate(sample_input)
        validate_xlsx_format(result.content)
        wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)
        ws = wb.active
        all_values = [
            cell.value
            for row in ws.iter_rows()
            for cell in row
            if cell.value is not None
        ]

        assert 4200 in all_values
        assert 25 in all_values
        assert result.metadata["connected_load_va"] == 4700

    @pytest.mark.asyncio
    async def test_load_schedule_three_phase_has_abc_columns(
        self, sample_input: GeneratorInput
    ) -> None:
        """3-phase service must render A/B/C panel columns."""
        sample_input.calc_results["electrical"] = {
            "service_type": "3ph-400/230v",
            "panel_id": "MDB-1",
            "main_breaker_a": 20,
            "main_current_a": 12.52,
            "total_demand_w": 9600,
            "demand_factor": 0.8,
            "circuits": [
                {
                    "name": "AC living",
                    "type": "air_conditioner",
                    "phase": "3ph",
                    "power_w": 9000,
                    "wire_mm2": 4,
                    "mcb_a": 20,
                },
                {
                    "name": "Lighting",
                    "type": "lighting",
                    "phase": "A",
                    "power_w": 600,
                    "wire_mm2": 1.5,
                    "mcb_a": 10,
                },
            ],
        }
        result = await ScheduleGenerator("LOAD-SCHEDULE").generate(sample_input)
        validate_xlsx_format(result.content)
        wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)
        ws = wb.active
        all_text = " ".join(
            str(cell.value or "") for row in ws.iter_rows() for cell in row
        )

        assert result.metadata["phase_count"] == 3
        assert "PANEL BOARD" in all_text
        assert "A" in all_text and "B" in all_text and "C" in all_text
        assert "CURRENT A" in all_text
        assert "MDB-1" in all_text
        assert ws.merged_cells.ranges
        detail_text = " ".join(str(cell.value or "") for sheet in wb if sheet.title.startswith("E-602-D") for row in sheet for cell in row)
        assert "4x4 mm² + G 4 mm²" in detail_text
        assert not any(cell.value == "SPARE" for row in ws.iter_rows() for cell in row)
        assert "รอวิศวกรระบุ" in " ".join(panel_workbook_cells(wb, "header_capacity")[0].split())
        assert "ผังช่องติดตั้งรอวิศวกรระบุ" in all_text
        validate_document_semantics(result.content, "LOAD-SCHEDULE")

    @pytest.mark.asyncio
    async def test_load_schedule_three_phase_reconciles_source_voltage_and_rows(
        self, sample_input: GeneratorInput
    ) -> None:
        """Every source circuit must appear once and current formulas use source L-N voltage."""
        source_circuits = [
            {
                "circuit_id": "C-01",
                "name": "Lighting F1",
                "type": "lighting",
                "phase": "A",
                "power_w": 720,
                "wire_mm2": 1.5,
                "mcb_a": 10,
            },
            {
                "circuit_id": "C-02",
                "name": "Receptacles F1",
                "type": "receptacle",
                "phase": "B",
                "power_w": 1440,
                "wire_mm2": 2.5,
                "mcb_a": 16,
            },
            {
                "circuit_id": "C-03",
                "name": "Water heater",
                "type": "water_heater",
                "phase": "C",
                "power_w": 3600,
                "wire_mm2": 4,
                "mcb_a": 20,
            },
        ]
        sample_input.calc_results["electrical"] = {
            "service_type": "3ph-415/240v",
            "voltage_ln": 240,
            "voltage_ll": 415,
            "panel_id": "MDB-240",
            "main_breaker_a": 63,
            "total_demand_w": 4608,
            "demand_factor": 0.8,
            "circuits": source_circuits,
        }
        result = await ScheduleGenerator("LOAD-SCHEDULE").generate(sample_input)
        wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=False)

        values = [cell.value for row in wb["PER-ROOM-LOAD"].iter_rows() for cell in row]
        for circuit in source_circuits:
            assert values.count(circuit["name"]) == 1
        for phase, current in (("A", 3), ("B", 6), ("C", 15)):
            assert panel_workbook_cells(wb, "phase_currents_a_" + phase) == [current]
        assert panel_workbook_cells(wb, "connected_load_va") == ["=SUM('PER-ROOM-LOAD'!E4:E6)"]
        assert not any(
            isinstance(value, str) and value.endswith("/230") for value in values
        )
        assert result.metadata["voltage_ln"] == 240
        assert result.metadata["phase_totals_va"] == {
            "A": 720.0,
            "B": 1440.0,
            "C": 3600.0,
        }
        assert result.metadata["phase_currents_a"] == {
            "A": 3.0,
            "B": 6.0,
            "C": 15.0,
        }


# ── Test: Owner Summary Generator ─────────────────────────────────────────


class TestOwnerSummaryGenerator:
    """Tests for Owner Summary PDF generator."""

    @pytest.mark.asyncio
    async def test_generates_valid_pdf(self, sample_input: GeneratorInput) -> None:
        """Should produce valid PDF content."""
        gen = OwnerSummaryGenerator()
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "pdf"
        assert result.document_code == "OWNER-SUMMARY"
        assert len(result.content) > 0
        # PDF header: %PDF
        assert result.content[:4] == b"%PDF"

    @pytest.mark.asyncio
    async def test_owner_summary_uses_executive_summary_contract(
        self,
        sample_input: GeneratorInput,
    ) -> None:
        """Owner summary must use the executive-summary form layout."""
        result = await OwnerSummaryGenerator().generate(sample_input)
        text = _pdf_text(result.content)
        text_lower = text.lower()
        required_sections = [
            "executive summary",
            "project status overview",
            "budget updates",
            "project issues",
            "project risks",
            "project change orders",
            "project summary notes",
        ]
        for section in required_sections:
            assert section in text_lower, f"Missing owner-summary section: {section}"
        assert "project name" in text_lower
        assert "prepared by" in text_lower
        assert "project lead" in text_lower
        assert "date" in text_lower
        assert "gfa_m2" not in text
        assert "floor_count:" not in text

    @pytest.mark.asyncio
    async def test_owner_summary_reports_solar_ready_without_invented_cost(
        self,
        sample_input: GeneratorInput,
    ) -> None:
        ready = deepcopy(sample_input)
        ready.has_solar = False
        ready.spec_json = {
            **ready.spec_json,
            "solar_intent": {
                "value": "ready",
                "provenance": {
                    "source": "system_default",
                    "is_assumption": True,
                },
            },
            "solar_system_type": {
                "value": "on_grid",
                "provenance": {
                    "source": "system_default",
                    "is_assumption": True,
                },
            },
        }
        ready.calc_results = {
            **ready.calc_results,
            "solar": {
                "intent": "ready",
                "system_type": "on_grid",
                "calculation_status": "calculated",
                "pv_kw": 6.25,
                "panel_count": 12,
                "target_daily_kwh": 25.0,
                "roof_area": {"required_m2": 26.4},
            },
        }

        result = await OwnerSummaryGenerator().generate(ready)
        text = _pdf_text(result.content)

        assert "Solar PV System" in text
        assert "Future tie-in only" in text
        assert "25.00 kWh/day" in text
        assert "Estimated System Cost" not in text
        assert "Annual Saving" not in text
        assert "Simple Payback" not in text
        assert result.metadata["solar_intent"] == "ready"
        assert result.metadata["has_solar"] is False

    @pytest.mark.asyncio
    async def test_owner_summary_uses_source_backed_solar_boq_total(
        self,
        sample_input: GeneratorInput,
    ) -> None:
        installed = deepcopy(sample_input)
        installed.has_solar = True
        installed.spec_json = {
            **installed.spec_json,
            "solar_intent": "installed",
            "solar_system_type": "on_grid",
        }
        installed.calc_results = {
            **installed.calc_results,
            "solar": {
                "intent": "installed",
                "system_type": "on_grid",
                "calculation_status": "calculated",
                "pv_kw": 7.5,
                "panel_count": 14,
                "target_daily_kwh": 30.0,
                "roof_area": {"required_m2": 30.8},
            },
        }
        installed.boq_items = [
            *installed.boq_items,
            {
                "discipline": "electrical",
                "section": "solar",
                "description": "PV module",
                "quantity": 14.0,
                "unit": "each",
                "unit_price_thb": 881.1192857,
                "total_price_thb": 12335.67,
                "price_snapshot": {
                    "price_source_status": "PROVISIONAL",
                    "catalog_resolution": {
                        "discipline": "electrical",
                        "kind": "pv_module",
                        "code_hint": "ELEC-SOLAR-PV-MODULE",
                    },
                    "source_meta": {"status": "PROVISIONAL"},
                },
            },
            {
                "discipline": "electrical",
                "section": "solar",
                "description": "PV protection",
                "quantity": 1.0,
                "unit": "set",
                "unit_price_thb": 10.0,
                "total_price_thb": 10.0,
                "price_snapshot": {
                    "price_source_status": "VERIFIED",
                    "catalog_resolution": {
                        "discipline": "electrical",
                        "kind": "solar_protection",
                        "code_hint": "ELEC-SOLAR-PROTECTION-SET",
                    },
                    "source_meta": {"status": "VERIFIED"},
                },
            },
        ]

        result = await OwnerSummaryGenerator().generate(installed)
        text = _pdf_text(result.content)

        assert "12,345.67 THB" in text
        assert "PROVISIONAL, VERIFIED" in text
        assert "Not calculated without an approved tariff profile" in text
        assert "Annual Saving" not in text
        assert "Simple Payback" not in text
        assert result.metadata["solar_intent"] == "installed"

    @pytest.mark.parametrize("module", PRINT_FRIENDLY_PDF_MODULES)
    def test_report_pdf_palette_is_white_sheet_black_text(self, module: Any) -> None:
        """Report PDFs must stay readable on white paper and browser preview."""
        assert module.PANEL_BG2 == colors.white
        assert module.TEXT_COLOR == colors.HexColor("#111827")
        assert module.TEXT_SOFT == colors.HexColor("#374151")
        assert module.LINE_COLOR == colors.HexColor("#D1D5DB")
        assert module.HEADER_BG == colors.HexColor("#F3F4F6")


# ── Test: Structural Calc Generator ───────────────────────────────────────


class TestStructuralCalcGenerator:
    """Tests for Structural Calculation PDF generator."""

    @staticmethod
    async def _prepare_input(sample_input: GeneratorInput, with_roof_inputs: bool) -> None:
        spec = deepcopy(sample_input.spec_json)
        spec.update(
            {
                "floors": 1,
                "occupants": 4,
                "has_solar": False,
                "rooms": [
                    {
                        "id": str(room["id"]),
                        "name": room["name"],
                        "type": room["type"],
                        "floor_number": room["floor_number"],
                        "width": room["width_m"],
                        "length": room["length_m"],
                    }
                    for room in sample_input.rooms
                ],
                "standard_profile": {
                    "id": "generator-structural-profile",
                    "name": "Generator Structural Profile",
                    "version": "1",
                    "rules": {},
                },
            }
        )
        if with_roof_inputs:
            from app.services.calculators.roof_design_first import resolve_residential_inputs

            policy = resolve_residential_inputs(
                {"floors": ["F1", "F2"], "ancillary_geometry": {"roof_planes": [{
                    "id": "R", "properties": {"solved_geometry": {
                        "geometry_sha256": "test-roof", "faces": [{"vertices_mm": [[0, 0, 8000]]}],
                    }},
                }]}},
                {"wind_reference_kn_m2": {"value": 1.2, "source": "user"}},
                {"ground_elevation_mm": 0.0}, floor_count=2, structure_type="concrete_frame",
            )
            spec["residential_roof_design_inputs"] = policy
        spec["mep_design_basis"] = build_mep_design_basis(spec)
        calculated = await calculate_house(spec)
        sample_input.calc_results = _attach_calculation_evidence(
            calculated.to_dict(), spec
        )
        sample_input.spec_json = spec
        sample_input.mep_design_basis = spec["mep_design_basis"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("with_roof_inputs", [False, True])
    async def test_generates_valid_pdf(self, sample_input: GeneratorInput, with_roof_inputs: bool) -> None:
        """Should produce valid PDF with structural data."""
        await self._prepare_input(sample_input, with_roof_inputs)
        gen = StructuralCalcGenerator()
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "pdf"
        assert result.document_code == "STR-CALC"
        assert result.content[:4] == b"%PDF"
        assert "column_count" in result.metadata
        assert result.metadata["renderer_calculation_policy"] == "display_only"
        assert result.metadata["source_model_hash"]
        text = _pdf_text(result.content)
        assert text.index("PRELIMINARY ENGINEERING BASIS") < text.index("5. Material Basis")
        assert "Site data required" in text
        assert "NEEDS SITE DATA" not in text
        assert "TBC 2562" in text
        assert not re.search(r"\b(alpha_cc|beta_w|gamma_[a-z0-9]+|utilization_limit|urban_suburban)\b", text)
        assert "240 KSC" in text
        assert re.search(r"\(Equipment mass unit\)\s+kg\s+Calculator unit convention", text)
        if with_roof_inputs:
            assert "Roof Parameter Register" in text
            assert "1.2 kN/m2" in text and "User input" in text and "Reference only" in text
            assert "390.0 MPa" in text and "TIS 24-2559" in text
            sample_input.calc_results["architecture"]["roof_parameter_register"]["policy"]["rows"][0]["value"] = "S999"
            with pytest.raises(ValueError, match="roof parameter register differs"):
                await gen.generate(sample_input)
        else:
            assert "Roof Parameter Register" not in text

    @pytest.mark.asyncio
    async def test_roof_review_prints_frozen_status_and_rejects_changed_disposition(
        self, sample_input: GeneratorInput,
    ) -> None:
        from app.services.calculators.roof_framing_search import DRAFT_SCOPE
        from app.services.calculators.roof_multiport_reanalysis import digest

        await self._prepare_input(sample_input, False)
        counts = {"required": 4, "pass": 1, "fail": 0, "incomplete": 3}
        delivery = {
            "delivery_status": "DRAFT_FOR_REVIEW",
            "calculation_status": "INCOMPLETE",
            "review_status": "PENDING",
            "pending_reasons": ["assembly_rating_source_missing"],
            "blocking_reasons": [],
            "frame_sources": {"roof-1": {
                "load_basis_status": "INCOMPLETE",
                "counts": {kind: counts for kind in ("whole_joint", "bearing_link", "bearing_contact")},
            }},
        }
        basis = {
            "candidate_search": {"scope": DRAFT_SCOPE, "review_delivery": deepcopy(delivery)},
        }
        basis_sha256 = digest(basis)
        sample_input.spec_json["architecture_geometry"] = {
            "roof_framing_draft_basis": {**basis, "basis_sha256": basis_sha256},
        }
        architecture = sample_input.calc_results["architecture"]
        architecture["roof_design_first_report"] = {
            "framing_basis_sha256": basis_sha256,
            "delivery": delivery,
            "capacity_approval": False,
            "construction_approval": False,
        }
        generator = StructuralCalcGenerator()
        result = await generator.generate(sample_input)
        text = _pdf_text(result.content)
        for marker in (
            "DRAFT_FOR_REVIEW", "Calculation INCOMPLETE", "Review PENDING",
            "Whole roof joints", "Bearing links", "Bearing contacts",
            "assembly rating source missing",
        ):
            assert marker in text
        delivery["review_status"] = "APPROVED"
        with pytest.raises(ValueError, match="roof draft disposition differs from the frozen Run"):
            await generator.generate(sample_input)
        basis["candidate_search"]["review_delivery"]["review_status"] = "APPROVED"
        with pytest.raises(ValueError, match="roof draft disposition differs from the frozen Run"):
            await generator.generate(sample_input)
        basis["candidate_search"]["review_delivery"]["review_status"] = "PENDING"
        del architecture["roof_design_first_report"]
        with pytest.raises(ValueError, match="roof draft disposition differs from the frozen Run"):
            await generator.generate(sample_input)

    @pytest.mark.asyncio
    async def test_rejects_tampered_structural_manifest(
        self, sample_input: GeneratorInput
    ) -> None:
        spec = {
            "floors": 1,
            "occupants": 2,
            "rooms": [
                {
                    "id": "structural-room",
                    "name": "Living",
                    "type": "living_room",
                    "floor_number": 1,
                    "width": 4.0,
                    "length": 5.0,
                }
            ],
            "standard_profile": {
                "id": "generator-structural-profile",
                "name": "Generator Structural Profile",
                "version": "1",
                "rules": {},
            },
        }
        spec["mep_design_basis"] = build_mep_design_basis(spec)
        calculated = await calculate_house(spec)
        sample_input.calc_results = _attach_calculation_evidence(
            calculated.to_dict(), spec
        )
        sample_input.spec_json = spec
        sample_input.mep_design_basis = spec["mep_design_basis"]
        manifest = sample_input.calc_results["civil"]["calculation_evidence_manifest"]
        manifest["entries"][0]["outputs"]["footing"]["width_m"] += 1.0

        with pytest.raises(ValueError, match="calculation evidence"):
            await StructuralCalcGenerator().generate(sample_input)


# ── Test: Pump Calc Generator ─────────────────────────────────────────────


class TestPumpCalcGenerator:
    """Tests for Pump Calculation PDF generator."""

    @pytest.mark.asyncio
    async def test_generates_valid_pdf(self, sample_input: GeneratorInput) -> None:
        """Should produce valid PDF with pump data."""
        gen = PumpCalcGenerator()
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "pdf"
        assert result.document_code == "PUMP-CALC"
        assert result.content[:4] == b"%PDF"
        assert "pump_head_m" in result.metadata

    @pytest.mark.asyncio
    async def test_rejects_pump_power_that_does_not_match_source_formula(
        self,
        sample_input: GeneratorInput,
    ) -> None:
        tampered = deepcopy(sample_input)
        tampered.calc_results["sanitary"]["pump_power_w"] = 750.0

        with pytest.raises(ValueError, match="pump power"):
            await PumpCalcGenerator().generate(tampered)

    @pytest.mark.asyncio
    async def test_rejects_missing_pump_basis_instead_of_using_defaults(
        self,
        sample_input: GeneratorInput,
    ) -> None:
        incomplete = deepcopy(sample_input)
        incomplete.calc_results["sanitary"].pop("pump_basis")

        with pytest.raises(ValueError, match="pump_basis"):
            await PumpCalcGenerator().generate(incomplete)


# ── Test: SLD Generator ───────────────────────────────────────────────────


class TestSLDGenerator:
    """Tests for Single Line Diagram PDF generator."""

    @pytest.mark.asyncio
    async def test_generates_valid_pdf(self, sample_input: GeneratorInput) -> None:
        """Should produce valid PDF with circuit data."""
        gen = SLDGenerator()
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "pdf"
        assert result.document_code == "SLD"
        assert result.content[:4] == b"%PDF"
        assert result.metadata.get("circuit_count", 0) > 0

    @pytest.mark.asyncio
    async def test_sld_renders_topology_vector_diagram_not_prose_only(
        self, sample_input: GeneratorInput
    ) -> None:
        """SLD must draw source-driven topology lines and circuit labels."""
        sample_input.calc_results["electrical"]["total_connected_w"] = 2500
        sample_input.calc_results["electrical"]["total_demand_w"] = 1800
        result = await SLDGenerator().generate(sample_input)
        text = _pdf_text(result.content)
        stream_text = _pdf_content_stream_text(result.content)
        line_ops = stream_text.count(" l") + stream_text.count(" re")

        assert result.metadata["topology_model_hash"]
        assert result.metadata["circuit_ids"] == ["C-01", "C-02"]
        assert result.metadata["connected_load_va"] == 2500
        assert result.metadata["connected_power_kw"] == pytest.approx(2.5)
        assert result.metadata["demand_power_kw"] == pytest.approx(1.8)
        assert "FROM ELECTRICAL PUBLIC" in text
        assert "Meter" in text
        assert "Main" in text
        assert "Panel" in text
        assert "Ground" in text
        assert "C-01" in text and "C-02" in text
        assert "Living Power" in text and "Lighting" in text
        assert "Panel / Load Summary" in text
        assert "Grounding / Protection" in text
        assert "2.5 kW" in text
        assert "1.8 kW" in text
        assert "System Overview" not in text
        assert line_ops >= 45

    @pytest.mark.asyncio
    async def test_sld_numbers_change_with_calculation_input(
        self, sample_input: GeneratorInput
    ) -> None:
        """SLD metadata and labels must follow calculation data, not reference constants."""
        sample_input.calc_results["electrical"]["circuits"][0]["power_w"] = 4200
        sample_input.calc_results["electrical"]["circuits"][0]["mcb_a"] = 25

        result = await SLDGenerator().generate(sample_input)
        text = _pdf_text(result.content)

        assert result.metadata["connected_load_va"] == 4700
        assert "4200" in text
        assert "25A" in text
        assert "19090" not in text


# ── Test: Floor Plan PDF Generator ────────────────────────────────────────


class TestFloorPlanPDFGenerator:
    """Tests for Floor Plan PDF generator."""

    @pytest.mark.asyncio
    async def test_generates_valid_pdf(self, sample_input: GeneratorInput) -> None:
        """Should produce valid PDF floor plan."""
        gen = FloorPlanPDFGenerator()
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "pdf"
        assert result.document_code == "FLR-PLAN-PDF"
        assert result.content[:4] == b"%PDF"

    @pytest.mark.asyncio
    async def test_floor_plan_pdf_readability_contract(
        self,
        sample_input: GeneratorInput,
    ) -> None:
        """Floor-plan PDF labels and title-block rows must stay readable."""
        result = await FloorPlanPDFGenerator().generate(sample_input)
        assert result.metadata["room_name_font_size_pt"] >= 9
        assert result.metadata["room_area_font_size_pt"] >= 7
        assert result.metadata["title_block_row_count"] == 6

        tb_y = floor_plan_pdf.SHEET_MARGIN_MM * mm
        tb_h = floor_plan_pdf.TITLE_BLOCK_HEIGHT_MM * mm
        baselines = FloorPlanPDFGenerator._title_block_row_baselines(tb_y, tb_h, 6)
        assert len(baselines) == 6
        assert all(tb_y < baseline < tb_y + tb_h for baseline in baselines)
        assert baselines == sorted(baselines, reverse=True)

        text = _pdf_text(result.content).lower()
        assert "floor plan" in text
        assert "sheet / แผ่นที่ a1-01 (1/1)" in " ".join(text.split())
        drawing_scales = result.metadata["drawing_scales"]
        assert drawing_scales
        assert all(
            scale in {50, 75, 100, 150, 200, 250, 500} for scale in drawing_scales
        )
        assert f"scale 1:{drawing_scales[0]}" in text


# ── Test: DXF Generator ──────────────────────────────────────────────────


class TestDXFGenerator:
    """Tests for DXF CAD file generator."""

    @pytest.mark.asyncio
    async def test_generates_valid_dxf(self, sample_input: GeneratorInput) -> None:
        """Default Mode 1 carries even one floor with its proof manifest."""
        gen = DXFGenerator()
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "zip"
        assert result.document_code == "FLR-PLAN-DXF"
        assert len(result.content) > 0
        document, manifest = _read_primary_dxf(result)
        assert document.dxfversion == "AC1024"
        assert manifest is not None
        assert manifest["floor_count"] == 1
        assert manifest["composition_mode"] == "per_floor"
        assert manifest["floors"][0]["proofs"] == {
            "dim_source_map": "proofs/dim_source_map_floor-1.json",
            "dim_label_map": "proofs/dim_label_map_floor-1.json",
        }

    @pytest.mark.asyncio
    async def test_floor_plan_pdf_and_dxf_share_scale_sheet_and_dimensions(
        self,
        sample_input: GeneratorInput,
    ) -> None:
        """Paired floor-plan exports must reconcile against one source model."""
        floor_id = uuid.uuid4()
        room_id = uuid.uuid4()
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="architectural_baseline",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": room_id,
                            "name": "Living Room",
                            "type": "living_room",
                            "boundary_vertices": [
                                (0.0, 0.0),
                                (6000.0, 0.0),
                                (6000.0, 8000.0),
                                (0.0, 8000.0),
                            ],
                            "width_m": 6.0,
                            "length_m": 8.0,
                            "area_m2": 48.0,
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                )
            ],
            devices=[],
            routes=[],
        )

        pdf_result = await FloorPlanPDFGenerator().generate(sample_input)
        dxf_result = await DXFGenerator().generate(sample_input)
        pdf_text = _pdf_text(pdf_result.content).lower()
        document, dxf_manifest = _read_primary_dxf(dxf_result)
        dimensions = list(document.modelspace().query("DIMENSION"))
        dxf_dimensions: dict[str, float] = {}
        for dimension in dimensions:
            for tag in dimension.get_xdata("SCAFFOLD"):
                value = str(tag.value)
                if value.startswith("dim_id="):
                    dxf_dimensions[value.removeprefix("dim_id=")] = float(
                        dimension.get_measurement()
                    )

        assert dxf_manifest is not None
        assert dxf_manifest["floors"][0]["drawing_scale"] == (
            f"1:{pdf_result.metadata['drawing_scales'][0]}"
        )
        assert dxf_dimensions["room-1-width"] == pytest.approx(6000.0)
        assert dxf_dimensions["room-1-length"] == pytest.approx(8000.0)
        assert all(
            dimension.dxf.dimstyle.startswith("SCAFFOLD-DIM-")
            for dimension in dimensions
        )

        assert "sheet / แผ่นที่ a1-01 (1/1)" in " ".join(pdf_text.split())
        assert "6000 mm" in pdf_text
        assert "8000 mm" in pdf_text

    @pytest.mark.asyncio
    async def test_multifloor_package_has_lineage_scale_viewports_and_discipline_status(
        self, sample_input: GeneratorInput
    ) -> None:
        floor_ids = [uuid.uuid4(), uuid.uuid4()]
        room_ids = [uuid.uuid4(), uuid.uuid4()]
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="architectural_baseline",
            floor_count=2,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=floor_number,
                    level_z_mm=float((floor_number - 1) * 3000),
                    footprint=[],
                    rooms=[
                        {
                            "id": room_ids[floor_number - 1],
                            "name": f"Room F{floor_number}",
                            "type": "living_room",
                            "boundary_vertices": [
                                (0.0, 0.0),
                                (6000.0, 0.0),
                                (6000.0, 8000.0),
                                (0.0, 8000.0),
                            ],
                            "width_m": 6.0,
                            "length_m": 8.0,
                            "area_m2": 48.0,
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                )
                for floor_number, floor_id in enumerate(floor_ids, start=1)
            ],
            devices=[
                DXFDeviceInput(
                    id=uuid.uuid4(),
                    device_type="light",
                    mounting="ceiling",
                    x_mm=2000.0,
                    y_mm=2000.0,
                    floor_number=1,
                    room_id=str(room_ids[0]),
                    source_status="derived_preliminary",
                )
            ],
            routes=[
                DXFRouteInput(
                    route_id=uuid.uuid4(),
                    route_type="drain",
                    diameter_mm=100.0,
                    slope_percent=1.0,
                    vertices=[
                        {"role": "start", "x_mm": 1000.0, "y_mm": 1000.0},
                        {"role": "end", "x_mm": 5000.0, "y_mm": 1000.0},
                    ],
                    floor_number=2,
                    source_status="engineer_verified",
                    source_ref={
                        "source_table": "bim.plumbing_segments",
                        "source_id": "multifloor-drain-source",
                        "source_model_hash": "multifloor-sanitary-model",
                        "display_id": "L02-DRN-01",
                    },
                )
            ],
        )

        result = await DXFGenerator().generate(sample_input)

        assert result.file_format == "zip"
        with zipfile.ZipFile(io.BytesIO(result.content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            assert manifest["project_id"] == str(sample_input.project_id)
            assert manifest["spec_id"] == str(sample_input.spec_id)
            assert manifest["design_run_id"] == str(sample_input.design_run_id)
            assert manifest["floor_count"] == 2
            assert manifest["floors"][0]["source_status_by_discipline"] == {
                "architecture": "preliminary",
                "electrical": "preliminary",
                "sanitary": "needs_data",
                "civil": "needs_data",
            }
            assert manifest["floors"][1]["source_status_by_discipline"] == {
                "architecture": "preliminary",
                "electrical": "needs_data",
                "sanitary": "verified",
                "civil": "needs_data",
            }

            for floor_manifest in manifest["floors"]:
                dxf_text = bundle.read(floor_manifest["dxf_file"]).decode("utf-8")
                document = ezdxf.read(io.StringIO(dxf_text))
                layout = document.layout("Layout1")
                lineage_values = [
                    str(tag.value)
                    for tag in document.rootdict[f"SCAFFOLD_LINEAGE_F{floor_manifest['floor_number']}"].tags
                ]
                assert f"project_id:{sample_input.project_id}" in lineage_values
                assert f"spec_id:{sample_input.spec_id}" in lineage_values
                assert f"design_run_id:{sample_input.design_run_id}" in lineage_values
                assert f"export_id:{sample_input.export_id}" in lineage_values
                assert f"floor:{floor_manifest['floor_number']}" in lineage_values
                viewports = [
                    entity
                    for entity in layout
                    if entity.dxftype() == "VIEWPORT" and entity.has_xdata("SCAFFOLD")
                ]
                assert len(viewports) == 1
                viewport = viewports[0]
                assert float(viewport.dxf.width) >= 400.0
                assert float(viewport.dxf.center.y) > 100.0
                viewport_bottom = float(viewport.dxf.center.y) - (
                    float(viewport.dxf.height) / 2.0
                )
                assert viewport_bottom == pytest.approx(
                    TITLE_BLOCK_HEIGHT_MM + (2.0 * SHEET_MARGIN_MM),
                    abs=0.001,
                )
                viewport_xdata = " ".join(
                    str(tag.value) for tag in viewport.get_xdata("SCAFFOLD")
                )
                assert f"scale={floor_manifest['drawing_scale']}" in viewport_xdata
                title_block = next(
                    entity for entity in layout.query('INSERT[layer=="X-TBLK"]')
                )
                attributes = {
                    attribute.dxf.tag: attribute.dxf.text
                    for attribute in title_block.attribs
                }
                assert attributes["SCALE"] == floor_manifest["drawing_scale"]

    @pytest.mark.asyncio
    async def test_vertical_sanitary_risers_use_a_dedicated_sheet_not_plan_extents(
        self, sample_input: GeneratorInput
    ) -> None:
        """A multi-floor riser remains traceable without changing plan scale."""
        floor_ids = [uuid.uuid4(), uuid.uuid4()]
        routes = [
            DXFRouteInput(
                route_id=uuid.uuid4(),
                source_route_id=f"{route_type.upper()}-RISER-F01-F02",
                route_type=route_type,
                diameter_mm=diameter_mm,
                slope_percent=None,
                vertices=[
                    {"role": "start", "x_mm": 1000.0, "y_mm": 1000.0},
                    {"role": "end", "x_mm": 1000.0, "y_mm": 11_000.0},
                ],
                floor_number=None,
                direction_label="vertical riser",
                start_floor_number=1,
                end_floor_number=2,
                material="PVC",
                label=f"{route_type.title()} riser",
                source_status="derived_preliminary",
                source_ref={
                    "source_table": "bim.plumbing_segments",
                    "source_id": f"{route_type}-riser-source",
                    "source_model_hash": "sanitary-riser-model",
                    "display_id": f"RT-{route_type.upper()}-01",
                },
            )
            for route_type, diameter_mm in (
                ("soil", 100.0),
                ("vent", 50.0),
                ("supply", 25.0),
            )
        ]
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="two_floor_riser",
            floor_count=2,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=floor_number,
                    level_z_mm=float((floor_number - 1) * 3000),
                    footprint=[],
                    rooms=[
                        {
                            "id": uuid.uuid4(),
                            "name": f"Bathroom F{floor_number}",
                            "type": "bathroom",
                            "boundary_vertices": [
                                (0.0, 0.0),
                                (4000.0, 0.0),
                                (4000.0, 4000.0),
                                (0.0, 4000.0),
                            ],
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                )
                for floor_number, floor_id in enumerate(floor_ids, start=1)
            ],
            routes=routes,
        )

        result = await DXFGenerator().generate(sample_input)
        report = verify_dxf_zip_quality(result.content)
        viewport_checks = [
            check
            for check in report["checks"]
            if check["check"] == "modelspace_fits_viewport"
        ]
        assert viewport_checks
        assert all(check["pass"] for check in viewport_checks), report["errors"]

        with zipfile.ZipFile(io.BytesIO(result.content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            for floor in manifest["floors"]:
                riser_sheet = next(
                    sheet
                    for sheet in floor["auxiliary_sheets"]
                    if sheet["layout_name"] == "SAN-RISER"
                )
                assert riser_sheet["model_kind"] == "sanitary_riser_diagram"
                assert riser_sheet["entity_count"] >= len(routes) * 4

                document = ezdxf.read(
                    io.StringIO(bundle.read(floor["dxf_file"]).decode("utf-8"))
                )
                assert "SAN-RISER" in document.layout_names_in_taborder()
                riser_markers = list(document.modelspace().query('*[layer=="S-RISER"]'))
                assert len(riser_markers) == len(routes) * 2
                assert all(marker.dxftype() == "CIRCLE" for marker in riser_markers)
                for route in routes:
                    semantic_id = route.source_route_id
                    route_entities = [
                        entity
                        for entity in document.modelspace()
                        if entity.has_xdata("SCAFFOLD")
                        and f"route_id={semantic_id}"
                        in {str(tag.value) for tag in entity.get_xdata("SCAFFOLD")}
                    ]
                    assert len(route_entities) == 4
                    for entity in route_entities:
                        values = {
                            str(tag.value) for tag in entity.get_xdata("SCAFFOLD")
                        }
                        assert "sheet_layout=SAN-RISER" in values
                        assert "direction=vertical riser" in values
                        assert any(value.startswith("pipe_type=") for value in values)
                assert not any(
                    entity.dxftype() == "CIRCLE"
                    and entity.has_xdata("SCAFFOLD")
                    and "SANITARY_RISER"
                    in {str(tag.value) for tag in entity.get_xdata("SCAFFOLD")}
                    for entity in document.modelspace().query('*[layer=="S-FIXT"]')
                )

    @pytest.mark.asyncio
    async def test_renders_sanitary_route_semantics_and_trace_labels(
        self, sample_input: GeneratorInput
    ) -> None:
        floor_id = uuid.uuid4()
        room_id = uuid.uuid4()
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="simple_house",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": room_id,
                            "name": "Bathroom",
                            "type": "bathroom",
                            "boundary_vertices": [
                                (0.0, 0.0),
                                (2400.0, 0.0),
                                (2400.0, 3000.0),
                                (0.0, 3000.0),
                            ],
                            "source_ref": {
                                "source_table": "bim.room_boundary_vertices",
                                "source_id": str(room_id),
                                "source_field": "boundary/geometry",
                                "source_status": "preliminary",
                            },
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                )
            ],
            devices=[],
            routes=[
                DXFRouteInput(
                    route_id=uuid.uuid4(),
                    route_type="drain",
                    diameter_mm=50.0,
                    slope_percent=1.0,
                    vertices=[
                        {"role": "start", "x_mm": 500.0, "y_mm": 500.0},
                        {"role": "turn", "x_mm": 500.0, "y_mm": 1500.0},
                        {"role": "end", "x_mm": 1800.0, "y_mm": 1500.0},
                    ],
                    floor_number=1,
                    material="PVC",
                    source_status="derived_preliminary",
                    label="Bathroom drain",
                    source_ref={
                        "source_table": "bim.plumbing_segments",
                        "source_id": "bathroom-drain-source",
                        "source_model_hash": "bathroom-sanitary-model",
                        "display_id": "L01-DRN-01",
                    },
                ),
                DXFRouteInput(
                    route_id=uuid.uuid4(),
                    route_type="vent",
                    diameter_mm=50.0,
                    slope_percent=None,
                    vertices=[
                        {"role": "start", "x_mm": 1800.0, "y_mm": 1500.0},
                        {"role": "end", "x_mm": 1800.0, "y_mm": 2600.0},
                    ],
                    floor_number=1,
                    material="PVC",
                    source_status="derived_preliminary",
                    label="Vent to roof",
                    source_ref={
                        "source_table": "bim.plumbing_segments",
                        "source_id": "bathroom-vent-source",
                        "source_model_hash": "bathroom-sanitary-model",
                        "display_id": "L01-VNT-01",
                    },
                ),
            ],
        )

        result = await DXFGenerator().generate(sample_input)
        doc, _manifest = _read_primary_dxf(result)
        modelspace = doc.modelspace()

        assert len(modelspace.query('LWPOLYLINE[layer=="S-PIPE"]')) >= 1
        assert len(modelspace.query('LWPOLYLINE[layer=="S-VENT"]')) >= 1
        labels = [
            entity.dxf.text for entity in modelspace.query('TEXT[layer=="S-TEXT"]')
        ]
        assert any("BATHROOM DRAIN DN50 PVC S=1%" in label for label in labels)
        assert any("VENT TO ROOF DN50 PVC" in label for label in labels)

    @pytest.mark.asyncio
    async def test_renders_source_driven_sanitary_routes_with_xdata(
        self, sample_input: GeneratorInput
    ) -> None:
        """Canonical DXF carries the same route semantics as PIPE-LAYOUT."""
        floor_id = sample_input.rooms[0]["floor_id"]
        route_specs = [
            ("supply_cold", 20.0, None, "Fixture supply", "FX-01"),
            ("drain", 50.0, 2.0, "Fixture drain", "FX-01"),
            ("vent", 50.0, None, "Vent to roof", "FX-01"),
        ]
        routes = [
            DXFRouteInput(
                route_id=uuid.uuid4(),
                source_route_id=f"SAN-ROUTE-{index:02d}",
                route_type=route_type,
                diameter_mm=diameter,
                slope_percent=slope,
                vertices=[
                    {"x_mm": 500.0, "y_mm": 500.0},
                    {"x_mm": 1500.0, "y_mm": 500.0},
                    {"x_mm": 1500.0, "y_mm": 1800.0},
                ],
                floor_number=1,
                label=label,
                fixture_id=fixture_id,
                source_status="derived_preliminary",
                source_ref={
                    "source_table": "bim.plumbing_segments",
                    "source_id": f"source-{index}",
                    "source_model_hash": "sanitary-model-sha256",
                    "display_id": f"L01-RT-{index:02d}",
                },
            )
            for index, (
                route_type,
                diameter,
                slope,
                label,
                fixture_id,
            ) in enumerate(route_specs, start=1)
        ]
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="canonical",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=sample_input.rooms,
                    wall_segments=[],
                    openings=[],
                )
            ],
            routes=routes,
        )

        result = await DXFGenerator().generate(sample_input)
        document, _manifest = _read_primary_dxf(result)
        modelspace = document.modelspace()
        pipe_routes = list(modelspace.query('LWPOLYLINE[layer=="S-PIPE"]'))
        vent_routes = list(modelspace.query('LWPOLYLINE[layer=="S-VENT"]'))
        labels = [
            entity.dxf.text for entity in modelspace.query('TEXT[layer=="S-TEXT"]')
        ]

        assert len(pipe_routes) == 2
        assert len(vent_routes) == 1
        upper_labels = [label.upper() for label in labels]
        assert any("FIXTURE SUPPLY DN20" in label for label in upper_labels)
        assert any("FIXTURE DRAIN DN50 S=2%" in label for label in upper_labels)
        assert any("VENT TO ROOF DN50" in label for label in upper_labels)
        semantic_route_ids: set[str] = set()
        persisted_route_ids: set[str] = set()
        for entity in [*pipe_routes, *vent_routes]:
            xdata = [str(value) for _code, value in entity.get_xdata("SCAFFOLD")]
            semantic_route_ids.update(
                value.removeprefix("route_id=")
                for value in xdata
                if value.startswith("route_id=")
            )
            persisted_route_ids.update(
                value.removeprefix("persisted_route_id=")
                for value in xdata
                if value.startswith("persisted_route_id=")
            )
            assert "source_status=derived_preliminary" in xdata
            assert "source_model_hash=sanitary-model-sha256" in xdata
        assert semantic_route_ids == {
            "SAN-ROUTE-01",
            "SAN-ROUTE-02",
            "SAN-ROUTE-03",
        }
        assert persisted_route_ids == {str(route.route_id) for route in routes}

    @pytest.mark.asyncio
    async def test_renders_persisted_sanitary_fixture_without_route_placeholder(
        self, sample_input: GeneratorInput
    ) -> None:
        """A DB fixture remains editable and traceable even before routing is persisted."""
        floor_id = sample_input.rooms[0]["floor_id"]
        fixture_id = uuid.uuid4()
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="canonical",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=sample_input.rooms,
                    wall_segments=[],
                    openings=[],
                )
            ],
            fixtures=[
                DXFFixtureInput(
                    id=fixture_id,
                    fixture_type="toilet",
                    x_mm=1200.0,
                    y_mm=1400.0,
                    rotation_deg=90.0,
                    floor_number=1,
                    room_id=str(sample_input.rooms[0]["id"]),
                    catalog_ref="SAN-WC-01",
                    supply_type="cold_water",
                    drain_size_mm=100.0,
                    source_status="engineer_verified",
                    source_ref={
                        "source_table": "bim.plumbing_fixture_placements",
                        "source_id": str(fixture_id),
                        "source_model_hash": "fixture-model-sha256",
                        "display_id": "L01-WC-01",
                    },
                )
            ],
        )

        result = await DXFGenerator().generate(sample_input)
        document, manifest = _read_primary_dxf(result)
        fixture_entities = _drawn_parts(document.modelspace().query('*[layer=="S-FIXT"]'))
        fixture_labels = [
            entity.dxf.text
            for entity in document.modelspace().query('TEXT[layer=="S-TEXT"]')
        ]

        roles = {}
        for entity in fixture_entities:
            tags = [str(value) for _code, value in entity.get_xdata("SCAFFOLD")]
            role, = [value.split("=", 1)[1] for value in tags if value.startswith("contour_role=")]
            assert role not in roles
            roles[role] = entity
            assert "recipe_id=SCAFFOLD-SAN-CONTOUR/1" in tags
        assert {role: entity.dxftype() for role, entity in roles.items()} == {
            "source_connection_reference": "CIRCLE", "bowl_outer": "LWPOLYLINE",
            "seat_inner": "LWPOLYLINE", "cistern": "LWPOLYLINE", "flush_mark": "LINE",
        }
        anchor = roles["source_connection_reference"]
        assert (anchor.dxf.center.x, anchor.dxf.center.y) == pytest.approx((1200., 1400.))
        assert anchor.dxf.radius == pytest.approx(37.5)
        for role in ("bowl_outer", "seat_inner", "cistern"):
            contour = roles[role]
            assert contour.closed
            bulges = [float(point[2]) for point in contour.get_points("xyb")]
            assert sum(bulge != 0 for bulge in bulges) == (0 if role == "cistern" else 4)
        # Declared preliminary WC500x700 rotated90deg about the source anchor.
        from ezdxf import bbox
        bounds = bbox.extents([roles["bowl_outer"], roles["cistern"]])
        assert (bounds.extmin.x, bounds.extmin.y, bounds.extmax.x, bounds.extmax.y) == pytest.approx(
            (850., 1150., 1550., 1650.), abs=1e-6)
        assert "TOILET DN100 COLD_WATER" in fixture_labels
        assert manifest is not None
        assert manifest["floors"][0]["source_status_by_discipline"]["sanitary"] == (
            "verified"
        )
        for entity in fixture_entities:
            xdata = [str(value) for _code, value in entity.get_xdata("SCAFFOLD")]
            assert f"fixture_id={fixture_id}" in xdata
            assert "fixture_type=toilet" in xdata
            assert "source_table=bim.plumbing_fixture_placements" in xdata
            assert "source_status=engineer_verified" in xdata
            assert "source_model_hash=fixture-model-sha256" in xdata


# ── Test: Source-driven DXF geometry ──────────────────────────────────────


class TestDXFArchitecturalBaseline:
    @staticmethod
    def _source_driven_composition(
        sample_input: GeneratorInput,
        *,
        floor_count: int = 1,
        lot_width_mm: float = 12000.0,
        roof_slope_deg: float = 25.0,
        roof_material: str = "metal_sheet",
    ) -> DXFCompositionInput:
        floors: list[DXFFloorInput] = []
        devices: list[DXFDeviceInput] = []
        for floor_number in range(1, floor_count + 1):
            floor_id = uuid.uuid4()
            rooms = []
            for index, (name, room_type) in enumerate(
                [("Living", "living_room"), ("Kitchen", "kitchen")]
            ):
                room_id = uuid.uuid4()
                x_mm = float(index * 4000)
                rooms.append(
                    {
                        "id": room_id,
                        "name": f"{name} {floor_number}",
                        "type": room_type,
                        "boundary_vertices": [
                            (x_mm, 0.0),
                            (x_mm + 4000.0, 0.0),
                            (x_mm + 4000.0, 5000.0),
                            (x_mm, 5000.0),
                        ],
                        "area_m2": 20.0,
                    }
                )
            floors.append(
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=floor_number,
                    level_z_mm=float((floor_number - 1) * 3000),
                    footprint=[],
                    rooms=rooms,
                    wall_segments=[],
                    openings=[],
                )
            )
            devices.append(
                DXFDeviceInput(
                    id=uuid.uuid4(),
                    device_type="ceiling_light",
                    mounting="ceiling",
                    x_mm=2000.0,
                    y_mm=2500.0,
                    floor_number=floor_number,
                    label=f"LT-F{floor_number}-01",
                    room_id=str(rooms[0]["id"]),
                    source_status="calculated",
                )
            )

        roof_vertices = [
            (-500.0, -500.0),
            (8500.0, -500.0),
            (8500.0, 5500.0),
            (-500.0, 5500.0),
        ]
        return DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="architectural_baseline",
            floor_count=floor_count,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=floors,
            devices=devices,
            site_boundary=DXFSiteBoundaryInput(
                vertices=[
                    (0.0, 0.0),
                    (lot_width_mm, 0.0),
                    (lot_width_mm, 18000.0),
                    (0.0, 18000.0),
                ],
                road_frontage_edges=[(0, 1)],
                setback_rules={
                    "front_m": 3.0,
                    "rear_m": 2.0,
                    "left_m": 1.5,
                    "right_m": 1.5,
                },
                source_status="preliminary",
                source_ref={"source_table": "bim.site_boundary_vertices"},
            ),
            roof=DXFRoofInput(
                planes=[
                    {
                        "id": uuid.uuid4(),
                        "label": "R1",
                        "roof_type_code": "hip_roof",
                        "slope_deg": roof_slope_deg,
                        "slope_direction_deg": 90.0,
                        "overhang_mm": 500.0,
                        "material": roof_material,
                        "vertices": roof_vertices,
                        "downspout_positions": [roof_vertices[0], roof_vertices[2]],
                        "source_status": "preliminary",
                        "source_ref": {
                            "source_table": "bim.roof_planes",
                            "source_id": "roof-R1",
                        },
                    }
                ]
            ),
        )

    @pytest.mark.asyncio
    async def test_auxiliary_dxf_layouts_are_source_driven_and_editable(
        self, sample_input: GeneratorInput
    ) -> None:
        sample_input.spec_json["architecture"] = {"ceiling_height_m": 2.7}
        sample_input.dxf_composition = self._source_driven_composition(sample_input)

        result = await DXFGenerator().generate(sample_input)
        doc, _manifest = _read_primary_dxf(result)
        layout_names = set(doc.layout_names_in_taborder())
        modelspace = doc.modelspace()

        assert {"Layout1", "RCP-F1", "ROOF-PLAN", "SITE-PLAN"} <= layout_names
        assert result.metadata["auxiliary_sheet_count"] == 3
        ceiling_boundaries = list(modelspace.query('LWPOLYLINE[layer=="A-CEIL"]'))
        source_rooms = sample_input.dxf_composition.floors[0].rooms
        assert len(ceiling_boundaries) == len(source_rooms)
        assert not modelspace.query('LINE[layer=="A-CEIL"]')
        for boundary, room in zip(ceiling_boundaries, source_rooms):
            assert boundary.closed
            actual = list(boundary.get_points("xy"))
            expected = room["boundary_vertices"]
            assert len(actual) == len(expected)
            for (x, y), (source_x, source_y) in zip(actual, expected):
                assert (x - actual[0][0], y - actual[0][1]) == pytest.approx(
                    (source_x - expected[0][0], source_y - expected[0][1]),
                    rel=0, abs=1e-6,
                )
        assert len(list(symbol_parts(modelspace.query('*[layer=="E-LIGHT"]')))) >= 4
        assert len(modelspace.query('*[layer=="A-ROOF"]')) >= 8
        assert len(modelspace.query('*[layer=="C-SITE"]')) == 1
        assert len(modelspace.query('*[layer=="C-ROAD"]')) == 1
        assert len(modelspace.query('*[layer=="C-SETBACK"]')) == 1
        for name in layout_names:
            if name == "Model":
                continue
            viewports = list(doc.layout(name).query("VIEWPORT"))
            assert sum(int(viewport.dxf.get("id", 0)) == 1 for viewport in viewports) == 1
            assert sum(
                int(viewport.dxf.get("id", 0)) > 1
                and int(viewport.dxf.get("status", 0)) > 0
                for viewport in viewports
            ) == 1

        text_values = [entity.dxf.text for entity in modelspace.query("TEXT")]
        for room in source_rooms:
            for field, expected in (("name", room["name"]), ("ceiling", "CLG 2.70m")):
                labels = [entity for entity in modelspace.query("MTEXT")
                          if entity.has_xdata("SCAFFOLD") and
                          {"RCP_ROOM", f"room_id={room['id']}", f"room_label_field={field}"} <=
                          {str(tag.value) for tag in entity.get_xdata("SCAFFOLD")}]
                assert len(labels) == 1
                assert labels[0].plain_text() == expected
        assert "CEILING FINISH / GRID NOT SPECIFIED - NO GRID ASSUMED" in text_values
        assert any(
            "HIP ROOF / SLOPE 25 DEG / METAL SHEET" in value for value in text_values
        )
        assert any(
            "LOT 12.00 x 18.00m / 216.00m2 / 54.00 sq.wah" in value
            for value in text_values
        )
        assert "SETBACK F3 R2 L1.5 R1.5 m" in text_values
        assert any("VERIFY SURVEY" in value for value in text_values)

    @pytest.mark.asyncio
    async def test_auxiliary_dxf_geometry_changes_with_brief_sources(
        self, sample_input: GeneratorInput
    ) -> None:
        first_input = deepcopy(sample_input)
        first_input.dxf_composition = self._source_driven_composition(
            first_input,
            lot_width_mm=12000.0,
            roof_slope_deg=25.0,
            roof_material="metal_sheet",
        )
        second_input = deepcopy(sample_input)
        second_input.export_id = uuid.uuid4()
        second_input.dxf_composition = self._source_driven_composition(
            second_input,
            lot_width_mm=15000.0,
            roof_slope_deg=35.0,
            roof_material="concrete_tile",
        )

        first = await DXFGenerator().generate(first_input)
        second = await DXFGenerator().generate(second_input)
        first_doc, _first_manifest = _read_primary_dxf(first)
        second_doc, _second_manifest = _read_primary_dxf(second)
        first_text = {
            entity.dxf.text for entity in first_doc.modelspace().query("TEXT")
        }
        second_text = {
            entity.dxf.text for entity in second_doc.modelspace().query("TEXT")
        }

        assert any("LOT 12.00 x 18.00m" in value for value in first_text)
        assert any("LOT 15.00 x 18.00m" in value for value in second_text)
        assert any("SLOPE 25 DEG / METAL SHEET" in value for value in first_text)
        assert any("SLOPE 35 DEG / CONCRETE TILE" in value for value in second_text)
        assert first.content != second.content

    @pytest.mark.asyncio
    async def test_multifloor_package_assigns_site_roof_and_rcp_layouts(
        self, sample_input: GeneratorInput
    ) -> None:
        sample_input.dxf_composition = self._source_driven_composition(
            sample_input,
            floor_count=2,
        )

        result = await DXFGenerator().generate(sample_input)
        assert result.file_format == "zip"
        with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            first_doc = ezdxf.read(
                io.StringIO(archive.read("dxf/floor-1.dxf").decode("utf-8"))
            )
            second_doc = ezdxf.read(
                io.StringIO(archive.read("dxf/floor-2.dxf").decode("utf-8"))
            )

        assert manifest["auxiliary_sheet_count"] == 4
        assert {
            sheet["layout_name"] for sheet in manifest["floors"][0]["auxiliary_sheets"]
        } == {"RCP-F1", "SITE-PLAN"}
        assert {
            sheet["layout_name"] for sheet in manifest["floors"][1]["auxiliary_sheets"]
        } == {"RCP-F2", "ROOF-PLAN"}
        assert {"RCP-F1", "SITE-PLAN"} <= set(first_doc.layout_names_in_taborder())
        assert {"RCP-F2", "ROOF-PLAN"} <= set(second_doc.layout_names_in_taborder())

    @pytest.mark.asyncio
    async def test_room_types_drive_editable_preliminary_plan_symbols(
        self, sample_input: GeneratorInput
    ) -> None:
        """CAD details vary with Brief-derived room types without becoming quantity data."""
        floor_id = uuid.uuid4()
        room_types = [
            "bedroom",
            "bathroom",
            "kitchen",
            "living_room",
            "parking",
        ]
        rooms = []
        for index, room_type in enumerate(room_types):
            room_id = uuid.uuid4()
            x_mm = float(index * 3500)
            rooms.append(
                {
                    "id": room_id,
                    "name": room_type.replace("_", " ").title(),
                    "type": room_type,
                    "boundary_vertices": [
                        (x_mm, 0.0),
                        (x_mm + 3200.0, 0.0),
                        (x_mm + 3200.0, 4200.0),
                        (x_mm, 4200.0),
                    ],
                    "width_m": 3.2,
                    "length_m": 4.2,
                    "area_m2": 13.44,
                }
            )
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="architectural_baseline",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=rooms,
                    wall_segments=[],
                    openings=[],
                )
            ],
        )

        result = await DXFGenerator().generate(sample_input)
        doc, _manifest = _read_primary_dxf(result)
        detail_entities = list(doc.modelspace().query('*[layer=="A-FIXT"]'))

        assert result.metadata["architectural_detail_entity_count"] == len(
            detail_entities
        )
        # One item is one block, so it moves and counts as one piece.
        assert detail_entities and {entity.dxftype() for entity in detail_entities} == {"INSERT"}
        assert len(list(symbol_parts(detail_entities))) >= 20
        assert all(
            "source_status=derived_preliminary"
            in " ".join(str(tag.value) for tag in entity.get_xdata("SCAFFOLD"))
            for entity in detail_entities
        )
        assert all(
            "quantity_source=false"
            in " ".join(str(tag.value) for tag in entity.get_xdata("SCAFFOLD"))
            for entity in detail_entities
        )

    @pytest.mark.asyncio
    async def test_room_labels_are_width_aware_ascii_safe_and_source_driven(
        self, sample_input: GeneratorInput
    ) -> None:
        floor_id = uuid.uuid4()
        bathroom_id = uuid.uuid4()
        hallway_id = uuid.uuid4()
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="architectural_baseline",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": bathroom_id,
                            "name": "Bathroom 2",
                            "type": "bathroom",
                            "boundary_vertices": [
                                (0.0, 0.0),
                                (1500.0, 0.0),
                                (1500.0, 2500.0),
                                (0.0, 2500.0),
                            ],
                            "area_m2": 3.75,
                        },
                        {
                            "id": hallway_id,
                            "name": "Hallway Floor 2",
                            "type": "hallway",
                            "boundary_vertices": [
                                (1500.0, 0.0),
                                (3000.0, 0.0),
                                (3000.0, 4000.0),
                                (1500.0, 4000.0),
                            ],
                            "area_m2": 6.0,
                        },
                    ],
                    wall_segments=[],
                    openings=[],
                )
            ],
        )

        result = await DXFGenerator().generate(sample_input)
        doc, _manifest = _read_primary_dxf(result)
        labels = [
            entity.dxf.text
            for entity in doc.modelspace().query('TEXT[layer=="A-ROOM"]')
        ]

        assert "Bathroom 2" in labels
        assert "Hall 2" in labels
        assert "3.8 m2" in labels
        assert "6.0 m2" in labels
        assert all("\u00b2" not in label for label in labels)
        assert len(labels) == 4


class TestDXFSourceGeometry:
    @pytest.mark.asyncio
    async def test_renders_persisted_room_walls_and_hosted_openings(
        self, sample_input: GeneratorInput
    ) -> None:
        floor_id = uuid.uuid4()
        room_id = uuid.uuid4()
        wall_ids = [uuid.uuid4() for _ in range(4)]
        door_id = uuid.uuid4()
        window_id = uuid.uuid4()
        wall_rows = [
            {
                "id": wall_ids[0],
                "room_id": room_id,
                "start_x_mm": 1200.0,
                "start_y_mm": 800.0,
                "end_x_mm": 5200.0,
                "end_y_mm": 800.0,
                "thickness_mm": 150.0,
                "status": "preliminary",
            },
            {
                "id": wall_ids[1],
                "room_id": room_id,
                "start_x_mm": 5200.0,
                "start_y_mm": 800.0,
                "end_x_mm": 5200.0,
                "end_y_mm": 3800.0,
                "thickness_mm": 150.0,
                "status": "preliminary",
            },
            {
                "id": wall_ids[2],
                "room_id": room_id,
                "start_x_mm": 5200.0,
                "start_y_mm": 3800.0,
                "end_x_mm": 1200.0,
                "end_y_mm": 3800.0,
                "thickness_mm": 150.0,
                "status": "preliminary",
            },
            {
                "id": wall_ids[3],
                "room_id": room_id,
                "start_x_mm": 1200.0,
                "start_y_mm": 3800.0,
                "end_x_mm": 1200.0,
                "end_y_mm": 800.0,
                "thickness_mm": 150.0,
                "status": "preliminary",
            },
        ]
        for wall in wall_rows:
            wall.update(height_mm=2800.0, level_z_mm=0.0)
        opening_rows = [
            {
                "id": door_id,
                "room_id": room_id,
                "opening_type": "door",
                "host_wall_segment_id": wall_ids[0],
                "position_along_wall_mm": 1000.0,
                "width_mm": 900.0,
                "height_mm": 2100.0,
                "sill_height_mm": 0.0,
                "swing_direction": "inward",
                "swing_side": "left",
                "status": "preliminary",
            },
            {
                "id": window_id,
                "room_id": room_id,
                "opening_type": "window",
                "host_wall_segment_id": wall_ids[1],
                "position_along_wall_mm": 700.0,
                "width_mm": 1200.0,
                "height_mm": 1200.0,
                "sill_height_mm": 900.0,
                "status": "preliminary",
            },
        ]
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="canonical",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": room_id,
                            "name": "Living Room",
                            "type": "living_room",
                            "width_m": 4.0,
                            "length_m": 3.0,
                            "area_m2": 12.0,
                            "boundary_vertices": [
                                (1200.0, 800.0),
                                (5200.0, 800.0),
                                (5200.0, 3800.0),
                                (1200.0, 3800.0),
                            ],
                        }
                    ],
                    wall_segments=wall_rows,
                    openings=opening_rows,
                )
            ],
        )

        result = await DXFGenerator().generate(sample_input)
        doc, _manifest = _read_primary_dxf(result)
        modelspace = doc.modelspace()

        room_polylines = list(modelspace.query('LWPOLYLINE[layer=="A-ROOM"]'))
        assert len(room_polylines) == 1
        assert list(room_polylines[0].get_points("xy")) == pytest.approx(
            [
                (1200.0, 800.0),
                (5200.0, 800.0),
                (5200.0, 3800.0),
                (1200.0, 3800.0),
            ]
        )

        def xdata_text(entity: Any) -> str:
            return " ".join(str(tag.value) for tag in entity.get_xdata("SCAFFOLD"))

        wall_xdata = {
            xdata_text(entity) for entity in modelspace.query('LINE[layer=="A-WALL"]')
        }
        assert all(
            any(f"wall_id={wall_id}" in text for text in wall_xdata)
            for wall_id in wall_ids
        )
        door_entities = _drawn_parts(modelspace.query('*[layer=="A-DOOR"]'))
        window_entities = _drawn_parts(modelspace.query('*[layer=="A-WIND"]'))
        assert len(door_entities) == 3
        assert len(window_entities) == 3
        assert all(
            f"opening_id={door_id}" in xdata_text(entity) for entity in door_entities
        )
        assert all(
            f"host_wall_id={wall_ids[0]}" in xdata_text(entity)
            for entity in door_entities
        )
        assert all(
            f"opening_id={window_id}" in xdata_text(entity)
            for entity in window_entities
        )
        assert all(
            f"host_wall_id={wall_ids[1]}" in xdata_text(entity)
            for entity in window_entities
        )

        threshold = next(
            entity
            for entity in door_entities
            if entity.dxftype() == "LINE"
            and entity.dxf.start.y == pytest.approx(entity.dxf.end.y)
        )
        assert threshold.dxf.start.y == pytest.approx(800.0)
        assert sorted((threshold.dxf.start.x, threshold.dxf.end.x)) == pytest.approx(
            [2200.0, 3100.0]
        )
        assert all(
            entity.dxf.start.x == pytest.approx(entity.dxf.end.x)
            for entity in window_entities
        )
        assert any(
            entity.dxf.start.x == pytest.approx(5200.0) for entity in window_entities
        )

    @pytest.mark.asyncio
    async def test_does_not_invent_openings_when_source_has_none(
        self, sample_input: GeneratorInput
    ) -> None:
        floor_id = uuid.uuid4()
        room_id = uuid.uuid4()
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=sample_input.project_id,
            profile="canonical",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": room_id,
                            "name": "Unopened Room",
                            "type": "storage",
                            "width_m": 3.0,
                            "length_m": 3.0,
                            "area_m2": 9.0,
                            "boundary_vertices": [
                                (0.0, 0.0),
                                (3000.0, 0.0),
                                (3000.0, 3000.0),
                                (0.0, 3000.0),
                            ],
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                )
            ],
        )

        result = await DXFGenerator().generate(sample_input)
        doc, _manifest = _read_primary_dxf(result)
        modelspace = doc.modelspace()

        assert len(modelspace.query('*[layer=="A-DOOR"]')) == 0
        assert len(modelspace.query('*[layer=="A-WIND"]')) == 0


# ── Test: Pipe Layout Generator ───────────────────────────────────────────


class TestPipeLayoutGenerator:
    """Tests for Pipe Layout PDF generator."""

    @pytest.mark.asyncio
    async def test_generates_valid_pdf(self, sample_input: GeneratorInput) -> None:
        """Should produce valid PDF."""
        gen = PipeLayoutGenerator()
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "pdf"
        assert result.document_code == "PIPE-LAYOUT"
        assert result.content[:4] == b"%PDF"

    @pytest.mark.asyncio
    async def test_uses_white_sheet_background_with_dark_labels(
        self, sample_input: GeneratorInput
    ) -> None:
        """Preview/download PDFs must render as black text on white paper."""
        result = await PipeLayoutGenerator().generate(sample_input)
        stream_text = _pdf_content_stream_text(result.content)

        assert "1 1 1 rg" in stream_text
        assert ".05 .05 .05 rg" in stream_text
        assert "0.03 0.04 0.05 rg" not in stream_text
        assert ".03 .04 .05 rg" not in stream_text

    @pytest.mark.asyncio
    async def test_renders_source_driven_route_model_not_static_zones(
        self, sample_input: GeneratorInput
    ) -> None:
        """PIPE-LAYOUT must draw fixture/route semantics, not hardcoded zone boxes."""
        result = await PipeLayoutGenerator().generate(sample_input)
        reader = PdfReader(io.BytesIO(result.content))
        text = _pdf_text(result.content)

        assert result.metadata["route_model_hash"]
        assert result.metadata["route_model_status"] == "derived_preliminary"
        assert result.metadata["source_status"] == result.metadata["route_model_status"]
        assert result.metadata["route_validation"]["is_complete"] is True
        assert result.metadata["fixture_count"] >= 4
        assert result.metadata["route_segment_count"] > result.metadata["fixture_count"]
        assert {"supply", "drain", "soil", "vent"}.issubset(
            set(result.metadata["system_classes"])
        )
        assert result.metadata["sheet_count"] == len(reader.pages)
        assert result.metadata["sheet_count"] >= 2
        assert result.metadata["detail_sheet_count"] >= 1
        assert _pdf_vector_operator_count(result.content) >= 80
        for expected in ["Main Stack", "Cleanout", "Vent to roof", "DN100", "1:100"]:
            assert expected in text
        for expected in [
            "WET-ROOM PIPE DETAILS",
            "ตารางแนวท่อ (Route Schedule)",
            "สุขภัณฑ์ (Fixtures)",
            "SUPPLY DN",
            "VENT DN",
        ]:
            assert expected in text
        assert "2F Bathroom" not in text


# ── Test: AutoLISP Generator ──────────────────────────────────────────────


class TestAutoLISPGenerator:
    """Tests for AutoLISP script generator."""

    @pytest.mark.asyncio
    async def test_generates_valid_lsp(self, sample_input: GeneratorInput) -> None:
        """Should produce valid LSP content."""
        gen = AutoLISPGenerator()
        result = await gen.generate(sample_input)
        assert isinstance(result, GeneratorResult)
        assert result.file_format == "lsp"
        assert result.document_code == "AUTOLISP"
        assert len(result.content) > 0
        content_str = result.content.decode("utf-8")
        # Should contain Lisp functions
        assert "defun" in content_str
        assert "SCAFFOLD-DRAW" in content_str
        assert "SCAFFOLD-LABEL" in content_str
        assert "Canonical drawing: FLR-PLAN-DXF" in content_str
        assert "Design Run ID:" in content_str
        assert "Geometry Sources: layout_engine" in content_str
        assert "Units: millimeters" in content_str
        assert result.metadata["role"] == "cad_helper"
        assert result.metadata["canonical_cad_output"] == "FLR-PLAN-DXF"
        assert result.metadata["drawing_units"] == "millimeters"
        assert content_str.count("(") == content_str.count(")")

    @pytest.mark.asyncio
    async def test_uses_dxf_composition_coordinates_without_relayout(
        self, sample_input: GeneratorInput
    ) -> None:
        """LSP room geometry must use the same positioned source as FLR-PLAN-DXF."""
        floor_id = uuid.uuid4()
        room_id = uuid.uuid4()
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=uuid.uuid4(),
            profile="canonical",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="verified",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": room_id,
                            "name": "Wet Room",
                            "type": "bathroom",
                            "x": 12.5,
                            "y": 7.25,
                            "width_m": 3.2,
                            "length_m": 2.4,
                            "area_m2": 7.68,
                            "source_ref": {
                                "source_table": "bim.room_boundary_vertices",
                                "source_id": str(room_id),
                                "source_field": "boundary/geometry",
                                "source_status": "verified",
                            },
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                )
            ],
        )

        result = await AutoLISPGenerator().generate(sample_input)
        text = result.content.decode("utf-8")

        assert "12500.000 7250.000 3200.000 2400.000" in text
        source_path = f"bim.room_boundary_vertices:{room_id}:boundary/geometry"
        assert f"Geometry Sources: {source_path}" in text
        assert result.metadata["source_paths"] == [source_path]
        assert result.metadata["source_statuses"] == ["verified"]
        assert "scaffold:linetype-or-continuous" in text

    def test_preserves_positioned_coordinates_across_multiple_floors(
        self, sample_input: GeneratorInput
    ) -> None:
        """Room rows retain source origins; presentation must not rewrite geometry."""

        floor_one_room = uuid.uuid4()
        floor_two_room = uuid.uuid4()
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=uuid.uuid4(),
            profile="canonical",
            floor_count=2,
            stair_shaft=None,
            riser_zones=[],
            source_status="verified",
            floors=[
                DXFFloorInput(
                    floor_id=uuid.uuid4(),
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": floor_one_room,
                            "name": "Ground Room",
                            "x": 2.5,
                            "y": 3.5,
                            "width_m": 4.0,
                            "length_m": 5.0,
                            "source_ref": {
                                "source_table": "bim.room_boundary_vertices",
                                "source_id": str(floor_one_room),
                                "source_field": "boundary/geometry",
                                "source_status": "verified",
                            },
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                ),
                DXFFloorInput(
                    floor_id=uuid.uuid4(),
                    floor_number=2,
                    level_z_mm=3000.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": floor_two_room,
                            "name": "Upper Room",
                            "x": 1.25,
                            "y": 0.75,
                            "width_m": 3.0,
                            "length_m": 4.0,
                            "source_ref": {
                                "source_table": "bim.room_boundary_vertices",
                                "source_id": str(floor_two_room),
                                "source_field": "boundary/geometry",
                                "source_status": "verified",
                            },
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                ),
            ],
        )

        rooms = {room.room_id: room for room in build_autolisp_rooms(sample_input)}

        assert rooms[str(floor_one_room)].x_mm == pytest.approx(2500.0)
        assert rooms[str(floor_one_room)].y_mm == pytest.approx(3500.0)
        assert rooms[str(floor_two_room)].x_mm == pytest.approx(1250.0)
        assert rooms[str(floor_two_room)].y_mm == pytest.approx(750.0)

    @pytest.mark.asyncio
    async def test_refuses_explicit_composition_without_per_room_provenance(
        self, sample_input: GeneratorInput
    ) -> None:
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=uuid.uuid4(),
            profile="canonical",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="verified",
            floors=[
                DXFFloorInput(
                    floor_id=uuid.uuid4(),
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": uuid.uuid4(),
                            "name": "Unproven Room",
                            "x": 1.0,
                            "y": 2.0,
                            "width_m": 3.0,
                            "length_m": 4.0,
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                )
            ],
        )

        with pytest.raises(ValueError, match="requires room geometry"):
            await AutoLISPGenerator().generate(sample_input)

    @pytest.mark.asyncio
    async def test_incomplete_dxf_source_falls_through_to_positioned_ledger(
        self, sample_input: GeneratorInput
    ) -> None:
        """A partial high-priority source must not be silently re-laid out."""
        floor_id = uuid.uuid4()
        ledger_room_id = uuid.uuid4()
        sample_input.dxf_composition = DXFCompositionInput(
            building_id=uuid.uuid4(),
            profile="canonical",
            floor_count=1,
            stair_shaft=None,
            riser_zones=[],
            source_status="verified",
            floors=[
                DXFFloorInput(
                    floor_id=floor_id,
                    floor_number=1,
                    level_z_mm=0.0,
                    footprint=[],
                    rooms=[
                        {
                            "id": uuid.uuid4(),
                            "name": "Incomplete",
                            "width_m": 3.0,
                            "length_m": 4.0,
                        }
                    ],
                    wall_segments=[],
                    openings=[],
                )
            ],
        )
        sample_input.house_ledger = {
            "architecture": {
                "rooms": [
                    {
                        "room_id": str(ledger_room_id),
                        "floor_id": str(floor_id),
                        "floor_number": 1,
                        "name": "Ledger Room",
                        "room_type": "living_room",
                        "boundary_points": [
                            {"x_m": 2.0, "y_m": 3.0},
                            {"x_m": 7.0, "y_m": 3.0},
                            {"x_m": 7.0, "y_m": 9.0},
                            {"x_m": 2.0, "y_m": 9.0},
                        ],
                        "source_ref": {
                            "source_table": "bim.room_boundary_vertices",
                            "source_id": str(ledger_room_id),
                            "source_field": "boundary/geometry",
                            "source_status": "engineer_verified",
                        },
                    }
                ]
            }
        }

        result = await AutoLISPGenerator().generate(sample_input)
        text = result.content.decode("utf-8")

        assert "2000.000 3000.000 5000.000 6000.000" in text
        assert "Incomplete" not in text
        assert result.metadata["source_statuses"] == ["engineer_verified"]
        assert result.metadata["source_paths"] == [
            f"bim.room_boundary_vertices:{ledger_room_id}:boundary/geometry"
        ]

    @pytest.mark.asyncio
    async def test_preserves_mixed_per_room_ledger_provenance(
        self, sample_input: GeneratorInput
    ) -> None:
        first_id = uuid.uuid4()
        second_id = uuid.uuid4()
        sample_input.house_ledger = {
            "architecture": {
                "rooms": [
                    {
                        "room_id": str(first_id),
                        "floor_number": 1,
                        "name": "Verified Room",
                        "room_type": "bedroom",
                        "x_m": 0.0,
                        "y_m": 0.0,
                        "width_m": 4.0,
                        "length_m": 5.0,
                        "source_ref": {
                            "source_table": "bim.room_boundary_vertices",
                            "source_id": str(first_id),
                            "source_field": "boundary/geometry",
                            "source_status": "engineer_verified",
                        },
                    },
                    {
                        "room_id": str(second_id),
                        "floor_number": 1,
                        "name": "Brief Room",
                        "room_type": "study",
                        "x_m": 4.0,
                        "y_m": 0.0,
                        "width_m": 3.0,
                        "length_m": 5.0,
                        "source_ref": {
                            "source_table": "bim.rooms",
                            "source_id": str(second_id),
                            "source_field": "program",
                            "source_status": "user_provided",
                        },
                    },
                ]
            }
        }

        result = await AutoLISPGenerator().generate(sample_input)

        assert result.metadata["source_statuses"] == [
            "engineer_verified",
            "user_provided",
        ]
        assert result.metadata["source_paths"] == sorted(
            [
                f"bim.room_boundary_vertices:{first_id}:boundary/geometry",
                f"bim.rooms:{second_id}:program",
            ]
        )

    @pytest.mark.asyncio
    async def test_changes_room_data_for_different_house_designs(
        self, sample_input: GeneratorInput
    ) -> None:
        """Two briefs with different room programs must not produce fixed output."""
        first = await AutoLISPGenerator().generate(sample_input)
        extension_id = uuid.uuid4()
        sample_input.rooms.append(
            {
                "id": extension_id,
                "name": "Kitchen Extension",
                "width_m": 6.0,
                "length_m": 4.5,
                "type": "kitchen",
                "area_m2": 27.0,
                "floor_id": sample_input.rooms[0]["floor_id"],
                "floor_name": "Floor 1",
                "floor_number": 1,
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": str(extension_id),
                    "source_field": "program",
                    "source_status": "user_provided",
                },
            }
        )
        second = await AutoLISPGenerator().generate(sample_input)

        assert first.content != second.content
        assert first.metadata["room_count"] == 3
        assert second.metadata["room_count"] == 4
        assert b"Kitchen Extension" in second.content

    @pytest.mark.asyncio
    async def test_refuses_placeholder_when_room_source_is_empty(self) -> None:
        empty = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Empty",
            project_code="EMPTY-001",
            design_run_id=uuid.uuid4(),
            spec_version=1,
        )

        with pytest.raises(ValueError, match="requires room geometry"):
            await AutoLISPGenerator().generate(empty)

    @pytest.mark.asyncio
    async def test_refuses_placeholder_dimensions(self) -> None:
        incomplete = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Incomplete",
            project_code="INCOMPLETE-001",
            design_run_id=uuid.uuid4(),
            spec_version=1,
            rooms=[
                {
                    "id": uuid.uuid4(),
                    "name": "No Dimensions",
                    "floor_number": 1,
                }
            ],
        )

        with pytest.raises(ValueError, match="requires room geometry"):
            await AutoLISPGenerator().generate(incomplete)

    @pytest.mark.asyncio
    async def test_refuses_derived_room_without_per_room_provenance(self) -> None:
        unproven = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Unproven",
            project_code="UNPROVEN-001",
            design_run_id=uuid.uuid4(),
            spec_version=1,
            rooms=[
                {
                    "id": uuid.uuid4(),
                    "name": "Dimensions Without Source",
                    "floor_number": 1,
                    "width_m": 3.0,
                    "length_m": 4.0,
                }
            ],
        )

        with pytest.raises(ValueError, match="requires room geometry"):
            await AutoLISPGenerator().generate(unproven)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("x_value", "y_value"),
        [
            ("not-a-number", 2.0),
            (1.0, "not-a-number"),
            (float("nan"), 2.0),
            (1.0, float("inf")),
        ],
    )
    async def test_refuses_malformed_position_coordinates(
        self, x_value: object, y_value: object
    ) -> None:
        malformed = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Malformed",
            project_code="MALFORMED-001",
            design_run_id=uuid.uuid4(),
            spec_version=1,
            rooms=[
                {
                    "id": uuid.uuid4(),
                    "name": "Fallback Must Not Win",
                    "floor_number": 1,
                    "width_m": 3.0,
                    "length_m": 4.0,
                }
            ],
            house_ledger={
                "architecture": {
                    "rooms": [
                        {
                            "room_id": str(uuid.uuid4()),
                            "floor_number": 1,
                            "name": "Malformed Position",
                            "room_type": "bedroom",
                            "x_m": x_value,
                            "y_m": y_value,
                            "width_m": 3.0,
                            "length_m": 4.0,
                            "source_ref": {
                                "source_table": "bim.rooms",
                                "source_id": "malformed",
                                "source_field": "geometry",
                                "source_status": "user_provided",
                            },
                        }
                    ]
                }
            },
        )

        with pytest.raises(ValueError, match="requires room geometry"):
            await AutoLISPGenerator().generate(malformed)

    @pytest.mark.asyncio
    async def test_refuses_half_present_or_malformed_boundary_vertices(self) -> None:
        room_id = uuid.uuid4()
        malformed = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Malformed Boundary",
            project_code="MALFORMED-BOUNDARY-001",
            design_run_id=uuid.uuid4(),
            spec_version=1,
            rooms=[
                {
                    "id": uuid.uuid4(),
                    "name": "Fallback Must Not Win",
                    "floor_number": 1,
                    "width_m": 3.0,
                    "length_m": 4.0,
                }
            ],
            dxf_composition=DXFCompositionInput(
                building_id=uuid.uuid4(),
                profile="canonical",
                floor_count=1,
                stair_shaft=None,
                riser_zones=[],
                source_status="verified",
                floors=[
                    DXFFloorInput(
                        floor_id=uuid.uuid4(),
                        floor_number=1,
                        level_z_mm=0.0,
                        footprint=[],
                        rooms=[
                            {
                                "id": room_id,
                                "name": "Invalid Boundary",
                                "boundary_vertices": [
                                    {"x_mm": 0.0, "y_mm": 0.0},
                                    {"x_mm": 3000.0},
                                    {"x_mm": 3000.0, "y_mm": "invalid"},
                                ],
                                "source_ref": {
                                    "source_table": "bim.room_boundary_vertices",
                                    "source_id": str(room_id),
                                    "source_field": "boundary/geometry",
                                    "source_status": "verified",
                                },
                            }
                        ],
                        wall_segments=[],
                        openings=[],
                    )
                ],
            ),
        )

        with pytest.raises(ValueError, match="requires room geometry"):
            await AutoLISPGenerator().generate(malformed)

    @pytest.mark.asyncio
    async def test_refuses_declared_boundary_source_without_coordinates(self) -> None:
        room_id = uuid.uuid4()
        malformed = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Missing Boundary",
            project_code="MISSING-BOUNDARY-001",
            design_run_id=uuid.uuid4(),
            spec_version=1,
            rooms=[
                {
                    "id": room_id,
                    "name": "Fallback Must Not Win",
                    "floor_number": 1,
                    "width_m": 3.0,
                    "length_m": 4.0,
                }
            ],
            house_ledger={
                "architecture": {
                    "rooms": [
                        {
                            "room_id": str(room_id),
                            "floor_number": 1,
                            "name": "Declared Boundary",
                            "width_m": 3.0,
                            "length_m": 4.0,
                            "source_ref": {
                                "source_table": "bim.room_boundary_vertices",
                                "source_id": str(room_id),
                                "source_field": "boundary/geometry",
                                "source_status": "verified",
                            },
                        }
                    ]
                }
            },
        )

        with pytest.raises(ValueError, match="requires room geometry"):
            await AutoLISPGenerator().generate(malformed)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("source_status", ["none", "unverified"])
    async def test_refuses_unusable_positioned_source_status(
        self, source_status: str
    ) -> None:
        room_id = uuid.uuid4()
        unusable = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Unusable Status",
            project_code="UNUSABLE-STATUS-001",
            design_run_id=uuid.uuid4(),
            spec_version=1,
            house_ledger={
                "architecture": {
                    "rooms": [
                        {
                            "room_id": str(room_id),
                            "floor_number": 1,
                            "name": "Unusable Status",
                            "x_m": 0.0,
                            "y_m": 0.0,
                            "width_m": 3.0,
                            "length_m": 4.0,
                            "source_ref": {
                                "source_table": "bim.rooms",
                                "source_id": str(room_id),
                                "source_field": "position/geometry",
                                "source_status": source_status,
                            },
                        }
                    ]
                }
            },
        )

        with pytest.raises(ValueError, match="requires room geometry"):
            await AutoLISPGenerator().generate(unusable)


# ── Test: Base Generator ──────────────────────────────────────────────────


class TestBaseGenerator:
    """Tests for the base generator class."""

    def test_generator_input_defaults(self) -> None:
        """GeneratorInput should have sensible defaults."""
        gi = GeneratorInput(
            project_id=uuid.uuid4(),
            project_name="Test",
            project_code="T-001",
            design_run_id=uuid.uuid4(),
            spec_version=1,
        )
        assert gi.rooms == []
        assert gi.calc_results == {}
        assert gi.boq_items == []
        assert gi.has_solar is False
        assert gi.has_ev is False
        assert gi.spec_json == {}

    def test_is_preliminary_true_by_default(self, sample_input: GeneratorInput) -> None:
        """Default spec with LOD < 300 should be preliminary."""
        gen = OwnerSummaryGenerator()
        assert gen.is_preliminary(sample_input.spec_json) is True

    def test_get_common_header(self) -> None:
        """Common header should contain audit tag."""
        gen = OwnerSummaryGenerator()
        header = gen.get_common_header("Test", "T-001", uuid.uuid4(), 1)
        assert "audit_tag" in header
        assert "SCAFFOLD-RUN" in header["audit_tag"]
        assert "generated_at" in header
