"""Stand furniture of real size in a room so that people can still use the doors and reach it.

Sizes are ordinary shop sizes used as an assumption. Nothing here is a BOQ quantity and the
owner's own furniture replaces it. The room outline runs on wall centres, as in the Run.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from shapely import union_all
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

Rect = tuple[float, float, float, float]

# Half of a 150 mm wall, then a finger of space behind the furniture.
WALL_FACE_M = 0.075
BEHIND_M = 0.025
# A person passes a room at the first width, and only a crowded room falls back to the second.
WAYS_M = (0.80, 0.60)
REACH_M = 0.60
STEP_M = 0.10

# width, length, long sides that a person must reach
BEDS_M = ((1.80, 2.00, 2), (1.50, 2.00, 2), (1.50, 2.00, 1), (1.20, 2.00, 1), (0.90, 2.00, 1), (0.90, 2.00, 0))
NIGHTSTAND_M = 0.42
SOFA_DEPTH_M = 0.85
# sofa width, with a coffee table in front
SOFAS_M = ((2.10, True), (1.80, True), (1.50, True), (1.80, False), (1.50, False), (0.85, False))
COFFEE_TABLE_M = (1.00, 0.50)
SOFA_TO_TABLE_M = 0.40
# length, width, chairs on each long side, chairs on each end
TABLES_M = ((1.80, 0.90, 2, 1), (1.50, 0.90, 2, 0), (1.20, 0.80, 2, 0), (0.80, 0.80, 1, 0))
CHAIR_M = 0.45
CHAIR_OUT_M = 0.25
SEAT_ROOM_M = 0.55


@dataclass(frozen=True)
class Stand:
    """Where a group stands: `side` is the wall at its back, `at` its middle along that wall."""

    side: str
    at: float
    back: float

    def rect(self, along: float, out: float, width: float, depth: float) -> Rect:
        """A part given from the middle of the group and from its back."""
        a, b = self.at + along, self.at + along + width
        if self.side in "BL":
            c, d = self.back + out, self.back + out + depth
        else:
            c, d = self.back - out - depth, self.back - out
        return (a, c, b, d) if self.side in "BT" else (c, a, d, b)


class Room:
    """Clear floor of one room, and the doors and passages that must stay joined."""

    def __init__(self, bounds: Rect, zones: Sequence[BaseGeometry], doors: Sequence[BaseGeometry],
                 solids: Sequence[BaseGeometry] = ()) -> None:
        self.bounds = bounds
        x0, y0, x1, y1 = bounds
        self.floor = box(x0 + WALL_FACE_M, y0 + WALL_FACE_M, x1 - WALL_FACE_M, y1 - WALL_FACE_M)
        self.zones = [zone for zone in zones if zone.intersection(self.floor).area > 1e-4]
        self.blocked = union_all(self.zones) if self.zones else None
        self.solids = list(solids)
        self.doors = [zone.intersection(self.floor) for zone in doors]
        self.doors = [zone for zone in self.doors if zone.area > 0.05]

    def fits(self, rect: Rect, gap: float = 0.0) -> bool:
        body = box(*rect)
        return self.floor.buffer(1e-6).covers(body) and (self.blocked is None or self.blocked.distance(body) > gap)

    def reached(self, bodies: Sequence[Rect], way: float) -> BaseGeometry | None:
        """The floor joined to every door for a person of this width, or None if a door is cut off."""
        free = self.floor.difference(union_all([*self.solids, *(box(*body) for body in bodies)])).buffer(-way / 2 + 1e-6)
        parts = [part for part in getattr(free, "geoms", [free]) if not part.is_empty]
        joined = [part for part in parts if all(part.intersects(door) for door in self.doors)]
        return max(joined, key=lambda part: part.area) if joined else None

    def walls(self, width: float) -> Iterator[Stand]:
        """Positions along each wall for a group of this width, evenly spread from both ends."""
        x0, y0, x1, y1 = self.bounds
        inset = WALL_FACE_M + BEHIND_M
        for side in "BTLR":
            low, high = ((x0, x1) if side in "BT" else (y0, y1))
            low, high = low + inset + width / 2, high - inset - width / 2
            if high < low - 1e-9:
                continue
            count = max(1, round((high - low) / STEP_M))
            back = {"B": y0 + inset, "T": y1 - inset, "L": x0 + inset, "R": x1 - inset}[side]
            for index in range(count + 1):
                yield Stand(side, low + (high - low) * index / count, back)

    def quiet(self, rect: Rect) -> float:
        """Distance to the nearest door or passage, so that furniture stays out of the traffic."""
        body = box(*rect)
        return round(min((door.distance(body) for door in self.doors), default=0.0), 2)

    def off_middle(self, stand: Stand) -> float:
        x0, y0, x1, y1 = self.bounds
        return round(abs(stand.at - ((x0 + x1) if stand.side in "BT" else (y0 + y1)) / 2), 2)


def _best(candidates: Iterator[tuple[tuple[float, ...], Stand]]) -> Stand | None:
    ranked = max(candidates, key=lambda row: row[0], default=None)
    return ranked[1] if ranked else None


def fit_bed(room: Room) -> tuple[Stand, float, float, list[str]] | None:
    """Largest bed whose sides can be reached: the stand, width, length and the bedside tables."""
    for way in WAYS_M:
        for width, length, sides in BEDS_M:
            found: list[tuple[tuple[float, ...], Stand]] = []
            for stand in room.walls(width):
                body = stand.rect(-width / 2, 0, width, length)
                if not room.fits(body):
                    continue
                area = room.reached([body], way)
                if area is None:
                    continue
                narrow = room.reached([body], REACH_M)
                strips = [stand.rect(low, NIGHTSTAND_M, REACH_M, length - NIGHTSTAND_M)
                          for low in (-width / 2 - REACH_M, width / 2)]
                reached = sum(narrow is not None and narrow.intersects(box(*strip)) for strip in strips)
                if reached < sides:
                    continue
                found.append(((min(reached, 2), len(_nightstands(room, stand, width, body, way)),
                               -room.off_middle(stand), room.quiet(body)), stand))
            best = _best(iter(found))
            if best is not None:
                body = best.rect(-width / 2, 0, width, length)
                return best, width, length, _nightstands(room, best, width, body, way)
    return None


def nightstand_rect(stand: Stand, width: float, which: str) -> Rect:
    along = -width / 2 - NIGHTSTAND_M - 0.03 if which == "l" else width / 2 + 0.03
    return stand.rect(along, 0, NIGHTSTAND_M, NIGHTSTAND_M)


def _nightstands(room: Room, stand: Stand, width: float, bed: Rect, way: float) -> list[str]:
    placed: list[str] = []
    bodies = [bed]
    for which in "lr":
        rect = nightstand_rect(stand, width, which)
        if room.fits(rect) and room.reached([*bodies, rect], way) is not None:
            placed.append(which)
            bodies.append(rect)
    return placed


def fit_sofa(room: Room) -> tuple[Stand, float, bool] | None:
    """Longest sofa, with its table when there is room: the stand, width and whether the table fits."""
    def parts(stand: Stand, width: float, table: bool) -> list[Rect]:
        rows = [stand.rect(-width / 2, 0, width, SOFA_DEPTH_M)]
        if table:
            long, deep = COFFEE_TABLE_M
            rows.append(stand.rect(-long / 2, SOFA_DEPTH_M + SOFA_TO_TABLE_M, long, deep))
        return rows

    for way in WAYS_M:
        for width, table in SOFAS_M:
            found = [((min(map(room.quiet, rows)), -room.off_middle(stand)), stand)
                     for stand in room.walls(width)
                     if all(map(room.fits, rows := parts(stand, width, table))) and room.reached(rows, way) is not None]
            best = _best(iter(found))
            if best is not None:
                return best, width, table
    return None


def table_parts(centre: tuple[float, float], turned: bool, table: tuple[float, float, int, int]) -> list[Rect]:
    """The table, then its chairs pushed in as far as people leave them."""
    long, wide, on_side, on_end = table
    rows = [(-long / 2, -wide / 2, long / 2, wide / 2)]
    half = CHAIR_M / 2
    spots = [(long * ((index + 0.5) / on_side - 0.5), face * (wide / 2 + CHAIR_OUT_M - half))
             for face in (-1, 1) for index in range(on_side)]
    spots += [(face * (long / 2 + CHAIR_OUT_M - half), 0.0) for face in (-1, 1) for _ in range(on_end)]
    rows += [(a - half, b - half, a + half, b + half) for a, b in spots]
    x, y = centre
    return [(x + b0, y + a0, x + b1, y + a1) if turned else (x + a0, y + b0, x + a1, y + b1) for a0, b0, a1, b1 in rows]


def fit_table(room: Room) -> tuple[tuple[float, float], bool, tuple[float, float, int, int]] | None:
    """Largest table with its chairs that leaves the way through the room and space to sit down."""
    x0, y0, x1, y1 = room.floor.bounds
    middle = ((x0 + x1) / 2, (y0 + y1) / 2)
    for way in WAYS_M:
        for table in TABLES_M:
            found = []
            for turned in (False, True):
                rows = table_parts((0.0, 0.0), turned, table)
                a0, b0 = (min(row[index] for row in rows) for index in (0, 1))
                a1, b1 = (max(row[index] for row in rows) for index in (2, 3))
                # Room to pull out the chairs of the long sides.
                pull = SEAT_ROOM_M - CHAIR_OUT_M
                px, py = (pull, 0.0) if turned else (0.0, pull)
                spare_x, spare_y = (x1 - x0) - (a1 - a0) - 2 * px, (y1 - y0) - (b1 - b0) - 2 * py
                if min(spare_x, spare_y) < 0:
                    continue
                nx, ny = round(spare_x / STEP_M), round(spare_y / STEP_M)
                for ix in range(nx + 1):
                    for iy in range(ny + 1):
                        dx = spare_x * (ix / nx - 0.5) if nx else 0.0
                        dy = spare_y * (iy / ny - 0.5) if ny else 0.0
                        centre = (middle[0] + dx, middle[1] + dy)
                        body = (centre[0] + a0, centre[1] + b0, centre[0] + a1, centre[1] + b1)
                        if not room.fits(body):
                            continue
                        found.append(((-round(abs(dx) + abs(dy), 2), room.quiet(body)), centre, turned, body))
            # Nearest the middle first, so that the search stops at the first place that leaves the way.
            for _, centre, turned, body in sorted(found, key=lambda row: row[0], reverse=True):
                if room.reached([body], way) is not None:
                    return centre, turned, table
    return None


