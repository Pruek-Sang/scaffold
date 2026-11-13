"""Captured export coordinates and fixture extents remain source-owned."""
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

import pytest
from shapely.affinity import rotate, translate
from shapely.geometry import box

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_package_contract import (
    _fixture_coordination_envelope, _floor_device_coordination_bounds,
)


@pytest.fixture
def composition():
    path = Path(__file__).parents[1] / "fixtures/phase28i_expanded_sanitary_source_20261025.json"
    body = path.read_bytes()
    assert sha256(body).hexdigest() == "308fd51a230aee7424b347b6261fbf67abefa5de513f1127fa3a4fd59a64bd7b"
    return asdict(GeneratorInput.from_dict(json.loads(body)).dxf_composition)


def test_actual_floor_bounds_include_all_room_vertices_and_roomless_devices(composition):
    before = deepcopy(composition)
    assert len(composition["floors"]) == 2 and len(composition["devices"]) == 92
    assert any(row["room_id"] is None for row in composition["devices"])
    for floor in composition["floors"]:
        number = floor["floor_number"]
        points = [tuple(vertex[:2]) for room in floor["rooms"] for vertex in room["boundary_vertices"]]
        points.extend((row["x_mm"], row["y_mm"]) for row in composition["devices"]
                      if row["floor_number"] == number)
        expected = (min(x for x, _ in points), min(y for _, y in points),
                    max(x for x, _ in points), max(y for _, y in points))
        assert _floor_device_coordination_bounds(composition, number, composition["devices"]) == expected
    assert composition == before


@pytest.mark.parametrize("axis", ("x_mm", "y_mm"))
@pytest.mark.parametrize("invalid", (None, True, float("nan"), float("inf"), "invalid", 10**1000))
def test_actual_device_invalid_or_partial_position_cannot_become_origin(composition, axis, invalid):
    device = composition["devices"][0]
    number = device["floor_number"]
    device[axis] = invalid
    with pytest.raises(ValueError, match="Floor device coordination extent requires finite source coordinates"):
        _floor_device_coordination_bounds(composition, number, composition["devices"])
    assert device[axis] is invalid


@pytest.mark.parametrize("transport", (Decimal, Fraction, str))
def test_actual_device_numeric_transport_does_not_change_extents(composition, transport):
    before = deepcopy(composition)
    device = composition["devices"][0]
    number = device["floor_number"]
    expected = _floor_device_coordination_bounds(composition, number, composition["devices"])
    for axis in ("x_mm", "y_mm"):
        device[axis] = transport(str(device[axis]))
    assert _floor_device_coordination_bounds(composition, number, composition["devices"]) == expected
    assert before["floors"] == composition["floors"]


@pytest.mark.parametrize("rotation", (0., 37., 90., 180., 270.))
def test_all_actual_fixture_envelopes_match_independent_rotated_source_geometry(composition, rotation):
    before = deepcopy(composition)
    assert len(composition["fixtures"]) == 13
    for original in composition["fixtures"]:
        fixture = deepcopy(original)
        fixture["rotation_deg"] = rotation
        width, depth = fixture["presentation"]["width_mm"], fixture["presentation"]["depth_mm"]
        footprint = translate(rotate(box(-width/2, -depth/2, width/2, depth/2), rotation, origin=(0, 0)),
                              xoff=fixture["x_mm"], yoff=fixture["y_mm"])
        assert _fixture_coordination_envelope(fixture) == pytest.approx(footprint.bounds, abs=1e-9)
    assert composition == before


@pytest.mark.parametrize("field", ("x_mm", "y_mm", "width_mm", "depth_mm", "rotation_deg"))
@pytest.mark.parametrize("invalid", (None, True, float("nan"), float("inf"), "invalid", 10**1000))
def test_actual_fixture_invalid_source_fails_with_its_identity(composition, field, invalid):
    fixture = composition["fixtures"][0]
    target = fixture["presentation"] if field in {"width_mm", "depth_mm"} else fixture
    target[field] = invalid
    with pytest.raises(ValueError) as failure:
        _fixture_coordination_envelope(fixture)
    assert str(failure.value) == f"CAD_WET_ROOM_DETAIL_FOOTPRINT_INVALID: {fixture['fixture_id']}"
    assert target[field] is invalid
