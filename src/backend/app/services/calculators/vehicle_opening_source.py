"""Validate intentionally unframed draft vehicle bays in frozen CAD inputs."""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence, cast

from app.services.calculators.opening_layout import (
    OPENING_EDGE_CLEARANCE_M, VEHICLE_OPEN_FRONT_RULE, VEHICLE_OPEN_FRONT_SUBTYPE,
)


def validate_vehicle_opening_sources(floors: Sequence[Mapping[str, Any]]) -> frozenset[str]:
    """Authenticate the aperture only, not height clearance or actual vehicle access."""
    validated: set[str] = set()
    owners: set[str] = set()
    for floor in floors:
        for opening in floor.get("openings", ()):
            props = opening.get("properties")
            if (opening.get("opening_subtype") != VEHICLE_OPEN_FRONT_SUBTYPE
                    and not (isinstance(props, Mapping) and props.get("source_rule") == VEHICLE_OPEN_FRONT_RULE)):
                continue
            identity = str(opening.get("id") or "")
            err = f"VEHICLE_OPENING_SOURCE: {identity}"
            if (not identity or identity in validated or floor.get("floor_number") != 1
                    or not isinstance(props, Mapping) or props.get("source_rule") != VEHICLE_OPEN_FRONT_RULE
                    or props.get("source_status") != "derived_preliminary"
                    or opening.get("opening_type") != "opening"
                    or opening.get("opening_subtype") != VEHICLE_OPEN_FRONT_SUBTYPE
                    or not floor.get("floor_id") or str(opening.get("floor_id")) != str(floor["floor_id"])
                    or any(opening.get(key) is not None for key in (
                        "connects_to_room_id", "swing_side", "swing_direction", "catalog_ref"))
                    or any(props.get(key) is not None for key in (
                        "assembly_profile", "section_assembly_profile", "assembly_catalog_ref", "assembly_input_ref"))):
                raise ValueError(f"{err}: contradictory unframed aperture provenance")

            owner = str(opening.get("room_id") or "")
            rooms = [room for room in floor.get("rooms", ()) if str(room.get("id")) == owner]
            walls = floor.get("wall_segments", ())
            hosts = [wall for wall in walls
                     if str(wall.get("id")) == str(opening.get("host_wall_segment_id") or "")]
            if (not owner or owner in owners or len(rooms) != 1 or len(hosts) != 1
                    or rooms[0].get("room_type") not in {"parking", "garage"}
                    or str(rooms[0].get("floor_id")) != str(floor["floor_id"])
                    or str(hosts[0].get("room_id")) != owner
                    or str(hosts[0].get("floor_id")) != str(floor["floor_id"])
                    or hosts[0].get("is_exterior") is not True or hosts[0].get("segment_order") != 1):
                raise ValueError(f"{err}: source parking room or exterior frontage wall does not match")

            def number(value: object) -> float:
                if type(value) not in (int, float):
                    raise ValueError(f"{err}: invalid source dimension")
                numeric = cast(int | float, value)
                if not math.isfinite(numeric):
                    raise ValueError(f"{err}: invalid source dimension")
                return float(numeric)

            host = hosts[0]
            start_x, start_y, end_x, end_y, wall_height = (
                number(host.get(f"{key}_mm")) for key in ("start_x", "start_y", "end_x", "end_y", "height"))
            front_y = min(number(wall.get(key)) for wall in walls for key in ("start_y_mm", "end_y_mm"))
            width, height, sill, offset = (number(opening.get(f"{key}_mm"))
                for key in ("width", "height", "sill_height", "position_along_wall"))
            edge = OPENING_EDGE_CLEARANCE_M * 1000
            if (abs(start_y-front_y) > .001 or abs(end_y-front_y) > .001
                    or width <= 0 or abs(width + 2*edge - (end_x-start_x)) > .001
                    or abs(offset-edge) > .001 or sill != 0 or not 0 < height <= wall_height):
                raise ValueError(f"{err}: aperture disagrees with frontage or host geometry")
            validated.add(identity)
            owners.add(owner)
    return frozenset(validated)
