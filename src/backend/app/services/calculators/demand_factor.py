"""
Demand Factor Calculator
========================
Calculates the total demand load from grouped electrical loads per
วสท. 2001-56 demand factor tables.

Each load group can have a different demand factor depending on load type
and quantity (e.g., power outlets get 0.8 DF for <= 10 units, 0.7 for > 10).
"""

from __future__ import annotations

import logging
from typing import Any

from app.services.calculators.constants import DEMAND_FACTORS

logger = logging.getLogger("scaffold.calculators.demand_factor")


def calculate_demand_factor(load_groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate demand load for grouped electrical loads.

    Each load group is a dict with:
        - name (str): Display name for the group.
        - power_w (float): Power per unit in watts.
        - load_type (str): Type of load — must be a key in DEMAND_FACTORS,
          or "power_outlets" for outlet groups (quantity-based DF).
        - quantity (int, optional): Number of identical units. Default 1.

    Demand factor selection:
        - "power_outlets": uses DEMAND_FACTORS["power_outlets_le10"] (0.8)
          if quantity <= 10, else DEMAND_FACTORS["power_outlets_gt10"] (0.7).
        - All other types: uses DEMAND_FACTORS[load_type] directly.
        - Unknown load types default to factor 1.0.

    Args:
        load_groups: List of load group dicts. Must not be empty.

    Returns:
        Dict with:
        - total_connected_w: Sum of all connected loads in watts.
        - total_demand_w: Sum of demand loads (= connected × DF) in watts.
        - overall_factor: total_demand_w / total_connected_w (0 if zero load).
        - groups: List of per-group results, each containing name,
          connected_w, demand_factor, demand_w.

    Raises:
        ValueError: If load_groups is empty or contains invalid data.

    อ้างอิง: วสท. 2001-56
    """
    if not load_groups:
        raise ValueError("load_groups must not be empty")

    total_connected: float = 0.0
    total_demand: float = 0.0
    group_results: list[dict[str, Any]] = []

    for idx, group in enumerate(load_groups):
        name = group.get("name", f"load_{idx}")
        power_w = group.get("power_w", 0.0)
        if power_w < 0:
            raise ValueError(f"power_w must be non-negative (group '{name}')")

        quantity = group.get("quantity", 1)
        if quantity < 1:
            raise ValueError(f"quantity must be >= 1 (group '{name}')")

        load_type = group.get("load_type", "")
        connected = power_w * quantity

        # Determine demand factor based on load type and quantity
        if load_type == "power_outlets":
            qty: int = group.get("quantity", 1)
            if qty <= 10:
                factor = DEMAND_FACTORS["power_outlets_le10"]
            else:
                factor = DEMAND_FACTORS["power_outlets_gt10"]
        else:
            factor = DEMAND_FACTORS.get(load_type, 1.0)

        demand = connected * factor
        total_connected += connected
        total_demand += demand

        group_results.append({
            "name": name,
            "connected_w": connected,
            "demand_factor": factor,
            "demand_w": demand,
        })

        logger.debug(
            "Group '%s': type=%s qty=%d connected=%.0fW factor=%.2f demand=%.0fW",
            name,
            load_type,
            quantity,
            connected,
            factor,
            demand,
        )

    overall = total_demand / total_connected if total_connected > 0 else 0.0

    logger.info(
        "Demand calc: connected=%.0fW demand=%.0fW overall=%.4f",
        total_connected,
        total_demand,
        overall,
    )

    return {
        "total_connected_w": total_connected,
        "total_demand_w": total_demand,
        "overall_factor": round(overall, 4),
        "groups": group_results,
    }
