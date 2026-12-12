"""Preliminary defaults. Never represent these values as owner or engineer input."""
import math
from types import MappingProxyType
from typing import Any

RESIDENTIAL_BRIEF_PROFILE = "residential_brief_v1"
RESIDENTIAL_PROGRAM = MappingProxyType({
    "floor_count": 2,
    "bedroom_count": 3,
    "bathroom_count": 2,
    "occupant_count": 4,
    "parking_count": 0,
    "target_house_area_m2": 120.0,
})

# Preserve historical behavior for unversioned specs outside Brief Mode.
LEGACY_PROGRAM = MappingProxyType({"floor_count": 1, "parking_count": 1})

# Preliminary Thai residential profile 2026-v1. Frozen project rules take precedence.
PRELIMINARY_PUMP_HEAD_M = 20.0


def checked_pump_head_m(value: Any) -> float:
    """Reject unusable declared heads instead of replacing zero with an assumption."""
    try:
        head = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("NEEDS_CLARIFICATION: invalid pump_head_m") from exc
    if isinstance(value, bool) or not math.isfinite(head) or head <= 0:
        raise ValueError("NEEDS_CLARIFICATION: invalid pump_head_m")
    return head
