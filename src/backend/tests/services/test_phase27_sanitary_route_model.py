"""Phase 27F sanitary route model regression tests."""

from __future__ import annotations

import uuid

import pytest

from app.services.generators import GeneratorInput
from app.services.generators.sanitary_route_model import (
    SanitaryRouteModelError,
    build_sanitary_route_model,
)
from app.services.house_source_ledger import build_house_source_ledger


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
    calc_results = {
        "sanitary": {
            "daily_demand_l": 800,
            "fixture_count": bathrooms * 4 + (1 if include_kitchen else 0),
            "dfu_total": bathrooms * 9 + (2 if include_kitchen else 0),
        }
    }
    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="Route Model House",
        project_code="RM-001",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        boq_items=[],
        spec_json={"version": 1},
    )
    return GeneratorInput(
        project_id=project_id,
        project_name="Route Model House",
        project_code="RM-001",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        spec_json={"version": 1, "lod_level": 200},
        house_ledger=ledger,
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


def test_no_fixture_or_wet_room_source_fails_instead_of_placeholder() -> None:
    with pytest.raises(SanitaryRouteModelError):
        build_sanitary_route_model(_generator_input(bathrooms=0, include_kitchen=False))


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
