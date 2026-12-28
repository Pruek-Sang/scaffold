"""Compare the calculated structure of two runs and prove that the loads belong to the current rooms."""

from __future__ import annotations

import math
from typing import Any

FRAME_FIELDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "columns_v2": ("column_label", ("x_m", "y_m", "z_bottom_m", "height_m", "section_width_m", "section_depth_m")),
    "beams_v2": ("beam_code", ("start_x_m", "start_y_m", "end_x_m", "end_y_m", "top_z_m")),
}
# Sizes and loads that follow the rooms. They may change after a swap and must return with it.
SIZED_FIELDS: dict[str, tuple[str, tuple[str, ...]]] = {
    # The width follows the headroom of the rooms below. The depth follows the loads.
    "beams_v2": ("beam_code", ("width_m", "depth_m", "service_dead_kn_m", "service_live_kn_m")),
    "foundations_v2": ("footing_code", (
        "x_m", "y_m", "width_m", "length_m", "depth_m", "service_p_kn", "factored_pu_kn",
    )),
}


def _rows(geometry: dict[str, Any], fields: dict[str, tuple[str, tuple[str, ...]]]) -> dict[tuple[str, ...], Any]:
    ancillary = geometry["ancillary_geometry"]
    rows: dict[tuple[str, ...], Any] = {}
    for name, (label, keys) in fields.items():
        # A snapshot from before Civil V2 has no such members.
        for row in ancillary.get(name) or []:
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
    return problems + _support_problems(civil["civil_v2"], geometry)


def _support_problems(civil: dict[str, Any], geometry: dict[str, Any]) -> list[str]:
    """Replay the roof bearings and compare each foundation with the soil value and forces of this run."""
    problems = []
    framing = civil["framing"]
    distribution = framing.get("roof_distribution")
    declared = (civil.get("load_path_scope") or {}).get("roof_member_reactions")
    # Historical snapshots have no member-level claim. A claimed path must be replayable.
    if declared == "VERIFIED_PRELIMINARY" and (
        not isinstance(distribution, dict) or distribution.get("method") != "member_to_carrier_to_support"
        or distribution.get("member_reactions") != declared or not distribution.get("supports")
    ):
        problems.append(
            f"Roof load path: run {geometry.get('design_run_id')} missing or inconsistent "
            "framing.roof_distribution.supports"
        )
    elif distribution:
        from app.services.calculators.civil_v2.framing_load_path import verify_roof_distribution
        from app.services.calculators.roof_member_support import verify_roof_member_supports

        try:
            verify_roof_distribution(framing)
            verify_roof_member_supports(framing, geometry)
        except (KeyError, TypeError, ValueError) as exc:
            problems.append(f"Roof load path: {exc}")
    allowable = ((civil.get("profile") or {}).get("soil") or {}).get("allowable_bearing_kpa")
    drawn = {str(row["footing_code"]): row
             for row in (geometry.get("ancillary_geometry") or {}).get("foundations_v2") or []}
    for row in civil.get("foundations") or []:
        code = str(row["footing_code"])
        placed = drawn.get(code)
        if placed is None or placed.get("service_p_kn") != row.get("service_p_kn"):
            problems.append(f"Foundation {code} carries the force of another frame")
        bearing = row.get("bearing") or {}
        if "allowable_kpa" not in bearing or allowable is None:
            # A pile cap does not bear on the soil value. Its piles have their own capacity.
            loads, capacity = row.get("pile_reactions_service_kn"), row.get("pile_safe_load_kn")
            if loads and capacity and row.get("passed") and max(loads) > float(capacity) + 1e-3:
                problems.append(f"Foundation {code} exceeds the pile capacity but is marked as passed")
            continue
        if not math.isclose(float(bearing["allowable_kpa"]), float(allowable), abs_tol=1e-9):
            problems.append(f"Foundation {code} uses the soil value of another run")
        pressure = bearing.get("q_max_unrounded_kpa")
        if pressure is not None and bearing.get("passed") and float(pressure) > float(allowable):
            problems.append(f"Foundation {code} exceeds the allowable soil pressure before rounding")
    return problems


def failed_members(civil: dict[str, Any]) -> set[str]:
    """Beams, columns and foundations that fail their own calculation."""
    from app.services.calculators.structural_document import foundation_failures

    data = civil["civil_v2"]
    return {f"Beam {row['beam_code']}" for row in data["beam_designs"] if not row["passed"]} | {
        f"Column {row['column_label']}" for row in data.get("column_designs") or [] if not row["passed"]} | {
        f"Foundation {code}" for code in foundation_failures(data)}
