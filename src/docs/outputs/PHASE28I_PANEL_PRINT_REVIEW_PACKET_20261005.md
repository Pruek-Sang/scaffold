# Phase 28I Panel Workbook Print Review Packet - 2026-10-05

## Task Identity

Worker/reviewer: Artesia, self-review authorized by user. Existing 28I-25,
28I-27 and 28I-36-38; no new phase. Worktree:
`D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`; changes are uncommitted
in an inherited dirty checkout. Base HEAD is NOT a hash of the delivered patch.
Overall verdict: bounded local panel grid/numeric ink PASS; Phase NEEDS_EVIDENCE.
Current 2026-10-07 adapter /4 retains the logical-cell grid repair and fixes all
four actual numeric ink alignments; support/detail/live completeness stays OPEN.
The October 5 /2 receipts below remain historical red baselines, not current
adapter hashes. Read the final October 7 numeric-ink /4 checkpoint before resuming.
No deployment, paid AI call, Actions artifact upload or GCS upload in this wave.

## Authority References

- `AGENTS.md` and `.planning/ROADMAP.md`, `.planning/STATE.md`.
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-SPEC.md`,
  `28-CONTEXT.md`, `28I-PLAN.md`.
- `src/docs/SECOND_BRAIN_AGENT_OS.md`.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`.
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.
- `src/docs/outputs/PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`,
  especially section 6.7.12J.4, and its authoritative Goal attachment.
- Existing CAD quality gate, geometry convention and IngeTrazo reference policy.

## Acceptance Contract

- R1 MUST: numeric values, formulas and engineering source remain unchanged.
  The visible format preserves source-selected precision/units; do not add
  grouped digits or gratuitous decimal places in panel cells.
- R2 MUST: logical numeric cells are centred horizontally and vertically,
  single-line and readable on actual printed output, not just workbook XML.
- R3 MUST: required panel page content must not split horizontally or display
  numeric hashes. Preserve A3/100%/physical dimensions; do not shrink the whole
  sheet or text to hide failure.
- R4 MUST: actual source/format/adapter mutations fail with a specific reason.
- R5 MUST: native numeric receipts are recomputed from hash-bound ZIP/DXF/PDF
  bytes, not accepted merely because a producer declared PASS.
- R6 MUST for closure: deployed UI/Files/Download, full-Brief source truth,
  per-part native detail coverage and final human edit/readability proof.
- NON_GOAL: rewrite calculators, replace document libraries, enable upstream
  IngeTrazo runtime, or claim that sparse synthetic cases are a complete house.

## Changed Files

Paths below describe this wave's bounded delta, not all inherited changes.

| File | Scope and reason |
|---|---|
| `src/backend/app/services/generators/electrical_panel_workbook.py` | Compact source-compatible number formats; keep numeric values/formulas; numeric merged area uses logical bounds to avoid double padding; adapter profile `/2` |
| `src/backend/app/services/generators/electrical_model_proof.py` | Independent precision/unit checks and required current adapter; bad numeric format emits CAD_NUMERIC_DISPLAY |
| `src/backend/tests/services/test_phase27_electrical_models.py` | Extend existing centred-number tests and four format/profile mutation cases; no separate duplicate suite |
| `scratch/print_panel_workbook_excel.ps1` | Recalculate and print owned workbook copies using Excel; inspect actual breaks and printed hashes; preserve complete FAIL receipt before nonzero exit |
| `scratch/diagnose_panel_workbook_excel.ps1` | Owned diagnostic-only printer/page-break experiments; altered outputs are not product acceptance |

Current file SHA-256:

```text
electrical_panel_workbook.py 5bad61d435d5f2cfd3da7de60ce8e3fd15561afa8912ba56cbe935a3bb07ddaf
electrical_model_proof.py 0e37fdf6bd3dd298e5646326e3706df2f2f16f3d8887240e5c781e271d59c41f
test_phase27_electrical_models.py 32b7c7092be8653bf9b6bf596810c8d6275aaf6242e0fcef8244e5fa93b5a316
print_panel_workbook_excel.ps1 91fd4bdf102d7952d3b431d03bdeb9e77644bb4843a8ba9ea1cc200fc954cbd2
diagnose_panel_workbook_excel.ps1 864ee37f5621f1cff7e0d0082117358ec7eed3be6ceb6c4e94b71cc5b99f4025
```

## Evidence Matrix

All paths are relative to the canonical worktree. W =
`scratch/acceptance-runs/phase28i-panel-workbook-print-20261005/`.
N = `scratch/acceptance-runs/phase28i-panel-native-promotion-20261005/`.

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Source/format tests; unchanged typed inputs and SUM formulas | W/panel-workbook-golden-regression-v2.xml: 252 tests, zero failures/errors/skips | PASS | Bounded local tests only |
| R2 | MUST | Current adapter Excel PDF and native numeric reader | Canonical panel hashes no longer observed; native numeric recomputation passes four synthetic scenarios | NEEDS_EVIDENCE | Whole-page clipping remains; independent printed Excel ink centring/cap-height is not yet proven |
| R3 | MUST | W/adapter-v2-final/excel-print-final/excel-print-receipt.json | Excel 16 at A3/100%, actual PDF reread, producer exits 1 | FAIL | Canonical E-602 and E-602-02 split; A E-602 split; A support total on PDF page 5 displays seven hashes |
| R4 | MUST | Existing workbook tamper parametrization and source oracle | Specific CAD_NUMERIC_DISPLAY tests for grouping/precision/units; old profile rejected | PASS | Actual print/visibility mutation coverage remains open |
| R5 | MUST | N/native/native-autocad-verdict.json and cad-rendered-drafting-verdict.json | validate_native_panel_cells recomputes actual bound bytes for canonical/A/B/C | PASS | Numeric scope only; not the complete live final aggregator |
| R6 | MUST | Required plan J.4d | No new deployed run in this wave | NEEDS_EVIDENCE | Full real Brief, UI, all parts and human gates remain mandatory |

## Verification Log

Canonical workdir unless stated otherwise. Retained historical red receipts are
not overwritten or reclassified as green.

- Focused number-format baseline: 2 expected failures in
  `scratch/acceptance-runs/phase28i-panel-alignment-20261004/workbook-compact-format-red.xml`.
- New format oracle baseline: 3 expected failures in W/display-oracle-red.xml;
  after repair, W/display-oracle-green.xml records 19 passes.
- Combined existing electrical service and live-acceptance golden contracts:
  W/panel-workbook-golden-regression-v2.xml, 252 passes in 22.834 seconds,
  zero errors/failures/skips. Earlier 251-case receipt retained separately.
- Current adapter pilot generator: `py -3 scratch/generate_phase28i_basis_native_evidence.py
  --output-dir W/adapter-v2-final/input --scenario canonical --scenario A
  --electrical-artifacts --panel-layout-pilot`, exit 0.
- Real print: `./scratch/print_panel_workbook_excel.ps1 -EvidenceRoot
  W/adapter-v2-final -OutputName excel-print-final`, exit 1 for detected defects.
  Source workbooks were not saved over; owned Excel instance closed in finally.
- Native final numeric consumer: invoke `validate_native_panel_cells` for each
  native package joined by source ZIP SHA to rendered lineage, with N/input and
  N/native roots. Exit 0; FINAL_NUMERIC_REREAD_PASS for canonical/A/B/C.
- Native generic drafting: 111/111 sheets, minimum sheet 96.3, minimum category
  81.5. AutoCAD transport and generic scores do not prove mandatory per-part
  completeness. This native batch predates the workbook-only adapter delta;
  it is not a fresh print of these current XLSX files.

## Visual And Runtime Evidence

Actual current Excel print receipt records source/cache/PDF SHA-256, adapter,
paper size, zoom and every indexed panel's page breaks. Exact source/PDF hashes:

```text
A source d27770fc0d022f3ac472a4a4edc0cc1731d9acb9a5e13a3723d61db666bc9e3c
A printed PDF c7ea7a73b56b52081265abfa34a418f0bcfbc6992a6da11ec0da50f82e80f0b5
canonical source 10bec28d281b5248b4c672f68b75097d9ab631f9c877518937797d99a7659f25
canonical printed PDF c1c6b4d4a5d0f4e7ca7068fed69051c7aca5a467873262db1076d5837280b970
native report 37072d514fcb14c711222710f7908c370057c99b9c4facd57f438681e82cccc5
render report 5fd15454354e1ca2871d61a2bfef444608f78bda125f00a62a8c09ab04ce85a5
```

Visually reopened full-page PNGs under
W/adapter-v2-final/excel-print-final/:

- `canonical-page-1.png`: compact numbers readable, but right header and even-side
  descriptions physically cut onto horizontal remainder. FAIL.
- `A-page-5.png`: support numeric total displayed as hashes; narrow headings
  and classifications also wrap awkwardly. FAIL; this is not a panel-only issue.

Diagnostic roots under the historical explicit-pilot-v2 show that reapplying
A3 or resetting breaks did not fix clipping. A diagnostic 99% column reduction
removes one split but changes physical width: do not promote that experiment
as a scale-correct product fix. Column quantization/print metrics still need
calibration against actual paper edges, not guessed screenshot ratios.

## Known Risks

- Tests do not execute Excel print; XML alignment/format checks can be green
  while a real printed table remains wrong. Do not use 252 passes for R3.
- A3/100% setup and COM Range.Width alone are insufficient metrology.
- Required print tooling on the deployed/native runner has not been proven.
- Generic native scores and numeric glyph checks do not inspect all roof,
  opening, sanitary, SLD, footer or overpaint parts.
- These are sparse fixture scenarios, not the complete requested two-storey Brief.
- Support-sheet number formatting is a distinct owner; the panel repair does
  not silently rewrite it or pretend it is repaired.
- No third-party reviewer called; no fabricated GLM/GPT/Opus receipt.

## Unverified Items

Physical Excel column mapping; horizontal-page repair; support total overflow;
actual numeric ink centring and all descriptive text/glyph/page-boundary checks;
complete source/part/variant inventory; deployed selected-run UI/downloads;
same-run PDF/XLSX/DXF/Canvas truth; human editability and final closure.
All remain blockers where required by the phase. Keep Goal active.

## Diagnostic Calibration Checkpoint - 2026-10-07

Artesia resumed existing work without expanding the goal to LOD350. No product
adapter, calculation, source workbook, deployment or acceptance status changed.
The preceding goal discussion did not complete a gate; this checkpoint adds
actual Excel measurements that determine the next experiment.

Changed diagnostic only: `scratch/calibrate_panel_excel_columns.ps1` accepts an
explicit Normal-font override, a quantized physical ruler and a diagnostic
right margin. It reads source XML column dimensions, preserves the historical
adapter's intended millimetres, quantizes cumulative edges rather than each
width independently, prints through an owned Excel instance and closes without
saving. Courier New here controls the diagnostic column metric only; it is NOT
a product font/template decision. No customer or engineering data was changed.

Evidence roots under W:

- `column-ruler-courier-20261007`: Excel 16, Microsoft Print to PDF, Courier New
  10 Normal style. Runtime column widths in the emitted PDF closely follow COM
  widths; the Arial baseline in `column-ruler-v3` differs (COM 58.2 pt versus
  printed 59.52 pt for a requested character width of 10). Do not generalize
  this calibration to other engines/printers without measuring them.
- `column-ruler-quantized-20261007`: all 57 intended canonical panel tracks
  total 397.996848 mm. Cumulative 0.6 pt quantization produces COM width
  1128 pt, but the original 11 mm right margin still causes a second page.
  Independent PDF cardinality assertion FAILS with two pages. This red receipt
  is retained; cumulative quantization alone is insufficient.
- `column-ruler-quantized-margin-20261007`: same intended tracks and 100% A3;
  diagnostic right margin 10.75 mm, left margin unchanged at 11 mm. Independent
  PyMuPDF vector reader finds one page, 58 vertical boundaries for 57 tracks,
  printed width 397.975667 mm, left origin 10.9855 mm and maximum cumulative
  edge error 0.140018 mm against intended source positions (limit 0.25 mm).
  This is a ruler result, NOT panel-content acceptance or a full-sheet fix.

Verification: each PowerShell experiment exits 0 after printing/closing;
independent PDF assertions reject the two-page experiment and accept the
one-page ruler's cardinality and edge tolerance. The source workbook SHA-256
remains `10bec28d281b5248b4c672f68b75097d9ab631f9c877518937797d99a7659f25`.
There was no Actions/GCS upload or cloud run in this checkpoint.

Checkpoint SHA-256:

```text
calibrate_panel_excel_columns.ps1 91b75cbe2cb043c3b6751fd46e0dc9c7153aeeab7112cd76f8da69554cae4b68
quantized-margin ruler PDF b5d1522c28faf741d7278746d6f264de96844623dcce4158681a67afe852fbf8
```

Next required step: test a complete diagnostic workbook with cumulative edges
and unchanged explicit cell fonts, numeric formats, formulas and row heights.
Measure every logical-cell/grid edge and visible text, including continuations
and support sheets; do not promote a ruler-only result or a new default font
without serialized XLSX reopen/reprint proof. Actual product Excel print still
FAILS; R2/R3/R6 and Phase closure remain unproven.

## Product Candidate Checkpoint - 2026-10-07

Status: PARTIAL / FAIL for complete grid acceptance. No deploy or upload.
Changed presentation only in `electrical_panel_workbook.py`: cumulative column
and row edge quantization; calibrated Courier New 10 Normal metric with explicit
Arial visible cells; 100% A3 retained; left/top 11 mm retained; right print margin
10.75 mm adds printer tolerance without shrinking content. Serialized row points
compensate this measured engine's 5/6 print mapping. Compact support number formats
remove grouping characters while retaining their precision and typed values.
Profile is `XLSX-ARIAL-CELLS-COURIER10-A3/3`. This profile needs separate proof on
other engines/printers and on the required deployed runner; no portable PASS.

`electrical_model_proof.py` requires /3 and rejects a changed Normal metric.
Existing electrical tests now check serialized full width/margins and retain a
specific metric-font mutation. No calculator, formula or physical CAD geometry
was rewritten. Frozen panel JSON in the candidate's source ZIP is byte-content
equivalent to the earlier /2 pilot for canonical and A.

Evidence C = W/adapter-v3-candidate-20261007:

- Generation: existing `generate_phase28i_basis_native_evidence.py` with
  canonical/A, electrical-artifacts and explicit panel pilot, exit 0. Sparse
  synthetic source, not a complete Brief/live project.
- Initial pytest invocation without the pure-test seed flag: two setup ERRORS
  from refused local PostgreSQL connection; this is NOT regression PASS.
- Existing electrical service + live-acceptance golden files with
  `SCAFFOLD_SKIP_DB_SEED=1`: C/regression.xml, 253 passed in 40.13 s,
  no failures/errors/skips. This flag bypasses integration role seeding only;
  it does NOT prove API/database or deployed acceptance.
- Existing owned Excel printer: C/excel-print/excel-print-receipt.json, exit 0.
  All seven panel/continuation worksheets have zero vertical/horizontal breaks.
  No numeric hashes detected on any of the 15 actual printed pages. COM widths
  are 1128 pt at 100% A3. Scalar PDF grid-coordinate checks on the seven panels
  find max X 0.1178 mm and max Y 0.2104 mm against the shared paper-cell contract.
  These coordinate checks alone cannot prove continuous edges.
- New independent PDF stroke reader:
  `scratch/inspect_panel_excel_physical_grid.py`. It validates frozen model and
  PDF transport hashes, tests actual dark line/fill ink interval coverage at each
  logical cell edge and uses the unchanged 0.25 mm coordinate limit. Expected
  cells come from the existing paper contract; this is not a recipe-completeness
  oracle and does not call the XLSX track encoder. It accounts for actual
  perpendicular ink at butt-ended Excel grid junctions, not a larger tolerance.
- C/panel-grid-metrology-v4.json: FAIL, seven panels, 60 cell-edge errors.
  Observed example: x=143.666667 mm header divider begins at y=22.119171 mm
  instead of the required y=21 mm. Header_panel_id/header_label_capacity report
  `CAD_PRINT_METROLOGY`, exact sheet/field/axis. Header dividers and some footer
  junctions need repair/diagnosis. Older v1-v3 readers remain diagnostic receipts;
  v1/v2 omitted filled-grid ink, v3 omitted positional tolerance at junctions.
- Real negative controls with source/PDF hashes reread:
  C/wrong-x-metric-red.json rejects the v2 diagnostic (1919 errors);
  C/wrong-y-metric-red.json rejects the v4 diagnostic (1440 errors).
  Both exit 1 with CAD_PRINT_METROLOGY. Correct transport does not hide bad scale.
- Pinned Ruff 0.15.22 passes all three changed product/test files and both new
  scratch scripts. Globally installed 0.16.1 flags inherited/newer-rule style
  issues; that separate result is not represented as the pinned CI result.
- Full PDF pages were rendered locally. Visually inspected canonical page 2
  (previous slot hashes) and A page 4 (previous support-total hashes); numbers
  now appear. Support headings still have awkward word splits; no all-page
  visual, glyph-ink centring or human acceptance is claimed.

Current SHA-256:

```text
electrical_panel_workbook.py 1a4feb6af4c8eb7cd842f3760b4854f8885df291ea3cb10dd3d6f469c2571090
electrical_model_proof.py 0366368d54bf77aea56cf367e82cc6c1e56755237b66c8fd35f7fb863a9e7b86
test_phase27_electrical_models.py 7fcb3495dc81a156aa675c4d192b7a6322fc81109508b6ac9c96593ed06dc390
inspect_panel_excel_physical_grid.py 9b8f052790f3d807f38e85ffd8566fbeece7cc8c84afb8bea300cb9cb89587b1
probe_panel_workbook_physical_tracks.py 47349a6590725da515ca6e17ce07cd8d23c3f7e672e696b7181abbac226ee52f
canonical XLSX 1e4a05c470ae77279c35eb9823ef606af97f8e2659d3453f8e95d278000f0691
A XLSX 4da81813f2da5bb0a201e140fbd3bb836198c24ff9cdd07aeea6ba412372a503
canonical actual PDF 7b155f936a3be366906bd2a4cf0386bc26614c19c1c7f30c36daea72c4ec530b
A actual PDF 654301c8b5b03051ce832a5b89dd1d7d49527e661f2cfb51e3b7c9b67f6140d7
```

Next: repair/verify actual header-divider continuity without weakening the
reader, then full logical-cell ink centring/cap-height, word wrapping and support
geometry. Wire strict native checks into the live consumer and required runner
before promotion. All existing A/P/E detail/source/live/human obligations remain;
this workbook change does not close Phase 28I or establish LOD350.

## Logical-Cell And Numeric Ink Checkpoint - 2026-10-07

Current verdict: FAIL for native numeric alignment; Phase NEEDS_EVIDENCE.
This supersedes the previous candidate's current-status claim, not its retained
red evidence. No new deployment, Actions upload, GCS upload or paid AI call.

Product change: all visible panel text now belongs to the complete logical
merged cell, including nonnumeric headers/descriptions. Inset merges were the
cause of missing padding-row rails. Existing border loops, typed values,
formulas, precision/units, explicit Arial font and /3 track calibration remain.
Existing electrical tests additionally reopen serialized logical-cell ranges,
font and physical x/y/width/height against the source paper-cell contract.

Evidence L = W/adapter-v3-logical-cell-20261007:

| Requirement | Current result | Exact evidence and remaining limit |
|---|---|---|
| R1 source values/formulas | Local PASS | L/regression-final.xml: 253 tests, zero failures/errors/skips; DB role seeding disabled, not API proof |
| R2 numeric text/ink | FAIL | L/panel-numeric-ink-revalidated.json: 121 numeric cells checked; four CAD_CELL_ALIGNMENT errors, unchanged 0.5 mm limit |
| R3 complete panel grids | Local PASS | L/panel-grid-revalidated.json: seven panels, 2,044 edge checks, zero errors; same 0.25 mm position limit |
| R3 page splits/hashes | Local PASS | L/excel-print/excel-print-receipt.json: seven panels without horizontal/vertical breaks, no detected numeric hashes across 15 PDF pages |
| R4 negative controls | Partial | Earlier wrong-metric red receipts preserved; current reader also reproduces actual alignment failures; not complete native mutation coverage |
| R5 bound native bytes | Partial | Grid/ink reread validates retained model/PDF transport; this is Excel-only local proof, not deployed final aggregation |
| R6 complete live/human/detail | NEEDS_EVIDENCE | No new full-Brief/live/UI/isolation/AutoCAD/human acceptance in this checkpoint |

Actual printed numeric text matches the expected source strings in all 121
checked panel cells. Minimum measured numeric cap height is 2.51515398 mm;
maximum absolute vertical centre error is 0.05623 mm. Horizontal ink centres
fail in the following actual printed cells:

| Scenario | Sheet | Source field | Horizontal delta mm | Limit mm |
|---|---|---|---:|---:|
| canonical | E-602-02 | demand_classification_Receptacle | 0.521432 | 0.5 |
| canonical | E-602-02 | main_current_a | 0.512346 | 0.5 |
| A | E-602 | connected_load_va | 0.516878 | 0.5 |
| A | E-602 | demand_load_va | 0.516878 | 0.5 |

These summary cells have no circuit_id. The reader measures embedded native
font glyph ink against actual visible grid centre-lines, not workbook alignment
declarations or the track encoder. The source geometry supplies expected edge
coverage. It does not infer descriptive-text collision or support-sheet proof.

Revalidation commands (canonical worktree):

```powershell
$root = 'scratch/acceptance-runs/phase28i-panel-workbook-print-20261005/adapter-v3-logical-cell-20261007'
py -3 scratch/inspect_panel_excel_physical_grid.py --source-root $root --printed-root "$root/excel-print" --output "$root/panel-grid-revalidated.json"
py -3 scratch/inspect_panel_excel_physical_grid.py --source-root $root --printed-root "$root/excel-print" --output "$root/panel-numeric-ink-revalidated.json" --numeric-ink
```

Actual exits: grid 0; numeric ink 1, four errors. No acceptance evidence was
edited to turn red into green. Product and reader hashes were rechecked:

```text
electrical_panel_workbook.py c787c8b17ee7eab9a89789cc03285e32f5b523efab22f2ec62e7213ee689fbac
test_phase27_electrical_models.py e2d5be1b361bdf32dd2512a972d562be8d3ad0bcde17b165714b023e0fb7117e
inspect_panel_excel_physical_grid.py 688794f1415ee11701c753869a2bc2860a6b8a43742c29053a14add142434eae
canonical XLSX 0525fc026d82022b27f6a88079cd0db3a669ebfceed5a00af6ea53b6fa91f487
A XLSX 98e7c3d3d28302eefd91ea17148c13d1f8a677770609eb09a78b1bda632d899b
canonical actual PDF ea6729c82300647ff956a0eb3d970bda223503adb64ad9b6e71f61621b25bb3b
A actual PDF aa44543fa9ae497de4108d2621e17693cefc61817b3eb112eea16d065befc2d8
```

Regression receipt time: JUnit 53.822 s (terminal elapsed 54.80 s). Pinned
Ruff 0.15.22 passes changed product/test/reader. Actual PDF first pages for
canonical/A were visually inspected in the preceding execution; not all 15
pages, not human acceptance. Support descriptions still wrap awkwardly.
Local retained evidence measured after revalidation: 34 files / 3,599,632 bytes,
about 3.43 MiB. This is a local snapshot, not cloud cost or run-wide storage.

Next: diagnose native ink centring without changing source numeric formats,
units, precision or tolerance; then descriptive wrapping/occlusion and support
geometry. Strict readers must execute in the deployed live consumer on exact
export bytes before acceptance. All original A/P/E source/detail, scale,
cross-document, UI, isolation, native and human requirements remain open.

## Product Numeric-Ink /4 Checkpoint - 2026-10-07

Bounded local panel grid/numeric-ink PASS only. Phase remains NEEDS_EVIDENCE.
The earlier /3 four-cell FAIL is retained; the alignment limit stays 0.5 mm.

Root cause / repair: Excel centres a numeric advance box rather than visible
glyph ink. A diagnostic copy reserved one trailing space width using Excel
number-format token `_ `; it does not emit a visible extra character or alter
the source precision/unit. Native print of that diagnostic passed all 121
numeric cells. Product adapter /4 now uses that exact token; the independent
source oracle requires the complete base precision/unit format plus exactly
one token. Removing it, doubling it, changing precision/unit or grouping fails.
This is presentation formatting, not a calculator or source geometry change.

Evidence V = W/adapter-v4-numeric-ink-20261007:

- Fresh product generation for canonical/A with the existing panel pilot, exit 0.
- Source panel-model JSON bytes in both fresh ZIPs match the /3 pilot exactly.
- Real Excel 16 printing at A3/100%, exit 0: seven panel sheets without
  horizontal/vertical breaks; no detected numeric hashes across 15 PDF pages.
- V/panel-numeric-ink.json: independent native reader exit 0, seven panels,
  2,044 grid-edge obligations and 121 numeric cells, zero errors.
  Maximum absolute horizontal ink-centre deviation 0.323413934 mm;
  minimum numeric cap height 2.515153981 mm. Displayed numeric strings match
  source. Grid position tolerance 0.25 mm and numeric centring 0.5 mm unchanged.
- Existing electrical/golden regression: 255 passed in 34.16 s, zero failures,
  errors/skips. Receipt W/numeric-padding-diagnostic-20261007/product-v4-regression.xml.
  Two new cases extend the existing mutation parametrization, not a new suite.
  DB integration role seeding disabled; this is not database/API/live proof.
- Pinned Ruff 0.15.22 passes product, independent oracle, existing tests and
  diagnostic script. Diagnostic is explicitly not a product acceptance root.
- Actual first-page PNGs for canonical/A inspected: readable numbers and
  continuous grids. No claim of all-page human acceptance or support wrapping.
- Local product evidence snapshot: 15 files / 1,929,040 bytes (~1.84 MiB).
  No cloud/Actions/GCS upload; this is not a monthly storage/cost estimate.

Current SHA-256:

```text
electrical_panel_workbook.py 03b50ccbbe6eed67007b0e57cd7d1653c982fe85a3845f838ffa535574947800
electrical_model_proof.py 1e6726e6c219510b3259aa3c16755051e359576e4dc3a95a802770c3b083ae37
test_phase27_electrical_models.py 52ccdbfa363a54b35da77d016a05cd7b75336d60c7fca4be50dff5b26ea34a25
canonical XLSX cfc83e09194744978dc07aca0c12dc8cc8e0bdf4997e67e9d4aac6faecd05279
A XLSX 76a679629945d40008678b8df1026dda48d65947f4afe2685b92a0df2ef9f44a
canonical actual PDF 25e839209da3fa7da7ba3871b7249407c2b9d1ce6223072aabb665500820118a
A actual PDF 9545b76e193cc7639cfe2d1f9d25d0e7e8bfddaf6ca9192129b5e2c618e66b20
```

R2/R3 are now locally proven only for these panel cells/grids/split/hash duties.
Remaining: descriptive wrapping/collision, support-sheet physical geometry,
other native engines, strict deployed consumers, full persisted Brief/run
lineage, A/P/E reference-part coverage, scale, UI/isolation, AutoCAD editability
and final human review. No deployment, complete cross-document or LOD PASS.

## Support Atomic-Word Checkpoint - 2026-10-07

Local partial readability repair, not complete support-sheet acceptance.
PER-ROOM-LOAD now reallocates 15 mm from the wide Description column:
Connected VA gains 5 mm (28 mm total), Load Classification gains 10 mm
(31 mm total), for both 1P/3P. Overall print width, 12 pt font, A3/100%,
source values and formulas remain unchanged. Native Excel wraps between
words rather than splitting Connected, Classification, Receptacle or Motor/Pump.
Existing support test checks physical serialized widths for the two columns.

Independent native reader `scratch/inspect_panel_support_native_words.py`
validates source/PDF hashes, reads actual PDF word fragments and checks source
header/classification atomic tokens. It does not join fragments to hide splits.
It is intentionally LOCAL_SUPPORT_ATOMIC_WORDS_ONLY, not a full cell-association,
collision, numeric, engineering or live oracle. Initial diagnostic tokenization
incorrectly treated L1/unit parentheses as missing words (11 errors); retained
as diagnostic only. Symmetric punctuation normalization fixes those three
instrument errors without joining fragments. The corrected old-output receipt
still FAILS eight genuine atomic-word obligations.

Evidence S = W/support-word-wrap-20261007:

- Baseline: W/adapter-v4-numeric-ink-20261007/support-word-red-v2.json,
  exit 1, eight source header/classification failures across canonical/A.
- Fresh generation and real Excel print: exit 0, no detected panel splits/hash
  overflow across 15 printed PDF pages (canonical 8, A 7).
- S/support-word-verdict.json: exit 0, both workbooks PASS atomic-word checks.
- S/panel-numeric-ink.json: exit 0; unchanged seven panel sheets, 2,044 grid
  edges and 121 numeric cells pass the same strict native reader.
- S/regression.xml: existing service/golden tests, 255 passed in 31.28 s,
  zero failures/errors/skips; DB role seeding disabled, no API/live proof.
- Pinned Ruff 0.15.22 passes changed product/test/native-word reader.
- Actual A page 4 and canonical page 5 were rendered and visually inspected:
  full Connected/Classification headings and Receptacle/Motor/Pump values.
- Local evidence snapshot: 17 files / 1,965,337 bytes (~1.87 MiB).
  No Actions/GCS upload or deployment in this checkpoint.

SHA-256:

```text
electrical_panel_workbook.py 244608509a3af772e7a0dc7a15dc5e9717a28bb3af7cf17df35ba447ccdb438a
test_phase27_electrical_models.py 25bfeaa849697eb195956c3bf7e4ae52f2be85a0d0274c4f1cb8c381b7374318
inspect_panel_support_native_words.py 0da9191b5dc8caa78d4cefeef345cd215880f223360c41c69b0fe1e2f3bcb8f5
canonical source XLSX f983f6d9e0a82b184faad43f3e9d65f2a4edf56c48ca8e5d46cc3c8577c09c0b
A source XLSX ee75e0a3aa775e040a783076d2f666bfa656b6669bc4bfb416640d3d1efdfe43
canonical actual PDF 85cd6600cacdcd27e6cc423a68b27014630e8fe9844e514784ee23b9e2e5714c
A actual PDF 176d4b1ee81ff03ab5508ef3e901a7c0ed7d298f1998d1ea9101cf5b2fd7a389
```

Remaining: all support cells and long names/profile text, native support glyph
centres/grid bounds/collisions, all-page coverage, strict cloud/live execution,
and every original CAD/source/scale/reference/human requirement. Neither the
atomic-word reader nor these two synthetic sources proves whole-house truth.

## Native Workbook Binding Checkpoint - 2026-10-07

Reader hardening, no product-rendering or engineering change. The independent
grid/ink reader now requires source AND Excel cached workbook transport hashes,
checks the actual source workbook against frozen panel model via the existing
source oracle, and compares every source/cached value, formula and number
format. It rejects added cached content, worksheet inventory or visibility
changes. Updated hashes cannot conceal those value/format mutations.
All 15 actual PDF pages are also required to measure 420 x 297 mm within
0.25 mm. This complements panel physical grid checks; paper size alone is
not proof of drawing scale or complete support-sheet geometry.

Diagnostic finding: Excel's SaveCopyAs omits pageSetup default attributes
(scale/paper/fit flags) in cached XML. The original workbook explicitly sets
A3/100%; COM print receipts and actual PDF page/grid measurements independently
confirm those physical settings. The cached workbook is therefore compared
for data/format/inventory parity, not passed to the strict original-XLSX
print-profile oracle. No default attributes are silently written into evidence
or source. Reusing the original-XLSX checker without that distinction initially
raised a real diagnostic exception; it was not treated as product PASS.

Evidence: S/panel-bound-native-ink-final.json, exit 0, exact retained source
and cached hashes in workbook_bindings; seven panels, 2,044 grid edges and
121 numeric cells still pass. No new customer projects/exports or prints.
Existing service test suite now exercises source/cache hash mismatch, source
model mismatch, rehashed changed cached value/formula/format, added content
and hidden support sheet. Test workbooks are synthetic, not live evidence.
S/workbook-binding-regression-final.xml: 263 passed in 40.79 s, zero
failures/errors/skips; integration DB role seeding disabled, not API proof.

Current reader/test SHA-256:

```text
inspect_panel_excel_physical_grid.py 77c8afbbcc26dd19aceacede157bcefd145fae99ab506a312473f908d4976d02
test_phase27_electrical_models.py e6b5782b280a7854569c3ca5d957d6122f50d7d856a1db819541beddb9e43d49
```

Pinned Ruff 0.15.22 and tracked diff whitespace checks pass. No deployment or
Actions/GCS upload. Source workbook/PDF hashes remain the support checkpoint's
hashes above. This protects the bounded local print reader; run/account lineage
and execution of the complete strict readers in deployed live gates stay OPEN.

## Deployed Consumer Parser Repair Checkpoint - 2026-10-07

Found a real consumer incompatibility before cloud execution:
`scratch/post_test_oracles/__init__.py::_load_schedule_snapshot` still read
fixed legacy row 7/8 and columns. The actual current canonical/A workbooks
contain 9/10 circuits but that parser returned ZERO visible main circuits,
interpreting UPSTREAM/utility header cells as column headings. This is a
parser defect, not evidence that the exported circuits were absent.

The parser now reads actual values/formulas from registered visible logical
cells across main/continuation/detail pages. The registry locates cells, it
does not provide numeric truth. Actual circuit text must match its registered
ID; hidden source rows/columns/sheets and nonnumeric load ink values become
source errors. Source phase amounts are summed from actual phase cells,
including multi-row/multi-pole records; 3P wire/conduit values are extracted
from visible protective detail text, not copied from support values.
Legacy fixed-cell parsing remains only for workbooks without this registry.
`run_load_schedule_oracle` now includes a mandatory visible-cell label assertion.

Bounded local evidence:

- S/live-parser-readback.json: current canonical visible IDs C-01 through C-09,
  A C-01 through C-10; no label/source errors. Canonical displayed connected
  phase totals A=4760, B=4400, C=3934.47; 1P reports no synthetic A/B/C totals.
- Existing 1P/3P workbook/source tests now exercise this exact live parser and
  reject a wrong actual device label, while retaining numeric source checks.
- S/live-load-parser-regression.xml: 263 passed in 43.30 s, no failures/errors/
  skips. Final hidden-cell/nonnumeric hardening checked again by
  S/live-load-parser-final-focus.xml: 2 passed, 109 deliberately deselected.
  These are local tests with DB role seeding disabled, not API/live proof.
- Attempt to collect the broader existing Phase27G raster test produced
  ModuleNotFoundError: pydantic. S/live-load-parser-red.xml preserves collection
  ERROR; it is not a product failure or test PASS. Direct real-workbook parser
  readback above independently established the zero-circuit consumer defect.
- Pinned Ruff 0.15.22 passes changed parser/tests.

Current hashes:

```text
scratch/post_test_oracles/__init__.py 7c5bb0c2886c750f4dea064ca430059b2e303a44e09cafacd3258183e60e0357
test_phase27_electrical_models.py 864df21149c8b380e0967a4d07ec525cebf28ada0330dd0316b526c615c8c52a
```

IMPORTANT OPEN: existing live load rubric still demands legacy mirrored wire
columns and three legacy current formulas; modern 3P intentionally has
protective detail sheets and shared source currents instead. Those assertions
must be revised to independently verify the current source/detail contract,
not simply removed to make a run green. Strict Excel PDF readers are still
local pilots and not yet mandatory in cloud/final aggregation. No workflow
deployment, cloud execution, full live-oracle PASS or Phase closure here.

## Current Detail/Formula Live Rubric Checkpoint - 2026-10-07

Updated the existing deployed file-open consumer, not a parallel generation API.
Modern logical-cell workbooks now require complete visible protective detail
inventory and source-consistent Connected VA, Demand VA, Current A, phase,
wire mm2 and conduit mm against actual PER-ROOM-LOAD cells. Numeric VA/current
display rounding tolerance is 0.0051; wire/conduit remains 0.001. These compare
rendered source text with calculation rows; no engineering formula was replaced.

For modern 3P the conductor presence/size predicates explicitly target protective
detail sheets instead of requiring legacy WIRE-ODD/EVEN columns that no longer
exist. Legacy templates retain their original column/formula predicates.
Modern currents are verified against actual calculation rows via the new
mandatory detail-value assertion, not invented legacy G/I/K worksheet formulas.
This does not independently prove calculator voltage/profile correctness;
source trace and calculation gates remain mandatory.

Summary formula checks require exactly one Connected and one Demand formula,
with exact E/G source ranges covering all actual calculation rows. The summary
may reside on a continuation page; the consumer no longer assumes that every
formula is physically on LOAD-SCHEDULE. Missing, duplicated or wrong-column/
range formulas FAIL. Support calculation formulas must still be present.
1P header checks use the actual VA column, not the old longer heading string.

Evidence S/live-detail-formula-final-readback.json: canonical/A both have zero
detail or formula discrepancies from the retained real workbook bytes.
Existing 1P/3P tests edit actual protective-detail strings for current/connected/
demand/wire/conduit, save/reopen mutated XLSX and require the corresponding
source error. These controls are byte-level workbook mutations, not native
PDF or deployed proof. Wrong summary column/range also fails. No added suite.
S/live-detail-rubric-final.xml: 263 passed in 53.29 s, zero failures/errors/
skips; DB role seeding disabled, not API/runtime proof.

Exact current hashes:

```text
scratch/post_test_oracles/__init__.py 8a36ee60440f2c44d4c20e4c4ffbf158d60c868011111d1fafcf4a34b0a8ef07
test_phase27_electrical_models.py 8ebc51f65b87e3fbc5744c02a4859c5d8d2c5ba0c70d5ea299ce05269c8115e4
```

Pinned Ruff 0.15.22 passes. Overall live oracle, full-Brief calculation/source
gaps, native cloud Excel reader execution, source voltage/profile correctness,
all CAD per-part detail and human acceptance remain OPEN. No deployment,
Actions/GCS upload or Phase PASS.

## Expanded MEP Contract Baseline - 2026-10-07

Created an isolated local Python environment under scratch/tooling/phase28i-checks
with system-site-packages for existing CAD libraries. Installed repo-compatible
pydantic, pydantic-settings and email-validator only into that environment;
the broken primary-checkout venv and shared runner Python were not modified.
This removes the earlier collection blocker, not a product acceptance gate.

Ran the whole existing tests/unit/test_phase27g_mep_contract.py, without
maxfail or deselection. DB role seeding disabled; no API/DB/live claim.
S/mep-contract-full-baseline.xml: 51 passed, 3 failed, zero skips, 24.98 s.

Classified the lighting assertion against the approved plan section 3:
bedroom and bathroom each have one light, other rooms use area density.
The former total 12 was stale. The existing test now asserts exact per-room
inventory Living=5, Bedroom=1, Bathroom=1, Kitchen=2 and total=9, without
changing calculator code or adopting an observed result as the source rule.

The existing objective raster test now reports all three document verdicts
and failed assertions together before enforcing its unchanged category scores,
instead of masking pipe/load results behind the first SLD assertion.
S/mep-contract-full-diagnostics.xml: 52 passed, 2 failed, zero skips, 24.37 s.
The failed controls and JUnit red receipts are retained, not relabelled PASS.

Remaining failures exposed:

- Larger-house SLD test and deployed SLD oracle unconditionally require CT,
  incoming fuse and phase indicator. Plan sections 3/6 require conditional
  source-selected inventory. This is a demonstrated oracle/contract mismatch;
  it must be replaced with independent source requirements and negative
  controls, not simply deleting the assertions or adding invented equipment.
- The 20-circuit raster scenario has SLD/load source_status=needs_data and
  load compliance NEEDS_DATA. Its load main inventory is empty, main phase
  sums zero versus calculation A=11187.21, B=11380.38, C=11300.38 VA.
  The panel model explicitly leaves circuits unplaced when physical way-map
  source is absent. Investigate scenario source completeness and real Brief
  panel-basis propagation before attributing this to the parser. Do not
  invent panel slots or downgrade source/compliance failures to PASS.
- PIPE-LAYOUT has no failed verdict in this bounded scenario. That is not
  proof of all CAD sanitary details, exact printed scale or human readability.

Next required work is source-aware SLD acceptance and a complete, traceable
panel-basis/way-map scenario exercising the same existing generator/oracles;
retain separate source-gap rejection coverage. Local test successes cannot
substitute for required deployed UI/download/native/scale/human gates.
No export upload, Actions storage, GCS transfer or deployment in this checkpoint.

Test source after moving json import to module scope:
0e80a8acf8d1089e504d741365394eb8876d45d9912cbdab92c9a5000b43aaec.
Exact-source rerun S/mep-contract-full-final.xml confirms 52 passed / 2 failed,
zero skips in 24.70 s. Pinned Ruff 0.15.22 and git diff --check pass.

## Source-Selected SLD Inventory Checkpoint - 2026-10-07

Acceptance: source-known direct/CT metering and boolean fuse/indicator intent
must select the actual inventory. Missing required or additional unrequested
devices and missing/unknown provenance must fail. Existing PDF glyph, port,
wire, circuit, source-status and score gates must remain unchanged.

Changes are scoped to cross_artifact_trace.py, the existing SLD file-open
oracle and existing electrical/MEP tests. The shared hashed electrical trace
now includes resolved service_equipment; topology and panel must agree before
building it. Mapping equality is structural, not dictionary insertion-order
dependent. No calculator, device rating, source value or placement default
was changed. Regenerate affected exports for current-SHA cross-artifact/live
acceptance: historical receipts cannot prove the new trace bytes.

The SLD consumer independently checks current-transformer/fuse/indicator
counts from actual topology_devices against source intent, including absence
when not requested. Requires valid values, accepted provenance status, source
path and valid trace hash. Old traces without the additive contract retain the
historical full-inventory requirement; they are not silently accepted as new
source-aware evidence. Existing trace/device parity and native-vector checks
remain in place. These controls are not alone proof of physical glyphs.

Expanded the existing larger-house test into direct and CT cases with explicit
test design inputs, asserting expected optional inventory. Mutations remove
each requested optional device or add each unwanted one; all fail the service
predicate. Missing contract, missing source path and unknown intent fail too.
The actual generated PDF is processed by the existing raster oracle and must
execute/pass the new service-inventory assertion in both cases. This does not
claim overall oracle PASS for that scenario's unrelated unresolved source.
Existing shared-service test rejects topology/panel intent disagreement and
accepts equivalent mapping order, without weakening engineering comparisons.

Evidence S/mep-sld-source-full-regression.xml, isolated scratch Python, DB role
seeding disabled: electrical service + golden live contracts + full MEP file,
317 passed / 1 failed / zero skips in 94.98 s. The remaining failure is the
20-circuit raster scenario: source_status=needs_data, absent physical panel
way map/main inventory, phase reconciliation and compliance NEEDS_DATA.
SLD formal-device completeness now passes without adding invented CT/fuse/
indicator. Do not suppress the remaining source failures or rename them PASS.

Pinned Ruff 0.15.22 and scoped git diff --check pass. Exact source hashes:

```text
cross_artifact_trace.py d2fe833481ecbd770225a59ab2118ff75c1291893ab7ae02a2ddf5a6a03d1244
scratch/post_test_oracles/__init__.py 6bb3112453a38ec95c4f7dd9e5410c7daa84b7c09f25734cefb1bc6cebc018d1
test_phase27g_mep_contract.py e0df661389f49e0078d1300da56fe64f61a690cc53b2555b6937b6ea1c81e99d
test_phase27_electrical_models.py 215e915b16efaa7bd1bbec1f8d9f8632430f3774ba5e5066c4439f1c4b651252
```

Artesia self-review: bounded source-aware predicate implemented and locally
tested; delivery remains NEEDS_EVIDENCE. No external reviewer, deploy, Actions
upload or GCS transfer. Current-SHA UI/download/isolation, all per-part CAD
reference detail, exact printed scale, overlap/native/manual and original
closure requirements remain OPEN. Next: complete-source panel scenario and
real Brief-to-panel-basis propagation with separate source-gap rejection.

## Large Panel Source/Registry Checkpoint - 2026-10-07

Acceptance: complete panel source must remain lossless across workbook save/
reopen and the existing live reader; incomplete physical source must still
fail. A larger source-complete fixture must execute the real three document
oracles before workbook mutations. Do not shrink the circuit inventory,
alter engineering values or weaken original raster/category thresholds.

Source audit: Runtime Spec preserves the entire electrical section via
_unwrap_section; build_mep_design_basis freezes that section; exports.py reads
the selected design-run input_snapshot.mep_design_basis into GeneratorInput.
This is code evidence, not live proof that Brief collected a complete panel
design. No runtime/calculator/Brief/default mapping was changed in this step.

The existing 20-circuit raster test is now two explicit cases. Missing source
requires exact hard-fail assertions for SLD status and load status/main rows/
values/phase totals/compliance. It is a rejection control, not accepted output.
The complete case supplies an explicit TEST design (100 A bus, 36 ways/modules,
sourced main type/poles and a fixed odd/even phase map including a 3-pole EV),
frozen through the normal MEP basis. These numbers are not production defaults
or proof that a customer's Brief contains those inputs. Calculation, generator,
PDF/XLSX bytes, lineage/vector/raster oracles and >=80 category thresholds are
unchanged and all execute before negative controls.

This source-complete case reproduced two real defects:

1. A large presentation registry was serialized into one XLSX metadata cell,
   silently truncated at 32767 characters, then rejected as unterminated JSON
   by the live consumer. S/mep-panel-complete-source-red.xml preserves it.
2. After registry repair, COMPLIANCE always reported physical panel NEEDS_DATA
   with the obsolete claim that the physical template was not implemented,
   even with source-complete assignments. S/mep-panel-registry-chunks-red.xml
   preserves that intermediate failure.

Product changes: panel_workbook_registry.py provides lossless bounded transport.
Small payloads retain the inline JSON representation. Larger payloads use a
descriptor and <=30000-character chunks in the same hidden metadata row, with
exact count/length/SHA-256 verification and a 512-chunk limit. Duplicate keys,
missing/extra/reordered chunks and invalid counts/hashes fail. No visible cell,
font, physical scale, formula or engineering number is changed by transport.
Schedule writer, actual live load reader, workbook source proof and current
semantic validators consume the same format decoder; this is transport reuse,
not a shared expected-value algorithm. Old retained inline workbooks remain
readable. Older diagnostic probes that deserialize inline JSON directly are
historical tools, not current chunk-capable acceptance consumers.

COMPLIANCE now checks sourced panel/main fields and complete physical way-map.
Missing inputs stay NEEDS_DATA; main AT above bus rating or branch pole count
above sourced module capacity gives FAIL. PASS states only source/branch-map
reconciliation, not manufacturer mounting, installation safety or utility
approval. Tests verify full-source PASS, unsourced NEEDS_DATA and undersized
bus/module FAIL. Source design suitability remains an engineer responsibility.

Existing byte mutations now target semantic addresses in the actual modern
layout instead of legacy D8/G8 merged cells: drop C-01, alter its actual phase
load and change the summary to an incorrect source formula column. All must
produce the corresponding oracle FAIL after saving/reopening/rebinding bytes.
The old main-sheet /230 formula does not exist in this template; this modern
summary mutation is not claimed as independent voltage/formula verification.
That original broader calculator/source-voltage gate remains mandatory.

Verification: isolated scratch Python; DB role seeding disabled; service tests,
golden live contracts and full MEP file, no deselection:
S/mep-panel-registry-full.xml = 325 passed / 0 failures/errors/skips, 121.39 s.
Six inexpensive transport corruption controls are included. Pinned Ruff 0.15.22
and scoped git diff --check pass. Intermediate red receipts remain historical.

Exact source hashes:

```text
panel_workbook_registry.py 438631f1d77f58321a0ed46ff564e02a101f406a95d5f13ef5d9518293f5371f
schedule_generator.py d03bbebd4d522c89251e2698f9072a626ccab89337e0cffafe49fa29620bc200
electrical_model_proof.py 90269e2b5f6a4ecba94f83237355be00f5a989ce6d85a119f441cf70f6966774
scratch/post_test_oracles/__init__.py e6c28bab51f0bcbcf80283b84306e5536c94f21f85b2439d3213e5d0f3807197
test_phase27g_mep_contract.py f81097c955da37363691810b36a7acb86d4c0c139343d7becdce39a2ff057b36
test_phase27_electrical_models.py 7e3cc8867cbc187db7754e042911aa519864fe23311a096fc7ef84344d823cf3
document_semantic_expectations.py ad2304526dd344dd8aabc76659b869d60db4b4d4c2b883ae150b5f782b0d9d19
```

Artesia self-review: bounded implementation verified locally, not full Phase
acceptance. No native Excel/AutoCAD reprint or deployed UI/download/isolation
in this checkpoint; actual large-panel printed readability and exact physical
scale remain unproven. No Actions/GCS upload or deployment. Original all-sheet
reference parts, native/editability/human gates and economic cloud evidence
remain OPEN. Goal active; affected exact-source exports must be regenerated.
