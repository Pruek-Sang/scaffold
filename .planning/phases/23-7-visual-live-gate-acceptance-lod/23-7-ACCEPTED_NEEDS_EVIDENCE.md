# Phase 23.7 — Accepted NEEDS_EVIDENCE Registry

**Date:** 2026-05-27
**Author:** Cipher
**Scope:** These items are ACCEPTED as honest exceptions. They are NOT converted to PASS.

---

## Accepted Items

> **Total: 8 items** — matching CD gate log `accepted_needs=8` and
> `_ACCEPTED_NEEDS_EVIDENCE_METADATA` in `scratch/test_live_file_open_artifacts.py`.

| # | Code / ID | Summary | Gap Reason | Owner | Expires |
|---|-----------|---------|------------|-------|---------|
| 1 | `mapping.floor_count` | Brief parsing does not extract floor_count reliably from all brief formats | LLM extraction gap | AI-team | 2026-06-10 |
| 2 | `A6` | Building Sections PDF not generated | No wall/section source data in DB yet | backend-team | 2026-06-10 |
| 3 | `A7` | Roof Plan PDF not generated | No roof source data in DB yet | backend-team | 2026-06-10 |
| 4 | `X3` | Site Plan PDF not generated | No site boundary source data in DB yet | backend-team | 2026-06-10 |
| 5 | `owner.zip` | Owner ZIP package missing manifest.json | ZIP builder does not generate manifest.json | backend-team | 2026-06-10 |
| 6 | `owner.zip/cover.pdf` | Cover PDF not yet generated | ZIP builder does not generate cover.pdf | backend-team | 2026-06-10 |
| 7 | `engineer.zip` | Engineer ZIP not downloadable | Seed account lacks engineer role | backend-team | 2026-06-10 |
| 8 | `contractor.zip` | Contractor ZIP not downloadable | Contractor package locked pending discipline sign-off | backend-team | 2026-06-10 |

### Full metadata (per `_ACCEPTED_NEEDS_EVIDENCE_METADATA`)

| Code | rationale | unblock |
|------|-----------|---------|
| `mapping.floor_count` | LLM extraction gap | Improve brief extraction prompt for floor_count |
| `A6` | No wall/section source data in DB yet | Populate wall layers/thickness in spec mapping |
| `A7` | No roof source data in DB yet | Populate roof type/slope/material in spec mapping |
| `X3` | No site boundary source data in DB yet | Populate lot boundary/setback data in spec mapping |
| `owner.zip` | ZIP package missing manifest.json | Implement manifest.json generation in ZIP builder |
| `owner.zip/cover.pdf` | cover.pdf not yet generated | Implement cover.pdf generation in ZIP builder |
| `engineer.zip` | Seed account lacks engineer role | Create engineer seed account or audience-based role assignment |
| `contractor.zip` | Contractor package locked pending discipline sign-off | Implement contractor audience filter and seed contractor account |

## Rules

1. These items remain `NEEDS_EVIDENCE` — never converted to PASS without implementation + live evidence.
2. Each item has an expiry date (`2026-06-10`). If not resolved by expiry, it must be renewed with updated rationale or escalated.
3. Source of truth: `_ACCEPTED_NEEDS_EVIDENCE_METADATA` in `scratch/test_live_file_open_artifacts.py` — this document mirrors it.
4. CD gate log must show `accepted_needs=8` and `unaccepted_needs=0` for Phase 23.7 acceptance.
5. Phase 24+ implementation will close the corresponding items.

## Evidence That IS Present (Phase 23.7)

- All 17 existing generators produce verified output (post-deploy-live-file-open PASS)
- Visual Live Gate: 6 tests, 0 skipped, 0 failures
- Live E2E: 2 tests, real RAG citations, no mojibake
- Account isolation: negative controls PASS
- Console 401 filter: response-based accounting with budget, verified on production
- Pre-checkout workspace cleanup: Docker-assisted (host) + direct (container), verified on production
