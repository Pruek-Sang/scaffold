"""
Conduit Sizing Calculator
=========================
Selects the minimum PVC conduit size that can accommodate the given
wire bundle while keeping the fill ratio at or below 40% per มอก. 11.

Uses cross-sectional area of insulated wires (THW) and PVC conduit
internal areas from standard Thai conduit sizes.
"""

from __future__ import annotations

import logging

from app.services.calculators.constants import (
    CONDUIT_FILL_LIMIT,
    CONDUIT_INTERNAL_AREA,
    WIRE_INSULATED_AREA,
)

logger = logging.getLogger("scaffold.calculators.conduit_sizer")


def select_conduit(wire_sizes_mm2: list[float]) -> tuple[float, float, bool]:
    """Select the smallest PVC conduit with fill ratio <= 40%.

    Sums the insulated area of all wires, then iterates over standard
    conduit sizes (smallest to largest) until the fill ratio is within
    the 40% limit per มอก. 11.

    Args:
        wire_sizes_mm2: List of wire cross-sections in mm². Each size must
            exist in WIRE_INSULATED_AREA. Must not be empty.

    Returns:
        Tuple of:
        - conduit_size_mm: Nominal conduit diameter in mm.
        - fill_pct: Actual fill percentage.
        - within_limit: True if fill_pct <= 40%, False otherwise.

    Raises:
        ValueError: If wire_sizes_mm2 is empty, or no valid wire sizes
            are found in WIRE_INSULATED_AREA.

    อ้างอิง: มอก. 11
    """
    if not wire_sizes_mm2:
        raise ValueError("wire_sizes_mm2 must not be empty")

    total_wire_area = 0.0
    unresolved: list[float] = []
    for size in wire_sizes_mm2:
        area = WIRE_INSULATED_AREA.get(size)
        if area is None:
            unresolved.append(size)
        else:
            total_wire_area += area

    if unresolved:
        prefix = (
            "No valid wire sizes; "
            if len(unresolved) == len(wire_sizes_mm2)
            else ""
        )
        raise ValueError(
            prefix
            + "wire sizes are missing from WIRE_INSULATED_AREA: "
            + ", ".join(f"{size:g}" for size in unresolved)
        )

    if total_wire_area <= 0.0:
        raise ValueError(
            "No valid wire sizes provided; "
            f"available sizes: {sorted(WIRE_INSULATED_AREA.keys())}"
        )

    fill_limit_pct = CONDUIT_FILL_LIMIT * 100.0  # 40%

    for conduit_size in sorted(CONDUIT_INTERNAL_AREA.keys()):
        internal_area = CONDUIT_INTERNAL_AREA[conduit_size]
        fill_pct = (total_wire_area / internal_area) * 100.0
        if fill_pct <= fill_limit_pct:
            logger.debug(
                "Selected conduit %s mm (fill=%.1f%%) for %d wires",
                conduit_size,
                fill_pct,
                len(wire_sizes_mm2),
            )
            return (conduit_size, fill_pct, True)

    # Exceeds largest conduit — return largest with overfill warning
    largest = max(CONDUIT_INTERNAL_AREA.keys())
    fill_pct = (total_wire_area / CONDUIT_INTERNAL_AREA[largest]) * 100.0
    logger.warning(
        "Wire fill %.1f%% exceeds largest conduit %s mm — overfill condition",
        fill_pct,
        largest,
    )
    return (largest, fill_pct, False)
