"""
Unit tests for boq.py — Bill of Quantities.
"""

from __future__ import annotations

import pytest

from app.services.calculators.boq import (
    concrete_volume,
    line_total,
    paint_quantity,
    pipe_boq,
    qty_from_area,
    qty_from_length,
    rebar_weight,
    wire_boq,
)


class TestQtyFromLength:
    """Tests for qty_from_length function."""

    def test_standard_waste(self) -> None:
        """10 m × 1.10 = 11.0 m."""
        assert qty_from_length(10.0) == 11.0

    def test_custom_waste(self) -> None:
        """10 m × 1.05 = 10.5 m."""
        assert qty_from_length(10.0, waste_factor=1.05) == 10.5

    def test_no_waste(self) -> None:
        """Waste factor = 1.0."""
        assert qty_from_length(10.0, waste_factor=1.0) == 10.0

    def test_negative_length_raises(self) -> None:
        """Negative length raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            qty_from_length(-5.0)

    def test_waste_below_one_raises(self) -> None:
        """Waste < 1 raises."""
        with pytest.raises(ValueError, match="must be >= 1.0"):
            qty_from_length(10.0, waste_factor=0.9)


class TestQtyFromArea:
    """Tests for qty_from_area function."""

    def test_standard_waste(self) -> None:
        """20 m² × 1.05 = 21.0 m²."""
        assert qty_from_area(20.0) == 21.0

    def test_custom_waste(self) -> None:
        """20 m² × 1.10 = 22.0 m²."""
        assert qty_from_area(20.0, waste_factor=1.10) == 22.0

    def test_negative_area_raises(self) -> None:
        """Negative area raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            qty_from_area(-5.0)


class TestPipeBOQ:
    """Tests for pipe_boq function."""

    def test_three_segments(self) -> None:
        """5 + 3 + 2 = 10 × 1.10 = 11.0 m."""
        assert pipe_boq([5.0, 3.0, 2.0]) == 11.0

    def test_custom_waste(self) -> None:
        """5 + 5 = 10 × 1.05 = 10.5 m."""
        assert pipe_boq([5.0, 5.0], waste_factor=1.05) == 10.5

    def test_empty_list_raises(self) -> None:
        """Empty list raises."""
        with pytest.raises(ValueError, match="must not be empty"):
            pipe_boq([])

    def test_negative_segment_raises(self) -> None:
        """Negative segment raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            pipe_boq([5.0, -3.0])


class TestWireBOQ:
    """Tests for wire_boq function."""

    def test_single_circuit(self) -> None:
        """10 m × 3 conductors = 30 × 1.10 = 33 m."""
        result = wire_boq([
            {"route_length_m": 10.0, "conductor_count": 3},
        ])
        assert result == 33.0

    def test_multiple_circuits(self) -> None:
        """Circuit 1: 10 × 2 = 20, Circuit 2: 15 × 3 = 45 → total 65 × 1.10 = 71.5."""
        result = wire_boq([
            {"route_length_m": 10.0, "conductor_count": 2},
            {"route_length_m": 15.0, "conductor_count": 3},
        ])
        assert result == 71.5

    def test_empty_list_raises(self) -> None:
        """Empty list raises."""
        with pytest.raises(ValueError, match="must not be empty"):
            wire_boq([])

    def test_invalid_conductor_count_raises(self) -> None:
        """Conductor count < 1 raises."""
        with pytest.raises(ValueError, match="must be >= 1"):
            wire_boq([{"route_length_m": 10.0, "conductor_count": 0}])


class TestConcreteVolume:
    """Tests for concrete_volume function."""

    def test_slab(self) -> None:
        """1.0 × 0.15 × 50 = 7.5 m³."""
        assert concrete_volume(1.0, 0.15, 50.0) == 7.5

    def test_beam(self) -> None:
        """0.2 × 0.3 × 4.0 = 0.24 m³."""
        assert concrete_volume(0.2, 0.3, 4.0) == 0.24

    def test_negative_dimension_raises(self) -> None:
        """Negative width raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            concrete_volume(-1.0, 0.3, 4.0)


class TestRebarWeight:
    """Tests for rebar_weight function."""

    def test_db12_10m(self) -> None:
        """10 m × (12² / 162) = 10 × 0.8889 = 8.89 kg."""
        w = rebar_weight(10.0, 12.0)
        assert w == pytest.approx(8.89, rel=1e-2)

    def test_db16_1m(self) -> None:
        """1 m × (16² / 162) = 256/162 = 1.58 kg."""
        w = rebar_weight(1.0, 16.0)
        assert w == pytest.approx(1.58, rel=1e-2)

    def test_zero_length(self) -> None:
        """Zero length → zero weight."""
        assert rebar_weight(0.0, 12.0) == 0.0

    def test_negative_length_raises(self) -> None:
        """Negative length raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            rebar_weight(-1.0, 12.0)

    def test_zero_diameter_raises(self) -> None:
        """Zero diameter raises."""
        with pytest.raises(ValueError, match="must be positive"):
            rebar_weight(10.0, 0.0)


class TestPaintQuantity:
    """Tests for paint_quantity function."""

    def test_standard(self) -> None:
        """50 m² × 2 coats / 10 = 10 L."""
        assert paint_quantity(50.0) == 10.0

    def test_single_coat(self) -> None:
        """50 m² × 1 coat / 10 = 5 L."""
        assert paint_quantity(50.0, coat_count=1) == 5.0

    def test_custom_coverage(self) -> None:
        """50 m² × 2 / 8 = 12.5 L."""
        assert paint_quantity(50.0, coverage_m2_per_liter=8.0) == 12.5

    def test_negative_area_raises(self) -> None:
        """Negative area raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            paint_quantity(-10.0)


class TestLineTotal:
    """Tests for line_total function."""

    def test_simple(self) -> None:
        """10 units × 500 = 5000."""
        assert line_total(10.0, 500.0) == 5000.0

    def test_negative_quantity_raises(self) -> None:
        """Negative quantity raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            line_total(-5.0, 100.0)

    def test_negative_price_raises(self) -> None:
        """Negative price raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            line_total(5.0, -100.0)

    def test_zero_quantity(self) -> None:
        """Zero quantity → zero total."""
        assert line_total(0.0, 100.0) == 0.0
