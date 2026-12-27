"""Temporary CAD branch feedback. It issues no receipt and is removed before integration."""
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from regression import ROOT, local_database, run_suite

selectors = os.environ["CAD_TESTS"].split()
local_database(5432, None)
with TemporaryDirectory() as tmp:
    run_suite("migrate", Path(tmp))
    xml = Path(tmp) / "pytest.xml"
    code = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", f"--rootdir={ROOT}", "-c", "pytest.ini", "-o", "addopts=",
         "-m", "not live and not post_test", "-p", "no:cacheprovider", "-p", "app.services.generators", f"--junitxml={xml}", *selectors],
        cwd=ROOT / "src/backend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    cases = list(ET.parse(xml).iter("testcase")) if xml.is_file() else []
    for path in sorted(Path(tmp).glob("consistency-*.json")):
        # Output codes and source locations only.
        for code_name, row in json.loads(path.read_text(encoding="utf8"))["outputs"].items():
            if row["status"] not in {"PASS", "PRICE_PENDING"}:
                print(path.stem, code_name, row["status"], re.findall(r"\w+ at \w+:\d+(?=: )", row["detail"]))
    # The standard Fast artifact carries the same files.
    for path in Path(tmp).glob("document-*-FLR-PLAN-DXF.zip"):
        shutil.copy(path, os.environ["CAD_OUT"])
bad = [c for c in cases if any(c.find(t) is not None for t in ("error", "failure"))]
for case in bad:
    # Source locations and exception types only, following worker.py.
    text = case[0].text or ""
    places = re.findall(r"(?m)^(?:src/backend/)?((?:tests|app)/[\w/]+\.py:\d+): (\w*)", text)
    print("Unsuccessful", case.get("classname"), case.get("name"), places[-5:])
print(f"{len(cases)} cases, {len(bad)} unsuccessful, pytest exit {code}")
sys.exit(bool(code or bad or not cases))
