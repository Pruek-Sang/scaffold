# Phase 28I Handoff

## 2026-09-12 Local Live-Failure Closure Checkpoint

Work remains in `D:\Linux_Work\SCAFFOLD_canvas_detail` on
`codex/phase28-engineer-ready-cad`; no worktree was created. Local HEAD is
`c385f16` with an uncommitted scoped patch. `origin/main` is
`99fe89b86ecbff2bccfae90ed765066585bdfe36`, the merge of PR #106. The current
patch is not deployed and must not be described as live evidence.

CD `34486228786` failed after deploy: live E2E had two failures and file-open
had two failures plus teardown failure, so native validation was skipped. The
deployed artifacts exposed three distinct causes, kept separate here:

- The E2E lineage probe searched Model Space only although valid title lineage
  can live in Paper Space. It now searches all layouts.
- File-open required architectural layers in every discipline DXF. It now uses
  exact A/E/P/S profiles while still requiring real Model Space entities; a
  tampered A-ARCH package with A-ROOM entities removed still fails.
- Product data was wrong for variation A: revised `plot_*` values coexisted
  with stale `lot_*` aliases, and materialization reads the lot aliases first.
  Explicit dotted revisions now synchronize each alias pair and reject
  conflicting values. Wet-core variants now place wet rooms in a dedicated
  side lane before mirroring the right variant; room IDs and dimensions are
  unchanged.

Variation B's former HTTP 400 was reproduced with the real two-floor room
program. The current source generates standard-scale sanitary output: 1:75 or
1:50 overviews, source-backed 1:50 coordination zones when required, and 1:25
wet-room details. During the full matrix, `P-211` and `P-212` were found to
project onto the same `ZONE` layers, duplicating entities in each viewport and
creating ten collision pairs. Controlled presentation roles are now indexed
as `ZONE01`, `ZONE02`, `DTL01`, and so on. These remain discipline/function/
floor/view layers, not per-room or per-component layers; source identity stays
in XDATA and manifests.

Current local evidence, all from the same four generated ZIPs:

- Semantic parser: 4/4 packages pass.
- Scoped Phase 28I regression: 179 passed.
- AutoCAD 2026 Core Console: 69/69 assertions pass across canonical/A/B/C;
  each DXF opens, AUDITs with zero errors, saves DWG, reopens and AUDITs again.
- Native AutoCAD plots: 97/97 contracted A/E/P sheets rendered.
- Rendered drafting gate: 97/97 pass; minimum sheet 97.75 and minimum category
  88.74. This is automated evidence, not Human Gate approval.

Evidence roots:

- packages: `scratch/acceptance-runs/phase28i-local-20260911-layer-isolation/`
- native/render: `scratch/acceptance-runs/phase28i-native-layer-isolation-20260911/`

Manual image inspection still keeps the Human Gate open. Fixture labels are on
external rails and visible UUID/hash text is absent, but `P-211`/`P-202` retain
dense room/system geometry near room labels and the note band. A licensed
engineer must still inspect/edit/plot in AutoCAD GUI. Local PostgreSQL remains
unavailable (`WinError 1225`), so the new DB materialization assertion is
`UNRUN_LOCAL`, not PASS. Exact-SHA CI/CD, deployed same-byte Preview/Download,
live cleanup and production native proof remain mandatory.

## 2026-09-10 Current Patch Checkpoint

Work remains in this worktree only. Product patch `1ccaca8` and CI fixup
`e0f5882` were merged in PR #106 as `99fe89b86ecbff2bccfae90ed765066585bdfe36`.
CI run `34441222806` failed on frontend
formatting and a nullable floor conversion in the truth gate; the fixup uses
an explicit None guard, preserving floor zero. PR CI run `34449352784` passed.
Main CI run `34484690608` passed and automatically dispatched CD `34486228786`
on `99fe89b86ecbff2bccfae90ed765066585bdfe36`. The CD ci-gate/setup passed;
CD completed FAILURE: deploy, smoke and live visual passed; live E2E and
file-open failed, so native AutoCAD was skipped. Local gate hardening commits
`e93cd72`, `d2b62f5`, and `c385f16` are not included in this CD SHA and have
not been pushed.
It introduces controlled view-role layer qualifiers so that otherwise shared
floor context is isolatable in paper-space viewports: `RCP` for reflected
ceiling plans, `PWR` for power plans, `ZONE` for sanitary coordination zones,
`DTL` for wet-room details, and `SITE`/`ROOF` for architecture-only context.
The convention deliberately avoids layers per room, component, or sheet;
source identities remain XDATA/manifest data so engineers can isolate a
discipline/system/floor/view without a layer explosion.

The patch also keeps machine UUIDs and hashes out of plotted title blocks,
retaining them in manifest/XDATA, adds source-backed external sanitary callout
rails, and makes Documents wait for a fresh export ID for every canonical
document after Generate all.  v2 rendered bytes were retained as negative
evidence: 6/98 sheets failed due to cross-view content leakage.  v3 rerun
passes 98/98 sheets, minimum sheet score 97.75 and minimum rubric category
88.74; native AutoCAD 2026 Core Console opens, AUDITs, saves DWG, reopens and
AUDITs canonical/A/B/C with zero errors.  This is local generated-byte
evidence only, under `scratch/acceptance-runs/phase28i-readability-20260910-v3/`.

Verified after the CI fixup: focused CAD foundation/MEP suite 28 passed;
mypy passes all 202 source files; source ESLint passes. Earlier Documents
component evidence records 58 passed. E2E files are outside the repository
ESLint configuration and are not covered by that ESLint result. A broader local command showed
22 DB-fixture setup errors because local PostgreSQL refused connections; those
are not counted as passing.  Full Phase 28I remains `FINAL_NEEDS_EVIDENCE`
until a committed exact SHA passes CI/CD, deployed same-byte Preview/Download
and native validation, and a human completes the AutoCAD GUI edit/plot/save
walkthrough.

Current checkpoint 2026-09-09: execution resumed in the same worktree at
`dbbcf8b568f4b11d17e0f213024b79c7e0dfcb5e`. PR #102/#103 merged. CD
`33975818580` deploy succeeded but file-open/E2E/visual/final gate failed;
native skipped. Basis-note overflow reproduced locally; full same-run
Brief/calculation/PDF/XLSX/CAD parity remains unproven. Current tracking:
`src/docs/outputs/PHASE28I_CLOSURE_EXECUTION_20260909.md`.
The September 5 checkpoint below is historical, including pending-PR claims.

Checkpoint: 2026-09-05. Verdict: `LOCAL_NATIVE_DRAFTING_PASS / FINAL_NEEDS_EVIDENCE`.
Work only in `D:\Linux_Work\SCAFFOLD_canvas_detail`, existing branch
`codex/phase28-engineer-ready-cad`. Product commit `917f34f` and origin/main
integration commit `ddcb866e` are pushed to PR #102. The current uncommitted
patch aligns CI tests with the locked human-readable CAD contract; it contains
no runtime changes. No new worktree, main worktree edit or DB deletion occurred.

## Current Corrections

- Model-owned sanitary aliases agree across CAD plans/schedules, Pipe PDF and
  fixture XLSX. Source IDs stay separate; calculations/quantities are unchanged.
- Pipe PDF no longer truncates `slope 1:100` or `slope 1:50`.
- A/E/P context sheets inherit missing-opening gaps rather than printing
  `GAPS: NONE DECLARED` when doors are absent.
- Decorative suppression now matches room AND fixture type. The prior whole-
  room filter removed counters/stove rings; red tests proved and guard the fix.
  Deleting retained architecture context must still fail coordinate parity.
- Details bind to individual source room IDs. A red same-floor test caught a
  shadowed selector argument selecting the last room; it is corrected.
- All current canonical/A/B/C wet-room details are 1:25. The paper policy uses
  260/400 mm zones and 600 mm context margin, without shrinking source geometry.
  Missing source rooms receive explicit gaps, not reduced-scale details. An
  oversized wet room is subdivided into fixture-backed 1:25 zones; missing
  fixture coordinates fail closed instead of producing empty sheets. Oversized
  floor plans retain 1:75 overviews and emit source-backed
  sanitary coordination zones at 1:50. Empty architectural tiles are forbidden.
- Wet-room detail titles identify the room. Duplicate room labels are omitted
  only from detail viewports after human inspection found fixture leaders
  crossing them; floor-plan labels, room boundaries and XDATA remain intact.
- Detail geometry and crop bounds now follow the same Brief bearing as parent
  plans. Red east-facing coordinates proved a 2,288 mm error; the corrected
  oracle checks every fixture copy and source-room context within 1 mm.
- A visible true-north marker is retained inside each crop. Neighboring-room
  fixtures cannot enter a detail merely because their geometry fits its margin.
- Floor and zone sheets use external fixture rails. Route entities and full
  source IDs stay in Model Space/XDATA; visible route IDs, diameters and slopes
  are read from P-602 instead of duplicating dozens of crossing leaders.
- Compact titles keep raw IDs in manifest/XDATA/invisible attributes. New P/S
  layers retain legacy source identity. This is not ISO certification.
- Documents lists actual ZIP files, size/hash, lineage, scale/twist and gaps.
  Missing-proof, malformed-modern fallback and hidden-inventory bypasses are
  fixed; 57 component tests and all four v18 producer/parser invocations pass.
  Component test results do not prove CAD content or deployed UI correctness.
- Run Design detects the legacy case where atomic walls exist but every door is
  missing. It reruns deterministic Brief materialization for AI preliminary
  rooms, preserves protected user/engineer geometry, and fails closed if a door
  still cannot be restored. Both real-PostgreSQL recovery tests passed in CI
  run `33913866714`; production project proof remains open.

## Verified Evidence

| Evidence | Result | Limit |
|---|---|---|
| sanitary-plan-human-matrix-v24.junit.xml | 2 passed, including four-scenario matrix | Current zone/rail contract; not full backend |
| sanitary-plan-route-rail-red/green-v24.junit.xml | Old render fails, corrected render passes | Proves route-leader congestion was not accepted by oracle relaxation |
| Frontend Vitest with coverage | 163 passed across 17 files; DocumentsPage 57/57 | Local browser/jsdom tests, not a mounted live UI |
| Frontend tsc / scoped ESLint / Prettier | exit 0 | Current source, local only |
| documents-producer-compatibility-v18.json | Four real generated ZIPs read by actual preview parser | No mounted UI, live API or CAD geometry parsing |
| Backend scoped ruff / mypy | Ruff passes; mypy reports 5 `no-any-return` findings already present at HEAD | No new Phase 28I type regression claimed; not full-repo proof |
| Backend fast regression v26 | 82 passed | Pure/golden/scoped tests; DB suite excluded |
| Backend CAD regression v26 | 74 passed, one stale expectation failed; corrected focused rerun 2 passed | All product assertions passed; obsolete PAPER_LIMIT expectation now checks coordinate-missing fail-closed behavior |
| Native v26 | 69/69 assertions across 4 ZIPs, 7 legacy floor files and 12 discipline files | Local generated bytes; Core Console is not GUI sign-off |
| Rendered drafting v26 | 98/98 sheets, minimum sheet/category 100, no automated failure | Local source-linked scenarios; human inspection additionally removed a room-label/leader overlap missed by the oracle |

Evidence root: `scratch/acceptance-runs/phase28i-local-current/`.
Native output: `scratch/acceptance-runs/phase28i-native-readability-v26/`.
Runner metadata and local hashes do not prove that production serves these bytes.

| Scenario | A / E / P sheets | 1:25 details | ZIP SHA-256 |
|---|---|---:|---|
| canonical | 9 / 7 / 8 | 2 | `ca3b6170e20af73187f7e3e4d58fd93937e2230d9f636900f10fdac310d79e5d` |
| A | 8 / 5 / 7 | 2 | `79938fb0f574f2e12f96d506c84c225d8fad4977dd1da1af05c65adebb71b5cb` |
| B | 9 / 7 / 10 | 3 | `34f966b0df3e33de06c2ada31d8560ad5811d965319c11fa643c03137563f15b` |
| C | 9 / 7 / 12 | 4 | `8fe7bef45a4ae1774a0a9d29624bf9aa5f645ce344d92eef528bf78abe65bba6` |

These are local fixture inputs, not production projects. Structural is omitted
because no source-proven structural model exists for these scenarios.

## Evidence Coverage Hardening (2026-09-10)

- Reproduced four false-green coverage cases: empty, missing, duplicate scenario
  declarations and a missing native package. The old helper passed these inputs.
- Final evidence validation now requires the current runner-owned full matrix
  (canonical/A/B/C), rejects malformed or duplicate package coverage, and retains
  the existing per-package export/source hash comparisons.
- Golden contract suite: 79 passed, including malformed lineage/package and
  duplicate rendered-package controls. Existing v3 local native/rendered JSON
  passes the coverage helper; this is not a full live acceptance verdict.
- Package identity validation rejects missing source hashes and IDs before
  parity comparison, preventing missing values on both sides from comparing
  equal. All existing v3 native package identities pass this helper.
- Compact-mode test consolidation remains open. It must introduce a trusted
  workflow-selected mode across producer, native runner and final validator,
  not let submitted evidence select its own required scenarios.

## CD 34486228786 Failure Investigation

- Downloaded post-test evidence to
  `scratch/acceptance-runs/phase28i-cd-34486228786/post-test/`.
- E2E searched only Model Space for lineage. Actual structural DXF has matching
  lineage in its Paper Space sheets. The local validator now searches both and
  passes the actual deployed canonical ZIP; no product metadata was added.
- File-open imposed legacy floor-room layers on all discipline files. Local
  semantic profiles now distinguish A/E/P/S, normalize registered floor/view
  qualifiers, and still require model entities. Removing A-ROOM entities from
  deployed A-ARCH fails despite retaining layer definitions. Full live harness
  replay remains outstanding; this is not a CD PASS.
- Actual variation A defects remain: wet-core expected left but unknown; site
  expected 12000 x 16000 mm but observed 11550 x 17320 mm; legacy E-SLD exceeds
  viewport. Do not change expected values to match these artifacts.
- A later variation export fails HTTP 400 with sheet bounds 6750 x 11850 mm.
  Identify the precise sheet/policy and reproduce before changing scale rules.
- Investigate revised-spec materialization before renderer fixes: plot width
  and depth are consumed in `brief_materialization.py`. Stale materialization
  is a hypothesis, not yet a confirmed root cause.

## Must Remain Open

Local follow-up (not deployed): spec revision reconciles lot/plot dimension
aliases for explicit dotted-field edits and rejects conflicting edits. A pure
reproduction showed stale lot aliases overriding revised plot dimensions before
this fix. Wet-core variants now pack wet rooms in a side lane, preserving room
sizes/IDs and area_rows behavior. The side-position regression failed for both
variants before the fix. Contract/layout/spec suites pass 113 tests; scoped
mypy passes the two changed product modules. DB materialization coverage now
asserts actual bathroom side, but has not run locally: Docker Desktop starts
while the engine query has not returned successfully. Never use production DB
as a substitute. These changes require downstream wall/opening/export proof.

The live DrawingSet has `floor.footprint=[]`, also assigned explicitly by
`exports.py`. Room coordinates exist, but must not be replaced with a fabricated
rectangular footprint. Keep the footprint/wet-core oracle issue open until the
source model and spatial side calculation are reconciled correctly.

1. Prove the current >=2.5 mm/fill/readability result on real project variation;
   the local canonical/A/B/C matrix is not universal coverage.
2. Live production-project proof for deterministic opening repair and lineage;
   CI PostgreSQL coverage passes, while the local canonical fixture deliberately
   retains an opening-source gap.
3. Full BOQ/PDF/XLSX/Canvas/CAD same-run live registry and authority clauses.
4. Requirement-based test consolidation: normal CD baseline plus mutation;
   preserve auth/isolation, same-byte, native, cleanup and human gates.
   Code inspection on 2026-09-10 confirms the CD file-open job still invokes
   the entire live harness, including the A-G variation matrix. Compact CD
   selection is not implemented; do not report this requirement as complete.
   The native runner currently requires canonical/A/B/C, and final evidence
   validation compares native/rendered scenario sets and ZIP hashes. Compact
   selection must update these contracts together, with a trusted full/compact
   run mode; skipping matrix tests alone would leave incomplete evidence.
5. Exact-SHA CI/CD and real UI Brief -> Design -> Documents -> Preview/Download
   -> native-open, with cleanup limited to run-owned test IDs.
6. Human AutoCAD GUI layer/edit/plot/save/reopen sign-off.
7. Scoped review/commit/push and PR #102 merge after all MUST gates pass.

CI run `33913866714` on `ddcb866e4485424463aaa7ea979ff973d6f5896b`
completed `FAILURE`: the backend DB recovery tests passed, but frontend tests
hit a Node/jsdom cross-realm WebCrypto harness error and document-semantic tests
contained three stale contracts (fixture display ID, hidden title audit ID and
canonical P/S layer registry). The current test-only patch fixes those causes;
local frontend CI-equivalent tests pass 163/163, title-block generation passes,
and Batch-B positive generator assertions pass 9/9 directly. PostgreSQL-backed
semantic rerun must be proven by the next CI run. CD/live evidence for this
implementation does not exist yet.

Full original scope remains in `28I-PLAN.md` and `28I-REVIEW-PACKET.md`.

## 2026-09-21 Continuation Handoff

- Continue only in `D:\Linux_Work\SCAFFOLD_canvas_detail`; do not create a new
  worktree and do not edit the dirty main checkout.
- CD run `35487384223` is red. Its second attempt failed repeat-scenario
  determinism for PIPE-LAYOUT and propagated sanitary identity drift into CAD
  model hashes in some runs.
- Production RCA proved the underlying engineering model is stable; fixture and
  route persistence UUIDs are regenerated as documents re-materialize source
  rows. These database identities must remain visible for audit but must not be
  part of engineering semantic identity.
- Current scoped repair adds an explicit semantic projection and placement-based
  display-ID ordering in `sanitary_route_model.py`. Regression tests are
  red-before/green-after. Local verification: sanitary route model `13/13`,
  DrawingSet/MEP DXF `35/35`, scoped Ruff and diff check pass.
- The repair is not live-proven. Required next sequence is commit/PR/merge,
  deploy exact SHA, rerun variation C/G against shared artifact registry, verify
  Preview/Download hashes, run native AutoCAD Core Console on deployed bytes,
  then evaluate the final gate. Human AutoCAD GUI sign-off remains external and
  cannot be replaced by Core Console.

## 2026-09-27 Current CAD Readability Checkpoint

- Continue in `D:\Linux_Work\SCAFFOLD_canvas_detail` only. Do not create a
  worktree or modify the dirty main checkout.
- A full rendered drafting probe caught 12 failing sheets after an earlier
  parser/native green result. The latest local patch addresses architectural
  room/fixture and adjacent-room dimension overlap without changing measured
  endpoints; E/P viewports hide only decorative A-FIXT entities, not source
  Model Space entities or discipline fixtures.
- Focused CAD tests: 84/84 pass. AutoCAD 2026 Core Console: 69/69 pass on four
  local ZIPs. Full native-rendered report: 100/100 sheets pass, minimum score
  97.56 and minimum category score 87.82. Exact ZIP hashes are recorded in
  `28I-PLAN.md`. Local evidence paths are
  `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-dim-room-20260927` and
  `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-dim-room-native-20260927`.
- These are synthetic local packages, not production exports. Native GUI
  editing, live artifact identity, budgeted evidence failover and human
  sign-off remain open. Keep Phase 28I `NEEDS_EVIDENCE` and PR #115 unmerged
  until exact-SHA CI/CD and required live/human gates pass.

## 2026-09-27 Strict Room-Label Follow-Up

- PR #115 is still open on `codex/phase28-engineer-ready-cad`. CI run
  `36305975686` passed on earlier SHA `1ab21ee50099d41e6335aa0ce5edbd14bac4c31d`;
  it does not certify the room-label changes in this checkpoint.
- A stricter wall/Paper Space leader oracle exposed 15 false-green sheets.
  Sanitary room names and source areas now use the existing four-sided Paper
  Space rails. Architecture room labels avoid source walls. The gate compares
  printed room names exactly with source room boundary XDATA and rejects
  altered or missing names. Source-plan-zone ownership follows validated crop
  bounds, not the entire oversized Paper Space viewport.
- Current-code local packages:
  `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-room-rail-final-20260927`.
  Native and rendered evidence:
  `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-room-rail-final-native-20260927`.
  On these exact local ZIPs, AutoCAD Core Console passed 69/69 assertions;
  rendered drafting passed 100/100 sheets, minimum sheet 97.56, minimum
  category 87.82, with zero source-name mismatches. Focused tests: 56 drafting
  contracts and 22 MEP DXF mapper tests passed; scoped mypy/Ruff passed.
- The local package still reports cross-artifact `NEEDS_EVIDENCE`: floor-plan
  PDF was not included for paired dimension comparison. No live production
  project, deployed export ID, Preview/Download byte identity, AutoCAD GUI
  human sign-off or real Actions-to-GCS failover proof has been established
  for this source revision. Keep Phase 28I open and do not merge solely on
  this local evidence.

## 2026-09-28 Paper Callout Clearance Follow-Up

- PR #115 CI run `36323026517` passed on `8f9aac3`; pull-request CD dispatch
  was skipped. This is CI evidence only, not deployed-byte live proof.
- The earlier native P-201 sheet still grouped adjacent sanitary label blocks
  too tightly (about 1 mm). A new independent 2 mm printed-clearance check
  failed 17 sheets from the previous local packages. The annotation helper now
  reserves 9.5 mm per two-line block, up from 7.5 mm, without changing
  engineering model hashes.
- New local packages are in
  `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-callout-clearance-v2-20260928`;
  native/rendered evidence is in
  `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-callout-clearance-v2-native-20260928`.
  ZIP SHA-256 canonical/A/B/C: `1139c839189ec3b0dcbac9c246dab0cc9ffa8cdc262645a5075ba864cade45ab`,
  `abe015811397f3f7edcda4530c15d3320319431ac12c570cb434f81aac5e5258`,
  `42ab42e0bd173b693498b5a0594394fe45e761597945b92de3cbc227f34d92e8`,
  `58e4b7cd652d6915743afe0ee31ffd3b7411c7a2ba9ced908d4b65fd7b36ba82`.
  Native Core Console passed 69/69; rendered drafting passed 100/100 sheets
  (minimum sheet 97.56, minimum category 87.82), with zero P-201 callout
  collision. MEP mapper passed 22/22; 57 drafting contracts passed, and four
  extra DB-fixture cases were blocked by local PostgreSQL connectivity.
- These ZIPs are synthetic local evidence. Cross-artifact Floor Plan PDF/DXF,
  exact-new-SHA CI/CD, production Preview/Download identity, GCS fallback on
  a real GitHub artifact failure and human GUI sign-off remain unproven.
  Phase 28I stays `FINAL_NEEDS_EVIDENCE`.

## 2026-09-28 Paired PDF/DXF Dimension Follow-Up

- On the same canonical `GeneratorInput`, `verify_dxf_zip_quality` initially
  failed: DXF overall width was 10,000 mm from room+wall source bounds, while
  Floor Plan PDF printed 6,200 mm from room-only bounds. Floors 1 and 2 both
  lacked the required 10,000 mm PDF label.
- A new red-before regression test checks the paired PDF/DXF bytes. The Floor
  Plan PDF's persisted layout now includes the source wall segment endpoints
  when selecting overall bounds. The paired verifier passes for synthetic
  canonical/A/B/C inputs, and both canonical PDF pages print 10,000 mm.
- This fixes an observed dimension-value drift; it does not prove full visual
  wall/opening parity in the PDF, or same-run production export identity.
  Local PostgreSQL remains unavailable for unrelated DB-fixture tests.

## 2026-09-28 Strict Paper Clearance Oracle

- The Paper Space callout check no longer ignores a small positive overlap
  after expanding each printed label bound by 1 mm. A 1.95 mm separation is
  rejected and a 2.05 mm separation is accepted in the existing drafting
  contract test; 59/59 focused tests pass.
- Re-evaluating the same four current-source local CAD ZIPs and native plot
  images at `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-pdf-parity-final-native-20260928\cad-rendered-strict2mm-verdict.json`
  passes 100/100 sheets, minimum total 97.56 and category 87.82, with no
  Paper Space callout collisions. The ZIPs and their 69/69 native verdict are
  unchanged; this patch only tightens the independent oracle.
- This is local synthetic evidence, not deployed UI/AutoCAD GUI sign-off.

## 2026-09-28 CI And Evidence Payload Budget

- PR CI run `36341978847` passed all required jobs on `ff24f91`; its CD
  dispatch was skipped because this is a pull request. No production behavior
  is inferred from this result.
- A retained old CD evidence sample (`34646764615`) measured with the current
  compressed-archive preflight code: file-open 3,434,762 bytes, live E2E
  179,642,091 bytes and visual 33,230,894 bytes. Local four-scenario native
  output measured 13,187,645 compressed bytes. These are different runs and
  are capacity planning samples, not one exact-run ledger.
- The E2E sample includes 163,025,274 raw bytes of Playwright trace ZIPs and
  20,397,204 raw bytes of videos. Live mode now retains these on failure,
  while keeping screenshots for successful tests. The primary UI journey
  records a compact method/path/status API response receipt so successful
  screenshot proof is paired with network evidence.
- Four fixed pre-upload archive caps are 20 MiB file-open, 50 MiB native,
  70 MiB E2E and 60 MiB visual; together they cap the normal evidence
  producers at 200 MiB per CD run. The same cap is used for GitHub-primary
  preflight and each GCS-fallback upload. A job exceeding its own allocation
  fails closed; required proof is not deleted to make it fit.
- This policy still needs a new exact-SHA CD to measure actual run payloads,
  check that no required network evidence is missing, and verify fallback on
  a real GitHub artifact failure. It does not establish a cloud billing hard
  cap or Phase 28I acceptance.
- A follow-up preflight fix also checks uncompressed source bytes, not just
  the locally compressed ZIP. An 8 KiB repeated-text payload previously passed
  a 1 KiB archive cap; it now fails both primary preflight and GCS upload.
  Transport tests pass 11/11, including a structured workflow assertion that
  all four preflight/fallback caps sum to 200 MiB. This conservative byte gate
  does not claim GitHub's final artifact size equals the local ZIP size.
  The same transport suite is now wired into the existing backend CI job;
  new-head CI proof is pending.

## 2026-09-28 Opening Source Truth Follow-Up

- An observed DXF renderer fallback drew a left/inward door leaf and arc when
  the persisted opening had no swing fields. Unsupported swing values also
  silently took that path. Red-before tests reproduced both behaviors.
- `OpeningContributor` now draws only the source-backed threshold in those
  cases and tags it `swing_status=needs_engineer_input` in XDATA. The CAD
  package contract reports `ARCH_DOOR_SWING_SOURCE_GAP` for missing or
  unsupported swing and `ARCH_OPENING_WIDTH_SOURCE_GAP` for absent/unrenderable
  opening width; affected A/E/P coordination sheets inherit the blocking gap.
- A red-before 0.005 mm width mutation also proved the previous contract could
  accept an opening that the renderer silently skipped. Both now share the
  same minimum renderable span (>0.01 mm).
- Focused architectural/contract tests passed 78/78 and paired PDF/DXF MEP
  tests passed 23/23 locally after the change. This does not prove that a
  missing-width opening is visible, that door swing handedness is correct for
  every host-wall orientation, or that Floor Plan PDF draws the same walls and
  openings as DXF. PDF visual parity and live/native GUI proof stay open.

## 2026-09-28 Floor Plan PDF Source Geometry Follow-Up

- A red-before vector test found that persisted Floor Plan PDF still drew a
  room rectangle through the source window instead of the source wall gap.
  The PDF now plots the same pure wall-face interval geometry used by DXF;
  windows, door thresholds and valid-source door swings are rendered from
  persisted openings. Missing swing does not create a synthetic arc.
- The one-room visual fixture at 1:50 has a 1,200 mm window gap, wall faces and
  exactly one 8,000/6,000 mm overall label pair. Local regression passed
  103/103, selected generator tests 3/3, and scoped mypy. Old/new canonical
  DXF wall/door/window entity geometry compared equal on both floors.
- This is synthetic local evidence. Multi-room label/readability, same-run
  deployed PDF/DXF/Canvas hashes, GUI AutoCAD editability, and final live gate
  remain open. Do not turn `NEEDS_EVIDENCE` into PASS from this checkpoint.
- Code SHA `0d8cef2` generated canonical/A/B/C synthetic ZIPs. The local
  AutoCAD Core Console gate passed 69/69 assertions, including AUDIT, DWG
  reopen and plots; canonical ZIP SHA-256 is
  `980a9ebd5c7fd9c5b80915c4ad1d9c9a6b7decedbcc58706c7b6aef7337ff374`.
  This does not establish native compatibility for deployed downloaded bytes.
- CI Required `36396760629` completed successfully on `9fede13`. A later
  Scenario A multi-room PDF review exposed faint source-room subdivisions,
  not missing rooms: the earlier comparison had mixed canonical PDF with
  Scenario A CAD and was corrected. The PDF follow-up adds thin dashed
  interior room-boundary lines (explicitly labeled `not walls`) without
  crossing exterior opening gaps. Six focused PDF/generator tests pass locally;
  CI on that later edit and live same-run proof remain pending.
