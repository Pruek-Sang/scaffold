"""Parallel Fast document jobs. Full uses its own inventory and runner."""

from collections import Counter
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from full_matrix import ROOT, junit


ZIP = "tests/semantic/test_zip_manifest.py"
PARTS = {
    "backend-documents": (
        "tests/semantic/test_xlsx_content.py",
        "tests/semantic/test_geometry_document_content.py",
        "tests/semantic/test_phase28_electrical_placements.py",
        "tests/semantic/test_xlsx_load_schedule.py",
        "tests/semantic/test_xlsx_schedules.py",
        "tests/semantic/test_document_controls.py",
        "tests/semantic/test_document_text.py",
        "tests/semantic/test_document_generators.py",
        "tests/semantic/test_document_quality.py",
    ),
    "backend-pdf": (
        "tests/semantic/test_pdf_architecture.py",
        "tests/semantic/test_pdf_civil.py",
        "tests/semantic/test_pdf_cross.py",
        "tests/semantic/test_pdf_electrical.py",
        "tests/semantic/test_pdf_sanitary.py",
        "tests/semantic/test_document_pdfs.py",
    ),
    # Keep all three readers of the same immutable archive in one process.
    "backend-owner": (ZIP + "::TestOwnerPackage",),
    "backend-roles": (ZIP, "--deselect=" + ZIP + "::TestOwnerPackage"),
}


def run(part: str) -> None:
    report = ROOT / "_cb_live_report" / f"{part}.xml"
    subprocess.run(
        [sys.executable, "-m", "pytest", "-c", "pytest.ini", "-o", "addopts=",
         *PARTS[part], f"--junitxml={report}", "-v", "--tb=short"],
        cwd=ROOT / "src/backend", env={**os.environ, "PYTHONPATH": str(ROOT)}, check=True,
    )


def merge(folder: Path) -> None:
    target = folder / "01-backend-fast.xml"
    reports = [target, *(folder / f"{part}.xml" for part in PARTS)]
    merged = ET.Element("testsuites")
    expected = []
    for path in reports:
        cases = junit(path)
        expected.extend(cases)
        merged.extend(ET.parse(path).findall("testsuite"))
        print(f"{path.name} {len(cases)} cases")
    if len(expected) != len(set(expected)):
        raise ValueError("Overlapping Fast backend jobs")
    temp = target.with_suffix(".merged.xml")
    ET.ElementTree(merged).write(temp, encoding="utf-8", xml_declaration=True)
    if Counter(junit(temp)) != Counter(expected):
        raise ValueError("Merged Fast backend case inventory differs")
    temp.replace(target)


if __name__ == "__main__":
    if sys.argv[1:] == ["merge"]:
        merge(Path.cwd())
    elif len(sys.argv) == 3 and sys.argv[1] == "run":
        run(sys.argv[2])
    else:
        raise SystemExit("Expected merge or run PART")
