"""Read room geometry, identity and profile inputs shared by house disciplines."""
from __future__ import annotations

import math
from typing import Any


def _nested(data: dict[str, Any], *path: str, default: Any = None) -> Any:
    current: Any = data
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def _room_area(room: dict[str, Any]) -> float | None:
    area = room.get("area_m2")
    if area is not None:
        parsed_area = float(area)
        return parsed_area if math.isfinite(parsed_area) and parsed_area > 0 else None
    dimensions = room.get("dimensions")
    dimensions = dimensions if isinstance(dimensions, dict) else {}
    width = room.get("width_m", room.get("width", dimensions.get("width_m")))
    length = room.get(
        "length_m",
        room.get("length", dimensions.get("length_m")),
    )
    if width is None or length is None:
        return None
    parsed_width = float(width)
    parsed_length = float(length)
    if (
        not math.isfinite(parsed_width)
        or not math.isfinite(parsed_length)
        or parsed_width <= 0
        or parsed_length <= 0
    ):
        return None
    return parsed_width * parsed_length


def _room_floor(room: dict[str, Any]) -> int:
    return max(int(room.get("floor_number") or room.get("floor_level") or 1), 1)


def _room_key(room: dict[str, Any]) -> str:
    room_type = (
        str(room.get("type") or room.get("room_type") or "general").strip().lower()
    )
    return {
        "living": "living_room",
        "dining": "dining_room",
        "utility": "utility_room",
    }.get(room_type, room_type)


def _profile_rules(spec: dict[str, Any], discipline: str) -> dict[str, Any]:
    """Return effective rules from the same source included in the basis hash."""
    from app.services.mep_design_basis import effective_mep_rules

    rules = effective_mep_rules(spec, discipline)
    if not isinstance(rules, dict):
        raise TypeError(f"{discipline} MEP rules must be a mapping")
    return rules
