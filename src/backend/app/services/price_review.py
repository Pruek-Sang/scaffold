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
    if len(source) != len(measured) or "" in source:
        problems.append("Missing or duplicate measured quantity identity")
    if not source:
        problems.append("No measured quantity")
    for key, row in source.items():
        if decisions[key] != 1:
            problems.append(f"{row.get('description') or key} has {decisions[key]} price decisions")
    problems += [f"{key or 'A price row'} has no measured quantity" for key in decisions.keys() - source.keys()]
    for row in [*priced, *waiting]:
        key = evidence_id(row)
        if key in source and row.get("quantity") is not None and (
                Decimal(str(row["quantity"])) != Decimal(str(source[key]["quantity"]))):
            problems.append(f"{key} differs from its measured quantity")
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
        if row.get("unit_price_thb") is not None or row.get("total_price_thb") is not None:
            problems.append(f"{name} is pending and priced at the same time")
        gaps.append(f"{name} waits for a price")
    return problems, gaps


def _amounts(row: dict[str, Any] | None) -> tuple[Decimal, Decimal | None, Decimal]:
    if row is None:
        return Decimal(0), None, Decimal(0)
    return Decimal(str(row["quantity"])), Decimal(str(row["unit_price_thb"])), Decimal(str(row["total_price_thb"]))


def compare_prices(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, Decimal]:
    """Split the change of the priced subtotal into a quantity part and a price part."""
    old, new = ({evidence_id(row): row for row in rows} for rows in (before, after))
    quantity = price = Decimal(0)
    for key in old.keys() | new.keys():
        _, old_rate, old_total = _amounts(old.get(key))
        count, new_rate, new_total = _amounts(new.get(key))
        # A line that exists on one side only is a quantity change at its own rate.
        rate_change = Decimal(0) if old_rate is None or new_rate is None else (new_rate - old_rate) * count
        rate_change = rate_change.quantize(Decimal("0.01"))
        price += rate_change
        quantity += new_total - old_total - rate_change
    return {"quantity_thb": quantity, "price_thb": price, "total_thb": quantity + price}


def pending_review_problems(
    register: list[dict[str, Any]], finishes: list[dict[str, Any]], review: dict[str, Any],
) -> list[str]:
    """Reconcile priced scope and separately measured finishes by identity and quantity."""
    held = [r for r in register if r.get("price_status") == "UNPRICED"]
    expected = {evidence_id(r): r for r in [*held, *finishes]}
    rows = review["pending"]
    keys = [r["ref"] for r in rows]
    problems = []
    if (len(expected) != len(held) + len(finishes) or not all(keys) or len(set(keys)) != len(keys)
            or set(keys) != expected.keys() or review["pending_count"] != len(keys)
            or review["pending_breakdown"] != {"measured": len(held), "finishes": len(finishes)}):
        problems.append("Pending estimate inventory differs from BOQ and finish takeoff")
    for row in rows:
        original = expected.get(row["ref"])
        if (not original or row.get("amount") is not None or not row.get("reason")
                or row.get("status") != "UNPRICED" or not row.get("price_class")
                or row.get("unit") != original.get("unit")
                or Decimal(str(row["quantity"])) != Decimal(str(original["quantity"]))):
            problems.append(f"Pending decision differs for {row['ref']}")
    return problems


def _first_wording(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """The row with the note of the frozen price edition, as Runs before 25 December 2026 saved it."""
    from app.services.calculators.public_price_reference import _WORDING, _edition

    current = _WORDING.get(str((row or {}).get("code")), {}).get("note")
    if row is None or current is None or row.get("note") != current:
        return row
    item = next(item for item in _edition()["items"].values() if item["ref_key"] == row["code"])
    return {**row, "note": item["note_th"]}


def verify_budget(data: Any, review: dict[str, Any], saved: dict[str, Any] | None) -> None:
    """Re-price from the same Run and frozen books. Totals alone cannot prove coverage."""
    from app.services.calculators.boq_budget import build_budget

    expected = build_budget(data, review)
    run = expected["run"]
    if not isinstance(saved, dict) or saved.keys() != expected.keys():
        raise ValueError(f"Missing or invalid budget for run {run}")
    for field in ("items", "covered", "pipe_accessories"):
        if field not in expected:
            continue
        identity = "id" if field == "pipe_accessories" else "ref"

        def indexed(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
            result = {}
            if not isinstance(rows, list):
                raise ValueError(f"Invalid budget {run}/{field}")
            for row in rows:
                key = row.get(identity) if isinstance(row, dict) else None
                if not isinstance(key, str) or not key or key in result:
                    raise ValueError(f"Missing or duplicate budget identity {run}/{field}/{key}")
                result[key] = row
            return result

        original = indexed(expected[field])
        frozen = indexed(saved[field])
        for key in sorted(original.keys() | frozen.keys()):
            if frozen.get(key) not in (original.get(key), _first_wording(original.get(key))):
                raise ValueError(f"Inconsistent budget {run}/{field}/{key}")
    for field, value in expected.items():
        if field not in {"items", "covered", "pipe_accessories"} and saved[field] != value:
            raise ValueError(f"Inconsistent budget {run}/{field}")
