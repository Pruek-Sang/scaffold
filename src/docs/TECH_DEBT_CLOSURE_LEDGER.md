# TECH DEBT CLOSURE LEDGER

> **Single source of truth** for all pending tech debt in SCAFFOLD.
> Updated: 2026-05-25 | Owner: Cipher | Status: Wave A (Audit Complete)

## Classification

| Status | Meaning |
|---|---|
| `PRODUCT_MISSING` | Feature/generator not implemented |
| `DATA_MISSING` | Generator exists but source data not produced |
| `FORMAT_GAP` | Output exists but format/unit/label doesn't match spec |
| `CONFIG_MISSING` | Config/registry entry needed |
| `EVIDENCE_MISSING` | Code+test exist but no post-deploy proof yet |
| `CLOSED` | Debt resolved with evidence |
| `FUTURE_ACCEPTED` | Deferred with rationale + unblock condition |

---

## CI Blockers — 18 Semantic Test Failures (commit `bfd5311`)

### DXF Generator — 6 items

| # | Doc Code | Test | Root Cause | Status | Fix |
|---|---|---|---|---|---|
| D1 | FLR-PLAN-DXF | `test_no_unknown_layers` | ezdxf auto-creates `Defpoints` layer | `FORMAT_GAP` | Add `Defpoints` to test whitelist (auto-generated, not from our code) |
| D2 | FLR-PLAN-DXF | `test_room_text_labels_present` | Labels are "BEDROOM 1", "LIVING ROOM" but test checks for "BEDROOM", "LIVING" substrings — actually should work | `EVIDENCE_MISSING` | Verify label matching logic — test uses `any()` with substring |
| D3 | FLR-PLAN-DXF | `test_dimensions_present` | No DIMENSION entities on A-DIMS layer | `PRODUCT_MISSING` | Implement dimension line generation in DXF generator |
| D4 | FLR-PLAN-DXF | `test_door_entities_on_a_door` | No door entities on A-DOOR layer | `PRODUCT_MISSING` | Implement door block insertion |
| D5 | FLR-PLAN-DXF | `test_window_entities_on_a_window` | No window entities on A-WINDOW layer | `PRODUCT_MISSING` | Implement window block insertion |
| D6 | FLR-PLAN-DXF | `test_block_library_has_door_and_window` | No door/window block definitions | `PRODUCT_MISSING` | Create block definitions for door/window symbols |

### PDF Generators — 4 items

| # | Doc Code | Test | Root Cause | Status | Fix |
|---|---|---|---|---|---|
| P1 | STR-CALC | `test_c1_concrete_grade` | No concrete grade (KSC/MPA) in structural calc PDF | `DATA_MISSING` | Add concrete grade from spec_json to STR-CALC output |
| P2 | STR-CALC | `test_c1_seismic_zone` | No seismic keywords in structural calc PDF | `DATA_MISSING` | Add seismic zone from spec_json to STR-CALC output |
| P3 | SLD | `test_e1_grounding_mentioned` | No grounding system mention (TN-C-S/TN-S/GROUNDING) in SLD PDF | `DATA_MISSING` | Add grounding system label to SLD generator |
| P4 | PIPE-LAYOUT | `test_s1_pipe_diameter` | No pipe diameter pattern (mm/DN/inch) in pipe layout PDF | `DATA_MISSING` | Add pipe diameter table/labels to pipe layout generator |

### PDF — Cross Document — 3 items

| # | Doc Code | Test | Root Cause | Status | Fix |
|---|---|---|---|---|---|
| X1 | OWNER-SUMMARY | `test_x1_reflects_brief` | Orientation "north" not in X1 PDF | `DATA_MISSING` | Add site orientation to OWNER-SUMMARY output |
| X2 | ValidationReportGenerator | `test_x2_rule_outcomes` | Generator exists (`validation_report_generator.py`, doc_code "X2") — previously marked PRODUCT_MISSING in error | `EXISTS` | Verify semantic test coverage; update generator registry |
| X3 | *(missing)* | `test_x2_standards_cited` | Same — X2 doesn't exist | `PRODUCT_MISSING` | Same as X2 |

### XLSX Generators — 2 items

| # | Doc Code | Test | Root Cause | Status | Fix |
|---|---|---|---|---|---|
| S1 | LOAD-SCHEDULE | `test_e2_wire_size_with_unit` | Wire size "1.5" but test expects "1.5 mm²" | `FORMAT_GAP` | Append " mm²" unit to wire size column |
| S2 | BOQ-ARCH | `test_a5_quantities_non_zero` | 2 zero/negative quantity values in BOQ | `DATA_MISSING` | Floor quantity calculation to minimum 1 or fix source data |

### ZIP Packages — 2 items

| # | Area | Test | Root Cause | Status | Fix |
|---|---|---|---|---|---|
| Z1 | Packages | `test_zip_opens[contractor]` | Project Owner gets 403 on contractor package | `CONFIG_MISSING` | Add "Project Owner" to contractor package allowlist |
| Z2 | Packages | `test_manifest_has_lineage` | design_run_id not found in ZIP content bytes | `EVIDENCE_MISSING` | Ensure manifest.json embeds design_run_id and it appears in ZIP |

### Calculator — 1 item

| # | Area | Root Cause | Status | Fix |
|---|---|---|---|---|
| C1 | HVAC | `dining_room` not in HVAC_BTU_PER_M2 | `CONFIG_MISSING` | Add `dining_room: 650.0` to HVAC_BTU_PER_M2 |

---

## Wave Plan (Priority Order)

### Wave B — RAG Semantic Search Activation
1. Inject `GOOGLE_API_KEY` from GCP Secret Manager → scaffold-rag env
2. Ingest with `embedding_mode=google`
3. Verify `bim.rag_chunks.embedding IS NOT NULL`
4. Post-deploy test: `/rag/search` returns vector mode with citations
5. Add DeepSeek as LLM brain for answer generation

### Wave C — CI Unblock (18 test fixes)
**Quick wins (config/format — can ship immediately):**
- C1: Add `dining_room` to HVAC_BTU_PER_M2
- Z1: Add "Project Owner" to contractor allowlist
- S1: Append " mm²" to wire size in load schedule
- D1: Whitelist `Defpoints` in test (ezdxf auto-generated)
- X1: Add orientation to OWNER-SUMMARY

**Product gaps (need implementation):**
- D3-D6: DXF doors/windows/dimensions/blocks
- P1-P2: STR-CALC concrete grade + seismic zone
- P3: SLD grounding label
- P4: Pipe layout pipe diameters
- X2: Create ValidationReportGenerator (doc code X2)

**Evidence gaps (verify after product fixes):**
- D2: Room text label matching
- S2: BOQ zero quantities
- Z2: ZIP manifest lineage

### Wave D — Frontend Integration Gaps
- PropertyField editable by role
- PreviewPanel connected to /brief
- Playwright post-deploy proof

### Wave E — Infra / Secret / Canary Hardening
- Service-to-service auth (google-id-token) post-deploy proof
- Secret Manager naming consistency
- Canary/Rollback test integrity

### Wave F — Full Tech Debt Closure Gate
- All items CLOSED or FUTURE_ACCEPTED
- No CURRENT_BLOCKER remaining
- Phase 24 GO signal

---

## Document Code Registry (Current vs Required)

| Code | Generator | Format | Status |
|---|---|---|---|
| BOQ-ARCH | BOQGenerator (arch) | xlsx | EXISTS — needs quantity fix (S2) |
| BOQ-ELEC | BOQGenerator (elec) | xlsx | EXISTS |
| BOQ-SAN | BOQGenerator (san) | xlsx | EXISTS |
| BOQ-CONC | BOQGenerator (conc) | xlsx | EXISTS |
| BOQ-DW | BOQGenerator (dw) | xlsx | EXISTS |
| LOAD-SCHEDULE | ScheduleGenerator | xlsx | EXISTS — needs mm² format (S1) |
| FIXTURE-SCHEDULE | ScheduleGenerator | xlsx | EXISTS |
| REBAR-SCHEDULE | ScheduleGenerator | xlsx | EXISTS |
| OWNER-SUMMARY | OwnerSummaryGenerator | pdf | EXISTS — needs orientation (X1) |
| STR-CALC | StructuralCalcGenerator | pdf | EXISTS — needs concrete/seismic (P1-P2) |
| PUMP-CALC | PumpCalcGenerator | pdf | EXISTS |
| SLD | SLDGenerator | pdf | EXISTS — needs grounding (P3) |
| FLR-PLAN-PDF | FloorPlanPDFGenerator | pdf | EXISTS |
| FLR-PLAN-DXF | DXFGenerator | dxf | EXISTS — needs doors/windows/dims (D3-D6) |
| PIPE-LAYOUT | PipeLayoutGenerator | pdf | EXISTS — needs pipe diameter (P4) |
| AUTOLISP | AutoLISPGenerator | txt | EXISTS |
| A6 | SectionGenerator | pdf | EXISTS |
| A7 | RoofPlanGenerator | pdf | EXISTS |
| C4 | FoundationPlanGenerator | pdf | EXISTS |
| X3 | SitePlanGenerator | pdf | EXISTS |
| **X2** | **ValidationReportGenerator** | **pdf** | **EXISTS** (was incorrectly marked PRODUCT_MISSING) |

---

## Rules (from นายท่าน)

1. If DB has no source data → do NOT generate document by guessing
2. If preview → label `preview_only`
3. Construction-grade PASS requires source data + post-deploy artifact parse
4. Close debt in pipeline order: source data → product logic → generator → semantic test → post-deploy proof → review packet
5. No `CURRENT_BLOCKER` = Phase 24 GO

---

*Ledger version: 1.0 — Created by Cipher — 2026-05-25*
