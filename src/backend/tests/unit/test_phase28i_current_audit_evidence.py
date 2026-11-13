"""Current audit receipts must describe real bytes, not static capability claims."""
from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import zipfile

import ezdxf
import pytest


ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def current_audit(tmp_path_factory):
    owner = runpy.run_path(str(ROOT / "scratch/cad_quality_current_state_audit.py"))
    path = tmp_path_factory.mktemp("actual-audit-package") / "package.zip"
    probe = owner["run_probe"](set(), package_path=path)
    probe["test_saved_package_path"] = str(path)
    return owner, probe


def row_for(owner, probe, requirement):
    return next(row for row in owner["make_matrix"](probe) if row["Requirement"] == requirement)


def test_actual_probe_retains_independent_font_quality_truth_and_byte_identity(current_audit):
    _, probe = current_audit
    observed = probe.get("readback", {})
    assert observed.get("scope") == "LOCAL_DECLARED_PROBE_NOT_API_OR_CLOUD", observed
    assert re.fullmatch(r"[0-9a-f]{64}", observed.get("package_sha256", "")), observed
    assert observed["dxf_sha256"] == {item["label"]: item["sha256"] for item in probe["dxf_files"]}
    assert observed["font"]["profile_id"] == "sarabun-regular-1.000"
    assert observed["quality"]["verdict"] == "FAIL", observed
    assert observed["quality"]["local_verdict"] == "FAIL", observed
    assert observed["truth"]["verdict"] == "PASS", observed
    assert observed["truth"]["errors"] == []
    content = Path(probe["test_saved_package_path"]).read_bytes()
    assert observed["package_sha256"] == observed["truth"]["package_sha256"] == hashlib.sha256(content).hexdigest()
    assert probe["generation"]["probe_scenario"]["not_live_product_data"] is True


def test_actual_independent_quality_failure_is_reported_not_parser_absence(current_audit):
    owner, probe = current_audit
    row = row_for(owner, probe, "Verdict gate fail-closed")
    assert "verify_dxf_zip_quality" in row["Code exists"], row
    assert "FAIL" in row["Parser test exists"] and "ELEV-SOUTH" in row["Parser test exists"], row
    assert row["Status"] == "LOCAL_ONLY", row
    exit_code = owner.get("audit_exit_code")
    assert callable(exit_code), "Audit CLI has no explicit evidence verdict/exit-code policy"
    assert exit_code(probe, owner["make_matrix"](probe)) == 1


def test_scale_bar_evidence_is_actual_metrology_not_aggregate_entity_count(current_audit):
    owner, probe = current_audit
    row = row_for(owner, probe, "Scale bar matches")
    assert "paperspace_scale_bar" in row["Parser test exists"], row
    assert "presence only" not in row["Parser test exists"], row
    assert row["Status"] == "LOCAL_ONLY", row


@pytest.mark.parametrize("requirement", ["A6 section markers", "A7 roof geometry", "X3 setback compliance"])
def test_missing_declared_source_does_not_mean_missing_implementation(current_audit, requirement):
    owner, probe = current_audit
    row = row_for(owner, probe, requirement)
    assert row["Status"] == "NEEDS_DATA", row
    assert "Yes:" in row["Code exists"], row
    assert "source" in row["Parser test exists"].lower(), row


@pytest.mark.parametrize("requirement", ["PDF<->DXF scale match", "PDF<->DXF dim agree", "No mojibake (PDF)"])
def test_no_pdf_execution_proof_is_inferred_from_test_function_name(current_audit, requirement):
    owner, probe = current_audit
    row = row_for(owner, probe, requirement)
    assert row["Status"] == "NEEDS_DATA", row
    assert "no paired pdf" in row["Parser test exists"].lower(), row


def test_all_25_rows_reference_current_contract_and_no_unbound_live_claim(current_audit):
    owner, probe = current_audit
    matrix = owner["make_matrix"](probe)
    source = ROOT / "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md"
    expected = {int(match[1]): number for number, text in enumerate(source.read_text(encoding="utf-8").splitlines(), 1)
                if (match := re.match(r"\| (\d+) \|", text))}
    assert len(matrix) == len(expected) == 25
    for index, row in enumerate(matrix, 1):
        assert row["Doc row"] == f"src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md:{expected[index]}", row
        assert row["Live/post-deploy proof exists"].startswith("NOT_EXECUTED:"), row
        assert row["Status"] != "PASS_WITH_EVIDENCE", row


def test_wrong_actual_units_cannot_retain_static_shallow_pass(current_audit):
    owner, original = current_audit
    probe = deepcopy(original)
    name = probe["manifest"]["floors"][0]["dxf_file"]
    with zipfile.ZipFile(probe["test_saved_package_path"]) as archive:
        document = ezdxf.read(io.StringIO(archive.read(name).decode("utf-8")))
    document.header["$INSUNITS"] = 6
    stream = io.StringIO()
    document.write(stream)
    replacement = owner["analyze_dxf_bytes"](stream.getvalue().encode("utf-8"), name, set())
    assert replacement["insunits"] == 6
    probe["dxf_files"] = [replacement if item["label"] == name else item for item in probe["dxf_files"]]
    row = row_for(owner, probe, "AC1024 / mm")
    assert row["Status"] == "FAIL_CONTRACT", row
    assert name in row["Parser test exists"], row


def test_actual_saved_bytes_have_the_reported_independent_verdicts(current_audit):
    from app.services.generators.cad_font_readback import verify_cad_font_package
    from app.services.generators.cad_quality import verify_dxf_zip_quality
    from app.services.generators.cad_truth_gate import verify_cad_package_truth

    _, probe = current_audit
    content = Path(probe["test_saved_package_path"]).read_bytes()
    assert probe["readback"]["font"] == verify_cad_font_package(content)
    expected_quality = deepcopy(probe["readback"]["quality"])
    observed_quality = verify_dxf_zip_quality(content)
    # Only the verifier's execution timestamp may differ on identical bytes.
    for receipt in (expected_quality, observed_quality):
        timestamp = datetime.fromisoformat(receipt["cross_artifact"].pop("timestamp"))
        assert timestamp.utcoffset() == timedelta(0)
    assert expected_quality == observed_quality
    assert probe["readback"]["truth"] == verify_cad_package_truth(content)
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        composition = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))["composition"]
    for key in ("floors", "devices", "fixtures", "routes", "riser_zones", "section_lines"):
        assert probe["readback"]["source_coverage"][key] == len(composition.get(key) or [])
    for key in ("roof", "site_boundary"):
        assert probe["readback"]["source_coverage"][key] is bool(composition.get(key))


def test_empty_floor_list_is_not_contiguous_floor_proof(current_audit):
    owner, original = current_audit
    probe = deepcopy(original)
    probe["manifest"]["floors"] = []
    row = row_for(owner, probe, "Floor 1..N contiguous")
    assert row["Status"] == "FAIL_CONTRACT", row


def test_missing_independent_readback_is_unverified_not_implementation_absence(current_audit):
    owner, original = current_audit
    probe = deepcopy(original)
    probe.pop("readback", None)
    for requirement in ("Scale bar matches", "Dim value within tolerance", "Verdict gate fail-closed"):
        row = row_for(owner, probe, requirement)
        assert row["Status"] == "NEEDS_TEST_PROMOTION", row


def test_changed_dxf_analysis_cannot_reuse_original_package_measurements(current_audit):
    owner, original = current_audit
    probe = deepcopy(original)
    probe["dxf_files"][0]["sha256"] = "0" * 64
    row = row_for(owner, probe, "Scale bar matches")
    assert row["Status"] == "FAIL_CONTRACT", row
    assert "READBACK_BINDING" in row["Parser test exists"], row
