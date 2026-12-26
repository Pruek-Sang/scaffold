"""Owner's preliminary 2 x 18 module LP-1. No product or installation certification."""

from __future__ import annotations

from hashlib import sha256
import json
from typing import Any

PROFILE = "muji_din_36_v1"
KIND = "din_rail_two_rows"
TYPES = (
    ("lighting",) * 2
    + ("receptacle",) * 5
    + ("water_heater",) * 2
    + ("air_conditioner",) * 2
    + ("pump",)
)
CIRCUITS = {f"C-{n:02}": kind for n, kind in enumerate(TYPES, 1)}


def profile() -> dict[str, Any]:
    """Freeze a design assumption separately from the immutable Q2 rate book."""
    return {
        "model": "LP-1 DIN 2x18M PRELIMINARY",
        "brand": "UNSPECIFIED",
        "system": "1P 2W 230V 50Hz",
        "edition": PROFILE,
        "source": "SCAFFOLD_RF04_MUJI_PRELIMINARY.md#lp1-din36",
        "main_breaker_type": "MCB_2P_80A_10kA",
        "main_breaker_poles": 2,
        "main_modules": 3,
        "bus_rating_a": 100,
        "usable_ways": 16,
        "module_capacity": 36,
        "panel_layout": KIND,
        "branch_policy": "ELEC-RCBO-DIN",
        "mounting_center_height_m": 1.5,
        "working_clearance_mm": {"depth": 1000, "width": 750, "door_swing_deg": 90},
        # Wall-mounted enclosure only. No inference about the bus, terminals or door kit.
        "dimensions_mm": {"width": 382, "height": 382, "depth": 120},
        "envelope_reference": "ABB MISTRAL41W 1SPE007717F2300, catalogue p.30",
        "feeder_reference": {
            "type": "THW",
            "conductors_mm2": [25, 25],
            "pe_mm2": 16,
            "source": "SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md#2.2",
            "status": "NEEDS_ENGINEER_REVIEW",
        },
        "construction_release": False,
    }


def rail_layout(
    circuits: dict[str, list[str]], rows: tuple[str | None, ...], *, modules: int, main_modules: int,
) -> dict[str, Any]:
    """Pack two-module RCBOs without crossing a rail, moving a phase or overlapping the main."""
    ids = [key for group in circuits.values() for key in group]
    if (not rows or not 0 < main_modules <= modules or len(ids) != len(set(ids))
            or any(not key for key in ids) or any(not phase or phase not in rows for phase in circuits)):
        raise ValueError("Ambiguous DIN circuits, phase or main")
    pending = {phase: iter(group) for phase, group in circuits.items()}
    ways: list[dict[str, Any]] = []
    slots: dict[str, list[int]] = {}
    for row, phase in enumerate(rows, 1):
        if phase is None:
            continue  # Dedicated incomer rail.
        start = 1 + (main_modules if row == 1 else 0)
        for offset in range(start, modules, 2):
            slot = len(ways) + 1
            key = next(pending[phase], None) if phase in pending else None
            if key is not None:
                slots[key] = [slot]
            ways.append({"slot": slot, "row": row, "phase": phase, "start_module": offset,
                         "modules": 2, "reserved": key is None})
    if slots.keys() != set(ids):
        raise ValueError(f"Not enough DIN modules for {sorted(set(ids) - slots.keys())}")
    return {"rows": len(rows), "modules_per_row": modules,
            "main": {"row": 1, "start_module": 1, "modules": main_modules},
            "ways": ways, "circuit_slots": slots}


def circuit_types(circuits: list[dict[str, Any]]) -> dict[str, str] | None:
    """The fixed circuits, then fan circuits in the ways that are still free. Anything else is another panel."""
    fans = [f"C-{n:02}" for n in range(len(CIRCUITS) + 1, len(circuits) + 1)]
    expected = {**CIRCUITS, **dict.fromkeys(fans, "ventilation_fan")}
    fits = len(expected) == len(circuits) <= profile()["usable_ways"]
    return expected if fits and {c.get("circuit_id"): c.get("load_type") for c in circuits} == expected else None


def layout(circuits: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """One row-local span per way. M1–M3 are the main and upper M18 stays free."""
    expected = CIRCUITS if circuits is None else circuit_types(circuits)
    if expected is None:
        raise ValueError("The circuits do not match the draft LP-1 layout")
    panel = profile()
    return {
        "layout_kind": KIND,
        "profile_id": PROFILE,
        "source_status": "derived_preliminary",
        "source_id": sha256(json.dumps(panel, sort_keys=True).encode()).hexdigest(),
        **rail_layout({"L1": list(expected)}, ("L1", "L1"), modules=panel["module_capacity"] // 2,
                      main_modules=panel["main_modules"]),
    }


def matches(electrical: dict[str, Any]) -> bool:
    """The calculator selects the main. A different result cannot inherit this assembly."""
    circuits = electrical.get("circuits", [])
    meter = electrical.get("meter") or {}
    return (
        electrical.get("phase_count") == 1
        and electrical.get("voltage_ln") == 230
        and electrical.get("panel_id") == "LP-1"
        and electrical.get("main_breaker_a") == 80
        and meter.get("rating") == "30(100)A"
        and meter.get("phase_count") == 1
        and meter.get("sizing_current_a") == electrical["main_breaker_a"]
        and circuit_types(circuits) is not None
        and all(
            c.get("phase") == "L1"
            and type(c.get("poles")) is int
            and c["poles"] == 1
            and c.get("requires_rcd") is True
            and c.get("rcd_type") == "RCBO 30mA"
            and c.get("breaker_type") == "RCBO"
            and c.get("ic_ka") == 6
            and c.get("breaker_a") in (6, 10, 16)
            for c in circuits
        )
    )


def apply(electrical: dict[str, Any], summary: dict[str, Any]) -> None:
    """Apply only after checking for explicit service equipment and panel data."""
    if not matches(electrical):
        raise ValueError(
            "NEEDS_ENGINEER_INPUT: calculated loads no longer match the draft LP-1 layout"
        )
    plan = layout(electrical["circuits"])
    occupied = [plan["main"]["modules"]] + [0] * (plan["rows"] - 1)
    spare = [way for way in plan["ways"] if way["reserved"]]
    for way in plan["ways"]:
        if not way["reserved"]:
            occupied[way["row"] - 1] += way["modules"]
    remaining = plan["rows"] * plan["modules_per_row"] - sum(occupied)
    reserved = sum(way["modules"] for way in spare)
    summary.update(
        status="derived_preliminary",
        occupied_modules=sum(occupied),
        reserved_modules=reserved,
        remaining_modules=remaining,
        unallocated_modules=remaining - reserved,
        occupied_by_row=occupied,
        spare_ways=[way["slot"] for way in spare],
        construction_release=False,
        profile_sha256=plan["source_id"],
    )
    for key, values in (
        ("service_equipment", {"main_breaker_type": "MCB", "main_breaker_poles": 2}),
        (
            "panel_basis",
            {
                "bus_rating_a": 100,
                "module_capacity": 36,
                "usable_ways": 16,
                "main_ic_ka": 10,
            },
        ),
    ):
        electrical[key] = {
            **values,
            "field_sources": {
                k: {
                    "source_status": "derived_preliminary",
                    "profile_id": PROFILE,
                    "source_sha256": plan["source_id"],
                }
                for k in values
            },
        }
    electrical["panel_basis"]["way_layout"] = plan
    electrical.setdefault("warnings", []).append(
        "LP-1 DIN 36M · PRELIMINARY / NOT FOR CONSTRUCTION · รอวิศวกรตรวจรุ่นตู้ อุปกรณ์ สายเมน และการติดตั้ง"
    )
