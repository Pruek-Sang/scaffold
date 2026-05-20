# 2026-05-20 Refactor Gate Crosscheck And Cipher Prompt

This file is an additive guardrail for the Refactor run before Phase 24.
It does not replace the Refactor wave documents. It records what the current
repo proves, what it does not prove yet, and the corrected gate-by-gate prompt
Cipher should use next.

## Required Anchor

Before using this prompt, Cipher must read:

`src/docs/reference/Refactor/2026-05-20_REFACTOR_READ_ORDER_AND_SOURCE_OF_TRUTH.md`

That file is the compact-session anchor for this Refactor run. It defines which
files must be re-read after every compaction/context reset, how the Refactor
docs relate to Phase 22/23/24, and which source wins when older snippets
conflict with current repo wiring.

Cipher must perform that re-read itself. Do not delegate the required re-read to
Gemini or a summary-only reader agent.

## Status Summary

Checked against local `main` and `origin/main` on 2026-05-20.

- Current HEAD: `2743fbe test(governance): add live acceptance packet fixtures`.
- Wave 1 code commit exists: `e41a38e feat(auth): Wave 1 child-resource access guards (DesignRun + Export IDOR fix)`.
- Wave 1 lint cleanup exists: `d8124dc fix(lint): remove unused imports - uuid from design_runs, ProjectMember from project_access`.
- Wave 2 code commit exists: `0301a03 feat(data-contract): Wave 2 - runtime spec adapter, brief materialization, provenance tracking`.
- Wave 1 has implementation files, but Wave 1 deploy/test evidence is not clean enough to claim full PASS.
- Wave 2 has implementation files, but Wave 2 is not PASS yet.
- Wave 1 CD Deploy run `26111465536` failed in `backend-test-gate`.
- Wave 2 CI Required run `26112983013` failed.
- Wave 2 CD Deploy run `26113906342` failed because CI did not pass.
- Latest docs/governance CI runs for `374ab6c` and `2743fbe` were queued or pending at the time of this check.

## Correct Method

Do not continue as if Wave 1, Wave 2, Wave 3, and Wave 4 can be blended into
one large "fix everything" batch. The correct method is gate-by-gate:

1. Close Wave 1 evidence first.
2. Repair Wave 2 only after Wave 1 has a clean verdict or an explicit blocker.
3. Start Wave 3 only after Wave 2 is no longer red.
4. Start Wave 4 only after Wave 2 data lineage and Wave 3 UI behavior are stable.
5. Only ask to start Phase 24 after every gate is PASS or explicitly
   BLOCKED/NEEDS_EVIDENCE with exact proof.

Because Wave 2 code is already on `main`, Cipher may fix Wave 2 red CI while
closing Wave 1 evidence, but must not add new Wave 2 scope until Wave 1 is
resolved. If the current branch is already red, the priority is stabilization,
not feature expansion.

## What Wave 1 Already Added

Wave 1 did add real access-control code:

- `src/backend/app/security/project_access.py`
- `require_project_access(...)`
- `require_design_run_access(...)`
- `require_export_access(...)`
- route wiring in `src/backend/app/api/design_runs.py`
- route wiring in `src/backend/app/api/exports.py`
- `src/backend/tests/test_child_resource_access.py`

Important compatibility result:

- Wave 1 is route-level/backend application code.
- Phase 22 is runtime secret/service-account configuration.
- Phase 23 is deployment canary/rollback infrastructure.
- These layers do not conflict architecturally.

But compatibility is not the same as completion. Wave 1 still needs a clean
test/deploy evidence trail.

## What Wave 2 Already Added

Wave 2 did add real code, not only docs:

- `src/backend/app/schemas/runtime_house_spec.py`
- `src/backend/app/services/runtime_spec.py`
- `src/backend/app/services/brief_materialization.py`
- `src/database/migrations/versions/019_room_provenance.py`
- `src/backend/tests/services/test_runtime_spec.py`
- `src/backend/tests/services/test_brief_materialization.py`

Important wiring found:

- `src/backend/app/api/brief.py` creates a `ProjectSpec` and calls `materialize_brief_to_rooms(...)` after spec generation.
- `src/backend/app/services/design_runs.py` calls `compile_runtime_house_spec(...)`, writes `run.input_snapshot`, and writes `run.assumptions`.
- `src/backend/app/api/canvas.py` reads `DesignRun`, `ProjectSpec`, `Floor`, and `Room` data for canvas DTOs.

This is the right direction, but it is not enough to claim production-grade PASS.

## Current Blockers

### B0. Wave 1 evidence is not fully clean

Evidence found:

- CI Required run `26110681402` for `d8124dc` was `success`.
- CD Deploy run `26111465536` for `d8124dc` was `failure`.
- The CD failure was in `backend-test-gate`, with `ScopeMismatch` errors in
  `src/backend/tests/test_child_resource_access.py`.

The failure pattern:

```text
Failed: ScopeMismatch: You tried to access the module scoped fixture test_engine
with a session scoped request object.
Requested fixture:
src/backend/tests/test_child_resource_access.py:156: def test_engine()
```

Fix expectation:

- Reconcile why CI Required was green while CD backend-test-gate was red.
- Fix the test fixture scope problem truthfully if it still reproduces.
- Do not delete or weaken child-resource isolation assertions.
- Produce proof that `require_design_run_access` and `require_export_access`
  actually block cross-user access.
- If deployment did not promote the Wave 1 revision, record the exact Cloud Run
  revision and traffic state instead of claiming deployed PASS.

### B1. CI fails on Wave 2 mypy

GitHub Actions failure from CI Required run `26112983013`:

```text
app/services/runtime_spec.py:37: error: Function "builtins.callable" is not valid as a type
app/services/runtime_spec.py:45: error: Dict entry ... incompatible type ...
app/services/runtime_spec.py:136: error: callable? not callable
app/services/runtime_spec.py:146: error: callable? not callable
Found 8 errors in 1 file
```

Fix expectation:

- Use `typing.Callable`, not `callable`.
- Define a typed field-map alias that supports expected type as `type | tuple[type, ...]`.
- Do not weaken mypy or silence this with broad ignores.

### B2. Local targeted pytest could not run because local test Postgres was down

Local command attempted:

```powershell
cd D:\Linux_Work\SCAFFOLD\src\backend
.\.venv\Scripts\python.exe -m pytest tests\services\test_runtime_spec.py tests\services\test_brief_materialization.py -q
```

Observed failure:

```text
ConnectionRefusedError: [WinError 1225] The remote computer refused the network connection
```

This is environment evidence, not a product PASS or FAIL. Cipher must either:

- start the expected local test database and rerun, or
- rely on CI after fixing mypy, with the CI run URL recorded in the review packet.

### B3. Frontend still has silent first-project fallback

Found current code patterns that violate Wave 3:

- `src/frontend/src/components/BriefMode/BriefChat.tsx` uses internal project picker from `projectsQuery.data?.items?.[0]`.
- `src/frontend/src/components/Canvas2D/CanvasPage.tsx` computes `activeProjectId = projectId ?? firstProject?.id ?? null`.
- `src/frontend/src/components/DocumentsPage.tsx` computes `activeProjectId = projectId ?? projectsQuery.data?.items?.[0]?.id ?? null`.

Flat routes may remain for compatibility, but they must show an explicit project picker or redirect into a project-scoped route. They must not silently operate on the first project.

### B4. Frontend/live test proof is still mixed with mocks and stale assumptions

Found:

- `src/frontend/e2e/frontend-smoke.spec.ts` uses `page.route("**/api/v1/**", ...)`. This is acceptable only for mocked component smoke, not for live acceptance.
- `src/frontend/e2e/live-integration.spec.ts` is skipped unless `SCAFFOLD_LIVE_E2E=1`, still references old GCS `/index.html`, and contains mojibake strings.

Live acceptance proof must use no `page.route()` API mocks. It must run against the deployed or local real API and capture screenshots/network evidence.

### B5. Mojibake is present in code and tests

Multiple files contain broken Thai mojibake text. Examples include:

- `src/backend/app/services/runtime_spec.py`
- `src/backend/app/api/brief.py`
- `src/backend/app/services/design_runs.py`
- `src/frontend/src/components/BriefMode/BriefChat.tsx`
- `src/frontend/e2e/live-integration.spec.ts`

This is not cosmetic only. It breaks UX/copy acceptance and can make selectors/tests meaningless. Wave 3 must repair user-visible copy on Brief/Canvas/Documents. Backend comments can be cleaned when touched, but do not make a huge unrelated encoding rewrite.

### B6. Validator command in older prompts is outdated

The current validator does not have a `-LiveAcceptance` switch. It infers live
acceptance from packet text.

Use this command locally:

```powershell
powershell -ExecutionPolicy Bypass -File scratch\governance\validate_review_packet.ps1 -PacketPath scratch\acceptance-runs\refactor-pre-phase24\REVIEW_PACKET.md -Frontend -Backend -Documents
```

Do not use:

```powershell
pwsh -File scratch/governance/validate_review_packet.ps1 ... -LiveAcceptance
```

unless Cipher first adds and tests that switch intentionally.

### B7. Cloud Run latest-ready revision differs from live traffic revision

Cloud Run evidence found during this check:

- Gateway latest ready: `scaffold-gateway-00056-knj`
- Gateway 100% traffic: `scaffold-gateway-00055-wgf`
- RAG latest ready: `scaffold-rag-00036-22k`
- RAG 100% traffic: `scaffold-rag-00035-cq6`
- Frontend latest ready: `scaffold-web-portal-00014-nr5`
- Frontend 100% traffic: `scaffold-web-portal-00013-8kn`

This can be acceptable canary/rollback behavior, but it must be documented.
Do not claim that latest `main` is serving production traffic unless traffic
actually points to the latest revision.

## Corrected Cipher Prompt

Use the following as the next one-shot command to Cipher.

```text
Cipher, do NOT start Phase 24 implementation yet.

You are continuing the Refactor pre-Phase-24 run. Work gate-by-gate.

Current rule:
- Wave 1 is IMPLEMENTED BUT NOT FULLY PROVEN until child-resource isolation
  tests and deploy/live evidence are clean.
- Wave 2 is IMPLEMENTED BUT NOT PASS until CI, semantic lineage, and
  review-packet evidence prove it.
- Wave 3 and Wave 4 must not be expanded until the earlier gates are green or
  explicitly BLOCKED/NEEDS_EVIDENCE with exact logs.

Deploy green, endpoint 200, or mocked Playwright smoke is not enough.

Work base:
D:\Linux_Work\SCAFFOLD

Required read order after every compaction/context reset:
1. AGENTS.md
2. src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md
3. src/docs/governance/REVIEW_PACKET_CONTRACT.md
4. src/docs/reference/Refactor/2026-05-20_REFACTOR_READ_ORDER_AND_SOURCE_OF_TRUTH.md
5. src/docs/reference/Refactor/2026-05-20_WAVE2_CROSSCHECK_AND_CIPHER_PROMPT.md
6. src/docs/reference/Refactor/2026-05-20_WAVE1_PHASE22_23_PROBLEM_REPORT.md
7. src/docs/reference/Refactor/2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md
8. src/docs/reference/Refactor/2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md
9. src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md
10. src/docs/reference/Refactor/01_WAVE1_AUTH_GUARD.md
11. src/docs/reference/Refactor/02_WAVE2_DATA_CONTRACT.md
12. src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md
13. src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt

Cipher must re-read these files itself. Do not delegate this required re-read
to Gemini. After a compacted session, do not rely on previous chat memory or a
summary-only handoff for any PASS/FAIL/NEEDS_EVIDENCE decision.

Interpretation rules:
- Compatibility gate protects Phase 22/23 deploy/security/canary baseline.
- Compatibility gate does not mean Wave 2/3/4 are complete.
- Wave 1 code existing in `main` does not mean Wave 1 is production PASS.
  Production PASS requires clean tests and deploy/live evidence.
- The wiring correction overlay wins over stale snippets in older Refactor docs.
- Do not modify Phase 22/23 deploy/security/canary files unless a test proves
  they are broken and the fix is explicitly justified in the review packet.
- No mock, no fake, no bypass.
- Do not weaken tests, remove assertions, mock live endpoints, fake artifacts,
  or bypass auth.
- Do not use db.query; use AsyncSession and SQLAlchemy select style.
- Frontend apiRequest callers must not include /api/v1 because scaffoldApi.ts
  prepends it.
- Flat /brief, /canvas, /documents routes must not silently choose
  projects.items[0]. Use explicit project selection or project-scoped routes.
- Missing required artifact is FAIL, not pytest.skip.
- Keep commits small and wave-scoped. Do not bundle Wave 1, Wave 2, Wave 3, and
  Wave 4 fixes into one opaque commit if avoidable.

Execution order:

0. Baseline recheck
   - Check git status, current branch, origin/main, latest commit.
   - Check GitHub CI/CD for latest main commit.
   - Record whether local dirty files are yours or generated evidence.
   - Check Cloud Run latest ready revisions and traffic revisions for
     frontend/gateway/RAG.
   - Do not start Phase 24.

1. Close Wave 1 first
   - Re-run or inspect the current status of `src/backend/tests/test_child_resource_access.py`.
   - If the `ScopeMismatch` fixture problem still exists, fix it without
     weakening any IDOR/security assertion.
   - Prove owner/member can access permitted design runs/exports.
   - Prove another user cannot access another project's design run/export/message.
   - Prove `require_design_run_access` and `require_export_access` are wired in
     `design_runs.py` and `exports.py`.
   - Reconcile CI Required success vs CD backend-test-gate failure with exact
     run URLs and logs.
   - Record Cloud Run traffic revision. If Wave 1 is not live on 100% traffic,
     say so explicitly.
   - Gate result must be PASS, BLOCKED, or NEEDS_EVIDENCE before new Wave 2 work.

2. Repair Wave 2 to a real PASS
   - Fix the current mypy failure in src/backend/app/services/runtime_spec.py.
   - Use typing.Callable and a correct typed field-map alias.
   - Rerun backend type/lint/test gates locally if the environment is ready.
   - If local test DB is down, start the expected test DB or record it as
     environment-blocked and rely on CI after push.
   - Prove Brief -> ProjectSpec -> Floor/Room -> DesignRun input_snapshot.
   - Prove user values such as 2 floors, 3 bedrooms, 2 bathrooms, 50 sq.wah,
     north orientation, 2.5M THB, 4 occupants, and 1 parking survive into
     runtime spec and design run snapshots.
   - Add at least one variant scenario, not only the golden case.

3. Implement Wave 3 only after Wave 2 is no longer red
   - Scope to Brief, Canvas, and Documents.
   - Remove silent first-project fallback from flat routes.
   - Keep route compatibility, but require explicit project selection or route
     to /projects/:projectId/... before doing project-specific work.
   - Fix user-visible mojibake/bad copy in Brief/Canvas/Documents.
   - Add or extend Playwright UI tests for /brief, /canvas, /documents.
   - Mocked tests may remain as smoke tests, but live acceptance proof must be
     no-mock and must not use page.route().
   - Save screenshots and network evidence.

4. Implement Wave 4 semantic proof
   - Add/extend tests that open real generated files:
     PDF parser with extractable text containing project/spec/brief values.
     XLSX openpyxl workbook with room/program rows matching the brief.
     DXF ezdxf parser with expected layers/text/project metadata.
     ZIP parser with manifest matching Owner/Engineer/Contractor rules.
   - Documents must align with the same project_id/spec_id/design_run_id from
     the Brief run.
   - Required missing artifact is a failing assertion, never pytest.skip.

5. Evidence packet
   - Save logs, screenshots, network traces, parser outputs, file hashes, and
     account isolation proof under:
     scratch/acceptance-runs/refactor-pre-phase24/
   - Create/update:
     scratch/acceptance-runs/refactor-pre-phase24/REVIEW_PACKET.md
   - Validate locally with:
     powershell -ExecutionPolicy Bypass -File scratch\governance\validate_review_packet.ps1 -PacketPath scratch\acceptance-runs\refactor-pre-phase24\REVIEW_PACKET.md -Frontend -Backend -Documents

PASS requirements:
- Wave 1 child-resource isolation tests are clean, or any remaining blocker is
  explicitly marked BLOCKED/NEEDS_EVIDENCE with logs.
- Wave 1 has deploy/live evidence or a clear statement that production traffic
  still points to a previous revision.
- Wave 2 CI Required is green or the exact remaining blocker is recorded as
  BLOCKED with logs.
- Backend auth/project isolation proof exists.
- Brief materialization proof exists.
- Canvas uses same project/spec lineage as Brief.
- Documents use same spec/design_run/export lineage.
- PDF/XLSX/DXF/ZIP open/parse and contain expected semantic values.
- Playwright screenshots for /brief, /canvas, /documents exist.
- Network evidence proves real endpoints and no /api/v1/api/v1.
- User A cannot see User B project/export/message.
- Review packet validator passes.

If a decision is architectural or risky, ask GPT/Codex CLI reviewer.
If the issue is UX/UI/visual behavior, ask Claude Opus advisor.
If unresolved after review, record exact tech debt with file path, reason, risk,
and next action. Do not claim PASS without evidence.

Only after Wave 1, Wave 2, Wave 3, and Wave 4 are PASS or explicitly
BLOCKED/NEEDS_EVIDENCE may you ask to proceed to Phase 24.
```

## Minimum Evidence Matrix Cipher Must Produce

| Area | Minimum evidence |
|---|---|
| Phase 22 runtime | Cloud Run service account + Secret Manager refs for gateway/RAG |
| Phase 23 canary | Workflow lines or logs showing canary deploy, promote, rollback path |
| Cloud Run traffic | latestReadyRevisionName vs 100% traffic revision for frontend/gateway/RAG |
| Wave 1 code wiring | `require_project_access`, `require_design_run_access`, `require_export_access` route evidence |
| Wave 1 tests | child-resource isolation test result and CI/CD run URL |
| Wave 1 live/deploy | proof whether Wave 1 revision is serving production traffic |
| Wave 2 type/lint | GitHub CI run URL and mypy/lint status |
| Wave 2 materialization | Test/log showing ProjectSpec created, Floor/Room rows created, source_spec_id linked |
| Wave 2 runtime | Test/log showing runtime spec preserves north, 50 sq.wah, budget, occupants, parking |
| DesignRun lineage | Test/log showing design_run_id, spec_id, input_snapshot, assumptions |
| Wave 3 Brief UI | Screenshot, network log for POST brief turn, DOM evidence of chat layout/cards |
| Wave 3 Canvas UI | Screenshot, network log, no /api/v1/api/v1, same project/spec as Brief |
| Wave 3 Documents UI | Screenshot, export/package network log, preview/download state proof |
| Wave 4 PDF | Parser output with text containing project/spec/brief values |
| Wave 4 XLSX | openpyxl output with room/program rows |
| Wave 4 DXF | ezdxf output with layer/text/project metadata |
| Wave 4 ZIP | zip manifest matching audience rules |
| Isolation | User A/User B proof with 401/403/404 as appropriate |

## Notes For Reviewers

Do not accept:

- "CI green" alone.
- "endpoint 200" alone.
- mocked Playwright only.
- static document cards as proof of generated export correctness.
- magic bytes only for generated artifacts.
- a review packet that lacks screenshots, network evidence, parser output, or account isolation proof when the task scope includes live acceptance.

The validator fixtures currently prove the governance tool can reject weak
packets:

```powershell
powershell -ExecutionPolicy Bypass -File scratch\governance\validate_review_packet.ps1 -PacketPath scratch\governance\fixtures\valid_live_acceptance_packet.md -Frontend -Backend -Documents
powershell -ExecutionPolicy Bypass -File scratch\governance\validate_review_packet.ps1 -PacketPath scratch\governance\fixtures\live_200_only_packet.md -Frontend -Backend -Documents
```

Expected:

- valid fixture: PASS
- 200-only fixture: FAIL
