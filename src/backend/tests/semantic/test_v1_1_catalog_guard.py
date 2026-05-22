"""Guard: v1.1 DoD document catalog vs program reality.

This test ensures that SCAFFOLD_DEFINITION_OF_DONE_v1.1.md requirements
do not silently vanish into @future skip or missing generators.

RULES:
  - Every v1.1 current document MUST have EITHER:
    (a) a working generator in DOCUMENT_GENERATORS, OR
    (b) a justified @future skip with owner + milestone target, OR
    (c) a documented gap in this file's JUSTIFIED_GAPS table

  - If a document has NONE of the above → this test FAILS.
  - If a document has (b) or (c) but the milestone has passed → this test FAILS.

This test is the "barking dog" that prevents v1.1 scope from rotting.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

# ── v1.1 DoD Document Catalog (SCAFFOLD_DEFINITION_OF_DONE_v1.1.md §1.2) ──────
# Source of truth: DoD v1.1 Lock 2 — 22 documents across 4 disciplines.

V1_1_REQUIRED_DOCUMENTS: dict[str, dict[str, str]] = {
    # Architecture (A) — 7 documents
    #   System codes below are sourced from DOCUMENT_GENERATORS (exports.py:89-111).
    #   Docs without a generator use the DoD ID as code (falls through to JUSTIFIED_GAPS).
    "A1": {"code": "FLR-PLAN-PDF", "name": "Floor Plans", "discipline": "Architecture"},
    "A2": {"code": "A2", "name": "Elevations", "discipline": "Architecture"},
    "A3": {"code": "A3", "name": "Door Schedule", "discipline": "Architecture"},
    "A4": {"code": "A4", "name": "Window Schedule", "discipline": "Architecture"},
    "A5": {"code": "BOQ-ARCH", "name": "Architecture BOQ", "discipline": "Architecture"},
    "A6": {"code": "A6", "name": "Building Sections", "discipline": "Architecture"},
    "A7": {"code": "A7", "name": "Roof Plan", "discipline": "Architecture"},
    # Electrical (E) — 5 documents
    "E1": {"code": "SLD", "name": "Single Line Diagram + Panel Schedule", "discipline": "Electrical"},
    "E2": {"code": "LOAD-SCHEDULE", "name": "Load Schedule", "discipline": "Electrical"},
    "E3": {"code": "E3", "name": "Lighting RCP", "discipline": "Electrical"},
    "E4": {"code": "E4", "name": "Receptacle Plan", "discipline": "Electrical"},
    "E5": {"code": "AUTOLISP", "name": "AutoLISP Script", "discipline": "Electrical"},
    # Civil (C) — 4 documents
    "C1": {"code": "STR-CALC", "name": "Structural Calculation", "discipline": "Civil"},
    "C2": {"code": "REBAR-SCHEDULE", "name": "Rebar Schedule", "discipline": "Civil"},
    "C3": {"code": "C3", "name": "Load Combinations", "discipline": "Civil"},
    "C4": {"code": "C4", "name": "Foundation Plan", "discipline": "Civil"},
    # Sanitary (S) — 3 documents
    "S1": {"code": "PIPE-LAYOUT", "name": "Pipe Layout", "discipline": "Sanitary"},
    "S2": {"code": "FIXTURE-SCHEDULE", "name": "Fixture Schedule", "discipline": "Sanitary"},
    "S3": {"code": "PUMP-CALC", "name": "Pump & Tank Calculation", "discipline": "Sanitary"},
    # Cross-Discipline (X) — 3 documents (v1.0 had 2, v1.1 added X3)
    "X1": {"code": "OWNER-SUMMARY", "name": "Project Summary", "discipline": "Cross"},
    "X2": {"code": "X2", "name": "Validation Report", "discipline": "Cross"},
    "X3": {"code": "X3", "name": "Site Plan", "discipline": "Cross"},
}

# ── Justified Gaps ─────────────────────────────────────────────────────────────
# Documents that don't have generators yet BUT have a justified milestone target
# per SCAFFOLD_DEFINITION_OF_DONE_v1.1.md §10.
#
# Format: doc_id → {owner, milestone, target_date, reason}
# If the target_date has passed, the justification expires and the test FAILS.

JUSTIFIED_GAPS: dict[str, dict[str, str]] = {
    # Architecture (A) gaps
    "A2": {
        "owner": "M3",
        "milestone": "Elevation + Section Generator (DoD §10.1)",
        "target_date": "2026-09-15",
        "reason": "Requires elevation projection from floor plan data — DoD §10.1 M3 explicitly calls A2 Elevations",
    },
    "A3": {
        "owner": "M2",
        "milestone": "DXF Generator Enhancement (DoD §10.1)",
        "target_date": "2026-08-01",
        "reason": "Requires door schedule generator + door placement data in DB schema — M2 adds door/window blocks + openings",
    },
    "A4": {
        "owner": "M2",
        "milestone": "DXF Generator Enhancement (DoD §10.1)",
        "target_date": "2026-08-01",
        "reason": "Requires window schedule generator + window placement data in DB schema — M2 adds door/window blocks + openings",
    },
    "A6": {
        "owner": "M3",
        "milestone": "Elevation + Section Generator (DoD §10.1)",
        "target_date": "2026-09-15",
        "reason": "Requires section-cut logic + wall topology — NEW in v1.1, explicitly listed in M3 (+2wk)",
    },
    "A7": {
        "owner": "M3.5",
        "milestone": "New Document Generators (DoD §10.1 M3.5)",
        "target_date": "2026-09-30",
        "reason": "Requires roof geometry data — NEW in v1.1, explicitly listed in M3.5",
    },
    # Electrical (E) gaps — unchanged from v1.0, need dedicated generators
    "E3": {
        "owner": "M3.5",
        "milestone": "New Document Generators (DoD §10.1 M3.5)",
        "target_date": "2026-09-30",
        "reason": "Lighting RCP requires fixture placement + ceiling grid — planned for M3.5 generator sprint",
    },
    "E4": {
        "owner": "M3.5",
        "milestone": "New Document Generators (DoD §10.1 M3.5)",
        "target_date": "2026-09-30",
        "reason": "Receptacle plan requires outlet placement data — planned for M3.5 generator sprint",
    },
    # Civil (C) gaps
    "C3": {
        "owner": "M3.5",
        "milestone": "New Document Generators (DoD §10.1 M3.5)",
        "target_date": "2026-09-30",
        "reason": "Load combinations PDF — part of structural calculation output, planned for M3.5",
    },
    "C4": {
        "owner": "M3.5",
        "milestone": "New Document Generators (DoD §10.1 M3.5)",
        "target_date": "2026-09-30",
        "reason": "Requires foundation/soil data — NEW in v1.1, explicitly listed in M3.5",
    },
    # Cross-Discipline (X) gaps
    "X2": {
        "owner": "M5",
        "milestone": "4 Disciplines Integration Test (DoD §10.1 M5)",
        "target_date": "2026-11-01",
        "reason": "Validation report aggregates all 21 discipline outputs — planned M5 (all docs pass §4 criteria)",
    },
    "X3": {
        "owner": "M3.5",
        "milestone": "New Document Generators (DoD §10.1 M3.5)",
        "target_date": "2026-09-30",
        "reason": "Requires site boundary/lot polygon data — NEW in v1.1, explicitly listed in M3.5",
    },
}


def _validate_justified_gaps() -> list[str]:
    """Validate every JUSTIFIED_GAPS entry has valid fields.

    Returns a list of error messages for invalid entries. Empty list = all valid.
    """
    import re
    from datetime import date as dt_date

    errors: list[str] = []
    iso_date_re = re.compile(r"^\d{4}-\d{2}-\d{2}$")

    for doc_id, gap in JUSTIFIED_GAPS.items():
        # Check all required fields exist
        for field in ("owner", "milestone", "target_date", "reason"):
            if field not in gap or not gap[field]:
                errors.append(
                    f"{doc_id}: missing or empty required field '{field}'"
                )

        if not errors:
            # target_date must be a valid ISO date string
            target_str = gap.get("target_date", "")
            if not iso_date_re.match(target_str):
                errors.append(
                    f"{doc_id}: target_date '{target_str}' is not a valid ISO date (YYYY-MM-DD)"
                )
            else:
                try:
                    dt_date.fromisoformat(target_str)
                except ValueError:
                    errors.append(
                        f"{doc_id}: target_date '{target_str}' is not a valid calendar date"
                    )

            # owner should be an accountable entity. Pure milestone IDs like "M3"
            # are acceptable ONLY if the milestone field provides the full description.
            owner = gap.get("owner", "")
            milestone = gap.get("milestone", "")
            if re.match(r"^M\d+(\.\d+)?$", owner) and (
                not milestone or not milestone.strip()
            ):
                errors.append(
                    f"{doc_id}: owner '{owner}' is a milestone ID but milestone "
                    f"field is empty — must provide full milestone description"
                )

    return errors


def _get_document_generator_codes() -> set[str]:
    """Extract DOCUMENT_GENERATOR keys from exports.py WITHOUT importing it.

    Importing app.services.exports triggers the full SQLAlchemy engine creation
    chain, which fails on runners without PostgreSQL (e.g. DO droplet).
    Parsing the source file avoids the DB dependency entirely.
    """
    import ast

    exports_path = (
        Path(__file__).parent.parent.parent
        / "app" / "services" / "exports.py"
    )
    if not exports_path.exists():
        return set()

    try:
        tree = ast.parse(exports_path.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return set()

    for node in ast.walk(tree):
        dict_value: ast.Dict | None = None

        # Handle both plain assignment and annotated assignment
        #   DOCUMENT_GENERATORS = { ... }           → ast.Assign
        #   DOCUMENT_GENERATORS: dict[str, Any] = { ... } → ast.AnnAssign
        if isinstance(node, ast.Assign):
            if (
                len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "DOCUMENT_GENERATORS"
                and isinstance(node.value, ast.Dict)
            ):
                dict_value = node.value
        elif isinstance(node, ast.AnnAssign):
            if (
                isinstance(node.target, ast.Name)
                and node.target.id == "DOCUMENT_GENERATORS"
                and isinstance(node.value, ast.Dict)
            ):
                dict_value = node.value

        if dict_value is not None:
            codes: set[str] = set()
            for key in dict_value.keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    codes.add(key.value)
            return codes

    return set()


def _get_future_skip_test_names() -> set[str]:
    """Parse test_future_document_quality.py and return test function names."""
    future_tests: set[str] = set()
    try:
        test_path = Path(__file__).parent / "test_future_document_quality.py"
        if test_path.exists():
            content = test_path.read_text(encoding="utf-8")
            for line in content.splitlines():
                line = line.strip()
                if line.startswith("def test_") and "(" in line:
                    name = line.split("(")[0].replace("def ", "")
                    future_tests.add(name)
    except (OSError, UnicodeDecodeError):
        pass
    return future_tests


# ── Guard Tests ────────────────────────────────────────────────────────────────


def test_v1_1_every_required_doc_has_generator_or_justified_gap() -> None:
    """GUARD: Every v1.1 DoD document must have a generator or a justified gap.

    This test FAILS if:
      - A v1.1 document has NO generator AND NO justified gap entry
      - This means the requirement silently vanished.
    """
    generator_codes = _get_document_generator_codes()

    # Map DoD doc codes to generator codes (some generators serve multiple docs)
    # BOQ-DW serves both A3 (Door Schedule) and A4 (Window Schedule) content
    # but it's a BOQ, not a proper schedule generator. We only count it as partial.
    code_served_by_generator: dict[str, bool] = {}
    for doc_id, doc_info in V1_1_REQUIRED_DOCUMENTS.items():
        code = doc_info["code"]
        code_served_by_generator[doc_id] = code in generator_codes

    missing_without_justification: list[str] = []
    for doc_id, doc_info in V1_1_REQUIRED_DOCUMENTS.items():
        has_generator = code_served_by_generator[doc_id]
        has_justification = doc_id in JUSTIFIED_GAPS
        if not has_generator and not has_justification:
            missing_without_justification.append(
                f"{doc_id} ({doc_info['code']}) — {doc_info['name']} "
                f"[{doc_info['discipline']}]"
            )

    assert not missing_without_justification, (
        f"v1.1 DoD documents WITHOUT generator AND WITHOUT justified gap:\n"
        + "\n".join(f"  ❌ {m}" for m in missing_without_justification)
        + "\n\nEither implement the generator or add a JUSTIFIED_GAPS entry "
        + "with owner, milestone, target_date, and reason."
    )


def test_v1_1_justified_gaps_have_not_expired() -> None:
    """GUARD: Justified gaps whose target_date has passed must be resolved.

    This test FAILS if:
      - A justified gap's target_date is in the past
      - And the document still has no generator
      - Or any gap entry has missing/invalid fields

    This prevents perpetual "we'll do it later" from hiding scope rot.
    """
    from datetime import date

    gap_validation_errors = _validate_justified_gaps()
    assert not gap_validation_errors, (
        "JUSTIFIED_GAPS entries with invalid or missing fields:\n"
        + "\n".join(f"  ❌ {e}" for e in gap_validation_errors)
    )

    generator_codes = _get_document_generator_codes()
    today = date.today()

    expired_gaps: list[str] = []
    resolved_gaps: list[str] = []
    for doc_id, gap in JUSTIFIED_GAPS.items():
        doc_code = V1_1_REQUIRED_DOCUMENTS.get(doc_id, {}).get("code", "?")
        if doc_code in generator_codes:
            resolved_gaps.append(
                f"{doc_id} ({doc_code}) — RESOLVED! "
                f"Generator exists. Remove from JUSTIFIED_GAPS table."
            )
            continue

        target_str = gap.get("target_date", "")
        if not target_str:
            expired_gaps.append(
                f"{doc_id} — empty target_date in JUSTIFIED_GAPS"
            )
            continue
        try:
            target_date = date.fromisoformat(target_str)
        except ValueError:
            expired_gaps.append(
                f"{doc_id} — invalid target_date '{target_str}' in JUSTIFIED_GAPS"
            )
            continue

        if target_date < today:
            expired_gaps.append(
                f"{doc_id} ({doc_code}) — GAP EXPIRED on {target_str}. "
                f"Owner: {gap.get('owner', '?')}, Milestone: {gap.get('milestone', '?')}. "
                f"Either implement or extend target_date with justification."
            )

    # Resolved gaps MUST fail — stale entries should be cleaned up
    assert not resolved_gaps, (
        f"JUSTIFIED_GAPS entries whose generators now exist — remove them:\n"
        + "\n".join(f"  ✅ {r}" for r in resolved_gaps)
    )

    assert not expired_gaps, (
        f"v1.1 justified gaps that have EXPIRED:\n"
        + "\n".join(f"  ⚠️ {g}" for g in expired_gaps)
    )


def _get_skip_reason_for_test(
    content: str, test_name: str
) -> str | None:
    """Parse the @pytest.mark.skip(reason=...) decorator for a specific test.

    Returns the reason string, or None if no skip decorator is found.
    """
    import ast

    lines = content.splitlines()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("def ") and test_name in stripped:
            # Walk backwards to find @pytest.mark.skip(reason=...)
            # Skip blank lines so we don't stop at whitespace between decorator and function
            for j in range(i - 1, -1, -1):
                decorator_line = lines[j].strip()
                if not decorator_line:
                    continue
                if not decorator_line.startswith("@"):
                    break
                if "@pytest.mark.skip" in decorator_line:
                    # Extract the reason argument — could be multi-line
                    # Collect all decorator lines
                    decorator_text = decorator_line
                    if "(" in decorator_line and ")" not in decorator_line:
                        # Multi-line decorator — collect continuation lines
                        for k in range(j + 1, i):
                            cont_line = lines[k].strip()
                            decorator_text += cont_line
                            if ")" in cont_line:
                                break
                    # Parse with ast to extract kwargs
                    try:
                        # Find the (reason="...") part
                        paren_start = decorator_text.index("(")
                        paren_end = decorator_text.rindex(")")
                        args_text = decorator_text[paren_start + 1:paren_end]
                        # Parse as Python keyword arguments to dict()
                        node = ast.parse(
                            f"dict({args_text})", mode="eval"
                        ).body
                        # ast.parse("dict(reason='x')") produces a Call node, not a Dict node
                        if isinstance(node, ast.Call):
                            for kw in node.keywords:
                                if (
                                    isinstance(kw.arg, str)
                                    and kw.arg == "reason"
                                    and isinstance(kw.value, ast.Constant)
                                ):
                                    return str(kw.value.value)
                        elif isinstance(node, ast.Dict):
                            for key_node, value_node in zip(
                                node.keys, node.values
                            ):
                                if (
                                    isinstance(key_node, ast.Constant)
                                    and key_node.value == "reason"
                                    and isinstance(value_node, ast.Constant)
                                ):
                                    return str(value_node.value)
                    except (ValueError, SyntaxError, AttributeError):
                        pass
                    return None
    return None


def test_v1_1_no_unguarded_future_skips_for_current_requirements() -> None:
    """GUARD: @future skip tests that cover v1.1 current items must be justified.

    This test cross-checks test_future_document_quality.py skip reasons
    against v1.1 requirements. If a future test covers something that
    v1.1 makes CURRENT but the skip reason doesn't reference a milestone
    or owner, it FAILS.
    """
    test_path = Path(__file__).parent / "test_future_document_quality.py"
    assert test_path.exists(), (
        "test_future_document_quality.py not found — guard is broken. "
        "Future skip tests must be verifiable."
    )

    content = test_path.read_text(encoding="utf-8")
    all_future_tests = _get_future_skip_test_names()
    assert all_future_tests, (
        "test_future_document_quality.py exists but no test functions found."
    )

    # These @future tests cover items that v1.1 makes current.
    # Each MUST have a skip reason referencing a milestone target.
    V1_1_SENSITIVE_TESTS: dict[str, str] = {
        "test_architecture_door_and_window_schedules_match_brief": (
            "A3/A4 Door/Window Schedule are v1.1 CURRENT (§3.1). "
            "Skip reason must reference M2 milestone and DB schema dependency."
        ),
        "test_pdf_floor_plan_embeds_sarabun_font_when_font_asset_exists": (
            "F7 Sarabun font — v1.1 Thai permit output requires Thai-capable fonts (§4). "
            "Skip reason must reference Sarabun implementation timeline. "
            "GA target is 2027-03-01 per DoD §10.1."
        ),
        "test_zip_manifest_hashes_match_archive_entries": (
            "ZIP manifest checksum — v1.1 §4 format integrity. "
            "Skip reason must reference checksum implementation plan."
        ),
        "test_xlsx_exports_preserve_formulas_units_and_totals": (
            "BOQ XLSX formulas — v1.1 §4 format requirements. "
            "Skip reason must reference formula implementation status."
        ),
    }

    MILESTONE_KEYWORDS = [
        "M2", "M3", "M3.5", "M5", "milestone",
        "2026-08", "2026-09", "2026-11", "2027",
    ]

    unguarded: list[str] = []
    for test_name, requirement in V1_1_SENSITIVE_TESTS.items():
        if test_name not in all_future_tests:
            unguarded.append(
                f"{test_name} — NOT FOUND in @future tests. "
                f"Was it deleted? {requirement}"
            )
            continue

        # Parse the skip reason for THIS specific test function only
        skip_reason = _get_skip_reason_for_test(content, test_name)
        if skip_reason is None:
            unguarded.append(
                f"{test_name} — no @pytest.mark.skip(reason=...) decorator found. "
                f"{requirement}"
            )
            continue

        # Check the skip reason references a milestone/owner
        has_milestone_ref = any(
            keyword.lower() in skip_reason.lower()
            for keyword in MILESTONE_KEYWORDS
        )
        if not has_milestone_ref:
            unguarded.append(
                f"{test_name} — skip reason '{skip_reason}' "
                f"lacks milestone/owner reference. {requirement}"
            )

    assert not unguarded, (
        "@future skip tests that need milestone references:\n"
        + "\n".join(f"  ⚠️ {u}" for u in unguarded)
        + "\n\nAdd milestone/owner references to each @pytest.mark.skip(reason=...) "
        + "decorator to justify why the v1.1 current requirement is deferred."
    )


# ── Sarabun Font Gap ────────────────────────────────────────────────────────────
# Sarabun TTF must be bundled before GA (M9 2027-03-01) for Thai-capable output.
# See SCAFFOLD_DEFINITION_OF_DONE_v1.1.md §4 and §10.1 M9.
# This gap is tracked here rather than in JUSTIFIED_GAPS because it's a font
# dependency, not a generator gap — but it must NOT be silently forgotten.

SARABUN_GAP: dict[str, str] = {
    "owner": "Font Asset Pipeline (DoD §10.1 M9)",
    "milestone": "GA Launch Criteria (M9 2027-03-01)",
    "target_date": "2027-03-01",
    "reason": (
        "Sarabun TTF must be bundled for Thai-readable PDF output. "
        "Helvetica (current fallback) produces tofu boxes for Thai glyphs. "
        "Per DoD §4: 'All PDF text must be readable in Thai.' "
        "Per DoD §10.1 M9: GA Launch requires mojibake-free output."
    ),
}


def test_v1_1_sarabun_font_gap_is_tracked() -> None:
    """GUARD: Sarabun font implementation must not be silently forgotten.

    v1.1 §4 + Thai Building Control Act require Thai-readable output.
    Sarabun TTF must be bundled before GA (M9 2027-03-01).
    This test FAILS if the PDF generator uses Helvetica with NO Sarabun
    mention — meaning the gap is invisible and would rot.
    """
    # Validate SARABUN_GAP has all required fields
    for field in ("owner", "milestone", "target_date", "reason"):
        assert field in SARABUN_GAP and SARABUN_GAP[field], (
            f"SARABUN_GAP missing required field '{field}'"
        )

    # Check that floor_plan_pdf_generator.py doesn't use Helvetica without comment
    # Test lives at tests/semantic/ → go up 3 dirs to reach src/backend/
    gen_path = (
        Path(__file__).parent.parent.parent
        / "app" / "services" / "generators" / "floor_plan_pdf_generator.py"
    )
    assert gen_path.exists(), (
        f"floor_plan_pdf_generator.py not found at {gen_path}"
    )

    content = gen_path.read_text(encoding="utf-8")

    uses_helvetica = "Helvetica" in content
    has_sarabun_todo = "Sarabun" in content or "sarabun" in content or "THAI_FONT" in content

    if uses_helvetica and not has_sarabun_todo:
        # Critical: Helvetica used with NO Sarabun mention — gap is invisible
        assert False, (
            "floor_plan_pdf_generator.py uses Helvetica with NO Sarabun fallback "
            "or TODO comment. Thai output will render as tofu boxes.\n"
            "Fix: Add a # TODO: Sarabun comment or implement TTFont registration.\n"
            f"Gap owner: {SARABUN_GAP['owner']}\n"
            f"Target: {SARABUN_GAP['target_date']} ({SARABUN_GAP['milestone']})"
        )
    elif uses_helvetica and has_sarabun_todo:
        # Gap is at least acknowledged in code
        print(
            "INFO: Helvetica in use, Sarabun gap acknowledged in code. "
            "Ensure SARABUN_GAP is addressed before GA."
        )


def test_v1_1_total_document_count_matches_dod() -> None:
    """GUARD: The number of documents in this guard must match DoD v1.1 §1.2.

    DoD v1.1 Lock 2: 21 documents claimed, but actual listed item count is 22
    (Architecture lists A1-A7 = 7, not the stated "6"). We assert the *listed*
    count (22) per the actual catalog. See addendum v2 summary:
       Architecture 5→7, Electrical 5→5, Civil 3→4, Sanitary 3→3, Cross 2→3
       Total = 7+5+4+3+3 = 22
    """
    assert len(V1_1_REQUIRED_DOCUMENTS) == 22, (
        f"DoD v1.1 lists 22 documents (A1-A7=7, E1-E5=5, C1-C4=4, "
        f"S1-S3=3, X1-X3=3), but V1_1_REQUIRED_DOCUMENTS has "
        f"{len(V1_1_REQUIRED_DOCUMENTS)}. "
        f"Check SCAFFOLD_DEFINITION_OF_DONE_v1.1.md §1.2 + "
        f"SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md and update this test. "
        f"Note: DoD §1.2 text says '21 documents' but lists 22 items — "
        f"the header '6 documents' for Architecture is a typo (should be 7)."
    )

    # Verify discipline counts match actual listed items
    disciplines = {}
    for doc_info in V1_1_REQUIRED_DOCUMENTS.values():
        d = doc_info["discipline"]
        disciplines[d] = disciplines.get(d, 0) + 1

    assert disciplines.get("Architecture", 0) == 7, (
        f"Architecture should have 7 docs (A1-A7), "
        f"got {disciplines.get('Architecture', 0)}"
    )
    assert disciplines.get("Electrical", 0) == 5, (
        f"Electrical should have 5 docs (E1-E5), "
        f"got {disciplines.get('Electrical', 0)}"
    )
    assert disciplines.get("Civil", 0) == 4, (
        f"Civil should have 4 docs (C1-C4), "
        f"got {disciplines.get('Civil', 0)}"
    )
    assert disciplines.get("Sanitary", 0) == 3, (
        f"Sanitary should have 3 docs (S1-S3), "
        f"got {disciplines.get('Sanitary', 0)}"
    )
    assert disciplines.get("Cross", 0) == 3, (
        f"Cross-Discipline should have 3 docs (X1-X3), "
        f"got {disciplines.get('Cross', 0)}"
    )
