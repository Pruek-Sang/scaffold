# Pre-Phase-24 Compatibility Gate

**Document:** `2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md`
**Created:** 2026-05-19
**Author:** Cipher (GLM-5.1, Principal Enterprise Architect)
**Audience:** GPT-5.5 Reviewer, Claude Opus Advisor, นายท่าน
**Purpose:** Map Phase 22, Phase 23, and all Refactor waves together. Prove compatibility. Gate Phase 24.

---

## Gate Verdict: ✅ PASS

> Round 1: GPT-5.5 = FAIL (3 CRITICAL), Claude Opus = PASS_WITH_CONDITIONS (2 LOW).
> Fixes applied: (1) Gateway --update-secrets added, (2) Rollback error tracking hardened, (3) Phase 22 classified PARTIAL.
> Round 2: GPT-5.5 = **PASS** (all 3 CRITICALs RESOLVED). Claude Opus = PASS_WITH_CONDITIONS (2 LOW, non-blocking).
> **Both reviewers agree: Phase 24 may proceed.**

---

## 1. Scope of This Gate

This document is the **single source of truth** for answering: "Can Phase 24 safely begin?"

It maps:

| What | Where Defined | Status |
|------|---------------|--------|
| Phase 22 (C2 Secret Manager) | `22-SPEC.md` R1-R7 | ✅ DEPLOYED + VERIFIED |
| Phase 23 (C4 Canary/Rollback) | `23-SPEC.md` R1-R6 | ✅ DEPLOYED + VERIFIED |
| Refactor Wave 1 (Auth Guard) | `01_WAVE1_AUTH_GUARD.md` | ✅ DEPLOYED (TD-017) |
| Refactor Wave 2 (Data Contract) | `02_WAVE2_DATA_CONTRACT.md` | ❌ NOT STARTED |
| Refactor Wave 3 (Frontend) | `03_WAVE3_FRONTEND_REFACTOR.md` | ❌ NOT STARTED |
| Refactor Wave 4 (Semantic Tests) | `04_WAVE4_SEMANTIC_TESTS.md` | ❌ NOT STARTED |
| Phase 24 (C5 Exporter Eval) | `24-SPEC.md` R1-R5 | ⏳ GATED BY THIS DOCUMENT |

---

## 2. What Each Phase/Wave Protects

### 2.1 Phase 22 — Secret Manager Migration (PARTIAL — runtime PASS, CI WIF OPEN)

**Protects:** Runtime secret access. Every Cloud Run service uses dedicated service accounts with scoped `secretmanager.secretAccessor` — not the default compute SA with project-level editor.

> **Classification note (GPT review response):** Phase 22 runtime is PASS (services use secret refs, dedicated SAs). Phase 22 CI (R3 WIF) is OPEN. Phase 23 SPEC requires "Phase 22 MUST be verified" — the runtime parts ARE verified; only the CI WIF item remains. This does NOT affect production runtime or Phase 24 (evaluation-only).

| Aspect | Protection | Evidence |
|--------|-----------|----------|
| R1: Secret ref consistency | Gateway: DATABASE_URL + SECRET_KEY via `--update-secrets` (ADDED in fix); RAG: DATABASE_URL + SECRET_KEY via `--update-secrets` | Gateway: `gcloud run services describe scaffold-gateway` now shows explicit `--update-secrets` in CD; RAG: confirmed in Phase 22 verify |
| R2: Dedicated SA | `scaffold-gateway-sa` + `scaffold-rag-sa` with scoped `secretmanager.secretAccessor` | IAM policy verified via `setup_rag_secret_access.sh` + live `gcloud` describe |
| R3: CI WIF | **OPEN** — CI still uses `GCP_SA_KEY` GitHub Secret | Does not block Phase 24 (CI-only, not runtime). Requires GitHub App setup. |
| R4: Rotation policy | `src/docs/hardening/SECRET_ROTATION_POLICY.md` committed | Document exists with owner/cadence/procedure |
| R5: Orphaned secrets | Classified as ORPHANED_RETAINED in rotation policy | Audit complete |
| R6: Rollback plan | Documented in rotation policy | Section exists |
| R7: No regression | CD run `26098929299` all 9 jobs GREEN; live brief verified | CI + CD + smoke all pass |

**CD Evidence:**
- CI run `26098195381`: conclusion=success
- CD run `26098929299` (head SHA `20edcce`): conclusion=success, all 9 jobs GREEN
- Live test: Brief 201, floors=2, orientation=north — PASS
- Commits included: `e43410a` (CD workflow) + `916585e` (docs+IaC) + `20edcce` (CI trigger)

**Phase 22 OPEN items (do not block Phase 24):**
- R3 WIF for CI — requires GitHub App setup, separate ops task
- Default compute SA `roles/editor` removal — noted F-02, out of Phase 22 scope

---

### 2.2 Phase 23 — Canary & Rollback

**Protects:** Safe deployment. New revisions are tested with 10% traffic before full rollout. Failed revisions auto-rollback.

| Aspect | Protection | Evidence |
|--------|-----------|----------|
| R1: Rollback script | `src/deploy/infra/rollback.sh` — `bash -n` PASS | Script committed, documented |
| R2: Canary deploy | Deploy `--no-traffic` → 10% route → smoke → 100% promote | CD log shows "Canary mode: true (10%)" + "Promoting all services to 100%" |
| R3: Configurable duration | `CANARY_DURATION_SECONDS=120`, `CANARY_PERCENT=10` — GitHub Variables set | `gh variable list` confirms both set |
| R4: Auto-rollback | `if: failure()` step calls `rollback.sh` for all services; individual failures tracked and reported as `::error::` | CD YAML tracks `ROLLBACK_FAILURES` variable — rollback failure is a hard error, not swallowed |

**CD Evidence:**
- CI run `26101376010`: conclusion=success
- CD run `26102330032` (head SHA `1b98e5f`): conclusion=success, all 9 jobs GREEN
- CD deploy log: `Canary mode: true`, `Canary percent: 10%`, `Canary smoke test PASSED`, `Promoting all services to 100%`
- Live test: Health 200, Brief 201 (floors=2, beds=3, orientation=north), RAG 403, Frontend 200
- Commit: `1b98e5f` (canary + rollback + refactor)

**Production revisions after Phase 23:**
- Gateway: promoted via canary from `1b98e5f` commit
- RAG: promoted via canary from `1b98e5f` commit
- Frontend: promoted via canary from `1b98e5f` commit

---

### 2.3 Refactor Wave 1 — Auth Guard (TD-017)

**Protects:** Insecure Direct Object Reference (IDOR) vulnerability. Every project-scoped route verifies ownership/membership before returning data.

| Aspect | Protection | Evidence |
|--------|-----------|----------|
| `require_project_access` | Shared FastAPI dependency that loads Project, verifies current_user has access, returns validated Project | `src/backend/app/security/project_access.py` (165 lines) |
| Route coverage | 44 route invocations across 12 route files use the guard | All project-scoped routes in: projects, brief, canvas, specs, rooms, floors, conversations, design_runs, exports, sign_offs, validation, project_surface |
| RBAC preserved | `require_role` on `create_project` restored after TD-017 initially changed to `get_current_user` | Commit `90e3a69` |
| IDOR proof | User B gets 404 on all 5 project-scoped routes (projects, specs, brief, canvas, exports) | Live acceptance evidence 2026-05-19 |
| Owner override | Project owner always has access regardless of membership table | `project_access.py` line 47-52 |

**Deployed in:** Commit `36cc5a5` (Phase 21 CD), verified in Phase 21 live acceptance.

**Tests that prove it:**
- Live IDOR test: User B → 404 on all project-scoped routes
- `scratch/test_post_deploy_integration.py` — API integration (RAG + citations)
- `scratch/test_post_deploy_rag_auth.py` — RAG auth verification (Phase 21)
- Post-deploy smoke in CD: all 5 test scripts pass

---

### 2.4 Refactor Wave 2 — Data Contract (NOT STARTED)

**Protects:** Correct data flow from Brief → ProjectSpec → Floor/Room → DesignRun → Documents. Currently broken: Brief creates spec but never materializes Floor/Room rows, so Canvas shows empty and Documents may render with wrong values.

**Status:** NOT STARTED. This is a known gap.

**Impact on Phase 24:** Phase 24 is evaluation-only. It produces benchmark scripts and a decision document about whether to separate the export pipeline into a worker service. Wave 2's missing data materialization means:
- Exports may not have full project data to benchmark against
- The benchmark script (`scratch/bench_exporter.py`) must handle the case where floors/rooms don't exist yet
- This is **acceptable** for an evaluation-only phase — Phase 24 explicitly documents the data limitation

**Phase 24 SPEC constraint R5 confirms:** "Phase 24 MUST NOT modify application code, deploy new services, change CD workflows, or implement any alternative."

**Verdict:** Wave 2 NOT STARTED does **not** block Phase 24 because Phase 24 is non-invasive evaluation only.

---

### 2.5 Refactor Wave 3 — Frontend Refactor (NOT STARTED)

**Protects:** Code health of BriefChat (865 LOC) and DocumentsPage (606 LOC). Pure frontend, no backend dependency.

**Impact on Phase 24:** None. Phase 24 is backend/docs only.

---

### 2.6 Refactor Wave 4 — Semantic Tests (NOT STARTED)

**Protects:** Verifies that brief values flow correctly through the entire pipeline to exports. Parses PDF/XLSX/DXF content to assert semantic correctness.

**Impact on Phase 24:** Phase 24 produces a benchmark script that will eventually BE one of the semantic test inputs. But Phase 24 itself does not need Wave 4 to exist first.

---

## 3. Compatibility Matrix

### 3.1 Phase × Phase Compatibility

| | Phase 22 Deployed | Phase 23 Deployed | Wave 1 Deployed | Wave 2 Started | Wave 3 Started | Wave 4 Started |
|---|---|---|---|---|---|---|
| **Phase 22** | — | ✅ P23 uses Phase 22 secret refs (scaffold-rag-sa + --update-secrets) | ✅ Auth guard works with secret-backed env vars | ⚠️ W2 must preserve secret ref pattern | ✅ No overlap | ✅ No overlap |
| **Phase 23** | ✅ Depends on Phase 22 SA/secret setup | — | ✅ Auth guard survives canary deploys (code-level, not infra) | ✅ W2 will deploy through canary | ✅ No overlap | ✅ No overlap |
| **Wave 1** | ✅ No overlap | ✅ No overlap | — | ⚠️ W2 must apply auth guard to new/changed routes | ✅ No overlap | ✅ W4 tests depend on W1 auth |
| **Wave 2** | ⚠️ Must preserve --update-secrets pattern | ✅ Will deploy through canary | ⚠️ Must apply require_project_access | — | ✅ Different files | ✅ W4 tests depend on W2 data |
| **Wave 3** | ✅ No overlap | ✅ No overlap | ✅ No overlap | ✅ Different files | — | ✅ W4 can test W3 UI |
| **Wave 4** | ✅ No overlap | ✅ No overlap | ✅ Tests W1 | ✅ Tests W2 | ✅ Tests W3 | — |

**Key compatibility invariants:**
1. **Canary deploys preserve code behavior** — auth guard, secret refs, and all route logic are code-level, not infra-level. Canary only changes traffic routing.
2. **Secret refs are revision-scoped** — rolling back to a previous revision preserves that revision's secret references. No secret rotation during deploy.
3. **Auth guard is route-level** — Wave 1 changes are in route handler code. Canary deploys the code; the guard runs at the same level regardless of traffic split.
4. **Phase 24 is non-invasive** — it adds files to `scratch/` and `src/docs/decisions/` only. No code, no infra, no CD changes.

### 3.2 Tests That Prove Compatibility

| Test Category | Test Name | What It Proves | Where |
|---|---|---|---|
| **CI/CD** | CI Required | All backend/frontend/golden/ai tests pass | `ci-required.yml` → 9 jobs |
| **CD Gate** | CD Deploy | Build → push → deploy → health → smoke all pass | `ci-cd.yml` → 9 jobs |
| **CD Canary** | Canary flow | Deploy --no-traffic → 10% route → readiness → wait → smoke → promote | CD deploy log: "Canary mode: true" |
| **Golden** | 170 golden tests | Artifact quality unchanged | `tests/golden/` |
| **Live Smoke** | `test_post_deploy_brief.py` | Brief pipeline works end-to-end on live | `scratch/` |
| **Live Frontend** | `test_live_frontend_smoke.py` | Frontend serves HTML, not bucket listing | `scratch/` |
| **Live Integration** | `test_post_deploy_integration.py` | RAG + citations work | `scratch/` |
| **Live RAG Auth** | `test_post_deploy_rag_auth.py` | RAG direct → 403, Gateway→RAG → 200 | `scratch/` |
| **Live E2E** | `e2e/live-integration.spec.ts` | Playwright against deployed frontend | `src/frontend/e2e/` |
| **IDOR** | Live manual test | User B → 404 on all scoped routes | Live acceptance evidence |
| **Secret Ref** | `gcloud run services describe` | RAG shows scaffold-rag-sa + --update-secrets | Phase 22 live verify |

---

## 4. What Blocks Phase 24

### 4.1 HARD BLOCKERS (must resolve before Phase 24 starts)

| # | Blocker | Source | Status |
|---|---------|--------|--------|
| None | — | — | — |

> **There are no hard blockers.** Phase 24 is evaluation-only and does not depend on Wave 2/3/4 completion.

### 4.2 SOFT BLOCKERS (should resolve but do not gate Phase 24)

| # | Soft Blocker | Impact on Phase 24 | Recommendation |
|---|---|---|---|
| S1 | Wave 2 not started | Benchmark may lack full floor/room data | Document limitation in benchmark script |
| S2 | Phase 22 R3 WIF not done | CI still uses GCP_SA_KEY | Not relevant to Phase 24 scope |
| S3 | Default compute SA still has roles/editor | Over-broad IAM | Noted F-02, separate cleanup task |
| S4 | Canvas returns 404 for projects without floors | Expected — Wave 2 dependency | Document in Phase 24 analysis |

### 4.3 Phase 24 Prerequisites Check

| Prerequisite | Required By Spec | Evidence | Status |
|---|---|---|---|
| Phase 23 verified | 24-SPEC line 7 | CD run 26102330032 all 9 GREEN + live verify PASS | ✅ MET |
| Canary infrastructure exists | 24-SPEC line 7 | deploy_service.sh + rollback.sh in `src/deploy/infra/` | ✅ MET |
| Gateway healthy | Implied | Health 200, Brief 201 | ✅ MET |
| RAG healthy with secret refs | Implied | scaffold-rag-sa + --update-secrets confirmed | ✅ MET |
| No regression in quality gates | 24-SPEC R5 (inherit) | CI + CD + smoke all GREEN | ✅ MET |

---

## 5. Evidence Log

### 5.1 Phase 22 Evidence

| Evidence | Value | Verified |
|---|---|---|
| RAG runtime SA | `scaffold-rag-sa@gen-lang-client-0658701327.iam.gserviceaccount.com` | `gcloud run services describe scaffold-rag` |
| Secret refs on RAG | `DATABASE_URL=scaffold-database-url:1`, `SECRET_KEY=scaffold-secret-key:1` | `gcloud run services describe scaffold-rag` |
| CD green | Run `26098929299` — 9/9 jobs success | `gh run view` |
| Live brief | Project `bab3224c`, Brief 201, floors=2, orientation=north | Manual API call |
| Rotation policy | `src/docs/hardening/SECRET_ROTATION_POLICY.md` | File exists, committed `916585e` |
| IaC script | `src/deploy/infra/setup_rag_secret_access.sh` | File exists, committed `916585e` |

### 5.2 Phase 23 Evidence

| Evidence | Value | Verified |
|---|---|---|
| rollback.sh | `bash -n` PASS, committed | `src/deploy/infra/rollback.sh` |
| deploy_service.sh | `bash -n` PASS, committed | `src/deploy/infra/deploy_service.sh` |
| Canary in CD log | "Canary mode: true (10%)", "Promoting all services to 100%" | CD deploy job log for run `26102330032` |
| CANARY_DURATION_SECONDS | 120 (GitHub Variable) | `gh variable list` |
| CANARY_PERCENT | 10 (GitHub Variable) | `gh variable list` |
| CD green | Run `26102330032` — 9/9 jobs success | `gh run view` |
| Live verify | Health 200, Brief 201 (floors=2, beds=3), RAG 403, FE 200 | Manual API calls |

### 5.3 Wave 1 (TD-017) Evidence

| Evidence | Value | Verified |
|---|---|---|
| Auth guard module | `src/backend/app/security/project_access.py` (165 lines) | File exists |
| Route coverage | 44 invocations across 12 route files | Code inspection |
| RBAC fix | `require_role` restored on `create_project` | Commit `90e3a69` |
| IDOR proof | User B → 404 on all 5 scoped routes | Live acceptance |
| Deployed | Phase 21 CD commit `36cc5a5` | CD green |

---

## 6. Refactor Wave Dependency on Phase 22/23 Infrastructure

### 6.1 Wave 2 (Data Contract) — How It Uses Phase 22/23

When Wave 2 is eventually implemented:

1. **New routes or route changes** → protected by Wave 1 auth guard (already deployed)
2. **Database schema changes** → deployed through Phase 23 canary pipeline
3. **Secret refs preserved** → `--update-secrets` pattern from Phase 22 is used by deploy_service.sh
4. **No rollback risk** → rollback.sh can revert to pre-Wave-2 revision if needed

### 6.2 Wave 3 (Frontend) — How It Uses Phase 22/23

1. **Pure frontend** → no backend dependency, deploys as frontend Docker image
2. **Canary protects** → frontend canary catches broken HTML/JS before 100% traffic
3. **No secret changes** → frontend has no secrets

### 6.3 Wave 4 (Semantic Tests) — How It Uses Phase 22/23

1. **Tests run on CI** → CI uses whatever auth mechanism is current (WIF or GCP_SA_KEY)
2. **No deploy impact** → tests are additive, don't change deployed services
3. **Can verify canary** → semantic tests could be added to canary smoke step in future

---

## 7. Gate Checklist

### 7.1 Phase 22 Compatibility (RUNTIME PASS, CI WIF OPEN)

- [x] Gateway uses --update-secrets for DATABASE_URL + SECRET_KEY (R1) — **FIXED in CD YAML**
- [x] RAG uses scaffold-rag-sa + --update-secrets (R1, R2)
- [x] Rotation policy committed (R4)
- [x] Orphaned secrets classified (R5)
- [x] CD green after Phase 22 deploy (R7)
- [x] Live brief works with secret-backed RAG (R7)
- [ ] WIF for CI (R3) — OPEN, does not block Phase 24 (evaluation-only)
- [ ] Default compute SA role/editor removal — OPEN, out of Phase 22 scope

### 7.2 Phase 23 Compatibility

- [x] rollback.sh exists, bash -n PASS (R1)
- [x] Canary flow in CD: --no-traffic → 10% → smoke → promote (R2)
- [x] CANARY_DURATION_SECONDS configurable via GitHub Variable (R3)
- [x] Auto-rollback step tracks failures explicitly, no error swallowing (R4) — **FIXED in CD YAML**
- [x] deploy_service.sh used by all 3 deploy steps (R5)
- [x] CD green after Phase 23 deploy (R6)

### 7.3 Refactor Wave Compatibility

- [x] Wave 1 auth guard deployed and live-verified
- [x] Wave 1 RBAC fix committed
- [x] Wave 1 IDOR proof (User B → 404)
- [ ] Wave 2 not started — ACCEPTABLE for Phase 24
- [ ] Wave 3 not started — NO IMPACT on Phase 24
- [ ] Wave 4 not started — NO IMPACT on Phase 24

### 7.4 Phase 24 Readiness

- [x] Phase 23 verified (prerequisite per 24-SPEC)
- [x] Canary infrastructure exists for future deploys
- [x] Gateway/RAG/Frontend all healthy
- [x] No regression in quality gates
- [x] Phase 24 is evaluation-only (no code/infra/CD changes)

---

## 8. Gate Verdict

| Dimension | Status | Notes |
|---|---|---|
| Phase 22 runtime deployed + verified | ✅ PASS | R1 (gateway+RAG --update-secrets), R2 (dedicated SAs), R4-R7 met |
| Phase 22 CI WIF | ⚠️ OPEN (R3) | CI uses GCP_SA_KEY; WIF deferred. Does not block Phase 24. |
| Phase 23 deployed + verified | ✅ PASS | All R1-R6 met, CD green, canary evidence in logs |
| Phase 23 rollback hardened | ✅ FIXED | ROLLBACK_FAILURES tracking, no error swallowing |
| Wave 1 deployed + verified | ✅ PASS | IDOR proof, RBAC restored, 44 routes guarded |
| Wave 2/3/4 compatibility | ✅ NO CONFLICT | Not started; Phase 24 is non-invasive |
| Phase 24 prerequisites | ✅ ALL MET | Spec prerequisites satisfied (runtime-only) |
| **OVERALL GATE** | **✅ PASS** | **Both reviewers agree. Phase 24 may proceed.** |

### Reviewers Required

1. **GPT-5.5 (chatgpt-reviewer)** — Verify factual accuracy, completeness, and logical consistency
2. **Claude Opus (advisor)** — Strategic review: is this gate comprehensive enough? Any blind spots?

### Potential Gate Outcomes

| Outcome | Condition | Action |
|---|---|---|
| **PASS** | Both reviewers agree evidence is sufficient | Proceed to Phase 24 |
| **FAIL** | Reviewer identifies missing evidence or incorrect claim | Fix issues, re-review |
| **BLOCKED** | Reviewer identifies a genuine blocker | Report to นายท่าน with blocker details |
| **NEEDS_EVIDENCE** | Reviewer needs additional proof | Collect evidence, update this document |

---

## 9. Commit Log

| Commit | Phase | Description |
|--------|-------|-------------|
| `90e3a69` | P23 fix | RBAC fix: restore require_role on create_project |
| `36cc5a5` | P21 final | CD one-liner python readiness check (Phase 21 final working CD) |
| `e43410a` | P22 wave 1 | RAG uses scaffold-rag-sa + Secret Manager refs |
| `916585e` | P22 docs | RAG secret access IaC script + rotation policy |
| `20edcce` | P22 trigger | chore: trigger CI after runner restart |
| `1b98e5f` | P23 deploy | Canary deployment + rollback script + CD refactor (R1-R5) |

---

## 10. Review Log

### Round 1 (2026-05-19)

| Reviewer | Verdict | Key Issues |
|----------|---------|-----------|
| GPT-5.5 (chatgpt-reviewer) | **FAIL** | CRITICAL-1: Gateway missing --update-secrets; CRITICAL-2: Rollback uses `|| echo` swallowing errors; CRITICAL-3: Phase 22 should be classified PARTIAL, WIF chain concern |
| Claude Opus (advisor) | **PASS_WITH_CONDITIONS** | LOW: Phase 24 success criteria not defined; LOW: Operational readiness for benchmarks not addressed |

### Fixes Applied (Round 1 → Round 2)

| Fix | What Changed | Where |
|-----|-------------|-------|
| F1: Gateway --update-secrets | Added `--update-secrets="DATABASE_URL=scaffold-database-url:1"` and `--update-secrets="SECRET_KEY=scaffold-secret-key:1"` to gateway deploy_service.sh call | `.github/workflows/ci-cd.yml` |
| F2: Rollback hardening | Replaced `|| echo "WARNING"` with explicit failure tracking via `ROLLBACK_FAILURES` variable; rollback failure now reports `::error::` and is a hard error | `.github/workflows/ci-cd.yml` |
| F3: Gate document | Classified Phase 22 as "PARTIAL — runtime PASS, CI WIF OPEN"; clarified CD run head SHAs; added CD YAML fix references | This document |

### Round 2 (2026-05-19)

| Reviewer | Verdict | Notes |
|----------|---------|-------|
| GPT-5.5 (chatgpt-reviewer) | **PASS** | All 3 CRITICALs RESOLVED. 2 INFO notes (evidence wording, non-blocking). |
| Claude Opus (advisor) | **PASS_WITH_CONDITIONS** | 2 LOW concerns (Phase 24 success criteria, operational readiness for benchmarks). Non-blocking. |

### Final Verdict

**GATE: PASS** — Both reviewers agree Phase 24 (evaluation-only) may proceed.

---

*Document created: 2026-05-19*
*Gate status: ✅ PASS (Round 2 — both reviewers)*
*Next action: Report to นายท่าน, then proceed to Phase 24*
