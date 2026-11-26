"""Actual A-301 contributor: source geometry parity and own-dimension bounds."""
from __future__ import annotations

import json
import math
from pathlib import Path

from ezdxf import bbox, readfile
from ezdxf.math import Matrix44
import pytest
from shapely.geometry import LineString, Polygon, box

from app.services.generators.base import DXFRoofInput
from app.services.generators.discipline_dxf_package import _normalize_text_for_scale
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_roof_cad import render_actual_roof, verify_roof_source
from tests.helpers.report_sanitary_cad import retained_sanitary_input


@pytest.fixture
def actual_roof() -> DXFRoofInput:
    return DXFRoofInput.from_dict(retained_sanitary_input()["model"]["composition"]["roof"])


def test_actual_roof_faces_edges_area_and_dimension_values_match_source(actual_roof: DXFRoofInput, tmp_path: Path):
    document = render_actual_roof(actual_roof, tmp_path)
    result = verify_roof_source(document, actual_roof)
    (tmp_path / "roof-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def test_actual_roof_dimension_lines_do_not_cross_their_own_numeric_bounds(actual_roof: DXFRoofInput, tmp_path: Path):
    document = render_actual_roof(actual_roof, tmp_path)
    result = verify_roof_source(document, actual_roof)
    (tmp_path / "roof-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    collisions = [row for plane in result["planes"] for row in plane["collisions"]]
    assert collisions == [], f"R16-A301-2: actual roof dimension line crosses its numerical text bounds: {collisions}"


@pytest.mark.parametrize("bearing", [0, 33, 90, 180, 270])
def test_final_roof_dimensions_keep_numeric_ink_outboard_at_paper_scale(actual_roof, tmp_path, bearing):
    document = render_actual_roof(actual_roof, tmp_path)
    entities = list(document.modelspace())
    for entity in entities:
        authored_angle = entity.dxf.get("rotation", 0.) if entity.dxftype() in {"TEXT", "MTEXT"} else 0.
        entity.transform(Matrix44.z_rotate(math.radians(-bearing)))
        if entity.dxftype() in {"TEXT", "MTEXT"}:
            entity.dxf.rotation = authored_angle
    dimensions = [entity for entity in entities if "ROOF_DIMENSION" in markers(entity)]
    lines_before = {row.dxf.handle: (tuple(row.dxf.start), tuple(row.dxf.end))
                    for row in dimensions if row.dxftype() == "LINE"}
    numbers_before = {row.dxf.handle: row.dxf.text for row in dimensions if row.dxftype() == "TEXT"}
    _, solution = _normalize_text_for_scale(entities, "1:150", model_kind="roof_plan")
    assert solution.scale == 150
    final_path = tmp_path / "normalized-roof.dxf"
    document.saveas(final_path)
    final = readfile(final_path)
    visible_roof, = [row for row in final.modelspace() if "ROOF_PLANE" in markers(row)]
    boundary = Polygon(list(visible_roof.get_points("xy")))
    assert len(lines_before) == 6 and len(numbers_before) == 2
    strokes = [LineString([(a[0],a[1]),(b[0],b[1])]) for a,b in lines_before.values()]
    for handle, (a,b) in lines_before.items():
        assert (tuple(final.entitydb[handle].dxf.start),tuple(final.entitydb[handle].dxf.end)) == (a,b)
    for handle, number in numbers_before.items():
        label = final.entitydb[handle]
        assert label.dxf.text == number and label.dxf.height/solution.scale >= 2.5
        bounds = bbox.extents([label], fast=False)
        ink = box(bounds.extmin.x,bounds.extmin.y,bounds.extmax.x,bounds.extmax.y)
        clearance_mm = min(ink.distance(stroke) for stroke in strokes)/solution.scale
        assert clearance_mm >= .95 and not ink.intersects(boundary), (
            "ROOF_FINAL_INK_COLLISION", bearing, number, clearance_mm)
        tags = data(label)
        measured = float(tags["width_mm"] if "width_mm" in tags else tags["depth_mm"])
        line, = [stroke for stroke in strokes if abs(stroke.length-measured) < 1e-6]
        (x0,y0),(x1,y1) = line.coords
        angle_difference = (math.degrees(math.atan2(y1-y0,x1-x0))-label.dxf.rotation+90)%180-90
        assert abs(angle_difference) < 1e-6


@pytest.mark.parametrize("corruption,reason", [("face", "R16-ROOF_FACE_GEOMETRY"),
    ("edge", "R16-ROOF_EDGE_GEOMETRY"), ("number", "R16-ROOF_DIMENSION_VALUE"),
    ("missing_dimension", "R16-ROOF_DIMENSION_VALUE")])
def test_roof_reader_rejects_corrupted_real_output(actual_roof: DXFRoofInput, tmp_path: Path, corruption: str, reason: str):
    document = render_actual_roof(actual_roof, tmp_path)
    space = document.modelspace()
    if corruption == "face":
        face = next(row for row in space if "ROOF_FACE" in markers(row))
        points = list(face.get_points("xy"))
        points[0] = (points[0][0]+100, points[0][1])
        face.set_points(points, format="xy")
    elif corruption == "edge":
        edge = next(row for row in space if "ROOF_EAVE" in markers(row))
        edge.dxf.start = (edge.dxf.start.x+100, edge.dxf.start.y, 0)
    else:
        label = next(row for row in space if row.dxftype() == "TEXT" and "ROOF_DIMENSION" in markers(row))
        if corruption == "number":
            label.dxf.text = f"{float(label.dxf.text.split()[0])+1:.2f} m"
        else:
            space.delete_entity(label)
    with pytest.raises(AssertionError, match=reason):
        verify_roof_source(document, actual_roof)
