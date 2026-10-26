"""Convert actual pytest JUnit durations into pytest-split scheduling weights."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from xml.etree import ElementTree


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    durations: dict[str, float] = {}
    for case in ElementTree.parse(args.junit).findall(".//testcase"):
        parts = case.attrib["classname"].split(".")
        module_end = next(i for i, part in enumerate(parts) if part.startswith("test_"))
        path = "/".join(parts[:module_end + 1]) + ".py"
        node = "::".join((path, *parts[module_end + 1:], case.attrib["name"]))
        duration = float(case.attrib["time"])
        if not math.isfinite(duration) or duration < 0 or node in durations:
            raise ValueError(f"Invalid/duplicate JUnit duration: {node}")
        durations[node] = duration
    if not durations or args.output.exists():
        raise ValueError("Require nonempty actual timings and a new output path")
    args.output.write_text(json.dumps(durations, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"actual_junit_cases": len(durations), "total_seconds": sum(durations.values()),
                      "scope": "SCHEDULING_WEIGHTS_NOT_TEST_VERDICTS"}))


if __name__ == "__main__":
    main()
