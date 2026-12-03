"""Milestone A generator readback tests: verify C3, C4, and REBAR-SCHEDULE consume Civil V2 directly."""

from __future__ import annotations

import io
import json
import uuid
from pathlib import Path
from typing import Any

import openpyxl
import pypdf
import pytest

from app.services.architecture_snapshot import load_architecture_geometry_snapshot
from app.services.calculators.civil_v2 import run_civil_v2_pipeline
from app.services.calculators.civil_v2.profile_v2 import CIVIL_METHOD_VERSION_V2
from app.services.generators.base import GeneratorInput
from app.services.generators.foundation_plan_generator import FoundationPlanGenerator
from app.services.generators.load_combination_generator import LoadCombinationGenerator
from app.services.generators.schedule_generator import ScheduleGenerator


def _make_v2_input() -> tuple[GeneratorInput, dict[str, Any]]:
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geom = _synthetic_two_storey_house()
    out = run_civil_v2_pipeline(
        spec={"civil": {"parking_slab_mode": "slab_on_ground", "soil_bearing_kpa": 80.0}},
        architecture_geometry=geom,
        water_tank_volume_l=1000.0,
        solar_panel_count=8,
        roof_wind_pressure_kn_m2=0.60,
    )
    civil_v2 = out["civil_v2"]
    gen_in = GeneratorInput(
        project_id=uuid.UUID(geom["project_id"]),
        project_name="East V2 Test House",
        project_code="EAST-V2",
        spec_id=uuid.UUID(geom["spec_id"]),
        spec_version=1,
        design_run_id=uuid.UUID(geom["design_run_id"]),
        spec_json={
            "architecture_geometry": out["updated_geometry"],
            "residential_roof_design_inputs": {
                "profile_id": "TH_ROOF_V2",
                "gravity_defaults_kn_m2": {"ordinary_roof_live": 0.50},
                "wind_reference": {"value_kn_m2": 0.60, "status": "PRELIMINARY"},
            },
        },
        rooms=[],
        calc_results={
            "civil": {
                "slab_dead_load_kn_m2": 3.60,
                "live_load_kn_m2": 2.00,
                "seismic_design": {"status": "NEEDS_SITE_DATA"},
                "footing": {"required_area_m2": 4.0, "soil_bearing_kpa": 80.0},
                "civil_v2": civil_v2,
            }
        },
        boq_items=[],
    )
    return gen_in, civil_v2


def _extract_pdf_text(content: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def test_versioned_civil_extension_keeps_the_legacy_geometry_reader_intact() -> None:
    fixture = Path(__file__).parents[2] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
    snapshot = json.loads(fixture.read_bytes())
    geometry = snapshot["architecture_geometry"]
    ids = {key: uuid.UUID(geometry[key]) for key in ("project_id", "spec_id", "design_run_id")}
    original = load_architecture_geometry_snapshot(snapshot, **ids)
    assert original is not None
    ancillary = geometry["ancillary_geometry"]
    extension: dict[str, list[Any]] = {
        key: [] for key in ("structural_grids_v2", "columns_v2", "beams_v2", "foundations_v2")
    }
    ancillary.update(extension)
    with pytest.raises(ValueError, match="Civil V2 ancillary collections"):
        load_architecture_geometry_snapshot(snapshot, **ids)
    snapshot["civil_method_version"] = CIVIL_METHOD_VERSION_V2
    restored = load_architecture_geometry_snapshot(snapshot, **ids)
    assert restored == original
    del ancillary["foundations_v2"]
    with pytest.raises(ValueError, match="Civil V2 ancillary collections"):
        load_architecture_geometry_snapshot(snapshot, **ids)


@pytest.mark.asyncio
async def test_c3_c4_and_rebar_schedule_read_civil_v2_without_hardcoded_contradictions() -> None:
    gen_in, civil_v2 = _make_v2_input()

    # 1. C3 PDF: Thai Reg. 2566 1.4D + 1.7L & NEEDS SITE DATA (NOT hardcoded 0.60 kN/m² seismic!)
    c3_res = await LoadCombinationGenerator().generate(gen_in)
    c3_text = _extract_pdf_text(c3_res.content)
    assert "1.4D + 1.7L" in c3_text
    assert "0.9D + 1.6W(uplift)" in c3_text
    assert "NEEDS SITE DATA" in c3_text
    assert c3_res.metadata["seismic_status"] == "NEEDS_SITE_DATA"

    # 2. C4 PDF: Displays Civil V2 grouped footings & 80 kPa basis (NOT fake 120 kPa Stiff Clay!)
    c4_res = await FoundationPlanGenerator().generate(gen_in)
    c4_text = _extract_pdf_text(c4_res.content)
    assert "Civil V2" in c4_text
    assert "80 kPa" in c4_text
    assert "120 kPa" not in c4_text
    assert "F1" in c4_text
    assert c4_res.metadata["footing_count"] == len(civil_v2["foundations"])
    schedule_text = c4_text.split("Civil V2 Foundation Schedule", 1)[1]
    for footing in civil_v2["foundations"]:
        assert footing["footing_code"] in schedule_text.split()

    # 3. REBAR-SCHEDULE.xlsx: Reads canonical V2 rebar rows (NOT hardcoded RB9 1.20m!)
    rebar_res = await ScheduleGenerator(schedule_type="REBAR-SCHEDULE").generate(gen_in)
    wb = openpyxl.load_workbook(io.BytesIO(rebar_res.content), data_only=True)
    ws = wb.active
    assert ws is not None
    elements = [str(ws.cell(r, 2).value or "") for r in range(1, ws.max_row + 1)]
    assert any("F1 Footing Bottom X" in el for el in elements)
    assert any("Column Main" in el for el in elements)
    assert any("Beam Main" in el for el in elements)
    assert not any("F1 Footing Main (RB9)" in el for el in elements)
    expected_row_count = len(civil_v2["rebar_takeoff"]["rebar_rows"])
    data_rows = [r for r in range(1, ws.max_row + 1) if isinstance(ws.cell(r, 1).value, int)]
    assert len(data_rows) == expected_row_count
