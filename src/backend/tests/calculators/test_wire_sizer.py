"""
Unit tests for wire_sizer.py — load current calculation and wire size selection.

Tests:
  - calculate_load_current: single-phase, three-phase, edge cases
  - select_wire_size: normal selection, exact match, overflow
  - Input validation: negative values, invalid phases
"""

from __future__ import annotations

import math

import pytest

from app.services.calculators.wire_sizer import (
    calculate_load_current,
    resolve_minimum_branch_conductor_size,
    select_protective_conductor_size,
    select_wire_size,
    select_wire_size_for_voltage_drop,
)


def test_resolve_minimum_branch_conductor_size_uses_profile_load_class() -> None:
    profile: dict[str, object] = {
        "minimum_branch_wire_mm2_by_load_type": {
            "default": 1.5,
            "lighting": 1.5,
            "receptacle": 2.5,
        }
    }

    assert resolve_minimum_branch_conductor_size("lighting", profile) == 1.5
    assert resolve_minimum_branch_conductor_size("receptacle", profile) == 2.5
    assert resolve_minimum_branch_conductor_size("unknown", profile) == 1.5


@pytest.mark.parametrize("minimum", [0, -1, 12, float("nan")])
def test_resolve_minimum_branch_conductor_size_rejects_invalid_profile(
    minimum: float,
) -> None:
    profile: dict[str, object] = {
        "minimum_branch_wire_mm2_by_load_type": {"default": minimum}
    }

    with pytest.raises(ValueError):
        resolve_minimum_branch_conductor_size("general", profile)


@pytest.mark.parametrize(
    ("phase_mm2", "expected_pe_mm2"),
    [
        (1.5, 1.5),
        (10.0, 10.0),
        (16.0, 16.0),
        (25.0, 16.0),
        (35.0, 16.0),
        (50.0, 25.0),
        (95.0, 50.0),
        (120.0, 70.0),
    ],
)
def test_select_protective_conductor_size(
    phase_mm2: float, expected_pe_mm2: float
) -> None:
    assert select_protective_conductor_size(phase_mm2) == expected_pe_mm2


@pytest.mark.parametrize("phase_mm2", [0.0, -1.0, 12.0, float("nan")])
def test_select_protective_conductor_size_rejects_invalid_profile_input(
    phase_mm2: float,
) -> None:
    with pytest.raises(ValueError):
        select_protective_conductor_size(phase_mm2)


class TestCalculateLoadCurrent:
    """Tests for calculate_load_current function."""

    # ── Single-phase calculations ────────────────────────────────────

    def test_single_phase_3600w(self) -> None:
        """3.6 kW at 220V, PF=0.85 → I ≈ 19.25 A."""
        i = calculate_load_current(power_w=3600.0, voltage=220.0, pf=0.85, phases=1)
        expected = 3600.0 / (220.0 * 0.85)
        assert i == pytest.approx(expected, rel=1e-4)

    def test_single_phase_7200w(self) -> None:
        """7.2 kW at 220V, PF=0.85 → I ≈ 38.50 A."""
        i = calculate_load_current(power_w=7200.0, voltage=220.0, pf=0.85, phases=1)
        expected = 7200.0 / (220.0 * 0.85)
        assert i == pytest.approx(expected, rel=1e-4)

    # ── Three-phase calculations ─────────────────────────────────────

    def test_three_phase_10000w(self) -> None:
        """10 kW three-phase at 380V, PF=0.85."""
        i = calculate_load_current(power_w=10000.0, voltage=380.0, pf=0.85, phases=3)
        expected = 10000.0 / (math.sqrt(3.0) * 380.0 * 0.85)
        assert i == pytest.approx(expected, rel=1e-4)

    # ── Edge cases ───────────────────────────────────────────────────

    def test_zero_power(self) -> None:
        """Zero power → zero current."""
        i = calculate_load_current(power_w=0.0, voltage=220.0, pf=0.85, phases=1)
        assert i == 0.0

    def test_pf_equal_one(self) -> None:
        """PF = 1.0 → I = P / V."""
        i = calculate_load_current(power_w=2200.0, voltage=220.0, pf=1.0, phases=1)
        assert i == 10.0

    # ── Input validation ─────────────────────────────────────────────

    def test_negative_power_raises(self) -> None:
        """Negative power raises ValueError."""
        with pytest.raises(ValueError, match="Power must be non-negative"):
            calculate_load_current(power_w=-100.0, voltage=220.0, pf=0.85, phases=1)

    def test_zero_voltage_raises(self) -> None:
        """Zero voltage raises ValueError."""
        with pytest.raises(ValueError, match="Voltage must be positive"):
            calculate_load_current(power_w=1000.0, voltage=0.0, pf=0.85, phases=1)

    def test_invalid_pf_zero_raises(self) -> None:
        """PF = 0 raises ValueError."""
        with pytest.raises(ValueError, match="Power factor must be in"):
            calculate_load_current(power_w=1000.0, voltage=220.0, pf=0.0, phases=1)

    def test_invalid_pf_above_one_raises(self) -> None:
        """PF > 1 raises ValueError."""
        with pytest.raises(ValueError, match="Power factor must be in"):
            calculate_load_current(power_w=1000.0, voltage=220.0, pf=1.5, phases=1)

    def test_invalid_phases_raises(self) -> None:
        """Phases not 1 or 3 raises ValueError."""
        with pytest.raises(ValueError, match="Phases must be 1 or 3"):
            calculate_load_current(power_w=1000.0, voltage=220.0, pf=0.85, phases=2)


class TestSelectWireSize:
    """Tests for select_wire_size function."""

    # ── Normal selection ─────────────────────────────────────────────

    def test_select_19a(self) -> None:
        """19.25 A → 2.5 mm² (ampacity 20 A ≥ 19.25 A)."""
        size, ampacity = select_wire_size(19.25)
        assert size == 2.5
        assert ampacity == 20.0

    def test_select_38a(self) -> None:
        """38.5 A → 10 mm² (ampacity 48 A ≥ 38.5 A)."""
        size, ampacity = select_wire_size(38.5)
        assert size == 10.0
        assert ampacity == 48.0

    def test_select_5a(self) -> None:
        """5 A → 1.5 mm² (smallest)."""
        size, ampacity = select_wire_size(5.0)
        assert size == 1.5
        assert ampacity == 15.0

    # ── Exact ampacity match ─────────────────────────────────────────

    def test_exact_ampacity_match(self) -> None:
        """15 A → exactly 1.5 mm² (ampacity = 15 A)."""
        size, ampacity = select_wire_size(15.0)
        assert size == 1.5
        assert ampacity == 15.0

    # ── Overflow — load exceeds largest wire ─────────────────────────

    def test_overflow_fails_closed(self) -> None:
        """A load beyond the table must not return an undersized conductor."""
        with pytest.raises(ValueError, match="No standard conductor"):
            select_wire_size(300.0)

    # ── Input validation ─────────────────────────────────────────────

    def test_negative_current_raises(self) -> None:
        """Negative load current raises ValueError."""
        with pytest.raises(ValueError, match="Load current must be non-negative"):
            select_wire_size(-1.0)

    def test_zero_current(self) -> None:
        """Zero current → smallest wire (1.5 mm²)."""
        size, ampacity = select_wire_size(0.0)
        assert size == 1.5
        assert ampacity == 15.0

    # ── Continuous load factor ────────────────────────────────────────

    def test_continuous_load_factor_applied(self) -> None:
        """15A continuous → 18.75A adjusted → 2.5 mm²."""
        size, ampacity = select_wire_size(15.0, continuous=True)
        # 15 × 1.25 = 18.75 → needs 2.5mm² (ampacity 20A)
        assert size == 2.5
        assert ampacity == 20.0

    def test_continuous_backwards_compatible(self) -> None:
        """Default continuous=False → same as before."""
        size_default, amp_default = select_wire_size(15.0)
        size_explicit, amp_explicit = select_wire_size(15.0, continuous=False)
        assert size_default == size_explicit
        assert amp_default == amp_explicit

    def test_derating_factor_selects_larger_conductor(self) -> None:
        """A sourced installation factor must affect the actual selection."""
        size, ampacity = select_wire_size(
            15.0,
            ampacity_derating_factor=0.70,
        )

        assert size == 4.0
        assert ampacity == 27.0
        assert ampacity * 0.70 >= 15.0

    @pytest.mark.parametrize("factor", [0.0, -0.1, 1.01, float("nan")])
    def test_invalid_derating_factor_fails_closed(self, factor: float) -> None:
        with pytest.raises(
            ValueError,
            match="ampacity_derating_factor",
        ):
            select_wire_size(15.0, ampacity_derating_factor=factor)


def test_routed_wire_selection_fails_when_ampacity_table_has_no_compliant_size() -> None:
    with pytest.raises(
        ValueError,
        match="No standard conductor satisfies the adjusted branch-circuit ampacity",
    ):
        select_wire_size_for_voltage_drop(300.0, length_m=10.0)


def test_routed_wire_selection_fails_when_no_standard_size_passes_voltage_drop() -> None:
    with pytest.raises(
        ValueError,
        match="No standard conductor satisfies branch-circuit voltage drop",
    ):
        select_wire_size_for_voltage_drop(10.0, length_m=100_000.0)
