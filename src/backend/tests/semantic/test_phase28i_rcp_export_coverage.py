"""Actual semantic DB/API export must retain every source RCP device."""
from __future__ import annotations

from dataclasses import asdict, replace
import io
import json
from pathlib import Path
import traceback
import uuid
import zipfile

import ezdxf
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.auth.jwt import create_access_token
from app.services.exports import (
    ExportService, _build_generator_input, bind_export_to_house_manifest, contract_payload_for_document,
)
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.electrical_symbol_registry import lighting_plan_device_kind
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.cad_symbols import symbol_parts


@pytest.mark.current
@pytest.mark.asyncio
async def test_real_semantic_api_rcp_export_covers_every_source_device(
    test_engine, test_user, design_run, async_client, tmp_path: Path,
):
    token = create_access_token(user_id=str(test_user["id"]), role_names=["Project Owner"])
    headers = {"Authorization": f"Bearer {token}"}
    response = await async_client.post(
        f"/api/v1/design-runs/{design_run['design_run_id']}/exports/FLR-PLAN-DXF", headers=headers,
    )
    (tmp_path / "actual-api-response.json").write_bytes(response.content)
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        loaded = await ExportService()._load_generation_data(session, design_run["design_run_id"])
        source = _build_generator_input(*loaded)
    replay_export_id = uuid.uuid4()
    source = replace(source, export_id=replay_export_id,
                     document_contract=contract_payload_for_document("FLR-PLAN-DXF"),
                     house_manifest=bind_export_to_house_manifest(source.house_manifest,
                         doc_code="FLR-PLAN-DXF", export_id=replay_export_id))
    (tmp_path / "source-input.json").write_text(json.dumps(asdict(source), default=str, sort_keys=True), encoding="utf-8")
    (tmp_path / "scope.json").write_text(json.dumps({
        "scope": "ACTUAL_ISOLATED_DB_API_AND_DISTINCT_ENGINE_REPLAY_NOT_CLOUD",
        "api_status": response.status_code, "design_run_id": str(design_run["design_run_id"]),
        "project_id": str(design_run["project_id"]), "replay_export_id": str(replay_export_id),
        "failed_api_export_id_known": False,
    }, indent=2), encoding="utf-8")
    if response.status_code not in {200, 201}:
        try:
            await DXFGenerator().generate(source)
        except Exception as error:
            (tmp_path / "engine-traceback.txt").write_text(traceback.format_exc(), encoding="utf-8")
            trace = error.__traceback__
            while trace is not None:
                frame = trace.tb_frame
                if frame.f_code.co_name == "_rcp_overview_catalog":
                    local = frame.f_locals
                    symbols = [{"type": entity.dxftype(), "tags": [str(tag.value) for tag in entity.get_xdata("SCAFFOLD")
                                if tag.code == 1000]} for entity in symbol_parts(local["entities"])
                               if entity.dxftype() == "CIRCLE" and entity.has_xdata("SCAFFOLD")
                               and {"RCP_LIGHT", "RCP_SWITCH"}.intersection(markers(entity))]
                    (tmp_path / "catalog-exception.json").write_text(json.dumps({
                        "sheet": asdict(local["sheet"]), "contract": asdict(local["contract"]),
                        "failed_device_id": local.get("identity"), "room_details": local.get("details"),
                        "already_bound": local.get("targets"), "symbols": symbols,
                    }, default=str, indent=2), encoding="utf-8")
                trace = trace.tb_next
            raise
    assert response.status_code in {200, 201}, response.text
    export_id = response.json()["id"]
    downloaded = await async_client.get(f"/api/v1/exports/{export_id}/download", headers=headers)
    assert downloaded.status_code == 200
    (tmp_path / "package.zip").write_bytes(downloaded.content)
    truth = verify_cad_package_truth(downloaded.content)
    assert truth["verdict"] == "PASS", truth["errors"]
    with zipfile.ZipFile(io.BytesIO(downloaded.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["project_id"] == str(design_run["project_id"])
        assert manifest["design_run_id"] == str(design_run["design_run_id"])
        assert manifest["export_id"] == export_id
        electrical = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                          if row["discipline"] == "electrical")
        document = ezdxf.read(io.StringIO(archive.read(electrical["file_name"]).decode("utf-8")))
    payload = build_drawing_set_model(source).to_payload()
    devices = payload["composition"]["devices"]
    for sheet in electrical["sheets"]:
        if sheet["model_kind"] != "lighting_rcp" or sheet["rcp_annotation_mode"] == "full_detail":
            continue
        expected = {str(row["id"]) for row in devices if row.get("floor_number") == sheet["floor_number"]
                    and lighting_plan_device_kind(str(row.get("device_type"))) is not None}
        actual = [data(entity)["device_id"] for entity in symbol_parts(document.modelspace())
                  if entity.dxftype() == "CIRCLE"
                  and data(entity).get("cad_sheet_id") == sheet["sheet_id"]
                  and {"RCP_LIGHT", "RCP_SWITCH"}.intersection(markers(entity))]
        assert expected and set(actual) == expected and len(actual) == len(expected), (sheet["sheet_id"], expected, actual)
