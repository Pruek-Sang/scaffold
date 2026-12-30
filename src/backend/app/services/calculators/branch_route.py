"""Preliminary branch takeoff, in the same 0.1 mm increments as the stored devices."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Any

from app.services.calculators.conduit_detour import (
    KEEP_OFF,
    SCHEMA,
    ceiling_rows,
    clear_path,
    house_area,
    open_air_rows,
    read_obstacles,
    read_open_air,
    read_rooms,
    structure_rows,
)
from app.services.electrical_choices import BELOW_POWER_M

Point = tuple[int, int, int]
SCALE = 10_000
RISER_ID = "ER-1"
ABOVE_LAMPS_M = Decimal("0.100")
BELOW_SLAB_M = Decimal("0.050")
NOT_WIRED = {"distribution_panel", "future_connection"}


def _ticks(value: Any) -> int:
    amount = Decimal(str(value)) * SCALE
    if not amount.is_finite():
        raise ValueError("Invalid branch coordinate")
    return int(amount.to_integral_value(rounding=ROUND_HALF_UP))


def _height(value: Any) -> Decimal:
    # Mounting heights persist as NUMERIC(6,3), unlike XY which is NUMERIC(10,4).
    return Decimal(str(value)).quantize(Decimal(".001"), rounding=ROUND_HALF_UP)


def ceiling_run_levels(
    devices: list[dict[str, Any]], panel: dict[str, Any], floors: list[dict[str, Any]],
    roof_beams: Sequence[Mapping[str, Any]] = (),
) -> dict[str, float]:
    """Height above each finished floor of its conduit run, over the lamps and under the slab overhead.

    No slab hangs over the last storey. Its run passes above the beams under the roof, with room for the
    communication conduits that lie BELOW_POWER_M lower, so no level piece has to cross such a beam.

    A preliminary level only. It keeps conduits off the doorways without claiming a coordinated ceiling
    void. A Run that has a wired storey without a lamp level keeps the earlier direct layout.
    """
    lamps: dict[str, list[Decimal]] = defaultdict(list)
    for device in devices:
        if device["type"] == "light" and device.get("mounting_height_m") is not None:
            lamps[device["floor_id"]].append(_height(device["mounting_height_m"]))
    used = {d["floor_id"] for d in devices if d["type"] not in NOT_WIRED} | {panel["floor_id"]}
    if not used <= lamps.keys():
        return {}
    order = sorted(floors, key=lambda row: Decimal(str(row["level_z_m"])))
    result = {}
    for index, floor in enumerate(order):
        if floor["id"] not in used:
            continue
        run = max(lamps[floor["id"]]) + ABOVE_LAMPS_M
        if index + 1 < len(order):
            above = order[index + 1]
            soffit = (Decimal(str(above["level_z_m"])) - Decimal(str(floor["level_z_m"]))
                      - Decimal(str(above.get("slab_thickness_m") or 0)))
            run = min(run, soffit - BELOW_SLAB_M)
        elif roof_beams:
            top = max(Decimal(str(beam["top_z_m"])) for beam in roof_beams) - Decimal(str(floor["level_z_m"]))
            run = max(run, (top + Decimal(KEEP_OFF) / SCALE + Decimal(str(BELOW_POWER_M))).quantize(
                Decimal(".001"), rounding=ROUND_CEILING))
        if run <= 0:
            raise ValueError(f"No height for the conduit run of floor {floor['id']}")
        result[floor["id"]] = float(_height(run))
    return result


def _junctions(segments: list[dict[str, Any]], ends: set[Point]) -> list[list[int]]:
    """Points where three or more conduit directions meet away from the panel and the devices."""
    arms: dict[Point, set[tuple[int, int]]] = defaultdict(set)
    for row in segments:
        axis, = [i for i in range(3) if row["from"][i] != row["to"][i]]
        arms[tuple(row["from"])].add((axis, 1))
        arms[tuple(row["to"])].add((axis, -1))
    return [list(p) for p in sorted(arms) if len(arms[p]) > 2 and p not in ends]


def measure_branch(
    circuit: dict[str, Any], panel: dict[str, Any], devices: list[dict[str, Any]], levels: dict[str, float],
    run_levels: dict[str, float] | None = None, obstacles: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Measure an orthogonal preliminary layout. Each circuit has its own conduit.

    With run levels the conduit climbs to the run above the ceiling, moves along X then Y, and drops at
    the device. Every change of storey uses the one riser over the panel. Without them it follows the
    earlier direct layout: rise or drop at the source, then X and Y. `obstacles` is the frozen record of
    the bodies that the run has to dip under or step around, and of the ceilings it stays over. Within a circuit a common
    feed is one set of conductors. Separate switched legs retain their own
    conductors even if part of their path occupies the same conduit.
    """
    key = circuit["circuit_id"]

    def point(d: dict[str, Any]) -> Point:
        floor = d["floor_id"]
        if floor not in levels or d.get("mounting_height_m") is None:
            raise ValueError(f"{key}: missing level for {d.get('id', floor)}")
        z = _ticks(levels[floor]) + _ticks(_height(d["mounting_height_m"]))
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

    floor_of = {d["id"]: d["floor_id"] for d in devices}
    runs: dict[str, int] = {}
    if run_levels:
        missing = {panel["floor_id"], *floor_of.values()} - run_levels.keys()
        if missing:
            raise ValueError(f"{key}: missing conduit run level {sorted(missing)}")
        runs = {f: _ticks(levels[f]) + _ticks(_height(h)) for f, h in run_levels.items()}
    bodies, area = read_obstacles(obstacles)
    rooms = (*read_rooms(obstacles), *read_open_air(obstacles))
    spans: dict[tuple[int, Point], list[tuple[int, int, str, int, str]]] = defaultdict(list)

    def straight(a: Point, b: Point, bundle: str, count: int, load: str) -> int:
        length = 0
        for axis in (2, 0, 1):
            if a[axis] == b[axis]:
                continue
            lo, hi = sorted((a[axis], b[axis]))
            fixed = list(a)
            fixed[axis] = 0
            spans[axis, (fixed[0], fixed[1], fixed[2])].append((lo, hi, bundle, count, load))
            length += hi - lo
            fixed[axis] = b[axis]
            a = (fixed[0], fixed[1], fixed[2])
        return length

    def connect(a: Point, a_floor: str, b: Point, b_floor: str, bundle: str, count: int, load: str) -> int:
        stops: tuple[Point, ...]
        if not runs:
            stops = (a, b)
        elif a_floor == b_floor:
            stops = clear_path(a, b, runs[a_floor], bodies, area, rooms)
        else:
            foot, head = ((start[0], start[1], runs[f]) for f in (a_floor, b_floor))
            stops = (*clear_path(a, foot, runs[a_floor], bodies, area, rooms),
                     *clear_path(head, b, runs[b_floor], bodies, area, rooms))
        return sum(straight(p, q, bundle, count, load) for p, q in zip(stops, stops[1:]))

    lengths: dict[str, float] = {}
    base_count = int(circuit.get("conductor_count") or 3)
    if base_count < 3:
        raise ValueError(f"{key}: insufficient branch conductors")
    for load in loads:
        target = load["id"]
        via = sorted(controls.get(target, ()), key=lambda uid: targets[uid])
        if len(via) > 2:
            raise ValueError(f"{key}: unsupported switch chain")
        here, floor, distance, bundle = start, panel["floor_id"], 0, "feed"
        for i, uid in enumerate(via):
            distance += connect(here, floor, targets[uid], floor_of[uid], bundle, base_count + int(i > 0), target)
            here, floor = targets[uid], floor_of[uid]
            bundle = "switched:" + uid if i == len(via) - 1 else "travellers:" + uid
        distance += connect(here, floor, targets[target], floor_of[target], bundle, base_count, target)
        lengths[target] = distance / SCALE

    segments: list[dict[str, Any]] = []
    users: list[int] = []
    for (axis, fixed_point), intervals in sorted(spans.items()):
        cuts = sorted({v for lo, hi, *_ in intervals for v in (lo, hi)})
        for lo, hi in zip(cuts, cuts[1:]):
            bundles = {name: n for a, b, name, n, _ in intervals if a <= lo and b >= hi}
            if not bundles:
                continue
            left, right = list(fixed_point), list(fixed_point)
            left[axis], right[axis] = lo, hi
            segments.append({"from": left, "to": right, "bundles": bundles})
            users.append(len({load for a, b, _, _, load in intervals if a <= lo and b >= hi}))
    if not segments:
        raise ValueError(f"{key}: empty path")
    conduit, wire, peak = segment_totals(segments)
    detail: dict[str, Any] = {}
    if runs:
        size = [sum(b - a for a, b in zip(s["from"], s["to"])) for s in segments]
        shared = sum(length for length, n in zip(size, users) if n > 1)
        between = [runs[f] for f in {panel["floor_id"], *floor_of.values()}]
        riser = [s for s in segments if s["from"][:2] == s["to"][:2] == list(start[:2])
                 and min(between) <= s["from"][2] and s["to"][2] <= max(between)]
        detail = {
            # Loads fed through each segment, in the order of the segments.
            "segment_loads": users, "shared_m": shared / SCALE, "individual_m": (sum(size) - shared) / SCALE,
            "boxes": _junctions(segments, {start, *targets.values()}),
            "riser": {
                "id": RISER_ID, "from_z": min(s["from"][2] for s in riser), "to_z": max(s["to"][2] for s in riser),
                "conductors": max(sum(s["bundles"].values()) for s in riser),
            } if riser else None,
        }
    return {
        "schema": "scaffold.branch_route/1", "circuit_id": key,
        "method": "ceiling_run_one_riser" if runs else "provisional_zxy",
        "ticks_per_m": SCALE, "panel": list(start), "terminals": {d: list(p) for d, p in targets.items()},
        "path_lengths_m": lengths, "longest_m": max(lengths.values()), "segments": segments,
        "conduit_m": conduit, "wire_m": wire, "peak_conductors": peak, **detail,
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
        if (device["type"] in {"air_conditioner", "pump", "motor", "water_heater", "ev_charger", "ventilation_fan"}
                and device.get("mounting_height_m") is None):
            missing[device["circuit_id"]].append(device["id"])
    return {key: sorted(ids) for key, ids in sorted(missing.items())}


def _boards(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each ceiling with its room, beam, board and box, without the number of the part.

    A beam can cut one ceiling into parts. Their order comes from the geometry library, not from the house.
    """
    return sorted(({**row, "id": row["id"].split(":")[0]} for row in rows), key=lambda row: (row["id"], row["box"]))


def verify_branch_routes(
    electrical: dict[str, Any], geometry: dict[str, Any], snapshot: dict[str, Any] | None = None,
) -> None:
    """Reject a mismatched persisted device, route or sizing length on replay.

    With the Run snapshot, the ceilings that the routes stay over must also be the ceilings of that Run.
    """
    from app.services.calculators.roof_beam_boxes import roof_beam_bodies

    levels = {f["id"]: f["level_z_m"] for f in geometry["floors"]}
    panel = electrical["service_panel_placement"]
    inventory: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen = set()
    for device in electrical["coordination_devices"]:
        if device["type"] in NOT_WIRED:
            continue
        if not device["id"] or device["id"] in seen:
            raise ValueError(f"Duplicate electrical device {device['id']}")
        seen.add(device["id"])
        inventory[device["circuit_id"]].append(device)
    runs = electrical.get("branch_run_levels")
    obstacles = electrical.get("branch_obstacles")
    # Only the present record holds the beams under the roof. Earlier Runs keep the levels and routes they froze.
    roof = obstacles is not None and obstacles["schema"] == SCHEMA
    if runs is not None and (not runs or runs != ceiling_run_levels(
            electrical["coordination_devices"], panel, geometry["floors"], roof_beam_bodies(geometry) if roof else ())):
        raise ValueError("Stale conduit run levels")
    if obstacles is not None and (obstacles["area"] != house_area(geometry) or structure_rows(geometry, roof) != [
            row for row in obstacles["rows"] if row["kind"] != "pipe"]):
        raise ValueError("Stale structure in the conduit obstacles")
    if obstacles is not None and "open_air" in obstacles and obstacles["open_air"] != open_air_rows(geometry):
        raise ValueError("Stale open rooms in the conduit obstacles")
    if obstacles is not None and "ceilings" in obstacles and snapshot is not None and _boards(
            obstacles["ceilings"]) != _boards(ceiling_rows(
                geometry, (snapshot.get("architecture") or {}).get("ceiling_finishes") or [],
                snapshot.get("preliminary_ceiling_parameter_register") or [])):
        raise ValueError("Stale ceilings in the conduit obstacles")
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
            route = measure_branch(circuit, panel, group, levels, runs, obstacles)
            if (route != circuit.get("branch_route")
                    or abs(route["longest_m"] - circuit["route_length_m"]) > .005001):
                raise ValueError(f"{geometry['design_run_id']}/{key}: stale branch route")
    if inventory:
        raise ValueError(f"Orphan branch inventory {sorted(inventory)}")
