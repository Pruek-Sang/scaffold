"""Actual RCP CAD/AutoCAD PNG replay; no fake renderer or replaced core logic."""

from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.drawing_conventions import APPID_SCAFFOLD


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_rcp_native_text_20261021.zip"
FIXTURE_SHA = "aac8f6ee3eec3bd6c63c3df36195c5d77925cf77dcebc09a49fa651d0b1ed500"
SHEETS = ("E-101-R03", "E-101-R05")
MARKERS = {"RCP_DEVICE_CALLOUT", "RCP_ROOM_CALLOUT"}


@pytest.fixture(scope="module")
def actual():
    raw = FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == FIXTURE_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    provenance = json.loads(files["provenance.json"])
    assert provenance["scope"] == "BYTE_EXACT_REAL_API_NATIVE_RCP_TEXT_NOT_FULL_ACCEPTANCE"
    for name, record in provenance["members"].items():
        assert hashlib.sha256(files[name]).hexdigest() == record["sha256"]
        assert len(files[name]) == record["bytes"]
    receipt = json.loads(files["native-receipt.json"])
    assert receipt["source_zip_sha256"] == hashlib.sha256(files["package.zip"]).hexdigest()
    with zipfile.ZipFile(io.BytesIO(files["package.zip"])) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    assert all(manifest[key] == value and value for key, value in provenance["lineage"].items())
    images = {gate.rendered_image_key("E-ELECTRICAL.dxf", sheet): files[sheet + ".png"] for sheet in SHEETS}
    # Scope evaluation to two actual contracts, not manufactured geometry/source.
    scoped = deepcopy(manifest)
    electrical, = [row for row in scoped["cad_package_contract"]["discipline_files"]
                   if row["file_name"] == "E-ELECTRICAL.dxf"]
    electrical["sheets"] = [row for row in electrical["sheets"] if row["sheet_id"] in SHEETS]
    assert {row["sheet_id"] for row in electrical["sheets"]} == set(SHEETS)
    scoped["cad_package_contract"]["discipline_files"] = [electrical]
    return bundle, scoped, images


def document(actual):
    return ezdxf.read(io.StringIO(actual[0]["E-ELECTRICAL.dxf"].decode("utf-8", errors="strict")))


def labels(layout):
    return [entity for entity in layout.query("TEXT") if MARKERS.intersection(gate._xdata_values(entity))]


def report(actual, doc=None, images=None):
    bundle, manifest, original_images = actual
    data = dict(bundle)
    if doc is not None:
        stream = io.StringIO()
        doc.write(stream)
        data["E-ELECTRICAL.dxf"] = stream.getvalue().encode("utf-8")
    return gate.build_rendered_cad_drafting_report(manifest, data, original_images if images is None else images)


@pytest.mark.parametrize("sheet_id", SHEETS)
def test_actual_rcp_paper_text_inventory_is_six_source_backed_labels(actual, sheet_id):
    doc = document(actual)
    paper = doc.layout(sheet_id)
    inventory = labels(paper)
    assert len(inventory) == 6
    fields = [gate._xdata_mapping(entity) for entity in inventory]
    assert sorted(data.get("device_label_field", data.get("room_label_field")) for data in fields) == [
        "ceiling", "name", "name", "name", "reference", "reference"]
    assert all(data.get("device_id") or data.get("room_id") for data in fields)
    assert gate._paper_domain_text_count(paper) == 6, f"RCP_PAPER_DOMAIN_LABELS_OMITTED:{sheet_id}"


@pytest.mark.parametrize("sheet_id", SHEETS)
def test_actual_native_rcp_detail_readability_uses_real_external_labels(actual, sheet_id):
    result = report(actual)
    row, = [row for row in result["sheets"] if row["sheet_id"] == sheet_id]
    assert row["metrics"]["paper_domain_text_count"] == 6
    assert row["metrics"]["text_count"] == 6
    assert row["category_scores"]["readability"] == 100.
    assert row["metrics"]["rcp_device_annotation_error_count"] == 0
    assert row["metrics"]["leader_overlap_count"] == 0
    assert row["metrics"]["collision_pair_count"] == 0
    assert row["metrics"]["paper_callout_text_collision_count"] == 0
    assert result["verdict"] == "PASS", result["errors"]


@pytest.mark.parametrize("sheet_id", SHEETS)
@pytest.mark.parametrize("kind,field,value", [
    ("device", "device_id", ""), ("device", "device_label_field", "legend"),
    ("room", "room_id", ""), ("room", "room_label_field", "legend"),
])
def test_invalid_rcp_identity_or_field_is_not_counted_as_domain_text(actual, sheet_id, kind, field, value):
    doc = document(actual)
    paper = doc.layout(sheet_id)
    for entity in labels(paper):
        if f"RCP_{kind.upper()}_CALLOUT" not in gate._xdata_values(entity):
            paper.delete_entity(entity)
            continue
        tags = [(tag.code, f"{field}={value}" if str(tag.value).startswith(field + "=") else tag.value)
                for tag in entity.get_xdata(APPID_SCAFFOLD)]
        entity.set_xdata(APPID_SCAFFOLD, tags)
    assert gate._paper_domain_text_count(paper) == 0, f"UNBOUND_OR_INVALID_RCP_TEXT_COUNTED:{kind}:{field}"


@pytest.mark.parametrize("sheet_id", SHEETS)
def test_title_and_legend_text_cannot_replace_missing_rcp_domain_labels(actual, sheet_id):
    doc = document(actual)
    paper = doc.layout(sheet_id)
    for entity in labels(paper):
        paper.delete_entity(entity)
    assert len(paper.query("TEXT")) > 0, "Keep actual title/scale/legend positive control"
    assert gate._paper_domain_text_count(paper) == 0


@pytest.mark.parametrize("sheet_id", SHEETS)
@pytest.mark.parametrize("mutation", ["erase", "wrong_name", "wrong_reference", "overlap", "wrong_target", "missing_image"])
def test_native_rcp_corruption_fails_after_intact_positive_baseline(actual, sheet_id, mutation):
    intact = report(actual)
    assert intact["verdict"] == "PASS", f"REQUIRES_INTACT_NATIVE_RCP_BASELINE:{intact['errors']}"
    doc = document(actual)
    paper = doc.layout(sheet_id)
    texts = labels(paper)
    names = [entity for entity in texts if gate._xdata_mapping(entity).get("device_label_field") == "name"]
    references = [entity for entity in texts if gate._xdata_mapping(entity).get("device_label_field") == "reference"]
    assert len(names) == len(references) == 2
    images = dict(actual[2])
    if mutation == "erase":
        for entity in texts:
            paper.delete_entity(entity)
    elif mutation == "wrong_name":
        names[0].dxf.text = names[1].dxf.text
    elif mutation == "wrong_reference":
        references[0].dxf.text = references[1].dxf.text
    elif mutation == "overlap":
        names[0].dxf.insert = names[1].dxf.insert
        names[0].dxf.align_point = names[1].dxf.align_point
    elif mutation == "wrong_target":
        leader = next(entity for entity in paper.query("LWPOLYLINE")
                      if "RCP_DEVICE_CALLOUT" in gate._xdata_values(entity))
        leader.translate(12., 7., 0.)
    else:
        del images[gate.rendered_image_key("E-ELECTRICAL.dxf", sheet_id)]
    result = report(actual, doc, images)
    assert result["verdict"] == "FAIL", f"UNDETECTED_RCP_CORRUPTION:{sheet_id}:{mutation}"
    if mutation == "missing_image":
        assert any(f"Missing AutoCAD-rendered PNG for E-ELECTRICAL.dxf:{sheet_id}" in error for error in result["errors"])
    else:
        row, = [row for row in result["sheets"] if row["sheet_id"] == sheet_id]
        if mutation == "erase":
            assert row["metrics"]["paper_domain_text_count"] == row["metrics"]["text_count"] == 0
            assert row["category_scores"]["readability"] == 0.
        elif mutation == "overlap":
            assert row["metrics"]["paper_callout_text_collision_count"] > 0
            assert any("Switch" in example and "Lighting fixture" in example
                       for example in row["metrics"]["paper_callout_text_collision_examples"])
        else:
            assert row["metrics"]["rcp_device_annotation_error_count"] > 0
