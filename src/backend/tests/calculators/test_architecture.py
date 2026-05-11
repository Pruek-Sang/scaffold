"""
Unit tests for architecture.py — space planning and quantity takeoff.
"""

from __future__ import annotations

import pytest

from app.services.calculators.architecture import (
    circulation_area,
    floor_finish_quantity,
    gross_floor_area,
    net_usable_area,
    perimeter,
    room_area,
    wall_area,
)


class TestRoomArea:
    """Tests for room_area function."""

    def test_standard_room(self) -> None:
        """4.0 × 4.0 m → 16.0 m²."""
        assert room_area(4.0, 4.0) == 16.0

    def test_rectangular(self) -> None:
        """3.0 × 5.0 m → 15.0 m²."""
        assert room_area(3.0, 5.0) == 15.0

    def test_zero_dimensions(self) -> None:
        """Zero width or length → 0.0 m²."""
        assert room_area(0.0, 5.0) == 0.0
        assert room_area(5.0, 0.0) == 0.0

    def test_negative_width_raises(self) -> None:
        """Negative width raises ValueError."""
        with pytest.raises(ValueError, match="Width must be non-negative"):
            room_area(-1.0, 4.0)

    def test_negative_length_raises(self) -> None:
        """Negative length raises ValueError."""
        with pytest.raises(ValueError, match="Length must be non-negative"):
            room_area(4.0, -1.0)


class TestGrossFloorArea:
    """Tests for gross_floor_area function."""

    def test_single_floor(self) -> None:
        """Single floor → same area."""
        assert gross_floor_area([100.0]) == 100.0

    def test_multi_floor(self) -> None:
        """Two floors: 100 + 80 = 180 m²."""
        assert gross_floor_area([100.0, 80.0]) == 180.0

    def test_empty_list_raises(self) -> None:
        """Empty list raises ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            gross_floor_area([])

    def test_negative_raises(self) -> None:
        """Negative area raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            gross_floor_area([100.0, -50.0])

    def test_floating_point(self) -> None:
        """Float values sum correctly."""
        assert gross_floor_area([45.5, 32.25]) == pytest.approx(77.75)


class TestNetUsableArea:
    """Tests for net_usable_area function."""

    def test_multiple_rooms(self) -> None:
        """Three rooms: 16 + 12 + 8 = 36 m²."""
        assert net_usable_area([16.0, 12.0, 8.0]) == 36.0

    def test_single_room(self) -> None:
        """Single room."""
        assert net_usable_area([25.0]) == 25.0

    def test_empty_list_raises(self) -> None:
        """Empty list raises ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            net_usable_area([])

    def test_negative_raises(self) -> None:
        """Negative area raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            net_usable_area([16.0, -5.0])


class TestCirculationArea:
    """Tests for circulation_area function."""

    def test_default_factor(self) -> None:
        """100 m² × 15% = 15 m²."""
        assert circulation_area(100.0) == pytest.approx(15.0)

    def test_custom_factor(self) -> None:
        """100 m² × 20% = 20 m²."""
        assert circulation_area(100.0, factor=0.20) == 20.0

    def test_zero_nua(self) -> None:
        """Zero NUA → zero circulation."""
        assert circulation_area(0.0) == 0.0

    def test_negative_nua_raises(self) -> None:
        """Negative NUA raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            circulation_area(-10.0)

    def test_invalid_factor_zero_raises(self) -> None:
        """Factor = 0 raises ValueError."""
        with pytest.raises(ValueError, match="must be in"):
            circulation_area(100.0, factor=0.0)

    def test_invalid_factor_one_raises(self) -> None:
        """Factor = 1 raises ValueError."""
        with pytest.raises(ValueError, match="must be in"):
            circulation_area(100.0, factor=1.0)


class TestWallArea:
    """Tests for wall_area function."""

    def test_solid_wall(self) -> None:
        """4.0 × 3.0 m, no openings = 12.0 m²."""
        assert wall_area(4.0, 3.0) == 12.0

    def test_wall_with_openings(self) -> None:
        """4.0 × 3.0 - 2.0 = 10.0 m²."""
        assert wall_area(4.0, 3.0, opening_area=2.0) == 10.0

    def test_full_opening(self) -> None:
        """Opening = gross area → 0.0 m²."""
        assert wall_area(4.0, 3.0, opening_area=12.0) == 0.0

    def test_negative_length_raises(self) -> None:
        """Negative wall length raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            wall_area(-1.0, 3.0)

    def test_opening_exceeds_gross_raises(self) -> None:
        """Opening > gross wall area raises ValueError."""
        with pytest.raises(ValueError, match="exceeds gross"):
            wall_area(4.0, 3.0, opening_area=15.0)

    def test_negative_opening_raises(self) -> None:
        """Negative opening raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            wall_area(4.0, 3.0, opening_area=-1.0)


class TestFloorFinishQuantity:
    """Tests for floor_finish_quantity function."""

    def test_default_waste(self) -> None:
        """16 m² × 1.05 = 16.8 m²."""
        assert floor_finish_quantity(16.0) == 16.8

    def test_custom_waste(self) -> None:
        """16 m² × 1.10 = 17.6 m²."""
        assert floor_finish_quantity(16.0, waste_factor=1.10) == 17.6

    def test_no_waste(self) -> None:
        """Waste factor = 1.0."""
        assert floor_finish_quantity(16.0, waste_factor=1.0) == 16.0

    def test_negative_area_raises(self) -> None:
        """Negative area raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            floor_finish_quantity(-5.0)

    def test_waste_below_one_raises(self) -> None:
        """Waste factor < 1.0 raises ValueError."""
        with pytest.raises(ValueError, match="must be >= 1.0"):
            floor_finish_quantity(16.0, waste_factor=0.95)


class TestPerimeter:
    """Tests for perimeter function."""

    def test_square(self) -> None:
        """4.0 × 4.0 m → 16.0 m."""
        assert perimeter(4.0, 4.0) == 16.0

    def test_rectangle(self) -> None:
        """3.0 × 5.0 m → 16.0 m."""
        assert perimeter(3.0, 5.0) == 16.0

    def test_zero_returns_zero(self) -> None:
        """0 × 0 → 0.0 m."""
        assert perimeter(0.0, 0.0) == 0.0

    def test_negative_width_raises(self) -> None:
        """Negative width raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            perimeter(-1.0, 5.0)
