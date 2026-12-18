"""Read the issued drawings of two runs and name what a swap changed in their review status."""

from __future__ import annotations

import io
import json
from typing import Any
from zipfile import ZipFile

SCORECARDS = "proofs/drawing_sheet_scorecards.json"


def open_sheets(package: bytes) -> dict[str, list[str]]:
    """Return every sheet that fails its semantic review, with the criteria it fails."""
    with ZipFile(io.BytesIO(package)) as archive:
        cards = json.loads(archive.read(SCORECARDS))["scorecards"]
    if not cards:
        raise ValueError("The drawing package has no reviewed sheet")
    return {
        str(card["layout_name"]): sorted(str(row["name"]) for row in card["criteria"] if row["pass"] is not True)
        for card in cards if card["semantic_presence_verdict"] != "PASS"
    }


def drawing_problems(
    sheets: dict[str, list[str]] | None, source: dict[str, list[str]] | None, parity: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Return what the swap broke and which sheets already waited for source data."""
    problems = [str(error) for error in parity.get("errors") or []]
    if not parity.get("checks") and not problems:
        problems.append("The issued documents were not compared")
    if sheets is None:
        # Owner policy records the CAD package. A missing one stays visible and does not block a swap.
        return problems, ["No CAD package was issued for the sheet review"]
    for name, criteria in sorted(sheets.items()):
        added = sorted(set(criteria) - set((source or {}).get(name, [])))
        if source is not None and added:
            problems.append(f"Sheet {name} newly fails {', '.join(added)}")
    return problems, [f"Sheet {name} waits for {', '.join(rows)}" for name, rows in sorted(sheets.items())]
