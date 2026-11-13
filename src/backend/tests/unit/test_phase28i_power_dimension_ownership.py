"""Independent source owners determine parent/detail dimension inventories."""
from copy import deepcopy
from dataclasses import fields
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

import ezdxf
import pytest
from shapely.geometry import Polygon, box

from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.discipline_dxf_package import _sheet_source_groups


@pytest.fixture(scope="module")
def actual():
    content = (Path(__file__).parents[1] / "fixtures/phase28i_solar_roof_actual_api_20261029.zip").read_bytes()
    assert sha256(content).hexdigest() == "1e6a6071bb9e53e2d03d613250f3697a362c927aebd6ada9274cbc7858fbab24"
    verify_cad_font_package(content)
    with ZipFile(io.BytesIO(content)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    contract = json.loads(bundle[manifest["cad_package_contract"]["proofs"]["package_contract"]])
    electrical, = [f for f in contract["files"] if f["discipline"] == "electrical"]
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    return bundle, manifest, electrical["sheets"], model


def tags(entity):
    return {str(t.value) for t in entity.get_xdata("SCAFFOLD") if t.code == 1000} if entity.has_xdata("SCAFFOLD") else set()


@pytest.mark.parametrize("identity", ["E-201", "E-202", "E-201-Z01", "E-201-Z02", "E-201-Z03", "E-202-Z01", "E-202-Z02"])
def test_actual_parent_keeps_all_values_and_detail_scopes_exact_source_owners(actual, identity):
    bundle, manifest, sheets, model = actual
    record, = [deepcopy(s) for s in sheets if s["sheet_id"] == identity]
    assert not (set(record)-{f.name for f in fields(CadSheetContract)})
    record["viewport_policy"] = CadViewportPolicy(**record["viewport_policy"])
    sheet = CadSheetContract(**record)
    floor, = [f for f in manifest["floors"] if f["floor_number"] == sheet.floor_number]
    raw = bundle[floor["dxf_file"]]
    assert sha256(raw).hexdigest() == floor["sha256"]
    document = ezdxf.read(io.StringIO(raw.decode()))
    crop = box(*sheet.viewport_crop_bounds_mm) if sheet.viewport_crop_bounds_mm is not None else None
    owners = {}
    for entity in document.modelspace().query('LWPOLYLINE[layer=="A-ROOM"]'):
        polygon = Polygon(entity.get_points("xy"))
        for marker in tags(entity):
            if re.fullmatch(r"object-\d+", marker):
                assert marker not in owners
                owners[marker] = crop is None or crop.covers(polygon)
    assert owners
    if crop is not None:
        assert not all(owners.values()), "This retained case must really be a partial-floor view"
    expected = {}
    for dimension in document.modelspace().query('DIMENSION[layer=="A-DIMS"]'):
        identity_tags = [v.split("=", 1)[1] for v in tags(dimension) if v.startswith("dim_id=")]
        assert len(identity_tags) == 1
        dim_id = identity_tags[0]
        room = re.fullmatch(r"room-(\d+)-(width|length)", dim_id)
        overall = re.fullmatch(r"floor-\d+-overall-(width|length)", dim_id)
        if room:
            assert f"object-{room.group(1)}" in owners
            eligible = owners[f"object-{room.group(1)}"]
        else:
            assert overall is not None, f"Classify this actual dimension owner explicitly: {dim_id}"
            eligible = all(owners.values())
        if eligible:
            expected[dim_id] = dimension.get_measurement()
    group, = _sheet_source_groups(sheet, "electrical", {sheet.floor_number: document}, model)
    observed = {}
    for dimension in group.entities:
        if dimension.dxftype() != "DIMENSION":
            continue
        dim_id, = [v.split("=", 1)[1] for v in tags(dimension) if v.startswith("dim_id=")]
        assert dim_id not in observed
        observed[dim_id] = dimension.get_measurement()
    assert observed == expected, (sheet.sheet_id, "DIMENSION_SOURCE_OWNER_SCOPE_MISMATCH", observed, expected)
    if crop is None:
        assert sum(dim_id.startswith("floor-") for dim_id in observed) == 2
        assert len(observed) == len(owners)*2+2
