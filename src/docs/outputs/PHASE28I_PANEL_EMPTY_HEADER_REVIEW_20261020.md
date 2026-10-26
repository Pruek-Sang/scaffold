# Phase28I Panel Blank Header - Actual Consumer Repair

## Task Identity

Artesia self-review2026-10-20, canonical SCAFFOLD_canvas_detail, dirty branch
codex/phase28-engineer-ready-cad. No reviewers/subagents. Goal NOT COMPLETE.
No rollback of unrelated changes, migration, commit, push, deployment or upload.

## Authority References

Latest user explicitly separates correct/complete CAD from complete display of
program PDF/Excel/BOQ numbers/materials; independent business-document correctness
is deferred. Read PHASE28I_CAD_AND_DOCUMENT_DISPLAY_SCOPE_20261020.md, AGENTS,
referenced Goal/28I-PLAN and original Obsidian16Oct report12/13/16 plus18Oct
consumer/UI/SLD/solar/PUMP checkpoints. CAD skill/router, PDF/spreadsheet readback,
live acceptance and review contracts apply. CodeGraph write_panel_workbook query
and exact writer/consumer/source inspection trace this producer defect.

## Acceptance Contract

- DP1 MUST actual 1P/3P generated XLSX contain no unsupported empty inlineStr
  cells; installed frontend reader must accept fresh outputs and API downloads.
- DP1-P MUST preserve source numbers/formulas/units/materials/logical registry,
  merged-cell geometry and cell styles; do not change CAD or engineering values.
- DP1-E MUST genuine current RED before repair, independent actual artifact
  readback and exact-owned cleanup; no core mock, suppressed test or fake PASS.
- DP2/DP3 remain MUST for overall document display completeness; DP1 does not
  satisfy worksheet navigation, all rows/columns or visible formula totals.
- NON_GOAL here: full CAD, all documents/materials, new office templates,
  independent business engineering approval or native/CI/cloud/live acceptance.

## Changed Files

- electrical_panel_workbook.py/write_panel_workbook: an empty logical text value
  is None, not an unconditional string cell. Preserve string type protection for
  nonempty literal descriptions starting with '='. No math/layout/style changes.
- test_phase28i_report_panel_source.py: independent OOXML inspection for every
  worksheet, parameterized1P/3P; existing source/CAD/layout/consumer controls kept.
- scratch/audit_phase28i_panel_blank_repair.py: reopen actual generated/downloaded
  files; before/after source/cell/formula/style and own-project evidence.
- Scope/Goal/AGENTS/phase docs updated; business correctness deferred separately.

## Evidence Matrix

| Requirement | Evidence | Status / gap |
|---|---|---|
|DP1|14unit PASS43.58s,2actual API PASS20.80s;4installed Node consumers exit0|LOCAL_PROVEN serialization/consumer, not whole UI |
|DP1-P|16real CAD/XLSX pairs reopened;12controlled before/after cases|LOCAL_PROVEN checked source/value/formula/style paths; not native print |
|DP1-E|Current12-case RED1FAIL11PASS;actual API1FAIL1PASS;new OOXML1FAIL1PASS before repair;4owned projects absent|LOCAL_PROVEN bounded evidence |
|DP2/DP3|Real production-built browser2FAIL after repair, both1P/3P|FAIL: continuation sheets inaccessible,C05-C21 absent from accessible preview, connected/demand totals missing |
|Whole CAD/document closure|Retained prior CAD/report blockers, all materials/documents/native/CI/cloud/live not closed|NEEDS_EVIDENCE / FAIL, not deployable acceptance |

## Verification Log

Commands rooted in D:/Linux_Work/SCAFFOLD_canvas_detail, Python
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8. Only owned local
PostgreSQL55439 used; no Neon/Supabase/cloud changes or secrets in this packet.

1. run_phase28i_sanitary_baseline.py --family panel --output
   scratch/report-panel-display-reconfirmed-red-20261020:
   unit1FAIL11PASS43.83s, API1FAIL1PASS23.79s,0errors/skips,actual exits1/1.
   Installed reader rejects A14 inlineStr as documented.1045source files stable.
2. New OOXML test first incorrectly unpacked four fixture values into three:
  2FAIL8.07s is TEST INSTRUMENTATION, not product RED. Corrected fixture use:
  1FAIL1PASS8.45s,1P identifies8unsupported header cells in worksheet1/3,
  3P passes. JUnit report-panel-empty-header-{new,corrected}-red-20261020.xml.
3. After minimal producer repair, same runner to
   scratch/report-panel-display-blank-repair-20261020:14unit PASS43.58s and
  2API PASS20.80s,actual exits0/0,0errors/skips.1045source stable, manifest
   be1222c38b51e03e40c38eb98689516d6dc60182a58ed012ce2159d23a661b6a.
4. Independent auditor exit0, receipt in the repaired cohort folder. Reopens16
   actual pairs;12prior cases retain engineering source and all cell values,
   formulas, nonempty data types, registry/merges/styles. Execution duration_ms
   is independently validated nonnegative integer, not an engineering field;
   generated_at is independently timezone-aware/monotonic. First strict audit
   failed on timestamp, next on duration; retained as instrumentation, not a
   production change. No engineering-field comparison removed.4owned projects absent.
5. run_phase28i_report_browser_baseline.py --suite panel-preview
   --frontend-mode production-build --output scratch/report-panel-display-browser-20261020:
   real TypeScript/Vite build exit0; browser2FAIL/exit1, no API routes/startup/
   canvas replaced. Source guarded by existing runner.2owned users/projects
   cleaned; all pre-existing users/projects retained. UI is still incomplete.
6. Ruff touched producer/test/auditor exit0. Full regression/native/CI/cloud
   not claimed or performed by this bounded repair.

## Visual And Runtime Evidence

Actual built-frontend1P screenshot inspected: workbook now opens instead of
parser fallback, but sparse physical grid, clipped first-sheet coverage and
missing continuation/totals persist. Not a polished or complete preview.
Browser evidence includes same-byte download/Blob/manifest binding and all
visibility errors. Paths under scratch/report-panel-display-browser-20261020.
No new CAD snapshot or actual native/Cloud proof claimed.

## Known Risks

DP1 only removes a prerequisite parser failure. DP2 must not merely increase a
fixed cap; every sheet/row/column needs access. DP3 must preserve actual source
formulas and expose real results, not invent values. Materials and other document
families remain unaudited in this repair. Existing report/source engineering
defects are not excused, particularly when shared by CAD.

## Unverified Items

Complete CAD/source correctness/Ref80, all document rows/materials, complete
preview/formula totals, all report issues, independent business engineering,
full regression, native and exact-SHA CI/cloud/live remain OPEN or explicitly
deferred. No full-document or Goal PASS; no deployment.
