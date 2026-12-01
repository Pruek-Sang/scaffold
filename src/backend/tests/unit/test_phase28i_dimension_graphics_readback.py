"""Actual saved dimension cache defects must fail readback, not crash or vanish."""
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
import pytest

from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.base import GeneratorInput
from app.services.generators.cad_font_readback import verify_cad_font_package
from tests.helpers.report_power_export import verify_downloaded_power_sheets


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_actual_source_replay_20261105.zip"
IDENTITY = "E-201"
DIM_ID = "room-2-width"


@pytest.fixture(scope="module")
def actual():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == "a073948d54147bca351994786ff71a3d756701d257e9ec5da0dbbbe39010090b"
    verify_cad_font_package(raw)
    with ZipFile(io.BytesIO(raw)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    electrical, = [f for f in manifest["cad_package_contract"]["discipline_files"] if f["discipline"] == "electrical"]
    sheet, = [s for s in electrical["sheets"] if s["sheet_id"] == IDENTITY]
    return manifest, bundle, electrical["file_name"], sheet


def opened(actual, mutation=None):
    _, bundle, name, _ = actual
    doc = ezdxf.read(io.StringIO(bundle[name].decode()))
    dim, = [e for e in doc.modelspace().query("DIMENSION")
            if gate._xdata_mapping(e).get("cad_sheet_id") == IDENTITY
            and gate._xdata_mapping(e).get("dim_id") == DIM_ID]
    before = (tuple(dim.dxf.defpoint2), tuple(dim.dxf.defpoint3), dim.get_measurement())
    if mutation == "missing_midpoint":
        dim.dxf.discard("text_midpoint")
    elif mutation == "missing_block":
        dim.dxf.geometry = "MISSING-DIMENSION-CACHE"
    elif mutation in {"empty_block", "missing_numeric"}:
        block = doc.blocks[dim.dxf.geometry]
        for part in tuple(block):
            if mutation == "empty_block" or part.dxftype() in {"TEXT", "MTEXT", "ATTRIB"}:
                block.delete_entity(part)
    assert before == (tuple(dim.dxf.defpoint2), tuple(dim.dxf.defpoint3), dim.get_measurement())
    assert before[2] == 2700
    return doc, dim


@pytest.mark.parametrize("mutation", ["missing_midpoint", "missing_block", "empty_block", "missing_numeric"])
def test_actual_unreadable_dimension_reports_exact_owner_without_changing_source(actual, mutation):
    doc, dim = opened(actual, mutation)
    stream = io.StringIO()
    doc.write(stream)
    doc = ezdxf.read(io.StringIO(stream.getvalue()))
    metrics = gate._model_metrics(doc, actual[3], {})
    assert metrics["dimension_graphics_error_count"] == 1
    example, = metrics["dimension_graphics_error_examples"]
    assert all(token in example for token in ("CAD_DIMENSION_GRAPHICS", IDENTITY, str(dim.dxf.handle), DIM_ID)), example
    assert mutation.removeprefix("missing_") in example, example
    pixel = {"width_px": 2000, "height_px": 1400, "nonwhite_ratio": .2,
             "content_nonwhite_ratio": .2, "content_bbox_ratio": .8,
             "edge_ink_ratio": 0., "mean_ink_contrast": .9, "dark_ink_share": .9}
    scores = gate._category_scores(document=doc, sheet=actual[3], metrics=gate.RenderedSheetMetrics(**pixel, **metrics))
    assert scores["readability"] == 0


def test_actual_complete_dimension_cache_remains_measurable(actual):
    doc, dim = opened(actual)
    assert [p.plain_text() for p in dim.virtual_entities() if p.dxftype() == "MTEXT"] == ["2700"]
    metrics = gate._model_metrics(doc, actual[3], {})
    assert metrics["dimension_graphics_error_count"] == 0
    assert metrics["dimension_graphics_error_examples"] == ()
    assert metrics["viewport_clipped_entity_count"] == 0


@pytest.mark.parametrize("hidden", ["invisible", "nonplot"])
def test_unplotted_dimension_cache_is_not_claimed_as_visible_ink(actual, hidden):
    doc, dim = opened(actual, "missing_midpoint")
    if hidden == "invisible":
        dim.dxf.invisible = 1
    else:
        doc.layers.get(dim.dxf.layer).dxf.plot = 0
    metrics = gate._model_metrics(doc, actual[3], {})
    assert metrics["dimension_graphics_error_count"] == 0


def test_actual_api_readback_promotes_unreadable_numeric_cache(actual):
    manifest, bundle, name, _ = actual
    doc, _ = opened(actual, "missing_numeric")
    stream = io.StringIO()
    doc.write(stream)
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for key, body in bundle.items():
            archive.writestr(key, stream.getvalue().encode() if key == name else body)
    raw = FIXTURE.with_name("phase28i_actual_complete_power_source_20261029.json").read_bytes()
    assert sha256(raw).hexdigest() == "cc5026434bdf196713df1465374cbf3d735aa74de151d3fffa4dd0bc21ab2a2d"
    records = verify_downloaded_power_sheets(output.getvalue(), GeneratorInput.from_dict(json.loads(raw)), manifest["export_id"])
    row, = [r for r in records if r["sheet_id"] == IDENTITY]
    assert row["critical_failures"]["dimension_graphics_error_count"] == 1
