"""Actual native DWS registry/usage and immutable bad-output controls."""

from copy import deepcopy
from hashlib import sha256
import importlib.util
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest


ROOT = Path(__file__).resolve().parents[4]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scratch" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def actual():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_native_dws_registry_20261028.zip").read_bytes()
    assert sha256(body).hexdigest() == "f06af1343d8842f7f2c67aacf86ab9f8faa0ed27f924069da61fbb654795b37b"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    proof = json.loads(members["provenance.json"])
    assert proof["scope"] == "ACTUAL_LOCAL_DWS_REGISTRY_AND_USAGE_NOT_API_CLOUD_OR_RELEASE_PROOF"
    for name, digest in proof["sha256"].items():
        assert sha256(members[name]).hexdigest() == digest
    return members


def _compare(actual, tmp_path, native):
    seed_path = tmp_path / "seed.dxf"
    native_path = tmp_path / "native.dxf"
    seed_path.write_bytes(actual["seed.dxf"])
    native_path.write_bytes(native)
    return _load("inspect_canonical_dws_readback").compare(seed_path, native_path)


def test_delivered_standards_is_the_actual_native_verified_binary(actual):
    assert (ROOT / "src/backend/app/assets/cad/SCAFFOLD.dws").read_bytes() == actual["candidate.dws"], (
        "Delivered DWS differs from the actual native registry/usage-verified candidate"
    )


def test_actual_native_registry_preserves_all_1150_fields(actual, tmp_path):
    result = _compare(actual, tmp_path, actual["native.dxf"])
    assert result["verdict"] == "PASS" and result["errors"] == []
    assert result["checked_fields"] == 1150


def test_actual_old_native_registry_is_not_silently_accepted(actual, tmp_path):
    result = _compare(actual, tmp_path, actual["old-native.dxf"])
    assert result["verdict"] == "FAIL"
    assert any("styles/Standard.extended_font" in row for row in result["errors"])
    assert any("dimstyles.inventory" in row for row in result["errors"])
    assert any("layers.inventory" in row for row in result["errors"])
    assert any("dimtxsty" in row for row in result["errors"])


@pytest.mark.parametrize("change, expected", [
    ("font", "extended_font"), ("width", "styles/Standard.width"),
    ("layer", "layers/E-LIGHT.lineweight"),
    ("dimension", "SCAFFOLD-DIM-PLAN-1-100.dimscale"),
    ("dimension_font", "SCAFFOLD-DIM-PLAN-1-100.dimtxsty"),
    ("units", "$INSUNITS"), ("missing", "styles.inventory"),
])
def test_real_native_registry_mutations_are_precisely_rejected(actual, tmp_path, change, expected):
    drawing = ezdxf.read(io.StringIO(actual["native.dxf"].decode(), newline=None))
    if change == "font":
        drawing.styles.get("Standard").set_extended_font_data("Arial", italic=False, bold=False)
    elif change == "width":
        drawing.styles.get("Standard").dxf.width = 0.9
    elif change == "layer":
        drawing.layers.get("E-LIGHT").dxf.lineweight = 50
    elif change == "dimension":
        drawing.dimstyles.get("SCAFFOLD-DIM-PLAN-1-100").dxf.dimscale = 150
    elif change == "dimension_font":
        drawing.dimstyles.get("SCAFFOLD-DIM-PLAN-1-100").dxf.dimtxsty = "SCAFFOLD-RCP-REGULAR"
    elif change == "units":
        drawing.header["$INSUNITS"] = 6
    elif change == "missing":
        drawing.styles.remove("SCAFFOLD-RCP-REGULAR")
    stream = io.StringIO()
    drawing.write(stream)
    result = _compare(actual, tmp_path, stream.getvalue().encode())
    assert result["verdict"] == "FAIL"
    assert any(expected in row for row in result["errors"]), result["errors"]


def test_actual_native_usage_preserves_face_outlines_positions_and_cap_heights(actual):
    font = (ROOT / "src/backend/app/assets/fonts/Sarabun-Regular.ttf").read_bytes()
    receipt = json.loads(actual["usage-receipt.json"].decode("utf-8-sig"))
    result = _load("inspect_canonical_dws_usage").inspect(actual["usage.pdf"], receipt, font)
    assert result["verdict"] == "PASS" and result["errors"] == []
    assert result["text_rows"] == 7 and result["glyph_outlines_checked"] == 36
    for stage in ("save", "readback", "usage"):
        session = json.loads(actual[f"{stage}-font-session.json"].decode("utf-8-sig"))
        assert session["operation_completed"] is True
        assert session["removed_exact_added_resource"] is True
        assert session["font_file_and_registry_unchanged"] is True
        assert session["registry_before_sha256"] == session["registry_after_sha256"]


@pytest.mark.parametrize("change, expected", [
    ("name", "DWS_USAGE_TEXT_INVENTORY_MISMATCH"),
    ("position", "DWS_USAGE_PHYSICAL_GEOMETRY_MISMATCH"),
    ("cap_height", "DWS_USAGE_PHYSICAL_GEOMETRY_MISMATCH"),
])
def test_native_usage_cannot_pass_wrong_names_scale_or_height(actual, change, expected):
    font = (ROOT / "src/backend/app/assets/fonts/Sarabun-Regular.ttf").read_bytes()
    receipt = deepcopy(json.loads(actual["usage-receipt.json"].decode("utf-8-sig")))
    if change == "name":
        receipt["expected_texts"][0]["text"] = "WRONG"
    elif change == "position":
        receipt["expected_texts"][0]["x_mm"] += 1
    elif change == "cap_height":
        receipt["expected_texts"][0]["cap_height_mm"] = 1.8
    result = _load("inspect_canonical_dws_usage").inspect(actual["usage.pdf"], receipt, font)
    assert result["verdict"] == "FAIL"
    assert any(expected in row for row in result["errors"])
