# Phase 11B Refactor — Master Plan

**Document:** `00_REFACTOR_MASTER_PLAN.md`
**Created:** 2026-05-18
**Author:** Omnia (Head Maid, on behalf of นายท่าน)
**Based on:** `2026-05-18_PHASE_11B_BRIEF_CANVAS_DOCUMENTS_HANDOFF.md` (Artesia)
**Target path:** `D:\Linux_Work\SCAFFOLD\src\docs\reference\refactor\2026-05-18_phase11b\`
**Audience:** Next AI agent (Codex / Claude Code / any) taking over refactor work
**Status:** Ready for implementation

**CURRENT PRE-PHASE-24 READ ANCHOR:** Before using this master plan after a
compaction/context reset, read
`2026-05-20_REFACTOR_READ_ORDER_AND_SOURCE_OF_TRUTH.md`. That file defines the
required read order, Phase 22/23/Refactor/Phase 24 interpretation, and source
hierarchy for this run.

**MANDATORY CURRENT-CODE OVERLAY:** Before copying or implementing any code
snippet from this refactor set, read
`2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md`. That file maps the plan to
the current repo wiring (AsyncSession, actual model paths, current field names,
frontend API prefix rules, and no-skip semantic tests). If a snippet here
conflicts with that overlay, the overlay wins.

---

## Table of Contents

```
0. How to Read This Plan
1. Refactor Scope & Boundaries
2. Why 4 Waves (sequencing rationale)
3. Wave Summaries (one paragraph each)
4. Files Touched by Phase 11B (where we are now)
5. Files That MUST Change in Refactor (where we go)
6. Critical Decisions Already Locked
7. Critical Decisions Still Pending
8. Wave Dependencies & Parallel Work Lanes
9. Acceptance Criteria (project-level)
10. How to Hand Off to Next Agent
11. Risk Register
12. Glossary (Thai terms when no EN equivalent)
```

---

## 0. How to Read This Plan

This master plan is the **entry point**. Read this first, then jump to the wave you're assigned.

```
00_REFACTOR_MASTER_PLAN.md         ← YOU ARE HERE
  └── 01_WAVE1_AUTH_GUARD.md       ← Security (P0, blocks all others)
  └── 02_WAVE2_DATA_CONTRACT.md    ← Core correctness (Brief → Documents)
  └── 03_WAVE3_FRONTEND_REFACTOR.md ← Code style (BriefChat 865 LOC split)
  └── File 55 Wave 4 — Semantic Tests.txt ← Test infra (golden + semantic)
  └── 2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md ← current-code overlay
```

**For the next agent:**

1. Read Section 1-6 of this file end-to-end (you must understand the boundaries before touching code)
2. Read `2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md`
3. Read Section 8 to see which waves you can work on in parallel
4. Open the wave file assigned to you
5. The wave file is self-contained for intent, but code snippets must be checked against the current-code overlay

**For นายท่าน (review-only):**

- Section 3 is the executive summary
- Section 9 is what "done" looks like
- Section 11 lists known risks

---

## 1. Refactor Scope & Boundaries

### 1.1 In Scope

```
✓ Backend authorization (project access guard across all routes)
✓ Backend data contract (Brief → ProjectSpec → Floor/Room → DesignRun)
✓ Backend runtime spec adapter (nested → flat for calculator)
✓ Backend brief-to-room materialization
✓ Backend schedule readiness scoping (project vs room level)
✓ Frontend file decomposition (BriefChat 865 LOC, DocumentsPage 606 LOC)
✓ Frontend global CSS migration to scoped styles
✓ Frontend flat-route deprecation (canonical = project-scoped)
✓ Test infrastructure (semantic artifact tests, golden workflow, no-mock E2E)
```

### 1.2 Out of Scope

```
✗ Wave 1E migration / Cloud Run deploy (different owner)
✗ AI Service spec implementation (different agent track)
✗ Catalog Thai translation work (deferred decision)
✗ New feature work
✗ Performance optimization (unless required by correctness)
✗ UI design changes beyond what code style refactor reveals
✗ PDPA compliance spec (different phase)
✗ Pricing / Auth License service (different phase)
```

### 1.3 Hard Boundaries (Do NOT Touch)

The Phase 11B corrective preserved these areas. Refactor must continue to preserve unless explicitly noted:

```
src/deploy/**           ← deployment ownership not in this refactor
.github/workflows/**    ← CI config managed separately
Docker/**               ← container config managed separately
src/database/migrations/017_*  ← Wave 1E owner controls this
bridge/latest-handoff.json     ← metadata file; do not edit during PR
```

### 1.4 What "Preserve Behavior" Means

Refactor must NOT regress the Phase 11B corrective work. Specifically:

- Brief chat must still render the chat-style UI Artesia built
- Canvas must still scope to route project id (no `/api/v1/api/v1` duplication)
- Documents must still use export-backed cards
- All 16 tests Artesia added must still pass

---

## 2. Why 4 Waves (Sequencing Rationale)

### 2.1 Could We Do It All in One PR?

No. Three reasons:

```
1. Security (Wave 1) is P0 — must ship FAST, before contract refactor
   PDPA: cross-account data exposure is potentially reportable
   IDOR: easy to exploit if discovered

2. PR review fatigue — 4 problem domains in one PR = nobody reviews carefully
   Auth changes need security review
   Data contract changes need domain review
   Frontend split needs UX review
   Test infra needs QA review

3. Rollback granularity — if Wave 3 frontend split breaks something, you don't
   want to revert auth fixes with it
```

### 2.2 Wave Order Rationale

```
Wave 1 first (auth guard):
  - P0 security
  - Smallest blast radius (adds dependency, doesn't change data shape)
  - Unblocks safe testing for Waves 2/4
  - Without this, semantic tests in Wave 4 can't even verify project isolation

Wave 2 second (data contract):
  - Required for documents to be semantically correct
  - Changes ProjectSpec → Floor/Room → DesignRun pipeline
  - Wave 4 tests rely on this pipeline being correct

Wave 3 in parallel with Wave 2:
  - Pure frontend refactor
  - No backend dependency
  - Can be done by separate agent simultaneously
  - Touches DIFFERENT files than Wave 2 (no merge conflict)

Wave 4 last (semantic tests):
  - Validates Waves 1, 2, 3 stayed correct
  - Adds golden workflow test that asserts brief values reach documents
  - Adds no-mock E2E
  - This wave EXPOSES bugs in 1-3 that need patches
```

### 2.3 What If Waves Are Done Out of Order?

```
Wave 2 before Wave 1: Possible but adds risk. Data refactor without auth = exposure
                      during refactor period.

Wave 3 before Wave 2: Safe. Frontend split touches different files.

Wave 4 before Waves 1-3: Useless. Tests will fail and you can't tell which gap caused it.
```

---

## 3. Wave Summaries

### Wave 1 — Auth Guard (P0 · Security)

**Problem (1 paragraph):**
Multiple backend routes (`projects.py`, `brief.py`, `canvas.py`, `exports.py`, `package_bundles.py`, schedule, design_runs) authenticate the user via JWT but do NOT verify the user owns or belongs to the project/design_run/export they are touching. Knowing a UUID is enough to read or trigger work on another tenant's data. This is an Insecure Direct Object Reference (IDOR) class vulnerability and a potential PDPA breach trigger.

**Fix (1 paragraph):**
Introduce a shared FastAPI dependency `require_project_access(project_id, current_user, role_policy)` that loads `Project` (and `ProjectMember` once that table is in place), verifies the current user has the required role on it, and returns the validated Project. For routes that receive `design_run_id` or `export_id`, add a sibling dependency that joins back to Project first. Apply the dependency to every project-scoped route. Return 403/404 per a documented policy that does NOT leak resource existence.

**Effort:** ~2-3 days. ~10 routes touched. Mostly additive.

**Done file:** `01_WAVE1_AUTH_GUARD.md`

---

### Wave 2 — Data Contract (P1 · Core Correctness)

**Problem (1 paragraph):**
Brief produces nested data (`program.floor_count.value`, `site.land_area_sqw.value`, `site.front_orientation.value`) via `SpecCompiler`. The calculator orchestrator reads flat keys (`floors`, `land_area_sqw`, `orientation`). `design_runs.py` papers over the mismatch by injecting defaults (`orientation: south`, `land_area_sqw: 80.0`) that silently override user input. On top of that, Brief never materializes `Floor`/`Room` ORM rows, so Canvas (which reads Floor/Room directly) shows empty even when Brief succeeded. Documents thus render but with wrong values.

**Fix (1 paragraph):**
Build a single `compile_runtime_house_spec(project_spec, rooms)` adapter that flattens nested ProjectSpec to the flat shape calculators expect, with explicit provenance per field (which source, which confidence, which assumption flag). Add `materialize_brief_to_rooms(spec)` service that creates draft `Floor`/`Room` rows from confirmed brief data, tagging them with `source_spec_id`, `source_mapping_run_id`, `status='preliminary'`. Refactor `design_runs.py` to use the adapter instead of injecting defaults. Add explicit assumption tracking so the Brief response can show "you said north, we are using north" instead of silently substituting south.

**Effort:** ~5-7 days. ~6 modules touched. Migration-aware.

**Done file:** `02_WAVE2_DATA_CONTRACT.md`

---

### Wave 3 — Frontend Refactor (P2 · Code Health)

**Problem (1 paragraph):**
The Phase 11B corrective bundled everything into 2 megafiles to ship fast: `BriefChat.tsx` is 865 LOC mixing API calls, parsing, view-model construction, chat state, rendering, and mini-preview. `DocumentsPage.tsx` is 606 LOC mixing static document catalog, React Query, preview modal, blob download, XLSX parser, and view-model. `styles.css` got globally patched with selectors that could leak into other pages. Flat routes silently pick `projects.items[0]` instead of forcing an explicit picker.

**Fix (1 paragraph):**
Split BriefChat into `useBriefConversation` hook, `briefMappingAdapter` pure module, `BriefComposer`, `BriefPreviewPanel`, `MiniFloorPlan`, `LiveStatsPanel`. Split DocumentsPage into `documentDefinitions.ts` (static catalog), `useDocumentExports` hook (React Query), `DocumentPreviewModal`, `XlsxPreviewLoader`, `PackageActions`. Move selectors out of global `styles.css` into scoped CSS modules or `:where()` scoped blocks. Replace flat-route silent fallback with explicit project picker; redirect to canonical project-scoped route on selection. Keep the Phase 11B chat UX behavior identical.

**Effort:** ~3-4 days. ~12 frontend files touched. Pure refactor, no backend changes.

**Done file:** `03_WAVE3_FRONTEND_REFACTOR.md`

---

### Wave 4 — Semantic Tests (P1 · Verification)

**Problem (1 paragraph):**
Current generator tests verify file format (`%PDF`, `PK\x03\x04`) and document code, but never parse the PDF/XLSX/DXF content to assert it matches the brief. A document can be a valid PDF and still contain `orientation: south` when the user said north. There is no golden workflow test that submits a known brief and asserts the same values appear in Brief response, ProjectSpec, materialized Floor/Room, DesignRun input_snapshot, CalcResult, Canvas DTO, and final exports. No no-mock deployed E2E exists.

**Fix (1 paragraph):**
Add semantic artifact tests: parse PDF via `pypdf` and assert text includes project code, run id, spec version, floor count, room names, "north" if user said north; parse XLSX via `openpyxl` and assert BOQ rows, totals, quantity trace; parse DXF via `ezdxf` and assert layers, room labels, units, dimensions; assert ZIP package manifests contain only audience-allowed documents. Add a golden workflow test: a canonical brief ("2 floors, 3 BR, 2 bath, 50 sq.wah, north, 2.5M budget, 4 occupants, 1 car") flows through every stage and the same values appear at each. Add user-A/user-B isolation tests for every project-scoped route. Add no-mock E2E with `SCAFFOLD_LIVE_E2E=1` that exercises the deployed Cloud Run URL.

**Effort:** ~4-5 days. New test files only (mostly additive).

**Done file:** `04_WAVE4_SEMANTIC_TESTS.md`

---

## 4. Files Touched by Phase 11B (Where We Are Now)

This is the baseline. The refactor must NOT regress these files unless the wave doc explicitly says so.

### 4.1 Frontend — Routing & App Shell

```
src/frontend/src/App.tsx
  Phase 11B: added project-scoped routes /projects/:projectId/{brief,canvas,documents}
  Refactor note (Wave 3): keep flat routes during transition; add explicit picker
  on flat-route entry; canonical = project-scoped
```

### 4.2 Frontend — Brief Mode

```
src/frontend/src/components/BriefMode/BriefChat.tsx           (865 LOC, fat)
src/frontend/src/components/BriefMode/ChatBubble.tsx
src/frontend/src/components/BriefMode/PropertyBadge.tsx
src/frontend/src/components/BriefMode/PropertyPanel.tsx
src/frontend/src/components/BriefMode/types.ts

Phase 11B: real chat shell with recursive mapping parser, property grouping
           (Program/Site/Budget/Catalog/Engineer Defaults/Unresolved), confidence
           display, mini floor plan, live stats

Refactor note (Wave 3): split into 6 modules per Wave 3 doc Section 4
```

### 4.3 Frontend — Canvas

```
src/frontend/src/components/Canvas2D/CanvasPage.tsx
src/frontend/src/components/Canvas2D/CanvasPage.test.tsx

Phase 11B: route-scoped projectId, fetchCanvasData(), guided empty state,
           no /api/v1/api/v1 duplication

Refactor note (Wave 3): no major split; small cleanups only
Refactor note (Wave 2): Canvas DTO must include geometry source field
                        (room_db | calc_result | fallback)
```

### 4.4 Frontend — Documents

```
src/frontend/src/components/DocumentsPage.tsx                 (606 LOC, fat)

Phase 11B: export-backed cards, status (live/missing/preliminary/generating),
           PDF iframe preview, lazy XLSX preview via read-excel-file,
           DXF/LSP/text snippet preview, ZIP package download

Refactor note (Wave 3): split into 5 modules per Wave 3 doc Section 5
```

### 4.5 Frontend — API Client

```
src/frontend/src/services/scaffoldApi.ts
src/frontend/src/services/scaffoldApi.contract.test.ts

Phase 11B: export list/generate/download helpers, binary request support,
           content-disposition filename parsing

Refactor note (Wave 1): add 403/404 handling differentiation per auth policy
Refactor note (Wave 3): no structural change; thin client OK
```

### 4.6 Frontend — Tests & E2E

```
src/frontend/e2e/frontend-smoke.spec.ts
src/frontend/e2e/live-integration.spec.ts
src/frontend/src/components/BriefMode/BriefChat.test.tsx
src/frontend/src/components/BriefMode/BriefDynamicPreview.test.tsx
src/frontend/src/components/Canvas2D/CanvasPage.test.tsx
src/frontend/src/components/DocumentsPage.test.tsx

Phase 11B: 16 tests, all green
Refactor note (Wave 4): add semantic + golden + isolation tests
                        DO NOT delete Phase 11B tests; add alongside
```

### 4.7 Frontend — Styling & Deps

```
src/frontend/src/styles.css                       (global CSS, polluted)
src/frontend/package.json
src/frontend/package-lock.json

Phase 11B: added many global CSS rules for Brief/Documents
           added read-excel-file dependency

Refactor note (Wave 3): migrate to scoped styles per Wave 3 doc Section 7
```

### 4.8 Docs / Planning

```
.planning/phases/11b-brief-canvas-catalog-corrective/11B-SPEC.md
.planning/phases/11b-brief-canvas-catalog-corrective/11B-RESEARCH.md
.planning/phases/11b-brief-canvas-catalog-corrective/11B-PLAN.md
src/docs/reference/2026-05-18_PHASE_11B_BRIEF_CANVAS_DOCUMENTS_HANDOFF.md

Phase 11B: planning docs + retrospective handoff
Refactor note: read-only; do not modify in refactor PRs
```

### 4.9 Working Tree Metadata (Caution)

```
bridge/latest-handoff.json

Phase 11B: modified in working tree
Refactor note: confirm with นายท่าน whether this should be committed.
               If it's runtime metadata, exclude from refactor PRs.
               If it's a versioned manifest, separate commit.
```

---

## 5. Files That MUST Change in Refactor (Where We Go)

This section is the **inventory of work**. Each wave doc has the line-level diffs.

### 5.1 Backend — Auth Guard (Wave 1)

```
NEW:    src/backend/app/security/project_access.py
              # require_project_access dependency
              # require_design_run_access dependency
              # require_export_access dependency
              # AccessPolicy enum (read | write | owner | engineer | admin)

NEW:    src/backend/app/security/__init__.py
              # re-exports

MODIFY: src/backend/app/api/projects.py
              # remove owner_id from accepted schema
              # scope list/read/update/delete to current_user
              # use require_project_access on read/update/delete

MODIFY: src/backend/app/api/brief.py
              # replace Project.id == project_id check with require_project_access

MODIFY: src/backend/app/api/canvas.py
              # require_project_access on project-scoped read
              # require_design_run_access (joins to Project) when run_id supplied

MODIFY: src/backend/app/api/exports.py
              # require_design_run_access on list/generate
              # require_export_access (joins via run → project) on download

MODIFY: src/backend/app/api/design_runs.py
              # use require_project_access; add Project owner verification

MODIFY: src/backend/app/services/package_bundles.py
              # _get_project_or_error → require Project AND current_user access

MODIFY: src/backend/app/api/schedule.py  (if exists; verify path)
              # require_project_access

MODIFY: src/backend/app/schemas/project.py
              # remove owner_id from request body (server-assigned only)

NEW:    src/backend/tests/security/test_project_access.py
              # user A cannot access user B's project (every route)
              # missing project_id returns 404 not 403
              # role policy enforcement
```

### 5.2 Backend — Data Contract (Wave 2)

```
NEW:    src/backend/app/services/runtime_spec.py
              # compile_runtime_house_spec(project_spec, rooms) -> RuntimeHouseSpec
              # with provenance tracking

NEW:    src/backend/app/services/brief_materialization.py
              # materialize_brief_to_rooms(spec) -> list[Floor], list[Room]
              # tags rooms with source_spec_id, source_mapping_run_id, status

NEW:    src/backend/app/schemas/runtime_house_spec.py
              # Pydantic model for flat runtime shape
              # with field-level Provenance type

MODIFY: src/backend/app/services/design_runs.py
              # REMOVE silent default injection (orientation: south, land_area_sqw: 80.0)
              # CALL compile_runtime_house_spec instead
              # error if required user-provided fields are missing,
              # surface assumption when defaults applied

MODIFY: src/ai/nlp/spec_compiler.py
              # ensure compiled spec_json conforms to ProjectSpec schema
              # add tests for round-trip nested → flat → nested

MODIFY: src/backend/app/api/brief.py
              # after successful spec compile, call materialize_brief_to_rooms
              # write resulting Floor/Room rows
              # return materialization summary in response

MODIFY: src/backend/app/api/canvas.py
              # response DTO must include geometry_source field per object
              # do NOT 404 if rooms are 'preliminary' — return them with flag

MODIFY: src/backend/app/services/calculators/orchestrator.py
              # accept RuntimeHouseSpec only (no dict)
              # remove .get() fallbacks; raise if required missing

NEW:    src/database/migrations/018_room_provenance.py
              # add source_spec_id, source_mapping_run_id, status, confidence
              # to Room table
              # add source fields to Floor too if missing

NEW:    src/backend/tests/services/test_runtime_spec.py
NEW:    src/backend/tests/services/test_brief_materialization.py
NEW:    src/backend/tests/api/test_brief_to_canvas_data_flow.py
```

### 5.3 Backend — Schedule Scoping (Wave 2 minor)

```
MODIFY: src/backend/app/services/package_bundles.py
              # distinguish project-level export readiness from room-level
              # ready_codes split into project_ready and room_ready
              # do not repeat document-level codes across all rooms

MODIFY: src/backend/app/schemas/schedule.py
              # add scope: 'project' | 'floor' | 'room'
              # add source_run_id, source_spec_id

MODIFY: src/frontend/src/components/SchedulePage.tsx  (if exists)
              # show document-level readiness separately from per-room
```

### 5.4 Frontend — Decomposition (Wave 3)

```
NEW:    src/frontend/src/components/BriefMode/useBriefConversation.ts
              # React Query + mutation + state machine
NEW:    src/frontend/src/components/BriefMode/briefMappingAdapter.ts
              # pure functions for nested → grouped view-model
NEW:    src/frontend/src/components/BriefMode/BriefComposer.tsx
              # text input + send button + draft state
NEW:    src/frontend/src/components/BriefMode/BriefPreviewPanel.tsx
              # mini floor plan + live stats container
NEW:    src/frontend/src/components/BriefMode/MiniFloorPlan.tsx
              # SVG mini render
NEW:    src/frontend/src/components/BriefMode/LiveStatsPanel.tsx
              # count + LOD + mapping stats

MODIFY: src/frontend/src/components/BriefMode/BriefChat.tsx
              # shrink to orchestration shell (<200 LOC)
              # imports new modules; preserves DOM structure
              # IMPORTANT: existing tests must pass without modification

NEW:    src/frontend/src/components/DocumentsPage/documentDefinitions.ts
              # static document type catalog (17 docs)
NEW:    src/frontend/src/components/DocumentsPage/useDocumentExports.ts
              # React Query hook
NEW:    src/frontend/src/components/DocumentsPage/DocumentPreviewModal.tsx
              # PDF iframe + XLSX table + DXF text
NEW:    src/frontend/src/components/DocumentsPage/XlsxPreviewLoader.tsx
              # lazy import read-excel-file
NEW:    src/frontend/src/components/DocumentsPage/PackageActions.tsx
              # ZIP download per audience

MODIFY: src/frontend/src/components/DocumentsPage.tsx
              # OR rename to DocumentsPage/index.tsx
              # shrink to <200 LOC orchestration
              # tests must pass without modification

MODIFY: src/frontend/src/styles.css
              # remove Brief-specific selectors → BriefMode/styles.module.css
              # remove Documents-specific selectors → DocumentsPage/styles.module.css
              # remaining global = shell + tokens only

MODIFY: src/frontend/src/App.tsx
              # flat routes: redirect /brief /canvas /documents to picker
              # picker: explicit project select component
              # no silent fallback to projects.items[0]

NEW:    src/frontend/src/components/ProjectPicker/ProjectPickerPage.tsx
              # explicit project selection when arriving at a flat route
```

### 5.5 Tests — Semantic & Golden (Wave 4)

```
NEW:    src/backend/tests/semantic/test_pdf_content.py
              # pypdf-based content assertion
NEW:    src/backend/tests/semantic/test_xlsx_content.py
              # openpyxl-based BOQ assertion
NEW:    src/backend/tests/semantic/test_dxf_content.py
              # ezdxf-based layer/entity assertion
NEW:    src/backend/tests/semantic/test_zip_manifest.py
              # ZIP package manifest assertion

NEW:    src/backend/tests/golden/test_canonical_brief_workflow.py
              # canonical brief → spec → run → docs end-to-end
              # asserts same values at each stage

NEW:    src/backend/tests/isolation/test_user_a_user_b.py
              # exhaustive cross-account access denial

NEW:    src/frontend/e2e/no-mock-deployed.spec.ts
              # SCAFFOLD_LIVE_E2E=1 against PLAYWRIGHT_BASE_URL

NEW:    src/backend/tests/fixtures/canonical_brief.json
              # the canonical brief used by golden test
NEW:    src/backend/tests/fixtures/expected_artifacts/
              # golden output references (committed binaries OK if small)
```

---

## 6. Critical Decisions Already Locked

These are baked in. The next agent must NOT re-litigate them in this refactor.

| # | Decision | Source | Rationale |
|---|---|---|---|
| 1 | Scope = Full 3 pages (Brief, Canvas, Documents) | Artesia handoff | นายท่าน confirmed |
| 2 | Refactor split into 4 waves | This master plan | Risk + reviewability |
| 3 | Auth guard via shared FastAPI dependency | Wave 1 doc | Stdlib pattern, testable |
| 4 | Runtime spec adapter is single function entry point | Wave 2 doc | Single source of truth |
| 5 | Brief materializes Floor/Room with `status='preliminary'` | Wave 2 doc | Avoid empty Canvas |
| 6 | Canonical routes = `/projects/:projectId/...` | Phase 11B | Already shipped |
| 7 | Flat routes preserved but redirect to picker | Wave 3 doc | Backward compat without silent fallback |
| 8 | Frontend split rule: one responsibility per file, ≤300 LOC | Wave 3 doc | Reviewability |
| 9 | Semantic tests use pypdf, openpyxl, ezdxf | Wave 4 doc | Already in deps |
| 10 | Provider for live E2E = Cloud Run deployed URL | Phase 11B | Match production |
| 11 | Migration 018 owns Room provenance schema | Wave 2 doc | Migration 017 owned by Wave 1E |
| 12 | i18n for Brief: Thai-native chat content | Phase 11B | UX requirement |
| 13 | Refactor does NOT change visible UX | This plan | Pure refactor + correctness |
| 14 | Phase 11B existing tests must pass unmodified post-refactor | This plan | Behavior preservation |

---

## 7. Critical Decisions Still Pending

These need to be made BEFORE the relevant wave starts. Mark them resolved in the wave doc when answered.

| # | Decision | Wave | Notes |
|---|---|---|---|
| A | Should 403 vs 404 leak existence? | Wave 1 | Recommend: 404 for read, 403 for write |
| B | ProjectMember table — exists yet or needs new migration? | Wave 1 | Verify before writing guard |
| C | Schema for `bridge/latest-handoff.json` — commit or ignore? | All | Ask นายท่าน |
| D | Should we add `ProjectSpec.runtime_snapshot` field (cache flattened)? | Wave 2 | Perf vs storage tradeoff |
| E | Catalog Thai language policy | Wave 3 | Deferred per Phase 11B notes |
| F | Live E2E credentials provisioning | Wave 4 | Need test account in deployed env |
| G | Should semantic test fixtures be Git LFS? | Wave 4 | If PDF/XLSX > 100KB |

---

## 8. Wave Dependencies & Parallel Work Lanes

```
                                ┌─────────────────┐
                                │   Wave 1 Auth   │  ← Start here. P0.
                                │   (2-3 days)    │     1 agent.
                                └────────┬────────┘
                                         │ blocks all others
                                         │
                       ┌─────────────────┴─────────────────┐
                       │                                   │
                       ▼                                   ▼
              ┌─────────────────┐                 ┌─────────────────┐
              │  Wave 2 Data    │                 │  Wave 3 Frontend │
              │   Contract      │  parallel OK    │   Refactor      │
              │   (5-7 days)    │ ◄──────────────►│   (3-4 days)    │
              └────────┬────────┘                 └────────┬────────┘
                       │                                   │
                       └─────────────────┬─────────────────┘
                                         │ both must finish first
                                         ▼
                                ┌─────────────────┐
                                │  Wave 4 Tests   │
                                │   (4-5 days)    │
                                └─────────────────┘
                                         │
                                         ▼
                                  Deploy & verify
```

### 8.1 Parallel Work Rules

```
Wave 1 alone (no parallel work):
  Reason: auth guard touches many files; merge conflicts likely.

Wave 2 and Wave 3 in parallel:
  Safe because:
  - Wave 2 = backend only (src/backend/**, src/ai/**, src/database/**)
  - Wave 3 = frontend only (src/frontend/**)
  - Zero file overlap

  Coordination:
  - Both depend on Wave 1 merged
  - Both must finish before Wave 4 starts
  - Daily sync if both progressing

Wave 4 alone:
  Reason: validates 1+2+3; needs stable base.
```

### 8.2 If Resource Constrained (1 Agent Only)

```
Sequential order:
  Day 1-3:    Wave 1
  Day 4-10:   Wave 2
  Day 11-14:  Wave 3
  Day 15-19:  Wave 4
  Total:      ~19 working days
```

### 8.3 If Multi-Agent

```
Agent A:  Wave 1 (day 1-3) → Wave 2 (day 4-10) → Wave 4 (day 15-19)
Agent B:  (wait Wave 1)    → Wave 3 (day 4-7)
Total:    ~19 working days, with Wave 3 done early
```

---

## 9. Acceptance Criteria (Project-Level)

When ALL of these are true, refactor is complete:

### 9.1 Security (Wave 1)

- [ ] User A cannot list/read/update/delete User B's projects
- [ ] User A cannot submit brief turns into User B's project
- [ ] User A cannot fetch Canvas data for User B's project
- [ ] User A cannot list/generate/download exports of User B's design runs
- [ ] User A cannot download packages of User B's project
- [ ] User A cannot fetch schedule of User B's project
- [ ] Cross-project IDOR via design_run_id returns 404 (not data)
- [ ] Cross-project IDOR via export_id returns 404 (not data)
- [ ] Auth integration test suite added and green

### 9.2 Data Contract (Wave 2)

- [ ] Brief saying "north" → ProjectSpec stores north → calculator receives north → documents show north
- [ ] Brief saying "50 sq.wah" → same value reaches documents
- [ ] Brief saying "2 floors" → 2 Floor rows materialized → Canvas shows 2 floors
- [ ] No silent default override (no `orientation: south` substitution)
- [ ] Assumption tracking visible in Brief response when defaults applied
- [ ] `compile_runtime_house_spec` is the only path from ProjectSpec to calculator
- [ ] Canvas returns geometry_source field per object
- [ ] Empty rooms → Canvas shows guided state (not 404)

### 9.3 Frontend (Wave 3)

- [ ] No frontend file > 300 LOC for new modules
- [ ] BriefChat.tsx shrunk to orchestration shell (<200 LOC)
- [ ] DocumentsPage.tsx shrunk to orchestration shell (<200 LOC)
- [ ] No global CSS selectors leak between pages
- [ ] Flat routes redirect to explicit project picker
- [ ] All Phase 11B tests still pass unchanged
- [ ] Type-check, lint, test, build all pass

### 9.4 Tests (Wave 4)

- [ ] Semantic test parses PDF and asserts brief values
- [ ] Semantic test parses XLSX and asserts BOQ rows
- [ ] Semantic test parses DXF and asserts layers/labels/units
- [ ] Semantic test parses ZIP and asserts audience manifest
- [ ] Golden workflow test: canonical brief → docs end-to-end
- [ ] User A/User B isolation test for every project-scoped route
- [ ] No-mock E2E green against deployed URL

### 9.5 Behavior Preservation

- [ ] No regression vs Phase 11B UX
- [ ] Same chat shell on Brief
- [ ] Same export-backed card UI on Documents
- [ ] Same guided empty state on Canvas
- [ ] All 16 Phase 11B tests still pass

### 9.6 Documentation

- [ ] Wave PRs link to wave doc
- [ ] Migration 018 has rollback plan documented
- [ ] `bridge/latest-handoff.json` decision recorded

---

## 10. How to Hand Off to Next Agent

If you are the agent reading this and about to start a wave, do the following:

### 10.1 Pre-Flight Checklist

```
1. Pull latest main; ensure no uncommitted local changes
2. Verify Phase 11B is on main (look for App.tsx project-scoped routes)
3. Read 00_REFACTOR_MASTER_PLAN.md (this file) end-to-end
4. Read the wave doc assigned to you
5. Re-read Section 1.3 (Hard Boundaries) and Section 6 (Locked Decisions)
6. Check Section 7 (Pending Decisions) — ask นายท่าน if any block you
7. Verify your test environment: backend tests run, frontend tests run, E2E runs
```

### 10.2 Per-Commit Discipline

```
1. One PR per wave (do NOT mix waves)
2. Commit messages: prefix with "refactor(wave-N): "
3. Each commit < 500 LOC where possible
4. Tests added in same PR as code change
5. No "fix lint" or "fix CI" commits — fix in the original commit (rebase)
```

### 10.3 PR Description Template

```markdown
## Wave N — {wave name}

Refactor handoff: src/docs/reference/refactor/2026-05-18_phase11b/0N_WAVE..._.md

### Changes
- ...

### Acceptance Criteria (per wave doc)
- [ ] Criterion 1
- [ ] Criterion 2
- [ ] ...

### Tests Added
- backend/tests/...
- frontend/...

### Risks
- ...

### Rollback Plan
- ...
```

### 10.4 Sign-Off

When your wave is complete:

```
1. All acceptance criteria checked in PR description
2. Master plan §9 updated (check off your wave's items)
3. Wave doc updated with "STATUS: COMPLETE" header
4. Hand off to next agent with summary of what they need to know
5. Notify นายท่าน
```

---

## 11. Risk Register

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Wave 1 auth changes break existing tests | Medium | High | Run full test suite before merge; have rollback ready |
| R2 | Wave 2 migration locks production DB | Low | High | Use online migration; test on staging clone first |
| R3 | Wave 2 spec adapter has corner cases unmapped | High | Medium | Property-based test for all nested→flat mappings |
| R4 | Wave 3 introduces visible UX regression | Medium | Medium | Manual smoke on every page after each commit |
| R5 | Wave 3 CSS module migration breaks layout in browser | Medium | Low | Screenshot diff in CI |
| R6 | Wave 4 semantic tests are flaky | Medium | Medium | Use deterministic seeds; pin all font/template versions |
| R7 | Wave 4 live E2E hits PDPA-sensitive data | Low | High | Use dedicated test account only; never real customer data |
| R8 | Parallel Wave 2 + Wave 3 introduce contract mismatch | Low | High | Wave 2 publishes API contract changes in advance; Wave 3 reads from contract |
| R9 | Bridge metadata file commits leak across PRs | High | Low | Add to gitignore for refactor PRs |
| R10 | Agent rewrites Phase 11B work instead of refactoring | Medium | High | Master plan §4 lists protected files; reject PRs that touch them outside spec |

---

## 12. Glossary

Thai/EN mixed terms used in this plan:

| Term | Meaning |
|---|---|
| **นายท่าน** | The project owner (the user this is being written for) |
| **Omnia** | This plan's author (Head Maid persona) |
| **Artesia** | Agent who did Phase 11B corrective work |
| **Aethersia** | Companion agent who collaborated with Artesia |
| **วสท.** | Engineering Institute of Thailand (Wisawakam Sathaban) — Thai engineering standards body |
| **ตร.ว.** / **sq.wah** | Square wah = 4 m² (Thai land area unit) |
| **BIM** | Building Information Modeling |
| **IDOR** | Insecure Direct Object Reference |
| **PDPA** | Thailand Personal Data Protection Act (พ.ร.บ.คุ้มครองข้อมูลส่วนบุคคล) |
| **LOD** | Level of Development (BIM maturity level: 100/200/300/350/400/500) |
| **BOQ** | Bill of Quantities |
| **SLD** | Single Line Diagram (electrical) |
| **DXF** | Drawing Exchange Format (AutoCAD) |
| **LSP** | AutoLISP script file |

---

## End of Master Plan

Next steps for the next agent:

```
1. Open 01_WAVE1_AUTH_GUARD.md if starting from scratch
2. Open the wave doc you've been assigned otherwise
3. Follow Section 10 of this master plan for pre-flight checks
4. Ask นายท่าน if any pending decision (§7) blocks you
```

Good luck.
