# Phase 23.5 — Track B Research: Test-to-Requirement Coverage and Gap Analysis

**Created:** 2026-05-23
**Author:** deepseek-coder (Researcher)
**Status:** COMPLETE
**Scope:** Analyze test/acceptance contracts vs. existing test suite; map coverage; identify gaps; produce prioritized action list for LOD 300 enforcement

---

## 1. Executive Summary

SCAFFOLD's test infrastructure has grown substantially but reveals a **critical gap pattern**: most existing tests operate at **SHALLOW** depth — they verify file opens, metadata presence, and content existence keywords, but do NOT enforce **LOD 300 element counts, cross-document consistency, formula derivations, or source-data traceability**.

### Key Findings

| Category | Status | Count |
|----------|--------|-------|
| @current passing tests | ~90+ across 55+ test files | Strong |
| @future tests (specs for missing generators) | 15 tests across 2 files | Documented |
| **Tests at LOD 300 depth** | **~5-10% of current tests** | **CRITICAL GAP** |
| **Tests enforcing element count contract (§3)** | **ZERO** | **MISSING** |
| **Cross-document consistency tests** | **ZERO @current; 1 stub in addendum** | **MISSING** |
| **Review packet validator** | Implemented, but only checks file presence | **SHALLOW** |
| **Live acceptance tests** | Partially implemented (Wave 2/3) | Partial |
| **Mojibake guard** | Implemented (Thai EN + document encoding) | ADEQUATE |
| **RAG citation traceability** | Implemented (citation relevance + corpus boundary) | ADEQUATE |
| **Negative controls** | **ZERO** | **MISSING** |

### Critical Risks

1. **No test enforces the LOD 300 element count contract** — the core of what makes SCAFFOLD MVP "Done" per DoD v1.1. Generators could produce empty-looking documents and tests would pass.
2. **No cross-document consistency test is @current** — the addendum's `test_cross_document_consistency.py` tests are skipped markers only. C1 beam count matching C2 rebar rows? Not tested.
3. **No negative control tests exist** — no test proves that a known-bad artifact (mojibake, missing file, wrong lineage) would actually be caught.
4. **Formula derivation tests are all @future** — BOQ XLSX formulas exist but tests don't verify them.
5. **No integration between the review packet contract and test execution** — packets are built but not validated against the `REVIEW_PACKET_CONTRACT.md` schema at PASS time.

---

## 2. Test-to-Requirement Coverage Matrix

### 2.1 DoD v1.1 Requirements

| Contract Doc | Requirement | Existing Test File | Test Function | Depth | Action Needed |
|-------------|-------------|-------------------|---------------|-------|--------------|
| DoD v1.1 §3.1 | A1 Floor Plans: walls as closed polylines | `test_dxf_content.py` | `test_room_entities_on_room_area_layer` | LOD300 | OK — checks closed polylines |
| DoD v1.1 §3.1 | A1: Door openings on A-DOOR | `test_dxf_content.py` | layer existence check | SHALLOW | Needs entity count on A-DOOR |
| DoD v1.1 §3.1 | A1: Window openings on A-WINDOW | `test_dxf_content.py` | layer existence | SHALLOW | Needs entity count |
| DoD v1.1 §3.1 | A1: Room labels on A-TEXT | `test_dxf_content.py` | `test_room_text_annotations_exist` | SHALLOW | Content match against spec |
| DoD v1.1 §3.1 | A1: Auto-dimensions A-DIMS | `test_dxf_content.py` | none for A-DIMS entities | MISSING | Count DIMENSION entities |
| DoD v1.1 §3.1 | A1: North arrow + scale bar | `test_dxf_content.py` | `test_north_arrow_exists` + `test_title_block_scale_bar_and_audit_xdata_exist` | LOD300 | OK — checks north arrow lines and scale bar |
| DoD v1.1 §3.1 | A1: Title block | `test_dxf_content.py` | `test_title_block_scale_bar_and_audit_xdata_exist` | LOD300 | OK |
| DoD v1.1 §3.1 | A1: Audit tag in XMP | `test_pdf_content.py` | `test_floor_plan_pdf_has_minimum_size` (metadata check) | LOD300 | OK — checks SCAFFOLD in metadata |
| DoD v1.1 §3.1 | A1: $INSUNITS = 4 | `test_dxf_content.py` | `test_units_are_millimeters` | LOD300 | OK |
| DoD v1.1 §3.1 | A1: Layer colors per CAD standard | `test_drawing_convention.py` | `test_dxf_uses_canonical_layers_units_and_audit_xdata` | SHALLOW | Layer existence only, not color |
| DoD v1.1 §3.1 | A2: Elevations (4 facades) | `test_future_document_quality.py` | `test_pdf_exports_validate_against_pdfa_profile` | @future | Planned M3 |
| DoD v1.1 §3.1 | A3: Door Schedule XLSX | `test_v1_1_catalog_guard.py` | Justified gap (M2) | MISSING | Planned M2 |
| DoD v1.1 §3.1 | A4: Window Schedule XLSX | `test_v1_1_catalog_guard.py` | Justified gap (M2) | MISSING | Planned M2 |
| DoD v1.1 §3.1 | A5: Architecture BOQ XLSX | `test_xlsx_content.py` | `test_boq_arch_has_expected_columns`, `test_boq_arch_has_data_rows`, etc. | SHALLOW | Has minimal rows/columns, no formula check, no price source check |
| DoD v1.1 §3.1 | A6: Building Sections | `test_a6_a7_c4_x3_future.py` | @future, skip with M3 reason | MISSING | Planned M3 |
| DoD v1.1 §3.1 | A7: Roof Plan | `test_a6_a7_c4_x3_future.py` | @future, skip with M3.5 reason | MISSING | Planned M3.5 |
| DoD v1.1 §3.2 | E1: Single Line Diagram PDF | `test_pdf_content.py` | `test_owner_summary_contains_brief_values` (partial) | SHALLOW | No E1-specific test |
| DoD v1.1 §3.2 | E2: Load Schedule XLSX | `test_xlsx_content.py` | `test_schedule_xlsx_no_inline_str_cells` | SHALLOW | inlineStr only; no load-value assertions |
| DoD v1.1 §3.2 | E3: Lighting RCP PDF | Justified gap (M3.5) | — | MISSING | Planned M3.5 |
| DoD v1.1 §3.2 | E4: Receptacle Plan PDF | Justified gap (M3.5) | — | MISSING | Planned M3.5 |
| DoD v1.1 §3.2 | E5: AutoLISP Script | No test exists | — | MISSING | Needs generator + test |
| DoD v1.1 §3.3 | C1: Structural Calc PDF | No @current C1 specific test | — | MISSING | C1 must have beam/column/slab tables |
| DoD v1.1 §3.3 | C2: Rebar Schedule XLSX | No @current C2 specific test | — | MISSING | No rebar schedule test |
| DoD v1.1 §3.3 | C3: Load Combinations PDF | Justified gap (M3.5) | — | MISSING | Planned M3.5 |
| DoD v1.1 §3.3 | C4: Foundation Plan PDF | `test_a6_a7_c4_x3_future.py` | @future, skip with M3.5 reason | MISSING | Planned M3.5 |
| DoD v1.1 §3.4 | S1: Pipe Layout PDF | No S1-specific test | — | MISSING | No sanitary PDF test |
| DoD v1.1 §3.4 | S2: Fixture Schedule XLSX | No @current S2 test | — | MISSING | No fixture schedule test |
| DoD v1.1 §3.4 | S3: Pump & Tank Calc PDF | No S3-specific test | — | MISSING | No pump calc test |
| DoD v1.1 §3.5 | X1: Project Summary PDF | `test_pdf_content.py` | `test_owner_summary_contains_brief_values` | SHALLOW | Checks keywords only |
| DoD v1.1 §3.5 | X2: Validation Report PDF | `test_v1_1_catalog_guard.py` | Justified gap (M5) | MISSING | Planned M5 |
| DoD v1.1 §3.5 | X3: Site Plan PDF | `test_a6_a7_c4_x3_future.py` | @future, skip with M3.5 reason | MISSING | Planned M3.5 |

### 2.2 LOD 300 Element Count Requirements (SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION §3)

| Doc | Element | Min Count | Test Exists | Status |
|-----|---------|-----------|-------------|--------|
| A1 | Dimension strings per floor | ≥ 4 | No | MISSING |
| A1 | Door openings per floor | ≥ #rooms/floor | No | MISSING |
| A1 | Window openings per floor | ≥ 2 | No | MISSING |
| A1 | Room labels | ≥ room count | Yes (keyword) | SHALLOW |
| A1 | Wall polylines closed | ≥ 4 | Yes | LOD300 |
| A2 | Elevation labels | ≥ 4 | @future only | MISSING |
| A3 | Door rows | ≥ 5 | @future only | MISSING |
| A4 | Window rows | ≥ 5 | @future only | MISSING |
| A5 | BOQ rows | ≥ 20 | Yes (unconditional) | SHALLOW |
| A6 | Section cuts | ≥ 2 | @future only | MISSING |
| A7 | Slope annotations | ≥ 1 | @future only | MISSING |
| C1 | Beam table rows | ≥ 1 | No test at all | MISSING |
| C1 | Column table rows | ≥ 1 | No test at all | MISSING |
| C1 | Slab table rows | ≥ 1 | No test at all | MISSING |
| C1 | Formula derivations | ≥ 3 | No test at all | MISSING |
| C2 | Rebar rows | ≥ member count | No test at all | MISSING |
| C3 | Load combinations | 6 | @future only | MISSING |
| C4 | Footing tags | ≥ 2 | @future only | MISSING |
| C4 | Footing cross-sections | ≥ 1 | @future only | MISSING |
| E2 | Circuit rows | ≥ 5 | No (inlineStr test only) | SHALLOW |
| E2 | Wire sizes mm² | ≥ 3 | No | MISSING |
| E2 | Phase column (if 3φ) | Yes | No | MISSING |
| S1 | Supply + drain + vent | All 3 | No test at all | MISSING |
| S1 | Riser diagram | Present | No test at all | MISSING |
| S1 | Slope annotations | Present | No test at all | MISSING |
| S2 | Fixture rows with WSFU/DFU | ≥ 3 | No test at all | MISSING |
| S3 | Demand + tank + pump | All 3 | No test at all | MISSING |

### 2.3 Cross-Cutting Requirements (multiple contract docs)

| Requirement | Contract Source | Test Exists | Depth | Action |
|-------------|---------------|-------------|-------|--------|
| No mojibake in any artifact | DoD v1.1 §4 + LOD spec §1.3 | `test_document_encoding.py` | LOD300 | OK — comprehensive |
| No inlineStr in XLSX | Phase 11B regression | `test_xlsx_content.py` (TestXLSXCellTypeIntegrity) | LOD300 | OK — excellent regression coverage |
| Audit tag SCAFFOLD-RUN in every artifact | DoD v1.1 §4.1-4.4 | `test_pdf_content.py` + `test_dxf_content.py` | LOD300 | OK |
| English-first | Locked decision L3 | `test_english_first.py` | LOD300 | OK |
| User isolation (A/B) | DoD §2 | `test_child_resource_access.py`, `test_session_isolation.py` | LOD300 | OK — comprehensive unit tests |
| Live isolation | DoD §6 | `test_wave_2_3_live.py` | LOD300 | OK — live tests |
| RAG corpus boundary | DoD §2 + LOD spec | `test_corpus_boundary.py` | LOD300 | OK |
| ZIP manifest + audience policy | DoD §4.4 | `test_zip_manifest.py` | LOD300 | OK — comprehensive |
| DXF version ≥ AC1024 | DoD §4.3 | `test_dxf_content.py`, `test_drawing_convention.py` | LOD300 | OK |
| Review packet validator | REVIEW_PACKET_CONTRACT.md | `test_review_packet_service.py` | SHALLOW | Only checks file presence, not content |

---

## 3. Semantic Test Gap Analysis (per document)

### 3.1 Architecture (A1-A7)

| Doc | Existing Test Level | LOD 300 Shortfalls |
|-----|-------------------|-------------------|
| **A1** | SHALLOW-Adequate | ✓ Wall polylines closed, ✓ north arrow, ✓ scale bar, ✓ audit metadata. **MISSING:** dimension string count (≥4), door/window count per floor, fixture symbols, section line markers (for A6), wall hatch type |
| **A2** | @future only | No @current tests at all. LOD 300 requires: 4 facade labels, FFL elevation markers, window count per elevation |
| **A3** | @future only (M2) | No @current tests. LOD 300 requires: door rows ≥ 5, dimension columns (W×H), material, notes |
| **A4** | @future only (M2) | Same as A3 — window rows ≥ 5 |
| **A5** | SHALLOW | ✓ Has data rows, ✓ has columns. **MISSING:** formula derivation, price source column, ≥20 row count at data sheet level, BOQ-DW cross-check with A3/A4 |
| **A6** | @future (M3) | No @current tests. Generator does not exist. |
| **A7** | @future (M3.5) | No @current tests. Generator does not exist. |

### 3.2 Electrical (E1-E5)

| Doc | Existing Test Level | LOD 300 Shortfalls |
|-----|-------------------|-------------------|
| **E1** | MISSING | No @current E1-specific test exists. LOD 300 requires: main breaker spec, sub-panel labels, circuit count ≥ 3, grounding scheme, demand factor |
| **E2** | SHALLOW | inlineStr regression only. **MISSING:** circuit rows ≥ 5, wire size mm² ≥ 3, load values ≥ 100W, phase column (L1/L2/L3) |
| **E3** | @future (M3.5) | No @current tests |
| **E4** | @future (M3.5) | No @current tests |
| **E5** | MISSING | No test at all. Generator may not exist. |

### 3.3 Civil (C1-C4)

| Doc | Existing Test Level | LOD 300 Shortfalls |
|-----|-------------------|-------------------|
| **C1** | MISSING | No @current C1-specific test. LOD 300 requires: material specs (F'c), load types (DL+LL+W+E), beam table ≥1 row, column table ≥1 row, slab table ≥1 row, formula derivations ≥3, seismic zone reference, code references |
| **C2** | MISSING | No @current C2 test. LOD 300 requires: member IDs (B1, C1, etc.) ≥ 3, rebar sizes (DB10+), quantity + length, total weight |
| **C3** | @future (M3.5) | No @current tests |
| **C4** | @future (M3.5) | No @current tests. LOD 300 requires: footing tags, footing schedule, grade beams, soil type, bearing capacity, cross-sections |

### 3.4 Sanitary (S1-S3)

| Doc | Existing Test Level | LOD 300 Shortfalls |
|-----|-------------------|-------------------|
| **S1** | MISSING | No S1 test at all. LOD 300 requires: supply + hot + drain + vent, pipe diameters, slope annotations, riser diagram |
| **S2** | MISSING | No S2 test at all. LOD 300 requires: fixture list ≥ 3 types, WSFU, DFU, total demand calculation |
| **S3** | MISSING | No S3 test at all. LOD 300 requires: peak demand calculation, tank sizing, pump spec, reference standard |

### 3.5 Cross-Discipline (X1-X3)

| Doc | Existing Test Level | LOD 300 Shortfalls |
|-----|-------------------|-------------------|
| **X1** | SHALLOW | ✓ Contains brief values (floor count, area, budget). **MISSING:** document list, engineer review status, disclaimer text, download links |
| **X2** | @future (M5) | No @current tests |
| **X3** | @future (M3.5) | No @current tests. LOD 300 requires: lot boundary, 4 setbacks, compliance table, north arrow, driveway, FAR calculation |

---

## 4. Live Acceptance Gap Analysis

### 4.1 What Exists

Test file `test_wave_2_3_live.py` and `test_wave1d_smoke.py` provide basic live-pipeline coverage. The review packet service unit tests exist at `test_review_packet_service.py`.

### 4.2 What's Defined but Not Implemented

| Scenario from `03_LIVE_ACCEPTANCE_AND_ISOLATION.md` | File(s) Specified | Implementation Status |
|-----------------------------------------------------|-------------------|----------------------|
| Live Playwright suite (`live-brief-canvas-documents.spec.ts`) | `src/frontend/e2e/` | NOT IMPLEMENTED — file does not exist |
| Live API pipeline (`test_live_pipeline.py`) | `src/backend/tests/live/test_live_pipeline.py` | NOT IMPLEMENTED — file does not exist |
| Live isolation (`test_live_isolation.py`) | `src/backend/tests/live/test_live_isolation.py` | NOT IMPLEMENTED — file does not exist |
| Live roles (`test_live_roles.py`) | `src/backend/tests/live/test_live_roles.py` | NOT IMPLEMENTED — file does not exist |
| Engineer signoff (`test_live_engineer_signoff.py`) | `src/backend/tests/live/test_live_engineer_signoff.py` | NOT IMPLEMENTED — file does not exist |
| Concurrent isolation (`test_concurrent_isolation.py`) | `src/backend/tests/governance/test_concurrent_isolation.py` | NOT IMPLEMENTED — file does not exist |
| Rate limit contract (`test_rate_limit_contract.py`) | `src/backend/tests/governance/test_rate_limit_contract.py` | NOT IMPLEMENTED — file does not exist |
| Production safety (`test_production_safety.py`) | `src/backend/tests/governance/test_production_safety.py` | NOT IMPLEMENTED — file does not exist |

**The live acceptance suite is documented as a spec but virtually none of the File 03 test files have been created.**

### 4.3 Negative Controls Missing

These are defined in `PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md` (PT-NEG-001) but none exist as runnable tests:

| Negative Control | What It Proves | Status |
|-----------------|---------------|--------|
| Fake evidence input | Reviewer detects forged screenshot | MISSING |
| Missing file in manifest | ZIP validation catches missing entry | MISSING |
| Wrong lineage in artifact | Audit tag mismatch detected | MISSING |
| User B reads User A data | Isolation test actually fails | PARTIAL (unit tests exist, live test missing) |
| Mojibake in known-bad input | Guard catches encoding corruption | MISSING |
| Fake RAG citation (non-existent path) | Citation traceability catches ghost file | MISSING |
| Broken XLSX parser (inlineStr) | Format integrity test catches it | EXCELLENT (already implemented) |
| Empty PDF body | Content test catches empty document | MISSING |

---

## 5. Cross-Document Consistency Gap Analysis

### 5.1 X2 Validation Report Requirements

The addendum §14.11 defines these cross-document checks:

| Check | Source Doc | Target Doc | Test Status |
|-------|-----------|-----------|-------------|
| Section markers on A1 reference A6 | A1 (section line markers) | A6 (section view) | @future — stubbed in addendum as `test_a1_has_section_markers_for_a6` |
| C4 footing count ≤ C1 column count | C4 (footing tags) | C1 (column tags) | @future — stubbed as `test_c4_consistent_with_c1` |
| A7 roof matches A1 footprint | A7 (roof outline) | A1 (top floor) | @future — stub has `pass` placeholder |
| X3 orientation matches brief | X3 (orientation) | Brief (front_orientation) | @future — stubbed as `test_x3_orientation_matches_brief` |

**All 4 cross-document consistency tests are @future. None are @current.**

### 5.2 LOD 300 Cross-Document Requirements (from LOD Spec §9.2 + §3)

| Cross-Doc Check | Requirement | Test Exists | Action |
|----------------|------------|-------------|--------|
| C1 beams ⊆ C2 rebar members | Every beam in C1 must have rebar in C2 | No | ALL DOCUMENTS ARE @FUTURE |
| C1 columns ⊆ C2 rebar members | Every column in C1 must have rebar in C2 | No | Same |
| A5 BOQ total ≈ sum of discipline BOQs | BOQ consistency | No | Missing |
| A1 room count matches C1 member count | Room geometry ↔ structural model | No | Missing |
| X2 element counts match per-doc §3 | X2 verifies all docs meet min counts | No | Missing |
| E2 total load matches E1 panel spec | Load schedule ↔ SLD panel sizing | No | Missing |
| S2 total WSFU matches S3 demand | Fixture schedule ↔ pump tank calc | No | Missing |

**Critical finding: ZERO cross-document consistency checks are currently enforced by @current tests.**

---

## 6. Review Packet Validation Gap Analysis

### 6.1 What Exists

- `test_review_packet_service.py` — 6 unit tests checking:
  - `test_fingerprint_self_hash_detects_tampering` ✓
  - `test_verdict_blocks_missing_must_evidence` ✓
  - `test_verdict_passes_when_all_must_requirements_pass` ✓
  - `test_build_review_packet_writes_required_files` ✓
  - `test_verdict_fails_on_cross_user_leak` ✓
  - `test_verdict_requires_authority_references_when_must_requires_it` ✓

### 6.2 What the Contract Requires vs What's Tested

`REVIEW_PACKET_CONTRACT.md` requires these sections in every packet:

| Required Section | Test Verifies | Status |
|-----------------|---------------|--------|
| Task Identity | No | MISSING — no test asserts task identity field |
| Authority References | Partial (one test) | OK for PASS, but no negative test |
| Acceptance Contract (R1, R2, R3 with MUST/SHOULD/NON_GOAL) | Partial (verdict tests) | SHALLOW — doesn't test incorrectly tagged requirements |
| Changed Files | No | MISSING — no file diff section test |
| Evidence Matrix | No | MISSING — no evidence-to-requirement mapping test |
| Verification Log | No | MISSING — no command-run evidence test |
| Visual And Runtime Evidence | No | MISSING — no screenshot/network evidence test |
| Known Risks | No | MISSING — no risk documentation requirement |
| Unverified Items | No | MISSING — no unverified-items-section test |

### 6.3 Validator Script

The PowerShell validator at `validate_review_packet.ps1` only checks:
- File existence (Tier 1 + Tier 2)
- JSON parseability
- Verdict consistency (FAIL must have failures[])
- HAR sanity (no localhost, no mock headers)

**Does NOT validate:**
- REVIEW_PACKET.md content against contract schema
- Evidence matrix completeness
- Authority reference accuracy
- Lineage ID cross-reference between files
- Screenshot file non-emptiness (beyond existence)
- Fingerprint self-hash integrity programmatically

---

## 7. Regression Test Inventory

### 7.1 Existing Regression Tests (with test file locations)

| # | Area | Test File(s) | Risk of Weakening | Notes |
|---|------|-------------|-------------------|-------|
| 1 | inlineStr XLSX cells | `test_xlsx_content.py` :: TestXLSXCellTypeIntegrity | **LOW** — 4 tests, strongly asserted, no `skip` | Excellent regression guard for TD-016 |
| 2 | DXF canonical layers + units | `test_drawing_convention.py`, `test_dxf_content.py` | **LOW** — strong assertions | Layer set is stable |
| 3 | PDF metadata audit tag | `test_pdf_content.py` | **LOW** | Well-asserted |
| 4 | PDF A3 landscape dimensions | `test_pdf_content.py` (test_floor_plan_pdf_*) | **MEDIUM** — asserts exact points (1190.55) | Could break if paper size changes |
| 5 | ZIP package audience gating | `test_zip_manifest.py` | **LOW** — comprehensive role checks | 7 test functions covering owner/engineer/contractor |
| 6 | Legacy path guard | `test_legacy_path_guard.py` | **LOW** — source-code inspection test | Not fragile to content changes |
| 7 | User isolation | `test_child_resource_access.py`, `test_session_isolation.py` | **LOW** — comprehensive matrix | Strong coverage |
| 8 | RAG citation relevance | `test_citation_relevance.py` (6 tests) | **MEDIUM** — score ordering check could be fragile | Diversity check tolerance is flexible |
| 9 | RAG corpus boundary | `test_corpus_boundary.py` (6 tests) | **LOW** — queries against real DB | Strong protection |
| 10 | Thai encoding round-trip | `test_thai_encoding.py`, `test_document_encoding.py` | **LOW** | Well-structured |
| 11 | English-first enforcement | `test_english_first.py` (5 tests) | **LOW** | Thai ratio thresholds are reasonable |
| 12 | Embedding mode consistency | `test_embedding_mode.py` (3 tests) | **MEDIUM** — `ts_vector` SQL check | Depends on DB schema |
| 13 | Catalog guard (v1.1) | `test_v1_1_catalog_guard.py` (6 tests) | **LOW** — will auto-fail on milestone expiry | Strong scope-rot prevention |
| 14 | Future document specs | `test_future_document_quality.py`, `test_a6_a7_c4_x3_future.py` | **LOW** — all @skip with raise | Not currently blocking |
| 15 | Review packet service | `test_review_packet_service.py` (6 tests) | **MEDIUM** — does not validate packet content, only presence | Needs content validation |

### 7.2 Tests at Risk of Weakening

| Test Function | Risk | Reason |
|--------------|------|--------|
| `test_boq_arch_has_data_rows` (BOQ ≥ 1 row) | **VERY HIGH** — will pass with 1 row | Minimum is 1, doD requires 20+ |
| `test_owner_summary_contains_brief_values` | **MEDIUM** — checks "2" and "50" but not their semantic meaning | Any PDF containing these digits anywhere passes |
| `test_floor_plan_pdf_contains_room_names` | **HIGH** — checks `bedroom` or `living` anywhere | Text extraction from canvas-drawn PDF may fail silently (returns empty string) |
| `test_electric_boq` (implicit, E2 inlineStr tests only) | **VERY HIGH** — only checks inlineStr, not content | Zero LOD 300 content assertions |

---

## 8. Prioritized Test Action List

### P0 — Tests That Catch Real Bugs in Currently-Deployed Code

| # | Test Description | Current Gap | Implementation File |
|---|-----------------|------------|-------------------|
| P0-1 | **E2 Load Schedule content** — verify circuit rows ≥5, wire sizes ≥3, load values ≥100W | Only inlineStr regression, no content | `test_xlsx_load_schedule.py` |
| P0-2 | **A5 BOQ row count ≥ 20** — change from current ≥1 to DoD required ≥20 | Current test passes with 1 row | `test_xlsx_content.py` — fix `test_boq_arch_has_data_rows` |
| P0-3 | **A5 price source column** — verify every priced row has price source, zero-price rows have note | Missing | `test_xlsx_content.py` — add `test_boq_price_source_attribution` |
| P0-4 | **S1/S2/S3 basic existence** — verify these generators produce output (even if shallow) | No S1/S2/S3 test at all | `test_pdf_sanitary.py`, `test_xlsx_sanitary.py` |
| P0-5 | **C1 structural calc content** — verify load types (DL/LL/W/E), concrete grade, seismic zone, code references | No C1 test at all | `test_pdf_civil.py` |
| P0-6 | **E1 SLD content** — verify main breaker spec, panel schedule columns, grounding scheme | No E1 test at all | `test_pdf_electrical.py` |
| P0-7 | **X1 content upgrade** — verify budget string, review status, disclaimer, floor count/bedroom/bath matching brief | Current is keyword-only | `test_pdf_cross.py` |
| P0-8 | **BOQ formula integrity** — verify `=D2*E2` formulas resolve correctly (at openpyxl `data_only=False`) | @future only | `test_future_document_quality.py` → promote to @current |

### P1 — Tests That Enforce LOD 300 Contracts for Existing Generators

| # | Test Description | LOD Spec Reference | Implementation File |
|---|-----------------|-------------------|-------------------|
| P1-1 | **A1 dimension string count ≥ 4 per floor** | §3.2 Min Count = 4 | `test_dxf_content.py` — add dimension count assertion |
| P1-2 | **A1 door opening count on A-DOOR** | Min ≥ rooms/floor | `test_dxf_content.py` — add entity count on A-DOOR layer |
| P1-3 | **A1 window opening count on A-WINDOW** | Min ≥ 2 | `test_dxf_content.py` — add entity count on A-WINDOW layer |
| P1-4 | **DXF layer color check** | Every layer must have non-zero color | `test_dxf_content.py` — add |
| P1-5 | **A5 BOQ row count scales with floors** | ≥ floor_count × 5 | `test_xlsx_content.py` — parametrize by scenario |
| P1-6 | **E2 load values > 0** | Each circuit has positive load | `test_xlsx_load_schedule.py` — add |
| P1-7 | **C1 + C2 cross-check** | Beams in C1 must match C2 rebar rows | `test_cross_document_consistency.py` |
| P1-8 | **Mojibake in all XLSX schedules** (not just BOQ) | Every cell | `test_document_encoding.py` — already covers all codes |
| P1-9 | **ZIP manifest SHA-256** matches archive entries | §4.4 | `test_future_document_quality.py` → promote to @current |
| P1-10 | **Verify DXF has XDATA on ≥5 entities** | Round-trip metadata | `test_dxf_content.py` — add |

### P2 — Tests for Missing Generators (when built)

| # | Test Description | Blocked By | Unblock Condition |
|---|-----------------|-----------|-------------------|
| P2-1 | A6 Building Section content (≥2 cuts, FFL markers) | A6 generator | M3 milestone (2026-09-15) |
| P2-2 | A7 Roof Plan (roof type, slope, drainage) | A7 generator | M3.5 milestone (2026-09-30) |
| P2-3 | C4 Foundation Plan (footing tags, schedule, soil) | C4 generator | M3.5 milestone (2026-09-30) |
| P2-4 | X3 Site Plan (lot boundary, 4 setbacks, FAR) | X3 generator | M3.5 milestone (2026-09-30) |
| P2-5 | A2 Elevations (4 facades, FFL, windows) | A2 generator | M3 milestone (2026-09-15) |
| P2-6 | A3 Door Schedule (rows ≥ 5, dimensions) | A3 generator | M2 milestone (2026-08-01) |
| P2-7 | A4 Window Schedule (rows ≥ 5, dimensions) | A4 generator | M2 milestone (2026-08-01) |
| P2-8 | E3 Lighting RCP (room references, fixture tags) | E3 generator | M3.5 milestone (2026-09-30) |
| P2-9 | E4 Receptacle Plan (outlets per room) | E4 generator | M3.5 milestone (2026-09-30) |
| P2-10 | C3 Load Combinations (6 combos U1-U6) | C3 generator | M3.5 milestone (2026-09-30) |
| P2-11 | X2 Validation Report (rule outcomes, standards) | X2 generator | M5 milestone (2026-11-01) |

### FUTURE — Tests for Capabilities Not Yet in Product

| # | Test Description | Blocked By | Notes |
|---|-----------------|-----------|-------|
| @future-1 | AutoCAD round-trip (DXF) | Real AutoCAD license | Skip with explanatory comment |
| @future-2 | Visual PDF diff (pixel comparison) | Visual diff tool | Level 3 roadmap |
| @future-3 | Performance/load testing | Load testing infra | Separate concern per master plan |
| @future-4 | Engineer signoff revocation | Full signoff workflow | L3 foundation, next phase |
| @future-5 | PDPA data export + erasure | Legal review + endpoints | L3, documented in PDPA_CHECKLIST.md |
| @future-6 | Chaos testing (DB failures) | Chaos infra (toxiproxy) | L3, documented in File 05 §8 |
| @future-7 | DR drill (region failover) | DR environment | L3, documented in File 05 §9 |

---

## 9. Negative Controls Required

Each negative control must **prove the guard catches the bad case**.

| ID | Negative Control | What It Tests | How to Implement | Priority |
|----|-----------------|--------------|-----------------|----------|
| NC-1 | **Known-bad mojibake input** | Mojibake guard detects corrupted Thai text | Inject `\ufffd` into test input, assert `_has_mojibake()` returns True | P0 |
| NC-2 | **Wrong orientation in spec** | Content test fails when "south" appears but brief said "north" | Create spec with forced wrong orientation, assert content match test fails | P0 |
| NC-3 | **Empty PDF body** | PDF content test catches missing text layer | Generate PDF with no text, assert text extraction returns empty | P1 |
| NC-4 | **Missing manifest entry** | ZIP manifest validation detects file missing from ZIP | Create ZIP with manifest listing non-existent file, assert validator fails | P1 |
| NC-5 | **Fake RAG citation path** | Source-path trace detects non-existent file | Inject citation with `source_path="fake.md"`, assert `test_each_source_path_resolves` fails | P1 |
| NC-6 | **User B accessing User A export** | Live isolation test actually returns 404 correctly | Unit test already exists; add live version | P1 |
| NC-7 | **Wrong audit tag in artifact** | Lineage helper detects ID mismatch | Insert artifact with wrong tag, assert `LineageBuilder` captures failure | P1 |
| NC-8 | **XLSX with no metadata sheet** | Metadata sheet existence test catches it | Generate XLSX without hidden metadata, assert test fails | P1 |
| NC-9 | **DXF with INVALID unit** | $INSUNITS check catches wrong unit | Set $INSUNITS=6 (inches), assert test fails | P1 |
| NC-10 | **Contractor package leaking engineer docs** | Audience policy test catches cross-audience leak | Script package with wrong audience filter, assert ZIP test fails | P1 |

---

## 10. @future Items with Unblock Conditions

| Item | Unblock Condition | Current Status | Expected By | Owner |
|------|------------------|---------------|-------------|-------|
| A6 Building Section generator | Wall topology + section-cut logic complete | @future | 2026-09-15 | M3 |
| A2 Elevation generator | Elevation projection from floor plan | @future | 2026-09-15 | M3 |
| A7 Roof Plan generator | Roof geometry model in spec | @future | 2026-09-30 | M3.5 |
| X3 Site Plan generator | Lot polygon + setback rule engine | @future | 2026-09-30 | M3.5 |
| C4 Foundation Plan generator | Foundation/soil data from C1 | @future | 2026-09-30 | M3.5 |
| E3 Lighting RCP generator | Fixture placement + ceiling grid data | @future | 2026-09-30 | M3.5 |
| E4 Receptacle Plan generator | Outlet placement data | @future | 2026-09-30 | M3.5 |
| C3 Load Combinations generator | Structural calc completion | @future | 2026-09-30 | M3.5 |
| E5 AutoLISP generator | .lsp file output capability | MISSING (no @future test) | TBD | — |
| A3/A4 Door/Window generators | Door/window placement data in DB schema | @future | 2026-08-01 | M2 |
| X2 Validation Report generator | All 22 documents passing §4 criteria | @future | 2026-11-01 | M5 |
| Sarabun Thai font embedding | Sarabun TTF bundled in Docker | @future (tracked in catalog guard) | 2027-03-01 | M9/GA |
| PDF/A validation | PDF/A compliance infrastructure | @future | Post-MVP | — |
| Engineer signoff full workflow | Engineer signoff endpoints live | @future | Next phase | L3 |
| DXF construction-ready (wall joins) | Wall graph + boolean geometry | @future | Level 3 | — |
| DXF CAD round-trip | Real CAD license | @future | Level 3 | — |
| PDPA full compliance | Legal review + endpoints | @future (PDPA_CHECKLIST.md) | Next phase | L3 |
| Chaos testing | toxiproxy/chaos-mesh infra | @future | Next phase | L3 |
| DR drill | DR environment | @future | Next phase | L3 |

---

## Appendix A: Summary of All Test Files Found

| Test File | Tests | Status |
|-----------|-------|--------|
| `tests/semantic/test_pdf_content.py` | 15 | ✅ @current — shallow |
| `tests/semantic/test_xlsx_content.py` | 10 | ✅ @current — inlineStr regression is excellent |
| `tests/semantic/test_dxf_content.py` | 10 | ✅ @current — LOD300 for layers |
| `tests/semantic/test_zip_manifest.py` | 8 | ✅ @current — comprehensive |
| `tests/semantic/test_future_document_quality.py` | 8 | 🔮 @future — skip |
| `tests/semantic/test_v1_1_catalog_guard.py` | 6 | ✅ @current — guard |
| `tests/semantic/test_english_first.py` | 5 | ✅ @current |
| `tests/semantic/test_document_encoding.py` | 4 | ✅ @current |
| `tests/exports/test_a6_a7_c4_x3_future.py` | 15 | 🔮 @future — skip |
| `tests/generators/test_drawing_convention.py` | 4 | ✅ @current |
| `tests/encoding/test_thai_encoding.py` | 4 | ✅ @current |
| `tests/encoding/test_document_encoding.py` | 4 | ✅ @current |
| `tests/encoding/test_english_first.py` | 5 | ✅ @current |
| `tests/rag/test_citation_relevance.py` | 6 | ✅ @current |
| `tests/rag/test_rag_corpus_integrity.py` | 5 | ✅ @current |
| `tests/rag/test_embedding_mode.py` | 4 | ✅ @current |
| `tests/rag/test_corpus_boundary.py` | 6 | ✅ @current |
| `tests/foundation/test_fixture_loader.py` | 7 | ✅ @current |
| `tests/foundation/test_lineage_helper.py` | 7 | ✅ @current |
| `tests/foundation/test_legacy_path_guard.py` | 4 | ✅ @current |
| `tests/review_packet/test_review_packet_service.py` | 6 | ✅ @current — shallow |
| `tests/live/test_wave1d_smoke.py` | ~3 | ✅ @current — live |
| `tests/live/test_wave_2_3_live.py` | ~5 | ✅ @current — live |
| **Existing test files not meeting any contract** | | |
| `tests/api/test_auth.py` | ~10 | Auth unit tests |
| `tests/api/test_projects.py` | ~10 | CRUD tests |
| `tests/api/test_specs.py` | ~5 | Spec tests |
| `tests/api/test_brief_rag.py` | ~5 | Brief+rag |
| `tests/api/test_session_isolation.py` | ~8 | Isolation |
| `tests/api/test_rbac.py` | ~5 | RBAC |
| `tests/api/test_projects.py` | ~10 | Projects |
| `tests/api/test_catalog.py` | ~3 | Catalog |
| `tests/api/test_conversations.py` | ~5 | Conversations |
| `tests/api/test_rooms.py` | ~3 | Rooms |
| `tests/api/test_floors.py` | ~3 | Floors |
| `tests/api/test_elements.py` | ~3 | Elements |
| `tests/api/test_error_codes.py` | ~5 | Error codes |
| `tests/api/test_filtering.py` | ~3 | Filtering |
| `tests/api/test_sorting.py` | ~3 | Sorting |
| `tests/api/test_spec_versioning.py` | ~3 | Spec versioning |
| `tests/calculators/*.py` | ~30+ total | Calculator unit tests |

---

## Appendix B: Gap Heat Map

```
                          Current    LOD300    Cross-Doc   LiveE2E    Negative
                          Tests      Content    Checks      Tests     Controls
          ──────────────────────────────────────────────────────────────────────
          A1 PDF/DXF       ████████   ██████░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          A2 Elevation     ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          A3 Door Sched    ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          A4 Window Sched  ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          A5 BOQ           ██████░░   ██░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          A6 Building Sec  ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          A7 Roof Plan     ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          ──────────────────────────────────────────────────────────────────────
          E1 SLD           ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          E2 Load Sched    ██░░░░░░   ██░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          E3 Lighting      ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          E4 Receptacle    ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          E5 AutoLISP      ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          ──────────────────────────────────────────────────────────────────────
          C1 Structural    ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          C2 Rebar Sched   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          C3 Load Combo    ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          C4 Foundation    ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          ──────────────────────────────────────────────────────────────────────
          S1 Pipe Layout   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          S2 Fixture Sched ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          S3 Pump Calc     ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          ──────────────────────────────────────────────────────────────────────
          X1 Summary       ██████░░   ██░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          X2 Validation    ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          X3 Site Plan     ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          ──────────────────────────────────────────────────────────────────────
          Cross-Doc        ░░░░░░░░   ░░░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          Live E2E         ██░░░░░░   ░░░░░░░░   ████░░░░   ██░░░░░░  ░░░░░░░░
          RAG/Encoding     ████████   ████████   ░░░░░░░░   ░░░░░░░░  ████░░░░
          Review Packet    ██████░░   ██░░░░░░   ░░░░░░░░   ░░░░░░░░  ░░░░░░░░
          Mojibake Guard   ████████   ████████   ████████   ░░░░░░░░  ████░░░░

          Legend:  ██ = covered, ░░ = gap, Mixed = partial
```

---

## End of Research Report

**Handoff path:** `.planning/phases/23-5-production-test-hardening/23-5-TRACK-B-RESEARCH.md`
**Handoff notes for Cipher:**
- This research maps ~90 existing test files against 22 documents × LOD 300 requirements.
- Priority recommendation: Implement P0 tests first (E2 content, A5 row count, C1/E1/S1 basic existence) before upgrading to LOD 300 depth.
- The catalog guard (`test_v1_1_catalog_guard.py`) is an excellent scope-rot prevention mechanism — leverage it.
- Negative controls (NC-1 through NC-10) are critical for proving the guards actually work.
- All 5 live acceptance scenario files from File 03 are unimplemented — this is the biggest gap in the test infrastructure.
