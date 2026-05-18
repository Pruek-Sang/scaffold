# Phase 11B Research: Current Evidence

## Sources Read

- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/PROJECT.md`
- `.planning/REQUIREMENTS.md`
- `src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md`
- `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md`
- Current frontend and backend code paths from the crosscheck

## Current Roadmap Claim

ROADMAP and STATE mark Phase 10, Phase 11, Phase 12A, Phase 16, Phase 17, and Phase 18 as complete. That is true for endpoint/test/build milestones, but production screenshots and code inspection show a product-level gap:

- Brief data exists but is not surfaced clearly.
- Canvas can fail before loading useful project data.
- Catalog exists, but Brief mapping is not proven to be catalog-backed.
- Live smoke confirms service availability more than actual UX correctness.

This is a regression/corrective phase, not a replan of completed phases.

## Brief Mode Findings

Expected from BIM native docs:

- Brief route should behave like a conversation plus live BIM preview.
- AI output should include structured model-state changes, chat response, follow-up questions, citations, and auditable confidence.
- Type Catalog is the source of truth. AI should map language into known catalog/profile keys, not invent new keys.

Observed:

- Frontend mostly renders `response_text` and a thin property display.
- Structured fields are present in backend response but not made visible enough.
- Route shape is still a flat `/brief` experience instead of a project-first route.
- Some copy still says the flow works without backend service calls, which is now false.
- Project fallback can pick the first available project if no explicit project is selected.

## Backend Data Findings

The Brief endpoint stores useful data:

- User and assistant messages in `bim.messages`.
- Mapping runs in `bim.brief_mapping_runs`.
- Compiled specs in `bim.project_specs` when the state is ready.

The endpoint returns useful fields:

- `response_text`
- `mapping`
- `unresolved`
- `confidence`
- `follow_up_questions`
- `citations`
- `spec_generated`
- `spec_id`

The response contract is workable. The main issue is projection to UI and project/account scoping.

## Catalog Findings

The database has a real catalog:

- `bim.catalog_entries`
- seed scripts with thousands of entries
- catalog API and frontend catalog browser

But Brief mapping currently behaves like a rule-based mapper that emits known-looking string values. It does not prove that those values were loaded from or validated against the database catalog rows before saving.

Risk: the system can drift into "catalog-like" keys that the UI or generator cannot reliably use.

## Canvas Findings

Canvas should render model objects. It should not be an empty visual mock.

Observed risk:

- API client already prefixes `/api/v1`.
- A Canvas call that passes `/api/v1/projects?limit=1` can produce `/api/v1/api/v1/projects?limit=1`.
- When no generated floor/room projection exists, the UI falls into a generic failure state instead of guiding the user to generate or confirm a model.

## Testing Findings

Existing tests are valuable but do not fully cover the failing product behavior:

- Backend smoke checks mapping exists.
- Artifact smoke checks a design/export pipeline can produce files.
- Frontend smoke checks service availability and route fallback.

Missing coverage:

- Brief UI renders mapping values to the user.
- Project data is scoped by authenticated user.
- Brief mapper validates against real catalog rows.
- Canvas calls the correct API path.
- Canvas has a non-crashing empty state for no projection.

## Research Verdict

The backend is not empty. The data path exists. The failure is a contract projection failure:

1. Backend response is richer than the UI display.
2. Catalog data exists but is not a hard source of truth for Brief mapping.
3. Account/project scoping is too weak for production.
4. Canvas loading path and empty-state behavior are fragile.

