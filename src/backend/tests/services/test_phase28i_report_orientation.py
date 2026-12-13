"""Four-direction actual site/facade source convention, not arrow-only repair."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from ezdxf import bbox
from ezdxf.math import Vec2

from tests.helpers.report_architectural_cad import recorded_architecture_composition
from tests.helpers.report_orientation_cad import (
    frontage_compass_readback, render_actual_orientation, verify_orientation_controls,
)
from tests.helpers.report_rcp_cad import markers
from app.services.generators.base import DXFCompositionInput
from app.services.generators.drawing_conventions import APPID_SCAFFOLD


@pytest.fixture
def actual_composition():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return recorded_architecture_composition(json.loads(raw))


@pytest.fixture(scope="module")
def actual_floor_plate_composition():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    composition = DXFCompositionInput.from_dict(json.loads(raw)["dxf_composition"])
    assert len(composition.floors) == 2
    assert all(floor.floor_plate_source is not None for floor in composition.floors)
    return composition


@pytest.mark.parametrize("orientation", ["north", "east", "south", "west"])
def test_floor_site_print_clears_frontage_and_shows_north(actual_floor_plate_composition, tmp_path, orientation):
    drawing = render_actual_orientation(actual_floor_plate_composition, orientation, tmp_path)
    rows = [e for e in drawing.modelspace() if "sheet_layout=SITE-PLAN" in markers(e)]
    parcel, = [e for e in rows if e.dxftype() == "LWPOLYLINE" and "SITE_BOUNDARY" in markers(e)]
    extent = bbox.extents([parcel])
    labels = [e for e in rows if e.dxftype() == "TEXT" and markers(e) & {
        "SITE_DIMENSION", "SITE_UTILITY", "SITE_SETBACK", "SITE_DRAINAGE", "SITE_ACCESS", "ROAD_FRONTAGE",
    }]
    assert len([e for e in labels if "SITE_DIMENSION" in markers(e)]) == 2
    for i, label in enumerate(labels):
        ink = bbox.extents([label])
        assert not ink.has_overlap(extent), label.dxf.text
        for other in labels[:i] + [e for e in rows if e.dxftype() == "CIRCLE"]:
            assert not ink.has_overlap(bbox.extents([other])), label.dxf.text
    shaft, = [e for e in rows if e.dxftype() == "LINE" and "SITE_NORTH" in markers(e)]
    head, = [e for e in rows if e.dxftype() == "LWPOLYLINE" and "SITE_NORTH" in markers(e)]
    a, tip, b = map(Vec2, head.get_points("xy"))
    assert tip.isclose(Vec2(shaft.dxf.end))
    forward = tip - Vec2(shaft.dxf.start)
    assert all(forward.dot(wing - tip) < 0 for wing in (a, b))
    assert forward.det(a - tip) * forward.det(b - tip) < 0
    assert not bbox.extents([shaft, head]).has_overlap(extent)
    north, = [e for e in rows if e.dxftype() == "TEXT" and e.dxf.text == "N"]
    assert not bbox.extents([shaft, head]).has_overlap(bbox.extents([north]))


@pytest.mark.parametrize("orientation", ["north", "east", "south", "west"])
def test_actual_floor_plate_facade_datum_and_visible_contours(actual_floor_plate_composition, tmp_path, orientation):
    composition = actual_floor_plate_composition
    document = render_actual_orientation(composition, orientation, tmp_path)
    record = verify_orientation_controls(document, composition, orientation)
    assert {row["direction"] for row in record["projected_walls"]} == {"NORTH", "SOUTH", "EAST", "WEST"}


@pytest.mark.parametrize("corruption,reason", [
    ("missing_wall", "R16-ORIENTATION_FACADE_WALL_INVENTORY"),
    ("duplicate_wall", "R16-ORIENTATION_FACADE_WALL_PROJECTION"),
    ("shift_wall", "R16-ORIENTATION_FACADE_WALL_PROJECTION"),
    ("wrong_floor", "R16-ORIENTATION_FACADE_WALL_SOURCE"),
    ("short_datum", "R16-ORIENTATION_FACADE_BASELINE"),
])
def test_actual_floor_plate_orientation_reader_rejects_corrupt_contours(
    actual_floor_plate_composition, tmp_path, corruption, reason,
):
    composition = actual_floor_plate_composition
    document = render_actual_orientation(composition, "north", tmp_path)
    frontage_compass_readback(document, composition, "north")
    entity = next(row for row in document.modelspace() if "ELEVATION_WALL" in markers(row))
    if corruption == "missing_wall":
        document.modelspace().delete_entity(entity)
    elif corruption == "duplicate_wall":
        document.modelspace().add_entity(entity.copy())
    elif corruption == "shift_wall":
        entity.translate(100, 0, 0)
    elif corruption == "wrong_floor":
        entity.set_xdata(APPID_SCAFFOLD, [(tag.code, "floor_id=not-the-source-floor"
            if str(tag.value).startswith("floor_id=") else tag.value)
            for tag in entity.get_xdata(APPID_SCAFFOLD)])
    else:
        entity = next(row for row in document.modelspace() if "ELEVATION_GROUND" in markers(row))
        entity.dxf.end = (entity.dxf.end.x - 150, entity.dxf.end.y, 0)
    with pytest.raises(AssertionError, match=reason):
        frontage_compass_readback(document, composition, "north")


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
