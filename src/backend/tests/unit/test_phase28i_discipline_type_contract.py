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
