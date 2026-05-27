# Phase 23.5 — Plan v3: Merged Implementation Plan (Track A + Track B)

**Status:** FINAL PLAN — Ready for execution
**Date:** 2026-05-23
**Author:** DeepSeek Coder (planner)
**Previous plan:** `23-5-PLAN-v2.md` (superseded — too narrow in scope)
**Research inputs:** `23-5-TRACK-A-RESEARCH.md` (22-doc crosscheck), `23-5-TRACK-B-RESEARCH.md` (test gap analysis)
**Review target:** External reviewers (Claude Opus + ChatGPT) must verify completeness without reading source code.

---

## Section 1: Executive Summary

### What This Plan Delivers

This plan merges Track A (product/generator enrichment and gap-filling) and Track B (test hardening and acceptance evidence) into **7 independently deployable waves**. Each wave includes both product changes AND their corresponding test coverage.

### What Is IN SCOPE (current codebase, no DB migration)

- Enrichment of 8 existing generators (A1, A5, C1, C2, C3, E1, E2, S2, S3) with TIER 1-2 changes only
- Missing generator builds for X2 (validation report), X3 (site plan), C4 foundation schedule, A2 massing-based elevation
- Content-depth test upgrades from SHALLOW to LOD 300 for 16 existing documents
- Negative control tests to prove guards catch bad cases
- Regression guards (registry lock, lineage lock, document code list lock)
- Post-test deploy validation

### What Is OUT OF SCOPE / FUTURE (requires Migration 020 geometry runtime)

All TIER 3 items — see Section 4 for full list with owner rationale and unblock conditions.

### Total Estimated Effort

| Wave | Name | Effort | Priority |
|------|------|--------|----------|
| Wave 0 | Contract Lock | 1 day | P0 — do first |
| Wave 1 | TD-016 Completion + Existing Test Hardening | 1-2 days | P0 — blocker fix |
| Wave 2 | Content Depth Tests for Existing Generators | 2-3 days | P0 — no tests exist |
| Wave 3 | E2 Phase Split + C1 Member Tables | 3-5 days | P0 — HIGHEST VALUE |
| Wave 4 | Generator Enrichment (TIER 1-2) | 3-5 days | P1 |
| Wave 5 | Missing Generators (TIER 2 Only) | 2-4 days | P1 |
| Wave 6 | Post-Test Deploy Validation | 1-2 days | P0 — must pass |
| **Total** | | **13-22 days** | |

---

## Section 2: Scope Decision — What We CAN Do Now vs LATER

### TIER 1 (no calculator change, no DB change) — DO NOW

| Item | What | Effort |
|------|------|--------|
| A1 | Schematic door/window placement on room edges (rule-based), dimension chains, section markers | 4 days |
| A5 | Multi-sheet (Cover, BOQ, Summary, _metadata), section grouping, price source notes, tab colors, fix Thai encoding | 2 days |
| S2 | Add trap size, connection size, brand, totals row, per-room breakdown | 1 day |
| S1 | Replace hardcoded zones with data-driven layout, add diameter labels, add supply/hot/drain/vent sections | 2 days |
| E1 | Convert prose → diagram with boxes+lines, add grounding, cable types | 3 days |
| X1 | Add document list, engineer status block | 1 day |

### TIER 2 (calculator logic change, no DB change) — DO NOW

| Item | What | Effort |
|------|------|--------|
| C1 | Add beam design table §C, column design table §D, slab design table §E — COMPUTE from loads/spans | 3 days |
| C1 | Emit all 6 LRFD load combinations (U1-U6) | 1 day |
| E2 | Add service type determination (1φ vs 3φ), phase assignment column, phase balance table | 3 days |
| E2 | Add derived panel fields (pole count, CB type, IC, wire type, conduit) | 1 day |
| C2 | Link rebar schedule to C1 member output | 1 day |
| C3 | Emit 6 LRFD combos in structured table (dedicated document or integrated C1 §G) | 2 days |
| S3 | Add hot water sizing §E, drainage check §D, improved pump head calc | 2 days |
| X2 | Build validation engine logic (PASS/FAIL/WARNING/INFO rules over calc_results) | 2 days |
| X3 | Build site plan generator (rectangular lot, setback compliance table) | 3 days |
| A2 | Build massing-based elevation (box + FFL + height dims, mark openings @future) | 2 days |
| C4 | Build foundation schedule (footing table + soil + notes, no plan view) | 1 day |

### TIER 3 (requires DB migration 020) — ALL @future

| Item | What | Unblock Condition |
|------|------|-------------------|
| A3/A4 per-instance door/window schedules | Needs `openings` table | Migration 020 |
| A6 building sections | Needs `wall_segments`, `roof_planes`, `section_lines` | Migration 020 |
| A7 roof plan | Needs `roof_planes` table | Migration 020 |
| E3 lighting RCP | Needs `electrical_device_placements` | Migration 020 |
| E4 receptacle plan | Needs `electrical_device_placements` | Migration 020 |
| S1 routed pipe geometry | Needs `pipe_routes` table | Migration 020 |
| C4 foundation plan view | Needs `structural_grids`, `columns`, `footings` | Migration 020 |
| A1 real door/window symbols with swing | Needs `openings` with wall position | Migration 020 |
| X3 real site boundary | Needs `site_boundary_vertices` | Migration 020 |

---

## Section 3: Implementation Waves

### Wave 0: Contract Lock (1 day)

**Objective:** Lock the contract before any new work to prevent accidental scope drift or regression.

#### Product Changes

| File | Type | Description |
|------|------|-------------|
| No product files changed | — | These tests ARE the contract — no product code needed |

#### Test Changes

| Test File | Test Function | What It Verifies | Classification |
|-----------|--------------|------------------|----------------|
| `tests/semantic/test_v1_1_catalog_guard.py` | `test_generator_registry_exact_count` | DOCUMENT_GENERATORS dict has exactly 16 entries (current count) — will fail if new generator added without updating contract | regression |
| `tests/semantic/test_v1_1_catalog_guard.py` | `test_document_code_list` | All 22 document codes from spec are accounted for (16 @current + 6 @future with rationale) | regression |
| `tests/foundation/test_lineage_helper.py` | `test_lineage_propagation_all_generators` | Every export carries project_id → spec_id → design_run_id → export_id | regression |
| `tests/semantic/test_v1_1_catalog_guard.py` | `test_no_scope_creep` | No new document codes added without explicit milestone marker | regression |

#### Verification Commands

```powershell
py -3 -m pytest tests/semantic/test_v1_1_catalog_guard.py -v --tb=short
py -3 -m pytest tests/foundation/test_lineage_helper.py -v --tb=short
```

#### Risk and Rollback

| Risk | Mitigation |
|------|------------|
| New generator accidentally added breaks count test | Test auto-fails — developer must update catalog guard OR add @future marker |
| Existing lineage test too brittle | Keep assertion on field presence, NOT exact values |

---

### Wave 1: TD-016 Completion + Existing Test Hardening (1-2 days)

**Objective:** Fix the XLSX inlineStr blocker, fix runner disk space, verify CI passes.

#### Product Changes

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | Add `_write_numeric_cell()` helper, ensure all numeric cells use explicit `data_type='n'` | +30 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Same fix for load schedule, fixture schedule, rebar schedule | +40 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | Export shared `_write_numeric_cell` helper from new `xlsx_helpers.py` | +5 |
| `src/backend/app/services/generators/xlsx_helpers.py` | NEW | Shared XLSX helper: `write_numeric_cell(ws, row, col, value, fmt)`, `write_string_cell(ws, row, col, value)` | +60 |

#### Test Changes

| Test File | Test Function | What It Verifies | Classification |
|-----------|--------------|------------------|----------------|
| `tests/semantic/test_xlsx_content.py` | `TestXLSXCellTypeIntegrity.test_boq_numeric_cells_are_number_type` | Every qty/price/total cell in BOQ has `data_type == 'n'` | regression |
| `tests/semantic/test_xlsx_content.py` | `TestXLSXCellTypeIntegrity.test_boq_no_inline_str_cells` | No cell across all XLSX generators has `data_type == 'inlineStr'` | regression |
| `tests/semantic/test_xlsx_content.py` | `TestXLSXCellTypeIntegrity.test_schedule_no_inline_str_cells` | Load schedule, fixture schedule, rebar schedule all clear of inlineStr | regression |
| `tests/semantic/test_xlsx_content.py` | `TestXLSXCellTypeIntegrity.test_all_xlsx_generators_produce_valid_workbook` | Every XLSX generator opens without openpyxl error | regression |

#### Verification Commands

```powershell
py -3 -m pytest tests/semantic/test_xlsx_content.py -v --tb=short
py -3 -m pytest tests/semantic/test_xlsx_content.py::TestXLSXCellTypeIntegrity -v --tb=long
```

#### Risk and Rollback

| Risk | Mitigation |
|------|------------|
| openpyxl version change breaks cell type behavior | Pin openpyxl version; add comment explaining the explicit data_type pattern |
| Helper function changes existing behavior | All existing XLSX tests must pass — regression guard |

---

### Wave 2: Content Depth Tests for Existing Generators (2-3 days)

**Objective:** Add content-depth assertions for all 16 existing generators. These tests ensure generators produce meaningful output, not just valid files.

#### Product Changes

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| No product files changed | — | Product enrichment comes in Wave 3-5; Wave 2 only adds TEST assertions |

#### Test Changes

| Test File | Test Function | What It Verifies | Classification |
|-----------|--------------|------------------|----------------|
| `tests/semantic/test_pdf_architecture.py` | `test_a1_pdf_room_count_matches_model` | A1 PDF has ≥ room_count room labels | content-depth |
| `tests/semantic/test_pdf_architecture.py` | `test_a1_pdf_has_dimension_strings` | PDF text extract contains dimension-like patterns (e.g., "m", "mm", digits) | content-depth |
| `tests/semantic/test_pdf_architecture.py` | `test_a1_pdf_has_ffl_label` | Contains "FFL" or "±" in extracted text | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_boq_arch_has_data_rows_20_plus` | BOQ-ARCH data sheet has ≥ 20 rows (upgrade from ≥ 1) | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_boq_price_source_attribution` | Zero-price rows have source note ("no price book entry") | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_boq_section_grouping` | Sections match expected trade categories (Earthwork, Concrete, etc.) | content-depth |
| `tests/semantic/test_pdf_electrical.py` | `test_e1_sld_contains_circuits` | E1 SLD mentions circuit numbers (e.g., "CKT", "Circuit") | content-depth |
| `tests/semantic/test_pdf_electrical.py` | `test_e1_sld_has_main_breaker` | Contains main breaker rating (e.g., "A", "Amps") | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_e2_circuit_count_ge5` | Load schedule has ≥ 5 circuit rows | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_e2_load_values_positive` | Every load value cell > 0 | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c1_has_beam_section` | Structural calc has beam-related headers | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c1_has_column_section` | Has column-related headers | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c1_has_slab_section` | Has slab-related headers | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c1_min_formula_count_ge3` | Contains ≥ 3 formula-like lines (e.g., "=", "×", "kN") | content-depth |
| `tests/semantic/test_pdf_sanitary.py` | `test_s1_has_system_sections` | Contains "Supply", "Drain", "Vent" section references | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_s2_fixture_count_ge3` | Fixture schedule has ≥ 3 fixture types | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_s2_has_wsfu_dfu_columns` | WSFU and DFU column headers present | content-depth |
| `tests/semantic/test_pdf_sanitary.py` | `test_s3_has_demand_tank_pump_sections` | Pump calc has demand, tank, and pump sizing sections | content-depth |
| `tests/semantic/test_pdf_content.py` | `test_x1_has_document_list` | Owner summary mentions document code list | content-depth |
| `tests/semantic/test_pdf_content.py` | `test_x1_has_disclaimer` | Contains disclaimer text | content-depth |
| `tests/semantic/test_dxf_content.py` | `test_dxf_dimension_count_ge4` | DXF has ≥ 4 DIMENSION entities | content-depth |
| `tests/semantic/test_dxf_content.py` | `test_dxf_has_wall_hatch` | Wall hatch polyline fill exists on room polylines | content-depth |

#### Negative Controls (added alongside depth tests)

| Test File | Test Function | What It Proves | Classification |
|-----------|--------------|------------------|----------------|
| `tests/semantic/test_negative_controls.py` | `test_empty_pdf_raises_content_error` | Content test catches empty PDF body | negative-control |
| `tests/semantic/test_negative_controls.py` | `test_wrong_orientation_fails_content_match` | Content match test fails when brief says "north" but spec forces "south" | negative-control |
| `tests/semantic/test_negative_controls.py` | `test_missing_manifest_entry_fails_validation` | ZIP manifest validation catches missing entry | negative-control |
| `tests/semantic/test_negative_controls.py` | `test_wrong_audit_tag_detected` | Lineage helper catches ID mismatch in artifact | negative-control |
| `tests/semantic/test_negative_controls.py` | `test_contractor_package_no_engineer_docs` | Audience policy test catches cross-audience leak | negative-control |

#### Verification Commands

```powershell
py -3 -m pytest tests/semantic/ -v --tb=short -k "content" 2>&1 | findstr /C:"FAILED"
py -3 -m pytest tests/semantic/test_negative_controls.py -v --tb=long
py -3 -m pytest tests/semantic/test_dxf_content.py -v --tb=short
py -3 -m pytest tests/semantic/test_pdf_architecture.py -v --tb=short
py -3 -m pytest tests/semantic/test_pdf_electrical.py -v --tb=short
py -3 -m pytest tests/semantic/test_pdf_civil.py -v --tb=short
py -3 -m pytest tests/semantic/test_pdf_sanitary.py -v --tb=short
```

#### Risk and Rollback

| Risk | Mitigation |
|------|------------|
| Text extraction from PDF may return empty string for canvas-drawn content | Use _loose assertions_ first (substring match, not exact), add `@flaky` marker if needed |
| Content-depth tests too brittle for current generator output | Start with LOOSE mode (assert substring present, not exact count); upgrade when generators enriched in Wave 3-4 |
| Negative controls depend on specific test conditions | Use pytest.mark.parametrize with known-bad fixtures — do NOT mock product code |

---

### Wave 3: E2 Phase Split + C1 Member Tables (3-5 days)

**Objective:** THE BALANCE FIX — this is the HIGHEST VALUE work addressing both of นายท่าน's concerns (electrical depth imbalance and civil/structural completeness).

#### Product Changes

##### E2 — Load Schedule Phase Split

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/calculators/orchestrator.py` | MODIFY | Add electrical pass: `determine_service_type(total_demand_w)` — 1φ if ≤ 30kVA, else 3φ | +20 |
| `src/backend/app/calculators/orchestrator.py` | MODIFY | Add `assign_phases(circuits, service_type)` — L1/L2/L3 distribution for 3φ | +30 |
| `src/backend/app/calculators/orchestrator.py` | MODIFY | Add `compute_phase_balance(phases)` — load per phase, imbalance pct | +20 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Expand E2 columns: add Pole, CB Type, IC≥, Wire Type, Conduit, Phase | +50 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add service type declaration section header | +10 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add phase balance table when 3φ detected | +30 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add demand factor column, category subtotal rows | +20 |

##### C1 — Member Design Tables

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/calculators/orchestrator.py` | MODIFY | Add civil pass: `design_beam(span_m, load_kN)` → size + rebar + stirrups | +60 |
| `src/backend/app/calculators/orchestrator.py` | MODIFY | Add `design_column(tributary_area, floor_count, load)` → size + rebar + ties | +50 |
| `src/backend/app/calculators/orchestrator.py` | MODIFY | Add `design_slab(span, load)` → thickness + rebar (both directions) | +40 |
| `src/backend/app/calculators/orchestrator.py` | MODIFY | Add `compute_load_combinations(dl, ll)` → all 6 LRFD U1-U6 | +30 |
| `src/backend/app/services/generators/structural_calc_generator.py` | MODIFY | Add §C Beam Design table renderer | +40 |
| `src/backend/app/services/generators/structural_calc_generator.py` | MODIFY | Add §D Column Design table renderer | +40 |
| `src/backend/app/services/generators/structural_calc_generator.py` | MODIFY | Add §E Slab Design table renderer | +40 |
| `src/backend/app/services/generators/structural_calc_generator.py` | MODIFY | Add §G Load Combinations table (all 6 U1-U6) | +30 |
| `src/backend/app/services/generators/structural_calc_generator.py` | MODIFY | Add engineer signoff block (name, license, date, seal placeholder) | +15 |

##### C2 — Rebar Schedule Link

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Replace hardcoded 8-row rebar with data-driven from C1 member design | +30 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add bar marks, bending shape codes, cross-reference to C1 | +20 |

#### Test Changes

| Test File | Test Function | What It Verifies | Classification |
|-----------|--------------|------------------|----------------|
| `tests/calculators/test_electrical_calculator.py` | `test_service_type_1ph_detection` | Total demand ≤ 30kVA → service type = SINGLE_PHASE | regression |
| `tests/calculators/test_electrical_calculator.py` | `test_service_type_3ph_detection` | Total demand > 30kVA → service type = THREE_PHASE | regression |
| `tests/calculators/test_electrical_calculator.py` | `test_phase_balance_imbalance_check` | Imbalance pct computed correctly for test circuit distribution | regression |
| `tests/semantic/test_xlsx_content.py` | `test_e2_has_service_type_declaration` | Load schedule XLSX contains "1 Ph" or "3 Ph" | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_e2_has_phase_column_when_3ph` | Phase column (L1/L2/L3) present when 3φ | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_e2_has_phase_balance_table` | Phase balance section present when 3φ | content-depth |
| `tests/calculators/test_civil_calculator.py` | `test_beam_design_output` | `design_beam(3.0, 25.0)` returns dict with size, rebar, stirrups keys | regression |
| `tests/calculators/test_civil_calculator.py` | `test_column_design_output` | `design_column(20.0, 2, 30.0)` returns dict with size, rebar, ties keys | regression |
| `tests/calculators/test_civil_calculator.py` | `test_slab_design_output` | `design_slab(3.0, 5.0)` returns dict with thickness, rebar keys | regression |
| `tests/calculators/test_civil_calculator.py` | `test_load_combinations_all_6` | `compute_load_combinations()` returns dict with all 6 U1-U6 keys | regression |
| `tests/semantic/test_pdf_civil.py` | `test_c1_beam_table_has_content_rows` | Beam section has ≥ 1 data row | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c1_column_table_has_content_rows` | Column section has ≥ 1 data row | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c1_slab_table_has_content_rows` | Slab section has ≥ 1 data row | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c1_load_combinations_all_6` | All 6 LRFD combos (U1-U6) present | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_c2_rebar_rows_match_member_count` | Rebar row count ≥ beam+column+slab count | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c1_has_engineer_signoff` | Contains engineer signoff block | content-depth |

#### Verification Commands

```powershell
py -3 -m pytest tests/calculators/test_electrical_calculator.py -v --tb=short
py -3 -m pytest tests/calculators/test_civil_calculator.py -v --tb=short
py -3 -m pytest tests/semantic/test_xlsx_content.py -v --tb=short -k "e2 or phase"
py -3 -m pytest tests/semantic/test_pdf_civil.py -v --tb=short
```

#### Risk and Rollback

| Risk | Mitigation |
|------|------------|
| Member design formulas need real standards check (มยผ./AISC) | Document assumptions in code comments: "Simplified per วสท. — NOT for actual construction" |
| Phase split changes existing E2 output structure | Add ONLY, do NOT remove existing columns except to reorder. All existing tests must pass. |
| Calculator changes affect other generator output | Run full calculator test suite: `py -3 -m pytest tests/calculators/` |

---

### Wave 4: Generator Enrichment (TIER 1-2) (3-5 days)

**Objective:** Enrich 8 existing generators with additional content from the LOD 300 spec.

#### C3 — Dedicated Load Combinations Document

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/load_combinations_generator.py` | NEW | Generate C3 PDF with all 6 LRFD U1-U6, worst-case identification, envelope | +120 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | Register C3 in DOCUMENT_GENERATORS | +1 |
| `src/backend/app/services/exports.py` | MODIFY | Add C3 to ENGINEER_PACK package definition | +1 |

##### S2 — Fixture Schedule Enrichment

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add trap size column (default per type from BIM Convention) | +10 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add connection size column | +10 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add brand/spec placeholder column | +5 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add total WSFU/DFU summary row | +10 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | Add per-room fixture breakdown | +20 |

##### S3 — Pump Calc Enrichment

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/pump_calc_generator.py` | MODIFY | Add §E hot water heater sizing (occupants × demand) | +30 |
| `src/backend/app/services/generators/pump_calc_generator.py` | MODIFY | Add §D drainage check (DFU from S2 → pipe sizing) | +20 |
| `src/backend/app/services/generators/pump_calc_generator.py` | MODIFY | Improve pump head: compute from actual floor height + pipe length estimate | +15 |

##### E1 — SLD Upgrade

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/sld_generator.py` | MODIFY | Add grounding system (TN-C-S) with earth electrode symbol | +20 |
| `src/backend/app/services/generators/sld_generator.py` | MODIFY | Add equipotential bonding lines | +15 |
| `src/backend/app/services/generators/sld_generator.py` | MODIFY | Add cable type labels per circuit (alongside wire_mm2) | +10 |

##### A5 — BOQ Enrichment

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | Add Cover sheet | +30 |
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | Add _metadata hidden sheet (audit lineage: project_id, design_run_id, export_id) | +20 |
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | Add Summary sheet with section subtotals + grand total | +30 |
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | Add tab colors: Cover=blue, Main=none, Summary=green, _metadata=red | +10 |
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | Fix Thai mojibake: use UTF-8 + Sarabun font naming | +15 |
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | Add price source note column (when price=0 → "no price book entry") | +10 |

##### S1 — Pipe Layout Upgrade

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/pipe_layout_generator.py` | MODIFY | Replace hardcoded zone positions with room data-driven layout | +60 |
| `src/backend/app/services/generators/pipe_layout_generator.py` | MODIFY | Add separate supply/hot/drain/vent system differentiation | +30 |
| `src/backend/app/services/generators/pipe_layout_generator.py` | MODIFY | Add pipe diameter labels from S2 fixture data | +15 |
| `src/backend/app/services/generators/pipe_layout_generator.py` | MODIFY | Add schematic riser diagram (vertical stack + floor separation) | +40 |
| `src/backend/app/services/generators/pipe_layout_generator.py` | MODIFY | Add slope annotations (default 1:100 for drainage) | +10 |

##### A1 — Schematic Door/Window Placement

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/floor_plan_pdf_generator.py` | MODIFY | Add schematic door placement on shortest shared wall between rooms | +40 |
| `src/backend/app/services/generators/floor_plan_pdf_generator.py` | MODIFY | Add schematic window placement on longest exterior wall face | +30 |
| `src/backend/app/services/generators/floor_plan_pdf_generator.py` | MODIFY | Add dimension chains (overall + opening + room) | +30 |
| `src/backend/app/services/generators/floor_plan_pdf_generator.py` | MODIFY | Add section markers (A-A, B-B) referencing A6 | +10 |
| `src/backend/app/services/generators/dxf_generator.py` | MODIFY | Same schematic door/window placement for DXF | +30 |
| `src/backend/app/services/generators/dxf_generator.py` | MODIFY | Add dimension chains | +20 |
| `src/backend/app/services/generators/dxf_generator.py` | MODIFY | Add wall hatch/poche (schematic fill, not two-face) | +15 |

#### Test Changes

| Test File | Test Function | What It Verifies | Classification |
|-----------|--------------|------------------|----------------|
| `tests/semantic/test_pdf_civil.py` | `test_c3_has_load_combinations` | C3 PDF has all 6 LRFD combos | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c3_has_worst_case_id` | C3 identifies worst-case combination | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_s2_has_trap_and_connection_columns` | Trap size + connection columns present | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_s2_has_total_wsfu_row` | Summary total row present | content-depth |
| `tests/semantic/test_pdf_sanitary.py` | `test_s3_has_hot_water_section` | Hot water §E present | content-depth |
| `tests/semantic/test_pdf_sanitary.py` | `test_s3_has_drainage_check` | Drainage §D present | content-depth |
| `tests/semantic/test_pdf_electrical.py` | `test_e1_has_grounding_section` | Grounding system described | content-depth |
| `tests/semantic/test_pdf_electrical.py` | `test_e1_has_cable_types` | Cable type per circuit | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_boq_has_metadata_sheet` | Hidden _metadata sheet exists | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_boq_has_cover_sheet` | Cover sheet present with project info | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_boq_has_summary_sheet` | Summary sheet with subtotals present | content-depth |
| `tests/semantic/test_xlsx_content.py` | `test_boq_no_mojibake` | No replacement character (�) in any cell | regression |
| `tests/semantic/test_pdf_sanitary.py` | `test_s1_has_diameter_labels` | Pipe diameter labels present | content-depth |
| `tests/semantic/test_pdf_sanitary.py` | `test_s1_has_riser_diagram` | Schematic riser diagram present | content-depth |
| `tests/semantic/test_dxf_content.py` | `test_a1_dxf_schematic_doors` | A-DOOR layer has entities | content-depth |
| `tests/semantic/test_dxf_content.py` | `test_a1_dxf_schematic_windows` | A-WINDOW layer has entities | content-depth |
| `tests/semantic/test_pdf_architecture.py` | `test_a1_pdf_schematic_doors_windows` | PDF text contains door/window references | content-depth |

#### Verification Commands

```powershell
py -3 -m pytest tests/semantic/test_pdf_civil.py -v --tb=short -k "c3"
py -3 -m pytest tests/semantic/test_xlsx_content.py -v --tb=short -k "s2 or boq_has or no_mojibake"
py -3 -m pytest tests/semantic/test_pdf_sanitary.py -v --tb=short
py -3 -m pytest tests/semantic/test_pdf_electrical.py -v --tb=short -k "e1"
py -3 -m pytest tests/semantic/test_pdf_architecture.py -v --tb=short -k "a1"
```

#### Risk and Rollback

| Risk | Mitigation |
|------|------------|
| Thai mojibake fix needs Sarabun font bundled in Docker | Add font in existing Dockerfile; fallback to Noto Sans Thai if Sarabun unavailable |
| Door/window placement on schematic room edges looks wrong | Document as "SCHEMATIC — not for construction" in generated PDF |
| Riser diagram too complex for current data | Start with simple vertical stack with floor labels; mark detailed riser @future |

---

### Wave 5: Missing Generators — TIER 2 Only (2-4 days)

**Objective:** Build 4 missing generators that are achievable without DB migration.

#### Product Changes

##### X2 — Validation Report Generator

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/validation_report_generator.py` | NEW | Generate X2 PDF with per-discipline PASS/FAIL/WARNING/INFO rules | +150 |
| `src/backend/app/calculators/validation_engine.py` | NEW | Rule engine: check element counts, formula presence, cross-document consistency | +120 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | Register X2 in DOCUMENT_GENERATORS | +1 |
| `src/backend/app/services/exports.py` | MODIFY | Add X2 to ENGINEER_PACK package definition | +1 |

##### X3 — Site Plan Generator

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/site_plan_generator.py` | NEW | Generate X3 PDF: rectangular lot, 4 setbacks, compliance table | +180 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | Register X3 in DOCUMENT_GENERATORS | +1 |
| `src/backend/app/services/exports.py` | MODIFY | Add X3 to ENGINEER_PACK and CONTRACTOR_PACK | +1 |

##### C4 — Foundation Schedule Generator (table only, no plan view)

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/foundation_schedule_generator.py` | NEW | Generate C4 PDF: footing table + soil assumption + notes | +100 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | Register C4 in DOCUMENT_GENERATORS | +1 |
| `src/backend/app/services/exports.py` | MODIFY | Add C4 to ENGINEER_PACK | +1 |

##### A2 — Massing-Based Elevation Generator

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `src/backend/app/services/generators/elevation_generator.py` | NEW | Generate A2 PDF: 4 elevations with FFL lines, height dimensions, material notes | +160 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | Register A2 in DOCUMENT_GENERATORS | +1 |
| `src/backend/app/services/exports.py` | MODIFY | Add A2 to ENGINEER_PACK and CONTRACTOR_PACK | +1 |

#### Test Changes

| Test File | Test Function | What It Verifies | Classification |
|-----------|--------------|------------------|----------------|
| `tests/semantic/test_pdf_cross.py` | `test_x2_has_rule_outcomes` | X2 validation report has PASS/FAIL/WARNING outcomes | content-depth |
| `tests/semantic/test_pdf_cross.py` | `test_x2_has_overall_verdict` | Has overall PASS/FAIL verdict | content-depth |
| `tests/semantic/test_pdf_cross.py` | `test_x3_has_lot_boundary` | Site plan has lot boundary dimensions | content-depth |
| `tests/semantic/test_pdf_cross.py` | `test_x3_has_setbacks` | Has setback dimensions and labels | content-depth |
| `tests/semantic/test_pdf_cross.py` | `test_x3_has_compliance_table` | Setback compliance table present | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c4_has_footing_table` | Foundation schedule has footing size rows | content-depth |
| `tests/semantic/test_pdf_civil.py` | `test_c4_has_soil_note` | Contains soil assumption text | content-depth |
| `tests/semantic/test_pdf_architecture.py` | `test_a2_has_elevation_labels` | A2 has all 4 facade labels (front/rear/left/right) | content-depth |
| `tests/semantic/test_pdf_architecture.py` | `test_a2_has_ffl_levels` | Has FFL elevation markers | content-depth |
| `tests/semantic/test_pdf_architecture.py` | `test_a2_has_height_dimensions` | Height dimension labels present | content-depth |

#### Verification Commands

```powershell
py -3 -m pytest tests/semantic/test_pdf_cross.py -v --tb=short -k "x2 or x3"
py -3 -m pytest tests/semantic/test_pdf_civil.py -v --tb=short -k "c4"
py -3 -m pytest tests/semantic/test_pdf_architecture.py -v --tb=short -k "a2"
py -3 -m pytest tests/semantic/test_v1_1_catalog_guard.py -v --tb=short
# Registry count test should now FAIL (16 → 20) — update catalog guard in Wave 6
```

#### Risk and Rollback

| Risk | Mitigation |
|------|------------|
| Validation engine (X2) may not have enough rules to produce meaningful output | Start with 5 basic rules: element count, formula presence, document existence, lineage check, mojibake check |
| Rectangular lot (X3) is a simplifying assumption | Document as "BUILDING ENVELOPE ONLY — rectangular lot projected from land_area" |
| Foundation schedule (C4) without plan view may seem incomplete | Document as "SCHEDULE ONLY — plan view requires structural grid model (see C4 @future)" |
| Massing-based elevation (A2) without real openings | Document openings as "schematic only — see A1 for door/window schedule" |
| New generators increase registry from 16 to 20 — catalog guard test breaks | Intentional — update catalog guard in Wave 6 |

---

### Wave 6: Post-Test Deploy Validation (1-2 days)

**Objective:** CI green with all new tests, CD deploy + post-deploy smoke, live file-open proof, evidence packet creation.

#### Product Changes

| File | Type | Description | LOC Est. |
|------|------|-------------|----------|
| `tests/semantic/test_v1_1_catalog_guard.py` | MODIFY | Update registry count from 16 to 20 (after A2, C3, C4, X2, X3 added) | +2 |
| `tests/semantic/test_v1_1_catalog_guard.py` | MODIFY | Add @future markers for A3, A4, A6, A7, E3, E4 (6 remaining) | +6 |

#### Test Changes

| Test File | Test Function | What It Verifies | Classification |
|-----------|--------------|------------------|----------------|
| `tests/live/test_wave1d_smoke.py` | MODIFY | Add XLSX inlineStr post-deploy check | regression |
| `tests/live/test_wave_2_3_live.py` | MODIFY | Add live end-to-end for new generators (A2, C3, C4, X2, X3) | regression |

#### Verification Commands

```powershell
# Run ALL tests to verify zero regression
py -3 -m pytest tests/ --collect-only -q
py -3 -m pytest tests/ -v --tb=short -x
# Run full CI suite
py -3 -m ruff check src/backend/app
py -3 -m py_compile src/backend/app/services/generators/*.py
# Generate evidence packet
py -3 -m pytest tests/semantic/ -v --tb=short --json-report > scratch/phase-23-5-test-report.json
```

#### Evidence Packet Generation

Generate the review packet at `scratch/phase-23-5-review-packet/`:

```powershell
mkdir -p scratch/phase-23-5-review-packet
# Run all tests with JSON report
py -3 -m pytest tests/ --json-report --json-report-file scratch/phase-23-5-review-packet/test-results.json
# Collect changed files list
git diff --name-only main > scratch/phase-23-5-review-packet/changed-files.txt
# Build handoff evidence
echo "Phase 23.5 completion evidence:" > scratch/phase-23-5-review-packet/evidence.md
echo "- Test count: $(py -3 -m pytest tests/ --collect-only -q 2>&1 | tail -1)" >> scratch/phase-23-5-review-packet/evidence.md
echo "- CI gates: $(py -3 -m ruff check src/backend/app 2>&1 | tail -1)" >> scratch/phase-23-5-review-packet/evidence.md
```

---

## Section 4: @future Items (NOT in this plan, but documented)

All items deferred from Phase 23.5 because they require Migration 020 (geometry runtime model handoff) or infrastructure not yet available.

| Item | Document | Owner Decision Needed | Rationale for Deferral | Unblock Condition |
|------|----------|----------------------|------------------------|-------------------|
| Real door/window positions on A1 with swing | A1 | Approve Migration 020 schema | Requires `openings` table with wall placement position | Migration 020 applied |
| Per-instance door schedule | A3 | Approve per-instance vs type-based | Requires Opening model for per-instance IDs + locations | Migration 020 + openings table |
| Per-instance window schedule | A4 | Approve per-instance vs type-based | Requires Opening model (same as A3) | Migration 020 + openings table |
| Building sections (A-A, B-B) | A6 | Approve section cut plane model | Requires wall/floor/roof assembly + section_line model | Migration 020 + wall_segments |
| Roof plan with pitch/ridge/drainage | A7 | Approve roof model scope | Requires roof_planes + boundary tables | Migration 020 + roof_planes |
| Lighting RCP with positioned fixtures | E3 | Approve device placement model | Requires electrical_device_placements table | Migration 020 |
| Receptacle plan with positioned outlets | E4 | Approve device placement model | Requires electrical_device_placements table | Migration 020 |
| Routed pipe geometry on S1 | S1 | Approve pipe_routes model | Requires pipe_routes table | Migration 020 |
| Foundation plan view with grid/columns | C4 | Approve structural grid model | Requires structural_grids + columns + footings tables | Migration 020 |
| Site plan with real survey boundary | X3 | Acquire deed/survey data | Rectangular assumption sufficient for MVP | Migration 020 + survey boundary data |
| E5 AutoLISP blocks and paper-space layout | E5 | Approve full LOD 300 script | Requires real dimension chains + block insertions + paper space | Depends on all A1 enrichment being done |

---

## Section 5: File Change Manifest

### Wave 0: Contract Lock (0 files changed, tests only)

No product files modified. All wave 0 tests exist in:
- `tests/semantic/test_v1_1_catalog_guard.py` (existing, update registry count logic)
- `tests/foundation/test_lineage_helper.py` (existing)

### Wave 1: TD-016 Fix

| File | Type | LOC Est. |
|------|------|----------|
| `src/backend/app/services/generators/xlsx_helpers.py` | NEW | +60 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | +5 |
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | +30 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | +40 |
| `tests/semantic/test_xlsx_content.py` | MODIFY | +80 |

### Wave 2: Content Depth Tests

| File | Type | LOC Est. |
|------|------|----------|
| `tests/semantic/test_pdf_architecture.py` | NEW | +120 |
| `tests/semantic/test_pdf_electrical.py` | NEW | +80 |
| `tests/semantic/test_pdf_civil.py` | NEW | +100 |
| `tests/semantic/test_pdf_sanitary.py` | NEW | +100 |
| `tests/semantic/test_pdf_cross.py` | NEW | +60 |
| `tests/semantic/test_dxf_content.py` | MODIFY | +60 |
| `tests/semantic/test_xlsx_content.py` | MODIFY | +80 |
| `tests/semantic/test_negative_controls.py` | NEW | +100 |

### Wave 3: E2 Phase Split + C1 Member Tables

| File | Type | LOC Est. |
|------|------|----------|
| `src/backend/app/calculators/orchestrator.py` | MODIFY | +250 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | +130 |
| `src/backend/app/services/generators/structural_calc_generator.py` | MODIFY | +165 |
| `tests/calculators/test_electrical_calculator.py` | MODIFY | +60 |
| `tests/calculators/test_civil_calculator.py` | MODIFY | +80 |
| `tests/semantic/test_xlsx_content.py` | MODIFY | +60 |
| `tests/semantic/test_pdf_civil.py` | MODIFY | +60 |

### Wave 4: Generator Enrichment

| File | Type | LOC Est. |
|------|------|----------|
| `src/backend/app/services/generators/load_combinations_generator.py` | NEW | +120 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | +2 |
| `src/backend/app/services/exports.py` | MODIFY | +4 |
| `src/backend/app/services/generators/schedule_generator.py` | MODIFY | +55 |
| `src/backend/app/services/generators/pump_calc_generator.py` | MODIFY | +65 |
| `src/backend/app/services/generators/sld_generator.py` | MODIFY | +45 |
| `src/backend/app/services/generators/boq_generator.py` | MODIFY | +115 |
| `src/backend/app/services/generators/pipe_layout_generator.py` | MODIFY | +155 |
| `src/backend/app/services/generators/floor_plan_pdf_generator.py` | MODIFY | +110 |
| `src/backend/app/services/generators/dxf_generator.py` | MODIFY | +65 |
| Test files across all 5 new/updated semantic test files | MODIFY | +120 |

### Wave 5: Missing Generators

| File | Type | LOC Est. |
|------|------|----------|
| `src/backend/app/services/generators/validation_report_generator.py` | NEW | +150 |
| `src/backend/app/calculators/validation_engine.py` | NEW | +120 |
| `src/backend/app/services/generators/site_plan_generator.py` | NEW | +180 |
| `src/backend/app/services/generators/foundation_schedule_generator.py` | NEW | +100 |
| `src/backend/app/services/generators/elevation_generator.py` | NEW | +160 |
| `src/backend/app/services/generators/__init__.py` | MODIFY | +4 |
| `src/backend/app/services/exports.py` | MODIFY | +5 |
| Test files | MODIFY | +120 |

### Wave 6: Post-Test

| File | Type | LOC Est. |
|------|------|----------|
| `tests/semantic/test_v1_1_catalog_guard.py` | MODIFY | +8 |
| `tests/live/test_wave1d_smoke.py` | MODIFY | +20 |
| `tests/live/test_wave_2_3_live.py` | MODIFY | +30 |

---

## Section 6: Test Manifest

### Complete Test File Manifest

| Test File | Type | Function Count | Description |
|-----------|------|----------------|-------------|
| `tests/semantic/test_v1_1_catalog_guard.py` | MODIFY | +3 | Registry lock, code list lock, scope creep guard |
| `tests/foundation/test_lineage_helper.py` | MODIFY | +1 | Lineage propagation across all generators |
| `tests/semantic/test_xlsx_content.py` | MODIFY | +8 | inlineStr guard, BOQ row count ≥20, E2 circuit count + load + phase, S2 columns + totals, BOQ metadata/cover/summary |
| `tests/semantic/test_pdf_architecture.py` | NEW | +6 | A1 room count, dimensions, FFL, doors/windows; A2 elevation labels, FFL, height dimensions |
| `tests/semantic/test_pdf_electrical.py` | NEW | +5 | E1 circuits, main breaker, grounding, cable types; E2 circuit count |
| `tests/semantic/test_pdf_civil.py` | NEW | +8 | C1 beam/column/slab/formula/signoff; C3 combos/worst-case; C4 footing/soil |
| `tests/semantic/test_pdf_sanitary.py` | NEW | +6 | S1 sections/diameter/riser; S3 demand-tank-pump, hot water, drainage |
| `tests/semantic/test_pdf_cross.py` | NEW | +5 | X2 rules/verdict; X3 lot/setbacks/compliance |
| `tests/semantic/test_dxf_content.py` | MODIFY | +4 | Dimension count, doors, windows, schematic placement |
| `tests/semantic/test_negative_controls.py` | NEW | +5 | Empty PDF, wrong orientation, missing manifest, wrong audit tag, cross-audience leak |
| `tests/calculators/test_electrical_calculator.py` | MODIFY | +3 | Service type 1φ/3φ, phase balance |
| `tests/calculators/test_civil_calculator.py` | MODIFY | +4 | Beam design, column design, slab design, load combos |
| `tests/live/test_wave1d_smoke.py` | MODIFY | +3 | Post-deploy inlineStr check, new generator smoke |
| `tests/live/test_wave_2_3_live.py` | MODIFY | +5 | Live end-to-end for new generators |

### Classification Summary

| Classification | Count | Description |
|---------------|-------|-------------|
| regression | 8 | Guard against accidental changes to existing behavior |
| content-depth | 45 | Assert meaningful content exists at LOD 300 level |
| negative-control | 5 | Prove guards catch known-bad cases |
| cross-document | 4 | Consistency between generators (pending in Wave 5 engine) |
| **Total new/modified** | **62** | |

---

## Section 7: Commands to Run

### Local Verification (per wave)

```powershell
# Wave 0
py -3 -m pytest tests/semantic/test_v1_1_catalog_guard.py tests/foundation/test_lineage_helper.py -v --tb=short

# Wave 1
py -3 -m pytest tests/semantic/test_xlsx_content.py::TestXLSXCellTypeIntegrity -v --tb=long

# Wave 2
py -3 -m pytest tests/semantic/test_negative_controls.py -v --tb=long
py -3 -m pytest tests/semantic/ -v --tb=short -k "content or pdf_architecture or pdf_electrical or pdf_civil or pdf_sanitary"

# Wave 3
py -3 -m pytest tests/calculators/test_electrical_calculator.py tests/calculators/test_civil_calculator.py -v --tb=short
py -3 -m pytest tests/semantic/ -v --tb=short -k "e2 or phase or beam or column or slab or load_combination"

# Wave 4
py -3 -m pytest tests/semantic/test_pdf_sanitary.py tests/semantic/test_pdf_electrical.py -v --tb=short
py -3 -m pytest tests/semantic/test_xlsx_content.py -v --tb=short -k "s2 or boq_has or no_mojibake"
py -3 -m pytest tests/semantic/test_pdf_architecture.py tests/semantic/test_dxf_content.py -v --tb=short -k "a1"

# Wave 5
py -3 -m pytest tests/semantic/test_pdf_cross.py tests/semantic/test_pdf_civil.py -v --tb=short -k "x2 or x3 or c4 or a2"

# Wave 6 (full regression)
py -3 -m pytest tests/ --collect-only -q
py -3 -m pytest tests/ -v --tb=short -x --timeout=300
py -3 -m ruff check src/backend/app
py -3 -m py_compile src/backend/app/services/generators/*.py
```

### CI Verification

```powershell
# All gates must pass
py -3 -m ruff check src/backend/app
py -3 -m py_compile src/backend/app
py -3 -m pytest tests/ -v --tb=short -x --timeout=300
py -3 -m pytest tests/semantic/test_v1_1_catalog_guard.py -v --tb=short
```

### Post-Deploy Validation

```powershell
# After CD deploy completes
curl -s $SCAFFOLD_GATEWAY_URL/api/v1/projects/health | findstr /C:"ok"
curl -s $SCAFFOLD_WEB_PORTAL_URL/ | findstr /C:"SCAFFOLD"
# Test export API for new generators
curl -s -X POST $SCAFFOLD_GATEWAY_URL/api/v1/exports \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"project_id":"$PROJECT_ID","doc_codes":["A2","C3","C4","X2","X3"]}'
```

### Evidence Packet Generation

```powershell
mkdir -p scratch/phase-23-5-review-packet
py -3 -m pytest tests/ --json-report --json-report-file scratch/phase-23-5-review-packet/test-results.json
git diff --name-only main > scratch/phase-23-5-review-packet/changed-files.txt
git log --oneline -20 > scratch/phase-23-5-review-packet/recent-commits.txt
```

---

## Section 8: Risk and Rollback

### Risk Matrix

| Wave | Risk | Impact | Probability | Mitigation |
|------|------|--------|-------------|------------|
| Wave 0 | Registry guard breaks when new generators added | High | Certain | Intentional — update guard in Wave 6 |
| Wave 0 | Lineage test too strict for dev DB | Medium | Low | Make lineage test check field PRESENCE, not values |
| Wave 1 | openpyxl version change breaks cell type behavior | Medium | Low | Pin openpyxl version; add regression test |
| Wave 2 | PDF text extraction returns empty for canvas-drawn content | High | Medium | Use substring match, not exact; add @flaky marker |
| Wave 2 | Content-depth tests too brittle for current generator output | Medium | High | Start with LOOSE mode (substring, not count) |
| Wave 3 | Member design formulas use simplified code (not วสท./AISC certified) | Medium | Low | Document "SIMPLIFIED — not for construction" in comments |
| Wave 3 | Phase split changes existing E2 output structure | Medium | Low | Add new columns, do NOT remove existing ones |
| Wave 4 | Thai mojibake fix needs bundled font | Medium | Medium | Add fallback to Noto Sans Thai font |
| Wave 4 | Schematic door/window placement looks wrong | Low | High | Document "SCHEMATIC — not for construction" |
| Wave 5 | Validation engine (X2) rules too few | Medium | Medium | Start with 5 basic rules; extend in next phase |
| Wave 5 | Rectangular lot for X3 rejected by user | Low | High | Document "ASSUMED RECTANGULAR LOT — requires survey data" |
| Wave 6 | CI timeout with many new tests | Medium | Medium | Keep --timeout=300; parallelize if needed |

### Rollback Strategy

| Condition | Action |
|-----------|--------|
| Any wave causes existing tests to fail | `git stash` the wave's changes, rerun tests, diagnose compatibility |
| TD-016 fix changes cell behavior for existing XLSX consumers | Revert to `_write_numeric_cell` pattern; keep regression tests |
| New generator crashes in production | Remove from DOCUMENT_GENERATORS registry; keep code but disable |
| Phase split breaks existing load schedule rendering | Revert E2 changes only; keep C1 changes |
| CI duration exceeds 10 minutes | Move heavy PDF content tests to nightly; keep fast regression tests in pre-deploy |

---

## Section 9: No-Mock / No-Fake / No-Regression Checklist

- [x] No mock responses for live acceptance — all tests run against real generators
- [x] No fake localStorage auth in live E2E — real JWT tokens
- [x] No page.route mock in live E2E — real HTTP endpoints
- [x] No bypass of rate limits or auth — no test skips auth checks
- [x] No weakened assertions — content-depth tests use _loose_ mode but EXPLICITLY document it, no silent passing
- [x] No PASS claimed when evidence missing — every test asserts real content
- [x] No existing test deleted or weakened — only ADD new tests, never modify existing assertions downward
- [x] All @future items have owner rationale and unblock condition — see Section 4
- [x] All new tests have negative controls where applicable — see Wave 2 Negative Controls
- [x] Registry guard (test_v1_1_catalog_guard) updated to 20 generators after Wave 5 — see Wave 6

---

## Section 10: doc-to-code Coverage Matrix

| Doc | Code | Classification | Current Generator | Plan Action | Wave | @current/@future |
|-----|------|---------------|-------------------|-------------|------|-------------------|
| A1 | FLR-PLAN-PDF/FLR-PLAN-DXF | ENRICH | Yes | Schematic doors/windows, dimension chains, section markers | 4 | @current |
| A2 | *(missing)* | MISSING | No | Build massing-based elevation generator | 5 | **@current** (new generator) |
| A3 | *(BOQ-DW partial)* | GAP | Partial | @future — needs openings table | — | @future |
| A4 | *(BOQ-DW partial)* | GAP | Partial | @future — needs openings table | — | @future |
| A5 | BOQ-ARCH | ENRICH | Yes | Cover/Summary/_metadata sheets, fix mojibake, tab colors | 4 | @current |
| A6 | *(missing)* | MISSING | No | @future — needs wall_segments table | — | @future |
| A7 | *(missing)* | MISSING | No | @future — needs roof_planes table | — | @future |
| C1 | STR-CALC | ENRICH | Yes | Beam/column/slab design tables, 6 load combos, signoff | 3 | @current |
| C2 | REBAR-SCHEDULE | ENRICH | Yes | Link to C1 member design data | 3 | @current |
| C3 | *(partial)* | ENRICH | Partial | Build dedicated C3 generator with 6 combos | 4 | **@current** (new generator) |
| C4 | *(missing)* | GAP | No | Foundation schedule (table + soil + notes, no plan view) | 5 | **@current** (new generator, schedule only) |
| E1 | SLD | ENRICH | Yes | Grounding, cable types, equipotential bonding | 4 | @current |
| E2 | LOAD-SCHEDULE | ENRICH | Yes | Service type, phase split, phase balance table | 3 | @current |
| E3 | *(missing)* | GAP | No | @future — needs device placement model | — | @future |
| E4 | *(missing)* | FUTURE | No | @future — needs device placement model | — | @future |
| E5 | AUTOLISP | ENRICH | Yes | Content depth tests (no major product change in this phase) | 2 | @current |
| S1 | PIPE-LAYOUT | ENRICH | Yes | Data-driven layout, 4 systems, diameters, riser diagram | 4 | @current |
| S2 | FIXTURE-SCHEDULE | ENRICH | Yes | Trap size, connection size, totals, per-room breakdown | 4 | @current |
| S3 | PUMP-CALC | ENRICH | Yes | Hot water §E, drainage §D, improved pump head | 4 | @current |
| X1 | OWNER-SUMMARY | NO_CHANGE | Yes | Document list, engineer status block (low priority) | 2 | @current |
| X2 | *(missing)* | MISSING | No | Build validation engine + report generator | 5 | **@current** (new generator) |
| X3 | *(missing)* | MISSING | No | Build site plan (rectangular lot, setback compliance) | 5 | **@current** (new generator) |

**Final generator count after Phase 23.5:** 20 @current + 6 @future (A3, A4, A6, A7, E3, E4) = 22 total

---

## Section 11: test-to-requirement Coverage Matrix

| Requirement | Source Doc | Test File | Test Function | Depth | Wave |
|-------------|-----------|-----------|---------------|-------|------|
| Generator registry = 16 current | DoD v1.1 §4 | `test_v1_1_catalog_guard.py` | `test_generator_registry_exact_count` | LOD300 | 0 |
| Every doc has lineage | DoD v1.1 §4.1-4.4 | `test_lineage_helper.py` | `test_lineage_propagation_all_generators` | LOD300 | 0 |
| A1 PDF has room labels ≥ count | LOD spec §3.2 | `test_pdf_architecture.py` | `test_a1_pdf_room_count_matches_model` | LOD300 | 2 |
| A1 has dimension strings | LOD spec §3.2 | `test_pdf_architecture.py` | `test_a1_pdf_has_dimension_strings` | LOD300 | 2 |
| A1 has schematic doors/windows | LOD spec §3.2 | `test_dxf_content.py` | `test_a1_dxf_schematic_doors` | SHALLOW | 4 |
| A5 BOQ rows ≥ 20 | LOD spec §4 | `test_xlsx_content.py` | `test_boq_arch_has_data_rows_20_plus` | LOD300 | 2 |
| A5 price source attribution | LOD spec §4 | `test_xlsx_content.py` | `test_boq_price_source_attribution` | LOD300 | 2 |
| A5 has _metadata sheet | LOD spec §4 | `test_xlsx_content.py` | `test_boq_has_metadata_sheet` | LOD300 | 4 |
| A5 has cover sheet | LOD spec §4 | `test_xlsx_content.py` | `test_boq_has_cover_sheet` | LOD300 | 4 |
| A5 no mojibake | DoD v1.1 §4 | `test_xlsx_content.py` | `test_boq_no_mojibake` | LOD300 | 4 |
| A2 has 4 elevation labels | LOD spec §4 | `test_pdf_architecture.py` | `test_a2_has_elevation_labels` | LOD300 | 5 |
| A2 has FFL markers | LOD spec §4 | `test_pdf_architecture.py` | `test_a2_has_ffl_levels` | LOD300 | 5 |
| E1 has circuit count ≥ 3 | LOD spec §6.1 | `test_pdf_electrical.py` | `test_e1_sld_contains_circuits` | LOD300 | 2 |
| E1 has main breaker | LOD spec §6.1 | `test_pdf_electrical.py` | `test_e1_sld_has_main_breaker` | LOD300 | 2 |
| E1 has grounding section | LOD spec §6.1 | `test_pdf_electrical.py` | `test_e1_has_grounding_section` | LOD300 | 4 |
| E2 circuit rows ≥ 5 | LOD spec §6.2 | `test_xlsx_content.py` | `test_e2_circuit_count_ge5` | LOD300 | 2 |
| E2 load values > 0 | LOD spec §6.2 | `test_xlsx_content.py` | `test_e2_load_values_positive` | LOD300 | 2 |
| E2 has service type | LOD spec §6.2 | `test_xlsx_content.py` | `test_e2_has_service_type_declaration` | LOD300 | 3 |
| E2 has phase column (3φ) | LOD spec §6.2 | `test_xlsx_content.py` | `test_e2_has_phase_column_when_3ph` | LOD300 | 3 |
| E2 has phase balance (3φ) | LOD spec §6.2 | `test_xlsx_content.py` | `test_e2_has_phase_balance_table` | LOD300 | 3 |
| E2 service type calculator | LOD spec §6.2 | `test_electrical_calculator.py` | `test_service_type_1ph_detection` | LOD300 | 3 |
| C1 has beam section | LOD spec §5 | `test_pdf_civil.py` | `test_c1_has_beam_section` | LOD300 | 2 |
| C1 has column section | LOD spec §5 | `test_pdf_civil.py` | `test_c1_has_column_section` | LOD300 | 2 |
| C1 has slab section | LOD spec §5 | `test_pdf_civil.py` | `test_c1_has_slab_section` | LOD300 | 2 |
| C1 formulas ≥ 3 | LOD spec §5 | `test_pdf_civil.py` | `test_c1_min_formula_count_ge3` | LOD300 | 2 |
| C1 beam table has data | LOD spec §5 | `test_pdf_civil.py` | `test_c1_beam_table_has_content_rows` | LOD300 | 3 |
| C1 column table has data | LOD spec §5 | `test_pdf_civil.py` | `test_c1_column_table_has_content_rows` | LOD300 | 3 |
| C1 slab table has data | LOD spec §5 | `test_pdf_civil.py` | `test_c1_slab_table_has_content_rows` | LOD300 | 3 |
| C1 load combos all 6 | LOD spec §5 | `test_pdf_civil.py` | `test_c1_load_combinations_all_6` | LOD300 | 3 |
| C1 has engineer signoff | LOD spec §5 | `test_pdf_civil.py` | `test_c1_has_engineer_signoff` | LOD300 | 3 |
| C1 beam design calculator | LOD spec §5 | `test_civil_calculator.py` | `test_beam_design_output` | LOD300 | 3 |
| C2 rebar ≥ member count | LOD spec §5 | `test_xlsx_content.py` | `test_c2_rebar_rows_match_member_count` | LOD300 | 3 |
| C3 all 6 LRFD combos | LOD spec §5 | `test_pdf_civil.py` | `test_c3_has_load_combinations` | LOD300 | 4 |
| C3 worst-case identification | LOD spec §5 | `test_pdf_civil.py` | `test_c3_has_worst_case_id` | LOD300 | 4 |
| C4 has footing table | LOD spec §5 | `test_pdf_civil.py` | `test_c4_has_footing_table` | LOD300 | 5 |
| C4 has soil note | LOD spec §5 | `test_pdf_civil.py` | `test_c4_has_soil_note` | LOD300 | 5 |
| S1 has supply/drain/vent | LOD spec §7 | `test_pdf_sanitary.py` | `test_s1_has_system_sections` | LOD300 | 2 |
| S1 has diameter labels | LOD spec §7 | `test_pdf_sanitary.py` | `test_s1_has_diameter_labels` | LOD300 | 4 |
| S1 has riser diagram | LOD spec §7 | `test_pdf_sanitary.py` | `test_s1_has_riser_diagram` | LOD300 | 4 |
| S2 fixtures ≥ 3 types | LOD spec §7 | `test_xlsx_content.py` | `test_s2_fixture_count_ge3` | LOD300 | 2 |
| S2 has WSFU/DFU columns | LOD spec §7 | `test_xlsx_content.py` | `test_s2_has_wsfu_dfu_columns` | LOD300 | 2 |
| S2 has trap/connection | LOD spec §7 | `test_xlsx_content.py` | `test_s2_has_trap_and_connection_columns` | LOD300 | 4 |
| S2 has total WSFU row | LOD spec §7 | `test_xlsx_content.py` | `test_s2_has_total_wsfu_row` | LOD300 | 4 |
| S3 has demand/tank/pump | LOD spec §7 | `test_pdf_sanitary.py` | `test_s3_has_demand_tank_pump_sections` | LOD300 | 2 |
| S3 has hot water section | LOD spec §7 | `test_pdf_sanitary.py` | `test_s3_has_hot_water_section` | LOD300 | 4 |
| S3 has drainage check | LOD spec §7 | `test_pdf_sanitary.py` | `test_s3_has_drainage_check` | LOD300 | 4 |
| X1 has document list | LOD spec §8 | `test_pdf_content.py` | `test_x1_has_document_list` | LOD300 | 2 |
| X1 has disclaimer | LOD spec §8 | `test_pdf_content.py` | `test_x1_has_disclaimer` | LOD300 | 2 |
| X2 has rule outcomes | LOD spec §8 | `test_pdf_cross.py` | `test_x2_has_rule_outcomes` | LOD300 | 5 |
| X2 has overall verdict | LOD spec §8 | `test_pdf_cross.py` | `test_x2_has_overall_verdict` | LOD300 | 5 |
| X3 has lot boundary | LOD spec §8 | `test_pdf_cross.py` | `test_x3_has_lot_boundary` | LOD300 | 5 |
| X3 has setbacks | LOD spec §8 | `test_pdf_cross.py` | `test_x3_has_setbacks` | LOD300 | 5 |
| X3 has compliance table | LOD spec §8 | `test_pdf_cross.py` | `test_x3_has_compliance_table` | LOD300 | 5 |
| No inlineStr in any XLSX | TD-016 | `test_xlsx_content.py` | `TestXLSXCellTypeIntegrity.test_*` | LOD300 | 1 |
| No empty PDF content | DoD v1.1 §4 | `test_negative_controls.py` | `test_empty_pdf_raises_content_error` | LOD300 | 2 |
| ZIP manifest integrity | DoD v1.1 §4 | `test_negative_controls.py` | `test_missing_manifest_entry_fails_validation` | LOD300 | 2 |
| Audit tag correctness | DoD v1.1 §4 | `test_negative_controls.py` | `test_wrong_audit_tag_detected` | LOD300 | 2 |
| Audience policy | DoD v1.1 §4 | `test_negative_controls.py` | `test_contractor_package_no_engineer_docs` | LOD300 | 2 |
| Orientation consistency | DoD v1.1 §4 | `test_negative_controls.py` | `test_wrong_orientation_fails_content_match` | LOD300 | 2 |

---

## Handoff Notes for Cipher

- **Plan file:** `D:\Linux_Work\SCAFFOLD\.planning\phases\23-5-production-test-hardening\23-5-PLAN-v3.md`
- **Previous plan v2** is superseded — v3 has broader scope, correct tier partitioning, and specific manifest/test coverage
- **Review gates required before execution:**
  1. External review by Claude Opus + ChatGPT (verify wave ordering, effort estimates, and scope decisions)
  2. Cipher sign-off on plan
  3. Execute Wave 0 first (contract lock) before any code changes
- **Key decisions for Cipher:**
  1. Wave 3 (E2 phase split + C1 member tables) is HIGHEST VALUE — prioritize this above all other product work
  2. Wave 5 missing generators increase registry from 16 to 20 — ensure package definitions are updated
  3. All @future items need explicit owner decision (ยืนยัน from นายท่าน) before Migration 020 is scoped
- **Estimated total new LOC:** ~2,470 lines spread across ~35 files (16 product + 19 test files)
- **CI/CD risk:** Full test suite may exceed 5-minute budget — consider moving heavy PDF content tests to nightly
