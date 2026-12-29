"""Opt-in Windows DWG delivery. Keep native files separate from design approval."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Mapping
from typing import Any

from app.services.generators.cad_archive_integrity import build_archive_inventory


def finalize_cad_inventory(bundle: dict[str, bytes], manifest: dict[str, Any]) -> None:
    """Bind native companions to the same final-byte inventory as the DXF source."""
    if os.getenv("SCAFFOLD_NATIVE_DWG") == "1":
        bundle.update(_native_companions(bundle))
    manifest["archive_integrity"] = build_archive_inventory(bundle)
    bundle["manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8")


def _native_companions(bundle: Mapping[str, bytes]) -> dict[str, bytes]:
    if sys.platform != "win32" or os.name != "nt":
        raise RuntimeError("Native DWG export requires a Windows AutoCAD worker")
    model_path = "proofs/drawing_set_model.json"
    run = json.loads(bundle[model_path])["lineage"]["design_run_id"]
    drawings = {n: b for n, b in bundle.items() if n.lower().endswith(".dxf")}
    files = {Path(n).stem: b for n, b in drawings.items()}
    if (not run or not files or len({s.casefold() for s in files}) != len(drawings)
            or any(n.lower().endswith(".dwg") or n.lower().startswith("native/") for n in bundle)):
        raise ValueError("Invalid source CAD inventory")
    with tempfile.TemporaryDirectory(prefix="cad_") as folder:
        root = Path(folder)
        source = root / "source.zip"
        dest = root / "output"
        with zipfile.ZipFile(source, "w") as z:
            z.writestr(model_path, bundle[model_path])
            for name, data in drawings.items():
                z.writestr(name, data)
        subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-File",
             str(Path(__file__).with_name("native_cad.ps1")), "-Source", str(source),
             "-Destination", str(dest)],
            check=True, timeout=1800, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        trace = json.loads((dest / "trace.json").read_bytes())
        if len(trace) != len(files) or {row["file"] for row in trace} != set(files):
            raise ValueError("Incomplete DWG inventory")
        result: dict[str, bytes] = {}
        for row in trace:
            stem = row["file"]
            data = (dest / (stem + ".dwg")).read_bytes()
            if (row["run"] != run or row["open_audit_errors"] or row["reopen_audit_errors"]
                    or not data.startswith(b"AC1032")
                    or hashlib.sha256(files[stem]).hexdigest() != row["source_sha256"].lower()
                    or hashlib.sha256(data).hexdigest() != row["dwg_sha256"].lower()):
                raise ValueError("Native drawing provenance or audit mismatch")
            result[f"native/{stem}.dwg"] = data
        result["native/trace.json"] = json.dumps(trace, indent=2).encode("utf-8")
        return result
