"""The register keeps every warning, its level and its exact source for one Run."""
from copy import deepcopy
from html.parser import HTMLParser
import json

import pytest

from app.services.generators.drawing_set_model import DrawingSetIssue, DrawingSetValidationReport
from app.services.generators.gap_ownership import GAPS, QUESTIONS, brief_questions, customer_answer, gap_owner
from app.services.generators.warning_register import (
    WarningRegisterError, build_warning_register, register_html, register_json, relative_link,
)

RUN = "run-a"
HOST = "SANITARY_FIXTURE_HOST_SOURCE_GAP"


def _document(**changes):
    return {"run_id": RUN, "code": "E4", "name": "แบบตู้ไฟ", "format": "pdf", "file": "แบบ ไฟฟ้า/ตู้ 1.pdf",
            "sheet": "E-04", "page": 2, "covers": [{"code": "PANEL"}], **changes}


def _build(warnings=(), **inputs):
    return build_warning_register(run_id=RUN, calc_results={"electrical": {"warnings": list(warnings)}}, **inputs)


def test_complete_source_reaches_its_page_and_missing_source_is_stated():
    panel = {"code": "PANEL", "message": "Door swing", "severity": "WARNING", "entity_id": "LP-1", "source_path": "panel.x"}
    register = _build([panel, "plain text"], documents=[_document()])
    known, plain = sorted(register["warnings"], key=lambda row: row["code"] is None)
    assert known["raw"] == panel and known["entity_id"] == "LP-1" and known["category"] == "electrical"
    assert known["sources"] == [{"location": "calc_results.electrical.warnings[0]", "source_path": "panel.x"}]
    link, = [row["link"] for row in known["documents"]]
    assert link == "./%E0%B9%81%E0%B8%9A%E0%B8%9A%20%E0%B9%84%E0%B8%9F%E0%B8%9F%E0%B9%89%E0%B8%B2/%E0%B8%95%E0%B8%B9%E0%B9%89%201.pdf#page=2"
    assert (plain["raw"], plain["severity"], plain["documents"], plain["document_status"]) == (
        "plain text", "UNSPECIFIED", [], "NEEDS_SOURCE")
    assert register["counts"]["without_document"] == 1
    page = register_html(register).decode()
    assert "ไม่มีข้อมูล" in page and "ไม่มีลิงก์" in page and "PRELIMINARY / NOT FOR CONSTRUCTION" in page


def test_a_matching_name_never_creates_a_link():
    documents = [_document(name="PANEL", file="PANEL.pdf", covers=[]), _document(covers=[{"code": "OTHER"}])]
    row, = _build([{"code": "PANEL", "message": "PANEL"}], documents=documents)["warnings"]
    assert row["documents"] == [] and row["document_status"] == "NEEDS_SOURCE"


def test_all_documents_of_one_warning_are_kept():
    documents = [_document(), _document(code="X2", file="X2.pdf", page=4), _document(code="A3", format="xlsx", file="A3.xlsx", page=1)]
    row, = _build([{"code": "PANEL", "message": "m"}], documents=documents)["warnings"]
    assert [d["code"] for d in row["documents"]] == ["A3", "E4", "X2"]
    assert next(d for d in row["documents"] if d["code"] == "A3")["link"] == "./A3.xlsx"


def test_identical_records_join_but_same_translation_does_not():
    register = _build(["same", "same", {"message": "same", "entity_id": "C1"}, {"message": "same", "entity_id": "C2"}])
    assert register["counts"]["total"] == 3 and register["counts"]["records"] == 4
    joined, = [row for row in register["warnings"] if row["raw"] == "same"]
    assert [s["location"] for s in joined["sources"]] == [f"calc_results.electrical.warnings[{i}]" for i in (0, 1)]
    # Both codes read as "wait for the engineer" in Thai. They are still two warnings.
    codes = ["NEEDS_ENGINEER_INPUT", "X_NEEDS_ENGINEER_INPUT: optics"]
    pair = _build(codes)["warnings"]
    assert len(pair) == 2 and len({row["description"] for row in pair}) == 1 and {row["raw"] for row in pair} == set(codes)


@pytest.mark.parametrize(("raw", "level"), [
    ({"rule": "r", "outcome": "FAIL"}, "FAIL"), ({"rule": "r", "status": "failed"}, "FAIL"),
    ({"rule": "r", "severity": "warning", "outcome": "FAIL"}, "FAIL"), ({"rule": "r", "severity": "error"}, "ERROR"),
    ({"rule": "r", "status": "INFO"}, "INFO"), ({"rule": "r", "status": "REVIEW"}, "UNSPECIFIED"),
])
def test_a_stated_level_is_never_lowered(raw, level):
    row, = _build([raw])["warnings"]
    assert row["severity"] == level and row["raw"] == raw
    assert row["severity_stated"] == [raw[k] for k in ("severity", "outcome", "status") if k in raw]


def test_plain_rcd_failures_keep_the_level_of_the_validation_report():
    calc = {"rcd_compliance": {"circuit_checks": [], "warnings": ["RCD violation (C-01): none", "check later"]}}
    rows = build_warning_register(run_id=RUN, calc_results=calc)["warnings"]
    assert [(row["severity"], row["raw"]) for row in rows] == [("FAIL", "RCD violation (C-01): none"), ("WARNING", "check later")]


def test_drawing_errors_and_warnings_stay_separate():
    def issue(severity):
        return DrawingSetIssue("ROUTE", severity, "composition.routes[0]", "route <b>moved</b>", "R-1")

    report = DrawingSetValidationReport("s", "FAIL", (issue("error"),), (issue("warning"),), {})
    rows = build_warning_register(run_id=RUN, validation=report)["warnings"]
    assert [row["severity"] for row in rows] == ["ERROR", "WARNING"]
    assert {row["entity_id"] for row in rows} == {"R-1"} and len({row["id"] for row in rows}) == 2
    assert rows[0]["sources"][0]["source_path"] == "composition.routes[0]"


def test_nested_calculation_lists_report_their_exact_place():
    calc = {"civil": {"civil_v2": {"warnings": ["deep"], "parts": [{"errors": ["bad"]}]}}}
    rows = build_warning_register(run_id=RUN, calc_results=calc)["warnings"]
    assert [(r["severity"], r["sources"][0]["location"]) for r in rows] == [
        ("ERROR", "calc_results.civil.civil_v2.parts[0].errors[0]"),
        ("UNSPECIFIED", "calc_results.civil.civil_v2.warnings[0]")]


@pytest.mark.parametrize("inputs", [
    {"documents": [_document(run_id="run-b")]}, {"documents": [_document(run_id=None)]},
    {"engineering_gaps": {"run_id": "run-b", "gaps": []}},
    {"engineering_gaps": {"gaps": [], "evidence_review": {"run_id": "run-b"}}},
    {"validation": {"run_id": "run-b", "warnings": []}},
])
def test_sources_of_another_run_are_rejected(inputs):
    with pytest.raises(WarningRegisterError, match="run"):
        _build([], **inputs)
    with pytest.raises(WarningRegisterError, match="run"):
        build_warning_register(run_id=" ")


@pytest.mark.parametrize("file", [
    "../x.pdf", "a/../../x.pdf", "/etc/x.pdf", "//host/x.pdf", "C:/x.pdf", "C:\\x.pdf", "a\\x.pdf", "javascript:alert(1)",
    "https://host/x.pdf", "http://u:p@host/x.pdf", "a//x.pdf", "./x.pdf", "", " x.pdf", "a\nb.pdf", None, 7,
])
def test_a_path_outside_the_package_loses_its_link_but_never_its_warning(file):
    with pytest.raises(ValueError):
        relative_link(file, 1, "pdf")
    row, = _build([{"code": "PANEL", "message": "m"}], documents=[_document(file=file)])["warnings"]
    assert row["documents"][0]["link"] is None and row["documents"][0]["link_problem"]


@pytest.mark.parametrize(("page", "file", "kind", "expected"), [
    (3, "a.pdf", "pdf", "./a.pdf#page=3"), (0, "a.pdf", "pdf", "./a.pdf"), (True, "a.pdf", "pdf", "./a.pdf"),
    ("3", "a.pdf", "pdf", "./a.pdf"), (None, "a.pdf", "pdf", "./a.pdf"), (3, "a.dxf", "dxf", "./a.dxf"),
    (3, "a.dxf", "pdf", "./a.dxf"), (1, "%2e%2e/a#b?.pdf", "pdf", "./%252e%252e/a%23b%3F.pdf#page=1"),
])
def test_page_fragments_need_a_real_pdf_page(page, file, kind, expected):
    assert relative_link(file, page, kind) == expected


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.links, self.handlers = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.links += [value for key, value in attrs if key in ("href", "src")]
        self.handlers += [key for key, _ in attrs if key.startswith("on")]


def test_html_is_escaped_and_has_no_active_or_remote_content():
    text = '<script>alert(1)</script><img src=x onerror="go()">'
    documents = [_document(name=text, sheet=text, file='a" onclick="x.pdf')]
    register = _build([{"code": "PANEL", "message": text, "entity_id": text}, text], documents=documents)
    page = register_html(register).decode()
    reader = _Reader()
    reader.feed(page)
    assert not {"script", "img", "iframe", "link", "form", "object"} & set(reader.tags) and not reader.handlers
    assert reader.links and all(link.startswith("./") for link in reader.links)
    assert "default-src 'none'" in page and "&lt;script&gt;" in page
    assert {row["text"] for row in register["warnings"]} == {text}


def test_equal_inputs_give_equal_bytes_and_inputs_are_not_changed():
    warnings = [{"b": 2, "message": "z", "values": [1.5, float("inf")]}, "a", {"message": "z", "b": 2, "values": [1.5, float("inf")]}]
    documents, gaps = [_document()], {"gaps": [{"code": HOST, "message": "m", "severity": "blocking", "file_name": "P.dxf"}]}
    before = repr((warnings, documents, gaps))
    first = _build(warnings, documents=documents, engineering_gaps=gaps, spec_json={})
    second = _build(deepcopy(warnings), documents=deepcopy(documents), engineering_gaps=deepcopy(gaps), spec_json={})
    assert register_json(first) == register_json(second) and register_html(first) == register_html(second)
    assert repr((warnings, documents, gaps)) == before
    assert json.loads(register_json(first))["counts"]["records"] == 4


def test_closed_gaps_are_listed_apart_with_the_assumed_value():
    closed = {"code": "SANITARY_ROUTE_TAKEOFF_SOURCE_GAP", "basis": "axes match", "remaining": "quotation", "assumptions": [
        {"name": "allowance", "status": "ASSUMED", "value": 10, "unit": "%", "source": "rule", "reason": "cutting"}]}
    ledger = {"gaps": [{"code": HOST, "message": "m", "severity": "blocking"}],
              "evidence_review": {"run_id": RUN, "resolved": [closed], "withheld": {"X": "differs"}}}
    register = build_warning_register(run_id=RUN, engineering_gaps=ledger)
    assert register["counts"]["total"] == 1 and register["counts"]["resolved_preliminary"] == 1
    assert register["resolved"] == [closed] and register["withheld"] == {"X": "differs"}
    page = register_html(register).decode()
    assert "ASSUMED · allowance = 10 %" in page and "ไม่ใช่การรับรองแบบ" in page


def test_roof_gap_register_preserves_plane_identity_once_per_open_code():
    from app.services.generators.cad_package_contract import _architecture_contract

    structure = "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"
    envelope = "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT"
    fascia = "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT"
    planes = [
        {"id": "home", "label": "R1", "properties": {"gaps": [structure, envelope, structure]}},
        {"id": "garage", "plane_label": "R2-CARPORT",
         "properties": {"gaps": [structure, fascia], "edge_trim": {"gaps": [fascia]}}},
    ]
    source = {"roof": {"planes": list(reversed(planes))}}
    before = deepcopy(source)
    architecture = _architecture_contract(source, (1,))
    gaps = [gap.to_payload() for gap in architecture.gaps]
    assert source == before
    assert all("roof_planes" not in gap for gap in gaps if gap["code"].startswith("ARCH_"))
    ledger = {"gaps": [gap for gap in gaps if gap["code"] in (structure, envelope, fascia)]}
    register = _build(engineering_gaps=ledger)
    assert len(ledger["gaps"]) == register["counts"]["total"] == 3
    rows = {row["code"]: row for row in json.loads(register_json(register))["warnings"]}
    home = {"roof_plane_id": "home", "label": "R1"}
    garage = {"roof_plane_id": "garage", "label": "R2-CARPORT"}
    assert rows[structure]["roof_planes"] == [home, garage]
    assert rows[envelope]["roof_planes"] == [home]
    assert rows[fascia]["roof_planes"] == [garage]
    assert all(row["severity"] == "BLOCKING" and row["raw"]["blocks_final"] for row in rows.values())
    assert "R1 · home<br>R2-CARPORT · garage" in register_html(register).decode()


def test_unknown_selectors_are_rejected_instead_of_ignored():
    for covers in ([{}], [{"name": "E4"}], ["PANEL"]):
        with pytest.raises(WarningRegisterError, match="selector"):
            _build([], documents=[_document(covers=covers)])


def test_brief_asks_only_for_missing_answers_and_a_customer_value_wins():
    codes = {"ROOF_DRAFT_DESIGN_ENGINEER_REVIEW"}
    asked = {row["id"]: row for row in brief_questions(codes, {})}
    assert asked["roof_covering"]["assumption"]["status"] == "ASSUMED" and asked["roof_covering"]["brief_path"] == "roof.material"
    # The owner chose Bangkok as the reference location of the roof wind. It is still an open question.
    assert asked["province"]["assumption"]["status"] == "ASSUMED" and asked["province"]["brief_path"] == "site.province"
    assert asked["province"]["assumption"]["value"] == "กรุงเทพมหานคร" and asked["province"]["brief_status"] == "FIELD_EXISTS"
    supplied = {"site": {"province": {"value": "เชียงใหม่", "source": "user"}}}
    assert "province" not in {row["id"] for row in brief_questions(codes, supplied)}
    stair, = (row for row in brief_questions({"ARCH_STAIR_DETAIL_SOURCE_GAP"}, {}) if row["id"] == "stair_finish")
    assert stair["assumption"]["status"] == "NO_DEFAULT" and stair["brief_status"] == "FIELD_MISSING"
    assert "sanitary_products" not in asked
    for answer in ({"brief_configuration": {"fields": {"roof.material": {"value": "clay_tile", "source": "card"}}}},
                   {"roof": {"material": {"value": "clay_tile", "source": "user"}}}):
        assert customer_answer(answer, "roof.material") == "clay_tile"
        assert "roof_covering" not in {row["id"] for row in brief_questions(codes, answer)}
    default = {"roof": {"material": {"value": "metal_sheet", "source": "system_default"}}}
    assert "roof_covering" in {row["id"] for row in brief_questions(codes, default)}


def test_engineering_inputs_are_never_customer_questions_and_unknown_codes_stay_unknown():
    assert gap_owner("SOMETHING_NEW") == (("UNKNOWN",), None)
    engineer_only = {code for code, (owners, _) in GAPS.items() if owners == ("ENGINEER",)}
    asked = {code for item in QUESTIONS for code in item["codes"]}
    assert "stair_coordination_source_gap" in engineer_only and "stair_coordination_source_gap" not in asked
    assert all(item["source"] and item["reason"] for item in QUESTIONS if item["assumed"] is not None)


def test_every_code_from_the_twelve_reviewed_runs_has_an_owner_and_thai_reason():
    reviewed = {
        "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW", "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT",
        "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT", "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT",
        "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT", "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT", "ARCH_STAIR_DETAIL_SOURCE_GAP",
        "SANITARY_ROUTE_TAKEOFF_SOURCE_GAP", HOST, "SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
        "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP", "STRUCTURAL_PRELIMINARY_ONLY", "stair_coordination_source_gap",
        "ROOF_DRAFT_DESIGN_ENGINEER_REVIEW"}
    assert reviewed <= GAPS.keys()
    assert all(GAPS[code][0] and any("\u0e00" <= char <= "\u0e7f" for char in GAPS[code][1]) for code in reviewed)
