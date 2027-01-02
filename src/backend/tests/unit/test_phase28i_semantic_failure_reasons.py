"""The CAD acceptance proof must explain a failure without changing its gate."""
from copy import deepcopy

from app.services.generators.drawing_sheet_scorecard import semantic_failure_reasons


def test_semantic_reasons_expose_hard_failures_above_the_score_threshold():
    report = {
        "schema": "scaffold.drawing_sheet_scorecards/3",
        "errors": ["prior error", "summary"],
        "failure_details": [{
            "layout_name": "SECTION-B-B",
            "dxf_file": "dxf/floor-1.dxf",
            "semantic_presence_score": 92.86,
            "required_score": 80.0,
            "failed_criteria": [{"name": "no_unresolved_source_markers"}],
            "failed_categories": {},
            "hard_failures": ["unresolved_source_markers"],
            "source_gap_codes": ["ARCH_STAIR_DETAIL_SOURCE_GAP", "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"],
        }],
    }
    original = deepcopy(report)
    reasons = semantic_failure_reasons(report)
    assert report == original
    assert reasons[:2] == ["prior error", "summary"]
    assert reasons[2] == (
        "dxf/floor-1.dxf [SECTION-B-B]: score=92.86 (minimum 80.0) | "
        "criteria=no_unresolved_source_markers | hard failures=unresolved_source_markers | "
        "source gaps=ARCH_STAIR_DETAIL_SOURCE_GAP, ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"
    )


def test_semantic_reasons_expose_failed_category_without_source_gaps():
    report = {
        "schema": "scaffold.drawing_sheet_scorecards/3",
        "errors": [],
        "failure_details": [{
            "layout_name": "ELEV-EAST",
            "dxf_file": "dxf/floor-1.dxf",
            "semantic_presence_score": 75.0,
            "required_score": 80.0,
            "failed_criteria": [{"name": "roof_profile"}],
            "failed_categories": {"geometry": {"percent": 50.0, "minimum": 80.0}},
            "hard_failures": [],
            "source_gap_codes": [],
        }],
    }
    assert semantic_failure_reasons(report) == [
        "dxf/floor-1.dxf [ELEV-EAST]: score=75.0 (minimum 80.0) | "
        "criteria=roof_profile | geometry=50.0% (minimum 80.0%)"
    ]


def test_semantic_reasons_preserve_legacy_and_non_sheet_errors():
    assert semantic_failure_reasons({
        "schema": "scaffold.drawing_sheet_scorecards/2",
        "errors": ["old reason"],
        "failure_details": [{"layout_name": "SECTION-A-A"}],
    }) == ["old reason"]
    assert semantic_failure_reasons({
        "schema": "scaffold.drawing_sheet_scorecards/3",
        "errors": ["missing file"],
        "failure_details": [],
    }) == ["missing file"]


def test_fascia_boq_context_requires_matching_review_and_preserves_the_drawing_failure():
    from app.services.generators.source_gap_evidence import FASCIA_PRICE, ResolvedGap, SourceGapReview

    marker = {
        "dxf_file": "dxf/floor-1.dxf", "layout_name": "SECTION-A-A",
        "semantic_presence_score": 92.86, "required_score": 80.0,
        "failed_criteria": [{"name": "no_unresolved_source_markers"}],
        "failed_categories": {}, "hard_failures": ["unresolved_source_markers"],
        "source_gap_codes": [FASCIA_PRICE, "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT"],
    }
    report = {
        "schema": "scaffold.drawing_sheet_scorecards/3", "errors": ["prior error"],
        "failure_details": [marker, dict(marker, layout_name="ROOF-PLAN", source_gap_codes=["OTHER"])],
    }
    original = deepcopy(report)
    resolved = ResolvedGap(FASCIA_PRICE, "A-ARCH.dxf", "edge_trim", "BOQ", {}, remaining="Quotation pending.")
    review = SourceGapReview("run-a", (resolved,))
    baseline = semantic_failure_reasons(report)
    result = semantic_failure_reasons(report, gap_review=review, design_run_id="run-a")
    assert result[1].startswith(baseline[1] + " | ")
    assert "PROVISIONAL" in result[1] and "Quotation pending." in result[1]
    assert result[0] == baseline[0] and result[2:] == baseline[2:]
    assert semantic_failure_reasons(report, gap_review=review) == baseline
    assert semantic_failure_reasons(report, gap_review=review, design_run_id="run-b") == baseline
    withheld = SourceGapReview("run-a", withheld={FASCIA_PRICE: "Quantity mismatch"})
    assert semantic_failure_reasons(report, gap_review=withheld, design_run_id="run-a") == baseline
    assert report == original
