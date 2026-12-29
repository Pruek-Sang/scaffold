"""Final ZIP inventory checks independent of Windows and the DWG license."""
import hashlib
import json
import sys
import time
from types import SimpleNamespace

import pytest

from app.services.generators import native_cad
from app.services.generators.cad_archive_integrity import (
    MANIFEST_SCHEMA,
    check_archive_inventory,
)


def test_native_inventory_covers_companions_and_detects_tampering(monkeypatch):
    bundle = {"manifest.json": b"{}", "floor-1.dxf": b"example"}
    manifest = {"schema": MANIFEST_SCHEMA}
    companions = {"native/floor-1.dwg": b"fixture", "native/trace.json": b"[]"}
    monkeypatch.setenv("SCAFFOLD_NATIVE_DWG", "1")
    monkeypatch.setattr(native_cad, "_native_companions", lambda source: companions)
    native_cad.finalize_cad_inventory(bundle, manifest)
    saved = json.loads(bundle["manifest.json"])
    assert check_archive_inventory(saved, bundle)[2] == "COMPLETE_PAYLOAD_HASHES"
    for name in companions:
        altered = {**bundle, name: bundle[name] + b"!"}
        assert f"CAD_ARCHIVE_SHA256:{name}" in check_archive_inventory(saved, altered)[1]


def test_native_inventory_rejects_non_windows_worker_before_writing(monkeypatch):
    bundle = {"manifest.json": b"{}"}
    monkeypatch.setattr(native_cad, "os", SimpleNamespace(name="posix", getenv=lambda key: "1"))
    with pytest.raises(RuntimeError, match="Windows AutoCAD worker"):
        native_cad.finalize_cad_inventory(bundle, {"schema": MANIFEST_SCHEMA})
    assert bundle == {"manifest.json": b"{}"}


def test_disabled_native_export_uses_only_source_members(monkeypatch):
    monkeypatch.delenv("SCAFFOLD_NATIVE_DWG", raising=False)
    bundle = {"manifest.json": b"{}", "floor-1.dxf": b"example"}
    native_cad.finalize_cad_inventory(bundle, {"schema": MANIFEST_SCHEMA})
    assert set(bundle) == {"manifest.json", "floor-1.dxf"}
    assert check_archive_inventory(json.loads(bundle["manifest.json"]), bundle)[1] == []


def _facts(entities):
    return json.dumps({"entityCount": entities, "counts": {"Line": entities}, "layouts": ["A-101"], "blocks": [],
                       "layers": [{"name": "0"}], "extents": None, "readNotes": [], "skipped": {"count": 0}})


def test_cadcraft_adds_only_reopened_copies_and_names_the_rest(monkeypatch):
    def convert(folder, deadline, step, *names):
        if step == "convert":
            if names[0] == "E-ELECTRICAL.dxf":
                raise ValueError("convert failed with exit code 1")
            (folder / names[1]).write_bytes(b"AC1024" + (folder / names[0]).read_bytes())
            return ""
        return _facts(2 if names[0] == "P-SANITARY.dwg" else 3)

    monkeypatch.setenv("SCAFFOLD_NATIVE_DWG", "cadcraft")
    monkeypatch.setattr(native_cad, "_cadcraft", convert)
    model = json.dumps({"lineage": {"design_run_id": "run-1"}}).encode()
    source = {"manifest.json": b"{}", native_cad.MODEL_PATH: model, "A-ARCH.dxf": b"a",
              "E-ELECTRICAL.dxf": b"e", "P-SANITARY.dxf": b"p", "dxf/floor-1.dxf": b"f"}
    bundle = dict(source)
    native_cad.finalize_cad_inventory(bundle, {"schema": MANIFEST_SCHEMA})
    assert set(bundle) - set(source) == {"native/A-ARCH.dwg", "native/floor-1.dwg", "native/trace.json"}
    assert all(bundle[name] == body for name, body in source.items() if name != "manifest.json")
    trace = {row["file"]: row for row in json.loads(bundle["native/trace.json"])}
    assert {name: row["status"] for name, row in trace.items()} == {
        "A-ARCH": "REOPENED", "floor-1": "REOPENED", "E-ELECTRICAL": "NOT_INCLUDED", "P-SANITARY": "NOT_INCLUDED"}
    assert "entities" in trace["P-SANITARY"]["reason"] and trace["A-ARCH"]["run"] == "run-1"
    assert trace["A-ARCH"]["dwg_sha256"] == hashlib.sha256(bundle["native/A-ARCH.dwg"]).hexdigest()
    assert check_archive_inventory(json.loads(bundle["manifest.json"]), bundle)[1] == []


def test_the_converter_process_receives_no_server_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("SCAFFOLD_CADCRAFT_CLI", sys.executable)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:hidden@example.invalid/db")
    soon = time.monotonic() + 60
    shown = native_cad._cadcraft(tmp_path, soon, "-c", "import json, os; print(json.dumps(dict(os.environ)))")
    assert "hidden" not in shown and "DATABASE_URL" not in shown
    with pytest.raises(ValueError, match="no conversion time left"):
        native_cad._cadcraft(tmp_path, time.monotonic() - 1, "info")
