"""Build source-linked preliminary electrical placements from calculated circuits."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from dataclasses import dataclass
from typing import Any, Sequence


# A preliminary placement profile, not a certified installation clearance.
_PRELIMINARY_SWITCH_SEPARATION_M = 0.4


@dataclass(frozen=True)
class ElectricalPlacementDraft:
    id: uuid.UUID
    circuit_key: str
    room_id: str | None
    device_type: str
    mounting: str
    x_m: float
    y_m: float
    label: str
    source_status: str
    properties: dict[str, Any]
    floor_id: str | None = None


@dataclass(frozen=True)
class ElectricalPlacementModel:
    placements: tuple[ElectricalPlacementDraft, ...]
    issues: tuple[str, ...]
    model_hash: str


def _room_polygon(room: dict[str, Any]) -> list[tuple[float, float]]:
    raw_points = room.get("boundary_points")
    points: list[tuple[float, float]] = []
    if isinstance(raw_points, list):
        for point in raw_points:
            if (
                isinstance(point, dict)
                and point.get("x_m") is not None
                and point.get("y_m") is not None
            ):
                points.append((float(point["x_m"]), float(point["y_m"])))
            elif isinstance(point, (list, tuple)) and len(point) >= 2:
                points.append((float(point[0]), float(point[1])))
    if len(points) >= 3:
        return points

    x_m = room.get("x_m")
    y_m = room.get("y_m")
    width = room.get("width")
    length = room.get("length")
    if x_m is None or y_m is None or width is None or length is None:
        return []
    x0, y0 = float(x_m), float(y_m)
    x1, y1 = x0 + float(width), y0 + float(length)
    if x1 <= x0 or y1 <= y0:
        return []
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _point_in_polygon(
    point: tuple[float, float], polygon: Sequence[tuple[float, float]]
) -> bool:
    x, y = point
    inside = False
    previous = polygon[-1]
    for current in polygon:
        x1, y1 = previous
        x2, y2 = current
        if (y1 > y) != (y2 > y):
            intersection_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < intersection_x:
                inside = not inside
        previous = current
    return inside


def _interior_candidates(
    polygon: Sequence[tuple[float, float]],
    *,
    count: int,
) -> list[tuple[float, float]]:
    min_x = min(point[0] for point in polygon)
    max_x = max(point[0] for point in polygon)
    min_y = min(point[1] for point in polygon)
    max_y = max(point[1] for point in polygon)
    grid_size = max(8, math.ceil(math.sqrt(max(count, 1))) * 5)
    candidates = [
        (
            min_x + (column + 1) * (max_x - min_x) / (grid_size + 1),
            min_y + (row + 1) * (max_y - min_y) / (grid_size + 1),
        )
        for row in range(grid_size)
        for column in range(grid_size)
    ]
    return [point for point in candidates if _point_in_polygon(point, polygon)]


def _distributed_points(
    polygon: Sequence[tuple[float, float]],
    *,
    count: int,
) -> list[tuple[float, float]]:
    if count <= 0:
        return []
    candidates = _interior_candidates(polygon, count=count)
    if not candidates:
        return []

    center = (
        sum(point[0] for point in polygon) / len(polygon),
        sum(point[1] for point in polygon) / len(polygon),
    )
    selected = [min(candidates, key=lambda point: (math.dist(point, center), point))]
    remaining = [point for point in candidates if point != selected[0]]
    while remaining and len(selected) < count:
        next_point = max(
            remaining,
            key=lambda point: (
                min(math.dist(point, chosen) for chosen in selected),
                -point[1],
                -point[0],
            ),
        )
        selected.append(next_point)
        remaining.remove(next_point)
    return selected


def _room_counts(circuit: dict[str, Any]) -> dict[str, int]:
    raw_counts = circuit.get("device_counts_by_room")
    if isinstance(raw_counts, dict):
        counts = {
            str(room_id): int(value)
            for room_id, value in raw_counts.items()
            if str(room_id) and int(value) > 0
        }
        if counts:
            return counts

    room_ids = [str(value) for value in circuit.get("room_ids", []) if str(value)]
    quantity = max(int(circuit.get("quantity", 1) or 1), 1)
    if not room_ids:
        return {}
    counts = {room_id: 0 for room_id in room_ids}
    for index in range(quantity):
        counts[room_ids[index % len(room_ids)]] += 1
    return {room_id: count for room_id, count in counts.items() if count > 0}


def _stable_id(
    design_run_id: uuid.UUID,
    *,
    circuit_key: str,
    room_id: str,
    device_type: str,
    index: int,
) -> uuid.UUID:
    return uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"scaffold:{design_run_id}:{circuit_key}:{room_id}:{device_type}:{index}",
    )


def _model_hash(placements: Sequence[ElectricalPlacementDraft]) -> str:
    semantic_key_by_id = {
        str(item.id): _placement_semantic_key(item) for item in placements
    }
    payload = [
        {
            "circuit_key": item.circuit_key,
            "room_id": item.room_id,
            **({"floor_id": item.floor_id} if item.room_id is None else {}),
            "device_type": item.device_type,
            "device_index": int(item.properties.get("device_index", 1)),
            "mounting": item.mounting,
            "label": item.label,
            "x_m": round(item.x_m, 4),
            "y_m": round(item.y_m, 4),
            "controls": sorted(
                semantic_key_by_id[controlled_id]
                for controlled_id in item.properties.get(
                    "controlled_device_ids", []
                )
                if controlled_id in semantic_key_by_id
            ),
        }
        for item in placements
    ]
    payload.sort(
        key=lambda row: (
            row["circuit_key"],
            row["room_id"] or "",
            row["device_type"],
            row["device_index"],
        )
    )
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _placement_semantic_key(item: ElectricalPlacementDraft) -> str:
    return ":".join(
        (
            item.circuit_key,
            item.room_id or f"floor:{item.floor_id}",
            item.device_type,
            str(int(item.properties.get("device_index", 1))),
        )
    )


def _display_code(prefix: str, circuit_key: str, index: int) -> str:
    suffix = f"-{index}"
    available = 50 - len(prefix) - 1 - len(suffix)
    key = circuit_key
    if len(key) > available:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
        key = f"{key[:available - 13]}-{digest}"
    return f"{prefix}-{key}{suffix}"


def _dedicated_count(value: Any, *, circuit_key: str, allow_zero: bool = False) -> int:
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        number = math.nan
    if (isinstance(value, bool) or not math.isfinite(number)
            or number < (0 if allow_zero else 1) or not number.is_integer()):
        raise ValueError(
            f"ELECTRICAL_PLACEMENT_QUANTITY_INVALID: {circuit_key} requires a whole inventory count"
        )
    return int(number)


def _stair_placements(
    circuit: dict[str, Any], *, design_run_id: uuid.UUID, source_model_hash: str,
) -> list[ElectricalPlacementDraft]:
    from shapely.geometry import Point, Polygon

    group = circuit["stair_lighting_group"]
    key = str(circuit["circuit_id"])
    error = f"ELECTRICAL_STAIR_PLACEMENT_SOURCE_INVALID: {key}"
    if not isinstance(group, dict) or group.get("schema") != "scaffold.stair_lighting_group/1":
        raise ValueError(error)
    locations = group.get("floor_locations", [])
    source_ref = circuit.get("source_ref", {})
    if (circuit.get("type") != "lighting" or circuit.get("room_ids")
            or circuit.get("device_counts_by_room") or len(locations) != 2
            or circuit.get("quantity") != len(locations)
            or group.get("light_quantity") != len(locations)
            or group.get("switch_topology") != "two_location"
            or circuit.get("floor_number") != group.get("owner_floor_number")
            or any(source_ref.get(field) != group.get(field) or not group.get(field)
                   for field in ("stair_shaft_id", "control_group_id", "stair_geometry_sha256"))):
        raise ValueError(error)
    floor_ids = [row["floor_id"] for row in locations]
    if (len(set(floor_ids)) != len(locations) or floor_ids != group.get("served_floor_ids")
            or floor_ids[0] != group.get("owner_floor_id")):
        raise ValueError(error)
    for row in locations:
        uuid.UUID(row["floor_id"])
        polygon = Polygon(row["landing_vertices_m"])
        anchors = [Point(row[name]["x_m"], row[name]["y_m"])
                   for name in ("light_anchor_m", "switch_anchor_m")]
        if (not polygon.is_valid or polygon.is_empty
                or not all(polygon.contains(point) for point in anchors)
                or anchors[0].distance(anchors[1]) <= 0
                or not math.isclose(anchors[0].distance(anchors[1]),
                                    group["preliminary_switch_separation_m"], abs_tol=1e-9)):
            raise ValueError(error)
    devices: list[ElectricalPlacementDraft] = []
    for kind, prefix, mounting, anchor in (
        ("light", "L", "ceiling", "light_anchor_m"),
        ("switch", "SW", "wall", "switch_anchor_m"),
    ):
        lights = list(devices)
        for index, row in enumerate(locations, start=1):
            properties = {
                "circuit_id": key, "source_ref": dict(source_ref),
                "source_model_hash": source_model_hash,
                "stair_shaft_id": group["stair_shaft_id"],
                "control_group_id": group["control_group_id"],
                "switch_topology": group["switch_topology"],
                "stair_geometry_sha256": group["stair_geometry_sha256"],
                "landing_id": row["landing_id"], "floor_number": row["floor_number"],
                "placement_basis": "validated_stair_floor_access_landing",
                "placement_profile_id": group["placement_policy_id"],
                "device_index": index, "requires_engineer_signoff": True,
                "host_wall_status": "needs_data", "mounting_height_status": "needs_data",
                "physical_clearance_status": "needs_data", "physical_route_status": "needs_data",
            }
            if kind == "switch":
                properties.update(
                    controlled_device_ids=[str(item.id) for item in lights],
                    controlled_device_keys=[_placement_semantic_key(item) for item in lights],
                )
            devices.append(ElectricalPlacementDraft(
                id=_stable_id(design_run_id, circuit_key=key,
                              room_id=f"stair:{group['stair_shaft_id']}:{row['floor_id']}",
                              device_type=kind, index=1),
                circuit_key=key, room_id=None, floor_id=row["floor_id"], device_type=kind,
                mounting=mounting, x_m=row[anchor]["x_m"], y_m=row[anchor]["y_m"],
                label=_display_code(prefix, key, index), source_status="derived_preliminary",
                properties=properties,
            ))
    return devices


def build_electrical_placement_model(
    *,
    design_run_id: uuid.UUID,
    circuits: Sequence[dict[str, Any]],
    rooms: Sequence[dict[str, Any]],
    source_model_hash: str,
) -> ElectricalPlacementModel:
    """Create editable preliminary placements without inventing circuit values."""
    room_by_id = {str(room.get("id")): room for room in rooms if room.get("id")}
    placements: list[ElectricalPlacementDraft] = []
    issues: list[str] = []

    ordered_circuits = sorted(circuits, key=lambda item: str(item.get("circuit_id") or ""))
    totals: dict[tuple[str, str], int] = {}
    for circuit in ordered_circuits:
        circuit_type = str(circuit.get("type") or "").strip().casefold()
        if (circuit_type not in {"lighting", "receptacle", "power_outlet"}
                or not str(circuit.get("circuit_id") or "").strip()):
            continue
        device_type = "light" if circuit_type == "lighting" else "receptacle"
        for room_id, count in _room_counts(circuit).items():
            key = (room_id, device_type)
            totals[key] = totals.get(key, 0) + count
    point_pools = {
        key: _distributed_points(polygon, count=count)
        for key, count in totals.items()
        if (polygon := _room_polygon(room_by_id.get(key[0]) or {}))
    }
    point_offsets: dict[tuple[str, str], int] = {}
    switch_points: dict[str, list[tuple[float, float]]] = {}

    for circuit in ordered_circuits:
        circuit_type = str(circuit.get("type") or "").strip().casefold()
        if circuit_type not in {"lighting", "receptacle", "power_outlet"}:
            continue
        circuit_key = str(circuit.get("circuit_id") or "").strip()
        if not circuit_key:
            issues.append("PLACEABLE_CIRCUIT_MISSING_ID")
            continue
        if circuit.get("stair_lighting_group") is not None:
            placements.extend(_stair_placements(
                circuit, design_run_id=design_run_id, source_model_hash=source_model_hash,
            ))
            continue
        counts_by_room = _room_counts(circuit)
        if not counts_by_room:
            issues.append(f"{circuit_key}:ROOM_DEVICE_INVENTORY_NEEDS_DATA")
            continue

        # Reserve ordinals from the source inventory even if a room cannot be drawn.
        device_offset = 0
        for room_index, room_id in enumerate(sorted(counts_by_room), start=1):
            count = counts_by_room[room_id]
            room_offset = device_offset
            device_offset += count
            room = room_by_id.get(room_id)
            polygon = _room_polygon(room or {})
            if not polygon:
                issues.append(f"{circuit_key}:{room_id}:ROOM_BOUNDARY_NEEDS_DATA")
                continue
            device_type = "light" if circuit_type == "lighting" else "receptacle"
            pool_key = (room_id, device_type)
            offset = point_offsets.get(pool_key, 0)
            point_offsets[pool_key] = offset + count
            points = point_pools.get(pool_key, [])[offset:offset + count]
            if len(points) != count:
                issues.append(
                    f"{circuit_key}:{room_id}:PLACEMENT_CAPACITY_NEEDS_REVIEW"
                )
                continue

            source_ref = dict(circuit.get("source_ref") or {})
            common_properties = {
                "circuit_id": circuit_key,
                "room_id": room_id,
                "source_ref": source_ref,
                "source_model_hash": source_model_hash,
                "placement_basis": "room_boundary_and_calculated_device_inventory",
                "placement_profile_id": "residential-room-shared-inventory/2",
                "requires_engineer_signoff": True,
            }
            room_devices: list[ElectricalPlacementDraft] = []
            for index, point in enumerate(points, start=1):
                device_id = _stable_id(
                    design_run_id,
                    circuit_key=circuit_key,
                    room_id=room_id,
                    device_type=device_type,
                    index=index,
                )
                room_devices.append(
                    ElectricalPlacementDraft(
                        id=device_id,
                        circuit_key=circuit_key,
                        room_id=room_id,
                        device_type=device_type,
                        mounting="ceiling" if device_type == "light" else "wall",
                        x_m=point[0],
                        y_m=point[1],
                        label=_display_code("L" if device_type == "light" else "R",
                                            circuit_key, room_offset + index),
                        source_status="derived_preliminary",
                        properties={
                            **common_properties,
                            "device_index": index,
                            "circuit_device_index": room_offset + index,
                            "device_count_in_room": count,
                        },
                    )
                )
            placements.extend(room_devices)

            if device_type == "light":
                candidates = _interior_candidates(polygon, count=1)
                occupied = [*point_pools.get(pool_key, []), *switch_points.get(room_id, [])]
                candidates = [point for point in candidates if all(
                    math.dist(point, other) >= _PRELIMINARY_SWITCH_SEPARATION_M
                    for other in occupied
                )]
                if not candidates:
                    issues.append(f"{circuit_key}:{room_id}:SWITCH_PLACEMENT_CAPACITY_NEEDS_REVIEW")
                    continue
                min_x = min(point[0] for point in polygon)
                min_y = min(point[1] for point in polygon)
                switch_point = min(
                    candidates,
                    key=lambda point: (math.dist(point, (min_x, min_y)), point),
                )
                switch_points.setdefault(room_id, []).append(switch_point)
                switch_id = _stable_id(
                    design_run_id,
                    circuit_key=circuit_key,
                    room_id=room_id,
                    device_type="switch",
                    index=1,
                )
                placements.append(
                    ElectricalPlacementDraft(
                        id=switch_id,
                        circuit_key=circuit_key,
                        room_id=room_id,
                        device_type="switch",
                        mounting="wall",
                        x_m=switch_point[0],
                        y_m=switch_point[1],
                        label=_display_code("SW", circuit_key, room_index),
                        source_status="derived_preliminary",
                        properties={
                            **common_properties,
                            "device_index": 1,
                            "controlled_device_ids": [
                                str(item.id) for item in room_devices
                            ],
                            "controlled_device_keys": [
                                _placement_semantic_key(item)
                                for item in room_devices
                            ],
                            "mounting_height_status": "needs_data",
                            "host_wall_status": "needs_data",
                            "preliminary_separation_m": _PRELIMINARY_SWITCH_SEPARATION_M,
                        },
                    )
                )

    # Dedicated equipment belongs to the persisted source model, not an
    # export-only grid that cannot see already placed lights/sockets/controls.
    dedicated_types = {
        "air_conditioner": ("air_conditioner", "AC", "wall"), "ac": ("air_conditioner", "AC", "wall"),
        "water_heater": ("water_heater", "WH", "wall"), "heater": ("water_heater", "WH", "wall"),
        "pump": ("pump", "PMP", "floor"), "motor": ("motor", "MOT", "floor"),
        "ev_charger": ("ev_charger", "EV", "wall"), "ev": ("ev_charger", "EV", "wall"),
    }
    for circuit in ordered_circuits:
        definition = dedicated_types.get(
            str(circuit.get("type") or circuit.get("load_type") or "").strip().casefold()
        )
        if definition is None:
            continue
        circuit_key = str(circuit.get("circuit_id") or "").strip()
        if not circuit_key:
            issues.append("PLACEABLE_CIRCUIT_MISSING_ID")
            continue
        quantity = _dedicated_count(circuit.get("quantity"), circuit_key=circuit_key)
        source_ref = dict(circuit.get("source_ref") or {})
        if "quantity" in source_ref and _dedicated_count(
            source_ref["quantity"], circuit_key=circuit_key
        ) != quantity:
            raise ValueError(
                f"ELECTRICAL_PLACEMENT_QUANTITY_MISMATCH: {circuit_key} source reference differs from calculated count"
            )
        locations = circuit.get("spatial_placements")
        if locations:
            if (circuit.get("room_ids") or circuit.get("device_counts_by_room")
                    or not isinstance(locations, list) or len(locations) != quantity):
                raise ValueError(f"ELECTRICAL_PLACEMENT_SPATIAL_OWNERSHIP_CONFLICT: {circuit_key}")
            device_type, prefix, mounting = definition
            for index, location in enumerate(locations, start=1):
                if (location.get("schema") != "scaffold.electrical_equipment_location/1"
                        or location.get("owner_kind") != "site" or not location.get("floor_id")
                        or location.get("floor_number") != circuit.get("floor_number")
                        or location.get("device_index") != index
                        or not all(math.isfinite(float(location[key])) for key in ("x_m", "y_m"))):
                    raise ValueError(f"ELECTRICAL_PLACEMENT_SPATIAL_SOURCE_INVALID: {circuit_key}")
                floor_id = str(uuid.UUID(location["floor_id"]))
                placements.append(ElectricalPlacementDraft(
                    id=_stable_id(design_run_id, circuit_key=circuit_key, room_id=f"site:{floor_id}",
                                  device_type=device_type, index=index),
                    circuit_key=circuit_key, room_id=None, floor_id=floor_id,
                    device_type=device_type, mounting=mounting,
                    x_m=float(location["x_m"]), y_m=float(location["y_m"]),
                    label=_display_code(prefix, circuit_key, index), source_status="derived_preliminary",
                    properties={**location, "room_id": None, "device_index": index,
                                "circuit_device_index": index, "circuit_id": circuit_key,
                                "source_ref": source_ref, "source_model_hash": source_model_hash,
                                "placement_basis": "frozen_site_service_geometry_and_calculated_inventory"},
                ))
            continue
        raw_counts = circuit.get("device_counts_by_room")
        if isinstance(raw_counts, dict) and raw_counts:
            counts = {}
            for room_id, raw_count in raw_counts.items():
                count = _dedicated_count(raw_count, circuit_key=circuit_key, allow_zero=True)
                if count:
                    if not str(room_id).strip():
                        raise ValueError(f"ELECTRICAL_PLACEMENT_ROOM_ID_INVALID: {circuit_key}")
                    counts[str(room_id)] = count
        else:
            counts = _room_counts(circuit)
        if not counts:
            issues.append(f"{circuit_key}:ROOM_DEVICE_INVENTORY_NEEDS_DATA")
            continue
        if sum(counts.values()) != quantity:
            raise ValueError(f"ELECTRICAL_PLACEMENT_QUANTITY_MISMATCH: {circuit_key} room inventory differs from calculated count")
        device_type, prefix, mounting = definition
        ordinal = 0
        for room_id, count in sorted(counts.items()):
            room_offset = ordinal
            ordinal += count
            polygon = _room_polygon(room_by_id.get(room_id) or {})
            if not polygon:
                issues.append(f"{circuit_key}:{room_id}:ROOM_BOUNDARY_NEEDS_DATA")
                continue
            candidates = _interior_candidates(polygon, count=count)
            occupied = [(item.x_m, item.y_m) for item in placements if item.room_id == room_id]
            for index in range(1, count+1):
                available = [point for point in candidates if all(
                    math.dist(point, other) >= _PRELIMINARY_SWITCH_SEPARATION_M for other in occupied)]
                if not available:
                    issues.append(f"{circuit_key}:{room_id}:PLACEMENT_CAPACITY_NEEDS_REVIEW")
                    break
                if occupied:
                    point = max(available, key=lambda value: (min(math.dist(value, other) for other in occupied),
                                                              -value[1], -value[0]))
                else:
                    centre = (sum(value[0] for value in polygon)/len(polygon),
                              sum(value[1] for value in polygon)/len(polygon))
                    point = min(available, key=lambda value: (math.dist(value, centre), value))
                occupied.append(point)
                placements.append(ElectricalPlacementDraft(
                    id=_stable_id(design_run_id, circuit_key=circuit_key, room_id=room_id,
                                  device_type=device_type, index=index),
                    circuit_key=circuit_key, room_id=room_id, device_type=device_type, mounting=mounting,
                    x_m=point[0], y_m=point[1], label=_display_code(prefix, circuit_key, room_offset+index),
                    source_status="derived_preliminary", properties={
                        "circuit_id": circuit_key, "room_id": room_id,
                        "source_ref": source_ref, "source_model_hash": source_model_hash,
                        "placement_basis": "room_boundary_and_calculated_dedicated_inventory",
                        "placement_profile_id": "residential-room-dedicated-inventory/1",
                        "device_index": index, "circuit_device_index": room_offset+index,
                        "device_count_in_room": count, "requires_engineer_signoff": True,
                        "preliminary_anchor_separation_m": _PRELIMINARY_SWITCH_SEPARATION_M,
                        "host_wall_status": "needs_data", "mounting_height_status": "needs_data",
                        "physical_clearance_status": "needs_data", "physical_route_status": "needs_data",
                    },
                ))

    return ElectricalPlacementModel(
        placements=tuple(placements),
        issues=tuple(sorted(set(issues))),
        model_hash=_model_hash(placements),
    )
