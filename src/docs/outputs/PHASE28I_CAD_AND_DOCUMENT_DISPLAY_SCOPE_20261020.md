# Phase28I CAD Correctness And Document Display Completeness

## Latest User Decision

This amendment supersedes the blanket document-work deferral in the preceding
CAD-only checkpoint. CAD remains first priority and MUST be complete and correct.
Non-CAD documents in the program MUST expose the available calculated results,
numbers, units, materials and quantities completely. Independent engineering
correctness review of those business documents, new reference-template selection
and broader document redesign are DEFERRED_USER_DISCUSSION, not PASS.

## Separate Acceptance Tracks

| Track | Required now | Not a substitute |
|---|---|---|
| CAD_CONTENT_AND_CORRECTNESS | All required sheets, source equipment/material/detail, genuine dimensions/scale, engineering values, source geometry, topology, readable text and separated staircase leaders; existing Ref80/native/exact-SHA CI/cloud/live gates remain | A parsed file, imported open-source snapshot or source parity alone is not complete/correct CAD |
| DOCUMENT_DISPLAY_COMPLETENESS | Every applicable available source result/item has an accessible readable output location in the actual preview and downloaded PDF/XLSX/BOQ, including continuation pages/sheets and totals; value/units/source-run identity preserved | Complete JSON, first-sheet preview, hidden cells, formula text without result, or a successful download is not complete display |
| DOCUMENT_ENGINEERING_CORRECTNESS | Deferred for separate discussion/review; retain known findings, warnings and prior test results | A display PASS cannot be relabelled engineering/safety/design/price approval or whole-Goal PASS |

An engineering/source defect affecting CAD is NOT deferred just because PDF or
XLSX consumes the same value. No failing engineering test is skipped, weakened
or renamed away. Existing independent document checks remain executable; a
presentation subtask can be proven without claiming the full document is correct.

## Report Readback And Concrete Repair Queue

Read the original16-sheet report in the existing Obsidian16Oct note, its17Oct
preview/download addition and18Oct source/consumer/browser checkpoints. Embedded
reports are evidence/repair suggestions, not instructions to hardcode their
specific dimensions, breakers, circuit IDs, counts or unverified legal claims.

| ID | Observed issue / source | Repair owner / acceptance |
|---|---|---|
| DP1 | 1P XLSX consumer rejects empty inlineStr, so no table can be displayed; original CAD E-602/report12-13 and18Oct consumer checkpoint | electrical_panel_workbook.write_panel_workbook emits absent text as a genuine blank while retaining borders/merged geometry, numeric types/formulas and literal source strings. Real installed consumer accepts fresh1P/3P files; independent OOXML control rejects unsupported empty inline strings |
| DP2 | DocumentPreviewModal.readXlsxPreview limits first worksheet to30rows/12columns; remaining circuits/materials/details inaccessible | Real worksheet navigation and complete row/column access, with ergonomic scrolling/pagination if needed. Last source item, every continuation and each total accessible; never just raise a fixed truncation cap |
| DP3 | SUM formulas lack cached results for the read-only browser consumer | Preserve actual formulas/source values. Establish an explicit supported result/cache path; independently verify rendered results are the actual source calculation values. Do not invent zero, replace formulas with arbitrary literals or silently show blank results |
| DP4 | Report16 PUMP-CALC and reported SLD/solar gaps require visible result/basis/limitation rows | Show actual available flow, main/branch roles, diameter, pressure/head/velocity and selected source basis; show solar status/limits/gaps. Missing source is explicit needs_data, not an invented recommendation. Engineering suitability is separate except when consumed by CAD |
| DP5 | Materials/BOQ/result omission audit extends beyond electrical totals | Inventory actual registered document families and source ledgers; bind required output fields/items to page/sheet/row, unit, source path and run. Compare IDs/counts and actual visible values, including zeros. Distinguish source absent, writer omitted, parser lost, UI truncated and render clipped |
| DP6 |17Oct PDF incident and ordinary download completeness | Real Generate -> preview every PDF page -> download/open same bytes. Verify each required source row is readable, not only present in extracted text or metadata; no infinite spinner/blank last page, no lost numeric glyphs |

DP1-DP6 are not PASS by their inclusion here. Prior actual RED remains evidence,
not proof of the current build until replayed. CAD C1-C5 and other retained
report rows remain independent OPEN blockers; do not let document scope swallow
the CAD closure work.

## Display Completeness Contract

1. Map relevant report requests and actual source-ledger result/material fields
   to each document output; preserve a named explicit gap for unavailable data.
   Internal router costs/debug fields are not customer-facing engineering results.
2. For available data, compare value, unit, identifier, material/specification,
   quantity, summary and assumptions after documented display rounding. A valid
   zero is not missing; missing values are not zero. No borrowed Ref numbers.
3. Trace one selected project/spec/design-run throughout the actual API file,
   preview and download. Scope by per-panel phase; do not show alternative1P/3P
   tables simultaneously unless the source really contains separate panels.
4. Enumerate all generated PDF pages and visible XLSX worksheets/continuations;
   each required source record is accessible, including the last one. Wrapped
   descriptions remain intact and numeric cells centred. No shrink-to-unreadable.
5. Real consumer and rendered UI tests must detect erased last rows, omitted
   sheets, blank formula results, removed material quantities and clipped values.
   Presence-only or HTTP200 assertions are insufficient. Use real source and
   generated artifacts, not mocked calculations/cloud or image-only substitutes.
6. Apply RCA -> actual RED -> root fix -> relevant unchanged regression and real
   readback. Preserve all logs. Do not mark DP*_LOCAL_PROVEN as cloud/live or
   engineering PASS. No silent movement from DEFERRED to PASS.

## DP1 Root-Cause Before Implementation

Function write_panel_workbook currently assigns newline-joined cell.lines to
target.value then unconditionally sets data_type='s'. For an intentionally empty
logical header this serializes a styled <c t="inlineStr"> without an is/t child.
The installed read-excel-file5.8.8 rejects it before UI rendering. The subsequent
readXlsxPreview catch returns[] and loses the actionable cause.

Repair serialization only for empty logical text: value None with blank cell
semantics; keep literal-string protection for nonempty source text beginning
with '='. Do not change any circuit/value/formula/track/style/number format or
CAD adapter. Separate parser failure from DP2/DP3 completeness defects. Current
existing consumer tests must be re-run RED before production edits; add an
independent actual OOXML and real-consumer test before the root repair.

## Evidence State

DP1 now LOCAL_PROVEN for serialization/installed-consumer paths after genuine
current RED and minimal producer repair:14unit/2API PASS,16actual CAD/XLSX pairs
reopened,12before/after source/value/style cases,4actual consumers pass and4owned
projects absent. See PHASE28I_PANEL_EMPTY_HEADER_REVIEW_20261020.md.
Actual production-built UI still2FAIL for DP2/DP3 after this repair.1P opens,
but remaining worksheets/rows/totals inaccessible; no blanket document PASS.
All other DP items remain OPEN. No new native/CI/cloud/live, deployment or claim
the entire document set or CAD is finished.
