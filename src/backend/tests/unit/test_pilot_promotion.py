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


def diagram(label, *, owner="MAIN-BREAKER"):
    """A single line diagram whose open entity is a symbol. The words are on a separate label."""
    def entity(kind, handle, device, words=""):
        text = f"  1\n{words}\n" if words else "  2\nBREAKER\n"
        return (f"  0\n{kind}\n  5\n{handle}\n{text}1001\nSCAFFOLD\n1000\nE_SLD\n"
                f"1000\nsheet_layout=E-SLD\n1000\nsource_id={device}\n")

    card = {"layout_name": "E-SLD", "dxf_file": "floor.dxf", "semantic_presence_verdict": "FAIL",
            "criteria": [{"name": "no_unresolved_source_markers", "pass": False, "evidence": {
                "source_status": "needs_data", "missing_data_markers": [],
                "unresolved_entities": [{"handle": "A1", "marker": "E_SLD", "source_status": "needs_data"}]}}]}
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("proofs/drawing_sheet_scorecards.json", json.dumps({"scorecards": [card]}))
        archive.writestr("floor.dxf", entity("INSERT", "A1", "MAIN-BREAKER") + entity("MTEXT", "A2", owner, label)
                         + entity("MTEXT", "A3", "PANEL-BUS", "PANEL LP-1") + "  0\nEOF\n")
    return data.getvalue()


def test_an_open_symbol_is_named_by_its_own_label():
    kind = "MAIN BREAKER 50 A (TYPE NEEDS ENGINEER INPUT)"
    assert inherited_gaps(diagram(kind), diagram(kind)) == [f"{kind} (E-SLD)"]
    assert inherited_gaps(diagram("MAIN BREAKER 63 A (TYPE NEEDS ENGINEER INPUT)"), diagram(kind)) == []
    assert inherited_gaps(diagram(r"MAIN BREAKER\P(TYPE)"), diagram(r"MAIN BREAKER\P(TYPE)")) == [
        "MAIN BREAKER (TYPE) (E-SLD)"]
    # A symbol without a label of its own does not say what is missing.
    assert inherited_gaps(diagram(kind, owner="METER"), diagram(kind, owner="METER")) == []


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
