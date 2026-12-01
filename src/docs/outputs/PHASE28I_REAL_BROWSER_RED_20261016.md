# Phase28I - Real Browser Source RED And PUMP UI Evidence

Status: LOCAL BROWSER ASSERTION RED / CI WIRING RED / NOT REPAIRED / NOT DEPLOYED.
Previous Goal turn was PROGRESS: recorded26Unit+10API failures and new PUMP API
PDFs. This turn adds actual browser/source/paint/document proof, not another
status-only plan. Read the33-issue root-cause plan and source RCA with this file.

## What Actually Ran

`src/frontend/e2e/report-source.e2e.ts`, explicit
`playwright.report-source.config.ts`, command npm run e2e:report-source.
Collection verified1test/1file. It is a separate targeted live-style runner,
not implicitly claimed part of the default *.spec.ts suite or current Cloud job.
No test.skip/fixme/fail, browser interception, fake API, injected auth storage,
replaced app lifespan or simulated Canvas. Test-only @types/node20.19.0 was
declared/pinned; lockfile adds only this package and undici-types6.21.0.

Actual local stack: normal Vite development mode (NOT mode=e2e, which aliases
react-konva to a shim), main:app through Uvicorn, real PostgreSQL owned test DB,
real account registration and UI login. Primary create-project/Brief/design-run
and document actions use actual UI; independent GET calculation readback and
cleanup use actual authenticated HTTP, not replacements of UI generation.

The source freeze captured980Git-listed product/test/config/reference files
and installed Python dependencies before the final run, then verified identical
after it and BEFORE these checkpoint updates:
`scratch/report-browser-final-freeze-20261016/source-manifest.json`.
SHA256 0c03df5e3a9754d68eaf2abc46d4f9c8ade155b660fc563bf547ad6fa46f232a.
This is a dirty-tree local baseline, not exact-SHA Cloud proof or all-repo docs
freeze. No engineering production code was changed in this continuation.

## Actual RED And Positive Checks

Final browser JUnit:1test FAILED,0errors/skips; actual exit1;15.944865s total.
Five actual source/layout assertion messages, NOT five separate tests:

1. Explicit50sqwah became runtime80.
2. Explicit land input provenance became system_default.
3. Actual persisted branch wires remain below their own declared minimum.
4. Unselected AC remains in parking/utility/hallway.
5. Actual Konva room-name and area rectangles overlap in5of6ground-floor rooms.

Real Canvas floor/room IDs match the captured immutable design run. Actual
painted dark-ink samples=7654, six room label groups resolved; not an empty
canvas or shim. Measured name/area overlap regions (screen client-rect px2):
Living673.6698, Kitchen476.8674, Dining476.8674, Utility668.4598, Parking476.8674.
The screenshot visibly confirms overlap. These rectangles are real rendered
Konva geometry, not source-estimated text boxes; exact glyph ink and all other
viewport/annotation contracts remain separate work.

RCA before repair: RoomLabel.tsx wraps the name using auto height but places
area text with a fixed font-size offset, so extra name lines do not move the
area baseline. Preserve model positions, text size and source numbers when
repairing layout. The static App header House Rattanathibet v0.8 also is not the
actual project name: observed UI truth gap, not tested/closed by this scenario.

Full evidence under scratch/report-browser-final-20261016:

- browser.log and browser.xml: original full assertion output/JUnit.
- runner-receipt.json: actual process exit, unchanged real-app/shim flags and
  exact-owned cleanup; no credentials included.
- evidence-audit.json: independently parsed failure messages, source IDs,
  code/evidence hashes, real Canvas metrics, PDF/math/manifest checks.
- browser/report-source.e2e.ts-Phase-825c8-area-and-engineering-source/:
  actual-source-readback.json, actual-canvas-metrics.json, actual-canvas.png.

## PUMP: Browser Generate, Preview And Download Really Worked

The same UI-created run opened Documents, generated PUMP-CALC from its actual
card, opened its real PDF viewer, painted pages1and2 with different frame hashes,
and downloaded through the modal's Download control. The file bytes equal the
viewer's actual in-memory Blob; export manifest hash equals those exact bytes.
The test still exits1for the five source/layout defects; successful PUMP steps
are bounded positive evidence, not a fake-green scenario.

- Project59f2fb75-ab00-4815-a788-95293b872981.
- Spec76600f4a-be88-45b8-8f03-19de9c2ab902.
- Run983ed6ad-f5e9-451d-9aa2-f8eadc768b2a.
- Export97032b10-cf1c-4fe0-9cb5-35d9ccbf3ebf.
- Download SHA2563292480d1919f252d87ab8f57ab97fa7a92304ab94b72e66c9b28f71132cd43b.
- File: scratch/report-browser-final-20261016/browser/report-source.e2e.ts-Phase-825c8-area-and-engineering-source/PUMP-CALC-browser.pdf.
- actual-pump-ui-readback.json binds UI/project/spec/run/export/Blob/download.
- actual-pump-preview-1.png / actual-pump-preview-2.png retain actual UI renders.
- Independent reader opened2actual420x297mm pages, checked run text and exact
  flow/power cells, recomputed291.8W from Q/rho/g/head/efficiency. This does not
  validate assumed20m head, nominal20mm supply, actual ID/pressure/curve/safety.

This is a NEW throwaway-house PDF, not recovered historical PUMP evidence and
not the canonical vault house. No canonical CAD snapshot images were replaced.
All16document types, XLSX/BOQ/CAD/native and every PDF cell remain unverified by
this one PUMP path. Small fit-to-view PDF text is not readability signoff.

## CI Coverage Gap Is Now An Explicit Failing Guard

New golden_fast test:
`src/backend/tests/golden/test_phase28i_report_browser_gate_contract.py`.
Actual execution1FAILED,0errors/skips, exit1,1.10s:
scratch/report-browser-ci-golden-red-20261016.log / .xml.
Failure R16-X-1-CI-WIRING: post-deploy-live-e2e invokes only the old live suite,
not the new report-source command/config. The guard also requires unsuppressed
execution and exact deploy frontend/gateway URL bindings when wired.

This is a STATIC CI COVERAGE defect, not a Cloud run. Do not claim old green CI
exercises the new predicates. Wire the mandatory job and actual throwaway-user
Cloud lifecycle before post-deploy acceptance. Local SQL cleanup is deliberately
restricted to the isolated local DB, not presented as a Cloud deletion API.
No external reviewers/subagents, CI run, push, deploy or Actions upload occurred.

## Honest Failed Attempts And Cleanup

- report-browser-baseline-20261016: startup readiness503 because the local
  non-SSL PostgreSQL was paired with DATABASE_SSL=true. No browser engineering
  assertion ran. Correct local-only env DATABASE_SSL=false, DEBUG=false; keep
  Cloud SSL unchanged. Actual readiness then returned200; no dependency bypass.
- report-browser-local-db-20261016: test expected Brief200 but actual route
  contract is201. Corrected to exact201, not a relaxed status assertion.
- report-browser-ui-source-20261016 and report-browser-pixel-source-20261016:
  actual engineering/source RED before extending document UI coverage.
- report-browser-documents-source-20261016: first network-observer body appeared
  empty despite200. Do not classify that alone as a corrupt backend PDF. Use
  the actual viewer-bound Blob (as the existing live helper does), then enforce
  original PDF magic, byte equality and manifest hash. The exact cause of the
  earlier observer race was not proven; raw failed log remains preserved.
- report-browser-bound-preview-20261016: actual PUMP UI path succeeded while
  engineering/source assertions remained RED; final run adds non-stale-frame
  checks. No failed logs were overwritten or tests skipped.

All owned server process trees were stopped after each run. Six actual browser
attempts created6accounts/6projects; runner queries prove exact-owned cleanup
and preservation of every preexisting project/user ID. Separate final psql
readback independently reports projects|0 and users|0 for all six UUID sets:
scratch/report-browser-final-20261016/independent-cleanup.log. Initial SSL-only
attempt created none. This is not whole-Cloud isolation/cleanup acceptance.

## Verification And Next Work

- App frontend type-check: exit0; targeted strict browser/config TypeScript:0.
- Ruff on new Python runner/auditor/golden guard:0; targeted diff whitespace:0.
- Browser evidence audit:0, not product acceptance; exact source freeze verified.
- Full local regression, all33report baseline/negative controls, all-sheet CAD
  geometry/scale/ink, remaining engineering authority/roof/stair/vehicle/wiring/
  sanitary/PUMP design completeness, exact historical sanitary hash RCA and
  full business documents remain OPEN. Human CAD editing remains DEFERRED.

Continue the required baseline inventory, then root repairs and identical-test
GREEN, full regression and exact-SHA CI/Cloud/native/live. Keep existing budgets,
true scale, source inventory and Ref detail requirements. No Goal/LOD350 PASS.
