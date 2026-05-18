# Phase 23: C4 Rollback & Canary Deployment — Specification

**Created:** 2026-05-19
**GSD command:** manual GSD (OpenCode mode — no gsd-sdk available)
**Ambiguity score:** 0.14 (gate: ≤ 0.20)
**Requirements:** 6 locked
**Prerequisite:** Phase 22 MUST be verified (services running with Secret Manager references, dedicated SAs, WIF CI).

> **EXECUTION BLOCKED until Phase 22 verification completes.**

---

## Goal

Implement a safe rollback and canary deployment strategy for Cloud Run services (scaffold-gateway, scaffold-rag, scaffold-web-portal) so that failed revisions can be quickly reverted and new revisions can be tested with a subset of traffic before full rollout — with manual approval gate, automated rollback on smoke failure, and verification evidence.

---

## Background

SCAFFOLD currently deploys Cloud Run services directly to 100% traffic with no canary staging or automated rollback on failure. When a bad revision is deployed:

1. All traffic immediately hits the new revision.
2. If health checks fail, the revision may not serve — but there is no automatic traffic reversion.
3. Rollback is a manual `gcloud run services update-traffic` command with no documented procedure or script.

Phase 21 (C3) and Phase 22 (C2) added deployment complexity: private RAG access, dedicated service accounts, and Secret Manager references. These changes increase the blast radius of a bad deploy — making rollback/canary infrastructure essential.

The existing CD pipeline has 9 jobs (ci-required → build all 3 images → push → deploy all 3 services → smoke). All 9 must be GREEN for a successful run. There is no traffic splitting, no canary duration, and no automated rollback within the pipeline.

---

## Requirements

1. **Rollback script**: A durable, source-controlled rollback script under `src/deploy/infra/rollback.sh` MUST exist that can revert a Cloud Run service to a specified previous revision.
   - Current: No rollback script exists. Manual `gcloud run services update-traffic` required.
   - Target: `rollback.sh <service> <revision>` runs `gcloud run services update-traffic --to-revisions=PREV=100`.
   - Acceptance: `bash -n` passes. `gcloud run services update-traffic --dry-run` executes without error (no mutation). Script is documented with inputs, failure conditions, and timeouts.

2. **Canary deploy step in CI/CD**: After initial deploy, the CD pipeline MUST route a configurable percentage (default 10%) of traffic to the new revision, run smoke tests, then ramp to 100%.
   - Current: CD deploys directly to `--traffic=latest=100`.
   - Target: Deploy with `--no-traffic` → `gcloud run services update-traffic --to-revisions=LATEST=10` → smoke tests → `gcloud run services update-traffic --to-revisions=LATEST=100`.
   - Acceptance: During canary, `gcloud run services describe` confirms the 90/10 traffic split. After full migration, confirms 100% on new revision.

3. **Canary duration configurable**: The canary hold time (the period between 10% deployment and 100% migration) MUST be configurable via GitHub Variable with a documented default (2 minutes).
   - Acceptance: Changing `CANARY_DURATION_SECONDS` variable changes the wait time. Default is 120 seconds.

4. **Automated rollback on smoke failure**: If canary smokme tests fail, the CD pipeline MUST automatically roll back to the previous revision and fail the CD job with a clear error message.
   - Current: Smoke failures leave the bad revision deployed (if health checks passed) or the deploy failed (if health checks didn't pass).
   - Target: CD detects smoke failure → runs `rollback.sh <service> <prev-revision>` → exits non-zero with message specifying rolled-back revision and failure reason.
   - Acceptance: Provable by introducing a known-failing test (temporarily) — or by simulating with `exit 1` after canary deploy and verifying rollback action in CD logs.

5. **CD YAML refactoring**: The deploy steps MUST be extracted into reusable composite actions or script invocations rather than duplicated inline gcloud commands for each service.
   - Current: Gateway/RAG/Web Portal each have their own inline `gcloud run deploy` block in CD YAML with similar parameters.
   - Target: A single deploy composite action or script that accepts service name, image URL, env vars, and secrets as parameters.
   - Acceptance: The `ci-cd.yml` deploy-gateway, deploy-rag, and deploy-web-portal steps call the same composite action with different parameters.

6. **No regression to existing quality gates**: Existing golden tests, required CI, and live smoke gates MUST remain green after Phase 23 changes.
   - Acceptance: All 170 golden tests pass. CD pipeline GREEN. Live smokes pass.

---

## Boundaries

**In scope:**
- Rollback script under `src/deploy/infra/rollback.sh`.
- Canary deploy steps in CD workflow (traffic split, hold, smoke, ramp).
- Configurable canary duration via GitHub Variable.
- Automated rollback on smoke failure.
- CD YAML refactoring into composite action.
- Documentation of rollback triggers, env vars, failure conditions.
- No changes to application code.

**Out of scope:**
- Secret migration — Phase 22 owns C2 (already done).
- Service-to-service auth changes — Phase 21 owns C3 (already done).
- Exporter worker evaluation — Phase 24 owns C5.
- Custom domain, CDN, LB, GCS hosting — C6 excluded by user.
- Terraforming existing Cloud Run services — IaC script pattern continues (Phase 21/22 style).
- Multi-region rollback or disaster recovery — current architecture is single-region.

---

## Constraints

- Rollback must work with secret references (Phase 22) — the rolled-back revision must inherit the same `--update-secrets` and `--update-env-vars` from the deploy step.
- Canary must not break existing CD green status — canary steps are additive.
- Automated rollback must not have `continue-on-error: true` — rollback on failure is a safety mechanism, not optional.
- Traffic split syntax must use `--to-revisions` with explicit revision names, not relative `--to-latest` percentages, to avoid ambiguity during concurrent deploys.
- No local heavy verification — cloud/CI for heavy verification (Drive C safety).
- All code/config deliverables must include a review packet per `REVIEW_PACKET_CONTRACT.md`.

---

## Acceptance Criteria

- [ ] `bash -n src/deploy/infra/rollback.sh` passes.
- [ ] `rollback.sh scaffold-gateway previous-revision-name` runs `gcloud run services update-traffic --dry-run` successfully.
- [ ] CD pipeline deploys with canary: service shows 90/10 traffic split during smoke.
- [ ] CD pipeline rolls back automatically when smoke fails — CD job output contains rollback action message.
- [ ] Changing `CANARY_DURATION_SECONDS` to 10 seconds reduces canary hold time to ~10 seconds.
- [ ] CD deploy steps use a composite action — single point of change for deploy parameters.
- [ ] 170 golden tests GREEN. CD pipeline GREEN. Live smoke tests GREEN.

---

## Ambiguity Report

| Dimension          | Score | Min  | Status | Notes |
|--------------------|-------|------|--------|-------|
| Goal Clarity       | 0.86  | 0.75 | ✓      | Roadmap clearly defines canary + rollback. |
| Boundary Clarity   | 0.84  | 0.70 | ✓      | Out-of-scope list locks adjacent work. |
| Constraint Clarity | 0.80  | 0.65 | ✓      | Secret refs, explicit revisions, no continue-on-error. |
| Acceptance Criteria| 0.87  | 0.70 | ✓      | Specific commands and output evidence defined. |
| **Ambiguity**      | 0.14  | ≤0.20| ✓      | Gate passed. |

---

*Phase: 23-c4-rollback-canary-deploy-planned-see-continuation-roadmap*
*Spec created: 2026-05-19*
*BLOCKED until Phase 22 verified.*
