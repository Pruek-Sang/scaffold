# Phase 22: C2 Secret Manager Migration — Discussion Log

**GSD command:** manual GSD (OpenCode mode — gsd-sdk not available)
**Date:** 2026-05-19
**Method:** Auto-derived from existing artifacts (21-ROADMAP-TO-24.md, Phase 20 inventory, CONTINUATION ROADMAP, 21-01-PLAN.md pattern)

---

## Round 1 — User Request

**User said:** "Run the manual GSD planning procedure for SCAFFOLD Phases 22-24 by creating future planning artifacts only: SPEC.md, CONTEXT.md, RESEARCH.md, PLAN.md, and DISCUSSION-LOG.md for each phase."

**Phase 22 scope confirmed:** C2 Secret Manager Migration — migrate runtime secret usage to Google Secret Manager without leaking values, preserve env var names, update CI/CD deploy secret references, add smoke/tests/docs/rollback.

## Discussion Summary

Since no interactive `gsd:discuss-phase` was available in this OpenCode runtime, decisions were derived from:

1. **21-ROADMAP-TO-24.md** — established C2 scope, verification gates, deliverables, risks, go/no-go criteria.
2. **Phase 20 inventory** (`src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md`) — F-indices F-02 through F-10 define the specific secret problems to solve.
3. **Phase 21 CONTEXT.md** — established patterns (IaC-as-script, fail-closed, review packets) that Phase 22 inherits.
4. **ROADMAP.md Track C section** — dependency ordering (Phase 21 verified → Phase 22).

### Key Decisions

| Decision | Rationale |
|----------|-----------|
| All execution BLOCKED until Phase 21 verified | Continuation roadmap go/no-go gate; no safe migration without first securing service auth |
| Create RAG-dedicated `scaffold-rag-sa` | Matches Phase 21 Gateway SA pattern; enables scoped secret access |
| Prefer WIF over `GCP_SA_KEY` GitHub Secret | Eliminates long-lived credential entirely |
| Per-secret IAM binding, not project-level | Least-privilege principle; avoids granting broad access to compute SA |
| Do NOT yet remove compute SA `roles/editor` | Too broad for a secret-migration phase; belongs in follow-up IAM review |
| IaC-as-script under `src/deploy/infra/` | Matches Phase 21 pattern; scriptable from CD; migratable to Terraform later |
| Review packet per `REVIEW_PACKET_CONTRACT.md` | Governance gate for all code/config deliverables |

### Questions Raised (Unresolved)

| Question | Status |
|----------|--------|
| Should `scaffold-web-portal` get any secret references (it has no runtime env vars today)? | Deferred — frontend is static nginx; no runtime secrets needed |
| Should CI use WIF first or SM accessor first? | Prefer WIF as the durable solution; SM accessor can be interim |
| How to verify orphaned secret cleanup without breaking CI? | Check each sigma/spec/supabase secret against workflow references; retain 30 days with documented rationale |

---

*Phase: 22-c2-secret-manager-migration-planned-see-continuation-roadmap*
*Discussion logged: 2026-05-19*
