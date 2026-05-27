VERDICT: ROOT_CAUSE_CONFIRMED

PROVEN_ROOT_CAUSE:
The false-green risk is caused by live acceptance gates that accept broad exceptions instead of constrained, machine-checkable evidence: both visual and integration tests suppress generic 401 console substrings, Canvas visual acceptance can pass a blank/no-placeholder state via `empty_ok`, and accepted `NEEDS_EVIDENCE` items are represented as bare codes without enforced owner/date/expiry metadata.

DISPROVEN_HYPOTHESES:
- NONE

EVIDENCE_USED:
- `src/frontend/e2e/live-visual.spec.ts:54-60` broad 401 suppression for `status of 401` / `401 ()`
- `src/frontend/e2e/live-integration.spec.ts:972-979` broad final console gate suppression for `status of 401` / `401 ()`
- `src/frontend/e2e/live-visual.spec.ts:99-158` `assertCanvasState()` can return `empty_ok` when no placeholder and no rendered content are detected
- `src/frontend/src/components/Canvas2D/CanvasPage.tsx:64-82` production empty state uses `.canvas-empty-state` and `aria-label`, not `data-testid="canvas-empty-state"`
- `scratch/test_live_file_open_artifacts.py:121-151` accepted `NEEDS_EVIDENCE` scope is a bare code set with no metadata validation
- `scratch/tmp-run-26479933958-post-test-evidence/verdict.json` shows `needs_evidence_count=8`, `unaccepted_needs_evidence=[]`, and no accepted metadata block
- `scratch/tmp-run-26479933958-post-test-evidence/coverage-matrix.json` shows active `NEEDS_EVIDENCE` rows have rationale strings but no structured expiry metadata

FAIL_PATH:
CD post-deploy acceptance -> Playwright console/pageerror gates suppress broad 401 substrings; visual acceptance -> `assertCanvasState()` misses real empty-state selector and accepts blank state as `empty_ok`; file-open artifact test -> `_ACCEPTED_NEEDS_EVIDENCE_SCOPE()` accepts bare codes -> verdict reports no unaccepted gaps despite missing owner/date/expiry metadata.

MINIMAL_FIX:
Narrow 401 filtering to explicit known unauthenticated auth-probe endpoints and request-failure wording only; make Canvas new-project acceptance require visible empty-state DOM using the existing `.canvas-empty-state[aria-label]` or a nonbehavioral `data-testid`; replace the accepted `NEEDS_EVIDENCE` set with a metadata map requiring `owner`, `accepted_at`, `expires_at`, `rationale`, and `unblock`, then fail on missing/expired/invalid accepted metadata.

REGRESSION_TESTS:
- `cd src/frontend && npm run lint -- e2e/live-visual.spec.ts e2e/live-integration.spec.ts`
- `cd src/frontend && npx tsc --noEmit`
- `py -3 -m pytest scratch/test_accepted_needs_evidence_contract.py -q`
- `py -3 -m pytest scratch/test_live_file_open_artifacts.py -q`

DO_NOT_TOUCH:
- Production auth behavior
- Live auth bypass, mocks, `page.route()` fulfillment, fake localStorage
- Unrelated dirty-tree files
- Acceptance thresholds by skipping tests, weakening assertions, or adding `continue-on-error`

NEXT_COMMANDS:
- `Select-String -Path src/frontend/e2e/live-visual.spec.ts -Pattern "status of 401|401 \\(\\)|empty_ok|canvas-empty-state" -Context 3,3`
- `Select-String -Path src/frontend/e2e/live-integration.spec.ts -Pattern "status of 401|401 \\(\\)" -Context 3,3`
- `Select-String -Path scratch/test_live_file_open_artifacts.py -Pattern "_ACCEPTED_NEEDS_EVIDENCE_SCOPE|needs_evidence|expires_at|accepted_at|owner" -Context 4,6`
- `Get-Content scratch/tmp-run-26479933958-post-test-evidence/verdict.json`

CONFIDENCE:
HIGH
