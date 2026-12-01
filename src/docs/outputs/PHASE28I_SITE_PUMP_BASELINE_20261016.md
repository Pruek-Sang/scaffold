# Phase28I - Site Source And NEW PUMP PDF Baseline

Newer [real-browser checkpoint](PHASE28I_REAL_BROWSER_RED_20261016.md) adds
actual UI source/Canvas RED, PUMP Preview/Download and CI wiring coverage RED.
The API-only results below remain scoped historical evidence, not Cloud PASS.

Status: PARTIAL REPORT BASELINE, NOT REPAIRED / NOT DEPLOYED.
The preceding Goal turn was PROGRESS: new source tests reproduced11unit and6API
assertion failures. This continuation adds site input/root-cause evidence,
19additional assertion failures and NEW actual product-generated PUMP PDFs.
All33issue contracts and old export/hash/document blockers remain required.

## Source RCA Added Before Tests

See [source RCA section3](PHASE28I_REPORT_SOURCE_RCA_20261016.md) and the
[original33-issue plan](PHASE28I_REPORT_20261016_ROOT_CAUSE_PLAN.md).

1. `runtime_spec.FIELD_MAP` reads only site.area_sqw. Real recorded spec has
   lot_area/area_sqwah/land_area_sqw=50, but runtime land_area_sqw becomes80
   with SYSTEM_DEFAULT provenance. Actual Brief/spec values are not missing.
   The fresh real API run reproduces the same50vs80inconsistency. No claim
   that this field has already changed a particular BOQ amount: downstream
   numerical consequences need their own evidence.
2. Runtime setback paths also differ from actual compiler/materializer fields.
   Recorded front/rear/side values or provenance are lost. Preserve actual
   nested value/provenance instead of silently taking an unrelated default.
3. `_derive_lot_dimensions` accepts contradictory explicit area and width/depth
   without clarification.12x16m !=50sqwah; this is an input consistency check,
   not evidence the separate10x20report house was parsed from12x16.
4. `_site_design_intent` clamps explicit values as though they were defaults:
   front7->6m, rear5->4m, side3->2m on10x20domain test inputs. These tests assert
   preservation of explicit design intent, NOT legal adequacy of these values.
5. Fresh actual persisted source confirms2frontage edges for a single-front
   brief, building boundaries outside their own declared setback envelope,
   roof vertices0.5m outside the lot. North-specific rectangular checks do not
   establish rotated/nonrectangular/legal/survey correctness.

Owners are `runtime_spec.compile_runtime_house_spec`/FIELD_MAP/_get_nested,
`brief_materialization._derive_lot_dimensions`/_site_design_intent/
_ensure_site_boundary, layout hard-bound invocation and roof host derivation.
`spec_service.reconcile_site_dimension_edits` currently aligns only width/depth
aliases. Any repair must reconcile source-boundary aliases/provenance generally,
not add a project-ID exception or change values only in exported documents.

New recorded raw ProjectSpec INPUT fixture, without cached engine outputs:
`src/backend/tests/fixtures/phase28i_report_20261016_project_spec_input.json`,
90524bytes, SHA256
96f72ca63013da313796d17b66a7f933b31de7c4481df1a0905cc14072754b53.
It is mechanically extracted from the same real readback as the prior runtime
fixture. Tests instantiate real ProjectSpec ORM objects, not MagicMock/stubs.
Alias/boundary variations are actual domain INPUTS passed to real functions,
not fake successful calculations, geometry or API bodies.

## Combined Actual Baseline

Frozen HEAD299a94b6693ba2fc1a2620d8b5be5b0708818763 plus dirty source:
`scratch/report-source-combined-baseline-20261016/source-manifest.json`.
Pre-run hashes cover977Git-listed product/test/reference/config files under
backend/AI/shared/frontend/database/workflows/Docker plus root config/AGENTS,
and installed Python dependency names/versions. Verified unchanged immediately
after tests and BEFORE this documentation/checkpoint update. This is not a
claim that every repository document/scratch helper was in the runtime freeze.

| Executed run | Actual result | Logs / JUnit |
|---|---|---|
| Both report Unit modules | 28tests:26FAIL,2PASS,0ERROR/skip; exit1;2.41s | scratch/report-source-combined-baseline-20261016/unit.log / unit.xml |
| Three real API test functions | 12cases:10FAIL,2PASS,0ERROR/skip; exit1;38.49s | scratch/report-source-combined-baseline-20261016/api.log / api.xml |
| Source/dependency post-run verification | exit0;977files unchanged during tests | freeze_phase28i_test_sources.py --verify actual output |
| Independent receipt/cleanup | exit0;20exact owned project IDs checked,0remaining | scratch/report-source-combined-baseline-20261016/receipt.json |
| Ruff on changed test/helpers | exit0, all checks passed | terminal execution |

Process exit codes were saved by the PowerShell caller in process-exits.json;
the receipt independently parses original JUnit/logs, hashes PDFs/readbacks,
checks for leaked JWT/Bearer values and queries real PostgreSQL for owned IDs.
The20IDs include12combined cases and8precursor cases in this continuation;
the previous15-project cleanup proof is separate. No user project deleted.

Unit controls are2canonical area_sqw/provenance cases; API controls are actual
PUMP numerical and page-bound tests. These do not turn the36failures green.
The28Unit cases include the earlier11failures, not26new defects. The12API
cases include the earlier6failures, not10new defects. Counts are test cases,
not unique report items or a claim that all33issues are now reproduced.

Reproduction uses the real isolated/migrated PostgreSQL DB on127.0.0.1:55439,
scaffold_report_red_20261016, existing production profile seeds and real API
Brief/spec/design/calculation/export/download. No core replacements or cloud DB.
Exact pytest targets: `tests/calculators/test_phase28i_report_source_regressions.py`,
`tests/unit/test_phase28i_site_source_regressions.py`; Integration functions
`test_phase28i_report_real_api_source_design_constraints`,
`test_phase28i_report_actual_pump_pdf_roundtrip`,
`test_phase28i_report_actual_site_source_constraints` in the existing roundtrip
module. Use fresh output paths on a rerun, never overwrite these logs/receipts.

## NEW Actual PUMP PDF, Not Historical Recovery

The product generated and the real API downloaded two new PUMP-CALC PDFs. The
layout case is retained at:
`scratch/report-source-combined-baseline-20261016/api/test_phase28i_report_actual_pu1/PUMP-CALC.pdf`.

- Project134351db-8d88-46d6-a954-f5d6820643a3.
- Run c120364b-bb6b-49ce-8d59-d537aa120a63.
- Export64dc0bee-4e57-41fe-a0ff-8c4c98554aec.
- SHA256 dc659525d6470f6005c02815aeda0923a36fc4a7829ff9f72010324d99585ac4.
- Actual house_manifest project/spec/run/export/hash matched downloaded bytes.
-2pages, actual420x297mm; same run in each footer; both pages rendered/visually
  inspected. Nonempty text spans stay within physical page bounds.
- Numeric test independently checks8visible rows: occupants, daily demand,
  display/exact peak flow, Q conversion, head, hydraulic input power and nominal
  supply. It does NOT yet prove every cell, all glyph/cell collisions or pump
  safety. Values include62.5LPM display vs62.45929444L/min printed calculation,
  nominal20mm supply,20m preliminary head,0.7efficiency and291.8W calculated
  power. Model keeps full precision beyond printed decimals.
- The PDF explicitly marks supply preliminary/verify pressure and velocity and
  retains engineer-review status. No actual-ID/catalog/route-loss/curve approval.

Initial numeric-reader test incorrectly matched "Occupants" both as a row label
and inside its formula. Original first attempt is preserved at
scratch/report-pump-api-baseline-20261016.log (1FAIL/1PASS), classified as TEST
ORACLE DEFECT, NOT product RED. The corrected reader resolves the actual table's
label column before finding the value. Corrected precursor2PASS10.63s and final
combined2PASS used unchanged production code. No failing test was skipped or
assertion lowered: the intended row/cell identity is now checked explicitly.

Historical PUMP PDF remains user-confirmed UNAVAILABLE/NOT_REPRODUCED. This is
new local API evidence, not that historical artifact, not Cloud or browser E2E,
and not R16-PUMP-2/PASS. Keep exact-ID/pressure/head/authority/curve work open.

## Next Gate And Exclusions

No engineering production fix, new CAD/native plot, full regression, E2E,
push/deploy, CI/Cloud execution or Actions upload in this continuation. Full
report baseline still requires remaining source/authority RCA and routing/
wiring/pipes/ink/scale/roof-host/stair/vehicle/design predicates plus real E2E.
Preserve all original33MUST criteria, existing search budget, source inventory,
Ref detail and document/cost/isolation requirements. Human CAD edit DEFERRED.
Do not start repairs or claim Goal closure from these bounded controls.
