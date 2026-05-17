# Phase 20: C1 Secrets & IAM Inventory - Context

**Gathered:** 2026-05-17
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 20 produces a names-only security inventory for SCAFFOLD's production secret, environment-variable, identity, IAM, Neon, GitHub Actions, and self-hosted runner credential surface. It does not rotate secrets, change IAM, change service authentication, migrate secrets, or clean the runner.

</domain>

<spec_lock>
## Requirements (locked via SPEC.md)

**8 requirements are locked.** See `20-SPEC.md` for full requirements, boundaries, and acceptance criteria.

Downstream agents MUST read `20-SPEC.md` before planning or implementing. Requirements are not duplicated here.

**In scope (from SPEC.md):**
- Names-only inventory of Cloud Run runtime environment variables and secret references for `scaffold-gateway`, `scaffold-rag`, and `scaffold-web-portal`.
- Names-only inventory of GitHub Actions Secrets and Variables used by relevant workflows.
- Names-only inventory of GCP service accounts and IAM bindings relevant to deployment and Cloud Run runtime services.
- Names-only inventory of Neon roles and database connection-string locations.
- Names/paths-only check of local self-hosted runner credential residue.
- Findings classification for over-permissioned identities, orphaned secrets, duplicated database URLs, and missing rotation owners.
- Final documentation artifact under `src/docs/` following SCAFFOLD file-placement rules.

**Out of scope (from SPEC.md):**
- Secret rotation — belongs to Phase 22 or a follow-up remediation phase.
- IAM modifications, service-account creation, or role removal — belongs to Phase 21/22 execution planning.
- Cloud Run service-to-service authentication changes — Phase 21 owns that work.
- Secret Manager migration or `--set-secrets` deployment changes — Phase 22 owns that work.
- Self-hosted runner cleanup/remediation — this phase records residue only; cleanup is a separate operational task.
- Custom domain, CDN, load balancer, or GCS frontend redesign — explicitly excluded by user decision for Track C.

</spec_lock>

<decisions>
## Implementation Decisions

### Inventory Artifact Shape
- **D-01:** The durable output should be one primary document at `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md` so all hardening knowledge remains under `src/docs/` per `AGENTS.md`.
- **D-02:** The document should use tables grouped by source system: Cloud Run services, GitHub Actions, GCP IAM/service accounts, Neon/PostgreSQL, self-hosted runner residue, and findings.
- **D-03:** Each inventory row should include name/reference, consumer/service, source system, evidence source, owner/rotation placeholder, verification status, and notes. It must never include secret values.

### Redaction and Evidence Handling
- **D-04:** Treat redaction as the primary invariant: no plaintext API keys, tokens, database URLs, private keys, bearer tokens, or reversible sensitive strings may be persisted in docs, planning artifacts, scratch files, or chat.
- **D-05:** Any temporary collection output must be written only under `scratch/` and must be redacted before being referenced by the durable inventory.
- **D-06:** If a source cannot be verified live, the inventory should explicitly mark `unable to verify live` rather than infer or fabricate values.

### Source Coverage
- **D-07:** Planning must cover these source systems at minimum: GitHub Actions workflows, Cloud Run service configuration, GCP IAM policy/service accounts, Neon roles/connection locations, backend configuration, frontend build configuration, Docker build/runtime env declarations, and self-hosted runner credential residue locations.
- **D-08:** Repository-derived names and live-cloud-derived names should be distinguishable in the inventory so later phases know whether a finding came from source code, CI config, or deployed infrastructure.

### Findings and Handoff to Later Phases
- **D-09:** Findings must be classified using at least these categories: over-permissioned identity, orphaned secret, duplicated database URL/reference, missing rotation owner, unclear secret provenance, and runner credential residue.
- **D-10:** Each finding should include a target follow-up phase when obvious: Phase 21 for service-to-service auth / RAG exposure, Phase 22 for Secret Manager migration / rotation, or separate operations follow-up for runner cleanup.
- **D-11:** The output should be conservative: inventory and classification only. Any remediation command belongs to later phases and must not be executed in Phase 20.

### Claude's Discretion
Auto mode was used. Cipher selected conservative defaults that maximize auditability and minimize leak risk: names-only tables, explicit evidence references, redacted scratch handling, and no remediation in this phase.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### GSD Phase Artifacts
- `.planning/phases/20-c1-secrets-iam-inventory-planned/20-SPEC.md` — Locked requirements, boundaries, constraints, and acceptance criteria for Phase 20.
- `.planning/ROADMAP.md` — Phase 20-24 Track C ordering, dependencies, and UAT criteria.
- `.planning/STATE.md` — Current production/deployment state and known risks.
- `.planning/REQUIREMENTS.md` — High-level project requirements; no direct secret inventory spec, but provides security context.
- `.planning/PROJECT.md` — Locked project decisions and system context.

### Repository Policy
- `AGENTS.md` — File placement, no-secret, and GSD orchestration rules.

### CI/CD and Secrets/Variables Surface
- `.github/workflows/ci-cd.yml` — Deployment workflow, GitHub `vars.*` / `secrets.*` references, Cloud Run env updates, frontend build arg.
- `.github/workflows/ci-required.yml` — Required CI workflow; uses live/coverage secrets.
- `.github/workflows/ci-nightly.yml` — Nightly workflow; uses live Neon and AI provider secrets.
- `.github/workflows/nightly-rag-eval.yml` — RAG eval workflow; uses GCP auth to discover live gateway URL.

### Application Configuration Surface
- `.env.example` — Local environment variable template and names-only configuration surface.
- `src/backend/app/core/config.py` — Backend settings model and environment variable names.
- `Docker/Dockerfile.frontend-cloudrun` — Frontend build argument / runtime env surface.
- `Docker/Dockerfile.backend` — Backend container runtime env declarations.
- `Docker/Dockerfile.rag` — RAG container runtime env declarations.

### Existing Scratch Evidence (values must remain redacted)
- `scratch/gateway_env.txt` — Prior names-only gateway env/secretRef capture; must be checked for accidental values before reuse.
- `scratch/gateway_env_full.json` — Prior raw/structured gateway env capture; must not be copied into docs unless fully redacted.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- Existing CI/CD workflows already enumerate many GitHub variable and secret names through `${{ vars.* }}` and `${{ secrets.* }}` references.
- `src/backend/app/core/config.py` centralizes backend configuration names and helps distinguish secret-bearing settings from ordinary runtime config.
- Existing scratch files may provide prior Cloud Run environment captures, but they require strict redaction review before reuse.

### Established Patterns
- Durable documentation belongs under `src/docs/`.
- Temporary collection output belongs under `scratch/`.
- Planning artifacts belong under `.planning/phases/<phase>/`.
- Deployment uses GitHub Actions and Cloud Run in `asia-southeast1`.
- Cloud Run env updates use `--update-env-vars`, not destructive replacement, to preserve secret-backed env vars.

### Integration Points
- Phase 21 will consume the RAG service exposure and service-account/IAM findings.
- Phase 22 will consume secret location, ownership, duplication, and rotation-owner findings.
- Branch protection and runner credential residue are operational risks but remediation is outside Phase 20.

</code_context>

<specifics>
## Specific Ideas

No additional user-specific implementation preference was provided during discuss-phase beyond the existing locked decisions: do not lower test rigor, do not leak secrets, keep heavy verification off local Drive C, and exclude C6 custom-domain/CDN work.

</specifics>

<deferred>
## Deferred Ideas

- Secret rotation — Phase 22 or later remediation.
- IAM role changes / least-privilege enforcement — Phase 21/22 planning and execution.
- Cloud Run service-to-service auth — Phase 21.
- Secret Manager migration — Phase 22.
- Runner cleanup/remediation — separate operations task after inventory.
- GCS+LB+CDN/custom domain — excluded by user decision, not a Track C phase.

</deferred>

---

*Phase: 20-c1-secrets-iam-inventory-planned*
*Context gathered: 2026-05-17*
