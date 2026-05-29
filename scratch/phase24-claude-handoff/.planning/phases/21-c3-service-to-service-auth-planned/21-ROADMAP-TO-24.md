# Track C Continuation Roadmap — Phase 22 through Phase 24

**Created:** 2026-05-18
**Source:** GSD Phase 21 execution artifacts
**Prerequisite:** Phase 21 must be review-verified (GLM → GPT → Cipher), deployed, and live-smoke-confirmed before Phase 22 begins.

> **Phase 21 is NOT verified.** This roadmap is a planning artifact only. All phases below are PENDING and must go through the full GSD lifecycle (`gsd:spec-phase`, `gsd:discuss-phase`, `gsd:plan-phase`, `gsd:execute-phase`, `gsd:verify-work`) before deployment.

---

## Overview

| Phase | Code | Title | Type | Depends On | Effort |
|-------|------|-------|------|------------|--------|
| **22** | C2 | Secret Manager Migration | Security/Hardening | Phase 21 verified | 2–3 days |
| **23** | C4 | Rollback & Canary Deployment | Infrastructure/CI | Phase 22 | 1–2 days |
| **24** | C5->Final | Exporter Worker Evaluation - SUPERSEDED by `24-SPEC.md` v2.0 (now 24A Exporter + 24B Quality + 24S Security) | Final readiness | Phase 23.7 | final phase |
| — | C6 | GCS+LB+CDN/Custom Domain | **EXCLUDED** by user | — | — |

---

## Phase 22: C2 — Secret Manager Migration

### Scope
Migrate application secrets (DATABASE_URL, secret keys) from plain environment variables to Google Cloud Secret Manager references on both `scaffold-gateway` and `scaffold-rag` Cloud Run services.

### Dependencies
- **Phase 21** must be verified, deployed, and passing smoke tests.
- Gateway SA (`scaffold-gateway-sa`) must exist and have `secretmanager.secretAccessor` binding.
- Phase 20 C1 inventory (`src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md`) identifies which env vars need migration.

### Deliverables
1. **Secret Manager keys created** — one per application secret (DATABASE_URL, JWT_PRIVATE_KEY, JWT_PUBLIC_KEY, etc.) via gcloud or Terraform schema under `src/deploy/infra/`.
2. **Cloud Run service accounts granted** — `secretmanager.secretAccessor` to Gateway SA and RAG runtime SA (or default compute SA if RAG SA deferral continues).
3. **CD workflow updated** — remove plain `--update-env-vars` for secrets, replace with `--update-secrets` flag for DATABASE_URL and other sensitive values.
4. **Secrets removed from plain env** — verify no sensitive env var is passed in plain text through `--update-env-vars` in the CD workflow.
5. **Rollback plan** — document how to restore plain env vars if Secret Manager is unreachable.
6. **Verification** — CD deploy + health check + smoke tests pass without plain secrets in env.

### Verification Gates
| Gate | Method |
|------|--------|
| No plain secrets in CD YAML | `grep` for DATABASE_URL outside `--update-secrets` |
| Cloud Run service has secret refs | `gcloud run services describe scaffold-gateway --format=json` confirms secret references |
| Gateway SA has secretAccessor | `gcloud projects get-iam-policy` confirms binding |
| CD deploy succeeds | Full CD pipeline GREEN |
| Post-deploy smoke passes | All live smoke tests pass |

### Risks & Rollback
| Risk | Mitigation |
|------|------------|
| Secret Manager unavailability during deploy | Keep previous revision serving; restore plain `--update-env-vars` as documented rollback |
| Permission denied on secret access | Ensure SA binding is applied BEFORE deploying revision that expects secrets |
| Multiple secrets per service | Use `--update-secrets` with comma-separated `KEY=secret:version` pairs |
| Stale secret versions | Add secret rotation step in CD (re-create secret with new version, update service) |

---

## Phase 23: C4 — Rollback & Canary Deployment

### Scope
Implement a safe rollback and canary deployment strategy for Cloud Run services, ensuring that failed revisions can be quickly reverted and that new revisions can be tested with a subset of traffic before full rollout.

### Dependencies
- **Phase 22** verified (secrets migrated — rollback must work with secret references).
- All three Cloud Run services: `scaffold-gateway`, `scaffold-rag`, `scaffold-web-portal`.

### Deliverables
1. **Rollback script** under `src/deploy/infra/rollback.sh` — given a service name and previous revision, runs `gcloud run services update-traffic --to-revisions=PREV=100`.
2. **Rollback triggers documented** — env vars needed (SERVICE, REGION, REVISION), failure conditions, timeouts.
3. **Canary deploy step in CI/CD** — after initial deploy, route 10% traffic to new revision, run smoke tests, then ramp to 100%.
4. **Canary duration** configurable via GitHub Variable (default 2 minutes).
5. **Automated rollback on smoke failure** — if canary smoke tests fail, roll back to previous revision and fail the CD job with clear error message.
6. **CD YAML refactoring** — extract deploy steps into reusable composite action or script under `src/deploy/`.

### Verification Gates
| Gate | Method |
|------|--------|
| Rollback script syntax | `bash -n` |
| Rollback dry-run | `gcloud run services update-traffic --dry-run` (no mutation) |
| Canary traffic split during test | `gcloud run services describe` confirms 90/10 split |
| Rollback on test failure | CI output shows rollback action and exit code |
| Full traffic migration | Final describe shows 100% on new revision |

### Risks & Rollback
| Risk | Mitigation |
|------|------------|
| Canary increase latency (cold start on new revision) | Set canary duration conservatively; monitor latency metrics |
| Rollback to revision that uses old env vars | Ensure rollback includes `--update-env-vars` matching the target revision |
| Service name mismatch between canary and stable | Use explicit `--to-revisions` syntax, not relative percentages |

---

## Phase 24: Final Product Readiness Gate

### Scope
Phase 24 was originally planned as C5 exporter worker evaluation only. It is now
the final active SCAFFOLD programming phase before a deliberate pause, so the
exporter evaluation is preserved as **24A** and the phase also includes **24B**
quality proof plus **24S** minimum security baseline.

### Dependencies
- **Phase 23.7** accepted with all current post-deploy gates green.
- Existing export endpoints and document generators.
- CAD/document/BOQ quality contracts under `src/docs/testing/`.
- Security/auth hardening context from Phases 20-22.

### Deliverables
1. **24A Exporter Decision** — benchmark export latency, timeout risk, and in-process vs separate worker vs hybrid architecture.
2. **24B Quality Gate** — CAD quality 25-row matrix, BOQ/item-ledger consistency, formula/numeric correctness traces, and live/post-deploy artifact verdicts.
3. **24S Security Baseline** — project/account isolation, artifact authorization, direct-private-access failure, no secret leakage, auth/session/CORS/rate-limit smoke, and export/download audit trace.
4. **Final Review Packet** — readiness status and evidence map.

### Verification Gates
| Gate | Method |
|------|--------|
| 24A benchmark/decision | `scratch/bench_exporter.py` output + `src/docs/decisions/C5_EXPORTER_EVALUATION.md` |
| 24B quality | CAD/document/BOQ matrices + parser/live/post-deploy verdicts |
| 24S security | security smoke matrix with run/log/artifact evidence |
| Final readiness | review packet assigns `READY_FOR_PILOT`, `READY_FOR_PAID_BETA`, `READY_FOR_SALE`, `NEEDS_EVIDENCE`, `NEEDS_IMPLEMENTATION`, or `BLOCKED_WITH_REASON` |

### Risks & Rollback
| Risk | Mitigation |
|------|------------|
| Phase keeps expanding because final quality is hard | Stop rule: close with honest readiness status and remaining gaps |
| Exporter recommendation favors costly worker | Keep in-process/hybrid fallback with timeout mitigations |
| Quality proof exposes missing source models | Classify as `NEEDS_DATA` or `NEEDS_IMPLEMENTATION`; do not fake PASS |
| Security is not sale-ready | `READY_FOR_SALE` remains blocked until review/pentest and operations policy exist |

---

## Sequencing & Go/No-Go Gates

```
Phase 21 verify ──[go/no-go]──→ Phase 22 (Secret Manager)
                                      │
                                      ▼
                              Phase 23 (Rollback/Canary)
                                      │
                                      ▼
                              Phase 24 (Exporter Eval)
                                      │
                                      ▼
                              Recommendation → Decision
```

### Go/No-Go Criteria for Phase 22
| Criterion | Required | Evidence |
|-----------|----------|----------|
| Phase 21 PR merged | ✅ | PR merged to main |
| Phase 21 live smoke green | ✅ | Post-deploy smoke PASS |
| Phase 21 direct RAG 403 confirmed | ✅ | `scratch/test_post_deploy_rag_auth.py` GREEN |
| Phase 21 Gateway→RAG auth confirmed | ✅ | Gateway RAG status/search through external client GREEN |
| Phase 21 IAM exclusive | ✅ | `gcloud run services get-iam-policy` confirms 1 invoker |
| No regressions in existing tests | ✅ | `pytest src/backend/tests/unit/` passes, golden tests GREEN |

*All criteria must be ✅ before starting Phase 22.*

---

## Risk Register (Cross-Phase)

| Risk | Affected Phases | Mitigation |
|------|----------------|------------|
| Secret Manager API quota exceeded | 22 | Use batch create; monitor quota in advance |
| Cloud Run `--update-secrets` replaces env-vars destructively | 22 | Always use `--update-secrets` alongside existing `--update-env-vars` in the same `gcloud run deploy` command |
| Canary duration causes confusing traffic splits | 23 | Add `echo` logging at each traffic change step |
| Exporter latency exceeds Cloud Run timeout (60s default) | 24 | Evaluate `--timeout=15m` flag or streaming responses |
| Phase 21 Gateway SA not created for Phase 22 Secret Manager binding | 22 | Phase 21 auth script creates Gateway SA; Phase 22 adds `secretmanager.secretAccessor` role binding |
| Drive C disk space runs low during heavy CI | all | Keep heavy verification on CI runner/cloud per Drive C Safety Rule |

---

## Appendix: Files Likely Modified Per Phase

| Phase | Area | Files |
|-------|------|-------|
| 22 | IaC | `src/deploy/infra/` (new scripts), `.github/workflows/ci-cd.yml` |
| 22 | Config | `src/backend/app/core/config.py` (add SECRET_MANAGER flags) |
| 22 | Tests | `src/backend/tests/unit/` (new tests for secret-aware config) |
| 23 | IaC | `src/deploy/infra/rollback.sh`, `.github/workflows/ci-cd.yml` (canary steps) |
| 23 | Config | `.github/workflows/` (composite action) |
| 24 | Docs | `src/docs/decisions/C5_EXPORTER_EVALUATION.md` |
| 24 | Scratch | `scratch/bench_exporter.py` |
