"""
Runtime House Spec Schema — Wave 2 Data Contract
=================================================
Pydantic models for the runtime house specification with field-level
provenance tracking. Each value carries its source, confidence, and
assumption status so that downstream consumers (calculator engine,
export pipeline) know exactly where every input came from.

Design:
  - FieldSource enum: categorises how a value entered the system.
  - FieldProvenance: per-value attribution metadata.
  - ProvenancedValue: value + provenance pair — the atomic unit.
  - RuntimeHouseSpec: full spec with all fields typed as ProvenancedValue.
  - RoomRuntime: room representation with its own provenance.

References:
  - ADR-002: project_specs as source of truth
  - ADR-004: polymorphic result tracking
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class FieldSource(str, Enum):
    """Categorises how a field value entered the system."""

    USER = "user"
    ENGINEER = "engineer"
    SYSTEM_DEFAULT = "system_default"
    CALCULATION = "calculation"
    INFERRED = "inferred"


class SolarIntent(str, Enum):
    """Lifecycle intent for residential solar provision."""

    NONE = "none"
    READY = "ready"
    INSTALLED = "installed"


class SolarSystemType(str, Enum):
    """Supported preliminary solar system topologies."""

    ON_GRID = "on_grid"
    OFF_GRID = "off_grid"


class FieldProvenance(BaseModel):
    """Attribution metadata for a single field value.

    Attributes:
        source: How the value entered the system.
        confidence: Numeric confidence score (0.0-1.0). None if unknown.
        is_assumption: True when the value is a system default/guess.
        source_ref: Optional reference to a source standard or document.
        standard_ref: Optional citation of the standard that defines this default.
    """

    source: FieldSource
    confidence: float | None = None
    is_assumption: bool = False
    source_ref: str | None = None
    standard_ref: str | None = None


class ProvenancedValue(BaseModel):
    """A value with its provenance metadata.

    Examples:
        >>> ProvenancedValue(value=2, provenance=FieldSource(source=FieldSource.USER))
        >>> ProvenancedValue(
        ...     value=4,
        ...     provenance=FieldSource(
        ...         source=FieldSource.SYSTEM_DEFAULT,
        ...         is_assumption=True,
        ...         standard_ref="วสท. 2001-56 §4.1",
        ...     ),
        ... )
    """

    value: Any
    provenance: FieldProvenance


class RoomRuntime(BaseModel):
    """Room representation with provenance.

    Attributes:
        id: UUID (string form for JSON serialisation).
        name: English room name.
        name_th: Thai room name (optional).
        room_type: Room type classification.
        floor_level: Which floor this room is on (0-based).
        area_sqm: Room area in square metres (optional).
        provenance: Source of this room's data.
    """

    id: str
    name: str
    name_th: str | None = None
    room_type: str
    floor_level: int
    area_sqm: float | None = None
    width_m: float | None = None
    length_m: float | None = None
    provenance: FieldProvenance


class RuntimeHouseSpec(BaseModel):
    """Full runtime house specification with provenance on every field.

    Every top-level parameter is a ProvenancedValue so downstream consumers
    can inspect confidence, source, and assumption status per field.

    Attributes:
        floors: Number of floors.
        bedroom_count: Number of bedrooms.
        bathroom_count: Number of bathrooms.
        occupants: Number of occupants.
        has_solar: Whether solar PV is included.
        has_ev: Whether EV charger is included.
        car_count: Number of cars (for parking/electrical design).
        land_area_sqw: Land area in square wah.
        orientation: Front orientation (e.g. south, north).
        front_setback_m: Front setback in metres.
        back_setback_m: Back setback in metres.
        side_setback_m: Side setback in metres.
        budget_thb: Project budget in Thai Baht (optional).
        structure_type: Structural system type.
        roof_type: Roof type.
        wall_type: Wall construction type.
        rooms: List of room runtime objects.
        engineer_overrides: Engineer-provided overrides keyed by field path.
    """

    floors: ProvenancedValue
    bedroom_count: ProvenancedValue
    bathroom_count: ProvenancedValue
    occupants: ProvenancedValue
    has_solar: ProvenancedValue
    solar_intent: ProvenancedValue
    solar_system_type: ProvenancedValue
    has_ev: ProvenancedValue
    car_count: ProvenancedValue
    land_area_sqw: ProvenancedValue
    orientation: ProvenancedValue
    front_setback_m: ProvenancedValue
    back_setback_m: ProvenancedValue
    side_setback_m: ProvenancedValue
    budget_thb: ProvenancedValue
    structure_type: ProvenancedValue
    roof_type: ProvenancedValue
    wall_type: ProvenancedValue
    rooms: list[RoomRuntime] = Field(default_factory=list)
    electrical: dict[str, Any] = Field(default_factory=dict)
    sanitary: dict[str, Any] = Field(default_factory=dict)
    hvac: dict[str, Any] = Field(default_factory=dict)
    civil: dict[str, Any] = Field(default_factory=dict)
    solar: dict[str, Any] = Field(default_factory=dict)
    ev: dict[str, Any] = Field(default_factory=dict)
    standard_profile: dict[str, Any] = Field(default_factory=dict)
    engineer_overrides: dict[str, Any] = Field(default_factory=dict)

    def assumptions(self) -> list[str]:
        """Return list of field names where ``is_assumption`` is True.

        Useful for the export pipeline to annotate drawings with
        assumption markers (e.g. "*default value" labels).

        Returns:
            Sorted list of top-level field names with assumption status.
        """
        assumed: list[str] = []
        for field_name in self.model_fields_set:
            if field_name in (
                "rooms",
                "hvac",
                "electrical",
                "sanitary",
                "civil",
                "solar",
                "ev",
                "standard_profile",
                "engineer_overrides",
            ):
                continue
            pv: ProvenancedValue | None = getattr(self, field_name, None)
            if isinstance(pv, ProvenancedValue) and pv.provenance.is_assumption:
                assumed.append(field_name)
        # Also check rooms with assumption provenance
        for room in self.rooms:
            if room.provenance.is_assumption:
                assumed.append(f"room:{room.name}")
        return sorted(assumed)

    def to_calculator_payload(self) -> dict[str, Any]:
        """Convert to flat dict that ``calculate_house()`` expects.

        Strips provenance wrappers and returns a plain dict compatible
        with the calculator engine's HouseSpec format. This ensures
        backward compatibility during the Wave 2 transition period.

        Returns:
            Flat dict with raw values (no ProvenancedValue wrappers).
        """
        payload: dict[str, Any] = {}
        for field_name in self.model_fields_set:
            if field_name in ("engineer_overrides",):
                continue
            if field_name == "rooms":
                payload["rooms"] = [
                    {
                        "name": r.name,
                        "id": r.id,
                        "width": r.width_m or 3.0,
                        "length": r.length_m or 4.0,
                        "area_m2": r.area_sqm,
                        "type": r.room_type,
                        "floor_number": r.floor_level,
                    }
                    for r in self.rooms
                ]
                continue
            if field_name in (
                "hvac",
                "electrical",
                "sanitary",
                "civil",
                "solar",
                "ev",
                "standard_profile",
            ):
                payload[field_name] = getattr(self, field_name)
                continue
            pv: ProvenancedValue | None = getattr(self, field_name, None)
            if isinstance(pv, ProvenancedValue):
                payload[field_name] = pv.value
        # Apply engineer_overrides on top
        payload.update(self.engineer_overrides)
        return payload
