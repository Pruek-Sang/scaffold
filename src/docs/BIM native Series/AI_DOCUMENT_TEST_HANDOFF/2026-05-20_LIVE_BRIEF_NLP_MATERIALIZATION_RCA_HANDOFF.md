# 2026-05-20 Live Brief NLP + Materialization RCA Handoff

## Purpose

This handoff records the current RCA for the live acceptance failure reported during the Refactor Wave 1-4 / pre-Phase 24 gate.

It is meant for Cipher or another agent to continue the fix without guessing. The key question is whether the deployed product can take a real brief, create a `ProjectSpec`, materialize Floors/Rooms, create a DesignRun, and produce real artifacts.

## Executive Verdict

Current status is **NOT ready for Phase 24**.

The issue is not simply "NLP cannot read Thai" and not proven to be a Gemini key problem. The verified failure chain is:

1. The deployed live artifact smoke test submits a Thai brief that is readable and partially parsed.
2. That smoke brief is not sufficient for `ConversationState.is_ready` because it lacks at least `front_orientation` and `occupant_count`.
3. Therefore `spec_generated=False` and `spec_id=None`, so the artifact pipeline cannot proceed.
4. When a ready-enough brief is submitted and materialization starts, the live backend returns `500`.
5. Cloud Run logs show the real backend crash: `UndefinedColumnError: column floors.status does not exist`.

This means there are two separate blockers:

| Blocker | Severity | Verified Cause |
|---|---:|---|
| Live smoke does not prove artifact pipeline | P0 | `scratch/test_live_artifact_smoke.py` uses an incomplete brief and CD marks the failure non-blocking |
| Ready brief crashes backend | P0 | ORM/service expects `bim.floors.status`, but deployed DB schema does not have that column |

## What Cipher Said vs What Evidence Shows

| Claim | Current Finding |
|---|---|
| `src/ai/nlp/pipeline.py` is the NLP pipeline | Correct. `src/backend/app/api/brief.py` imports `NlpPipeline` from `src.ai.nlp.pipeline`. |
| Mapping is all `_missing` | Not supported by the latest direct evidence. Current live smoke brief maps floor/bed/bath/budget/land area correctly. |
| Thai response text is mojibake on Cloud Run | Not proven. Direct HTTP JSON response contains Thai Unicode escapes for `response_text`. PowerShell/log display can render Thai as mojibake, so raw HTTP/body evidence is required. |
| Gemini key may be missing | Possible but not the primary verified blocker. The current smoke values are extracted by deterministic parsing without Gemini. |
| NLP/encoding must be fixed before Wave 1-4 PASS | Partly wrong. Parser coverage needs hardening, but the immediate live artifact blocker is incomplete smoke input plus DB schema mismatch. |

## Evidence

### 1. Current Code Paths

- Brief API: `src/backend/app/api/brief.py`
- NLP orchestrator: `src/ai/nlp/pipeline.py`
- Deterministic parser: `src/ai/rag/brief_contract.py`
- Conversation readiness: `src/ai/nlp/conversation_state.py`
- Materialization: `src/backend/app/services/brief_materialization.py`
- Floor/Room ORM: `src/backend/app/models/bim_core.py`
- Room provenance migration: `src/database/migrations/versions/019_room_provenance.py`

### 2. Readiness Contract

`ConversationState.is_ready` currently requires only these critical fields:

```text
site.land_area_sqw
program.occupant_count
site.front_orientation
```

Source: `src/ai/nlp/conversation_state.py`, `_CRITICAL_READY_FIELDS`.

The live artifact smoke brief is:

```text
บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตร.ว.
```

It does not include occupant count or front orientation, so `spec_generated=False` is expected even when parsing works.

### 3. Latest CD Is Green But Does Not Prove Live Artifact Acceptance

Latest checked CD run:

```text
CD Deploy run: 26161029550
post-deploy-smoke job: 76958728405
overall conclusion: success
```

However the post-deploy job contains:

```yaml
- name: Live artifact smoke test — minimal pipeline (Track A6)
  continue-on-error: true
  run: pytest scratch/test_live_artifact_smoke.py -v
```

Source: `.github/workflows/ci-cd.yml`.

The live artifact smoke test failed inside the green CD run:

```text
scratch/test_live_artifact_smoke.py::test_artifact_pipeline_xlsx_export FAILED
AssertionError: Could not resolve spec_id after brief + retries.
Brief spec_id=None, spec_generated=False
```

Because of `continue-on-error: true`, the job and CD can still be green.

### 4. Direct Live API Probe: Current Smoke Brief

Direct live API probe against:

```text
https://scaffold-gateway-rc5mtgajza-as.a.run.app
```

For the current smoke brief, deployed API returned:

```json
{
  "spec_generated": false,
  "spec_id": null,
  "program": {
    "floor_count": 2,
    "bedroom_count": 3,
    "bathroom_count": 2,
    "occupant_count": {"_missing": true},
    "parking_count": {"_missing": true},
    "budget_million_thb": 2.5
  },
  "site": {
    "land_area_sqw": 50.0,
    "front_orientation": {"_missing": true},
    "plot_width_m": {"_missing": true},
    "plot_depth_m": {"_missing": true}
  },
  "unresolved": [
    "plot_width",
    "plot_depth",
    "road_orientation",
    "parking_count",
    "number_of_users",
    "engineer_default_confirmation"
  ]
}
```

This directly disproves the broad claim that all mapping fields are `_missing` for this brief.

### 5. Direct Live API Probe: Ready Brief

When a ready-enough brief is submitted so materialization can proceed, the deployed API returns `500 Internal Server Error`.

Cloud Run logs show:

```text
File "/app/app/api/brief.py", line 320, in create_brief_turn
  await materialize_brief_to_rooms(
File "/app/app/services/brief_materialization.py", line 245, in materialize_brief_to_rooms
  result = await db.execute(stmt)
...
sqlalchemy.exc.ProgrammingError:
asyncpg.exceptions.UndefinedColumnError: column floors.status does not exist
```

This is a schema/runtime mismatch. Code expects `Floor.status`; deployed DB does not have `bim.floors.status`.

Relevant code/migration:

- `src/backend/app/models/bim_core.py` defines `Floor.status`.
- `src/backend/app/services/brief_materialization.py` creates `Floor(..., status="preliminary", source_spec_id=...)`.
- `src/database/migrations/versions/019_room_provenance.py` adds `bim.floors.status` and `bim.floors.source_spec_id`.

Likely causes:

1. Migration `019_room_provenance.py` was not applied to the live Neon DB.
2. Migration history applied in CI/test DB differs from production DB.
3. The deploy pipeline does not run or verify `alembic upgrade head` before promoting traffic.

## RCA Tree

### P0-A: Live Artifact Acceptance Is Not Actually Blocking

Cause:

```text
Live artifact smoke fails, but .github/workflows/ci-cd.yml marks it continue-on-error.
```

Impact:

```text
CD green does not prove Brief -> Spec -> DesignRun -> Export works.
```

Fix:

```text
Make live artifact smoke blocking once the schema issue is fixed.
Before that, mark CD verdict as DEPLOY GREEN / PRODUCT ACCEPTANCE FAIL.
```

### P0-B: Smoke Brief Is Not Ready By Current Product Contract

Cause:

```text
GOLDEN_BRIEF lacks front_orientation and occupant_count.
```

Impact:

```text
spec_generated=False is expected. The test cannot reach design run/export.
```

Fix:

```text
Use a canonical ready brief for artifact smoke:
บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน
```

Also keep a separate partial-brief test that asserts:

```text
spec_generated=False
unresolved includes road_orientation and number_of_users
response asks follow-up questions
```

### P0-C: Live DB Schema Does Not Match ORM

Cause:

```text
Code expects bim.floors.status, but live DB does not have it.
```

Impact:

```text
Any ready brief that reaches materialize_brief_to_rooms can crash with HTTP 500.
```

Fix:

```text
Verify alembic current/head on live DB.
Apply missing migration safely.
Add a deploy gate that checks required columns before post-deploy acceptance:
- bim.floors.status
- bim.floors.source_spec_id
- bim.rooms.status
- bim.rooms.source
- bim.rooms.confidence
- bim.rooms.source_spec_id
- bim.rooms.source_mapping_run_id
- bim.rooms.name_th
```

### P1-D: Tests Are Too Weak About Semantics

Current `scratch/test_post_deploy_brief.py` asserts:

```text
mapping exists
no nulls after sanitizer
follow_up_questions is a list
spec_generated is bool
project_id matches
```

It does not assert:

```text
floor_count == 2
bedroom_count == 3
bathroom_count == 2
budget_million_thb == 2.5
land_area_sqw == 50
spec_generated behavior matches readiness
Thai response text is human-readable in browser/raw JSON
```

Fix:

```text
Add semantic assertions, not just shape assertions.
```

### P1-E: Gemini / Vector Search Is Not The Correct First Fix

Gemini and RAG can improve explanation and messy-language fallback, but should not hide deterministic parser failures.

Correct layering:

```text
Tier 1/2 deterministic parser must pass canonical Thai and English briefs without LLM.
Gemini fallback is for messy/ambiguous input.
RAG/vector is for citations/explanations, not the source of truth for floor/room/export fields.
```

## Required Fix Order

1. Verify live DB migration state:

```powershell
alembic current
alembic heads
```

Run this against the same DB used by deployed Cloud Run, without printing secrets.

2. Apply or repair migration 019 on live DB:

```powershell
alembic upgrade head
```

Only do this after confirming no duplicate/partial columns or constraints would break production.

3. Add schema guard test:

```text
fail if live DB lacks columns required by current ORM/materialization.
```

4. Split live brief tests into two cases:

```text
Partial Thai brief -> spec_generated=False + clear unresolved/follow-up.
Ready Thai brief -> spec_generated=True + ProjectSpec + Floor/Room rows.
```

5. Update artifact smoke to use the ready brief and make it blocking after DB schema fix.

6. Add live evidence logging:

```text
project_id
conversation_id
mapping_run_id
spec_id
design_run_id
export_id
mapping program/site fields
response_text raw JSON sanity
```

7. Only then continue to Phase 24.

## Acceptance Criteria

Do not declare PASS until all are true:

- `POST /api/v1/brief/projects/{project_id}/turns` with ready Thai brief returns 201/200 and `spec_generated=True`.
- Response mapping contains the expected values:
  - `floor_count=2`
  - `bedroom_count=3`
  - `bathroom_count=2`
  - `budget_million_thb=2.5`
  - `land_area_sqw=50`
  - `front_orientation=north`
  - `occupant_count=4`
  - `parking_count=1` if included in brief
- A `ProjectSpec` row is created for the same project.
- `bim.floors` and `bim.rooms` rows are created for the same project/spec.
- DesignRun can be created from that `spec_id`.
- At least one real export can be generated and downloaded.
- File content is parsed, not just byte-counted.
- CD no longer hides live artifact failure if the gate is being used for acceptance.

## Prompt To Give Cipher

```text
Cipher, stop Phase 24. Read this RCA first:
D:\Linux_Work\SCAFFOLD\src\docs\BIM native Series\AI_DOCUMENT_TEST_HANDOFF\2026-05-20_LIVE_BRIEF_NLP_MATERIALIZATION_RCA_HANDOFF.md

Then reread:
1. AGENTS.md
2. src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md
3. src/docs/governance/REVIEW_PACKET_CONTRACT.md
4. src/docs/reference/Refactor/2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md
5. src/docs/reference/Refactor/2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md
6. src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md
7. src/docs/reference/Refactor/01_WAVE1_AUTH_GUARD.md
8. src/docs/reference/Refactor/02_WAVE2_DATA_CONTRACT.md
9. src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md
10. src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt

Your job now is RCA + fix, not passive reporting.

Hard findings to respect:
- Do not claim "mapping all missing" unless you show the raw response body.
- Current live smoke brief is partial and cannot generate spec under the current readiness contract.
- A ready brief currently triggers HTTP 500 because Cloud Run logs show `column floors.status does not exist`.
- CD green is not acceptance because live artifact smoke is continue-on-error and Playwright live E2E can be skipped.
- Do not use Gemini/vector search to hide deterministic parser or schema problems.

Execute in this order:
1. Verify live DB migration state against the same Neon DB used by Cloud Run. Do not print secrets.
2. Confirm whether migration `019_room_provenance.py` is applied.
3. If safe, apply/repair the missing migration so `bim.floors.status` and related Wave 2 provenance columns exist.
4. Add/extend tests:
   - partial Thai brief: expects spec_generated=False with unresolved/follow-up questions.
   - ready Thai brief: expects spec_generated=True and exact mapping values.
   - live artifact smoke: uses ready Thai brief and proves ProjectSpec -> Floor/Room -> DesignRun -> Export lineage.
   - semantic file-open test for at least XLSX after live export.
5. Fix product code only where needed. Do not weaken tests, do not mock live endpoints, do not skip required artifacts.
6. Update `.github/workflows/ci-cd.yml` only if justified by this RCA: live artifact acceptance must not be represented as PASS while continue-on-error hides failure.
7. Save evidence under `scratch/acceptance-runs/refactor-pre-phase24/`.
8. Update `scratch/acceptance-runs/refactor-pre-phase24/REVIEW_PACKET.md`.
9. Run the governance validator.
10. Poll CI and CD every 60-90 seconds. If any watched run fails, stop waiting immediately and do RCA.

PASS requires:
- CI success
- CD success
- live artifact smoke actually passes, not hidden by continue-on-error
- ready Thai brief produces spec_id
- live DB schema matches ORM
- downloaded artifact opens/parses and contains the same project/spec values

If this is too risky architecturally, ask ChatGPT/Codex CLI reviewer and Claude CLI advisor. If still unresolved, record exact tech debt with file path, risk, and next action. Do not ask whether to continue after each green CI step; continue until PASS or BLOCKED/NEEDS_EVIDENCE.
```

## Notes For Future Agents

- PowerShell and GitHub logs can render Thai as mojibake. Use raw HTTP JSON, `ascii()`/Unicode escapes, browser screenshots, or UTF-8-safe file reads before declaring an encoding bug.
- The current issue is not just UX. It blocks the core product pipeline.
- Phase 24 exporter evaluation is not meaningful until live Brief -> Spec -> Floors/Rooms -> Export lineage is proven.

## Addendum — 2026-05-20 20:35 ICT, After SP1-SP3 Commit

Latest checked commit:

```text
f3b891f fix(tests): SP1+SP2+SP3 — live acceptance test fixes
```

Observed changes:

- `scratch/test_live_artifact_smoke.py`
  - Adds explicit UTF-8 request body encoding.
  - Expands `GOLDEN_BRIEF` to include orientation, occupants, and parking.
- `src/frontend/e2e/live-integration.spec.ts`
  - Adds a project creation step after login before navigating to Brief.
- CI for `f3b891f` succeeded.
- CD run `26165525483` was still in progress when checked; `build-push` was running.

Important correction to Cipher's latest RCA:

```text
"ตร.ว." itself is not proven to cause the 500.
```

Evidence:

- The earlier direct live probe using the old smoke brief with `ตร.ว.` returned `201`, parsed floor/bed/bath/budget/land area, and correctly returned `spec_generated=false` because the brief was missing readiness fields.
- The `500` appears when the brief becomes ready enough to trigger `materialize_brief_to_rooms()`.
- Cloud Run logs still point to the same hard backend error:

```text
asyncpg.exceptions.UndefinedColumnError: column floors.status does not exist
```

Therefore the active P0 remains:

```text
Live DB schema is behind the ORM/materialization code.
```

Recommended next Cipher action:

```text
Do not choose xfail strategy for spec generation.
Fix/verify live DB migration state first.
The live product cannot be called acceptance-ready while a ready brief causes HTTP 500.
```

Specific next checks:

1. Confirm whether live Neon `alembic_version` is at `019_room_provenance` or newer.
2. Confirm whether `bim.floors.status` exists in the live DB.
3. Confirm whether all migration 019 columns exist:
   - `bim.floors.status`
   - `bim.floors.source_spec_id`
   - `bim.rooms.status`
   - `bim.rooms.source`
   - `bim.rooms.confidence`
   - `bim.rooms.source_spec_id`
   - `bim.rooms.source_mapping_run_id`
   - `bim.rooms.name_th`
   - `bim.exports.scope`
   - `bim.exports.room_id`
   - `bim.design_runs.assumptions`
4. If missing, apply the migration or create a safe repair migration/script with before/after evidence.
5. After DB is fixed, rerun the ready Thai brief live test and require:
   - `spec_generated=true`
   - non-null `spec_id`
   - Floor/Room rows exist
   - DesignRun completes
   - XLSX export downloads and opens

Do not declare Wave 1-4 final PASS or Phase 24 ready until this live lineage passes.
