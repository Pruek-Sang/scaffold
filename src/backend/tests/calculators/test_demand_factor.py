"""
Unit tests for demand_factor.py — demand factor calculation.

Tests:
  - Single load group with known demand factor
  - Multiple groups with different factors
  - Power outlet quantity-based DF (≤10 vs >10)
  - Unknown load types default to DF=1.0
  - Edge cases: empty groups, zero-power loads
"""

from __future__ import annotations

import pytest

from app.services.calculators.demand_factor import calculate_demand_factor


class TestDemandFactor:
    """Tests for calculate_demand_factor function."""

    def test_single_lighting_group(self) -> None:
        """Single lighting group: 1000 W, DF=1.0 → demand = 1000 W."""
        result = calculate_demand_factor([
            {"name": "Lighting", "power_w": 1000.0, "load_type": "lighting", "quantity": 1},
        ])
        assert result["total_connected_w"] == 1000.0
        assert result["total_demand_w"] == 1000.0
        assert result["overall_factor"] == 1.0
        assert len(result["groups"]) == 1
        assert result["groups"][0]["demand_factor"] == 1.0

    def test_five_power_outlet_groups(self) -> None:
        """5 groups at 2000 W each, DF=0.8 (≤10 outlets each)."""
        groups = [
            {"name": f"Outlet_{i}", "power_w": 2000.0, "load_type": "power_outlets", "quantity": 5}
            for i in range(5)
        ]
        result = calculate_demand_factor(groups)
        # Each: 2000 * 5 = 10000 connected
        # Total connected: 5 * 10000 = 50000
        # Each demand: 10000 * 0.8 = 8000
        # Total demand: 5 * 8000 = 40000
        # Overall: 40000 / 50000 = 0.8
        assert result["total_connected_w"] == 50000.0
        assert result["total_demand_w"] == 40000.0
        assert result["overall_factor"] == 0.8

    def test_power_outlet_quantity_gt10(self) -> None:
        """Power outlet with quantity > 10 → DF = 0.7."""
        result = calculate_demand_factor([
            {"name": "Many Outlets", "power_w": 100.0, "load_type": "power_outlets", "quantity": 15},
        ])
        assert result["groups"][0]["demand_factor"] == 0.7
        # connected: 100 * 15 = 1500
        # demand: 1500 * 0.7 = 1050
        assert result["total_demand_w"] == 1050.0

    def test_power_outlet_quantity_le10(self) -> None:
        """Power outlet with quantity = 10 → DF = 0.8."""
        result = calculate_demand_factor([
            {"name": "Some Outlets", "power_w": 100.0, "load_type": "power_outlets", "quantity": 10},
        ])
        assert result["groups"][0]["demand_factor"] == 0.8

    def test_mixed_load_types(self) -> None:
        """Mixed load types with different demand factors."""
        groups = [
            {"name": "Lights", "power_w": 3000.0, "load_type": "lighting", "quantity": 1},
            {"name": "AC", "power_w": 5000.0, "load_type": "air_conditioner", "quantity": 2},
            {"name": "Outlets", "power_w": 500.0, "load_type": "power_outlets", "quantity": 8},
        ]
        result = calculate_demand_factor(groups)
        # Lighting: 3000 * 1.0 = 3000
        # AC: 5000*2=10000 * 1.0 = 10000
        # Outlets: 500*8=4000 * 0.8 = 3200
        # Total connected: 3000 + 10000 + 4000 = 17000
        # Total demand: 3000 + 10000 + 3200 = 16200
        # Overall: 16200/17000 = 0.9529
        assert result["total_connected_w"] == 17000.0
        assert result["total_demand_w"] == 16200.0
        assert result["overall_factor"] == pytest.approx(0.9529, rel=1e-3)
        assert len(result["groups"]) == 3

    def test_unknown_load_type_defaults_to_1(self) -> None:
        """Unknown load type → DF = 1.0."""
        result = calculate_demand_factor([
            {"name": "Unknown", "power_w": 5000.0, "load_type": "special_machine", "quantity": 1},
        ])
        assert result["groups"][0]["demand_factor"] == 1.0
        assert result["total_demand_w"] == 5000.0

    def test_multiple_quantities(self) -> None:
        """Quantity multiplies connected load."""
        result = calculate_demand_factor([
            {"name": "Pumps", "power_w": 1500.0, "load_type": "pump", "quantity": 3},
        ])
        assert result["total_connected_w"] == 4500.0
        assert result["total_demand_w"] == 4500.0  # DF=1.0 for pump

    def test_zero_power(self) -> None:
        """Zero power → connected=0, demand=0."""
        result = calculate_demand_factor([
            {"name": "Spare", "power_w": 0.0, "load_type": "lighting", "quantity": 1},
        ])
        assert result["total_connected_w"] == 0.0
        assert result["total_demand_w"] == 0.0
        assert result["overall_factor"] == 0.0

    # ── Input validation ─────────────────────────────────────────────

    def test_empty_groups_raises(self) -> None:
        """Empty list raises ValueError."""
        with pytest.raises(ValueError, match="load_groups must not be empty"):
            calculate_demand_factor([])

    def test_negative_power_raises(self) -> None:
        """Negative power raises ValueError."""
        with pytest.raises(ValueError, match="power_w must be non-negative"):
            calculate_demand_factor([
                {"name": "Bad", "power_w": -500.0, "load_type": "lighting", "quantity": 1},
            ])

    def test_quantity_lt_one_raises(self) -> None:
        """Quantity < 1 raises ValueError."""
        with pytest.raises(ValueError, match="quantity must be >= 1"):
            calculate_demand_factor([
                {"name": "Bad", "power_w": 1000.0, "load_type": "lighting", "quantity": 0},
            ])
