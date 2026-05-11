"""
Unit tests for civil.py — preliminary structural calculations.
"""

from __future__ import annotations

import pytest

from app.services.calculators.civil import (
    LIVE_LOAD_TABLE,
    beam_deflection,
    beam_moment,
    column_load,
    dead_load_area,
    footing_area,
    live_load,
    load_combination,
    solar_roof_load,
    wall_line_load,
    water_tank_load,
)


class TestDeadLoadArea:
    """Tests for dead_load_area function."""

    def test_slab_150mm(self) -> None:
        """0.15 m × 24 kN/m³ = 3.6 kN/m²."""
        assert dead_load_area(0.15) == pytest.approx(3.6)

    def test_slab_100mm(self) -> None:
        """0.10 m × 24 kN/m³ = 2.4 kN/m²."""
        assert dead_load_area(0.10) == pytest.approx(2.4)

    def test_custom_unit_weight(self) -> None:
        """0.15 m × 20 kN/m³ = 3.0 kN/m²."""
        assert dead_load_area(0.15, unit_weight_kn_m3=20.0) == pytest.approx(3.0)

    def test_zero_thickness_raises(self) -> None:
        """Zero thickness raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            dead_load_area(0.0)

    def test_negative_thickness_raises(self) -> None:
        """Negative thickness raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            dead_load_area(-0.1)


class TestWallLineLoad:
    """Tests for wall_line_load function."""

    def test_standard_wall(self) -> None:
        """0.10 m × 3.0 m × 24 kN/m³ = 7.2 kN/m."""
        assert wall_line_load(0.10, 3.0) == pytest.approx(7.2)

    def test_thicker_wall(self) -> None:
        """0.20 m × 3.0 m × 24 kN/m³ = 14.4 kN/m."""
        assert wall_line_load(0.20, 3.0) == pytest.approx(14.4)

    def test_invalid_thickness_raises(self) -> None:
        """Zero thickness raises."""
        with pytest.raises(ValueError, match="must be positive"):
            wall_line_load(0.0, 3.0)


class TestLiveLoad:
    """Tests for live_load function."""

    def test_bedroom(self) -> None:
        """16 m² bedroom × 2.0 kN/m² = 32 kN."""
        assert live_load(16.0, "bedroom") == 32.0

    def test_kitchen(self) -> None:
        """12 m² kitchen × 3.0 kN/m² = 36 kN."""
        assert live_load(12.0, "kitchen") == 36.0

    def test_unknown_type_defaults(self) -> None:
        """Unknown type defaults to 2.0 kN/m²."""
        assert live_load(10.0, "unknown_type") == 20.0

    def test_zero_area(self) -> None:
        """Zero area → 0 kN."""
        assert live_load(0.0, "bedroom") == 0.0

    def test_negative_area_raises(self) -> None:
        """Negative area raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            live_load(-10.0, "bedroom")


class TestLiveLoadTable:
    """Verify LIVE_LOAD_TABLE contains all expected keys."""

    def test_all_room_types_present(self) -> None:
        """All standard room types present."""
        expected = {
            "bedroom", "living_room", "bathroom", "kitchen",
            "balcony", "stair", "corridor", "roof", "parking",
        }
        assert expected <= set(LIVE_LOAD_TABLE.keys())

    def test_bedroom_value(self) -> None:
        """Bedroom = 2.0 kN/m²."""
        assert LIVE_LOAD_TABLE["bedroom"] == 2.0

    def test_kitchen_highest(self) -> None:
        """Kitchen = 3.0 kN/m² (highest interior)."""
        assert LIVE_LOAD_TABLE["kitchen"] == 3.0


class TestWaterTankLoad:
    """Tests for water_tank_load function."""

    def test_standard_tank(self) -> None:
        """1000 L tank → water = 9.81 kN, total ≈ 10.31 kN."""
        result = water_tank_load(1000.0)
        assert result["total_kn"] == pytest.approx(10.31, rel=1e-2)
        assert result["design_kn"] == pytest.approx(13.40, rel=1e-2)

    def test_small_tank_no_warning(self) -> None:
        """Small tank (200 L) should not trigger warning."""
        result = water_tank_load(200.0)
        assert "warning" not in result

    def test_large_tank_warning(self) -> None:
        """Large tank should trigger warning."""
        result = water_tank_load(2000.0)
        assert "warning" in result

    def test_negative_volume_raises(self) -> None:
        """Negative volume raises."""
        with pytest.raises(ValueError, match="must be positive"):
            water_tank_load(-100.0)


class TestSolarRoofLoad:
    """Tests for solar_roof_load function."""

    def test_typical_installation(self) -> None:
        """8 panels × 22 kg + 50 kg rail on 30 m² roof."""
        result = solar_roof_load(8, roof_area_m2=30.0)
        assert result["total_dead_kn"] == pytest.approx(
            (8 * 22 + 50) * 9.81 / 1000, rel=1e-2
        )

    def test_no_panels(self) -> None:
        """Zero panels → minimal load."""
        result = solar_roof_load(0, roof_area_m2=30.0)
        assert result["total_dead_kn"] == pytest.approx(
            50 * 9.81 / 1000, rel=1e-2
        )

    def test_heavy_load_warning(self) -> None:
        """Very heavy load triggers warning."""
        result = solar_roof_load(50, roof_area_m2=20.0)
        assert "warning" in result


class TestBeamMoment:
    """Tests for beam_moment function."""

    def test_simple_beam(self) -> None:
        """w=10 kN/m, L=4 m → M=20 kN·m, V=20 kN."""
        result = beam_moment(10.0, 4.0)
        assert result["m_max_knm"] == pytest.approx(20.0)
        assert result["v_max_kn"] == pytest.approx(20.0)

    def test_long_span_warning(self) -> None:
        """Span > 6 m triggers warning."""
        result = beam_moment(10.0, 7.0)
        assert "warning" in result

    def test_negative_load_raises(self) -> None:
        """Negative load raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            beam_moment(-1.0, 4.0)


class TestBeamDeflection:
    """Tests for beam_deflection function."""

    def test_simple_deflection(self) -> None:
        """w=10 kN/m, L=4 m, E=25000 MPa, I=0.0001 m⁴."""
        d = beam_deflection(10.0, 4.0)
        # δ = 5 × 10 × 4⁴ / (384 × 25000×1000 × 0.0001)
        #   = 5 × 10 × 256 / (384 × 25,000,000 × 0.0001)
        #   = 12800 / 960000 = 0.01333 m
        assert d == pytest.approx(0.01333, rel=1e-2)

    def test_stiffer_beam(self) -> None:
        """Higher I → less deflection."""
        d_default = beam_deflection(10.0, 4.0)
        d_stiff = beam_deflection(10.0, 4.0, I_m4=0.0002)
        assert d_stiff < d_default

    def test_zero_load(self) -> None:
        """Zero load → zero deflection."""
        assert beam_deflection(0.0, 4.0) == 0.0


class TestColumnLoad:
    """Tests for column_load function."""

    def test_empty_reactions(self) -> None:
        """No beam reactions → just self-weight."""
        result = column_load([])
        # 0.25 × 0.25 × 3.0 × 24 = 4.5 kN
        assert result["self_weight_kn"] == pytest.approx(4.5)
        assert result["total_axial_kn"] == pytest.approx(4.5)

    def test_with_reactions(self) -> None:
        """Two beam reactions + self-weight."""
        result = column_load([30.0, 25.0])
        # beam_sum = 55, self = 4.5, total = 59.5
        assert result["beam_reaction_sum_kn"] == 55.0
        assert result["total_axial_kn"] == pytest.approx(59.5)

    def test_negative_reaction_raises(self) -> None:
        """Negative reaction raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            column_load([30.0, -5.0])


class TestFootingArea:
    """Tests for footing_area function."""

    def test_standard_soil(self) -> None:
        """100 kN on 80 kPa → 1.25 m², width 1.118 m."""
        result = footing_area(100.0)
        assert result["area_m2"] == pytest.approx(1.25, rel=1e-2)
        assert result["width_m"] == pytest.approx(1.118, rel=1e-2)

    def test_weak_soil_warning(self) -> None:
        """q < 50 kPa triggers warning."""
        result = footing_area(100.0, q_allowable_kpa=40.0)
        assert "warning" in result

    def test_negative_load_raises(self) -> None:
        """Negative load raises."""
        with pytest.raises(ValueError, match="must be positive"):
            footing_area(-100.0)


class TestLoadCombination:
    """Tests for load_combination function."""

    def test_default_factors(self) -> None:
        """D=100, L=50 → 1.4×100 + 1.6×50 = 220 kN."""
        assert load_combination(100.0, 50.0) == 220.0

    def test_custom_factors(self) -> None:
        """D=100, L=50, 1.2×D + 1.6×L = 200 kN."""
        assert load_combination(100.0, 50.0, factor_dead=1.2, factor_live=1.6) == 200.0

    def test_negative_dead_raises(self) -> None:
        """Negative dead load raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            load_combination(-10.0, 50.0)
