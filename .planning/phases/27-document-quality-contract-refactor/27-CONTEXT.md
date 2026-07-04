# Phase 27 CONTEXT - What To Read And What Is Broken

Status: DRAFT / planning artifact

## Critical Context Receipt

Before implementing Phase 27, the worker must read:

1. `AGENTS.md`
2. `.planning/PROJECT.md`
3. `.planning/ROADMAP.md`
4. `.planning/STATE.md` but treat it as stale after 2026-05-29
5. `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
6. `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
7. `src/docs/testing/SCAFFOLD_TEST_CANONICAL_AND_COVERAGE.md`
8. `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
9. `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
10. `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
11. `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`
12. `scratch/obsidian_report_snapshot/OBS_REPORT_CONTEXT.md`
13. Obsidian original if available: `C:\Users\Welcome\Documents\Obsidian Vault\Report  ความถูกต้อง.md`
14. External downloaded reference library:
    - `google_drive_mcp_standalone/new_downloaded_files`
    - Exclude top folder `1. แบบก่อสร้าง (Cad File)` unless CAD/DWG-specific review is explicitly requested.
    - Project chunks: `google_drive_mcp_standalone/chunked_context_output.json`
    - Electrical calculation chunks: `google_drive_mcp_standalone/electrical_chunked_output.json`

## External Reference Library Audit - 2026-06-07

The downloaded Google Drive reference set is useful, but it must be used with the correct boundary.

Top-level folders:

| Folder | Use In Phase 27 | Notes |
|---|---|---|
| `1. แบบก่อสร้าง (Cad File)` | Excluded by user for this planning pass | DWG/CAD source; use later only for DXF/CAD-quality work. |
| `2. แบบก่อสร้าง (PDF File)` | Drawing layout reference | 40 PDFs: architecture, structure, sanitary, electrical. Text extraction is mostly empty, so use as visual/layout reference. |
| `3. รายการคำนวณงานโครงสร้างและงานระบบพร้อมลายเซ็นต์` | Structural calculation reference | 25-page structural calculation PDF with extractable text: criteria, loads, beam/slab/member calculations. |
| `4. รายการประกอบแบบ` | Specification/narrative reference | DOC files for general, architecture, structure, systems, index/cover. |
| `5. BOQ` | BOQ layout and item breakdown reference | Includes `BOQ.House 1.xls`, `Blank Form BOQ.House 1.xls`, cover/separator docs. |
| `6. Perspective` | Low priority visual reference | Not a document-quality contract source. |
| `ตัวอย่างboq` | BOQ reference | Binary/no extension duplicate-like BOQ source. |

Chunk outputs:

| Chunk File | Count | Best Use | Caveat |
|---|---:|---|---|
| `chunked_context_output.json` | 7,714 chunks | BOQ/spec/calculation semantic reference | Dominated by `หน้าปก1.DOC` (~6,205 chunks), so retrieval must filter by source/type. |
| `electrical_chunked_output.json` | 664 chunks | Electrical sizing/formula reference | Jignesh Parmar calculation sheets are method references, not SCAFFOLD house-layout templates. |

Initial answer to owner question:

- Yes, the downloaded references can be used as layout/quality templates for most SCAFFOLD documents.
- Exception: `OWNER-SUMMARY` still needs the Obsidian pasted executive-summary reference; the Google Drive chunks did not show an owner-summary-like report template.
- The construction PDF folder is strongest for drawing layout: title block, sheet framing, notes, discipline drawing composition.
- BOQ files are strong for BOQ workbook structure: summary, discipline totals, material/labor split, Baht/sq.m, quantity/unit/price/amount.
- Structural calculation PDF is strong for `STR-CALC` calculation depth.
- Electrical chunks are strong for calculation methods: cable size, voltage drop, MCB/breaker, panel, pump/fire pump, lighting, earthing. Use them to catch missing formulas, but local Thai residential constraints must still govern output.

Reference coverage by SCAFFOLD document:

| SCAFFOLD Doc | External Reference Coverage | Decision |
|---|---|---|
| `OWNER-SUMMARY` | Not found in chunks | Use Obsidian executive-summary image, not Google Drive chunks. |
| `FLR-PLAN-PDF` | Strong visual reference in architecture PDFs | Use layout/title block/north/scale/detail density. |
| `FLR-PLAN-DXF` | CAD folder exists but excluded in this pass | Use only if CAD/DXF phase explicitly includes folder 1. |
| `SLD` | Electrical drawing PDFs + electrical calc chunks | Use PDF layout and Jignesh topology/calculation method; still needs SCAFFOLD-specific SLD drawing contract. |
| `LOAD-SCHEDULE` | Strong electrical chunk/formula reference; user also has ACA_Mozart reference | Must support 1-phase and 3-phase A/B/C panel schedules. |
| `PIPE-LAYOUT` | Sanitary PDF drawing reference | Use for routing/layout visual standard; semantic pipe/slope/riser may need extra source rules. |
| `FIXTURE-SCHEDULE` | Weak direct reference | Must derive from pipe layout + sanitary fixture ledger. |
| `REBAR-SCHEDULE` | Partial from structural PDFs/BOQ chunks; user image is stronger | Need bar bending schedule contract explicitly. |
| `STR-CALC` | Strong structural calculation PDF | Use criteria/load/member calculation sections. |
| `PUMP-CALC` | Electrical chunk set has pump/fire-pump sizing; sanitary pump needs SCAFFOLD rules | Use method reference, adapt to residential sanitary. |
| `BOQ-*` | Strong BOQ workbook references | Use summary and discipline breakdown structure; require source/catalog trace. |
| `AUTOLISP` | No direct layout/calculation reference | Treat as helper script contract, not template-driven document. |

## Important Reality Check

Do not say "GSD said" unless a real GSD workflow was run. This phase was opened as a manual planning artifact because no callable `gsd:*` tool is available in this Codex environment.

## Current Code Surfaces

Likely implementation surfaces:

| Concern | Code Surface |
|---|---|
| Export registry and source mapping | `src/backend/app/services/exports.py` |
| Owner Summary PDF | `src/backend/app/services/generators/owner_summary_generator.py` |
| Floor Plan PDF | `src/backend/app/services/generators/floor_plan_pdf_generator.py` |
| SLD PDF | `src/backend/app/services/generators/sld_generator.py` |
| Pipe Layout PDF | `src/backend/app/services/generators/pipe_layout_generator.py` |
| Schedule XLSX | `src/backend/app/services/generators/schedule_generator.py` or equivalent schedule generator surface |
| BOQ XLSX | `src/backend/app/services/generators/boq_generator.py` |
| AutoLISP | `src/backend/app/services/generators/autolisp_generator.py` |
| Document Center | `src/frontend/src/components/DocumentsPage.tsx` |
| Document catalog | `src/frontend/src/components/documentsCatalog.ts` |
| Preview modal | `src/frontend/src/components/DocumentPreviewModal.tsx` |
| Live file-open tests | `scratch/test_live_file_open_artifacts.py` |
| Live E2E | `src/frontend/e2e/live-integration.spec.ts` |
| Golden guards | `src/backend/tests/golden/test_live_acceptance_test_contracts.py` |

## Current Known Test Gap

Existing post-deploy tests have improved, but they still cannot be trusted as final document quality proof until they verify:

- readable preview, not just download success
- document-specific content depth, not just parser success
- cross-document value equality
- source IDs/ledger consistency
- UI path and backend export path use the same export id
- every canonical document exposed in UI after real brief/design/generate flow

## Manual QA Issue Summary

1. Owner Summary format is not a proper report.
2. Floor Plan PDF text is too small and title-block text floats/overflows.
3. SLD is not a true single-line diagram.
4. Load Schedule lacks real panel schedule content and phase structure.
5. Sanitary Pipe Layout is hard to read and lacks useful pipe/riser/slope detail.
6. Rebar Schedule lacks bar-bending detail.
7. Structural Calculation and Pump Calculation can be compact but must be complete.
8. All BOQ outputs are too shallow, incomplete, and not source/catalog consistent.
9. File expiry/stale behavior is confusing and should not be added casually.
10. There is no clear one-house deliverable tying all documents together.

## Root Cause Hypothesis

The product has generators, not a document-quality system.

The missing core is:

```text
canonical house source
  -> normalized source ledger
  -> per-document generation views
  -> export metadata and manifest
  -> preview inspection
  -> parser/domain/cross-doc/live evidence
```

Without that ledger, each generator can pass locally while producing inconsistent or shallow outputs.

## Phase 27 Success Definition

Phase 27 is successful only when:

- The contract registry says exactly what each current doc must prove.
- The source ledger or equivalent trace exists for the required cross-doc joins.
- The worst manual QA items have product fixes, not test-only changes.
- Live E2E proves the user journey from brief to documents.
- Live file-open/domain tests prove actual deployed artifacts.
- The UI can inspect/read the artifact, not just download it.
- No fake green: missing details, zero prices, unsupported docs, or placeholder drawings fail or are honestly marked non-current.
