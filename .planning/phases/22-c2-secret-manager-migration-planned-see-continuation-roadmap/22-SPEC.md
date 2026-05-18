# Phase 22: C2 Secret Manager Migration — Specification

**Created:** 2026-05-19
**GSD command:** manual GSD (OpenCode mode — no gsd-sdk available)
**Ambiguity score:** 0.15 (gate: ≤ 0.20)
**Requirements:** 7 locked
**Prerequisite:** Phase 21 MUST be verified, deployed, live-smoke-confirmed before Phase 22 execution begins.

> **EXECUTION BLOCKED until Phase 21 verification completes.** This spec describes what Phase 22 will deliver — it is a planning artifact only.

---

## Goal

Migrate application secrets (DATABASE_URL, API keys, signing keys, CI credentials) from plain environment variables and GitHub Actions secrets to Google Cloud Secret Manager, with consistent `--update-secrets` references across all Cloud Run services and CI accessor bindings, without leaking secret values, preserving env var interface names, and including rollback documentation.

---

## Background

Phase 20 (C1 Secrets & IAM Inventory) identified the following secret-related findings that Phase 22 must address:

- **F-02 (CRITICAL)**: Default compute SA has project-level `roles/editor` — used as runtime identity for ALL 3 Cloud Run services.
- **F-03 (MEDIUM)**: DATABASE_URL duplicated across Cloud Run secretRef, GitHub Actions secret, and local templates.
- **F-04 (MEDIUM)**: SECRET_KEY (`scaffold-secret-key`) has no documented rotation owner or policy.
- **F-05 (LOW)**: GOOGLE_API_KEY rotation not documented.
- **F-06 (MEDIUM)**: 11 of 13 Secret Manager secrets may be orphaned (sigma/spec/supabase prefixes).
- **F-07 (MEDIUM)**: JWT_SECRET provenance on RAG is ambiguous — comment says configured, live says absent.
- **F-09 (MEDIUM)**: 4 deploy SAs with overlapping permissions — consolidate.
- **F-10 (MEDIUM)**: `storage.admin` broader than needed for GCS frontend upload.

Phase 22 inherits a gateway that already uses `--update-secrets` for `DATABASE_URL` (ref: `scaffold-database-url:1`) and `SECRET_KEY` (ref: `scaffold-secret-key:1`). The RAG service has NO secret references today. The CD workflow uses `--update-env-vars` for secrets in some places and `--update-secrets` comments in others with mismatched live state.

Phase 21 must have already created `scaffold-gateway-sa` with `roles/run.invoker` on `scaffold-rag`. Phase 22 will add `secretmanager.secretAccessor` to that SA.

---

## Requirements

1. **Cloud Run secret reference consistency**: Every sensitive env var on `scaffold-gateway`, `scaffold-rag`, and `scaffold-web-portal` MUST be set via `--update-secrets`, not `--update-env-vars`. Non-sensitive env vars may remain as env var values.
   - Current: Gateway has `DATABASE_URL` and `SECRET_KEY` via `--update-secrets`; RAG has NO secrets via SM; CI/CD workflow uses mixed approaches.
   - Target: All three Cloud Run services have a consistent `--update-secrets` pattern. No sensitive value passes as a plain `--update-env-vars` string.
   - Acceptance: `gcloud run services describe` for each service shows secret references for all sensitive env vars. No plaintext secret values appear in `.github/workflows/ci-cd.yml` as `--update-env-vars` values.

2. **Service account secret access**: The Gateway runtime SA (`scaffold-gateway-sa`) and RAG runtime SA MUST have `secretmanager.secretAccessor` for the secrets they consume.
   - Current: Default compute SA has project-level `secretmanager.secretAccessor` (over-broad — F-02).
   - Target: Each runtime identity has scoped secret access only to secrets it needs. Default compute SA loses project-level secretAccessor.
   - Acceptance: `gcloud projects get-iam-policy` shows no `secretmanager.secretAccessor` for the default compute SA. `gcloud secrets get-iam-policy` per secret shows only the appropriate runtime SAs.

3. **CI secret access via Workload Identity Federation (preferred) or SM**: GitHub Actions CI workflows MUST access Neon DATABASE_URL and other CI-required secrets through a non-GitHub-Secret mechanism.
   - Current: CI workflows use `secrets.NEON_DATABASE_URL`, `secrets.GCP_SA_KEY` (GitHub Secrets).
   - Target: CI uses Workload Identity Federation (WIF) or Secret Manager accessor SA for CI. `secrets.GCP_SA_KEY` is eliminated in favor of WIF. Other CI secrets are migrated to SM.
   - Acceptance: CI runs without `GCP_SA_KEY` GitHub Secret. CI accesses DATABASE_URL via SM (or WIF with SM access). GitHub Secrets inventory is reduced to Codecov token only (or near-zero).

4. **Secret rotation policy documented**: Each application secret MUST have a documented rotation owner, rotation cadence, and rotation procedure.
   - Current: F-04 documents SECRET_KEY rotation missing. F-05 documents GOOGLE_API_KEY rotation missing.
   - Target: A secrets rotation document at `src/docs/hardening/SECRET_ROTATION_POLICY.md` lists every secret with owner, cadence, procedure, and rollback for rotation failures.
   - Acceptance: The rotation document exists and covers all secrets identified in Phase 20 inventory sections 1.1, 1.2, 2.1, and 8.

5. **Orphaned secret audit and cleanup**: Secrets in Secret Manager that are NOT referenced by any Cloud Run service or CI workflow MUST be identified and either deleted or documented with a retention rationale.
   - Current: F-06 identifies 11 of 13 secrets as possibly orphaned (sigma/spec/supabase prefixes).
   - Target: Every Secret Manager secret is classified as ACTIVE, ORPHANED_DELETED, or ORPHANED_RETAINED_WITH_REASON.
   - Acceptance: `gcloud secrets list` audit produces a classification table. Orphaned secrets are either deleted or documented in the rotation policy with retention rationale.

6. **Rollback plan documented**: A rollback plan MUST exist that documents how to reverse each secret migration step without leaking secrets or breaking production.
   - Current: No dedicated rollback plan for secret operations.
   - Target: A rollback section in the execution plan covers per-service, per-secret reversal steps.
   - Acceptance: The rollback plan is reviewed and committed before migration execution begins.

7. **No regression to existing quality gates**: Existing golden tests, required CI, and live smoke gates MUST remain green after Phase 22 changes.
   - Acceptance: All 170 golden tests pass. CD pipeline GREEN. Live smokes pass.

---

## Boundaries

**In scope:**
- Migrate RAG env vars (DATABASE_URL, JWT_ALGORITHM, DEBUG flags) to Secret Manager references.
- Add `secretmanager.secretAccessor` to `scaffold-gateway-sa` and any new RAG runtime SA.
- Remove default compute SA's project-level `secretmanager.secretAccessor`.
- Create CI access method (WIF preferred) to replace `GCP_SA_KEY` GitHub Secret.
- Document secret rotation policy.
- Audit and classify orphaned secrets.
- Consolidate duplicated DATABASE_URL references per F-03.
- Rollback plan.

**Out of scope:**
- Service-to-service auth changes — Phase 21 owns C3.
- Rollback/canary deployment infrastructure — Phase 23 owns C4.
- Exporter worker isolation — Phase 24 owns C5.
- Custom domain, CDN, or LB — C6 excluded by user.
- Runner credential cleanup — separate ops task (Phase 20 F-08).
- General IAM least-privilege beyond secret access — limited to secretmanager.secretAccessor scope.
- Broad compute SA role/editor removal — note F-02 but scope-bound to secret access only.

---

## Constraints

- No secret values written to logs, docs, tests, or planning artifacts.
- No CI bypass or spec downgrade.
- No local heavy verification — cloud/CI for heavy verification (Drive C safety).
- `--update-secrets` must be added alongside existing `--update-env-vars` in the same `gcloud run deploy` command — Cloud Run replaces env vars destructively if not included.
- Each `--update-secrets` reference must specify a version (e.g., `DATABASE_URL=scaffold-database-url:1`), not `LATEST`, to avoid breaking on version increment.
- WIF must be configured with a dedicated CI runner SA, not the default compute SA.
- All code/config deliverables must include a review packet per `src/docs/governance/REVIEW_PACKET_CONTRACT.md` before passing review gates.

---

## Acceptance Criteria

- [ ] `gcloud run services describe scaffold-rag` shows `DATABASE_URL`, `JWT_ALGORITHM`, and any other sensitive env vars as `secretRef` entries, not plain `env` entries.
- [ ] `gcloud run services describe scaffold-gateway` confirms no regression in existing secretRefs.
- [ ] `gcloud secrets get-iam-policy scaffold-database-url` shows only `scaffold-gateway-sa` and/or a RAG SA as members — NOT the default compute SA.
- [ ] CI workflow runs without `GCP_SA_KEY` — uses WIF or SM accessor SA instead.
- [ ] 170 golden tests GREEN. CD pipeline GREEN. Live smoke tests GREEN.
- [ ] `src/docs/hardening/SECRET_ROTATION_POLICY.md` exists and covers every secret from Phase 20 inventory.
- [ ] Orphaned secrets classified and either deleted or documented.
- [ ] Rollback plan committed before migration execution.

---

## Ambiguity Report

| Dimension          | Score | Min  | Status | Notes |
|--------------------|-------|------|--------|-------|
| Goal Clarity       | 0.85  | 0.75 | ✓      | Roadmap and Phase 20 F-indices clearly define the target state. |
| Boundary Clarity   | 0.82  | 0.70 | ✓      | C2 separated from C3/C4/C5/C6; broad IAM cleanup excluded. |
| Constraint Clarity | 0.78  | 0.65 | ✓      | Secret safety invariant; Drive C; review packet requirement. |
| Acceptance Criteria| 0.85  | 0.70 | ✓      | Specific `gcloud run services describe` evidence requirements. |
| **Ambiguity**      | 0.15  | ≤0.20| ✓      | Gate passed. |

---

## Interview Log (Auto-Derived)

| Round | Perspective | Question summary | Decision locked |
|-------|-------------|------------------|-----------------|
| 1 | Researcher | What is the current secret state? | Phase 20 inventory provides full baseline. |
| 2 | Simplifier | What is the irreducible success condition? | All Cloud Run services use SM for sensitive env vars. |
| 3 | Boundary Keeper | Which adjacent work is excluded? | Service auth (Phase 21), canary (Phase 23), exporter (Phase 24). |
| 4 | Failure Analyst | What would fail verification? | Secret leaked in logs, CI still uses SA key, default compute SA still has broad secretAccessor. |

---

*Phase: 22-c2-secret-manager-migration-planned-see-continuation-roadmap*
*Spec created: 2026-05-19*
*Next step: Read 22-CONTEXT.md, then execute 22-01-PLAN.md when Phase 21 is verified.*
