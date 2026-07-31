"""Independent unit tests for the steady-load voltage-drop calculator."""

from __future__ import annotations

import math

import pytest

from app.services.calculators.voltage_drop import calculate_voltage_drop


class TestVoltageDrop:
    def test_single_phase_resistive_hand_calculation(self) -> None:
        current_a = 19.25
        length_m = 20.0
        resistance_ohm_per_km = 4.61
        expected_v = (
            2.0 * current_a * resistance_ohm_per_km * (length_m / 1000.0)
        )

        vdrop_v, vdrop_pct, within, limit = calculate_voltage_drop(
            load_current_a=current_a,
            length_m=length_m,
            wire_size_mm2=4.0,
            phases=1,
            system_voltage=230.0,
        )

        assert vdrop_v == pytest.approx(expected_v, rel=1e-12)
        assert vdrop_pct == pytest.approx(expected_v / 230.0 * 100.0, rel=1e-12)
        assert within is True
        assert limit == 3.0

    def test_three_phase_uses_line_to_line_voltage(self) -> None:
        current_a = 50.0
        length_m = 50.0
        resistance_ohm_per_km = 1.15
        expected_v = (
            math.sqrt(3.0)
            * current_a
            * resistance_ohm_per_km
            * (length_m / 1000.0)
        )

        vdrop_v, vdrop_pct, within, limit = calculate_voltage_drop(
            load_current_a=current_a,
            length_m=length_m,
            wire_size_mm2=16.0,
            phases=3,
            system_voltage=400.0,
        )

        assert vdrop_v == pytest.approx(expected_v, rel=1e-12)
        assert vdrop_pct == pytest.approx(expected_v / 400.0 * 100.0, rel=1e-12)
        assert within is True
        assert limit == 3.0

    def test_rx_temperature_hand_calculation(self) -> None:
        current_a = 32.0
        length_m = 42.0
        resistance_20c = 4.61
        power_factor = 0.85
        temperature_c = 70.0
        reactance = 0.08
        resistance_operating = resistance_20c * (
            1.0 + 0.00393 * (temperature_c - 20.0)
        )
        sin_phi = math.sqrt(1.0 - power_factor**2)
        expected_v = (
            2.0
            * current_a
            * (
                resistance_operating * power_factor
                + reactance * sin_phi
            )
            * (length_m / 1000.0)
        )

        vdrop_v, vdrop_pct, within, limit = calculate_voltage_drop(
            load_current_a=current_a,
            length_m=length_m,
            wire_size_mm2=4.0,
            phases=1,
            system_voltage=230.0,
            power_factor=power_factor,
            reactance_ohm_per_km=reactance,
            conductor_temperature_c=temperature_c,
        )

        assert vdrop_v == pytest.approx(expected_v, rel=1e-12)
        assert vdrop_pct == pytest.approx(expected_v / 230.0 * 100.0, rel=1e-12)
        assert within is (vdrop_pct <= limit)

    def test_long_run_exceeds_limit(self) -> None:
        _, _, within, limit = calculate_voltage_drop(
            load_current_a=48.0,
            length_m=200.0,
            wire_size_mm2=10.0,
            phases=1,
            system_voltage=230.0,
        )
        assert within is False
        assert limit == 3.0

    def test_invalid_wire_size_raises(self) -> None:
        with pytest.raises(ValueError, match="not in resistance table"):
            calculate_voltage_drop(10.0, 10.0, 99.0)

    @pytest.mark.parametrize(
        ("kwargs", "message"),
        [
            ({"load_current_a": -1.0}, "Load current"),
            ({"length_m": -1.0}, "Length"),
            ({"phases": 2}, "Phases"),
            ({"system_voltage": 0.0}, "System voltage"),
            ({"power_factor": 0.0}, "Power factor"),
            ({"power_factor": 1.01}, "Power factor"),
            ({"reactance_ohm_per_km": -0.01}, "Reactance"),
            ({"conductor_temperature_c": -50.1}, "temperature"),
            ({"conductor_temperature_c": 250.1}, "temperature"),
        ],
    )
    def test_invalid_inputs_raise(
        self, kwargs: dict[str, float | int], message: str
    ) -> None:
        parameters: dict[str, float | int] = {
            "load_current_a": 10.0,
            "length_m": 10.0,
            "wire_size_mm2": 4.0,
            **kwargs,
        }
        with pytest.raises(ValueError, match=message):
            calculate_voltage_drop(**parameters)

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("load_current_a", math.nan),
            ("length_m", math.inf),
            ("system_voltage", math.nan),
            ("power_factor", math.nan),
            ("reactance_ohm_per_km", math.inf),
            ("conductor_temperature_c", math.nan),
        ],
    )
    def test_non_finite_inputs_fail_closed(self, field: str, value: float) -> None:
        parameters: dict[str, float | int] = {
            "load_current_a": 10.0,
            "length_m": 10.0,
            "wire_size_mm2": 4.0,
            "system_voltage": 230.0,
            field: value,
        }
        with pytest.raises(ValueError, match="finite"):
            calculate_voltage_drop(**parameters)
