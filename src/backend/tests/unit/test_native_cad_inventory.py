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


@pytest.mark.parametrize("name, height, angle", [("A", 150, 0), ("3", 250, 90), ("12", 375, 135)])
def test_grid_axis_uses_stable_baseline_after_transform_and_paper_sizing(name, height, angle):
    import io
    import math

    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    from ezdxf.math import Matrix44

    from app.services.generators.dxf_instance_attributes import add_grid_label, center_grid_axis

    doc = ezdxf.new("R2010")
    doc.blocks.new("SC_A_GRID_HEAD").add_circle((0, 0), 120)
    head = doc.modelspace().add_blockref("SC_A_GRID_HEAD", (2075, 14275), dxfattribs={"layer": "A-GRID"})
    add_grid_label(head, name)
    label = head.get_attrib("AXIS")
    assert label.get_align_enum() == TextEntityAlignment.CENTER
    assert label.dxf.align_point.y == pytest.approx(14275 - label.dxf.height / 2)
    head.transform(Matrix44.z_rotate(math.radians(angle)))
    label.dxf.height = height
    center_grid_axis(label, head.dxf.insert)
    center_grid_axis(label, head.dxf.insert)
    stream = io.StringIO()
    doc.write(stream)
    stream.seek(0)
    saved = next(iter(ezdxf.read(stream).modelspace().query("INSERT")))
    axis = saved.get_attrib("AXIS")
    assert axis.dxf.owner == saved.dxf.handle and axis.dxf.layer == saved.dxf.layer
    assert axis.dxf.text == name and axis.dxf.height == height and axis.dxf.rotation == 0
    assert axis.get_align_enum() == TextEntityAlignment.CENTER
    assert axis.dxf.align_point.x == pytest.approx(saved.dxf.insert.x)
    assert axis.dxf.align_point.y + height / 2 == pytest.approx(saved.dxf.insert.y)


def test_sheet_score_keeps_source_failures_separate_from_missing_ink():
    import ezdxf

    from app.services.generators.drawing_sheet_scorecard import _score_sheet

    doc = ezdxf.new("R2010")
    gap = doc.modelspace().add_text("Unrated drainage", dxfattribs={"layer": "A-ANNO"})
    gap.set_xdata("SCAFFOLD", [(1000, value) for value in (
        "ROOF_DRAINAGE_NEEDS_DATA", "sheet_layout=ROOF-PLAN", "source_status=derived_preliminary",
        "gap_code=ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT")])
    summary = {"layout_name": "ROOF-PLAN", "model_kind": "roof_plan", "source_status": "preliminary"}
    report = _score_sheet(doc, summary)
    assert report["semantic_presence_verdict"] == "FAIL"
    assert "unresolved_source_markers" in report["hard_failures"]
    assert report["source_gap_codes"] == ["ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"]
    trace = next(item for item in report["criteria"] if item["name"] == "no_unresolved_source_markers")
    assert not trace["pass"]
    assert trace["evidence"]["source_gaps"] == [{
        "handle": gap.dxf.handle, "marker": "ROOF_DRAINAGE_NEEDS_DATA",
        "gap_code": "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"}]


@pytest.mark.parametrize("present", [False, True])
def test_readme_matches_delivered_files_even_when_conversion_is_incomplete(monkeypatch, present):
    bundle = {"manifest.json": b"{}", "floor-1.dxf": b"example", "README-CAD.txt": b""}
    companions = {"native/trace.json": b"[]"}
    if present:
        companions["native/floor-1.dwg"] = b"dwg"
    monkeypatch.setenv("SCAFFOLD_NATIVE_DWG", "cadcraft")
    monkeypatch.setattr(native_cad, "_cadcraft_companions", lambda source: companions)
    native_cad.finalize_cad_inventory(bundle, {"schema": MANIFEST_SCHEMA})
    note = bundle["README-CAD.txt"].decode("utf-8-sig")
    assert ("ชุดนี้ไม่มีไฟล์ .dwg" in note) is not present
    assert ("This package has no .dwg file." in note) is not present
    assert ("native" in note) is present
    assert check_archive_inventory(json.loads(bundle["manifest.json"]), bundle)[2] == "COMPLETE_PAYLOAD_HASHES"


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
