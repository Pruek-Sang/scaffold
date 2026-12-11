"""Actual source rectangles and preserved aperture constraints, in metres."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Mapping, Sequence
import uuid

if TYPE_CHECKING:
    from ortools.sat.python import cp_model
    from app.services.calculators.layout_engine import FloorLayout


def program_room_id(number: int, room_code: str) -> uuid.UUID:
    floor = uuid.uuid5(uuid.NAMESPACE_URL, f"residential-site-program/floor/{number}")
    return uuid.uuid5(floor, room_code)


@dataclass(frozen=True)
class ProtectedLayoutConstraints:
    fixed_rooms: Mapping[uuid.UUID, tuple[float, float, float, float]] = field(default_factory=dict)
    internal_apertures: tuple[tuple[uuid.UUID, int, int, float, float, float], ...] = ()
    exterior_apertures: tuple[tuple[uuid.UUID, float, float, float, float], ...] = ()
    exterior_entry_rooms: frozenset[uuid.UUID] = frozenset()

    @property
    def bound_room_ids(self) -> set[uuid.UUID]:
        return set(self.fixed_rooms) | {row[0] for row in self.internal_apertures}

    def validate_inventory(self, identities: set[uuid.UUID]) -> None:
        required = self.bound_room_ids | {row[0] for row in self.exterior_apertures} | set(self.exterior_entry_rooms)
        if not required.issubset(identities):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected source Room/destination removed from program")

    def matches_layout(self, floors: Sequence[FloorLayout]) -> bool:
        """Check a composed layout against the same locked geometry as the solver."""
        from app.services.calculators.bounded_room_layout import _ticks

        positions = {room.room_id: tuple(map(_ticks, (room.x, room.y, room.width, room.length)))
                     for floor in floors for room in floor.rooms}
        by_room = {room.room_id: floor for floor in floors for room in floor.rooms}
        required = self.bound_room_ids | {row[0] for row in self.exterior_apertures} | self.exterior_entry_rooms
        if not required.issubset(positions):
            return False
        if any(positions[identity] != tuple(map(_ticks, rect)) for identity, rect in self.fixed_rooms.items()):
            return False
        for identity, axis, side, coordinate, start, end in self.internal_apertures:
            rect = positions[identity]
            other_axis = 1 - axis
            if (rect[axis] + side * rect[axis + 2] != _ticks(coordinate)
                    or rect[other_axis] > _ticks(start)
                    or rect[other_axis] + rect[other_axis + 2] < _ticks(end)):
                return False
        for host, x0, y0, x1, y1 in self.exterior_apertures:
            ax, ay, bx, by = map(_ticks, (x0, y0, x1, y1))
            for room in by_room[host].rooms:
                if room.room_id == host:
                    continue
                x, y, width, length = positions[room.room_id]
                if x < bx and ax < x + width and y < by and ay < y + length:
                    return False
        return True

    def evidence(self) -> dict[str, Any]:
        return {"fixed_rooms": [{"room_id": str(identity), "rectangle_m": list(rectangle)}
                    for identity, rectangle in sorted(self.fixed_rooms.items(), key=lambda row: str(row[0]))],
            "internal_apertures": [[str(row[0]), *row[1:]] for row in self.internal_apertures],
            "exterior_apertures": [[str(row[0]), *row[1:]] for row in self.exterior_apertures],
            "exterior_entry_rooms": sorted(map(str, self.exterior_entry_rooms))}


def constrain_protected_layout(model: Any, rooms: Sequence[Any], xs: Sequence[Any], ys: Sequence[Any],
        sizes: Sequence[tuple[int, int | cp_model.IntVar]], source: ProtectedLayoutConstraints | None) -> None:
    if source is None:
        return
    from app.services.calculators.bounded_room_layout import _ticks

    indices = {room.room_id: index for index, room in enumerate(rooms)}
    for identity, rectangle in source.fixed_rooms.items():
        if identity not in indices:
            continue
        index = indices[identity]
        x, y, width, height = map(_ticks, rectangle)
        if (width, height) != sizes[index]:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: protected source dimension differs from program")
        model.add(xs[index] == x)
        model.add(ys[index] == y)
    for identity, axis, side, coordinate, start, end in source.internal_apertures:
        if identity not in indices:
            continue
        if axis not in (0, 1) or side not in (0, 1) or end <= start:
            raise ValueError("NEEDS_ENGINEER_INPUT: invalid protected aperture constraint")
        index = indices[identity]
        primary, secondary = (xs, ys) if axis == 0 else (ys, xs)
        model.add(primary[index]+side*sizes[index][axis] == _ticks(coordinate))
        model.add(secondary[index] <= _ticks(start))
        model.add(secondary[index]+sizes[index][1-axis] >= _ticks(end))
    for portal_index, (host, x0, y0, x1, y1) in enumerate(source.exterior_apertures):
        if host not in indices:
            continue
        ax, ay, bx, by = map(_ticks, (x0, y0, x1, y1))
        if bx <= ax or by <= ay:
            raise ValueError("NEEDS_ENGINEER_INPUT: invalid protected exterior aperture span")
        for index, room in enumerate(rooms):
            if room.room_id == host:
                continue
            separate: list[cp_model.IntVar] = []
            for first, second in ((xs[index]+sizes[index][0], ax), (bx, xs[index]),
                                  (ys[index]+sizes[index][1], ay), (by, ys[index])):
                flag = model.new_bool_var(f"protected_portal_{portal_index}_{index}_{len(separate)}")
                model.add(first <= second).only_enforce_if(flag)
                separate.append(flag)
            model.add_bool_or(separate)
