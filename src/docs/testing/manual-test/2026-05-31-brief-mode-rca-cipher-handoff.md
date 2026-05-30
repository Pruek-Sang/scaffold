# Phase 25 Brief Mode RCA + Cipher Handoff

Date: 2026-05-31
Audience: Cipher, Antigravity, Codex, reviewers
Scope: Phase 25 Brief Mode manual-test bugs found on 2026-05-30

This file is a recovery handoff. Read it before touching Brief Mode, Canvas
Brief UI, or live E2E acceptance for this branch.

## Read Order

1. `AGENTS.md`
2. `src/docs/testing/manual-test/2026-05-30-brief-mode-bugs.md`
3. `src/docs/testing/manual-test/2026-05-30-brief-mode-FINDINGS-REPORT.md`
4. `src/docs/testing/manual-test/2026-05-31-brief-canvas-FOLLOWUPS.md`
5. This file
6. `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
7. `src/docs/governance/REVIEW_PACKET_CONTRACT.md`

## Context Tools To Run Before Editing

Run all three context layers. Do not treat any layer as product acceptance.

```powershell
powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query "Phase 25 brief mode correction refresh unresolved north engineer manual test" --budget 2200
py -3 scratch/agent_context_rag/query_index.py "Phase 25 brief mode correction merge follow_up_questions refresh north_direction engineer_default_confirmation A6 confirm keep" --top-k 12 --budget 6500
```

Then use CodeGraph for the code surfaces:

- `advance_turn`
- `ConversationState.apply_correction`
- `create_brief_turn`
- `_unresolved_fields`
- `_parse_north_direction`
- `_parse_engineer_ack`
- `useBriefConversation`
- `ProjectCodeRedirect`
- `CanvasViewport`
- `CanvasPage`

The required distinction:

- Matrix / Graphify / BM25 = routing and context only.
- CodeGraph = impact and call-path inspection only.
- Unit, live E2E, CI/CD, and post-deploy evidence = proof.

## Current Local Implementation Status

Branch observed: `fix/brief-mode-phase25-multiturn`

Latest relevant commits:

- `f85990d fix(brief-mode): multi-turn correction merge + follow-up source + north/engineer resolvers + button strings (tests included)`
- `c3836f6 fix(brief-mode): persist conversation across refresh (Bug #0) + live multi-turn/refresh E2E`
- `c3b2a0a fix(canvas): responsive Stage sizing (UX #6) + wire discipline filter (UX #7)`
- `68d5c58 feat(#5): friendly /p/:code project URL + docs(#4 plan, #7 follow-up)`

Verified locally by Codex:

```powershell
$env:DATABASE_URL='postgresql+asyncpg://postgres:postgres@127.0.0.1:1/scaffold_dummy'
$env:SCAFFOLD_SKIP_DB_SEED='1'
py -3 -m pytest src/backend/tests/unit/test_bug_fixes_phase25.py -q
# 18 passed

py -3 -m compileall -q src/ai/nlp/conversation_state.py src/ai/rag/brief_contract.py src/backend/app/api/brief.py
# passed
```

No GitHub PR/check run was visible for the branch when this handoff was created.
Do not claim deployed PASS until CI/CD and live E2E evidence exists.

## Clarification: "Old Pending Work" Means This

When the owner says "ของเก่าที่แก้ค้างไว้", they mean the older Claude-planned
follow-up set from the manual-test discussion, not generated graph/matrix temp
files and not scratch artifacts.

The intended old pending set is:

1. `#4` inline edit for Brief/Property parameters at LOD 200/300.
   - This is not a tiny button fix.
   - The current UI had a clickable row/dead stub, but real editing requires a
     versioned `ProjectSpec` update path.
   - Must respect ADR-style versioning: do not mutate the old spec in place.
   - Must handle RBAC / engineer-only fields.
   - Must re-run validation and the required materialization/calculation chain.
   - Treat this as a mini-phase or carefully scoped vertical slice.

2. `#5` URL slug / friendly project entry.
   - The owner accepted the simple product-first option.
   - Option A is preferred: use existing `project.code`, add/keep a friendly
     entry route, and avoid DB migration unless genuinely needed.
   - Current branch has `/p/:projectCode` redirect as a minimal slice.
   - Do not over-engineer pretty slugs before the product flow is stable.

3. `#7` full per-discipline canvas overlays.
   - Current branch only wires `disciplineFilter` through to `CanvasViewport`
     and displays an active-discipline indicator.
   - Full implementation means backend canvas DTO must expose real discipline
     data for electrical/sanitary/civil/etc. and frontend must render separate
     Konva layers from that data.
   - Do not claim full overlay PASS from the current indicator-only work.
   - It is acceptable to keep this as follow-up if the report states it clearly.

The completed bug-fix bucket is separate:

- `#0/#1/#2/#3/A6/#6/#7-wire` are the current local fixes to verify.
- `#4`, full `#7`, and any richer `#5` UX remain follow-up unless implemented
  and proven with tests.

## RCA: Why This Escaped Phase 24 / Phase 25

This was not proof that every prior gate was fake. It was green-by-wrong-coverage.

Phase 24 mostly proved CAD/export/document metadata and artifact gates. It did
not prove realistic Brief Mode multi-turn convergence.

Phase 25 had prompt robustness and one-turn/happy-path checks, but it did not
force the manual user path:

1. Send an incomplete brief.
2. Answer follow-up fields later.
3. Trigger a correction.
4. Confirm that correction.
5. Preserve new fields from the confirm turn.
6. Stop re-asking answered questions.
7. Clear `north_direction` and engineer confirmation when actually answered.
8. Survive page refresh.

The old tests checked JSON shape, no-crash behavior, one-turn extraction, or
fixture output. They did not assert conversation convergence.

## Bug-by-Bug Truth Table

| ID | Product symptom | Current status | Code surface | Proof status |
|---|---|---|---|---|
| #0 | Refresh wipes brief state | Fixed locally with localStorage snapshot | `useBriefConversation.ts` | Unit not applicable; live E2E added, needs deployed proof |
| #1A | Correction confirm drops new fields | Fixed locally | `advance_turn()` + `brief.py` | Unit proof exists |
| #1B | Follow-ups re-ask answered fields | Fixed locally | `brief.py` uses accumulated `state.unresolved` | Unit proof exists |
| #2 | `north_direction` cannot leave unresolved | Fixed locally with resolver | `brief_contract.py` | Unit proof exists |
| #3 | engineer confirmation cannot leave unresolved | Fixed locally with explicit engineer ack | `brief_contract.py` | Unit proof exists |
| A6 | UI buttons send unrecognized Confirm/Keep strings | Fixed locally | `ConversationState.apply_correction()` | Unit proof exists |
| #5 | Raw UUID URL | Partially fixed | `/p/:projectCode` redirect | Needs frontend/build/live proof |
| #6 | Canvas stuck at 800x600 | Fixed locally | `CanvasViewport` ResizeObserver + CSS | Needs visual/live proof |
| #7 | Discipline tabs inert | Partially fixed only | Prop wired + indicator | Full overlays not done |
| #4 | Inline edit LOD 200/300 | Not implemented | Requires versioned spec edit mini-phase | Must remain follow-up |

## Do Not Regress These Invariants

Brief conversation:

- A pending correction resolution must not drop newly extracted fields from the
  same turn.
- Follow-up questions must derive from accumulated conversation state, not only
  the sparse current turn.
- `front_orientation` does not equal true north. `north_direction` only clears
  when an explicit bearing or alignment phrase is parsed.
- A bare "confirm" must not imply engineer default acknowledgement. The message
  must contain engineer context such as `engineer`, `วิศวกร`, or equivalent.
- Frontend button strings must keep working:
  - `Confirm <field> = <value>`
  - `Keep <field> = <value>`
  - `Confirm all extracted BIM parameters`

Tests:

- Do not weaken the manual-flow assertions.
- Do not replace convergence checks with shape-only JSON checks.
- Do not use page.route mocks or fake localStorage auth in live E2E.
- Do not pass when the flow loops, re-asks answered fields, or loses fields.

## Minimum Test Gate To Close False Green

Local safe backend gate:

```powershell
$env:DATABASE_URL='postgresql+asyncpg://postgres:postgres@127.0.0.1:1/scaffold_dummy'
$env:SCAFFOLD_SKIP_DB_SEED='1'
py -3 -m pytest src/backend/tests/unit/test_bug_fixes_phase25.py -q
py -3 -m compileall -q src/ai/nlp/conversation_state.py src/ai/rag/brief_contract.py src/backend/app/api/brief.py
```

Frontend gate:

```powershell
cd src/frontend
npm run lint
npm run build
```

Deployed acceptance must prove:

- Turn 1 partial brief.
- Turn 2 answers plot dimensions, north alignment, and engineer deferral.
- Turn 3 confirms correction.
- `site.plot_width_m` and `site.plot_depth_m` survive the correction.
- `north_direction` and `engineer_default_confirmation` are not unresolved.
- Follow-ups do not repeat plot width/depth.
- A spec is generated or the response explicitly explains a remaining real blocker.
- Page refresh keeps extracted parameters visible.
- Screenshots and network evidence are attached.

## Test-Hardening Contract When Another Agent Is Editing Tests

The owner may have another agent editing tests at the same time. Treat test
files as shared work and do not overwrite blindly.

Before editing any test file:

```powershell
git status --short --branch
git diff -- src/backend/tests src/frontend/e2e scratch/test_live_file_open_artifacts.py
```

If another agent has touched the same test file:

1. Stop broad edits to that file.
2. Read the diff.
3. Keep strict assertions.
4. Integrate only compatible changes.
5. Report conflicts instead of overwriting.

Test changes must make false green harder, not easier. In particular, do not:

- add `page.route`, request mocks, response mocks, fake `localStorage` auth, or
  synthetic API responses to live E2E acceptance tests;
- turn required behavior into `pytest.skip`, `test.skip`, `if present then
  check`, `try/catch ignore`, `assert true`, broad `toBeTruthy()`, or log-only
  evidence;
- accept a 200 response without checking the conversation state outcome;
- accept a generated artifact without parsing/opening it when the test is an
  artifact proof;
- reduce the manual-test flow into a one-turn happy path.

Required strict behavior for the Brief Mode test agent:

- The multi-turn test must fail if `plot_width_m` / `plot_depth_m` are lost
  after correction confirmation.
- It must fail if `north_direction` or `engineer_default_confirmation` remain
  unresolved after the user explicitly answered them.
- It must fail if follow-up questions repeat answered fields.
- It must fail if refresh returns the user to a welcome-only state.
- It must record screenshots/network/test artifacts for live E2E evidence.
- It must keep #4 inline edit and full #7 overlays as follow-up unless actually
  implemented and proven.

Good division of labor:

- Test-focused agent: strengthen `src/frontend/e2e/live-integration.spec.ts`
  and unit/golden guards.
- Cipher: integrate product fixes, run CodeGraph impact, run review gates, push,
  and verify CI/CD/live E2E.

## What Old Chunks / Matrix Are Good For

Useful:

- Finding the manual-test RCA and related code surfaces.
- Routing agents to `brief.py`, `conversation_state.py`, `brief_contract.py`,
  `useBriefConversation.ts`, `CanvasViewport.tsx`, and `live-integration.spec.ts`.
- Preventing agents from treating #4 and full #7 overlays as already complete.

Not enough:

- They do not prove the deployed product works.
- They do not prove live E2E ran.
- They do not prove no greenwashing.

After editing this file, rebuild the local BM25 index and docs graph so Cipher
can retrieve this handoff:

```powershell
py -3 scratch/agent_context_rag/build_index.py
py -3 scratch/context_graph/generate_scaffold_docs_graph.py
py -3 scratch/context_graph/generate_spec_code_coverage_matrix.py
```

## Cipher Delivery Contract

Cipher must return:

- Context receipt: Graphify query, BM25 chunk IDs, CodeGraph symbols.
- Files changed.
- Tests run and exact results.
- CI run ID.
- CD/post-deploy run ID if deployed.
- Evidence that live E2E did not skip.
- Remaining gaps: #4 inline edit, #7 full overlays, #5 full pretty route.
- Final verdict: PASS, FAIL, or NEEDS_EVIDENCE.

If any gate fails, do RCA from the logs and fix product or test harness honestly.
Do not reduce the test to make it green.
