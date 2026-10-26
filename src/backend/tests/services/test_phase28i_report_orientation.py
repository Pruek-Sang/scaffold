"""Four-direction actual site/facade source convention, not arrow-only repair."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tests.helpers.report_architectural_cad import recorded_architecture_composition
from tests.helpers.report_orientation_cad import frontage_compass_readback, render_actual_orientation
from tests.helpers.report_rcp_cad import markers


@pytest.fixture
def actual_composition():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return recorded_architecture_composition(json.loads(raw))


@pytest.mark.parametrize("orientation", ["north", "east", "south", "west"])
@pytest.mark.parametrize("audit", ["source_projection", "frontage_alignment"])
def test_actual_site_facades_share_front_orientation(actual_composition, tmp_path: Path, orientation: str, audit: str):
    document = render_actual_orientation(actual_composition, orientation, tmp_path)
    record = frontage_compass_readback(document, actual_composition, orientation)
    (tmp_path / "orientation-readback.json").write_text(
        json.dumps({"audit": audit, **record}, indent=2), encoding="utf-8")
    if audit == "frontage_alignment":
        errors = [row for row in record["frontages"] if not row["frontage_matches_front"]]
        assert errors == [], f"R16-A101-2: actual road/access compass contradicts FRONT elevation: {errors}"


@pytest.mark.parametrize("corruption,reason", [("north", "R16-ORIENTATION_NORTH_VECTOR"),
    ("title", "R16-ORIENTATION_FACADE_TITLE"), ("wall", "R16-ORIENTATION_FACADE_WALL_PROJECTION"),
    ("road", "R16-ORIENTATION_ROAD_GEOMETRY"), ("number", "R16-ORIENTATION_SITE_DIMENSION")])
def test_actual_orientation_reader_rejects_altered_real_dxf(actual_composition, tmp_path: Path,
                                                          corruption: str, reason: str):
    document = render_actual_orientation(actual_composition, "north", tmp_path)
    if corruption == "north":
        entity = next(row for row in document.modelspace() if "SITE_NORTH" in markers(row))
        entity.dxf.end = 2 * entity.dxf.start - entity.dxf.end
    elif corruption == "title":
        entity = next(row for row in document.modelspace() if "ELEVATION_TITLE" in markers(row)
                      and row.dxf.text.startswith("FRONT"))
        entity.dxf.text = "FRONT ELEVATION - SOUTH"
    elif corruption == "wall":
        entity = next(row for row in document.modelspace() if "ELEVATION_WALL" in markers(row))
        entity.translate(100, 0, 0)
    elif corruption == "road":
        entity = next(row for row in document.modelspace() if "ROAD_FRONTAGE" in markers(row) and row.dxftype() == "LINE")
        entity.dxf.start = (entity.dxf.start.x + 100, entity.dxf.start.y, 0)
    else:
        entity = next(row for row in document.modelspace() if "SITE_DIMENSION" in markers(row) and row.dxftype() == "TEXT")
        entity.dxf.text = f"{float(entity.dxf.text.split()[0]) + 1:.2f} m"
    with pytest.raises(AssertionError, match=reason):
        frontage_compass_readback(document, actual_composition, "north")
