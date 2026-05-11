# SCAFFOLD Current Implementation Matrix

> Snapshot date: 2026-05-11  
> Scope: local `main` in `D:\Linux_Work\SCAFFOLD` plus the current uncommitted Phase 10/15 working tree.  
> This is an alignment document only. It does not claim deployment readiness.

## Summary

The root Roadmap and older State notes are partly stale. Local `main` now contains substantial backend foundation beyond Phase 8, and the current working tree contains uncommitted Phase 10 frontend and Phase 15 AI governance work.

Use this matrix to decide the next practical task without confusing historical roadmap text with current code.

## Implementation Matrix

| Area | Current local status | Evidence paths | Notes |
|---|---|---|---|
| Database migrations | Up to `012_ai_governance` exists locally | `src/database/migrations/versions/001_wave_0_foundation.py` through `012_ai_governance.py` | `012` is part of the uncommitted Phase 15 working tree. |
| Auth and sessions | Implemented | `src/backend/app/api/auth.py`, `src/backend/app/api/sessions.py`, `src/backend/app/auth/`, `src/backend/app/services/auth.py` | Access token body + refresh cookie pattern exists. Frontend now keeps access token in memory only. |
| TOTP | Implemented | `src/backend/app/api/totp.py`, `src/backend/app/services/totp_service.py`, `src/database/migrations/versions/008_auth_totp_fields.py` | Engineer 2FA foundation exists. |
| RBAC | Implemented at route dependency layer | `src/backend/app/auth/dependencies.py`, route files under `src/backend/app/api/` | Role names in code include `Project Owner`, `Engineer`, and `Contractor`; some older docs mention `Design Engineer`. |
| Rate limit and CORS | Implemented baseline | `src/backend/app/middleware/rate_limit.py`, `src/backend/main.py`, `src/backend/app/models/ops_security.py` | Redis worker/rate limit promotion remains deferred under TD-004. |
| API CRUD foundation | Implemented for core resources | `projects.py`, `floors.py`, `rooms.py`, `elements.py`, `specs.py`, `catalog.py`, `conversations.py` | Includes pagination/filter/sort helpers where current route supports them. |
| Project command surface | Implemented read endpoints | `src/backend/app/api/project_surface.py` | Frontend consumes validation/export/review-task counts for dashboards. |
| OpenAPI freeze | Artifact exists | `src/docs/openapi/scaffold-v1.0.0.json` | Drift enforcement should be revisited before ship. |
| Spec runtime | Implemented foundation | `src/backend/app/services/spec_service.py`, `src/backend/app/api/specs.py`, `010_model_runtime.py` | Versioning and event emission exist; sign-off enforcement still belongs to later review/sign-off phases. |
| Assumption lifecycle | Implemented foundation | `src/backend/app/services/assumption_service.py`, `src/backend/app/api/assumptions.py` | Supports status transitions for model assumptions. |
| Sign-off data model/routes | Implemented stub/foundation | `src/backend/app/api/sign_offs.py`, `src/backend/app/schemas/sign_off.py`, `010_model_runtime.py` | Full engineer sign-off lock/liability workflow is Phase 18. |
| Validation engine | Implemented foundation | `src/backend/app/services/validation/engine.py`, `src/backend/app/api/validation.py` | Diff validation route exists; full production validation coverage still depends on UAT depth. |
| LOD/default values | Implemented DB foundation | `src/database/migrations/versions/011_lod_level_and_defaults.py`, `src/backend/app/models/bim_core.py` | `DefaultValue` model now matches the migration primary key shape in the working tree. |
| Frontend routing/auth | Implemented in working tree | `src/frontend/src/App.tsx`, `src/frontend/src/main.tsx`, `src/frontend/src/stores/authStore.ts` | Not committed. Uses React Router v7, React Query, Zustand. |
| Frontend dashboard/catalog/project detail | Implemented in working tree | `src/frontend/src/App.tsx`, `src/frontend/src/services/scaffoldApi.ts`, `src/frontend/src/styles.css` | Keeps legacy static mock surfaces behind protected routes. |
| Frontend AI direct calls | No direct provider path found | `src/frontend/src/services/scaffoldApi.ts` | Frontend API calls route through backend `/api/v1/*`; no DeepSeek/GLM/provider key path in frontend. |
| AI governance | Implemented in working tree | `src/backend/app/services/ai_governance/`, `src/backend/app/api/ai_governance.py`, `012_ai_governance.py` | Owner 50/day, Engineer 200/day, Contractor 0/day in current service. |
| AI governance manual rollup | Implemented service, no worker | `src/backend/app/services/ai_governance/rollup.py` | Worker infra remains deferred; manual callable service exists. |
| RAG pipeline | Not implemented | Roadmap Phase 16 | Should begin only after governance gate is accepted. |
| Document generation | Not implemented as production pipeline | Roadmap Phase 13/17 | Depends on worker infra and calculators/document generators. |
| Engineer review/sign-off product flow | Not implemented end-to-end | Roadmap Phase 18 | Data model/routes exist, but lock/liability UI and audit pack are future work. |

## Open Decisions

| Decision | Status | Practical next action |
|---|---|---|
| Phase 11 canonical 47 defaults | Still open | Decide whether Codex derives the list for owner review or owner supplies it. |
| Phase 11 minimum viable input | Still open | Prefer 5 fields if following `OWNER_DECISIONS.md`: floors, bedrooms, land area, occupants, orientation. |
| Phase 11 UX flow | Still open | Prefer chat-only with audit summary if following Handoff v2. |
| Geometry strategy U01 | Still open | Resolve before serious Phase 12 canvas geometry editing. |
| Worker promotion TD-004 | Deferred | Promote only when real usage, document generation, or scheduled rollups require workers. |
| RAG source corpus | Not selected | Build a Phase 16 source list from `src/docs/BIM native Series`, standards references, catalog descriptions, and worked examples. |

## Suggested Low-Test Next Work

1. Update Phase 11 owner-decision docs after the owner chooses defaults/input/UX.
2. Add a Phase 16 RAG pre-plan under `.planning/phases/16-rag-pipeline/`.
3. Add an AI governance rollup runbook under `src/docs/operations/` if manual rollup will be used before workers.
4. Reconcile role naming in docs: `Engineer` versus `Design Engineer`.
5. Add an OpenAPI drift note or CI task only after the current uncommitted Phase 10/15 work is committed or intentionally parked.

## Do Not Confuse With Current Working Tree

These items were already present before this docs-only alignment and are outside this task:

- `bridge/latest-handoff.json` modified.
- Many `scratch/` artifacts untracked.
- Calculator spike files under `src/backend/app/services/calculators/`, `src/backend/app/api/calculators.py`, and related tests are untracked.
- `src/docs/BIM native Series/` is untracked in this working tree.

Keep staging and commits path-specific until the owner asks to package a coherent change set.
