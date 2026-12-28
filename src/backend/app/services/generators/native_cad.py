"""Opt-in Windows DWG delivery. Keep native files separate from design approval."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile


def add_native_drawings(content: bytes) -> bytes:
    if os.getenv("SCAFFOLD_NATIVE_DWG") != "1":
        return content
    if os.name != "nt":
        raise RuntimeError("Native DWG export requires a Windows AutoCAD worker")
    with tempfile.TemporaryDirectory(prefix="cad_") as folder:
        root = Path(folder)
        source = root / "source.zip"
        source.write_bytes(content)
        dest = root / "output"
        with zipfile.ZipFile(source) as z:
            run = json.loads(z.read("proofs/drawing_set_model.json"))["lineage"]["design_run_id"]
            files = {Path(n).stem: z.read(n) for n in z.namelist() if n.lower().endswith(".dxf")}
            if not files or any(n.lower().endswith(".dwg") for n in z.namelist()):
                raise ValueError("Invalid source CAD inventory")
        subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-File",
             str(Path(__file__).with_name("native_cad.ps1")), "-Source", str(source),
             "-Destination", str(dest)],
            check=True, timeout=1800, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        trace = json.loads((dest / "trace.json").read_bytes())
        if len(trace) != len(files) or {row["file"] for row in trace} != set(files):
            raise ValueError("Incomplete DWG inventory")
        result = io.BytesIO(content)
        with zipfile.ZipFile(result, "a", compression=zipfile.ZIP_DEFLATED) as out:
            for row in trace:
                stem = row["file"]
                data = (dest / (stem + ".dwg")).read_bytes()
                if (row["run"] != run or row["open_audit_errors"] or row["reopen_audit_errors"]
                        or not data.startswith(b"AC1032")
                        or hashlib.sha256(files[stem]).hexdigest() != row["source_sha256"].lower()
                        or hashlib.sha256(data).hexdigest() != row["dwg_sha256"].lower()):
                    raise ValueError("Native drawing provenance or audit mismatch")
                out.writestr(f"native/{stem}.dwg", data)
            out.writestr("native/trace.json", json.dumps(trace, indent=2))
        return result.getvalue()
