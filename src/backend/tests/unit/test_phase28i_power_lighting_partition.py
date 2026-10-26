"""Real exported symbols must remain mandatory in their correct source domain."""

import asyncio
from copy import deepcopy
from dataclasses import replace
import hashlib
import io
import json
import zipfile

import ezdxf
import pytest

from app.services.generators.cad_truth_gate import build_discipline_cad_truth_report
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_generator import DXFGenerator
from tests.services.test_phase28_architectural_dxf_views import _architectural_input


def metadata(entity):
    return {
        tag.value.split("=", 1)[0]: tag.value.split("=", 1)[1]
        for tag in entity.get_xdata(APPID_SCAFFOLD)
        if tag.code == 1000 and "=" in tag.value
    }


@pytest.fixture(
    scope="module",
    params=["ceiling_light", "light", "light_fixture", "lighting_fixture"],
)
def exported(request):
    source = _architectural_input()
    source.dxf_composition.devices = [
        replace(row, device_type=request.param)
        if row.device_type == "ceiling_light"
        else row
        for row in source.dxf_composition.devices
    ]
    generated = asyncio.run(DXFGenerator().generate(source))
    with zipfile.ZipFile(io.BytesIO(generated.content)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    return source, json.loads(bundle["manifest.json"]), bundle


def checked_export(exported):
    source, manifest, bundle = exported
    report = build_discipline_cad_truth_report(manifest, bundle)
    assert report["verdict"] == "PASS" and report["errors"] == [], json.dumps(
        report["errors"], indent=2
    )
    return source, manifest, bundle, report


def replace_electrical(manifest, bundle, document):
    changed_manifest, changed_bundle = deepcopy(manifest), dict(bundle)
    stream = io.StringIO()
    document.write(stream)
    body = stream.getvalue().encode()
    changed_bundle["E-ELECTRICAL.dxf"] = body
    for row in changed_manifest["cad_package_contract"]["discipline_files"]:
        if row["file_name"] == "E-ELECTRICAL.dxf":
            row["sha256"] = hashlib.sha256(body).hexdigest()
    return build_discipline_cad_truth_report(changed_manifest, changed_bundle)


def test_lighting_source_alias_is_not_a_missing_power_device(exported):
    source, _, _, report = checked_export(exported)
    fixtures = {
        str(row.id)
        for row in source.dxf_composition.devices
        if row.device_type != "light_switch"
    }
    switches = {
        str(row.id)
        for row in source.dxf_composition.devices
        if row.device_type == "light_switch"
    }
    proofs = [
        row
        for row in report["checks"]
        if row["check"].endswith(":power_linked_overview_proof")
    ]
    assert proofs and all(row["pass"] for row in proofs)
    required = {
        identity
        for proof in proofs
        for identity in proof["evidence"]["required_device_ids"]
    }
    assert required == switches and required.isdisjoint(fixtures), (
        "P1_POWER_AND_RCP_SOURCE_DOMAINS_MIXED"
    )


def test_erased_light_still_fails_exact_source_coordinate_truth(exported):
    source, manifest, bundle, _ = checked_export(exported)
    identity = str(
        next(
            row.id
            for row in source.dxf_composition.devices
            if row.device_type != "light_switch"
        )
    )
    document = ezdxf.read(io.StringIO(bundle["E-ELECTRICAL.dxf"].decode()))
    targets = [
        row
        for row in document.modelspace()
        if row.has_xdata(APPID_SCAFFOLD) and metadata(row).get("device_id") == identity
    ]
    assert targets, "P2_MISSING_MUTATION_TARGET"
    for row in targets:
        document.modelspace().delete_entity(row)
    report = replace_electrical(manifest, bundle, document)
    (check,) = [
        row
        for row in report["checks"]
        if row["check"] == "E-ELECTRICAL.dxf:electrical_device_coordinate_parity"
    ]
    assert (
        not check["pass"] and identity in check["evidence"]["mismatched_device_ids"]
    ), "P2_RCP_LIGHT_DISAPPEARED_WITHOUT_SOURCE_FAILURE"


def test_erased_power_switch_cannot_be_covered_by_its_remaining_rcp_symbol(exported):
    source, manifest, bundle, _ = checked_export(exported)
    identity = str(
        next(
            row.id
            for row in source.dxf_composition.devices
            if row.device_type == "light_switch"
        )
    )
    document = ezdxf.read(io.StringIO(bundle["E-ELECTRICAL.dxf"].decode()))
    targets = [
        row
        for row in document.modelspace()
        if row.has_xdata(APPID_SCAFFOLD)
        and metadata(row).get("device_id") == identity
        and metadata(row).get("cad_sheet_id", "").startswith("E-2")
    ]
    assert targets, "P3_MISSING_POWER_MUTATION_TARGET"
    for row in targets:
        document.modelspace().delete_entity(row)
    assert any(
        row.has_xdata(APPID_SCAFFOLD)
        and metadata(row).get("device_id") == identity
        and metadata(row).get("cad_sheet_id", "").startswith("E-1")
        for row in document.modelspace()
    )
    report = replace_electrical(manifest, bundle, document)
    failures = [
        row
        for row in report["checks"]
        if row["check"].endswith(":power_linked_overview_proof") and not row["pass"]
    ]
    assert failures and any(
        identity in error for row in failures for error in row["evidence"]["failures"]
    ), "P3_POWER_SYMBOL_ERASURE_HIDDEN_BY_RCP_COPY"
