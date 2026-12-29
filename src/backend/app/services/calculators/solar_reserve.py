"""Place the reserved solar panels on the frozen roof faces.

The plan answers one question: does the panel count of this Run fit the real roof?
It buys nothing, approves no roof load and picks no product.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from shapely.geometry import Point, Polygon, box

VERSION = "roof-reserve/1"
# Draft choices of this drawing, not clauses of a standard. The sheet says so.
WALKWAY_M = 0.60
GAP_M = 0.02
ROWS_BESIDE_WALKWAY = 2
VENT_CLEAR_M = 0.50
_STEP_M = 0.05
_EPS = 1e-6
# Frame sizes (length, width) that modules of each power class are commonly sold in.
_FRAMES = ((450.0, (1.722, 1.134)), (600.0, (2.278, 1.134)), (math.inf, (2.384, 1.303)))
_COMPASS = ("เหนือ", "ตะวันออกเฉียงเหนือ", "ตะวันออก", "ตะวันออกเฉียงใต้",
            "ใต้", "ตะวันตกเฉียงใต้", "ตะวันตก", "ตะวันตกเฉียงเหนือ")


def module_size_m(panel_watt: float) -> tuple[float, float]:
    """Common frame size of the power class, until a product is chosen."""
    return next(size for limit, size in _FRAMES if panel_watt <= limit)


def _azimuth(fall: Sequence[float]) -> float:
    """Compass bearing the face looks to. North is +Y in every drawing."""
    return math.degrees(math.atan2(fall[0], fall[1])) % 360


class _Face:
    """One roof face laid flat: u runs along the eave, v runs up the slope."""

    def __init__(self, roof_id: str, face: dict[str, Any], vents: Sequence[tuple[float, float]]) -> None:
        self.roof_id, self.id = roof_id, str(face["id"])
        fx, fy = face["fall_direction_xy"]
        self.cos = float(face["normal"][2])
        self.along, self.up = (-fy, fx), (-fx, -fy)
        self.azimuth = _azimuth((fx, fy))
        self.off_south = abs((self.azimuth - 180 + 180) % 360 - 180)
        self.origin = min(((x / 1000, y / 1000) for x, y, _ in face["vertices_mm"]),
                          key=lambda p: (p[0] * self.up[0] + p[1] * self.up[1], p))
        shape = Polygon([self.flat((x / 1000, y / 1000)) for x, y, _ in face["vertices_mm"]])
        free = shape.buffer(-WALKWAY_M, join_style="mitre")
        for vent in vents:
            spot = Point(self.flat(vent))
            if shape.covers(spot):
                free = free.difference(spot.buffer(VENT_CLEAR_M))
        self.free = free

    def flat(self, point: Sequence[float]) -> tuple[float, float]:
        dx, dy = point[0] - self.origin[0], point[1] - self.origin[1]
        return (dx * self.along[0] + dy * self.along[1],
                (dx * self.up[0] + dy * self.up[1]) / self.cos)

    def plan(self, u: float, v: float) -> tuple[float, float]:
        run = v * self.cos
        return (self.origin[0] + u * self.along[0] + run * self.up[0],
                self.origin[1] + u * self.along[1] + run * self.up[1])

    def _row(self, bottom: float, wide: float, tall: float) -> list[Polygon]:
        """Fill one row from the left end of every clear length."""
        u0, _, u1, _ = self.free.bounds
        panels, u = [], u0
        while u + wide <= u1 + _EPS:
            panel = box(u, bottom, u + wide, bottom + tall)
            if self.free.buffer(_EPS).covers(panel):
                panels.append(panel)
                u += wide + GAP_M
            else:
                u += _STEP_M
        return panels

    def fill(self, size: tuple[float, float]) -> list[Polygon]:
        """Return the fullest set of panels, lowest row first."""
        if self.free.is_empty:
            return []
        _, v0, _, v1 = self.free.bounds
        best: list[Polygon] = []
        for tall, wide in (size, size[::-1]):
            for shift in range(5):
                panels, bottom, rows = [], v0 + shift * 0.10, 0
                while bottom + tall <= v1 + _EPS:
                    row = self._row(bottom, wide, tall)
                    panels.extend(row)
                    rows += 1
                    # Nobody should have to cross more than one panel to reach another.
                    bottom += tall + (WALKWAY_M if rows % ROWS_BESIDE_WALKWAY == 0 else GAP_M)
                if len(panels) > len(best):
                    best = panels
        return best


def _strings(solar: dict[str, Any], count: int) -> list[int]:
    strings = [int(value) for value in solar.get("string_panel_counts") or [] if int(value) > 0]
    return strings if sum(strings) == count else [count]


def _allot(faces: list[_Face], room: list[int], strings: list[int]) -> tuple[list[int], list[int]]:
    """Keep each string on one face, nearest to south first. Return the panels used and the split strings."""
    used, split = [0] * len(faces), []
    for index, length in enumerate(strings, start=1):
        whole = next((i for i in range(len(faces)) if room[i] - used[i] >= length), None)
        if whole is not None:
            used[whole] += length
            continue
        left = length
        for i in range(len(faces)):
            take = min(left, room[i] - used[i])
            used[i] += take
            left -= take
        split.append(index)
    return used, split


def reserve_plan(
    roofs: Sequence[tuple[str, dict[str, Any]]], solar: dict[str, Any],
    vents: Sequence[tuple[float, float]] = (),
) -> dict[str, Any]:
    """Lay the panels of this Run on solved roof faces. Plan coordinates are metres."""
    count = int(solar["panel_count"])
    watt = float(solar["panel_watt"])
    size = module_size_m(watt)
    faces = sorted((_Face(roof_id, face, vents) for roof_id, solved in roofs for face in solved["faces"]),
                   key=lambda face: (round(face.off_south, 3), face.roof_id, face.id))
    options = [face.fill(size) for face in faces]
    used, split = _allot(faces, [len(panels) for panels in options], _strings(solar, count))
    zones = []
    for face, panels, take in zip(faces, options, used, strict=True):
        if not take:
            continue
        chosen = panels[:take]
        zones.append({
            "roof_plane_id": face.roof_id, "face_id": face.id,
            "azimuth_deg": round(face.azimuth, 1),
            "faces_th": _COMPASS[int((face.azimuth + 22.5) // 45) % 8],
            "slope_deg": round(math.degrees(math.acos(min(1.0, face.cos))), 1),
            "panel_count": take, "room_for": len(panels),
            "panels_xy_m": [[[round(value, 4) for value in face.plan(u, v)]
                             for u, v in list(panel.exterior.coords)[:4]] for panel in chosen],
        })
    placed = sum(used)
    return {
        "version": VERSION, "status": "FITS" if placed == count else "DOES_NOT_FIT",
        "installed": bool(solar.get("installed")),
        "panel_count": count, "placed": placed, "panel_watt": watt,
        "module_size_m": list(size), "module_area_m2": round(count * size[0] * size[1], 2),
        "walkway_m": WALKWAY_M, "split_strings": split, "zones": zones,
    }


def overlaps(plan: dict[str, Any]) -> list[tuple[int, int]]:
    """Name every pair of drawn panels that share area, for checks of the finished plan."""
    shapes = [Polygon(panel) for zone in plan["zones"] for panel in zone["panels_xy_m"]]
    return [(i, j) for i, a in enumerate(shapes) for j, b in enumerate(shapes[i + 1:], start=i + 1)
            if a.intersection(b).area > 1e-4]
