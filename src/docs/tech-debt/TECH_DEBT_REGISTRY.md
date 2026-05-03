# Tech Debt Registry — SCAFFOLD

> Decisions deferred, features designed but not built, and known shortcuts.
> Review before each milestone to decide what to promote.

---

## Active Debt

### TD-001: In-House Code Muncher (jcodemunch Replacement)

| Field | Value |
|-------|-------|
| **Status** | 🟡 Deferred — not worth building now |
| **Design doc** | `src/docs/50_LLM_WIKI/in-house-code-muncher-design.md` |
| **Decision date** | 2026-05-03 |
| **Deferred until** | Codebase exceeds ~1000+ files OR review token costs become dominant bottleneck |
| **Why deferred** | Current `read offset` + `grep` + `summary` flow covers 90%+ of token savings. Building 5-tool MCP server for marginal 10-20% gain is overkill. |
| **What we use instead** | `read` with offset/limit, `grep`, Cipher's own summarization before review |
| **Reserved path** | `src/ai/mcp/code_muncher_server.py` |

---

### TD-002: CI/CD Hardening and Production Deploy Completion

| Field | Value |
|-------|-------|
| **Status** | 🟡 Active — CI usable, CD not production-complete |
| **Source** | CI/CD implementation review after `ci-required.yml` and `ci-cd.yml` creation |
| **Decision date** | 2026-05-03 |
| **Affected files** | `.github/workflows/ci-required.yml`, `.github/workflows/ci-cd.yml`, `.github/workflows/ci.yml`, `src/frontend/package.json` |
| **Why deferred** | Current priority is to establish a working PR gate and deploy skeleton. Production deploy target and final release strategy are not decided yet. |
| **Risk if ignored** | CI confusion, non-deterministic frontend installs, incomplete deploy automation, unsafe production schema rollout, and weaker supply-chain guarantees. |

#### Debt Items

1. **Remove or disable legacy CI workflow**
   - Old workflow still exists at `.github/workflows/ci.yml`.
   - Risk: duplicate CI runs, branch protection confusion, and unclear required checks.
   - Target fix: delete/disable old workflow after confirming `ci-required.yml` is the required PR gate.

2. **Add GitHub Actions static validation**
   - Current workflows do not run `actionlint`.
   - Risk: YAML/expression mistakes only surface after push.
   - Target fix: add an `actionlint` job to `ci-required.yml`.

3. **Make frontend dependency installation deterministic**
   - Current pipeline uses `npm install` because no `package-lock.json` is committed.
   - Risk: CI can drift when transitive dependency versions change.
   - Target fix: generate and commit `src/frontend/package-lock.json`, then switch CI/CD back to `npm ci`.

4. **Decide real deployment target**
   - `ci-cd.yml` deploy job is currently a structured placeholder.
   - Risk: pipeline is CD-shaped but not actual continuous delivery.
   - Target fix: choose one target: Cloud Run, VPS + Docker Compose, Kubernetes, or another platform.

5. **Add staging/production migration strategy**
   - CI validates Alembic migrations against a service container, but deploy does not yet run migrations against staging/production Neon.
   - Risk: application deploy can race ahead of schema changes and fail at runtime.
   - Target fix: add gated Alembic migration step before app rollout, with rollback policy documented.

6. **Separate real integration tests from production database**
   - Current CI/CD design discussion allows real DB/API integration tests, but the safe target database is not finalized.
   - Risk: CI or integration tests can accidentally write destructive test data into production, repeating the class of failure already experienced in sigma-alpha.
   - Target fix: create a dedicated Neon CI branch or staging database for live integration tests; reserve production DB access for post-deploy smoke tests that are read-only or explicitly transaction-scoped.

7. **Harden Trivy action pinning**
   - Trivy currently uses `aquasecurity/trivy-action@master`.
   - Risk: mutable action reference can change behavior without review.
   - Target fix: pin to a version tag or commit SHA during security hardening.

8. **Make SARIF upload fork-safe**
   - SARIF upload requires `security-events: write` and may fail on untrusted fork PRs.
   - Risk: external PRs can fail for permission reasons unrelated to code quality.
   - Target fix: guard SARIF upload with trusted-context conditions.

9. **Scan production images before publishing deployment tags**
   - Current CD pushes images to GHCR before blocking Trivy scan.
   - Risk: vulnerable images can exist in registry even if deploy is stopped.
   - Target fix: scan local image before push or push quarantine tags first, then promote tags after scan passes.

10. **Finalize branch protection rules**
   - Required GitHub check should point to `ci-pass` from `ci-required.yml`.
   - Risk: old/incorrect checks may allow bad merges or block good PRs.
   - Target fix: configure branch protection after first successful workflow run.

#### Promotion Trigger

Promote TD-002 to active implementation when either:
- deploy target is selected, OR
- first production/staging deployment is scheduled, OR
- branch protection is being finalized for `main` / `develop`.

---

## Resolved Debt

*None yet — project is early stage.*

---

## Review Schedule

- **Before Phase 4 (Discipline Runtime):** Review TD-001 — codebase growing, worth it yet?
- **Before Phase 6 (Drawing/Export):** Full tech debt audit before production readiness
