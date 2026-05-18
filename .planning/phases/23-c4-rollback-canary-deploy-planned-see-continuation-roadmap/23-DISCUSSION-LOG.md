# Phase 23: C4 Rollback & Canary Deployment — Discussion Log

**GSD command:** manual GSD (OpenCode mode — gsd-sdk not available)
**Date:** 2026-05-19
**Method:** Auto-derived from existing artifacts (21-ROADMAP-TO-24.md, 21-01-PLAN.md patterns)

---

## Round 1 — User Request

**User said:** "Run the manual GSD planning procedure for SCAFFOLD Phases 22-24 by creating future planning artifacts only."

**Phase 23 scope confirmed:** Add rollback/canary deployment safety for Cloud Run services and CI/CD, with manual approval/safe rollback and evidence.

## Discussion Summary

Since no interactive `gsd:discuss-phase` was available, decisions derived from:

1. **21-ROADMAP-TO-24.md** — established C4 deliverables and verification gates.
2. **Phase 21/22 IaC patterns** — IaC-as-script under `src/deploy/infra/`.
3. **Existing CD workflow** — needed refactoring.

### Key Decisions

| Decision | Rationale |
|----------|-----------|
| Canary starts with scaffold-web-portal (nginx static) | Lowest risk; verifies canary mechanism before applying to Gateway/RAG |
| Deploy with `--no-traffic` → `update-traffic LATEST=10` | `--no-traffic` creates revision without serving; safe |
| Composite action for deploy steps | Eliminates YAML duplication; single maintenance point |
| `--to-revisions` with explicit names, not relative percentages | Avoids ambiguity during concurrent deploys |
| Capture pre-deploy revision for rollback target | Ensures we always know what to roll back to |
| Automated rollback on smoke failure | No `continue-on-error: true` — rollback is fail-stop |
| No application code changes | C4 is CI/CD infrastructure only |

### Questions Raised (Unresolved)

| Question | Status |
|----------|--------|
| Should canary be per-service or global? | Per-service is safer; can enable incrementally |
| How long should canary hold be? | 120s default; configurable via variable |
| Should rollback be tested against production? | Use `--dry-run` on a non-production day |
| What happens if rollback target revision uses old env vars? | Rollback must re-apply the same `--update-env-vars` as original deploy |

---

*Phase: 23-c4-rollback-canary-deploy-planned-see-continuation-roadmap*
*Discussion logged: 2026-05-19*
