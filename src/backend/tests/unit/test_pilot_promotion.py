"""A pilot swap may carry on only the missing data that its source run already named."""

import io
import json
from zipfile import ZipFile

import pytest

from app.services.drawing_review import inherited_gaps
from app.services.layout_gates import REQUIRED_GATES, can_promote, gate

DRAIN = "R1 / DRAINAGE - UNRATED RECEIVERS 2"
FRAME = "R1 / MEMBERS 5/5 DRAFT - VERIFY FRAME"


def package(sheets, *, criterion="no_unresolved_source_markers"):
    """Build a CAD package whose open sheets print these notes. An empty list is a passing sheet.

    The roof plan names its marker only. Every other sheet shares one marker and names its entities.
    """
    cards, entities = [], []
    for sheet, notes in sheets.items():
        plan = sheet == "ROOF-PLAN"
        marker = "ROOF_NEEDS_DATA" if plan else "VIEW_GAP"
        handles = [f"{len(entities) + index:X}F" for index in range(len(notes))]
        cards.append({
            "layout_name": sheet, "dxf_file": "floor.dxf", "semantic_presence_verdict": "FAIL" if notes else "PASS",
            "criteria": [{"name": criterion, "pass": not notes, "evidence": {
                "source_status": "preliminary", "missing_data_markers": [marker] if notes else [],
                "unresolved_entities": [] if plan else [
                    {"handle": handle, "marker": marker, "source_status": "needs_engineer_input"}
                    for handle in handles]}}]})
        entities += [
            f"  0\nTEXT\n  5\n{handle}\n 62\n0\n  1\n{note}\n1001\nSCAFFOLD\n1000\n{marker}\n"
            for handle, note in zip(handles, notes)]
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("proofs/drawing_sheet_scorecards.json", json.dumps({"scorecards": cards}))
        archive.writestr("floor.dxf", "  0\nSECTION\n" + "".join(entities) + "  0\nEOF\n")
    return data.getvalue()


SOURCE = {"ROOF-PLAN": [DRAIN, FRAME], "SECTION-A-A": [DRAIN], "RCP-F1": []}


def test_the_same_missing_data_is_listed_once_with_its_sheets():
    assert inherited_gaps(package(SOURCE), package(SOURCE)) == [
        f"{DRAIN} (ROOF-PLAN, SECTION-A-A)", f"{FRAME} (ROOF-PLAN)"]


def test_a_gap_that_the_swap_closed_is_no_longer_listed():
    assert inherited_gaps(package({**SOURCE, "SECTION-A-A": []}), package(SOURCE)) == [
        f"{DRAIN} (ROOF-PLAN)", f"{FRAME} (ROOF-PLAN)"]


@pytest.mark.parametrize("changed", [
    {"ROOF-PLAN": ["R1 / DRAINAGE SHORTFALL - REVISE", FRAME]},
    {"SECTION-A-A": [DRAIN, FRAME]},
    {"RCP-F1": [DRAIN]},
    {"SECTION-A-A": [""]},
], ids=["other-words", "more-on-a-sheet", "another-sheet", "no-words"])
def test_a_new_gap_is_never_inherited(changed):
    assert inherited_gaps(package({**SOURCE, **changed}), package(SOURCE)) == []


def test_a_sheet_that_fails_for_another_reason_is_never_inherited():
    broken = package(SOURCE, criterion="manifest_entity_count_matches")
    assert inherited_gaps(broken, broken) == []


def register(code="DRAWINGS", **values):
    rows = [gate(name, []) for name in REQUIRED_GATES]
    next(row for row in rows if row["code"] == code).update(
        {"status": "OPEN", "problems": [DRAIN], "inherited": True, **values})
    return rows


@pytest.fixture(params=["production", "staging", "unknown"])
def deployed(request, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "ENVIRONMENT", request.param)


@pytest.mark.usefixtures("deployed")
@pytest.mark.parametrize("code", ["DRAWINGS", "ELECTRICAL"])
def test_a_pilot_may_carry_on_a_gap_of_its_source(code):
    assert can_promote(register(code), preliminary=True)
    assert not can_promote(register(code)), "Only a pilot house may do this"


@pytest.mark.usefixtures("deployed")
@pytest.mark.parametrize("rows", [
    register(inherited=False), register(inherited=None), register(problems=[]), register(status="FAIL"),
    register(status="NOT_REGISTERED", problems=[]), register("PIPES"), register("STRUCTURE"), register("PRICE"),
    register("VIEWER"), register("DOCUMENTS"), register()[:-1], [*register(), gate("PRICE", [])],
], ids=["new", "unproved", "unnamed", "failed", "no-checker", "pipes", "structure", "price", "viewer", "documents",
        "missing-gate", "duplicate-gate"])
def test_any_other_open_check_holds_the_draft(rows):
    assert not can_promote(rows, preliminary=True)
