"""Deterministic preliminary door/window topology derived from room geometry.

This module produces engineering-reviewable *draft* openings. It does not claim
construction coordination. Confirmed/user/engineer geometry remains owned by
the persistence layer and is never synthesized here.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.services.calculators.layout_engine import ROOM_GAP_M, RoomLayout


LEGACY_ROOM_GAP_M = 0.20
# New plans share wall centrelines, while existing projects may still carry the
# previous 200 mm room gap. Topology must read both without moving user data.
MAX_ADJACENCY_GAP_M = max(ROOM_GAP_M, LEGACY_ROOM_GAP_M) + 0.05
MIN_DOOR_CLEAR_WIDTH_M = 0.70
DEFAULT_DOOR_WIDTH_M = 0.90
DEFAULT_WINDOW_WIDTH_M = 1.20
PUBLIC_ROOM_WINDOW_WIDTH_M = 1.80
BATHROOM_WINDOW_WIDTH_M = 0.60
OPENING_EDGE_CLEARANCE_M = 0.10

CIRCULATION_TYPES = frozenset(
    {
        "corridor",
        "entry",
        "foyer",
        "hall",
        "hallway",
        "living_room",
        "lobby",
    }
)
WINDOW_ROOM_TYPES = frozenset(
    {
        "bathroom",
        "bedroom",
        "dining_room",
        "kitchen",
        "living_room",
        "office",
        "pantry",
        "toilet",
        "utility",
        "wc",
    }
)
ENTRY_ROOM_TYPES = frozenset({"entry", "foyer", "living_room", "parking"})
PUBLIC_WINDOW_ROOM_TYPES = frozenset({"dining_room", "kitchen", "living_room"})


@dataclass(frozen=True)
class WallAdjacency:
    """Facing room walls separated only by the layout service gap."""

    room_id: uuid.UUID
    wall_order: int
    neighbor_room_id: uuid.UUID
    neighbor_wall_order: int
    gap_m: float
    overlap_length_m: float
    overlap_start_on_wall_m: float


@dataclass(frozen=True)
class DerivedOpening:
    """Opening intent that can be persisted against a concrete wall row."""

    room_id: uuid.UUID
    wall_order: int
    opening_type: str
    opening_subtype: str
    width_m: float
    height_m: float
    sill_height_m: float
    position_along_wall_m: float
    connects_to_room_id: uuid.UUID | None = None
    swing_direction: str | None = None
    swing_side: str | None = None
    source_rule: str = "brief_room_topology_v1"


@dataclass(frozen=True)
class CirculationEvidence:
    """Connectivity verdict for the draft room-to-room door graph."""

    status: str
    room_count: int
    connected_room_count: int
    component_count: int


def evaluate_circulation_connections(
    room_ids: list[uuid.UUID],
    connections: list[tuple[uuid.UUID, uuid.UUID]],
) -> CirculationEvidence:
    """Evaluate whether door connections reach every room on one floor."""
    unique_room_ids = list(dict.fromkeys(room_ids))
    if not unique_room_ids:
        return CirculationEvidence("empty", 0, 0, 0)
    if len(unique_room_ids) == 1:
        return CirculationEvidence("complete", 1, 1, 1)

    room_id_set = set(unique_room_ids)
    graph: dict[uuid.UUID, set[uuid.UUID]] = {
        room_id: set() for room_id in unique_room_ids
    }
    for first, second in connections:
        if first not in room_id_set or second not in room_id_set or first == second:
            continue
        graph[first].add(second)
        graph[second].add(first)

    component_sizes: list[int] = []
    remaining = set(unique_room_ids)
    while remaining:
        start = min(remaining, key=str)
        visited = {start}
        pending = [start]
        while pending:
            current = pending.pop()
            for neighbor in graph[current] - visited:
                visited.add(neighbor)
                pending.append(neighbor)
        component_sizes.append(len(visited))
        remaining -= visited

    connected_room_count = max(component_sizes)
    component_count = len(component_sizes)
    return CirculationEvidence(
        status="complete" if component_count == 1 else "incomplete",
        room_count=len(unique_room_ids),
        connected_room_count=connected_room_count,
        component_count=component_count,
    )


def evaluate_derived_circulation(
    rooms: list[RoomLayout],
    openings: list[DerivedOpening],
) -> CirculationEvidence:
    """Evaluate circulation directly from a derived opening model."""
    return evaluate_circulation_connections(
        [room.room_id for room in rooms],
        [
            (opening.room_id, opening.connects_to_room_id)
            for opening in openings
            if opening.opening_type == "door"
            and opening.connects_to_room_id is not None
        ],
    )


def _overlap(
    start_a: float, end_a: float, start_b: float, end_b: float
) -> tuple[float, float]:
    start = max(start_a, start_b)
    end = min(end_a, end_b)
    return start, max(end - start, 0.0)


def _append_horizontal_adjacency(
    result: list[WallAdjacency],
    upper: RoomLayout,
    lower: RoomLayout,
    gap_m: float,
) -> None:
    overlap_start, overlap_length = _overlap(
        upper.x,
        upper.x + upper.width,
        lower.x,
        lower.x + lower.width,
    )
    if overlap_length < MIN_DOOR_CLEAR_WIDTH_M:
        return
    overlap_end = overlap_start + overlap_length
    result.extend(
        [
            WallAdjacency(
                room_id=upper.room_id,
                wall_order=3,
                neighbor_room_id=lower.room_id,
                neighbor_wall_order=1,
                gap_m=gap_m,
                overlap_length_m=overlap_length,
                # Wall 3 is stored right-to-left.
                overlap_start_on_wall_m=(upper.x + upper.width) - overlap_end,
            ),
            WallAdjacency(
                room_id=lower.room_id,
                wall_order=1,
                neighbor_room_id=upper.room_id,
                neighbor_wall_order=3,
                gap_m=gap_m,
                overlap_length_m=overlap_length,
                overlap_start_on_wall_m=overlap_start - lower.x,
            ),
        ]
    )


def _append_vertical_adjacency(
    result: list[WallAdjacency],
    left: RoomLayout,
    right: RoomLayout,
    gap_m: float,
) -> None:
    overlap_start, overlap_length = _overlap(
        left.y,
        left.y + left.length,
        right.y,
        right.y + right.length,
    )
    if overlap_length < MIN_DOOR_CLEAR_WIDTH_M:
        return
    overlap_end = overlap_start + overlap_length
    result.extend(
        [
            WallAdjacency(
                room_id=left.room_id,
                wall_order=2,
                neighbor_room_id=right.room_id,
                neighbor_wall_order=4,
                gap_m=gap_m,
                overlap_length_m=overlap_length,
                overlap_start_on_wall_m=overlap_start - left.y,
            ),
            WallAdjacency(
                room_id=right.room_id,
                wall_order=4,
                neighbor_room_id=left.room_id,
                neighbor_wall_order=2,
                gap_m=gap_m,
                overlap_length_m=overlap_length,
                # Wall 4 is stored bottom-to-top.
                overlap_start_on_wall_m=(right.y + right.length) - overlap_end,
            ),
        ]
    )


def derive_wall_adjacencies(rooms: list[RoomLayout]) -> list[WallAdjacency]:
    """Find facing walls from persisted/derived room rectangles."""
    result: list[WallAdjacency] = []
    for index, first in enumerate(rooms):
        for second in rooms[index + 1 :]:
            first_to_second_x = second.x - (first.x + first.width)
            second_to_first_x = first.x - (second.x + second.width)
            first_to_second_y = second.y - (first.y + first.length)
            second_to_first_y = first.y - (second.y + second.length)

            if -1e-6 <= first_to_second_x <= MAX_ADJACENCY_GAP_M:
                _append_vertical_adjacency(result, first, second, first_to_second_x)
            elif -1e-6 <= second_to_first_x <= MAX_ADJACENCY_GAP_M:
                _append_vertical_adjacency(result, second, first, second_to_first_x)

            if -1e-6 <= first_to_second_y <= MAX_ADJACENCY_GAP_M:
                _append_horizontal_adjacency(result, first, second, first_to_second_y)
            elif -1e-6 <= second_to_first_y <= MAX_ADJACENCY_GAP_M:
                _append_horizontal_adjacency(result, second, first, second_to_first_y)
    return result


def _wall_length(room: RoomLayout, wall_order: int) -> float:
    return room.width if wall_order in {1, 3} else room.length


def _centered_position(
    available_start: float, available_length: float, width: float
) -> float:
    return round(available_start + max((available_length - width) / 2, 0.0), 4)


def _fit_opening_position(
    *,
    available_start: float,
    available_length: float,
    width: float,
    occupied: list[tuple[float, float]],
) -> float | None:
    """Fit one opening inside a wall interval while preserving edge clearance."""
    free_start = available_start + OPENING_EDGE_CLEARANCE_M
    free_end = available_start + available_length - OPENING_EDGE_CLEARANCE_M
    if free_end - free_start < width:
        return None
    cursor = free_start
    for occupied_start, occupied_end in sorted(occupied):
        blocked_start = occupied_start - OPENING_EDGE_CLEARANCE_M
        blocked_end = occupied_end + OPENING_EDGE_CLEARANCE_M
        if blocked_end <= cursor:
            continue
        if blocked_start - cursor >= width:
            return round(cursor + ((blocked_start - cursor - width) / 2), 4)
        cursor = max(cursor, blocked_end)
    if free_end - cursor >= width:
        return round(cursor + ((free_end - cursor - width) / 2), 4)
    return None


def _door_candidate_key(
    adjacency: WallAdjacency,
    room_by_id: dict[uuid.UUID, RoomLayout],
) -> tuple[int, float, float, str, str]:
    room = room_by_id[adjacency.room_id]
    neighbor = room_by_id[adjacency.neighbor_room_id]
    circulation_rank = (
        0
        if {
            room.room_type.lower(),
            neighbor.room_type.lower(),
        }
        & CIRCULATION_TYPES
        else 1
    )
    return (
        circulation_rank,
        adjacency.gap_m,
        -adjacency.overlap_length_m,
        str(adjacency.room_id),
        str(neighbor.room_id),
    )


def _best_exterior_wall(
    room: RoomLayout,
    adjacency_by_wall: dict[tuple[uuid.UUID, int], WallAdjacency],
) -> int | None:
    candidates = [
        wall_order
        for wall_order in (1, 2, 3, 4)
        if (room.room_id, wall_order) not in adjacency_by_wall
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda order: (_wall_length(room, order), -order))


def derive_preliminary_openings(rooms: list[RoomLayout]) -> list[DerivedOpening]:
    """Derive flexible draft doors/windows from actual room placement.

    Every internal door represents a real adjacency. Windows are placed only on
    walls classified as exterior by the same topology. The result intentionally
    remains preliminary until an engineer confirms coordinates and clearances.
    """
    room_by_id = {room.room_id: room for room in rooms}
    adjacencies = derive_wall_adjacencies(rooms)
    adjacency_by_wall = {
        (adjacency.room_id, adjacency.wall_order): adjacency
        for adjacency in adjacencies
    }
    openings: list[DerivedOpening] = []
    occupied_by_wall: dict[tuple[uuid.UUID, int], list[tuple[float, float]]] = {}
    adjacency_by_direction = {
        (adjacency.room_id, adjacency.neighbor_room_id): adjacency
        for adjacency in adjacencies
    }

    parent = {room.room_id: room.room_id for room in rooms}

    def find(room_id: uuid.UUID) -> uuid.UUID:
        while parent[room_id] != room_id:
            parent[room_id] = parent[parent[room_id]]
            room_id = parent[room_id]
        return room_id

    unique_edges: dict[frozenset[uuid.UUID], WallAdjacency] = {}
    for adjacency in adjacencies:
        pair = frozenset({adjacency.room_id, adjacency.neighbor_room_id})
        current = unique_edges.get(pair)
        if current is None or _door_candidate_key(
            adjacency, room_by_id
        ) < _door_candidate_key(current, room_by_id):
            unique_edges[pair] = adjacency

    # A minimum spanning forest prevents isolated room clusters and duplicate
    # decorative doors. Circulation-facing, short-gap, wide-overlap edges win.
    for selected in sorted(
        unique_edges.values(),
        key=lambda adjacency: _door_candidate_key(adjacency, room_by_id),
    ):
        first_root = find(selected.room_id)
        second_root = find(selected.neighbor_room_id)
        if first_root == second_root:
            continue
        door_width = min(
            DEFAULT_DOOR_WIDTH_M,
            max(selected.overlap_length_m - (2 * OPENING_EDGE_CLEARANCE_M), 0.0),
        )
        if door_width < MIN_DOOR_CLEAR_WIDTH_M:
            continue
        position = _fit_opening_position(
            available_start=selected.overlap_start_on_wall_m,
            available_length=selected.overlap_length_m,
            width=door_width,
            occupied=occupied_by_wall.get(
                (selected.room_id, selected.wall_order), []
            ),
        )
        if position is None:
            continue
        openings.append(
            DerivedOpening(
                room_id=selected.room_id,
                wall_order=selected.wall_order,
                opening_type="door",
                opening_subtype="single_swing",
                width_m=round(door_width, 3),
                height_m=2.0,
                sill_height_m=0.0,
                position_along_wall_m=position,
                connects_to_room_id=selected.neighbor_room_id,
                swing_direction="inward",
                swing_side="left",
            )
        )
        occupied_by_wall.setdefault(
            (selected.room_id, selected.wall_order), []
        ).append((position, position + door_width))
        reverse = adjacency_by_direction.get(
            (selected.neighbor_room_id, selected.room_id)
        )
        if reverse is not None:
            reverse_position = _centered_position(
                reverse.overlap_start_on_wall_m,
                reverse.overlap_length_m,
                door_width,
            )
            occupied_by_wall.setdefault(
                (reverse.room_id, reverse.wall_order), []
            ).append((reverse_position, reverse_position + door_width))
        parent[second_root] = first_root

    ordered_rooms = sorted(rooms, key=lambda room: str(room.room_id))

    # Ensure the plan has one explicit exterior entry when the program includes
    # an entry-capable room. This is not used to manufacture doors for bedrooms.
    entry_room = next(
        (
            room
            for room in ordered_rooms
            if room.room_type.lower() in ENTRY_ROOM_TYPES
            and _best_exterior_wall(room, adjacency_by_wall) is not None
        ),
        None,
    )
    if entry_room is not None:
        wall_order = _best_exterior_wall(entry_room, adjacency_by_wall)
        assert wall_order is not None
        wall_length = _wall_length(entry_room, wall_order)
        width = min(DEFAULT_DOOR_WIDTH_M, max(wall_length - 0.2, 0.0))
        position = _fit_opening_position(
            available_start=0.0,
            available_length=wall_length,
            width=width,
            occupied=occupied_by_wall.get((entry_room.room_id, wall_order), []),
        )
        if width >= MIN_DOOR_CLEAR_WIDTH_M and position is not None:
            openings.append(
                DerivedOpening(
                    room_id=entry_room.room_id,
                    wall_order=wall_order,
                    opening_type="door",
                    opening_subtype="entry_single_swing",
                    width_m=round(width, 3),
                    height_m=2.1,
                    sill_height_m=0.0,
                    position_along_wall_m=position,
                    swing_direction="inward",
                    swing_side="right",
                    source_rule="brief_room_topology_entry_v1",
                )
            )
            occupied_by_wall.setdefault(
                (entry_room.room_id, wall_order), []
            ).append((position, position + width))

    for room in rooms:
        room_type = room.room_type.lower()
        if room_type not in WINDOW_ROOM_TYPES:
            continue
        if room_type in {"bathroom", "toilet", "wc"}:
            requested_width = BATHROOM_WINDOW_WIDTH_M
        elif room_type in PUBLIC_WINDOW_ROOM_TYPES:
            requested_width = PUBLIC_ROOM_WINDOW_WIDTH_M
        else:
            requested_width = DEFAULT_WINDOW_WIDTH_M
        exterior_walls = sorted(
            (
                wall_order
                for wall_order in (1, 2, 3, 4)
                if (room.room_id, wall_order) not in adjacency_by_wall
            ),
            key=lambda wall_order: (-_wall_length(room, wall_order), wall_order),
        )
        for wall_order in exterior_walls:
            wall_length = _wall_length(room, wall_order)
            width = min(requested_width, max(wall_length - 0.4, 0.0))
            if width < 0.45:
                continue
            position = _fit_opening_position(
                available_start=0.0,
                available_length=wall_length,
                width=width,
                occupied=occupied_by_wall.get((room.room_id, wall_order), []),
            )
            if position is None:
                continue
            openings.append(
                DerivedOpening(
                    room_id=room.room_id,
                    wall_order=wall_order,
                    opening_type="window",
                    opening_subtype="sliding",
                    width_m=round(width, 3),
                    height_m=(
                        0.6
                        if room_type in {"bathroom", "toilet", "wc"}
                        else 1.2
                    ),
                    sill_height_m=(
                        1.5
                        if room_type in {"bathroom", "toilet", "wc"}
                        else 0.9
                    ),
                    position_along_wall_m=position,
                )
            )
            occupied_by_wall.setdefault((room.room_id, wall_order), []).append(
                (position, position + width)
            )
            break

    return openings


__all__ = [
    "CirculationEvidence",
    "DerivedOpening",
    "WallAdjacency",
    "derive_preliminary_openings",
    "derive_wall_adjacencies",
    "evaluate_circulation_connections",
    "evaluate_derived_circulation",
]
