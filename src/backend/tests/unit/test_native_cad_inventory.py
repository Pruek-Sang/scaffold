"""Final ZIP inventory checks independent of Windows and the DWG license."""
import json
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
