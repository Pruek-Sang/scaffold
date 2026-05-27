# SPEC — Phase 23.7: Visual Live Gate + Live Acceptance Fixes + LOD Compliance

**Phase:** 23.7
**Status:** ✅ ACCEPTED (2026-05-27)
**Author:** Cipher
**Date:** 2026-05-26
**Priority:** P0 — blocks Phase 24
**Acceptance Evidence:**
  - CI Required `26502495796`: success
  - CD Deploy `26503039697`: success (17/17 jobs)
  - Live Smoke Fast `26504313213`: success
  - All post-deploy gates: catalog-guard ✅, live-file-open ✅, live-e2e ✅, smoke ✅, live-visual ✅, live-gate ✅
  - Visual JUnit: 6 tests, 0 skipped, 0 failures
  - Accepted NEEDS_EVIDENCE items recorded honestly (A6/A7/X3/source-data LOD 300)

---

## 1. Scope

### In Scope

| ID | Requirement | Level |
|----|-------------|-------|
| R1 | `post-deploy-live-visual` CD job exists and passes | MUST |
| R2 | Visual gate runs on 3 viewports: visual-desktop (1440×900), visual-tablet (768×1024), visual-mobile (390×844) | MUST |
| R3 | `live-visual.spec.ts` fails on console errors, page errors, horizontal overflow, blank canvas | MUST |
| R4 | JUnit no-skip guard (`assert_playwright_junit_no_skips.js`) passes — zero skipped tests | MUST |
| R5 | `post-deploy-live-gate.needs` includes `post-deploy-live-visual` and enforces its result | MUST |
| R6 | Existing `post-deploy-live-e2e` still passes unchanged | MUST |
| R7 | `post-deploy-live-e2e` OWNER-SUMMARY PDF mojibake fixed — Thai text renders correctly with Sarabun | MUST |
| R8 | All PDF generators use `get_pdf_font_name()` — no hardcoded Helvetica/Courier | MUST |
| R9 | `post-deploy-live-file-open` passes — every doc has required domain terms | MUST |
| R10 | RAG citations non-empty in live brief turns (already PASS, preserve) | MUST |
| R11 | LOD audit matrix complete with honest statuses per document | MUST |
| R12 | `ProjectSpec.lod_level` and `spec_json.lod_level` synchronized | MUST |
| R13 | Review packet per `REVIEW_PACKET_CONTRACT.md` | MUST |
| R14 | GPT reviewer + Claude Opus advisor consulted before execute | MUST |
| R15 | Visual Live Gate is blocking in Phase 23.7: no advisory mode, no `continue-on-error`, and final gate enforces `post-deploy-live-visual` | MUST |
| R16 | Every LOD 200/300 claim maps `matrix -> source data -> code -> semantic/parser test -> live proof`; otherwise status is `NEEDS_DATA`, `NEEDS_IMPLEMENTATION`, or `LOD_200_ONLY` | MUST |
| R17 | Existing post-deploy assertions are not weakened; any acceptance test edit must quote the governing contract line and prove the old assertion was wrong | MUST |
| R18 | Phase 23.7 covers the full Phase A-E acceptance prompt: self-audit, RCA, Visual Live Gate, real live-failure fixes, LOD/Brief compatibility, reviewer discussion, and Phase 24 go/no-go | MUST |
| R19 | GPT reviewer and Claude Opus advisor outputs are captured in a discussion packet before implementation; missing reviewer tooling is `BLOCKED_WITH_REASON`, not silent approval | MUST |

### Out of Scope

- Pixel-perfect screenshot baseline comparison (future visual regression suite)
- New document generators beyond A2/E3/E4/X2/E2 (already done in Phase 23.6)
- Phase 24 async exporter worker

---

## 2. Current State Evidence (from latest CD run 26451426366, commit 965853a)

| Job | Result | Evidence |
|-----|--------|----------|
| post-deploy-smoke | ✅ PASS | `test_brief_turn_citations_and_mapping_depth PASSED` |
| post-deploy-catalog-guard | ✅ PASS | All generators registered, no stale JUSTIFIED_GAPS |
| post-deploy-live-e2e | ❌ FAIL | `OWNER-SUMMARY PDF must not contain double-encoded UTF-8 mojibake` at `live-integration.spec.ts:526` |
| post-deploy-live-file-open | ❌ FAIL | 11 failures — missing domain terms (bedroom, tbc, capacity, mccb, soil, command, FFL, ridge, F1, lot, A3) |
| post-deploy-live-visual | ❌ MISSING | Job does not exist in CI/CD |

---

## 3. RCA Summary (Phase B — detailed table in PLAN.md)

### RCA-1: post-deploy-live-e2e — Mojibake in OWNER-SUMMARY PDF

| Field | Value |
|-------|-------|
| Symptom | `OWNER-SUMMARY PDF must not contain double-encoded UTF-8 mojibake` |
| Root cause layer | Generator output — owner summary generator produces Thai text that gets double-encoded when PDF font is Sarabun (recently switched from Helvetica) |
| Suspected files | `src/backend/app/services/generators/owner_summary_generator.py` |
| Fix plan | Inspect generator's Thai text encoding path, ensure Sarabun font registered before Thai content drawn, verify no double-encoding in PDF bytes |
| Verification | Post-deploy live-e2e run passes mojibake check |

### RCA-2: post-deploy-live-file-open — Missing domain terms

| Field | Value |
|-------|-------|
| Symptom | 11 documents fail domain term checks |
| Root cause layer | Generator content — generators draw schematic/watermark content but lack real project-specific data terms (bedroom, FFL, ridge, etc.) |
| Suspected files | All 11 generators + `document_semantic_expectations.py` + geometry materializer |
| Fix plan | Each generator must include domain-specific text from spec_json/geometry_data in its PDF output; if data missing, mark NEEDS_DATA not fake it |
| Verification | Post-deploy file-open tests parse PDF bytes and find terms |

### RCA-3: post-deploy-live-visual — Job missing

| Field | Value |
|-------|-------|
| Symptom | No `post-deploy-live-visual` job in ci-cd.yml |
| Root cause layer | Not yet implemented — SCAFFOLD_VISUAL_LIVE_GATE.md contract exists but code missing |
| Fix plan | Implement per contract §4-8 |
| Verification | CD run includes visual job, 3 viewports pass |

---

## 4. Acceptance Criteria (UAT)

Phase 23.7 is accepted ONLY when ALL of these are true:

| # | Criterion | Evidence |
|---|-----------|----------|
| U1 | `post-deploy-live-visual` exists and runs after deploy | CD job log |
| U2 | Visual gate passes on all 3 viewports | JUnit XML + screenshots |
| U3 | Zero skipped tests in visual gate | `assert_playwright_junit_no_skips.js` exit 0 |
| U4 | `post-deploy-live-e2e` passes — no mojibake | CD job log |
| U5 | `post-deploy-live-file-open` passes — all domain terms present | CD job log |
| U6 | `post-deploy-smoke` still passes | CD job log |
| U7 | `post-deploy-catalog-guard` still passes | CD job log |
| U8 | LOD matrix produced with honest statuses | SPEC deliverable |
| U9 | No hardcoded Helvetica/Courier in generators | `rg` verification |
| U10 | Review packet produced | REVIEW_PACKET.md |
| U11 | `post-deploy-live-gate` depends on and fails for non-success `post-deploy-live-visual` | CD job log + workflow lines |
| U12 | LOD matrix includes proof chain for each PASS claim: source data, implementation, semantic/parser test, live proof | LOD_AUDIT_MATRIX.md + evidence packet |
| U13 | Existing post-deploy tests are not skipped, downgraded, or softened | `git diff` + reviewer trace |
| U14 | Phase A-E scope mapping is present and every row has PASS/FAIL/NEEDS_EVIDENCE/NEEDS_IMPLEMENTATION/BLOCKED_WITH_REASON | `23-7-DISCUSSION_REVIEW_GATE.md` + review packet |
| U15 | Phase 24 remains blocked until `post-deploy-smoke`, `post-deploy-catalog-guard`, `post-deploy-live-e2e`, `post-deploy-live-file-open`, and `post-deploy-live-visual` are all green from real evidence | CD run log + final gate evidence |

---

## 5. Constraints

- No mock, no fake, no bypass, no lowering test/spec
- 200 OK is not acceptance
- Fix production code/data path over tests
- Any test assertion change must quote the contract line that allows it
- Do not revert unrelated user changes
- `SCAFFOLD_VISUAL_LIVE_GATE.md` is the authority for visual acceptance. If this phase plan conflicts with it, the visual gate contract wins.
- Do not add `continue-on-error: true` to `post-deploy-live-visual`; a flaky visual gate is `FAIL` or `NEEDS_EVIDENCE`, not advisory PASS.
- Do not claim LOD 300 from labels, hidden text, placeholder terms, or schematic drawings without real source data and parser/live evidence.
- Do not compress Phase 23.7 into a visual-only task. The whole user acceptance prompt is in scope until each Phase A-E requirement is proven or explicitly marked with a blocking status.
- GPT/Claude/GLM reviewer outputs must be stored or summarized with exact command/tool status before Cipher delegates implementation.

---

## 6. Dependencies

- Phase 23.5 evidence foundation (test fixtures, semantic split)
- Phase 23.6 generator implementation (A2/E3/E4/X2/E2 generators in DOCUMENT_GENERATORS)
- Self-hosted GitHub Actions runner operational
- Cloud Run services deployed and accessible

---

## 7. Deliverables

1. `src/frontend/playwright.config.ts` — visual-desktop/tablet/mobile projects added
2. `src/frontend/e2e/live-visual.spec.ts` — visual gate spec
3. `scratch/governance/assert_playwright_junit_no_skips.js` — skip guard
4. `.github/workflows/ci-cd.yml` — post-deploy-live-visual job + gate update
5. Generator fixes — content/domain terms for all 11 failing documents
6. Mojibake fix — owner summary PDF Thai text encoding
7. LOD audit matrix
8. Review packet
9. `23-7-DISCUSSION_REVIEW_GATE.md` — reviewer discussion prompts, outputs, decision matrix, and unresolved blockers
