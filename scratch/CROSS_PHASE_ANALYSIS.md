# Cross-Phase Analysis — Phase 8 Wave 4 → 8B + Tech Debt Closure

> **Document Type:** GSD Research  
> **Audience:** Cipher + นายท่าน  
> **Status:** Pre-execution analysis  
> **Date:** 2026-05-05  
> **Method:** Manual GSD Procedure (AGENTS.md) — synthesizing existing research + current state  

---

## 1. Current State Assessment

| Layer | Status | Blockers |
|-------|:---:|---------|
| Backend code | ✅ Deployed (Cloud Run) | — |
| CI/CD | 🟢 GREEN (276 pass, 6 skip, 31 xfail) | Branch protection needs update |
| XFail debt | 📋 40 markers + 6 skips | TD-005 through TD-009 |
| Phase 8 Wave 1-3 | ✅ Deployed | — |
| Phase 8 Wave 4 | ⏳ Pending | Needs test files |
| Phase 8 Wave 5 | ⏳ Pending | Needs N+1 audit script + CI drift check |
| Phase 8B | ⏳ Pending | Needs migration + services + routes |
| Frontend | ⏭️ Phase 10+ | No code exists |

---

## 2. Recommended Approach: Fix Tech Debt → Phase 8 Wave 4 → Wave 5 → 8B

### Rationale

```
Fix cheap TD first (2-3 hrs) → reduce xfail count → tighten budget
    ↓
Phase 8 Wave 4 (4-6 hrs) → integration tests add value immediately
    ↓
Phase 8 Wave 5 (2-3 hrs) → N+1 audit + CI drift → production confidence
    ↓
Phase 8B (1-2 days) → new features, requires clean baseline
```

**Why fix TD first:**
- XF-AUTH-STATE (12 tests) blocks auth regression detection
- Fixing auth fixtures = same work as writing Wave 4 auth tests
- XF-LEGACY reclassification costs almost nothing
- Cleaner baseline before adding NEW tests (Wave 4)

### Alternative: Skip TD, Go Directly to Wave 4

| | Fix TD First | Skip to Wave 4 |
|---|:---:|:---:|
| Time to Wave 4 start | +2-3 hrs | 0 |
| XFail count after | ~25-30 | 40 |
| New tests written | Against clean baseline | Against noisy baseline |
| Auth confidence | ✅ Fixed | ⚠️ Still xfailed |
| Risk | None | xfail count silently grows |

**Recommendation: Fix TD first.** 2-3 hours of debt payment unlocks cleaner Phase 8 execution.

---

## 3. Phase 8 Wave 4 — Integration Tests

### What to Build

| Test File | Tests | Covers |
|-----------|:---:|--------|
| `test_filtering.py` | 5-7 | Filter catalog by kind/discipline/is_active, filter projects by name/code |
| `test_sorting.py` | 5-7 | Sort catalog by code/name asc/desc, sort projects by name/created_at |
| `test_error_codes.py` | 8-10 | 404 E404001, 409 E409001, 422 E422001, 500 E500001 across resources |

### Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `src/backend/tests/api/test_filtering.py` | NEW | Filter endpoint behavior |
| `src/backend/tests/api/test_sorting.py` | NEW | Sort endpoint behavior |
| `src/backend/tests/api/test_error_codes.py` | NEW | Structured error response validation |

### Dependencies

- Phase 8 Wave 1-3 ✅ (error codes, filter/sort schemas, OpenAPI)
- CI GREEN ✅ (backend-test-gate running)
- Seed data in CI ✅ (roles + catalog)
- Auth in CI ⚠️ (XF-AUTH-STATE not yet fixed — see TD-007)

### Effort: 4-6 hours

---

## 4. Phase 8 Wave 5 — Harden

### What to Build

| Deliverable | Description |
|-------------|-------------|
| N+1 query audit | Script that runs `EXPLAIN ANALYZE` on list endpoints, flags sequential scans |
| CI drift check | Compare runtime `app.openapi()` against frozen `scaffold-v1.0.0.json` — fail if mismatch |
| Trivy exit-code fix | Already done (ci-required.yml: 0→1) |
| SBOM artifact | Add `anchore/sbom-action` to build-push job |

### Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `src/backend/app/cli/audit_n_plus_one.py` | NEW | N+1 query scanner |
| `.github/workflows/ci-cd.yml` | MODIFY | Add OpenAPI drift step + SBOM |
| `scratch/n1_audit_results.txt` | NEW | Baseline audit results |

### Effort: 2-3 hours

---

## 5. Phase 8B — Model Runtime

### What to Build (from 08B-RESEARCH.md)

| Wave | Deliverable | Key Files |
|------|------------|-----------|
| 1 | Migration 009 + EventBus | `009_model_runtime.py`, `app/events/event_bus.py` |
| 2 | Assumption lifecycle | `app/services/assumption_service.py`, `app/api/assumptions.py` |
| 3 | Spec versioning + immutability | `app/services/spec_service.py`, modify `app/api/specs.py` |
| 4 | Engineer-only fields + Sign-off stub | `app/constants/engineer_fields.py`, `app/api/sign_offs.py` |
| 5 | Tests | Integration tests for all new services |

### Files Summary

| Type | Count | Key Files |
|------|:---:|-----------|
| New migration | 1 | `009_model_runtime.py` |
| New services | 3 | `event_bus.py`, `assumption_service.py`, `spec_service.py` |
| New routes | 2 | `assumptions.py`, `sign_offs.py` |
| New schemas | 2 | `assumption.py`, `sign_off.py` |
| New constants | 1 | `engineer_fields.py` |
| Modified routes | 1 | `specs.py` (immutability enforcement) |
| Test files | 3 | `test_assumptions.py`, `test_spec_versioning.py`, `test_sign_offs.py` |
| **Total** | **13 files** | — |

### Effort: 1-2 days

---

## 6. Tech Debt Closure Plan (Within Phase 8B Scope)

### Which TD can be closed during Phase 8 Wave 4 → 8B?

| TD | Code | Count | Can Close? | How | When |
|----|------|:---:|:---:|-----|:---:|
| **TD-005** | XF-POOL-RACE | 0 | ✅ CLOSED | Fix conftest transaction-rollback pattern | Phase 8 Wave 5 |
| **TD-006** | XF-PG-TRIGGER | 4 | 🔶 OPEN | Pin CI PG version to match production | Phase 9 |
| **TD-007** | XF-AUTH-STATE | 0 | 🟡 OPEN | Refactor auth fixtures to seed own state | Phase 8 Wave 4 (ก่อนเขียน tests ใหม่) |
| **TD-008** | XF-LEGACY | 20 | 🟡 OPEN | Reclassify + fix cheap (≤30 min each) | Phase 8 Wave 4-5 |
| **TD-009** | Budget Ratchet | infra | 🟡 OPEN | Add CI xfail count enforcement step | Phase 8 Wave 4 |

### XFail Budget Evolution

| Phase | Start | Fix | End | Notes |
|-------|:---:|:---:|:---:|-------|
| **8W4 start** | 40 | TD-007 (12) + TD-008 reclassify (8) | **20** | Auth fixtures + cheap CRUD fixes |
| **8W5 start** | 20 | TD-005 (4) + remaining TD-008 (6) | **10** | Connection pool fix + more CRUD |
| **8B start** | 10 | XF-PHASE8B (if any) | **5** | New features may add xfails |
| **Phase 9** | 5 | All remaining | **0** | Hard deadline |

### Files to Modify for TD Closure

| TD | Files |
|----|-------|
| TD-007 | `conftest.py` (add auth_user fixture), `test_auth.py` (remove xfail markers), `test_rbac.py` (remove xfail markers) |
| TD-008 | `test_catalog.py` (remove xfail, fix state), same for projects/floors/specs/conversations |
| TD-005 | `conftest.py` (transaction-rollback fixture), `test_totp.py` + `test_session_isolation.py` (remove xfail) |
| TD-006 | `ci-cd.yml` (pin PG version), `test_wave_1_catalog_price.py` (remove xfail) |

---

## 7. Execution Order (7 Steps)

```
Step 1: TD-007 Fix (auth fixtures)                ← 1-2 hrs
    ├── Add auth_user fixture to conftest.py
    ├── Refactor test_auth.py to use new fixture
    └── Remove 12 XF-AUTH-STATE markers

Step 2: TD-008 Reclassify + Fix cheap              ← 1 hr
    ├── Audit XF-LEGACY: which are XF-AUTH-STATE vs XF-POOL-RACE vs real fix?
    ├── Fix ≤30 min items inline
    └── xfail residual with updated codes

Step 3: Phase 8 Wave 4 (Integration Tests)          ← 4-6 hrs
    ├── test_filtering.py (5-7 tests)
    ├── test_sorting.py (5-7 tests)
    └── test_error_codes.py (8-10 tests)

Step 4: TD-009 Fix (Budget Ratchet)                 ← 30 min
    └── Add CI xfail count enforcement step

Step 5: Phase 8 Wave 5 (Harden)                     ← 2-3 hrs
    ├── N+1 audit script
    ├── CI OpenAPI drift check
    └── SBOM artifact

Step 6: TD-005 Fix (Connection Pool)                ← 1-2 hrs
    └── Refactor conftest transaction-rollback

Step 7: Phase 8B (Model Runtime)                    ← 1-2 days
    ├── Wave 1: Migration + EventBus
    ├── Wave 2: Assumption lifecycle
    ├── Wave 3: Spec versioning
    ├── Wave 4: Sign-off stub + Engineer fields
    └── Wave 5: Tests
```

---

## 8. Total Estimates

| Phase | Effort | Cumulative XFail | CI Status |
|-------|:---:|:---:|:---:|
| **Now** | — | 40 | 🟢 GREEN |
| After TD-007 | 1-2 hrs | 28 | 🟢 GREEN |
| After TD-008 | 1 hr | 22 | 🟢 GREEN |
| After Wave 4 | 4-6 hrs | 22 | 🟢 GREEN |
| After TD-009 | 30 min | 22 | 🟢 GREEN (ratchet active) |
| After Wave 5 | 2-3 hrs | 22 | 🟢 GREEN |
| After TD-005 | 1-2 hrs | 18 | 🟢 GREEN |
| After 8B | 1-2 days | 5-18 | 🟢 GREEN |
| **Phase 9 target** | — | **0** | 🟢 GREEN |

---

## 9. Recommendation to นายท่าน

**Option C (Recommended): Fix cheap TD first → Wave 4 → Wave 5 → TD-005 → 8B**

- Pay 3 hours of tech debt NOW → save 6+ hours of debugging later
- Auth fixtures = critical (XF-AUTH-STATE affects security layer)
- Clean baseline for Wave 4 integration tests
- Budget ratchet active from Wave 4 onward
- Zero xfail by Phase 9 (hard deadline from Claude policy)
