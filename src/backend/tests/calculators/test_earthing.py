"""
Unit tests for earthing.py — earthing/grounding calculator functions.
"""

from __future__ import annotations

import math

import pytest

from app.services.calculators.earthing import (
    check_earthing_system,
    earth_rod_count,
    earth_rod_resistance,
    earthing_conductor_size,
)


class TestEarthRodResistance:
    """Tests for earth_rod_resistance function."""

    def test_3m_rod_16mm_100_ohm_m(self) -> None:
        """3m rod, 16mm dia, 100 Ω·m soil."""
        result = earth_rod_resistance(3.0, 0.016, 100.0)
        # R = (100 / (2π × 3)) × ln(2 × 3 / 0.016)
        # R = (100 / 18.85) × ln(375) = 5.305 × 5.926 = 31.44
        expected = (100.0 / (2.0 * math.pi * 3.0)) * math.log(2.0 * 3.0 / 0.016)
        assert result["resistance_ohm"] == pytest.approx(expected, rel=1e-2)
        assert result["rod_length_m"] == 3.0
        assert result["rod_diameter_m"] == 0.016

    def test_different_soil(self) -> None:
        """40 Ω·m clay soil → lower resistance."""
        result = earth_rod_resistance(3.0, 0.016, 40.0)
        result_100 = earth_rod_resistance(3.0, 0.016, 100.0)
        assert result["resistance_ohm"] < result_100["resistance_ohm"]

    def test_negative_length_raises(self) -> None:
        """Negative rod length raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            earth_rod_resistance(-1.0, 0.016, 100.0)

    def test_zero_diameter_raises(self) -> None:
        """Zero diameter raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            earth_rod_resistance(3.0, 0.0, 100.0)

    def test_zero_resistivity_raises(self) -> None:
        """Zero soil resistivity raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            earth_rod_resistance(3.0, 0.016, 0.0)


class TestEarthRodCount:
    """Tests for earth_rod_count function."""

    def test_single_rod_already_meets_target(self) -> None:
        """Single rod resistance already <= 25Ω."""
        result = earth_rod_count(25.0, 20.0, 3.0)
        assert result["n_rods"] == 1
        assert result["within_limit"] is True

    def test_target_25_single_50_spacing_3(self) -> None:
        """Target 25Ω, single 50Ω, 3m spacing, 3m rods → 3 rods needed."""
        result = earth_rod_count(25.0, 50.0, 3.0)
        # n = ceil(50/25) = 2
        # spacing 3m < 2 × 3m=6m → derate = 0.8
        # R_parallel = (50/2) × (1/0.8) = 31.25 > 25 → iterate to 3
        # R_parallel = (50/3) × (1/0.8) = 20.83 ≤ 25
        assert result["n_rods"] == 3
        assert result["parallel_resistance_ohm"] == pytest.approx(20.83, rel=1e-2)
        assert result["within_limit"] is True

    def test_target_25_single_50_spacing_7(self) -> None:
        """Spacing >= 2×length → derate = 1.0."""
        result = earth_rod_count(25.0, 50.0, 7.0, rod_length_m=3.0)
        # spacing 7 >= 6 → derate = 1.0
        # R_parallel = (50/2) × 1.0 = 25
        assert result["n_rods"] == 2
        assert result["parallel_resistance_ohm"] == 25.0
        assert result["within_limit"] is True

    def test_negative_target_raises(self) -> None:
        """Negative target resistance raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            earth_rod_count(-10.0, 50.0, 3.0)

    def test_negative_spacing_raises(self) -> None:
        """Negative spacing raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            earth_rod_count(25.0, 50.0, -3.0)


class TestEarthingConductorSize:
    """Tests for earthing_conductor_size function."""

    def test_1000a_1s_disconnect(self) -> None:
        """1000A fault, 1s disconnect."""
        result = earthing_conductor_size(1000.0, 1.0)
        # min_csa = (1000 × √1) / 143 = 6.99 mm²
        # round up to 10 mm²
        assert result["min_csa_mm2"] == pytest.approx(1000.0 / 143.0, rel=1e-2)
        assert result["recommended_mm2"] == 10.0

    def test_higher_fault_larger_wire(self) -> None:
        """2000A fault → larger conductor."""
        result = earthing_conductor_size(2000.0, 1.0)
        assert result["recommended_mm2"] > 10.0
        assert result["min_csa_mm2"] > 10.0

    def test_negative_fault_raises(self) -> None:
        """Negative fault current raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            earthing_conductor_size(-100.0, 1.0)

    def test_zero_disconnect_raises(self) -> None:
        """Zero disconnect time raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            earthing_conductor_size(1000.0, 0.0)

    def test_zero_fault(self) -> None:
        """Zero fault current → zero CSA."""
        result = earthing_conductor_size(0.0, 1.0)
        assert result["min_csa_mm2"] == 0.0
        assert result["recommended_mm2"] >= 2.5


class TestCheckEarthingSystem:
    """Tests for check_earthing_system function."""

    def test_tt_20_ohm_with_rcd(self) -> None:
        """TT system, 20Ω, with RCD → acceptable."""
        result = check_earthing_system("TT", 20.0, has_rcd=True)
        assert result["acceptable"] is True
        assert result["system_type"] == "TT"

    def test_tt_30_ohm_with_rcd(self) -> None:
        """TT system, 30Ω, with RCD → NOT acceptable (> 25Ω)."""
        result = check_earthing_system("TT", 30.0, has_rcd=True)
        assert result["acceptable"] is False

    def test_tt_50_ohm_no_rcd(self) -> None:
        """TT system, 50Ω, no RCD → acceptable (≤ 100Ω)."""
        result = check_earthing_system("TT", 50.0, has_rcd=False)
        assert result["acceptable"] is True
        assert "without RCD" in result["reason"]

    def test_tt_150_ohm_no_rcd(self) -> None:
        """TT system, 150Ω, no RCD → NOT acceptable (> 100Ω)."""
        result = check_earthing_system("TT", 150.0, has_rcd=False)
        assert result["acceptable"] is False

    def test_tn_c_s_5_ohm(self) -> None:
        """TN-C-S system, 5Ω → acceptable."""
        result = check_earthing_system("TN-C-S", 5.0)
        assert result["acceptable"] is True

    def test_tn_s_15_ohm(self) -> None:
        """TN-S system, 15Ω → NOT acceptable (> 10Ω)."""
        result = check_earthing_system("TN-S", 15.0)
        assert result["acceptable"] is False

    def test_invalid_system_raises(self) -> None:
        """Invalid system type raises ValueError."""
        with pytest.raises(ValueError, match="must be one of"):
            check_earthing_system("IT", 25.0)

    def test_negative_resistance_raises(self) -> None:
        """Negative resistance raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            check_earthing_system("TT", -5.0)
