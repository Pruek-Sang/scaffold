"""Real captured CAD numeric ink must not inherit the context-cropping waiver."""
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
from ezdxf import bbox
import pytest

from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.base import GeneratorInput
from tests.helpers.report_power_export import verify_downloaded_power_sheets


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_solar_roof_actual_api_20261029.zip"
SHA = "1e6a6071bb9e53e2d03d613250f3697a362c927aebd6ada9274cbc7858fbab24"
CASES = [("E-201-Z02", "room-2-width", "2700"), ("E-202-Z02", "room-7-width", "2800")]


@pytest.fixture(scope="module")
def actual():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == SHA
    assert verify_cad_font_package(raw)["profile_id"] == "sarabun-regular-1.000"
    with ZipFile(io.BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        electrical, = [f for f in manifest["cad_package_contract"]["discipline_files"] if f["discipline"] == "electrical"]
        body = archive.read(electrical["file_name"])
    assert sha256(body).hexdigest() == electrical["sha256"]
    return body, electrical["sheets"]


def opened(actual, identity):
    body, sheets = actual
    document = ezdxf.read(io.StringIO(body.decode()))
    sheet, = [s for s in sheets if s["sheet_id"] == identity]
    return document, sheet


def numeric(document, identity, dim_id):
    dimension, = [e for e in document.modelspace().query("DIMENSION")
                  if gate._xdata_mapping(e).get("cad_sheet_id") == identity
                  and gate._xdata_mapping(e).get("dim_id") == dim_id]
    text, = [e for e in document.blocks[dimension.dxf.geometry] if e.dxftype() == "MTEXT"]
    return dimension, text


def saved(document):
    stream = io.StringIO()
    document.write(stream)
    return ezdxf.read(io.StringIO(stream.getvalue()))


@pytest.mark.parametrize("identity,dim_id,value", CASES)
def test_actual_cropped_numeric_glyph_is_a_hard_clipping_error(actual, identity, dim_id, value):
    document, sheet = opened(actual, identity)
    dimension, text = numeric(document, identity, dim_id)
    assert text.plain_text() == value and dimension.get_measurement() == float(value)
    viewport, = [v for v in document.layout(identity).query("VIEWPORT") if int(v.dxf.id) > 1]
    # Independent axis-aligned measurement of this genuine north/untwisted case.
    assert viewport.dxf.view_twist_angle == 0 and sheet["viewport_scale"] == "1:50"
    glyph = bbox.extents([text], fast=False)
    bottom = viewport.dxf.view_center_point.y - viewport.dxf.view_height/2
    assert glyph.extmin.y < bottom < glyph.extmax.y
    assert (bottom-glyph.extmin.y)/50 == pytest.approx(2.03523809523809, abs=1e-10)
    metrics = gate._model_metrics(saved(document), sheet, {})
    assert metrics["viewport_clipped_entity_count"] == 1, metrics["viewport_clipped_entity_examples"]
    example, = metrics["viewport_clipped_entity_examples"]
    assert example.startswith("DIMENSION A-DIMS-") and f"dim_id={dim_id}" in example and value in example, example


@pytest.mark.parametrize("identity", ["E-201", "E-202"])
def test_actual_complete_overview_numerals_remain_valid(actual, identity):
    document, sheet = opened(actual, identity)
    dimensions = [e for e in document.modelspace().query("DIMENSION")
                  if gate._xdata_mapping(e).get("cad_sheet_id") == identity]
    assert len(dimensions) >= 10
    metrics = gate._model_metrics(document, sheet, {})
    assert metrics["viewport_clipped_entity_count"] == 0, metrics["viewport_clipped_entity_examples"]


@pytest.mark.parametrize("identity,dim_id,value", CASES)
def test_context_line_can_crop_only_when_actual_numeric_glyph_is_complete(actual, identity, dim_id, value):
    document, sheet = opened(actual, identity)
    dimension, text = numeric(document, identity, dim_id)
    original = (tuple(dimension.dxf.defpoint2), tuple(dimension.dxf.defpoint3), dimension.get_measurement())
    text.translate(0., 300., 0.)
    document = saved(document)
    observed, label = numeric(document, identity, dim_id)
    assert (tuple(observed.dxf.defpoint2), tuple(observed.dxf.defpoint3), observed.get_measurement()) == original
    assert label.plain_text() == value
    metrics = gate._model_metrics(document, sheet, {})
    assert metrics["viewport_clipped_entity_count"] == 0, metrics["viewport_clipped_entity_examples"]
    assert metrics["intentional_detail_crop_entity_count"] > 0


@pytest.mark.parametrize("delta", [(0., -10000.), (0., 10000.), (-10000., 0.), (10000., 0.)])
def test_moved_actual_dimension_digits_cannot_be_laundered_by_a_dims_layer(actual, delta):
    identity, dim_id, value = CASES[0]
    document, sheet = opened(actual, identity)
    dimension, text = numeric(document, identity, dim_id)
    original = dimension.get_measurement()
    text.translate(*delta, 0.)
    document = saved(document)
    observed, label = numeric(document, identity, dim_id)
    assert observed.get_measurement() == original == 2700 and label.plain_text() == value
    metrics = gate._model_metrics(document, sheet, {})
    assert metrics["viewport_clipped_entity_count"] == 1, metrics["viewport_clipped_entity_examples"]
    assert any(f"dim_id={dim_id}" in example and value in example for example in metrics["viewport_clipped_entity_examples"])


def test_actual_downloaded_api_readback_promotes_numeric_clipping_to_critical_failure():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == SHA
    source_bytes = FIXTURE.with_name("phase28i_actual_complete_power_source_20261029.json").read_bytes()
    assert sha256(source_bytes).hexdigest() == "cc5026434bdf196713df1465374cbf3d735aa74de151d3fffa4dd0bc21ab2a2d"
    source = GeneratorInput.from_dict(json.loads(source_bytes))
    with ZipFile(io.BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    rows = verify_downloaded_power_sheets(raw, source, manifest["export_id"])
    actual_failures = {row["sheet_id"]: row["critical_failures"]["viewport_clipped_entity_count"]
                       for row in rows if "viewport_clipped_entity_count" in row["critical_failures"]}
    assert actual_failures == {"E-201-Z01": 2, "E-201-Z02": 1, "E-202-Z01": 2, "E-202-Z02": 1}, actual_failures
