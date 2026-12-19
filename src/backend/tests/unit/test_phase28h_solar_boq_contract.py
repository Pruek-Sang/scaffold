from __future__ import annotations

import io
import hashlib
import importlib.util
import json
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from openpyxl import load_workbook

from app.models.bim_core import Floor, ProjectSpec, Room
from app.services.generators.base import GeneratorInput
from app.services.generators.boq_generator import BOQGenerator
from app.services.cross_artifact_trace import (
    _compare_electrical_to_dxf,
    build_electrical_artifact_trace,
)
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.electrical_symbol_registry import (
    get_electrical_symbol,
    validate_electrical_symbol_registry,
)
from app.services.calculators.orchestrator import calculate_house
from app.services.design_runs import (
    _raise_for_blocking_calculation_errors,
    _require_foundation_basis,
    _resolve_boq_catalog_price,
    _validated_price_snapshot,
)
from app.services.runtime_spec import compile_runtime_house_spec


def _project_spec(spec_json: dict[str, Any]) -> ProjectSpec:
    spec = MagicMock(spec=ProjectSpec)
    spec.id = uuid.uuid4()
    spec.version = 1
    spec.spec_json = spec_json
    return spec


def _room(code: str, room_type: str, *, floor_number: int = 1) -> Room:
    floor = MagicMock(spec=Floor)
    floor.id = uuid.uuid4()
    floor.floor_number = floor_number
    floor.created_at = datetime.now(UTC)

    room = MagicMock(spec=Room)
    room.id = uuid.uuid4()
    room.room_code = code
    room.name = code
    room.name_th = None
    room.room_type = room_type
    room.floor = floor
    room.floor_id = floor.id
    room.area_sqm = 12.0
    room.width_m = 3.0
    room.length_m = 4.0
    return room


def _house_spec(
    *,
    solar_intent: str = "ready",
    solar_system_type: str = "on_grid",
    bathrooms: int = 1,
    has_ev: bool = False,
    phases: int = 1,
    ac_count: int = 1,
    ac_hours_per_day: float = 8.0,
    ev_kwh_per_day: float = 14.0,
    roof_area_m2: float = 40.0,
) -> dict[str, Any]:
    rooms: list[dict[str, Any]] = [
        {
            "id": "living-1",
            "name": "Living Room",
            "type": "living_room",
            "width": 5.0,
            "length": 4.0,
            "floor_number": 1,
        },
        {
            "id": "kitchen-1",
            "name": "Kitchen",
            "type": "kitchen",
            "width": 3.0,
            "length": 3.0,
            "floor_number": 1,
        },
    ]
    rooms.extend(
        {
            "id": f"bathroom-{index}",
            "name": f"Bathroom {index}",
            "type": "bathroom",
            "width": 2.4,
            "length": 2.0,
            "floor_number": 1,
        }
        for index in range(1, bathrooms + 1)
    )
    for index in range(2, ac_count + 1):
        rooms.append(
            {
                "id": f"bedroom-{index}",
                "name": f"Bedroom {index}",
                "type": "bedroom",
                "width": 3.5,
                "length": 4.0,
                "floor_number": 1,
            }
        )
    ac_loads = [
        {
            "id": "AC-LIVING" if index == 1 else f"AC-BEDROOM-{index}",
            "name": "AC Living" if index == 1 else f"AC Bedroom {index}",
            "type": "air_conditioner",
            "room_id": "living-1" if index == 1 else f"bedroom-{index}",
            "power_w": 1800.0,
            "quantity": 1,
            "source": "user",
        }
        for index in range(1, ac_count + 1)
    ]
    target_load_ids = [str(load["id"]) for load in ac_loads]
    return {
        "floors": 1,
        "rooms": rooms,
        "occupants": 4,
        "has_ev": has_ev,
        "has_water_tank": True,
        "solar_intent": solar_intent,
        "solar_system_type": solar_system_type,
        "has_solar": solar_intent == "installed",
        "electrical": {
            "voltage": 230.0,
            "voltage_ll": 400.0 if phases == 3 else 230.0,
            "phases": phases,
            "loads": ac_loads,
        },
        "solar": {
            "target_load_ids": target_load_ids,
            "ac_hours_per_day": {
                load_id: ac_hours_per_day for load_id in target_load_ids
            },
            "ev_kwh_per_day": ev_kwh_per_day if has_ev else 0.0,
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "panel_watt": 550.0,
            "roof_area_m2": roof_area_m2,
        },
        "ev": {"charger_power_kw": 7.0},
        "civil": {"soil_bearing_kpa": 80.0, "slab_thickness_m": 0.15},
    }


@pytest.mark.parametrize(
    ("program", "expected_intent", "expected_has_solar", "assumed"),
    [
        ({}, "ready", False, True),
        ({"has_solar": {"value": True, "source": "user"}}, "installed", True, False),
        ({"has_solar": {"value": False, "source": "user"}}, "none", False, False),
        (
            {"has_solar": {"value": False, "source": "system_default"}},
            "ready",
            False,
            True,
        ),
        (
            {"has_solar": {"value": False, "source": "inferred"}},
            "ready",
            False,
            True,
        ),
    ],
)
def test_runtime_solar_legacy_state_matrix(
    program: dict[str, Any],
    expected_intent: str,
    expected_has_solar: bool,
    assumed: bool,
) -> None:
    runtime = compile_runtime_house_spec(
        _project_spec({"program": program, "site": {}}),
        [_room("R01", "living_room")],
    )

    assert runtime.solar_intent.value == expected_intent
    assert runtime.solar_system_type.value == "on_grid"
    assert runtime.has_solar.value is expected_has_solar
    assert runtime.solar_intent.provenance.is_assumption is assumed
    payload = runtime.to_calculator_payload()
    assert payload["solar_intent"] == expected_intent
    assert payload["solar_system_type"] == "on_grid"


@pytest.mark.asyncio
@pytest.mark.parametrize(("provided", "expected"), [(0.0, 0.0), (None, 14.0), (8.0, 8.0)])
async def test_ev_energy_preserves_explicit_zero_and_missing_default(
    provided: float | None, expected: float,
) -> None:
    from app.api.calculators import house_calculation
    from app.schemas.calculator import HouseSpecRequest

    spec = _house_spec(solar_intent="installed", has_ev=True)
    spec["solar"].update(ac_hours_per_day=8.0, target_load_ids=[])
    if provided is None:
        del spec["solar"]["ev_kwh_per_day"]
    else:
        spec["solar"]["ev_kwh_per_day"] = provided

    direct = await calculate_house(spec)
    response = await house_calculation(HouseSpecRequest.model_validate(spec))
    for result in (direct, response):
        assert result.discipline_results["solar"] == "ok", result.errors
        loads = result.solar["target_loads"]
        assert [row["daily_kwh"] for row in loads if row["type"] == "ev_charger"] == [expected]
        assert result.solar["target_daily_kwh"] == pytest.approx(14.4 + expected)
        assert result.solar["pv_kw"] == pytest.approx((14.4 + expected) / 4)


@pytest.mark.asyncio
@pytest.mark.parametrize("alias", ["id", "load_id", "circuit_id"])
async def test_solar_api_keeps_load_references_and_same_panel_quantity(alias: str) -> None:
    from app.api.calculators import house_calculation
    from app.schemas.calculator import HouseSpecRequest

    spec = _house_spec(solar_intent="installed", ac_count=2)
    first, second = spec["electrical"]["loads"]
    first.pop("id")
    first[alias] = "LIVING-REF"
    second["circuit_id"] = "BED-CIRCUIT"
    spec["solar"].update(
        target_load_ids=["LIVING-REF", "BED-CIRCUIT"],
        ac_hours_per_day={"LIVING-REF": 4, "AC Living": 4, "BED-CIRCUIT": 6},
    )
    direct = await calculate_house(spec)
    api = await house_calculation(HouseSpecRequest.model_validate(spec))
    assert api.solar == direct.solar
    for result in (direct, api):
        assert result.discipline_results["solar"] == "ok", result.errors
        assert result.solar["target_daily_kwh"] == 18
        assert result.solar["panel_count"] == 9
        assert result.civil["solar_roof_load"]["total_dead_kn"] > 0
        assert [i["quantity"] for i in result.boq["items"] if i.get("kind") == "pv_module"] == [9]


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["conflict", "unknown", "ambiguous", "bad_hours"])
async def test_solar_target_errors_block_design_and_installed_quantities(case: str) -> None:
    spec = _house_spec(solar_intent="installed", ac_count=2)
    first, second = spec["electrical"]["loads"]
    first["circuit_id"] = "AC-01"
    if case == "conflict":
        spec["solar"]["ac_hours_per_day"]["AC-01"] = 2
    elif case == "unknown":
        spec["solar"]["target_load_ids"].append("NO-SUCH-LOAD")
    elif case == "ambiguous":
        second["name"] = first["name"]
        spec["solar"]["target_load_ids"] = [first["name"]]
    else:
        spec["solar"]["ac_hours_per_day"]["AC-LIVING"] = "invalid"
    result = await calculate_house(spec)
    with pytest.raises(ValueError, match="solar: NEEDS_ENGINEER_INPUT:"):
        _raise_for_blocking_calculation_errors(result.to_dict())
    assert "panel_count" not in result.solar
    assert not result.civil.get("solar_roof_load")
    assert not any(row.get("system") == "solar_installed" for row in result.boq["items"])


@pytest.mark.asyncio
@pytest.mark.parametrize(("intent", "legacy", "expected"), [
    (None, None, "ready"), (None, False, "none"), (None, True, "installed"),
    ("none", True, "none"), ("installed", False, "installed"), ("ready", True, "ready"),
])
async def test_solar_api_omitted_top_level_respects_explicit_choice(intent, legacy, expected) -> None:
    from app.api.calculators import house_calculation
    from app.schemas.calculator import HouseSpecRequest

    spec = _house_spec()
    del spec["solar_intent"], spec["has_solar"]
    if intent is not None:
        spec["solar"]["intent"] = intent
    if legacy is not None:
        spec["has_solar"] = legacy
    api = await house_calculation(HouseSpecRequest.model_validate(spec))
    assert api.solar["intent"] == expected
    installed = expected == "installed"
    assert api.solar["installed"] is installed
    assert bool(api.civil["solar_roof_load"]) is installed
    assert any(row.get("system") == "solar_installed" for row in api.boq["items"]) is installed


@pytest.mark.asyncio
async def test_solar_api_nested_off_grid_does_not_fall_back_to_grid() -> None:
    from app.api.calculators import house_calculation
    from app.schemas.calculator import HouseSpecRequest

    spec = _house_spec(solar_intent="installed")
    del spec["solar_system_type"]
    spec["solar"]["system_type"] = "off_grid"
    api = await house_calculation(HouseSpecRequest.model_validate(spec))
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: off-grid"):
        _raise_for_blocking_calculation_errors(api.model_dump())
    assert "panel_count" not in api.solar


@pytest.mark.asyncio
@pytest.mark.parametrize("area", [None, 30.0, 41.0])
async def test_solar_api_distinguishes_missing_area_from_explicit_default(area: float | None) -> None:
    from app.api.calculators import house_calculation
    from app.schemas.calculator import HouseSpecRequest

    spec = _house_spec(solar_intent="installed")
    spec["solar"].update(target_load_ids=[], ac_hours_per_day=8)
    if area is None:
        del spec["solar"]["roof_area_m2"]
    else:
        spec["solar"]["roof_area_m2"] = area
    api = await house_calculation(HouseSpecRequest.model_validate(spec))
    if area is None:
        assert api.solar["roof_area_source"] != "explicit"
        with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: confirm solar"):
            _raise_for_blocking_calculation_errors(api.model_dump())
    else:
        assert api.solar["roof_area_source"] == "explicit"
        assert api.solar["available_roof_m2"] == area
        assert api.civil["solar_roof_load"]["total_dead_kn"] > 0


@pytest.mark.asyncio
async def test_zero_ev_and_no_target_energy_require_engineer_input() -> None:
    spec = _house_spec(has_ev=True, ev_kwh_per_day=0.0, ac_hours_per_day=0.0)
    result = await calculate_house(spec)
    assert result.discipline_results["solar"] != "ok"
    assert any(
        error["discipline"] == "solar" and error["error"].startswith("NEEDS_ENGINEER_INPUT:")
        for error in result.errors
    )
    assert "panel_count" not in result.solar


@pytest.mark.asyncio
async def test_installed_solar_uses_actual_ac_and_ev_daily_energy() -> None:
    result = await calculate_house(_house_spec(solar_intent="installed", has_ev=True))

    assert result.discipline_results["solar"] == "ok"
    assert result.solar["target_daily_kwh"] == pytest.approx(28.4)
    assert result.solar["pv_kw"] == pytest.approx(7.1)
    assert result.solar["formula_profile_ids"] == [
        "solar_target_energy_from_circuits@1",
        "solar_pv_size_psh_derate@1",
    ]
    assert {row["load_id"] for row in result.solar["target_loads"]} == {
        "AC-LIVING",
        "EV-CHARGER",
    }


@pytest.mark.asyncio
async def test_ready_solar_reserves_capacity_without_installed_cost_or_roof_load() -> (
    None
):
    result = await calculate_house(_house_spec(solar_intent="ready"))

    assert result.solar["intent"] == "ready"
    assert result.solar["installed"] is False
    assert result.solar["reserved_panel_space"] is True
    assert result.solar["reserved_conduit"] is True
    assert result.civil["solar_roof_load"] == {}
    assert not any(
        item["discipline"] == "electrical" and item.get("system") == "solar_installed"
        for item in result.boq["items"]
    )


@pytest.mark.asyncio
async def test_two_bathrooms_create_two_heater_circuits_and_sanitary_boq() -> None:
    result = await calculate_house(_house_spec(solar_intent="none", bathrooms=2))

    heaters = [
        circuit
        for circuit in result.electrical["circuits"]
        if circuit.get("load_type") == "water_heater"
    ]
    assert len(heaters) == 2
    assert len({circuit["source_room_ids"][0] for circuit in heaters}) == 2
    assert all(
        circuit["ic_ka"] == pytest.approx(6.0)
        for circuit in result.electrical["circuits"]
    )
    assert all(
        circuit["source_ref"]["interrupting_capacity_profile"]
        == "branch_interrupting_capacity_ka"
        for circuit in result.electrical["circuits"]
    )
    assert any(item["discipline"] == "sanitary" for item in result.boq["items"])
    assert not any(
        item.get("system", "").startswith("solar") for item in result.boq["items"]
    )


@pytest.mark.asyncio
async def test_solar_never_reduces_house_connected_or_demand_load() -> None:
    installed = await calculate_house(
        _house_spec(solar_intent="installed", has_ev=True)
    )
    none = await calculate_house(_house_spec(solar_intent="none", has_ev=True))

    assert (
        installed.electrical["total_connected_w"]
        == none.electrical["total_connected_w"]
    )
    assert installed.electrical["total_demand_w"] == none.electrical["total_demand_w"]
    assert installed.electrical["main_breaker_a"] == none.electrical["main_breaker_a"]


@pytest.mark.asyncio
async def test_off_grid_missing_autonomy_fails_closed() -> None:
    result = await calculate_house(
        _house_spec(solar_intent="installed", solar_system_type="off_grid")
    )

    solar_error = next(
        error["error"] for error in result.errors if error["discipline"] == "solar"
    )
    assert solar_error.startswith("NEEDS_ENGINEER_INPUT:")


def test_design_run_rejects_engineer_input_blockers_before_artifacts() -> None:
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT"):
        _raise_for_blocking_calculation_errors(
            {
                "errors": [
                    {
                        "discipline": "solar",
                        "error": (
                            "NEEDS_ENGINEER_INPUT: off-grid Solar requires "
                            "autonomy_hours"
                        ),
                    }
                ]
            }
        )


def _phase28h_generator_input(
    spec: dict[str, Any],
    calculated: Any,
    *,
    export_id: uuid.UUID,
) -> GeneratorInput:
    return GeneratorInput(
        project_id=uuid.UUID("10000000-0000-0000-0000-000000000028"),
        spec_id=uuid.UUID("20000000-0000-0000-0000-000000000028"),
        project_name="Phase 28H Variation House",
        project_code="P28H-MATRIX",
        design_run_id=uuid.UUID("30000000-0000-0000-0000-000000000028"),
        export_id=export_id,
        spec_version=1,
        rooms=list(spec["rooms"]),
        calc_results=calculated.to_dict(),
        has_solar=spec.get("solar_intent") == "installed",
        has_ev=bool(spec.get("has_ev")),
        spec_json=spec,
    )


def _phase28h_semantic_payload(
    spec: dict[str, Any],
    calculated: Any,
    *,
    export_id: uuid.UUID,
) -> dict[str, Any]:
    topology, panel = build_electrical_models(
        _phase28h_generator_input(spec, calculated, export_id=export_id)
    )
    boq_rows = sorted(
        (
            {
                "catalog_code": row["catalog_code"],
                "discipline": row["discipline"],
                "kind": row["kind"],
                "quantity": row["quantity"],
                "system": row.get("system"),
                "unit": row["unit"],
            }
            for row in calculated.boq["items"]
        ),
        key=lambda row: (
            str(row["discipline"]),
            str(row["catalog_code"]),
            str(row["kind"]),
        ),
    )
    return {
        "electrical": build_electrical_artifact_trace(topology, panel),
        "solar": {
            key: calculated.solar.get(key)
            for key in (
                "intent",
                "system_type",
                "installed",
                "calculation_status",
                "target_daily_kwh",
                "pv_kw",
                "panel_count",
                "inverter",
                "roof_area",
            )
        },
        "boq": boq_rows,
    }


def _semantic_sha256(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


@pytest.mark.asyncio
async def test_phase28h_variation_matrix_a_to_g_is_source_driven() -> None:
    # A: omitted Solar must materialize as preliminary ready/on-grid provision.
    runtime_a = compile_runtime_house_spec(
        _project_spec({"program": {}, "site": {}}),
        # The default cooling policy now obtains its solar target from bedrooms.
        [_room("Living A", "living_room"), _room("Bathroom A", "bathroom"), _room("Bedroom A", "bedroom")],
    )
    spec_a = runtime_a.to_calculator_payload()
    result_a = await calculate_house(spec_a)
    topology_a, _ = build_electrical_models(
        _phase28h_generator_input(spec_a, result_a, export_id=uuid.uuid4())
    )
    types_a = {device.semantic_type for device in topology_a.devices}
    assert runtime_a.solar_intent.provenance.is_assumption is True
    assert (result_a.solar["intent"], result_a.solar["system_type"]) == (
        "ready",
        "on_grid",
    )
    assert (
        sum(
            circuit["type"] == "water_heater"
            for circuit in result_a.electrical["circuits"]
        )
        == 1
    )
    assert (
        sum(circuit["type"] == "pump" for circuit in result_a.electrical["circuits"])
        == 1
    )
    assert "future_connection" in types_a
    assert not {"pv_array", "inverter"} & types_a

    # B: explicit none removes every Solar device and BOQ row, while bathroom
    # count still drives one heater circuit per room.
    spec_b = _house_spec(solar_intent="none", bathrooms=2)
    result_b = await calculate_house(spec_b)
    topology_b, _ = build_electrical_models(
        _phase28h_generator_input(spec_b, result_b, export_id=uuid.uuid4())
    )
    assert (
        sum(
            circuit["type"] == "water_heater"
            for circuit in result_b.electrical["circuits"]
        )
        == 2
    )
    assert not {
        "future_connection",
        "pv_array",
        "inverter",
    } & {device.semantic_type for device in topology_b.devices}
    assert not any(
        str(row.get("system", "")).startswith("solar") for row in result_b.boq["items"]
    )

    # C/D: real AC circuit-hours and EV energy must resize the same on-grid
    # system and propagate into panel, inverter and BOQ semantic hashes.
    spec_c = _house_spec(
        solar_intent="installed",
        phases=3,
        ac_count=3,
        ac_hours_per_day=8.0,
        has_ev=True,
        ev_kwh_per_day=14.0,
        bathrooms=3,
        roof_area_m2=80.0,
    )
    spec_d = _house_spec(
        solar_intent="installed",
        phases=3,
        ac_count=3,
        ac_hours_per_day=5.0,
        has_ev=True,
        ev_kwh_per_day=8.0,
        bathrooms=3,
        roof_area_m2=55.0,
    )
    result_c = await calculate_house(spec_c)
    result_d = await calculate_house(spec_d)
    semantic_c = _phase28h_semantic_payload(spec_c, result_c, export_id=uuid.uuid4())
    semantic_d = _phase28h_semantic_payload(spec_d, result_d, export_id=uuid.uuid4())
    assert result_c.electrical["phase_count"] == 3
    assert (
        sum(
            circuit["type"] == "air_conditioner"
            for circuit in result_c.electrical["circuits"]
        )
        == 3
    )
    assert any(
        circuit["type"] == "ev_charger" for circuit in result_c.electrical["circuits"]
    )
    assert (
        sum(
            circuit["type"] == "water_heater"
            for circuit in result_c.electrical["circuits"]
        )
        == 3
    )
    assert result_c.solar["target_daily_kwh"] > result_d.solar["target_daily_kwh"]
    assert result_c.solar["pv_kw"] > result_d.solar["pv_kw"]
    assert result_c.solar["panel_count"] > result_d.solar["panel_count"]
    assert (
        result_c.solar["inverter"]["inverter_kw"]
        > result_d.solar["inverter"]["inverter_kw"]
    )
    assert _semantic_sha256(semantic_c) != _semantic_sha256(semantic_d)

    pv_c = next(row for row in result_c.boq["items"] if row["kind"] == "pv_module")
    pv_d = next(row for row in result_d.boq["items"] if row["kind"] == "pv_module")
    assert pv_c["quantity"] == result_c.solar["panel_count"]
    assert pv_d["quantity"] == result_d.solar["panel_count"]
    assert pv_c["quantity"] != pv_d["quantity"]

    # E: incomplete off-grid input must stop before artifact acceptance.
    result_e = await calculate_house(
        _house_spec(solar_intent="installed", solar_system_type="off_grid")
    )
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT"):
        _raise_for_blocking_calculation_errors(result_e.to_dict())

    # F: legacy explicit false remains none and still completes Run Design.
    runtime_f = compile_runtime_house_spec(
        _project_spec(
            {
                "program": {
                    "has_solar": {"value": False, "source": "user"},
                },
                "site": {},
            }
        ),
        [_room("Living F", "living_room"), _room("Bathroom F", "bathroom")],
    )
    spec_f = runtime_f.to_calculator_payload()
    result_f = await calculate_house(spec_f)
    _raise_for_blocking_calculation_errors(result_f.to_dict())
    assert runtime_f.solar_intent.value == "none"
    assert result_f.solar["intent"] == "none"

    # G: export identity is intentionally non-semantic. Repeated source input
    # must preserve every model/quantity hash while allowing a fresh export ID.
    result_g = await calculate_house(spec_c)
    export_c = uuid.uuid4()
    export_g = uuid.uuid4()
    assert export_c != export_g
    semantic_g = _phase28h_semantic_payload(spec_c, result_g, export_id=export_g)
    semantic_c_repeat = _phase28h_semantic_payload(spec_c, result_c, export_id=export_c)
    assert semantic_c_repeat == semantic_g
    assert _semantic_sha256(semantic_c_repeat) == _semantic_sha256(semantic_g)


@pytest.mark.asyncio
async def test_boq_calculation_rows_have_truth_lineage() -> None:
    result = await calculate_house(
        _house_spec(solar_intent="installed", bathrooms=2, has_ev=True)
    )

    assert result.boq["items"]
    for item in result.boq["items"]:
        assert item["discipline"] in {
            "architecture",
            "civil",
            "electrical",
            "sanitary",
        }
        assert item["catalog_code"]
        assert item["quantity"] > 0
        assert item["unit"]
        assert item["quantity_source_refs"]
        assert item["source_status"] in {"calculated", "derived_preliminary"}

    solar_and_ev = [
        item
        for item in result.boq["items"]
        if item.get("system") in {"solar_installed", "ev"}
    ]
    assert solar_and_ev
    assert {item["discipline"] for item in solar_and_ev} == {"electrical"}


def _priced_boq_item(
    *,
    discipline: str = "electrical",
    description: str = "Branch circuit breaker",
    quantity: float = 2.0,
    unit_price: float = 1250.0,
    system: str | None = None,
) -> dict[str, Any]:
    source_id = uuid.uuid4()
    item: dict[str, Any] = {
        "item_id": str(uuid.uuid4()),
        "discipline": discipline,
        "section": "branch_protection",
        "description": description,
        "quantity": quantity,
        "unit": "ea",
        "unit_price_thb": unit_price,
        "total_price_thb": quantity * unit_price,
        "source_table": "calc_results",
        "source_id": str(source_id),
        "quantity_evidence_id": f"QTY-{source_id}",
        "quantity_source_status": "calculated",
        "price_snapshot": {
            "price_source_status": "PROVISIONAL",
            "unit_price": unit_price,
            "currency": "THB",
            "source_meta": {
                "supplier": "Test Supplier",
                "source_url": "https://example.com/catalog/item",
                "captured_date": "2026-08-14",
                "region": "TH",
                "vat_basis": "VAT_INCLUDED",
                "status": "PROVISIONAL",
            },
        },
    }
    if system is not None:
        item["system"] = system
    return item


def _boq_generator_input(items: list[dict[str, Any]]) -> GeneratorInput:
    return GeneratorInput(
        project_id=uuid.uuid4(),
        spec_id=uuid.uuid4(),
        project_name="Phase 28H Truth House",
        project_code="P28H-BOQ",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        boq_items=items,
        spec_json={"lod_level": 300},
    )


async def _electrical_generator_input(
    *,
    solar_intent: str,
    bathrooms: int = 1,
    has_ev: bool = False,
) -> GeneratorInput:
    spec = _house_spec(
        solar_intent=solar_intent,
        bathrooms=bathrooms,
        has_ev=has_ev,
    )
    calculated = await calculate_house(spec)
    assert calculated.discipline_results["electrical"] == "ok"
    assert calculated.discipline_results["solar"] == "ok"
    return GeneratorInput(
        project_id=uuid.uuid4(),
        spec_id=uuid.uuid4(),
        project_name="Phase 28H Electrical Truth House",
        project_code="P28H-ELEC",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        rooms=list(spec["rooms"]),
        calc_results=calculated.to_dict(),
        has_solar=solar_intent == "installed",
        has_ev=has_ev,
        spec_json=spec,
    )


def test_electrical_symbol_registry_has_unique_ports_and_blocks() -> None:
    assert validate_electrical_symbol_registry() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("solar_intent", "required_types", "forbidden_types"),
    [
        ("ready", {"future_connection"}, {"pv_array", "inverter"}),
        (
            "installed",
            {"pv_array", "inverter", "dc_isolator", "ac_isolator", "pv_protection"},
            {"future_connection"},
        ),
        ("none", set(), {"future_connection", "pv_array", "inverter"}),
    ],
)
async def test_sld_topology_changes_with_structured_solar_state(
    solar_intent: str,
    required_types: set[str],
    forbidden_types: set[str],
) -> None:
    topology, _panel = build_electrical_models(
        await _electrical_generator_input(solar_intent=solar_intent, has_ev=True)
    )
    semantic_types = {device.semantic_type for device in topology.devices}

    assert required_types <= semantic_types
    assert not (forbidden_types & semantic_types)
    if solar_intent == "ready":
        future = next(
            connection
            for connection in topology.connections
            if connection.connection_id == "EDGE-PV-FUTURE"
        )
        assert future.line_style == "dashed"

    devices = {device.device_id: device for device in topology.devices}
    for connection in topology.connections:
        source_ports = {
            port.name
            for port in get_electrical_symbol(
                devices[connection.from_device_id].semantic_type
            ).ports
        }
        target_ports = {
            port.name
            for port in get_electrical_symbol(
                devices[connection.to_device_id].semantic_type
            ).ports
        }
        assert connection.from_port in source_ports
        assert connection.to_port in target_ports


@pytest.mark.asyncio
async def test_sld_circuit_devices_hold_every_exact_calculation_field() -> None:
    topology, _panel = build_electrical_models(
        await _electrical_generator_input(
            solar_intent="installed",
            bathrooms=3,
            has_ev=True,
        )
    )
    devices = {device.device_id: device for device in topology.devices}

    for circuit in topology.circuits:
        exact = asdict(circuit)
        assert devices[f"BREAKER-{circuit.circuit_id}"].attributes == exact
        assert devices[f"LOAD-{circuit.circuit_id}"].attributes == exact


@pytest.mark.asyncio
async def test_electrical_dxf_parity_rejects_single_field_tamper() -> None:
    topology, panel = build_electrical_models(
        await _electrical_generator_input(
            solar_intent="installed",
            bathrooms=2,
            has_ev=True,
        )
    )
    trace = build_electrical_artifact_trace(topology, panel)
    rows: list[dict[str, Any]] = []
    for circuit in topology.circuits:
        row = asdict(circuit)
        row["source_ref"] = {
            **dict(row["source_ref"]),
            "source_model_hash": trace["topology_model_hash"],
        }
        rows.append(row)
    rows.extend(
        {
            "topology_device_id": device.device_id,
            "semantic_type": device.semantic_type,
            "source_ref": {"source_model_hash": trace["topology_model_hash"]},
        }
        for device in topology.devices
        if device.device_id.startswith("PV-")
    )

    clean_errors: list[str] = []
    clean_checks: list[dict[str, Any]] = []
    _compare_electrical_to_dxf(
        trace,
        {"composition": {"devices": rows}},
        clean_errors,
        clean_checks,
    )
    assert clean_errors == []
    assert all(check["pass"] for check in clean_checks)

    rows[0] = {**rows[0], "conduit_label": "TAMPERED-CONDUIT"}
    tampered_errors: list[str] = []
    tampered_checks: list[dict[str, Any]] = []
    _compare_electrical_to_dxf(
        trace,
        {"composition": {"devices": rows}},
        tampered_errors,
        tampered_checks,
    )
    assert tampered_errors == [
        "DXF electrical entities differ from the shared circuit trace"
    ]
    assert tampered_checks[0]["mismatch_ids"] == [topology.circuits[0].circuit_id]


@pytest.mark.asyncio
async def test_boq_renderer_uses_amount_column_formulas_and_truth_metadata() -> None:
    result = await BOQGenerator("BOQ-ELEC").generate(
        _boq_generator_input([_priced_boq_item()])
    )

    workbook = load_workbook(io.BytesIO(result.content), data_only=False)
    sheet = workbook["BOQ-ELEC"]
    data_row = next(
        row
        for row in range(1, sheet.max_row + 1)
        if sheet.cell(row, 2).value == "Branch circuit breaker"
    )
    assert sheet.cell(data_row, 8).value == f"=ROUND(E{data_row}*G{data_row},2)"
    total_row = next(
        row
        for row in range(1, sheet.max_row + 1)
        if sheet.cell(row, 7).value == "Grand Total (THB / Baht)"
    )
    assert str(sheet.cell(total_row, 8).value).startswith("=SUM(H")
    assert result.metadata["boq_truth_status"] == "PASS"
    assert result.metadata["grand_total_thb"] == pytest.approx(2500.0)
    metadata = {
        str(key): value
        for key, value in workbook["metadata"].iter_rows(values_only=True)
        if key
    }
    assert metadata["boq_truth_schema"] == "scaffold.boq.truth.v1"
    truth_row = json.loads(metadata["boq_truth_payload_json"])[0]
    assert truth_row["discipline"] == "electrical"
    assert truth_row["quantity_trace"] == sheet.cell(data_row, 11).value
    assert truth_row["quantity_evidence_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("project_wide", [False, True])
async def test_boq_renderer_reports_quantity_trace_scope_from_frozen_run(project_wide: bool) -> None:
    item = _priced_boq_item(description="Cable C-10", quantity=1.0)
    room_id = str(uuid.uuid4())
    item["quantity_trace"] = {room_id: 1.0}
    if project_wide:
        item["price_snapshot"]["trace_scope"] = "project_wide"
    result = await BOQGenerator("BOQ-ELEC").generate(_boq_generator_input([item]))

    with io.BytesIO(result.content) as content:
        book = load_workbook(content, data_only=True)
        try:
            (row,) = [r for r in book["BOQ-ELEC"].values if r[1] == "Cable C-10"]
            trace_payload = dict(book["metadata"].values)["boq_truth_payload_json"]
            (truth,) = json.loads(trace_payload)
            expected = (f"ระดับโครงการ | PROJECT-WIDE · {item['quantity_evidence_id']}"
                        if project_wide else f"{room_id}: 1.00")
            assert row[10] == truth["quantity_trace"] == expected
            assert row[7] == item["total_price_thb"]
        finally:
            book.close()


@pytest.mark.asyncio
async def test_boq_renderer_rounds_half_satang_consistently() -> None:
    item = _priced_boq_item(quantity=1.0, unit_price=100.005)
    generator_input = _boq_generator_input([item])
    result = await BOQGenerator("BOQ-ELEC").generate(generator_input)

    workbook = load_workbook(io.BytesIO(result.content), data_only=True)
    metadata = {
        str(key): value
        for key, value in workbook["metadata"].iter_rows(values_only=True)
        if key
    }
    truth_row = json.loads(metadata["boq_truth_payload_json"])[0]

    assert truth_row["total_price_thb"] == 100.01
    assert metadata["boq_truth_independent_total_thb"] == 100.01
    assert result.metadata["grand_total_thb"] == 100.01

    evidence = _load_boq_truth_oracle()(
        document_code="BOQ-ELEC",
        workbook_body=result.content,
        recalculated_body=None,
        export_metadata=result.metadata,
        project_id=str(generator_input.project_id),
        spec_id=str(generator_input.spec_id),
        design_run_id=str(generator_input.design_run_id),
        export_id=str(generator_input.export_id),
        sha256=hashlib.sha256(result.content).hexdigest(),
        require_recalculated=False,
    )
    assert evidence["verdict"] == "PASS", evidence["failure_reasons"]


@pytest.mark.asyncio
async def test_boq_truth_hash_is_independent_of_database_row_order() -> None:
    first = _priced_boq_item(description="Main breaker", unit_price=2500.0)
    second = _priced_boq_item(description="Conduit", unit_price=1250.0)
    second["section"] = "conduit"
    third = _priced_boq_item(description="Branch breaker", unit_price=1000.0)
    forward_input = _boq_generator_input([first, second, third])
    reversed_input = _boq_generator_input([second, third, first])

    forward = await BOQGenerator("BOQ-ELEC").generate(forward_input)
    reversed_rows = await BOQGenerator("BOQ-ELEC").generate(reversed_input)

    assert (
        forward.metadata["boq_truth_hash"] == reversed_rows.metadata["boq_truth_hash"]
    )
    oracle = _load_boq_truth_oracle()
    for generator_input, result in (
        (forward_input, forward),
        (reversed_input, reversed_rows),
    ):
        evidence = oracle(
            document_code="BOQ-ELEC",
            workbook_body=result.content,
            recalculated_body=None,
            export_metadata=result.metadata,
            project_id=str(generator_input.project_id),
            spec_id=str(generator_input.spec_id),
            design_run_id=str(generator_input.design_run_id),
            export_id=str(generator_input.export_id),
            sha256=hashlib.sha256(result.content).hexdigest(),
            require_recalculated=False,
        )
        assert evidence["verdict"] == "PASS", evidence["failure_reasons"]
        workbook = load_workbook(io.BytesIO(result.content), data_only=True)
        headings = [
            row[0] for row in workbook["BOQ-ELEC"].iter_rows(values_only=True)
            if isinstance(row[0], str) and row[0].startswith("--- ")
        ]
        assert headings == [
            f"--- {section} ---" for section in dict.fromkeys(
                row["section"] for row in generator_input.boq_items
            )
        ]


def _load_boq_truth_oracle() -> Any:
    module_path = (
        Path(__file__).resolve().parents[4]
        / "scratch"
        / "post_test_oracles"
        / "__init__.py"
    )
    spec = importlib.util.spec_from_file_location("phase28h_boq_oracle", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run_boq_truth_oracle


@pytest.mark.asyncio
async def test_boq_oracle_accepts_clean_formula_and_truth_payload() -> None:
    generator_input = _boq_generator_input([_priced_boq_item()])
    result = await BOQGenerator("BOQ-ELEC").generate(generator_input)
    oracle = _load_boq_truth_oracle()
    evidence = oracle(
        document_code="BOQ-ELEC",
        workbook_body=result.content,
        recalculated_body=None,
        export_metadata=result.metadata,
        project_id=str(generator_input.project_id),
        spec_id=str(generator_input.spec_id),
        design_run_id=str(generator_input.design_run_id),
        export_id=str(generator_input.export_id),
        sha256=hashlib.sha256(result.content).hexdigest(),
        require_recalculated=False,
    )
    assert evidence["verdict"] == "PASS", evidence["failure_reasons"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tamper",
    ["discipline", "price", "amount_formula", "trace_formula", "cached_total"],
)
async def test_boq_oracle_rejects_workbook_tamper(tamper: str) -> None:
    generator_input = _boq_generator_input([_priced_boq_item()])
    result = await BOQGenerator("BOQ-ELEC").generate(generator_input)
    workbook = load_workbook(io.BytesIO(result.content), data_only=False)
    sheet = workbook["BOQ-ELEC"]
    data_row = next(
        row
        for row in range(1, sheet.max_row + 1)
        if sheet.cell(row, 2).value == "Branch circuit breaker"
    )
    total_row = next(
        row
        for row in range(1, sheet.max_row + 1)
        if sheet.cell(row, 7).value == "Grand Total (THB / Baht)"
    )
    recalculated_body: bytes | None = None
    require_recalculated = False
    if tamper == "discipline":
        sheet.cell(data_row, 3).value = "sanitary"
    elif tamper == "price":
        sheet.cell(data_row, 7).value = 9999.0
    elif tamper == "amount_formula":
        sheet.cell(data_row, 8).value = f"=E{data_row}*K{data_row}"
    elif tamper == "trace_formula":
        sheet.cell(data_row, 8).value = f"=K{data_row}"
    else:
        sheet.cell(data_row, 8).value = 1.0
        sheet.cell(total_row, 8).value = 1.0
        require_recalculated = True

    output = io.BytesIO()
    workbook.save(output)
    tampered_body = output.getvalue()
    if tamper == "cached_total":
        recalculated_body = tampered_body

    oracle = _load_boq_truth_oracle()
    evidence = oracle(
        document_code="BOQ-ELEC",
        workbook_body=(result.content if tamper == "cached_total" else tampered_body),
        recalculated_body=recalculated_body,
        export_metadata=result.metadata,
        project_id=str(generator_input.project_id),
        spec_id=str(generator_input.spec_id),
        design_run_id=str(generator_input.design_run_id),
        export_id=str(generator_input.export_id),
        sha256=hashlib.sha256(
            result.content if tamper == "cached_total" else tampered_body
        ).hexdigest(),
        require_recalculated=require_recalculated,
    )
    assert evidence["verdict"] == "FAIL"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mutation", "error_pattern"),
    [
        ({"discipline": "sanitary", "system": "solar_installed"}, "Solar/EV"),
        ({"unit_price_thb": 0.0, "total_price_thb": 0.0}, "price"),
        ({"price_snapshot": {}}, "price snapshot"),
        ({"quantity": 0.0, "total_price_thb": 0.0}, "quantity"),
        ({"total_price_thb": 999.0}, "Amount"),
        ({"quantity_evidence_id": None, "source_table": None}, "quantity evidence"),
    ],
)
async def test_boq_truth_gate_rejects_tampered_rows(
    mutation: dict[str, Any],
    error_pattern: str,
) -> None:
    item = _priced_boq_item(
        discipline=str(mutation.get("discipline", "electrical")),
        system=mutation.get("system"),
    )
    item.update(mutation)
    doc_code = "BOQ-SAN" if item["discipline"] == "sanitary" else "BOQ-ELEC"

    with pytest.raises(ValueError, match=error_pattern):
        await BOQGenerator(doc_code).generate(_boq_generator_input([item]))


@pytest.mark.asyncio
async def test_boq_truth_gate_rejects_missing_document_rows() -> None:
    with pytest.raises(ValueError, match="has no persisted rows"):
        await BOQGenerator("BOQ-SAN").generate(
            _boq_generator_input([_priced_boq_item()])
        )


def test_price_snapshot_requires_complete_provenance() -> None:
    lookup = {
        "unit_price": 1250.0,
        "currency": "THB",
        "snapshot": {
            "source_meta": {
                "supplier": "Supplier",
                "source_url": "https://example.com/item",
                "captured_date": "2026-08-14",
                "region": "TH-CENTRAL",
                "vat_basis": "VAT_INCLUDED",
                "status": "PROVISIONAL",
            }
        },
    }
    unit_price, snapshot = _validated_price_snapshot(
        price_lookup=lookup,
        item_name="Branch breaker",
    )
    assert unit_price == 1250.0
    assert snapshot["price_source_status"] == "PROVISIONAL"

    tampered = dict(lookup)
    tampered["snapshot"] = {"source_meta": {"supplier": "Supplier"}}
    with pytest.raises(ValueError, match="missing"):
        _validated_price_snapshot(
            price_lookup=tampered,
            item_name="Branch breaker",
        )


@pytest.mark.parametrize("case", [
    "boolean", "malformed", "different_price", "different_currency", "blank_source", "bad_date",
])
def test_rf05_price_rejects_inconsistent_frozen_rows(case: str) -> None:
    meta = dict(supplier="Source", source_url="https://example.org/item", captured_date="2026-08-14",
                region="TH-CENTRAL", vat_basis="VAT_INCLUDED", status="PROVISIONAL")
    row = {"unit_price": 270.0, "currency": "THB"}
    snapshot = {**row, "source_meta": meta}
    if case == "boolean":
        row["unit_price"] = snapshot["unit_price"] = True
    elif case == "malformed":
        row["unit_price"] = "not-priced"
    elif case == "different_price":
        snapshot["unit_price"] = 270.01
    elif case == "different_currency":
        snapshot["currency"] = "USD"
    elif case == "blank_source":
        meta["source_url"] = "  "
    else:
        meta["captured_date"] = "2026-02-30"
    with pytest.raises(ValueError, match="NO_PRICE_SOURCE:"):
        _validated_price_snapshot(price_lookup={**row, "snapshot": snapshot}, item_name="LP-1")


@pytest.mark.asyncio
async def test_catalog_price_resolution_is_exact_and_fail_closed() -> None:
    db = AsyncMock()
    price_book_id = uuid.uuid4()
    catalog = MagicMock()
    catalog.id = uuid.uuid4()
    catalog.unit = "each"
    entry = {
        "item": "Branch breaker",
        "discipline": "electrical",
        "kind": "branch_breaker",
        "catalog_code": "ELEC-MCB-1P-20A",
        "unit": "each",
    }
    lookup = {
        "unit_price": 270.0,
        "currency": "THB",
        "snapshot": {
            "source_meta": {
                "supplier": "Supplier",
                "source_url": "https://example.com/item",
                "captured_date": "2026-08-14",
                "region": "TH-CENTRAL",
                "vat_basis": "VAT_INCLUDED",
                "status": "PROVISIONAL",
            }
        },
    }
    with (
        patch(
            "app.services.design_runs._find_catalog_entry",
            new_callable=AsyncMock,
            return_value=catalog,
        ) as find_catalog,
        patch(
            "app.services.design_runs._find_price",
            new_callable=AsyncMock,
            return_value=lookup,
        ),
    ):
        resolved, unit_price, snapshot = await _resolve_boq_catalog_price(
            db,
            boq_entry=entry,
            price_book_id=price_book_id,
        )
    assert resolved is catalog
    assert unit_price == 270.0
    assert snapshot["price_source_status"] == "PROVISIONAL"
    find_catalog.assert_awaited_once_with(
        db,
        discipline="electrical",
        kind="branch_breaker",
        code_hint="ELEC-MCB-1P-20A",
    )

    with patch(
        "app.services.design_runs._find_catalog_entry",
        new_callable=AsyncMock,
        return_value=None,
    ):
        with pytest.raises(ValueError, match="NEEDS_CATALOG_SOURCE"):
            await _resolve_boq_catalog_price(
                db,
                boq_entry=entry,
                price_book_id=price_book_id,
            )


def test_phase28h_catalog_covers_authoritative_calculator_codes() -> None:
    migration_path = (
        Path(__file__).resolve().parents[3]
        / "database"
        / "migrations"
        / "versions"
        / "029_phase28h_provisional_catalog.py"
    )
    spec = importlib.util.spec_from_file_location("phase28h_catalog", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    items = module._catalog_items()
    by_code = {item["code"]: item for item in items}
    required_codes = {
        "ARCH-FLOOR-FINISH-GENERIC",
        "CIV-CONCRETE-FLOOR-SLAB",
        "ELEC-MDB-RESIDENTIAL",
        "ELEC-AC-UNIT",
        "ELEC-WATER-HEATER",
        "ELEC-WATER-PUMP",
        "ELEC-EV-CHARGER",
        "SAN-FIXTURE-WATER_CLOSET",
        "SAN-FIXTURE-LAVATORY",
        "SAN-FIXTURE-SHOWER",
        "SAN-FIXTURE-FLOOR_DRAIN",
        "SAN-FIXTURE-KITCHEN_SINK",
        "ARCH-DOOR-GENERIC",
        "ARCH-WINDOW-GENERIC",
        "ELEC-SOLAR-PV-MODULE",
        "ELEC-SOLAR-INVERTER-ON-GRID",
        "ELEC-SOLAR-PROTECTION-SET",
        "ELEC-SOLAR-MOUNTING-SET",
        "ELEC-MCB-1P-20A",
        "ELEC-MCB-3P-20A",
        "ELEC-CABLE-THW-2.5MM2",
        "ELEC-CONDUIT-PVC-20MM",
    }
    assert required_codes <= by_code.keys()
    for item in items:
        assert item["unit_price"] > 0
        assert item["source_meta"]["status"] == "PROVISIONAL"
        for field in (
            "supplier",
            "source_url",
            "captured_date",
            "region",
            "vat_basis",
        ):
            assert item["source_meta"][field]


@pytest.mark.asyncio
@pytest.mark.parametrize("explicit, expected", [(None, 55.0), (41.0, 41.0)])
async def test_installed_solar_civil_uses_same_run_roof(explicit, expected) -> None:
    spec = _house_spec(solar_intent="installed", has_ev=True)
    spec["solar"]["roof_area_m2"] = explicit
    spec["architecture_geometry"] = {"floors": [{"id": "F1"}], "ancillary_geometry": {"roof_planes": [
        {"solved_geometry": {"surface_area_m2": 25.0}},
        {"properties": {"open_sided_canopy": True, "solved_geometry": {"surface_area_m2": 45.0}}},
        {"properties": {"solved_geometry": {"surface_area_m2": 30.0}}},
    ]}}
    result = await calculate_house(spec)
    assert result.solar["available_roof_m2"] == expected, result.errors
    assert result.discipline_results["civil"] == "ok", result.errors
    from app.services.calculators.orchestrator import _calc_civil
    copy = dict(spec, solar=dict(spec["solar"], roof_area_m2=expected))
    check = _calc_civil(copy, result)["solar_roof_load"]
    load = result.civil["solar_roof_load"]
    assert load["total_dead_kn"] > 0 and all(load[key] == value for key, value in check.items())
    if explicit is None:
        assert load["roof_area_source"] == "roof_planes" and load["roof_area_m2"] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [0, -5, float("nan"), float("inf"), "unknown"])
async def test_invalid_explicit_roof_is_not_a_default(invalid) -> None:
    spec = _house_spec(solar_intent="installed", has_ev=True, roof_area_m2=invalid)
    result = await calculate_house(spec)
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: invalid solar"):
        _raise_for_blocking_calculation_errors(result.to_dict())


def test_failed_civil_cannot_mask_input_error_with_column_key_error() -> None:
    for civil in [None, {}, {"footing": {"id": 1}}]:
        with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: civil"):
            _require_foundation_basis({"civil": civil})


@pytest.mark.asyncio
async def test_carport_or_fallback_area_is_not_a_civil_roof_source() -> None:
    spec = _house_spec(solar_intent="installed", has_ev=True)
    del spec["solar"]["roof_area_m2"]
    spec["architecture_geometry"] = {
        "floors": [{"id": "F1"}],
        "roof_planes": [{"open_sided_canopy": True, "solved_geometry": {"surface_area_m2": 85}}],
    }
    result = await calculate_house(spec)
    assert result.solar["roof_area_source"] != "roof_planes"
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT: confirm solar"):
        _raise_for_blocking_calculation_errors(result.to_dict())


@pytest.mark.asyncio
@pytest.mark.parametrize(("key", "value"), [
    ("peak_sun_hours", 0), ("peak_sun_hours", 25), ("panel_watt", 0),
    ("derate", 0), ("derate", 1.2), ("derate", float("nan")),
    ("ac_hours_per_day", 25), ("ev_kwh_per_day", -1),
])
async def test_invalid_solar_parameters_block_design_instead_of_using_defaults(key, value) -> None:
    spec = _house_spec(solar_intent="installed", has_ev=True)
    spec["solar"][key] = value
    result = await calculate_house(spec)
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT"):
        _raise_for_blocking_calculation_errors(result.to_dict())


@pytest.mark.asyncio
async def test_solar_boq_items_carry_required_rating_and_reject_mismatched_catalog_prices() -> None:
    """W1-01: prevent 550W/5kW catalog prices from pricing 575W/8.315kW solar runs."""
    from app.services.calculators.quantity_evidence import resolve_quantity_evidence
    from app.services.design_runs import _pending_electrical, _rating_mismatch
    from app.services.generators.thai_boq_forms import PR4, add_thai_boq_forms
    import openpyxl

    spec = _house_spec(solar_intent="installed", has_ev=False, ac_count=2, ac_hours_per_day=8.0, roof_area_m2=60.0)
    spec["solar"].update(panel_watt=575.0, peak_sun_hours=4.2, derate=0.82)
    result = await calculate_house(spec)
    assert result.discipline_results["solar"] == "ok", result.errors

    resolved_boq = resolve_quantity_evidence(result.to_dict(), spec)
    by_code = {row["catalog_code"]: row for row in resolved_boq["items"] if row.get("section") == "solar"}
    pv = by_code["ELEC-SOLAR-PV-MODULE"]
    inv = by_code["ELEC-SOLAR-INVERTER-ON-GRID"]

    assert pv["quantity_evidence_id"]
    assert inv["quantity_evidence_id"]
    assert pv["required_rating"] == {"panel_watt": 575.0, "selection_scope": "installed_on_grid"}
    assert "575 W" in pv["description"]
    expected_inv_kw = float(result.solar["inverter"]["inverter_kw"])
    assert inv["required_rating"] == {"rated_power_kw": expected_inv_kw, "system_type": "on_grid"}
    assert f"{expected_inv_kw:g} kW" in inv["description"]

    # Baseline provisional catalog snapshots (550 W module & 5.0 kW inverter)
    pv_snap_550 = {"catalog_presentation": {"code": "ELEC-SOLAR-PV-MODULE", "data": {"panel_watt": 550, "selection_scope": "installed_on_grid"}}}
    inv_snap_5kw = {"catalog_presentation": {"code": "ELEC-SOLAR-INVERTER-ON-GRID", "data": {"rated_power_kw": 5.0, "system_type": "on_grid"}}}
    pv_snap_575 = {"catalog_presentation": {"code": "ELEC-SOLAR-PV-MODULE", "data": {"panel_watt": 575.0, "selection_scope": "installed_on_grid"}}}
    inv_snap_exact = {"catalog_presentation": {"code": "ELEC-SOLAR-INVERTER-ON-GRID", "data": {"rated_power_kw": expected_inv_kw, "system_type": "on_grid"}}}
    empty_snap = {"catalog_presentation": {"code": "ELEC-SOLAR-PV-MODULE", "data": {}}}
    wrong_sys_snap = {"catalog_presentation": {"code": "ELEC-SOLAR-INVERTER-ON-GRID", "data": {"rated_power_kw": expected_inv_kw, "system_type": "hybrid"}}}

    # Mismatch & missing data must fail closed (both direct and repeated cached checks)
    for _ in range(2):
        assert _rating_mismatch(pv, pv_snap_550) is True
        assert _rating_mismatch(inv, inv_snap_5kw) is True
        assert _rating_mismatch(pv, empty_snap) is True
        assert _rating_mismatch(inv, wrong_sys_snap) is True
        assert _rating_mismatch(pv, pv_snap_575) is False
        assert _rating_mismatch(inv, inv_snap_exact) is False

    # Deferred pending entries keep quantity/evidence and render true calculated rating in PR4 (not 550W/5kW)
    pending_pv = _pending_electrical(pv, "ขนาดในบัญชีกลางไม่ตรงกับผลคำนวณ")
    pending_inv = _pending_electrical(inv, "ขนาดในบัญชีกลางไม่ตรงกับผลคำนวณ")
    assert pending_pv["price_status"] == "UNPRICED" and pending_pv["quantity"] == pv["quantity"]
    assert pending_inv["price_status"] == "UNPRICED" and pending_inv["quantity"] == 1.0

    measured = [
        {**pending_pv, "unpriced": True, "unit_price_thb": None, "total_price_thb": 0},
        {**pending_inv, "unpriced": True, "unit_price_thb": None, "total_price_thb": 0},
    ]
    priced_exact = [
        {
            **pv,
            "unit_price_thb": 6800.0,
            "total_price_thb": 6800.0 * pv["quantity"],
            "price_snapshot": {**pv_snap_575, "source_meta": {"vat_basis": "VAT_EXCLUDED"}},
        },
        {
            **inv,
            "unit_price_thb": 52000.0,
            "total_price_thb": 52000.0,
            "price_snapshot": {**inv_snap_exact, "source_meta": {"vat_basis": "VAT_EXCLUDED"}},
        },
    ]

    from app.services.generators.xlsx_formula_cache import cache_formula_results

    wb_pending = openpyxl.Workbook()
    wb_pending.remove(wb_pending.active)
    pending_cache = add_thai_boq_forms(
        wb_pending, title="ตรวจโซลาร์รอราคา", items=[], all_items=[], rooms={}, measured=measured,
        header=dict(project_name="QA", project_code="QA", generated_at="2026-12-13"), whole_house=True,
    )
    buf_pending = io.BytesIO()
    wb_pending.save(buf_pending)
    wb_pending_vals = openpyxl.load_workbook(
        io.BytesIO(cache_formula_results(buf_pending.getvalue(), pending_cache)), data_only=True
    )
    pending_rows = [r for r in wb_pending_vals[PR4].values if isinstance(r[0], int)]
    assert len(pending_rows) == 2
    labels_pending = [str(r[1]) for r in pending_rows]
    assert any("575 W" in lbl and "550 W" not in lbl for lbl in labels_pending)
    assert any(f"{expected_inv_kw:g} kW" in lbl and "5 kW" not in lbl for lbl in labels_pending)
    assert all(r[4] is None and r[6] is None and r[5] == r[7] == r[8] == "รอราคา" for r in pending_rows)

    wb_exact = openpyxl.Workbook()
    wb_exact.remove(wb_exact.active)
    exact_cache = add_thai_boq_forms(
        wb_exact, title="ตรวจโซลาร์ตรงรุ่น", items=priced_exact, all_items=priced_exact, rooms={}, measured=[],
        header=dict(project_name="QA", project_code="QA", generated_at="2026-12-13"), whole_house=True,
    )
    buf_exact = io.BytesIO()
    wb_exact.save(buf_exact)
    wb_exact_vals = openpyxl.load_workbook(
        io.BytesIO(cache_formula_results(buf_exact.getvalue(), exact_cache)), data_only=True
    )
    exact_rows = [r for r in wb_exact_vals[PR4].values if isinstance(r[0], int)]
    labels_exact = [str(r[1]) for r in exact_rows]
    assert any("575 W" in lbl and "550 W" not in lbl for lbl in labels_exact)
    assert any(f"{expected_inv_kw:g} kW" in lbl and "5 kW" not in lbl for lbl in labels_exact)
    assert sum(float(r[8]) for r in exact_rows) == pytest.approx(6800.0 * pv["quantity"] + 52000.0)
