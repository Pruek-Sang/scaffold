# Document Semantic Tests — Per Discipline

**Document:** `02_DOCUMENT_SEMANTIC_TESTS.md`
**Status:** Semantic checks and negative controls exist. Document acceptance remains open. [Evidence tracker #44](https://github.com/Pruek-Sang/scaffold/issues/44)
**Depends on:** `01_LINEAGE_AND_SCENARIO_MATRIX.md`
**Estimated Effort:** 5-6 days (largest wave)

---

## Table of Contents

```
0. Why This File Exists
1. The Assertion Contract per Format
2. PDF Semantic Tests (Architecture A1-A5)
3. PDF Semantic Tests (Electrical E1-E5)
4. PDF Semantic Tests (Sanitary S1-S3)
5. PDF Semantic Tests (Civil C1-C3)
6. PDF Semantic Tests (Cross X1-X2)
7. XLSX Semantic Tests
8. DXF Semantic Tests
9. ZIP Manifest Tests
10. Mojibake Guard (English-first enforcement)
11. PDF/A Validation
12. @future Tests (Construction-Ready Roadmap)
13. Refactor Recommendation (HTML / YAML Hybrid)
14. Acceptance Criteria
15. Common Pitfalls
```

---

## 0. Why This File Exists

The existing semantic tests check format validity (PDF starts with `%PDF-`) and basic metadata. This file extends them to assert **content match against the Brief**.

```
Existing pass condition:           This file's pass condition:
- File is a valid PDF              - PDF text contains "north" (Brief said north)
- File has metadata                - PDF has audit tag in XMP
- File is downloadable             - PDF byte size > N + < M
                                   - PDF parses without warnings
                                   - PDF audit_tag matches lineage chain
                                   - PDF page count matches expected
                                   - PDF must NOT contain "south" (Brief did not say south)
```

This is what turns "tests are green" into "documents are correct".

---

## 1. The Assertion Contract per Format

### 1.1 Universal Assertions (every export)

```
1. File downloads successfully (HTTP 200)
2. File byte length > 0 and < 50 MB (sanity bounds)
3. File extension matches Content-Type header
4. SHA-256 hash matches export.metadata.sha256 (if recorded)
5. File parses with the appropriate library
6. Audit tag SCAFFOLD-RUN:... is present (in metadata, header, or content)
7. Audit tag IDs match the lineage chain captured by LineageBuilder
```

### 1.2 Format-Specific Universal Assertions

```
PDF:
- Starts with "%PDF-" (1.x or 2.x)
- pypdf can open without exceptions
- At least 1 page
- Text extraction returns non-empty string for at least 1 page
- XMP metadata contains "SCAFFOLD" (in producer or custom namespace)

XLSX:
- Starts with PK signature (ZIP magic)
- openpyxl.load_workbook succeeds
- At least 1 worksheet
- Hidden "metadata" sheet exists OR named metadata sheet exists
- Metadata sheet contains audit tag

DXF:
- Text-based; first line starts with "0" (DXF group code 0)
- ezdxf.read or ezdxf.readfile succeeds
- DXF version >= R2010 (AC1024+)
- $INSUNITS = 4 (millimeters)
- SCAFFOLD appid registered

ZIP:
- Starts with PK signature
- zipfile.ZipFile.testzip() returns None (no corruption)
- Contains a manifest file (manifest.json or manifest.csv)
- Manifest is valid JSON or CSV
- Every entry listed in manifest exists in archive
- Every file in archive is listed in manifest (no orphans)
```

### 1.3 Content Assertions (per scenario)

Driven by `scenario.expected_text_in_artifacts` from File 01.

```
For each scenario:
  For each artifact code (A1, A5, E1, ...):
    parsed = parse_artifact(downloaded_bytes)
    for required_text in scenario.expected_text_in_artifacts[<code>]:
      assert required_text in parsed.text
    for forbidden_text in scenario.expected_text_in_artifacts[<code>_must_not_contain]:
      assert forbidden_text not in parsed.text
```

---

## 2. PDF Semantic Tests — Architecture

### 2.1 New Test File: `src/backend/tests/semantic/test_pdf_architecture.py`

```python
"""Semantic tests for architecture PDFs (A1 through A5).

A1: Floor Plans
A2: Elevations
A3: Door Schedule (XLSX — see test_xlsx_schedules.py; cross-ref here)
A4: Window Schedule (XLSX)
A5: Architecture BOQ (XLSX)
"""

from __future__ import annotations

import io
import pytest
from pypdf import PdfReader

from tests.fixtures.loader import get_scenario, all_scenario_ids
from tests.helpers.lineage import LineageBuilder, AUDIT_TAG_PATTERN
from tests.helpers.scenario_runner import run_scenario_end_to_end


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract concatenated text from all pages."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _read_pdf(pdf_bytes: bytes) -> PdfReader:
    return PdfReader(io.BytesIO(pdf_bytes))


# ──────────────────────────────────────────────────────────────
# A1 — Floor Plans
# ──────────────────────────────────────────────────────────────

@pytest.mark.current
@pytest.mark.golden_fast
class TestA1FloorPlans:
    """Floor Plans must show the brief's floor count, orientation, and lot size."""

    def test_a1_parses_as_pdf(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["A1"]["bytes"]
        reader = _read_pdf(pdf_bytes)
        assert len(reader.pages) >= 1, "A1 must have at least 1 page"

    def test_a1_contains_floor_count(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["A1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).lower()
        # Scenario A has 2 floors
        assert "floor 1" in text, "A1 must mention Floor 1"
        assert "floor 2" in text, "A1 must mention Floor 2"
        assert "floor 3" not in text, "A1 must NOT mention Floor 3 (scenario A has 2)"

    def test_a1_contains_orientation(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["A1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).lower()
        # Scenario A is north
        assert "north" in text
        # Must NOT contain other compass directions as orientation labels
        # (compass terms may appear in legend; restrict to labelled context)
        # Heuristic: check no "facing south" or "front: south"
        assert "facing south" not in text
        assert "front: south" not in text

    def test_a1_contains_lot_area(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["A1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes)
        # Scenario A: 50 sq.wah (or 200 m²)
        assert "50" in text or "200" in text, "A1 must mention lot area"

    def test_a1_has_audit_tag_in_xmp(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["A1"]["bytes"]
        reader = _read_pdf(pdf_bytes)
        meta = reader.metadata
        assert meta is not None

        # SCAFFOLD branding must be present
        meta_str = str(meta)
        assert "SCAFFOLD" in meta_str

        # Audit tag in XMP or producer field
        producer = (meta.producer or "") + " " + (meta.get("/scaffold:auditTag") or "")
        match = AUDIT_TAG_PATTERN.search(producer + " " + meta_str)
        assert match is not None, f"Audit tag not found in PDF metadata: {meta_str}"

    def test_a1_audit_tag_matches_lineage(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["A1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes) + " " + str(_read_pdf(pdf_bytes).metadata)
        match = AUDIT_TAG_PATTERN.search(text)
        assert match is not None
        lineage = canonical_run_a.lineage.record
        assert match.group("project_id") == lineage.project_id
        assert match.group("run_id") == lineage.design_run_id

    @pytest.mark.parametrize("scenario_id", ["A", "B", "C"])
    def test_a1_floor_count_matches_scenario(self, request, client, user_a, project_of_a, scenario_id):
        scenario = get_scenario(scenario_id)
        result = run_scenario_end_to_end(
            client=client, user=user_a, project=project_of_a,
            scenario=scenario, auth_header_fn=auth_header,
            options=ScenarioRunOptions(export_codes=["A1"]),
        )
        result.lineage.assert_no_failures()
        pdf_bytes = result.export_responses["A1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).lower()
        expected_floors = scenario.expected_spec["program.floor_count.value"]
        for n in range(1, expected_floors + 1):
            assert f"floor {n}" in text, f"Scenario {scenario_id}: A1 missing Floor {n}"
        assert f"floor {expected_floors + 1}" not in text


# ──────────────────────────────────────────────────────────────
# A2 — Elevations
# ──────────────────────────────────────────────────────────────

@pytest.mark.current
class TestA2Elevations:
    def test_a2_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("A2", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip("A2 not generated in this scenario")
        reader = _read_pdf(pdf_bytes)
        assert len(reader.pages) >= 1

    def test_a2_contains_four_facade_labels(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("A2", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip("A2 not generated")
        text = _extract_pdf_text(pdf_bytes).lower()
        # 4 elevations: front, side (2), rear
        facade_keywords = ["front", "rear", "side"]
        present = sum(1 for k in facade_keywords if k in text)
        assert present >= 2, f"A2 should label facades; found {present}/3 keywords"


# ──────────────────────────────────────────────────────────────
# A5 — Architecture BOQ — cross-ref to XLSX tests
# ──────────────────────────────────────────────────────────────
# (Implementation: see test_xlsx_boq.py)
```

### 2.2 Fixture: `canonical_run_a`

```python
# src/backend/tests/conftest.py — add this

@pytest.fixture(scope="module")
def canonical_run_a(client, user_a, project_of_a, auth_header):
    """Run scenario A end-to-end; cache result for all A1-X tests in this module."""
    scenario = get_scenario("A")
    return run_scenario_end_to_end(
        client=client,
        user=user_a,
        project=project_of_a,
        scenario=scenario,
        auth_header_fn=auth_header,
    )
```

---

## 3. PDF Semantic Tests — Electrical

### 3.1 New Test File: `src/backend/tests/semantic/test_pdf_electrical.py`

```python
"""Semantic tests for electrical PDFs (E1-E5).

E1: Single Line Diagram (SLD) + Riser
E2: Load Schedule (XLSX — see test_xlsx_schedules.py)
E3: Lighting RCP
E4: Receptacle Plan
E5: AutoLISP Script (text — see test_lsp_content.py)
"""

import pytest
from pypdf import PdfReader

# ──────────────────────────────────────────────────────────────
# E1 — Single Line Diagram + Riser + Panel Schedule
# ──────────────────────────────────────────────────────────────

@pytest.mark.current
class TestE1SingleLineDiagram:
    def test_e1_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["E1"]["bytes"]
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_e1_contains_main_breaker_info(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["E1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        # Must reference a main breaker amperage
        # Search for patterns like "100A", "63A MCB", "MAIN BREAKER"
        import re
        has_amperage = bool(re.search(r"\b\d{2,3}A\b", text))
        has_breaker = "BREAKER" in text or "MCB" in text or "MCCB" in text
        assert has_amperage or has_breaker, "E1 must show main breaker spec"

    def test_e1_contains_panel_schedule_columns(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["E1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        # Expected panel schedule columns
        expected_columns = ["CIRCUIT", "LOAD", "WIRE"]
        present = sum(1 for c in expected_columns if c in text)
        assert present >= 2, f"E1 panel schedule missing columns; found {present}/3"

    def test_e1_mentions_ground_system(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["E1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        # Must show TN-C-S or TN-S grounding scheme
        ground_keywords = ["TN-C-S", "TN-S", "GROUND", "EARTH"]
        assert any(k in text for k in ground_keywords), "E1 must mention grounding"


# ──────────────────────────────────────────────────────────────
# E1 — Solar / EV variants (Scenario E)
# ──────────────────────────────────────────────────────────────

@pytest.mark.current
class TestE1SolarEvVariants:
    def test_solar_ready_scenario_includes_solar_circuit(self, client, user_a, project_of_a, auth_header):
        scenario = get_scenario("E")  # solar_ready + ev_ready
        result = run_scenario_end_to_end(
            client=client, user=user_a, project=project_of_a,
            scenario=scenario, auth_header_fn=auth_header,
            options=ScenarioRunOptions(export_codes=["E1", "E2"]),
        )
        pdf_bytes = result.export_responses["E1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        # Solar circuit must appear
        assert "SOLAR" in text or "PV" in text, "Solar-ready scenario must show solar circuit"

    def test_ev_ready_scenario_includes_ev_circuit(self, client, user_a, project_of_a, auth_header):
        scenario = get_scenario("E")
        result = run_scenario_end_to_end(
            client=client, user=user_a, project=project_of_a,
            scenario=scenario, auth_header_fn=auth_header,
            options=ScenarioRunOptions(export_codes=["E1"]),
        )
        pdf_bytes = result.export_responses["E1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        assert "EV" in text or "CHARGER" in text, "EV-ready scenario must show EV circuit"


# ──────────────────────────────────────────────────────────────
# E3 — Lighting RCP
# ──────────────────────────────────────────────────────────────

@pytest.mark.current
class TestE3LightingRCP:
    def test_e3_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("E3", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip("E3 not generated in this scenario")
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_e3_references_rooms(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("E3", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        # Living room / kitchen / bedroom must be referenced
        room_keywords = ["LIVING", "KITCHEN", "BEDROOM"]
        present = sum(1 for k in room_keywords if k in text)
        assert present >= 2, "E3 lighting plan must reference major rooms"


# ──────────────────────────────────────────────────────────────
# E4 — Receptacle Plan
# ──────────────────────────────────────────────────────────────

@pytest.mark.current
class TestE4ReceptaclePlan:
    def test_e4_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("E4", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_e4_has_outlet_count_reference(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("E4", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        # Must mention outlet/receptacle/socket
        outlet_keywords = ["OUTLET", "RECEPTACLE", "SOCKET"]
        assert any(k in text for k in outlet_keywords)
```

---

## 4. PDF Semantic Tests — Sanitary

### 4.1 New Test File: `src/backend/tests/semantic/test_pdf_sanitary.py`

```python
"""Semantic tests for sanitary PDFs (S1-S3).

S1: Pipe Layout
S2: Fixture Schedule (XLSX)
S3: Pump and Tank Calculation
"""

import pytest


@pytest.mark.current
class TestS1PipeLayout:
    def test_s1_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("S1", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip("S1 not generated")
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_s1_mentions_water_supply_and_drainage(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("S1", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        # Must show both water supply (cold/hot) and drainage
        supply_keywords = ["WATER", "COLD", "SUPPLY"]
        drainage_keywords = ["DRAIN", "WASTE", "SEWER"]
        assert any(k in text for k in supply_keywords), "S1 must show water supply"
        assert any(k in text for k in drainage_keywords), "S1 must show drainage"

    def test_s1_pipe_diameter_present(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("S1", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        # Common Thai residential pipe diameters: 1/2", 3/4", 2", 4"
        import re
        diameter_pattern = re.compile(r'\b(\d/\d|\d+)"\s*(PVC|HDPE|PB|PIPE)?\b')
        assert diameter_pattern.search(text), "S1 must show pipe diameters"


@pytest.mark.current
class TestS3PumpAndTank:
    def test_s3_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("S3", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_s3_contains_calculation_terms(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("S3", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        # Pump+tank sizing keywords
        keywords = ["PUMP", "TANK", "CAPACITY", "DEMAND", "WSFU", "GPM", "LPM"]
        present = sum(1 for k in keywords if k in text)
        assert present >= 3, f"S3 must contain calc terms; found {present}/7"

    def test_s3_tank_capacity_in_liters_or_cubic_meters(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("S3", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        import re
        # Look for "1500 L", "2 m³", "2000L", "1.5 m3" patterns
        capacity_pattern = re.compile(r'\b\d{2,5}\s*(L|LITERS|LITRES|M[³3])\b')
        assert capacity_pattern.search(text), "S3 must show tank capacity with units"
```

---

## 5. PDF Semantic Tests — Civil

### 5.1 New Test File: `src/backend/tests/semantic/test_pdf_civil.py`

```python
"""Semantic tests for civil PDFs (C1-C3).

C1: Structural Calculation
C2: Rebar Schedule (XLSX)
C3: Load Combinations
"""

import pytest


@pytest.mark.current
class TestC1StructuralCalculation:
    def test_c1_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["C1"]["bytes"]
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_c1_references_load_types(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["C1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        # Must reference dead load + live load + wind/seismic
        load_keywords = ["DEAD LOAD", "LIVE LOAD", "WIND", "SEISMIC", "DL", "LL"]
        present = sum(1 for k in load_keywords if k in text)
        assert present >= 3, f"C1 must reference load types; found {present}/6"

    def test_c1_mentions_concrete_grade(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["C1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        # Thai residential concrete: typically F'c 240 ksc or 280 ksc
        import re
        grade_pattern = re.compile(r'(FC|F[\'’]C)\s*[=:]?\s*\d{3}\s*KSC')
        # Or simpler: just numeric grade with ksc/MPa
        any_grade = re.search(r'\d{2,4}\s*(KSC|MPA|N/MM)', text)
        assert grade_pattern.search(text) or any_grade, "C1 must specify concrete grade"

    def test_c1_seismic_zone_mentioned(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["C1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        # Bangkok / Thailand seismic context
        seismic_keywords = ["SEISMIC", "ZONE", "ASCE", "TIS 1301", "PGA"]
        assert any(k in text for k in seismic_keywords), "C1 must reference seismic context"


@pytest.mark.current
class TestC3LoadCombinations:
    def test_c3_lists_combinations(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("C3", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        # ACI 318 combinations: 1.4D, 1.2D + 1.6L, etc.
        import re
        combo_pattern = re.compile(r'\d\.\d\s*[DLEW]')
        matches = combo_pattern.findall(text)
        assert len(matches) >= 3, "C3 must list at least 3 load combinations"
```

---

## 6. PDF Semantic Tests — Cross-Discipline

### 6.1 New Test File: `src/backend/tests/semantic/test_pdf_cross.py`

```python
"""Semantic tests for cross-discipline PDFs (X1-X2).

X1: Project Summary (owner-facing)
X2: Validation Report (engineer-facing)
"""

import pytest


@pytest.mark.current
class TestX1ProjectSummary:
    def test_x1_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["X1"]["bytes"]
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_x1_includes_all_brief_values(self, canonical_run_a):
        """X1 is the owner-facing summary; MUST reflect every user-stated value."""
        scenario = get_scenario("A")
        pdf_bytes = canonical_run_a.export_responses["X1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).lower()

        # Floor count
        assert "2" in text, "X1 must show floor count"
        # Bedroom count
        assert "3" in text, "X1 must show bedroom count"
        # Lot area
        assert "50" in text, "X1 must show lot area"
        # Orientation
        assert "north" in text
        # Budget
        budget_str = "2,500,000" in text or "2.5" in text or "2500000" in text
        assert budget_str, "X1 must show budget"

    def test_x1_has_engineer_review_status(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["X1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).upper()
        # Must show whether documents are preliminary or engineer-reviewed
        status_keywords = ["PRELIMINARY", "FOR REVIEW", "ENGINEER", "REVIEWED"]
        present = sum(1 for k in status_keywords if k in text)
        assert present >= 1, "X1 must indicate review status"


@pytest.mark.current
class TestX2ValidationReport:
    def test_x2_parses(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("X2", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_x2_lists_rule_outcomes(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("X2", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        outcomes = ["PASS", "FAIL", "WARNING", "INFO"]
        present = sum(1 for o in outcomes if o in text)
        assert present >= 2, "X2 must include validation outcomes"

    def test_x2_references_standards(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses.get("X2", {}).get("bytes")
        if pdf_bytes is None:
            pytest.skip()
        text = _extract_pdf_text(pdf_bytes).upper()
        # วสท. / TIS / ACI references
        standards = ["TIS", "ACI", "ASCE", "IEC", "วสท"]
        present = sum(1 for s in standards if s in text)
        assert present >= 1, "X2 must cite standards"
```

---

## 7. XLSX Semantic Tests

### 7.1 New Test File: `src/backend/tests/semantic/test_xlsx_boq.py`

```python
"""XLSX semantic tests — Bill of Quantities (A5).

Asserts that BOQ XLSX has:
- Required columns
- Non-zero quantity values
- Price source attribution
- Audit tag in metadata sheet
"""

import io
import pytest
from openpyxl import load_workbook


def _load_xlsx(xlsx_bytes: bytes):
    return load_workbook(io.BytesIO(xlsx_bytes), data_only=True)


@pytest.mark.current
class TestA5ArchitectureBOQ:
    def test_a5_parses(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["A5"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        assert len(wb.sheetnames) >= 1

    def test_a5_has_main_sheet(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["A5"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        # Look for BOQ-like sheet name
        names_lower = [n.lower() for n in wb.sheetnames]
        candidates = ["boq", "bill", "quantity", "schedule", "summary"]
        assert any(c in n for c in candidates for n in names_lower), \
            f"A5 must have a BOQ sheet; found {wb.sheetnames}"

    def test_a5_has_required_columns(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["A5"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        # Read header row (first non-empty row)
        header = None
        for row in ws.iter_rows(max_row=5, values_only=True):
            if any(c for c in row):
                header = [str(c).lower() if c else "" for c in row]
                break
        assert header is not None, "A5 must have a header row"

        required = ["description", "quantity", "unit", "price", "total"]
        present = []
        for col in required:
            if any(col in h for h in header):
                present.append(col)
        assert len(present) >= 4, \
            f"A5 missing required columns; found {present}/5 in {header}"

    def test_a5_has_data_rows(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["A5"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        # Count rows with at least 3 non-empty cells
        data_row_count = 0
        for row in ws.iter_rows(min_row=2, values_only=True):
            non_empty = sum(1 for c in row if c not in (None, "", 0))
            if non_empty >= 3:
                data_row_count += 1

        assert data_row_count >= 20, \
            f"A5 must have >= 20 data rows; found {data_row_count}"

    def test_a5_has_audit_tag_metadata_sheet(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["A5"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        # Look for metadata sheet (may be hidden)
        meta_names = ["metadata", "_metadata", "scaffold_meta", "audit"]
        meta_sheet = None
        for name in wb.sheetnames:
            if name.lower() in meta_names:
                meta_sheet = wb[name]
                break
        assert meta_sheet is not None, \
            f"A5 must have metadata sheet; found {wb.sheetnames}"

        # Audit tag must be in the metadata
        all_cells = []
        for row in meta_sheet.iter_rows(values_only=True):
            for c in row:
                if c:
                    all_cells.append(str(c))
        joined = " ".join(all_cells)
        assert "SCAFFOLD-RUN" in joined, "A5 metadata must contain audit tag"

    def test_a5_price_source_present(self, canonical_run_a):
        """Every priced row must have a price source attribution.

        If price is 0, status must explain (no price book entry).
        """
        xlsx_bytes = canonical_run_a.export_responses["A5"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        # Find Price and Source columns (or accept "Note"/"Status")
        header = None
        header_row_idx = 0
        for idx, row in enumerate(ws.iter_rows(max_row=5, values_only=True)):
            if any(c for c in row):
                header = [str(c).lower() if c else "" for c in row]
                header_row_idx = idx + 1
                break

        price_col_idx = next((i for i, h in enumerate(header) if "price" in h), None)
        source_col_idx = next(
            (i for i, h in enumerate(header)
             if "source" in h or "note" in h or "ref" in h),
            None,
        )

        if source_col_idx is None:
            pytest.skip("A5 has no price source column; tracking issue #TBD")

        # Verify zero-price rows have source/note explaining
        for row in ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
            if price_col_idx is None or len(row) <= price_col_idx:
                continue
            price = row[price_col_idx]
            if price in (None, 0):
                source_val = row[source_col_idx] if len(row) > source_col_idx else None
                # Allow blank rows entirely
                non_empty = sum(1 for c in row if c not in (None, ""))
                if non_empty > 2:
                    # Has content; price 0 must have source note
                    assert source_val, \
                        f"Zero-price row has no source/note: {row}"

    @pytest.mark.parametrize("scenario_id", ["A", "B", "C"])
    def test_a5_row_count_scales_with_floor_count(
        self, client, user_a, project_of_a, auth_header, scenario_id,
    ):
        scenario = get_scenario(scenario_id)
        result = run_scenario_end_to_end(
            client=client, user=user_a, project=project_of_a,
            scenario=scenario, auth_header_fn=auth_header,
            options=ScenarioRunOptions(export_codes=["A5"]),
        )
        xlsx_bytes = result.export_responses["A5"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active
        data_rows = sum(1 for row in ws.iter_rows(min_row=2)
                        if any(c.value for c in row))
        # More floors → more rows (heuristic)
        floor_count = scenario.expected_spec["program.floor_count.value"]
        assert data_rows >= floor_count * 5, \
            f"BOQ rows ({data_rows}) too few for {floor_count} floors"
```

### 7.2 New Test File: `src/backend/tests/semantic/test_xlsx_load_schedule.py`

```python
"""XLSX semantic tests — Electrical Load Schedule (E2)."""

import pytest


@pytest.mark.current
class TestE2LoadSchedule:
    def test_e2_parses(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["E2"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        assert len(wb.sheetnames) >= 1

    def test_e2_has_circuit_columns(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["E2"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        header = []
        for row in ws.iter_rows(max_row=3, values_only=True):
            if any(c for c in row):
                header = [str(c).lower() if c else "" for c in row]
                break

        required = ["circuit", "load", "current", "wire", "breaker"]
        present = sum(1 for r in required
                      if any(r in h for h in header))
        assert present >= 3, \
            f"E2 must have circuit columns; found {present}/5 in {header}"

    def test_e2_load_totals_are_positive(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["E2"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        # Collect any numeric load values
        loads = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            for cell in row:
                if isinstance(cell, (int, float)) and cell > 0:
                    loads.append(cell)

        assert len(loads) >= 5, \
            f"E2 must have at least 5 numeric load values; found {len(loads)}"
        assert max(loads) >= 100, \
            "E2 must have at least one load >= 100W (something significant)"

    def test_e2_has_wire_size_with_unit(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["E2"]["bytes"]
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        all_cells_text = " ".join(
            str(c.value) for row in ws.iter_rows() for c in row if c.value
        ).lower()

        # Wire sizes in mm² (Thai/IEC): 1.5, 2.5, 4, 6, 10, 16, 25, 35
        import re
        wire_pattern = re.compile(r'\b(\d+(\.\d+)?)\s*(mm[²2]?|sqmm)\b')
        matches = wire_pattern.findall(all_cells_text)
        assert len(matches) >= 3, \
            f"E2 must show wire sizes with mm² unit; found {len(matches)}"
```

### 7.3 New Test File: `src/backend/tests/semantic/test_xlsx_schedules.py`

```python
"""XLSX semantic tests for schedules (A3, A4, S2, C2)."""

import pytest


@pytest.mark.current
class TestA3DoorSchedule:
    def test_a3_has_door_rows(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses.get("A3", {}).get("bytes")
        if xlsx_bytes is None:
            pytest.skip("A3 not generated")
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        # Count rows where one cell looks like a door tag (e.g., D1, D2)
        import re
        tag_pattern = re.compile(r'^D\d+$', re.IGNORECASE)
        door_rows = 0
        for row in ws.iter_rows(values_only=True):
            for cell in row:
                if cell and tag_pattern.match(str(cell).strip()):
                    door_rows += 1
                    break
        assert door_rows >= 3, f"A3 must have >= 3 door rows; found {door_rows}"

    def test_a3_dimensions_present(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses.get("A3", {}).get("bytes")
        if xlsx_bytes is None:
            pytest.skip()
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        all_text = " ".join(
            str(c.value) for row in ws.iter_rows() for c in row if c.value
        ).lower()

        # Door dimension pattern: WxH in mm
        import re
        dim_pattern = re.compile(r'\b\d{3,4}\s*[x×]\s*\d{3,4}\b')
        matches = dim_pattern.findall(all_text)
        assert len(matches) >= 2, \
            f"A3 must show door dimensions; found {len(matches)}"


@pytest.mark.current
class TestS2FixtureSchedule:
    def test_s2_lists_fixtures(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses.get("S2", {}).get("bytes")
        if xlsx_bytes is None:
            pytest.skip()
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        all_text = " ".join(
            str(c.value) for row in ws.iter_rows() for c in row if c.value
        ).upper()

        fixtures = ["TOILET", "WC", "LAVATORY", "SINK", "SHOWER", "BASIN"]
        present = sum(1 for f in fixtures if f in all_text)
        assert present >= 2, f"S2 must list fixtures; found {present}/6"

    def test_s2_wsfu_dfu_present(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses.get("S2", {}).get("bytes")
        if xlsx_bytes is None:
            pytest.skip()
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        all_text = " ".join(
            str(c.value) for row in ws.iter_rows() for c in row if c.value
        ).upper()

        # WSFU = Water Supply Fixture Unit, DFU = Drainage Fixture Unit
        assert "WSFU" in all_text or "FIXTURE UNIT" in all_text, \
            "S2 must show WSFU"


@pytest.mark.current
class TestC2RebarSchedule:
    def test_c2_member_ids_present(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses.get("C2", {}).get("bytes")
        if xlsx_bytes is None:
            pytest.skip()
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        # Look for beam/column tags: B1, B2, C1, F1
        import re
        tag_pattern = re.compile(r'^(B|C|F|S)\d+$', re.IGNORECASE)
        tag_rows = 0
        for row in ws.iter_rows(values_only=True):
            for cell in row:
                if cell and tag_pattern.match(str(cell).strip()):
                    tag_rows += 1
                    break
        assert tag_rows >= 3, f"C2 must have structural member tags; found {tag_rows}"

    def test_c2_rebar_diameters_present(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses.get("C2", {}).get("bytes")
        if xlsx_bytes is None:
            pytest.skip()
        wb = _load_xlsx(xlsx_bytes)
        ws = wb.active

        all_text = " ".join(
            str(c.value) for row in ws.iter_rows() for c in row if c.value
        ).upper()

        # Rebar sizes: DB10, DB12, DB16, DB20, DB25, RB6, RB9
        import re
        rebar_pattern = re.compile(r'\b(DB|RB)\s*\d{1,2}\b')
        matches = rebar_pattern.findall(all_text)
        assert len(matches) >= 2, f"C2 must show rebar sizes; found {len(matches)}"
```

---

## 8. DXF Semantic Tests

### 8.1 New Test File: `src/backend/tests/semantic/test_dxf_full.py`

This is the most extensive test set — covers "engineer time-saving" level per locked decision L8.

```python
"""DXF semantic tests — engineer time-saving level.

Engineer should open the DXF and use it as a starting point.
NOT construction-ready; openings and dimensions present but
wall boolean joins and hatching are out of scope.

Per locked decision L8:
- @current: scale, layers, polylines, dimensions, openings, blocks, XDATA
- @future: wall joins, AutoCAD round-trip, collision-free geometry
"""

from __future__ import annotations

import io
import pytest

try:
    import ezdxf
    from ezdxf.document import Drawing
except ImportError:
    ezdxf = None


def _load_dxf(dxf_bytes: bytes) -> "Drawing":
    """Load DXF from bytes. ezdxf needs a text stream for ASCII DXF."""
    text = dxf_bytes.decode("utf-8", errors="strict")
    return ezdxf.read(io.StringIO(text))


@pytest.mark.skipif(ezdxf is None, reason="ezdxf not installed")
@pytest.mark.current
class TestDXFFundamentals:
    """Basic DXF integrity that should pass on current code."""

    def test_dxf_parses(self, canonical_run_a):
        dxf_bytes = canonical_run_a.export_responses.get("DXF_FLOOR_PLAN", {}).get("bytes")
        if dxf_bytes is None:
            dxf_bytes = canonical_run_a.export_responses.get("A1_DXF", {}).get("bytes")
        if dxf_bytes is None:
            pytest.skip("DXF artifact not generated for canonical scenario")
        doc = _load_dxf(dxf_bytes)
        assert doc is not None

    def test_dxf_version_r2010_or_later(self, canonical_run_a):
        dxf_bytes = self._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        # AC1024 = R2010, AC1027 = R2013, AC1032 = R2018
        assert doc.dxfversion >= "AC1024", \
            f"DXF version too old: {doc.dxfversion}"

    def test_dxf_units_are_millimeters(self, canonical_run_a):
        dxf_bytes = self._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        insunits = doc.header.get("$INSUNITS", 0)
        assert insunits == 4, \
            f"DXF $INSUNITS must be 4 (mm); got {insunits}"

    def test_dxf_has_scaffold_appid(self, canonical_run_a):
        dxf_bytes = self._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        appids = {a.dxf.name for a in doc.appids}
        assert "SCAFFOLD" in appids, \
            f"DXF must register SCAFFOLD appid; found {appids}"

    @staticmethod
    def _get_dxf_bytes(run_result) -> bytes:
        for key in ("DXF_FLOOR_PLAN", "A1_DXF", "DXF"):
            data = run_result.export_responses.get(key)
            if data:
                return data["bytes"]
        pytest.skip("No DXF artifact in run")


@pytest.mark.skipif(ezdxf is None, reason="ezdxf not installed")
@pytest.mark.current
class TestDXFLayers:
    """Required BIM layers must exist per BIM Native Series spec."""

    REQUIRED_LAYERS = {
        "A-WALL": "Walls",
        "A-DOOR": "Doors",
        "A-WINDOW": "Windows",
        "A-TEXT": "Room labels",
        "A-DIMS": "Dimensions",
        "A-GRID": "Grid",
        "A-NORTH": "North arrow",
        "A-TITLE": "Title block",
    }

    def test_dxf_has_required_layers(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        layer_names = {l.dxf.name for l in doc.layers}

        missing = []
        for required, purpose in self.REQUIRED_LAYERS.items():
            if required not in layer_names:
                missing.append(f"{required} ({purpose})")
        assert not missing, \
            f"DXF missing required layers: {missing}\nPresent: {sorted(layer_names)}"

    def test_layer_colors_set(self, canonical_run_a):
        """Layers should have CAD-standard colors set."""
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        for layer_name in self.REQUIRED_LAYERS:
            if layer_name in doc.layers:
                layer = doc.layers.get(layer_name)
                assert layer.dxf.color != 0, \
                    f"Layer {layer_name} has no color set"


@pytest.mark.skipif(ezdxf is None, reason="ezdxf not installed")
@pytest.mark.current
class TestDXFGeometry:
    """Polyline and text geometry must match brief."""

    def test_room_polylines_are_closed(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        # Find rooms — typically LWPOLYLINE on A-WALL or A-ROOM-AREA
        polylines = list(msp.query("LWPOLYLINE[layer=='A-WALL']"))
        if not polylines:
            polylines = list(msp.query("LWPOLYLINE[layer=='A-ROOM-AREA']"))

        assert len(polylines) >= 4, \
            f"DXF must have at least 4 wall/room polylines; found {len(polylines)}"

        for pl in polylines:
            assert pl.closed, f"Polyline {pl.dxf.handle} is not closed"

    def test_room_polylines_count_matches_scenario(self, canonical_run_a):
        scenario = get_scenario("A")
        expected_rooms = scenario.expected_materialization.get("min_room_count", 5)

        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        # Approximation: count closed polylines on A-WALL or A-ROOM
        wall_polys = list(msp.query("LWPOLYLINE[layer=='A-WALL']"))
        room_polys = list(msp.query("LWPOLYLINE[layer=='A-ROOM-AREA']"))
        total_rooms = max(len(wall_polys), len(room_polys))
        assert total_rooms >= expected_rooms, \
            f"DXF rooms ({total_rooms}) < expected ({expected_rooms})"

    def test_room_text_labels_present(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        text_entities = list(msp.query("TEXT MTEXT"))
        text_content = []
        for t in text_entities:
            if t.dxftype() == "TEXT":
                text_content.append(t.dxf.text)
            elif t.dxftype() == "MTEXT":
                text_content.append(t.text)

        joined = " ".join(text_content).upper()
        # Must reference major rooms
        room_names = ["LIVING", "KITCHEN", "BEDROOM", "BATHROOM"]
        present = sum(1 for r in room_names if r in joined)
        assert present >= 2, \
            f"DXF text must label rooms; found {present}/4 keywords"

    def test_dimensions_present(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        dims = list(msp.query("DIMENSION"))
        assert len(dims) >= 4, \
            f"DXF must have at least 4 dimensions; found {len(dims)}"

    def test_dimension_values_match_room_sizes(self, canonical_run_a):
        """Dimensions in DXF should reflect actual room sizes (within tolerance).

        Approach: collect all DIMENSION measurement values, assert at least
        one matches a known room dimension within 1mm.
        """
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        dim_values_mm = []
        for d in msp.query("DIMENSION"):
            measurement = d.dxf.get("actual_measurement", 0)
            if measurement:
                dim_values_mm.append(measurement)

        # At least one dimension > 1000mm (a real room dimension, not a small detail)
        assert any(v >= 1000 for v in dim_values_mm), \
            f"DXF dimensions look too small to be rooms: {dim_values_mm[:10]}"

    def test_north_arrow_present(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        # North arrow: usually a block insert "NORTH_ARROW" or text "N" on A-NORTH layer
        north_blocks = list(msp.query("INSERT[name=='NORTH_ARROW' or name=='N']"))
        north_texts = list(msp.query("TEXT[layer=='A-NORTH']"))
        north_mtexts = list(msp.query("MTEXT[layer=='A-NORTH']"))
        all_north = north_blocks + north_texts + north_mtexts

        assert len(all_north) >= 1, \
            "DXF must include north arrow (INSERT or TEXT on A-NORTH)"

    def test_title_block_present(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        # Title block usually a block insert in paperspace OR
        # a rectangular polyline on A-TITLE with text inside
        title_blocks = list(msp.query("INSERT[name~='TITLE' or name~='TB']"))
        title_text = list(msp.query("TEXT[layer=='A-TITLE'] MTEXT[layer=='A-TITLE']"))

        assert title_blocks or title_text, \
            "DXF must include title block on A-TITLE layer or as TITLE block insert"


@pytest.mark.skipif(ezdxf is None, reason="ezdxf not installed")
@pytest.mark.current
class TestDXFOpeningsAndBlocks:
    """Door and window openings + block references — engineer time-saving level."""

    def test_door_openings_present(self, canonical_run_a):
        """Each door must appear as either a block INSERT or an opening gap on A-DOOR."""
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        door_blocks = list(msp.query("INSERT[layer=='A-DOOR']"))
        door_lines = list(msp.query("LINE[layer=='A-DOOR'] LWPOLYLINE[layer=='A-DOOR']"))
        door_arcs = list(msp.query("ARC[layer=='A-DOOR']"))

        total_door_entities = len(door_blocks) + len(door_lines) + len(door_arcs)
        assert total_door_entities >= 3, \
            f"DXF must have door entities on A-DOOR; found {total_door_entities}"

    def test_window_openings_present(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        window_blocks = list(msp.query("INSERT[layer=='A-WINDOW']"))
        window_lines = list(msp.query("LINE[layer=='A-WINDOW'] LWPOLYLINE[layer=='A-WINDOW']"))

        total_window_entities = len(window_blocks) + len(window_lines)
        assert total_window_entities >= 2, \
            f"DXF must have window entities on A-WINDOW; found {total_window_entities}"

    def test_block_library_registered(self, canonical_run_a):
        """Standard door/window blocks should be defined in the BLOCKS section."""
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)

        block_names = {b.name for b in doc.blocks}
        # Expect at least one door block and one window block
        door_blocks = [n for n in block_names
                       if "DOOR" in n.upper() or n.upper().startswith("D")]
        window_blocks = [n for n in block_names
                         if "WINDOW" in n.upper() or n.upper().startswith("W")]

        assert len(door_blocks) >= 1, \
            f"DXF must define at least one door block; found {sorted(block_names)}"
        assert len(window_blocks) >= 1, \
            f"DXF must define at least one window block"


@pytest.mark.skipif(ezdxf is None, reason="ezdxf not installed")
@pytest.mark.current
class TestDXFXDATA:
    """Round-trip metadata via XDATA on SCAFFOLD appid."""

    def test_entities_have_xdata(self, canonical_run_a):
        """At least some entities must carry SCAFFOLD XDATA with object_id."""
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        entities_with_xdata = 0
        for entity in msp:
            try:
                xdata = entity.get_xdata("SCAFFOLD")
                if xdata:
                    entities_with_xdata += 1
            except (ezdxf.DXFValueError, AttributeError):
                continue

        assert entities_with_xdata >= 5, \
            f"DXF must have >= 5 entities with SCAFFOLD XDATA; found {entities_with_xdata}"

    def test_xdata_contains_object_ids(self, canonical_run_a):
        """XDATA should reference object UUIDs (room_id, wall_id, etc.) for round-trip."""
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        msp = doc.modelspace()

        import re
        uuid_pattern = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')

        uuid_found = False
        for entity in msp:
            try:
                xdata = entity.get_xdata("SCAFFOLD")
                for group_code, value in xdata:
                    if isinstance(value, str) and uuid_pattern.search(value):
                        uuid_found = True
                        break
            except (ezdxf.DXFValueError, AttributeError):
                continue
            if uuid_found:
                break

        assert uuid_found, "DXF XDATA must include at least one UUID for round-trip"


@pytest.mark.skipif(ezdxf is None, reason="ezdxf not installed")
@pytest.mark.current
class TestDXFAuditTag:
    """DXF must embed the SCAFFOLD-RUN audit tag."""

    def test_audit_tag_in_dxf(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)

        # Search the raw bytes — audit tag is usually in a header comment or block attribute
        text = dxf_bytes.decode("utf-8", errors="ignore")
        from tests.helpers.lineage import AUDIT_TAG_PATTERN
        match = AUDIT_TAG_PATTERN.search(text)
        assert match is not None, "DXF must contain SCAFFOLD-RUN audit tag"

    def test_audit_tag_matches_lineage(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        text = dxf_bytes.decode("utf-8", errors="ignore")
        from tests.helpers.lineage import AUDIT_TAG_PATTERN
        match = AUDIT_TAG_PATTERN.search(text)
        assert match
        lineage = canonical_run_a.lineage.record
        assert match.group("project_id") == lineage.project_id
        assert match.group("run_id") == lineage.design_run_id
```

### 8.2 DXF Plot Configuration Tests

```python
@pytest.mark.skipif(ezdxf is None, reason="ezdxf not installed")
@pytest.mark.current
class TestDXFPlotConfig:
    """Plot setup so engineer can print at correct scale immediately."""

    def test_paperspace_exists(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        layouts = list(doc.layouts.names())
        # Must have at least one paper space layout besides Model
        non_model = [l for l in layouts if l.lower() != "model"]
        assert len(non_model) >= 1, \
            f"DXF must have paper space layout; found {layouts}"

    def test_paperspace_has_title_block_or_viewport(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        doc = _load_dxf(dxf_bytes)
        for name in doc.layouts.names():
            if name.lower() == "model":
                continue
            layout = doc.layouts.get(name)
            viewports = list(layout.query("VIEWPORT"))
            inserts = list(layout.query("INSERT"))
            if viewports or inserts:
                return
        pytest.fail("No paper space layout has viewport or title block insert")
```

---

## 9. ZIP Manifest Tests

### 9.1 New Test File: `src/backend/tests/semantic/test_zip_packages.py`

```python
"""ZIP package tests — owner / engineer / contractor audience policy."""

from __future__ import annotations

import io
import json
import zipfile
import pytest


AUDIENCE_POLICY = {
    "owner": {
        "allowed_codes": {"A1", "A2", "A5", "X1"},
        "forbidden_codes": {"E1", "E5", "C1", "C3", "X2"},
    },
    "engineer": {
        "allowed_codes": {
            "A1", "A2", "A3", "A4", "A5",
            "E1", "E2", "E3", "E4", "E5",
            "S1", "S2", "S3",
            "C1", "C2", "C3",
            "X1", "X2",
        },
        "forbidden_codes": set(),
    },
    "contractor": {
        "allowed_codes": {
            "A1", "A2", "A3", "A4", "A5",
            "E2", "E3", "E4",
            "S1", "S2",
            "C2",
            "X1",
        },
        "forbidden_codes": {"E1", "E5", "C1", "C3", "X2"},
    },
}


@pytest.mark.current
class TestZIPAudiencePolicy:
    @pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
    def test_zip_opens(self, canonical_run_a, audience):
        zip_bytes = canonical_run_a.package_responses[audience]["bytes"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            assert zf.testzip() is None

    @pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
    def test_zip_has_manifest(self, canonical_run_a, audience):
        zip_bytes = canonical_run_a.package_responses[audience]["bytes"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = zf.namelist()
            has_manifest = any(
                n.lower().endswith(("manifest.json", "manifest.csv"))
                for n in names
            )
            assert has_manifest, f"{audience} ZIP must have manifest; found {names}"

    @pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
    def test_manifest_matches_archive_contents(self, canonical_run_a, audience):
        zip_bytes = canonical_run_a.package_responses[audience]["bytes"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = set(zf.namelist())
            manifest_name = next(
                n for n in names if n.lower().endswith("manifest.json")
            )
            manifest_data = json.loads(zf.read(manifest_name))

            listed = {f["name"] for f in manifest_data.get("files", [])}
            archived = names - {manifest_name}

            # Allow nested paths (entries may have subfolders)
            for listed_name in listed:
                assert any(a.endswith(listed_name) or a == listed_name
                           for a in archived), \
                    f"{audience}: manifest lists {listed_name} not in archive"

    @pytest.mark.parametrize("audience", ["owner", "contractor"])
    def test_forbidden_codes_not_present(self, canonical_run_a, audience):
        """Owner/contractor must NOT receive engineer-only docs."""
        zip_bytes = canonical_run_a.package_responses[audience]["bytes"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            manifest_name = next(
                n for n in zf.namelist() if n.lower().endswith("manifest.json")
            )
            manifest = json.loads(zf.read(manifest_name))
            codes_in_zip = {f["code"] for f in manifest.get("files", []) if "code" in f}

            forbidden = AUDIENCE_POLICY[audience]["forbidden_codes"]
            leaked = codes_in_zip & forbidden
            assert not leaked, \
                f"{audience} package leaks engineer-only codes: {leaked}"

    def test_no_empty_files(self, canonical_run_a):
        for audience in ["owner", "engineer", "contractor"]:
            zip_bytes = canonical_run_a.package_responses[audience]["bytes"]
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    assert info.file_size > 0, \
                        f"{audience}: empty file {info.filename}"

    @pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
    def test_manifest_includes_checksums(self, canonical_run_a, audience):
        zip_bytes = canonical_run_a.package_responses[audience]["bytes"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            manifest_name = next(
                n for n in zf.namelist() if n.lower().endswith("manifest.json")
            )
            manifest = json.loads(zf.read(manifest_name))
            for entry in manifest.get("files", []):
                assert "sha256" in entry, \
                    f"{audience}: manifest entry missing sha256: {entry}"

    @pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
    def test_manifest_checksums_verify(self, canonical_run_a, audience):
        import hashlib
        zip_bytes = canonical_run_a.package_responses[audience]["bytes"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            manifest_name = next(
                n for n in zf.namelist() if n.lower().endswith("manifest.json")
            )
            manifest = json.loads(zf.read(manifest_name))
            for entry in manifest.get("files", []):
                if "sha256" not in entry or "name" not in entry:
                    continue
                # Locate file in archive
                arch_name = next(
                    (n for n in zf.namelist()
                     if n.endswith(entry["name"]) or n == entry["name"]),
                    None,
                )
                if not arch_name:
                    continue
                actual_sha = hashlib.sha256(zf.read(arch_name)).hexdigest()
                assert actual_sha == entry["sha256"], \
                    f"{audience}: checksum mismatch for {arch_name}"

    @pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
    def test_manifest_includes_lineage_ids(self, canonical_run_a, audience):
        """Manifest must record project/spec/run IDs for traceability."""
        zip_bytes = canonical_run_a.package_responses[audience]["bytes"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            manifest_name = next(
                n for n in zf.namelist() if n.lower().endswith("manifest.json")
            )
            manifest = json.loads(zf.read(manifest_name))
            assert "project_id" in manifest
            assert "spec_id" in manifest
            assert "design_run_id" in manifest

            lineage = canonical_run_a.lineage.record
            assert manifest["project_id"] == lineage.project_id
            assert manifest["spec_id"] == lineage.spec_id
            assert manifest["design_run_id"] == lineage.design_run_id
```

---

## 10. Mojibake Guard (English-First Enforcement)

### 10.1 New Test File: `src/backend/tests/semantic/test_mojibake_guard.py`

```python
"""Mojibake guard — detect garbled text from encoding mismatch.

English-first per locked decision L3. Thai content tested separately in
04_RAG_AND_ENCODING_TESTS.md.

This file ensures:
- English content in PDFs/XLSX is readable (no replacement characters)
- Thai content, if present, is valid UTF-8 (not mojibake)
- File-level encoding is UTF-8 / UTF-16 LE BOM where expected
"""

import io
import re
import pytest
from pypdf import PdfReader
from openpyxl import load_workbook


# Replacement character + question mark in box + boxes indicate mojibake
MOJIBAKE_CHARS = {
    "\ufffd",          # REPLACEMENT CHARACTER (most common mojibake symptom)
    "\u25a1",          # WHITE SQUARE (font fallback)
    "\u2588",          # FULL BLOCK
    "\u00bf\u00bf",    # double ¿¿ (latin1 misinterpretation)
}

MOJIBAKE_PATTERNS = [
    re.compile(r"à¸"),   # UTF-8 Thai mis-decoded as latin1
    re.compile(r"à¹"),
    re.compile(r"â‚¬"),  # euro sign mojibake
    re.compile(r"Ã©"),   # é mojibake
]


def _has_mojibake(text: str) -> tuple[bool, list[str]]:
    """Return (is_mojibake, list_of_evidence)."""
    evidence = []
    for ch in MOJIBAKE_CHARS:
        if ch in text:
            evidence.append(f"char {ch!r} present")
    for pat in MOJIBAKE_PATTERNS:
        if pat.search(text):
            evidence.append(f"pattern {pat.pattern!r} matched")
    return bool(evidence), evidence


@pytest.mark.current
class TestPDFMojibakeGuard:
    @pytest.mark.parametrize("code", ["A1", "X1", "C1", "E1"])
    def test_pdf_has_no_mojibake(self, canonical_run_a, code):
        bytes_ = canonical_run_a.export_responses.get(code, {}).get("bytes")
        if bytes_ is None:
            pytest.skip(f"{code} not generated")
        reader = PdfReader(io.BytesIO(bytes_))
        text = "\n".join(p.extract_text() or "" for p in reader.pages)
        is_mojibake, evidence = _has_mojibake(text)
        if is_mojibake:
            preview = text[:200]
            pytest.fail(
                f"{code} PDF has mojibake. Evidence: {evidence}\n"
                f"Text preview: {preview!r}"
            )

    def test_pdf_xmp_metadata_no_mojibake(self, canonical_run_a):
        for code in ["A1", "E1", "S1", "C1", "X1"]:
            bytes_ = canonical_run_a.export_responses.get(code, {}).get("bytes")
            if not bytes_:
                continue
            reader = PdfReader(io.BytesIO(bytes_))
            meta_str = str(reader.metadata)
            is_mojibake, evidence = _has_mojibake(meta_str)
            assert not is_mojibake, \
                f"{code} XMP has mojibake: {evidence}"


@pytest.mark.current
class TestXLSXMojibakeGuard:
    @pytest.mark.parametrize("code", ["A3", "A4", "A5", "E2", "S2", "C2"])
    def test_xlsx_has_no_mojibake(self, canonical_run_a, code):
        bytes_ = canonical_run_a.export_responses.get(code, {}).get("bytes")
        if bytes_ is None:
            pytest.skip(f"{code} not generated")
        wb = load_workbook(io.BytesIO(bytes_), data_only=True)
        all_text_parts = []
        for sheet in wb.worksheets:
            for row in sheet.iter_rows(values_only=True):
                for cell in row:
                    if isinstance(cell, str):
                        all_text_parts.append(cell)
        joined = " ".join(all_text_parts)
        is_mojibake, evidence = _has_mojibake(joined)
        assert not is_mojibake, f"{code} XLSX has mojibake: {evidence}"


@pytest.mark.current
class TestEnglishFirstEnforcement:
    """Expected text in artifacts uses English. Thai content is tolerated
    only where it's curated (e.g., room labels) and validated UTF-8."""

    @pytest.mark.parametrize("scenario_id", ["A", "B", "C"])
    def test_pdf_a1_uses_english_for_compass_terms(
        self, client, user_a, project_of_a, auth_header, scenario_id,
    ):
        scenario = get_scenario(scenario_id)
        result = run_scenario_end_to_end(
            client=client, user=user_a, project=project_of_a,
            scenario=scenario, auth_header_fn=auth_header,
            options=ScenarioRunOptions(export_codes=["A1"]),
        )
        pdf_bytes = result.export_responses["A1"]["bytes"]
        text = _extract_pdf_text(pdf_bytes).lower()

        expected_orientation = scenario.expected_spec.get(
            "site.front_orientation.value"
        )
        if expected_orientation:
            # English orientation must be present
            assert expected_orientation.lower() in text, \
                f"Scenario {scenario_id}: A1 missing English orientation '{expected_orientation}'"


@pytest.mark.current
class TestFileEncoding:
    def test_dxf_is_valid_utf8(self, canonical_run_a):
        dxf_bytes = TestDXFFundamentals._get_dxf_bytes(canonical_run_a)
        try:
            dxf_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as e:
            pytest.fail(f"DXF is not valid UTF-8: {e}")
```

---

## 11. PDF/A Validation

### 11.1 New Test File: `src/backend/tests/semantic/test_pdf_a_compliance.py`

```python
"""PDF/A compliance validation (per pending decision P3).

PDF/A is required for archival; relaxed in v1 (warning) per default in master plan.
"""

import io
import pytest
from pypdf import PdfReader


@pytest.mark.current
class TestPDFAMetadata:
    """Soft checks for PDF/A intent."""

    def test_pdf_has_xmp_metadata(self, canonical_run_a):
        for code in ["A1", "E1", "C1", "X1"]:
            bytes_ = canonical_run_a.export_responses.get(code, {}).get("bytes")
            if not bytes_:
                continue
            reader = PdfReader(io.BytesIO(bytes_))
            assert reader.metadata is not None, f"{code} missing XMP metadata"

    def test_pdf_metadata_has_required_fields(self, canonical_run_a):
        bytes_ = canonical_run_a.export_responses["A1"]["bytes"]
        reader = PdfReader(io.BytesIO(bytes_))
        meta = reader.metadata
        # Per BIM Native spec these are required:
        # - Producer (Software)
        # - Title
        # - CreationDate
        producer = meta.producer or meta.get("/Producer")
        assert producer is not None, "PDF must have /Producer"


@pytest.mark.future
class TestPDFAStrictCompliance:
    """Strict PDF/A-2b validation via veraPDF.

    @future per pending decision P3: PDF/A enforcement is warning in v1.
    Promote to @current when PDF/A is mandatory.
    """

    def test_a1_is_pdf_a_2b(self, canonical_run_a, tmp_path):
        import subprocess
        verapdf = shutil.which("verapdf")
        if not verapdf:
            pytest.skip("verapdf not installed")

        bytes_ = canonical_run_a.export_responses["A1"]["bytes"]
        pdf_path = tmp_path / "a1.pdf"
        pdf_path.write_bytes(bytes_)

        result = subprocess.run(
            [verapdf, "--flavour", "2b", "--format", "json", str(pdf_path)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0, \
            f"PDF/A-2b validation failed: {result.stdout}"
```

---

## 12. @future Tests — Construction-Ready Roadmap

These document gaps for the next product phase. They are NOT expected to pass on current code.

### 12.1 DXF Wall Joins

```python
@pytest.mark.future
class TestDXFWallJoins:
    """
    @future: Current DXF emits independent wall lines; corners don't meet cleanly.

    Tracking: GH issue #TBD (DXF wall corner boolean join).
    Gap: ezdxf_generator emits LWPOLYLINE per wall without union at corners.

    To make @current: implement wall corner detection + boolean union in
    src/backend/app/exports/generators/dxf_floor_plan.py
    """

    def test_walls_meet_at_corners(self, canonical_run_a):
        # Approach: find all wall endpoints; assert no two are within 50mm
        # except at shared corner positions
        pytest.skip("@future — DXF wall join not implemented")


@pytest.mark.future
class TestDXFAutoCADRoundTrip:
    """
    @future: Requires AutoCAD or BricsCAD automation.

    Tracking: GH issue #TBD.
    Gap: No automated AutoCAD environment in CI.

    To make @current: add Windows CI runner with AutoCAD LT;
    add ezdxf round-trip test that re-opens the DXF, modifies, saves,
    re-opens, asserts data preserved.
    """

    def test_dxf_round_trip_preserves_xdata(self, canonical_run_a):
        pytest.skip("@future — AutoCAD automation not configured")


@pytest.mark.future
class TestDXFNoCollisions:
    """
    @future: Layout engine may place rooms with overlapping geometry.

    Tracking: GH issue #TBD (collision-free layout).
    Gap: room placement algorithm doesn't enforce non-overlap.
    """

    def test_rooms_do_not_overlap(self, canonical_run_a):
        pytest.skip("@future — collision detection not enforced")


@pytest.mark.future
class TestPDFRealHTMLSource:
    """
    @future: When PDF refactor (HTML/WeasyPrint) lands, intermediate HTML
    must be saved as artifact for inspection.

    Tracking: GH issue #TBD (PDF generator refactor).
    See §13 of this doc for the refactor recommendation.
    """

    def test_a1_html_source_saved_alongside_pdf(self, canonical_run_a):
        pytest.skip("@future — HTML intermediate not produced in current code")
```

---

## 13. Refactor Recommendation — Hybrid Approach

Per locked decisions L9, this is a recommendation for the next refactor phase.
Implementation NOT in scope of this handoff.

### 13.1 Current State Analysis

```
PDF:     ReportLab direct (Python code = template)
         + Strong: works today
         + Weak: designers can't edit templates; test requires PDF parse
         
XLSX:    openpyxl direct
         + Strong: works today
         + Weak: schemas embedded in Python
         
DXF:     ezdxf direct
         + Strong: works today; CAD-aware
         + Weak: layer/block specs embedded in Python
```

### 13.2 Recommended Hybrid

```
PDF:    Jinja2 → HTML → WeasyPrint
        Why:
        - HTML/CSS template editable by designers
        - Version-control template separately from code
        - Test at HTML level (100x faster than PDF parse)
        - Same template can produce HTML preview
        - Thai font support via CSS @font-face
        Migration: ~2-3 weeks

XLSX:   openpyxl + YAML schema
        Why:
        - XLSX format doesn't suit Markdown intermediate
        - But column defs, formulas, styles, colors → YAML
        - Generator code reads YAML, applies to openpyxl
        - Designer/agent edits YAML; no Python changes
        Migration: ~1 week per workbook type

DXF:    ezdxf + YAML layer/block spec
        Why:
        - DXF is binary CAD; no text intermediate
        - But layer names, colors, linetypes, block library → YAML
        - Block library: YAML references DXF block files (.dwg) by name
        - Layer mapping rule: YAML maps (object kind) → (layer name)
        Migration: ~1 week
```

### 13.3 Why Not Pure Markdown Pipeline

```
Pure Markdown-first (BIM Native v1 spec) drawbacks:
- XLSX: tables in MD are limited; formulas don't survive MD→XLSX round-trip
- DXF: no MD primitive for vector geometry, layers, dimensions
- PDF: MD has fewer styling controls than HTML/CSS

Hybrid keeps Markdown where it shines (PDF prose docs) and uses
structured config (YAML) where it does not (binary formats).
```

### 13.4 Sample HTML Template Pattern

```html
<!-- src/backend/app/exports/templates/pdf/floor_plans/v1.0/main.html.j2 -->
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <link rel="stylesheet" href="styles.css">
  <title>{{ project.name }} — Floor Plans</title>
  <!-- Audit tag in HTML head for both viewers + PDF/A extraction -->
  <meta name="scaffold:audit-tag" content="{{ audit_tag }}">
</head>
<body>
  <header class="title-block">
    <div class="project-info">
      <h1>{{ project.name }}</h1>
      <p>Project: {{ project.code }} | Run: {{ run.id }} | Spec: v{{ spec.version }}</p>
    </div>
    <div class="status">
      {% if run.is_preliminary %}<span class="badge warning">PRELIMINARY</span>{% endif %}
    </div>
  </header>

  {% for floor in floors %}
  <section class="floor" data-level="{{ floor.level }}">
    <h2>Floor {{ floor.level }}</h2>
    <div class="floor-svg">
      {{ floor.svg_content | safe }}
    </div>
  </section>
  {% endfor %}

  <footer class="audit">
    <small>{{ audit_tag }}</small>
  </footer>
</body>
</html>
```

```python
# Generator becomes:
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML, CSS

def generate_floor_plan_pdf(run, project, floors) -> bytes:
    env = Environment(loader=FileSystemLoader("templates/pdf/floor_plans/v1.0"))
    html_content = env.get_template("main.html.j2").render(
        project=project, run=run, floors=floors,
        audit_tag=compute_audit_tag(project, run),
    )
    # Optional: save HTML as artifact alongside PDF
    return HTML(string=html_content).write_pdf(
        stylesheets=[CSS("templates/pdf/floor_plans/v1.0/styles.css")],
    )
```

### 13.5 Sample YAML Spec Pattern

```yaml
# src/backend/app/exports/templates/xlsx/architecture_boq/v1.0/schema.yaml

workbook:
  audit_metadata_sheet: metadata
  default_font: "Sarabun, Arial"

sheets:
  - name: BOQ
    columns:
      - key: code
        header: Code
        width: 8
        format: text
      - key: description
        header: Description
        width: 40
        format: text
      - key: quantity
        header: Quantity
        width: 12
        format: number
        decimals: 2
      - key: unit
        header: Unit
        width: 8
      - key: unit_price
        header: Unit Price (THB)
        width: 14
        format: currency
      - key: total
        header: Total (THB)
        width: 14
        format: currency
        formula: "=D{row}*E{row}"
      - key: source
        header: Price Source
        width: 20
    sum_row:
      label: TOTAL
      sum_column: total
    styles:
      header_fill: "#1F2937"
      header_font_color: "#FFFFFF"
      header_bold: true

  - name: Quantity Trace
    columns:
      - key: code
      - key: trace_source
      - key: calculation
```

### 13.6 Estimated Migration Effort

```
Phase 1 (~2-3 weeks): PDF migration
  - Set up Jinja2 + WeasyPrint
  - Migrate A1 (Floor Plans) as POC
  - Verify against existing @current tests
  - Add HTML intermediate artifact

Phase 2 (~1 week): XLSX YAML schema
  - Define schema YAML for A5 (BOQ)
  - Migrate openpyxl generator to read YAML
  - Same generator → all schedule sheets

Phase 3 (~1 week): DXF YAML config
  - Layer/block library YAML
  - Generator reads YAML at startup
  - Block library .dwg files committed to repo

Phase 4 (~1 week): Remaining documents
  - Migrate E1-X2 PDFs to HTML
  - Migrate remaining schedules to YAML

Total: ~5-6 weeks of focused refactor work
```

---

## 14. Acceptance Criteria

```
☐ test_pdf_architecture.py — 8+ tests, all @current pass
☐ test_pdf_electrical.py — 6+ tests, all @current pass
☐ test_pdf_sanitary.py — 4+ tests, all @current pass
☐ test_pdf_civil.py — 4+ tests, all @current pass
☐ test_pdf_cross.py — 4+ tests, all @current pass
☐ test_xlsx_boq.py — 6+ tests, all @current pass
☐ test_xlsx_load_schedule.py — 4+ tests, all @current pass
☐ test_xlsx_schedules.py — 5+ tests, all @current pass
☐ test_dxf_full.py — 15+ tests, all @current pass
☐ test_zip_packages.py — 8+ tests, all @current pass
☐ test_mojibake_guard.py — 4+ tests, all @current pass
☐ test_pdf_a_compliance.py — 2+ @current tests pass; @future documented
☐ @future tests documented with tracking issues
☐ Refactor recommendation reviewed by next phase owner
☐ All Phase 11B + Wave 1-4 refactor tests still pass
☐ Total test execution < 15 min (excluding @future)
```

---

## 15. Common Pitfalls

### 15.1 Loading the Whole PDF When You Only Need Metadata

```python
# WRONG — extracts all pages just to read metadata
reader = PdfReader(io.BytesIO(pdf_bytes))
text = "\n".join(p.extract_text() for p in reader.pages)  # slow!
producer = reader.metadata.producer

# RIGHT — read metadata without extracting text
reader = PdfReader(io.BytesIO(pdf_bytes))
producer = reader.metadata.producer  # fast
```

### 15.2 Comparing Floats Without Tolerance

```python
# WRONG
assert wall_length == 4000.0  # may fail due to float precision

# RIGHT
assert abs(wall_length - 4000.0) < 1.0  # 1mm tolerance
```

### 15.3 Asserting Whitespace-Sensitive PDF Text

```python
# WRONG — pdf text often has weird spacing/line breaks
assert "Floor 1" in text  # may fail if it's "F l o o r   1"

# RIGHT — normalize first
import re
normalized = re.sub(r"\s+", " ", text).lower()
assert "floor 1" in normalized
```

### 15.4 Forgetting to Close Workbook

```python
# WRONG — leaks file handle in long-running test suites
wb = load_workbook(io.BytesIO(bytes_))
# ... use wb ...

# RIGHT — context manager or explicit close
wb = load_workbook(io.BytesIO(bytes_))
try:
    # ... use wb ...
finally:
    wb.close()
```

### 15.5 ezdxf Query Syntax Errors

```python
# WRONG — invalid query syntax silently returns empty
list(msp.query("LWPOLYLINE[layer == 'A-WALL']"))  # double = wrong

# RIGHT
list(msp.query("LWPOLYLINE[layer=='A-WALL']"))    # single space
```

### 15.6 Hardcoding Test Data Instead of Using Scenarios

```python
# WRONG
def test_pdf_has_2_floors(client, user_a, project_of_a):
    client.post(..., json={"message": "2 floors 3 BR ..."})  # duplicated
    ...

# RIGHT — use scenario fixture (File 01)
def test_pdf_has_floors(client, user_a, project_of_a):
    scenario = get_scenario("A")
    client.post(..., json={"message": scenario.brief_en})
    # ...
    expected_floors = scenario.expected_spec["program.floor_count.value"]
```

---

## End of File 02

```
Next file: 03_LIVE_ACCEPTANCE_AND_ISOLATION.md
Reason: 03 uses scenarios from 01 + parser patterns from this file.
```
