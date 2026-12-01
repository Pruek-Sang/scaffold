"""Retain a fresh real local generator package and raw viewport role inventory."""
import argparse
import asyncio
import hashlib
import io
import json
from pathlib import Path
import zipfile

import ezdxf

from scratch.cad_quality_current_state_audit import ROOT, generate_probe_package


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    target = args.output_dir.resolve()
    if not target.is_relative_to(ROOT / "scratch/acceptance-runs") or target.exists():
        raise ValueError("Require a fresh owned acceptance-runs directory")
    generated = asyncio.run(generate_probe_package())
    content = generated.pop("content")
    assert generated["file_format"] == "zip"
    rows = []
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert len(archive.namelist()) == len(set(archive.namelist()))
        manifest = json.loads(archive.read("manifest.json"))
        for name in sorted(archive.namelist()):
            if not name.lower().endswith(".dxf"):
                continue
            source = archive.read(name)
            document = ezdxf.read(io.StringIO(source.decode("utf-8")))
            for paper in document.layouts:
                if paper.name == "Model":
                    continue
                for viewport in paper.query("VIEWPORT"):
                    rows.append({"dxf_file": name, "dxf_sha256": hashlib.sha256(source).hexdigest(),
                        "layout": paper.name, "handle": viewport.dxf.handle,
                        "id": int(viewport.dxf.id), "status": int(viewport.dxf.status),
                        "paper_height": float(viewport.dxf.height),
                        "view_height": float(viewport.dxf.view_height),
                        "xdata": [str(tag.value) for tag in viewport.get_xdata("SCAFFOLD")]
                            if viewport.has_xdata("SCAFFOLD") else []})
    result = {"scope": "ACTUAL_LOCAL_GENERATOR_VIEWPORT_INVENTORY_NOT_LIVE",
              "source_zip_sha256": hashlib.sha256(content).hexdigest(),
              "generation": generated, "manifest": manifest, "viewports": rows}
    target.mkdir(parents=True)
    (target / "package.zip").write_bytes(content)
    (target / "viewport-readback.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"scope": result["scope"], "source_zip_sha256": result["source_zip_sha256"],
                      "viewport_count": len(rows),
                      "roles": sorted({(row["id"], row["status"]) for row in rows})}))


if __name__ == "__main__":
    main()
