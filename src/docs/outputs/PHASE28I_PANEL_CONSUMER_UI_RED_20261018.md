# Phase28I - Panel Source, Actual XLSX Consumer And Documents UI RED

## Task Identity

2026-10-18 Asia/Bangkok, Artesia self-test/self-review, STOP protocol Phase3.
Canonical dirty checkout D:/Linux_Work/SCAFFOLD_canvas_detail, HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. Goal ACTIVE, full36baseline incomplete.
Status ACTUAL_CONSUMER_AND_UI_ASSERTION_RED, no production repair/push/deploy.

## Authority References And Context Receipt

Route: CONTEXT_ROUTER document generator / Documents UI / live acceptance.
AGENTS, ROADMAP/STATE, 28-SPEC/28-CONTEXT/28I-PLAN, referenced Goal, report
items12/13 and R16-E602-1/2/R16-X-1 require complete readable source-bound
circuits/values/phase/category totals and real preview/download, not200alone.
RCA section5 recorded the panel/preview mechanisms before new respective tests.
LIVE_ACCEPTANCE_TEST_PROTOCOL and REVIEW_PACKET_CONTRACT retain full native/
Cloud/isolation requirements. CAD_DOCUMENT_SKILL_ROUTING, CAD gate, spreadsheets,
webapp-testing and aether-scaffold used; no office-template redesign, replacement
workbook author or imported upstream engineering values. Actual product generators
remain the workbook authors; tests inspect their output with independent readers.

CodeGraph context build_panel_presentation plus exact source inspection traced
calculator/enrichment -> ExportService -> electrical_models -> PanelPresentation
-> CAD projector / ScheduleGenerator -> actual download -> DocumentPreviewModal.
Document graph entry: src/docs/50_LLM_WIKI/generated/scaffold_docs_graph_index.md.
Graphs are navigation, not evidence of a functioning preview.

## Acceptance Contract

1. MUST: regenerate real recorded inputs with explicit1P/3P changes, and create
   fresh actual Brief/spec-revise/design/PostgreSQL/API workbook downloads.
2. MUST: exact circuit IDs/counts/fields and independent Decimal phase/category/
   total/current arithmetic; all circuits once in main and once in detail.
   Correct numbers from an incorrect design are not safety/eligibility approval.
3. MUST: actual CAD cell geometry/bounds/centres/wrapping and XLSX visible typed
   cells/formula sources/print settings; corrupted actual-output copies rejected.
4. MUST: same actual installed frontend reader accepts generated/downloaded
   XLSX, and actual built-frontend UI exposes all applicable main worksheets,
   circuits and totals while downloads remain byte-identical to manifest/Blob.
5. MUST: full tracebacks/exits, source freeze and independent exact-owned cleanup.
6. NON_GOAL of this checkpoint: production repair, full/native/Cloud release,
   engineering safety or every document/Goal acceptance. These remain OPEN.

## Verified RCA

### 1P Serialization / Consumer Failure

electrical_panel_workbook.write_panel_workbook writes empty logical header
strings with target.data_type='s'. Actual OOXML cellA14 is empty inlineStr
without an is/t child. Installed read-excel-file5.8.8 rejects it with:

```text
Error: Unsupported "inline string" cell value structure: <c r="A14" s="20" t="inlineStr"></c>
    at parseCellValue (.../read-excel-file/commonjs/read/parseCellValue.js:46:15)
```

Full stacks are preserved, not just this excerpt. Actual regenerated1P and fresh
API1P reader processes exit1. The same actual UI displays its fallback and no
table. DocumentPreviewModal.readXlsxPreview catches the exception and returns[].
This is a source-writer/consumer compatibility defect plus hidden diagnostics,
not evidence that21calculated circuits or their totals are absent from the file.

### 3P Truncated And Non-Navigable Preview

The current3P unknown-way register contains no offending empty group header;
the actual installed reader parses80rows. It must NOT be reported parser RED.
But readXlsxPreview reads only the first worksheet, slices30rows/12columns,
discards merged-cell/physical-track structure and offers no worksheet selector.
Actual UI exposes onlyC-01..C-04, omits17of21circuits, cannot accessE-602-02,
and has neither connected26430.33VA nor demand24990.33VA visible.

### Formula-Result Interoperability Gap

Both actual downloaded formats store SUM formulas for connected/demand totals
onE-602-02, without cached values in worksheet XML. Backend proof readers
evaluate numeric SUM source ranges, so their green parity is NOT evidence a
read-only browser reader can show the totals. Formula-cache/evaluation strategy
must be resolved separately; do not replace formulas with invented constants or
claim that this cache gap caused the1P inlineStr parser exception.

### Why Earlier Green Is Insufficient

Current source-to-CAD/workbook content controls pass, with21circuits retained.
They use openpyxl and independent SUM-source evaluation, not the actual web
reader or complete browser visibility. The old empty-main-body issue is not
reproduced in these current adapter outputs. Source parity/parse success and
actual UI acceptance are different predicates. No artificial RED was invented.

## Changed Files

| File | Change / reason |
|---|---|
|src/backend/tests/helpers/report_panel_cad.py|Real recomputation, actual panel-only CAD/XLSX adapters, raw-circuit arithmetic, bbox checks and installed Node reader|
|src/backend/tests/services/test_phase28i_report_panel_source.py|12cases: current parity/layout, real consumer compatibility and six altered-output reader controls|
|src/backend/tests/integration/test_phase28h_design_run_roundtrip.py|2real API1P/3P workbook downloads, actual CAD component, device quantity/source/consumer checks|
|src/frontend/e2e/panel-preview.e2e.ts|Actual login/project/Brief then real API phase revision/design and actual Documents Generate/Preview/Download|
|src/frontend/playwright.panel-preview.config.ts|Dedicated no-retry report config; no mocked route/auth state|
|scratch/run_phase28i_sanitary_baseline.py|Explicit panel family; prior sanitary/RCP/roof defaults/targets retained|
|scratch/run_phase28i_report_browser_baseline.py|Added panel-preview suite; actual normal/production-build modes retained|
|scratch/audit_phase28i_panel_baseline.py|Independent reopen/XML/consumer/manifest/owned cleanup evidence binding|

No production generator, frontend viewer, calculator or workflow was repaired.
Existing dirty runtime edits predate this baseline work. No external reviewer.

## Evidence Matrix

| Requirement | Actual evidence | Status | Gap |
|---|---|---|---|
|1|Real recomputation,2fresh API revisions/designs and real downloaded XLSX|BOUNDED_CONTROL|Not full CAD package or UI-only source configuration|
|2|21circuits per format; independent raw field/phase/category/current checks; API device quantities match source|BOUNDED_CONTROL|Existing conductor/HVAC/stair/design defects still RED|
|3|Actual CAD/XLSX content, bbox/font/centre/wrap/gap/print controls and six actual-output mutations|BOUNDED_CONTROL|Native glyph/print/ref appearance and multi-pole physical-way source still OPEN|
|4 consumer|Unit1FAIL11PASS, API1FAIL1PASS;1P rejects inlineStr,A14;3P parses|ASSERTION_RED|No production fix|
|4 UI|Production-built actual browser2FAIL:1P no table,3P4of21circuits/no continuation/totals|ASSERTION_RED|Not deployed Cloud; all required source cells still inaccessible|
|5|996-source freezes;14CAD/workbook pairs reopened;9projects/3browser users independently absent|EVIDENCE_BOUND|No full regression/CI/Cloud proof|

Each API table has2main pages plus5protective-detail pages,7logical pages.
1P and3P are separate source variations, not simultaneous alternative tables
in one workbook. Unknown physical ways remain explicitly unresolved, not
fabricated odd/even slots copied from a Ref. Current21circuits include the known
unwanted AC/design issues; their preservation here is NOT approval to retain
those loads after the upstream eligibility repair.

## Verification Log

Cwd D:/Linux_Work/SCAFFOLD_canvas_detail; Python
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8; Node installed runtime.
Environment names only: PYTHONPATH, DATABASE_URL, DATABASE_SSL, DEBUG,
SCAFFOLD_SKIP_DB_SEED(unit only), LIVE_API_URL, PLAYWRIGHT_BASE_URL,
VITE_SCAFFOLD_API_BASE_URL, CORS_ORIGINS, REPORT_SOURCE_OUTPUT_DIR/JUNIT.
Actual DB is owned local PostgreSQL55439; Cloud DB/auth not used.

1. First run scratch/report-panel-baseline-20261018: unit2FAIL8PASS33.96s;
   NumPy boolean JSON serialization in the evidence collector, NOT engineering
   RED. API2PASS20.98s. Original logs kept. Only test serialization converted
   to ordinary bool/float, with identical containment predicate retained.
2. Corrected parity run scratch/report-panel-proof-20261018: unit10PASS33.85s,
   API2PASS34.62s, exits0/0. Source freeze994files SHA256
   3a8b649373d6d75129984e5afed5a63fd9b69df576da04fe6cb524a7605adb69.
3. `scratch/run_phase28i_sanitary_baseline.py --output scratch/report-panel-consumer-red-20261018 --family panel`:
   actual exits1/1; unit12cases1FAIL11PASS46.48s, API2cases1FAIL1PASS22.64s,
   no errors/skips.996source files unchanged at execution, manifest SHA256
   d1847492b65b0916ab9a15ffce3ea690e085ee672517e20d068d854002809f89.
4. First actual pure UI source/run + Documents probe:
   scratch/report-panel-ui-baseline-20261018,1assertion FAIL42.6s, real1P fallback;
   byte-identical browser download retained, local owned account/project cleaned.
   Source freeze996 SHA2560f551ae031fd77d5f61ec140f57f50f4e0a11676ac98f67a344bcaca771f195c.
5. `scratch/run_phase28i_report_browser_baseline.py --output scratch/report-panel-ui-proof-20261018 --suite panel-preview --frontend-mode production-build`:
   real TypeScript/Vite production build exit0; browser2assertion FAIL, process
   exit1,0errors/skips. Explicit1P/3P spec revision/design are REAL API setup,
   not falsely claimed pure UI. Normal actual UI login/Brief/Documents used.
   Source freeze996 SHA256386159624750e9a5f7858c1bb13a0a942106c66bc6ba9102cd0dfa5edd80667a,
   post-run verifier exit0. Later source drift from consumer run is ONLY the
   expanded E2E test; production files unchanged.
6. `scratch/audit_phase28i_panel_baseline.py`: exit0;14actual CAD/workbook
   pairs reopened; actual Node consumer results bound; source/XML/formula/
   viewport evidence checked,9exact-owned projects and3browser users absent.
   Table bay ratio100 is a serialized NTS mapping, NOT native building-scale proof.
7. Ruff and targeted strict TypeScript on new spec/config: exit0. Not full suite.

## Visual And Runtime Evidence

Evidence roots above contain full unit/API/browser tracebacks, JUnit, actual
process exits, source manifests, same-byte XLSX/DXF/source models and screenshots.
Independent receipt: scratch/report-panel-consumer-red-20261018/receipt.json.
Actual1P failure screenshot and3P preview screenshot were visually inspected.
No replacement/fake corrected workbook or image; canonical Latest CAD unchanged.
Actions uploads0, no push/deploy or actual Cloud execution.

## Known Risks

Fixing inlineStr alone will not fix paging, physical-track rendering or formula
values. Fixing preview alone does not approve upstream engineering design.
The existing permanent CI gates still lack report/all-PDF commands; this new
panel suite is not wired/executed on Cloud. Never relabel local build as deploy.

## Unverified Items

All36baseline completion, full engineering/safety/eligibility/BOQ/price/source
truth, full packages/native/ref appearance, actual XLSX recalculation/print,
cross-account isolation of this new path and exact-SHA CI/Cloud remain OPEN.
Historical sanitary hash still OPEN. Human actual CAD editing remains DEFERRED.
No production repair until the full required baseline gate or explicit human
sequencing change; this packet does not mark the Goal complete.

## Latest User Scope / DP1 Producer Repair - 2026-10-20

Latest direct user instruction now allows complete display of actual program
PDF/Excel/BOQ values/materials while independent business correctness discussion
is deferred; CAD completeness/correctness gates remain unchanged. This supersedes
the historical no-repair state above, not its original RED evidence.
DP1 empty-header serialization repaired after current unit/API and new OOXML RED;
14unit+2actual API PASS,16pairs independently reopened. Actual production-built
browser still2FAIL because DP2/DP3 navigation/truncation/totals remain OPEN.
Read PHASE28I_PANEL_EMPTY_HEADER_REVIEW_20261020.md and
PHASE28I_CAD_AND_DOCUMENT_DISPLAY_SCOPE_20261020.md. No deployment/full PASS.
