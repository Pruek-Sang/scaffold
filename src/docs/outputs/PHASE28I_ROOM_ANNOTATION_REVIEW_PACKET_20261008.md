# Phase 28I Room Annotation And Paired Scale Checkpoint

## Task Identity

- Date: 2026-10-08. Worker/self-reviewer: Artesia.
- Existing worktree `D:/Linux_Work/SCAFFOLD_canvas_detail`, branch
  `codex/phase28-engineer-ready-cad`, base HEAD
  `299a94b6693ba2fc1a2620d8b5be5b0708818763` plus inherited dirty files.
- Existing 28I-23/24/25/26/27/36/37 work; not a new phase or LOD350 expansion.
- This goal turn: PROGRESS, including a reproduced variation regression and
  actual independent native failures that change the next work order.
- Delivery verdict: NEEDS_EVIDENCE. Whole-package CAD Quality remains FAIL.
  No bulk staging, commit, deploy, cloud dispatch or evidence upload.

## Authority References

### Complete Sanitary Footprints And Delivered-Byte Coverage - 2026-10-09

PROGRESS; full original goal ACTIVE/NEEDS_EVIDENCE. This supersedes the old
31/33 crop-inventory diagnosis, not the mandatory native/source/Ref/live gates.
Artesia implementation and self-review only; no external provider/subagent.

| Requirement | Evidence | Result |
|---|---|---|
| R6: Crops contain complete source fixtures, not merely their centre | Analytical source-only contour extrema in `cad_truth_gate.py`; actual serialized DXF footprints and visibility; 27 bounded corruption controls | LOCAL_ONLY |
| R7: Every source fixture has a complete overview, enlarged zone when required, and 1:25 detail | Actual fresh package: 9 source fixtures, 31 complete view instances, missing overview/zone/detail IDs empty | LOCAL_ONLY |
| R8: Oversized-room detail must not lose a body crossing an existing crop edge | Existing contract test red-before1 FAIL; 0/90-degree source-envelope cases and actual renderer selections pass; reorder deterministic | LOCAL_ONLY |
| R9: Do not change calculations, source coordinates, scale, or unrelated geometry | Frozen raw source and model proofs byte-identical; fixed A/E/P geometry, RCP and power dimensions unchanged; native A/E scale PASS, P still FAIL | LOCAL_ONLY / P FAIL |
| R10: Strengthened checks also consume delivered live artifacts | Existing `test_live_file_open_artifacts.py:2852` invokes the same truth reader; consumer contracts tested, no current deployed execution | WIRING_ONLY / NEEDS_EVIDENCE |

Changed ownership:

- `cad_truth_gate.py`: independent analytical outer-contour bounds; every actual
  view must match source footprint within the unchanged1mm tolerance and plot
  visibly. Full overview/zone/detail union coverage cannot be satisfied by
  metadata declarations or an anchor in a clipped footprint.
- `cad_package_contract.py`: oversized-room crops now cover conservative rotated
  source envelopes, not anchor-only windows. No invented sizes, source moves,
  scale reduction, or empty tiles; invalid/unfittable envelopes fail explicitly.
- `discipline_dxf_package.py`: a scoped complete-fixture selector shared by plan
  zones and cropped wet-room details prevents partial-body fragments. Routes
  and real architectural context remain separately selected; no generator rewrite.
- Existing `test_phase28i_cad_truth_contracts.py` and mapper tests strengthened;
  cheap edge tests use serialized source geometry, not a new house per control.
- `scratch/probe_frozen_cad_regeneration.py` and `review_sanitary_full_crop.py`
  bind real output, independent native readback, terminal JUnit and mutations.

Verification log (cwd existing `SCAFFOLD_canvas_detail`, terminal exit0 unless red):

- Anchor-only oracle red-before1 FAIL (expected7 vs actual6 in a hand-authored
  source-edge case). Correct expected inclusion comes from complete analytical
  contours; this is not changing expected counts to fit an unexplained output.
- Separate genuine generator red-before1 FAIL: edge-shower centre inside the
  first crop, body outside, and no additional crop. Fixed 0/90-degree tests read
  actual selected native parts and reject partial-body selection.
- Current three-file reader/live-contract/convention regression425 PASS35.82s;
  JUnit records35.69s, zero failures/errors/skips, SHA256
  `8356abdc45b2f0b55c3e5a8b608cc79dfc909b14c352a114b1bfcbf12e439e86`.
- Related actual-product mapper regression82 PASS221.42s; JUnit221.337s,
  zero failures/errors/skips,33 cases deselected by explicit scope. SHA256
  `aef60794b5d1415b32594fbced7cc13da96b6bc48a113bce882d63d0aa59d256`.
  This is not the current full variation/full backend suite. Earlier737 is historical.
- Fresh output once from the exact frozen local source (not Chat/Brief/live):
  source SHA256`966f653126c794b05f294a6074c952fedeab61e77239b10b6f3dcd00608760e9`;
  ZIP SHA256`101b6250b0438f3a4a7ecdf3d95dc4cbd63bc2c75cda89286527150a0d86e217`.
  DrawingSet/model source proofs byte-identical. Generation dates/headers and
  embedded truth results change; do not claim ZIP/DXF/native ink byte-identical.
- Actual AutoCAD open/AUDIT/save DWG/reopen/AUDIT/plot:26 A8/E8/P10 sheets,
  clean native operations. Independent drafting metrics/category scores/verdicts
  unchanged on all26; artifact image keys legitimately differ. Not Ref80 approval.
- Fresh package source truth PASS,31 expected/31 actual fixture views; all9
  fixtures complete in required views. Five actual rehashed ZIP controls remove
  overview/zone/detail groups, shift a detail2mm or hide it. Every control FAILS
  source coverage despite a correct declared member hash; mutated bytes stay
  in memory, no new export/native plot per mutation.
- Native physical scale: A/E PASS; P overall FAIL. P-211 insufficient two-axis
  wall constraints; P-702/P-703 have no real source-wall constraints. Do not
  relabel a room boundary as a verified wall. Unchanged0.05mm/two-axis metrology.
- Worker inspected actual P-701/P-702 native PNGs: recognizable sanitary
  contours/full names now visible, but sparse architectural/pipe context is
  still not the final source-complete/ref-detail baseline. Human editing NOT_RUN.
- Final receipt `scratch/sanitary-full-crop-bound-checkpoint-20261009.json`,
  SHA256`acb9fae3c28e490d865e97697e5b02b11e7df05cb03d73c28e3fa9de98261a6e`,
  402,370bytes. Earlier checkpoint/final-checkpoint receipts retained; their
  drafting-change counts mixed serialized tuple/list forms, corrected here.
  Ruff and scoped git diff --check PASS (CRLF warnings only).

Cost/delivery: one fresh ZIP and26 native pages shared across readers; new
export/native roots10,924,234bytes, excluding receipts/JUnit outside those roots.
Cloud dispatches/Actions uploads/GCS uploaded bytes0; not a monthly bill,
account quota resolution, or permission to skip required proof. No commit/deploy.
Full quality remains FAIL. Full canonical source, every mandatory Ref category,
same-run PDF/XLSX/BOQ/Canvas, deployed UI/isolation/cleanup, variation, native
glyph/model proof and human component editing remain mandatory and OPEN.

### Native Cropped-Wall Metrology - 2026-10-09

PROGRESS, full original goal ACTIVE/NEEDS_EVIDENCE. No new phase/LOD350 work.
The renderer/source data and all44 retained native DXF/DWG/PDF/image/log
bindings are unchanged. This repair changes the independent scale reader,
not delivered CAD geometry and not an authenticated-live acceptance claim.

Acceptance and owner scope:

| Requirement | Evidence | Result |
|---|---|---|
| R1: Read actual visible LINE/straight LWPOLYLINE edges after rectangular viewport crop | `cad_native_scale_proof.py`; hand-calculated PDF controls, actual bound P-212/P-701 pages | LOCAL_ONLY |
| R2: Preserve0.05mm endpoint/length tolerance, fixed projection, translation-only registration and two independent directions | 53 focused reader cases; missing/shifted/scaled/white/parallel/hidden/wrong/nonrectangular clip and curved-edge negatives | LOCAL_ONLY |
| R3: Never turn absent walls into proof | Actual P-211 has two parallel edges; P-702/P-703 zero; all three remain native FAIL | FAIL_SOURCE_CONTEXT |
| R4: Same current reader in local and deployed evidence consumers | `build_cad_rendered_drafting_evidence.py:244`, `assert_live_acceptance_evidence.py:331`; existing golden consumer tests | WIRING_VERIFIED_NOT_DEPLOYED |
| R5: Actual same-run/live/human/reference closure | Not executed; independent source/P inventory and full quality remain red | NEEDS_EVIDENCE |

- Changed files: `src/backend/app/services/generators/cad_native_scale_proof.py`
  (CAD metrology), existing `test_phase28i_cad_truth_contracts.py` (mechanical
  regression), `scratch/review_native_cropped_walls.py` (bound readback).
- Red-before1 FAIL: cropped valid LINE omitted. The repaired reader clips
  source straight edges and independently respects native PDF rectangular
  clipping stacks. It does not treat a curved chord/nonrectangular clip as
  measured geometry. Source IDs/edge indexes remain inspectable.
- Focused53 PASS in4.31s. Current reader/live-contract/drawing-convention
  regression396 PASS in34.68s, no failures/errors/skips. No new house exports.
  JUnit `scratch/native-cropped-wall-regression-20261009.xml`, SHA256
  da5bc56b7697b03e5dff58cb3949745f7a29a9ba80ed514c26516d518b3b4407.
  Earlier737 PASS is historical before this reader change; do not sum suites
  or claim a current full737/761 regression was run.
- Actual retained native26 pages: A/E scale PASS, P overall FAIL. P-212 four
  edges now measured, maximum endpoint error0.03428033mm; P-701 three edges,
  maximum0.03398121mm. P-211/702/703 remain insufficient wall-axis failures.
  All26 drafting results unchanged. Full quality remains FAIL; comparison
  excludes only the new cross-artifact reader timestamp, recorded explicitly.
- Worker inspected actual bound P-212/P-701 PNGs: physical-scale proof does
  not make the sparse room/route context a Ref80 drawing. Large empty regions
  and absent internal source partitions remain visible. This is not human
  editable-component approval or a new visual-delivery PASS.
- Two additional in-memory source-vs-actual-native controls shift a real
  P-212 wall or replace it with a wrong polyline edge. Actual native PDF and
  all paper bars stay unchanged; both yield specific P-212 metrology FAIL.
- Receipt `scratch/native-cropped-wall-checkpoint-20261009.json`, SHA256
  ed0909a29e9be9f16cd62be9a1f4758c7c5a86479f1fe866faff0cde35d7dbe6,
  68,230bytes. Reused existing native artifacts; no export/plot rerun,
  cloud dispatch/Actions/GCS uploads0. Not account-wide billing evidence.
- Next reconcile P source-derived full-fixture crop/union coverage with
  deletion/displacement controls; investigate genuinely absent wall context
  without inventing partitions. Ref80, same-run PDF/XLSX/BOQ/Canvas,
  authenticated live/isolation/cleanup, full variation and human editing OPEN.

### Physical Room Clearance And Source-Preserving Native Audit - 2026-10-09

Historical renderer checkpoint: seven-file regression737 PASS in992.58s,
exit0, no failures/errors/skips. It predates the cropped-wall reader amendment
above; full goal remains ACTIVE/NEEDS_EVIDENCE.

- Existing four SLD scenarios now inspect actual E room readable bounds and
  wall ink. Red-before:1 FAIL in16.52s, E-201 room-wall violations3
  (12.2m2, Kitchen, Bedroom3). JUnit room-paper-clearance-red-20261009.xml,
  SHA25625f25e721e5d08e1fa77b6f0bbea44695305dcac9a05cf34a257cc8b78eaafab.
- Renderer room-fit candidates, overflow score and RCP measured wrapping now
  use a scale-aware physical margin; E room placement includes actual A-WALL
  segments. Font sizes and source geometry/calculations stay unchanged.
- Same four scenarios PASS in135.01s, including two actual delivered-ink
  controls:0.5mm room inset and name moved onto actual wall. No new house or
  export per control. Source reader rejects bad inset; independent drafting
  reader rejects wall overlap. JUnit room-paper-clearance-sld-controls-20261009.xml,
  SHA25654b75ae811f6bf62069c3e4fb409302ad7326c2f5cbe88803b1c97cdf1c1ac2c.
- Fresh default/3P/no-solar product ZIP, SHA256
  15d2c3e3e752fd9fd859685090ee6675dcf72132b1faa4abc104912fae3d4c8e:
  native clean open/AUDIT/DWG/reopen/AUDIT/plot26 A8/E8/P10 pages. All26
  independent native drafting sheets PASS; this is NOT Ref80/source/live PASS.
- E-201 wall violations3 ->0. E-101 Kitchen minimum internal glyph inset
  0.82549 ->1.03333mm. Both E-101/E-201 native drafting PASS. Worker inspected
  actual A-201/E-101/E-201 images; human GUI editing/signoff NOT_RUN.
- Raw source JSON byte-identical, SHA256
  966f653126c794b05f294a6074c952fedeab61e77239b10b6f3dcd00608760e9.
  Actual28 RCP parts,16 dimension endpoint pairs,24 power device transforms
  and fixed wall/opening/fixture/route primitives A86/E58/P327 unchanged.
  Titleblock date changes2026-10-08 ->2026-10-09; all page raster statistics
  differ slightly, not a claim that every other page is byte-identical.
  A-201/E-201 editable counts change by one from annotation reflow/grid gapping.
- A/E native scale PASS. E-1015m bar at1:150 measures33.316332mm vs33.333333;
  E-201 at1:100 measures49.995667mm vs50; existing0.05mm tolerance preserved.
  This does not waive the final preferred-scale/enlarged-detail coverage gate.
- Independently bound final renderer/code/JUnit/native/fixed-source receipt:
  scratch/room-paper-clearance-final-checkpoint-20261009.json,
  SHA256afde9c71f159351e90fa43d1e7fb4ec88bfff7950ad8a7f07f7495386bc177f8.
  Existing before/after roots21,818,523 logicalbytes overlap previous ledgers;
  Actions/GCS uploads/cloud dispatches0, no deploy. Not an account/monthly bill.

Remaining hard failures and next work:

1. P coordinate inventory still FAIL31/33 (anchor-only oracle vs full-footprint
   renderer). Do not discard deletion/position checks; reconcile source-derived
   rotated footprints and prove overview/zone/detail complete union coverage.
2. P native wall-axis proof still FAIL211/212/701/702/703. Fresh read-only DXF
   crop diagnostic751b6b2bcc717f1bd0b8f8f76d19a9b17b1e0c2a17e366423ac0c3e4fbbb52fa,
   scratch/room-paper-clearance-sanitary-rca-20261009.json:211 has only one
   direction even after clipping;212/701 have two clipped directions omitted
   by current reader;702/703 have no visible actual walls. This diagnostic is
   NOT native PDF metrology or PASS. Existing _input_from_spec wall_specs
   explicitly supplies only four exterior walls, no internal partitions.
   Keep source-gap distinct from reader clipping defect; room boundary lines
   cannot be relabelled as verified physical walls to satisfy the gate.
3. Whole CAD Quality remains FAIL for source/Ref auxiliary deficits. Complete
   source/model/canonical Brief, authenticated same-run PDF/XLSX/BOQ/Canvas,
   exact-SHA live/isolation/cleanup, full variations and human gates OPEN.
   No LOD350 implementation, weakened checks or external-provider reviews.

### RCP Landing Reservation And Default-Case Audit - 2026-10-09

Newest checkpoint: PROGRESS, not full acceptance. The preceding102/1 regression
is reproduced and its generation blocker repaired; the current broader suite
completed:737 PASS in1244.64s, exit0, no failures/errors/skips. This is the
landing-reservation checkpoint before the subsequent room-clearance repair.
JUnit scratch/rcp-landing-current-regression-20261008.xml SHA256
e51e21ddac941f109a023cb416cc6ea65d932ba071a04c33d291d1ac9d4c9b67.

Acceptance and actual change:

- A prior RCP leader occupied the mandatory4mm horizontal landing of a later
  room label. The anchor and text themselves were clear. Read-only traceback
  evidence scratch/rcp-room-route-red-20261008.json, SHA256
  ade79a13b8d9f92496c2a2ecd527aa34a7585232dcb1347204f214d5266534ac.
- discipline_dxf_package.py now reserves every pending RCP landing before
  routing earlier leaders. It does not move source geometry/devices or relax
  collision/landing checks. No Brief/calculator/PDF/XLSX/BOQ change.
- Existing four-case SLD test now reads actual RCP intersections, shared
  trunks and device annotation errors from the same delivered electrical DXF;
  no additional house/export per assertion. Focused4 PASS,89.58s, exit0,
  scratch/rcp-landing-reservation-sld-v2-20261008.xml, SHA256
  2a3a0861b3f1a91a151c6a7e19320385694949801fc2fa1411bf81838f69876e.
  Earlier KeyError in the new test's manifest lookup is retained separately
  as a test-authoring failure, not product evidence; final assertion reuses
  the existing discipline_document rather than parsing a duplicate export.

Independent native/source evidence:

- Fresh east case25 A8/E8/P9 pages, and exact existing default-orientation,
  3P/no-solar SLD fixture26 A8/E8/P10 pages: complete clean native
  open/AUDIT/save/reopen/AUDIT/plot. These are actual DXF outputs from the
  product generator, not authenticated Chat/Brief/live or human approval.
- East source JSON byte-identical to the prior power baseline, SHA256
  295812dafa12eec12df10bd0c9af8a6b3b35fe828f703bb7740a06a3e976e701;
 28 RCP source parts,16 dimension endpoint pairs,24 power device transforms
  unchanged. Only E-101 drafting metrics change; other24 remain unchanged.
  East E-101 crossing1/trunk1/device-annotation-errors4 ->0; default E-101
  also has0 crossing/trunk/device-annotation errors.
- Primary independently bound native receipt
  scratch/rcp-landing-final-checkpoint-20261009.json, SHA256
  d668c70069e20107e1dc1efce2f607e87e4b190984af6f40f4e3dbc3a3e772c8.
  It binds focused4, retained red103 and terminal737-case regression.
  All51 new native pages and their exact ZIP/DXF/DWG/PDF/PNG/log hashes are
  checked; local A/E scale PASS for the east case, P scale still FAIL.

Newly exposed independent hard failures must remain red:

1. Default E-101 Kitchen name and CLG VERIFY have only0.8254888586mm paper
   inset, below the existing1mm requirement. Actual handles183/185. Renderer
   wrapping/fit uses fixed120mm model inset, which does not preserve plotted
   clearance at1:150. Fix physical margins/wrapping; do not shrink the font.
2. Default E-201 drafting FAIL despite aggregate80: readability0, three
   wall-clearance violations (12.2m2, Kitchen, Bedroom3). Other metrics are not
   permission to average away this hard failure. Audit the shared room-fit
   margins against actual wall ink, not only the source room rectangle.
3. Default P coordinate inventory expects33 views but finds31. The two
   unmatched pairs are kitchen_sink-01 in P-211 and shower-04 in P-212.
   Their anchors lie inside those crops but their full source footprints do
   not. Both fixtures remain in P-201, the adjacent complete zone and their
   respective details, with unchanged source anchors within1mm. Renderer
   _sanitary_plan_zone_source requires the full fixture bounds inside crop;
   the coordinate oracle currently uses anchor-only inclusion. Reconcile the
   explicit contract and independently test full coverage/deletion/position
   controls; do not silently delete required fixture checks to obtain PASS.
4. Missing source/Ref detail and P native wall-axis/clipped-vector evidence
   remain FAIL. Same-run real-DB/PDF/XLSX/BOQ/Canvas, live and human gates OPEN.

Read-only defect receipt scratch/rcp-default-truth-defects-20261009.json records
the exact source footprints, crop bounds, room glyph bounds and alternate
fixture-sheet anchors. Default ZIP SHA256
714e613a1b0df11cbdc7254ace0145aa4d1927ce58283e00b6a37910af313ec2.
East ZIP SHA256
f8bf9998cc2288c6b7d338cba2adfc4a782df52efa20f57ab3abfa2020de66dd.

Owned before/east/default roots32,964,421 logical bytes overlap earlier ledgers;
not an additive account-wide/monthly bill. Cloud dispatches, Actions uploads
and GCS uploads0. No deploy/new phase/LOD350, no external-provider reviews.
Full goal ACTIVE/NEEDS_EVIDENCE; actual known CAD hard failures stay FAIL.

### RCP Leader Checkpoint - Current Regression FAIL - 2026-10-08

This is the newest checkpoint; earlier737 PASS applies to the preceding power
repair, not the current RCP implementation. Full acceptance NEEDS_EVIDENCE.

- Strengthened existing four-house test reproduced an E-101 crossing before
  repair:1 FAIL,41.82s. Current focused matrix/rotation/dense tests:4 PASS,
  295.21s. Existing tests were expanded, not a new export per mutation.
- RCP paper leaders now avoid previously routed/internal leaders and other
  device bounds, preserve source anchors, and require4mm horizontal landings.
  Existing independent delivered-DXF reader rejects short landings and actual
  symbol crossings. No calculator/Brief/Spec/PDF/XLSX/BOQ change.
- Broader current regression **FAIL**:102 PASS/1 FAIL,590.00s, exit1,
  --maxfail=1. Remaining tests did not run. Existing
  test_dxf_sld_uses_the_same_topology_symbols_and_connections
  [none-expected_solar_types0-False] raises CAD_TEXT_LAYOUT_OVERFLOW on E-101
  source51000000-0000-0000-0000-000000000007: no clear leader path.
  Do not turn this into PASS or assume a source-gap without investigation.
- Terminal JUnit scratch/rcp-leader-current-regression-20261008.xml,
  SHA2566a1893bdf840793cc53835cbbf650236246e1e07583c45bd89a81cf8614c352e.
- Separate east native case: fresh complete25 A8/E8/P9 pages, clean
  open/AUDIT/save/reopen/AUDIT/plot; E-101 crossing1/trunk1/device-annotation
  errors4 ->0. Only E-101 drafting metrics changed; other24 unchanged.
  All28 RCP parts,16 dimension endpoint pairs and24 power device transforms
  unchanged. Full source hashes differ: only calculator runtime0 ->15ms.
  Native A/E scale PASS, P scale FAIL. Full native source/Ref quality FAIL.
- Preliminary case receipt scratch/rcp-leader-preliminary-native-checkpoint-20261008.json,
  SHA256eee09bfec1d0e3ba042c4f11d12d4c1a7f7f0865a3b466821c051bf855ddb971.
  It binds local case evidence, NOT a passing full regression/live acceptance.
  Before/after owned roots22,054,342 logical bytes overlap previous ledgers;
  not an additive monthly bill. Actions/GCS uploads and cloud dispatches0.

Next: reproduce the failed existing fixture and fix source-preserving routing
without weakening collision/landing assertions; rerun the affected controls
then the same scoped regression. P/source/Ref/same-run/live/human gates remain.
User sequencing recommendation: close28I to its existing contract first;
plan LOD350 separately, no implementation or expanded acceptance in this turn.

### Power Room-Symbol Clearance Amendment - 2026-10-08

This amendment supersedes only the open power room-symbol gap in the older
power-dimension amendment. It does not close all E-201 visual/reference checks,
the full phase or any authenticated live/human requirement.

Acceptance contract for this repair:

- R-P1 MUST: full source room name/area occurs once per power view, measured at
  >=3.5/2.5 paper mm, internally clear or on a reserved source-edge callout.
- R-P2 MUST: actual device bounds are obstacles; source device transforms,
  circuit values, measured dimension endpoints and full source remain unchanged.
- R-P3 MUST: independent readers reject real changed name/area/hidden/overlap
  ink with metadata retained and the actual DXF member rehashed. No new export
  per mutation; reuse the existing four-house source/orientation matrix.
- R-P4 MUST: preserve all unrelated native sheet metrics, exact scale and all
  existing full-phase hard failures; local results are not deployed proof.

Changed ownership remains CAD presentation and existing independent gates:
`discipline_dxf_package.py`, `cad_package_contract.py`, `cad_truth_gate.py`,
`cad_rendered_drafting_gate.py`, existing `test_phase28_mep_dxf_mapper.py`.
The shared room-label helper now protects power INSERT bounds and measured
full names, excluding only movable circuit text which is subsequently placed
against the room ink. Power context reuses architecture room callouts and
`ARCH_ROOM_CALLOUT` source markers, not a parallel generation API. E-2xx
reserves45mm annotation rails before viewport fitting. No device move or
calculator/Brief/Spec/PDF/XLSX/BOQ business logic change.

Existing rendered hard-fail fixture inventory now includes power device INSERTs.
The existing delivered truth reader verifies five power-room checks per floor:
source name/area inventory, outlines, source-edge leader targets, actual plotted
bounds and symbol clearance. It uses actual 2D overlap (zero-Z glyphs cannot be
accepted on a 3D volume-intersection test). Existing live file-open calls that
same reader at2852/5896/6452; this is verified wiring, not a cloud execution.

Evidence and verification:

- Red before repair: strengthened existing matrix FAIL on E-201 Bedroom1,
  Kitchen and Bathroom1. `scratch/power-symbol-clearance-red-20261008.xml`:
  1FAIL/2PASS,12.23s, exit1. Intermediate fit failures are retained; no assertion
  or minimum text height was reduced to make them green.
- First scoped four-house/source-orientation matrix plus unit controls:
  `scratch/power-symbol-clearance-rails-20261008.xml`,5PASS,79.96s, exit0.
  This precedes the later rehashed delivered-ink mutation additions.
- Final current seven-file regression: **737 PASS**,990.02s, exit0, zero
  failures/errors/skips. `scratch/power-symbol-current-regression-20261008.xml`,
  SHA256`ca3f3b8fb9b3294237572a06b7ae9ef763bf4217c664e5ddbe033fe54afc2591`.
  Includes16 rehashed delivered-ink name/area/hidden/overlap controls across the
  existing four scenarios, reusing each export rather than generating per
  mutation. Earlier735 is historical, not proof for this newer implementation.
- Fresh actual east ZIP `scratch/power-symbol-east-after-20261008/package.zip`,
 310,204bytes, SHA256
  `d08cede280f4d40529c7fed03d8eec4bc448d93848adf3a5946714daa6d88258`.
  Full source JSON is byte-identical to the previous power-dimension output,
  SHA256`295812dafa12eec12df10bd0c9af8a6b3b35fe828f703bb7740a06a3e976e701`.
- Fresh native root `scratch/acceptance-runs/power-symbol-east-native-20261008`:
  complete25 A8/E8/P9 pages, clean open/AUDIT/save/reopen/AUDIT/plot, all hashes
  checked. Independent8 before room-symbol overlap pairs ->0 after. All16
  dimension endpoint pairs and24 device transforms unchanged. Only E-201
  drafting metrics changed; other24 sheets remain identical under current reader.
- E-201 native image inspected by worker:
  `e-electrical-rendered-layouts/layout-3.png`, SHA256
  `88b8a1b75d1e146ae89ac8272c3d4287dd5332132d7a402d5f4389c44eba6937`.
  Bathroom1/2 names/areas now appear on distinct readable outer rails;
  Kitchen/Bedroom names clear actual power symbols. Worker inspection is not
  human native editing/sign-off or mandatory Ref80 approval.
- Final current independently bound receipt:
  `scratch/power-symbol-final-checkpoint-20261008.json`, SHA256
  `7bfd3a351fb7d5034a6c10b133bfcdc84e52377ba164a49c512a0b7e34d15ba0`.
  Binds current code, terminal JUnit, exact ZIP/native members and remaining
  hard failures. Earlier preliminary receipt remains immutable history.
  Owned before/after roots22,035,419 logical bytes overlap older ledgers; not
  an additive account-wide/monthly bill. Cloud dispatches/uploads remain0.
- E-201 native5m at1:75 measures66.653834mm (expected66.666667mm).
  Ten native wall measurements have maximum endpoint paper error0.042906mm,
  below the unchanged0.05mm tolerance. Native A/E scale PASS is local proof;
  P scale FAIL remains a full-phase blocker, not an accepted exception.

Full native quality/drafting remains FAIL: E-101 crossing/shared trunk;
E-SLD/RCP/section/facade source-detail deficiencies; P-211/701/702/703 native
wall-axis proof. A/E native scale passes this variation, P does not. All
mandatory Ref detail, authenticated same-run cross-artifact/UI/Files/download,
isolation/cleanup, real DB, cloud budget/WIF and human editing gates remain OPEN.
No commit/deploy, no external reviewers/providers. Delivery NEEDS_EVIDENCE.

### Power-Plan Dimension Amendment - 2026-10-08

This amendment is newer than the733-case room-routing checkpoint below. That
earlier receipt remains immutable point-in-time evidence, not final proof for
the later power-label implementation or strengthened power variation assertion.

Acceptance: retain every source device transform/circuit value/dimension
endpoint; clear actual numeric DIMENSION ink and power circuit text; retain
all unrelated native sheet metrics; do not substitute a text-only PASS for
room-symbol/readability/reference/live/human acceptance.

- `_reflow_sheet_annotations` now reuses the existing measured room-dimension
  band placement for `power_plan`, not only `floor_plan`.
- `_reflow_power_annotations` now includes virtual DIMENSION numeric text,
  fixed room/grid text and actual device symbol bounds in its placement score.
- Existing variation test now asserts actual power-plan text collision count
  and plotted minimum height across its four source/orientation scenarios.
  Two focused parameter cases also preserve source transforms/endpoints/XDATA
  while checking actual horizontal/vertical dimension ink clearance.
- Red before repair: scenario1 E-201 C-02 vs3800, actual overlap0.13;
  `scratch/power-dimension-variation-red-20261008.xml`, exit1,1FAIL.
- Focused tests: five unit cases PASS in2.99s; existing four-scenario matrix
  PASS in75.80s. Final current seven-file regression **735 PASS**,875.99s,
  exit0, zero failures/errors/skips:
  `scratch/power-dimension-current-regression-20261008.xml`, SHA256
  `8ef6b00728ab469d9c9455af04710a3f65de1e1f2bd3d80661f23b5595806a84`.
  Earlier733/unit/matrix suites overlap; never add their counts as unique tests.
- Fresh actual east variation ZIP SHA256
  `e62207a066bd3d39ccbda62148afbe0ac56f5245b7c68a3bd27dea018ae27738`,
  `scratch/power-dimension-east-after-20261008/package.zip`,309,382bytes.
  Native all25 A8/E8/P9 pages complete, clean AUDIT/save/reopen/plot;
  `scratch/acceptance-runs/power-dimension-east-native-20261008`.
- Actual source inputs differ only at `/calc_results/duration_ms` (14 ->0);
  source JSON hashes therefore differ and are NOT claimed byte-identical.
  All engineering/geometry data otherwise equal;16 measured dimension endpoint
  pairs and24 source device transforms are independently unchanged.
- Native E-201 text collisions3 ->0; all other24 sheets' drafting metrics
  unchanged. Existing native scale still A/E PASS, P FAIL. Complete drafting
  remains FAIL on E-101; full source quality still FAIL.
- Worker inspected E-201 native PNG SHA256
  `0fed83d66c0a56df89e8e8f55f8ba164a1bcc4892cba9b410bfc09563529b9d3`.
  **Visual readability still FAIL**: source power symbols touch/intersect room
  names in Bathroom1/2 and Bedroom2 and the Kitchen area label. Independent
  delivered-DXF bounds diagnostic confirms8 label/device overlap pairs with
  exact source IDs. Current room-fixture overlap inventory
  checks P-FIXT and schematic A-FIXT, not power device INSERTs. This is a
  confirmed reader/renderer gap, not user human acceptance or a waived defect.
  Next extend independent electrical symbol/text collision proof and make
  room labels avoid actual power device bounds without moving devices.
- Preliminary native receipt is retained separately:
  `scratch/power-dimension-preliminary-native-checkpoint-20261008.json`,
  SHA256`e9ae5279f39362f4dd3cdf8f80d1c571c31dbc5e2cf668182b8553177789feda`.
  It predates the explicit worker visual FAIL amendment in the binding script;
  its E-201 generic PASS is text-metric-only, not complete readability proof.
- Final current code/JUnit/native/source/remaining-failure receipt:
  `scratch/power-dimension-final-checkpoint-20261008.json`, SHA256
  `4cf44947bcb768aa854cf2925179455708fe8bf687566e5bc18efb77f90ee918`.
  It includes the explicit visual FAIL and independently reproduced8-pair
  diagnostic. Complete native metrics still FAIL. Four retained before/after
  export/native roots total21,962,282 logical bytes, including before evidence
  already counted in the older ledger; do not add the two ledger totals as
  disjoint storage. No account-wide/monthly billing claim.
- No cloud dispatch/upload/deploy. GLM/Opus not invoked; GPT worker self-review
  is not independent reviewer PASS. Full28I remains ACTIVE/NEEDS_EVIDENCE.

The authority and earlier room-routing checkpoint sections below are retained
without relabeling their older source/code bindings as the new power repair.

`AGENTS.md`; `.planning/ROADMAP.md`, `STATE.md`, phase28 `28-SPEC.md`,
`28-CONTEXT.md`, `28I-PLAN.md`; approved attachment
`C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`;
canonical `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`;
`SECOND_BRAIN_AGENT_OS.md`; `50_LLM_WIKI/gpt-reviewer-operating-contract.md`;
`testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, `SCAFFOLD_CAD_QUALITY_GATE.md`,
`SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md`;
`governance/REVIEW_PACKET_CONTRACT.md`;
`BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`;
canonical `scaffold-cad-quality-gate` skill.

Current code and bound outputs, not historical graph/status summaries, are
authority for this checkpoint. Prior stair-section work is retained separately
in `PHASE28I_STAIR_SECTION_REVIEW_PACKET_20261008.md`; its point-in-time code
hashes are not current room-renderer acceptance.

## Acceptance Contract

1. R1 MUST: model coordinates stay 1:1 millimetres; common source scale decision
   includes actual annotation/grid/dimension reservations. Measure actual
   product PDF and CAD, not only a printed scale label.
2. R2 MUST: every source room has exactly one full English name and area;
   minimum plotted name 3.5 mm, area 2.5 mm, measured wrapping/clearance. Move
   an unfit pair to a reserved rail instead of shrinking or abbreviating it.
3. R3 MUST: source polygon edge -> transformed anchor/dot -> readable label;
   no room text on a door swing, fixture-crossing leader, ambiguous trunk,
   label collision or crossed leader. Source geometry/calculations unchanged.
4. R4 MUST: independent exported-entity readers reject actual corrupted ink
   after member hash recomputation. Use existing live consumers, not a parallel
   acceptance route or the placement algorithm as its own oracle.
5. R5 MUST: preserve variations and existing RCP/sanitary behavior; an input
   that used to export must not silently lose a room when annotation is dense.
6. R6 MUST: bind actual AutoCAD DXF/AUDIT/DWG/reopen/plot/PDF/PNG bytes; separate
   physical scale, source truth, drafting metrics and reference-detail verdicts.
7. R7 MUST for full goal: all mandatory A/E/P/S applicable sheets/categories,
   authenticated Brief/spec/run/DB/Canvas/product PDF/XLSX/BOQ, exact-SHA live
   Files/Download, isolation/cleanup and human editing/sign-off evidence.
8. R8 MUST: economical evidence with honest byte/cost scope. No green result
   from omitted mandatory proof, unavailable infrastructure or a budget skip.
9. NON_GOAL: construction approval, LOD350 implementation, invented source
   openings/roof/slab values or treating a local test house as real Brief proof.

## Changed Files

Paths below are under `src/backend/app/services/generators/` unless qualified.

| File / owner | Change and reason |
|---|---|
| `drawing_conventions.py` | Common raw-source scale selection includes grid, dimension and text bands |
| `dxf_generator.py` | Three existing legacy floor modes consume that scale; keep strict rendered bounds validation |
| `floor_plan_pdf_generator.py` | Same source scale choice; no business calculation changes |
| `drawing_set_model.py` | Dictionary legacy-floor source-map fallback uses its actual floor key |
| `cad_package_contract.py` | Architecture overview reserves side annotation rails before viewport fit |
| `discipline_dxf_package.py` | Full measured names/areas; room/door/furniture clearance; source-edge rail anchors; dimension numeric-ink relocation; distinct obstacle-aware leaders |
| `sanitary_annotation_layout.py` | Opt-in room labels follow own anchor Y; default sanitary/RCP allocation unchanged |
| `orthogonal_annotation_route.py` | Pure bounded paper-space A* fallback when the simple dogleg cannot route; no DB/Brief/engineering inference |
| `cad_truth_gate.py` | Actual names/areas/outlines/anchor/dot/landing/visibility/font bounds and door/fixture obstacles; architecture joins existing shared file-open reader |
| `cad_rendered_drafting_gate.py` | Actual door-text and fixture-leader overlap hard-fail; architecture rail labels and leaders included in collision checks |
| Existing MEP/DrawingSet/convention/pure-layout tests | Real package, source invariants, cardinal cases and mutations; reuse exports, retain cheap regression sentinels |
| `scratch/probe_paired_scale_bands.py`, `probe_room_leader_variation.py` | Actual product generators on explicitly local existing source programs |
| `scratch/review_paired_scale_room_annotations.py` | Current code/file/native/JUnit hashes, unchanged dimension endpoints, retained bad-package controls and scoped local byte ledger |
| `scratch/inspect_room_variation_failures.py` | Read-only actual E collision handles/source IDs and P clipped-wall inventory; no verdict replacement |

No endpoint, authorization, database schema, calculator formula, load, pipe
diameter/slope, BOQ quantity or engineering inventory was changed by this repair.
Large inherited diffs contain other phase work; do not attribute the entire
branch diff to this checkpoint or stage it wholesale.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Actual paired program PDF/legacy + discipline DXF; native vectors | A-201 1:75, A-202 1:50; 128 actual wall projections | PASS | Local scenario only; no same authenticated run |
| R2 | MUST | Source-derived full name/area and immutable input | Cardinal reader/mutation cases; actual A-201/A-202 native images | PASS | Full mandatory matrix/human native glyph review open |
| R3 | MUST | Door/furniture obstacles and actual source-edge leader readback | Bad earlier native bytes now fail; final local architecture routes clear | PASS | E-101/E-201 variation still fail, not covered by an A-only pass |
| R4 | MUST | Existing file-open/native drafting consumers | Seventeen actual rehashed mutations per cardinal room-program case | PASS | Code wiring is not a deployed execution |
| R5 | MUST | Existing variation and oversized cases | Final seven-file regression 733 PASS, no failures/errors/skips | PASS | Scoped local regression only; prior broader fixture failures remain open |
| R6 | MUST | Final program 5 pages + actual east variation 25 pages | Clean AUDIT/save/reopen; architecture scale/drafting passes | FAIL | Variation electrical drafting and P detail scale inventory failures remain |
| R7 | MUST | Original full plan unchanged | No authenticated current live/human acceptance | NEEDS_EVIDENCE | Full original scope remains mandatory |
| R8 | MUST | Local byte/hash ledger, zero cloud writes | Checkpoint receipt | NEEDS_EVIDENCE | Account-wide actual costs/quota/WIF/deployed budget proof not established |

PASS rows above apply only to the explicitly local acceptance surface described
in the evidence column. They do not waive R7 or make the review packet PASS.

## Verification Log

All commands use the existing worktree. Tests use
`SCAFFOLD_SKIP_DB_SEED=1` and `scratch/tooling/phase28i-checks/Scripts/python.exe`.

- Prior seven-file run stopped with **1 FAIL / 106 PASS**, exit 1:
  `room-annotation-final-source-reader-regression-20261008.xml`.
  Actual house-variation A-201 Bedroom 3 had no clear leader path.
- Failure coordinates retained in `scratch/room-leader-route-red-20261008.json`;
  12 actual edge-anchor candidates, 82 obstacles, source rotation 90 degrees.
- Pure routing first **1 FAIL / 7 PASS**: the new test's horizontal barrier was
  below a valid detour, so it did not disconnect the graph. Corrected the test
  geometry to a full-height vertical previous leader; no assertion weakened.
  Final pure file **8 PASS**, exit 0, `room-leader-routing-pure-fixed-20261008.xml`.
- A first integration patch was inserted at the wrong similarly named branch;
  Ruff and rotated test caught undefined names immediately. Corrected the
  insertion; retained `room-leader-routing-variations-20261008.xml`.
- Requiring the fallback to approach the old narrow corridor reproduced the
  real route failure again (1 FAIL / 9 PASS). The reserved rail itself is now
  usable, with a separate horizontal landing at the label. Retained
  `room-leader-routing-variations-fixed-20261008.xml`.
- Existing four-scenario variation test then **1 PASS**, 54.86 seconds, exit 0:
  `room-leader-routing-matrix-final-20261008.xml`. This predates the final added
  matrix-reader assertions; the final broad suite must cover those assertions.
- Final seven-file regression: **733 PASS**, 946.09 seconds, exit 0, no
  failures/errors/skips: `scratch/room-annotation-routing-current-regression-20261008.xml`.
  Includes the strengthened four-scenario actual source-reader assertions.
- Native helper completed program A five pages, and east variation A8/E8/P9,
  all open/reopen AUDIT counters zero. Independent readback has actual FAILs.
- Scoped Ruff and `git diff --check` passed. CRLF notices are not test errors.

Intermediate suites overlap; never add their counts as unique test coverage.
No real PostgreSQL acceptance or cloud test was run in this checkpoint.

Final current-code/JUnit/native readback receipt:
`scratch/room-annotation-routing-current-checkpoint-20261008.json`, SHA256
`ea8653bef87e5b5194568e4e36b6351435f4ff3b4a99d2ff581dd374945a1982`.
Before/after source SHA is identical and all26 source DIMENSION endpoint pairs
and IDs are unchanged. Retained visibly bad outputs are rejected by the current
independent readers. This receipt explicitly retains the E/P variation FAILs.

## Visual And Runtime Evidence

### Paired Program

`scratch/paired-scale-room-routing-final-20261008/package.zip`, 150,810 bytes:
`b4ab657b9825612ceeb545f06a95dcbf133f23790ae6b4531124f1b255983494`.
Source input SHA256:
`252b36718160b9590eff3e09b448cb821431d0bb1ca13f610725c436abff2957`.
Actual product floor PDF SHA256:
`6113882bf59fd7c1c10ced1893a0d5d60e7a85b67838cc0e54d94c76e65c16ed`.

Native root: `scratch/acceptance-runs/paired-scale-room-routing-native-20261008`.
All five actual PNG pages inspected: A-000/A-201/A-202/A-401/A-601.
Generic drafting/scale diagnostics PASS, **overall CAD Quality FAIL** on four
source-incomplete facades. A generic 100 drafting score is not Ref detail 100%.

| Sheet | Actual scale | 5m expected paper mm | Native measured paper mm |
|---|---|---|---|
| A-201 | 1:75 | 66.666667 | 66.653834 |
| A-202 | 1:50 | 100.000000 | 99.991334 |
| A-401 | 1:100 | 50.000000 | 49.995667 |

128 source wall projection checks: max endpoint error 0.038485 paper mm,
under the 0.05 mm native vector tolerance. Paper bars alone are not building
scale proof. Actual product PDF/legacy DXF scale parity passes for both floors.

Earlier native packages `paired-scale-architecture-rails-final-20261008` and
`paired-scale-room-opening-final-20261008` remain immutable. Current readers
reject respectively text on door swings and Bedroom 1 leader crossing a basin.
Their earlier generic PASS readbacks are historical false-green diagnostics,
not current acceptance.

### East Variation

`scratch/room-leader-variation-east-final-20261008/package.zip`, 305,958 bytes:
`d029fb0554c8e929ec13c229c63e88835414f074eeebcb50c254ed28ec45fb58`.
Existing test source is one floor, three bedrooms, two bathrooms, one phase,
Solar-ready, wet-core-left, east. It is not authenticated Chat/Brief output.
Native root: `scratch/acceptance-runs/room-leader-variation-east-native-20261008`.
Changed A-201 actual PNG inspected; source room names/areas and source-edge
callouts remain visible, no architecture leader collision. Missing source
doors remain a visible gap, not a renderer-invented complete house.

Actual complete 25-page native diagnostic is **FAIL**, not architecture-only
success promoted to the package:

- E-101: one crossed leader and one shared/overlapping trunk (5924 model mm).
- E-201: three text collisions: `B <> 3400`, `C-05 <> 3700`, `C-06 <> 2400`.
- P-211/P-701/P-702/P-703: independent wall-axis inventory insufficient for
  native building-scale proof. All bars pass, which does NOT override these.
- Overall source quality also fails E-SLD/RCP-F1/SECTION-A-A/four elevations.

These are newly exposed current-output failures; no same-source old native
baseline exists here to classify them as confirmed newly introduced regressions.
Required next work is source/renderer/reader RCA, not lowering the metrology bar.

Read-only RCA on the retained package, without new exports or native runs:
`scratch/room-variation-electrical-sanitary-rca-20261008.json`, SHA256
`d481a127d8d2f62fb041651b8714f0765f0aff2b1ad9df0cc137355da5f4af39`.
It records actual DXF handles/source IDs and projected endpoints; it is not a
replacement acceptance oracle. Native E-101/E-201/E-601 images were inspected.

- E-201 actual collisions: grid `B` handle215 vs room-7-width dimension27E;
  C-06 device91edd622-e388-5c85-88bd-58ffcaa38970 handle2A1 vs
  room-2-width dimension250; C-05 deviced6642e45-9943-5a00-84eb-3a05976de6ce
  handle29B vs room-5-width dimension26C. `_reflow_power_annotations` only
  scores room/device-label obstacles, not DIMENSION virtual numeric ink.
- E-101 actual paper leaders share source Y180.677385 mm on the right and
  overlapping horizontal segments. `_draw_rcp_room_paper_callouts` reserves
  previous leader bounds only for architecture callouts, not RCP devices;
  the native image confirms visually ambiguous runs. Do not move fixture
  anchors or change electrical values to make routes clear.
- P-211 has four visible clipped wall segments in two directions, while the
  current native reader counts two fully-inside LINEs. P-701 has three visible
  clipped wall segments in two directions while the reader counts one.
  `_native_wall_measurement` excludes segments with an endpoint outside the
  viewport. This is an inventory-reader limitation, not native scale PASS;
  clipped-vector matching with unchanged tolerance and mutation proof is needed.
- P-702/P-703 have zero visible wall segments even after diagnostic clipping.
  Their lack of wall-axis proof is distinct from the reader limitation above;
  inspect source/crop/context and actual detail geometry before deciding a fix.
  Scale bars alone must never override either missing model-axis gate.

### Live Wiring And Cost

`scratch/test_live_file_open_artifacts.py` calls the shared truth reader at
2852/5896/6452; `scratch/build_cad_rendered_drafting_evidence.py:223` calls the
shared native drafting reader. These are inspected code paths, NOT a current
cloud job. No Actions/GCS upload or cloud dispatch; zero new cloud storage use
from this checkpoint. Local file totals and deduplicated bytes are in the bound
checkpoint receipt, not a measured monthly bill or a budget hard-cap guarantee.
The receipt measures32,430,007 logical bytes across owned local paired/native
roots, including retained earlier failed diagnostics. It excludes the separate
RCA JSON and receipt/JUnit files outside those roots; it is not account-wide
storage or monthly egress. Existing native bytes were reused for final readers;
no native rerun was needed to bind the terminal733-case regression.

### Next Repair Order

Current priority supersedes the historical order below: E-101/E-201 physical
room margins and cropped native P-212/P-701 metrology are locally repaired.
P full-fixture crop/union coverage and a genuine oversized detail edge bug are
locally repaired with independent source/serialized-DXF/native evidence and
actual rehashed ZIP negatives. Current425 reader/consumer and82 related mapper
tests PASS; full quality still FAIL. Next genuine P-211/702/703 wall/source
context and source-complete canonical/Ref/same-run/live/human gates. Earlier396
and737 receipts are historical, not a current full variation result.

1. E-201 text/dimension and room-symbol repairs are locally implemented and
   independently checked: actual8 room-symbol pairs ->0, source byte-identical,
  737-case regression and complete native25-page inventory bound in the newest
   amendment. Preserve these sentinels and source device/dimension identities.
   Full E-201 Ref/native glyph/human/deployed acceptance remains OPEN.
2. Preserve repaired E-101 routing/landing/physical-margin sentinels and each
   actual source anchor. Source-complete RCP/Ref/live/human acceptance remains
   OPEN; local leader clearance is not whole-system closure.
3. Cropped native LINE/polyline inventory is locally repaired and checked on
   bound P-212/P-701 vectors at unchanged0.05mm/two-axis requirements. P-211
   still has parallel edges only; P-702/P-703 have no walls. Investigate
   actual source/context without relabelling room outlines or inventing walls.
4. Regenerate affected package once, share it across parser/drafting/native
   consumers, recheck all unchanged sheets and source quantities/endpoints.
   Then close remaining source/reference and authenticated/live/human gates.

## CAD Quality 25-Row Matrix

| Requirement | Doc row | Code exists | Parser test exists | Live/post-deploy proof exists | Status | Fix owner |
|---|---|---|---|---|---|---|
| AC1024/mm | 1 | dxf_generator/cad_quality | actual paired ZIP readback | No current SHA | LOCAL_ONLY | CAD |
| Canonical layers | 2 | registry/cad_quality | canonical layer checks | No | LOCAL_ONLY | CAD |
| Floor audit XDATA | 3 | contributor/quality | source IDs in actual DXF | No | LOCAL_ONLY | CAD |
| Manifest lineage | 4 | package/quality | manifest/member hashes | No | LOCAL_ONLY | Exports |
| Building not run ID | 5 | quality | explicit ID comparison | No | LOCAL_ONLY | Exports |
| Contiguous floors | 6 | quality | program floors1/2; variation floor1 | No | LOCAL_ONLY | Source |
| Viewport equals label | 7 | contract/quality/native | actual scale + native vectors | No | LOCAL_ONLY | CAD |
| Scale bar | 8 | paper renderer/native | 5m physical measurements | No | LOCAL_ONLY | CAD |
| Dimension count | 9 | quality | real DIMENSION inventory | No | LOCAL_ONLY | CAD |
| Source dimension values | 10 | source maps/quality | hash/XDATA/value + unchanged endpoints | No | LOCAL_ONLY | Source/CAD |
| Locked DIMSTYLE | 11 | conventions/quality | actual style resolution; full lock not newly audited | No | PARTIAL_SHALLOW | CAD |
| Arrow terminators | 12 | conventions | no fresh independent arrow-native proof here | No | NEEDS_TEST_PROMOTION | CAD |
| Layer lineweight | 13 | registry/quality | actual layer values | No | LOCAL_ONLY | CAD |
| Ten title fields | 14 | paper renderer/quality | parser fields + native image | No | LOCAL_ONLY | CAD |
| Honest source status | 15 | package/quality | enum/gap hard-fails | No | LOCAL_ONLY | Source |
| PDF/DXF scale | 16 | common scale helper | actual product PDF/legacy paired check | No | LOCAL_ONLY | PDF/CAD |
| PDF/DXF dimensions | 17 | source maps/paired reader | existing cross-artifact check; no full-house run | No | LOCAL_ONLY | PDF/CAD |
| PDF mojibake | 18 | PDF/quality | paired product PDF text check | No | LOCAL_ONLY | PDF |
| Mode2 stacking | 19 | legacy compositor/quality | existing suite; no new all-mode native matrix | No | PARTIAL_SHALLOW | CAD |
| Fail-closed verdict | 20 | truth/quality/live consumers | rehashed actual-ink mutations fail | No | LOCAL_ONLY | Gates |
| Section markers | 21 | section renderer/reader | prior section packet; current program omits source | No | NEEDS_DATA | Source/Sections |
| Roof geometry | 22 | roof renderer/reader | current program source missing; variation not full Ref approval | No | NEEDS_DATA | Source/Roof |
| Site setbacks | 23 | site renderer/quality | current program source missing | No | NEEDS_DATA | Source/Site |
| Per-layout DIMSCALE | 24 | conventions/import | native numeric ink + existing contracts; not complete lock audit | No | PARTIAL_SHALLOW | CAD |
| Visual UI | 25 | existing live harness | static contracts only, no deployed browser run | No | SEPARATE_GATE_NOT_CAD_QUALITY | Frontend/Live |

## Known Risks

- Annotated architecture local success does not close E/P failures, missing
  facades, reference recipes, common model source or all same-run artifacts.
- The parking schematic is a car recipe with a rectangular body and four
  circles, not a dining-room classification. It still looks too much like a
  table and needs recognizability work in the common CAD/Canvas recipe.
- Source-only fixture programs have no full circulation/stairs/site/roof truth.
  Do not fabricate source values to satisfy a renderer or metrology inventory.
- A* is bounded at100,000 explored states and fails closed. It is only an
  architecture fallback; a pathological drawing must still use a readable
  continuation/detail rather than hidden labels or unbounded computation.
- Prior BatchB/WaveD RCP source-fixture conflicts are not resolved by this suite.
- Current source/renderer changes invalidate older broad native/human claims
  unless identical bytes and source/code scope are separately demonstrated.

## Unverified Items

Full original28I acceptance remains OPEN: authenticated canonical/changed-input
Brief, real DB rollback/runtime, complete floor/site/access/stair/roof/opening
source, all mandatory Ref categories>=80, same-run Canvas/PDF/XLSX/BOQ values,
native glyph/arrow/detail proof, all required variations, exact reviewed SHA,
deployment/UI Files/Download/isolation/cleanup, human AutoCAD component editing
and engineer review. No LOD350 or construction approval is claimed.

Review: GLM not invoked (user forbids external providers); GPT worker self-review
performed, not an independent external PASS; Opus UX not invoked; human native
review NOT_RUN. Delivery stays NEEDS_EVIDENCE, whole goal ACTIVE.
