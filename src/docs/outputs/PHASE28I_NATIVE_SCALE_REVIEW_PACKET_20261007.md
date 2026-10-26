# Phase 28I Native Scale-Bar Review Packet

## Model-Wall Amendment - 2026-10-07

This later checkpoint extends the existing reader to schema
`scaffold.native_scale_bar/2`. The older paper-only checkpoint below is retained
as history, not complete geometry-scale acceptance. Goal remains active.

### Acceptance And Implementation

M1 MUST: an intact 5 m paper bar cannot certify a distorted, displaced, absent
or invisible building. For floor/power/sanitary plans, sanitary zones and
wet-room details, compare visible wall edges in native PDF with source DXF
LINE endpoints projected through the actual top-view viewport.

M2 MUST: measure both independent planar directions. Use the paper bar origin
only to register printer translation; never fit model scale, aspect ratio,
rotation or length tolerance to the PDF. Existing exact viewport denominator
checks remain. Endpoint AND edge-length tolerance are 0.05 mm, unchanged from
native vector quantization allowance.

M3 MUST: existing native builder and final live consumer call the same expanded
reader. Final consumer recomputes on hash-bound ZIP/DXF/PDF and compares the
entire receipt. Missing/forged wall results and actual model-scale mutations
must fail. No new export/job/upload is required.

Changed files:
- cad_native_scale_proof.py: independent analytical top-view projection,
  matching visible LINE/rectangle/quad wall edges by layer, per-handle errors,
  two-axis inventory check and model_checks receipt. Supports only 0/90-degree
  top views, rejects perspective/nonrectangular clipping. Mandatory existing
  A-20/E-20/P-20/P-21/P-70 sheet families cannot evade checks by dropping kind.
- test_phase28i_cad_truth_contracts.py: eight synthetic wall controls and a
  shared fixture; clean and 90-degree baselines pass. Wrong model scale, shift,
  missing edge, wrong layer, white stroke and single-axis inventory fail even
  while the paper-only bar still passes.
- test_live_acceptance_test_contracts.py: existing consumer test now includes
  real synthetic model measurements; adds missing model results, forged length
  and changed model scale with correct bar/hash controls.

### Evidence

Combined final regression: 266 PASS, zero selected skips, 14.12 seconds;
`scratch/native-model-scale-final-regression-20261007.xml`. Ruff 0.15.22 and
scoped diff check pass. Seed disabled for non-DB tests only; not DB/API proof.
Synthetic vector controls test reader mechanics, not AutoCAD itself.

The actual retained AutoCAD package from the preceding canonical local native
probe was independently re-read without changing/regenerating any DXF/DWG/PDF:
`scratch/native-model-wall-final-20261007.json`. The probe inspector verifies
ZIP/member SHA, reopened DWG-to-plot binding and PDF/PNG hashes first.
Exact source ZIP SHA: 8b59e652c1ff67ed4fd89fc87d5170c519825f688de9600bd0477b7bdf17eeee.

Native drafting/bar checks still pass all 28 pages. New wall measurements pass
74 source edges across 10 sheets: A-201/202 (20 edges), E-201/202 (20),
P-201/211/202/212/701/702 (34). Maximum endpoint error 0.0352538223 mm.
P-702 supplies an actual 90-degree viewport; other measured pages use zero.
This is one LOCAL canonical TEST fixture, not full Brief/deployed acceptance.
It is a new reader verdict on retained native bytes, NOT a new plot of the
latest source adapter patch or a current cloud execution receipt.

SHA-256 identity:

| File | Hash |
|---|---|
| cad_native_scale_proof.py | 00ead2f12ae21d6979f7e929f8d56c53ae4a6f7fb82bba3f5e2ecb481ba7cf9d |
| test_phase28i_cad_truth_contracts.py | 3f319704cd1f4f90a57cc35cafbaaf374691219df67e12786432028af16cbf9f |
| test_live_acceptance_test_contracts.py | 0397269f624534613c9fade4866146610603143434f181dae3569eb29237777e |
| native-model-wall-final-20261007.json | e3fbc85319a958d9f2e25a8c65054f4cdee002a7a6c89660340555637581b864 |
| native-model-scale-final-regression-20261007.xml | a805b20ecc0ce18427e225560ec1cd18ada2361444b117dda2a6212edddefe6c |

### Scope And Remaining Gates

Checks measure supported visible straight wall edges >=5 paper mm entirely
inside a rectangular viewport; they do not prove complete room inventory,
clipped edges, dimensions, roof/elevation/section projection, curves, hatches,
glyph readability, engineering source or reference feature completeness.
Those requirements remain OPEN and cannot be inferred from this PASS.

Self-review: renderer/model/calculators untouched; registration cannot fix a
wrong scale. Reader cost is wall-edge matching on already-produced PDF pages.
Existing producer/final-consumer wiring means cloud will enforce the new result
after deployment; no claim that cloud already ran it. Old /1 receipts will not
match recomputation, so no fallback to paper-only green is allowed.
External reviewers not invoked; no external verdict claimed.

Six retained diagnostic JSON/XML files total 361,581 bytes. No new CAD exports,
native plots, Actions/GCS uploads or paid runs this turn. Full source-detail,
PDF/XLSX/Canvas/Files lineage, deployed live/isolation/native/human and economical
GCS-primary producer/consumer closure remain required. No Phase/LOD PASS.

## Task Identity

Date: 2026-10-07. Worker: Artesia. Existing Phase 28I, no new Phase/LOD scope.
Worktree: `D:/Linux_Work/SCAFFOLD_canvas_detail`; inherited changes retained.
Status: LOCAL_ONLY / NEEDS_EVIDENCE. No deployment or fresh native plot.

## Authority References

- `AGENTS.md`, `.planning/STATE.md`, Phase 28 `28I-PLAN.md`.
- Authoritative goal attachment and `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`.
- `LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and `REVIEW_PACKET_CONTRACT.md`.
- Existing source metrology in `cad_truth_gate.py::_verify_sheet_metrology`.

## Acceptance Contract

R1 MUST: every delivered discipline PDF has the same page count/order as its
DXF paper tabs and manifest sheet inventory. Missing proof must fail closed.
R2 MUST: A3 native PDF paper dimensions are measured, not declared. On scaled
sheets, five visible rectangular scale-bar segments must represent 5,000 mm
at the actual viewport denominator, with contiguous aligned edges. NTS sheets
must not contain a scale bar. White/invisible strokes are not measured proof.
R3 MUST: final deployed evidence consumer recomputes from the bound ZIP member
and native PDF bytes, rejecting missing/forged receipts or wrong hashes.
NON_GOAL: scale-bar proof alone does not prove viewport model geometry was
plotted correctly, every dimension matches source, or every sheet is readable.
Those existing truth/native/human requirements remain mandatory.

## Changed Files

- New `src/backend/app/services/generators/cad_native_scale_proof.py`: pure DXF
  and PDF vector metrology, no generator/DB/Brief access or scale fitting.
- `scratch/build_cad_rendered_drafting_evidence.py`: existing builder measures
  all disciplines using existing PDF bytes; records reports in scenario and
  lineage packages, without new exports or another generation API.
- `scratch/governance/assert_live_acceptance_evidence.py`: existing final gate
  requires every discipline receipt and recomputes measurements independently
  of recorded outcome declarations.
- Existing CAD truth and live-contract tests: synthetic reader mechanics and
  transport controls. This is not native-engine or live user-path evidence.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Actual DXF tabs and native PDF page count read | Existing suite plus new reader path | LOCAL verified | Fresh all-scenario native output |
| R2 | MUST | Visible PDF vector widths; 0.05 mm bar tolerance, 0.25 mm A3 page tolerance | Valid scaled/NTS baseline; wrong source bar, viewport, page size, white/missing/oversized segment controls | LOCAL verified | Complete viewport-content native metrology |
| R3 | MUST | ZIP and member/PDF SHA-256 binding; exact receipt recomputation | Missing receipt, forged width, rehashed wrong-size PDF and wrong PDF hash all rejected | LOCAL verified | Current-SHA cloud execution |

The paper tolerances are measurement tolerances, not permission to alter model
units or engineering dimensions. Source bar segment width is compared to the
viewport-derived exact value at 1e-6 mm; no fit-to-page inference is permitted.

## Verification Log

Isolated scratch Python, cwd `src/backend`, `SCAFFOLD_SKIP_DB_SEED=1`.
Existing test files: `tests/services/test_phase28i_cad_truth_contracts.py` and
`tests/golden/test_live_acceptance_test_contracts.py`.
Final receipt:
`scratch/acceptance-runs/phase28i-panel-workbook-print-20261005/support-word-wrap-20261007/cad-native-scale-005mm-regression.xml`.
Result: 252 PASS, zero failure/error/skip, 12.14 s. Pinned Ruff PASS.
Existing workflow already runs the changed builder and final consumer; static
wiring assertions do not prove those jobs executed this revision.

## Visual And Runtime Evidence

Historical probe uses retained actual AutoCAD PDF and source DXF from
`scratch/acceptance-runs/phase28i-full-architecture-native-current/`.
Both hashes match that historical native receipt; its timestamp is
2026-08-31T21:30:40.746Z. It lacks current reopened-DWG plot-input binding and
is NOT current native acceptance.
Probe output:
`scratch/acceptance-runs/phase28i-panel-workbook-print-20261005/support-word-wrap-20261007/cad-native-scale-historical-p-005mm.json` (3,932 bytes).

- P-201, P-202 and P-701: actual 5 m bar width 99.991326 mm, expected 100 mm;
  reader PASS at 0.05 mm tolerance.
- P-000, P-401, P-601 and P-602: actual visible five-segment bars on declared
  NTS sheets; reader FAIL. Do not edit historical artifacts to make them pass.
- The full historical probe verdict is FAIL, not seven-sheet acceptance.

## Known Risks

PDF layers and rectangle/rectangular-quad primitives must survive native output.
Unsupported vector encoding fails closed rather than using a screenshot guess.
Physical bar metrology does not register every model landmark or associate
native page content with a sheet title; full source truth/plot bindings still
apply. No inference that historical NTS defects persist in current generation.

## Unverified Items

Fresh current-source A/P/E exports, native round trip/plot, exact model landmark
projection and dimensions, all fine detail/text collisions, live selected-run
UI/download/isolation, GCS-first cost guards and human sign-off remain open.
No Actions/GCS upload or external download this turn; existing artifacts reused.

## Source Hashes

- Native scale reader: `dca5ecded5b8b1c36dcff0f3d8e8fbccfc24df50f02a458b511e7fc981f4053f`.
- Builder: `b20c236ae21e53687b3ce46e9160f76e12d0f5dcf6f51c1a16e4e3b1f4f7ea8c`.
- Final consumer: `851c11c70a440f8dfc9a56d399b4aba558c4aa979b96d5e710bb7e773a8bec2d`.
- CAD test: `07e435ef48120e1376e72c6198f4c83dde786af6e936cb44bfbd59c593cab262`.
- Live-contract test: `31b1f568778e264560680e6f0abab472457f123ec84bc92a779b7f5539f8ca87`.
