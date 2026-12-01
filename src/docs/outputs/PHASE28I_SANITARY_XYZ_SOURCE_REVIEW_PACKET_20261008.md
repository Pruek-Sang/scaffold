# Phase 28I Sanitary XYZ Source Preservation And Native Readback

## Task Identity

Date: 2026-10-08 Asia/Bangkok. Worker/reviewer: Artesia self-review.
Status: LOCAL_PARTIAL / CAD_QUALITY_FAIL / FINAL_NEEDS_EVIDENCE.
Full original goal remains ACTIVE.
Workspace: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
Inherited dirty files are preserved. No commit, push, dispatch, deploy or upload
was performed for this slice. Working-file SHA-256 anchors, not committed-SHA
acceptance, are in `scratch/sanitary-xyz-checkpoint-second-20261008.json`.
The first checkpoint is retained; the second additionally executes the original
CAD Quality parser rather than inferring its verdict from native metrics.

Previous source/native work is progress: real coordinate-loss defects were
reproduced and repaired. The intervening LOD sequencing answer was advice, not
implementation or scope expansion. This checkpoint continues existing 28I
source-truth/live-reader requirements; it does not start LOD350 work.

## Authority References

- Approved attachment `C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`.
- Canonical `src/docs/outputs/PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`;
  existing tasks 24/31/35-38 and source consistency obligations remain binding.
- `AGENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`, active
  `.planning/phases/28-engineer-ready-cad-cross-artifact/28-SPEC.md`,
  `28-CONTEXT.md`, `28I-PLAN.md`.
- `src/docs/SECOND_BRAIN_AGENT_OS.md`, BIM Native source-of-truth index,
  `src/docs/50_LLM_WIKI/gpt-reviewer-operating-contract.md`.
- CAD Quality Gate, DXF Test & Verdict Contract v2, DXF Composition Spec v2,
  Document Detail Specification and Generator Implementation Guide.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and
  `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.
- CAD-quality skill and deterministic Graphify document-generation route were
  consulted for routing only, not as runtime evidence.

## Acceptance Contract

| ID | Requirement | Classification |
|---|---|---|
| R1 | Preserve supplied ordered X/Y/Z, including zero and negative elevations; missing Z must not become zero | MUST |
| R2 | Reject malformed, nonfinite, boolean or conflicting coordinate aliases without dropping a bend | MUST |
| R3 | Persist/source-map actual geometry length with an explicit basis; incomplete Z cannot imply installed length | MUST |
| R4 | DrawingSet and existing live cross-artifact reader reject changed coordinates despite valid identity/hash metadata | MUST |
| R5 | Genuine same-source outputs and real AutoCAD roundtrip retain paper scale/readability without extra export per oracle | MUST |
| R6 | Preserve engineering/calculation inputs and existing XY-only behavior; no fabricated heights, new API or auth change | MUST |
| R7 | Full Brief, physical port connectivity, installed takeoff/BOQ, actual DB, deployed UI/isolation and human edits | MUST for full closure; OPEN |
| R8 | LOD350 certification or expanded 3D piping renderer | NON_GOAL of this slice |

## Changed Files

These are slice ownership descriptions, not a claim that all existing diffs in
these files were authored here. Do not stage the inherited worktree wholesale.

| File in `src/backend/app/services/` | Slice reason |
|---|---|
| `generators/sanitary_route_model.py` | Parallel optional elevations, strict coordinate normalization, sourced vertical-span handling and semantic hash |
| `house_source_ledger.py` | Preserve missing coordinates; reject invalid persisted values rather than replace them with origin |
| `generators/mep_dxf_mapper.py` | Map only sourced Z into millimetres, retaining point order and source references |
| `mep_materializer.py` | Persist actual optional elevations and source XYZ centerline vs plan-projection geometry basis |
| `exports.py` | Preserve optional Z for persisted routes/segments, avoiding `float(None)` and fabricated zero |
| `generators/drawing_set_model.py` | Independent source-to-composition ordered XYZ comparison and nonzero sourced vertical spans |
| `cross_artifact_trace.py` | Existing shared live/package reader checks actual ordered coordinates, not just DN/slope/hash |

Existing tests expanded: `test_phase27_sanitary_route_model.py`,
`test_phase28_mep_dxf_mapper.py`, `test_phase27g_mep_contract.py`.
Scratch diagnostics: `probe_sanitary_xyz_export.py` and
`inspect_sanitary_xyz_checkpoint.py`. No frontend, DB schema, calculator,
PDF/XLSX business math, authorization or endpoint contract changed in this slice.

## Evidence Matrix

| ID | Code/test/runtime evidence | Status and limit |
|---|---|---|
| R1 | Metres/mm/tuples/endpoints, persisted PipeRoute vertices/endpoints and PlumbingSegment boundaries; actual exported DrawingSet retains XYZ | LOCAL_PASS; real DB transaction not executed |
| R2 | Eight malformed/conflicting coordinate cases and four invalid persisted-Z cases | LOCAL_PASS |
| R3 | Independent 3-4-5 geometry case; full/partial-Z storage basis | LOCAL_PASS for geometry, NOT installed/procurement/BOQ acceptance |
| R4 | Source-hash DrawingSet corruption; six old-reader false-green controls; four rehashed genuine package-proof controls via public parity entrypoint | LOCAL_PASS; current code reaches existing live consumer, cloud execution still OPEN |
| R5 | One genuine TEST ZIP, paired real SLD/PIPE PDFs and LOAD XLSX; actual AutoCAD A9/E9/P11; native scale/wall/schedule ink readback | LOCAL_NATIVE_PASS for this TEST fixture only |
| R6 | Source calc immutable across generation; XY-only regressions retained; fixture/native ZIP unchanged by controls | LOCAL_PASS in tested scope; not global no-regression certification |
| R7 | No exact committed/deployed SHA for this slice; no full user Brief or physical XYZ port model | NEEDS_EVIDENCE |

## Reproduced Defects And Repair

Before repair the source segment model kept XY but lost actual Z. Mapper
vertices were flattened to zero. Missing persisted X/Y could become origin,
invalid data could disappear, and materialization persisted only projected
length. Source preservation now distinguishes missing, zero, negative and
partial elevations; it never invents floor or mounting heights.

`SanitarySegment.elevations_m` is empty for XY-only data and parallel to the
points for supplied elevations. Only complete sourced XYZ uses XYZ centerline
geometry length. Partial elevations retain supplied values and explicitly
remain `plan_projection_only`. Existing three-decimal storage rounding remains.
Centerline geometry is not installed or procurement length.

The old shared live reader checked route IDs/system/DN/slope/floor/hash but not
coordinates. Six real controls (zero/missing/nonfinite/bool/XY/reordered) were
accepted while source hashes remained valid. The shared reader now compares
ordered X/Y/Z, finite numeric values, count and missing-vs-zero at 1e-6 mm
mapping tolerance, with route/vertex/axis diagnostics. DrawingSet independently
checks against rebuilt source; it does not call the mapper to judge itself.

The floor-aware XY connectivity graph is now described honestly as such. It
still cannot prove physical XYZ port connectivity. Synthesized riser jogs are
schematic; no installed length is inferred from them.

## Verification Log

Cwd for all product commands: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Python: isolated `scratch/tooling/phase28i-checks/Scripts/python.exe` 3.11.9.
Pure pytest uses `SCAFFOLD_SKIP_DB_SEED=1`; standalone probes use
`PYTHONPATH=src/backend`. This is not DB/live proof.

- Initial source red: `sanitary-xyz-red-20261007.xml`, 19 failures; one was an
  incorrect test fixture lookup, not product evidence. After fixing that setup,
  `sanitary-xyz-hash-red-20261007.xml` reproduces actual missing rejection.
- First source green: 19 PASS, then expanded boundary controls 26 PASS.
- Old live-reader red: first receipt misses the new check; second receipt
  proves six corruptions were actually accepted, not merely a naming failure.
- Full source/mapper/materializer/truth/MEP regression: 371 PASS, zero skips,
  526.33 s; `scratch/sanitary-xyz-regression-first-20261008.xml`. This predates
  the final shared coordinate-reader addition and is labelled accordingly.
- Final current route/DrawingSet/truth/MEP + existing real paired-export/mixed
  Brief sentinels: 276 PASS, zero skips, 103.84 s;
  `scratch/sanitary-xyz-final-regression-20261008.xml`. Suites overlap; not 647
  unique tests. Final selected red/green reader controls also pass 11 cases.
- `python scratch/probe_sanitary_xyz_export.py --root
  scratch/acceptance-runs/phase28i-sanitary-xyz-20261008`: exit 0, genuine ZIP
  mandatory truth PASS and delivered explicit TEST coordinates preserved.
- `scratch/probe_current_cad_native.ps1 -PackageZip <same ZIP> -OutputDir
  <root>/native`: exit 0; AutoCAD DXF AUDIT -> DWG -> reopen/AUDIT -> plot,
  A9/E9/P11, 29 pages, zero open/reopen errors.
- `python scratch/inspect_current_cad_native.py --root <root>/native
  --package-zip <same ZIP> --output scratch/sanitary-xyz-native-readback-20261008.json`:
  exit 0, scale/drafting/schedule errors empty. 74 native wall projections on
  10 plan/detail sheets, maximum endpoint error 0.0352538223 mm; 320 native
  schedule ink checks across P-601/P-602/P-602-02.
- `python scratch/probe_sanitary_xyz_export.py --root <same root> --check-paired`:
  exit 0; existing ZIP reused with actual generated SLD/PIPE PDF/LOAD XLSX.
  Public shared parity PASS; zero-Z/missing-Z/XY drift/reordering all FAIL after
  rebuilding the member-byte hash in the manifest. Corruptions stay in memory;
  no extra DXF/native generation and original ZIP/source remain immutable.
- Ruff on 11 product/test/probe files and checkpoint utility PASS;
  scoped `git diff --check` exit 0 (CRLF warnings only).
- Checkpoint collector exit 0: validates matching source/native/paired ZIP
  hashes, executed zero-skip regression receipts and measured owned bytes.
- Original `verify_dxf_zip_quality` on the same retained ZIP: FAIL,
  `ELEV-NORTH/WEST/EAST` each score 78.57. Failed criteria are source status
  `needs_data`, absent `ELEVATION_OPENING` and absent `ELEVATION_ROOF_PROFILE`.
  This TEST fixture has no north/east/west source opening inventory or solved
  roof-face profiles. These are not repaired or waived here. Whether each
  missing opening is a genuine source gap or a blanket applicability error
  requires tracing that view against complete source; never invent windows
  to satisfy a marker. Product floor-plan PDF was not supplied, and its
  cross-artifact check is separately NEEDS_EVIDENCE. Native score 100 does
  not override either outcome. Collector exit 0 means receipt collection
  succeeded, not that the CAD Quality parser passed.

## Visual And Runtime Evidence

Actual native images viewed: `native/p-sanitary-rendered-layouts/layout-02.png`
(P-201) and `layout-08.png` (P-602). Full English callouts and numeric schedule
columns are visible. Source takeoff warning remains visible; no installed
length columns were fabricated. This agent inspection is not human GUI edits
or a complete reference comparison of all 29 sheets.

At P-201 1:50, actual native five-metre bar is 99.9913342 mm vs expected
100 mm, within the existing 0.05 mm vector tolerance. Native wall projections
also validate scale, not just a correctly labelled bar. Schedules are NTS.

The explicit LOCAL TEST `SUPPLY-01` source has plan projection 0.7000000000 m
and XYZ centerline 1.7088492659 m. These are different geometric quantities,
not a promise that PDF/CAD displays approved installed length or BOQ. The
native plan draws the XY projection; preserved XYZ in DrawingSet/source proof
does not turn the 2D package into a physical 3D pipe model.

## Artifacts And Cost Ledger

Root: `scratch/acceptance-runs/phase28i-sanitary-xyz-20261008/`.

| Artifact | SHA-256 |
|---|---|
| `explicit-xyz-TEST_FLR-PLAN-DXF.zip`, 296,309 bytes | `a0188d7edaf8905776004cbf53e34f324920aa2a4c9bf4415fdc8a782ec7b0a6` |
| Actual P-SANITARY member | `c1033c234f2daba4068f5be7a05f818a5548f0182100914776a4c78201003dbb` |
| Actual native P PDF | `f9a1b98355d6faca14854b6897e8356b6c29f65e3af32bd9349b9c9b8b0f9746` |
| Native readback receipt | `e2bc61e17b039f940eb3064b492cf9bf8fded76c4506243b38e1fb9482af690d` |
| `paired/paired-xyz-parity.json` | `554571a68bb53b86dfa1f9a38e886e4f783043d1737f91b39b679799a6741137` |

Measured owned root: 102 files, 9,838,943 bytes, including extracted source,
native DWG/PDF/PNG/logs and paired documents. One DXF/native package generated;
all oracles reuse its hash. Additional checkpoint/JUnit files are local outside
that root. Actions upload 0 bytes; GCS upload 0 bytes; dispatches 0. This is not
a monthly billing measurement or hard-cap guarantee. Existing 200 MiB/run,
retention and $3 target/$4 stop policies remain unchanged.

Do not claim unchanged source-proof bytes against the prior schedule package:
this explicit TEST source intentionally adds real Z, changing semantic hashes.
The prior package remains historical evidence, not rewritten.

## Cloud State And Known Risks

Read-only GitHub inspection on 2026-10-08:

- CI Required `36435624073`, base HEAD `299a94b...`, is completed FAILURE.
  `detect` annotation explicitly says an Actions budget prevented starting.
  No steps executed; this is not a code-test failure or a live process.
- Latest listed CD `35531992011` at `e3b21e88...` is historical completed
  FAILURE (2026-09-20), not this slice. Deploy succeeded, but file-open/E2E/
  visual/final failed and native skipped. File-open annotation explicitly
  reports artifact storage quota. Old pipeline upload cannot prove new GCS
  producers/consumers work.
- These are separate budget and storage conditions. GCS evidence transport
  does not supply Actions compute budget. No current October dispatch or
  billing read proves either restriction has cleared; do not infer a reset.

Endpoint orchestration/auth contracts remain untouched. Current strict
missing-coordinate checks may reject malformed historical data that previously
silently became zero; repair requires its source, not a renderer fallback.
Real persisted XYZ can intentionally change geometry length from the old
plan-only result; downstream engineering acceptance still requires its basis.
No local environmental skip was turned into a PASS.

## CAD Quality Matrix Coverage

The original CAD Quality Gate section 12 rows remain required. This narrow
checkpoint is not a refresh of every original parser/live claim; the old
`scratch/cad-quality-current-state` matrix is historical and not final proof.
All rows below still lack exact-SHA deployed proof for this slice. Owner for
open validation: Artesia/Phase 28I, with human engineer for domain sign-off.

Doc row below refers to `SCAFFOLD_CAD_QUALITY_GATE.md` section 12. Parser code
names are actual checked predicates, not assertions that they cover more than
their implementation. Executed parser proof is in the second checkpoint.
No row has current deployed acceptance. Owner `A` means Artesia/28I validation.

| Requirement | Doc row | Code exists / limit | Parser test/runtime exists | Live/post-deploy | Status | Owner |
|---|---|---|---|---|---|---|
| AC1024 / mm | 1 | `dxf_version`, `dxf_units_mm` | Same ZIP predicates PASS | None current | LOCAL_ONLY | A |
| Canonical layers | 2 | `modelspace_canonical_layers` | Same ZIP predicate PASS | None current | LOCAL_ONLY | A |
| Audit XDATA per floor | 3 | Source XDATA + `dxf_dim_id_xdata`; not every entity audit field | Existing source/truth tests; partial parser proof | None current | PARTIAL_SHALLOW | A |
| Manifest lineage | 4 | `drawing_set_lineage`, source/member hashes | Same ZIP predicates PASS | None current | LOCAL_ONLY | A |
| Building != Run ID | 5 | `building_id_neq_design_run_id` | Same ZIP predicate PASS | None current | LOCAL_ONLY | A |
| Contiguous floors | 6 | Manifest/floor joins exist; no explicit named contiguous-floor receipt in this parser run | TEST two-floor join checked, not full row proof | None current | NEEDS_EVIDENCE | A |
| Viewport == label | 7 | `viewport_scale`, auxiliary scale/fit + native projection | Same ZIP/native PASS | None current | LOCAL_ONLY | A |
| Scale bar matches | 8 | `paperspace_scale_bar` + actual native bar reader | Same ZIP/native PASS | None current | LOCAL_ONLY | A |
| Dimension count >=4 | 9 | Dimensions emitted; no explicit count predicate in inspected receipt | Existing tests do not close every sheet count here | None current | NEEDS_TEST_PROMOTION | A |
| Dimension value tolerance | 10 | Dim source maps/IDs checked; not all numerical measurements | Partial source mapping proof, no complete per-dim readback here | None current | PARTIAL_SHALLOW | A |
| DIMSTYLE locked | 11 | `dimension_styles_resolve` checks existence, not full style lock | Resolution PASS; full lock not proved here | None current | NEEDS_EVIDENCE | A |
| Arrowheads | 12 | Drawing conventions exist; no dedicated inspected arrow receipt | Not independently revalidated here | None current | NEEDS_EVIDENCE | A |
| Layer lineweights | 13 | `canonical_layer_lineweight` | Same ZIP predicate PASS | None current | LOCAL_ONLY | A |
| Title block 10 fields | 14 | `floor_title_block`, auxiliary title predicate | Same ZIP predicates PASS | None current | LOCAL_ONLY | A |
| Source status enum | 15 | `source_status_by_discipline` | Same ZIP predicate PASS; elevation needs_data still not approval | None current | LOCAL_ONLY | A |
| Product PDF/DXF scale | 16 | Cross-artifact verifier exists; native reader is separate | Native scale PASS, product PDF not supplied | None current | PARTIAL_SHALLOW | A |
| Product PDF/DXF dimensions | 17 | Cross-artifact verifier exists | Product PDF/dim-ID join not run here | None current | NEEDS_EVIDENCE | A |
| PDF mojibake | 18 | PDF fonts/parser exist | Paired PDFs generated; full Thai rendering not reviewed here | None current | NEEDS_EVIDENCE | A |
| Combined no stacking | 19 | View isolation/placement implemented in earlier slice | Existing regressions retained; complete combined-mode row not audited here | None current | NEEDS_EVIDENCE | A |
| Fail-closed verdict | 20 | Mandatory DrawingSet/shared parity and original CAD Quality parser | Bad XYZ FAIL; three elevation layouts remain FAIL | None current | LOCAL_ONLY | A |
| A6 section markers | 21 | Existing source section renderer/truth gate | Earlier dedicated evidence, not renewed by this XYZ TEST | None current | NEEDS_EVIDENCE | A |
| A7 roof geometry | 22 | Roof renderer/solver; TEST profiles incomplete | Actual auxiliary north/east/west roof-profile criteria FAIL | None current | FAIL_CONTRACT | A |
| X3 setbacks | 23 | Existing site branch; no complete surveyed fixture here | Not revalidated here | None current | NEEDS_EVIDENCE | A |
| DIMSCALE per layout | 24 | Style resolution is insufficient for this row | Dedicated full layout proof not inspected here | None current | NEEDS_EVIDENCE | A |
| Visual live gate | 25 | Existing Playwright/live gate | No deployed UI execution here | None current | SEPARATE_GATE_NOT_CAD_QUALITY | A |

## Unverified Items And Delivery

Still mandatory OPEN: physical fixture ports/datum/levels/connectivity,
installed/vertical/takeoff lengths and BOQ reconciliation, real DB roundtrip,
full requested Brief inventory and all reference parts, all relevant native
variations, exact committed-SHA cloud/UI/Files/Preview/Download/isolation and
cleanup, human AutoCAD text/block/dimension/fixture edits, actual WIF/CD and
cost-ledger roundtrip. Full-reference score cannot be inferred from generic
drafting 100. No Phase/LOD/engineer approval is claimed.

GLM primary: NOT_RUN (user directed self-review).
GPT secondary: documented self-review, not external PASS.
Opus UX: NOT_RUN; no frontend edits in this slice.
Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE. Keep full goal ACTIVE.
