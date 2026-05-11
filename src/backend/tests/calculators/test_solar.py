"""
Unit tests for solar.py — solar PV system sizing.
"""

from __future__ import annotations

import pytest

from app.services.calculators.solar import (
    daily_energy_kwh,
    dc_voltage_drop,
    inverter_sizing,
    mppt_check,
    panel_count,
    pv_size_kw,
    roof_area_required,
    solar_structural_load,
    string_voc,
)


class TestDailyEnergyKwh:
    """Tests for daily_energy_kwh function."""

    def test_single_load(self) -> None:
        """100 W × 10 h × 1 = 1000 Wh = 1.0 kWh."""
        loads = [{"power_w": 100.0, "hours": 10.0, "quantity": 1}]
        assert daily_energy_kwh(loads) == 1.0

    def test_multiple_loads(self) -> None:
        """AC: 1200W × 8h + Lights: 200W × 5h = 10.6 kWh."""
        loads = [
            {"power_w": 1200.0, "hours": 8.0, "quantity": 1},
            {"power_w": 200.0, "hours": 5.0, "quantity": 2},
        ]
        expected = (1200 * 8 + 200 * 5 * 2) / 1000.0
        assert daily_energy_kwh(loads) == expected

    def test_empty_list_raises(self) -> None:
        """Empty list raises."""
        with pytest.raises(ValueError, match="must not be empty"):
            daily_energy_kwh([])

    def test_negative_power_raises(self) -> None:
        """Negative power raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            daily_energy_kwh([{"power_w": -100.0, "hours": 5.0, "quantity": 1}])


class TestPVSizeKw:
    """Tests for pv_size_kw function."""

    def test_typical(self) -> None:
        """10 kWh/day ÷ (5 PSH × 0.80) = 2.5 kWp."""
        pv = pv_size_kw(10.0)
        assert pv == pytest.approx(2.5)

    def test_zero_energy(self) -> None:
        """Zero energy → zero PV."""
        assert pv_size_kw(0.0) == 0.0

    def test_custom_psh(self) -> None:
        """10 kWh/day ÷ (4 PSH × 0.80) = 3.125 kWp."""
        pv = pv_size_kw(10.0, peak_sun_hours=4.0)
        assert pv == pytest.approx(3.125, rel=1e-2)

    def test_negative_energy_raises(self) -> None:
        """Negative energy raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            pv_size_kw(-1.0)


class TestPanelCount:
    """Tests for panel_count function."""

    def test_2_5_kwp(self) -> None:
        """2.5 kWp ÷ 400 W = 6.25 → ceil = 7."""
        assert panel_count(2.5) == 7

    def test_exact(self) -> None:
        """2.4 kWp ÷ 400 W = 6 → 6."""
        assert panel_count(2.4) == 6

    def test_zero_pv(self) -> None:
        """Zero PV → 0 panels."""
        assert panel_count(0.0) == 0

    def test_negative_pv_raises(self) -> None:
        """Negative PV raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            panel_count(-1.0)


class TestRoofAreaRequired:
    """Tests for roof_area_required function."""

    def test_7_panels(self) -> None:
        """7 × 1.87 × 1.25 = 16.36 m²."""
        result = roof_area_required(7)
        assert result["required_m2"] == pytest.approx(16.36, rel=1e-2)

    def test_zero_panels(self) -> None:
        """Zero panels → zero area."""
        result = roof_area_required(0)
        assert result["required_m2"] == 0.0

    def test_negative_count_raises(self) -> None:
        """Negative count raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            roof_area_required(-1)


class TestInverterSizing:
    """Tests for inverter_sizing function."""

    def test_standard(self) -> None:
        """2.5 kWp ÷ 1.1 = 2.27 kW."""
        result = inverter_sizing(2.5)
        assert result["inverter_kw"] == pytest.approx(2.273, rel=1e-2)
        assert result["dc_ac_ratio"] == 1.1

    def test_custom_ratio(self) -> None:
        """2.5 kWp ÷ 1.2 = 2.08 kW."""
        result = inverter_sizing(2.5, dc_ac_ratio=1.2)
        assert result["inverter_kw"] == pytest.approx(2.083, rel=1e-2)


class TestStringVoc:
    """Tests for string_voc function."""

    def test_10_panels(self) -> None:
        """10 × 45V × 1.15 = 517.5V, within 600V limit."""
        result = string_voc(10)
        assert result["voc_cold"] == pytest.approx(517.5)
        assert result["within_limit"] is True

    def test_exceeds_limit(self) -> None:
        """15 panels → 15 × 45 × 1.15 = 776.25V > 600V."""
        result = string_voc(15)
        assert result["within_limit"] is False
        assert "warning" in result

    def test_zero_panels_raises(self) -> None:
        """Zero panels raises."""
        with pytest.raises(ValueError, match="must be >= 1"):
            string_voc(0)


class TestMPPTCheck:
    """Tests for mppt_check function."""

    def test_within_range(self) -> None:
        """10 panels × 37V = 370V, within 100-500V."""
        result = mppt_check(10)
        assert result["vmp_string"] == 370.0
        assert result["within_range"] is True

    def test_below_min(self) -> None:
        """2 panels × 37V = 74V < 100V."""
        result = mppt_check(2)
        assert result["within_range"] is False
        assert "warning" in result

    def test_above_max(self) -> None:
        """15 panels × 37V = 555V > 500V."""
        result = mppt_check(15)
        assert result["within_range"] is False
        assert "warning" in result


class TestDCVoltageDrop:
    """Tests for dc_voltage_drop function."""

    def test_10a_20m_4mm2(self) -> None:
        """10 A, 20 m, 4 mm² → VD = 2 × 20 × 0.01724/4 × 10 = 1.724 V."""
        result = dc_voltage_drop(10.0, 20.0, 4.0)
        expected_vd = 10.0 * 2.0 * 20.0 * 0.01724 / 4.0
        assert result["vd_v"] == pytest.approx(expected_vd, rel=1e-2)

    def test_zero_current(self) -> None:
        """Zero current → zero VD."""
        result = dc_voltage_drop(0.0, 20.0, 4.0)
        assert result["vd_v"] == 0.0

    def test_negative_current_raises(self) -> None:
        """Negative current raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            dc_voltage_drop(-1.0, 20.0, 4.0)

    def test_percentage_with_system_voltage(self) -> None:
        """VD% calculated when system_voltage_v provided."""
        result = dc_voltage_drop(10.0, 20.0, 4.0, system_voltage_v=370.0)
        assert result["vd_pct"] > 0.0
        assert result["system_voltage_v"] == 370.0
        # VD ≈ 1.724V, system = 370V → ~0.47%
        assert result["vd_pct"] < 1.0

    def test_percentage_exceeds_3pct_warning(self) -> None:
        """Warning when VD exceeds 3% of system voltage."""
        # Use very long cable to force high VD%
        result = dc_voltage_drop(20.0, 50.0, 2.5, system_voltage_v=48.0)
        assert result["vd_pct"] > 3.0
        assert "warning" in result
        assert "3%" in result["warning"]

    def test_no_system_voltage_no_warning(self) -> None:
        """Without system voltage, generic warning only for high VD."""
        result = dc_voltage_drop(10.0, 20.0, 4.0, system_voltage_v=0.0)
        assert result["vd_pct"] == 0.0


class TestSolarStructuralLoad:
    """Tests for solar_structural_load function."""

    def test_delegates_to_civil(self) -> None:
        """Delegates to civil.solar_roof_load."""
        result = solar_structural_load(8, roof_area_m2=30.0)
        assert "total_dead_kn" in result
        assert "q_kn_m2" in result
        assert result["total_dead_kn"] > 0
