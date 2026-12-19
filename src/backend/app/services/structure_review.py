"""Compare the calculated structure of two runs and prove that the loads belong to the current rooms."""

from __future__ import annotations

import math
from typing import Any

FRAME_FIELDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "columns_v2": ("column_label", ("x_m", "y_m", "z_bottom_m", "height_m", "section_width_m", "section_depth_m")),
    "beams_v2": ("beam_code", ("start_x_m", "start_y_m", "end_x_m", "end_y_m", "top_z_m", "width_m")),
}
# Sizes and loads that follow the rooms. They may change after a swap and must return with it.
SIZED_FIELDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "beams_v2": ("beam_code", ("depth_m", "service_dead_kn_m", "service_live_kn_m")),
    "foundations_v2": ("footing_code", ("x_m", "y_m", "width_m", "length_m", "depth_m")),
}


def _rows(geometry: dict[str, Any], fields: dict[str, tuple[str, tuple[str, ...]]]) -> dict[tuple[str, ...], Any]:
    ancillary = geometry["ancillary_geometry"]
    rows: dict[tuple[str, ...], Any] = {}
    for name, (label, keys) in fields.items():
        for row in ancillary[name]:
            rows[name, str(row[label]), str(row.get("floor_number"))] = [row.get(key) for key in keys]
    return rows


def _differences(before: dict[tuple[str, ...], Any], after: dict[tuple[str, ...], Any]) -> list[str]:
    def same(a: Any, b: Any) -> bool:
        return a == b or (a is not None and b is not None and math.isclose(a, b, abs_tol=1e-4))

    return [
        f"{key[0].removesuffix('_v2')} {key[1]}" for key in sorted(before.keys() | after.keys())
        if key not in before or key not in after
        or not all(same(a, b) for a, b in zip(before[key], after[key], strict=True))
    ]


def frame_changes(source: dict[str, Any], current: dict[str, Any]) -> list[str]:
    """Name every column and beam that moved. A room swap keeps the frame."""
    return _differences(_rows(source, FRAME_FIELDS), _rows(current, FRAME_FIELDS))


def member_changes(source: dict[str, Any], current: dict[str, Any]) -> list[str]:
    """Name every member whose position, size or load differs."""
    before, after = ({**_rows(data, FRAME_FIELDS), **_sized(data)} for data in (source, current))
    return _differences(before, after)


def _sized(geometry: dict[str, Any]) -> dict[tuple[str, ...], Any]:
    return {(f"{key[0]} size", *key[1:]): value for key, value in _rows(geometry, SIZED_FIELDS).items()}


def load_problems(civil: dict[str, Any], geometry: dict[str, Any]) -> list[str]:
    """Reject loads that were calculated for other rooms, types or areas."""
    loads = {str(row["room_id"]): row for row in civil["civil_v2"]["framing"]["room_loads"]}
    rooms = {str(row["id"]): row for row in geometry["rooms"]}
    problems = [f"Room {rooms[key]['room_code']} has no load" for key in sorted(rooms.keys() - loads.keys())]
    problems += [f"Load {loads[key]['room_code']} belongs to another plan" for key in sorted(loads.keys() - rooms.keys())]
    for key in sorted(rooms.keys() & loads.keys()):
        room, load = rooms[key], loads[key]
        if (str(room["room_type"]).lower() != load["room_type"]
                or not math.isclose(float(room["area_sqm"]), float(load["area_m2"]), abs_tol=1e-6)
                or not math.isclose(float(load["live_load_exact_kn"]),
                                    float(load["area_m2"]) * float(load["live_load_kn_m2"]), abs_tol=1e-6)):
            problems.append(f"Room {room['room_code']} carries the load of another room type or area")
    return problems


def failed_members(civil: dict[str, Any]) -> set[str]:
    data = civil["civil_v2"]
    return {str(row["beam_code"]) for row in data["beam_designs"] if not row["passed"]}
