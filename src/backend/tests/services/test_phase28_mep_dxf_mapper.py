"""Phase 28 MEP-to-DXF parity and variation oracles."""

from __future__ import annotations

import asyncio
import io
import json
import uuid
import zipfile
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import ezdxf
import pytest

from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.layout_engine import (
    generate_layout,
    select_layout_variant,
)
from app.services.cross_artifact_trace import (
    build_electrical_artifact_trace,
    build_engineer_package_parity,
)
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
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.sld_generator import SLDGenerator
from app.services.mep_design_basis import build_mep_design_basis
from app.services.mep_geometry_enrichment import (
    enrich_mep_calculations_with_geometry,
)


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
        "solar_intent": "installed",
        "solar_system_type": "on_grid",
        "has_solar": True,
        "solar": {
            "intent": "installed",
            "system_type": "on_grid",
            "ac_hours_per_day": 8.0,
            "ev_kwh_per_day": 0.0,
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "panel_watt": 550.0,
            "roof_area_m2": 60.0,
        },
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
        "electrical": {"supply": {"voltage": 230, "line_voltage": 400, "phases": 3}},
    }


def _scenario_spec(
    *,
    floors: int,
    bedrooms: int,
    bathrooms: int,
    phases: int,
    solar_intent: str,
    layout_variant: str,
) -> dict[str, Any]:
    rooms: list[dict[str, Any]] = []

    def add_room(
        name: str,
        room_type: str,
        floor_number: int,
        width: float,
        length: float,
    ) -> None:
        index = len(rooms) + 1
        rooms.append(
            {
                "id": f"51000000-0000-0000-0000-{index:012d}",
                "name": name,
                "type": room_type,
                "floor_number": floor_number,
                "width": width,
                "length": length,
            }
        )

    add_room("Living", "living_room", 1, 4.6, 5.0)
    add_room("Kitchen", "kitchen", 1, 3.4, 3.6)
    for index in range(bedrooms):
        floor_number = 1 if floors == 1 or index == 0 else 2
        add_room(
            f"Bedroom {index + 1}",
            "bedroom",
            floor_number,
            3.4 + (index % 2) * 0.3,
            3.8,
        )
    for index in range(bathrooms):
        floor_number = 1 if floors == 1 or index == 0 else 2
        add_room(
            f"Bathroom {index + 1}",
            "bathroom",
            floor_number,
            2.2 + (index % 2) * 0.2,
            2.8,
        )

    spec: dict[str, Any] = {
        "floors": floors,
        "occupants": max(2, bedrooms * 2),
        "rooms": rooms,
        "program": {"layout_variant": {"value": layout_variant}},
        "electrical": {
            "supply": {
                "voltage": 230,
                "line_voltage": 400 if phases == 3 else 230,
                "phases": phases,
            }
        },
        "solar_intent": solar_intent,
        "solar_system_type": "on_grid",
        "has_solar": solar_intent == "installed",
    }
    if solar_intent != "none":
        spec["solar"] = {
            "intent": solar_intent,
            "system_type": "on_grid",
            "ac_hours_per_day": 8.0,
            "ev_kwh_per_day": 0.0,
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "roof_area_m2": 48.0 + floors * 12.0,
            "panel_watt": 550.0,
        }
    return spec


async def _input_from_spec(spec: dict[str, Any]) -> GeneratorInput:
    snapshot = deepcopy(spec)
    snapshot["standard_profile"] = {
        "id": "phase28-mep-dxf-test",
        "version": "1",
        "rules": {},
    }
    snapshot["mep_design_basis"] = build_mep_design_basis(snapshot)
    calculated = await calculate_house(spec)
    calc_results = calculated.to_dict()

    project_id = uuid.UUID("10000000-0000-0000-0000-000000000028")
    run_id = uuid.UUID("30000000-0000-0000-0000-000000000028")
    layout_variant = select_layout_variant(snapshot, project_id)
    floors: list[DXFFloorInput] = []
    rooms: list[dict[str, Any]] = []
    room_boundary_vertices: list[dict[str, Any]] = []
    for floor_number in range(1, int(spec["floors"]) + 1):
        floor_rooms: list[dict[str, Any]] = []
        floor_id = uuid.uuid5(project_id, f"floor-{floor_number}")
        source_floor_rooms = [
            room
            for room in spec["rooms"]
            if int(room["floor_number"]) == floor_number
        ]
        layout = generate_layout(
            [
                {
                    **source_room,
                    "width_m": float(source_room["width"]),
                    "length_m": float(source_room["length"]),
                    "area_m2": (
                        float(source_room["width"])
                        * float(source_room["length"])
                    ),
                }
                for source_room in source_floor_rooms
            ],
            floor_id,
            f"Floor {floor_number}",
            floor_number,
            variant=layout_variant,
        )
        source_by_id = {
            str(source_room["id"]): source_room
            for source_room in source_floor_rooms
        }
        for positioned in layout.rooms:
            source_room = source_by_id[str(positioned.room_id)]
            width_m = positioned.width
            length_m = positioned.length
            x_m = positioned.x
            y_m = positioned.y
            room = {
                **source_room,
                "room_type": source_room["type"],
                "width_m": width_m,
                "length_m": length_m,
                "x": x_m,
                "y": y_m,
                "boundary_vertices": [
                    (x_m * 1000.0, y_m * 1000.0),
                    ((x_m + width_m) * 1000.0, y_m * 1000.0),
                    (
                        (x_m + width_m) * 1000.0,
                        (y_m + length_m) * 1000.0,
                    ),
                    (x_m * 1000.0, (y_m + length_m) * 1000.0),
                ],
                "source_status": "derived_preliminary",
            }
            floor_rooms.append(room)
            rooms.append(room)
            room_boundary_vertices.extend(
                {
                    "room_id": str(source_room["id"]),
                    "x_m": x,
                    "y_m": y,
                }
                for x, y in (
                    (x_m, y_m),
                    (x_m + width_m, y_m),
                    (x_m + width_m, y_m + length_m),
                    (x_m, y_m + length_m),
                )
            )
        floors.append(
            DXFFloorInput(
                floor_id=floor_id,
                floor_number=floor_number,
                level_z_mm=float((floor_number - 1) * 3_000),
                footprint=[
                    (0.0, 0.0),
                    (layout.total_width * 1000.0, 0.0),
                    (
                        layout.total_width * 1000.0,
                        layout.total_length * 1000.0,
                    ),
                    (0.0, layout.total_length * 1000.0),
                ],
                rooms=floor_rooms,
                wall_segments=[],
                openings=[],
            )
        )

    # Mirror the production Design Run boundary: route length, conductor sizing,
    # and voltage drop are derived from the persisted room geometry before any
    # PDF, XLSX, or DXF model is built.
    calc_results = enrich_mep_calculations_with_geometry(
        calc_results,
        rooms=rooms,
        geom_data={"room_boundary_vertices": room_boundary_vertices},
    )
    calc_results = _attach_calculation_evidence(calc_results, snapshot)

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
            profile=f"phase28-mep-dxf-test:{layout_variant}",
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
    assert {
        device.phase
        for device in three_phase.dxf_composition.devices
        if device.circuit_id
    } <= {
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
    assert (
        one_topology.to_payload()["model_hash"]
        != (three_topology.to_payload()["model_hash"])
    )
    assert (
        one_route.to_payload()["model_hash"] != (three_route.to_payload()["model_hash"])
    )


@pytest.mark.asyncio
async def test_drawing_set_rejects_missing_mep_semantic_entities() -> None:
    input_data = await _input_from_spec(_one_phase_spec())
    composition = input_data.dxf_composition
    assert composition is not None

    removed_circuit_id = next(
        str(device.circuit_id)
        for device in reversed(composition.devices)
        if device.circuit_id
    )
    broken_device_rows = [
        device
        for device in composition.devices
        if str(device.circuit_id or "") != removed_circuit_id
    ]
    for field_name, broken_rows, expected_code in (
        ("devices", broken_device_rows, "electrical_circuit_parity"),
        ("fixtures", list(composition.fixtures[:-1]), "sanitary_fixture_parity"),
        ("routes", list(composition.routes[:-1]), "sanitary_route_parity"),
    ):
        broken_composition = replace(
            composition,
            **{field_name: broken_rows},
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
    electrical_xdata = [
        _xdata(entity)
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"E-LIGHT", "E-POWER"}
    ]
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
    circuit_by_id = {circuit.circuit_id: circuit for circuit in topology.circuits}
    assert all(
        int(data["conductor_count"])
        == circuit_by_id[data["circuit_id"]].conductor_count
        and float(data["ground_wire_mm2"])
        == circuit_by_id[data["circuit_id"]].ground_wire_mm2
        for data in electrical_xdata
    )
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

    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        scorecards = json.loads(bundle.read("proofs/drawing_sheet_scorecards.json"))
    sanitary_sheets = [
        sheet
        for floor in manifest["floors"]
        for sheet in floor["auxiliary_sheets"]
        if sheet["layout_name"] == "SAN-RISER"
    ]
    assert len(sanitary_sheets) == 1
    sanitary_score = next(
        score
        for score in scorecards["scorecards"]
        if score["layout_name"] == "SAN-RISER"
    )
    assert sanitary_score["score"] >= 80.0
    assert sanitary_score["local_verdict"] == "PASS"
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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("solar_intent", "expected_solar_types"),
    [
        ("none", set()),
        ("ready", {"future_connection"}),
        (
            "installed",
            {
                "pv_array",
                "dc_isolator",
                "inverter",
                "ac_isolator",
                "pv_protection",
            },
        ),
    ],
)
async def test_dxf_sld_uses_the_same_topology_symbols_and_connections(
    solar_intent: str,
    expected_solar_types: set[str],
) -> None:
    input_data = await _input_from_spec(
        _scenario_spec(
            floors=1,
            bedrooms=3,
            bathrooms=2,
            phases=3,
            solar_intent=solar_intent,
            layout_variant="wet_core_left",
        )
    )
    topology, _panel = build_electrical_models(input_data)
    topology_payload = topology.to_payload()
    expected_devices = {
        device.device_id: device.semantic_type for device in topology.devices
    }
    expected_connections = {
        connection.connection_id for connection in topology.connections
    }
    assert {
        device.semantic_type
        for device in topology.devices
        if device.device_id.startswith("PV-")
    } == expected_solar_types

    composition = input_data.dxf_composition
    assert composition is not None
    mapped_solar = {
        str(device.topology_device_id): str(device.semantic_type)
        for device in composition.devices
        if device.topology_device_id
    }
    expected_solar_devices = {
        device_id: semantic_type
        for device_id, semantic_type in expected_devices.items()
        if device_id.startswith("PV-")
    }
    assert mapped_solar == expected_solar_devices

    generated = await DXFGenerator().generate(input_data)
    actual_devices: dict[str, tuple[str, str]] = {}
    actual_connections: set[str] = set()
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        scorecards = json.loads(bundle.read("proofs/drawing_sheet_scorecards.json"))
        electrical_sheets = [
            sheet
            for floor in manifest["floors"]
            for sheet in floor["auxiliary_sheets"]
            if sheet["layout_name"] == "E-SLD"
        ]
        assert len(electrical_sheets) == 1
        for name in bundle.namelist():
            if not name.endswith(".dxf"):
                continue
            document = ezdxf.read(io.StringIO(bundle.read(name).decode("utf-8")))
            for entity in document.modelspace():
                data = _xdata(entity)
                topology_device_id = data.get("topology_device_id")
                if topology_device_id and entity.dxftype() == "INSERT":
                    actual_devices[topology_device_id] = (
                        str(data.get("semantic_type") or ""),
                        str(entity.dxf.name),
                    )
                connection_id = data.get("connection_id")
                if connection_id:
                    actual_connections.add(connection_id)

    assert set(actual_devices) == set(expected_devices)
    assert {
        device_id: semantic_type
        for device_id, (semantic_type, _block_name) in actual_devices.items()
    } == expected_devices
    assert all(block_name.startswith("SCAFFOLD-E-") for _, block_name in actual_devices.values())
    assert actual_connections == expected_connections
    assert all(
        _xdata_source_hash == str(topology_payload["model_hash"])
        for _xdata_source_hash in {
            str(device.source_ref.get("source_model_hash") or "")
            for device in composition.devices
            if device.topology_device_id
        }
    )
    electrical_score = next(
        score
        for score in scorecards["scorecards"]
        if score["layout_name"] == "E-SLD"
    )
    assert electrical_score["score"] >= 80.0
    assert electrical_score["local_verdict"] == "PASS"


@pytest.mark.asyncio
async def test_engineer_artifacts_share_exact_mep_trace() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    sld = await SLDGenerator().generate(input_data)
    load = await ScheduleGenerator("LOAD-SCHEDULE").generate(input_data)
    pipe = await PipeLayoutGenerator().generate(input_data)
    dxf = await DXFGenerator().generate(input_data)

    export_map = {
        "SLD": _export_for_parity(input_data, sld, 1),
        "LOAD-SCHEDULE": _export_for_parity(input_data, load, 2),
        "PIPE-LAYOUT": _export_for_parity(input_data, pipe, 3),
        "FLR-PLAN-DXF": _export_for_parity(input_data, dxf, 4),
    }
    proof = build_engineer_package_parity(export_map)

    assert proof["verdict"] == "PASS", proof["errors"]
    assert proof["actual_source_completeness"] == {
        "electrical_pct": 100.0,
        "sanitary_pct": 100.0,
        "overall_pct": 100.0,
    }
    assert proof["proof_hash"]
    assert all(check["pass"] for check in proof["checks"])


@pytest.mark.asyncio
async def test_electrical_completeness_rejects_missing_rendered_value() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    topology, panel = build_electrical_models(input_data)
    broken_topology_circuits = list(topology.circuits)
    broken_panel_circuits = list(panel.circuits)
    broken_topology_circuits[0] = replace(
        broken_topology_circuits[0],
        breaker_a=None,
    )
    broken_panel_circuits[0] = replace(
        broken_panel_circuits[0],
        breaker_a=None,
    )

    trace = build_electrical_artifact_trace(
        replace(topology, circuits=broken_topology_circuits),
        replace(panel, circuits=broken_panel_circuits),
    )

    assert trace["actual_source_completeness_pct"] < 100.0


@pytest.mark.asyncio
async def test_engineer_parity_rejects_valid_trace_from_other_brief() -> None:
    three_phase = await _input_from_spec(_three_phase_spec())
    one_phase = await _input_from_spec(_one_phase_spec())
    sld = await SLDGenerator().generate(three_phase)
    load_from_other_brief = await ScheduleGenerator("LOAD-SCHEDULE").generate(
        one_phase
    )
    pipe = await PipeLayoutGenerator().generate(three_phase)
    dxf = await DXFGenerator().generate(three_phase)

    export_map = {
        "SLD": _export_for_parity(three_phase, sld, 1),
        "LOAD-SCHEDULE": _export_for_parity(
            three_phase,
            load_from_other_brief,
            2,
        ),
        "PIPE-LAYOUT": _export_for_parity(three_phase, pipe, 3),
        "FLR-PLAN-DXF": _export_for_parity(three_phase, dxf, 4),
    }
    proof = build_engineer_package_parity(export_map)

    assert proof["verdict"] == "FAIL"
    assert "SLD and LOAD-SCHEDULE electrical traces differ" in proof["errors"]


@pytest.mark.asyncio
async def test_phase28_house_variation_matrix_is_source_driven() -> None:
    scenarios = (
        _scenario_spec(
            floors=1,
            bedrooms=2,
            bathrooms=1,
            phases=1,
            solar_intent="none",
            layout_variant="area_rows",
        ),
        _scenario_spec(
            floors=1,
            bedrooms=3,
            bathrooms=2,
            phases=1,
            solar_intent="ready",
            layout_variant="wet_core_left",
        ),
        _scenario_spec(
            floors=2,
            bedrooms=3,
            bathrooms=2,
            phases=3,
            solar_intent="none",
            layout_variant="wet_core_right",
        ),
        _scenario_spec(
            floors=2,
            bedrooms=4,
            bathrooms=3,
            phases=3,
            solar_intent="installed",
            layout_variant="area_rows",
        ),
    )
    model_signatures: set[tuple[str, str, str]] = set()

    for scenario_index, spec in enumerate(scenarios, start=1):
        input_data = await _input_from_spec(spec)
        topology, _panel = build_electrical_models(input_data)
        route_model = build_sanitary_route_model(input_data)
        drawing_set = build_drawing_set_model(input_data)
        sld = await SLDGenerator().generate(input_data)
        load = await ScheduleGenerator("LOAD-SCHEDULE").generate(input_data)
        pipe = await PipeLayoutGenerator().generate(input_data)
        dxf = await DXFGenerator().generate(input_data)
        export_map = {
            "SLD": _export_for_parity(input_data, sld, 1),
            "LOAD-SCHEDULE": _export_for_parity(input_data, load, 2),
            "PIPE-LAYOUT": _export_for_parity(input_data, pipe, 3),
            "FLR-PLAN-DXF": _export_for_parity(input_data, dxf, 4),
        }
        parity = build_engineer_package_parity(export_map)

        assert topology.phase_count == int(
            spec["electrical"]["supply"]["phases"]
        )
        expected_solar_types = {
            "none": set(),
            "ready": {"future_connection"},
            "installed": {
                "pv_array",
                "dc_isolator",
                "inverter",
                "ac_isolator",
                "pv_protection",
            },
        }[str(spec["solar_intent"])]
        actual_solar_types = {
            device.semantic_type
            for device in topology.devices
            if device.device_id.startswith("PV-")
        }
        assert actual_solar_types == expected_solar_types
        assert sld.metadata["circuit_count"] == load.metadata["circuit_count"]
        assert pipe.metadata["fixture_count"] == len(route_model.fixtures)
        assert parity["verdict"] == "PASS", {
            "scenario": scenario_index,
            "errors": parity["errors"],
        }
        assert parity["actual_source_completeness"]["overall_pct"] == 100.0

        with zipfile.ZipFile(io.BytesIO(dxf.content)) as bundle:
            scorecards = json.loads(
                bundle.read("proofs/drawing_sheet_scorecards.json")
            )
        assert scorecards["local_verdict"] == "PASS"
        assert all(
            float(scorecard["score"]) >= 80.0
            for scorecard in scorecards["scorecards"]
        )
        model_signatures.add(
            (
                str(topology.to_payload()["model_hash"]),
                str(route_model.to_payload()["model_hash"]),
                drawing_set.model_hash,
            )
        )

    assert len(model_signatures) == len(scenarios)


@pytest.mark.asyncio
async def test_layout_variant_changes_geometry_without_recalculating_loads() -> None:
    base = _scenario_spec(
        floors=1,
        bedrooms=3,
        bathrooms=2,
        phases=1,
        solar_intent="none",
        layout_variant="area_rows",
    )
    inputs: list[GeneratorInput] = []
    for variant in ("area_rows", "wet_core_left", "wet_core_right"):
        candidate = deepcopy(base)
        candidate["program"]["layout_variant"]["value"] = variant
        inputs.append(await _input_from_spec(candidate))

    topologies = [build_electrical_models(item)[0] for item in inputs]
    topology_hashes = {
        str(topology.to_payload()["model_hash"])
        for topology in topologies
    }
    load_signatures = {
        (
            topology.connected_load_va,
            topology.demand_load_va,
            tuple(
                (circuit.circuit_id, circuit.load_va, circuit.demand_load_va)
                for circuit in topology.circuits
            ),
        )
        for topology in topologies
    }
    route_signatures = {
        tuple(
            (circuit.circuit_id, circuit.route_length_m, circuit.voltage_drop_pct)
            for circuit in topology.circuits
        )
        for topology in topologies
    }
    route_hashes = {
        str(build_sanitary_route_model(item).to_payload()["model_hash"])
        for item in inputs
    }
    drawing_hashes = {
        build_drawing_set_model(item).model_hash
        for item in inputs
    }

    assert len(load_signatures) == 1
    assert len(route_signatures) == 3
    assert len(topology_hashes) == 3
    assert len(route_hashes) == 3
    assert len(drawing_hashes) == 3

    repeated = await _input_from_spec(base)
    assert (
        build_drawing_set_model(repeated).model_hash
        == build_drawing_set_model(inputs[0]).model_hash
    )


def _export_for_parity(
    input_data: GeneratorInput,
    result: Any,
    ordinal: int,
) -> SimpleNamespace:
    basis_hash = str(input_data.mep_design_basis["design_basis_hash"])
    return SimpleNamespace(
        id=uuid.uuid5(input_data.export_id, f"parity-{ordinal}"),
        design_run_id=input_data.design_run_id,
        format=result.file_format,
        content=result.content,
        export_metadata={
            **result.metadata,
            "design_basis_hash": basis_hash,
            "source_model_hash": (
                result.metadata.get("topology_model_hash")
                or result.metadata.get("panel_schedule_model_hash")
                or result.metadata.get("route_model_hash")
                or result.metadata.get("drawing_set_model_hash")
            ),
        },
    )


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
