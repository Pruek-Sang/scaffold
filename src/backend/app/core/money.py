"""Deterministic currency arithmetic shared by persistence and renderers."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal, ROUND_HALF_UP

THB_QUANTUM = Decimal("0.01")
THAI_BOQ_DEFAULT_VAT_RATE = 0.07


def _decimal(value: Decimal | int | float | str) -> Decimal:
    """Convert through text so binary float tails never choose the rounding rule."""

    return value if isinstance(value, Decimal) else Decimal(str(value))


def round_thb(value: Decimal | int | float | str) -> float:
    """Round a THB amount to satang using commercial half-up rounding."""

    return float(_decimal(value).quantize(THB_QUANTUM, rounding=ROUND_HALF_UP))


def line_total_thb(
    quantity: Decimal | int | float | str,
    unit_price: Decimal | int | float | str,
) -> float:
    """Return the currency amount for one BOQ line."""

    return round_thb(_decimal(quantity) * _decimal(unit_price))


def sum_thb(values: Iterable[Decimal | int | float | str]) -> float:
    """Sum already materialized currency amounts and normalize the result."""

    total = sum((_decimal(value) for value in values), start=Decimal("0"))
    return round_thb(total)
