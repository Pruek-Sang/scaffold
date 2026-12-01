"""Actual saved schedule source: finite positive control and corrupted-value rejection."""

from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_truth_gate import _verify_sanitary_schedule_content


@pytest.fixture(scope="module")
def actual_schedule():
    path = Path(__file__).parents[1] / "fixtures/phase28i_rcp_full_floor_canonical_generated_20261028.zip"
    body = path.read_bytes()
    assert sha256(body).hexdigest() == "fe8d8e170f6f116abeacb9006b2a03f9a808671477cc1454f9909f4998c9c8af"
    verify_cad_font_package(body)
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        composition = json.loads(archive.read("proofs/drawing_set_model.json"))["composition"]
        drawing = ezdxf.read(io.StringIO(archive.read("P-SANITARY.dxf").decode()))
    contract, = [row for row in manifest["cad_package_contract"]["discipline_files"]
                 if row["file_name"] == "P-SANITARY.dxf"]
    assert len(composition["fixtures"]) == 9
    return drawing, composition, contract


def test_actual_saved_schedule_source_and_cells_still_agree(actual_schedule):
    drawing, composition, contract = actual_schedule
    checks, errors = [], []
    _verify_sanitary_schedule_content(document=drawing, file_name="P-SANITARY.dxf",
        composition=composition, contract=contract, checks=checks, errors=errors)
    assert checks and all(row["pass"] is True for row in checks), checks
    assert errors == []


@pytest.mark.parametrize("value", [float("nan"), float("inf"), "NaN", "-Infinity"])
def test_actual_schedule_cannot_accept_nonfinite_source_values(actual_schedule, value):
    drawing, composition, contract = actual_schedule
    corrupted = deepcopy(composition)
    corrupted["fixtures"][0]["dfu"] = value
    with pytest.raises(ValueError, match="nonfinite schedule value") as captured:
        _verify_sanitary_schedule_content(document=drawing, file_name="P-SANITARY.dxf",
            composition=corrupted, contract=contract, checks=[], errors=[])
    assert corrupted["fixtures"][0]["fixture_id"] in str(captured.value)
