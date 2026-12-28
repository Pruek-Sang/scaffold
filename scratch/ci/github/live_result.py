"""Classify Live tracks without publishing response data or test fixtures."""

import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from cad_result import lines as cad_lines

REPORT = Path("_cb_live_report")
STATE = REPORT / "release-state.json"
TRACKS = {
    "L1": ("03-onprod-L1-api-rag.xml",),
    "L2": ("04-onprod-L2-32docs-rbac.xml",),
    "L3": ("05b-onprod-L3-report-source.xml", "05-onprod-L3-visual.xml"),
}


def passed(track: str, root: Path) -> int:
    folder = root / track.lower()
    try:
        if (folder / f"onprod_{track}.exit").read_text().strip() != "0":
            return 0
        total = 0
        for name in TRACKS[track]:
            cases = list(ET.parse(folder / name).iter("testcase"))
            if not cases or any(list(c.iter(tag)) for c in cases for tag in ("error", "failure", "skipped")):
                return 0
            total += len(cases)
        return total
    except (OSError, ET.ParseError):
        return 0


def decide(mode: str, promoted: bool, published: bool, counts: dict[str, int]) -> tuple[bool, bool]:
    critical = bool(counts["L1"] and counts["L2"])
    rollback = mode == "deploy" and promoted and not (published and critical)
    success = (mode == "live" or (mode == "deploy" and promoted and published))
    return bool(success and critical and counts["L3"] and sum(counts.values()) >= 40), rollback


def main() -> None:
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state and (state["sha"] != os.environ["SOURCE_SHA"] or state["build_id"] != os.environ["RELEASE_BUILD"]):
        raise RuntimeError("Different release state")
    counts = {track: passed(track, REPORT) for track in TRACKS}
    (REPORT / "live-counts.json").write_text(json.dumps(counts), encoding="utf8")
    success, rollback = decide(os.environ["RELEASE_MODE"], state.get("promoted") is True,
                               os.environ.get("PUBLISH_OUTCOME") == "success", counts)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as summary:
        for name, n in counts.items():
            print(f"- {name} " + (f"{n} passed" if n else "failed or incomplete"), file=summary)
        print("\n".join(cad_lines(REPORT / "l2/onprod_live32/live_27_audit.json")), file=summary, flush=True)
        if rollback:
            print("- Policy 2A traffic rollback requested", file=summary, flush=True)
            subprocess.run([sys.executable, "src/deploy/cloudbuild/release.py", "rollback"], check=True)
            print("- Traffic rollback verified", file=summary)
    if not success:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
