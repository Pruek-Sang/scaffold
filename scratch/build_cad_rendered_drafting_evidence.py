"""Build the Phase 28I drafting verdict from native AutoCAD render evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.services.generators.cad_rendered_drafting_gate import (
    build_presentation_isolation_report,
    build_rendered_cad_drafting_report,
    rendered_image_key,
)
from app.services.generators.electrical_panel_native_proof import build_native_panel_numeric_report
from app.services.generators.sanitary_schedule_native_proof import build_native_sanitary_schedule_report
from app.services.generators.cad_native_scale_proof import build_native_scale_report
from app.services.generators.cad_native_rcp_proof import build_native_rcp_report
from app.services.generators.cad_font_readback import cad_font_profile_required, verify_cad_font_package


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
    disciplines = package_proof.get("disciplines")
    if not isinstance(disciplines, list) or not disciplines:
        raise ValueError("Native plot proof requires discipline entries")
    seen: set[str] = set()
    for discipline in disciplines:
        if not isinstance(discipline, dict):
            raise ValueError("Native discipline entry must be an object")
        file_name = str(discipline.get("dxf_file") or "")
        if not file_name or file_name in seen:
            raise ValueError(f"Missing or duplicate native discipline: {file_name}")
        seen.add(file_name)
        dwg_name = discipline.get("output_dwg")
        if (not isinstance(dwg_name, str) or not dwg_name.endswith(".dwg")
                or discipline.get("native_plot_input") != dwg_name
                or discipline.get("native_plot_input_sha256") != discipline.get("output_dwg_sha256")
                or discipline.get("native_plot_input_byte_size") != discipline.get("output_dwg_byte_size")):
            raise ValueError(f"Native plot is not bound to the reopened DWG: {file_name}")
        for prefix, signature in (("output_dwg", b"AC10"), ("native_plot_pdf", b"%PDF-")):
            name = discipline.get(prefix)
            body = _read_native_artifact(native_dir, name, discipline.get(prefix + "_sha256"),
                                         discipline.get(prefix + "_byte_size"))
            if not body.startswith(signature):
                raise ValueError(f"Native artifact signature mismatch: {name}")
            artifacts[f"{file_name}:{prefix}"] = {
                "filename": name, "sha256": _sha256(body), "byte_size": len(body),
                "dxf_file": file_name,
            }
        image_rows = discipline.get("rendered_layout_images")
        count = discipline.get("contracted_layout_count")
        if (type(count) is not int or count < 1 or discipline.get("native_plot_page_count") != count
                or not isinstance(image_rows, list) or len(image_rows) != count):
            raise ValueError(f"Native plot layout inventory mismatch: {file_name}")
        for image_row in image_rows:
            if not isinstance(image_row, dict):
                raise ValueError(f"Malformed native image row: {file_name}")
            sheet_id = str(image_row.get("sheet_id") or "")
            filename = str(image_row.get("filename") or "")
            if not file_name or not sheet_id or not filename:
                raise ValueError("Native rendered image row lacks DXF, sheet, or filename")
            image_bytes = _read_native_artifact(native_dir, filename, image_row.get("sha256"),
                                                image_row.get("byte_size"))
            if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError(f"Native rendered image signature mismatch: {filename}")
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


def _read_native_artifact(native_dir: Path, filename: object, sha256: object, byte_size: object) -> bytes:
    if (not isinstance(filename, str) or not filename or "\\" in filename or ":" in filename
            or Path(filename).is_absolute() or ".." in Path(filename).parts):
        raise ValueError(f"Unsafe native artifact path: {filename!r}")
    path = (native_dir / filename).resolve()
    if not path.is_relative_to(native_dir.resolve()) or not path.is_file():
        raise ValueError(f"Native artifact missing or outside evidence directory: {filename}")
    body = path.read_bytes()
    if type(byte_size) is not int or byte_size <= 0 or len(body) != byte_size or _sha256(body) != sha256:
        raise ValueError(f"Native artifact SHA-256/size mismatch: {filename}")
    return body


def _native_panel_numeric_cells(
    package_proof: dict[str, Any], bundle: dict[str, bytes], native_dir: Path,
) -> list[dict[str, Any]]:
    return _native_schedule_cells(package_proof, bundle, native_dir, ("E-602",), build_native_panel_numeric_report)


def _native_sanitary_schedule_cells(
    package_proof: dict[str, Any], bundle: dict[str, bytes], native_dir: Path,
) -> list[dict[str, Any]]:
    return _native_schedule_cells(package_proof, bundle, native_dir, ("P-601", "P-602"), build_native_sanitary_schedule_report)


def _native_schedule_cells(
    package_proof: dict[str, Any], bundle: dict[str, bytes], native_dir: Path, prefixes: tuple[str, ...],
    reader: Callable[[bytes, bytes, list[str]], dict[str, Any]],
) -> list[dict[str, Any]]:
    reports = []
    for row in package_proof['disciplines']:
        sheet_ids = [image['sheet_id'] for image in row['rendered_layout_images']]
        if not any(sheet.startswith(prefixes) for sheet in sheet_ids):
            continue
        dxf_bytes = bundle[row['dxf_file']]
        if _sha256(dxf_bytes) != row['source_dxf_sha256']:
            raise ValueError('Native numeric-cell source DXF hash mismatch')
        pdf_bytes = _read_native_artifact(native_dir, row['native_plot_pdf'],
                                         row['native_plot_pdf_sha256'], row['native_plot_pdf_byte_size'])
        proof = reader(dxf_bytes, pdf_bytes, sheet_ids)
        reports.append({'dxf_file': row['dxf_file'], **proof})
    return reports


def _native_rcp_reports(
    package_proof: dict[str, Any], bundle: dict[str, bytes], native_dir: Path, manifest: dict[str, Any],
) -> list[dict[str, Any]]:
    reports = []
    contracts = manifest['cad_package_contract']['discipline_files']
    for row in package_proof['disciplines']:
        contract = next(item for item in contracts if item['file_name'] == row['dxf_file'])
        if not any(sheet['model_kind'] == 'lighting_rcp' for sheet in contract['sheets']):
            continue
        if [image['sheet_id'] for image in row['rendered_layout_images']] != [sheet['sheet_id'] for sheet in contract['sheets']]:
            raise ValueError('Native RCP rendered/source sheet inventory mismatch')
        dxf = bundle[row['dxf_file']]
        if _sha256(dxf) != row['source_dxf_sha256']:
            raise ValueError('Native RCP source DXF hash mismatch')
        pdf = _read_native_artifact(native_dir, row['native_plot_pdf'],
                                    row['native_plot_pdf_sha256'], row['native_plot_pdf_byte_size'])
        reports.append({'dxf_file': row['dxf_file'], **build_native_rcp_report(dxf, pdf, contract['sheets'])})
    return reports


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
        if cad_font_profile_required(manifest.get("cad_package_contract"), bundle):
            verify_cad_font_package(package_bytes)
        expected_files = {row["file_name"] for row in manifest["cad_package_contract"]["discipline_files"]}
        actual_files = [row.get("dxf_file") for row in package_proof.get("disciplines", [])]
        if len(actual_files) != len(expected_files) or set(actual_files) != expected_files:
            raise ValueError(f"Native {scenario} discipline inventory differs from delivered contract")
        for row in package_proof["disciplines"]:
            if _sha256(bundle[row["dxf_file"]]) != row.get("source_dxf_sha256"):
                raise ValueError(f"Native {scenario} source DXF hash mismatch: {row['dxf_file']}")
        rendered_images, rendered_artifacts = _rendered_images(
            package_proof,
            args.native_dir,
        )
        scenario_report = build_rendered_cad_drafting_report(
            manifest,
            bundle,
            rendered_images,
        )
        presentation_reports = [
            {"dxf_file": contract["file_name"], **build_presentation_isolation_report(
                bundle[contract["file_name"]], contract["sheets"])}
            for contract in manifest["cad_package_contract"]["discipline_files"]
        ]
        for proof in presentation_reports:
            scenario_report["errors"].extend(proof["errors"])
            if proof["verdict"] != "PASS":
                scenario_report["verdict"] = "FAIL"
        scenario_report["presentation_isolation"] = presentation_reports
        scale_reports = []
        for row in package_proof["disciplines"]:
            contract = next(item for item in manifest["cad_package_contract"]["discipline_files"]
                            if item["file_name"] == row["dxf_file"])
            pdf = _read_native_artifact(args.native_dir, row["native_plot_pdf"],
                                       row["native_plot_pdf_sha256"], row["native_plot_pdf_byte_size"])
            scale_proof = {"dxf_file": row["dxf_file"], **build_native_scale_report(
                bundle[row["dxf_file"]], pdf, contract["sheets"])}
            scale_reports.append(scale_proof)
            scenario_report["errors"].extend(scale_proof["errors"])
            if scale_proof["verdict"] != "PASS":
                scenario_report["verdict"] = "FAIL"
        scenario_report["native_scale_reports"] = scale_reports
        panel_reports = _native_panel_numeric_cells(package_proof, bundle, args.native_dir)
        for proof in panel_reports:
            scenario_report['errors'].extend(proof['errors'])
            if proof['verdict'] != 'PASS':
                scenario_report['verdict'] = 'FAIL'
        scenario_report['native_panel_numeric_cells'] = panel_reports
        sanitary_reports = _native_sanitary_schedule_cells(package_proof, bundle, args.native_dir)
        for proof in sanitary_reports:
            scenario_report["errors"].extend(proof["errors"])
            if proof["verdict"] != "PASS":
                scenario_report["verdict"] = "FAIL"
        scenario_report["native_sanitary_schedule_cells"] = sanitary_reports
        rcp_reports = _native_rcp_reports(package_proof, bundle, args.native_dir, manifest)
        for proof in rcp_reports:
            scenario_report['errors'].extend(json.dumps(error, sort_keys=True) for error in proof['errors'])
            if proof['verdict'] != 'PASS':
                scenario_report['verdict'] = 'FAIL'
        scenario_report['native_rcp_reports'] = rcp_reports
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
                "native_plots": package_proof["disciplines"],
                "native_panel_numeric_cells": panel_reports,
                "native_sanitary_schedule_cells": sanitary_reports,
                "native_scale_reports": scale_reports,
                "native_rcp_reports": rcp_reports,
                "presentation_isolation": presentation_reports,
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
    print(json.dumps({
        "verdict": report["verdict"],
        "expected_sheet_count": report["expected_sheet_count"],
        "evaluated_sheet_count": report["evaluated_sheet_count"],
        "minimum_sheet_score": minimum_sheet_score,
        "minimum_category_score": minimum_category_score,
        "errors": report["errors"],
        "report_path": str(args.output),
        "report_sha256": _sha256(args.output.read_bytes()),
    }, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
