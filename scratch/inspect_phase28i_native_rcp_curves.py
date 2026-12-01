"""Bind real local native evidence to the same RCP reader used by blocking CI."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile

from app.services.generators import cad_native_rcp_proof


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--package-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Keep previous native receipts immutable")
    root = args.root.resolve()
    receipt_body = (root / "local-native-probe.json").read_bytes()
    receipt = json.loads(receipt_body.decode("utf-8-sig"))
    package = args.package_zip.read_bytes()
    if sha(package) != receipt["source_zip_sha256"]:
        raise ValueError("Native RCP source ZIP hash mismatch")

    def bound(relative: str, expected: str) -> bytes:
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Native RCP artifact is outside evidence root")
        body = path.read_bytes()
        if sha(body) != expected:
            raise ValueError(f"Native RCP artifact hash mismatch: {relative}")
        return body

    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Native RCP source ZIP has duplicate members")
        manifest = json.loads(archive.read("manifest.json"))
        for key in ("project_id", "spec_id", "design_run_id", "export_id"):
            if not receipt.get(key) or receipt[key] != manifest[key]:
                raise ValueError(f"Native RCP lineage differs: {key}")
        contracts = [row for row in manifest["cad_package_contract"]["discipline_files"]
                     if any(sheet["model_kind"] == "lighting_rcp" for sheet in row["sheets"])]
        if len(contracts) != 1:
            raise ValueError("Local RCP diagnostic requires one applicable source discipline")
        contract = contracts[0]
        operations = [row for row in receipt["native_operations"] if row["dxf_file"] == contract["file_name"]]
        if len(operations) != 1:
            raise ValueError("Local RCP native operation inventory differs")
        operation = operations[0]
        member = archive.read(operation["dxf_file"])
    native, plot = operation["native"], operation["plot"]
    if member != bound("source/" + operation["dxf_file"], native["source_dxf_sha256"]):
        raise ValueError("Local RCP extracted source differs from actual ZIP")
    if native["output_dwg_sha256"] != plot["plot_input_sha256"]:
        raise ValueError("Local RCP plot is not bound to reopened DWG")
    bound(native["output_dwg"], native["output_dwg_sha256"])
    pdf_body = bound(plot["pdf_file"], plot["pdf_sha256"])
    report = cad_native_rcp_proof.build_native_rcp_report(member, pdf_body, contract["sheets"])
    if report["sheet_count"] != plot["page_count"]:
        raise ValueError("Local RCP native PDF page inventory differs")
    result = {
        **report, "scope": "LOCAL_REAL_NATIVE_CURVE_PATTERN_NOT_FULL_ENGINEERING_OR_CLOUD",
        "source_zip_sha256": sha(package), "native_receipt_sha256": sha(receipt_body),
        "source_dxf_sha256": sha(member), "native_pdf_sha256": sha(pdf_body),
        "reader_sha256": sha(Path(__file__).read_bytes()),
        "shared_reader_sha256": sha(Path(cad_native_rcp_proof.__file__).read_bytes()),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": result["verdict"], "source_arc_legs": len(result["records"]),
                      "errors": result["errors"]}))
    return int(result["verdict"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
