"""Source-driven preliminary residential room program generation."""

from __future__ import annotations

from typing import Any, Mapping, TypedDict


ROOM_DIMENSION_DECIMAL_PLACES = 2


class RoomProgramDefinition(TypedDict):
    """A room requested by the Brief program before spatial packing."""

    room_code: str
    name: str
    room_type: str
    sort_order: int
    floor_number: int
    width_m: float
    length_m: float
    dimension_source: str
    dimension_rule: str


ROOM_DIMENSIONS_M: dict[str, tuple[float, float]] = {
    "living_room": (4.0, 5.0),
    "kitchen": (3.0, 3.0),
    "bedroom": (4.0, 4.0),
    "bathroom": (2.0, 2.5),
    "dining_room": (3.0, 4.0),
    "utility": (2.0, 2.0),
    "parking": (3.0, 5.5),
    "hallway": (1.5, 4.0),
}


def _definition(
    room_code: str,
    name: str,
    room_type: str,
    floor_number: int,
    sort_order: int,
    *,
    width_m: float | None = None,
    length_m: float | None = None,
    dimension_source: str | None = None,
    dimension_rule: str | None = None,
) -> RoomProgramDefinition:
    default_width, default_length = ROOM_DIMENSIONS_M[room_type]
    resolved_source = dimension_source or (
        "brief" if width_m is not None and length_m is not None else "standard_preliminary"
    )
    return RoomProgramDefinition(
        room_code=room_code,
        name=name,
        room_type=room_type,
        sort_order=sort_order,
        floor_number=floor_number,
        width_m=width_m if width_m is not None else default_width,
        length_m=length_m if length_m is not None else default_length,
        dimension_source=resolved_source,
        dimension_rule=dimension_rule
        or (
            "program.room_dimensions"
            if resolved_source == "brief"
            else f"residential_preliminary.{room_type}"
        ),
    )


def normalize_room_dimension_overrides(
    raw: Any,
) -> dict[str, tuple[float, float]]:
    """Normalize optional Brief room dimensions keyed by room code or type."""
    if isinstance(raw, dict) and "value" in raw:
        raw = raw["value"]
    if not isinstance(raw, Mapping):
        return {}

    overrides: dict[str, tuple[float, float]] = {}
    for key, value in raw.items():
        if isinstance(value, dict) and "value" in value:
            value = value["value"]
        if not isinstance(value, Mapping):
            continue
        width = value.get("width_m", value.get("width"))
        length = value.get("length_m", value.get("length"))
        try:
            width_m = float(width)
            length_m = float(length)
        except (TypeError, ValueError):
            continue
        if width_m <= 0 or length_m <= 0:
            continue
        overrides[str(key).strip().lower()] = (width_m, length_m)
    return overrides


def build_residential_room_program(
    *,
    floor_count: int,
    bedroom_count: int,
    bathroom_count: int,
    car_count: int,
    dimension_overrides: Mapping[str, tuple[float, float]] | None = None,
) -> list[list[RoomProgramDefinition]]:
    """Build a deterministic engineer-editable room program from Brief counts.

    This function decides which rooms belong to each floor, but it does not
    position them. Spatial variants are handled later by ``layout_engine``.
    """
    if floor_count < 1:
        raise ValueError("floor_count must be at least 1")
    if bedroom_count < 1:
        raise ValueError("bedroom_count must be at least 1")
    if bathroom_count < 1:
        raise ValueError("bathroom_count must be at least 1")
    if car_count < 0:
        raise ValueError("car_count cannot be negative")

    per_floor: list[list[RoomProgramDefinition]] = [
        [] for _ in range(floor_count)
    ]
    sort_order = 1
    dimension_overrides = {
        str(key).strip().lower(): value
        for key, value in (dimension_overrides or {}).items()
    }

    def add(
        room_code: str,
        name: str,
        room_type: str,
        floor_number: int,
        *,
        width_m: float | None = None,
        length_m: float | None = None,
    ) -> None:
        nonlocal sort_order
        override = dimension_overrides.get(room_code.lower())
        if override is None:
            override = dimension_overrides.get(room_type.lower())
        if override is not None:
            width_m, length_m = override
            dimension_source = "brief"
            dimension_rule = f"program.room_dimensions.{room_code}"
        else:
            dimension_source = None
            dimension_rule = None
        per_floor[floor_number - 1].append(
            _definition(
                room_code,
                name,
                room_type,
                floor_number,
                sort_order,
                width_m=width_m,
                length_m=length_m,
                dimension_source=dimension_source,
                dimension_rule=dimension_rule,
            )
        )
        sort_order += 1

    # Shared residential spaces remain a preliminary baseline. Their geometry
    # can be edited by an engineer without changing the Brief-owned counts.
    add("LIV-01", "Living Room", "living_room", 1)
    add("KIT-01", "Kitchen", "kitchen", 1)
    add("DIN-01", "Dining Room", "dining_room", 1)
    add("UTL-01", "Utility Room", "utility", 1)

    if car_count > 0:
        add(
            "PARK-01",
            "Parking",
            "parking",
            1,
            width_m=max(3.0 * car_count, 3.0),
            length_m=5.5,
        )
        per_floor[0][-1]["dimension_source"] = "calculated_from_brief"
        per_floor[0][-1]["dimension_rule"] = "parking_width=3.0m*parking_count"

    bedroom_floors = [1] if floor_count == 1 else list(range(2, floor_count + 1))
    for index in range(bedroom_count):
        floor_number = bedroom_floors[index % len(bedroom_floors)]
        add(
            f"BED-{index + 1:02d}",
            f"Bedroom {index + 1}",
            "bedroom",
            floor_number,
        )

    # Keep one accessible wet room on the ground floor, then distribute
    # remaining bathrooms across occupied upper floors.
    for index in range(bathroom_count):
        if index == 0 or floor_count == 1:
            floor_number = 1
        else:
            floor_number = 2 + ((index - 1) % (floor_count - 1))
        add(
            f"BATH-{index + 1:02d}",
            f"Bathroom {index + 1}",
            "bathroom",
            floor_number,
        )

    for floor_number in range(2, floor_count + 1):
        if per_floor[floor_number - 1]:
            add(
                f"HALL-{floor_number:02d}",
                f"Hallway Floor {floor_number}",
                "hallway",
                floor_number,
            )

    return per_floor
