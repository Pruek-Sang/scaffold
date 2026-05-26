# SPEC — Phase 23.7: Visual Live Gate + Live Acceptance Fixes + LOD Compliance

**Phase:** 23.7
**Status:** SPEC (pending discuss-phase)
**Author:** Cipher
**Date:** 2026-05-26
**Priority:** P0 — blocks Phase 24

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

---

## 5. Constraints

- No mock, no fake, no bypass, no lowering test/spec
- 200 OK is not acceptance
- Fix production code/data path over tests
- Any test assertion change must quote the contract line that allows it
- Do not revert unrelated user changes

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
