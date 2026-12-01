"""Real full CAD regeneration from an immutable captured API source, not new API proof."""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import zipfile
import uuid

from app.services.generators.base import GeneratorInput
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.cad_truth_gate import verify_cad_package_truth


def encode(source):
    return json.dumps(asdict(source), sort_keys=True, default=str)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    identity = parser.add_mutually_exclusive_group(required=True)
    identity.add_argument("--source-package", type=Path)
    identity.add_argument("--local-export", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output_dir.resolve()
    if not output.is_relative_to(root / "scratch") or output.exists():
        raise ValueError("Require a fresh owned scratch output directory")
    original = args.source.read_bytes()
    payload = json.loads(original)
    if args.source_package is not None:
        with zipfile.ZipFile(args.source_package) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        for key in ("project_id", "spec_id", "design_run_id"):
            if str(payload[key]) != str(manifest[key]):
                raise ValueError(f"Frozen source/package lineage differs: {key}")
        if payload.get("export_id") and str(payload["export_id"]) != str(manifest["export_id"]):
            raise ValueError("Frozen export identity differs")
        binding = "actual_original_package_manifest"
    else:
        # A new real local export has no persisted API identity; disclose that scope.
        manifest = {"export_id": str(uuid.uuid4())}
        binding = "new_local_export_not_persisted_api"
    payload["export_id"] = manifest["export_id"]
    source = GeneratorInput.from_dict(payload)
    before = encode(source)
    output.mkdir(parents=True)
    result = asyncio.run(DXFGenerator().generate(source))
    if encode(source) != before or args.source.read_bytes() != original:
        raise ValueError("Frozen CAD replay mutated source")
    content = bytes(result.content)
    (output / "package.zip").write_bytes(content)
    truth = verify_cad_package_truth(content)
    (output / "truth.json").write_text(json.dumps(truth, indent=2)+"\n", encoding="utf-8")
    record = {"scope": "LOCAL_FROZEN_REAL_API_SOURCE_REGENERATION_NOT_NEW_API_OR_NATIVE",
              "source_path": str(args.source.resolve()), "source_sha256": hashlib.sha256(original).hexdigest(),
              "export_id": manifest["export_id"], "export_binding": binding,
              "source_unchanged": True, "package_sha256": hashlib.sha256(content).hexdigest(),
              "truth_verdict": truth["verdict"], "errors": truth["errors"]}
    (output / "replay.json").write_text(json.dumps(record, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(record))
    return int(truth["verdict"] != "PASS" or bool(truth["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
