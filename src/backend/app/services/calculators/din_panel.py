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


def layout() -> dict[str, Any]:
    """One row-local span per way. M1–M3 are the main and upper M18 stays free."""
    return {
        "layout_kind": KIND,
        "profile_id": PROFILE,
        "source_status": "derived_preliminary",
        "source_id": sha256(json.dumps(profile(), sort_keys=True).encode()).hexdigest(),
        "main": {"row": 1, "start_module": 1, "modules": 3},
        "rows": 2,
        "modules_per_row": 18,
        "ways": [
            {
                "slot": slot,
                "row": 1 if slot <= 7 else 2,
                "phase": "L1",
                "start_module": 4 + 2 * (slot - 1) if slot <= 7 else 1 + 2 * (slot - 8),
                "modules": 2,
                "reserved": slot > 12,
            }
            for slot in range(1, 17)
        ],
        "circuit_slots": {key: [n] for n, key in enumerate(CIRCUITS, 1)},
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
        and len(circuits) == len(CIRCUITS)
        and {c.get("circuit_id"): c.get("load_type") for c in circuits} == CIRCUITS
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
    plan = layout()
    summary.update(
        status="derived_preliminary",
        occupied_modules=27,
        reserved_modules=8,
        remaining_modules=9,
        unallocated_modules=1,
        occupied_by_row=[17, 10],
        spare_ways=[13, 14, 15, 16],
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
