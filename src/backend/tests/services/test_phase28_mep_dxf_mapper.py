"""Phase 28 MEP-to-DXF parity and variation oracles."""

from __future__ import annotations

import asyncio
import io
import uuid
import zipfile
from copy import deepcopy
from dataclasses import replace
from typing import Any

import ezdxf
import pytest

from app.services.calculators.orchestrator import calculate_house
from app.services.design_runs import _attach_calculation_evidence
from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    GeneratorInput,
)
from app.services.generators.drawing_set_model import (
    DrawingSetModelError,
    build_drawing_set_model,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.mep_dxf_mapper import (
    synchronize_dxf_composition_with_mep,
)
from app.services.generators.sanitary_route_model import (
    build_sanitary_route_model,
)
from app.services.mep_design_basis import build_mep_design_basis


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure calculator/model tests independent from DB role seeding."""


def _one_phase_spec() -> dict[str, Any]:
    return {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "50000000-0000-0000-0000-000000000001",
                "name": "Living",
                "type": "living_room",
                "floor_number": 1,
                "width": 4.0,
                "length": 5.0,
            },
            {
                "id": "50000000-0000-0000-0000-000000000002",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.2,
                "length": 2.8,
            },
        ],
        "electrical": {"supply": {"voltage": 230, "phases": 1}},
    }


def _three_phase_spec() -> dict[str, Any]:
    return {
        "floors": 2,
        "occupants": 5,
        "has_solar": True,
        "solar": {"roof_area_m2": 60.0},
        "rooms": [
            *_one_phase_spec()["rooms"],
            {
                "id": "50000000-0000-0000-0000-000000000003",
                "name": "Bedroom 2",
                "type": "bedroom",
                "floor_number": 2,
                "width": 3.8,
                "length": 4.0,
            },
            {
                "id": "50000000-0000-0000-0000-000000000004",
                "name": "Bathroom 2",
                "type": "bathroom",
                "floor_number": 2,
                "width": 2.4,
                "length": 3.0,
            },
        ],
        "electrical": {
            "supply": {"voltage": 230, "line_voltage": 400, "phases": 3}
        },
    }


async def _input_from_spec(spec: dict[str, Any]) -> GeneratorInput:
    snapshot = deepcopy(spec)
    snapshot["standard_profile"] = {
        "id": "phase28-mep-dxf-test",
        "version": "1",
        "rules": {},
    }
    snapshot["mep_design_basis"] = build_mep_design_basis(snapshot)
    calculated = await calculate_house(spec)
    calc_results = _attach_calculation_evidence(
        calculated.to_dict(),
        snapshot,
    )

    project_id = uuid.UUID("10000000-0000-0000-0000-000000000028")
    run_id = uuid.UUID("30000000-0000-0000-0000-000000000028")
    floors: list[DXFFloorInput] = []
    rooms: list[dict[str, Any]] = []
    for floor_number in range(1, int(spec["floors"]) + 1):
        floor_rooms: list[dict[str, Any]] = []
        x_m = 0.0
        for source_room in (
            room
            for room in spec["rooms"]
            if int(room["floor_number"]) == floor_number
        ):
            width_m = float(source_room["width"])
            length_m = float(source_room["length"])
            room = {
                **source_room,
                "room_type": source_room["type"],
                "width_m": width_m,
                "length_m": length_m,
                "x": x_m,
                "y": 0.0,
                "boundary_vertices": [
                    (x_m * 1000.0, 0.0),
                    ((x_m + width_m) * 1000.0, 0.0),
                    ((x_m + width_m) * 1000.0, length_m * 1000.0),
                    (x_m * 1000.0, length_m * 1000.0),
                ],
                "source_status": "derived_preliminary",
            }
            floor_rooms.append(room)
            rooms.append(room)
            x_m += width_m
        floors.append(
            DXFFloorInput(
                floor_id=uuid.uuid5(
                    project_id,
                    f"floor-{floor_number}",
                ),
                floor_number=floor_number,
                level_z_mm=float((floor_number - 1) * 3_000),
                footprint=[],
                rooms=floor_rooms,
                wall_segments=[],
                openings=[],
            )
        )

    input_data = GeneratorInput(
        project_id=project_id,
        project_name="Phase 28 MEP House",
        project_code="P28-MEP",
        design_run_id=run_id,
        export_id=uuid.UUID("40000000-0000-0000-0000-000000000028"),
        spec_id=uuid.UUID("20000000-0000-0000-0000-000000000028"),
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        has_solar=bool(spec.get("has_solar")),
        spec_json=snapshot,
        mep_design_basis=snapshot["mep_design_basis"],
        dxf_composition=DXFCompositionInput(
            building_id=project_id,
            profile="phase28-mep-dxf-test",
            floor_count=len(floors),
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=floors,
        ),
    )
    return replace(
        input_data,
        dxf_composition=synchronize_dxf_composition_with_mep(input_data),
    )


@pytest.mark.asyncio
async def test_brief_variation_changes_mep_entities_and_model_hashes() -> None:
    one_phase = await _input_from_spec(_one_phase_spec())
    three_phase = await _input_from_spec(_three_phase_spec())
    assert one_phase.dxf_composition is not None
    assert three_phase.dxf_composition is not None

    one_topology, _ = build_electrical_models(one_phase)
    three_topology, _ = build_electrical_models(three_phase)
    one_route = build_sanitary_route_model(one_phase)
    three_route = build_sanitary_route_model(three_phase)

    assert one_topology.phase_count == 1
    assert three_topology.phase_count == 3
    assert {device.phase for device in three_phase.dxf_composition.devices} <= {
        "A",
        "B",
        "C",
    }
    assert len(three_phase.dxf_composition.devices) > len(
        one_phase.dxf_composition.devices
    )
    assert len(three_phase.dxf_composition.fixtures) > len(
        one_phase.dxf_composition.fixtures
    )
    assert one_topology.to_payload()["model_hash"] != (
        three_topology.to_payload()["model_hash"]
    )
    assert one_route.to_payload()["model_hash"] != (
        three_route.to_payload()["model_hash"]
    )


@pytest.mark.asyncio
async def test_drawing_set_rejects_missing_mep_semantic_entities() -> None:
    input_data = await _input_from_spec(_one_phase_spec())
    composition = input_data.dxf_composition
    assert composition is not None

    for field_name, entities, expected_code in (
        ("devices", composition.devices, "electrical_circuit_parity"),
        ("fixtures", composition.fixtures, "sanitary_fixture_parity"),
        ("routes", composition.routes, "sanitary_route_parity"),
    ):
        broken_composition = replace(
            composition,
            **{field_name: list(entities[:-1])},
        )
        with pytest.raises(DrawingSetModelError, match=expected_code):
            build_drawing_set_model(
                replace(input_data, dxf_composition=broken_composition)
            )


@pytest.mark.asyncio
async def test_dxf_xdata_reconciles_with_calculation_models() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    topology, _ = build_electrical_models(input_data)
    route_model = build_sanitary_route_model(input_data)

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        docs = [
            ezdxf.read(io.StringIO(bundle.read(name).decode("utf-8")))
            for name in bundle.namelist()
            if name.endswith(".dxf")
        ]

    electrical_ids = {
        value
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"E-LIGHT", "E-POWER"}
        for key, value in _xdata(entity).items()
        if key == "circuit_id" and value
    }
    fixture_ids = {
        data["fixture_id"]
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) == "S-FIXT"
        for data in [_xdata(entity)]
        if data.get("fixture_id")
    }
    route_ids = {
        data["route_id"]
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"S-PIPE", "S-VENT"}
        for data in [_xdata(entity)]
        if data.get("route_id")
    }

    assert electrical_ids == {circuit.circuit_id for circuit in topology.circuits}
    assert fixture_ids == {fixture.fixture_id for fixture in route_model.fixtures}
    assert route_ids == {segment.segment_id for segment in route_model.segments}
    assert all(
        _xdata(entity).get("source_model_hash")
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", ""))
        in {"E-LIGHT", "E-POWER", "S-FIXT", "S-PIPE", "S-VENT"}
    )
    quality = verify_dxf_zip_quality(generated.content)
    assert quality["errors"] == []
    assert quality["verdict"] == "NEEDS_EVIDENCE"
    semantic_checks = {
        str(check.get("check")): check
        for check in quality["checks"]
        if check.get("check")
        in {
            "electrical_circuit_source_xdata",
            "sanitary_pipe_type_xdata",
            "sanitary_fixture_source_xdata",
        }
    }
    assert set(semantic_checks) == {
        "electrical_circuit_source_xdata",
        "sanitary_pipe_type_xdata",
        "sanitary_fixture_source_xdata",
    }
    assert all(check["pass"] for check in semantic_checks.values())


def _xdata(entity: Any) -> dict[str, str]:
    values: dict[str, str] = {}
    for code, raw_value in entity.get_xdata("SCAFFOLD"):
        if code != 1000 or "=" not in str(raw_value):
            continue
        key, value = str(raw_value).split("=", 1)
        values[key] = value
    return values


if __name__ == "__main__":
    asyncio.run(_input_from_spec(_one_phase_spec()))
