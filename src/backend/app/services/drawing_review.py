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


def _notes(dxf: str) -> list[tuple[str, set[str], str]]:
    """Read the handle, XDATA strings and printed words of every tagged entity, without building the drawing."""
    lines = dxf.split("\n")
    notes, kind, handle, words = [], "", "", ""
    strings: set[str] = set()
    for code, value in [*zip(lines[::2], lines[1::2]), ("0", "")]:
        code, value = code.strip(), value.strip()
        if code == "0":
            if strings:
                notes.append((handle, strings, words if kind in {"TEXT", "MTEXT"} else ""))
            kind, handle, words, strings = value, "", "", set()
        elif code == "5":
            handle = value
        elif code in {"1", "3"}:
            words += value
        elif code == "1000":
            strings.add(value)
    return notes


def _label(strings: set[str], notes: list[tuple[str, set[str], str]]) -> str:
    """A symbol prints nothing itself. Its label carries the same source identity on the same sheet."""
    identity = {value for value in strings if value.startswith(("sheet_layout=", "source_id="))}
    if len(identity) != 2:
        return ""
    return " / ".join(sorted({words for _, found, words in notes if words and identity <= found}))


def missing_source_data(package: bytes) -> dict[str, set[str]] | None:
    """Name the source data each open sheet waits for. None means a sheet fails for another reason."""
    waiting: dict[str, set[str]] = {}
    files: dict[str, list[tuple[str, set[str], str]]] = {}
    with ZipFile(io.BytesIO(package)) as archive:
        for card in json.loads(archive.read(SCORECARDS))["scorecards"]:
            if card["semantic_presence_verdict"] == "PASS":
                continue
            failing = [row for row in card["criteria"] if row["pass"] is not True]
            if [row["name"] for row in failing] != ["no_unresolved_source_markers"]:
                return None
            name = card["dxf_file"]
            if name not in files:
                files[name] = _notes(archive.read(name).decode("utf-8"))
            evidence = failing[0]["evidence"]
            entities = evidence.get("unresolved_entities") or []
            handles = {str(row["handle"]) for row in entities}
            # Several sheets can share a marker, so an entity handle decides before the marker does.
            markers = set(evidence.get("missing_data_markers") or []) - {row["marker"] for row in entities}
            by_handle = {handle: words or _label(found, files[name])
                         for handle, found, words in files[name] if handle in handles}
            by_marker = {marker: {words for _, found, words in files[name] if words and marker in found}
                         for marker in markers}
            # A gap without words does not say what is missing, so it proves nothing.
            if not (handles or markers) or by_handle.keys() != handles \
                    or not all(by_handle.values()) or not all(by_marker.values()):
                return None
            waiting[str(card["layout_name"])] = set(by_handle.values()).union(*by_marker.values())
    return waiting


def inherited_gaps(package: bytes, source: bytes) -> list[str]:
    """List what the open sheets wait for, when the source run printed the same words on the same sheet.

    An empty list means that at least one gap is new or could not be read.
    """
    now, before = missing_source_data(package), missing_source_data(source)
    if not now or before is None or any(words - before.get(sheet, set()) for sheet, words in now.items()):
        return []
    # The drawing breaks lines with \\P. A person reads this list on the web.
    return [f"{word.replace(chr(92) + 'P', ' ')} ({', '.join(sorted(s for s, words in now.items() if word in words))})"
            for word in sorted(set().union(*now.values()))]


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
