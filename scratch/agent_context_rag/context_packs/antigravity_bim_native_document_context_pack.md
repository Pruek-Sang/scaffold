CONTEXT_PACK
Query: BIM native Series document generator source of truth geometry data A6 A7 C4 X3 package evidence
Index: 239 files, 7146 chunks

Top Sources:
1. path: src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md:352
   score: 47.750
   heading: PT-TEST-001: Handoff Test-Quality Gate
   chunk_id: ctx_900b2fa4b0_0018
   excerpt: nifest hashes, title blocks, or audience folders are missing. - Thai/English text extracts as mojibake. **Evidence:** `artifact-index.json`, `artifacts/*`, `coverage-matrix.json`. ### PT-DB-001: Geometry Source Data Contract **Goal:** Prevent geometry-heavy documents from passing when the database/model does not contain the data needed to generate them honestly. **Steps:** 1. Inspect live API/model responses used by the generator and write `db-contract.json`. 2. For A6, require section line points/direction, floor elevations, wall thickness, roof refere...

2. path: .planning/phases/23-5-production-test-hardening/23-5-PLAN-v5.md:656
   score: 47.372
   heading: Section 6: 10-Layer Pipeline Trace Per Test
   chunk_id: ctx_179b6ae5f3_0049
   excerpt: , E1, E5, S3 | | HAS_GEN_SHALLOW | 4 | C2, E2, S1, S2 | | PARTIAL_OTHER | 2 | A3, A4 | | NO_GEN | 8 | A2, A6, A7, C4, E3, E4, X2, X3 | | **TOTAL** | **22** | **3+5+4+2+8 = 22 ✓** | ### @current/@future Registry (spec document coverage, NOT generator codes) The `DOCUMENT_GENERATORS` dict has 16 registered code generators. These produce outputs that cover spec documents as follows: | Status | Count | Spec Documents | Explanation | |--------|-------|----------------|-------------| | @current (dedicated generator) | 11 | A1, A5, C1, C2, E1, E2, E5, S1, S2,...

3. path: src/docs/50_LLM_WIKI/CONTEXT_ROUTER.md:19
   score: 47.259
   heading: Route Matrix
   chunk_id: ctx_171b56fae7_0001
   excerpt: ula_registry.txt` | catalog models, seeds, pricing/calculator services | catalog guard, semantic XLSX/BOQ tests | Do not invent prices/formulas without catalog or formula source. | | Geometry runtime / BIM source data | `src/docs/BIM native Series/SCAFFOLD_03_text_to_2d_cad_plugin_spec.txt`, `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md`, `src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md` | geometry models, migrations, layout engine, generator input mapping | geometry semantic tests, DXF parser tests, live artifact evide...

4. path: src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md:175
   score: 46.347
   heading: 3.3 Markdown / Document Source Structure
   chunk_id: ctx_6afd91e66b_0010
   excerpt: | `test_zip_manifest.py` checks owner/engineer/contractor manifests and role rules. | Live package download proof, exact role visibility, manifest includes lineage and checksum. | ### 3.3 Markdown / Document Source Structure There are two different "Markdown structures" to keep separate: 1. This handoff Markdown structure. 2. The production document source structure used before generating PDF/XLSX/DXF. This handoff Markdown currently follows this structure: ```text 0. Purpose and questions 1. Executive verdict 2. Required read order 3. Current code pipe...

5. path: src/docs/antigravity/PHASE_23_6_GEOMETRY_SOURCE_CASES_HANDOFF.md:1
   score: 45.714
   heading: 📋 Summary of the 4 Geometry Cases
   chunk_id: ctx_bc48a24b78_0000
   excerpt: # PHASE 23.6 GEOMETRY SOURCE CASES HANDOFF This document details the design of the 4 geometry source-data cases created for Phase 23.6 testing and verification. These cases are stored as JSON files under [src/backend/tests/fixtures/geometry_cases/](file:///D:/Linux_Work/SCAFFOLD/src/backend/tests/fixtures/geometry_cases/). --- ## 📋 Summary of the 4 Geometry Cases | Case | Name | Layout Characteristics | Foundation / Soil | Roof Type | Key Test Target | |---|---|---|---|---|---| | **Case A** | Canonical Detached House | 16m × 20m Rectangular lot, 2 floor...

6. path: src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md:1
   score: 44.855
   heading: §03 Addendum — New Layers
   chunk_id: ctx_249735da0f_0000
   excerpt: # SCAFFOLD BIM Geometry Convention — Addendum v1.1 **Document:** `SCAFFOLD_BIM_GEOMETRY_CONVENTION_ADDENDUM_v1.1.md` **Created:** 2026-05-20 **Status:** LOCKED — adds conventions for 4 new documents **Supersedes:** Nothing; this is purely additive to v1.0 **Audience:** Generator implementer for A6, A7, C4, X3 --- ## How to Use This Addendum ``` This file extends SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md v1.0 to cover 4 new document types added in DoD v1.1. Sections to add: - §03 Layer Convention: new layers per new document type - §09 Discipline-S...

7. path: src/docs/antigravity/DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md:978
   score: 43.274
   heading: 13. Files Proposed
   chunk_id: ctx_16f563bd04_0054
   excerpt: Structural grids | 🆕 Available (preliminary from brief) | | Column positions | 🆕 Available (preliminary from brief) | | Foundation geometry | 🆕 Available (preliminary from brief) | ### Document Generator Readiness After Migration | Document | Pre-Migration | Post-Migration | |----------|--------------|----------------| | A1 Floor Plan | ❌ Fake geometry | ✅ Real geometry (preliminary) | | A3 Door Schedule | ❌ No wall host data | ✅ Real schedule data | | A4 Window Schedule | ❌ No wall host data | ✅ Real schedule data | | A6 Section | ❌ No wall/roof height...

8. path: src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md:1045
   score: 42.933
   heading: 4.10 Preliminary Geometry Guard (B10 — current generator cannot be construction proof)
   chunk_id: ctx_0ab15b965b_0041
   excerpt: t floor's DXF - stack floor 2 over floor 1 in the same coordinates - use multiple discipline files as the split - claim "one house" without per-file lineage proving it ``` ## 4.10 Preliminary Geometry Guard (B10 — current generator cannot be construction proof) ``` This is the anti-fake rule for the current implementation. CURRENT ACCEPTABLE USE: Existing room-size / row-packing geometry can remain for: - owner preview - preliminary schematic - early floor-plan visualization - smoke/file-open parser proof CURRENT FORBIDDEN CLAIM: Existing row-packed roo...

9. path: .planning/phases/23-5-production-test-hardening/23-5-PLAN-v2.md:20
   score: 42.439
   heading: Waves
   chunk_id: ctx_aeba3a9472_0001
   excerpt: e bar 4. **XLSX semantic test upgrades** — cell type validation, data integrity 5. **Negative controls** — corrupt bytes, mojibake, wrong lineage 6. **Deploy + post-test evidence** ### OUT OF SCOPE (FUTURE — marked @future with rationale): - A2 Elevations — no generator, needs wall face model - A3/A4 Door/Window Schedules — needs Opening model - A6 Building Sections — needs assembly/cut-plane model - A7 Roof Plan — needs roof model - C1 member tables (beam/column/slab) — needs civil calculator enrichment - C3 Load Combinations — needs 6-combo calculatio...

10. path: src/docs/reference/SCHEMA_RELATIONSHIP_DIAGRAM.md:1
   score: 41.822
   heading: Schema Organization
   chunk_id: ctx_7966441633_0000
   excerpt: # SCAFFOLD BIM Native — Schema Relationship Diagram (Reconciled Canonical) ## Scope Canonical ERD for the BIM Native series, reconciled against `BIM_DB_RECONCILED.md` and all ADRs. Covers Wave 0 through Wave 4 (no speculative wave 5 tables) and enforces the canonical source-of-truth boundaries: - `bim.project_specs` is the versioned source of truth for project intent (ADR-002). - `bim.design_runs` are immutable (ADR-005). - `audit.*` is append-only (ADR-008). - JSONB is allowed for catalog/reference data, canonical snapshots (audit/legal/design_run/BOQ/...

11. path: .planning/phases/23-5-production-test-hardening/23-5-TRACK-B-RESEARCH.md:398
   score: 41.495
   heading: 10. @future Items with Unblock Conditions
   chunk_id: ctx_2614533082_0028
   excerpt: ilder` captures failure | P1 | | NC-8 | **XLSX with no metadata sheet** | Metadata sheet existence test catches it | Generate XLSX without hidden metadata, assert test fails | P1 | | NC-9 | **DXF with INVALID unit** | $INSUNITS check catches wrong unit | Set $INSUNITS=6 (inches), assert test fails | P1 | | NC-10 | **Contractor package leaking engineer docs** | Audience policy test catches cross-audience leak | Script package with wrong audience filter, assert ZIP test fails | P1 | --- ## 10. @future Items with Unblock Conditions | Item | Unblock Conditi...

12. path: src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md:1
   score: 41.283
   heading: §4.6 — A6 Building Sections (PDF)
   chunk_id: ctx_8d82c9312e_0000
   excerpt: # SCAFFOLD Document Catalog — Addendum v2.0 **Document:** `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG_ADDENDUM_v2.md` **Created:** 2026-05-20 **Status:** LOCKED — adds 4 documents to v1.0 (17 → 21 documents) **Supersedes:** Nothing in v1.0; this is purely additive **Audience:** Implementer of new document generators --- ## How to Use This Addendum ``` This file ADDS new sections to the original DOCUMENT_CATALOG.md. Insertion points: - §4 Architecture Documents — append §4.6 (A6) + §4.7 (A7) - §7 Civil Documents — append §7.4 (C4) - §8 Cross-Discipline Documen...

13. path: .planning/phases/23-5-production-test-hardening/23-5-PLAN-v5.md:1164
   score: 40.953
   heading: Section 13: Risk and Rollback
   chunk_id: ctx_fa10dcc8af_0077
   excerpt: R | Layer 7 (data exists in Layer 5) | | A2 | Massing-based elevation (box + FFL + height dims) | NEW GENERATOR — BLOCKED | Layer 7 + Migration 020 (needs building massing model) | | C3 | Dedicated load combinations document (all 6 U1-U6) | NEW GENERATOR | Layer 5+7 | | X2 | Validation engine + report generator | NEW GENERATOR | Layer 7 | | X3 | Site plan (rectangular lot, setback compliance) | NEW GENERATOR | Layer 7 | ### TIER 3 Items (@future beyond Phase 23.6) | Item | Unblock Condition | Layer | |------|-------------------|-------| | A3/A4 per-inst...

14. path: .planning/phases/23-5-production-test-hardening/23-5-PLAN-v4.md:479
   score: 40.059
   heading: Section 5: Spec Document ↔ Generator Reconciliation Table
   chunk_id: ctx_0d5b7568c9_0032
   excerpt: ions document (all 6 U1-U6) | NEW GENERATOR | | X2 | Validation engine + report generator | NEW GENERATOR | | X3 | Site plan (rectangular lot, setback compliance) | NEW GENERATOR | ### TIER 3 Items (@future beyond Phase 23.6) | Item | Unblock Condition | |------|-------------------| | A3/A4 per-instance door/window schedules | Migration 020 — `openings` table | | A6 building sections | Migration 020 — `wall_segments`, `section_lines` | | A7 roof plan | Migration 020 — `roof_planes` | | E3 lighting RCP | Migration 020 — `electrical_device_placements` | |...

15. path: src/docs/DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md:62
   score: 39.821
   heading: 4. End-To-End Data Flow
   chunk_id: ctx_8c20ee2841_0003
   excerpt: `sanitary`, `rooms` | | `SLD` | PDF | `SLDGenerator` | `electrical.circuits`, `solar`, `spec_json.ev` | | `PIPE-LAYOUT` | PDF | `PipeLayoutGenerator` | `sanitary`, schematic only | | `AUTOLISP` | LSP | `AutoLISPGenerator` | `rooms` | DoD v1.1 / catalog target is 22 documents. The missing or partial items are: | Required ID | Name | Current status | |---|---|---| | A2 | Elevations | missing generator | | A3 | Door Schedule | partial only via `BOQ-DW`; no dedicated schedule | | A4 | Window Schedule | partial only via `BOQ-DW`; no dedicated schedule | | A6...

16. path: .planning/phases/23-5-production-test-hardening/23-5-PLAN-v4.md:536
   score: 39.350
   heading: Section 6: File Change Manifest (Phase 23.5 Only)
   chunk_id: ctx_2d690cf553_0037
   excerpt: tract test | Build validation engine + report | New generator needed | | X3 | *(missing)* | NO | — | NONE | xfail contract test | Build site plan generator | New generator needed | ### Correct Counting Summary ``` 22 spec documents total ├── 12 FULLY covered by existing generators (A1, A5, C1 partial, C2, E1 partial, E2 partial, E5, S1, S2, S3, X1) │ └── Many are "partial" — spec defines more content than generator produces today ├── 6 PARTIALLY covered (A3, A4, C3, C1§C/D/E, E1 diagram, E2 phase split) │ └── These have generators but don't cover the fu...

Required Reads:
- src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md
- .planning/phases/23-5-production-test-hardening/23-5-PLAN-v5.md
- src/docs/50_LLM_WIKI/CONTEXT_ROUTER.md
- src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md
- src/docs/antigravity/PHASE_23_6_GEOMETRY_SOURCE_CASES_HANDOFF.md
- src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md
- src/docs/antigravity/DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md
- src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md
- .planning/phases/23-5-production-test-hardening/23-5-PLAN-v2.md
- src/docs/reference/SCHEMA_RELATIONSHIP_DIAGRAM.md
- .planning/phases/23-5-production-test-hardening/23-5-TRACK-B-RESEARCH.md
- src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md
- .planning/phases/23-5-production-test-hardening/23-5-PLAN-v4.md
- src/docs/DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md

Agent Instruction:
- Read the listed sources before planning or editing.
- Include these chunk_ids/source paths in CONTEXT_RECEIPT.
- If the task also changes code, run CodeGraph for impacted symbols.
