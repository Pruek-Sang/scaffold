"""Show whether each audited house delivered its CAD drawings. This never changes a verdict."""

import json
from pathlib import Path
import sys


def lines(report: Path) -> list[str]:
    try:
        houses = json.loads(report.read_text(encoding="utf8"))["scenarios"]
        rows = [(name, house.get("cad_delivery", "FAIL: not checked")) for name, house in houses.items()]
    except (OSError, ValueError, KeyError, AttributeError):
        rows = []
    return [f"- {'✅' if result.startswith('PASS') else '❌'} CAD drawings (DXF) · {name}: {result}"
            for name, result in rows or [("all houses", "FAIL: no audit report")]]


if __name__ == "__main__":
    print("\n".join(lines(Path(sys.argv[1]))))
