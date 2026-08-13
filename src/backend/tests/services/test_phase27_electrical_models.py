"""Phase 27F electrical source-model tests."""

from __future__ import annotations

import uuid

import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_models import (
    ElectricalModelError,
    build_electrical_models,
)


def _input_with_electrical(circuits: list[dict], service_type: str = "1ph-220v") -> GeneratorInput:
    return GeneratorInput(
        project_id=uuid.uuid4(),
        project_name="Phase 27 Electrical House",
        project_code="P27-ELEC",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        calc_results={
            "electrical": {
                "service_type": service_type,
                "panel_id": "LP-1",
                "main_breaker_a": 63,
                "total_demand_w": sum(float(c["power_w"]) for c in circuits) * 0.8,
                "demand_factor": 0.8,
                "circuits": circuits,
            }
        },
        spec_json={"lod_level": 200},
    )


def test_builds_shared_topology_and_panel_schedule_from_calculated_circuits() -> None:
    gen_input = _input_with_electrical([
        {"name": "Lighting", "type": "lighting", "power_w": 600, "current_a": 2.73, "wire_mm2": 1.5, "mcb_a": 10},
        {"name": "Kitchen outlets", "type": "outlet", "power_w": 2400, "current_a": 10.91, "wire_mm2": 2.5, "mcb_a": 16},
    ])

    topology, schedule = build_electrical_models(gen_input)

    assert topology.circuits[0].circuit_id == "C-01"
    assert topology.circuits[0].conductor_count == 3
    assert topology.circuits[0].ground_wire_mm2 == 1.5
    assert topology.circuits[0].wire_label == "2x1.5 mm² + G 1.5 mm²"
    assert topology.circuits[1].description == "Kitchen outlets"
    assert schedule.circuits == topology.circuits
    assert schedule.connected_load_va == 3000
    assert schedule.demand_load_va == 2400
    assert schedule.load_classification["Lighting"] == 600
    assert schedule.load_classification["Receptacle"] == 2400


def test_three_phase_model_has_abc_phase_columns() -> None:
    gen_input = _input_with_electrical(
        [
            {"name": "Main AC", "type": "air_conditioner", "phase": "3ph", "power_w": 9000, "wire_mm2": 4, "mcb_a": 20},
            {"name": "Lighting", "type": "lighting", "power_w": 900, "wire_mm2": 1.5, "mcb_a": 10},
            {"name": "Receptacle", "type": "outlet", "power_w": 1800, "wire_mm2": 2.5, "mcb_a": 16},
        ],
        service_type="3ph-400/230v",
    )

    topology, schedule = build_electrical_models(gen_input)

    assert topology.phase_count == 3
    assert schedule.phase_totals_va["A"] > 0
    assert schedule.phase_totals_va["B"] > 0
    assert schedule.phase_totals_va["C"] > 0
    assert topology.circuits[0].phase == "ABC"
    assert topology.circuits[0].phase_columns == {"A": 3000.0, "B": 3000.0, "C": 3000.0}
    assert topology.circuits[0].conductor_count == 5
    assert topology.circuits[0].ground_wire_mm2 == 4.0
    assert topology.circuits[0].wire_label == "4x4 mm² + G 4 mm²"


def test_refuses_sld_and_load_schedule_without_circuit_source() -> None:
    gen_input = _input_with_electrical([])

    with pytest.raises(ElectricalModelError, match="require electrical circuits"):
        build_electrical_models(gen_input)


def test_calculator_circuit_evidence_is_not_overwritten_by_normalized_ledger() -> None:
    gen_input = _input_with_electrical(
        [
            {
                "circuit_id": "C-01",
                "name": "Kitchen outlets",
                "type": "outlet",
                "power_w": 2280,
                "connected_load_va": 2400,
                "current_a": 10.43,
                "wire_mm2": 4.0,
                "mcb_a": 20,
                "conduit_size_mm": 25,
                "voltage_drop_pct": 1.234,
                "voltage_drop_limit_pct": 3.0,
                "voltage_drop_formula_profile": "IEC-60364-5-52@project/1",
                "power_factor": 0.95,
                "conductor_temperature_c": 35.0,
                "reactance_ohm_per_km": 0.08,
                "source_status": "calculated",
                "source_ref": {
                    "source_table": "bim.calc_results",
                    "formula_id": "electrical.branch-circuit/1",
                },
            }
        ]
    )
    gen_input.calc_results["electrical"]["total_demand_va"] = 1920
    gen_input.house_ledger = {
        "electrical": {
            "panel_id": "LP-1",
            "circuits": [
                {
                    "circuit_id": "C-01",
                    "load_va": 2400,
                    "wire": 2.5,
                    "conduit_size_mm": 20,
                    "source_ref": {
                        "source_id": "C-01",
                        "source_field": "electrical.circuits",
                    },
                }
            ],
        }
    }

    topology, schedule = build_electrical_models(gen_input)

    circuit = topology.circuits[0]
    assert circuit.wire_size_mm2 == 4.0
    assert circuit.conduit_size_mm == 25.0
    assert circuit.voltage_drop_pct == 1.234
    assert circuit.voltage_drop_formula_profile == "IEC-60364-5-52@project/1"
    assert circuit.source_ref["formula_id"] == "electrical.branch-circuit/1"
    assert circuit.source_ref["source_id"] == "C-01"
    assert schedule.circuits == topology.circuits


def test_refuses_source_main_current_that_conflicts_with_phase_demand() -> None:
    gen_input = _input_with_electrical(
        [
            {
                "name": "Main AC",
                "type": "air_conditioner",
                "phase": "3ph",
                "power_w": 9000,
                "wire_mm2": 4,
                "mcb_a": 20,
            }
        ],
        service_type="3ph-400/230v",
    )
    gen_input.calc_results["electrical"]["main_current_a"] = 99.0

    with pytest.raises(ElectricalModelError, match="does not reconcile"):
        build_electrical_models(gen_input)


def test_refuses_calculated_ground_conductor_that_conflicts_with_profile() -> None:
    gen_input = _input_with_electrical(
        [
            {
                "name": "Main AC",
                "type": "air_conditioner",
                "phase": "3ph",
                "power_w": 9000,
                "wire_mm2": 4,
                "ground_wire_mm2": 2.5,
                "mcb_a": 20,
                "source_status": "calculated",
            }
        ],
        service_type="3ph-400/230v",
    )

    with pytest.raises(ElectricalModelError, match="ground conductor does not reconcile"):
        build_electrical_models(gen_input)
