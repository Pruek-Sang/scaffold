"""Inspect the exact CAD/PDF bytes downloaded by the real browser journey."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/backend"))

def inspect(proof_path: Path, *, require_ui: bool = False) -> dict[str, object]:
    import pymupdf
    from app.services.generators.electrical_models import (
        ElectricalCircuitModel, ElectricalConnectionModel, ElectricalDeviceModel, ElectricalTopologyModel,
    )
    from tests.helpers.report_sld_pdf import (
        sld_branch_bus_contacts, sld_cap_metrics, verify_downloaded_cad_sld_parity, verify_sld_values,
    )
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    if require_ui:
        assert proof.get("scope") == "ACTUAL_UI_GENERATE_PREVIEW_DOWNLOAD_REQUIRES_SEPARATE_FILE_CONTENT_GATE", "SLD_BROWSER_JOURNEY_EVIDENCE_REQUIRED"
    records = proof["exports"]
    assert len(records) == 2 and {row["doc_code"] for row in records} == {"SLD", "FLR-PLAN-DXF"}
    assert len({row["export_id"] for row in records}) == 2
    files = {}
    for row in records:
        path = (proof_path.parent / row["filename"]).resolve()
        assert path.is_relative_to(proof_path.parent.resolve()), "SLD_UI_ARTIFACT_PATH_ESCAPE"
        content = path.read_bytes()
        assert hashlib.sha256(content).hexdigest() == row["sha256"], "SLD_UI_DOWNLOAD_HASH_DIFFERS"
        files[row["doc_code"]] = content
    with zipfile.ZipFile(io.BytesIO(files["FLR-PLAN-DXF"])) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        payload = json.loads(archive.read(manifest["electrical_topology"]["proof"]))
    for field in ("project_id", "spec_id", "design_run_id"):
        assert manifest[field] == proof[field], ("SLD_UI_SELECTED_RUN_DIFFERS", field)
    cad_record = next(row for row in records if row["doc_code"] == "FLR-PLAN-DXF")
    assert manifest["export_id"] == cad_record["export_id"]
    values = dict(payload)
    values.pop("model_hash")
    values.pop("counts")
    values["circuits"] = [ElectricalCircuitModel(**row) for row in values["circuits"]]
    values["devices"] = [ElectricalDeviceModel(**row) for row in values["devices"]]
    values["connections"] = [ElectricalConnectionModel(**row) for row in values["connections"]]
    topology = ElectricalTopologyModel(**values)
    cad = verify_downloaded_cad_sld_parity(files["FLR-PLAN-DXF"], topology)
    with pymupdf.open(stream=files["SLD"], filetype="pdf") as document:
        printed = verify_sld_values(document, topology, proof["electrical"])
        metrics = sld_cap_metrics(document, topology)
        contacts = sld_branch_bus_contacts(document, topology)
        assert all(row["declared_cap_height_mm"] >= 2.5 and row["inside_page"] for row in metrics)
        assert all(row["connected"] for row in contacts)
        def normalize(value: str) -> str:
            return "".join(character for character in value.casefold() if character.isalnum())
        actual_text = normalize(" ".join(page.get_text() for page in document))
        for message in topology.solar_limitation_messages:
            assert normalize(message) in actual_text, ("SLD_UI_PDF_WARNING_MISSING", message)
    return {"verdict": "PASS", "scope": "ACTUAL_DOWNLOADED_FILE_READBACK_NOT_BROWSER_EXECUTION_CLAIM",
            "project_id": proof["project_id"], "spec_id": proof["spec_id"], "design_run_id": proof["design_run_id"],
            "exports": records, "cad": cad, "pdf": printed, "pdf_cap_metrics": metrics, "pdf_bus_contacts": contacts}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--require-ui", action="store_true")
    args = parser.parse_args()
    paths = sorted(args.directory.rglob("actual-sld-cad-ui-readback.json"))
    assert paths, "SLD_UI_DOWNLOAD_EVIDENCE_MISSING: required browser journey did not produce its files"
    results = [inspect(path, require_ui=args.require_ui) for path in paths]
    args.output.write_text(json.dumps({"verdict": "PASS", "results": results}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": "PASS", "same_run_file_sets": len(results)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
