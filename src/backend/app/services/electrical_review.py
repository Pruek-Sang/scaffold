"""Follow every calculated device to its circuit, panel and main breaker, and name each gap."""

from __future__ import annotations

from collections import Counter
from typing import Any

# These machines have no selected model yet, so no source gives their mounting height.
EQUIPMENT_TYPES = frozenset({"air_conditioner", "water_heater", "pump", "motor", "ev_charger", "ventilation_fan"})
PROVISION_STATUS = "EQUIPMENT_NOT_SELECTED"
PROVISION_REASONS = {
    "air_conditioner": "No indoor unit is selected. Its manual sets the mounting height.",
    "water_heater": "No heater is selected. Its manual sets the height and the pipe connections.",
    "pump": "No pump is selected. Its manual sets the base height.",
    "motor": "No motor is selected. Its manual sets the base height.",
    "ev_charger": "No charger is selected. Its manual sets the mounting height.",
    "ventilation_fan": "No fan is selected. Its manual sets the wall opening and the mounting height.",
    "future_connection": "Reserved connection for a later solar system. Nothing is installed now.",
}


def provision(device_type: str) -> dict[str, str]:
    """State why a reserved position has no height, instead of inventing one."""
    return {"provision_status": PROVISION_STATUS if device_type in EQUIPMENT_TYPES else "FUTURE_CONNECTION",
            "provision_reason": PROVISION_REASONS[device_type]}


def height_gaps(devices: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Return the (type, label) of every device with neither a height nor a stated reason."""
    return [
        (device["type"], str(device["label"])) for device in devices
        if device.get("mounting_height_m") is None
        and not (device["type"] in PROVISION_REASONS
                 and device.get("provision_status") and device.get("provision_reason"))
    ]


def chain_problems(devices: list[dict[str, Any]], electrical: dict[str, Any]) -> list[str]:
    """Check device → circuit → panel → main breaker, and back from each circuit to a device."""
    circuits = {str(row["circuit_id"]): row for row in electrical.get("circuits") or []}
    panel_id = str(electrical.get("panel_id") or (electrical.get("service_panel_placement") or {}).get("panel_id"))
    problems = []
    if not circuits:
        problems.append("The run has no circuit")
    used: Counter[str] = Counter()
    controlled = {str(key) for device in devices if device["type"] == "switch"
                  for key in device.get("controlled_device_ids") or []}
    by_id = {str(d["id"]): d for d in devices}
    if len(by_id) != len(devices):
        problems.append("Duplicate device ID")
    if len(circuits) != len(electrical.get("circuits") or []):
        problems.append("Duplicate circuit ID")
    panels = [device for device in devices if device["type"] == "distribution_panel"]
    if [str(device["label"]) for device in panels] != [panel_id]:
        problems.append(f"Panel {panel_id} is not placed exactly once")
    for device in devices:
        if device["type"] in {"distribution_panel", "future_connection"}:
            continue
        circuit = str(device.get("circuit_id"))
        if circuit not in circuits:
            problems.append(f"{device['label']} has no circuit")
            continue
        if device["type"] == "switch":
            targets = device.get("controlled_device_ids") or []
            if len(targets) != len(set(targets)):
                problems.append(f"{device['label']} has duplicate light references")
            for key in targets:
                light = by_id.get(str(key))
                # The target reports its own missing circuit. Only compare two existing circuits.
                if light and str(light.get("circuit_id")) in circuits and (
                        light["type"] != "light" or str(light["circuit_id"]) != circuit):
                    problems.append(f"{device['label']} controls {key} outside its lighting circuit {circuit}")
        else:
            used[circuit] += 1
        if device["type"] == "light" and str(device["id"]) not in controlled:
            problems.append(f"{device['label']} has no switch")
    for code in sorted(controlled - by_id.keys()):
        problems.append(f"A switch controls the missing device {code}")
    for code, row in sorted(circuits.items()):
        if not used[code]:
            problems.append(f"Circuit {code} has no device")
        elif row.get("quantity") is not None and used[code] != row["quantity"]:
            problems.append(f"Circuit {code} has {used[code]} devices, expected {row['quantity']}")
        if str(row.get("panel_id") or panel_id) != panel_id:
            problems.append(f"Circuit {code} belongs to another panel")
        if not float(row.get("breaker_a") or row.get("breaker_amps") or 0) > 0:
            problems.append(f"Circuit {code} has no breaker")
    main = electrical.get("main_breaker_a")
    if main is None or float(main) + 0.01 < float(electrical.get("main_current_a") or 0):
        problems.append("The main breaker is missing or smaller than the main current")
    return problems


def panel_position(electrical: dict[str, Any]) -> list[Any]:
    panel = electrical.get("service_panel_placement") or {}
    return [panel.get(key) for key in ("panel_id", "x_m", "y_m", "mounting_height_m")]


def electrical_problems(
    electrical: dict[str, Any], source: dict[str, Any] | None = None,
) -> tuple[list[str], list[str]]:
    """Return (problems, open gaps). A gap that the source run already had stays open, not new."""
    devices = electrical.get("coordination_devices") or []
    problems = chain_problems(devices, electrical)
    gaps = height_gaps(devices)
    known = Counter(kind for kind, _ in height_gaps((source or {}).get("coordination_devices") or []))
    open_gaps = []
    for kind, label in gaps:
        text = f"{label} has no mounting height and no reason"
        if known[kind]:
            known[kind] -= 1
            open_gaps.append(text)
        else:
            problems.append(text)
    if source is not None and panel_position(electrical) != panel_position(source):
        problems.append(f"The panel moved from {panel_position(source)} to {panel_position(electrical)}")
    return problems, open_gaps
