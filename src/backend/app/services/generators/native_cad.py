"""Opt-in DWG copies. The DXF files stay the source, and a DWG is not a design approval.

SCAFFOLD_NATIVE_DWG selects the converter: "1" is AutoCAD on a Windows worker, "cadcraft" is the
headless CADCraft program in the server image.
"""
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile
from collections.abc import Mapping
from typing import Any

from app.services.generators.cad_archive_integrity import build_archive_inventory
from app.services.generators.cad_package_support import CAD_README_MEMBER, cad_readme

logger = logging.getLogger("scaffold.generators.native_cad")
MODEL_PATH = "proofs/drawing_set_model.json"
CADCRAFT_CLI = "/opt/cadcraft/bin/cadcraft-cli"
CADCRAFT_SECONDS_PER_STEP = 60
CADCRAFT_SECONDS_PER_PACKAGE = 120


def finalize_cad_inventory(bundle: dict[str, bytes], manifest: dict[str, Any]) -> None:
    """Bind native companions to the same final-byte inventory as the DXF source."""
    if os.getenv("SCAFFOLD_NATIVE_DWG") == "1":
        bundle.update(_native_companions(bundle))
    elif os.getenv("SCAFFOLD_NATIVE_DWG") == "cadcraft":
        bundle.update(_cadcraft_companions(bundle))
    if CAD_README_MEMBER in bundle:
        bundle[CAD_README_MEMBER] = cad_readme(has_dwg=any(name.lower().endswith(".dwg") for name in bundle))
    manifest["archive_integrity"] = build_archive_inventory(bundle)
    bundle["manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8")


def _source_drawings(bundle: Mapping[str, bytes]) -> tuple[str, dict[str, bytes], dict[str, bytes]]:
    run = json.loads(bundle[MODEL_PATH])["lineage"]["design_run_id"]
    drawings = {n: b for n, b in bundle.items() if n.lower().endswith(".dxf")}
    files = {Path(n).stem: b for n, b in drawings.items()}
    if (not run or not files or len({s.casefold() for s in files}) != len(drawings)
            or any(n.lower().endswith(".dwg") or n.lower().startswith("native/") for n in bundle)):
        raise ValueError("Invalid source CAD inventory")
    return run, drawings, files


def _cadcraft(folder: Path, deadline: float, *arguments: str) -> str:
    """Run one conversion step. The converter gets no secrets from this process."""
    seconds = min(CADCRAFT_SECONDS_PER_STEP, deadline - time.monotonic())
    if seconds <= 0:
        raise ValueError("no conversion time left for this package")
    done = subprocess.run(
        [os.getenv("SCAFFOLD_CADCRAFT_CLI") or CADCRAFT_CLI, *arguments], cwd=folder, capture_output=True,
        timeout=seconds, check=False, stdin=subprocess.DEVNULL,
        env={"HOME": str(folder), "PATH": os.defpath, "CADCRAFT_CONFIG_DIR": ""},
    )
    if done.returncode:
        raise ValueError(f"{arguments[0]} failed with exit code {done.returncode}")
    return done.stdout.decode("utf-8")


def _drawing_facts(folder: Path, deadline: float, name: str) -> dict[str, Any]:
    info = json.loads(_cadcraft(folder, deadline, "info", name))
    if info["skipped"]["count"] or info["readNotes"]:
        raise ValueError(f"{Path(name).suffix[1:]} was not read completely")
    return {
        "entities": info["entityCount"], "model_entities": info["counts"], "layouts": info["layouts"],
        "layers": sorted(layer["name"] for layer in info["layers"]), "blocks": sorted(info["blocks"]),
        "extents": [[round(value, 3) for value in corner] for corner in info["extents"] or []],
    }


def _cadcraft_companions(bundle: Mapping[str, bytes]) -> dict[str, bytes]:
    """Add a DWG for each DXF that converts and reopens with the same content.

    A drawing that does not is left out and named in the trace. It never blocks the DXF package.
    """
    run, _, files = _source_drawings(bundle)
    deadline = time.monotonic() + CADCRAFT_SECONDS_PER_PACKAGE
    result: dict[str, bytes] = {}
    trace: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="cad_") as name:
        folder = Path(name)
        for stem, source in sorted(files.items()):
            row: dict[str, Any] = {"run": run, "file": stem, "converter": "CADCraft",
                                   "source_sha256": hashlib.sha256(source).hexdigest()}
            try:
                (folder / f"{stem}.dxf").write_bytes(source)
                _cadcraft(folder, deadline, "convert", f"{stem}.dxf", f"{stem}.dwg")
                data = (folder / f"{stem}.dwg").read_bytes()
                before, after = (_drawing_facts(folder, deadline, stem + ext) for ext in (".dxf", ".dwg"))
                changed = [key for key, value in before.items() if after[key] != value]
                if changed or not data.startswith(b"AC10"):
                    raise ValueError("the reopened DWG differs in " + (", ".join(changed) or "its header"))
                row.update(status="REOPENED", format=data[:6].decode("ascii"), entities=after["entities"],
                           layouts=len(after["layouts"]), dwg_sha256=hashlib.sha256(data).hexdigest())
                result[f"native/{stem}.dwg"] = data
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
                reason = str(exc) if type(exc) is ValueError else type(exc).__name__
                row.update(status="NOT_INCLUDED", reason=reason)
                logger.warning("No DWG for %s in run %s: %s", stem, run, reason)
            finally:
                for left in folder.glob(f"{stem}.d??"):
                    left.unlink()
            trace.append(row)
    result["native/trace.json"] = json.dumps(trace, indent=2).encode("utf-8")
    return result


def _native_companions(bundle: Mapping[str, bytes]) -> dict[str, bytes]:
    if sys.platform != "win32" or os.name != "nt":
        raise RuntimeError("Native DWG export requires a Windows AutoCAD worker")
    run, drawings, files = _source_drawings(bundle)
    with tempfile.TemporaryDirectory(prefix="cad_") as folder:
        root = Path(folder)
        source = root / "source.zip"
        dest = root / "output"
        with zipfile.ZipFile(source, "w") as z:
            z.writestr(MODEL_PATH, bundle[MODEL_PATH])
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
