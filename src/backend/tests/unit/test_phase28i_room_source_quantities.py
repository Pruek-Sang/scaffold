"""Actual recorded room-source geometry: omissions/drift/overlap cannot pass totals."""
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tests.helpers.room_program_source_readback import read_room_source_quantities


@pytest.fixture
def actual():
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json").read_bytes()
    assert sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return json.loads(raw)["runtime_snapshot"]["architecture_geometry"]


def test_actual_source_room_polygons_and_decimal_inventory_are_exact(actual):
    before = deepcopy(actual)
    record = read_room_source_quantities(actual)
    assert len(record["room_areas_m2"]) == 11
    assert Decimal(record["room_inventory_area_m2"]) == Decimal("125.5")
    assert Decimal(record["ground_room_area_m2"]) == Decimal("66.5")
    assert actual == before


def test_persisted_room_rounding_does_not_round_the_measured_coverage():
    source = {
        "floors": [{"id": "floor", "floor_number": 1}],
        "rooms": [{"id": "room", "floor_id": "floor", "width_m": 4.28,
                   "length_m": 4.19, "area_sqm": 17.93}],
        "boundaries": [
            {"room_id": "room", "floor_id": "floor", "vertex_order": index, "x_m": x, "y_m": y}
            for index, (x, y) in enumerate(((0, 0), (4.28, 0), (4.28, 4.19), (0, 4.19)), 1)
        ],
    }
    assert Decimal(read_room_source_quantities(source)["ground_room_area_m2"]) == Decimal("17.9332")
    source["rooms"][0]["area_sqm"] = 17.94
    with pytest.raises(AssertionError, match="ROOM_QUANTITY_SOURCE_AREA"):
        read_room_source_quantities(source)


@pytest.mark.parametrize("mutation,reason", [
    ("missing_room", "ROOM_QUANTITY_ORPHAN_BOUNDARY"),
    ("duplicate_room", "ROOM_QUANTITY_SOURCE_INVENTORY"),
    ("missing_ring", "ROOM_QUANTITY_SOURCE_RING"),
    ("width", "ROOM_QUANTITY_SOURCE_AREA"),
    ("area", "ROOM_QUANTITY_SOURCE_AREA"),
    ("boundary_floor", "ROOM_QUANTITY_BOUNDARY_FLOOR_OR_ARC"),
    ("overlap", "ROOM_QUANTITY_SOURCE_OVERLAP"),
])
def test_actual_quantity_reader_rejects_corrupted_source(actual, mutation, reason):
    room = actual["rooms"][0]
    identity = room["id"]
    if mutation == "missing_room":
        actual["rooms"].pop(0)
    elif mutation == "duplicate_room":
        actual["rooms"].append(deepcopy(room))
    elif mutation == "missing_ring":
        actual["boundaries"] = [row for row in actual["boundaries"] if row["room_id"] != identity]
    elif mutation == "width":
        room["width_m"] += .1
    elif mutation == "area":
        room["area_sqm"] += .1
    elif mutation == "boundary_floor":
        boundary = next(row for row in actual["boundaries"] if row["room_id"] == identity)
        boundary["floor_id"] = "not-the-source-floor"
    else:
        other = next(row for row in actual["rooms"] if row["id"] != identity and row["floor_id"] == room["floor_id"])
        first = [row for row in actual["boundaries"] if row["room_id"] == identity]
        second = [row for row in actual["boundaries"] if row["room_id"] == other["id"]]
        dx = min(row["x_m"] for row in second) - min(row["x_m"] for row in first)
        dy = min(row["y_m"] for row in second) - min(row["y_m"] for row in first)
        for row in first:
            row["x_m"] += dx
            row["y_m"] += dy
    with pytest.raises(AssertionError, match=reason):
        read_room_source_quantities(actual)
