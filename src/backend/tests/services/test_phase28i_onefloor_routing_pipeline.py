"""Actual failed API snapshot through the real full generator; no mocked core."""

from dataclasses import asdict
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import uuid
import zipfile

import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.dxf_generator import DXFGenerator
from tests.helpers.report_power_export import verify_downloaded_power_sheets


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_onefloor_routing_20261021.zip"
FIXTURE_SHA = "1d008bc64dc83385a95fcdb76ffc32a4c5a74ebe0734e827d4150bbb95c39f35"


@pytest.mark.asyncio
async def test_actual_failed_onefloor_input_completes_all_cad_with_unchanged_sheet_budget(tmp_path):
    raw = FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == FIXTURE_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    provenance = json.loads(files["provenance.json"])
    assert provenance["scope"] == "BYTE_EXACT_REAL_API_INPUT_NOT_LIVE_ACCEPTANCE"
    for name, record in provenance["members"].items():
        assert hashlib.sha256(files[name]).hexdigest() == record["sha256"]
        assert len(files[name]) == record["bytes"]
    readback = json.loads(files["source-readback.json"])
    payload = json.loads(files["source-input.json"])
    assert hashlib.sha256(files["source-input.json"]).hexdigest() == readback["source_sha256"]
    assert payload["project_id"] == readback["project"]["id"]
    assert payload["spec_id"] == readback["source_spec_id"]
    assert payload["design_run_id"] == readback["run"]["id"]
    assert payload["calc_results"] == readback["calculations"]
    historical = json.loads(files["generate-response.json"])
    assert historical["status_code"] == 400
    assert "sheet_expansion_limit=3800000" in historical["body"]["detail"]["message"]
    assert "sheet_time_limit_seconds=64.0" in historical["body"]["detail"]["message"]
    source = GeneratorInput.from_dict(payload)
    normalized_expected = deepcopy(payload)
    assert "columns" not in normalized_expected["dxf_composition"]
    assert source.dxf_composition is not None and source.dxf_composition.columns == []
    normalized_expected["dxf_composition"]["columns"] = []
    for floor in normalized_expected["dxf_composition"]["floors"]:
        assert "floor_plate_source" not in floor
        floor["floor_plate_source"] = None
    assert json.loads(json.dumps(asdict(source), default=str)) == normalized_expected
    assert payload == json.loads(files["source-input.json"])
    assert source.export_id is None
    # Snapshot preceded API export-row allocation. This declared unit transport
    # stamp does not change engineering inputs or claim a live persisted export.
    source.export_id = uuid.uuid5(uuid.NAMESPACE_URL, "scaffold:local-frozen-cad-probe:" + readback["source_sha256"])
    before = asdict(source)
    result = await DXFGenerator().generate(source)
    assert asdict(source) == before, "ROUTING_SOURCE_MUTATION"
    assert result.file_format == "zip"
    (tmp_path / "actual-package.zip").write_bytes(result.content)
    truth = verify_cad_package_truth(result.content)
    assert truth["verdict"] == "PASS" and truth["errors"] == [], truth
    rows = verify_downloaded_power_sheets(result.content, source, str(source.export_id))
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        files = manifest["cad_package_contract"]["discipline_files"]
        assert {row["file_name"] for row in files} == {
            "A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf", "S-STRUCTURAL-PRELIM.dxf",
        }
        expected = {sheet["sheet_id"] for file in files for sheet in file["sheets"]
                    if sheet["model_kind"] == "power_plan"}
        for file in files:
            assert hashlib.sha256(archive.read(file["file_name"])).hexdigest() == file["sha256"]
    assert "E-201" in expected and {row["sheet_id"] for row in rows} == expected
    assert all(row["critical_failures"] == {} for row in rows), rows
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == FIXTURE_SHA
