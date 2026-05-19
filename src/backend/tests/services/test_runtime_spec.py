"""
Unit tests for ``compile_runtime_house_spec`` — no DB required.
========================================================================
Tests:
  1. User values preserved (north orientation, 50 sqw land area, 2 floors).
  2. Defaults applied when missing (orientation -> south with is_assumption=True).
  3. assumptions() method returns expected fields.
  4. Full round-trip with canonical brief values.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from unittest.mock import MagicMock

from app.models.bim_core import Floor, ProjectSpec, Room
from app.schemas.runtime_house_spec import FieldSource, RuntimeHouseSpec
from app.services.runtime_spec import compile_runtime_house_spec


# ── Helpers ─────────────────────────────────────────────────────────────────


def _make_stub_spec(spec_json: dict) -> ProjectSpec:
    """Create a minimal stubbed ProjectSpec with the given spec_json."""
    spec = MagicMock(spec=ProjectSpec)
    spec.id = uuid.uuid4()
    spec.version = 1
    spec.spec_json = spec_json
    return spec


def _make_stub_room(
    room_code: str,
    name: str,
    room_type: str,
    floor_number: int = 1,
    area_sqm: float | None = None,
) -> Room:
    """Create a minimal stubbed Room with a stubbed Floor."""
    floor = MagicMock(spec=Floor)
    floor.id = uuid.uuid4()
    floor.project_id = uuid.uuid4()
    floor.floor_number = floor_number
    floor.name = f"Floor {floor_number}"
    floor.created_at = datetime.utcnow()

    room = MagicMock(spec=Room)
    room.id = uuid.uuid4()
    room.room_code = room_code
    room.name = name
    room.room_type = room_type
    room.floor = floor
    room.floor_id = floor.id
    room.area_sqm = area_sqm
    room.name_th = None
    room.width_m = None
    room.length_m = None
    return room


# ── Tests ────────────────────────────────────────────────────────────────────


class TestRuntimeSpecAdapter:
    """Suite: compile_runtime_house_spec() behaviour."""

    def test_user_values_preserved(self) -> None:
        """User-provided values should be preserved with source=user."""
        spec_json: dict = {
            "program": {
                "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 4, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                "occupants": {"value": 5, "source": "user", "confidence": 1.0},
                "has_solar": {"value": True, "source": "user", "confidence": 1.0},
                "has_ev": {"value": True, "source": "user", "confidence": 1.0},
                "structure_type": {"value": "steel_frame", "source": "user", "confidence": 1.0},
                "roof_type": {"value": "gable_roof", "source": "user", "confidence": 1.0},
                "wall_type": {"value": "lightweight_concrete", "source": "user", "confidence": 1.0},
                "budget_thb": {"value": 3000000.0, "source": "user", "confidence": 1.0},
            },
            "site": {
                "area_sqw": {"value": 50, "source": "user", "confidence": 1.0},
                "front_orientation": {"value": "north", "source": "user", "confidence": 1.0},
                "front_setback_m": {"value": 5.0, "source": "user", "confidence": 1.0},
                "back_setback_m": {"value": 3.0, "source": "user", "confidence": 1.0},
                "side_setback_m": {"value": 2.0, "source": "user", "confidence": 1.0},
                "car_count": {"value": 2, "source": "user", "confidence": 1.0},
            },
        }
        rooms = [
            _make_stub_room("R01", "Master Bedroom", "bedroom", floor_number=1),
            _make_stub_room("R02", "Living Room", "living_room", floor_number=1),
        ]
        spec = _make_stub_spec(spec_json)
        result = compile_runtime_house_spec(spec, rooms)

        # Check values preserved
        assert result.floors.value == 2
        assert result.bedroom_count.value == 4
        assert result.bathroom_count.value == 3
        assert result.occupants.value == 5
        assert result.has_solar.value is True
        assert result.has_ev.value is True
        assert result.orientation.value == "north"
        assert result.land_area_sqw.value == 50
        assert result.front_setback_m.value == 5.0
        assert result.structure_type.value == "steel_frame"

        # Check provenance is USER (not system_default)
        assert result.floors.provenance.source == FieldSource.USER
        assert result.orientation.provenance.source == FieldSource.USER
        assert result.floors.provenance.is_assumption is False

        # Check rooms preserved
        assert len(result.rooms) == 2
        assert result.rooms[0].name == "Master Bedroom"
        assert result.rooms[1].room_type == "living_room"

    def test_system_defaults_applied_when_missing(self) -> None:
        """Missing fields should fall back to system defaults with assumption flag."""
        spec_json: dict = {"program": {"floor_count": {"value": 1, "source": "user", "confidence": 1.0}}, "site": {}}
        rooms: list[Room] = []
        spec = _make_stub_spec(spec_json)
        result = compile_runtime_house_spec(spec, rooms)

        # User values
        assert result.floors.value == 1
        assert result.floors.provenance.source == FieldSource.USER

        # System defaults
        assert result.orientation.value == "south"
        assert result.orientation.provenance.source == FieldSource.SYSTEM_DEFAULT
        assert result.orientation.provenance.is_assumption is True
        assert result.orientation.provenance.standard_ref is not None

        assert result.occupants.value == 4
        assert result.occupants.provenance.is_assumption is True

        assert result.land_area_sqw.value == 80.0
        assert result.land_area_sqw.provenance.is_assumption is True

        assert result.has_solar.value is False
        assert result.has_ev.value is False
        assert result.budget_thb.value == 0.0

    def test_assumptions_method(self) -> None:
        """assumptions() should return only fields with is_assumption=True."""
        spec_json: dict = {"program": {"floor_count": {"value": 2, "source": "user", "confidence": 1.0}, "occupants": {"value": 6, "source": "user", "confidence": 1.0}}, "site": {}}
        rooms: list[Room] = []
        spec = _make_stub_spec(spec_json)
        result = compile_runtime_house_spec(spec, rooms)

        assumed = result.assumptions()

        # floors=2 and occupants=6 are user-provided — NOT assumptions
        assert "floors" not in assumed
        assert "occupants" not in assumed

        # The rest should be assumptions
        for field in (
            "bedroom_count",
            "bathroom_count",
            "has_solar",
            "has_ev",
            "car_count",
            "land_area_sqw",
            "orientation",
            "front_setback_m",
            "back_setback_m",
            "side_setback_m",
            "budget_thb",
            "structure_type",
            "roof_type",
            "wall_type",
        ):
            assert field in assumed, f"{field} should be in assumptions"

    def test_full_round_trip_with_canonical_brief_values(self) -> None:
        """Full round-trip: compile -> to_calculator_payload() -> flat dict."""
        spec_json: dict = {
            "program": {
                "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 2, "source": "user", "confidence": 1.0},
                "occupants": {"value": 4, "source": "user", "confidence": 1.0},
                "has_solar": {"value": True, "source": "user", "confidence": 1.0},
                "has_ev": {"value": False, "source": "user", "confidence": 1.0},
                "structure_type": {"value": "concrete_frame", "source": "user", "confidence": 1.0},
                "roof_type": {"value": "hip_roof", "source": "user", "confidence": 1.0},
                "wall_type": {"value": "brick_plaster", "source": "user", "confidence": 1.0},
                "budget_thb": {"value": 2500000.0, "source": "user", "confidence": 1.0},
            },
            "site": {
                "area_sqw": {"value": 100, "source": "user", "confidence": 1.0},
                "front_orientation": {"value": "east", "source": "user", "confidence": 1.0},
                "front_setback_m": {"value": 4.0, "source": "user", "confidence": 1.0},
                "back_setback_m": {"value": 2.5, "source": "user", "confidence": 1.0},
                "side_setback_m": {"value": 1.5, "source": "user", "confidence": 1.0},
                "car_count": {"value": 2, "source": "user", "confidence": 1.0},
            },
        }
        rooms = [
            _make_stub_room("R01", "Living Room", "living_room", 1),
            _make_stub_room("R02", "Bedroom 1", "bedroom", 2),
        ]
        spec = _make_stub_spec(spec_json)
        runtime = compile_runtime_house_spec(spec, rooms)

        # Round-trip to flat payload
        payload = runtime.to_calculator_payload()
        assert isinstance(payload, dict)
        assert payload["floors"] == 2
        assert payload["bedroom_count"] == 3
        assert payload["orientation"] == "east"
        assert payload["land_area_sqw"] == 100
        assert payload["has_solar"] is True
        assert payload["has_ev"] is False
        assert payload["budget_thb"] == 2500000.0

        # Rooms in payload (calculator expects "type" key)
        assert len(payload["rooms"]) == 2
        assert payload["rooms"][0]["name"] == "Living Room"
        assert payload["rooms"][1]["type"] == "bedroom"

        # model_dump round-trip
        dumped = runtime.model_dump(mode="json")
        assert "orientation" in dumped
        assert dumped["orientation"]["value"] == "east"
        assert dumped["orientation"]["provenance"]["source"] == "user"

        restored = RuntimeHouseSpec.model_validate(dumped)
        assert restored.orientation.value == "east"
        assert restored.assumptions() == runtime.assumptions()

    def test_backward_compat_flat_scalars(self) -> None:
        """Backward compatible: raw scalars (without value dict) still work."""
        spec_json: dict = {
            "program": {
                "floor_count": 2,
                "bedroom_count": 3,
            },
            "site": {
                "area_sqw": 75,
                "front_orientation": "west",
            },
        }
        rooms: list[Room] = []
        spec = _make_stub_spec(spec_json)
        result = compile_runtime_house_spec(spec, rooms)

        assert result.floors.value == 2
        assert result.bedroom_count.value == 3
        assert result.land_area_sqw.value == 75.0
        assert result.orientation.value == "west"

        # Provenance from wrapper should be USER, confidence 1.0
        assert result.floors.provenance.source == FieldSource.USER
        assert result.floors.provenance.confidence == 1.0
