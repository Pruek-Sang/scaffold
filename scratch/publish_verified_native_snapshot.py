"""Publish source-bound local native images into a fresh immutable review note."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from zipfile import ZipFile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--native-root", type=Path, required=True)
    parser.add_argument("--package-zip", type=Path, required=True)
    parser.add_argument("--generic", type=Path, required=True)
    parser.add_argument("--rcp", type=Path, required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--summary", action="append", required=True)
    parser.add_argument("--rca", type=Path, required=True)
    parser.add_argument("--frozen-replay", type=Path,
                        help="Explicit local replay receipt; never label this path a new API download")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    native = args.native_root.resolve()
    package = args.package_zip.resolve()
    assert native.is_relative_to(root / "scratch/acceptance-runs")
    assert package.is_relative_to(root / "scratch")
    assert re.fullmatch(r"[a-z0-9-]+", args.slug)
    assert re.fullmatch(r"[A-Za-z0-9 -]+", args.title)
    vault = Path("C:/Users/Welcome/Documents/Obsidian Vault/CAD Design Review - Phase 28I")
    assets = vault / "Artifacts" / args.slug / "images"
    note = vault / "Artifacts" / (args.title+".md")
    if assets.exists() or note.exists():
        raise ValueError("Never overwrite existing review images/comments")
    receipt_body = (native / "local-native-probe.json").read_bytes()
    receipt = json.loads(receipt_body.decode("utf-8-sig"))
    generic = json.loads(args.generic.read_bytes())
    rcp = json.loads(args.rcp.read_bytes())
    if args.frozen_replay is None:
        assert receipt["scope"] == "LOCAL_ONLY_API_DB_DOWNLOAD"
        journey = "Actual Brief/Run/DB -> downloaded CAD -> AutoCAD open/AUDIT/save/reopen/plot."
        package_label = "Actual downloaded CAD ZIP"
    else:
        assert receipt["scope"] in {"LOCAL_ONLY_FROZEN_API_SOURCE_REPLAY",
                                    "LOCAL_ONLY_REGRESSION_SOURCE_REPLAY"}
        replay = json.loads(args.frozen_replay.read_bytes())
        assert replay["scope"] == "LOCAL_FROZEN_REAL_API_SOURCE_REGENERATION_NOT_NEW_API_OR_NATIVE"
        assert replay["source_unchanged"]
        assert replay["export_binding"] in {"new_local_export_not_persisted_api",
                                             "captured_replay_identity_not_new_api_export"}
        assert replay["truth_verdict"] == "PASS" and replay["errors"] == []
        assert replay["package_sha256"] == sha256(package.read_bytes()).hexdigest()
        source_body = Path(replay["source_path"]).read_bytes()
        assert sha256(source_body).hexdigest() == replay["source_sha256"]
        source = json.loads(source_body)
        assert all(source[key] == receipt[key] for key in ("project_id", "spec_id", "design_run_id"))
        assert replay["export_id"] == receipt["export_id"]
        if replay["export_binding"] == "captured_replay_identity_not_new_api_export":
            assert replay["source_binding"] == "unmodified_source" and replay["source_archive_sha256"]
            assert source["export_id"] == receipt["export_id"]
        if receipt["scope"] == "LOCAL_ONLY_REGRESSION_SOURCE_REPLAY":
            assert replay["export_binding"] == "captured_replay_identity_not_new_api_export"
            assert replay["source_binding"] == "unmodified_source" and replay["source_archive_sha256"]
        journey = ("Captured actual API source -> fresh LOCAL regeneration -> AutoCAD open/AUDIT/save/reopen/plot. "
                   "NOT a new API request/download, NOT Cloud. "
                   + ("The captured engine-replay export identity is reused; not a new API export."
                      if replay["export_binding"] == "captured_replay_identity_not_new_api_export"
                      else "Export ID is a genuine local-only identity."))
        package_label = "Actual locally regenerated CAD ZIP - not API download"
    assert receipt["source_zip_sha256"] == sha256(package.read_bytes()).hexdigest()
    assert generic["source_zip_sha256"] == receipt["source_zip_sha256"]
    assert generic["native_probe_sha256"] == rcp["native_receipt_sha256"] == sha256(receipt_body).hexdigest()
    assert generic["verdict"] == rcp["verdict"] == "PASS"
    with ZipFile(package) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
    for key in ("project_id", "spec_id", "design_run_id", "export_id"):
        assert receipt[key] == manifest[key]
    contracts = {row["file_name"]: row for row in contract["files"]}
    operations = receipt["native_operations"]
    assert len(operations) == len(contracts) and set(contracts) == {row["dxf_file"] for row in operations}
    font_paths = list(native.glob("*.font-session.json"))
    assert len(font_paths) == 3*len(operations)
    for path in font_paths:
        font = json.loads(path.read_bytes())
        assert font["operation_completed"] and font["removed_exact_added_resource"]
        assert font["font_file_and_registry_unchanged"]
        assert font["registry_before_sha256"] == font["registry_after_sha256"]
    items = []
    for operation in operations:
        for key in ("open_audit_errors_found", "open_audit_errors_fixed", "reopen_audit_errors_found", "reopen_audit_errors_fixed"):
            assert operation["native"][key] == 0
        sheets = {row["sheet_id"]: row for row in contracts[operation["dxf_file"]]["sheets"]}
        images = operation["plot"]["rendered_layout_images"]
        assert len(images) == len(sheets) and {row["sheet_id"] for row in images} == set(sheets)
        for item in images:
            identity = item["sheet_id"]
            assert re.fullmatch(r"[A-Z][A-Z0-9-]*", identity)
            source = (native / item["filename"]).resolve()
            assert source.is_relative_to(native)
            assert sha256(source.read_bytes()).hexdigest() == item["sha256"]
            items.append((identity, sheets[identity]["drawing_title"], source, item["sha256"]))
    assert len(items) == generic["drafting"]["evaluated_sheet_count"]
    assets.mkdir(parents=True)
    lines = ["# "+args.title, "",
        journey,
        f"{len(items)} actual native pages. No image edits. ZIP SHA256 `{receipt['source_zip_sha256']}`.", "",
        "**LOCAL ONLY / NOT FULL GOAL, REF80 OR RELEASE ACCEPTANCE.**", "",
        "Native generic physical scale/text/schedules and shared RCP checks PASS on this exact source.",
        *args.summary, "Previous review images/comments are preserved. No deployment.", "",
        f"[RCA and remaining work]({args.rca.resolve().as_posix()})",
        f"[{package_label}]({package.as_posix()})", ""]
    for identity, title, source, digest in items:
        destination = assets / f"{identity}.png"
        shutil.copyfile(source, destination)
        assert sha256(destination.read_bytes()).hexdigest() == digest
        lines += [f"## {identity} - {title}", "", title+".", "",
            f"![[{args.slug}/images/{identity}.png]]", ""]
    note.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"note": str(note), "native_pages": len(items), "image_hashes_verified": True,
        "native_generic": generic["verdict"], "native_rcp": rcp["verdict"], "font_releases": len(font_paths),
        "scope": receipt["scope"], "source_zip_sha256": receipt["source_zip_sha256"]}))


if __name__ == "__main__":
    main()
