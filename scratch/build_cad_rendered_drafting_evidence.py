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


_PACKAGE_PATTERNS = {
    "canonical": "PT-CAD-QC-001_FLR-PLAN-DXF_*.zip",
    "A": "PT-P28H-A_FLR-PLAN-DXF_*.zip",
    "B": "PT-P28H-B_FLR-PLAN-DXF_*.zip",
    "C": "PT-P28H-C_FLR-PLAN-DXF_*.zip",
}


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    package_source = parser.add_mutually_exclusive_group(required=True)
    package_source.add_argument("--package-zip", type=Path)
    package_source.add_argument("--package-dir", type=Path)
    parser.add_argument("--native-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def _resolve_package_paths(args: argparse.Namespace) -> dict[str, Path]:
    if args.package_zip is not None:
        return {"canonical": args.package_zip}

    package_paths: dict[str, Path] = {}
    for scenario, pattern in _PACKAGE_PATTERNS.items():
        matches = sorted(args.package_dir.rglob(pattern))
        if len(matches) != 1:
            raise ValueError(
                f"Expected exactly one {scenario} package matching {pattern}, "
                f"found {len(matches)}"
            )
        package_paths[scenario] = matches[0]
    return package_paths


def _native_package(
    native_verdict: dict[str, Any],
    scenario: str,
    package_path: Path,
) -> dict[str, Any]:
    matches = [
        row
        for row in native_verdict.get("packages", [])
        if row.get("scenario") == scenario
        and row.get("source_zip", {}).get("filename") == package_path.name
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Native verdict does not bind exactly one {scenario} proof to "
            f"{package_path.name}"
        )
    return matches[0]


def _rendered_images(
    package_proof: dict[str, Any],
    native_dir: Path,
) -> tuple[dict[str, bytes], dict[str, dict[str, Any]]]:
    images: dict[str, bytes] = {}
    artifacts: dict[str, dict[str, Any]] = {}
    for discipline in package_proof.get("disciplines", []):
        file_name = str(discipline.get("dxf_file") or "")
        for image_row in discipline.get("rendered_layout_images", []):
            sheet_id = str(image_row.get("sheet_id") or "")
            filename = str(image_row.get("filename") or "")
            if not file_name or not sheet_id or not filename:
                raise ValueError("Native rendered image row lacks DXF, sheet, or filename")
            image_bytes = (native_dir / filename).read_bytes()
            if _sha256(image_bytes) != image_row.get("sha256"):
                raise ValueError(f"Native rendered image SHA-256 mismatch: {filename}")
            key = rendered_image_key(file_name, sheet_id)
            if key in images:
                raise ValueError(f"Duplicate native rendered sheet evidence: {key}")
            images[key] = image_bytes
            artifacts[key] = {
                "filename": filename,
                "sha256": _sha256(image_bytes),
                "byte_size": len(image_bytes),
                "sheet_id": sheet_id,
                "dxf_file": file_name,
            }
    return images, artifacts


def main() -> int:
    args = _parse_args()
    verdict_path = args.native_dir / "native-autocad-verdict.json"
    native_verdict: dict[str, Any] = json.loads(verdict_path.read_text(encoding="utf-8-sig"))
    if native_verdict.get("verdict") != "PASS":
        raise ValueError("Native AutoCAD verdict must pass before drafting evaluation")
    package_paths = _resolve_package_paths(args)
    scenario_reports: list[dict[str, Any]] = []
    package_lineage: list[dict[str, Any]] = []
    all_sheets: list[dict[str, Any]] = []
    all_errors: list[str] = []
    all_artifacts: dict[str, dict[str, Any]] = {}

    for scenario, package_path in package_paths.items():
        package_bytes = package_path.read_bytes()
        package_sha256 = _sha256(package_bytes)
        package_proof = _native_package(native_verdict, scenario, package_path)
        if package_proof.get("source_zip", {}).get("sha256") != package_sha256:
            raise ValueError(
                f"Native verdict and {scenario} CAD package ZIP SHA-256 differ"
            )

        with zipfile.ZipFile(package_path) as archive:
            bundle = {name: archive.read(name) for name in archive.namelist()}
        manifest = json.loads(bundle["manifest.json"])
        rendered_images, rendered_artifacts = _rendered_images(
            package_proof,
            args.native_dir,
        )
        scenario_report = build_rendered_cad_drafting_report(
            manifest,
            bundle,
            rendered_images,
        )
        scenario_report["scenario"] = scenario
        scenario_reports.append(scenario_report)
        all_errors.extend(
            f"{scenario}: {error}" for error in scenario_report["errors"]
        )
        all_sheets.extend(
            {**sheet, "scenario": scenario} for sheet in scenario_report["sheets"]
        )
        all_artifacts[f"{scenario}:source_zip"] = {
            "filename": package_path.name,
            "sha256": package_sha256,
            "byte_size": len(package_bytes),
        }
        all_artifacts.update(
            {
                f"{scenario}:{key}": value
                for key, value in rendered_artifacts.items()
            }
        )
        package_lineage.append(
            {
                "scenario": scenario,
                "project_id": manifest.get("project_id"),
                "spec_id": manifest.get("spec_id"),
                "design_run_id": manifest.get("design_run_id"),
                "export_id": manifest.get("export_id"),
                "source_zip_sha256": package_sha256,
            }
        )

    canonical_lineage = next(
        row for row in package_lineage if row["scenario"] == "canonical"
    )
    minimum_sheet_score = min(
        (float(sheet["score"]) for sheet in all_sheets),
        default=0.0,
    )
    minimum_category_score = min(
        (
            float(score)
            for sheet in all_sheets
            for score in sheet["category_scores"].values()
        ),
        default=0.0,
    )
    report = {
        "schema": "scaffold.cad_rendered_drafting_gate/2",
        "verdict": "PASS" if not all_errors else "FAIL",
        "minimum_sheet_score": minimum_sheet_score,
        "minimum_category_score": minimum_category_score,
        "required_minimum": 80.0,
        "expected_sheet_count": sum(
            int(row["expected_sheet_count"]) for row in scenario_reports
        ),
        "evaluated_sheet_count": len(all_sheets),
        "required_scenarios": list(package_paths),
        "scenario_reports": scenario_reports,
        "sheets": all_sheets,
        "errors": all_errors,
    }
    report["oracle"] = "cad-rendered-drafting-verdict"
    report["commit_sha"] = native_verdict.get("commit_sha")
    report["github_run_id"] = native_verdict.get("github_run_id")
    report["gateway_url"] = native_verdict.get("gateway_url")
    report["timestamp_utc"] = datetime.now(timezone.utc).isoformat()
    report["lineage"] = {
        **{key: canonical_lineage[key] for key in (
            "project_id",
            "spec_id",
            "design_run_id",
            "export_id",
            "source_zip_sha256",
        )},
        "packages": package_lineage,
        "native_verdict_sha256": _sha256(verdict_path.read_bytes()),
    }
    report["assertions"] = [
        {
            "name": (
                f"cad-rendered-drafting.{sheet['scenario']}."
                f"{sheet['file_name']}.{sheet['sheet_id']}"
            ),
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
    report["artifacts"] = all_artifacts
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
