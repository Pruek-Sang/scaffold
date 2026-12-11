"""Canonical room-geometry selection shared by Canvas and document exports.

Room boundaries, walls, and openings form one atomic unit. A run-scoped unit
may replace the spec baseline only when the whole unit is internally valid;
partial run geometry must not suppress a complete baseline for another room.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.geometry_runtime import Opening, RoomBoundaryVertex, WallSegment


@dataclass(frozen=True)
class AtomicRoomGeometrySelection:
    boundaries: list[RoomBoundaryVertex]
    walls: list[WallSegment]
    openings: list[Opening]
    lineage_by_room: dict[uuid.UUID, str]


def _group_by_room(rows: list[Any]) -> dict[uuid.UUID, list[Any]]:
    grouped: dict[uuid.UUID, list[Any]] = {}
    for row in rows:
        grouped.setdefault(row.room_id, []).append(row)
    return grouped


def _walls_form_closed_loop(walls: list[WallSegment]) -> bool:
    if len(walls) < 4:
        return False
    endpoint_degree: dict[tuple[float, float], int] = {}
    adjacency: dict[tuple[float, float], set[tuple[float, float]]] = {}
    for wall in walls:
        start = (round(float(wall.start_x_m), 4), round(float(wall.start_y_m), 4))
        end = (round(float(wall.end_x_m), 4), round(float(wall.end_y_m), 4))
        if math.dist(start, end) <= 0.01:
            return False
        endpoint_degree[start] = endpoint_degree.get(start, 0) + 1
        endpoint_degree[end] = endpoint_degree.get(end, 0) + 1
        adjacency.setdefault(start, set()).add(end)
        adjacency.setdefault(end, set()).add(start)
    if len(endpoint_degree) < 4 or any(
        degree != 2 for degree in endpoint_degree.values()
    ):
        return False

    start = next(iter(adjacency))
    visited: set[tuple[float, float]] = set()
    pending = [start]
    while pending:
        endpoint = pending.pop()
        if endpoint in visited:
            continue
        visited.add(endpoint)
        pending.extend(adjacency[endpoint] - visited)
    return visited == set(adjacency)


def _undirected_edge(
    start: tuple[float, float],
    end: tuple[float, float],
) -> tuple[tuple[float, float], tuple[float, float]]:
    return (start, end) if start <= end else (end, start)


def _boundaries_match_walls(
    boundaries: list[RoomBoundaryVertex],
    walls: list[WallSegment],
) -> bool:
    ordered = sorted(boundaries, key=lambda row: row.vertex_order)
    points = [
        (round(float(row.x_m), 4), round(float(row.y_m), 4))
        for row in ordered
    ]
    if len(points) < 3 or len(set(points)) != len(points):
        return False
    boundary_edges = {
        _undirected_edge(start, end)
        for start, end in zip(points, points[1:] + points[:1], strict=True)
        if math.dist(start, end) > 0.01
    }
    wall_edges = {
        _undirected_edge(
            (round(float(wall.start_x_m), 4), round(float(wall.start_y_m), 4)),
            (round(float(wall.end_x_m), 4), round(float(wall.end_y_m), 4)),
        )
        for wall in walls
    }
    return (
        len(boundary_edges) == len(points)
        and len(wall_edges) == len(walls)
        and boundary_edges == wall_edges
    )


def _geometry_unit_is_complete(
    room_id: uuid.UUID,
    boundaries: list[RoomBoundaryVertex],
    walls: list[WallSegment],
    openings: list[Opening],
) -> bool:
    room_walls = [
        wall
        for wall in walls
        if getattr(wall, "wall_type_code", None) != "stairwell_exterior_enclosure"
    ]
    enclosure_walls = [
        wall
        for wall in walls
        if getattr(wall, "wall_type_code", None) == "stairwell_exterior_enclosure"
    ]
    if (
        len(boundaries) < 3
        or not _walls_form_closed_loop(room_walls)
        or not _boundaries_match_walls(boundaries, room_walls)
        or any(
            math.hypot(float(w.end_x_m) - float(w.start_x_m), float(w.end_y_m) - float(w.start_y_m)) <= 0.05
            for w in enclosure_walls
        )
    ):
        return False
    if (
        any(row.room_id != room_id for row in boundaries)
        or any(row.room_id != room_id for row in walls)
        or any(row.room_id != room_id for row in openings)
    ):
        return False
    walls_by_id = {wall.id: wall for wall in walls}
    occupied_by_wall: dict[uuid.UUID, list[tuple[float, float]]] = {}
    for opening in sorted(
        openings,
        key=lambda row: (str(row.wall_segment_id), float(row.position_along_wall_m)),
    ):
        host = walls_by_id.get(opening.wall_segment_id)
        if host is None:
            return False
        host_length = math.hypot(
            float(host.end_x_m) - float(host.start_x_m),
            float(host.end_y_m) - float(host.start_y_m),
        )
        start = float(opening.position_along_wall_m)
        width = float(opening.width_m)
        end = start + width
        if start < 0 or width <= 0 or end > host_length + 0.01:
            return False
        intervals = occupied_by_wall.setdefault(opening.wall_segment_id, [])
        if any(
            start < occupied_end - 0.01 and end > occupied_start + 0.01
            for occupied_start, occupied_end in intervals
        ):
            return False
        intervals.append((start, end))
    return True


def select_atomic_geometry_by_room(
    room_ids: list[uuid.UUID],
    run_boundaries: list[RoomBoundaryVertex],
    run_walls: list[WallSegment],
    run_openings: list[Opening],
    baseline_boundaries: list[RoomBoundaryVertex],
    baseline_walls: list[WallSegment],
    baseline_openings: list[Opening],
) -> AtomicRoomGeometrySelection:
    """Select a complete run or current-spec baseline unit for every room."""

    run_b_by_room = _group_by_room(run_boundaries)
    run_w_by_room = _group_by_room(run_walls)
    run_o_by_room = _group_by_room(run_openings)
    base_b_by_room = _group_by_room(baseline_boundaries)
    base_w_by_room = _group_by_room(baseline_walls)
    base_o_by_room = _group_by_room(baseline_openings)

    selected_boundaries: list[RoomBoundaryVertex] = []
    selected_walls: list[WallSegment] = []
    selected_openings: list[Opening] = []
    lineage_by_room: dict[uuid.UUID, str] = {}

    for room_id in room_ids:
        run_unit = (
            run_b_by_room.get(room_id, []),
            run_w_by_room.get(room_id, []),
            run_o_by_room.get(room_id, []),
        )
        baseline_unit = (
            base_b_by_room.get(room_id, []),
            base_w_by_room.get(room_id, []),
            base_o_by_room.get(room_id, []),
        )
        if _geometry_unit_is_complete(room_id, *run_unit):
            selected = run_unit
            lineage_by_room[room_id] = "run_scoped"
        elif _geometry_unit_is_complete(room_id, *baseline_unit):
            selected = baseline_unit
            lineage_by_room[room_id] = "baseline_room_unit"
        else:
            boundary_fallback = (
                run_unit[0] if len(run_unit[0]) >= 3 else baseline_unit[0]
            )
            selected = (boundary_fallback, [], [])
            lineage_by_room[room_id] = "incomplete"
        selected_boundaries.extend(selected[0])
        selected_walls.extend(selected[1])
        selected_openings.extend(selected[2])

    return AtomicRoomGeometrySelection(
        boundaries=selected_boundaries,
        walls=selected_walls,
        openings=selected_openings,
        lineage_by_room=lineage_by_room,
    )


async def load_atomic_room_geometry(
    db: AsyncSession,
    *,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    design_run_id: uuid.UUID | None,
    room_ids: list[uuid.UUID],
) -> AtomicRoomGeometrySelection:
    """Load and select geometry isolated to one project/spec/run lineage."""

    async def load(
        model: Any,
        *,
        run_scoped: bool,
        order_by: tuple[Any, ...],
    ) -> list[Any]:
        lineage_clause = (
            model.design_run_id == design_run_id
            if run_scoped and design_run_id is not None
            else model.design_run_id.is_(None)
        )
        stmt = (
            select(model)
            .where(
                and_(
                    model.project_id == project_id,
                    model.source_spec_id == spec_id,
                    lineage_clause,
                    model.room_id.in_(room_ids),
                )
            )
            .order_by(*order_by)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    run_boundaries: list[RoomBoundaryVertex] = []
    run_walls: list[WallSegment] = []
    run_openings: list[Opening] = []
    if design_run_id is not None:
        run_boundaries = await load(
            RoomBoundaryVertex,
            run_scoped=True,
            order_by=(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order),
        )
        run_walls = await load(
            WallSegment,
            run_scoped=True,
            order_by=(
                WallSegment.floor_id,
                WallSegment.room_id,
                WallSegment.segment_order,
            ),
        )
        run_openings = await load(
            Opening,
            run_scoped=True,
            order_by=(
                Opening.floor_id,
                Opening.room_id,
                Opening.position_along_wall_m,
            ),
        )

    baseline_boundaries = await load(
        RoomBoundaryVertex,
        run_scoped=False,
        order_by=(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order),
    )
    baseline_walls = await load(
        WallSegment,
        run_scoped=False,
        order_by=(WallSegment.floor_id, WallSegment.room_id, WallSegment.segment_order),
    )
    baseline_openings = await load(
        Opening,
        run_scoped=False,
        order_by=(Opening.floor_id, Opening.room_id, Opening.position_along_wall_m),
    )
    return select_atomic_geometry_by_room(
        room_ids,
        run_boundaries,
        run_walls,
        run_openings,
        baseline_boundaries,
        baseline_walls,
        baseline_openings,
    )


__all__ = [
    "AtomicRoomGeometrySelection",
    "load_atomic_room_geometry",
    "select_atomic_geometry_by_room",
]
