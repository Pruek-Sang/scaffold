"""Load baseline atomic source ownership before any room layout is replanned."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Sequence
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import Assumption, Floor, Room
from app.models.geometry_runtime import Opening, RoomBoundaryVertex, StairShaft, WallSegment
from app.services.calculators.opening_layout import is_room_passage
from app.services.calculators.protected_layout_constraints import ProtectedLayoutConstraints, program_room_id
from app.services.calculators.residential_site_program import PRELIMINARY_PROFILES
from app.services.calculators.room_program import RoomProgramDefinition


def is_protected(row: Any) -> bool:
    return row.status in {"confirmed", "verified"} or row.source in {"user", "engineer"}


@dataclass(frozen=True)
class ProtectedIncomingAperture:
    opening_id: uuid.UUID
    host_room_id: uuid.UUID
    target_room_id: uuid.UUID
    host_wall_id: uuid.UUID
    wall_order: int
    coordinate_m: Decimal
    start_m: Decimal
    end_m: Decimal


@dataclass(frozen=True)
class ProtectedProgramSource:
    program: list[list[RoomProgramDefinition]]
    constraints: ProtectedLayoutConstraints
    room_ids: frozenset[uuid.UUID]
    profile_id: str
    incoming_apertures: tuple[ProtectedIncomingAperture, ...] = ()


async def load_protected_program_source(db: AsyncSession, *, project_id: uuid.UUID,
        program: list[list[RoomProgramDefinition]], world_origin_m: tuple[float, float],
        stairs: Sequence[StairShaft], replay_spec_id: uuid.UUID | None = None,
        require_unlocked: bool = False) -> ProtectedProgramSource | None:
    room_query = select(Room.id).where(Room.project_id == project_id,
        Room.status.in_(("confirmed", "verified")) | Room.source.in_(("user", "engineer")))
    protected_ids: set[uuid.UUID] = set((await db.execute(room_query)).scalars().all())
    for model in (RoomBoundaryVertex, WallSegment, Opening):
        query = select(model.room_id).where(model.project_id == project_id,
            (model.status.in_(("confirmed", "verified"))) | (model.source.in_(("user", "engineer"))))
        query = query.where(model.design_run_id.is_(None))
        protected_ids.update((await db.execute(query)).scalars().all())
    locked_stairs = [row for row in stairs if is_protected(row)]
    if require_unlocked and (protected_ids or locked_stairs):
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: cannot replace protected geometry with a new template")
    if not protected_ids and not locked_stairs and replay_spec_id is None:
        return None
    room_rows = (await db.execute(select(Room, Floor.floor_number).join(Floor, Floor.id == Room.floor_id)
        .where(Room.project_id == project_id))).all()
    by_id = {room.id: (room, number) for room, number in room_rows}
    if replay_spec_id is not None:
        # Replay the already materialized source, not a new fixed-dimension
        # packing problem. This preserves geometry, not user ownership status.
        if (not room_rows or any(room.source_spec_id != replay_spec_id for room, _number in room_rows)
                or {(number, room.room_code) for room, number in room_rows}
                != {(number, row["room_code"]) for number, floor in enumerate(program, 1) for row in floor}):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: recorded hallway replay source inventory/spec differs")
        protected_ids.update(by_id)
    if not protected_ids.issubset(by_id):
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected geometry has no actual Room owner")
    spec_ids = {by_id[identity][0].source_spec_id for identity in protected_ids} | {row.source_spec_id for row in locked_stairs}
    profiles = (await db.execute(select(Assumption).where(Assumption.project_spec_id.in_(spec_ids),
        Assumption.field_path == "program.room_profile"))).scalars().all()
    known = {"residential_preliminary": {}, **dict(PRELIMINARY_PROFILES)}
    selected = set()
    for assumption in profiles:
        prefix, separator, _reason = assumption.assumption_text.partition(":")
        profile = prefix.removeprefix("Selected ")
        if not separator or prefix == profile or profile not in known:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: unknown recorded source profile")
        selected.add(profile)
    if len(selected) > 1:
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected source has conflicting recorded profiles")
    profile = next(iter(selected), "residential_preliminary")
    candidate = deepcopy(program)
    definitions = {(number, row["room_code"]): row for number, rows in enumerate(candidate, 1) for row in rows}
    for row in definitions.values():
        if row["dimension_source"] == "standard_preliminary" and row["room_type"] in known[profile]:
            row["width_m"], row["length_m"] = known[profile][row["room_type"]]
            row["dimension_rule"] = f"{profile}.{row['room_type']}"
    vertices = (await db.execute(select(RoomBoundaryVertex).where(RoomBoundaryVertex.project_id == project_id,
        RoomBoundaryVertex.room_id.in_(protected_ids), RoomBoundaryVertex.design_run_id.is_(None)))).scalars().all()
    walls = (await db.execute(select(WallSegment).where(WallSegment.project_id == project_id,
        WallSegment.room_id.in_(protected_ids), WallSegment.design_run_id.is_(None)))).scalars().all()
    openings = (await db.execute(select(Opening).where(Opening.project_id == project_id,
        Opening.room_id.in_(protected_ids), Opening.design_run_id.is_(None)))).scalars().all()
    ox, oy = map(lambda value: Decimal(str(value)), world_origin_m)
    fixed: dict[uuid.UUID, tuple[float, float, float, float]] = {}
    internal: list[tuple[uuid.UUID, int, int, float, float, float]] = []
    exterior: list[tuple[uuid.UUID, float, float, float, float]] = []
    entries: set[uuid.UUID] = set()
    for identity in sorted(protected_ids, key=str):
        room, number = by_id[identity]
        definition = definitions.get((number, room.room_code))
        if definition is None or (definition["name"], definition["room_type"]) != (room.name, room.room_type):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected Room removed or identity changed")
        points = [row for row in vertices if row.room_id == identity]
        if len(points) != 4 or any(row.is_arc_midpoint for row in points):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected nonrectangular/arc source needs coordination")
        xs, ys = {row.x_m for row in points}, {row.y_m for row in points}
        if len(xs) != 2 or len(ys) != 2 or len({(row.x_m, row.y_m) for row in points}) != 4:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected source is not an axis-aligned rectangle")
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        width, height = x1-x0, y1-y0
        if (width, height) != (room.width_m, room.length_m):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected Room/source dimension mismatch")
        if definition["dimension_source"] == "brief" and (Decimal(str(definition["width_m"])),
                Decimal(str(definition["length_m"]))) != (width, height):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: explicit Brief changes protected source dimensions")
        definition["width_m"] = float(width)
        definition["length_m"] = float(height)
        definition["dimension_source"] = "protected_source"
        definition["dimension_rule"] = "actual_protected_room_rectangle/1"
        synthetic = program_room_id(number, room.room_code)
        fixed[synthetic] = (float(x0-ox), float(y0-oy), float(width), float(height))
        expected = {1: (x0, y0, x1, y0), 2: (x1, y0, x1, y1),
                    3: (x1, y1, x0, y1), 4: (x0, y1, x0, y0)}
        hosts = {
            row.id: row
            for row in walls
            if row.room_id == identity
            and getattr(row, "wall_type_code", None) != "stairwell_exterior_enclosure"
        }
        if len(hosts) != 4 or {row.segment_order for row in hosts.values()} != set(expected):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected wall source is incomplete")
        for source_wall in hosts.values():
            if (source_wall.start_x_m, source_wall.start_y_m, source_wall.end_x_m, source_wall.end_y_m) != expected[source_wall.segment_order]:
                raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected wall/boundary geometry mismatch")
        enclosure_hosts = {row.id: row for row in walls
                           if row.room_id == identity and row.wall_type_code == "stairwell_exterior_enclosure"}
        for opening in (row for row in openings if row.room_id == identity):
            wall = hosts.get(opening.wall_segment_id) or enclosure_hosts.get(opening.wall_segment_id)
            if wall is None:
                raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected opening has foreign wall owner")
            order = wall.segment_order
            if wall.id in enclosure_hosts:
                if (opening.opening_type != "window" or opening.connects_to_room_id is not None
                        or not wall.is_exterior):
                    raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: invalid protected stairwell window host")
                dx = wall.end_x_m - wall.start_x_m
                dy = wall.end_y_m - wall.start_y_m
                if bool(dx) == bool(dy):
                    raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected stairwell wall is not axis aligned")
                axis = 1 if dx else 0
                span_delta = dx if dx else dy
                length = abs(span_delta)
                direction = 1 if span_delta > 0 else -1
                outward = -direction if axis == 1 else direction
            else:
                axis = 1 if order in (1, 3) else 0
                length = width if axis == 1 else height
                direction = 1 if order in (1, 2) else -1
                outward = -1 if order in (1, 4) else 1
            offset, span = opening.position_along_wall_m, opening.width_m
            if offset < 0 or span <= 0 or offset+span > length:
                raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected aperture exceeds source host")
            base = wall.start_x_m-ox if axis == 1 else wall.start_y_m-oy
            start, end = sorted((base+direction*offset, base+direction*(offset+span)))
            coordinate = wall.start_y_m-oy if axis == 1 else wall.start_x_m-ox
            if opening.connects_to_room_id is not None:
                neighbor = by_id.get(opening.connects_to_room_id)
                if (not is_room_passage(opening.opening_type, opening.opening_subtype)
                        or neighbor is None or neighbor[1] != number):
                    raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected passage destination is invalid")
                neighbor_id = program_room_id(number, neighbor[0].room_code)
                internal.append((neighbor_id, axis, int(order in (1, 4)), float(coordinate), float(start), float(end)))
            elif opening.opening_type in {"door", "window"}:
                if opening.opening_type == "door":
                    entries.add(synthetic)
                if wall.thickness_m <= 0:
                    raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: invalid protected exterior wall thickness")
                outer = coordinate+outward*(wall.thickness_m/2+Decimal("0.0001"))
                lo, hi = sorted((coordinate, outer))
                rectangle = (start, lo, end, hi) if axis == 1 else (lo, start, hi, end)
                exterior.append((synthetic, float(rectangle[0]), float(rectangle[1]),
                                 float(rectangle[2]), float(rectangle[3])))
    incoming = []
    incoming_rows = (await db.execute(select(Opening, WallSegment).join(
        WallSegment, WallSegment.id == Opening.wall_segment_id).where(
            Opening.project_id == project_id, Opening.design_run_id.is_(None),
            Opening.connects_to_room_id.in_(protected_ids), Opening.room_id.not_in(protected_ids),
            WallSegment.design_run_id.is_(None)).order_by(Opening.id))).all() if protected_ids else []
    for opening, wall in incoming_rows:
        host = by_id.get(opening.room_id)
        destination_id = opening.connects_to_room_id
        if destination_id is None:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: incoming protected aperture has no destination")
        target = by_id.get(destination_id)
        if (not is_room_passage(opening.opening_type, opening.opening_subtype)
                or host is None or target is None or host[1] != target[1]
                or wall.project_id != project_id or wall.room_id != opening.room_id
                or wall.floor_id != opening.floor_id or host[0].floor_id != opening.floor_id):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: incoming protected aperture has invalid source owner")
        order = wall.segment_order
        if order not in (1, 2, 3, 4):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: incoming protected aperture has invalid wall order")
        axis = 1 if order in (1, 3) else 0
        direction = 1 if order in (1, 2) else -1
        base = wall.start_x_m if axis == 1 else wall.start_y_m
        terminal = wall.end_x_m if axis == 1 else wall.end_y_m
        coordinate = wall.start_y_m if axis == 1 else wall.start_x_m
        other_coordinate = wall.end_y_m if axis == 1 else wall.end_x_m
        length = (terminal-base)*direction
        offset, span = opening.position_along_wall_m, opening.width_m
        if (coordinate != other_coordinate or length <= 0 or offset < 0 or span <= 0 or offset+span > length):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: incoming protected aperture exceeds source host")
        start, end = sorted((base+direction*offset, base+direction*(offset+span)))
        origin_axis, origin_span = (oy, ox) if axis == 1 else (ox, oy)
        local_coordinate, local_start, local_end = coordinate-origin_axis, start-origin_span, end-origin_span
        target_id = program_room_id(target[1], target[0].room_code)
        target_rectangle = fixed[target_id]
        side = int(order in (2, 3))
        expected_plane = target_rectangle[axis]+(1-side)*target_rectangle[axis+2]
        if (abs(float(local_coordinate)-expected_plane) > 1e-8
                or float(local_start) < target_rectangle[1-axis]-1e-8
                or float(local_end) > target_rectangle[1-axis]+target_rectangle[3-axis]+1e-8):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: incoming protected aperture misses destination boundary")
        internal.append((program_room_id(host[1], host[0].room_code), axis, side,
                         float(local_coordinate), float(local_start), float(local_end)))
        incoming.append(ProtectedIncomingAperture(opening.id, opening.room_id, destination_id,
            wall.id, order, coordinate, start, end))
    return ProtectedProgramSource(candidate, ProtectedLayoutConstraints(fixed, tuple(internal), tuple(exterior), frozenset(entries)),
        frozenset(protected_ids), profile, tuple(incoming))
