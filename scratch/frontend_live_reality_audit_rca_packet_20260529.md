# Frontend Live Reality Audit RCA Packet — 2026-05-29

## Current Context

- Repo: `D:\Linux_Work\SCAFFOLD`
- HEAD: `defb045 fix(phase-24): emit honest dxf source metadata`
- Request: read-only investigation only; do not change product code.
- User-observed live concerns:
  1. Dashboard has no create-project button.
  2. Catalog starts plausible but later looks polluted/low-quality and may not match Neon DB.
  3. Brief Mode cannot be used when the user has no project; concern that Playwright E2E may be fake if there is no UI project creation path.
  4. Audit page shows “Versioned project history” entries that appear to belong to someone else or test data.
  5. Need broader false-green/mock/page-coverage gap search before designing fixes.

## Dirty Tree Summary

Working tree has many pre-existing dirty/untracked files. This investigation is read-only except scratch evidence packet creation. Do not touch product code in this RCA.

## Contracts Read

- `AGENTS.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-SPEC.md`
- `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-01-PLAN.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`

## Evidence Collected

### 1. No UI project creation path

- `src/frontend/src/services/scaffoldApi.ts:291-301` defines `createProject()`.
- `rg createProject src/frontend` found only that definition; no UI component calls it.
- `src/frontend/src/App.tsx:1109-1192` dashboard lists projects and quick links but has no create action.
- `src/frontend/src/components/ProjectPickerPage.tsx:59-70` empty state says “สร้างโปรเจกต์ใหม่ก่อน...” but renders no button/form.
- Backend API exists: `src/backend/app/api/projects.py:48-61` supports `POST /api/v1/projects` and overrides `owner_id` with current user.

### 2. Brief Mode is blocked without a project

- Routing: `src/frontend/src/App.tsx:918-930` shows `ProjectPickerPage target="brief"` when `/brief` has no `projectId`; only `/projects/:projectId/brief` loads `BriefChat`.
- `BriefChat` has composer only when `projectId` exists: `src/frontend/src/components/BriefMode/BriefChat.tsx:56-142`.
- Empty project picker has no create button, so a zero-project real user cannot reach the composer through UI alone.

### 3. Playwright E2E bypasses UI project creation

- `src/frontend/e2e/live-integration.spec.ts:746-755` creates projects with `apiContext.post('/api/v1/projects')` after login, then navigates to `/projects/${projectId}/brief`.
- `src/frontend/e2e/live-visual.spec.ts:379-396` also creates projects by API before deep-linking to project pages.
- This is real API usage, not `page.route()` mocking, but it does not prove the user-facing project-creation journey because no UI journey exists.

### 4. Catalog live data includes test-like pollution

- Live API probe using seeded E2E account against `https://scaffold-gateway-rc5mtgajza-as.a.run.app/api/v1`:
  - `/me`: `e2e-live@scaffold-ci.example.com`, role `Project Owner`.
  - `/catalog?limit=20&sort_by=name&order=asc&is_active=true`: `catalog_total=4550`.
  - First 20 sorted by name include valid seed rows, then `Fixture A`/`Fixture B` rows with codes like `FIXT-bed5`, `FIXT-f2b5`, `FIXT-1a72`, `FIXT-d1aa`, `FIXT-53e4`, `FIXT-8516`, all with `description=null`.
  - `/catalog?kind=fixture&limit=100...`: `fixture_total=11`; 6 of 11 are random `FIXT-*` rows.
- Source clue: `src/backend/tests/api/test_catalog.py:100-103` creates `Fixture A` / `Fixture B` with random `FIXT-*` codes for CRUD/filter tests.
- Hypothesis: live Neon catalog is polluted by test-created catalog entries, or test code has run against a shared/live database at some point. Needs DB write-path audit before deleting anything.

### 5. Audit page is hardcoded static data, not user/project history

- `src/frontend/src/App.tsx:2193-2200` defines a fixed `entries` array:
  - `Aether Generated validation report from model v0.8`
  - `Owner Confirmed land area and orientation assumptions`
  - `Parser Mapped heavy kitchen...`
  - `Engineer Marked stair headroom...`
  - `Document engine Queued owner concept pack...`
- No backend audit route exists under `src/backend/app/api/*audit*` or `*events*`.
- Backend audit models exist only as DB models: `src/backend/app/models/audit.py` (`audit_events`, `liability_events`).
- Therefore the screenshot is not another user's real history; it is static placeholder/demo copy, but the UI presents it as real immutable history, which is misleading and a live acceptance gap.

### 6. Static/project-context copy mismatch

- `src/frontend/src/App.tsx:904-907` hardcodes the page header project pill: `House Rattanathibet v0.8` for all pages, regardless of current backend project state.
- This explains why a user with zero projects can still see a project-looking label in the header.

## Hypotheses

1. **H1 — User cannot create/use Brief from UI:** CONFIRMED by frontend code search; backend create API exists but no frontend create flow consumes it.
2. **H2 — Playwright E2E is entirely fake:** PARTLY DISPROVEN. Live tests use real API and no route mocks, but CONFIRMED false-green gap: they bypass missing UI project creation by API setup.
3. **H3 — Catalog UI is not DB-backed:** DISPROVEN for the displayed catalog route; frontend calls live `/catalog` and live API returned matching polluted rows. The issue is DB/content hygiene and presentation, not a static mock for Catalog.
4. **H4 — Audit shows another user's private history:** DISPROVEN by code; entries are hardcoded static placeholder text. Still a serious UX/trust defect because it appears real.
5. **H5 — Broader mock surfaces exist:** CONFIRMED in multiple pages: Command/Validation/Handoff/Audit use static arrays; ProjectDetail quick links for Canvas/Documents point to non-project routes in places (`/canvas`, `/documents`) instead of project-scoped routes.

## Proposed Fix Direction (No Code Applied Yet)

1. Add real project creation UX: dashboard empty state and ProjectPicker empty state must offer “Create Project”, call `createProject()`, then navigate to `/projects/:id/brief` or chosen target.
2. Add Playwright journey that creates a project through the UI only, then types brief text, proves API calls and data-lineage IDs. Keep API setup tests only as backend/bootstrap tests, not as UX acceptance.
3. Add catalog hygiene work:
   - classify/remediate random `FIXT-*` rows in Neon (do not delete blindly before backup/audit),
   - add seed/test isolation guard so test CRUD rows never reach production catalog,
   - improve catalog filters/grouping/source labels so low-quality rows are obvious.
4. Replace Audit page placeholder with one of:
   - honest empty/not-implemented state, or
   - real project-scoped audit endpoint consuming `audit.audit_events`/`liability_events` with actor/project scoping.
5. Remove or label hardcoded global project pill `House Rattanathibet v0.8`; make it project-scoped or blank on global pages.
6. Audit all remaining static surfaces and label them honestly or connect to backend before claiming live acceptance.

## Regression / Verification Needed After Fixes

- UI-only project creation Playwright scenario: login -> click create -> fill project -> create -> land on project-scoped Brief -> type brief -> verify `POST /brief/projects/:id/turns`.
- Zero-project account UAT: dashboard and `/brief` must guide to create project, not dead-end.
- Catalog live DB hygiene report: before/after counts for random `FIXT-*`, null descriptions, source/seed origin.
- Audit route/UI test: project A events visible to owner/member only; user B blocked.
- Static surface audit: no page with hardcoded project/demo content can display as “live” without a clear static/mock badge.

## DO_NOT_TOUCH

- Do not modify product code during this investigation.
- Do not delete Neon DB rows without backup, owner approval, and source classification.
- Do not weaken Playwright/live tests.
- Do not edit evidence files to create PASS.
- Do not use Gemini.
