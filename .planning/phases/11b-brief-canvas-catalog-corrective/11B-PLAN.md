# Phase 11B Plan: Brief, Canvas, Catalog Corrective

## Goal

Make the deployed Brief and Canvas flows prove the core SCAFFOLD promise:

Natural language brief -> controlled catalog mapping -> auditable project spec -> visible BIM preview state.

## Scope Lock

This plan may touch:

- `src/frontend/` for Brief and Canvas UI, API client usage, and tests.
- `src/backend/` for project scoping, Brief response/service behavior, Canvas guards, and tests.
- `src/ai/` for catalog mapping logic only if the existing mapper must be catalog-validated.
- `src/database/` only for read-only schema inspection or a minimal migration if a catalog registry gap is proven.
- `scratch/` only for temporary/manual verification scripts.

This plan must not touch:

- Phase 20 secrets/IAM work.
- Cloud Run deployment workflows except smoke tests if needed.
- Unrelated Documents, Handoff, Audit, Schedule redesign.

## Wave 1: Account And Project Context Guard

### Objective

Stop the app from silently selecting the wrong project and close the suspected account data mixing issue.

### Work

1. Backend:
   - Enforce current-user project membership or ownership in project list/get/update/delete.
   - Enforce the same project access guard in Brief and Canvas endpoints.
   - Reject cross-account project access with 403.
2. Frontend:
   - Stop using `projects.items[0]` as an implicit global fallback unless the list is already authenticated and empty-safe.
   - Prefer explicit selected project id from route, dashboard selection, or current project state.
   - If no project exists, create through an authenticated endpoint without client-supplied fake owner id.

### Tests

- User A cannot list or open User B project.
- User A cannot submit Brief turn for User B project.
- User A cannot load Canvas data for User B project.
- Frontend no longer sends fake all-zero owner id.

## Wave 2: Brief Output Projection

### Objective

Make the page show what the backend actually extracted.

### Work

1. Frontend:
   - Render `mapping.program`, `mapping.site`, `mapping.catalog`, `mapping.defaults`, and confidence as visible cards.
   - Render unresolved fields as a checklist with follow-up questions.
   - Render citations with document/source labels when provided.
   - Replace misleading copy that says no backend service is called.
   - Preserve Thai/native chat input.
2. Backend:
   - Improve `response_text` to summarize the key extracted values.
   - Keep raw structured data in the response for UI rendering.

### Minimum UI Output For Golden Thai Brief

The UI must visibly show:

- 2 floors
- 3 bedrooms
- 2 bathrooms
- 50 sq.wah
- north-facing orientation
- 2.5 million THB budget
- 4 occupants
- 1 parking
- unresolved width/depth/true north/default confirmation

### Tests

- Component test renders the golden Thai brief response.
- No raw `[object Object]`, null, or empty mapping card.
- Empty, loading, error, and success states are visible.

## Wave 3: Catalog-Backed Brief Mapping

### Objective

Make controlled catalog/taxonomy the source of truth instead of hardcoded free-floating keys.

### Work

1. Define the canonical lookup path:
   - Either use existing `bim.catalog_entries` rows for design profile entries.
   - Or introduce a small controlled design-profile registry if existing catalog kinds are not expressive enough.
2. Mapper behavior:
   - Map user words to candidate keys.
   - Validate candidates against DB catalog/registry.
   - Return confidence and `requires_confirmation`.
   - If no valid key exists, return unresolved field instead of inventing a key.
3. Store:
   - Store canonical code/key plus label and source catalog row id when available.

### Tests

- Known phrase maps to a real catalog/design-profile row.
- Unknown phrase does not create a new key.
- Legacy short keys are normalized or rejected deterministically.
- Catalog lookup failure is explicit and recoverable.

## Wave 4: Canvas Load And Empty-State Repair

### Objective

Make Canvas load the selected project correctly and explain missing projection states.

### Work

1. Fix API path usage so frontend never calls `/api/v1/api/v1/...`.
2. Use the selected project id from route/app state instead of the first project fallback.
3. If no floor/room projection exists:
   - Show a guided empty state.
   - Offer a clear action to return to Brief or generate/confirm the initial model if the API supports it.
4. Keep Canvas object-driven, not image/mock driven.

### Tests

- Canvas API client uses `/projects...` path with centralized `/api/v1` prefix.
- Empty state renders when the project exists but has no floors.
- Canvas renders rooms when canvas data exists.
- No console error on `/canvas`.

## Wave 5: Product-Level Live Smoke

### Objective

Upgrade smoke tests so they catch this regression in the future.

### Work

1. Add deployed/live smoke that:
   - Logs in or registers a test user.
   - Creates a project.
   - Submits golden Thai brief.
   - Opens Brief UI and asserts extracted values are visible.
   - Opens Canvas UI and asserts either rooms render or the guided empty state renders.
2. Keep API/artifact smoke but do not treat it as a substitute for UI behavior.

### Tests

- Local frontend tests.
- Backend auth/project isolation tests.
- Backend Brief catalog validation tests.
- Playwright smoke for Brief and Canvas.

## Execution Order

1. Wave 1 account/project guard.
2. Wave 2 Brief output projection.
3. Wave 4 Canvas path/empty-state repair.
4. Wave 3 catalog-backed mapping.
5. Wave 5 live smoke.

Rationale: account isolation is the highest production risk. Brief/Canvas UX fixes are immediately user-visible. Catalog-backed mapping is deeper but required before relying on Brief output for generation quality.

## Verification Ladder

Required before handoff:

1. Backend syntax/type check for changed backend/AI files.
2. Backend targeted tests:
   - project isolation
   - brief turn
   - catalog mapping
   - canvas access
3. Frontend lint/type/build.
4. Frontend unit/component tests for Brief and Canvas.
5. Playwright smoke for golden Brief and Canvas route.
6. If deployed, post-deploy smoke against Cloud Run URL.

## Delivery Gate

Do not mark this corrective phase done unless all are true:

- No cross-account project access.
- Brief UI visibly displays structured mapping.
- Catalog mapping is validated against canonical rows.
- Canvas no longer fails due to API path double prefix.
- Smoke tests would fail on the broken deployed behavior observed in the screenshots.

