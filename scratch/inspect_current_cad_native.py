"""Read the bounded current canonical probe, not a full live acceptance run."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from app.services.generators.cad_native_scale_proof import build_native_scale_report
from app.services.generators.sanitary_schedule_native_proof import build_native_sanitary_schedule_report
from app.services.generators.electrical_panel_native_proof import build_native_panel_numeric_report
from app.services.generators.cad_rendered_drafting_gate import build_rendered_cad_drafting_report, rendered_image_key
from app.services.generators.cad_font_readback import cad_font_profile_required, verify_cad_font_package


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--package-zip", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.output.exists():
        raise ValueError("Preserve earlier receipts; choose a fresh output")
    receipt = json.loads((root / "local-native-probe.json").read_text(encoding="utf-8-sig"))
    if receipt.get("scope") not in {"LOCAL_ONLY_CANONICAL_FIXTURE", "LOCAL_ONLY_SOURCE_JOINERY_FIXTURE",
                                   "LOCAL_ONLY_FROZEN_API_SOURCE_REPLAY", "LOCAL_ONLY_API_DB_DOWNLOAD",
                                   "LOCAL_ONLY_REGRESSION_SOURCE_REPLAY"}:
        raise ValueError("Unsupported local diagnostic scope; not live acceptance")
    package = args.package_zip.read_bytes()
    if hashlib.sha256(package).hexdigest() != receipt["source_zip_sha256"]:
        raise ValueError("Native probe source ZIP differs")
    with zipfile.ZipFile(args.package_zip) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Duplicate ZIP members")
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    if cad_font_profile_required(manifest.get("cad_package_contract"), bundle):
        verify_cad_font_package(package)
    if receipt["scope"] == "LOCAL_ONLY_API_DB_DOWNLOAD":
        for key in ("project_id", "spec_id", "design_run_id", "export_id"):
            if not receipt.get(key) or receipt[key] != manifest.get(key):
                raise ValueError(f"Native API source lineage mismatch: {key}")
    rows = receipt["native_operations"]
    required = manifest["cad_package_contract"]["discipline_files"]
    if len(rows) != len(required) or {row["dxf_file"] for row in rows} != {row["file_name"] for row in required}:
        raise ValueError("Native probe is incomplete for manifest discipline inventory")

    def bound(relative: str, sha: str) -> bytes:
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Artifact path outside probe root")
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != sha:
            raise ValueError(f"Native artifact hash mismatch: {relative}")
        return body

    images, scales, schedules, panels = {}, [], [], []
    for row in rows:
        name, native, plot = row["dxf_file"], row["native"], row["plot"]
        contract = next(item for item in required if item["file_name"] == name)
        if native["source_dxf_sha256"] != contract["sha256"]:
            raise ValueError("Manifest source differs from native input")
        dxf = bound(f"source/{name}", native["source_dxf_sha256"])
        if bundle[name] != dxf:
            raise ValueError("Extracted native source differs from exact ZIP member")
        if plot["plot_input_sha256"] != native["output_dwg_sha256"]:
            raise ValueError("Plot is not bound to reopened DWG")
        bound(native["output_dwg"], native["output_dwg_sha256"])
        pdf = bound(plot["pdf_file"], plot["pdf_sha256"])
        bundle[name] = dxf
        for image in plot["rendered_layout_images"]:
            images[rendered_image_key(name, image["sheet_id"])] = bound(image["filename"], image["sha256"])
        scales.append({"dxf_file": name, **build_native_scale_report(dxf, pdf, contract["sheets"])})
        sheet_ids = [sheet["sheet_id"] for sheet in contract["sheets"]]
        if any(sheet.startswith(("P-601", "P-602")) for sheet in sheet_ids):
            schedules.append({"dxf_file": name, **build_native_sanitary_schedule_report(dxf, pdf, sheet_ids)})
        if any(sheet.startswith("E-602") for sheet in sheet_ids):
            panels.append({"dxf_file": name, **build_native_panel_numeric_report(dxf, pdf, sheet_ids)})
    drafting = build_rendered_cad_drafting_report(manifest, bundle, images)
    result = {"scope": receipt["scope"], "source_zip_sha256": receipt["source_zip_sha256"],
              "native_probe_sha256": hashlib.sha256((root / "local-native-probe.json").read_bytes()).hexdigest(),
              "drafting": drafting, "scale_reports": scales, "native_sanitary_schedule_cells": schedules,
              "native_panel_numeric_cells": panels,
              "verdict": "PASS" if drafting["verdict"] == "PASS" and all(r["verdict"] == "PASS" for r in [*scales, *schedules, *panels]) else "FAIL"}
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"verdict": result["verdict"], "sheets": len(drafting["sheets"]),
                      "drafting_errors": drafting["errors"],
                      "scale_errors": [error for row in scales for error in row["errors"]],
                      "schedule_errors": [error for row in schedules for error in row["errors"]],
                      "panel_errors": [error for row in panels for error in row["errors"]]}))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
