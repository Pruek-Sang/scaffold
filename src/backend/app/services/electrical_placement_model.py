"""Build source-linked preliminary electrical placements from calculated circuits."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from dataclasses import dataclass
from typing import Any, Sequence


@dataclass(frozen=True)
class ElectricalPlacementDraft:
    id: uuid.UUID
    circuit_key: str
    room_id: str
    device_type: str
    mounting: str
    x_m: float
    y_m: float
    label: str
    source_status: str
    properties: dict[str, Any]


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
            row["room_id"],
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
            item.room_id,
            item.device_type,
            str(int(item.properties.get("device_index", 1))),
        )
    )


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

    for circuit in circuits:
        circuit_type = str(circuit.get("type") or "").strip().casefold()
        if circuit_type not in {"lighting", "receptacle", "power_outlet"}:
            continue
        circuit_key = str(circuit.get("circuit_id") or "").strip()
        if not circuit_key:
            issues.append("PLACEABLE_CIRCUIT_MISSING_ID")
            continue
        counts_by_room = _room_counts(circuit)
        if not counts_by_room:
            issues.append(f"{circuit_key}:ROOM_DEVICE_INVENTORY_NEEDS_DATA")
            continue

        for room_id, count in counts_by_room.items():
            room = room_by_id.get(room_id)
            polygon = _room_polygon(room or {})
            if not polygon:
                issues.append(f"{circuit_key}:{room_id}:ROOM_BOUNDARY_NEEDS_DATA")
                continue
            points = _distributed_points(polygon, count=count)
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
                "requires_engineer_signoff": True,
            }
            device_type = "light" if circuit_type == "lighting" else "receptacle"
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
                        label=f"{'L' if device_type == 'light' else 'R'}-{circuit_key}-{index}"[
                            :50
                        ],
                        source_status="derived_preliminary",
                        properties={
                            **common_properties,
                            "device_index": index,
                            "device_count_in_room": count,
                        },
                    )
                )
            placements.extend(room_devices)

            if device_type == "light":
                candidates = _interior_candidates(polygon, count=1)
                if not candidates:
                    issues.append(f"{circuit_key}:{room_id}:SWITCH_POSITION_NEEDS_DATA")
                    continue
                min_x = min(point[0] for point in polygon)
                min_y = min(point[1] for point in polygon)
                switch_point = min(
                    candidates,
                    key=lambda point: (math.dist(point, (min_x, min_y)), point),
                )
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
                        label=f"SW-{circuit_key}"[:50],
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
                        },
                    )
                )

    return ElectricalPlacementModel(
        placements=tuple(placements),
        issues=tuple(sorted(set(issues))),
        model_hash=_model_hash(placements),
    )
