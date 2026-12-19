"""Floor takeoff for the printed sanitary route register. No purchase allowance."""

import math
from typing import Any


def takeoff_floor(row: dict[str, Any]) -> int:
    start, end = row.get("from_floor"), row.get("to_floor")
    if start is not None and end is not None and start != end:
        return min(start, end)
    level = row.get("floor") if row.get("floor") is not None else start
    if level is None:
        raise ValueError("Sanitary route has no assigned floor")
    return level


def route_quantities(register: dict[str, Any]) -> dict[tuple[int, str, int, str], tuple[int, float]]:
    """Group rounded XYZ axes once. Withhold summaries from legacy XY registers."""
    if not register.get("designed_terminal"):
        return {}
    axes: dict[tuple[int, str, int, str], list[float]] = {}
    seen: set[str] = set()
    for row in register["rows"]:
        identity = row["segment_id"]
        length = row.get("length_m")
        if (not identity or identity in seen or row.get("length_basis") != "source_xyz_centerline"
                or row.get("missing_z") != 0 or type(length) not in (int, float)
                or not math.isfinite(length) or length <= 0):
            raise ValueError(f"Incomplete or duplicate sanitary XYZ axis {identity}")
        seen.add(identity)
        key = takeoff_floor(row), row["system"], row["diameter_mm"], row["slope"] or "—"
        axes.setdefault(key, []).append(length)
    return {key: (len(values), round(math.fsum(values), 3)) for key, values in sorted(axes.items())}
