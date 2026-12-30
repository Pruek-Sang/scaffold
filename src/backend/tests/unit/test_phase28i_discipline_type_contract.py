"""Real contract and saved source geometry validation; no replaced CAD core."""

from hashlib import sha256
import io
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators.cad_package_contract import CadSheetContract
from app.services.generators.discipline_dxf_package import (
    _model_layer_name, _wrap_architectural_room_names, _xdata_value,
)


def test_full_rcp_layer_refuses_missing_viewport_policy():
    sheet = CadSheetContract("E-101", "E-101", "LIGHTING RCP", "lighting_rcp", 1, (),
                            "derived_preliminary", "1:50", rcp_annotation_mode="full_detail")
    assert sheet.viewport_policy is None
    with pytest.raises(ValueError, match="E-101.*viewport policy"):
        _model_layer_name("E-LIGHT", sheet)


@pytest.fixture(scope="module")
def actual_room_boundary():
    path = Path(__file__).parents[1] / "fixtures/phase28i_rcp_full_floor_canonical_generated_20261028.zip"
    body = path.read_bytes()
    assert sha256(body).hexdigest() == "fe8d8e170f6f116abeacb9006b2a03f9a808671477cc1454f9909f4998c9c8af"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        document = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode()))
    boundaries = [entity for entity in document.modelspace().query("LWPOLYLINE")
                  if entity.has_xdata("SCAFFOLD")
                  and "ROOM" in [str(tag.value) for tag in entity.get_xdata("SCAFFOLD")]]
    assert boundaries and _xdata_value(boundaries[0], "room_id")
    return boundaries[0]


def test_actual_room_boundary_keeps_source_and_geometry(actual_room_boundary):
    entity = actual_room_boundary.copy()
    before = list(entity.get_points()), _xdata_value(entity, "room_id")
    _wrap_architectural_room_names([entity], 1.)
    assert (list(entity.get_points()), _xdata_value(entity, "room_id")) == before


@pytest.mark.parametrize("empty", (False, True))
def test_saved_room_boundary_cannot_lose_its_source_identity(actual_room_boundary, empty):
    entity = actual_room_boundary.copy()
    tags = [(tag.code, tag.value) for tag in entity.get_xdata("SCAFFOLD")
            if not str(tag.value).startswith("room_id=")]
    if empty:
        tags.append((1000, "room_id="))
    entity.set_xdata("SCAFFOLD", tags)
    with pytest.raises(ValueError, match="room_id is required"):
        _wrap_architectural_room_names([entity], 1.)


def test_floor_name_avoids_native_dimension_witness_line():
    from app.services.generators.discipline_dxf_package import _entity_bounds, _reflow_room_annotations

    doc = ezdxf.new(setup=True)
    doc.appids.new("SCAFFOLD")
    msp = doc.modelspace()
    boundary = msp.add_lwpolyline([(0, 0), (7000, 0), (7000, 3500), (0, 3500)], close=True)
    name = msp.add_mtext("Hallway", dxfattribs={"char_height": 220, "attachment_point": 5})
    for entity in (boundary, name):
        entity.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "room_id=hall")])
    measure = msp.add_linear_dim(base=(3500, -800), p1=(3500, 4500), p2=(8000, 4500))
    measure.render()
    source = list(boundary.get_points()), measure.dimension.get_measurement()
    _reflow_room_annotations(list(msp), clearance_mm=100, architecture_plan=True)
    x1, y1, x2, y2 = _entity_bounds((name,))
    assert 0 <= x1 < x2 <= 7000 and 0 <= y1 < y2 <= 3500
    assert x2 <= 3400 or x1 >= 3600
    assert (list(boundary.get_points()), measure.dimension.get_measurement()) == source
    assert name.plain_text() == "Hallway"
