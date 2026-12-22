"""One set of fixture bodies for the 3D view, the IFC file, the sheets and the plan of a Run.

The model used to draw its own toilet, shower and basin from the room size. They could stand a metre away from
the fixtures that the pipes serve. A new Run freezes its placed fixtures here, and every view reads this record.
A Run without the record keeps the drawing it had.

A body is a box of the real outside size. It is not the shape of the product. Heights that no product drawing
gives are assumed and marked so.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from typing import Any

SCHEMA = "scaffold.sanitary_layout/1"
TAG_CODES = {"water_closet": "WC", "lavatory": "LAV", "shower": "SHR", "floor_drain": "FD", "kitchen_sink": "KS"}
NAMES = {"water_closet": "Water closet", "lavatory": "Basin", "shower": "Shower zone", "floor_drain": "Floor drain",
         "kitchen_sink": "Kitchen sink"}
# Outside height of the body, in mm. The source is the size line of the product drawing or its product page.
PRODUCT_HEIGHTS_MM = {"2531SC-WT-0": 730.0, "L710CDX2": 182.0}
# Drafting assumptions in mm above the finished floor.
ASSUMED_MM = {"toilet_height": 750.0, "toilet_bowl_top": 400.0, "toilet_tank_depth": 190.0, "basin_rim": 820.0,
              "basin_height": 180.0, "counter_top": 850.0, "sink_rim": 20.0, "floor_mark": 10.0}


def _digest(fixtures: Sequence[Mapping[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(fixtures, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def fixture_tags(fixtures: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """Number fixtures as the pipe drawings do: by floor and kind, from low Y, then low X."""
    counts: dict[str, int] = {}
    tags: dict[str, str] = {}
    for row in sorted(fixtures, key=lambda r: (r["floor_number"], r["y_m"], r["x_m"], r["fixture_type"], r["fixture_id"])):
        prefix = f"L{row['floor_number']:02d}-{TAG_CODES[row['fixture_type']]}"
        counts[prefix] = counts.get(prefix, 0) + 1
        tags[row["fixture_id"]] = f"{prefix}-{counts[prefix]:02d}"
    return tags


def _chosen_height(model: str | None) -> float | None:
    from app.services.sanitary_products import catalogue_rows

    row = next((r for r in catalogue_rows() if model and r["model"] == model), None)
    cell = row["data"]["values"].get("height_mm") if row else None
    return float(cell["value"]) if cell else None


def _heights(kind: str, model: str | None) -> tuple[float, float, str]:
    """Bottom and top above the finished floor in mm, and what they rest on."""
    known = PRODUCT_HEIGHTS_MM.get(model or "") or _chosen_height(model)
    if kind == "water_closet":
        return 0.0, known or ASSUMED_MM["toilet_height"], "PRODUCT_SIZE" if known else "ASSUMED_BOX"
    if kind == "lavatory":
        # The product gives its own height. The level of the rim is still a choice for the house.
        rim = ASSUMED_MM["basin_rim"]
        return rim - (known or ASSUMED_MM["basin_height"]), rim, "PRODUCT_SIZE_ASSUMED_LEVEL" if known else "ASSUMED_BOX"
    if kind == "kitchen_sink":
        return ASSUMED_MM["counter_top"], ASSUMED_MM["counter_top"] + ASSUMED_MM["sink_rim"], "ASSUMED_BOX"
    # A floor drain with a chosen model has its real plan size. Its mark on the floor stays symbolic.
    return 0.0, ASSUMED_MM["floor_mark"], "PRODUCT_SIZE_ASSUMED_LEVEL" if kind == "floor_drain" and model else "ASSUMED_BOX"


def freeze_layout(fixtures: Sequence[Mapping[str, Any]], design_run_id: str) -> dict[str, Any] | None:
    """Record the placed fixtures of a new Run, or None when any of them lacks a wall layout."""
    if not fixtures or any("layout_body_m" not in (f.get("source_ref") or {}) for f in fixtures):
        return None
    tags = fixture_tags(fixtures)
    rows = []
    for fixture in sorted(fixtures, key=lambda f: f["fixture_id"]):
        ref, info = fixture["source_ref"], fixture["presentation"]
        model = (info.get("connection_reference") or {}).get("model")
        if model is None and info["profile_id"].startswith("SCAFFOLD-SAN-RESERVATION/"):
            model = info["profile_id"].rsplit("/", 1)[1]
        low, high, status = _heights(fixture["fixture_type"], model)
        rows.append({
            "fixture_id": fixture["fixture_id"], "tag": tags[fixture["fixture_id"]], "kind": fixture["fixture_type"],
            "room_id": str(fixture["room_id"]), "floor_number": fixture["floor_number"],
            "x_m": fixture["x_m"], "y_m": fixture["y_m"], "model": model,
            "body_m": list(ref["layout_body_m"]), "bottom_mm": low, "top_mm": high, "shape_status": status,
            "ports_m": {k: list(v) for k, v in ref["layout_ports"].items()},
            "check": dict(ref["layout_check"]),
            **({"counters_m": dict(ref["layout_counters_m"])} if "layout_counters_m" in ref else {}),
        })
    return {"schema": SCHEMA, "design_run_id": design_run_id, "status": "PRELIMINARY / NOT FOR CONSTRUCTION",
            "assumed_mm": dict(ASSUMED_MM), "fixtures": rows, "sha256": _digest(rows)}


def read_layout(layout: Any, design_run_id: str, sanitary: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Return the frozen fixtures. Refuse a record that was edited or that belongs to another Run."""
    if layout is None:
        return []
    if not isinstance(layout, dict) or layout.get("schema") != SCHEMA:
        raise ValueError("Unknown sanitary layout record")
    rows = layout.get("fixtures")
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Invalid sanitary layout fixtures")
    if layout["design_run_id"] != design_run_id:
        raise ValueError(f"Sanitary layout belongs to run {layout['design_run_id']}, not {design_run_id}")
    if layout["sha256"] != _digest(rows):
        raise ValueError("Sanitary layout record was changed")
    if sanitary and sanitary.get("fixtures"):
        placed = {f["fixture_id"]: (f["floor_number"], str(f["room_id"]), f["x_m"], f["y_m"],
                                    list((f.get("source_ref") or {}).get("layout_body_m") or [])) for f in sanitary["fixtures"]}
        drawn = {r["fixture_id"]: (r["floor_number"], r["room_id"], r["x_m"], r["y_m"], r["body_m"]) for r in rows}
        if len(drawn) != len(rows) or len(placed) != len(sanitary["fixtures"]) or placed != drawn:
            raise ValueError("Sanitary layout record does not match the calculated fixtures")
    if any(not all(math.isfinite(v) for v in r["body_m"]) or r["body_m"][2] <= r["body_m"][0]
           or r["body_m"][3] <= r["body_m"][1] or r["top_mm"] <= r["bottom_mm"] for r in rows):
        raise ValueError("Invalid sanitary fixture body")
    return rows


def body_boxes(row: Mapping[str, Any]) -> list[tuple[str, list[float], float, float]]:
    """Split one body into named boxes: part, plan rectangle in metres, bottom and top in mm."""
    x0, y0, x1, y1 = row["body_m"]
    low, high = row["bottom_mm"], row["top_mm"]
    if row["kind"] != "water_closet":
        return [("body", [x0, y0, x1, y1], low, high)]
    # Both parts stay inside the outside size of the product.
    split = y1 - min(ASSUMED_MM["toilet_tank_depth"] / 1000, (y1 - y0) / 2)
    seat = min(ASSUMED_MM["toilet_bowl_top"], high)
    return [("bowl", [x0, y0, x1, split], low, seat), ("tank", [x0, split, x1, y1], low, high)]
