"""Build the Phase 28I drafting verdict from native AutoCAD render evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.generators.cad_rendered_drafting_gate import (
    build_rendered_cad_drafting_report,
    rendered_image_key,
)


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package-zip", type=Path, required=True)
    parser.add_argument("--native-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    package_bytes = args.package_zip.read_bytes()
    verdict_path = args.native_dir / "native-autocad-verdict.json"
    native_verdict: dict[str, Any] = json.loads(verdict_path.read_text(encoding="utf-8-sig"))
    if native_verdict.get("verdict") != "PASS":
        raise ValueError("Native AutoCAD verdict must pass before drafting evaluation")
    if native_verdict.get("source_zip_sha256") != _sha256(package_bytes):
        raise ValueError("Native verdict and CAD package ZIP SHA-256 differ")

    with zipfile.ZipFile(args.package_zip) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])

    canonical = next(
        (
            package
            for package in native_verdict.get("packages", [])
            if package.get("scenario") == "canonical"
        ),
        None,
    )
    if canonical is None:
        raise ValueError("Native verdict has no canonical package proof")

    rendered_images: dict[str, bytes] = {}
    rendered_artifacts: dict[str, dict[str, Any]] = {}
    for discipline in canonical.get("disciplines", []):
        file_name = str(discipline.get("dxf_file") or "")
        for image_row in discipline.get("rendered_layout_images", []):
            sheet_id = str(image_row.get("sheet_id") or "")
            filename = str(image_row.get("filename") or "")
            if not file_name or not sheet_id or not filename:
                raise ValueError("Native rendered image row lacks DXF, sheet, or filename")
            image_bytes = (args.native_dir / filename).read_bytes()
            if _sha256(image_bytes) != image_row.get("sha256"):
                raise ValueError(f"Native rendered image SHA-256 mismatch: {filename}")
            key = rendered_image_key(file_name, sheet_id)
            if key in rendered_images:
                raise ValueError(f"Duplicate native rendered sheet evidence: {key}")
            rendered_images[key] = image_bytes
            rendered_artifacts[key] = {
                "filename": filename,
                "sha256": _sha256(image_bytes),
                "byte_size": len(image_bytes),
                "sheet_id": sheet_id,
                "dxf_file": file_name,
            }

    report = build_rendered_cad_drafting_report(manifest, bundle, rendered_images)
    report["oracle"] = "cad-rendered-drafting-verdict"
    report["commit_sha"] = native_verdict.get("commit_sha")
    report["github_run_id"] = native_verdict.get("github_run_id")
    report["gateway_url"] = native_verdict.get("gateway_url")
    report["timestamp_utc"] = datetime.now(timezone.utc).isoformat()
    report["lineage"] = {
        "project_id": manifest.get("project_id"),
        "spec_id": manifest.get("spec_id"),
        "design_run_id": manifest.get("design_run_id"),
        "export_id": manifest.get("export_id"),
        "source_zip_sha256": _sha256(package_bytes),
        "native_verdict_sha256": _sha256(verdict_path.read_bytes()),
    }
    report["assertions"] = [
        {
            "name": f"cad-rendered-drafting.{sheet['file_name']}.{sheet['sheet_id']}",
            "passed": sheet["verdict"] == "PASS",
            "expected": "sheet and every category >= 80",
            "actual": {
                "score": sheet["score"],
                "category_scores": sheet["category_scores"],
            },
        }
        for sheet in report["sheets"]
    ]
    report["failure_reasons"] = list(report["errors"])
    report["artifacts"] = {
        "source_zip": {
            "filename": args.package_zip.name,
            "sha256": _sha256(package_bytes),
            "byte_size": len(package_bytes),
        },
        **rendered_artifacts,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
