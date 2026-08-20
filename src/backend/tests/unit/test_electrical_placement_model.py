from __future__ import annotations

import uuid

from app.services.electrical_placement_model import build_electrical_placement_model


def _room(room_id: str, *, x_m: float, width_m: float) -> dict[str, object]:
    return {
        "id": room_id,
        "boundary_points": [
            {"x_m": x_m, "y_m": 0.0},
            {"x_m": x_m + width_m, "y_m": 0.0},
            {"x_m": x_m + width_m, "y_m": 4.0},
            {"x_m": x_m, "y_m": 4.0},
        ],
    }


def test_placement_model_preserves_calculated_room_inventory_and_controls() -> None:
    run_id = uuid.UUID("10000000-0000-0000-0000-000000000001")
    model = build_electrical_placement_model(
        design_run_id=run_id,
        circuits=[
            {
                "circuit_id": "C-L1",
                "type": "lighting",
                "quantity": 5,
                "room_ids": ["room-a", "room-b"],
                "device_counts_by_room": {"room-a": 2, "room-b": 3},
                "source_ref": {"source_table": "bim.project_specs"},
            }
        ],
        rooms=[
            _room("room-a", x_m=0.0, width_m=4.0),
            _room("room-b", x_m=5.0, width_m=5.0),
        ],
        source_model_hash="electrical-model-v1",
    )

    lights = [item for item in model.placements if item.device_type == "light"]
    switches = [item for item in model.placements if item.device_type == "switch"]
    assert len(lights) == 5
    assert len(switches) == 2
    assert {item.room_id for item in lights} == {"room-a", "room-b"}
    assert sum(item.room_id == "room-a" for item in lights) == 2
    assert sum(item.room_id == "room-b" for item in lights) == 3
    assert all(0.0 < item.x_m < 4.0 for item in lights if item.room_id == "room-a")
    assert all(5.0 < item.x_m < 10.0 for item in lights if item.room_id == "room-b")
    for switch in switches:
        controlled = set(switch.properties["controlled_device_ids"])
        expected = {str(item.id) for item in lights if item.room_id == switch.room_id}
        assert controlled == expected
        assert switch.properties["controlled_device_keys"] == [
            ":".join(
                (
                    item.circuit_key,
                    item.room_id,
                    item.device_type,
                    str(item.properties["device_index"]),
                )
            )
            for item in lights
            if item.room_id == switch.room_id
        ]
    assert model.issues == ()
    assert len(model.model_hash) == 64


def test_placement_model_is_deterministic_but_moves_with_room_geometry() -> None:
    run_id = uuid.UUID("10000000-0000-0000-0000-000000000002")
    circuit = {
        "circuit_id": "C-L1",
        "type": "lighting",
        "quantity": 2,
        "room_ids": ["room-a"],
        "device_counts_by_room": {"room-a": 2},
    }
    first = build_electrical_placement_model(
        design_run_id=run_id,
        circuits=[circuit],
        rooms=[_room("room-a", x_m=0.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )
    repeated = build_electrical_placement_model(
        design_run_id=run_id,
        circuits=[circuit],
        rooms=[_room("room-a", x_m=0.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )
    moved = build_electrical_placement_model(
        design_run_id=run_id,
        circuits=[circuit],
        rooms=[_room("room-a", x_m=8.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )

    assert first == repeated
    assert [item.id for item in first.placements] == [
        item.id for item in moved.placements
    ]
    assert [item.x_m for item in first.placements] != [
        item.x_m for item in moved.placements
    ]
    assert first.model_hash != moved.model_hash


def test_placement_model_hash_is_stable_across_design_run_ids() -> None:
    circuit = {
        "circuit_id": "C-L1",
        "type": "lighting",
        "quantity": 2,
        "room_ids": ["room-a"],
        "device_counts_by_room": {"room-a": 2},
    }
    first = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000010"),
        circuits=[circuit],
        rooms=[_room("room-a", x_m=0.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )
    rerun = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000099"),
        circuits=[circuit],
        rooms=[_room("room-a", x_m=0.0, width_m=4.0)],
        source_model_hash="electrical-model-v1",
    )

    assert [item.id for item in first.placements] != [
        item.id for item in rerun.placements
    ]
    assert first.model_hash == rerun.model_hash


def test_placement_model_reports_missing_geometry_without_inventing_coordinates() -> (
    None
):
    model = build_electrical_placement_model(
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000003"),
        circuits=[
            {
                "circuit_id": "C-L1",
                "type": "lighting",
                "quantity": 1,
                "room_ids": ["room-a"],
            }
        ],
        rooms=[{"id": "room-a"}],
        source_model_hash="electrical-model-v1",
    )

    assert model.placements == ()
    assert model.issues == ("C-L1:room-a:ROOM_BOUNDARY_NEEDS_DATA",)
