"""Preserve a pinned read-only drafting reference; never activate upstream code."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scratch/ingecad-v066-source-20261013"
DEST = ROOT / "src/shared/third_party/ingecad_066_reference"
COMMIT = "d2c69e7c5b34863c14f9a523fc26d8685ec09383"
SELECTED = [
    "LICENSE", "README.md", "requirements.txt",
    "core/annotative.py", "core/units.py", "core/layouts.py", "core/leaders.py",
    "core/dim_commands.py", "core/text_justify.py", "core/mtext_format.py",
    "core/styles.py", "core/plotstyles.py", "core/xrefs.py", "core/document.py",
    "formats/pdf_out.py", "formats/dwg_bridge.py", "tools/dimension.py",
    "tools/plot_window.py", "tests/test_annotative.py", "tests/test_annotative_create.py",
    "tests/test_dimension.py", "tests/test_dimension_display.py", "tests/test_plot.py",
    "tests/test_plotstyles.py", "tests/test_plot_window_and_dxfout.py",
    "tests/test_text_justify.py", "tests/test_units.py", "tests/test_xrefs.py",
    "tests/test_mtext_format.py", "tests/test_mtext_spacing_roundtrip.py",
    "tests/test_dwg_bridge.py", "tests/test_ezdxf_patches.py",
]


def main() -> None:
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True).strip()
    if actual != COMMIT or DEST.exists():
        raise ValueError("Pinned source mismatch or existing destination; no overwrite")
    files = [*SELECTED, *(name for name in ("AUTHORS", "COPYING") if (SOURCE / name).is_file())]
    if any(not (SOURCE / name).is_file() for name in files):
        raise ValueError("Selected upstream source missing")
    records = []
    for name in files:
        source = SOURCE / name
        target = DEST / "upstream" / name
        if not target.resolve().is_relative_to(DEST.resolve()):
            raise ValueError("Reference target outside approved directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        raw = source.read_bytes()
        if target.read_bytes() != raw:
            raise ValueError("Reference bytes changed")
        records.append({"path": name, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                        "role": "REFERENCE_ONLY_NOT_RUNTIME"})
    manifest = {"repository": "https://github.com/ingelibre/ingecad", "tag": "v0.6.6",
                "commit": COMMIT, "license": "GPL-3.0-or-later", "runtime_integration": False,
                "scope": "Selected 2D drafting and file-fidelity reference; not a runnable extraction",
                "excluded": ["installer", "executables", "converter binaries", "network terrain plugins"],
                "files": records, "file_count": len(records), "bytes": sum(row["bytes"] for row in records)}
    (DEST / "UPSTREAM_MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"commit": COMMIT, "files": len(records), "bytes": manifest["bytes"]}))


if __name__ == "__main__":
    main()
