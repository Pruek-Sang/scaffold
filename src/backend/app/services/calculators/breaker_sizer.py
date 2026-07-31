"""
Breaker Sizing Calculator
=========================
Selects the minimum standard MCB (Miniature Circuit Breaker) rating
that can safely carry the load current per วสท. 2001-56.

MCB ratings follow standard Thai practice: 6, 10, 16, 20, 25, 32, 40, 50, 63 A.
"""

from __future__ import annotations

import logging
import math

from app.services.calculators.constants import MCB_RATINGS, SERVICE_BREAKER_RATINGS

logger = logging.getLogger("scaffold.calculators.breaker_sizer")


def select_breaker(
    load_current_a: float,
    continuous: bool = False,
) -> tuple[float, float]:
    """Select the minimum standard MCB rating >= load current.

    If continuous=True, applies a 1.25 continuous load factor to the
    current before breaker selection per วสท. 2001-56 §4.6.

    Iterates over standard MCB ratings in ascending order and returns
    the first rating that meets or exceeds the load current.

    Args:
        load_current_a: Load current in amperes. Must be non-negative.
        continuous: Whether the load is continuous (>=3 hours). Default False.
            If True, multiplies load_current_a by 1.25 before selection.

    Returns:
        Tuple of:
        - mcb_rating_a: Selected MCB rating in amperes.
        - utilization_pct: Load current as a percentage of MCB rating
          (indicates how fully loaded the breaker is).

    Raises:
        ValueError: If the load is invalid or no standard MCB in the table
            can carry the adjusted current.

    อ้างอิง: วสท. 2001-56 §4.6 (continuous load)
    """
    return _select_standard_rating(
        load_current_a,
        continuous=continuous,
        ratings=MCB_RATINGS,
        equipment_name="MCB",
    )


def select_main_breaker(
    load_current_a: float,
    continuous: bool = False,
) -> tuple[float, float]:
    """Select the minimum standard main/service breaker rating."""
    return _select_standard_rating(
        load_current_a,
        continuous=continuous,
        ratings=SERVICE_BREAKER_RATINGS,
        equipment_name="main/service breaker",
    )


def _select_standard_rating(
    load_current_a: float,
    *,
    continuous: bool,
    ratings: list[float],
    equipment_name: str,
) -> tuple[float, float]:
    if not math.isfinite(load_current_a):
        raise ValueError("Load current must be finite")
    if load_current_a < 0:
        raise ValueError("Load current must be non-negative")
    if load_current_a == 0.0:
        return (ratings[0], 0.0)

    adjusted = load_current_a * 1.25 if continuous else load_current_a
    logger.debug(
        "select_standard_rating: equipment=%s, load_current_a=%s, "
        "continuous=%s, adjusted=%s",
        equipment_name,
        load_current_a,
        continuous,
        adjusted,
    )

    for rating in ratings:
        if rating >= adjusted:
            utilization = (load_current_a / rating) * 100.0
            logger.debug(
                "Selected %s %s A for load=%s A (utilization=%.1f%%)",
                equipment_name,
                rating,
                load_current_a,
                utilization,
            )
            return (rating, utilization)

    largest = ratings[-1]
    raise ValueError(
        f"No standard {equipment_name} satisfies the adjusted load current "
        f"{adjusted:g} A; largest table rating is {largest:g} A"
    )
