# Phase 23.7 — Accepted NEEDS_EVIDENCE Registry

**Date:** 2026-05-27
**Author:** Cipher
**Scope:** These items are ACCEPTED as honest exceptions. They are NOT converted to PASS.

---

## Accepted Items

| # | Requirement ID | Summary | Gap Reason | Owner | Expires | Rationale |
|---|---------------|---------|------------|-------|---------|-----------|
| 1 | DOD-21-DOCS | SCAFFOLD MVP supports 4 disciplines, 21 documents | 4 new docs (A6, A7, C4, X3) registered but generators not yet implemented | Phase 24+ | 2026-06-10 | Generator implementation is Phase 24+ scope; catalog registration and test scaffolding exist |
| 2 | DOD-A6-SECTION | Building Sections PDF (2 section views, levels, walls) | A6 generator not implemented | Phase 24+ | 2026-06-10 | Vertical cut algorithm required; non-blocking for current acceptance |
| 3 | DOD-A7-ROOF | Roof Plan PDF (slope, eaves, drainage, solar) | A7 generator not implemented | Phase 24+ | 2026-06-10 | Top floor outline overhang logic required; non-blocking |
| 4 | DOD-C4-FOUNDATION | Foundation Plan PDF (footing, grade beams, soil) | C4 generator not implemented | Phase 24+ | 2026-06-10 | Footing scheduling + load capacity calc required; non-blocking |
| 5 | DOD-X3-SITE | Site Plan PDF (boundaries, setbacks, FAR) | X3 generator not implemented | Phase 24+ | 2026-06-10 | Lot boundary offset setback logic required; non-blocking |

## Rules

1. These items remain `NEEDS_EVIDENCE` — never converted to PASS without generator implementation + live evidence.
2. Each item has an expiry date. If not resolved by expiry, it must be renewed with updated rationale or escalated.
3. Phase 24 implementation of these generators will close the corresponding items.
4. The `source-data` LOD 300 requirement is also tied to these generators — cannot claim LOD 300 for A6/A7/C4/X3 until generators produce real output.

## Evidence That IS Present (Phase 23.7)

- All 17 existing generators produce verified output (post-deploy-live-file-open PASS)
- Visual Live Gate: 6 tests, 0 skipped, 0 failures
- Live E2E: 2 tests, real RAG citations, no mojibake
- Account isolation: negative controls PASS
- Console 401 filter: response-based accounting with budget, verified on production
- Pre-checkout workspace cleanup: Docker-assisted (host) + direct (container), verified on production
