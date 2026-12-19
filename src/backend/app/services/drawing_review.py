"""Read the issued drawings of two runs and name what a swap changed in their review status."""

from __future__ import annotations

import io
import json
from typing import Any
from zipfile import ZipFile

MUJI_SHEETS = {
    "E-SLD": "E1-01", "SITE-PLAN": "A2-01", "RCP-F1": "A2-04", "ROOF-PLAN": "A2-06",
    "SECTION-A-A": "A3-01", "SECTION-B-B": "A3-02",
    "ELEV-SOUTH": "A4-01", "ELEV-NORTH": "A4-02", "ELEV-WEST": "A4-03", "ELEV-EAST": "A4-04",
}
SCORECARDS = "proofs/drawing_sheet_scorecards.json"


def open_sheets(package: bytes, *, expected: set[str] | dict[str, str] | None = None) -> dict[str, list[str]]:
    """Return every sheet that fails its semantic review, with the criteria it fails."""
    with ZipFile(io.BytesIO(package)) as archive:
        report = json.loads(archive.read(SCORECARDS))
        cards = report["scorecards"]
    if not isinstance(cards, list) or report.get("sheet_count", len(cards)) != len(cards):
        raise ValueError("Sheet count differs from the issued scorecards")
    names = [card.get("layout_name") for card in cards]
    if not all(names) or len(set(names)) != len(names):
        raise ValueError("Missing or duplicate sheet identity")
    if isinstance(expected, dict):
        if {c["layout_name"]: c.get("sheet_number") for c in cards} != expected:
            raise ValueError("Sheet numbers do not match the expected source views")
    elif expected is not None and {c.get("sheet_number") or c["layout_name"] for c in cards} != expected:
        raise ValueError("The reviewed sheets differ from the expected inventory")
    if expected is not None and len(cards) != len(expected):
        raise ValueError("Duplicate sheet number")
    for card in cards:
        if card.get("semantic_presence_verdict") == "PASS" and (
            not card.get("criteria") or card.get("hard_failures") or any(
                r["name"] == "no_unresolved_source_markers" and r["pass"] is not True for r in card["criteria"]
            )
        ):
            raise ValueError("Passing sheet has unresolved source evidence")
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


def pair_floor_plan(package: bytes, pdf: bytes, run_id: str) -> dict[str, Any]:
    """Compare the PDF actually issued to the recipient against the same run's drawing proofs."""
    from hashlib import sha256

    from app.services.generators.cross_artifact_verifier import cross_artifact_verify

    with ZipFile(io.BytesIO(package)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Ambiguous drawing archive")
        if json.loads(archive.read("manifest.json")).get("design_run_id") != run_id:
            raise ValueError("Wrong drawing run")
        files = {name: archive.read(name) for name in names}
    if not pdf.startswith(b"%PDF") or "FLR-PLAN-PDF.pdf" in files:
        raise ValueError("Missing or ambiguous recipient PDF")
    files["FLR-PLAN-PDF.pdf"] = pdf
    report = cross_artifact_verify(files)
    report["design_run_id"] = run_id
    report["pdf_sha256"] = sha256(pdf).hexdigest()
    report["package_sha256"] = sha256(package).hexdigest()
    return report
