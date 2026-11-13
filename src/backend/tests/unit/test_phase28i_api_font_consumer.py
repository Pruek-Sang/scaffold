"""Saved actual CAD bytes must establish font identity before metric readback."""
from dataclasses import asdict
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_font_profile import FONT_FAMILY, FONT_FILENAME, FONT_SHA256
from app.services.generators.cad_font_readback import CadFontReadbackError, PROFILE_MEMBER
from tests.helpers.report_power_export import (
    verify_downloaded_power_sheets, verify_downloaded_rcp_sheets, verify_legacy_rcp_reference,
)
from tests.unit.test_phase28i_rcp_stair_coverage import actual_semantic_source


FIXTURES = Path(__file__).parents[1] / "fixtures"


@pytest.fixture(scope="module")
def actual():
    record = json.loads((FIXTURES / "phase28i_actual_source_replay_20261105.provenance.json").read_bytes())
    body = (FIXTURES / record["package_file"]).read_bytes()
    raw = (FIXTURES / record["source_file"]).read_bytes()
    assert sha256(body).hexdigest() == record["package_sha256"]
    assert sha256(raw).hexdigest() == record["source_sha256"]
    return body, GeneratorInput.from_dict(json.loads(raw))


def read_actual(reader, body, source):
    if reader == "rcp":
        return verify_downloaded_rcp_sheets(body, source)
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        export_id = json.loads(archive.read("manifest.json"))["export_id"]
    return verify_downloaded_power_sheets(body, source, export_id)


@pytest.mark.parametrize("reader", ("rcp", "power"))
def test_actual_canonical_download_consumer_preserves_source_and_every_ink_gate(actual, reader):
    body, source = actual
    before = asdict(source)
    rows = read_actual(reader, body, source)
    assert rows and len({row["sheet_id"] for row in rows}) == len(rows)
    assert all(row["critical_failures"] == {} for row in rows), rows
    if reader == "rcp":
        assert all(row["font_face"] == [FONT_FAMILY, False, False] for row in rows)
        assert all(row["font_sha256"] == FONT_SHA256 for row in rows)
        assert all(row["font_profile_id"] == "sarabun-regular-1.000" for row in rows)
        assert all(row["font_annotation_count"] > 0 for row in rows)
    assert asdict(source) == before


def test_historical_canonical_font_fixture_cannot_hide_its_clipped_power_numbers():
    body = (FIXTURES / "phase28i_rcp_full_floor_canonical_generated_20261028.zip").read_bytes()
    assert sha256(body).hexdigest() == "fe8d8e170f6f116abeacb9006b2a03f9a808671477cc1454f9909f4998c9c8af"
    source = actual_semantic_source()
    before = asdict(source)
    rows = read_actual("power", body, source)
    failures = {row["sheet_id"]: row["critical_failures"] for row in rows if row["critical_failures"]}
    assert failures == {
        "E-201-Z01": {"viewport_clipped_entity_count": 2},
        "E-201-Z02": {"viewport_clipped_entity_count": 1},
        "E-202-Z01": {"viewport_clipped_entity_count": 2},
        "E-202-Z02": {"viewport_clipped_entity_count": 2},
    }, failures
    expected = {"E-201-Z01": {"room-1-width": "4000", "floor-1-overall-width": "8100"},
                "E-201-Z02": {"room-4-width": "2000"},
                "E-202-Z01": {"room-7-width": "4000", "floor-2-overall-width": "8000"},
                "E-202-Z02": {"room-8-width": "4000", "room-10-width": "2000"}}
    for row in rows:
        if row["sheet_id"] not in expected:
            continue
        examples = row["metrics"]["viewport_clipped_entity_examples"]
        assert len(examples) == len(expected[row["sheet_id"]])
        for identity, value in expected[row["sheet_id"]].items():
            assert any(f"dim_id={identity} " in example and f"clipped_numeric_text={value} " in example for example in examples)
    assert asdict(source) == before


def changed_actual_package(body, mutation):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    asset = "fonts/" + FONT_FILENAME
    if mutation == "missing_profile":
        del members[PROFILE_MEMBER]
    elif mutation == "missing_asset":
        del members[asset]
    elif mutation == "changed_asset":
        raw = bytearray(members[asset])
        raw[-1] ^= 1
        members[asset] = bytes(raw)
    else:
        document = ezdxf.read(io.StringIO(members["E-ELECTRICAL.dxf"].decode("utf-8")))
        if mutation == "wrong_face":
            document.styles.get("Standard").set_extended_font_data("Arial", italic=False, bold=False)
        else:
            assert mutation == "inline_face"
            text = next(iter(document.modelspace().query("MTEXT")))
            text.text = r"\fArial|b0|i0;" + text.text
        stream = io.StringIO()
        document.write(stream)
        members["E-ELECTRICAL.dxf"] = stream.getvalue().encode("utf-8")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in members.items():
            archive.writestr(name, raw)
    changed = stream.getvalue()
    assert changed != body
    return changed


@pytest.mark.parametrize("reader", ("rcp", "power"))
@pytest.mark.parametrize("mutation,code,identity", (
    ("missing_profile", "CAD_FONT_PROFILE_MISSING", PROFILE_MEMBER),
    ("missing_asset", "CAD_FONT_ASSET_MISSING", FONT_FILENAME),
    ("changed_asset", "CAD_FONT_ASSET_HASH_MISMATCH", FONT_FILENAME),
    ("wrong_face", "CAD_FONT_STYLE_MISMATCH", "E-ELECTRICAL.dxf"),
    ("inline_face", "CAD_FONT_INLINE_OVERRIDE", "E-ELECTRICAL.dxf"),
))
def test_current_download_consumer_requires_actual_delivered_font_before_metrics(actual, reader, mutation, code, identity):
    body, source = actual
    before = asdict(source)
    changed = changed_actual_package(body, mutation)
    with pytest.raises(CadFontReadbackError) as raised:
        read_actual(reader, changed, source)
    assert raised.value.code == code and identity in str(raised.value)
    assert asdict(source) == before


def test_real_legacy_archive_cannot_satisfy_current_download_font_acceptance():
    body = (FIXTURES / "phase28i_rcp_font_scope_20261021.zip").read_bytes()
    assert sha256(body).hexdigest() == "f88ecb81890a103bdefe876d52f34d6b00960e14553ea9a7b6b2caa082061ae3"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        provenance = json.loads(archive.read("provenance.json"))
        for name, record in provenance["members"].items():
            assert sha256(archive.read(name)).hexdigest() == record["sha256"]
        source = GeneratorInput.from_dict(json.loads(archive.read("source-input.json")))
        package = archive.read("package.zip")
    with pytest.raises(CadFontReadbackError) as raised:
        verify_downloaded_rcp_sheets(package, source)
    assert raised.value.code == "CAD_FONT_PROFILE_MISSING"


@pytest.mark.parametrize("strip_declarations", (False, True))
def test_legacy_diagnostic_cannot_downgrade_canonical_saved_drawing(actual, strip_declarations):
    body, source = actual
    if strip_declarations:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            members = {name: archive.read(name) for name in archive.namelist() if not name.startswith("fonts/")}
        contract = json.loads(members["proofs/cad_package_contract.json"])
        contract["schema"] = "scaffold.cad_package_contract/1"
        contract.pop("font_profile", None)
        members["proofs/cad_package_contract.json"] = json.dumps(contract).encode()
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, raw in members.items():
                archive.writestr(name, raw)
        body = stream.getvalue()
    before = asdict(source)
    with pytest.raises(AssertionError, match="^LEGACY_RCP_REFERENCE_HAS_CANONICAL_FONT_CLAIM$"):
        verify_legacy_rcp_reference(body, source)
    assert asdict(source) == before
