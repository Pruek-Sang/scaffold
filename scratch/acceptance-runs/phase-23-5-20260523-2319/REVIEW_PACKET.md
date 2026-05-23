# Phase 23.5 Review Packet

**Run:** phase-23-5-20260523-2319
**Branch:** feature/phase-23.5-geometry-pipeline-hardening
**PR:** https://github.com/Pruek-Sang/scaffold/pull/49
**Date:** 2026-05-23T23:19:00Z
**Authority:** Cipher (autonomous execution)

---

## Scenario: Phase 23.5 Test Hardening + TD-016 Bug Fix

### Changed Files
- `src/backend/pytest.ini` — 8 custom markers + --ignore addopts
- `src/backend/tests/conftest.py` — .env auto-load from repo root
- `src/backend/tests/semantic/test_phase_23_6_contracts.py` — 9 future-contract tests
- `src/backend/tests/semantic/test_generator_content_depth.py` — content depth for 5 generators
- `src/backend/tests/semantic/test_negative_controls.py` — 25 negative controls
- `.planning/phases/23-5-production-test-hardening/23-5-PLAN-v5.md` — plan v5 (ChatGPT PASS)

### Requirements

| ID | Level | Status | Evidence | Gap |
|----|-------|--------|----------|-----|
| R1 | MUST | PASS | Wave 0: 21 tests pass (foundation + catalog guard) | none |
| R2 | MUST | PASS | Wave 1: CI test-backend PASS, lint PASS, integration PASS, live-regression PASS | none |
| R3 | MUST | PASS | Wave 3: 25 negative controls pass | none |
| R4 | MUST | NEEDS_EVIDENCE | Wave 2: Content depth tests for 5 generators require Neon DB design_run | CI must run semantic tests with DB |
| R5 | MUST | PASS | Wave 4: Evidence packet produced at scratch/acceptance-runs/phase-23-5-20260523-2319/ | none |

### Verification Commands

```powershell
# Wave 0 + 3 (CPU-only)
py -3 -m pytest tests/foundation tests/semantic/test_v1_1_catalog_guard.py tests/semantic/test_negative_controls.py -q

# Wave 2 (DB-dependent — CI only)
py -3 -m pytest tests/semantic/test_generator_content_depth.py -q

# CI check
gh pr checks 49
```

### Lineage

```json
{
  "project_id": "phase-23.5-test-hardening",
  "spec_id": "PLAN-v5",
  "spec_version": 5,
  "audit_tag": "SCAFFOLD-RUN:PHASE-23-5:v5:run-ci-26337332530",
  "complete": true
}
```

### Risks
- document-semantic-gate CI job fails due to git auth on self-hosted runner — runner infra issue, not code
- 6 content depth tests are NEEDS_EVIDENCE until CI runs semantic test suite with Neon DB

### Unverified Items
- STR-CALC content depth (needs CI)
- SLD content depth (needs CI)
- AUTOLISP content depth (needs CI)
- PIPE-LAYOUT content depth (needs CI)
- PUMP-CALC content depth (needs CI)
- All 16 codes produce content (needs CI)

---

**Verdict: PASS_WITH_NEEDS_EVIDENCE**
**Phase 24 Go/No-Go: CONDITIONAL_GO — CI must resolve 6 NEEDS_EVIDENCE items**
