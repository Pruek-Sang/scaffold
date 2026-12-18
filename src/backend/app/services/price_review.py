"""Prove that every measured quantity has one price decision and that a missing price stays visible."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from typing import Any

from app.core.money import line_total_thb


def evidence_id(row: dict[str, Any]) -> str:
    return str(row.get("quantity_evidence_id") or (row.get("price_snapshot") or {}).get("quantity_evidence_id") or "")


def price_problems(
    measured: list[dict[str, Any]], priced: list[dict[str, Any]], register: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    """Return the broken price decisions and the lines that still wait for a price."""
    problems: list[str] = []
    waiting = [row for row in register if row.get("price_status") == "UNPRICED"]
    source = {evidence_id(row): row for row in measured}
    decisions = Counter(evidence_id(row) for row in [*priced, *waiting])
    if not source:
        problems.append("No measured quantity")
    for key, row in source.items():
        if decisions[key] != 1:
            problems.append(f"{row.get('description') or key} has {decisions[key]} price decisions")
    problems += [f"{key or 'A price row'} has no measured quantity" for key in decisions.keys() - source.keys()]
    for row in priced:
        name = row.get("description") or evidence_id(row)
        rate, amount = row.get("unit_price_thb"), row.get("total_price_thb")
        # A real zero rate needs its own source. The price book has none, so zero means a lost price.
        if not rate or Decimal(str(rate)) <= 0:
            problems.append(f"{name} has no rate but is not marked as pending")
        elif amount is None or Decimal(str(amount)) != Decimal(str(line_total_thb(row["quantity"], rate))):
            problems.append(f"{name} amount does not equal quantity times rate")
    gaps = []
    for row in waiting:
        name = row.get("description") or source.get(evidence_id(row), {}).get("description") or evidence_id(row)
        if not row.get("finding"):
            problems.append(f"{name} waits for a price without a reason")
        if row.get("unit_price_thb") or row.get("total_price_thb"):
            problems.append(f"{name} is pending and priced at the same time")
        gaps.append(f"{name} waits for a price")
    return problems, gaps


def compare_prices(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, Decimal]:
    """Split the change of the priced subtotal into a quantity part and a price part."""
    old, new = ({evidence_id(row): row for row in rows} for rows in (before, after))
    quantity = price = Decimal(0)
    for key in old.keys() | new.keys():
        first, last = (
            (Decimal(str(row["quantity"])), Decimal(str(row["unit_price_thb"])), Decimal(str(row["total_price_thb"])))
            if row else (Decimal(0), None, Decimal(0)) for row in (old.get(key), new.get(key)))
        # A line that exists on one side only is a quantity change at its own rate.
        rate_change = Decimal(0) if first[1] is None or last[1] is None else (last[1] - first[1]) * last[0]
        rate_change = rate_change.quantize(Decimal("0.01"))
        price += rate_change
        quantity += last[2] - first[2] - rate_change
    return {"quantity_thb": quantity, "price_thb": price, "total_thb": quantity + price}
