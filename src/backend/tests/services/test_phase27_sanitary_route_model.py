"""Phase 27F sanitary route model regression tests."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import replace

import pytest

from app.services.generators import GeneratorInput
from app.services.generators.sanitary_route_model import (
    SanitaryFixture,
    SanitaryRouteModelError,
    SanitarySegment,
    _assign_display_ids,
    build_sanitary_route_model,
)
from app.services.calculators.orchestrator import calculate_house
from app.services.design_runs import _attach_calculation_evidence
from app.services.house_source_ledger import build_house_source_ledger
from app.services.mep_design_basis import build_mep_design_basis


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep this pure route-model suite independent from DB role seeding."""


def _generator_input(*, bathrooms: int = 1, include_kitchen: bool = True) -> GeneratorInput:
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    rooms = [
        {
            "id": str(uuid.uuid4()),
            "name": "Living",
            "room_type": "living",
            "width_m": 5.0,
            "length_m": 4.0,
            "area_m2": 20.0,
            "floor_id": str(floor_id),
            "floor_number": 1,
            "floor_name": "Ground Floor",
        }
    ]
    for index in range(bathrooms):
        rooms.append(
            {
                "id": f"bath-{index + 1}",
                "name": f"Bathroom {index + 1}",
                "room_type": "bathroom",
                "width_m": 2.4,
                "length_m": 2.8,
                "area_m2": 6.72,
                "floor_id": str(floor_id),
                "floor_number": 1,
                "floor_name": "Ground Floor",
            }
        )
    if include_kitchen:
        rooms.append(
            {
                "id": "kitchen-1",
                "name": "Kitchen",
                "room_type": "kitchen",
                "width_m": 3.0,
                "length_m": 3.0,
                "area_m2": 9.0,
                "floor_id": str(floor_id),
                "floor_number": 1,
                "floor_name": "Ground Floor",
            }
        )
    runtime_spec = {
        "floors": 1,
        "occupants": max(1, bathrooms * 2),
        "rooms": [
            {
                **room,
                "type": room["room_type"],
                "width": room["width_m"],
                "length": room["length_m"],
            }
            for room in rooms
        ],
        "electrical": {"supply": {"voltage": 230, "phases": 1}},
        "standard_profile": {
            "id": "phase28-route-model-test",
            "version": "1",
            "rules": {},
        },
    }
    runtime_spec["mep_design_basis"] = build_mep_design_basis(runtime_spec)
    calculated = asyncio.run(calculate_house(runtime_spec))
    calc_results = _attach_calculation_evidence(
        calculated.to_dict(), runtime_spec
    )
    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="Route Model House",
        project_code="RM-001",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        boq_items=[],
        spec_json={"version": 1, **runtime_spec},
    )
    return GeneratorInput(
        project_id=project_id,
        project_name="Route Model House",
        project_code="RM-001",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        spec_json={"version": 1, "lod_level": 200, **runtime_spec},
        house_ledger=ledger,
        mep_design_basis=runtime_spec["mep_design_basis"],
    )


def test_one_bathroom_and_kitchen_build_expected_fixture_and_route_model() -> None:
    model = build_sanitary_route_model(_generator_input(bathrooms=1, include_kitchen=True))
    fixture_types = {fixture.fixture_type for fixture in model.fixtures}
    system_classes = {segment.system_class for segment in model.segments}
    annotation_text = "\n".join(annotation.text for annotation in model.annotations)

    assert {"water_closet", "lavatory", "shower", "floor_drain", "kitchen_sink"}.issubset(fixture_types)
    assert {"supply", "drain", "soil", "vent"}.issubset(system_classes)
    assert "DN100" in annotation_text
    assert "1:100" in annotation_text
    assert {
        segment.slope_label
        for segment in model.segments
        if segment.system_class == "soil" and segment.direction_label != "vertical riser"
    } == {"1:100"}
    assert {
        segment.slope_label
        for segment in model.segments
        if segment.system_class == "drain"
    } == {"1:50"}
    assert "Main Stack" in annotation_text
    assert "Cleanout" in annotation_text
    assert model.source_status == "derived_preliminary"


def test_two_bathrooms_produce_more_fixture_and_route_evidence() -> None:
    one_bath = build_sanitary_route_model(_generator_input(bathrooms=1, include_kitchen=True))
    two_baths = build_sanitary_route_model(_generator_input(bathrooms=2, include_kitchen=True))

    assert len(two_baths.fixtures) > len(one_bath.fixtures)
    assert len(two_baths.segments) > len(one_bath.segments)
    assert two_baths.to_payload()["model_hash"] != one_bath.to_payload()["model_hash"]


def test_zero_origin_rooms_keep_fixture_coordinates_inside_referenced_room() -> None:
    input_data = _generator_input(bathrooms=2, include_kitchen=True)
    source_rooms = input_data.house_ledger["architecture"]["rooms"]
    for room in source_rooms:
        room["x_m"] = 0.0
        room["y_m"] = 0.0

    model = build_sanitary_route_model(input_data)
    room_by_id = {room.room_id: room for room in model.rooms}

    assert all(room.x_m == 0.0 and room.y_m == 0.0 for room in model.rooms)
    for fixture in model.fixtures:
        room = room_by_id[fixture.room_id]
        assert room.x_m <= fixture.x_m <= room.x_m + room.width_m, fixture.fixture_id
        assert room.y_m <= fixture.y_m <= room.y_m + room.length_m, fixture.fixture_id


def test_explicit_fixture_coordinate_outside_referenced_room_fails_closed() -> None:
    input_data = _generator_input(bathrooms=1, include_kitchen=False)
    room = next(
        row
        for row in input_data.house_ledger["architecture"]["rooms"]
        if (row.get("id") or row.get("room_id")) == "bath-1"
    )
    room["x_m"] = 0.0
    room["y_m"] = 0.0
    fixture = input_data.house_ledger["sanitary"]["fixtures"][0]
    fixture["x_m"] = room["width_m"] + 2.0
    fixture["y_m"] = room["length_m"] + 2.0
    fixture["source_ref"] = {
        "source_id": fixture["fixture_id"],
        "source_table": "bim.plumbing_fixture_placements",
        "source_status": "user_provided",
    }

    with pytest.raises(SanitaryRouteModelError, match="outside referenced room"):
        build_sanitary_route_model(input_data)


def test_human_references_keep_source_identity_through_reordering_and_room_crop() -> None:
    from app.services.generators.pipe_layout_generator import PipeLayoutGenerator

    input_data = _generator_input(bathrooms=2, include_kitchen=True)
    model = build_sanitary_route_model(input_data)
    expected_fixtures = {item.fixture_id: item.display_id for item in model.fixtures}
    expected_routes = {item.segment_id: item.display_id for item in model.segments}
    assert len(set(expected_fixtures.values())) == len(expected_fixtures)
    assert len(set(expected_routes.values())) == len(expected_routes)
    # Reorder the frozen model, not upstream synthesis which creates route IDs.
    fixtures, segments = _assign_display_ids(list(reversed(model.fixtures)), list(reversed(model.segments)))
    assert {item.fixture_id: item.display_id for item in fixtures} == expected_fixtures
    assert {item.segment_id: item.display_id for item in segments} == expected_routes
    for room in PipeLayoutGenerator._wet_rooms(model):
        detail = PipeLayoutGenerator()._room_view(model, room.room_id)
        assert all(item.display_id == expected_fixtures[item.fixture_id] for item in detail.fixtures)
        assert all(item.display_id == expected_routes[item.segment_id] for item in detail.segments)


def test_route_model_hash_ignores_run_scoped_source_ids_but_keeps_audit_refs() -> None:
    baseline = build_sanitary_route_model(
        _generator_input(bathrooms=1, include_kitchen=True)
    )
    baseline_fixture = baseline.fixtures[0]
    changed_source_ref = {
        **baseline_fixture.source_ref,
        "source_id": str(uuid.uuid4()),
        "design_run_id": str(uuid.uuid4()),
    }
    rerun = replace(
        baseline,
        fixtures=[
            replace(baseline_fixture, source_ref=changed_source_ref),
            *baseline.fixtures[1:],
        ],
    )

    assert baseline.to_payload()["model_hash"] == rerun.to_payload()["model_hash"]
    assert rerun.to_payload()["fixtures"][0]["source_ref"] == changed_source_ref


def test_route_model_hash_ignores_linked_persistence_ids() -> None:
    baseline = build_sanitary_route_model(
        _generator_input(bathrooms=2, include_kitchen=True)
    )
    room_ids = {
        room.room_id: f"persisted-room-{index:02d}"
        for index, room in enumerate(reversed(baseline.rooms), start=1)
    }
    fixture_ids = {
        fixture.fixture_id: f"persisted-fixture-{index:02d}"
        for index, fixture in enumerate(reversed(baseline.fixtures), start=1)
    }
    segment_ids = {
        segment.segment_id: f"persisted-route-{index:02d}"
        for index, segment in enumerate(reversed(baseline.segments), start=1)
    }
    rerun = replace(
        baseline,
        rooms=[
            replace(room, room_id=room_ids[room.room_id])
            for room in baseline.rooms
        ],
        fixtures=[
            replace(
                fixture,
                fixture_id=fixture_ids[fixture.fixture_id],
                room_id=room_ids[fixture.room_id],
                source_ref={
                    **fixture.source_ref,
                    "source_id": f"rerun-fixture-row-{index:02d}",
                },
            )
            for index, fixture in enumerate(baseline.fixtures, start=1)
        ],
        nodes=[
            replace(
                node,
                node_id=(
                    f"N-{fixture_ids[node.node_id.removeprefix('N-')]}"
                    if node.node_id.removeprefix("N-") in fixture_ids
                    else f"rerun-{node.node_id}"
                ),
            )
            for node in baseline.nodes
        ],
        segments=[
            replace(
                segment,
                segment_id=segment_ids[segment.segment_id],
                fixture_id=(
                    fixture_ids[segment.fixture_id]
                    if segment.fixture_id is not None
                    else None
                ),
                source_ref={
                    **segment.source_ref,
                    "source_id": f"rerun-route-row-{index:02d}",
                },
            )
            for index, segment in enumerate(baseline.segments, start=1)
        ],
        annotations=[
            replace(annotation, annotation_id=f"rerun-{annotation.annotation_id}")
            for annotation in baseline.annotations
        ],
    )

    assert baseline.to_payload()["model_hash"] == rerun.to_payload()["model_hash"]


def test_human_display_ids_are_stable_when_persistence_ids_change() -> None:
    baseline = build_sanitary_route_model(
        _generator_input(bathrooms=2, include_kitchen=True)
    )
    room_ids = {
        room.room_id: f"room-{index:02d}"
        for index, room in enumerate(reversed(baseline.rooms), start=1)
    }
    fixture_ids = {
        fixture.fixture_id: f"fixture-{index:02d}"
        for index, fixture in enumerate(reversed(baseline.fixtures), start=1)
    }
    segment_ids = {
        segment.segment_id: f"route-{index:02d}"
        for index, segment in enumerate(reversed(baseline.segments), start=1)
    }
    rerun_fixtures = [
        replace(
            fixture,
            fixture_id=fixture_ids[fixture.fixture_id],
            room_id=room_ids[fixture.room_id],
            display_id="",
        )
        for fixture in baseline.fixtures
    ]
    rerun_segments = [
        replace(
            segment,
            segment_id=segment_ids[segment.segment_id],
            fixture_id=(
                fixture_ids[segment.fixture_id]
                if segment.fixture_id is not None
                else None
            ),
            display_id="",
        )
        for segment in baseline.segments
    ]
    rerun_fixtures, rerun_segments = _assign_display_ids(
        rerun_fixtures, rerun_segments
    )

    def fixture_key(item: SanitaryFixture) -> tuple[object, ...]:
        return (
            item.floor_number,
            item.fixture_type,
            item.x_m,
            item.y_m,
        )

    def route_key(item: SanitarySegment) -> tuple[object, ...]:
        return (
            item.floor_number,
            item.start_floor_number,
            item.end_floor_number,
            item.system_class,
            tuple(item.points),
            item.diameter_mm,
        )

    assert {
        fixture_key(item): item.display_id for item in baseline.fixtures
    } == {fixture_key(item): item.display_id for item in rerun_fixtures}
    assert {
        route_key(item): item.display_id for item in baseline.segments
    } == {route_key(item): item.display_id for item in rerun_segments}


def test_route_model_hash_changes_when_engineering_content_changes() -> None:
    baseline = build_sanitary_route_model(
        _generator_input(bathrooms=1, include_kitchen=True)
    )
    baseline_fixture = baseline.fixtures[0]
    changed = replace(
        baseline,
        fixtures=[
            replace(
                baseline_fixture,
                drain_diameter_mm=baseline_fixture.drain_diameter_mm + 25,
            ),
            *baseline.fixtures[1:],
        ],
    )

    assert baseline.to_payload()["model_hash"] != changed.to_payload()["model_hash"]


def test_no_fixture_or_wet_room_source_fails_instead_of_placeholder() -> None:
    with pytest.raises(SanitaryRouteModelError):
        build_sanitary_route_model(_generator_input(bathrooms=0, include_kitchen=False))


def test_missing_calculator_fixture_value_fails_instead_of_using_renderer_default() -> None:
    input_data = _generator_input(bathrooms=1, include_kitchen=False)
    input_data.house_ledger["sanitary"]["fixtures"][0].pop("wsfu")

    with pytest.raises(SanitaryRouteModelError, match="wsfu must be numeric"):
        build_sanitary_route_model(input_data)


def test_route_model_consumes_frozen_custom_slope_without_recalculating_it() -> None:
    input_data = _generator_input(bathrooms=1, include_kitchen=False)
    sanitary = input_data.house_ledger["sanitary"]
    sanitary["fixtures"][0]["slope_label"] = "1:75"
    sanitary["route_constraints"]["soil_slope_label"] = "1:75"

    model = build_sanitary_route_model(input_data)

    first_fixture_id = sanitary["fixtures"][0]["fixture_id"]
    fixture_drain = next(
        segment
        for segment in model.segments
        if segment.fixture_id == first_fixture_id
        and segment.system_class in {"drain", "soil"}
    )
    assert fixture_drain.slope_label == "1:75"


def test_every_fixture_has_supply_drain_or_soil_and_vent_coverage() -> None:
    model = build_sanitary_route_model(_generator_input(bathrooms=1, include_kitchen=True))

    for fixture in model.fixtures:
        fixture_segments = [segment for segment in model.segments if segment.fixture_id == fixture.fixture_id]
        if fixture.supply_diameter_mm > 0:
            assert any(segment.system_class == "supply" for segment in fixture_segments), fixture.fixture_id
        assert any(segment.system_class in {"drain", "soil"} for segment in fixture_segments), fixture.fixture_id
        assert any(segment.system_class == "vent" for segment in fixture_segments), fixture.fixture_id

    assert any(node.node_type == "main_stack" for node in model.nodes)
    assert any(node.node_type == "vent_to_roof" for node in model.nodes)
