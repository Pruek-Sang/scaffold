"""Frozen Thai cost comparisons for new draft estimates. Never populate a payable rate."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

EDITION = "TH-2026-12-12-v1"
_FILE = Path(__file__).resolve().parents[2] / "assets" / "boq" / "benchmark-th-v1.json"
_DIGEST = "3acdf38f7244a8801da8a22158fab063209bfdda69012a997d096f7b564c263d"
_STEEL = {
    "CIV-REBAR-SD40-DB12": "DB12",
    "CIV-REBAR-SD40-DB16": "DB16",
    "CIV-REBAR-SR24-RB9": "RB9",
}


def comparison_snapshot() -> dict[str, Any]:
    """Lock just the eligible source rows at creation. Do not query current prices on replay."""
    raw = _FILE.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != _DIGEST:
        raise ValueError("Unexpected benchmark edition")
    doc = json.loads(raw)
    if (doc["status"], doc["currency"], doc["edition"]) != ("REFERENCE_ONLY", "THB", EDITION):
        raise ValueError("Invalid preliminary price reference")
    return {
        "edition": EDITION, "sha256": _DIGEST, "status": "REFERENCE_ONLY",
        "rates": {key: doc["rates"][key] for key in (*_STEEL.values(), "WALL")},
        "sources": {key: doc["sources"][key] for key in ("S1", "S2")},
    }


def reference_for(
    book: dict[str, Any] | None, held: dict[str, Any], source: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Match exact rebar codes or preliminary plaster/paint work, never substitute equipment."""
    if not book or book.get("status") != "REFERENCE_ONLY" or book.get("edition") != EDITION:
        return None
    if source is None and held.get("section") == "plaster_paint" and held.get("unit") == "m2":
        key = "WALL"
        expected_unit = "ตร.ม."
    elif source and source.get("kind") == "rebar" and held.get("unit") == source.get("unit") == "kg":
        key = _STEEL.get(str(source.get("catalog_code")), "")
        if not key or str(source.get("quantity_evidence_id")) != str(held.get("quantity_evidence_id")):
            return None
        expected_unit = "กก."
    else:
        return None
    rate = book["rates"][key]
    source_key, material, labour, unit, limit = rate
    if unit != expected_unit or material is None or labour is None:
        return None
    quantity = Decimal(str(held["quantity"]))
    if not quantity.is_finite() or quantity <= 0:
        return None
    amount = (quantity * (Decimal(material) + Decimal(labour))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    origin = book["sources"][source_key]
    return {
        "edition": book["edition"], "status": "REFERENCE_ONLY", "source": origin["label"],
        "url": origin["url"], "key": key, "unit": unit, "material": float(material),
        "labour": float(labour), "amount": float(amount), "limit": limit,
    }
