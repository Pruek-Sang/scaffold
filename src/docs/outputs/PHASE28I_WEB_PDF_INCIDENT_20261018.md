# Phase28I - Web PDF Preview And Download Incident

## Latest User Recovery Confirmation - 2026-10-18

User says it works now but was stuck yesterday; agrees to keep investigation
and regression checks. Status USER_REPORTED_RECOVERED / INTERMITTENT_CAUSE_UNKNOWN.
This is user-observed recovery, not a newly executed Cloud verification or
proof of a production repair. Exact incident URL/export/runtime trace remains
unavailable. Do not ask the user to deliberately break/re-Generate it. Preserve
all old evidence and the all-PDF paint/download/CI gates; investigate available
historical logs within a bounded scope while document-correctness work proceeds.
Earlier failure descriptions below are historical reports, not current outage.

## Task Identity

Human report dated2026-10-17; checkpoint recorded2026-10-18 Asia/Bangkok.
Artesia self-inspection. Goal ACTIVE; this is an additive correctness/release
blocker, not a new cosmetic workstream or authorization to bypass RCA/RED gates.
Canonical checkout D:/Linux_Work/SCAFFOLD_canvas_detail, dirty HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763.
Status: INCIDENT_NOT_REPRODUCED / LOCAL_ALL_PDF_CONTROLS / CI_WIRING_RED.
No production engineering/viewer/download fix, actual Cloud CI execution or
deploy. The original docs-only checkpoint below is now supplemented by the
executed evidence; do not read its earlier unrun status as current.

## Executed Checkpoint - 2026-10-18

The previous Goal turn made progress by adding3incident rows. This continuation
executes actual browser tests and independent downloaded-file checks, not merely
another status restatement. The user clarified Generate/Download on the web;
the original failing URL/project/export is still unidentified.

| Evidence | Actual result | Scope / limit |
|---|---|---|
|Normal Vite development + actual main:app/PostgreSQL|6PASS,0errors/skips,83.926s, exit0|All6catalog PDF codes,22pages; fresh isolated runs, not historical incident|
|Real TypeScript + Vite production build served by vite preview|6PASS,0errors/skips,70.992s, exit0|Same6codes/22pages; stricter actual resize, independent canvas pixels and reopen Blob identity|
|Independent PyMuPDF reopen/extract/raster/hash audit|6PDFs/22pages valid in each run; actual browser bytes=preview=manifest; owned6accounts/6projects absent per run|Availability/file identity only, NOT all numerical/layout/scale/engineering acceptance|
|Post-deploy command guard module|2FAIL/6PASS,0errors/skips,1.22s, exit1|R16report gate andR17all-PDF gate both absent;6command-reader controls pass; not an executed Cloud job|
|Public candidate frontend/backend metadata +4JS assets|Recorded revisions/digests; HTTP200 JavaScript, matching5.4.624viewer/worker version literals|Read-only, no Cloud auth/Generate/Preview/Download proof and no identified user URL|

Actual PDF page counts in both local runs:
OWNER-SUMMARY6, FLR-PLAN-PDF2, SLD4, PIPE-LAYOUT3, STR-CALC5, PUMP-CALC2.
No passing scenario was artificially made RED. The new CI guard is genuinely
assertion RED; that does NOT establish the cause of the original runtime failure.

### Stronger Assertions And Preserved First Run

The first suite tested real modal downloads before waiting for paint, each
page's changing frame/pixel coverage and reopen. Self-review found its resize
assertion could read old rendered=true. Before the second run, the test was
strengthened to require actual canvas width/height reduction plus a new frame,
independent actual-canvas dark-pixel samples per page, and same-export/same-Blob
identity after reopen. The first logs remain unchanged; this was a test-coverage
improvement, not a production repair or engineering defect RED.

The CI command reader now tokenizes executable npm/pnpm/npx command arguments;
echo/comment/wrong-suite mentions cannot satisfy the gate. The actual workflow
has no matching command. Its complete failure messages/tracebacks are retained.
Cloud registration/account cleanup is not silently enabled: the local runner's
exact-owned SQL purge cannot substitute for an approved deployed lifecycle.

### Actual Commands, Source Freeze And Receipts

Cwd D:/Linux_Work/SCAFFOLD_canvas_detail; Python
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8.

1. `scratch/run_phase28i_report_browser_baseline.py --output scratch/report-pdf-ui-baseline-20261018 --suite pdf-incident`:
   exit0; normal development mode, no API/startup/Canvas shim replacement.
2. `scratch/run_phase28i_report_browser_baseline.py --output scratch/report-pdf-ui-production-20261018 --suite pdf-incident --frontend-mode production-build`:
   exit0; actual tsc --noEmit and vite build --mode production, actual built
   assets/worker served by preview. Build logs retained, no deploy performed.
3. Each run froze/verifies988product/test files. First manifest SHA256
   128542d3d3fa2e7244a366c318e955b2b99025511e7dce316d0012afce242c23;
   definitive production manifest SHA256
   59e2f01e428c597d2a06e10f7b8636d18792878fed962cbfdb601937eaad1507.
   Both pre/post verifiers exit0 before later checkpoint/CI-reader edits.
4. `scratch/audit_phase28i_pdf_incident_baseline.py --output scratch/report-pdf-ui-production-20261018 --require-measured-resize --public-assets scratch/report-pdf-cloud-triage-20261018/public-assets.json`:
   exit0; independent PDF parse/raster, measured resize/frame/ink and exact-owned
  6user/6project read-only DB cleanup check. Earlier development audit also exit0.
5. Whole test_phase28i_report_browser_gate_contract.py, pytest -q --tb=long:
  2FAIL6PASS, exit1. CI-final988source-file freeze verified unchanged, SHA256
   a34f50301aa49524712884b83c706a1c69df07d253eff1e03ffe607d84650afe.
   First2FAIL0PASS guard execution also retained separately, not overwritten.
6. Targeted strict TypeScript checking of the new spec/config and Ruff of
   runner/auditors/command guard: exit0. These are not full-regression claims.

Environment names: PYTHONPATH, DATABASE_URL, DATABASE_SSL, DEBUG,
VITE_SCAFFOLD_API_BASE_URL, CORS_ORIGINS, PLAYWRIGHT_BASE_URL, LIVE_API_URL,
REPORT_SOURCE_OUTPUT_DIR/JUNIT. Unit guard only SCAFFOLD_SKIP_DB_SEED=1.
No passwords/tokens are written in evidence. No Cloud project mutation/upload,
Git push or deployment. Existing owned local PostgreSQL was restarted after
actual no-process/listener checks; that is not a Neon failure or its incident RCA.

Evidence roots:
- scratch/report-pdf-ui-baseline-20261018/: browser.log/xml, runner-receipt.json,
  independent-pdf-audit.json, actual PDFs/screenshots/readbacks.
- scratch/report-pdf-ui-production-20261018/: same, plus frontend-build.log and
  actual locally built frontend assets.6owned accounts/projects independently
  absent per root; runner before/after inventory preserves pre-existing IDs.
- scratch/report-pdf-ci-final-20261018/: unit.log/xml andsource-manifest.json.
- scratch/report-pdf-cloud-triage-20261018/: public-assets.json andtwo revision
  metadata JSON files. These contain no secret values or auth/download proof.

### Observed Public Runtime, Not Identified Historical Runtime

Current candidate URL https://scaffold-web-portal-rc5mtgajza-as.a.run.app
served index-BzVWfbQl.js -> DocumentsPage-CrkiFP5P.js ->
PdfPreviewCanvas-CAEw-7FX.js -> pdf.worker.min-wgc6bjNh.mjs.
All4responses were200/application/javascript, not HTML fallbacks.
Frontend scaffold-web-portal-00220-9bc created2026-09-20T20:07:42Z,
image343f128b47f6e076e53623423899e36358912d07aa4322be8f7f861524458f13.
Backend scaffold-gateway-00259-22n created2026-09-20T20:09:13Z,
image14d774ad302d5f26e95c02ce85291ee8ab56513d78a60580426d155e1bb7abc7.
Revision creation dates alone do not prove historical traffic/config/assets
were identical on15-17 or identify the user's browser URL.

The local production PDF viewer chunk matches the observed public SHA256
40fddf76ea22ef73d969923e2ed21554299fd9d8051212ec2c1907a81ce03967;
worker matches f499515a0dc93d97787d693a75218a439675719283f56812067c036dcae1f8d5.
This excludes a byte difference in those TWO inspected assets only. Other
frontend assets, API base/config, old exports, browser/session/cache and actual
deployed execution are not established equivalent. Do not infer Cloud healthy
PDFs, a CDN cause, no configuration change or a completed timeline RCA.

### Visible Quality Caveat

The actual OWNER-SUMMARY first-page screenshot was viewed. It paints and
downloads, but its EXECUTIVE SUMMARY/Owner Summary Report headings are crowded.
Extracted span bounds overlap vertically (61.1969..89.7969 vs79.4102..97.6102pt).
Font span overlap is an inspection candidate, not independent glyph-ink proof;
retain the existing R16-X-1 document-readability work. Availability controls
must not be reported as all typography/numbers/scale/business documents PASS.

## Authority References

- Goal attachment pasted-text-1.txt, active28I-PLAN/STATE and AGENTS.md.
- [Original report amendment/33criteria](PHASE28I_REPORT_20261016_ROOT_CAUSE_PLAN.md).
- [Coverage inventory with additive incident register](PHASE28I_STAIR_RED_AND_ISSUE_COVERAGE_20261016.md).
- Original human note in Obsidian CAD Design Review - Phase28I/Artifacts/
  2026-10-16   Report issuse.md; new2026-10-17 paragraph and embedded image.
- LIVE_ACCEPTANCE_TEST_PROTOCOL, REVIEW_PACKET_CONTRACT and CAD_DOCUMENT_SKILL_ROUTING.
- [Earlier bounded real-browser PUMP evidence](PHASE28I_REAL_BROWSER_RED_20261016.md).

## Retained User Evidence

The user reports ALL web PDFs preview/download fail, previously usable on
October15-16 and not usable on17, with no additional push known to the user.
This breadth/timeline is user testimony, not a completed all-PDF reproduction.
The note explicitly says CAD download was NOT checked: keep CAD download
UNTESTED, not failed and not passed.

Screenshot shows Owner Summary / OWNER-SUMMARY, spinner Rendering PDF page,
white page area and a Download OWNER-SUMMARY.pdf button. It does not show the
download click/result, console, network, project/run/export IDs or app revision.
Page1/1 alone is not proof of PDF load: current PdfPreviewCanvas displays
Math.max(pageCount,1) while pageCount is initially0.

Exact pre-checkpoint report SHA256:
76bc26dbaace5e869de666e8ca2cee02f7b4924a06bc63b58da4132e3ffefdee.
Existing vault reference
[Pasted image 20261017224825.png](<C:/Users/Welcome/Documents/Obsidian Vault/Pasted image 20261017224825.png>) SHA256
6273a28dff25e1a6a5e0e767e48991fd3d93464514a99e5876a1986acee0a9fb.
New chat attachment codex-clipboard-0855013c-dbb9-48df-8ff6-7767652beafd.png
SHA256d375201c3c01c85383b6c46775dd6b28e646ac749d28a82e359994c29ce1cd68.
These image files have different bytes; do not claim identical-file provenance.
Keep the existing Obsidian embed; no regenerated image substitutes for it.

## Acceptance Contract And Additive Subtasks

Original33 R16 issue IDs stay unchanged. Add these3 R17 rows (36tracked issue
rows total); test parameter counts and shared defects are not unique issue counts.

| ID | Level | Required evidence / acceptance |
|---|---|---|
|R17-PDF-1|MUST|All applicable real PDF document codes, starting OWNER-SUMMARY and a multipage PDF: actual UI Preview reaches a bounded terminal state; valid PDFs paint nonblank canvas and correct source-bound page counts; page changes paint distinct frames. Resize, close/reopen and switching documents cannot leave stale frames or an endless spinner. Real failures surface actionable errors/retry, never fake success or an increased test timeout as a fix.|
|R17-PDF-2|MUST|Actual modal AND document-card download paths, as exposed, emit browser download events and complete without failure; saved bytes open as PDF, match preview/API/manifest SHA and project/spec/run/export lineage, filename/MIME/page count and expected document contents. Verify download independently of preview paint: a renderer failure must not be used to skip a valid-file download check. Expired auth/stale or missing artifacts must produce an honest error and documented recovery, not HTML/error bodies saved as PDF.|
|R17-REG-1|MUST|Explain why existing checks did not catch this incident and verify deployed runtime identity/timeline. Record actual prior/current frontend/backend revisions, image digests/build SHA, served JS/PDF-worker assets and relevant error/log timestamps; distinguish push, deployment, config, artifact/storage lifetime, browser cache/session and external dependency changes. Extend blocking real-browser CI/Cloud checks to assert every actual PDF paint/download, not only parsing/HTTP/Blob readiness; prove the new command ran against exact deployed SHA with run/job IDs and owned-data cleanup.|

Do not claim literal all-documents PASS when one actual code is ungenerated,
untested or blocked. Build inventory from product catalog/schedule/exports and
reconcile code coverage. Keep missing-source/design failures explicit; do not
silently omit a failing PDF from the matrix. No fallback sample/mock PDF.

## Code-Backed Triage, Not Proven Incident RCA

### Actual Data And UI Flow

src/frontend/src/components/DocumentPreviewModal.tsx loads
services/scaffoldApi.ts::downloadExportFile(exportId) ->
apiBinaryRequest(/exports/{id}/download) -> ExportDownload Blob ->
lazy PdfPreviewCanvas. Modal ready/download state and PDF paint state differ.
PdfPreviewCanvas uses the bundled pdfjs-dist worker URL, getDocument(data),
getPage, page.render, then actual pixel sampling before data-rendered=true.
Its pending awaits currently have no explicit terminal deadline. This is a
diagnostic boundary, NOT proof that a hung promise caused this screenshot.

Modal Download calls components/documentsCatalog.ts::downloadBlob: create
object URL -> temporary anchor click -> remove anchor -> revoke URL. It uses
the Blob, not the PDF canvas. Immediate revoke is an investigation candidate
for browser compatibility, not a confirmed RCA or permission for a speculative fix.

### Verified Coverage Gap

src/frontend/e2e/live-integration.spec.ts has genuine all-document UI coverage:
Preview network/Blob, actual browser download/save, same-byte hash and artifact
parser. Do NOT describe the entire existing suite as API-only.
However, its CANONICAL_DOCUMENT_CODES iteration closes each PDF dialog after
Blob/download/parse; it does not assert pdf-preview-canvas data-rendered,
pixel coverage or page navigation. A modal can therefore pass that particular
preview predicate without a painted PDF. This gap is verified from current code.

Its separate createAndDownloadExport helper is API-level download/parse, not
evidence that the PDF canvas painted. Component DocumentsPage tests also use
download spies; those are not real PDF.js/Cloud/browser download evidence.

src/frontend/e2e/report-source.e2e.ts DOES assert real PDF paint, two distinct
PUMP pages and same-Blob browser download. That prior executed evidence covers
PUMP in a specific local run, not all PDFs/current deployed environment or the
Owner Summary incident. Its post-deploy wiring gap was already recorded; no
new CI runtime claim is made here.

The download symptom is NOT explained by the missing paint assertion: the
all-document test already exercises actual downloads. Inspect whether/when that
scenario actually ran, exact revision/environment and retained bytes first.
Existing green logs cannot explain a later failure without that comparison.

## Next RCA And Red-First Execution Checkpoint

### Local Test Contract Before First Execution - 2026-10-18

User clarified that the failing path is the web Generate/Download buttons;
this identifies the UI action, not a URL or source project/export. No original
incident identity is inferred from that answer. Current discovered public
scaffold-web-portal revision is00220-9bc, created2026-09-20T20:07:42Z;
it is a candidate runtime, not proof this was the user's October17page.

New pdf-incident.e2e.ts collects every PDF from the actual frontend DOCUMENTS
catalog (currently6codes). Each case registers an isolated local account, logs
in through UI, creates Brief/design through UI, clicks actual Generate/Preview/
Download, binds manifest/Blob/download bytes, then measures all page paint/frame/
pixel evidence plus resize/reopen. Download runs before waiting on paint;
independent stage errors are accumulated and cause a final failing assertion,
not swallowed. Backend/worker/PDF/calculator responses are not mocked. Normal
Vite development assets and actual main:app are used, not the Konva shim.

Existing owned local runner gains only --suite selection; its exact-account/
project cleanup and server lifecycle remain. A successful fresh local run would
be a bounded control, NOT manufactured historical RED or Cloud/old-file proof.
No renderer or download implementation changes before execution.

1. Recover failing URL/project/spec/run/export, frontend/backend runtime IDs and
   timing without changing/deleting user-owned artifacts. Start read-only with
   the retained screenshot; do not label a fresh test project the original run.
2. Capture sanitized browser console/pageerror/requestfailed plus download
   response status/type/size, PDF byte identity, PDF.js/worker resource versions,
   headers/MIME/CSP/CORS and actual getDocument/getPage/render terminal stage.
   Inspect actual network first; these are branches to investigate, not causes.
3. Exercise original existing export read-only where authorized, and separately
   generate a new exact-owned test export. Compare old/fresh artifacts, same
   browser reload/session/cache conditions and a clean session. Never overwrite
   old bytes or silently regenerate to make the historical failure disappear.
4. Establish revision/deployment/config/artifact timeline for15-17. No push does
   not by itself prove unchanged deployed state, nor prove spontaneous backend
   regression. Report evidence or UNKNOWN for each timeline boundary.
5. Write actual unmocked local Integration/E2E reproductions and failure-specific
   unit guards; prove assertion RED before production repair. A missing login,
   inaccessible host, timeout without captured stage or broken test harness is
   infrastructure evidence, not an invented renderer RCA. Existing passing
   cases are bounded controls; do not artificially fail valid behavior.
6. Root repair -> full related regression -> actual built frontend/worker serving
   -> CI/exact-SHA deployed UI test. Bind valid-file numeric/content/scale
   predicates and matching downloaded bytes; renderer repair cannot alter PDF
   scale/content, engineering values or the original CAD acceptance contracts.
7. Update this packet, the original Obsidian report and Goal with red/green logs,
   exit codes, revision/build hashes, CI run/job IDs and actual Cloud artifacts.

## Changed Files And Verification

The original checkpoint was docs-only. Executed continuation adds
src/frontend/e2e/pdf-incident.e2e.ts, playwright.pdf-incident.config.ts and
package e2e:pdf-incident command; expands the existing real-local runner's suite/
production-build selection; adds an independent PDF auditor/public-asset
collector and required-gate/command-reader tests. Actual production viewer,
download/API/generator logic and workflow are unchanged. No original report
or image/evidence bytes replaced. Graph/docs/RAG freshness is navigation, not
incident reproduction. CI/runtime ownership and full-regression gates stay OPEN.

## Known Risks And Unverified Items

Actual deployed cause, historical revision/assets, all-PDF breadth, download
failure reason and regression timeline remain UNKNOWN. Do not report "being
fixed" as a completed fix, blame Neon or claim no deployment solely from the
user's no-push observation. Unrelated endpoint health200 is not PDF acceptance.
CAD download stays UNTESTED. Existing R16baseline/generation/hash/business/
native/scale/true-value gates remain; human CAD editing remains DEFERRED.
