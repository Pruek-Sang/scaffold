"""Entry steps from real levels: how many risers join the outside ground to the entry platform.

The basis is frozen with a new Run, so a Run without it keeps the steps it was issued with. A flush entry has no
steps. A single riser goes straight onto the platform. The ground level is a design level, not a survey.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.services.calculators.stair_geometry import StairDesignProfile

KEY = "entry_stair"
RULE = "SCAFFOLD-ENTRY-STAIR/1"
TREAD_M = 0.30
FLUSH_M = 0.02
# A flush platform is paving on the ground, not a step.
PAVING_M = 0.10
# A house whose Brief gives no ground level stands this much above the ground.
ASSUMED_RISE_M = 0.15


@dataclass(frozen=True)
class EntryFlight:
    """Risers from the ground to the platform. Steps are listed from the platform outwards."""

    ground_m: float
    platform_m: float
    riser_count: int
    rise_m: float

    @property
    def step_tops_m(self) -> list[float]:
        return [round(self.platform_m - index * self.rise_m, 4) for index in range(1, self.riser_count)]


def entry_basis(floor_level_m: float, draft: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The levels that a new Run freezes, with their source."""
    level = float(floor_level_m)
    if not math.isfinite(level):
        raise ValueError("Entry steps need a finite floor level")
    if draft and (draft.get("site") or {}).get("datum") == "WCS_FILLED_GROUND" and level >= 0:
        ground, source = 0.0, "house_draft_filled_ground"
    else:
        ground, source = round(min(level - ASSUMED_RISE_M, 0.0), 4), "assumed_ground"
    return {"rule": RULE, "ground_level_m": ground, "ground_source": source, "tread_m": TREAD_M,
            "target_rise_m": StairDesignProfile().target_rise_mm / 1000}


def read_basis(snapshot: Mapping[str, Any]) -> dict[str, Any] | None:
    basis = snapshot.get(KEY)
    if basis is None:
        return None
    if not isinstance(basis, dict) or basis.get("rule") != RULE:
        raise ValueError("Unknown entry step rule in this Run")
    return basis


def entry_flight(basis: Mapping[str, Any], platform_m: float) -> EntryFlight:
    ground, target = float(basis["ground_level_m"]), float(basis["target_rise_m"])
    height = round(platform_m - ground, 4)
    if height < -FLUSH_M:
        raise ValueError("The entry platform is below the outside ground")
    count = 0 if height <= FLUSH_M else math.ceil(height / target - 1e-6)
    return EntryFlight(ground, platform_m, count, round(height / count, 6) if count else 0.0)
