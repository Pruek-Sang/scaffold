from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.discipline import ElectricalCircuit, ElectricalCircuitLoad, ElectricalLoad
from app.models.geometry_runtime import ElectricalDevicePlacement, WallSegment
from app.models.run_results import CalcResult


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

        run_id = design_run["design_run_id"]
        calculation = (await session.scalars(
            select(CalcResult.output_data).where(
                CalcResult.design_run_id == run_id, CalcResult.discipline == "electrical",
            )
        )).one()
        link_rows = await session.execute(
            select(ElectricalCircuitLoad.circuit_id, ElectricalCircuitLoad.load_id)
            .join(ElectricalCircuit, ElectricalCircuit.id == ElectricalCircuitLoad.circuit_id)
            .where(ElectricalCircuit.design_run_id == run_id)
        )
        links = {(circuit_id, load_id) for circuit_id, load_id in link_rows}
        panel, = [p for p in placements if p.device_type == "distribution_panel"]
        host = await session.get(WallSegment, panel.host_wall_segment_id)

    # A service panel supplies the branch circuits. Its source is the frozen
    # panel placement, never a fictitious branch or a billable load.
    source = calculation["service_panel_placement"]
    assert source["schema"] == "scaffold.service_panel_placement/1"
    assert panel.properties == source
    assert panel.circuit_id is None and panel.electrical_load_id is None
    assert panel.label == source["panel_id"] == "LP-1"
    assert {c.panel_id for c in circuits} == {panel.label}
    assert panel.source == "placement_model" and panel.mounting == "wall"
    assert str(panel.source_spec_id) == str(design_run["spec_id"])
    assert host is not None and host.project_id == panel.project_id and host.floor_id == panel.floor_id
    assert str(host.id) == source["host_wall_segment_id"]
    assert str(panel.room_id) == source["room_id"] and str(panel.floor_id) == source["floor_id"]
    for key in ("x_m", "y_m", "position_along_wall_m"):
        assert float(getattr(panel, key)) == pytest.approx(source[key], rel=0, abs=0.00005)

    branch_devices = [p for p in placements if p.device_type != "distribution_panel"]
    assert branch_devices and len(placements) == len(branch_devices) + 1
    assert all((p.circuit_id, p.electrical_load_id) in links for p in branch_devices)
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
    assert all(placement.circuit_id in circuit_by_id for placement in branch_devices)
    assert all(placement.electrical_load_id in load_by_id for placement in branch_devices)
    assert all(
        load_by_id[placement.electrical_load_id].quantity
        == circuit_by_id[placement.circuit_id].result_json["quantity"]
        for placement in branch_devices
    )

    light_ids = {str(light.id) for light in lights}
    for switch in switches:
        controlled_ids = set(switch.properties.get("controlled_device_ids", []))
        assert controlled_ids
        assert controlled_ids <= light_ids
        assert switch.properties["source_model_hash"]
        assert switch.properties["placement_model_hash"]
