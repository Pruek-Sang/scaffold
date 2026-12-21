"""Preliminary branch takeoff, in the same 0.1 mm increments as the stored devices."""

from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

Point = tuple[int, int, int]
SCALE = 10_000


def _ticks(value: Any) -> int:
    amount = Decimal(str(value)) * SCALE
    if not amount.is_finite():
        raise ValueError("Invalid branch coordinate")
    return int(amount.to_integral_value(rounding=ROUND_HALF_UP))


def measure_branch(
    circuit: dict[str, Any], panel: dict[str, Any], devices: list[dict[str, Any]], levels: dict[str, float],
) -> dict[str, Any]:
    """Measure an orthogonal preliminary layout. Each circuit has its own conduit.

    Rise or drop at the source, then run X and Y. Within a circuit a common
    feed is one set of conductors. Separate switched legs retain their own
    conductors even if part of their path occupies the same conduit.
    """
    key = circuit["circuit_id"]

    def point(d: dict[str, Any]) -> Point:
        floor = d["floor_id"]
        if floor not in levels or d.get("mounting_height_m") is None:
            raise ValueError(f"{key}: missing level for {d.get('id', floor)}")
        # Mounting heights persist as NUMERIC(6,3), unlike XY which is NUMERIC(10,4).
        height = Decimal(str(d["mounting_height_m"])).quantize(Decimal(".001"), rounding=ROUND_HALF_UP)
        z = _ticks(levels[floor]) + _ticks(height)
        return _ticks(d["x_m"]), _ticks(d["y_m"]), z

    start = point(panel)
    targets = {d["id"]: point(d) for d in devices}
    switches = [d for d in devices if d["type"] == "switch"]
    loads = [d for d in devices if d["type"] != "switch"]
    if (not loads or len(targets) != len(devices) or len(loads) != circuit["quantity"]
            or any(d["circuit_id"] != key or d["type"] != (
                "light" if circuit["type"] == "lighting" else circuit["type"]) for d in loads)):
        raise ValueError(f"{key}: branch inventory mismatch")
    controls: dict[str, list[str]] = defaultdict(list)
    light_ids = {d["id"] for d in loads if d["type"] == "light"}
    for switch in switches:
        linked = switch.get("controlled_device_ids") or []
        if not linked or len(linked) != len(set(linked)) or not set(linked) <= light_ids:
            raise ValueError(f"{key}: broken control {switch['id']}")
        for link in linked:
            controls[link].append(switch["id"])
    if set(controls) != light_ids:
        raise ValueError(f"{key}: missing light controls")

    spans: dict[tuple[int, Point], list[tuple[int, int, str, int]]] = defaultdict(list)

    def connect(a: Point, b: Point, bundle: str, count: int) -> int:
        length = 0
        for axis in (2, 0, 1):
            if a[axis] == b[axis]:
                continue
            lo, hi = sorted((a[axis], b[axis]))
            fixed = list(a)
            fixed[axis] = 0
            spans[axis, (fixed[0], fixed[1], fixed[2])].append((lo, hi, bundle, count))
            length += hi - lo
            fixed[axis] = b[axis]
            a = (fixed[0], fixed[1], fixed[2])
        return length

    lengths: dict[str, float] = {}
    base_count = int(circuit.get("conductor_count") or 3)
    if base_count < 3:
        raise ValueError(f"{key}: insufficient branch conductors")
    for load in loads:
        target = load["id"]
        via = sorted(controls.get(target, ()), key=lambda uid: targets[uid])
        if len(via) > 2:
            raise ValueError(f"{key}: unsupported switch chain")
        here, distance, bundle = start, 0, "feed"
        for i, uid in enumerate(via):
            distance += connect(here, targets[uid], bundle, base_count + int(i > 0))
            here = targets[uid]
            bundle = "switched:" + uid if i == len(via) - 1 else "travellers:" + uid
        distance += connect(here, targets[target], bundle, base_count)
        lengths[target] = distance / SCALE

    segments = []
    for (axis, fixed_point), intervals in sorted(spans.items()):
        cuts = sorted({v for lo, hi, _, _ in intervals for v in (lo, hi)})
        for lo, hi in zip(cuts, cuts[1:]):
            bundles = {name: n for a, b, name, n in intervals if a <= lo and b >= hi}
            if not bundles:
                continue
            left, right = list(fixed_point), list(fixed_point)
            left[axis], right[axis] = lo, hi
            segments.append({"from": left, "to": right, "bundles": bundles})
    if not segments:
        raise ValueError(f"{key}: empty path")
    conduit, wire, peak = segment_totals(segments)
    return {
        "schema": "scaffold.branch_route/1", "circuit_id": key, "method": "provisional_zxy",
        "ticks_per_m": SCALE, "panel": list(start), "terminals": {d: list(p) for d, p in targets.items()},
        "path_lengths_m": lengths, "longest_m": max(lengths.values()), "segments": segments,
        "conduit_m": conduit, "wire_m": wire, "peak_conductors": peak,
    }


def segment_totals(segments: list[dict[str, Any]]) -> tuple[float, float, int]:
    """Reconcile conduit and individual wire quantities without rounding intermediate lengths."""
    conduit = wire = peak = 0
    ends: dict[tuple[int, ...], int] = {}
    for row in segments:
        a, b = row["from"], row["to"]
        if len(a) != 3 or len(b) != 3 or any(type(v) is not int for v in (*a, *b)):
            raise ValueError("Invalid branch endpoints")
        axis, = [i for i in range(3) if a[i] != b[i]]
        line = (axis, *(v for i, v in enumerate(a) if i != axis))
        if b[axis] <= a[axis] or ends.get(line, a[axis]) > a[axis]:
            raise ValueError("Overlapping or reversed branch segment")
        ends[line] = b[axis]
        counts = row["bundles"]
        if not counts or any(type(n) is not int or n < 3 for n in counts.values()):
            raise ValueError("Invalid conductor bundle")
        length = b[axis] - a[axis]
        count = sum(counts.values())
        conduit += length
        wire += length * count
        peak = max(peak, count)
    return conduit / SCALE, wire / SCALE, peak


def unresolved_terminals(devices: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Reserve unsupported equipment without inventing a device height or a verified cable path."""
    missing: dict[str, list[str]] = defaultdict(list)
    for device in devices:
        if (device["type"] in {"air_conditioner", "pump", "motor", "water_heater", "ev_charger"}
                and device.get("mounting_height_m") is None):
            missing[device["circuit_id"]].append(device["id"])
    return {key: sorted(ids) for key, ids in sorted(missing.items())}


def verify_branch_routes(electrical: dict[str, Any], geometry: dict[str, Any]) -> None:
    """Reject a mismatched persisted device, route or sizing length on replay."""
    levels = {f["id"]: f["level_z_m"] for f in geometry["floors"]}
    panel = electrical["service_panel_placement"]
    inventory: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen = set()
    for device in electrical["coordination_devices"]:
        if device["type"] in {"distribution_panel", "future_connection"}:
            continue
        if not device["id"] or device["id"] in seen:
            raise ValueError(f"Duplicate electrical device {device['id']}")
        seen.add(device["id"])
        inventory[device["circuit_id"]].append(device)
    unresolved = electrical.get("unresolved_terminals", {})
    if electrical.get("branch_route_version") == 2 and unresolved != unresolved_terminals(
            electrical["coordination_devices"]):
        raise ValueError("Incomplete equipment reservations")
    for circuit in electrical["circuits"]:
        key = circuit["circuit_id"]
        group = inventory.pop(key, [])
        if not group:
            raise ValueError(f"{key}: missing branch inventory")
        dedicated = circuit["type"] not in {"lighting", "receptacle"}
        if dedicated and key in unresolved and electrical.get("branch_route_version") == 2:
            if circuit.get("branch_route"):
                raise ValueError(f"{key}: an unresolved circuit cannot have a measured path")
            continue
        if dedicated and electrical.get("branch_route_version") == 2:
            for dev in group:
                source = dev.get("mounting_height_source") or {}
                if (source.get("basis") != "scaffold.equipment_anchor/1"
                        or source.get("run_id") != str(geometry["design_run_id"])
                        or source.get("floor_id") != dev["floor_id"] or source.get("room_id") != dev.get("room_id")
                        or source.get("model") != dev.get("equipment_model") or not source.get("model")
                        or source.get("circuit_id") != key or source.get("height_m") != dev["mounting_height_m"]
                        or not source.get("source") or source.get("installation_verified") is not False):
                    raise ValueError(f"{geometry['design_run_id']}/{key}/{dev['id']}: stale equipment anchor")
        if not dedicated or electrical.get("branch_route_version") == 2:
            route = measure_branch(circuit, panel, group, levels)
            if (route != circuit.get("branch_route")
                    or abs(route["longest_m"] - circuit["route_length_m"]) > .005001):
                raise ValueError(f"{geometry['design_run_id']}/{key}: stale branch route")
    if inventory:
        raise ValueError(f"Orphan branch inventory {sorted(inventory)}")
