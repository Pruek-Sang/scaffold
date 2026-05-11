"""
Breaker Sizing Calculator
=========================
Selects the minimum standard MCB (Miniature Circuit Breaker) rating
that can safely carry the load current per วสท. 2001-56.

MCB ratings follow standard Thai practice: 6, 10, 16, 20, 25, 32, 40, 50, 63 A.
"""

from __future__ import annotations

import logging

from app.services.calculators.constants import MCB_RATINGS

logger = logging.getLogger("scaffold.calculators.breaker_sizer")


def select_breaker(load_current_a: float) -> tuple[float, float]:
    """Select the minimum standard MCB rating >= load current.

    Iterates over standard MCB ratings in ascending order and returns
    the first rating that meets or exceeds the load current.

    Args:
        load_current_a: Load current in amperes. Must be non-negative.

    Returns:
        Tuple of:
        - mcb_rating_a: Selected MCB rating in amperes.
        - utilization_pct: Load current as a percentage of MCB rating
          (indicates how fully loaded the breaker is).

    Raises:
        ValueError: If load_current_a is negative.

    อ้างอิง: วสท. 2001-56
    """
    if load_current_a < 0:
        raise ValueError("Load current must be non-negative")
    if load_current_a == 0.0:
        return (MCB_RATINGS[0], 0.0)

    for rating in MCB_RATINGS:
        if rating >= load_current_a:
            utilization = (load_current_a / rating) * 100.0
            logger.debug(
                "Selected MCB %s A for load=%s A (utilization=%.1f%%)",
                rating,
                load_current_a,
                utilization,
            )
            return (rating, utilization)

    # Exceeds largest rating — return largest with utilization > 100%
    largest = MCB_RATINGS[-1]
    utilization = (load_current_a / largest) * 100.0
    logger.warning(
        "Load current %s A exceeds largest MCB %s A (utilization=%.1f%%)",
        load_current_a,
        largest,
        utilization,
    )
    return (largest, utilization)
