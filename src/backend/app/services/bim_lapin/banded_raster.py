"""Rasterize a projected scene in horizontal bands, so a large picture needs the memory of one band.

Every band also draws the row above it. The edge lines compare neighbouring rows, so the bands join
without a seam and the pixels do not depend on the band height.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

BAND_ROWS = 256


@dataclass(frozen=True, slots=True)
class Face:
    """One triangle in picture coordinates with its final colour."""

    corners: tuple[float, float, float, float, float, float]
    depths: tuple[float, float, float]
    columns: tuple[int, int]
    rows: tuple[int, int]
    denominator: float
    colour: np.ndarray
    normal: np.ndarray
    owner: int
    alpha: float
    glass: bool


@dataclass(slots=True)
class Band:
    """The finished pixels of some rows, without the helper row above them."""

    colour: np.ndarray
    normal: np.ndarray
    owner: np.ndarray
    glass: np.ndarray
    strong_edge: np.ndarray
    owner_edge: np.ndarray


def _draw(face: Face, top: int, bottom: int, colour: np.ndarray, depth_buf: np.ndarray, normal: np.ndarray,
          owner: np.ndarray, glass: np.ndarray) -> None:
    min_y, max_y = max(face.rows[0], top), min(face.rows[1], bottom - 1)
    if min_y > max_y:
        return
    min_x, max_x = face.columns
    x0, y0, x1, y1, x2, y2 = face.corners
    d0, d1, d2 = face.depths
    xs = np.arange(min_x, max_x + 1, dtype=np.float64)[None, :] + 0.5
    ys = np.arange(min_y, max_y + 1, dtype=np.float64)[:, None] + 0.5
    w0 = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) / face.denominator
    w1 = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) / face.denominator
    w2 = 1.0 - w0 - w1
    inside = (w0 >= -1e-5) & (w1 >= -1e-5) & (w2 >= -1e-5)
    if not np.any(inside):
        return
    depth = w0 * d0 + w1 * d1 + w2 * d2
    area = (slice(min_y - top, max_y + 1 - top), slice(min_x, max_x + 1))
    seen = inside & (depth > depth_buf[area] + (1e-4 if face.glass else 0.0))
    if not np.any(seen):
        return
    if face.glass:
        glass[area][seen] = True
        colour[area][seen] = colour[area][seen] * (1.0 - face.alpha) + face.colour * face.alpha
    else:
        depth_buf[area][seen] = depth[seen]
        colour[area][seen] = face.colour
        normal[area][seen] = face.normal
        owner[area][seen] = face.owner


def _steps(values: np.ndarray, axis: int) -> np.ndarray:
    """Difference to the pixel on the left or above. The first one has no neighbour."""
    first = values[:, :1] if axis == 1 else values[:1]
    return np.diff(values, axis=axis, prepend=first)


def paint(faces: Sequence[Face], background: np.ndarray, use: Callable[[int, int, Band], None]) -> None:
    """Draw opaque faces, then glass, and hand every finished band to ``use(first_row, end_row, band)``."""
    height, width = background.shape[:2]
    for start in range(0, height, BAND_ROWS):
        end = min(height, start + BAND_ROWS)
        top = max(0, start - 1)
        shape = (end - top, width)
        colour = background[top:end].copy()
        depth = np.full(shape, -1e18, dtype=np.float64)
        normal = np.zeros((*shape, 3), dtype=np.float32)
        owner = np.zeros(shape, dtype=np.int32)
        glass = np.zeros(shape, dtype=bool)
        for face in faces:
            _draw(face, top, end, colour, depth, normal, owner, glass)
        depth[owner <= 0] = 0.0
        strong = np.zeros(shape, dtype=bool)
        changed = np.zeros(shape, dtype=bool)
        for axis in (0, 1):
            # Depth jumps, then corners of walls, roof ridges, steps and windows.
            strong |= np.abs(_steps(depth, axis)) > 0.18
            strong |= np.linalg.norm(_steps(normal, axis), axis=2) > 0.35
            changed |= _steps(owner, axis) != 0
        # The old picture never marked an owner change on its first row or column.
        changed[:, 0] = False
        if top == 0:
            changed[0] = False
        keep = slice(start - top, None)
        use(start, end, Band(colour[keep], normal[keep], owner[keep], glass[keep], strong[keep], changed[keep]))
