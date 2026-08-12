from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.discipline import ElectricalCircuit, ElectricalLoad
from app.models.geometry_runtime import ElectricalDevicePlacement


pytestmark = [pytest.mark.current, pytest.mark.golden_fast, pytest.mark.asyncio]


async def test_design_run_materializes_source_linked_electrical_placements(
    test_engine: AsyncEngine,
    design_run: dict[str, Any],
) -> None:
    factory = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with factory() as session:
        placements = list(
            (
                await session.execute(
                    select(ElectricalDevicePlacement).where(
                        ElectricalDevicePlacement.design_run_id
                        == design_run["design_run_id"]
                    )
                )
            )
            .scalars()
            .all()
        )
        circuits = list(
            (
                await session.execute(
                    select(ElectricalCircuit).where(
                        ElectricalCircuit.design_run_id == design_run["design_run_id"]
                    )
                )
            )
            .scalars()
            .all()
        )
        loads = list(
            (
                await session.execute(
                    select(ElectricalLoad).where(
                        ElectricalLoad.design_run_id == design_run["design_run_id"]
                    )
                )
            )
            .scalars()
            .all()
        )

    assert placements
    circuit_by_id = {circuit.id: circuit for circuit in circuits}
    load_by_id = {load.id: load for load in loads}
    lights = [placement for placement in placements if placement.device_type == "light"]
    switches = [
        placement for placement in placements if placement.device_type == "switch"
    ]
    receptacles = [
        placement for placement in placements if placement.device_type == "receptacle"
    ]
    expected_light_count = sum(
        int(circuit.result_json["quantity"])
        for circuit in circuits
        if circuit.circuit_type == "lighting"
    )
    expected_receptacle_count = sum(
        int(circuit.result_json["quantity"])
        for circuit in circuits
        if circuit.circuit_type == "receptacle"
    )
    assert len(lights) == expected_light_count
    assert len(receptacles) == expected_receptacle_count
    assert switches
    assert all(placement.status == "derived_preliminary" for placement in placements)
    assert all(placement.circuit_id in circuit_by_id for placement in placements)
    assert all(placement.electrical_load_id in load_by_id for placement in placements)
    assert all(
        load_by_id[placement.electrical_load_id].quantity
        == circuit_by_id[placement.circuit_id].result_json["quantity"]
        for placement in placements
    )

    light_ids = {str(light.id) for light in lights}
    for switch in switches:
        controlled_ids = set(switch.properties.get("controlled_device_ids", []))
        assert controlled_ids
        assert controlled_ids <= light_ids
        assert switch.properties["source_model_hash"]
        assert switch.properties["placement_model_hash"]
