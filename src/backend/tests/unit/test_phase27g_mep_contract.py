"""Phase 27G source-preservation and MEP completeness contracts."""

from __future__ import annotations

import io
import json
import uuid
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Literal
from unittest.mock import AsyncMock, MagicMock

import pytest
import pypdf
import openpyxl

from scratch.post_test_oracles import (
    _extract_fixture_names,
    _extract_fixture_schedule_rows,
    _load_schedule_snapshot,
    _service_is_three_phase,
    _sld_service_inventory_errors,
    run_load_schedule_oracle,
    run_pipe_render_oracle,
    run_sld_render_oracle,
)
from app.services.calculators.orchestrator import _calc_sanitary, calculate_house
from app.services.calculators.wire_sizer import select_wire_size_for_voltage_drop
from app.services.exports import (
    _export_content_integrity_error,
    _load_child_geometry_rows,
    _load_geometry_rows,
    _map_dxf_composition,
    _phase27_quality_metadata,
)
from app.services.generators.base import GeneratorInput
from app.services.generators.autolisp_generator import AutoLISPGenerator
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.sanitary_route_model import (
    SanitaryRouteModelError,
    build_sanitary_route_model,
)
from app.services.generators.electrical_models import ElectricalModelError, build_electrical_models
from app.services.generators.pump_calculation_model import (
    build_pump_calculation_model,
)
from app.services.generators.sld_generator import SLDGenerator
from app.services.house_source_ledger import (
    build_house_manifest,
    build_house_source_ledger,
)
from app.services.mep_design_basis import (
    DEFAULT_AMPACITY_DERATING_BASIS,
    DEFAULT_AMPACITY_DERATING_FACTOR,
    build_mep_design_basis,
    sanitary_slope_for_diameter,
)
from app.services.mep_geometry_enrichment import enrich_mep_calculations_with_geometry
from app.services.mep_materializer import _lineage, _room_payload
from app.services.runtime_spec import compile_runtime_house_spec


def _leaf(value: object, source: str = "user") -> dict[str, object]:
    return {"value": value, "source": source, "confidence": 1.0}


def _room(
    name: str, room_type: str, floor: int, width: float, length: float
) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"{floor}-{name}",
        room_code=None,
        name=name,
        name_th=None,
        room_type=room_type,
        area_sqm=width * length,
        width_m=width,
        length_m=length,
        floor=SimpleNamespace(floor_number=floor),
    )


def test_runtime_spec_preserves_mep_design_basis_and_room_lineage() -> None:
    spec = SimpleNamespace(
        spec_json={
            "program": {
                "floor_count": _leaf(2),
                "bedroom_count": _leaf(3),
                "bathroom_count": _leaf(2),
                "occupants": _leaf(4),
                "has_solar": _leaf(True),
                "has_ev": _leaf(False),
            },
            "site": {"car_count": _leaf(1)},
            "electrical": {
                "supply": {"voltage": _leaf(230), "phases": _leaf(1)},
                "load_calc": {"power_factor": _leaf(0.9)},
            },
            "sanitary": {
                "drainage": {"pipe_size_soil": _leaf(100), "slope_min": _leaf("1:50")},
                "storage": {"tank_capacity_default": _leaf(1000)},
            },
        }
    )
    rooms = [
        _room("Bath 1", "bathroom", 1, 2.5, 3.0),
        _room("Kitchen", "kitchen", 1, 3.0, 4.0),
    ]

    runtime = compile_runtime_house_spec(spec, rooms)
    payload = runtime.to_calculator_payload()

    assert payload["electrical"]["supply"]["voltage"] == 230
    assert payload["electrical"]["supply"]["phases"] == 1
    assert payload["sanitary"]["drainage"]["pipe_size_soil"] == 100
    assert payload["rooms"][0]["id"] == "1-Bath 1"
    assert payload["rooms"][0]["floor_number"] == 1


@pytest.mark.parametrize("elevations", [[], [0., -.25, -1.], [0., None, -1.]])
def test_dxf_composition_uses_materialized_sanitary_route_points_and_lineage(elevations: list[float | None]) -> None:
    """The canonical CAD route must come from the persisted route-model edge."""
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    segment_id = uuid.uuid4()
    rooms = [
        {
            "id": room_id,
            "name": "Bathroom",
            "type": "bathroom",
            "floor_id": floor_id,
            "floor_number": 1,
            "width_m": 2.5,
            "length_m": 3.0,
            "source_spec_id": spec_id,
            "floor_source_spec_id": spec_id,
        }
    ]
    segment = SimpleNamespace(
        id=segment_id,
        floor_id=floor_id,
        segment_type="drain",
        diameter_mm=50.0,
        slope_percent=2.0,
        source_status="derived_preliminary",
        properties={
            "segment_id": "DRAIN-01",
            "label": "Lavatory DN50 1:50 -> stack",
            "fixture_id": "FX-BATH-LAV-01",
            "floor_number": 1,
            "points": [
                {"x_m": 0.5, "y_m": 0.5},
                {"x_m": 1.5, "y_m": 0.5},
                {"x_m": 1.5, "y_m": 2.5},
            ],
            "lineage": {"source_model_hash": "sanitary-route-sha256"},
        },
    )
    design_run = SimpleNamespace(
        id=design_run_id,
        project_id=project_id,
        spec_id=spec_id,
        input_snapshot={"profile": "canonical"},
    )

    if elevations:
        for point, z in zip(segment.properties["points"], elevations, strict=True):
            point["z_m"] = z
    composition = _map_dxf_composition(
        design_run,
        SimpleNamespace(id=project_id),
        rooms,
        {"plumbing_segments": [segment]},
    )

    assert len(composition.routes) == 1
    route = composition.routes[0]
    assert route.route_id == segment_id
    assert route.source_route_id == "DRAIN-01"
    assert route.route_type == "drain"
    assert route.diameter_mm == 50.0
    assert route.slope_percent == 2.0
    assert route.fixture_id == "FX-BATH-LAV-01"
    assert route.source_status == "derived_preliminary"
    assert route.source_ref["source_model_hash"] == "sanitary-route-sha256"
    assert [point.get("z_mm") for point in route.vertices] == [
        z*1000 if z is not None else None for z in (elevations or [None, None, None])
    ]
    assert [(point["x_mm"], point["y_mm"]) for point in route.vertices] == [
        (500.0, 500.0),
        (1500.0, 500.0),
        (1500.0, 2500.0),
    ]


def test_house_ledger_merges_explicit_routes_with_unlinked_semantic_segments() -> None:
    """A partial route table must not hide valid unlinked model segments."""
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    explicit_route_id = uuid.uuid4()
    linked_segment_id = uuid.uuid4()
    unlinked_segment_id = uuid.uuid4()
    explicit_route = SimpleNamespace(
        id=explicit_route_id,
        plumbing_segment_id=linked_segment_id,
        route_type="drain",
        room_id="bath-1",
        floor_id="floor-1",
        start_x_m=0.5,
        start_y_m=0.5,
        start_z_m=0.0,
        end_x_m=2.0,
        end_y_m=0.5,
        end_z_m=0.0,
        diameter_mm=50.0,
        material="uPVC",
        slope_percent=2.0,
        status="derived_preliminary",
        source="derived_preliminary",
        properties={
            "segment_id": "DRAIN-EXPLICIT",
            "fixture_id": "FX-LAV-01",
            "lineage": {"source_model_hash": "explicit-model-sha256"},
        },
    )
    linked_segment = SimpleNamespace(
        id=linked_segment_id,
        segment_type="drain",
        room_id="bath-1",
        floor_id="floor-1",
        diameter_mm=50.0,
        pipe_material="uPVC",
        slope_percent=2.0,
        source_status="derived_preliminary",
        flow_basis={},
        properties={
            "segment_id": "DRAIN-LINKED",
            "points": [{"x_m": 0.5, "y_m": 0.5}, {"x_m": 2.0, "y_m": 0.5}],
        },
    )
    unlinked_segment = SimpleNamespace(
        id=unlinked_segment_id,
        segment_type="vent",
        room_id="bath-1",
        floor_id="floor-1",
        diameter_mm=50.0,
        pipe_material="uPVC",
        slope_percent=None,
        source_status="derived_preliminary",
        flow_basis={"direction": "to roof"},
        properties={
            "segment_id": "VENT-UNLINKED",
            "fixture_id": "FX-LAV-01",
            "points": [{"x_m": 2.0, "y_m": 0.5}, {"x_m": 2.0, "y_m": 3.0}],
            "lineage": {"source_model_hash": "unlinked-model-sha256"},
        },
    )

    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="Partial persisted route house",
        project_code="P27G-MERGE",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=[
            {
                "id": "bath-1",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.5,
                "length": 3.0,
            }
        ],
        calc_results={"electrical": {}, "sanitary": {}},
        boq_items=[],
        spec_json={"floors": 1},
        geom_data={
            "pipe_routes": [explicit_route],
            "plumbing_segments": [linked_segment, unlinked_segment],
        },
    )

    routes = ledger["sanitary"]["pipe_routes"]
    assert {route["route_id"] for route in routes} == {
        str(explicit_route_id),
        "VENT-UNLINKED",
    }
    by_id = {route["route_id"]: route for route in routes}
    assert (
        by_id[str(explicit_route_id)]["source_ref"]["source_model_hash"]
        == "explicit-model-sha256"
    )
    assert (
        by_id["VENT-UNLINKED"]["source_ref"]["source_model_hash"]
        == "unlinked-model-sha256"
    )


@pytest.mark.asyncio
async def test_calculator_materializes_complete_residential_mep_inventory() -> None:
    spec = {
        "floors": 2,
        "occupants": 4,
        "has_ev": False,
        "has_solar": False,
        "rooms": [
            {
                "id": "living-1",
                "name": "Living",
                "type": "living_room",
                "floor_number": 1,
                "width": 5.0,
                "length": 6.0,
            },
            {
                "id": "bed-1",
                "name": "Bedroom 1",
                "type": "bedroom",
                "floor_number": 2,
                "width": 4.0,
                "length": 4.0,
            },
            {
                "id": "bath-1",
                "name": "Bathroom 1",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.5,
                "length": 3.0,
            },
            {
                "id": "kitchen-1",
                "name": "Kitchen",
                "type": "kitchen",
                "floor_number": 1,
                "width": 3.0,
                "length": 4.0,
            },
        ],
        "electrical": {
            "supply": {"voltage": 230, "phases": 1},
            "outlets": {
                "per_living_room": 6,
                "per_bedroom": 4,
                "per_bathroom": 1,
                "per_kitchen": 8,
            },
            "lighting": {"lights_per_room_per_sqm": 0.15, "lumens_per_watt_led": 100},
            "load_calc": {
                "power_factor": 0.9,
                "demand_factor_general": 0.8,
                "demand_factor_lighting": 1.0,
            },
            "hot_water": {"heater_power_kw": 3.5},
        },
        "sanitary": {
            "drainage": {
                "pipe_size_waste": 50,
                "pipe_size_vent": 50,
                "pipe_size_soil": 100,
                "slope_min": "1:50",
            },
            "water_supply": {"pipe_size_branch": 20},
        },
    }

    result = await calculate_house(spec)
    electrical = result.electrical
    sanitary = result.sanitary

    assert len(electrical["circuits"]) >= 5
    assert len({row["circuit_id"] for row in electrical["circuits"]}) == len(
        electrical["circuits"]
    )
    assert {"lighting", "receptacle", "water_heater", "pump"}.issubset(
        {row["type"] for row in electrical["circuits"]}
    )
    assert electrical["total_connected_va"] == pytest.approx(
        sum(row["connected_load_va"] for row in electrical["circuits"])
    )
    assert electrical["total_demand_va"] <= electrical["total_connected_va"]
    assert electrical["total_demand_w"] <= electrical["total_connected_w"]
    assert electrical["total_demand_w"] == pytest.approx(
        sum(row["demand_power_w"] for row in electrical["circuits"])
    )
    assert all(
        row["source_status"]
        in {"calculated", "profile_default", "derived_preliminary", "needs_data"}
        for row in electrical["circuits"]
    )
    assert electrical["installation_derating_status"] == "PASS"
    assert electrical["engineer_review_required"] is True
    assert all(row["wire_ampacity_status"] == "PASS" for row in electrical["circuits"])
    assert all(
        row["ampacity_derating_factor"] == DEFAULT_AMPACITY_DERATING_FACTOR
        and row["ampacity_derating_source_status"] == "profile_default"
        and row["ampacity_derating_basis"] == DEFAULT_AMPACITY_DERATING_BASIS
        for row in electrical["circuits"]
    )
    assert all(
        row["voltage_drop_status"] == "NEEDS_DATA" for row in electrical["circuits"]
    )
    placeable_circuits = [
        row
        for row in electrical["circuits"]
        if row["type"] in {"lighting", "receptacle"}
    ]
    assert all(
        row["quantity"] == sum(row["device_counts_by_room"].values())
        and set(row["room_ids"]) == set(row["device_counts_by_room"])
        for row in placeable_circuits
    )
    lighting_by_room: dict[str, int] = {}
    for circuit in placeable_circuits:
        if circuit["type"] == "lighting":
            for room_id, count in circuit["device_counts_by_room"].items():
                lighting_by_room[room_id] = lighting_by_room.get(room_id, 0) + count
    # The approved bedroom/bathroom lock overrides area density, not other rooms.
    assert lighting_by_room == {
        "living-1": 5,
        "bed-1": 1,
        "bath-1": 1,
        "kitchen-1": 2,
    }
    assert sum(lighting_by_room.values()) == 9
    assert (
        sum(
            row["quantity"] for row in placeable_circuits if row["type"] == "receptacle"
        )
        == 19
    )
    ac_circuits = [
        row for row in electrical["circuits"] if row["type"] == "air_conditioner"
    ]
    assert ac_circuits
    assert all(row["room_ids"] and row["floor_number"] >= 1 for row in ac_circuits)

    assert sanitary["fixture_count"] == len(sanitary["fixtures"])
    assert sanitary["fixture_count"] == 5
    assert {"water_closet", "lavatory", "shower", "floor_drain", "kitchen_sink"} == {
        row["fixture_type"] for row in sanitary["fixtures"]
    }
    assert all(row["dfu"] >= 0 and row["wsfu"] >= 0 for row in sanitary["fixtures"])
    assert all(
        row["dfu"] > 0 and row["wsfu"] > 0
        for row in sanitary["fixtures"]
        if row["fixture_type"] != "floor_drain"
    )


@pytest.mark.asyncio
async def test_calculator_does_not_invent_lighting_area_for_dimensionless_rooms() -> (
    None
):
    """A room type may drive profile outlets, but lighting needs measured area."""
    result = await calculate_house(
        {
            "floors": 1,
            "rooms": [
                {
                    "id": "living-without-geometry",
                    "name": "Living",
                    "type": "living_room",
                    "floor_number": 1,
                }
            ],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "outlets": {"per_living_room": 4},
                "lighting": {"lights_per_room_per_sqm": 0.15},
            },
        }
    )

    circuits = result.electrical["circuits"]
    assert not [row for row in circuits if row["type"] == "lighting"]
    receptacles = [row for row in circuits if row["type"] == "receptacle"]
    assert len(receptacles) == 1
    assert receptacles[0]["source_status"] == "profile_default"
    assert receptacles[0]["source_ref"]["source_field"] == "rooms[*].type"


@pytest.mark.asyncio
async def test_three_phase_calculation_balances_single_phase_branches() -> None:
    spec = {
        "floors": 3,
        "occupants": 6,
        "has_ev": True,
        "ev": {"charger_power_kw": 7.0},
        "rooms": [
            {
                "id": f"room-{index}",
                "name": f"Room {index}",
                "type": "bedroom",
                "floor_number": (index % 3) + 1,
                "width": 4.0,
                "length": 4.0,
            }
            for index in range(1, 7)
        ],
        "electrical": {
            "supply": {"voltage": 230, "line_voltage": 400, "phases": 3},
            "outlets": {"per_bedroom": 4},
            "load_calc": {
                "power_factor": 0.9,
                "demand_factor_general": 0.8,
                "demand_factor_lighting": 1.0,
            },
        },
    }

    result = await calculate_house(spec)
    electrical = result.electrical

    assert electrical["phase_count"] == 3
    assert set(electrical["phase_totals_va"]) == {"A", "B", "C"}
    assert any(row["type"] == "ev_charger" for row in electrical["circuits"])
    assert electrical["phase_imbalance_pct"] <= 15.0


@pytest.mark.asyncio
async def test_three_phase_calculation_preserves_explicit_branch_phases() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "line_voltage": 400, "phases": 3},
                "loads": [
                    {
                        "circuit_id": "C-A",
                        "name": "Phase A",
                        "power_w": 920,
                        "phase": "A",
                    },
                    {
                        "circuit_id": "C-B",
                        "name": "Phase B",
                        "power_w": 690,
                        "phase": "L2",
                    },
                    {
                        "circuit_id": "C-C",
                        "name": "Phase C",
                        "power_w": 460,
                        "phase": "C",
                    },
                ],
            },
        }
    )

    phases = {
        row["circuit_id"]: row["phase"]
        for row in result.electrical["circuits"]
        if row["circuit_id"] in {"C-A", "C-B", "C-C"}
    }
    assert phases == {"C-A": "A", "C-B": "B", "C-C": "C"}


@pytest.mark.asyncio
async def test_a_small_meter_is_kept_only_below_the_utility_load() -> None:
    # 27 A stays on 15(45). 39 A fits its printed 45 A but not the 30 A and 36 A that the utilities allow.
    for amps, rating in ((27.0, "15(45)A"), (39.0, "30(100)A")):
        result = await calculate_house({
            "floors": 1, "occupants": 2, "rooms": [],
            "electrical": {"supply": {"voltage": 230, "phases": 1}, "loads": [
                {"circuit_id": f"C-{index:02d}", "name": f"Branch {index}", "power_w": amps * 230 / 6, "power_factor": 1.0,
                 "demand_factor": 1.0, "ampacity_derating_factor": 1.0} for index in range(1, 7)]},
        })
        electrical = result.electrical
        assert electrical["main_current_a"] == pytest.approx(amps, abs=0.01)
        assert electrical["meter"]["rating"] == rating
        assert electrical["meter"]["sizing_current_a"] <= 45.0


@pytest.mark.asyncio
@pytest.mark.parametrize(("demand_w", "expected_rating"), [(19004.5, "30(100)A"), (27600.0, "Utility review")])
async def test_single_phase_meter_tracks_demand_without_overrating(
    demand_w: float, expected_rating: str
) -> None:
    result = await calculate_house({
        "floors": 1,
        "occupants": 2,
        "rooms": [],
        "electrical": {
            "supply": {"voltage": 230, "phases": 1},
            "loads": [
                {
                    "circuit_id": f"C-{index:02d}",
                    "name": f"Single-phase branch {index}",
                    "power_w": demand_w / 6,
                    "power_factor": 1.0,
                    "demand_factor": 1.0,
                    "ampacity_derating_factor": 1.0,
                }
                for index in range(1, 7)
            ],
        },
    })
    assert result.discipline_results["electrical"] == "ok", result.errors
    electrical = result.electrical
    assert electrical["main_current_a"] == pytest.approx(demand_w / 230, abs=0.01)
    assert electrical["meter"]["rating"] == expected_rating
    assert electrical["meter"]["sizing_current_a"] >= electrical["main_current_a"]
    assert any("Confirm utility service and metering" in warning for warning in electrical["warnings"]) == (
        expected_rating == "Utility review"
    )
    if expected_rating == "Utility review":
        assert electrical["engineer_review_required"]


@pytest.mark.asyncio
async def test_unbalanced_three_phase_main_current_uses_max_demand_phase() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "line_voltage": 400, "phases": 3},
                "loads": [
                    {
                        "circuit_id": "C-A",
                        "name": "Large phase A load",
                        "power_w": 6900,
                        "power_factor": 1.0,
                        "demand_factor": 1.0,
                        "phase": "A",
                        "ampacity_derating_factor": 1.0,
                    },
                    {
                        "circuit_id": "C-B",
                        "name": "Phase B load",
                        "power_w": 2300,
                        "power_factor": 1.0,
                        "demand_factor": 1.0,
                        "phase": "B",
                        "ampacity_derating_factor": 1.0,
                    },
                    {
                        "circuit_id": "C-C",
                        "name": "Phase C load",
                        "power_w": 2300,
                        "power_factor": 1.0,
                        "demand_factor": 1.0,
                        "phase": "C",
                        "ampacity_derating_factor": 1.0,
                    },
                ],
            },
        }
    )

    electrical = result.electrical
    assert electrical["phase_demand_totals_va"] == {
        "A": 6900.0,
        "B": 2300.0,
        "C": 2300.0,
    }
    assert electrical["phase_demand_currents_a"] == {
        "A": 30.0,
        "B": 10.0,
        "C": 10.0,
    }
    assert electrical["main_current_a"] == 30.0
    assert electrical["main_current_basis"] == "max_phase_demand_va_over_voltage_ln"

    generator_input = _generator_input(
        rooms=[],
        electrical=electrical,
        sanitary=result.sanitary,
    )
    load_schedule = await ScheduleGenerator("LOAD-SCHEDULE").generate(generator_input)
    sld = await SLDGenerator().generate(generator_input)
    for generated in (load_schedule, sld):
        assert generated.metadata["phase_demand_totals_va"] == {
            "A": 6900.0,
            "B": 2300.0,
            "C": 2300.0,
        }
        assert generated.metadata["phase_demand_currents_a"] == {
            "A": 30.0,
            "B": 10.0,
            "C": 10.0,
        }
        assert generated.metadata["main_current_a"] == 30.0
        assert (
            generated.metadata["main_current_basis"]
            == "max_phase_demand_va_over_voltage_ln"
        )

    workbook = openpyxl.load_workbook(
        io.BytesIO(load_schedule.content),
        data_only=False,
    )
    metadata_rows = {
        str(row[0].value): row[1].value
        for row in workbook["metadata"].iter_rows(min_col=1, max_col=2)
        if row[0].value
    }
    assert metadata_rows["main_current_basis"] == (
        "max_phase_demand_va_over_voltage_ln"
    )
    assert metadata_rows["main_current_a"] == 30.0


@pytest.mark.asyncio
async def test_pump_power_uses_unrounded_wsfu_flow_basis() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": [
                {
                    "id": "bath-1",
                    "name": "Bathroom",
                    "type": "bathroom",
                    "floor_number": 1,
                    "width": 2.5,
                    "length": 3.0,
                }
            ],
            "sanitary": {
                "storage": {
                    "pump_head_m": 20.0,
                    "pump_efficiency": 0.70,
                }
            },
        }
    )

    sanitary = result.sanitary
    exact_flow_lpm = sanitary["wsfu"]["calculation_peak_flow_lpm"]
    expected_power_w = (
        1000.0
        * 9.81
        * (exact_flow_lpm / 60_000.0)
        * sanitary["pump_basis"]["head_m"]
        / sanitary["pump_basis"]["efficiency"]
    )

    assert sanitary["pump_basis"]["calculation_peak_flow_lpm"] == pytest.approx(
        exact_flow_lpm
    )
    assert sanitary["pump_basis"]["flow_m3_s"] == pytest.approx(
        exact_flow_lpm / 60_000.0
    )
    assert sanitary["pump_power_w"] == pytest.approx(round(expected_power_w, 1))
    assert (
        sanitary["pump_basis"]["hydraulic_power_formula"]
        == "P_W=rho_kg_m3*g_m_s2*Q_m3_s*H_m/eta"
    )


@pytest.mark.asyncio
async def test_pump_calc_keeps_calculated_fixture_units_when_ledger_has_placement_only() -> (
    None
):
    """Canvas/DXF positions cannot override the calculator's WSFU/DFU rows."""
    rooms = [
        {
            "id": "bath-1",
            "name": "Bathroom",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        }
    ]
    calculated = await calculate_house({"floors": 1, "occupants": 2, "rooms": rooms})
    generator_input = _generator_input(
        rooms=rooms,
        electrical=calculated.electrical,
        sanitary=calculated.sanitary,
    )
    calculated_fixture = calculated.sanitary["fixtures"][0]
    generator_input.house_ledger["sanitary"] = {
        "fixtures": [
            {
                "fixture_id": calculated_fixture["fixture_id"],
                "fixture_type": calculated_fixture["fixture_type"],
                "room_id": calculated_fixture["room_id"],
                "x_m": 1.2,
                "y_m": 0.8,
                "source_status": "derived_preliminary",
            }
        ],
    }

    model = build_pump_calculation_model(generator_input)

    assert model.fixture_count == calculated.sanitary["fixture_count"]
    assert model.total_wsfu == pytest.approx(calculated.sanitary["wsfu"]["total_wsfu"])
    assert model.total_dfu == pytest.approx(calculated.sanitary["dfu_total"])


@pytest.mark.asyncio
async def test_mep_defaults_come_from_frozen_standard_profile_rules() -> None:
    """A run profile must drive fallback engineering values instead of renderer constants."""
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": [
                {
                    "id": "bed-1",
                    "name": "Bedroom",
                    "type": "bedroom",
                    "floor_number": 1,
                    "width": 4.0,
                    "length": 4.0,
                },
                {
                    "id": "bath-1",
                    "name": "Bathroom",
                    "type": "bathroom",
                    "floor_number": 1,
                    "width": 2.0,
                    "length": 3.0,
                },
            ],
            "standard_profile": {
                "id": "profile-test",
                "version": "test-v1",
                "rules": {
                    "electrical": {
                        "voltage_ln": 240,
                        "voltage_ll": 415,
                        "default_phase_count": 1,
                        "power_factor": 0.9,
                        "outlet_unit_load_va": 250,
                        "lights_per_sqm": 0.2,
                        "watt_per_point": 15,
                        "demand_factor_general": 0.75,
                        "demand_factor_lighting": 0.95,
                        "heater_power_kw": 4.5,
                        "ampacity_derating_factor": 0.7,
                        "ampacity_derating_basis": "verified grouped branch conduit",
                    },
                    "sanitary": {
                        "demand_per_person_l_day": 175,
                        "waste_diameter_mm": 65,
                        "vent_diameter_mm": 40,
                        "soil_diameter_mm": 110,
                        "supply_diameter_mm": 25,
                        "minimum_slope": "1:60",
                        "slope_by_diameter_mm": {
                            "65": "1:65",
                            "110": "1:110",
                        },
                    },
                },
            },
            "sanitary": {
                "drainage": {
                    "slope_min": "1:5",
                    "slope_by_diameter_mm": {"65": "1:5", "110": "1:5"},
                },
            },
        }
    )

    assert result.electrical["voltage_ln"] == 240
    heater = next(
        row for row in result.electrical["circuits"] if row["type"] == "water_heater"
    )
    assert heater["power_w"] == 4500
    assert heater["ampacity_derating_factor"] == 0.7
    assert heater["ampacity_derating_source_status"] == "profile_default"
    assert heater["ampacity_derating_basis"] == "verified grouped branch conduit"
    assert heater["effective_ampacity_a"] == pytest.approx(heater["ampacity_a"] * 0.7)
    assert result.electrical["installation_derating_status"] == "PASS"
    receptacle = next(
        row for row in result.electrical["circuits"] if row["type"] == "receptacle"
    )
    assert receptacle["connected_load_va"] % 250 == 0
    assert receptacle["wire_mm2"] >= 2.5
    assert receptacle["minimum_wire_size_mm2"] == 2.5
    assert receptacle["source_ref"]["minimum_wire_profile"] == (
        "minimum_branch_wire_mm2_by_load_type"
    )
    assert result.sanitary["daily_demand_l"] == 350
    constraints = result.sanitary["route_constraints"]
    assert constraints == {
        "soil_diameter_mm": 110,
        "waste_diameter_mm": 65,
        "vent_diameter_mm": 40,
        "supply_diameter_mm": 25,
        "riser_supply_diameter_mm": 25,
        "minimum_slope": "1:60",
        "main_supply_diameter_mm": None,
        "supply_input_roles": {
            "main": {"nominal_mm": None, "input_path": "sanitary.water_supply.pipe_size_main",
                     "representation": "missing", "source": "needs_data", "unit": "mm"},
            "branch": {"nominal_mm": 25, "input_path": "sanitary.water_supply.pipe_size_branch",
                       "representation": "frozen_profile", "source": "frozen_profile", "unit": "mm"},
            "riser": {"nominal_mm": 25, "input_path": "sanitary.water_supply.pipe_size_riser",
                      "representation": "frozen_profile", "source": "frozen_profile", "unit": "mm"},
        },
        "soil_slope_label": "1:110",
        "slope_by_diameter_mm": {
            "65": "1:65",
            "110": "1:110",
        },
        "drain_material": "PVC",
        "vent_material": "PVC",
        "supply_material": "PPR",
        "sewer_destination": "septic_tank_or_public",
        "cleanout_required": True,
        "source_status": "profile_default",
    }


@pytest.mark.asyncio
async def test_explicit_electrical_quantity_drives_connected_and_demand_totals() -> (
    None
):
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 0,
            "rooms": [
                {
                    "id": "living-1",
                    "name": "Living",
                    "type": "living_room",
                    "floor_number": 1,
                    "width": 4.0,
                    "length": 5.0,
                }
            ],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "circuit_id": "AC-GROUP-01",
                        "name": "Three identical AC units",
                        "type": "air_conditioner",
                        "power_w": 1200,
                        "power_factor": 0.8,
                        "quantity": 3,
                        "demand_factor": 0.75,
                        "ampacity_derating_factor": 1.0,
                        "route_length_m": 10,
                    }
                ],
            },
        }
    )

    ac_circuits = [
        row
        for row in result.electrical["circuits"]
        if row["type"] == "air_conditioner"
    ]
    assert len(ac_circuits) == 1
    circuit = ac_circuits[0]
    assert circuit["quantity"] == 3
    assert circuit["unit_power_w"] == 1200
    assert circuit["unit_connected_load_va"] == 1500
    assert circuit["power_w"] == 3600
    assert circuit["connected_load_va"] == 4500
    assert circuit["demand_load_va"] == 3375
    assert result.electrical["total_connected_w"] == pytest.approx(
        sum(row["power_w"] for row in result.electrical["circuits"])
    )
    assert result.electrical["total_connected_va"] == pytest.approx(
        sum(row["connected_load_va"] for row in result.electrical["circuits"])
    )
    assert result.electrical["total_demand_va"] == pytest.approx(
        sum(row["demand_load_va"] for row in result.electrical["circuits"])
    )
    assert {row["type"] for row in result.electrical["circuits"]} == {
        "air_conditioner",
        "lighting",
        "receptacle",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("conditioned", [False, True])
async def test_explicit_system_load_types_suppress_cross_discipline_duplicates(conditioned: bool) -> None:
    # The frozen HVAC policy derives AC for bedrooms only. Exercise the original
    # living-room case and an actual overlap with the derived inventory.
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 4,
            "has_ev": True,
            "rooms": [
                *([{"id": "bed-1", "name": "Bedroom", "type": "bedroom", "floor_number": 1,
                    "width": 3.0, "length": 4.0}] if conditioned else []),
                {
                    "id": "living-1",
                    "name": "Living",
                    "type": "living_room",
                    "floor_number": 1,
                    "width": 4.0,
                    "length": 5.0,
                },
                {
                    "id": "bath-1",
                    "name": "Bathroom",
                    "type": "bathroom",
                    "floor_number": 1,
                    "width": 2.0,
                    "length": 3.0,
                },
            ],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "circuit_id": "AC-01",
                        "name": "Owner AC",
                        "type": "air_conditioner",
                        "power_w": 1800,
                        "ampacity_derating_factor": 1.0,
                    },
                    {
                        "circuit_id": "PUMP-01",
                        "name": "Owner pump",
                        "type": "pump",
                        "power_w": 400,
                        "ampacity_derating_factor": 1.0,
                    },
                    {
                        "circuit_id": "EV-01",
                        "name": "Owner EV charger",
                        "type": "ev_charger",
                        "power_w": 7000,
                        "ampacity_derating_factor": 1.0,
                    },
                ],
            },
        }
    )

    types = [row["type"] for row in result.electrical["circuits"]]
    assert types.count("air_conditioner") == 1
    assert types.count("pump") == 1
    assert types.count("ev_charger") == 1
    assert [room["room_id"] for room in result.hvac["ac_rooms"]] == (["bed-1"] if conditioned else [])
    assert result.electrical["suppressed_derived_types"] == [
        *(["air_conditioner"] if conditioned else []),
        "ev_charger",
        "pump",
    ]
    assert (
        result.electrical["load_inventory_policy"]
        == "explicit_type_overrides_cross_discipline_derived"
    )


def test_sanitary_slope_resolver_uses_profile_thresholds_without_renderer_logic() -> (
    None
):
    rules = {
        "minimum_slope": "1:60",
        "slope_by_diameter_mm": {"50": "1:50", "75": "1:100"},
    }

    assert sanitary_slope_for_diameter(rules, 40) == "1:60"
    assert sanitary_slope_for_diameter(rules, 50) == "1:50"
    assert sanitary_slope_for_diameter(rules, 80) == "1:100"
    assert sanitary_slope_for_diameter(rules, 100) == "1:100"


def _generator_input(
    *,
    rooms: list[dict[str, object]],
    electrical: dict[str, object],
    sanitary: dict[str, object],
    solar: dict[str, object] | None = None,
    spec_json: dict[str, object] | None = None,
) -> GeneratorInput:
    calculated_sanitary = _calc_sanitary(
        {
            "floors": max(
                (int(room.get("floor_number", 1)) for room in rooms),
                default=1,
            ),
            "occupants": max(1, len(rooms) * 2),
            "rooms": rooms,
        }
    )
    resolved_sanitary = {**calculated_sanitary, **sanitary}
    calculated_constraints = calculated_sanitary.get("route_constraints", {})
    supplied_constraints = sanitary.get("route_constraints", {})
    resolved_sanitary["route_constraints"] = {
        **(calculated_constraints if isinstance(calculated_constraints, dict) else {}),
        **(supplied_constraints if isinstance(supplied_constraints, dict) else {}),
    }
    supplied_fixtures = sanitary.get("fixtures")
    calculated_fixtures = calculated_sanitary.get("fixtures", [])
    if isinstance(supplied_fixtures, list):
        authoritative_by_type = {
            str(row.get("fixture_type")): row
            for row in calculated_fixtures
            if isinstance(row, dict)
        }
        resolved_fixtures: list[dict[str, object]] = []
        room_by_id = {str(room.get("id")): room for room in rooms}
        for supplied in supplied_fixtures:
            if not isinstance(supplied, dict):
                continue
            fixture_type = str(
                supplied.get("fixture_type") or supplied.get("type") or ""
            )
            canonical_type = (
                "water_closet" if fixture_type in {"toilet", "wc"} else fixture_type
            )
            authoritative = authoritative_by_type.get(canonical_type, {})
            resolved = {**authoritative, **supplied}
            if "fixture_id" not in supplied and "id" not in supplied:
                resolved.pop("fixture_id", None)
            room = room_by_id.get(str(supplied.get("room_id") or ""), {})
            resolved.setdefault("floor_number", room.get("floor_number", 1))
            resolved_fixtures.append(resolved)
        resolved_sanitary["fixtures"] = resolved_fixtures
    return GeneratorInput(
        project_id=uuid.uuid4(),
        spec_id=uuid.uuid4(),
        project_name="Phase 27G contract house",
        project_code="P27G",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        rooms=rooms,
        calc_results={
            "electrical": electrical,
            "sanitary": resolved_sanitary,
            **({"solar": solar} if solar is not None else {}),
        },
        spec_json=spec_json or {},
        house_ledger={
            "architecture": {"rooms": rooms},
            "electrical": electrical,
            "sanitary": resolved_sanitary,
            **({"solar": solar} if solar is not None else {}),
        },
    )


def _bind_generated_export_metadata(
    *,
    generator_input: GeneratorInput,
    doc_code: str,
    export_id: uuid.UUID,
    file_format: str,
    content: bytes,
    generator_metadata: dict[str, object],
) -> dict[str, object]:
    """Apply the same lineage envelope used by ExportService in production."""
    quality = _phase27_quality_metadata(
        generator_input=generator_input,
        doc_code=doc_code,
        export_id=export_id,
        file_format=file_format,
        content=content,
        generator_metadata=generator_metadata,
    )
    return {
        "document_code": doc_code,
        **generator_metadata,
        **quality,
    }


@pytest.mark.asyncio
async def test_sanitary_route_model_changes_with_wet_room_inventory_and_is_connected() -> (
    None
):
    base_rooms: list[dict[str, object]] = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        },
        {
            "id": "kitchen-1",
            "name": "Kitchen",
            "type": "kitchen",
            "floor_number": 1,
            "width": 3.0,
            "length": 4.0,
        },
    ]
    two_bath_rooms = [
        *base_rooms,
        {
            "id": "bath-2",
            "name": "Bathroom 2",
            "type": "bathroom",
            "floor_number": 2,
            "width": 2.2,
            "length": 2.8,
        },
    ]

    first = await calculate_house({"floors": 1, "occupants": 2, "rooms": base_rooms})
    second = await calculate_house(
        {"floors": 2, "occupants": 4, "rooms": two_bath_rooms}
    )
    first_model = build_sanitary_route_model(
        _generator_input(
            rooms=base_rooms, electrical=first.electrical, sanitary=first.sanitary
        )
    )
    second_model = build_sanitary_route_model(
        _generator_input(
            rooms=two_bath_rooms, electrical=second.electrical, sanitary=second.sanitary
        )
    )

    assert len(first_model.fixtures) == 5
    assert len(second_model.fixtures) == 9
    assert len(second_model.segments) > len(first_model.segments)
    validation = second_model.to_payload()["validation"]
    assert validation["is_complete"] is True
    assert validation["errors"] == []
    assert all(
        start[0] == end[0] or start[1] == end[1]
        for segment in second_model.segments
        for start, end in zip(segment.points, segment.points[1:], strict=False)
    )

    bathroom = next(room for room in second_model.rooms if room.room_id == "bath-2")
    generator = PipeLayoutGenerator()
    detail = generator._room_view(second_model, bathroom.room_id)
    min_x, min_y, max_x, max_y = generator._model_bounds(detail)
    assert max_x - min_x <= bathroom.width_m + 2.7
    assert max_y - min_y <= bathroom.length_m + 2.7
    assert {segment.segment_id for segment in detail.segments}.issubset(
        {segment.segment_id for segment in second_model.segments}
    )

    partial_riser_sanitary = {
        **second.sanitary,
        "riser_zones": [
            {
                "zone_id": "STACK-EXPLICIT-F1",
                "zone_label": "Main Stack F1 verified",
                "discipline": "sanitary",
                "floor_number": 1,
                "x_m": 1.0,
                "y_m": 1.5,
                "source_ref": {"source_status": "engineer_verified"},
            }
        ],
    }
    partial_riser_model = build_sanitary_route_model(
        _generator_input(
            rooms=two_bath_rooms,
            electrical=second.electrical,
            sanitary=partial_riser_sanitary,
        )
    )
    stack_nodes = [
        node for node in partial_riser_model.nodes if node.node_type == "main_stack"
    ]
    assert {node.floor_number for node in stack_nodes} == {1, 2}
    assert (
        next(node for node in stack_nodes if node.floor_number == 1).node_id
        == "STACK-EXPLICIT-F1"
    )
    assert (
        next(node for node in stack_nodes if node.floor_number == 2).source_status
        == "derived_preliminary"
    )
    assert partial_riser_model.to_payload()["validation"]["is_complete"] is True


def test_sanitary_room_geometry_uses_boundaries_and_floor_local_fallback() -> None:
    """Brief geometry moves fixtures; fallback geometry never leaks across floors."""
    rooms = [
        _room("Bathroom One", "bathroom", 1, 2.0, 3.0),
        _room("Bathroom Two", "bathroom", 2, 2.0, 3.0),
    ]
    for room in rooms:
        room.floor_id = uuid.uuid5(uuid.NAMESPACE_URL, f"unit-boundary-floor/{room.floor.floor_number}")
    boundary_rows = [
        *[
            SimpleNamespace(room_id=rooms[0].id, x_m=x, y_m=y, status="preliminary")
            for x, y in ((10.0, 20.0), (12.0, 20.0), (12.0, 23.0), (10.0, 23.0))
        ],
        *[
            SimpleNamespace(room_id=rooms[1].id, x_m=x, y_m=y, status="preliminary")
            for x, y in ((1.0, 2.0), (3.0, 2.0), (3.0, 5.0), (1.0, 5.0))
        ],
    ]
    persisted_rooms = _room_payload(rooms, boundary_rows)
    assert [row["floor_id"] for row in persisted_rooms] == [str(room.floor_id) for room in rooms]
    assert (persisted_rooms[0]["x_m"], persisted_rooms[0]["y_m"]) == (10.0, 20.0)
    assert (persisted_rooms[1]["x_m"], persisted_rooms[1]["y_m"]) == (1.0, 2.0)
    assert all(
        room["source_ref"]["source_table"] == "bim.room_boundary_vertices"
        for room in persisted_rooms
    )

    model = build_sanitary_route_model(
        _generator_input(
            rooms=persisted_rooms,
            electrical={},
            sanitary={
                "fixtures": [
                    {
                        "fixture_id": "WC-F1",
                        "fixture_type": "toilet",
                        "room_id": rooms[0].id,
                    },
                    {
                        "fixture_id": "WC-F2",
                        "fixture_type": "toilet",
                        "room_id": rooms[1].id,
                    },
                ]
            },
        )
    )
    fixture_by_id = {fixture.fixture_id: fixture for fixture in model.fixtures}
    assert 10.0 <= fixture_by_id["WC-F1"].x_m <= 12.0
    assert 20.0 <= fixture_by_id["WC-F1"].y_m <= 23.0
    assert 1.0 <= fixture_by_id["WC-F2"].x_m <= 3.0
    assert 2.0 <= fixture_by_id["WC-F2"].y_m <= 5.0
    assert all(
        fixture.source_status == "derived_preliminary"
        for fixture in fixture_by_id.values()
    )
    assert all(
        fixture.source_ref["source_field"] == "fixture_layout_rule"
        for fixture in fixture_by_id.values()
    )

    fallback_model = build_sanitary_route_model(
        _generator_input(
            rooms=[
                {
                    "id": "bath-f1",
                    "name": "Bathroom F1",
                    "type": "bathroom",
                    "floor_number": 1,
                    "width": 2.0,
                    "length": 3.0,
                },
                {
                    "id": "bath-f2",
                    "name": "Bathroom F2",
                    "type": "bathroom",
                    "floor_number": 2,
                    "width": 2.0,
                    "length": 3.0,
                },
            ],
            electrical={},
            sanitary={
                "fixtures": [
                    {
                        "fixture_id": "WC-F1",
                        "fixture_type": "toilet",
                        "room_id": "bath-f1",
                    },
                    {
                        "fixture_id": "WC-F2",
                        "fixture_type": "toilet",
                        "room_id": "bath-f2",
                    },
                ]
            },
        )
    )
    fallback_fixtures = {
        fixture.fixture_id: fixture for fixture in fallback_model.fixtures
    }
    assert fallback_fixtures["WC-F1"].y_m == fallback_fixtures["WC-F2"].y_m
    assert all(
        room.source_status == "derived_preliminary" for room in fallback_model.rooms
    )
    assert all(
        fixture.source_status == "derived_preliminary"
        for fixture in fallback_model.fixtures
    )


@pytest.mark.asyncio
async def test_sanitary_route_model_moves_with_persisted_room_geometry() -> None:
    left_rooms: list[dict[str, object]] = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "x": 0.0,
            "y": 0.0,
            "width": 2.5,
            "length": 3.0,
        },
        {
            "id": "kitchen-1",
            "name": "Kitchen",
            "type": "kitchen",
            "floor_number": 1,
            "x": 2.7,
            "y": 0.0,
            "width": 3.0,
            "length": 4.0,
        },
    ]
    right_rooms = [{**room, "x": float(room["x"]) + 8.0} for room in left_rooms]
    calculated = await calculate_house(
        {"floors": 1, "occupants": 3, "rooms": left_rooms}
    )

    left_model = build_sanitary_route_model(
        _generator_input(
            rooms=left_rooms,
            electrical=calculated.electrical,
            sanitary=calculated.sanitary,
        )
    )
    right_model = build_sanitary_route_model(
        _generator_input(
            rooms=right_rooms,
            electrical=calculated.electrical,
            sanitary=calculated.sanitary,
        )
    )

    assert (
        left_model.to_payload()["model_hash"] != right_model.to_payload()["model_hash"]
    )
    left_fixture_x = {
        fixture.fixture_id: fixture.x_m for fixture in left_model.fixtures
    }
    right_fixture_x = {
        fixture.fixture_id: fixture.x_m for fixture in right_model.fixtures
    }
    assert right_fixture_x.keys() == left_fixture_x.keys()
    assert all(
        right_fixture_x[fixture_id] == pytest.approx(left_x + 8.0)
        for fixture_id, left_x in left_fixture_x.items()
    )
    assert right_model.to_payload()["validation"]["is_complete"] is True


@pytest.mark.asyncio
async def test_sanitary_route_round_trip_preserves_vertical_riser_semantics() -> None:
    """Persisted route metadata must survive DB-ledger-model reconstruction."""
    rooms: list[dict[str, object]] = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        },
        {
            "id": "bath-2",
            "name": "Bathroom 2",
            "type": "bathroom",
            "floor_number": 2,
            "width": 2.5,
            "length": 3.0,
        },
    ]
    calculated = await calculate_house({"floors": 2, "occupants": 4, "rooms": rooms})
    source_model = build_sanitary_route_model(
        _generator_input(
            rooms=rooms,
            electrical=calculated.electrical,
            sanitary=calculated.sanitary,
        )
    )
    fixture_room = {
        fixture.fixture_id: fixture.room_id for fixture in source_model.fixtures
    }
    plumbing_segments = [
        SimpleNamespace(
            id=uuid.uuid4(),
            segment_type=segment.system_class,
            room_id=fixture_room.get(segment.fixture_id or "", "bath-1"),
            floor_id=f"floor-{segment.floor_number or segment.start_floor_number or 1}",
            diameter_mm=segment.diameter_mm,
            pipe_material=segment.material,
            slope_percent=2.0 if segment.slope_label else None,
            source_status=segment.source_status,
            flow_basis={"direction": segment.direction_label},
            properties={
                "segment_id": segment.segment_id,
                "fixture_id": segment.fixture_id,
                "floor_number": segment.floor_number,
                "start_floor_number": segment.start_floor_number,
                "end_floor_number": segment.end_floor_number,
                "points": [
                    {"x_m": point[0], "y_m": point[1]} for point in segment.points
                ],
            },
        )
        for segment in source_model.segments
    ]
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    round_trip_ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="Sanitary round-trip house",
        project_code="P27G-ROUTE-RT",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results={
            "electrical": calculated.electrical,
            "sanitary": calculated.sanitary,
        },
        boq_items=[],
        spec_json={"floors": 2},
        geom_data={"plumbing_segments": plumbing_segments},
    )

    riser_payload = next(
        route
        for route in round_trip_ledger["sanitary"]["pipe_routes"]
        if route["route_id"] == "SOIL-RISER-F01-F02"
    )
    assert riser_payload["direction_label"] == "vertical riser"
    assert riser_payload["start_floor_number"] == 1
    assert riser_payload["end_floor_number"] == 2

    reconstructed = build_sanitary_route_model(
        GeneratorInput(
            project_id=project_id,
            project_name="Sanitary round-trip house",
            project_code="P27G-ROUTE-RT",
            design_run_id=design_run_id,
            spec_version=1,
            rooms=rooms,
            calc_results={
                "electrical": calculated.electrical,
                "sanitary": calculated.sanitary,
            },
            house_ledger=round_trip_ledger,
        )
    )
    validation = reconstructed.to_payload()["validation"]
    assert validation["is_complete"] is True, validation["errors"]
    assert "SOIL-RISER-F01-F02" not in validation["missing_slope_segment_ids"]
    reconstructed_ids = [segment.segment_id for segment in reconstructed.segments]
    assert len(reconstructed_ids) == len(set(reconstructed_ids))

    pipe_routes: list[SimpleNamespace] = []
    route_vertices: list[SimpleNamespace] = []
    for segment in source_model.segments:
        route_id = uuid.uuid4()
        pipe_routes.append(
            SimpleNamespace(
                id=route_id,
                route_type=segment.system_class,
                room_id=fixture_room.get(segment.fixture_id or "", "bath-1"),
                floor_id=f"floor-{segment.floor_number or segment.start_floor_number or 1}",
                start_x_m=segment.points[0][0],
                start_y_m=segment.points[0][1],
                start_z_m=0.0,
                end_x_m=segment.points[-1][0],
                end_y_m=segment.points[-1][1],
                end_z_m=0.0,
                diameter_mm=segment.diameter_mm,
                material=segment.material,
                slope_percent=2.0 if segment.slope_label else None,
                status=segment.source_status,
                source=segment.source_status,
                properties={
                    "segment_id": segment.segment_id,
                    "fixture_id": segment.fixture_id,
                    "direction": segment.direction_label,
                    "floor_number": segment.floor_number,
                    "start_floor_number": segment.start_floor_number,
                    "end_floor_number": segment.end_floor_number,
                },
            )
        )
        route_vertices.extend(
            SimpleNamespace(
                pipe_route_id=route_id,
                vertex_order=vertex_order,
                x_m=point[0],
                y_m=point[1],
                z_m=0.0,
                role="turn",
            )
            for vertex_order, point in enumerate(segment.points)
        )
    pipe_route_ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="Sanitary pipe-route round-trip house",
        project_code="P27G-PIPE-RT",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results={
            "electrical": calculated.electrical,
            "sanitary": calculated.sanitary,
        },
        boq_items=[],
        spec_json={"floors": 2},
        geom_data={
            "pipe_routes": pipe_routes,
            "route_vertices": route_vertices,
        },
    )
    pipe_riser_payload = next(
        route
        for route in pipe_route_ledger["sanitary"]["pipe_routes"]
        if route["properties"].get("segment_id") == "SOIL-RISER-F01-F02"
    )
    assert pipe_riser_payload["fixture_id"] == ""
    assert pipe_riser_payload["direction_label"] == "vertical riser"
    assert pipe_riser_payload["start_floor_number"] == 1
    assert pipe_riser_payload["end_floor_number"] == 2

    # Older ledger envelopes can expose the keys with null values while the
    # preserved DB properties still contain the cross-floor source semantics.
    pipe_riser_payload["start_floor_number"] = None
    pipe_riser_payload["end_floor_number"] = None
    reconstructed_pipe_routes = build_sanitary_route_model(
        GeneratorInput(
            project_id=project_id,
            project_name="Sanitary pipe-route round-trip house",
            project_code="P27G-PIPE-RT",
            design_run_id=design_run_id,
            spec_version=1,
            rooms=rooms,
            calc_results={
                "electrical": calculated.electrical,
                "sanitary": calculated.sanitary,
            },
            house_ledger=pipe_route_ledger,
        )
    )
    reconstructed_riser = next(
        segment
        for segment in reconstructed_pipe_routes.segments
        if segment.source_ref.get("source_id") == str(pipe_riser_payload["route_id"])
    )
    assert reconstructed_riser.start_floor_number == 1
    assert reconstructed_riser.end_floor_number == 2
    assert reconstructed_pipe_routes.to_payload()["validation"]["is_complete"] is True
    pipe_route_ids = [
        segment.segment_id for segment in reconstructed_pipe_routes.segments
    ]
    assert len(pipe_route_ids) == len(set(pipe_route_ids))


@pytest.mark.asyncio
async def test_sanitary_route_model_rejects_tagged_but_disconnected_actual_route() -> (
    None
):
    rooms: list[dict[str, object]] = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        }
    ]
    calculated = await calculate_house({"floors": 1, "occupants": 2, "rooms": rooms})
    sanitary = dict(calculated.sanitary)
    fixture = sanitary["fixtures"][0]
    drain_system = "soil" if int(fixture["drain_diameter_mm"]) >= 100 else "drain"
    sanitary["pipe_routes"] = [
        {
            "route_id": "DISCONNECTED-01",
            "fixture_id": fixture["fixture_id"],
            "route_type": drain_system,
            "diameter_mm": fixture["drain_diameter_mm"],
            "slope_percent": 2.0,
            "points": [(100.0, 100.0), (101.0, 100.0)],
            "source_ref": {
                "source_status": "engineer_verified",
                "source_table": "bim.pipe_routes",
                "source_id": "DISCONNECTED-01",
            },
        }
    ]

    with pytest.raises(
        SanitaryRouteModelError,
        match="disconnected from system terminal",
    ):
        build_sanitary_route_model(
            _generator_input(
                rooms=rooms,
                electrical=calculated.electrical,
                sanitary=sanitary,
            )
        )


@pytest.mark.asyncio
async def test_sanitary_route_model_requires_final_terminals_across_floors() -> None:
    rooms: list[dict[str, object]] = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        },
        {
            "id": "bath-2",
            "name": "Bathroom 2",
            "type": "bathroom",
            "floor_number": 2,
            "width": 2.5,
            "length": 3.0,
        },
    ]
    calculated = await calculate_house({"floors": 2, "occupants": 4, "rooms": rooms})
    model = build_sanitary_route_model(
        _generator_input(
            rooms=rooms,
            electrical=calculated.electrical,
            sanitary=calculated.sanitary,
        )
    )
    assert model.to_payload()["validation"]["is_complete"] is True

    break_cases = {
        "drain_to_sewer": "STACK-OUT-01",
        "vent_to_roof": "VENT-RISER-F01-F02",
        "supply_to_main": "SUPPLY-RISER-F01-F02",
    }
    for case_name, removed_segment_id in break_cases.items():
        broken = replace(
            model,
            segments=[
                segment
                for segment in model.segments
                if segment.segment_id != removed_segment_id
            ],
        )
        validation = broken.to_payload()["validation"]
        assert validation["is_complete"] is False, case_name
        assert validation["disconnected_fixture_systems"], case_name


@pytest.mark.asyncio
@pytest.mark.parametrize("metering_type", ["direct", "ct"])
async def test_sld_renders_every_calculated_branch_for_larger_house(
    metering_type: str,
) -> None:
    rooms: list[dict[str, object]] = [
        {
            "id": f"room-{index}",
            "name": f"Bedroom {index}",
            "type": "bedroom",
            "floor_number": 1 + index % 2,
            "width": 4.0,
            "length": 4.0,
        }
        for index in range(1, 8)
    ]
    rooms.extend(
        [
            {
                "id": "bath-1",
                "name": "Bathroom 1",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.5,
                "length": 3.0,
            },
            {
                "id": "bath-2",
                "name": "Bathroom 2",
                "type": "bathroom",
                "floor_number": 2,
                "width": 2.5,
                "length": 3.0,
            },
            {
                "id": "kitchen-1",
                "name": "Kitchen",
                "type": "kitchen",
                "floor_number": 1,
                "width": 3.0,
                "length": 4.0,
            },
        ]
    )
    house_spec = {
        "floors": 2,
        "occupants": 6,
        "rooms": rooms,
        "has_ev": True,
        "ev": {"charger_power_kw": 7.0, "daily_energy_kwh": 14.0},
        "solar_intent": "ready",
        "solar_system_type": "on_grid",
        "solar": {
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "panel_watt": 550.0,
            "roof_area_m2": 80.0,
        },
        "electrical": {
            "supply": {"voltage": 230, "line_voltage": 400, "phases": 3}
        },
    }
    calculated = await calculate_house(house_spec)
    service_values = {
        "metering_type": metering_type,
        "incoming_fuse_required": metering_type == "ct",
        "phase_indicator_required": metering_type == "ct",
        "main_breaker_type": "MCCB",
        "main_breaker_poles": 3,
    }
    calculated.electrical["service_equipment"] = {
        **service_values,
        "field_sources": {
            name: {"source_status": "explicit_design_input"}
            for name in service_values
        },
    }
    generator_input = _generator_input(
        rooms=rooms,
        electrical=calculated.electrical,
        sanitary=calculated.sanitary,
    )
    generated = await SLDGenerator().generate(
        replace(
            generator_input,
            calc_results=calculated.to_dict(),
            spec_json=house_spec,
            has_ev=True,
            has_solar=False,
        )
    )
    expected_ids = [row["circuit_id"] for row in calculated.electrical["circuits"]]

    assert len(expected_ids) > 12
    assert generated.metadata["branch_count"] == len(expected_ids)
    assert generated.metadata["circuit_ids"] == expected_ids
    assert generated.metadata["optional_equipment"] == [
        "PV-ready reserved tie-in (preliminary; not installed)",
        "EV charger dedicated circuit",
    ]
    assert {
        "utility_supply",
        "energy_meter",
        "main_breaker",
        "panel_bus",
        "branch_breaker",
        "load_terminal",
        "neutral_bus",
        "ground_bus",
        "earth",
        "future_connection",
    } <= set(generated.metadata["formal_device_types"])
    optional_types = {"fuse", "current_transformer", "phase_indicator"}
    assert optional_types & set(generated.metadata["formal_device_types"]) == (
        optional_types if metering_type == "ct" else set()
    )
    trace = generated.metadata["electrical_artifact_trace"]
    devices = generated.metadata["topology_devices"]
    assert not _sld_service_inventory_errors(trace, devices)
    for semantic_type in optional_types:
        if metering_type == "ct":
            mutated_devices = [
                device for device in devices if device["semantic_type"] != semantic_type
            ]
        else:
            mutated_devices = [*devices, {"semantic_type": semantic_type}]
        assert any(
            semantic_type in error
            for error in _sld_service_inventory_errors(trace, mutated_devices)
        ), semantic_type
    assert _sld_service_inventory_errors({}, devices)
    missing_provenance = deepcopy(trace)
    missing_provenance["service_equipment"]["metering_type"]["source_ref"] = {}
    assert _sld_service_inventory_errors(missing_provenance, devices)
    unknown_intent = deepcopy(trace)
    unknown_intent["service_equipment"]["incoming_fuse_required"]["value"] = None
    assert _sld_service_inventory_errors(unknown_intent, devices)
    oracle = run_sld_render_oracle(
        sld_body=generated.content,
        sld_metadata=generated.metadata,
        project_id=str(generator_input.project_id),
        spec_id=str(generator_input.spec_id),
        design_run_id=str(generator_input.design_run_id),
        sld_export_id=str(uuid.uuid4()),
        sld_sha=sha256(generated.content).hexdigest(),
    )
    assert next(
        assertion["passed"] for assertion in oracle["assertions"]
        if assertion["name"] == "sld_service_inventory_matches_source"
    )
    assert generated.metadata["formal_symbol_count"] == len(
        generated.metadata["topology_devices"]
    )
    assert generated.metadata["formal_connection_count"] == len(
        generated.metadata["topology_connections"]
    )
    topology_device_ids = {
        device["device_id"] for device in generated.metadata["topology_devices"]
    }
    for circuit_id in expected_ids:
        assert f"BREAKER-{circuit_id}" in topology_device_ids
        assert f"LOAD-{circuit_id}" in topology_device_ids
    assert generated.metadata["connected_load_va"] == pytest.approx(
        sum(row["connected_load_va"] for row in calculated.electrical["circuits"])
    )


@pytest.mark.asyncio
async def test_sld_paginates_large_panels_without_dropping_circuits(pytestconfig) -> None:
    rooms: list[dict[str, object]] = [
        {
            "id": f"room-{index}",
            "name": f"Room {index}",
            "type": "bedroom" if index % 3 else "living_room",
            "floor_number": 1 + index % 3,
            "width": 4.0,
            "length": 4.0,
        }
        for index in range(1, 15)
    ]
    rooms.extend(
        [
            {
                "id": "bath-1",
                "name": "Bathroom 1",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.5,
                "length": 3.0,
            },
            {
                "id": "bath-2",
                "name": "Bathroom 2",
                "type": "bathroom",
                "floor_number": 2,
                "width": 2.5,
                "length": 3.0,
            },
            {
                "id": "kitchen-1",
                "name": "Kitchen",
                "type": "kitchen",
                "floor_number": 1,
                "width": 3.0,
                "length": 4.0,
            },
        ]
    )
    calculated = await calculate_house(
        {
            "floors": 3,
            "occupants": 7,
            "rooms": rooms,
            "electrical": {
                "supply": {"voltage": 230, "line_voltage": 400, "phases": 3}
            },
        }
    )
    generated = await SLDGenerator().generate(
        _generator_input(
            rooms=rooms,
            electrical=calculated.electrical,
            sanitary=calculated.sanitary,
        )
    )
    circuit_ids = [row["circuit_id"] for row in calculated.electrical["circuits"]]
    reader = pypdf.PdfReader(io.BytesIO(generated.content))
    extracted_text = "\n".join(page.extract_text() or "" for page in reader.pages)

    assert len(circuit_ids) > 24
    import pymupdf
    from tests.helpers.report_sld_pdf import sld_cap_metrics, verify_sld_values

    topology, _schedule = build_electrical_models(_generator_input(
        rooms=rooms, electrical=calculated.electrical, sanitary=calculated.sanitary))
    with pymupdf.open(stream=generated.content, filetype="pdf") as actual:
        values = verify_sld_values(actual, topology, calculated.electrical)
        metrics = sld_cap_metrics(actual, topology)
        assert {row["circuit_id"] for row in values["detail_rows"]} == set(circuit_ids)
        assert all(row["declared_cap_height_mm"] >= 2.5 and row["inside_page"] for row in metrics)
        diagram_pages = [page for page in actual if "SCAFFOLD - SINGLE LINE DIAGRAM" in page.get_text()]
        schedule_pages = [page for page in actual if "SLD Circuit Detail Schedule" in page.get_text()]
        assert generated.metadata["diagram_sheet_count"] == len(diagram_pages)
        assert generated.metadata["schedule_sheet_count"] == len(schedule_pages)
        # Wide Thai load tags in this fixture need three rows on A2 at 15 pt.
        # Check the actual row breaks, continuations and order independently of metadata.
        assert len(circuit_ids) == 28
        assert len(diagram_pages) == 2
        assert generated.metadata["diagram_row_count"] == 3
        assert [len(page.search_for("LOAD C-")) for page in diagram_pages] == [20, 8]
        assert "CONTINUED TO BELOW LEFT" in diagram_pages[0].get_text()
        assert "FROM ABOVE RIGHT" in diagram_pages[0].get_text()
        assert "CONTINUED TO E-SLD-2" in " ".join(diagram_pages[0].get_text().split())
        assert "FROM E-SLD-1" in " ".join(diagram_pages[1].get_text().split())
        assert len(schedule_pages) == 2
        assert [sum(len(page.search_for(cid)) for cid in circuit_ids) for page in schedule_pages] == [14, 14]
        if Path(pytestconfig.getoption("xmlpath") or "").name == "01-backend-fast.xml":
            folder = Path(pytestconfig.getoption("xmlpath")).resolve().parent
            (folder / "panel-large.pdf").write_bytes(generated.content)
        assert values["diagram_ids"] == circuit_ids
    assert len(reader.pages) == generated.metadata["sheet_count"]
    assert set(circuit_ids).issubset(extracted_text.split())


@pytest.mark.asyncio
@pytest.mark.parametrize("panel_source_complete", [False, "legacy_conflict", True])
async def test_generated_mep_drawings_pass_objective_raster_oracles(
    pytestconfig,
    panel_source_complete: bool | Literal["legacy_conflict"],
    tmp_path: Path,
) -> None:
    """Real calculated bytes must pass lineage, vector, raster, and fit checks together."""
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    rooms: list[dict[str, object]] = [
        {
            "id": f"bed-{index}",
            "name": f"Bedroom {index}",
            "type": "bedroom",
            "floor_number": 1 + index % 2,
            "width": 4.0,
            "length": 4.0,
        }
        for index in range(1, 8)
    ]
    rooms.extend(
        [
            {
                "id": "bath-1",
                "name": "Bathroom 1",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.5,
                "length": 3.0,
            },
            {
                "id": "bath-2",
                "name": "Bathroom 2",
                "type": "bathroom",
                "floor_number": 2,
                "width": 2.5,
                "length": 3.0,
            },
            {
                "id": "kitchen-1",
                "name": "Kitchen",
                "type": "kitchen",
                "floor_number": 1,
                "width": 3.0,
                "length": 4.0,
            },
        ]
    )
    house_spec = {
        "floors": 2,
        "occupants": 6,
        "has_ev": True,
        "has_solar": True,
        "solar_intent": "installed",
        "solar_system_type": "on_grid",
        "ev": {"charger_power_kw": 7.0, "daily_energy_kwh": 14.0},
        "solar": {
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "panel_watt": 550.0,
            "roof_area_m2": 100.0,
        },
        "rooms": rooms,
        "electrical": {
            "supply": {"voltage": 230, "line_voltage": 400, "phases": 3}
        },
        "standard_profile": {
            "id": "phase27g-raster-proof",
            "version": "1",
            "rules": {
                "electrical": {
                    "ampacity_derating_factor": 0.8,
                }
            },
        },
    }
    if panel_source_complete:
        # Explicit test design, not a factory layout inferred by the renderer.
        slots = {
            "C-01": [1], "C-02": [2], "C-03": [5], "C-04": [6],
            "C-05": [3], "C-06": [11], "C-07": [7], "C-08": [8],
            "C-09": [13], "C-10": [4], "C-11": [9], "C-12": [12],
            "C-13": [10], "C-14": [14], "C-15": [17], "C-16": [15],
            "C-17": [19], "C-18": [18], "C-19": [20], "C-20": [25, 27, 29],
        }
        if panel_source_complete is True:
            # Explicit current 19-circuit UNIT design; the legacy conflict remains a negative control.
            slots = {
                "C-01": [1], "C-02": [2], "C-03": [5], "C-04": [6],
                "C-05": [11], "C-06": [12], "C-07": [7], "C-08": [8],
                "C-09": [13], "C-10": [3], "C-11": [4], "C-12": [17],
                "C-13": [9], "C-14": [14], "C-15": [18], "C-16": [10],
                "C-17": [19], "C-18": [15], "C-19": [25, 27, 29],
            }
        panel_fields = {
            "bus_rating_a": 100, "usable_ways": 36, "module_capacity": 36,
            "main_ic_ka": 10, "upstream_panel": "MDB",
            "panel_location": "INDOOR", "panel_mounting": "WALL MOUNTED",
        }
        house_spec["electrical"]["panel_basis"] = {
            **panel_fields,
            "field_sources": {
                name: {"source_status": "explicit_design_input", "source_id": "raster-panel-design/1"}
                for name in panel_fields
            },
            "way_layout": {
                "profile_id": "raster-panel-design/1", "source_status": "explicit_design_input",
                "layout_kind": "odd_even_per_pole", "circuit_slots": slots,
                "ways": [
                    {"slot": slot, "row": (slot + 1) // 2,
                     "side": "odd" if slot % 2 else "even",
                     "phase": ("A", "B", "C")[((slot + 1) // 2 - 1) % 3]}
                    for slot in range(1, 37)
                ],
            },
        }
        if panel_source_complete is True:
            # Synthetic UNIT model data for this test only. Widths are independent
            # of pole and way counts. Include the PV tie and eight reserved modules.
            branch_a = (6, 6, 10, 10, 6, 10, 10, 6, 16, 16, 10, 10, 10, 10, 10, 10, 10, 6, 16)
            devices = {
                "MAIN-BREAKER": {"model": "UNIT-MCCB-50", "modules": 4, "breaker_type": "MCCB",
                                 "poles": 3, "breaker_a": 50, "ic_ka": 10},
                "PV-AC-PROTECTION": {"model": "UNIT-PV-AC", "modules": 2},
            }
            for number, amps in enumerate(branch_a, start=1):
                poles = 3 if number == 19 else 1
                kind = "MCB" if 11 <= number <= 17 else "RCBO"
                devices[f"BREAKER-C-{number:02d}"] = {
                    "model": f"UNIT-{kind}-{poles}P-{amps}", "modules": 4 if number == 19 else 1,
                    "breaker_type": kind, "poles": poles, "breaker_a": amps, "ic_ka": 6,
                    **({"rcd_type": "RCBO 30mA"} if kind == "RCBO" else {}),
                }
            house_spec["electrical"]["panel_basis"]["way_layout"]["module_schedule"] = {
                "profile_id": "raster-panel-design/1", "source_id": "UNIT-raster-widths/1",
                "source_status": "explicit_design_input", "reserve_modules": 8, "devices": devices,
            }
        house_spec["electrical"]["service_equipment"] = {
            "main_breaker_type": "MCCB", "main_breaker_poles": 3,
            "field_sources": {
                name: {"source_status": "explicit_design_input"}
                for name in ("main_breaker_type", "main_breaker_poles")
            },
        }
    calculated = await calculate_house(house_spec)
    assert calculated.discipline_results["solar"] == "ok"
    (tmp_path / "calculated-panel-source.json").write_text(json.dumps({
        "electrical": calculated.electrical,
        "panel_basis": house_spec["electrical"].get("panel_basis"),
    }, indent=2, default=str), encoding="utf-8")
    vertices = []
    for room_index, room in enumerate(rooms):
        origin_x = float((room_index % 4) * 6)
        origin_y = float((room_index // 4) * 6)
        width = float(room["width"])
        length = float(room["length"])
        vertices.extend(
            SimpleNamespace(room_id=room["id"], x_m=x, y_m=y)
            for x, y in (
                (origin_x, origin_y),
                (origin_x + width, origin_y),
                (origin_x + width, origin_y + length),
                (origin_x, origin_y + length),
            )
        )
    enriched = enrich_mep_calculations_with_geometry(
        {
            "electrical": calculated.electrical,
            "sanitary": calculated.sanitary,
            "solar": calculated.solar,
        },
        rooms=rooms,
        geom_data={"room_boundary_vertices": vertices},
    )
    ledger = build_house_source_ledger(
        project_id=project_id,
        spec_id=spec_id,
        project_name="Phase 27G raster contract house",
        project_code="P27G-RASTER",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=enriched,
        boq_items=[],
        spec_json=house_spec,
    )
    manifest = build_house_manifest(
        project_id=project_id,
        spec_id=spec_id,
        project_name="Phase 27G raster contract house",
        project_code="P27G-RASTER",
        design_run_id=design_run_id,
        spec_version=1,
        house_ledger=ledger,
    )
    generator_input = GeneratorInput(
        project_id=project_id,
        spec_id=spec_id,
        project_name="Phase 27G raster contract house",
        project_code="P27G-RASTER",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=enriched,
        has_solar=True,
        has_ev=True,
        spec_json=house_spec,
        house_ledger=ledger,
        house_manifest=manifest,
        mep_design_basis=build_mep_design_basis(house_spec),
    )

    if panel_source_complete == "legacy_conflict":
        with pytest.raises(ElectricalModelError, match="Panel C-05 way phases do not match source circuit phases"):
            build_electrical_models(generator_input)
        return

    sld = await SLDGenerator().generate(generator_input)
    pipe = await PipeLayoutGenerator().generate(generator_input)
    load_schedule = await ScheduleGenerator("LOAD-SCHEDULE").generate(generator_input)
    sld_export_id = uuid.uuid4()
    pipe_export_id = uuid.uuid4()
    load_export_id = uuid.uuid4()
    sld_sha = sha256(sld.content).hexdigest()
    pipe_sha = sha256(pipe.content).hexdigest()
    load_sha = sha256(load_schedule.content).hexdigest()
    sld_metadata = _bind_generated_export_metadata(
        generator_input=generator_input,
        doc_code="SLD",
        export_id=sld_export_id,
        file_format=sld.file_format,
        content=sld.content,
        generator_metadata=sld.metadata,
    )
    pipe_metadata = _bind_generated_export_metadata(
        generator_input=generator_input,
        doc_code="PIPE-LAYOUT",
        export_id=pipe_export_id,
        file_format=pipe.file_format,
        content=pipe.content,
        generator_metadata=pipe.metadata,
    )
    load_metadata = _bind_generated_export_metadata(
        generator_input=generator_input,
        doc_code="LOAD-SCHEDULE",
        export_id=load_export_id,
        file_format=load_schedule.file_format,
        content=load_schedule.content,
        generator_metadata=load_schedule.metadata,
    )

    sld_evidence = run_sld_render_oracle(
        sld_body=sld.content,
        sld_metadata=sld_metadata,
        project_id=str(project_id),
        spec_id=str(spec_id),
        design_run_id=str(design_run_id),
        sld_export_id=str(sld_export_id),
        sld_sha=sld_sha,
    )
    pipe_evidence = run_pipe_render_oracle(
        pipe_body=pipe.content,
        pipe_metadata=pipe_metadata,
        project_id=str(project_id),
        spec_id=str(spec_id),
        design_run_id=str(design_run_id),
        pipe_export_id=str(pipe_export_id),
        pipe_sha=pipe_sha,
    )
    load_evidence = run_load_schedule_oracle(
        load_schedule_body=load_schedule.content,
        load_metadata=load_metadata,
        sld_metadata=sld_metadata,
        project_id=str(project_id),
        spec_id=str(spec_id),
        design_run_id=str(design_run_id),
        load_export_id=str(load_export_id),
        load_sha=load_sha,
    )
    (tmp_path / "actual-load-schedule.xlsx").write_bytes(load_schedule.content)
    (tmp_path / "actual-load-snapshot.json").write_text(json.dumps({
        "snapshot": _load_schedule_snapshot(load_schedule.content),
        "load_evidence": load_evidence,
        "metadata": load_metadata,
    }, indent=2, default=str), encoding="utf-8")

    failed_documents = {
        name: {
            "verdict": evidence["verdict"],
            "assertions": [
                assertion
                for assertion in evidence["assertions"]
                if not assertion.get("passed")
            ],
        }
        for name, evidence in (
            ("SLD", sld_evidence),
            ("PIPE-LAYOUT", pipe_evidence),
            ("LOAD-SCHEDULE", load_evidence),
        )
        if evidence["verdict"] != "PASS"
    }
    if Path(pytestconfig.getoption("xmlpath") or "").name == "01-backend-fast.xml":
        folder = Path(pytestconfig.getoption("xmlpath")).resolve().parent
        (folder / f"panel-raster-{panel_source_complete}.pdf").write_bytes(sld.content)
    if not panel_source_complete:
        assert sld_metadata["schedule_sheet_count"] == 1
        assert set(failed_documents) == {"SLD", "LOAD-SCHEDULE"}
        assert {row["name"] for row in failed_documents["SLD"]["assertions"]} == {
            "sld_source_status_explicit",
        }
        assert {row["name"] for row in failed_documents["LOAD-SCHEDULE"]["assertions"]} == {
            "load-schedule_source_status_explicit",
            "load_schedule_compliance_all_pass",
        }
        load_checks = {row["name"]: row["passed"] for row in load_evidence["assertions"]}
        assert all(load_checks[name] for name in (
            "load_schedule_main_panel_rows_equal_metadata_ids",
            "load_schedule_main_panel_values_match_supporting_rows",
            "load_schedule_phase_columns_match_service", "load_schedule_phase_totals_reconcile"))
        assert pipe_evidence["objective_rubric"]["percent"] >= 80
        return
    assert not failed_documents, json.dumps(failed_documents, indent=2)
    assert load_schedule.metadata["panel_layout"]["required_modules"] == 36
    partial_input = deepcopy(generator_input)
    del partial_input.mep_design_basis["electrical"]["panel_basis"]["way_layout"]["module_schedule"][
        "devices"
    ]["PV-AC-PROTECTION"]
    _, incomplete_panel = build_electrical_models(partial_input)
    assert incomplete_panel.panel_layout["required_modules"] is None
    assert sld_evidence["weighted_rubric"]["weighted_percent"] >= 80
    assert all(
        category["percent"] >= 80
        for category in sld_evidence["weighted_rubric"]["categories"].values()
    )
    failed_pipe_assertions = [
        assertion
        for assertion in pipe_evidence["assertions"]
        if not assertion.get("passed")
    ]
    assert pipe_evidence["verdict"] == "PASS", failed_pipe_assertions
    assert pipe_evidence["objective_rubric"]["percent"] >= 80
    failed_load_assertions = [
        assertion
        for assertion in load_evidence["assertions"]
        if not assertion.get("passed")
    ]
    assert load_evidence["verdict"] == "PASS", failed_load_assertions

    def presentation_cell(
        workbook: openpyxl.Workbook, field: str, circuit_id: str = ""
    ) -> openpyxl.cell.cell.Cell:
        for page in load_schedule.metadata["panel_presentation"]["pages"]:
            for record in page["cells"]:
                if record["field"] == field and record["circuit_id"] == circuit_id:
                    return workbook[page["sheet_name"]][record["address"]]
        raise AssertionError(f"Missing source cell: {field}/{circuit_id}")

    mutations = {
        "dropped_main_row": (
            lambda workbook: setattr(presentation_cell(workbook, "main_slot_0", "C-01"), "value", None),
            "load_schedule_main_panel_rows_equal_metadata_ids",
        ),
        "wrong_phase_total": (
            lambda workbook: setattr(
                presentation_cell(workbook, "main_slot_4", "C-01"),
                "value",
                99999,
            ),
            "load_schedule_phase_totals_reconcile",
        ),
        "wrong_summary_formula": (
            lambda workbook: setattr(
                presentation_cell(workbook, "connected_load_va"),
                "value",
                "=SUM('PER-ROOM-LOAD'!F4:F23)",
            ),
            "load_schedule_formula_contract",
        ),
    }
    for mutation_name, (mutate, expected_failed_assertion) in mutations.items():
        workbook = openpyxl.load_workbook(io.BytesIO(load_schedule.content))
        mutate(workbook)
        mutated_buffer = io.BytesIO()
        workbook.save(mutated_buffer)
        mutated_body = mutated_buffer.getvalue()
        mutated_sha = sha256(mutated_body).hexdigest()
        mutated_export_id = uuid.uuid4()
        mutated_metadata = _bind_generated_export_metadata(
            generator_input=generator_input,
            doc_code="LOAD-SCHEDULE",
            export_id=mutated_export_id,
            file_format=load_schedule.file_format,
            content=mutated_body,
            generator_metadata=load_schedule.metadata,
        )
        negative = run_load_schedule_oracle(
            load_schedule_body=mutated_body,
            load_metadata=mutated_metadata,
            sld_metadata=sld_metadata,
            project_id=str(project_id),
            spec_id=str(spec_id),
            design_run_id=str(design_run_id),
            load_export_id=str(mutated_export_id),
            load_sha=mutated_sha,
        )
        assertions = {
            assertion["name"]: assertion["passed"]
            for assertion in negative["assertions"]
        }
        assert negative["verdict"] == "FAIL", mutation_name
        assert assertions[expected_failed_assertion] is False, mutation_name


@pytest.mark.asyncio
async def test_render_oracles_reject_blank_pdf_even_with_valid_lineage() -> None:
    """A valid export envelope cannot make a blank drawing green."""
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    ledger = build_house_source_ledger(
        project_id=project_id,
        spec_id=spec_id,
        project_name="Negative raster control",
        project_code="P27G-NEG",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=[],
        calc_results={},
        boq_items=[],
        spec_json={"version": 1},
    )
    manifest = build_house_manifest(
        project_id=project_id,
        spec_id=spec_id,
        project_name="Negative raster control",
        project_code="P27G-NEG",
        design_run_id=design_run_id,
        spec_version=1,
        house_ledger=ledger,
    )
    generator_input = GeneratorInput(
        project_id=project_id,
        spec_id=spec_id,
        project_name="Negative raster control",
        project_code="P27G-NEG",
        design_run_id=design_run_id,
        spec_version=1,
        house_ledger=ledger,
        house_manifest=manifest,
    )
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=842, height=595)
    blank = io.BytesIO()
    writer.write(blank)
    body = blank.getvalue()

    for doc_code, model_hash_key in (
        ("SLD", "topology_model_hash"),
        ("PIPE-LAYOUT", "route_model_hash"),
    ):
        export_id = uuid.uuid4()
        body_sha = sha256(body).hexdigest()
        generator_metadata: dict[str, object] = {
            model_hash_key: f"negative-control-{doc_code.lower()}",
            "source_status": "derived_preliminary",
            "sheet_count": 1,
            "detail_sheet_count": 0,
        }
        metadata = _bind_generated_export_metadata(
            generator_input=generator_input,
            doc_code=doc_code,
            export_id=export_id,
            file_format="pdf",
            content=body,
            generator_metadata=generator_metadata,
        )
        if doc_code == "SLD":
            evidence = run_sld_render_oracle(
                sld_body=body,
                sld_metadata=metadata,
                project_id=str(project_id),
                spec_id=str(spec_id),
                design_run_id=str(design_run_id),
                sld_export_id=str(export_id),
                sld_sha=body_sha,
            )
        else:
            evidence = run_pipe_render_oracle(
                pipe_body=body,
                pipe_metadata=metadata,
                project_id=str(project_id),
                spec_id=str(spec_id),
                design_run_id=str(design_run_id),
                pipe_export_id=str(export_id),
                pipe_sha=body_sha,
            )
        assert evidence["verdict"] == "FAIL"
        rubric_percent = (
            evidence["weighted_rubric"]["weighted_percent"]
            if doc_code == "SLD"
            else evidence["objective_rubric"]["percent"]
        )
        assert rubric_percent < 80


def test_house_ledger_hash_is_stable_across_generation_time() -> None:
    project_id = uuid.uuid4()
    run_id = uuid.uuid4()
    kwargs = {
        "project_id": project_id,
        "project_name": "Stable ledger house",
        "project_code": "LEDGER-1",
        "design_run_id": run_id,
        "spec_version": 2,
        "rooms": [
            {"id": "room-1", "name": "Living", "type": "living_room", "floor_number": 1}
        ],
        "calc_results": {
            "electrical": {"circuits": [{"circuit_id": "C-01", "load_va": 500}]}
        },
        "boq_items": [],
        "spec_json": {},
    }

    first = build_house_source_ledger(**kwargs)
    second = build_house_source_ledger(**kwargs)

    assert first["generated_at"] != second["generated_at"] or first is not second
    assert first["ledger_hash"] == second["ledger_hash"]


def test_mep_design_basis_hash_changes_with_brief_mep_input() -> None:
    base = {
        "floors": {"value": 1},
        "bathroom_count": {"value": 1},
        "electrical": {"supply": {"phases": 1, "voltage": 230}},
        "sanitary": {"drainage": {"slope_min": "1:50"}},
        "rooms": [],
        "standard_profile": {"id": "profile-1", "version": "2026-v1", "rules": {}},
    }
    changed = {**base, "electrical": {"supply": {"phases": 3, "voltage": 230}}}

    first = build_mep_design_basis(base)
    same = build_mep_design_basis(base)
    second = build_mep_design_basis(changed)

    assert first["design_basis_hash"] == same["design_basis_hash"]
    assert first["design_basis_hash"] != second["design_basis_hash"]
    assert first["effective_rules"]["electrical"]["power_factor"] == 0.85
    assert first["effective_rules"]["electrical"]["conduit_material"] == "PVC"
    assert first["effective_rules"]["electrical"]["wet_area_protection"] == "RCBO 30mA"
    assert first["effective_rules"]["electrical"]["general_protection"] == "MCB"
    assert first["effective_rules"]["sanitary"]["minimum_slope"] == "1:50"
    assert first["effective_rules"]["sanitary"]["slope_by_diameter_mm"] == {
        "50": "1:50",
        "75": "1:100",
        "100": "1:100",
        "150": "1:100",
    }


def test_mep_design_basis_hash_covers_formula_and_reference_table_fingerprints() -> (
    None
):
    basis = build_mep_design_basis(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": [],
            "electrical": {},
            "sanitary": {},
        }
    )

    profiles = basis["calculation_profiles"]
    electrical = profiles["electrical"]
    sanitary = profiles["sanitary"]
    assert electrical["voltage_drop_formula_profile"] == (
        "schneider-eig-steady-load-rx/1"
    )
    assert len(electrical["resistance_table_checksum"]) == 64
    assert len(electrical["ampacity_table_checksum"]) == 64
    assert len(sanitary["wsfu_fixture_checksum"]) == 64
    assert len(sanitary["dfu_fixture_checksum"]) == 64
    assert len(sanitary["wsfu_demand_checksum"]) == 64


@pytest.mark.asyncio
async def test_electrical_rejects_inconsistent_power_apparent_power_and_pf() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "name": "Contradictory load",
                        "power_w": 1000,
                        "connected_load_va": 1000,
                        "power_factor": 0.5,
                    }
                ],
            },
        }
    )

    assert result.discipline_results["electrical"] == "error"
    assert any(
        "inconsistent power_w, connected_load_va, and power_factor" in row["error"]
        for row in result.errors
        if row["discipline"] == "electrical"
    )


@pytest.mark.asyncio
async def test_electrical_preserves_valid_zero_reactance_and_zero_celsius() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": [],
            "standard_profile": {
                "rules": {
                    "electrical": {
                        "conductor_temperature_c": 0.0,
                        "voltage_drop_reactance_ohm_per_km": 0.0,
                    }
                }
            },
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "name": "Known route",
                        "power_w": 1000,
                        "power_factor": 1.0,
                        "route_length_m": 10,
                    }
                ],
            },
        }
    )

    assert result.discipline_results["electrical"] == "ok"
    circuit = result.electrical["circuits"][0]
    assert circuit["conductor_temperature_c"] == 0.0
    assert circuit["reactance_ohm_per_km"] == 0.0


@pytest.mark.asyncio
async def test_electrical_rejects_unimplemented_formula_profile() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": [],
            "standard_profile": {
                "rules": {
                    "electrical": {
                        "voltage_drop_formula_profile": "invented-profile/99",
                    }
                }
            },
            "electrical": {
                "loads": [{"name": "Load", "power_w": 1000}],
            },
        }
    )

    assert result.discipline_results["electrical"] == "error"
    assert any(
        "Unsupported voltage_drop_formula_profile" in row["error"]
        for row in result.errors
        if row["discipline"] == "electrical"
    )


def test_export_integrity_requires_source_model_hash_for_phase27g_documents() -> None:
    body = b"%PDF-1.7\n" + (b"phase27g-vector-content\n" * 16)

    assert (
        _export_content_integrity_error(
            content=body,
            doc_code="SLD",
            file_size_bytes=len(body),
            generator_metadata={"topology_model_hash": "topology-sha256"},
        )
        is None
    )
    assert (
        _export_content_integrity_error(
            content=body,
            doc_code="SLD",
            file_size_bytes=len(body),
            generator_metadata={},
        )
        == "document SLD is missing topology_model_hash lineage"
    )


@pytest.mark.asyncio
async def test_geometry_loader_never_mixes_spec_rows_into_an_immutable_run() -> None:
    from app.models.geometry_runtime import RoomBoundaryVertex

    design_run = SimpleNamespace(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        spec_id=uuid.uuid4(),
    )
    run_row = SimpleNamespace(id="run-row")
    run_result = MagicMock()
    run_result.scalars.return_value.all.return_value = [run_row]
    db = AsyncMock()
    db.execute.return_value = run_result
    rows = await _load_geometry_rows(db, RoomBoundaryVertex, design_run)
    assert rows == [run_row]
    assert db.execute.await_count == 1

    empty_result = MagicMock()
    empty_result.scalars.return_value.all.return_value = []
    db = AsyncMock()
    db.execute.return_value = empty_result
    rows = await _load_geometry_rows(db, RoomBoundaryVertex, design_run)
    assert rows == []
    assert db.execute.await_count == 1


@pytest.mark.asyncio
async def test_abbreviated_geometry_children_load_through_selected_parent_ids() -> None:
    from app.models.geometry_runtime import RoofPlaneBoundaryVertex

    parent_rows = [SimpleNamespace(id=uuid.uuid4()), SimpleNamespace(id=uuid.uuid4())]
    child_rows = [SimpleNamespace(id="child-1"), SimpleNamespace(id="child-2")]
    result = MagicMock()
    result.scalars.return_value.all.return_value = child_rows
    db = AsyncMock()
    db.execute.return_value = result

    rows = await _load_child_geometry_rows(
        db,
        RoofPlaneBoundaryVertex,
        RoofPlaneBoundaryVertex.roof_plane_id,
        parent_rows,
        RoofPlaneBoundaryVertex.vertex_order,
    )

    assert rows == child_rows
    assert db.execute.await_count == 1
    statement = db.execute.await_args.args[0]
    compiled = statement.compile()
    assert "roof_plane_id IN" in str(compiled)
    parameter_values = list(compiled.params.values())
    assert [parent.id for parent in parent_rows] in parameter_values

    empty_db = AsyncMock()
    assert (
        await _load_child_geometry_rows(
            empty_db,
            RoofPlaneBoundaryVertex,
            RoofPlaneBoundaryVertex.roof_plane_id,
            [],
        )
        == []
    )
    empty_db.execute.assert_not_awaited()


def test_design_run_failure_rolls_back_before_recording_failed_status() -> None:
    source = (
        Path(__file__).parents[2] / "app" / "services" / "design_runs.py"
    ).read_text(encoding="utf-8")
    handler = source.split("except Exception as exc:", 1)[1]
    assert handler.index("await db.rollback()") < handler.index('run.status = "failed"')


def test_typed_mep_lineage_requires_engineer_signoff_and_source_hashes() -> None:
    lineage = _lineage(
        design_basis_hash="basis-sha256",
        source_model_hash="model-sha256",
    )

    assert lineage == {
        "design_basis_hash": "basis-sha256",
        "source_model_hash": "model-sha256",
        "requires_engineer_signoff": True,
        "engineer_signoff_status": "pending",
    }


def test_electrical_route_and_vd_require_run_geometry_and_are_traceable() -> None:
    calculations = {
        "electrical": {
            "voltage_ln": 230,
            "voltage_ll": 400,
            "circuits": [
                {
                    "circuit_id": "C-01",
                    "room_ids": ["room-1"],
                    "floor_number": 1,
                    "current_a": 8.0,
                    "wire_mm2": 2.5,
                    "poles": 1,
                    "route_length_m": None,
                    "voltage_drop_pct": None,
                    "source_status": "needs_data",
                }
            ],
        }
    }
    rooms = [{"id": "room-1", "floor_number": 1}]
    without_geometry = enrich_mep_calculations_with_geometry(
        calculations,
        rooms=rooms,
        geom_data={},
    )
    assert without_geometry["electrical"]["circuits"][0]["route_length_m"] is None

    vertices = [
        SimpleNamespace(room_id="room-1", x_m=x, y_m=y)
        for x, y in ((2.0, 2.0), (6.0, 2.0), (6.0, 6.0), (2.0, 6.0))
    ]
    enriched = enrich_mep_calculations_with_geometry(
        calculations,
        rooms=rooms,
        geom_data={"room_boundary_vertices": vertices},
    )
    circuit = enriched["electrical"]["circuits"][0]

    assert circuit["route_length_m"] > 0
    assert circuit["voltage_drop_pct"] > 0
    assert circuit["source_status"] == "derived_preliminary"
    assert circuit["source_ref"]["route_basis"] == "design_run_room_boundary_manhattan"


def test_wire_sizing_upsizes_for_voltage_drop_after_ampacity_passes() -> None:
    wire_mm2, ampacity_a, voltage_drop_pct, within_limit = (
        select_wire_size_for_voltage_drop(
            25.0,
            length_m=32.5,
            minimum_wire_size_mm2=4.0,
            phases=1,
            system_voltage=230.0,
        )
    )

    assert wire_mm2 == 6.0
    assert ampacity_a == 35.0
    assert voltage_drop_pct <= 3.0
    assert within_limit is True


@pytest.mark.parametrize("mirror", [False, True], ids=["left", "right"])
def test_mirrored_route_centimetre_ties(mirror: bool) -> None:
    # A 14.145 m route rounds to the even centimetre in both orientations.
    # Keep the unrounded geometry for wire sizing and leave declared lengths alone.
    panel = {"schema": "scaffold.service_panel_placement/1",
             "x_m": 8.96 if mirror else 5.54, "y_m": 4.19}
    x1, x2 = (2.075, 3.875) if mirror else (10.625, 12.425)
    vertices = [{"room_id": "rear", "x_m": x, "y_m": y}
                for x in (x1, x2) for y in (11.275, 13.425)]
    base = {"room_ids": ["rear"], "current_a": 5, "wire_mm2": 2.5,
            "wire_source_status": "derived_preliminary", "poles": 1}
    rows = [dict(base, circuit_id="room"),
            dict(base, circuit_id="declared", route_length_m=15.125)]
    for y in (12.3499, 12.3501, 12.36):
        rows.append(dict(base, circuit_id=str(y), spatial_placements=[
            {"x_m": 2.975 if mirror else 11.525, "y_m": y}
        ]))
    enriched = enrich_mep_calculations_with_geometry(
        {"electrical": {"service_panel_placement": panel, "circuits": rows}},
        rooms=[{"id": "rear", "floor_number": 1}],
        geom_data={"room_boundary_vertices": vertices},
    )
    routes = enriched["electrical"]["circuits"]
    assert [c["route_length_m"] for c in routes] == [14.14, 15.125, 14.14, 14.15, 14.16]
    assert routes[0]["route_source_status"] == "derived_preliminary"
    assert routes[2]["source_ref"]["route_basis"] == "design_run_site_equipment_manhattan"
    assert "route_length_m" not in rows[0]


def test_geometry_enrichment_reconciles_wire_conduit_and_voltage_drop() -> None:
    calculations = {
        "electrical": {
            "voltage_ln": 230,
            "voltage_ll": 400,
            "circuits": [
                {
                    "circuit_id": "C-01",
                    "room_ids": ["room-1"],
                    "floor_number": 1,
                    "current_a": 25.0,
                    "wire_mm2": 4.0,
                    "wire_source_status": "derived_preliminary",
                    "ground_wire_mm2": 4.0,
                    "poles": 1,
                    "route_length_m": None,
                    "voltage_drop_pct": None,
                    "source_status": "needs_data",
                }
            ],
        }
    }
    vertices = [
        SimpleNamespace(room_id="room-1", x_m=x, y_m=y)
        for x, y in ((0.0, 0.0), (60.0, 0.0), (60.0, 5.0), (0.0, 5.0))
    ]

    enriched = enrich_mep_calculations_with_geometry(
        calculations,
        rooms=[{"id": "room-1", "floor_number": 1}],
        geom_data={"room_boundary_vertices": vertices},
    )
    circuit = enriched["electrical"]["circuits"][0]

    assert circuit["route_length_m"] == 32.5
    assert circuit["wire_mm2"] == 6.0
    assert circuit["voltage_drop_pct"] <= circuit["voltage_drop_limit_pct"]
    assert circuit["voltage_drop_status"] == "PASS"
    assert circuit["conduit_within_limit"] is True
    assert circuit["source_ref"]["wire_sizing_basis"] == "ampacity_and_voltage_drop"


def test_geometry_enrichment_replaces_stale_oversized_derived_wire() -> None:
    calculations = {
        "electrical": {
            "voltage_ln": 230,
            "voltage_ll": 400,
            "circuits": [
                {
                    "circuit_id": "C-STALE-01",
                    "room_ids": ["room-1"],
                    "floor_number": 1,
                    "current_a": 25.0,
                    "wire_mm2": 16.0,
                    "wire_source_status": "derived_preliminary",
                    "poles": 1,
                    "route_length_m": None,
                    "source_status": "needs_data",
                }
            ],
        }
    }
    vertices = [
        SimpleNamespace(room_id="room-1", x_m=x, y_m=y)
        for x, y in ((0.0, 0.0), (60.0, 0.0), (60.0, 5.0), (0.0, 5.0))
    ]

    enriched = enrich_mep_calculations_with_geometry(
        calculations,
        rooms=[{"id": "room-1", "floor_number": 1}],
        geom_data={"room_boundary_vertices": vertices},
    )
    circuit = enriched["electrical"]["circuits"][0]

    assert circuit["route_length_m"] == 32.5
    assert circuit["wire_mm2"] == 6.0
    assert circuit["wire_source_status"] == "derived_preliminary"
    assert circuit["voltage_drop_status"] == "PASS"


def test_geometry_enrichment_preserves_legacy_wire_when_provenance_is_missing() -> None:
    calculations = {
        "electrical": {
            "voltage_ln": 230,
            "voltage_ll": 400,
            "circuits": [
                {
                    "circuit_id": "C-LEGACY-01",
                    "room_ids": ["room-1"],
                    "floor_number": 1,
                    "current_a": 8.0,
                    "wire_mm2": 16.0,
                    "poles": 1,
                    "route_length_m": None,
                    "source_status": "user_provided",
                }
            ],
        }
    }
    vertices = [
        SimpleNamespace(room_id="room-1", x_m=x, y_m=y)
        for x, y in ((0.0, 0.0), (20.0, 0.0), (20.0, 5.0), (0.0, 5.0))
    ]

    enriched = enrich_mep_calculations_with_geometry(
        calculations,
        rooms=[{"id": "room-1", "floor_number": 1}],
        geom_data={"room_boundary_vertices": vertices},
    )
    circuit = enriched["electrical"]["circuits"][0]

    assert circuit["wire_mm2"] == 16.0
    assert circuit["wire_source_status"] == "needs_data"
    assert circuit["source_status"] == "user_provided"
    assert circuit["source_ref"]["wire_sizing_basis"] == (
        "unverified_wire_provenance_preserved"
    )


def test_geometry_enrichment_preserves_user_wire_and_reports_voltage_drop_failure() -> (
    None
):
    calculations = {
        "electrical": {
            "voltage_ln": 230,
            "voltage_ll": 400,
            "circuits": [
                {
                    "circuit_id": "C-USER-01",
                    "room_ids": ["room-1"],
                    "floor_number": 1,
                    "current_a": 25.0,
                    "wire_mm2": 4.0,
                    "wire_source_status": "user_provided",
                    "poles": 1,
                    "source_status": "user_provided",
                }
            ],
        }
    }
    vertices = [
        SimpleNamespace(room_id="room-1", x_m=x, y_m=y)
        for x, y in ((0.0, 0.0), (60.0, 0.0), (60.0, 5.0), (0.0, 5.0))
    ]

    enriched = enrich_mep_calculations_with_geometry(
        calculations,
        rooms=[{"id": "room-1", "floor_number": 1}],
        geom_data={"room_boundary_vertices": vertices},
    )
    circuit = enriched["electrical"]["circuits"][0]

    assert circuit["wire_mm2"] == 4.0
    assert circuit["source_status"] == "user_provided"
    assert circuit["route_source_status"] == "derived_preliminary"
    assert circuit["voltage_drop_source_status"] == "calculated"
    assert circuit["voltage_drop_pct"] > circuit["voltage_drop_limit_pct"]
    assert circuit["voltage_drop_status"] == "FAIL"
    assert circuit["source_ref"]["wire_sizing_basis"] == "user_provided_wire_verified"


@pytest.mark.asyncio
async def test_direct_calculation_preserves_explicit_wire_and_reports_failures() -> (
    None
):
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 0,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "circuit_id": "C-USER-01",
                        "name": "Engineer conductor",
                        "type": "general",
                        "power_w": 5750,
                        "connected_load_va": 5750,
                        "wire_mm2": 4.0,
                        "wire_source_status": "user_provided",
                        "route_length_m": 32.5,
                        "route_source_status": "user_provided",
                    }
                ],
            },
        }
    )
    circuit = next(
        row for row in result.electrical["circuits"] if row["circuit_id"] == "C-USER-01"
    )

    assert circuit["wire_mm2"] == 4.0
    assert circuit["wire_source_status"] == "user_provided"
    assert circuit["source_status"] == "user_provided"
    assert circuit["route_source_status"] == "user_provided"
    assert circuit["voltage_drop_source_status"] == "calculated"
    assert circuit["voltage_drop_status"] == "FAIL"
    assert circuit["source_ref"]["wire_sizing_basis"] == "user_provided_wire_verified"


@pytest.mark.asyncio
async def test_direct_calculation_upsizes_derived_wire_for_voltage_drop() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 0,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "circuit_id": "C-DERIVED-01",
                        "name": "Calculated conductor",
                        "type": "general",
                        "power_w": 5750,
                        "connected_load_va": 5750,
                        "route_length_m": 32.5,
                        "ampacity_derating_factor": 1.0,
                    }
                ],
            },
        }
    )
    circuit = next(
        row
        for row in result.electrical["circuits"]
        if row["circuit_id"] == "C-DERIVED-01"
    )

    assert circuit["wire_mm2"] == 6.0
    assert circuit["wire_source_status"] == "derived_preliminary"
    assert circuit["wire_ampacity_status"] == "PASS"
    assert circuit["ampacity_derating_source_status"] == "user_provided"
    assert circuit["voltage_drop_status"] == "PASS"
    assert circuit["source_ref"]["wire_sizing_basis"] == "ampacity_and_voltage_drop"


@pytest.mark.asyncio
async def test_direct_calculation_recomputes_stale_oversized_derived_wire() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 0,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "circuit_id": "C-STALE-DERIVED-01",
                        "name": "Stale calculated conductor",
                        "type": "general",
                        "power_w": 5750,
                        "connected_load_va": 5750,
                        "wire_mm2": 16.0,
                        "wire_source_status": "derived_preliminary",
                        "route_length_m": 32.5,
                        "route_source_status": "derived_preliminary",
                        "ampacity_derating_factor": 1.0,
                    }
                ],
            },
        }
    )
    circuit = next(
        row
        for row in result.electrical["circuits"]
        if row["circuit_id"] == "C-STALE-DERIVED-01"
    )

    assert circuit["wire_mm2"] == 6.0
    assert circuit["wire_source_status"] == "derived_preliminary"
    assert circuit["route_source_status"] == "derived_preliminary"
    assert circuit["wire_ampacity_status"] == "PASS"
    assert circuit["ampacity_derating_source_status"] == "user_provided"
    assert circuit["voltage_drop_status"] == "PASS"
    assert circuit["source_ref"]["wire_sizing_basis"] == "ampacity_and_voltage_drop"


@pytest.mark.asyncio
async def test_direct_explicit_wire_without_route_keeps_separate_missing_data_status() -> (
    None
):
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 0,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "circuit_id": "C-NO-ROUTE-01",
                        "name": "Engineer conductor without route",
                        "type": "general",
                        "power_w": 1840,
                        "connected_load_va": 1840,
                        "wire_mm2": 2.5,
                        "wire_source_status": "user_provided",
                    }
                ],
            },
        }
    )
    circuit = next(
        row
        for row in result.electrical["circuits"]
        if row["circuit_id"] == "C-NO-ROUTE-01"
    )

    assert circuit["wire_mm2"] == 2.5
    assert circuit["wire_source_status"] == "user_provided"
    assert circuit["source_status"] == "user_provided"
    assert circuit["route_source_status"] == "needs_data"
    assert circuit["voltage_drop_source_status"] == "needs_data"
    assert circuit["voltage_drop_status"] == "NEEDS_DATA"
    assert circuit["source_ref"]["wire_sizing_basis"] == "user_provided_wire_unverified"


@pytest.mark.asyncio
async def test_direct_legacy_wire_without_provenance_is_preserved_as_needs_data() -> (
    None
):
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 0,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "circuit_id": "C-LEGACY-DIRECT-01",
                        "name": "Legacy conductor",
                        "type": "general",
                        "power_w": 1840,
                        "connected_load_va": 1840,
                        "wire_mm2": 16.0,
                        "route_length_m": 12.0,
                    }
                ],
            },
        }
    )
    circuit = next(
        row
        for row in result.electrical["circuits"]
        if row["circuit_id"] == "C-LEGACY-DIRECT-01"
    )

    assert circuit["wire_mm2"] == 16.0
    assert circuit["wire_source_status"] == "needs_data"
    assert circuit["route_source_status"] == "needs_data"
    assert circuit["source_ref"]["wire_sizing_basis"] == (
        "unverified_wire_provenance_preserved"
    )


@pytest.mark.asyncio
async def test_direct_calculation_treats_lighting_type_case_insensitively() -> None:
    result = await calculate_house(
        {
            "floors": 1,
            "occupants": 0,
            "rooms": [],
            "electrical": {
                "supply": {"voltage": 230, "phases": 1},
                "loads": [
                    {
                        "circuit_id": "C-LIGHT-01",
                        "name": "Lighting",
                        "type": "Lighting",
                        "power_w": 3450,
                        "connected_load_va": 3450,
                    }
                ],
            },
        }
    )
    circuit = next(
        row
        for row in result.electrical["circuits"]
        if row["circuit_id"] == "C-LIGHT-01"
    )

    assert circuit["type"] == "lighting"
    assert circuit["wire_mm2"] == 2.5
    assert circuit["ampacity_a"] == 20.0


@pytest.mark.asyncio
async def test_all_schedule_workbooks_use_public_hidden_metadata_contract() -> None:
    rooms = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        },
        {
            "id": "kitchen-1",
            "name": "Kitchen",
            "type": "kitchen",
            "floor_number": 1,
            "width": 3.0,
            "length": 4.0,
        },
    ]
    calculated = await calculate_house({"floors": 1, "occupants": 2, "rooms": rooms})
    generator_input = _generator_input(
        rooms=rooms,
        electrical=calculated.electrical,
        sanitary=calculated.sanitary,
    )

    for document_code in ("LOAD-SCHEDULE", "FIXTURE-SCHEDULE", "REBAR-SCHEDULE"):
        generated = await ScheduleGenerator(document_code).generate(generator_input)
        workbook = openpyxl.load_workbook(
            io.BytesIO(generated.content), data_only=False
        )

        assert "metadata" in workbook.sheetnames, document_code
        assert "_metadata" not in workbook.sheetnames, document_code
        assert workbook["metadata"].sheet_state == "hidden", document_code
        assert workbook["metadata"]["A1"].value == "audit_tag", document_code


@pytest.mark.asyncio
async def test_one_phase_230v_schedule_is_not_parsed_as_three_phase() -> None:
    rooms = [
        {
            "id": "living-1",
            "name": "Living",
            "type": "living_room",
            "floor_number": 1,
            "width": 5.0,
            "length": 6.0,
        },
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        },
        {
            "id": "kitchen-1",
            "name": "Kitchen",
            "type": "kitchen",
            "floor_number": 1,
            "width": 3.0,
            "length": 4.0,
        },
    ]
    calculated = await calculate_house(
        {
            "floors": 1,
            "occupants": 3,
            "rooms": rooms,
            "electrical": {"supply": {"voltage": 230, "phases": 1}},
        }
    )
    generated = await ScheduleGenerator("LOAD-SCHEDULE").generate(
        _generator_input(
            rooms=rooms,
            electrical=calculated.electrical,
            sanitary=calculated.sanitary,
        )
    )
    snapshot = _load_schedule_snapshot(generated.content)
    expected_ids = [str(row["circuit_id"]) for row in calculated.electrical["circuits"]]
    expected_loads = {
        str(row["circuit_id"]): float(row["connected_load_va"])
        for row in calculated.electrical["circuits"]
    }

    assert snapshot["service_type"].startswith("1PH")
    assert snapshot["main_row_ids"] == expected_ids
    assert snapshot["main_connected_by_id"] == pytest.approx(expected_loads)
    assert snapshot["main_phase_totals"] == {"A": 0.0, "B": 0.0, "C": 0.0}


@pytest.mark.asyncio
async def test_ab_brief_mutation_changes_every_mep_handoff_model() -> None:
    """Different house briefs must produce different source-driven deliverables."""
    raw_rooms_a = [
        {
            "id": "living-1",
            "name": "Living",
            "type": "living_room",
            "floor_number": 1,
            "width": 4.0,
            "length": 5.0,
        },
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.2,
            "length": 2.8,
        },
        {
            "id": "kitchen-1",
            "name": "Kitchen",
            "type": "kitchen",
            "floor_number": 1,
            "width": 3.0,
            "length": 3.5,
        },
    ]
    raw_rooms_b = [
        *raw_rooms_a,
        {
            "id": "bed-1",
            "name": "Bedroom 1",
            "type": "bedroom",
            "floor_number": 2,
            "width": 3.8,
            "length": 4.0,
        },
        {
            "id": "bed-2",
            "name": "Bedroom 2",
            "type": "bedroom",
            "floor_number": 2,
            "width": 3.5,
            "length": 3.8,
        },
        {
            "id": "bath-2",
            "name": "Bathroom 2",
            "type": "bathroom",
            "floor_number": 2,
            "width": 2.4,
            "length": 3.0,
        },
    ]

    def with_room_source(rows: list[dict[str, object]]) -> list[dict[str, object]]:
        return [
            {
                **row,
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": str(row["id"]),
                    "source_field": "width_m,length_m",
                    "source_status": "user_provided",
                },
            }
            for row in rows
        ]

    rooms_a = with_room_source(raw_rooms_a)
    rooms_b = with_room_source(raw_rooms_b)
    calculated_a = await calculate_house(
        {
            "floors": 1,
            "occupants": 2,
            "rooms": rooms_a,
            "electrical": {"supply": {"voltage": 230, "phases": 1}},
        }
    )
    calculated_b = await calculate_house(
        {
            "floors": 2,
            "occupants": 5,
            "rooms": rooms_b,
            "has_solar": True,
            "electrical": {
                "supply": {
                    "voltage": 230,
                    "line_voltage": 400,
                    "phases": 3,
                }
            },
        }
    )
    lineage = {
        "project_id": uuid.uuid4(),
        "spec_id": uuid.uuid4(),
        "design_run_id": uuid.uuid4(),
        "project_name": "A/B mutation house",
        "project_code": "P27G-AB",
        "spec_version": 1,
    }
    input_a = replace(
        _generator_input(
            rooms=rooms_a,
            electrical=calculated_a.electrical,
            sanitary=calculated_a.sanitary,
        ),
        **lineage,
        has_solar=False,
    )
    input_b = replace(
        _generator_input(
            rooms=rooms_b,
            electrical=calculated_b.electrical,
            sanitary=calculated_b.sanitary,
            solar=calculated_b.solar,
            spec_json={
                "solar_intent": "installed",
                "solar_system_type": "on_grid",
                "has_solar": True,
            },
        ),
        **lineage,
        has_solar=True,
    )

    async def generate(input_data: GeneratorInput) -> dict[str, object]:
        return {
            "sld": await SLDGenerator().generate(input_data),
            "load": await ScheduleGenerator("LOAD-SCHEDULE").generate(input_data),
            "pipe": await PipeLayoutGenerator().generate(input_data),
            "lsp": await AutoLISPGenerator().generate(input_data),
        }

    output_a = await generate(input_a)
    output_b = await generate(input_b)
    sld_a = output_a["sld"]
    sld_b = output_b["sld"]
    load_a = output_a["load"]
    load_b = output_b["load"]
    pipe_a = output_a["pipe"]
    pipe_b = output_b["pipe"]
    lsp_a = output_a["lsp"]
    lsp_b = output_b["lsp"]

    assert sld_a.metadata["service_type"].startswith("1ph")
    assert sld_b.metadata["service_type"].startswith("3ph")
    assert sld_b.metadata["circuit_count"] > sld_a.metadata["circuit_count"]
    assert (
        sld_a.metadata["connected_load_va"]
        == calculated_a.electrical["total_connected_va"]
    )
    assert (
        sld_b.metadata["connected_load_va"]
        == calculated_b.electrical["total_connected_va"]
    )
    assert (
        sld_a.metadata["topology_model_hash"] != sld_b.metadata["topology_model_hash"]
    )

    snapshot_a = _load_schedule_snapshot(load_a.content)
    snapshot_b = _load_schedule_snapshot(load_b.content)
    assert snapshot_a["service_type"].startswith("1PH")
    assert snapshot_b["service_type"].startswith("3PH")
    assert load_a.metadata["circuit_ids"] == sld_a.metadata["circuit_ids"]
    assert load_b.metadata["circuit_ids"] == sld_b.metadata["circuit_ids"]
    assert (
        load_a.metadata["connected_load_va"]
        == calculated_a.electrical["total_connected_va"]
    )
    assert (
        load_b.metadata["connected_load_va"]
        == calculated_b.electrical["total_connected_va"]
    )
    assert (
        load_a.metadata["panel_schedule_model_hash"]
        != load_b.metadata["panel_schedule_model_hash"]
    )

    assert pipe_b.metadata["fixture_count"] > pipe_a.metadata["fixture_count"]
    assert (
        pipe_b.metadata["route_segment_count"] > pipe_a.metadata["route_segment_count"]
    )
    assert pipe_a.metadata["route_model_hash"] != pipe_b.metadata["route_model_hash"]
    assert pipe_a.metadata["route_validation"]["is_complete"] is True
    assert pipe_b.metadata["route_validation"]["is_complete"] is True

    assert lsp_a.metadata["floor_count"] == 1
    assert lsp_b.metadata["floor_count"] == 2
    assert lsp_b.metadata["room_count"] > lsp_a.metadata["room_count"]
    for key in ("sld", "load", "pipe", "lsp"):
        assert (
            sha256(output_a[key].content).hexdigest()
            != sha256(output_b[key].content).hexdigest()
        )


@pytest.mark.asyncio
async def test_fixture_schedule_and_pipe_layout_share_exact_fixture_inventory() -> None:
    rooms = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        },
        {
            "id": "bath-2",
            "name": "Bathroom 2",
            "type": "bathroom",
            "floor_number": 2,
            "width": 2.2,
            "length": 2.8,
        },
        {
            "id": "kitchen-1",
            "name": "Kitchen",
            "type": "kitchen",
            "floor_number": 1,
            "width": 3.0,
            "length": 4.0,
        },
    ]
    calculated = await calculate_house({"floors": 2, "occupants": 4, "rooms": rooms})
    generator_input = _generator_input(
        rooms=rooms,
        electrical=calculated.electrical,
        sanitary=calculated.sanitary,
    )
    pipe = await PipeLayoutGenerator().generate(generator_input)
    fixture = await ScheduleGenerator("FIXTURE-SCHEDULE").generate(generator_input)
    fixture_workbook = openpyxl.load_workbook(io.BytesIO(fixture.content))
    hidden_decoy = fixture_workbook.create_sheet("hidden-fixture-decoy")
    hidden_decoy.append(["Fixture ID", "Fixture Type", "Quantity"])
    hidden_decoy.append(["FX-DECOY", "Decoy fixture", 1])
    hidden_decoy.sheet_state = "hidden"
    fixture_buffer = io.BytesIO()
    fixture_workbook.save(fixture_buffer)
    fixture_bytes = fixture_buffer.getvalue()

    rows = _extract_fixture_schedule_rows(fixture_bytes)
    schedule_ids = [row["fixture_id"] for row in rows]
    fixture_names = _extract_fixture_names(fixture_bytes)

    assert schedule_ids == pipe.metadata["fixture_ids"]
    assert sum(row["quantity"] for row in rows) == pipe.metadata["fixture_count"]
    assert all(row["fixture"] and row["fixture"] != row["fixture_id"] for row in rows)
    assert fixture_names == [row["fixture"] for row in rows]
    assert not any(name.startswith("FX-") for name in fixture_names)
    assert "FX-DECOY" not in schedule_ids
    pipe_text = "\n".join(
        page.extract_text() or ""
        for page in pypdf.PdfReader(io.BytesIO(pipe.content)).pages
    )
    assert all(fixture_id in pipe_text for fixture_id in schedule_ids)
    assert all(row["fixture_tag"] in pipe_text for row in rows)
    assert len({row["fixture_tag"] for row in rows}) == len(rows)
    assert pipe.metadata["fixture_ids_by_tag"] == {
        row["fixture_tag"]: row["fixture_id"] for row in rows
    }


@pytest.mark.parametrize("mapping", [
    {"A": "id1", "B": "id1"},
    {"A": "id1", "C": "id2"},
    {"A": "id1"},
])
def test_fixture_identity_map_rejects_collisions_and_visible_row_mismatches(mapping):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Fixture ID", "Fixture Type", "Quantity"])
    sheet.append(["A", "Lavatory", 1])
    sheet.append(["B", "Water Closet", 1])
    metadata = workbook.create_sheet("metadata")
    metadata.sheet_state = "hidden"
    metadata.append(["fixture_ids_by_tag", json.dumps(mapping)])
    buf = io.BytesIO()
    workbook.save(buf)
    with pytest.raises(ValueError, match="fixture"):
        _extract_fixture_schedule_rows(buf.getvalue())


def test_service_phase_detection_requires_an_explicit_phase_token() -> None:
    assert _service_is_three_phase("1PH-230V") is False
    assert _service_is_three_phase("230V 1 phase") is False
    assert _service_is_three_phase("3PH-400V") is True
    assert _service_is_three_phase("400/230V 3PH 4W") is True
    assert _service_is_three_phase("custom", 3) is True


@pytest.mark.asyncio
async def test_sanitary_source_fails_closed_for_missing_or_duplicate_fixture_identity() -> (
    None
):
    rooms = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        },
    ]
    calculated = await calculate_house({"floors": 1, "occupants": 2, "rooms": rooms})
    fixture = dict(calculated.sanitary["fixtures"][0])

    missing_id = dict(fixture)
    missing_id.pop("fixture_id", None)
    with pytest.raises(SanitaryRouteModelError, match="missing fixture_id"):
        build_sanitary_route_model(
            _generator_input(
                rooms=rooms,
                electrical=calculated.electrical,
                sanitary={**calculated.sanitary, "fixtures": [missing_id]},
            )
        )

    missing_type = dict(fixture)
    missing_type.pop("fixture_type", None)
    with pytest.raises(SanitaryRouteModelError, match="missing fixture_type"):
        build_sanitary_route_model(
            _generator_input(
                rooms=rooms,
                electrical=calculated.electrical,
                sanitary={**calculated.sanitary, "fixtures": [missing_type]},
            )
        )

    with pytest.raises(SanitaryRouteModelError, match="duplicate fixture_id"):
        build_sanitary_route_model(
            _generator_input(
                rooms=rooms,
                electrical=calculated.electrical,
                sanitary={**calculated.sanitary, "fixtures": [fixture, dict(fixture)]},
            )
        )

    for invalid_quantity in (0, 2, -1, 1.5, "two", True):
        invalid = {**fixture, "quantity": invalid_quantity}
        with pytest.raises(SanitaryRouteModelError, match="quantity"):
            build_sanitary_route_model(
                _generator_input(
                    rooms=rooms,
                    electrical=calculated.electrical,
                    sanitary={**calculated.sanitary, "fixtures": [invalid]},
                )
            )

    valid_explicit_quantity = {**fixture, "quantity": 1}
    model = build_sanitary_route_model(
        _generator_input(
            rooms=rooms,
            electrical=calculated.electrical,
            sanitary={**calculated.sanitary, "fixtures": [valid_explicit_quantity]},
        )
    )
    assert [item.fixture_id for item in model.fixtures] == [fixture["fixture_id"]]


@pytest.mark.asyncio
async def test_pipe_pdf_preserves_fixture_identity_with_readable_display_id() -> None:
    rooms = [
        {
            "id": "bath-1",
            "name": "Bathroom 1",
            "type": "bathroom",
            "floor_number": 1,
            "width": 2.5,
            "length": 3.0,
        },
    ]
    calculated = await calculate_house({"floors": 1, "occupants": 2, "rooms": rooms})
    fixtures = [dict(item) for item in calculated.sanitary["fixtures"]]
    fixture_id = str(uuid.uuid4())
    fixtures[0]["fixture_id"] = fixture_id
    generated = await PipeLayoutGenerator().generate(
        _generator_input(
            rooms=rooms,
            electrical=calculated.electrical,
            sanitary={**calculated.sanitary, "fixtures": fixtures},
        )
    )
    text = "\n".join(
        page.extract_text() or ""
        for page in pypdf.PdfReader(io.BytesIO(generated.content)).pages
    )

    trace = generated.metadata["sanitary_artifact_trace"]["fixtures"]
    source_fixture = next(item for item in trace if item["fixture_id"] == fixture_id)
    assert fixture_id in generated.metadata["fixture_ids"]
    assert len({item["display_id"] for item in trace}) == len(trace)
    assert source_fixture["display_id"] in text
    assert fixture_id not in text
    assert f'{source_fixture["dfu"]:g} DFU / {source_fixture["wsfu"]:g} WSFU' in text
