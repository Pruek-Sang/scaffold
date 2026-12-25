"""A picture drawn in bands has the same pixels as one drawn in a single piece."""

import tracemalloc

import numpy as np
import pytest

from app.services.bim_lapin import banded_raster
from app.services.bim_lapin.banded_raster import Face, paint

WIDTH, HEIGHT = 90, 131


def faces(count=160):
    """Overlapping opaque and glass triangles of every size, as the renderer passes them."""
    random = np.random.default_rng(7)
    rows = []
    while len(rows) < count:
        x0, x1, x2 = random.uniform(-20, WIDTH + 20, 3)
        y0, y1, y2 = random.uniform(-20, HEIGHT + 20, 3)
        columns = max(0, int(min(x0, x1, x2))), min(WIDTH - 1, int(max(x0, x1, x2)) + 1)
        lines = max(0, int(min(y0, y1, y2))), min(HEIGHT - 1, int(max(y0, y1, y2)) + 1)
        denominator = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if columns[0] > columns[1] or lines[0] > lines[1] or abs(denominator) < 1e-6:
            continue
        rows.append(Face(
            (x0, y0, x1, y1, x2, y2), tuple(random.uniform(-3, 3, 3)), columns, lines, denominator,
            random.uniform(0, 1, 3).astype(np.float32), random.uniform(-1, 1, 3).astype(np.float32),
            len(rows) - 3, 0.5, len(rows) >= count * 3 // 4))
    return rows


def picture(monkeypatch, band_rows):
    parts = []
    with monkeypatch.context() as patch:
        patch.setattr(banded_raster, "BAND_ROWS", band_rows)
        paint(faces(), np.full((HEIGHT, WIDTH, 3), 0.9, dtype=np.float32),
              lambda start, end, band: parts.append((start, end, band)))
    assert [row for start, end, _ in parts for row in range(start, end)] == list(range(HEIGHT))
    return {name: np.concatenate([getattr(band, name) for _, _, band in parts])
            for name in ("colour", "normal", "owner", "glass", "strong_edge", "owner_edge")}


@pytest.mark.parametrize("band_rows", [1, 2, 37, 130])
def test_band_height_never_changes_a_pixel(monkeypatch, band_rows):
    whole, banded = picture(monkeypatch, HEIGHT), picture(monkeypatch, band_rows)
    for name, values in whole.items():
        assert values.any(), name
        assert np.array_equal(values, banded[name]), name


def test_edges_match_the_neighbouring_rows_of_the_whole_picture(monkeypatch):
    """The owner lines follow the rule of the former full-size drawing, first row and column included."""
    whole = picture(monkeypatch, 16)
    owner = whole["owner"]
    expected = (owner != np.roll(owner, 1, axis=1)) | (owner != np.roll(owner, 1, axis=0))
    expected[:, 0] = expected[0, :] = False
    assert np.array_equal(whole["owner_edge"], expected)


def test_a_large_picture_needs_the_memory_of_one_band():
    size = 2400, 3000
    background = np.ones((*size, 3), dtype=np.float32)
    sheet = Face((-10.0, -10.0, 9000.0, -10.0, -10.0, 9000.0), (0.0, 0.0, 0.0), (0, size[1] - 1), (0, size[0] - 1),
                 (-10.0 - 9000.0) * (-10.0 + 10.0) + (-10.0 - 9000.0) * (-10.0 - 9000.0),
                 np.ones(3, dtype=np.float32), np.ones(3, dtype=np.float32), 1, 1.0, False)
    tracemalloc.start()
    try:
        paint([sheet] * 3, background, lambda *_: None)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    # The former drawing held about 100 bytes for each of these 7.2 million pixels.
    assert peak < 120 * 1024 * 1024
