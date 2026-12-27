"""Cross-space north occupancy from immutable actual downloaded DXF bytes."""
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
from ezdxf import bbox
from ezdxf.lldxf.tagwriter import TagCollector
import pytest

from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.discipline_dxf_package import (
    _fit_paper_north_to_plotted_text, _move_north_markers_to_paper,
)
from tests.helpers.cad_symbols import symbol_parts


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_solar_roof_actual_api_20261029.zip"


@pytest.fixture(scope="module")
def actual():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == "1e6a6071bb9e53e2d03d613250f3697a362c927aebd6ada9274cbc7858fbab24"
    assert verify_cad_font_package(raw)["profile_id"] == "sarabun-regular-1.000"
    with ZipFile(io.BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        row, = [r for r in manifest["cad_package_contract"]["discipline_files"] if r["discipline"] == "electrical"]
        body = archive.read(row["file_name"])
    assert sha256(body).hexdigest() == row["sha256"]
    return body, row["sheets"]


def opened(actual, identity):
    body, sheets = actual
    doc = ezdxf.read(io.StringIO(body.decode()))
    sheet, = [s for s in sheets if s["sheet_id"] == identity]
    layout = doc.layout(identity)
    viewport, = [v for v in layout.query("VIEWPORT") if int(v.dxf.id) > 1]
    north = [e for e in layout if "WCS_NORTH" in gate._xdata_values(e)]
    label, = [e for e in north if e.dxftype() == "TEXT"]
    grid, = [e for e in doc.modelspace().query("TEXT") if e.dxf.text == "C"
             and gate._xdata_mapping(e).get("cad_sheet_id") == identity]
    assert len(north) == 4 and label.dxf.text == "N"
    return doc, sheet, layout, viewport, north, label, grid


def glyph(entity, matrix=None):
    copy = entity.copy()
    if matrix is not None:
        copy.transform(matrix)
    ink = bbox.extents([copy], fast=False)
    assert ink.has_data
    return ink.extmin.x, ink.extmin.y, ink.extmax.x, ink.extmax.y


def intersection(a, b):
    return max(0., min(a[2], b[2])-max(a[0], b[0])) * max(0., min(a[3], b[3])-max(a[1], b[1]))


def saved(doc):
    stream = io.StringIO()
    doc.write(stream)
    return ezdxf.read(io.StringIO(stream.getvalue()))


@pytest.mark.parametrize("identity", ["E-201-Z01", "E-202-Z01"])
def test_actual_saved_north_grid_intersection_is_reported(actual, identity):
    doc, sheet, layout, viewport, north, label, grid = opened(actual, identity)
    assert sheet["viewport_scale"] == "1:50" and viewport.get_scale() == .02
    assert intersection(glyph(label), glyph(grid, viewport.get_transformation_matrix())) == pytest.approx(2.386057142857285, abs=1e-10)
    metrics = gate._model_metrics(saved(doc), sheet, {})
    assert metrics["paper_callout_text_collision_count"] >= 1, "CROSS_SPACE_NORTH_GRID_COLLISION_MISSED"
    assert any("C / north marker" in text for text in metrics["paper_callout_text_collision_examples"]), metrics["paper_callout_text_collision_examples"]


@pytest.mark.parametrize("twist", [0., 90., 180., 270.])
def test_reader_uses_actual_twist_target_and_paper_translation(actual, twist):
    doc, _, layout, viewport, north, label, grid = opened(actual, "E-201-Z01")
    box = glyph(grid)
    viewport.dxf.view_target_point = ((box[0]+box[2])/2, (box[1]+box[3])/2, 0.)
    viewport.dxf.view_center_point = (0., 0.)
    viewport.dxf.view_twist_angle = twist
    viewport.dxf.center = (211., 148., 0.)
    target = glyph(grid, viewport.get_transformation_matrix())
    start = glyph(label)
    delta = ((target[0]+target[2]-start[0]-start[2])/2,
             (target[1]+target[3]-start[1]-start[3])/2)
    for entity in north:
        entity.translate(*delta, 0.)
    assert intersection(glyph(label), target) > 7.
    count, examples = gate._paper_north_annotation_collisions(saved(doc).layout(layout.name))
    assert count >= 1 and any("C / north marker" in text for text in examples), examples


@pytest.mark.parametrize("visibility", ["viewport_frozen", "off", "nonplot", "outside"])
def test_unplotted_model_grid_is_not_a_cross_space_obstacle(actual, visibility):
    doc, _, layout, viewport, _, _, grid = opened(actual, "E-201-Z01")
    layer = doc.layers.get(grid.dxf.layer)
    if visibility == "viewport_frozen":
        viewport.frozen_layers = [*viewport.frozen_layers, grid.dxf.layer]
    elif visibility == "off":
        layer.off()
    elif visibility == "nonplot":
        layer.dxf.plot = 0
    else:
        viewport.dxf.view_center_point = (1e8, 1e8)
    count, examples = gate._paper_north_annotation_collisions(saved(doc).layout(layout.name))
    assert count == 0 and examples == (), examples


@pytest.mark.parametrize("identity", ["E-201-Z01", "E-202-Z01"])
def test_actual_north_group_relocation_preserves_source_and_relative_ink(actual, identity):
    doc, _, layout, viewport, north, label, grid = opened(actual, identity)
    before = {e.dxf.handle: tuple(TagCollector.dxftags(e)) for e in doc.modelspace()}
    viewport_before = tuple(TagCollector.dxftags(viewport))
    relative = [tuple(e.dxf.end-e.dxf.start) for e in north if e.dxftype() == "LINE"]
    height = label.dxf.height
    inverse = viewport.get_transformation_matrix().copy()
    inverse.inverse()
    projected = []
    for entity in north:
        copy = entity.copy()
        copy.transform(inverse)
        doc.modelspace().add_entity(copy)
        projected.append(copy)
        layout.delete_entity(entity)
    _move_north_markers_to_paper(projected, doc.modelspace(), layout, viewport)
    assert {e.dxf.handle: tuple(TagCollector.dxftags(e)) for e in doc.modelspace()} == before
    assert tuple(TagCollector.dxftags(viewport)) == viewport_before
    symbol, = [e for e in layout if "WCS_NORTH" in gate._xdata_values(e)]
    assert symbol.dxftype() == "INSERT", "The packed marker must stay one movable symbol"
    north = list(symbol_parts([symbol]))
    label, = [e for e in north if e.dxftype() == "TEXT"]
    assert len(north) == 4 and label.dxf.height == height and label.dxf.text == "N"
    strokes = [tuple(e.dxf.end-e.dxf.start) for e in north if e.dxftype() == "LINE"]
    assert len(strokes) == len(relative) == 3
    for stroke, original in zip(strokes, relative):
        assert stroke == pytest.approx(original, abs=2e-6), "Symbol geometry is stored to 0.000001 mm per point"
    assert intersection(glyph(label), glyph(grid, viewport.get_transformation_matrix())) == 0., "NORTH_PRODUCER_RETAINS_GRID_COLLISION"
    count, examples = gate._paper_north_annotation_collisions(saved(doc).layout(identity))
    assert count == 0 and examples == (), examples


def test_group_fit_is_order_independent_and_idempotent(actual):
    positions = []
    for reverse in (False, True):
        doc, _, layout, viewport, north, _, _ = opened(actual, "E-201-Z01")
        entities = list(doc.modelspace())
        if reverse:
            for entity in entities:
                doc.modelspace().unlink_entity(entity)
            for entity in reversed(entities):
                doc.modelspace().add_entity(entity)
        source = {e.dxf.handle: tuple(TagCollector.dxftags(e)) for e in doc.modelspace()}
        _fit_paper_north_to_plotted_text(north, layout, viewport)
        once = [tuple(TagCollector.dxftags(e)) for e in north]
        _fit_paper_north_to_plotted_text(north, layout, viewport)
        assert [tuple(TagCollector.dxftags(e)) for e in north] == once
        assert {e.dxf.handle: tuple(TagCollector.dxftags(e)) for e in doc.modelspace()} == source
        positions.append([glyph(e) for e in north])
    assert positions[0] == positions[1]


def test_clear_north_is_not_moved_when_grid_layer_is_frozen(actual):
    _, _, layout, viewport, north, _, grid = opened(actual, "E-201-Z01")
    viewport.frozen_layers = [*viewport.frozen_layers, grid.dxf.layer]
    before = [tuple(TagCollector.dxftags(e)) for e in north]
    _fit_paper_north_to_plotted_text(north, layout, viewport)
    assert [tuple(TagCollector.dxftags(e)) for e in north] == before


def test_north_packing_clears_actual_schematic_target_without_changing_source(actual):
    doc, _, layout, viewport, north, _, _ = opened(actual, "E-201-Z01")
    symbols = [entity for entity in doc.modelspace().query("INSERT CIRCLE")
               if gate._xdata_mapping(entity).get("cad_sheet_id") == layout.name
               and set(gate._xdata_values(entity)) & {"DEVICE", "RCP_SWITCH", "RCP_LIGHT"}]
    assert symbols, "Actual immutable package must contain visible schematic targets"
    matrix = viewport.get_transformation_matrix()
    # A real source target becomes the exact obstacle, never a dummy rectangle.
    target = glyph(symbols[0], matrix)
    group = bbox.extents(north, fast=False)
    dx = (target[0] + target[2] - group.extmin.x - group.extmax.x) / 2
    dy = (target[1] + target[3] - group.extmin.y - group.extmax.y) / 2
    for entity in north:
        entity.translate(dx, dy, 0.)
    before = {entity.dxf.handle: tuple(TagCollector.dxftags(entity)) for entity in doc.modelspace()}
    viewport_before = tuple(TagCollector.dxftags(viewport))
    vectors = [tuple(entity.dxf.end - entity.dxf.start) for entity in north if entity.dxftype() == "LINE"]
    assert intersection(tuple(bbox.extents(north, fast=False).extmin)[:2] +
                        tuple(bbox.extents(north, fast=False).extmax)[:2], target) > 0
    _fit_paper_north_to_plotted_text(north, layout, viewport)
    fitted = bbox.extents(north, fast=False)
    moved = fitted.extmin.x, fitted.extmin.y, fitted.extmax.x, fitted.extmax.y
    assert intersection(moved, target) == 0, "NORTH_GROUP_BLOCKS_REAL_SCHEMATIC_TARGET"
    assert {entity.dxf.handle: tuple(TagCollector.dxftags(entity)) for entity in doc.modelspace()} == before
    assert tuple(TagCollector.dxftags(viewport)) == viewport_before
    assert [tuple(entity.dxf.end - entity.dxf.start) for entity in north
            if entity.dxftype() == "LINE"] == pytest.approx(vectors)


def test_no_capacity_rejects_without_moving_source_or_marker(actual):
    doc, _, layout, viewport, north, label, grid = opened(actual, "E-201-Z01")
    ink, target = glyph(label), glyph(grid)
    viewport.dxf.center = ((ink[0]+ink[2])/2, (ink[1]+ink[3])/2, 0.)
    viewport.dxf.width = viewport.dxf.height = 1.
    viewport.dxf.view_height = 50.
    viewport.dxf.view_target_point = ((target[0]+target[2])/2, (target[1]+target[3])/2, 0.)
    viewport.dxf.view_center_point = (0., 0.)
    assert intersection(glyph(label), glyph(grid, viewport.get_transformation_matrix())) > 7.
    source = {e.dxf.handle: tuple(TagCollector.dxftags(e)) for e in doc.modelspace()}
    before = [tuple(TagCollector.dxftags(e)) for e in north]
    with pytest.raises(ValueError, match="CAD_NORTH_ANNOTATION_NO_CAPACITY"):
        _fit_paper_north_to_plotted_text(north, layout, viewport)
    assert [tuple(TagCollector.dxftags(e)) for e in north] == before
    assert {e.dxf.handle: tuple(TagCollector.dxftags(e)) for e in doc.modelspace()} == source
