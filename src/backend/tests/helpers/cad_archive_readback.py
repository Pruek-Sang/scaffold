"""Independent SHA/size readback, not the producer's inventory builder."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any
import zipfile


def read_bundle(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(BytesIO(content)) as archive:
        assert len(archive.namelist()) == len(set(archive.namelist())), "CAD_ARCHIVE_DUPLICATE"
        return {name: archive.read(name) for name in archive.namelist()}


def assert_complete_inventory(content: bytes) -> None:
    bundle = read_bundle(content)
    manifest = json.loads(bundle["manifest.json"])
    assert manifest["schema"] == "scaffold.dxf.manifest/3", "CAD_ARCHIVE_CURRENT_SCHEMA_REQUIRED"
    inventory = manifest["archive_integrity"]
    assert inventory["schema"] == "scaffold.archive_integrity/1" and inventory["algorithm"] == "sha256"
    assert inventory["excluded"] == ["manifest.json"]
    assert inventory["manifest_exclusion"] == "Manifest self-hash is impossible; the outer export SHA-256 binds manifest bytes."
    rows = inventory["files"]
    assert len(rows) == len({row["path"] for row in rows}) == len(bundle) - 1
    assert {row["path"] for row in rows} == set(bundle) - {"manifest.json"}
    for row in rows:
        body = bundle[row["path"]]
        assert row["sha256"] == sha256(body).hexdigest(), row["path"]
        assert type(row["bytes"]) is int and row["bytes"] == len(body), row["path"]


def probe_frontend_archive(path: Path, context_path: Path) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[4]
    node = shutil.which("node")
    assert node is not None and path.is_file() and context_path.is_file(), "CAD_FRONTEND_CONSUMER_DEPENDENCIES_MISSING"
    before = sha256(path.read_bytes()).hexdigest()
    result = subprocess.run([node, str(root / "scratch/ci/probe_cad_preview.mjs"),
                             str(path.resolve()), str(context_path.resolve())], cwd=root,
                            capture_output=True, text=True, encoding="utf-8", check=False, timeout=120)
    path.with_suffix(".frontend-reader.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert sha256(path.read_bytes()).hexdigest() == before, "CAD_FRONTEND_CONSUMER_MUTATED_INPUT"
    return {"exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr,
            "sha256": before, "reader": "ACTUAL_INSTALLED_VITE_UI_READER_NOT_BROWSER_OR_CLOUD"}


def verify_frontend_archive_readback(path: Path, context_path: Path) -> dict[str, Any]:
    result = probe_frontend_archive(path, context_path)
    assert result["exit_code"] == 0, ("CAD_FRONTEND_CONSUMER_REJECTED_REAL_BYTES", result)
    record = json.loads(result["stdout"])
    assert record["verdict"] == "PASS"
    preview = record["preview"]
    bundle = read_bundle(path.read_bytes())
    manifest = json.loads(bundle["manifest.json"])
    context = json.loads(context_path.read_bytes())
    source = context.get("lineage", context)
    assert preview["sha256"] == result["sha256"] and preview["schema"] == manifest["schema"]
    assert preview["lineage"] == {key: source[key] for key in ("project_id", "spec_id", "design_run_id", "export_id")}
    expected_status = "complete_payload_hashes" if manifest["schema"] == "scaffold.dxf.manifest/3" else "legacy_partial_hashes"
    assert preview["archiveIntegrityStatus"] == expected_status
    actual = {row["fileName"]: row for row in preview["disciplines"]}
    expected = {row["file_name"]: row for row in manifest["cad_package_contract"]["discipline_files"]}
    assert actual.keys() == expected.keys() and len(actual) == len(preview["disciplines"])
    for name, row in expected.items():
        value = actual[name]
        assert value["sha256"] == sha256(bundle[name]).hexdigest() == row["sha256"]
        assert value["bytes"] == len(bundle[name]) == row["bytes"] and value["finalStatus"] == row["final_status"]
        sheets = {sheet["sheetId"]: sheet for sheet in value["sheets"]}
        assert sheets.keys() == {sheet["sheet_id"] for sheet in row["sheets"]}
        assert len(sheets) == len(value["sheets"]) == row["sheet_count"]
        for sheet in row["sheets"]:
            readback = sheets[sheet["sheet_id"]]
            for field, key in (("title", "drawing_title"), ("sourceStatus", "source_status"),
                               ("requestedScale", "requested_scale"), ("drawingScale", "display_scale"),
                               ("viewportScale", "viewport_scale"), ("viewportTwist", "viewport_twist_deg"),
                               ("gapCodes", "gap_codes")):
                assert readback[field] == sheet[key], ("CAD_FRONTEND_SHEET_SOURCE_MISMATCH", name, sheet["sheet_id"], field)
    return record
