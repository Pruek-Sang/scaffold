# Phase 20: C1 Secrets & IAM Inventory — Specification

**Created:** 2026-05-17
**Ambiguity score:** 0.14 (gate: ≤ 0.20)
**Requirements:** 8 locked

## Goal

Produce a names-only security inventory that enumerates SCAFFOLD runtime secrets, environment variables, service accounts, IAM bindings, Neon roles, GitHub Secrets/Variables, and local runner credential residue without exposing secret values.

## Background

SCAFFOLD is in a Post-Phase-18 production state. Track A is complete: the Cloud Run frontend is live, CD run `25994723925` completed 9/9 GREEN, and frontend smoke passed 3/3. Track B1 is complete: the 170 golden tests run as a pre-deploy gate. Track C begins with inventory because later hardening phases depend on knowing the current secret and identity surface before changing service authentication or migrating secrets.

Current repository evidence shows three Cloud Run services (`scaffold-gateway`, `scaffold-rag`, `scaffold-web-portal`), GitHub Actions deployment through GCP credentials, Cloud Run environment variables, backend configuration loaded from environment variables, and at least one Cloud Run secret reference for `DATABASE_URL`. Existing state also flags ambiguity around `JWT_SECRET`, default/broad service-account permissions, duplicated database URL locations, and self-hosted runner credential residue.

## Requirements

1. **Cloud Run runtime configuration inventory**: The inventory MUST list environment variable names and secret-reference names for `scaffold-gateway`, `scaffold-rag`, and `scaffold-web-portal`.
   - Current: Cloud Run env var names and some secret refs are scattered across CI/CD workflow files, scratch captures, and live service configuration.
   - Target: A single inventory table lists each Cloud Run service, each environment variable name, each secret-reference name, and the source of evidence.
   - Acceptance: A verifier can locate all three services in the inventory and confirm that secret values are absent.

2. **GitHub Actions secret and variable inventory**: The inventory MUST list GitHub Secrets and GitHub Variables used by workflows by name only.
   - Current: Workflow dependencies include names such as GCP project/service variables and CI/CD secrets, but they are not consolidated into an authoritative document.
   - Target: The inventory includes a GitHub Actions section with separate names-only tables for Secrets and Variables, including workflow references.
   - Acceptance: Every referenced `secrets.*` and `vars.*` key in relevant workflows appears in the inventory or is explicitly marked as intentionally excluded with rationale.

3. **Service account and IAM binding inventory**: The inventory MUST enumerate service accounts and IAM role bindings relevant to deployment and the three Cloud Run services.
   - Current: Deployment uses a GCP service-account credential, but service-account ownership and role bindings are not documented in one place.
   - Target: The inventory lists principal name, role name, resource/scope, associated service, and whether the binding appears over-broad.
   - Acceptance: A verifier can identify the deploy identity, runtime identity for each Cloud Run service, and any broad roles such as project-level editor/admin-style bindings.

4. **Neon role and database connection-location inventory**: The inventory MUST list Neon/PostgreSQL role names and all known connection-string locations without exposing connection strings.
   - Current: Database connection names are present in environment config and CI secrets, while actual Neon roles are not consolidated.
   - Target: The inventory records database role names, connection-string location names, consuming service/workflow, and whether references are duplicated.
   - Acceptance: A verifier can see where database access is configured and whether duplicated `DATABASE_URL`/Neon URL references exist, with all credential values redacted or omitted.

5. **Self-hosted runner credential residue inventory**: The inventory MUST record whether credential files, environment files, or cached auth artifacts are present on the self-hosted runner using names/paths only.
   - Current: The self-hosted WSL2 runner is operational, but credential residue status is not documented.
   - Target: The inventory includes a runner-residue section listing checked locations/patterns, presence/absence, and remediation priority without file contents.
   - Acceptance: A verifier can tell which runner locations were checked and whether any credential residue was found, without seeing secret values.

6. **Risk finding classification**: The inventory MUST flag over-permissioned service accounts, orphaned secrets, duplicated database URL references, and missing rotation owners.
   - Current: These risks are known or suspected but not classified in a durable document.
   - Target: The inventory has a findings section with severity, affected reference name, evidence source, and recommended owner/action category.
   - Acceptance: Each required finding category is either populated or marked `none found` with evidence.

7. **Secret-value safety guarantee**: The inventory MUST NOT contain secret values, credential material, private keys, tokens, database URLs, or reversible sensitive strings.
   - Current: Some raw operational sources may contain values if queried directly.
   - Target: The document stores names, references, paths, hashes only if non-reversible and necessary, and redaction notes.
   - Acceptance: A reviewer can scan the document and confirm there are no plaintext secrets, URLs with passwords, private keys, bearer tokens, or API key values.

8. **Traceability and handoff readiness**: The inventory MUST be sufficient for Phase 21 (service-to-service auth) and Phase 22 (Secret Manager migration) to plan without rediscovering the current secret/IAM surface.
   - Current: Later phases depend on unknown current-state details.
   - Target: Each inventory row includes consumer/service, source system, owner/rotation placeholder, and evidence reference.
   - Acceptance: Phase 21/22 planners can identify the RAG access surface, deployment identity, runtime identities, and secret locations from the inventory alone.

## Boundaries

**In scope:**
- Names-only inventory of Cloud Run runtime environment variables and secret references for `scaffold-gateway`, `scaffold-rag`, and `scaffold-web-portal`.
- Names-only inventory of GitHub Actions Secrets and Variables used by relevant workflows.
- Names-only inventory of GCP service accounts and IAM bindings relevant to deployment and Cloud Run runtime services.
- Names-only inventory of Neon roles and database connection-string locations.
- Names/paths-only check of local self-hosted runner credential residue.
- Findings classification for over-permissioned identities, orphaned secrets, duplicated database URLs, and missing rotation owners.
- Final documentation artifact under `src/docs/` following SCAFFOLD file-placement rules.

**Out of scope:**
- Secret rotation — belongs to Phase 22 or a follow-up remediation phase.
- IAM modifications, service-account creation, or role removal — belongs to Phase 21/22 execution planning.
- Cloud Run service-to-service authentication changes — Phase 21 owns that work.
- Secret Manager migration or `--set-secrets` deployment changes — Phase 22 owns that work.
- Self-hosted runner cleanup/remediation — this phase records residue only; cleanup is a separate operational task.
- Custom domain, CDN, load balancer, or GCS frontend redesign — explicitly excluded by user decision for Track C.

## Constraints

- No secret values may be written to repository files, planning artifacts, logs, or chat output.
- The inventory must use names, references, owners, scopes, and evidence sources only.
- If live cloud/Neon/GitHub queries are unavailable, the document must mark the row as `unable to verify live` instead of guessing.
- Any scratch command output that could include values must be redacted before preservation.
- Final durable documentation must live under `src/docs/`; temporary command output must live under `scratch/`.

## Acceptance Criteria

- [ ] A durable inventory document exists under `src/docs/` and is linked from the Phase 20 verification notes.
- [ ] The document includes names-only Cloud Run runtime configuration for `scaffold-gateway`, `scaffold-rag`, and `scaffold-web-portal`.
- [ ] The document includes all relevant GitHub `secrets.*` and `vars.*` references by name only.
- [ ] The document includes service accounts and IAM bindings relevant to deploy/runtime access, including broad-role findings when present.
- [ ] The document includes Neon roles and database connection-string locations by name/reference only.
- [ ] The document includes a local runner credential-residue section with checked locations/patterns and presence/absence results.
- [ ] The findings section covers over-permissioned identities, orphaned secrets, duplicated database URLs, and missing rotation owners, or marks each category `none found` with evidence.
- [ ] A reviewer confirms the document contains no plaintext secret values, private keys, bearer tokens, API key values, or database URLs with credentials.

## Ambiguity Report

| Dimension           | Score | Min   | Status | Notes |
|---------------------|-------|-------|--------|-------|
| Goal Clarity        | 0.90  | 0.75  | ✓      | Inventory-only goal is specific and measurable. |
| Boundary Clarity    | 0.70  | 0.70  | ✓      | Scope is tight; remediation is explicitly out of scope. |
| Constraint Clarity  | 1.00  | 0.65  | ✓      | Names-only/no-values constraint is absolute. |
| Acceptance Criteria | 0.85  | 0.70  | ✓      | Pass/fail inventory checks are explicit. |
| **Ambiguity**       | 0.14  | ≤0.20 | ✓      | Gate passed in `--auto` mode. |

## Interview Log

| Round | Perspective | Question summary | Decision locked |
|-------|-------------|------------------|-----------------|
| 1 | Researcher (`--auto`) | What exists today related to Phase 20? | Three Cloud Run services, GitHub Actions secrets/vars, backend env config, Cloud Run secret refs, Neon URL references, and self-hosted runner context exist but are not consolidated. |
| 2 | Simplifier (`--auto`) | What is the minimum viable scope? | Produce a names-only inventory document with required risk findings; do not remediate anything. |
| 3 | Boundary Keeper (`--auto`) | What is explicitly not this phase? | No secret rotation, IAM changes, service-to-service auth, Secret Manager migration, or runner cleanup. |
| 4 | Failure Analyst (`--auto`) | What would make verification reject this phase? | Any leaked secret value, missing service/workflow coverage, undocumented IAM/Neon surface, or absent findings classification. |

---

*Phase: 20-c1-secrets-iam-inventory-planned*
*Spec created: 2026-05-17*
*Next step: /gsd-discuss-phase 20 — implementation decisions for how to safely gather and redact the inventory.*
