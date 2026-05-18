# Phase 22: C2 Secret Manager Migration - Context

**Gathered:** 2026-05-19 (OpenCode mode — auto-derived from existing artifacts)
**Status:** Ready for planning (BLOCKED until Phase 21 verified)
**Prerequisite:** Phase 21 must be verified, deployed, live-smoke-confirmed.

<domain>
## Phase Boundary

Phase 22 migrates SCAFFOLD application secrets to Google Cloud Secret Manager, consolidates service account secret access, establishes Workload Identity Federation for CI, documents rotation policy, and audits orphaned secrets. It does NOT change service-to-service auth, add canary deploy, create exporter workers, or clean runner credentials.

Execution is BLOCKED until Phase 21 is verified (direct RAG 403 confirmed, Gateway-to-RAG auth live, existing quality gates green).
</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**7 requirements are locked.** See `22-SPEC.md` for full requirements, boundaries, and acceptance criteria.

Downstream agents MUST read `22-SPEC.md` before planning or implementing.

**In scope (from SPEC.md):**
- Cloud Run secret reference consistency across all 3 services.
- Service account secret access scoping (not default compute SA).
- CI secret access via Workload Identity Federation.
- Secret rotation policy document.
- Orphaned secret audit and cleanup.
- Rollback plan.

**Out of scope (from SPEC.md):**
- Service-to-service auth changes — Phase 21.
- Rollback/canary infrastructure — Phase 23.
- Exporter worker — Phase 24.
- C6 hosting — excluded by user.
- Runner credential cleanup — separate ops.
- Broad IAM least-privilege beyond secret access.
</spec_lock>

<decisions>
## Implementation Decisions

### Secret Manager Key Management
- **D-01:** Create or use existing secrets per-env-var, not per-service composite. Each Secret Manager secret holds exactly one env var value.
- **D-02:** Secret versions are explicit (`:1`, `:2`). Do NOT use `LATEST` in Cloud Run `--update-secrets` references to prevent breaking on version increment.
- **D-03:** Gateway secrets (`scaffold-database-url`, `scaffold-secret-key`) already exist. Create new secrets for RAG-specific values.
- **D-04:** All new secrets follow naming convention `scaffold-<purpose>` (e.g., `scaffold-rag-database-url`, `scaffold-google-api-key`).

### Service Account Access Model
- **D-05:** `scaffold-gateway-sa` (created in Phase 21) gets `secretmanager.secretAccessor` on gateway secrets.
- **D-06:** Create `scaffold-rag-sa` as the dedicated RAG runtime identity. Gate it with `secretmanager.secretAccessor` on RAG secrets. Deploy RAG with `--service-account=scaffold-rag-sa`.
- **D-07:** After dedicated SAs have scoped access, remove `secretmanager.secretAccessor` from the default compute SA at the project level. Do NOT yet remove `roles/editor` (broad deprivation belongs in a follow-up IAM least-privilege phase after Phase 24 review).
- **D-08:** Use `gcloud secrets add-iam-policy-binding` per-secret rather than project-level binding for runtime SAs.

### CI Migration
- **D-09:** Prefer Workload Identity Federation (WIF) over SM-based CI access. WIF eliminates the long-lived `GCP_SA_KEY` GitHub Secret entirely.
- **D-10:** Create a dedicated CI runner SA (`scaffold-ci-sa`) for WIF. Grant it limited access: `run.admin`, `artifactregistry.writer`, `iam.serviceAccountUser` (to act-as runtime SAs), and `secretmanager.secretAccessor` on CI-needed secrets only.
- **D-11:** NEON_DATABASE_URL for CI can remain as a GitHub Secret until WIF is proven; then migrate to SM with the CI runner SA as accessor.

### Secret Rotation
- **D-12:** Rotation policy document at `src/docs/hardening/SECRET_ROTATION_POLICY.md` follows the same pattern as C1 inventory: names only, owner/cadence/procedure/rollback.
- **D-13:** At minimum, document: DATABASE_URL (quarterly), SECRET_KEY (quarterly), GOOGLE_API_KEY (monthly), CODECOV_TOKEN (yearly).
- **D-14:** Rotation procedures must be executable by a human operator without automation dependencies (i.e., `gcloud secrets versions add` + `gcloud run deploy --update-secrets`).

### Orphaned Secret Audit
- **D-15:** Audit all 13 secrets from Phase 20 inventory section 8. Classify each as ACTIVE (referenced by Cloud Run or CI), ORPHANED_DELETED (safe to delete with evidence), or ORPHANED_RETAINED (retained with documented rationale).
- **D-16:** For orphaned secrets with sigma/spec/supabase prefixes: inspect CI workflow definitions to see if they are referenced anywhere. If not, flag for deletion but retain for 30 days with a retention note.

### Rollout and Risk
- **D-17:** Execute in waves: (1) IaC/scripts for SA + IAM, (2) secret creation + RAG migration, (3) CI migration, (4) rotation policy + orphan audit, (5) verification.
- **D-18:** Each wave is independently reversible. No wave should leave production in a state where secrets are inaccessible.
- **D-19:** Use `gcloud run deploy --update-secrets` alongside existing `--update-env-vars` — Cloud Run replaces env vars destructively if not explicitly included in the same command.

### Verification
- **D-20:** Post-migration verification uses `gcloud run services describe` to confirm secret references, not application logging (to avoid secret leak).
- **D-21:** CI verification runs a full pipeline GREEN after WIF migration before marking CI migration complete.
- **D-22:** All code/config deliverables include a review packet per `REVIEW_PACKET_CONTRACT.md`.
</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase 22 Artifacts
- `.planning/phases/22-c2-secret-manager-migration-planned-see-continuation-roadmap/22-SPEC.md`
- `.planning/phases/22-c2-secret-manager-migration-planned-see-continuation-roadmap/22-RESEARCH.md`
- `.planning/phases/22-c2-secret-manager-migration-planned-see-continuation-roadmap/22-DISCUSSION-LOG.md`

### Prerequisite Phase 21
- `.planning/phases/21-c3-service-to-service-auth-planned/21-ROADMAP-TO-24.md`
- `.planning/phases/21-c3-service-to-service-auth-planned/21-SPEC.md`
- `.planning/phases/21-c3-service-to-service-auth-planned/21-CONTEXT.md`

### Phase 20 Inventory (Source of Truth for Current Secret State)
- `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md`
- `.planning/phases/20-c1-secrets-iam-inventory-planned/20-UAT.md`

### Deployment Configuration
- `.github/workflows/ci-cd.yml` — current deploy flags, env vars, secret references
- `src/backend/app/core/config.py` — all env var names the application expects
- `src/deploy/infra/configure_rag_service_auth.sh` — Phase 21 IaC script (pattern to follow for Phase 22 IaC)

### Governance
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `.planning/ROADMAP.md` (Phase 22 section)
- `.planning/STATE.md`
- `.planning/PROJECT.md`
</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- Phase 21's `src/deploy/infra/configure_rag_service_auth.sh` provides the IaC-as-script pattern that Phase 22 should follow for SA creation, IAM binding, and secret access configuration.
- The existing `--update-secrets` usage in `ci-cd.yml` for Gateway (DATABASE_URL, SECRET_KEY) provides the deployment pattern that Phase 22 must extend to RAG and possibly Web Portal.

### Established Patterns
- IaC-as-script under `src/deploy/infra/` with gcloud commands, `set -euo pipefail`, and idempotence via describe-before-create.
- CD workflow references GitHub Variables (`vars.*`) for non-secret configuration and Cloud Run env vars for runtime config.

### Integration Points
- `ci-cd.yml` deploy-rag and deploy-gateway sections must add `--update-secrets` flags alongside existing `--update-env-vars`.
- `ci-required.yml` and `ci-nightly.yml` CI workflows must switch from `secrets.GCP_SA_KEY` to WIF auth.
- WIF configuration requires GCP IAM + GitHub OIDC provider setup — a new IaC script in `src/deploy/infra/`.
</code_context>

<specifics>
## Specific Ideas

- All execution is BLOCKED until Phase 21 verification completes (go/no-go gate in 21-ROADMAP-TO-24.md).
- User prioritizes safety over speed: each wave is independently reversible.
- CI migration to WIF is preferred over maintaining `GCP_SA_KEY` because the long-lived SA key is itself a credential risk.
- The RAG SA creation in Phase 22 may reuse patterns from Phase 21's Gateway SA creation.
</specifics>

<deferred>
## Deferred Ideas

- Broad default compute SA deprivation (`roles/editor` removal) — requires separate planning across all services. Note F-02 severity but defer until after Phase 24 review.
- Terraform migration — Phase 22 uses IaC-as-script (matching Phase 21 pattern). Terraform is a future concern.
- Full secrets auto-rotation via Google Cloud Scheduler — document manual rotation procedures only.
- Encryption at rest key management (CMEK) — out of scope for Track C.
</deferred>

---

*Phase: 22-c2-secret-manager-migration-planned-see-continuation-roadmap*
*Context gathered: 2026-05-19*
*BLOCKED until Phase 21 verified.*
