"""Frozen real semantic source: roomless stair devices need genuine detail coverage."""
from dataclasses import asdict
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import pytest
import ezdxf

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_package_contract import build_cad_package_contract, cad_paper_size_mm
from app.services.generators.cad_truth_gate import (
    expected_sheet_paper_contract, verify_cad_package_truth, _verify_rcp_linked_overviews,
)
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.electrical_symbol_registry import lighting_plan_device_kind
from app.services.generators.cad_rendered_drafting_gate import _active_viewport, _visible_viewport_entities
from app.services.generators.cad_truth_gate import _xdata_mapping, _xdata_markers
from tests.helpers.report_power_export import verify_downloaded_power_sheets, verify_downloaded_rcp_sheets


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_semantic_rcp_stair_source_20261027.zip"


def actual_semantic_source() -> GeneratorInput:
    assert sha256(FIXTURE.read_bytes()).hexdigest() == "d2e91b8b670b7d93ed372098815941fb078a47a0cccc3f153c279fa1d2b1e563"
    with zipfile.ZipFile(FIXTURE) as archive:
        provenance = json.loads(archive.read("provenance.json"))
        assert provenance["scope"] == "ACTUAL_ISOLATED_DB_API_AND_DISTINCT_ENGINE_REPLAY_NOT_CLOUD"
        for name, expected in provenance["sha256"].items():
            assert sha256(archive.read(name)).hexdigest() == expected
        return GeneratorInput.from_dict(json.loads(archive.read("source-input.json")))


def test_actual_source_every_rcp_device_has_exactly_one_authoritative_detail():
    source = actual_semantic_source()
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    model = build_drawing_set_model(source)
    payload = model.to_payload()["composition"]
    contract = build_cad_package_contract(model, orientation="north")
    electrical = next(row for row in contract.files if row.discipline == "electrical")
    devices = [row for row in payload["devices"] if lighting_plan_device_kind(str(row.get("device_type"))) is not None]
    stair_owned = [row for row in devices if not row.get("room_id")]
    assert stair_owned and all(row["properties"].get("stair_shaft_id") for row in stair_owned)
    assert any(row.rcp_annotation_mode == "linked_overview" for row in electrical.sheets)
    missing = []
    for overview in electrical.sheets:
        if overview.rcp_annotation_mode != "linked_overview":
            continue
        details = [row for row in electrical.sheets if row.sheet_id in overview.rcp_detail_sheet_ids]
        assert len(details) == len(overview.rcp_detail_sheet_ids)
        for device in devices:
            if device["floor_number"] != overview.floor_number:
                continue
            targets = [row for row in details if row.floor_number == overview.floor_number
                       and row.rcp_annotation_mode == "full_detail"
                       and (row.viewport_crop_mode is None or
                            row.viewport_crop_mode == "source_rcp_room" and device.get("room_id")
                            and row.viewport_crop_source_id == str(device["room_id"]))]
            if len(targets) != 1:
                missing.append((overview.sheet_id, device["id"], device.get("room_id"),
                                device["properties"].get("stair_shaft_id"), len(targets)))
            for detail in targets:
                assert detail.scale == "1:50" and detail.viewport_policy.allowed_scales == (50,)
    assert not missing, f"Actual source RCP detail coverage: {missing}"
    assert before == json.dumps(asdict(source), sort_keys=True, default=str)


def test_actual_full_floor_rcp_detail_has_independently_declared_standard_paper():
    model = build_drawing_set_model(actual_semantic_source())
    contract = build_cad_package_contract(model, orientation="north")
    details = [sheet for file in contract.files for sheet in file.sheets if sheet.model_kind == "lighting_rcp"
               and sheet.rcp_annotation_mode == "full_detail" and sheet.viewport_crop_mode is None]
    assert details
    for detail in details:
        assert detail.viewport_policy.paper_format != "A3", "Actual dense source needs a larger declared paper"
        expected = expected_sheet_paper_contract(asdict(detail))
        assert expected is not None, (detail.sheet_id, detail.viewport_policy)
        assert expected[0] == cad_paper_size_mm(detail.viewport_policy)
        assert detail.scale == "1:50" and detail.viewport_policy.allowed_scales == (50,)


@pytest.mark.parametrize("mutation", ["model", "mode", "crop", "source_id", "bounds", "scale", "scales",
                                     "preferred", "fallback", "floor", "missing_crop", "unsupported_paper"])
def test_full_floor_rcp_large_paper_reader_rejects_unapproved_scope(mutation):
    contract = build_cad_package_contract(build_drawing_set_model(actual_semantic_source()), orientation="north")
    actual = next(sheet for file in contract.files for sheet in file.sheets if sheet.model_kind == "lighting_rcp"
                  and sheet.rcp_annotation_mode == "full_detail" and sheet.viewport_crop_mode is None)
    sheet = deepcopy(asdict(actual))
    if mutation == "model":
        sheet["model_kind"] = "panel_load_schedule"
    elif mutation == "mode":
        sheet["rcp_annotation_mode"] = "linked_overview"
    elif mutation == "crop":
        sheet["viewport_crop_mode"] = "source_rcp_room"
    elif mutation == "source_id":
        sheet["viewport_crop_source_id"] = "invented-room"
    elif mutation == "bounds":
        sheet["viewport_crop_bounds_mm"] = (0., 0., 1000., 1000.)
    elif mutation == "scale":
        sheet["scale"] = "1:100"
    elif mutation == "scales":
        sheet["viewport_policy"]["allowed_scales"] = (50, 100)
    elif mutation == "preferred":
        sheet["viewport_policy"]["preferred_scale"] = 100
    elif mutation == "fallback":
        sheet["viewport_policy"]["oversize_fallback"] = "fail_closed"
    elif mutation == "floor":
        sheet["floor_number"] = None
    elif mutation == "missing_crop":
        del sheet["viewport_crop_bounds_mm"]
    elif mutation == "unsupported_paper":
        sheet["viewport_policy"]["paper_format"] = "A4"
    assert expected_sheet_paper_contract(sheet) is None, mutation


@pytest.mark.parametrize("paper,size", [("A2", (594., 420.)), ("A1", (841., 594.)), ("A0", (1189., 841.))])
def test_full_floor_rcp_reader_uses_exact_standard_dimensions(paper, size):
    contract = build_cad_package_contract(build_drawing_set_model(actual_semantic_source()), orientation="north")
    actual = next(sheet for file in contract.files for sheet in file.sheets if sheet.model_kind == "lighting_rcp"
                  and sheet.rcp_annotation_mode == "full_detail" and sheet.viewport_crop_mode is None)
    sheet = asdict(actual)
    sheet["viewport_policy"]["paper_format"] = paper
    assert expected_sheet_paper_contract(sheet) == (size, f"ISO_full_bleed_{paper}_({size[0]:.2f}_x_{size[1]:.2f}_MM)")


@pytest.mark.asyncio
async def test_actual_semantic_source_generates_complete_truth_checked_cad(tmp_path):
    source = actual_semantic_source()
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    result = await DXFGenerator().generate(source)
    (tmp_path / "actual-semantic-source-package.zip").write_bytes(result.content)
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        document = ezdxf.read(io.StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8")))
        package = json.loads(archive.read("proofs/cad_package_contract.json"))
        manifest = json.loads(archive.read("manifest.json"))
        historical = FIXTURE.with_name("phase28i_rcp_full_floor_canonical_generated_20261028.zip")
        assert sha256(historical.read_bytes()).hexdigest() == "fe8d8e170f6f116abeacb9006b2a03f9a808671477cc1454f9909f4998c9c8af"
        with zipfile.ZipFile(historical) as original:
            for name in ("proofs/calculation_truth_audit.json", "proofs/standards_report.json",
                         "proofs/drawing_set_model.json", "proofs/drawing_set_source_map.json"):
                assert archive.read(name) == original.read(name), f"Frozen source changed: {name}"
        assert {key: manifest[key] for key in ("project_id", "spec_id", "design_run_id", "export_id")} == {
            key: str(getattr(source, key)) for key in ("project_id", "spec_id", "design_run_id", "export_id")}
    electrical = next(row for row in package["files"] if row["discipline"] == "electrical")
    for sheet in electrical["sheets"]:
        if sheet["model_kind"] != "lighting_rcp":
            continue
        visible = _visible_viewport_entities(document, _active_viewport(document.layout(sheet["sheet_id"])))
        foreign = [(e.dxftype(), e.dxf.layer, _xdata_mapping(e).get("cad_sheet_id")) for e in visible
                   if _xdata_markers(e) & {"RCP_LIGHT", "RCP_SWITCH", "RCP_DEVICE_LEADER"}
                   and _xdata_mapping(e).get("cad_sheet_id") != sheet["sheet_id"]]
        assert not foreign, (sheet["sheet_id"], foreign)
    truth = verify_cad_package_truth(result.content)
    assert truth["verdict"] == "PASS", truth["errors"]
    checks, errors = [], []
    _verify_rcp_linked_overviews(document=document, file_name="E-ELECTRICAL.dxf",
        composition=build_drawing_set_model(source).to_payload()["composition"],
        contract=electrical, checks=checks, errors=errors)
    assert checks and all(row["pass"] for row in checks) and not errors, (checks, errors)
    rcp_rows = verify_downloaded_rcp_sheets(result.content, source)
    power_rows = verify_downloaded_power_sheets(result.content, source, manifest["export_id"])
    assert rcp_rows and power_rows
    assert {row["sheet_id"]: row["critical_failures"] for row in (*rcp_rows, *power_rows)
            if row["critical_failures"]} == {}, (rcp_rows, power_rows)
    assert before == json.dumps(asdict(source), sort_keys=True, default=str)
