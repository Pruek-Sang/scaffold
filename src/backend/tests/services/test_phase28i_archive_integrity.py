"""Final-byte CAD archive inventory, using an immutable actual API source."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from typing import Any
import uuid
import warnings
import zipfile

import pytest
import pytest_asyncio

from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.dxf_generator import DXFGenerator
from tests.helpers.cad_archive_readback import (
    assert_complete_inventory, probe_frontend_archive, read_bundle, verify_frontend_archive_readback,
)
from tests.semantic.test_future_document_quality import captured_pdf_source


@dataclass(frozen=True)
class ActualArchive:
    content: bytes
    path: Path
    context_path: Path


@pytest_asyncio.fixture(scope="module")
async def actual_archive(tmp_path_factory: pytest.TempPathFactory) -> ActualArchive:
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    raw = fixture.read_bytes()
    assert sha256(raw).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    source = captured_pdf_source(raw)
    # The actual capture predates export creation; this replay owns a new export.
    assert source.export_id is None
    source.export_id = uuid.uuid4()
    before = asdict(source)
    result = await DXFGenerator().generate(source)
    assert result.document_code == "FLR-PLAN-DXF" and result.file_format == "zip"
    assert result.file_size_bytes == len(result.content)
    assert asdict(source) == before and fixture.read_bytes() == raw
    directory = tmp_path_factory.mktemp("actual-cad-archive")
    path, context = directory / "CAD.zip", directory / "source-input.json"
    path.write_bytes(result.content)
    context.write_text(json.dumps(before, default=str), encoding="utf-8")
    return ActualArchive(result.content, path, context)


@pytest.fixture(scope="module")
def generated_archive(actual_archive: ActualArchive) -> bytes:
    return actual_archive.content


def with_test_inventory(content: bytes) -> tuple[dict[str, bytes], dict[str, Any]]:
    """Upgrade only metadata on real bytes to isolate consumer negative controls."""
    bundle = read_bundle(content)
    manifest = json.loads(bundle["manifest.json"])
    manifest["schema"] = "scaffold.dxf.manifest/3"
    manifest["archive_integrity"] = {
        "schema": "scaffold.archive_integrity/1", "algorithm": "sha256",
        "excluded": ["manifest.json"],
        "manifest_exclusion": "Manifest self-hash is impossible; the outer export SHA-256 binds manifest bytes.",
        "files": [{"path": name, "sha256": sha256(body).hexdigest(), "bytes": len(body)}
                  for name, body in sorted(bundle.items()) if name != "manifest.json"],
    }
    return bundle, manifest


def package(bundle: dict[str, bytes], manifest: dict[str, Any], *, duplicate: str | None = None) -> bytes:
    output = BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in bundle.items():
            archive.writestr(name, json.dumps(manifest).encode() if name == "manifest.json" else body)
        if duplicate:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", UserWarning)
                archive.writestr(duplicate, bundle[duplicate])
            assert any("Duplicate name" in str(row.message) for row in caught)
    return output.getvalue()


def changed_json_bytes_same_size(content: bytes) -> bytes:
    changed = content.replace(b" ", b"\t", 1)
    assert changed != content and len(changed) == len(content)
    assert json.loads(changed) == json.loads(content), "Corruption control must not change source values"
    return changed


def test_current_cad_manifest_binds_every_final_payload(generated_archive: bytes) -> None:
    assert_complete_inventory(generated_archive)


def test_complete_archive_inventory_consumer_positive_control(generated_archive: bytes) -> None:
    bundle, manifest = with_test_inventory(generated_archive)
    content = package(bundle, manifest)
    assert_complete_inventory(content)
    report = verify_dxf_zip_quality(content)
    rows = [row for row in report["checks"] if row["check"] == "archive_integrity"]
    assert len(rows) == 1 and rows[0]["pass"] is True, ("CAD_ARCHIVE_CONSUMER_MISSING", report["errors"])
    assert rows[0]["payload_count"] == len(bundle) - 1
    assert report["archive_integrity_status"] == "COMPLETE_PAYLOAD_HASHES"


@pytest.mark.parametrize("mutation", ["changed", "missing", "extra", "bad_size", "bad_hash",
                                     "removed_inventory", "unlisted_entry", "duplicate_row"])
def test_consumer_rejects_real_payload_inventory_corruption(generated_archive: bytes, mutation: str) -> None:
    bundle, manifest = with_test_inventory(generated_archive)
    target = "cross-artifact-trace.json"
    row = next(item for item in manifest["archive_integrity"]["files"] if item["path"] == target)
    if mutation == "changed":
        bundle[target] = changed_json_bytes_same_size(bundle[target])
    elif mutation == "missing":
        del bundle[target]
    elif mutation == "extra":
        bundle["unlisted.txt"] = b"Unlisted payload"
    elif mutation == "bad_size":
        row["bytes"] += 1
    elif mutation == "bad_hash":
        row["sha256"] = "0" * 64
    elif mutation == "removed_inventory":
        del manifest["archive_integrity"]
    elif mutation == "unlisted_entry":
        manifest["archive_integrity"]["files"].remove(row)
    else:
        manifest["archive_integrity"]["files"].append(dict(row))
    report = verify_dxf_zip_quality(package(bundle, manifest))
    rows = [item for item in report["checks"] if item["check"] == "archive_integrity"]
    assert len(rows) == 1 and rows[0]["pass"] is False, ("CAD_ARCHIVE_CORRUPTION_NOT_DETECTED", mutation, report["errors"])
    assert report["verdict"] == "FAIL" and report["archive_integrity_status"] == "FAIL"
    assert any("CAD_ARCHIVE_" in error for error in report["errors"])
    required = {"changed": "CAD_ARCHIVE_SHA256", "missing": "CAD_ARCHIVE_MISSING_PAYLOAD",
                "extra": "CAD_ARCHIVE_UNLISTED_PAYLOAD", "bad_size": "CAD_ARCHIVE_SIZE",
                "bad_hash": "CAD_ARCHIVE_SHA256", "removed_inventory": "CAD_ARCHIVE_INVENTORY_MISSING",
                "unlisted_entry": "CAD_ARCHIVE_UNLISTED_PAYLOAD", "duplicate_row": "CAD_ARCHIVE_DUPLICATE_INVENTORY"}
    assert any(required[mutation] in error for error in report["errors"]), (mutation, report["errors"])


@pytest.mark.parametrize("path", ["../trace.json", "/trace.json", "C:/trace.json", "a\\trace.json"])
def test_consumer_rejects_unsafe_archive_paths(generated_archive: bytes, path: str) -> None:
    bundle, manifest = with_test_inventory(generated_archive)
    bundle[path] = b"unsafe path"
    manifest["archive_integrity"]["files"].append({"path": path, "sha256": sha256(bundle[path]).hexdigest(), "bytes": len(bundle[path])})
    report = verify_dxf_zip_quality(package(bundle, manifest))
    assert report["verdict"] == "FAIL" and any("CAD_ARCHIVE_UNSAFE_PATH" in e for e in report["errors"])


def test_consumer_rejects_duplicate_zip_members(generated_archive: bytes) -> None:
    bundle, manifest = with_test_inventory(generated_archive)
    report = verify_dxf_zip_quality(package(bundle, manifest, duplicate="cross-artifact-trace.json"))
    assert report["verdict"] == "FAIL" and any("CAD_ARCHIVE_DUPLICATE_MEMBER" in e for e in report["errors"])


def test_consumer_rejects_unknown_manifest_version(generated_archive: bytes) -> None:
    bundle, manifest = with_test_inventory(generated_archive)
    manifest["schema"] = "scaffold.dxf.manifest/999"
    report = verify_dxf_zip_quality(package(bundle, manifest))
    schema, = [row for row in report["checks"] if row["check"] == "manifest_schema"]
    assert schema["pass"] is False and report["verdict"] == "FAIL"


def test_legacy_v2_is_not_labeled_complete_archive_integrity(generated_archive: bytes) -> None:
    bundle = read_bundle(generated_archive)
    manifest = json.loads(bundle["manifest.json"])
    manifest["schema"] = "scaffold.dxf.manifest/2"
    manifest.pop("archive_integrity", None)
    report = verify_dxf_zip_quality(package(bundle, manifest))
    schema, = [row for row in report["checks"] if row["check"] == "manifest_schema"]
    assert schema["pass"] is True
    assert report["archive_integrity_status"] == "LEGACY_PARTIAL_HASHES"
    assert not any(row["check"] == "archive_integrity" and row["pass"] for row in report["checks"])


@pytest.mark.parametrize("legacy", [False, True])
def test_actual_frontend_reader_accepts_current_and_legacy_bytes(actual_archive: ActualArchive, tmp_path: Path, legacy: bool) -> None:
    path = actual_archive.path
    if legacy:
        bundle = read_bundle(actual_archive.content)
        manifest = json.loads(bundle["manifest.json"])
        manifest["schema"] = "scaffold.dxf.manifest/2"
        manifest.pop("archive_integrity")
        path = tmp_path / "legacy-v2.zip"
        path.write_bytes(package(bundle, manifest))
    verify_frontend_archive_readback(path, actual_archive.context_path)


@pytest.mark.parametrize("mutation,expected_error", [
    ("changed", "SHA-256 mismatch: cross-artifact-trace.json"),
    ("missing", "CAD_ARCHIVE_MISSING_PAYLOAD"), ("extra", "CAD_ARCHIVE_UNLISTED_PAYLOAD"),
    ("inventory", "archive_integrity must be an object"), ("duplicate", "CAD_ARCHIVE_DUPLICATE_MEMBER"),
    ("unsafe", "CAD_ARCHIVE_UNSAFE_PATH"), ("version", "Unsupported manifest schema"),
])
def test_actual_frontend_reader_rejects_corrupt_payloads(actual_archive: ActualArchive, tmp_path: Path,
                                                        mutation: str, expected_error: str) -> None:
    bundle, manifest = with_test_inventory(actual_archive.content)
    target = "cross-artifact-trace.json"
    if mutation == "changed":
        bundle[target] = changed_json_bytes_same_size(bundle[target])
    elif mutation == "missing":
        del bundle[target]
    elif mutation == "extra":
        bundle["unlisted.txt"] = b"unexpected"
    elif mutation == "inventory":
        del manifest["archive_integrity"]
    elif mutation == "unsafe":
        bundle["../unsafe.txt"] = b"unsafe"
    elif mutation == "version":
        manifest["schema"] = "scaffold.dxf.manifest/999"
    path = tmp_path / "corrupt.zip"
    path.write_bytes(package(bundle, manifest, duplicate=target if mutation == "duplicate" else None))
    result = probe_frontend_archive(path, actual_archive.context_path)
    assert result["exit_code"] != 0 and expected_error in result["stderr"], result
