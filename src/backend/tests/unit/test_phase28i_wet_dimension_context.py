"""Actual downloaded detail dimensions retain source truth and clear wall ink."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import ezdxf
from ezdxf import bbox
import pytest
from shapely.geometry import LineString, box

from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.discipline_dxf_package import _reflow_sheet_annotations


STEM = Path(__file__).parents[1] / "fixtures/phase28i_wet_dimension_context_20261026"


def _dimensions(entities):
    return {gate._xdata_mapping(entity)["dim_id"]: (
        tuple(entity.dxf.defpoint2), tuple(entity.dxf.defpoint3),
        entity.get_measurement(), entity.dxf.dimstyle,
        tuple((tag.code, tag.value) for tag in entity.get_xdata("SCAFFOLD")),
    ) for entity in entities if entity.dxftype() == "DIMENSION"}


def _walls(entities):
    return {entity.dxf.handle: (
        entity.dxftype(), str(entity.dxf.all_existing_dxf_attribs()),
        tuple(entity.get_points()) if entity.dxftype() == "LWPOLYLINE" else (),
    ) for entity in entities if entity.dxf.layer.startswith("A-WALL")}


@pytest.mark.parametrize("sheet_id", ("P-701", "P-702", "P-703", "P-704"))
def test_actual_wet_detail_reflow_keeps_numeric_ink_clear_of_neighbor_walls(sheet_id):
    record = json.loads(STEM.with_suffix(".json").read_text(encoding="utf-8"))
    data = STEM.with_suffix(".dxf").read_bytes()
    assert hashlib.sha256(data).hexdigest() == record["dxf_sha256"]
    assert record["package_sha256"] == "2fb1b1515764cea452d34b61c067e49bd26dedec82669de19c3b98aa46e98ae0"
    doc = ezdxf.read(io.StringIO(data.decode("utf-8")))
    view = gate._active_viewport(doc.layout(sheet_id))
    entities = gate._visible_viewport_entities(doc, view)
    before = _dimensions(entities)
    walls = _walls(entities)
    scale = view.dxf.view_height / view.dxf.height
    assert scale == 25. and len(before) == 2 and walls
    assert all(doc.dimstyles.get(row[3]).dxf.dimtxt >= 2.5 for row in before.values())
    _reflow_sheet_annotations(entities, "wet_room_detail", clearance_mm=scale)
    stream = io.StringIO()
    doc.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    actual_view = gate._active_viewport(reopened.layout(sheet_id))
    assert actual_view.dxf.all_existing_dxf_attribs() == view.dxf.all_existing_dxf_attribs()
    actual = gate._visible_viewport_entities(reopened, actual_view)
    assert _dimensions(actual) == before, f"WET_DIM_SOURCE_OR_VISIBILITY:{sheet_id}"
    assert _walls(actual) == walls, f"WET_DIM_SOURCE_WALL_CHANGED:{sheet_id}"
    segments = []
    for entity in actual:
        if not (entity.dxf.layer.startswith("A-WALL") or
                entity.dxftype() == "LINE" and "GRID" in gate._xdata_values(entity)):
            continue
        if entity.dxftype() == "LINE":
            pairs = [(tuple(entity.dxf.start)[:2], tuple(entity.dxf.end)[:2])]
        elif entity.dxftype() == "LWPOLYLINE":
            vertices = [(x, y) for x, y in entity.get_points("xy")]
            pairs = list(zip(vertices, vertices[1:] + (vertices[:1] if entity.closed else [])))
        else:
            continue
        segments.extend((entity.dxf.handle, LineString(pair)) for pair in pairs)
    assert segments
    conflicts = []
    for dimension in (entity for entity in actual if entity.dxftype() == "DIMENSION"):
        for text in dimension.virtual_entities():
            if text.dxftype() not in {"TEXT", "MTEXT"}:
                continue
            extent = bbox.extents([text], fast=False)
            assert extent.has_data
            envelope = box(extent.extmin.x-scale, extent.extmin.y-scale,
                           extent.extmax.x+scale, extent.extmax.y+scale)
            conflicts.extend((gate._xdata_mapping(dimension)["dim_id"], handle)
                             for handle, segment in segments if segment.intersects(envelope))
    assert conflicts == [], f"WET_DIM_NEIGHBOR_WALL_GRID_CLEARANCE:{sheet_id}:{conflicts}"
