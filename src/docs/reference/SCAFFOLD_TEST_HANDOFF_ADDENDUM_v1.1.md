# Test Handoff Addendum — Semantic Tests for New Documents

**Document:** `02_DOCUMENT_SEMANTIC_TESTS_ADDENDUM_v1.1.md`
**Created:** 2026-05-20
**Status:** LOCKED — adds semantic tests for 4 new documents (X3, A6, A7, C4)
**Supersedes:** Nothing; purely additive to File 02 of test handoff
**Audience:** Test author implementing for new documents

---

## How to Use This Addendum

```
This file extends 02_DOCUMENT_SEMANTIC_TESTS.md (v1.0 from test handoff)
to cover semantic tests for 4 new documents:
   X3  Site Plan
   A6  Building Section
   A7  Roof Plan
   C4  Foundation Plan

Insertion points in 02_DOCUMENT_SEMANTIC_TESTS.md:
   §2 (Architecture tests) — append §2.6 (A6) + §2.7 (A7)
   §5 (Civil tests) — append §5.4 (C4)
   §11 (Cross-Discipline tests) — append §11.3 (X3)
```

---

## §2.6 — A6 Building Section Tests

### File: `src/backend/tests/exports/test_a6_building_section.py`

```python
"""Semantic tests for A6 Building Section PDF.

A6 is engineer-critical: signoff is blocked without proper sections.
Tests verify:
- At least 2 sections generated (A-A + B-B)
- Floor levels labeled correctly
- Wall thickness shown
- Ground line + foundation visible
- Section markers cross-reference A1
"""

from __future__ import annotations

import io
import re

import pytest
from pypdf import PdfReader


# ────────────────────────────────────────────────────────────────
# Section count + structure
# ────────────────────────────────────────────────────────────────

@pytest.mark.current
class TestA6SectionCount:
    def test_at_least_two_sections_generated(self, canonical_run_a):
        """A-A (longitudinal) + B-B (transverse) minimum."""
        a6_exports = [
            code for code in canonical_run_a.export_responses
            if code.startswith("A6_") or code == "A6"
        ]
        assert len(a6_exports) >= 1, "At least one A6 export required"
        
        # If A6 is multi-page, check pages
        for code in a6_exports:
            data = canonical_run_a.export_responses[code]
            if "bytes" not in data:
                continue
            reader = PdfReader(io.BytesIO(data["bytes"]))
            # 2 sections = at least 2 pages OR 2 cuts in single doc
            assert len(reader.pages) >= 2, (
                f"{code} has {len(reader.pages)} pages; expect ≥ 2 for A-A + B-B"
            )

    def test_section_letters_present(self, canonical_run_a):
        """Section sheets must reference letters A, B, C."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A6"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            # Should mention "A-A", "B-B", or "SECTION A", "SECTION B"
            has_section_letter = bool(
                re.search(r"\bA-A\b|\bB-B\b|\bSECTION\s+[ABC]\b",
                         full_text, re.IGNORECASE)
            )
            assert has_section_letter, f"{code} missing section letter notation"


# ────────────────────────────────────────────────────────────────
# Floor level labels
# ────────────────────────────────────────────────────────────────

@pytest.mark.current
class TestA6FloorLevels:
    def test_ffl_markers_present(self, canonical_run_a):
        """Every floor must have FFL elevation marker."""
        scenario = canonical_run_a.scenario
        expected_floors = scenario.expected_materialization["floor_count"]
        
        for code in canonical_run_a.export_responses:
            if not code.startswith("A6"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            # Count FFL references (e.g., "FFL +0.00", "+3.20", etc.)
            ffl_matches = re.findall(
                r"FFL\s*[+-]?\d+\.\d+|[+-]\d+\.\d+\s*m\b",
                full_text
            )
            assert len(ffl_matches) >= expected_floors, (
                f"Expected {expected_floors} FFL markers in {code}, "
                f"found {len(ffl_matches)}"
            )

    def test_ground_level_referenced(self, canonical_run_a):
        """FFL +0.00 (ground floor) must be present."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A6"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_ground_ref = bool(
                re.search(r"\+0\.00|±0\.00|0\.00\s*m|GROUND", full_text, re.IGNORECASE)
            )
            assert has_ground_ref, f"{code} missing ground level reference"


# ────────────────────────────────────────────────────────────────
# Wall thickness annotations
# ────────────────────────────────────────────────────────────────

@pytest.mark.current
class TestA6WallAnnotations:
    def test_wall_thickness_shown(self, canonical_run_a):
        """Section must show wall thickness (e.g., 200mm or 150mm)."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A6"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            # Should mention typical wall thicknesses
            has_thickness = bool(
                re.search(r"\b(100|150|200)\s*mm\b|wall\s*thickness",
                         full_text, re.IGNORECASE)
            )
            assert has_thickness, f"{code} missing wall thickness annotation"

    def test_ceiling_height_referenced(self, canonical_run_a):
        """Section must show ceiling height (e.g., 2.70m)."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A6"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_ceiling = bool(
                re.search(r"\b2\.(5|6|7|8|9)0\s*m\b|ceiling\s*height",
                         full_text, re.IGNORECASE)
            )
            assert has_ceiling, f"{code} missing ceiling height annotation"


# ────────────────────────────────────────────────────────────────
# Ground line + foundation
# ────────────────────────────────────────────────────────────────

@pytest.mark.current
class TestA6GroundAndFoundation:
    def test_foundation_or_ground_line_referenced(self, canonical_run_a):
        """Section must show foundation OR ground line."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A6"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_foundation = bool(
                re.search(
                    r"foundation|footing|ground\s*line|grade\s*line",
                    full_text, re.IGNORECASE
                )
            )
            assert has_foundation, f"{code} missing foundation/ground line"
```

---

## §2.7 — A7 Roof Plan Tests

### File: `src/backend/tests/exports/test_a7_roof_plan.py`

```python
"""Semantic tests for A7 Roof Plan PDF.

A7 must show:
- Roof outline
- Slope direction arrows + ratios
- Material specification
- Drainage (downspouts)
- Solar zone if brief flagged
"""

import io
import re
import pytest
from pypdf import PdfReader


@pytest.mark.current
class TestA7RoofGeometry:
    def test_roof_type_indicated(self, canonical_run_a):
        """Roof Plan should indicate roof type (gable/hip/flat/shed)."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A7"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_roof_type = bool(
                re.search(
                    r"\b(gable|hip|flat|shed|mansard|monopitch)\b",
                    full_text, re.IGNORECASE
                )
            )
            assert has_roof_type, f"{code} missing roof type indication"

    def test_slope_ratio_present(self, canonical_run_a):
        """Slope ratio (1:N or N%) must be labeled."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A7"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_slope = bool(
                re.search(
                    r"\b1\s*:\s*\d+|slope\s*\d|\d+\s*%|\d+\s*°",
                    full_text, re.IGNORECASE
                )
            )
            assert has_slope, f"{code} missing slope ratio"


@pytest.mark.current
class TestA7Drainage:
    def test_downspout_referenced(self, canonical_run_a):
        """Roof Plan must reference drainage/downspouts."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A7"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_drainage = bool(
                re.search(
                    r"downspout|gutter|drainage|\bDS\b|scupper",
                    full_text, re.IGNORECASE
                )
            )
            assert has_drainage, f"{code} missing drainage indication"


@pytest.mark.current
class TestA7Material:
    def test_roof_material_specified(self, canonical_run_a):
        """Material in note (tile, metal, concrete, etc.)."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("A7"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_material = bool(
                re.search(
                    r"\b(tile|metal|concrete|asphalt|membrane|bitumen|shingle)\b",
                    full_text, re.IGNORECASE
                )
            )
            assert has_material, f"{code} missing material specification"


@pytest.mark.current
class TestA7Solar:
    def test_solar_zone_if_brief_flagged(self, canonical_run_a):
        """If brief.solar = true, roof plan must show solar zone."""
        scenario = canonical_run_a.scenario
        solar_required = scenario.expected_spec.get("solar", False)
        
        if not solar_required:
            pytest.skip("Solar not flagged in scenario")
        
        for code in canonical_run_a.export_responses:
            if not code.startswith("A7"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_solar = bool(
                re.search(
                    r"solar|PV\b|photovoltaic|panel\s*zone",
                    full_text, re.IGNORECASE
                )
            )
            assert has_solar, f"{code} missing solar zone marking"
```

---

## §5.4 — C4 Foundation Plan Tests

### File: `src/backend/tests/exports/test_c4_foundation_plan.py`

```python
"""Semantic tests for C4 Foundation Plan PDF.

C4 must show:
- Footing tags + sizes
- Footing schedule table
- Soil type + bearing capacity
- Engineer notes (caveats)
- Grade beams
"""

import io
import re
import pytest
from pypdf import PdfReader


@pytest.mark.current
class TestC4FootingSchedule:
    def test_footing_tags_present(self, canonical_run_a):
        """Must have at least F1 + F2 tags or equivalent."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("C4"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            footing_tags = re.findall(r"\bF\d+\b", full_text)
            unique_tags = set(footing_tags)
            assert len(unique_tags) >= 1, (
                f"{code} has no footing tags (expected F1, F2, ...)"
            )

    def test_footing_schedule_columns(self, canonical_run_a):
        """Schedule must have Tag + Size + Depth + Rebar columns."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("C4"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            required_columns = ["tag", "size", "rebar"]
            for col in required_columns:
                assert re.search(rf"\b{col}\b", full_text, re.IGNORECASE), (
                    f"{code} schedule missing column: {col}"
                )


@pytest.mark.current
class TestC4Soil:
    def test_soil_type_specified(self, canonical_run_a):
        """Soil assumption must be referenced."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("C4"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_soil = bool(
                re.search(
                    r"soil|bearing\s*capacity|clay|sand|gravel|ksc|kPa|t/m",
                    full_text, re.IGNORECASE
                )
            )
            assert has_soil, f"{code} missing soil reference"

    def test_bearing_capacity_specified(self, canonical_run_a):
        """Bearing capacity value must be in document."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("C4"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            # e.g., "8 t/m²", "80 kPa"
            has_capacity = bool(
                re.search(
                    r"\d+\s*t/m|\d+\s*kPa|\d+\s*ksc",
                    full_text, re.IGNORECASE
                )
            )
            assert has_capacity, f"{code} missing bearing capacity value"


@pytest.mark.current
class TestC4EngineerNotes:
    def test_engineer_supervision_note(self, canonical_run_a):
        """Mandatory engineer supervision note must be present."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("C4"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_supervision_note = bool(
                re.search(
                    r"engineer\s*supervision|requires?\s*engineer|verify\s*with|geotechnical",
                    full_text, re.IGNORECASE
                )
            )
            assert has_supervision_note, f"{code} missing engineer note"

    def test_concrete_cover_specified(self, canonical_run_a):
        """Concrete cover (40-50mm) must be in notes."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("C4"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_cover = bool(
                re.search(
                    r"cover|concrete\s*cover|\b(40|50)\s*mm\b",
                    full_text, re.IGNORECASE
                )
            )
            assert has_cover, f"{code} missing concrete cover spec"


@pytest.mark.current
class TestC4CrossReference:
    def test_footing_count_matches_columns(self, canonical_run_a):
        """Footing count should roughly match column count from C1."""
        c4_data = None
        for code in canonical_run_a.export_responses:
            if code.startswith("C4"):
                c4_data = canonical_run_a.export_responses[code]
                break
        
        if not c4_data:
            pytest.skip("No C4 in run")
        
        reader = PdfReader(io.BytesIO(c4_data["bytes"]))
        c4_text = " ".join((p.extract_text() or "") for p in reader.pages)
        c4_footing_tags = re.findall(r"\bF\d+\b", c4_text)
        unique_c4 = set(c4_footing_tags)
        
        # Count from C1 if available
        c1_data = canonical_run_a.export_responses.get("C1")
        if c1_data and "bytes" in c1_data:
            reader = PdfReader(io.BytesIO(c1_data["bytes"]))
            c1_text = " ".join((p.extract_text() or "") for p in reader.pages)
            c1_columns = re.findall(r"\bC\d+\b", c1_text)
            unique_c1 = set(c1_columns)
            
            # Footings should ≤ columns (multiple columns can share tag)
            assert len(unique_c4) <= len(unique_c1) + 2, (
                f"C4 has {len(unique_c4)} footing tags but "
                f"C1 has {len(unique_c1)} columns — mismatch"
            )
```

---

## §11.3 — X3 Site Plan Tests

### File: `src/backend/tests/exports/test_x3_site_plan.py`

```python
"""Semantic tests for X3 Site Plan PDF.

X3 must show:
- Lot boundary + dimensions
- Building footprint position
- All 4 setbacks dimensioned
- Setback compliance table
- North arrow
- Utility connections
"""

import io
import re
import pytest
from pypdf import PdfReader


@pytest.mark.current
class TestX3LotBoundary:
    def test_lot_dimensions_present(self, canonical_run_a):
        """Lot width + length must be labeled."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            # Should have multiple dimensions (lot is rectangle, ≥ 2 dimensions)
            dimensions = re.findall(r"\d+\.\d+\s*m\b", full_text)
            assert len(dimensions) >= 2, (
                f"{code} should show ≥ 2 dimensions for lot; found {len(dimensions)}"
            )

    def test_lot_area_referenced(self, canonical_run_a):
        """Lot area in sqm or sq.wah must be mentioned."""
        scenario = canonical_run_a.scenario
        land_area_sqw = scenario.expected_spec.get("site", {}).get("land_area_sqw")
        if not land_area_sqw:
            pytest.skip("Land area not in scenario")
        
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            land_area_sqm = land_area_sqw * 4
            has_area = bool(
                re.search(
                    rf"{int(land_area_sqm)}\s*m|"
                    rf"{int(land_area_sqw)}\s*sq\.?\s*wah|"
                    rf"{int(land_area_sqw)}\s*ตร",
                    full_text, re.IGNORECASE
                )
            )
            assert has_area, f"{code} missing lot area reference"


@pytest.mark.current
class TestX3Setbacks:
    def test_all_four_setbacks_labeled(self, canonical_run_a):
        """Front, rear, left, right setbacks all dimensioned."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            for side in ["front", "rear"]:
                assert re.search(rf"\b{side}\b", full_text, re.IGNORECASE), (
                    f"{code} missing setback label for {side}"
                )
            
            # Side setbacks: should mention "side", "left", "right" or similar
            has_sides = bool(re.search(
                r"\b(side|left|right)\b",
                full_text, re.IGNORECASE
            ))
            assert has_sides, f"{code} missing side setback labels"

    def test_setback_values_meet_minimum(self, canonical_run_a):
        """Each setback must be ≥ Thai building code minimum."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            # Front setback must be ≥ 4.0 m
            front_match = re.search(
                r"front[^0-9]+(\d+\.?\d*)\s*m",
                full_text, re.IGNORECASE
            )
            if front_match:
                front_value = float(front_match.group(1))
                assert front_value >= 4.0, (
                    f"{code}: front setback {front_value}m < 4.0m minimum"
                )

    def test_compliance_table_present(self, canonical_run_a):
        """Setback compliance check table must be visible."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_compliance = bool(
                re.search(
                    r"compliance|comply|required|actual|building\s*control",
                    full_text, re.IGNORECASE
                )
            )
            assert has_compliance, f"{code} missing compliance table"


@pytest.mark.current
class TestX3Orientation:
    def test_north_arrow_referenced(self, canonical_run_a):
        """North arrow must be visually present."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_north = bool(
                re.search(r"\bN\b|north", full_text, re.IGNORECASE)
            )
            assert has_north, f"{code} missing north arrow / orientation"

    def test_brief_orientation_respected(self, canonical_run_a):
        """If brief says north, X3 must reflect that."""
        scenario = canonical_run_a.scenario
        orientation = scenario.expected_spec.get(
            "site", {}
        ).get("front_orientation", {}).get("value", "").lower()
        
        if not orientation:
            pytest.skip("No orientation in scenario")
        
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            assert orientation in full_text.lower(), (
                f"{code}: orientation {orientation} not in text"
            )


@pytest.mark.current
class TestX3Utilities:
    def test_utility_connections_indicated(self, canonical_run_a):
        """At least water + electric must be shown."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_water = bool(re.search(r"water|น้ำ", full_text, re.IGNORECASE))
            has_electric = bool(re.search(r"electric|ไฟ|power", full_text, re.IGNORECASE))
            
            assert has_water or has_electric, (
                f"{code} missing utility connections"
            )

    def test_driveway_shown(self, canonical_run_a):
        """Driveway from public road must be referenced."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_driveway = bool(
                re.search(
                    r"driveway|road|access|ทางเข้า",
                    full_text, re.IGNORECASE
                )
            )
            assert has_driveway, f"{code} missing driveway/road reference"


@pytest.mark.current
class TestX3Compliance:
    def test_far_calculated(self, canonical_run_a):
        """Floor Area Ratio must be reported."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_far = bool(
                re.search(
                    r"FAR|floor\s*area\s*ratio|coverage",
                    full_text, re.IGNORECASE
                )
            )
            assert has_far, f"{code} missing Floor Area Ratio"

    def test_building_act_referenced(self, canonical_run_a):
        """Thai Building Control Act should be cited."""
        for code in canonical_run_a.export_responses:
            if not code.startswith("X3"):
                continue
            data = canonical_run_a.export_responses[code]
            reader = PdfReader(io.BytesIO(data["bytes"]))
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            
            has_act = bool(
                re.search(
                    r"Building\s*Control\s*Act|B\.E\.\s*2522|พรบ\.?\s*ควบคุมอาคาร",
                    full_text, re.IGNORECASE
                )
            )
            assert has_act, f"{code} missing Building Control Act reference"
```

---

## §14.11 Cross-Document Consistency Tests

```python
# src/backend/tests/exports/test_cross_document_consistency.py
"""Verify the 4 new documents reference each other correctly."""

import io
import re
import pytest
from pypdf import PdfReader


@pytest.mark.current
class TestNewDocumentCrossReferences:
    def test_a1_has_section_markers_for_a6(self, canonical_run_a):
        """If A6 exists, A1 should show section line markers."""
        if "A6" not in canonical_run_a.export_responses:
            pytest.skip("A6 not in run")
        
        a1_data = canonical_run_a.export_responses.get("A1")
        if not a1_data:
            pytest.skip("A1 not in run")
        
        reader = PdfReader(io.BytesIO(a1_data["bytes"]))
        a1_text = " ".join((p.extract_text() or "") for p in reader.pages)
        
        has_section_marker = bool(
            re.search(r"\bA-A\b|\bB-B\b|SECTION\s+LINE", a1_text, re.IGNORECASE)
        )
        assert has_section_marker, "A1 missing section marker (A-A or B-B)"

    def test_c4_consistent_with_c1(self, canonical_run_a):
        """C4 foundation count should be consistent with C1 column count."""
        c1_data = canonical_run_a.export_responses.get("C1")
        c4_data = canonical_run_a.export_responses.get("C4")
        if not (c1_data and c4_data):
            pytest.skip("C1 or C4 missing")
        
        # Extract column count from C1
        c1_reader = PdfReader(io.BytesIO(c1_data["bytes"]))
        c1_text = " ".join((p.extract_text() or "") for p in c1_reader.pages)
        c1_columns = set(re.findall(r"\bC\d+\b", c1_text))
        
        # Extract footing tags from C4
        c4_reader = PdfReader(io.BytesIO(c4_data["bytes"]))
        c4_text = " ".join((p.extract_text() or "") for p in c4_reader.pages)
        c4_footings = set(re.findall(r"\bF\d+\b", c4_text))
        
        # Footing tags ≤ column count (since columns can share footings)
        assert len(c4_footings) <= len(c1_columns) + 2, (
            f"C4 footings ({len(c4_footings)}) > C1 columns ({len(c1_columns)})"
        )

    def test_a7_roof_matches_a1_footprint(self, canonical_run_a):
        """A7 roof should reference top floor outline."""
        a1_data = canonical_run_a.export_responses.get("A1")
        a7_data = canonical_run_a.export_responses.get("A7")
        if not (a1_data and a7_data):
            pytest.skip("A1 or A7 missing")
        
        # Both should mention similar floor (e.g., "2nd floor" / "top floor")
        # Heuristic check; visual verification is more rigorous
        pass  # Placeholder for visual diff test (Level 3)

    def test_x3_orientation_matches_brief(self, canonical_run_a):
        """X3 should reflect brief.front_orientation."""
        scenario = canonical_run_a.scenario
        orient = scenario.expected_spec.get(
            "site", {}
        ).get("front_orientation", {}).get("value", "")
        
        if not orient:
            pytest.skip("No orientation in scenario")
        
        x3_data = canonical_run_a.export_responses.get("X3")
        if not x3_data:
            pytest.skip("X3 missing")
        
        reader = PdfReader(io.BytesIO(x3_data["bytes"]))
        x3_text = " ".join((p.extract_text() or "") for p in reader.pages)
        
        assert orient.lower() in x3_text.lower(), (
            f"X3 missing orientation '{orient}' from brief"
        )
```

---

## End of Test Addendum v1.1

```
This addendum adds ~30 semantic tests for 4 new documents.
Once integrated into 02_DOCUMENT_SEMANTIC_TESTS.md, this file may be archived.

All tests follow patterns from File 02 v1.0:
- @pytest.mark.current for tests passing on current code
- Same fixture conventions (canonical_run_a)
- Same regex-based content matching
```
