"""Actual roof-view XYZ controls and missing source-coordination gap disclosure."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
from pathlib import Path

import pytest

from app.services.generators.drawing_conventions import APPID_SCAFFOLD, xdata_strings
from tests.helpers.report_architectural_cad import recorded_architecture_composition
from tests.helpers.report_rcp_cad import markers
from tests.helpers.report_roof_views import render_actual_roof_views, roof_gap_readback, verify_roof_view_geometry


@pytest.fixture
def composition():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return recorded_architecture_composition(json.loads(raw))


def actual(composition, tmp_path):
    document = render_actual_roof_views(composition, tmp_path)
    (tmp_path / "composition.json").write_text(json.dumps(asdict(composition), sort_keys=True, default=str), encoding="utf-8")
    return document


@pytest.mark.parametrize("audit", ["elevation_gaps", "section_gaps", "elevation_geometry", "section_geometry"])
def test_actual_roof_sections_and_elevations(composition, tmp_path: Path, audit: str):
    document = actual(composition, tmp_path)
    geometry = verify_roof_view_geometry(document, composition)
    gaps = roof_gap_readback(document, composition)
    (tmp_path / "roof-view-readback.json").write_text(json.dumps({
        "audit": audit, "geometry": geometry, "gaps": gaps}, indent=2), encoding="utf-8")
    if audit.endswith("gaps"):
        prefix = "ELEV-" if audit == "elevation_gaps" else "SECTION-"
        missing = [row for row in gaps if row["view"].startswith(prefix) and not row["visible"]]
        assert missing == [], f"R16-A401-1/R16-A501-1: actual roof views omit source coordination gaps: {missing}"


@pytest.mark.parametrize("corruption", ["missing", "shifted", "hash"])
def test_roof_view_geometry_reader_detects_altered_actual_ink(composition, tmp_path: Path, corruption: str):
    document = actual(composition, tmp_path)
    verify_roof_view_geometry(document, composition)
    entity = next(row for row in document.modelspace() if "SECTION_ROOF_PROFILE" in markers(row))
    if corruption == "missing":
        document.modelspace().delete_entity(entity)
    elif corruption == "shifted":
        entity.translate(0, 10, 0)
    else:
        entity.set_xdata(APPID_SCAFFOLD, [(tag.code, "geometry_sha256=ALTERED_READER_CONTROL" if
            tag.code == 1000 and str(tag.value).startswith("geometry_sha256=") else tag.value)
            for tag in entity.get_xdata(APPID_SCAFFOLD)])
    with pytest.raises(AssertionError, match="R16-ROOF_"):
        verify_roof_view_geometry(document, composition)


@pytest.mark.parametrize("mode", ["visible", "white", "hidden_layer"])
def test_roof_gap_reader_accepts_real_text_not_invisible_metadata(composition, tmp_path: Path, mode: str):
    document = actual(composition, tmp_path)
    rows = roof_gap_readback(document, composition)
    assert rows and all(not row["visible"] for row in rows)
    layer = "READER-CONTROL-NOT-PRODUCT"
    document.layers.new(layer, dxfattribs={"color": 7, "plot": 0 if mode == "hidden_layer" else 1})
    for index, row in enumerate(rows):
        entity = document.modelspace().add_text(row["gap_code"].replace("_", " "), dxfattribs={
            "layer": layer, "height": 125., "true_color": 0xFFFFFF if mode == "white" else 0x000000})
        entity.set_placement((0, -60000-index*220))
        entity.set_xdata(APPID_SCAFFOLD, xdata_strings("ROOF_SOURCE_GAP",
            f"sheet_layout={row['view']}", f"roof_plane_id={row['roof_id']}", f"gap_code={row['gap_code']}"))
    observed = roof_gap_readback(document, composition)
    assert len(observed) == len(rows) and all(row["visible"] is (mode == "visible") for row in observed)
    document.saveas(tmp_path / "altered-reader-control-not-product.dxf")
