# Phase 11B Handoff - Brief, Canvas, Documents Corrective

Date: 2026-05-18
Owner: Artesia / Aethersia
Scope: Frontend corrective for deployed SCAFFOLD portal symptoms
Target URL reported by user: https://scaffold-web-portal-rc5mtgajza-as.a.run.app

## Executive Summary

The reported deployed app problems were real UX/integration regressions, not just visual polish issues.
The app had backend foundations and APIs available, but the frontend did not expose enough structured
data to the user, Canvas could fail before showing a useful model state, and Documents showed artifact
cards that were not sufficiently tied to live export/download behavior.

Phase 11B corrected the frontend contract for three pages:

1. Brief Mode now behaves like a BIM-native chat intake instead of a thin form/static panel.
2. Canvas now uses the scoped project id and no longer risks duplicate `/api/v1/api/v1` paths.
3. Documents now reads real export/package API responses and can preview/download generated files.

This pass did not claim that backend account isolation is fully solved. It reduced frontend-side
project leakage by preferring project-scoped routes, but account/data isolation must still be verified
with backend/database live tests.

## Original Problem Report

Reported against:

```text
https://scaffold-web-portal-rc5mtgajza-as.a.run.app
```

User-reported symptoms:

1. Account data may be mixed between accounts. Account 1 must never see Account 2 data.
2. Canvas page does not work.
3. Brief page should be a chat input experience, but looked like a mostly empty page with wrong text.
4. Catalog Thai copy is inaccurate. It is acceptable to change Catalog to English, but the Brief chat should keep Thai/native language support.
5. Handoff/Audit can wait until items 1-4 are addressed.

## Diagnosis

### 1. Account Data Mixing Risk

Observed risk:

- Several flat routes such as `/brief`, `/canvas`, and `/documents` historically had to pick a project implicitly.
- The old frontend pattern could fall back to `projects.items[0]`.
- If backend project listing is not strictly scoped to the authenticated user, frontend fallback can display the wrong project.
- Even if backend scoping is correct, flat routes make it harder to reason about which project/spec/design run the user is viewing.

What Phase 11B changed:

- Added canonical project-scoped routes:
  - `/projects/:projectId/brief`
  - `/projects/:projectId/canvas`
  - `/projects/:projectId/documents`
- Passed `projectId` from route params into Brief, Canvas, and Documents components.
- Canvas and Documents now prefer the route project id instead of silently using the first project.
- E2E smoke now verifies that frontend API calls use the scoped project id and do not create duplicate `/api/v1/api/v1` paths.

What remains:

- Backend ownership scoping must still be verified with user A/user B tests.
- The frontend cannot enforce true data isolation by itself. It can avoid unsafe routing patterns, but backend APIs must filter by authenticated user and reject cross-account resource access.
- Recommended backend tests:
  - User A cannot list User B projects.
  - User A cannot fetch User B canvas data.
  - User A cannot fetch User B exports/packages.
  - User A cannot submit brief turns into User B project.

Status: Partially mitigated in frontend. Backend/live isolation verification still required.

### 2. Canvas Did Not Work

Likely causes found:

- The Canvas page had API path risk from calling an API path that already included `/api/v1` through a client that also prepends `/api/v1`.
- The page could show a generic failure state instead of a guided state telling the user to return to Brief Mode and complete missing model inputs.
- Canvas was not clearly tied to the same project/spec context as Brief.

What Phase 11B changed:

- `CanvasPage` now uses `fetchCanvasData(projectId)` from the API service layer.
- It accepts route-scoped `projectId`.
- It renders a guided empty state when there is no canvas model yet.
- It links the user back to `/projects/{projectId}/brief` when the model is not ready.
- It keeps the BIM-native rule: Canvas renders model floors/rooms; it is not a free pixel drawing store.

Files:

- `src/frontend/src/components/Canvas2D/CanvasPage.tsx`
- `src/frontend/src/components/Canvas2D/CanvasPage.test.tsx`
- `src/frontend/e2e/frontend-smoke.spec.ts`

Status: Fixed on frontend. Needs deployed validation after rebuild/deploy.

### 3. Brief Page Was Not a Real Chat

Symptoms:

- Brief page looked like a sparse form/static page, not a ChatGPT-like intake.
- Copy was wrong: it said the page converted owner intent "without calling a backend service" even though the real flow now calls backend APIs.
- The user could not clearly see what the parser understood from the brief.
- Important response fields existed in backend/API response but were not rendered clearly:
  - `mapping`
  - `unresolved`
  - `confidence`
  - `follow_up_questions`
  - `citations`
  - `spec_id`

What Phase 11B changed:

- Rebuilt `/brief` as a BIM-native chat layout:
  - chat thread
  - user bubble
  - assistant bubble
  - sticky composer
  - Enter-to-send
  - loading state
  - structured assistant cards
  - parameter panel
  - live stats
  - mini floor plan
  - action buttons such as Open Canvas
- The assistant response now renders nested mapping from `POST /api/v1/brief/projects/{projectId}/turns`.
- Unresolved fields such as plot width/depth are shown visibly.
- Citations such as BIM native series references are shown.
- Wrong "without backend service" copy was removed.
- Custom CSS classes were added because the current repo build does not rely on Tailwind utility compilation for these Phase 11B components.

Files:

- `src/frontend/src/components/BriefMode/BriefChat.tsx`
- `src/frontend/src/components/BriefMode/ChatBubble.tsx`
- `src/frontend/src/components/BriefMode/PropertyBadge.tsx`
- `src/frontend/src/components/BriefMode/PropertyPanel.tsx`
- `src/frontend/src/components/BriefMode/types.ts`
- `src/frontend/src/styles.css`

Status: Fixed on frontend. Needs deployed validation after rebuild/deploy.

### 4. Catalog Thai Copy

What was reported:

- Thai copy on Catalog is inaccurate.
- It is acceptable to change Catalog to English.
- Brief chat should keep Thai/native language support.

What Phase 11B did:

- Did not rewrite Catalog copy in this pass.
- Kept the smoke coverage around Catalog to ensure the page still loads and client-side search works.
- Focus stayed on Brief, Canvas, and Documents as requested.

Recommendation:

- Make a separate Catalog copy pass.
- Prefer English labels for operational catalog/admin surfaces if Thai localization is not curated yet.
- Keep Brief Mode bilingual/native because user free-text input is central to the product.

Status: Not fixed in Phase 11B by design.

### 5. Handoff/Audit

What was reported:

- Handoff and Audit can wait until items 1-4 are handled.

What Phase 11B did:

- Did not change Handoff or Audit runtime behavior.
- This file is the documentation handoff for the corrective work.

Status: Deferred.

## Additional Issues Found

### A. Existing E2E Smoke Was Stale

The previous frontend smoke test still expected old Brief text such as `LOD 200 snapshot`.
That meant the test was not enforcing the new chat/parameter UI contract.

Fix:

- Updated `src/frontend/e2e/frontend-smoke.spec.ts`.
- Added mocked API responses for:
  - brief turns
  - canvas data
  - design-run exports
  - export file download
- Added assertions that:
  - Brief displays mapping values and citations.
  - Canvas renders the route-scoped model workbench.
  - Documents displays export-backed cards and opens preview.
  - No frontend request contains `/api/v1/api/v1`.

### B. No-Mock Live E2E Needed to Be Opt-In

The deployed/live integration test requires real deployed URL, auth/register behavior, and live API conditions.
Running it by default can create false failures in local or CI contexts that do not provide those credentials/env values.

Fix:

- `src/frontend/e2e/live-integration.spec.ts` now skips by default.
- To run it intentionally:

```powershell
$env:SCAFFOLD_LIVE_E2E="1"
$env:PLAYWRIGHT_BASE_URL="https://scaffold-web-portal-rc5mtgajza-as.a.run.app"
npm run e2e
```

Note:

- This test is still no-mock. It is not removed.
- It is just gated to avoid accidental false negatives.

### C. XLSX Preview Dependency

An earlier implementation direction would have used `xlsx`, but that package produced a dependency audit concern.

Fix:

- Used `read-excel-file` instead.
- It is lazy-loaded only when an XLSX preview is opened.
- `npm audit --omit=dev` reports zero vulnerabilities after the change.

### D. Visual Smoke Could Not Exercise Post-Login UI Without Session

Local route smoke using the Vite dev server reached the auth/login gate.
That confirms protected routes are not blank before auth, but it does not prove deployed post-login behavior.

Artifacts:

- `scratch/phase11b-brief-smoke.png`
- `scratch/phase11b-canvas-smoke.png`
- `scratch/phase11b-documents-smoke.png`

Limitation:

- Those screenshots show auth-gated route behavior, not post-login deployed UX.
- Post-login UX is covered by component tests and mocked E2E smoke.
- Full deployed UX requires the opt-in live E2E command above.

### E. Backend Project Isolation Is Still Not Proven

Follow-up audit found multiple backend routes that authenticate the user but do not consistently verify that the user owns or belongs to the target project/design run/export.

Evidence:

- `src/backend/app/schemas/project.py` accepts `owner_id` from the request body.
- `src/backend/app/api/projects.py` creates, lists, reads, updates, and deletes projects through generic services without scoping to `current_user`.
- `src/backend/app/api/brief.py` verifies only `Project.id == project_id` before accepting a brief turn.
- `src/backend/app/api/canvas.py` verifies only `Project.id == project_id`; if `run_id` is supplied it loads `DesignRun` by id without also requiring `DesignRun.project_id == project_id`.
- `src/backend/app/api/exports.py` lists/generates/downloads exports by `design_run_id` or `export_id` without project membership checks.
- `src/backend/app/services/package_bundles.py` checks package audience role but `_get_project_or_error()` only checks project existence.

Impact:

- This can explain the deployed concern that account data may appear mixed.
- It is also an insecure direct object reference risk: knowing a project id, design run id, or export id may be enough to read or trigger work for another account.

Required fix:

- Add one shared authorization dependency/service such as `require_project_access(project_id, current_user, role_policy)`.
- For design-run/export routes, join back to `Project`/`ProjectMember` before reading or generating content.
- Add user A/user B integration tests for Brief, Canvas, DesignRun, Export list/download, package ZIP, and schedule.

### F. Brief-To-Calculation Shape Mismatch

The brief mapper and spec compiler produce nested, source-aware data such as `program.floor_count.value`, `site.land_area_sqw.value`, and `site.front_orientation.value`.
The calculator layer expects flat runtime keys such as `floors`, `land_area_sqw`, `orientation`, `occupants`, `has_solar`, `has_ev`, and `rooms`.

Evidence:

- `src/ai/nlp/spec_compiler.py` compiles top-level `program`, `site`, and `catalog` sections.
- `src/backend/app/services/design_runs.py` copies `spec.spec_json` into `house_spec`, adds `rooms`, then defaults missing top-level keys such as `orientation: south` and `land_area_sqw: 80.0`.
- `src/backend/app/services/calculators/orchestrator.py` reads flat values via `spec.get("rooms")`, `spec.get("floors")`, `spec.get("orientation")`, `spec.get("occupants")`, `spec.get("has_solar")`, and `spec.get("has_ev")`.

Impact:

- A brief saying `2 floors`, `50 sq.wah`, and `north` can still reach calculators as default `floors`, `80 sq.wah`, or `south` unless the runtime spec is flattened explicitly.
- PDF/DXF/XLSX may be valid files but not semantically aligned with the Brief page.

Required fix:

- Introduce a single `compile_runtime_house_spec(project_spec, rooms)` adapter.
- Flatten nested brief fields into calculator keys with explicit source/provenance.
- Add golden tests asserting the same values survive across Brief response, `ProjectSpec`, `DesignRun.input_snapshot`, `CalcResult`, Canvas DTO, and exported files.

### G. Brief Does Not Create Physical Floors/Rooms

The Brief endpoint creates messages, mapping runs, and sometimes a `ProjectSpec`.
It does not create `Floor` or `Room` rows.
Canvas and drawing exports depend on `Floor` and `Room` rows, not only the brief program counts.

Evidence:

- `src/backend/app/api/brief.py` creates `BriefMappingRun` and `ProjectSpec`.
- `src/backend/app/api/canvas.py` loads `Floor` and `Room` rows directly and returns 404 when there are no floors.
- `src/backend/app/services/design_runs.py` builds calculator `rooms` only from existing `Room` ORM rows.

Impact:

- A user can submit a correct brief, get a good chat response, but still get an empty Canvas or placeholder documents because no room model was materialized.
- This is the likely missing workflow step between Brief and Canvas/Documents.

Required fix:

- Add a model-materialization step after confirmed brief/spec: `ProjectSpec -> Floor/Room draft model`.
- Store room origin fields such as `source_spec_id`, `source_mapping_run_id`, `source`, and confidence/assumption status.
- Canvas should clearly show whether it is rendering confirmed rooms, preliminary generated rooms, or no model yet.

### H. Export Files Are Format-Tested More Than Semantics-Tested

The current generator tests mainly verify file format and basic metadata.
They do not prove that the generated PDF/DXF/XLSX content matches the user brief.

Evidence:

- `src/backend/tests/test_generators.py` checks headers such as `%PDF` or `PK\x03\x04`, document code, file format, and some metadata.
- Frontend document tests mock `fetchDesignRunExports()` and `downloadExportFile()`; they prove UI behavior, not live file correctness.

Impact:

- "Preview opens" can pass even when the document is a placeholder, stale, or based on fallback assumptions.
- BOQ/XLSX, AutoCAD DXF, and PDF can be technically openable while still wrong for the latest brief.

Required fix:

- Add semantic artifact tests:
  - PDF: parse text and assert project code, run id, spec version, floor count, room names/counts, assumptions.
  - XLSX: open workbook and assert BOQ rows, quantities, totals, and trace fields match `BOQItem`/`QuantityTrace`.
  - DXF: parse layers/entities with `ezdxf` and assert room count, names, dimensions, and units.
  - ZIP: assert audience manifest, required docs, and no engineer-only docs in owner/contractor packs.
- Add stale-export tests: old export from previous design run must not appear as the current document without a stale marker.

### I. Document Schedule Can Overstate Readiness

The project schedule currently repeats document-level export readiness per room and discipline.
It does not prove a specific room has a specific generated schedule/drawing.

Evidence:

- `src/backend/app/services/package_bundles.py` builds `ready_codes` from latest design-run export codes, then repeats those codes for every room under that discipline.

Impact:

- The UI may show many room rows as ready because one discipline-level export exists.
- This can hide missing per-room/per-floor data.

Required fix:

- Distinguish document-level readiness from room-level readiness.
- Add source fields such as `scope: project | floor | room`, `source_run_id`, and `source_spec_id` to schedule rows.
- Frontend should label project-level export availability separately from room-specific completion.

## Implementation Summary

### Frontend Routing

Changed:

- Added project-scoped routes in `src/frontend/src/App.tsx`.
- Kept flat routes for compatibility, but canonical usage should now be project-scoped.

Canonical routes:

```text
/projects/:projectId/brief
/projects/:projectId/canvas
/projects/:projectId/documents
```

### Brief Mode

Changed:

- Real chat shell with structured assistant response.
- Recursive mapping parsing from nested backend response.
- Property grouping:
  - Program
  - Site
  - Budget
  - Catalog
  - Engineer Defaults
  - Unresolved
- Confidence/status display for each visible property.
- Mini floor plan and live stats.
- Action cards that are aware of whether enough brief fields exist.

### Canvas

Changed:

- Route-scoped project id.
- API service call through `fetchCanvasData`.
- Guided empty state when no model exists.
- No duplicate `/api/v1` request path.

### Documents

Changed:

- New `DocumentsPage` component.
- Document cards are built from export API state.
- Status values:
  - `live`
  - `missing`
  - `preliminary`
  - `generating`
- Preview behavior:
  - PDF: iframe from blob URL.
  - XLSX: lazy sheet preview using `read-excel-file`.
  - DXF/LSP/text: text snippet.
  - ZIP/package: download path remains package-based.

### API Client

Changed:

- Added export list/generate/download helpers.
- Added binary request support for file downloads.
- Added content-disposition filename parsing.

## Verification Run

Commands run from:

```text
D:\Linux_Work\SCAFFOLD\src\frontend
```

Results:

```text
npm run type-check
PASS

npm run lint
PASS

npm run test
PASS - 16 tests

npm run build
PASS

npm run e2e
PASS - 4 passed, 1 skipped opt-in live deployed test

npm audit --omit=dev
PASS - 0 vulnerabilities

git diff --check -- src/frontend
PASS - only LF/CRLF warnings from Windows
```

Coverage notes:

- New/changed Phase 11B surfaces have meaningful tests:
  - `BriefChat.tsx`
  - `CanvasPage.tsx`
  - `DocumentsPage.tsx`
  - `scaffoldApi.ts`
  - `frontend-smoke.spec.ts`
- Some legacy/unrelated frontend files still have low coverage:
  - `App.tsx`
  - older Canvas subcomponents
  - legacy pages

## Agent Collision Notes

The user noted that two agents previously worked in parallel and may have conflicted.
This handoff assumes the safest ownership split:

### This Phase 11B pass owned

```text
src/frontend/**
src/docs/reference/**
```

### This Phase 11B pass intentionally did not own

```text
src/backend/**
src/ai/**
src/database/**
src/deploy/**
.github/**
Docker/**
```

### Areas that can look like collisions

1. Backend account isolation
   - This is not solved by frontend alone.
   - If another agent changed backend auth/project scoping, their work must be reviewed separately.

2. Wave 1E / deployment / migration work
   - Phase 11B did not alter migration `017`, Cloud Run deploy config, export storage, or CI live jobs.

3. Documents/export behavior
   - Frontend now expects export/package APIs to behave consistently.
   - If backend export contracts differ, fix the contract intentionally rather than adding frontend fallbacks that hide the mismatch.

4. Flat route compatibility
   - Flat routes still exist for old navigation.
   - New work should prefer project-scoped routes to avoid project context ambiguity.

## Remaining Follow-Up Checklist

### Must Do Before Calling The Deployed Incident Fully Resolved

1. Deploy the Phase 11B frontend build.
2. Run no-mock deployed E2E with:

```powershell
$env:SCAFFOLD_LIVE_E2E="1"
$env:PLAYWRIGHT_BASE_URL="https://scaffold-web-portal-rc5mtgajza-as.a.run.app"
npm run e2e
```

3. Run backend account isolation tests:
   - A cannot list B projects.
   - A cannot fetch B canvas data.
   - A cannot fetch B exports/packages.
   - A cannot submit brief turns into B project.

4. Manually validate deployed UI:
   - `/projects/{id}/brief` looks like a chat.
   - Brief response displays mapped values, unresolved fields, citations, and spec id.
   - `/projects/{id}/canvas` loads model data or guided empty state.
   - `/projects/{id}/documents` loads export-backed cards.
   - PDF preview opens.
   - XLSX preview does not increase initial bundle size.

### Should Do Next

1. Decide Catalog language policy.
   - Recommended: English operational labels for now, Thai only where curated.
2. Add backend user A/user B integration tests if not already present.
3. Add deployed screenshot capture after successful live E2E.
4. Add Handoff/Audit corrective phase only after Brief/Canvas/Documents are verified deployed.

## Final Status

Frontend corrective work is complete and locally verified.
The deployed issue should be considered "ready to redeploy and live-verify", not "fully proven in production", until the opt-in no-mock deployed E2E and backend account isolation tests pass.
