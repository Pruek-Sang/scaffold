"""
Unit tests for hvac.py — HVAC/AC calculator functions.
"""

from __future__ import annotations

import pytest

from app.services.calculators.hvac import (
    ac_circuit_load,
    ac_power_consumption,
    ac_unit_size,
    btu_per_room,
    refrigerant_pipe_length,
)


class TestBtuPerRoom:
    """Tests for btu_per_room function."""

    def test_bedroom_20m2_2_people(self) -> None:
        """Bedroom 20m², 2 occupants → base case."""
        result = btu_per_room(20.0, occupants=2, room_type="bedroom")
        # Base: 20 × 600 = 12000, occupant: 2 × 400 = 800, total: 12800
        assert result["btu_required"] == 12800
        assert result["room_type"] == "bedroom"
        assert result["occupant_load_btu"] == 800
        assert result["base_btu_m2"] == 600.0
        assert result["orientation_factor"] == 1.0

    def test_kitchen_west_orientation(self) -> None:
        """Kitchen 15m², west orientation → orientation factor 1.1."""
        result = btu_per_room(15.0, occupants=2, room_type="kitchen", orientation="west")
        # Base: 15 × 800 = 12000, occupant: 2 × 400 = 800, total: 12800 × 1.1 = 14080
        assert result["btu_required"] == 14080
        assert result["orientation_factor"] == 1.1

    def test_south_orientation(self) -> None:
        """South orientation also gets 1.1 factor."""
        result = btu_per_room(10.0, occupants=1, room_type="bedroom", orientation="south")
        # Base: 10 × 600 = 6000, occupant: 400, total: 6400 × 1.1 = 7040
        assert result["btu_required"] == 7040
        assert result["orientation_factor"] == 1.1

    def test_zero_area_raises(self) -> None:
        """Zero room area raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            btu_per_room(0.0, room_type="bedroom")

    def test_negative_area_raises(self) -> None:
        """Negative room area raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            btu_per_room(-10.0, room_type="bedroom")

    def test_invalid_room_type_raises(self) -> None:
        """Unknown room type raises ValueError."""
        with pytest.raises(ValueError, match="Unknown room_type"):
            btu_per_room(20.0, room_type="nonexistent")

    def test_zero_occupants_raises(self) -> None:
        """Zero occupants raises ValueError."""
        with pytest.raises(ValueError, match="Occupants must be >= 1"):
            btu_per_room(20.0, occupants=0, room_type="bedroom")


class TestAcUnitSize:
    """Tests for ac_unit_size function."""

    def test_8500_btu_to_9000(self) -> None:
        """8500 BTU → 9000 BTU unit."""
        result = ac_unit_size(8500.0)
        assert result["recommended_btu"] == 9000
        assert result["tons"] == pytest.approx(0.75, rel=1e-2)

    def test_35000_btu_to_36000(self) -> None:
        """35000 BTU → 36000 BTU unit."""
        result = ac_unit_size(35000.0)
        assert result["recommended_btu"] == 36000
        assert result["tons"] == 3.0

    def test_exact_12000_btu(self) -> None:
        """12000 BTU → 12000 BTU unit (1 ton)."""
        result = ac_unit_size(12000.0)
        assert result["recommended_btu"] == 12000
        assert result["tons"] == 1.0
        assert result["kw_cooling"] == pytest.approx(3.517, rel=1e-2)

    def test_negative_raises(self) -> None:
        """Negative BTU raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            ac_unit_size(-100.0)

    def test_exceeds_largest_raises(self) -> None:
        """BTU > 60000 raises ValueError."""
        with pytest.raises(ValueError, match="exceeds largest"):
            ac_unit_size(70000.0)

    def test_zero_btu(self) -> None:
        """Zero BTU → smallest unit (9000)."""
        result = ac_unit_size(0.0)
        assert result["recommended_btu"] == 9000


class TestAcPowerConsumption:
    """Tests for ac_power_consumption function."""

    def test_12000_btu_eer10(self) -> None:
        """12000 BTU, EER 10 → 1200W."""
        result = ac_power_consumption(12000.0)
        assert result["power_w"] == 1200.0
        assert result["power_kw"] == 1.2
        assert result["eer"] == 10.0

    def test_custom_eer(self) -> None:
        """12000 BTU, EER 12 → 1000W."""
        result = ac_power_consumption(12000.0, eer=12.0)
        assert result["power_w"] == 1000.0
        assert result["eer"] == 12.0

    def test_negative_btu_raises(self) -> None:
        """Negative BTU raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            ac_power_consumption(-100.0)

    def test_invalid_eer_raises(self) -> None:
        """EER <= 0 raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            ac_power_consumption(12000.0, eer=0.0)

    def test_zero_btu(self) -> None:
        """Zero BTU → zero power."""
        result = ac_power_consumption(0.0)
        assert result["power_w"] == 0.0


class TestRefrigerantPipeLength:
    """Tests for refrigerant_pipe_length function."""

    def test_10m_horizontal_3m_vertical(self) -> None:
        """10m + 3m × 1.3 = 13.9m equivalent."""
        result = refrigerant_pipe_length(10.0, 3.0)
        assert result["equivalent_length_m"] == pytest.approx(13.9, rel=1e-2)
        assert result["within_limit"] is True
        assert result["max_allowed_m"] == 15.0

    def test_exceeds_split_limit(self) -> None:
        """15m + 5m → equivalent > 15m for split (default), within 30m for multi_split."""
        result = refrigerant_pipe_length(15.0, 5.0, system_type="multi_split")
        # 15 + 5 × 1.3 = 21.5 ≤ 30 for multi_split
        assert result["equivalent_length_m"] == pytest.approx(21.5, rel=1e-2)
        assert result["within_limit"] is True
        assert result["max_allowed_m"] == 30.0

    def test_exceeds_multi_split_limit(self) -> None:
        """25m + 10m → equivalent = 38m > 30m → not within limit for multi_split."""
        result = refrigerant_pipe_length(25.0, 10.0, system_type="multi_split")
        # 25 + 10 × 1.3 = 38 > 30
        assert result["within_limit"] is False
        assert result["max_allowed_m"] == 30.0

    def test_negative_horizontal_raises(self) -> None:
        """Negative horizontal distance raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            refrigerant_pipe_length(-5.0, 3.0)

    def test_negative_vertical_raises(self) -> None:
        """Negative vertical height raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            refrigerant_pipe_length(10.0, -3.0)

    def test_zero_diameter_raises(self) -> None:
        """Zero pipe diameter raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            refrigerant_pipe_length(10.0, 3.0, pipe_diameter_mm=0.0)

    def test_zero_lengths(self) -> None:
        """Zero distances → 0 equivalent."""
        result = refrigerant_pipe_length(0.0, 0.0)
        assert result["equivalent_length_m"] == 0.0
        assert result["within_limit"] is True


class TestAcCircuitLoad:
    """Tests for ac_circuit_load function."""

    def test_12000_btu_current(self) -> None:
        """12000 BTU, EER 10 → 1200W → I = 1200 / (220 × 0.85) ≈ 6.42A."""
        result = ac_circuit_load(12000.0)
        assert result["power_w"] == 1200.0
        expected_current = 1200.0 / (220.0 * 0.85)
        assert result["current_a"] == pytest.approx(expected_current, rel=1e-2)
        assert result["voltage"] == 220.0
        assert result["pf"] == 0.85

    def test_custom_voltage_pf(self) -> None:
        """Custom voltage and PF."""
        result = ac_circuit_load(12000.0, voltage=230.0, pf=0.9)
        expected_current = 1200.0 / (230.0 * 0.9)
        assert result["current_a"] == pytest.approx(expected_current, rel=1e-2)

    def test_negative_btu_raises(self) -> None:
        """Negative BTU raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            ac_circuit_load(-100.0)

    def test_zero_voltage_raises(self) -> None:
        """Zero voltage raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            ac_circuit_load(12000.0, voltage=0.0)

    def test_invalid_pf_raises(self) -> None:
        """PF > 1 raises ValueError."""
        with pytest.raises(ValueError, match="must be in"):
            ac_circuit_load(12000.0, pf=2.0)

    def test_zero_btu(self) -> None:
        """Zero BTU → zero power and current."""
        result = ac_circuit_load(0.0)
        assert result["power_w"] == 0.0
        assert result["current_a"] == 0.0
