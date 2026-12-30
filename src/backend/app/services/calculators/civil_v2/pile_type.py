"""One name for the pile of a cap, used by the plans, the schedules and the calculation report.

The 220 mm outline is the I-22 pile that the capacity and the price book assume. It is a square I section, not a
round pile. The engineer and the pile maker confirm the type, the length and the capacity.
"""
from __future__ import annotations

import re
from typing import Any

_ROUND = re.compile(r"Ø(\d+(?:\.\d+)?)\s*mm piles")


def pile_type(size_mm: float) -> str:
    """Short type for tables and callouts."""
    return "I-22" if abs(float(size_mm) - 220.0) < 0.5 else f"{float(size_mm):g} mm"


def pile_outline(size_mm: float) -> str:
    """Type with the outline in plan. Another size has no type in the frozen design."""
    size = float(size_mm)
    return f"{pile_type(size)} ({size:g}×{size:g} มม.)" if pile_type(size) == "I-22" else f"ขนาด {size:g} มม. ยังไม่ระบุชนิด"


def reinforcement_callout(text: Any) -> str:
    """Bar text of a footing. Saved Runs call the square pile round, so only that word changes in print."""
    return _ROUND.sub(lambda found: f"{pile_type(float(found[1]))} piles", str(text or ""))


__all__ = ["pile_outline", "pile_type", "reinforcement_callout"]
