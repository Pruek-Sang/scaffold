"""
Unit tests for breaker_sizer.py — MCB rating selection.

Tests:
  - Normal selection: load current maps to next standard MCB up
  - Exact match: load equals a standard rating
  - Overflow: load exceeds largest breaker
  - Edge cases: zero current, negative current
"""

from __future__ import annotations

import pytest

from app.services.calculators.breaker_sizer import (
    select_breaker,
    select_main_breaker,
)
from app.services.calculators.constants import MCB_RATINGS


class TestSelectBreaker:
    """Tests for select_breaker function."""

    # ── Normal selection ─────────────────────────────────────────────

    def test_19a_selects_20a(self) -> None:
        """19.25 A → MCB 20 A."""
        rating, utilization = select_breaker(19.25)
        assert rating == 20.0
        assert utilization == pytest.approx(96.25, rel=1e-3)

    def test_38a_selects_40a(self) -> None:
        """38.49 A → MCB 40 A."""
        rating, utilization = select_breaker(38.49)
        assert rating == 40.0
        assert utilization == pytest.approx(96.225, rel=1e-3)

    def test_12a_selects_16a(self) -> None:
        """12 A → MCB 16 A."""
        rating, utilization = select_breaker(12.0)
        assert rating == 16.0
        assert utilization == 75.0

    # ── Exact match ──────────────────────────────────────────────────

    def test_exact_rating(self) -> None:
        """Load exactly equals a standard MCB rating."""
        for rating in MCB_RATINGS:
            r, util = select_breaker(rating)
            assert r == rating
            assert util == 100.0

    # ── Zero current ─────────────────────────────────────────────────

    def test_zero_current(self) -> None:
        """Zero current → smallest MCB (6 A), 0% utilization."""
        rating, utilization = select_breaker(0.0)
        assert rating == 6.0
        assert utilization == 0.0

    # ── Overflow ─────────────────────────────────────────────────────

    def test_overflow_fails_closed(self) -> None:
        """A load beyond the table must not return an undersized MCB."""
        with pytest.raises(ValueError, match="No standard MCB"):
            select_breaker(100.0)

    @pytest.mark.parametrize("value", [float("nan"), float("inf")])
    def test_non_finite_current_fails_closed(self, value: float) -> None:
        with pytest.raises(ValueError, match="finite"):
            select_breaker(value)

    # ── Input validation ─────────────────────────────────────────────

    def test_negative_current_raises(self) -> None:
        """Negative current raises ValueError."""
        with pytest.raises(ValueError, match="Load current must be non-negative"):
            select_breaker(-5.0)

    # ── Continuous load factor ────────────────────────────────────────

    def test_continuous_load_factor_applied(self) -> None:
        """20A continuous → 25A adjusted → MCB 25A."""
        rating, utilization = select_breaker(20.0, continuous=True)
        # 20 × 1.25 = 25 → exactly 25A breaker
        assert rating == 25.0
        assert utilization == 80.0  # load / rating = 20/25 * 100 = 80%

    def test_continuous_backwards_compatible(self) -> None:
        """Default continuous=False → same as before."""
        r_default, u_default = select_breaker(20.0)
        r_explicit, u_explicit = select_breaker(20.0, continuous=False)
        assert r_default == r_explicit
        assert u_default == u_explicit


class TestSelectMainBreaker:
    def test_service_load_above_branch_range_selects_mccb_rating(self) -> None:
        rating, utilization = select_main_breaker(96.524)
        assert rating == 100.0
        assert utilization == pytest.approx(96.524)

    def test_service_load_above_supported_table_fails_closed(self) -> None:
        with pytest.raises(ValueError, match="No standard main/service breaker"):
            select_main_breaker(200.0)
