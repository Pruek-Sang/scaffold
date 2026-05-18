# Phase 23: C4 Rollback & Canary Deployment — Context

**Gathered:** 2026-05-19 (OpenCode mode — auto-derived from existing artifacts)
**Status:** Ready for planning (BLOCKED until Phase 22 verified)
**Prerequisite:** Phase 22 verified (Secret Manager migration complete, WIF CI active).

<domain>
## Phase Boundary

Phase 23 adds safe deployment infrastructure: rollback script, canary traffic splitting, configurable canary duration, automated rollback on smoke failure, and CD YAML refactoring. It is a CI/CD/infrastructure-only phase — no application code changes.

Execution is BLOCKED until Phase 22 is verified because:
1. Rollback must work with Secret Manager references (Phase 22 deliverable).
2. Canary must work with WIF-based CI (Phase 22 deliverable).
3. Rolled-back services must retain secret access via dedicated SAs (Phase 22 deliverable).
</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**6 requirements are locked.** See `23-SPEC.md` for full requirements, boundaries, and acceptance criteria.

Downstream agents MUST read `23-SPEC.md` before planning or implementing.
</spec_lock>

<decisions>
## Implementation Decisions

### Rollback Script
- **D-01:** Single script `src/deploy/infra/rollback.sh` accepts `<service>` and `<revision>` positional args. If `<revision>` is `previous`, it fetches the previous revision from `gcloud run revisions list` sorted by creation timestamp.
- **D-02:** The script MUST use `--to-revisions=<revision>=100`, not relative percentages — avoids ambiguity during concurrent deploys.
- **D-03:** The script includes `--dry-run` support via a `--dry-run` flag for testing without mutation.
- **D-04:** The script validates that the target revision exists before running the traffic update.

### Canary Steps
- **D-05:** Deploy with `--no-traffic` flag so the new revision exists but serves 0% traffic. Then `update-traffic --to-revisions=LATEST=10` to shift 10% to the new revision.
- **D-06:** Use `LATEST` for the new revision traffic target (Cloud Run resolves LATEST to the most recently deployed revision).
- **D-07:** Canary hold time uses `sleep` with value from `CANARY_DURATION_SECONDS` env var (default 120).
- **D-08:** Smoke tests run during the canary period. If any fail, rollback is triggered immediately (no need to wait for full hold time).

### Automated Rollback
- **D-09:** Before deploying, capture the current 100% revision name (via `gcloud run services describe`). Store it for rollback.
- **D-10:** On smoke test failure, call `rollback.sh <service> <pre-deploy-revision>`. Then exit non-zero.
- **D-11:** Rollback command output is logged to CD workflow step output for traceability.

### CD Refactoring
- **D-12:** Create a composite action at `.github/actions/deploy-cloud-run/action.yml` that encapsulates:
  - Capture current revision
  - Run IaC prerequisites (Phase 21/22 scripts)
  - `gcloud run deploy` with all parameters
  - Canary traffic steps
  - Smoke tests
  - Full traffic migration or rollback
- **D-13:** The composite action is reusable across all 3 services (gateway, RAG, web portal) with different parameters.

### Rollout Order
- **D-14:** Deploy the composite action and rollback script first (no behavioral change to current deploy). Then add canary steps one service at a time, starting with `scaffold-web-portal` (lowest risk because it's static nginx).
</decisions>

<canonical_refs>
## Canonical References

### Phase 23 Artifacts
- `23-SPEC.md`
- `23-RESEARCH.md`
- `23-DISCUSSION-LOG.md`

### Prerequisite Phases
- `.planning/phases/22-c2-secret-manager-migration-planned-see-continuation-roadmap/`
- `.planning/phases/21-c3-service-to-service-auth-planned/21-ROADMAP-TO-24.md`

### Deployment
- `.github/workflows/ci-cd.yml` — current deploy structure
- `.github/actions/` — location for new composite action
- `src/deploy/infra/configure_rag_service_auth.sh` — existing IaC pattern

### Governance
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
</canonical_refs>

<code_context>
## Existing Code Insights

### CI/CD Structure
- Current CD deploys gCloud commands inline for each service with duplicated parameters.
- Each service deploy is ~15-20 lines of YAML with `gcloud run deploy` + health check.
- After Phase 22, each deploy includes: `--update-secrets`, `--update-env-vars`, `--service-account`, `--region`, `--platform=managed`, `--quiet`.
- There is no composite action or shared deploy template today.

### Health Checks
- Gateway: `/health` (liveness), `/health/ready` (readiness checks DB).
- RAG: `/health` (liveness, container-internal).
- Web Portal: nginx health check via HTTP 200.
- CD currently does a direct `curl` after deploy for Gateway and Web Portal, and `gcloud run revisions list` for RAG (Phase 21 change).
</code_context>

<specifics>
## Specific Ideas

- Canary starts with `scaffold-web-portal` (nginx static — lowest blast radius).
- Rollback script should be tested with `--dry-run` before enabling canary.
- Canary duration default of 120 seconds is conservative — adjust after observing first few canary deploys.
- Smoke tests during canary are the same as existing post-deploy smokes.
</specifics>

<deferred>
## Deferred Ideas

- Multi-region rollback — single-region only for now.
- GCP Cloud Deploy or Spinnaker integration — overkill for current scale.
- Traffic mirroring (shadow traffic) — Phase 23 uses percentage-based canary.
- Feature flags for canary-per-service — `CANARY_ENABLED` bool variable per service can be added later.
</deferred>

---

*Phase: 23-c4-rollback-canary-deploy-planned-see-continuation-roadmap*
*Context gathered: 2026-05-19*
*BLOCKED until Phase 22 verified.*
