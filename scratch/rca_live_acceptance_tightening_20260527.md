# RCA Packet — Phase 23.7 Live Acceptance Tightening

## Trigger

User requested closing three accepted false-green risks without mock/fake/bypass/test weakening:

1. Narrow broad `401` console/pageerror filters.
2. Tighten Canvas empty-state fallback so new project pass requires a visible empty-state element.
3. Require owner/date/expiry metadata for every accepted `NEEDS_EVIDENCE` item.

## Current Branch / Commit / Dirty Tree

- Branch: `main`
- Recent HEAD from local log: `592f72c ci(cd): add emoji display names to workflow jobs`
- Prior relevant commit: `8105ed1 fix(phase-23.7): visual gate filter expected 401 auth probe console error`
- Dirty tree before this RCA includes unrelated existing changes in `.gitignore`, `.planning/*`, `bridge/latest-handoff.json`, docs, generated graph files, and many scratch files. Do not overwrite unrelated changes.

## Live Evidence / Symptom

CD run `26479933958` post-deploy jobs passed, but file-open verdict artifact remains honest `NEEDS_EVIDENCE`:

```json
{
  "verdict": "NEEDS_EVIDENCE",
  "pass_count": 18,
  "fail_count": 0,
  "needs_evidence_count": 8,
  "needs_evidence_doc_codes": [
    "mapping.floor_count",
    "A6",
    "A7",
    "X3",
    "owner.zip",
    "owner.zip/cover.pdf",
    "engineer.zip",
    "contractor.zip"
  ],
  "unaccepted_needs_evidence": []
}
```

This is not a mock/fake/bypass, but there are accepted exception surfaces that must be constrained.

## Suspect Files / Code Paths

- `src/frontend/e2e/live-integration.spec.ts`
  - Current final console filter ignores any message containing `status of 401` or `401 ()`.
- `src/frontend/e2e/live-visual.spec.ts`
  - `filterNonCriticalConsoleErrors()` ignores broad 401 substrings.
  - `assertCanvasState()` currently returns `empty_ok` when no placeholder and no rendered content are detected, assuming a new project.
- `scratch/test_live_file_open_artifacts.py`
  - `_ACCEPTED_NEEDS_EVIDENCE_SCOPE()` returns accepted codes only, with rationale in docstring but no machine-enforced owner/date/expiry.
  - `verdict.json` exposes accepted scope but not per-item metadata or expiry validity.

## Additional Evidence Collected After Codex `NEEDS_MORE_EVIDENCE`

Direct repo search confirmed the current broad exceptions:

- `src/frontend/e2e/live-visual.spec.ts:54-60`:
  - `filterNonCriticalConsoleErrors()` suppresses any error containing `status of 401` or `401 ()`.
- `src/frontend/e2e/live-integration.spec.ts:972-979`:
  - final console gate suppresses any error containing `status of 401` or `401 ()`.
- `src/frontend/e2e/live-visual.spec.ts:99-158`:
  - `assertCanvasState()` checks `page.getByTestId("canvas-empty-state")`, but the production component does not expose that test id.
  - fallback line returns `empty_ok` with description `No canvas content and no placeholder detected — assumed new project`.
- `src/frontend/src/components/Canvas2D/CanvasPage.tsx:64-82`:
  - production empty state uses class `canvas-empty-state` and `aria-label="Canvas needs brief data"`, not `data-testid="canvas-empty-state"`.
  - This proves the live visual test can miss the intended empty-state DOM and then pass via fallback assumption.
- `scratch/test_live_file_open_artifacts.py:121-151`:
  - accepted `NEEDS_EVIDENCE` scope is a bare set of codes.
  - No machine-readable `owner`, `accepted_at`, or `expires_at` is validated.
- Existing artifact `scratch/tmp-run-26479933958-post-test-evidence/verdict.json` confirms `needs_evidence_count=8`, `unaccepted_needs_evidence=[]`, and no accepted metadata block.
- Existing artifact `scratch/tmp-run-26479933958-post-test-evidence/coverage-matrix.json` confirms the eight active `NEEDS_EVIDENCE` rows include rationale strings but no structured expiry metadata.

## Constraints / DO_NOT_TOUCH

- Do not weaken live assertions.
- Do not add mocks, `page.route()`, route fulfillment, fake localStorage, or bypassed auth.
- Do not skip tests or introduce `continue-on-error`.
- Do not alter production behavior to satisfy tests.
- Do not touch unrelated dirty-tree files.
- Do not claim all features/docs are complete while `NEEDS_EVIDENCE` remains.

## Hypotheses

1. Broad 401 substring filters can hide real auth bugs unrelated to the known initial auth probe.
2. Canvas fallback can hide a broken empty-state DOM because it accepts blank/no-placeholder as new project.
3. Accepted `NEEDS_EVIDENCE` scope can become a frozen gap because accepted items lack machine-readable owner/date/expiry.

## Proposed Minimal Fix

1. Replace broad 401 substring filtering with an allowlist tied to observed 401 responses on known unauthenticated auth-probe endpoints only (`/api/v1/me` and `/api/v1/auth/refresh`) and use it only for console messages matching explicit request-failure wording.
2. Make Canvas new-project acceptance require visible empty-state DOM (`data-testid="canvas-empty-state"` or existing `.canvas-empty-state[aria-label]`). If neither empty state nor rendered canvas exists, hard fail.
3. Replace accepted scope set with accepted metadata map: `owner`, `accepted_at`, `expires_at`, `rationale`, `unblock`; validate required keys and expiry; add metadata/invalid list to `verdict.json`; fail teardown on unaccepted or invalid/expired accepted NEEDS_EVIDENCE.

## Regression Tests To Run

- `cd src/frontend && npm run lint -- e2e/live-visual.spec.ts e2e/live-integration.spec.ts` if supported; otherwise `npx tsc --noEmit` / existing frontend checks.
- `py -3 -m pytest scratch/test_accepted_needs_evidence_contract.py -q` (new targeted contract test, if implemented).
- `powershell -NoProfile -ExecutionPolicy Bypass -File scratch/live_smoke_fast.ps1 -ApiUrl <gateway> -FrontendUrl <frontend> -RagUrl <rag>` for local smoke script sanity if workflow changes are made.

## RCA Request

Confirm whether the above hypotheses are supported by the evidence and whether the proposed fixes are the smallest safe changes. Return `ROOT_CAUSE_CONFIRMED` only if evidence is sufficient; otherwise request exact missing evidence.
