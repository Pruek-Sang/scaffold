"""Freeze actual local native PDFs with their exact source and binding receipt."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "scratch/acceptance-runs/grid-clearance-native-20261027"
PACKAGE = ROOT / "scratch/phase28i-grid-final-package-20261027/test_actual_full_dxf_delivers_0/package.zip"
OUTPUT = ROOT / "src/backend/tests/fixtures/phase28i_native_crop_axis_20261027.zip"


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def main() -> None:
    if OUTPUT.exists():
        raise ValueError("Preserve the existing frozen native fixture")
    receipt_bytes = (NATIVE / "local-native-probe.json").read_bytes()
    receipt = json.loads(receipt_bytes.decode("utf-8-sig"))
    if receipt["scope"] != "LOCAL_ONLY_REGRESSION_SOURCE_REPLAY":
        raise ValueError("Unexpected native source scope")
    source = PACKAGE.read_bytes()
    if digest(source) != receipt["source_zip_sha256"]:
        raise ValueError("Native receipt differs from exact source ZIP")
    members = {"source-package.zip": source, "native-probe.json": receipt_bytes}
    for file_name, target in (("E-ELECTRICAL.dxf", "electrical.pdf"), ("P-SANITARY.dxf", "sanitary.pdf")):
        operation = next(row for row in receipt["native_operations"] if row["dxf_file"] == file_name)
        plot = operation["plot"]
        pdf_path = (NATIVE / plot["pdf_file"]).resolve()
        if not pdf_path.is_relative_to(NATIVE.resolve()):
            raise ValueError("Native PDF outside owned run")
        pdf_bytes = pdf_path.read_bytes()
        if digest(pdf_bytes) != plot["pdf_sha256"]:
            raise ValueError("Native PDF bytes differ from binding receipt")
        members[target] = pdf_bytes
    members["provenance.json"] = json.dumps({
        "scope": "ACTUAL_LOCAL_AUTOCAD_REGRESSION_REPLAY_NOT_CLOUD_OR_API",
        "native_run": NATIVE.relative_to(ROOT).as_posix(),
        "source_package": PACKAGE.relative_to(ROOT).as_posix(),
        "sha256": {name: digest(body) for name, body in members.items()},
    }, indent=2).encode()
    with zipfile.ZipFile(OUTPUT, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    print(json.dumps({"file": OUTPUT.relative_to(ROOT).as_posix(), "bytes": OUTPUT.stat().st_size,
                      "sha256": digest(OUTPUT.read_bytes()), "scope": "LOCAL_NATIVE_REPLAY_FIXTURE"}))


if __name__ == "__main__":
    main()
