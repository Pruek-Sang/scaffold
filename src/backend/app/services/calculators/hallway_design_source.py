"""Validate and replay structured, spec-bound preliminary hallway decisions."""
from __future__ import annotations

from copy import deepcopy
import json
from typing import Any
import uuid

from app.services.calculators.bounded_room_layout import TICKS_PER_M, _ticks
from app.services.calculators.residential_site_program import HALLWAY_EXTENSION_RULE, PRELIMINARY_PROFILES
from app.services.calculators.room_program import ROOM_DIMENSION_DECIMAL_PLACES, RoomProgramDefinition


def _read_hallway_record(text: str, *, spec_id: uuid.UUID, profile_id: str) -> dict[str, Any]:
    error = "NEEDS_ENGINEER_RECONFIRMATION: invalid recorded preliminary hallway design"
    try:
        data: Any = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise ValueError(error) from exc
    profiles = dict(PRELIMINARY_PROFILES)
    if (not isinstance(data, dict) or set(data) != {"rule", "source_spec_id", "profile_id", "rooms"}
            or data["rule"] != HALLWAY_EXTENSION_RULE or data["source_spec_id"] != str(spec_id)
            or data["profile_id"] != profile_id or profile_id not in profiles
            or not isinstance(data["rooms"], list) or not data["rooms"]):
        raise ValueError(error)
    return data


def rebind_hallway_design(text: str, *, source_spec_id: uuid.UUID,
        target_spec_id: uuid.UUID, profile_id: str) -> str:
    """Change only ownership; the materializer must still validate every room."""
    data = _read_hallway_record(text, spec_id=source_spec_id, profile_id=profile_id)
    data["source_spec_id"] = str(target_spec_id)
    return json.dumps(data, sort_keys=True, allow_nan=False)


def restore_hallway_design(program: list[list[RoomProgramDefinition]], text: str, *,
        spec_id: uuid.UUID, profile_id: str) -> list[list[RoomProgramDefinition]]:
    """Do not infer lengths from prose or accept foreign/changed source records."""
    error = "NEEDS_ENGINEER_RECONFIRMATION: invalid recorded preliminary hallway design"
    data = _read_hallway_record(text, spec_id=spec_id, profile_id=profile_id)
    profiles = dict(PRELIMINARY_PROFILES)
    restored = deepcopy(program)
    rows = {(row["floor_number"], row["room_code"]): row for floor in restored for row in floor}
    for row in rows.values():
        if row["dimension_source"] == "standard_preliminary" and row["room_type"] in profiles[profile_id]:
            row["width_m"], row["length_m"] = profiles[profile_id][row["room_type"]]
            row["dimension_rule"] = f"{profile_id}.{row['room_type']}"
    seen = set()
    for entry in data["rooms"]:
        if (not isinstance(entry, dict) or set(entry) != {"floor_number", "room_code", "width_m",
                "initial_length_m", "length_m"} or type(entry["floor_number"]) is not int
                or not isinstance(entry["room_code"], str)):
            raise ValueError(error)
        key = (entry["floor_number"], entry["room_code"])
        selected_row = rows.get(key)
        if key in seen or selected_row is None or selected_row["room_type"] != "hallway":
            raise ValueError(error)
        seen.add(key)
        values = [entry[field] for field in ("width_m", "initial_length_m", "length_m")]
        if any(type(value) not in (int, float) for value in values):
            raise ValueError(error)
        try:
            width, initial, length = map(_ticks, values)
        except ValueError as exc:
            raise ValueError(error) from exc
        expected_width, expected_initial = map(_ticks, profiles[profile_id]["hallway"])
        if (width != expected_width or initial != expected_initial or length <= initial
                or length % (TICKS_PER_M // 10**ROOM_DIMENSION_DECIMAL_PLACES)):
            raise ValueError(error)
        if selected_row["dimension_source"] == "protected_source":
            if (_ticks(selected_row["width_m"]), _ticks(selected_row["length_m"])) != (width, length):
                raise ValueError(error)
        elif selected_row["dimension_source"] == "standard_preliminary":
            selected_row["width_m"], selected_row["length_m"] = float(entry["width_m"]), float(entry["length_m"])
            selected_row["dimension_rule"] = HALLWAY_EXTENSION_RULE
        else:
            raise ValueError(error)
    return restored
