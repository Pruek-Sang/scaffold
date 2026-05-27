VERDICT: NEEDS_MORE_EVIDENCE

PROVEN_ROOT_CAUSE:
NOT_PROVEN

DISPROVEN_HYPOTHESES:
- NONE

EVIDENCE_USED:
- RCA packet live verdict artifact excerpt showing `verdict: NEEDS_EVIDENCE`, `needs_evidence_count: 8`, and `unaccepted_needs_evidence: []`
- RCA packet suspect-path descriptions for `src/frontend/e2e/live-integration.spec.ts`, `src/frontend/e2e/live-visual.spec.ts`, and `scratch/test_live_file_open_artifacts.py`
- Repository inspection was not completed because local shell failed with `windows sandbox: spawn setup refresh` and CodeGraph calls returned `user cancelled MCP tool call`

FAIL_PATH:
CD run `26479933958` post-deploy acceptance -> file-open verdict artifact -> accepted `NEEDS_EVIDENCE` items all treated as accepted -> final verdict remains `NEEDS_EVIDENCE`; exact code-path confirmation is missing because the referenced files and artifacts were not inspectable in this run.

MINIMAL_FIX:
NONE until direct repository evidence confirms the exact current filters, Canvas fallback branch, and accepted `NEEDS_EVIDENCE` contract implementation.

REGRESSION_TESTS:
- `cd src/frontend && npm run lint -- e2e/live-visual.spec.ts e2e/live-integration.spec.ts`
- `cd src/frontend && npx tsc --noEmit`
- `py -3 -m pytest scratch/test_accepted_needs_evidence_contract.py -q`
- Re-run or inspect CD post-deploy artifact for run `26479933958` after the fix candidate is applied.

DO_NOT_TOUCH:
- Production auth behavior
- Production Canvas behavior
- Live acceptance weakening, mocks, `page.route()`, fake storage, skipped tests, or `continue-on-error`
- Unrelated dirty-tree files listed in the RCA packet

NEXT_COMMANDS:
- `rg -n "status of 401|401 \\(\\)|filterNonCriticalConsoleErrors|assertCanvasState|empty_ok|canvas-empty-state|_ACCEPTED_NEEDS_EVIDENCE_SCOPE|needs_evidence|accepted_needs_evidence|expires_at|accepted_at|owner" src/frontend/e2e/live-integration.spec.ts src/frontend/e2e/live-visual.spec.ts scratch/test_live_file_open_artifacts.py`
- `gh run view 26479933958 --log > scratch/rca_26479933958.log`
- `gh run download 26479933958 -D scratch/rca_26479933958_artifacts`
- `Get-ChildItem -Recurse scratch/rca_26479933958_artifacts -Filter verdict.json | ForEach-Object { $_.FullName; Get-Content $_.FullName }`
- Collect Playwright trace/screenshot evidence for the Canvas new-project case showing whether a visible empty-state DOM exists when no canvas content renders.

CONFIDENCE:
LOW
