"""Save CAD quality probe ZIP/DXF artifacts for manual CAD viewer inspection."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import zipfile
from pathlib import Path

from cad_quality_current_state_audit import generate_probe_package


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "scratch" / "cad-quality-current-state" / "artifacts"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dxf_dir = OUT_DIR / "dxf"
    dxf_dir.mkdir(parents=True, exist_ok=True)

    generated = asyncio.run(generate_probe_package())
    content = generated.pop("content")
    zip_path = OUT_DIR / "probe-flr-plan-dxf.zip"
    zip_path.write_bytes(content)

    summary: dict[str, object] = {
        "schema": "scaffold.cad_quality_probe_artifacts/1",
        "zip_path": str(zip_path),
        "zip_sha256": sha256(content),
        "generation": generated,
        "extracted": [],
        "manifest": None,
    }

    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        names = sorted(zf.namelist())
        summary["zip_entries"] = names
        if "manifest.json" in names:
            manifest_bytes = zf.read("manifest.json")
            manifest_path = OUT_DIR / "manifest.json"
            manifest_path.write_bytes(manifest_bytes)
            summary["manifest_path"] = str(manifest_path)
            summary["manifest_sha256"] = sha256(manifest_bytes)
            summary["manifest"] = json.loads(manifest_bytes.decode("utf-8"))
        for name in names:
            if not name.lower().endswith(".dxf"):
                continue
            data = zf.read(name)
            out_path = dxf_dir / Path(name).name
            out_path.write_bytes(data)
            summary["extracted"].append(
                {
                    "zip_entry": name,
                    "path": str(out_path),
                    "bytes": len(data),
                    "sha256": sha256(data),
                }
            )

    summary_path = OUT_DIR / "probe-summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
