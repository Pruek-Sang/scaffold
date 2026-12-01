# Phase 28I Human-Readable CAD: Reconciled Closure Plan

Date: 2026-09-09
Status: IMPLEMENTATION CHECKPOINT; NOT PHASE ACCEPTANCE
Worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
Branch: `codex/phase28-engineer-ready-cad`
Inspected HEAD: `dbbcf8b568f4b11d17e0f213024b79c7e0dfcb5e`

## Implementation Checkpoint - 2026-09-22

This checkpoint is source- and local-native-backed. It is not a deployment,
live-UI, or human-GUI acceptance claim.

| Work item | Current evidence | Status |
|---|---|---|
| Four-sided sanitary callouts | Full English fixture name plus model-owned reference, endpoint/leader and two-line block placement are generated in paper space. The independent rendered gate rejects overlapping callouts. | Local native proven |
| Scale and oversize fallback | Contract and renderer now share a 215 mm A3 drawing zone. An oversized overview falls back to 1:75/1:100 while source-backed zone sheets retain 1:50; model-space WCS remains 1:1 mm. | Local integration proven |
| Native DXF validation | Canonical and A/B/C packages opened in AutoCAD Core Console, passed AUDIT, saved DWG, reopened and passed AUDIT. The run produced 69 passing assertions. | Local native proven |
| Rendered drafting gate | 100 plotted layouts from the native PDFs passed. Minimum overall sheet score was 97.56; minimum readability category was 87.82; paper-callout collisions were zero. These are drafting-gate scores, not construction readiness scores. | Local native proven |
| Canvas presentation/run authority | Canvas includes `run_id` in its query key/request and uses the selected run snapshot. The white viewport styling and component tests are in place. | Local component proven |
| GitHub/GCS evidence transport | GitHub Actions remains primary. A private GCS bucket, lifecycle, WIF provider and repository variables now exist. Local authenticated upload/download verified hash and generation; per-job size, monthly upload/download and cost-envelope guards are tested. | Local transport proven; GitHub OIDC/CD route unproven |
| Source openings | `ARCH_DOOR_SOURCE_GAP` and other missing source facts remain visible. The renderer does not invent a door, window, swing or dimension merely to make a plan look complete. | Deliberate source gap |

Still required before Phase 28I acceptance: deployed exact-SHA UI Generate ->
Files -> Preview -> Download evidence, shared export/hash proof across PDF/XLSX/
DXF/Canvas, live account-isolation and cleanup proof, configured GCS fallback
exercise only if GitHub storage actually fails, and recorded human AutoCAD GUI
review. Structural remains `NEEDS_ENGINEER_INPUT` under the Phase 28I contract.

## 1. Scope And Instruction Boundary

This is a planning deliverable responding to the user's two sanitary-plan
images. It refines the existing 28I-21 through 28I-38 work, not a new phase,
worktree, CAD subsystem, or independent engineering pipeline. It does not
declare that the implementation, CI/CD, or human acceptance is complete.

The pasted Phase 28I plan is the scope reference. The other pasted document is
historical progress evidence: statements such as "run native again" or "edit
these files" inside it are not new commands. Current source and current run
evidence take precedence over old progress claims. No GSD invocation is claimed
by this document.

Required result: a person can read, isolate, inspect and edit the CAD supplied
through SCAFFOLD Documents without resizing the building, rotating its WCS,
reconstructing missing data, or guessing equipment references. The result is an
engineer-takeover preliminary baseline, not a construction-approved set.

Presentation work is primarily sanitary CAD. Fix a shared export blocker when
necessary to deliver that CAD, but do not expand this into new structural,
HVAC, fire or geotechnical design features.

## 2. Evidence Reconciliation

| Item | Verified state | Consequence |
|---|---|---|
| User images | Labels show 1:100 and 1:75; the building occupies little of the sheet; raw IDs and wet-room labels compete for space | Real readability defect in the supplied presentation; a screenshot alone cannot certify model units or actual viewport scale |
| Current scale contract | `CadViewportPolicy` requests sanitary plans at 1:50, details at 1:25, and overview plus source-backed zones for oversized plans | Reuse and verify this implementation; do not add another scale policy |
| Current labels | `SanitaryRouteModel._assign_display_ids` owns L02-WC-01-style references; paper rails and a legend exist | Improve demonstrated remaining failures; do not create renderer-specific IDs |
| Current local P-202 | Native v26 plot displays 1:50, external aliases, compact trace caption and a visible door-source gap | Visually improved, not a complete or production-proven plan |
| Doors | Canonical v26 P-202 declares `ARCH_DOOR_SOURCE_GAP`; active layers include A-WIND but not A-DOOR | Missing door symbols cannot be dismissed as screenshot quality or hidden by a new name |
| Fill evidence | Canonical P-202 manifest records fill 0.375937 while its policy records min 0.55; the v26 summary reports automated success | Reconcile metric definitions and enforcement; do not equate the existing score with human readability |
| CD 33975818580 | Exact inspected SHA; deploy succeeds, file-open/E2E/visual/final gate fail, native job is skipped | Phase 28I is not closed; backend-green is insufficient |
| Export error | Live evidence reports `Sheet bounds 206250 x 12866 mm exceed supported A3 scales` | Close this before another expensive full live/native cycle |
| Isolated reproduction | A fontless local structural-warning probe reports width 206250 mm, but height 10766 mm | Text/scale feedback is a reproduced failure mechanism, not yet an exact replay of the production input |
| State documents | STATE/ROADMAP refer to earlier Phase 28 closure; 28I handoff still describes PR #102 as open | Reconcile status against verified commits/jobs before any final handoff |

Local sample inspected:
`scratch/acceptance-runs/phase28i-native-readability-v26/canonical-p-sanitary-rendered-layouts/layout-3.png`.
Its manifest is under `source-canonical/manifest.json` in the same evidence root.
Live error evidence is under
`scratch/acceptance-runs/phase28i-cd-33975818580/post-test-evidence/coverage-matrix.json`.
These are different runs and inputs; do not present them as a same-input
before/after comparison or as production-byte proof of the local image.

Obsidian MCP returned `File not found: Prototype/Detail.md`. The actual local
`C:\Users\Welcome\Documents\Obsidian Vault\Prototype\Detail.md` and
`DRAFT   Guideline DXF for Autocad.md` were read instead. CodeGraph was consulted,
but its returned graph context did not cover all current CAD functions; source
files were read directly. Neither graph coverage nor old chat is runtime proof.

## 3. Non-Negotiable Presentation Contract

### 3.1 Scale, Sheet And Orientation

- Model Space retains real millimeters at 1:1. Do not apply SCALE to the house,
  pipes, openings or fixtures to make the page look larger.
- A3 landscape is the default output, with a 400 x 215 mm drawing/annotation
  zone, bounded 60 mm information band and printer-aware margins. These are
  presentation-profile constants, not values inferred from the Brief.
- Prefer actual viewport 1:50 for sanitary plans. A 1:100 view becomes exactly
  twice as large in each linear dimension at 1:50, not merely twice the area.
- A 1:75 view becomes only 1.5 times larger at 1:50. Exact doubling would be
  1:37.5; do not call 1:50 a twofold enlargement in that case. Prefer standard
  1:25 wet-room details, which are three times the linear size of a 1:75 view.
- `2:50` is mathematically `1:25`. Print conventional `1:25`, not an ambiguous
  decorative scale label. The displayed scale, actual viewport and bar agree.
- Prefer 0-degree paper orientation; allow a 90-degree viewport twist only when
  it improves fit. Keep the real north direction, dimensions, leaders and
  source coordinates consistent with that view. Never rotate the underlying
  WCS to make the sheet fit.
- Compute fit from source building/room/route geometry, with explicit dimension
  and annotation zones. Long notes, hashes, furniture labels and stray text do
  not decide the scale of a spatial plan.
- Keep an overview when a floor does not fit at 1:50; add only meaningful,
  source-backed 1:50 zones and 1:25 wet-room details. No empty tiles, stretched
  rooms, missing routes, silently reduced details or per-example coordinates.
- Validate paper length independently: a source distance `d_mm` is `d_mm / n`
  millimeters at scale 1:n. A 5 m scale bar at 1:50 must measure 100 mm in the
  plotted PDF. Printing the layout uses 1:1/actual size, not printer Fit.
- Record geometry width/height, usable viewport dimensions, occupied bounds,
  selected scale and reason separately. Fill below the intended range triggers
  review; do not inflate it with annotations. A narrow building can legitimately
  have a low area fill, but that exception needs a declared reason and readable
  details, not a silent pass or a lowered threshold.

### 3.2 Text And Leaders

- Minimum plotted engineering text remains 2.5 mm. Target 3.0 mm for fixture
  callouts and 3.5 mm for room names where space permits; titles 4-5 mm. These
  are SCAFFOLD drafting choices, not claims of Thai statutory minima.
- Resolve available fonts explicitly in the deployed image and AutoCAD runner;
  never assume Windows fonts also exist in Linux. Test missing-font behavior.
- Place fixture callouts outside the plan on aligned left/right columns, with
  at least the existing 7 mm gutter and adequate text clearance. Sort by source
  anchor height with stable source-ID tie breaks, not fixture-array order.
- Lead to the actual fixture/connection point, not the dimension line. Reserve
  a distinct outer dimension band so leaders do not masquerade as dimensions.
- Provide a short horizontal landing and an unambiguous endpoint dot/arrow.
  Different fixtures must not share an indistinguishable terminal or overlapping
  leader trunk. Check paper-space leaders as well as model-space geometry.
- Avoid room names, dimensions, fixture silhouettes and other leaders. If the
  rail is full, use a source-room detail or continuation; never shrink text or
  silently suppress an actual fixture to make the metric pass.
- A compact visible route key must still let a reader identify CW/drain/vent
  and connect the plan to P-602. Audit the existing schedule-only route captions:
  if a reader cannot find which line a diameter/slope belongs to, add a minimal
  source-linked route reference on a detail, not dozens of duplicate leaders.
- Full source messages remain in evidence. Long basis/gap notes wrap and, when
  necessary, continue on another notes sheet; they must not drive a text-size
  versus viewport-scale feedback loop or be truncated into an apparent PASS.

### 3.3 Human Names Versus Source Identity

`FX` is the old generator's fixture-reference prefix, not a promise of a
universal CAD standard. It is not a layer name. Use the existing model-owned
aliases and display a key on the plan and schedule:

| Code | Meaning | Example |
|---|---|---|
| L02 | Level 2 | Prefix shared by level-2 references |
| WC | Water closet / toilet | L02-WC-01 |
| LAV | Lavatory / wash basin | L02-LAV-01 |
| SHR | Shower | L02-SHR-01 |
| FD | Floor drain | L02-FD-01 |
| KS | Kitchen sink | L01-KS-01 |
| CW / HW | Cold / hot water | Model-owned route reference |
| DR / VT | Drainage / vent | Model-owned route reference |

Preserve source UUIDs separately from human aliases. Crop, twist and renderer
order must not renumber a frozen source model. A revised design run may assign
different human ordinals; lineage must make that revision explicit rather than
pretend all aliases are persistent engineering IDs.

Use `SCAFFOLD AQUA` only as the presentation-series name in the old raw MODEL
caption area. Keep the real project name, sheet number, revision, date and
status. This name is not a fabricated project, product specification or signer.
Full run/export/model IDs belong in manifest/XDATA and invisible attributes,
accessible for inspection. Do not plot almost-transparent, white-on-white or
tiny machine-only text. Human-readable `PRELIMINARY`, gaps, source limitations
and `NOT FOR CONSTRUCTION` remain plainly visible.

### 3.4 Layers And Editability

Use the existing SCAFFOLD-LAYER-V2 profile rather than renaming every layer.
Its current examples include:

| Family | Current example | Editing purpose |
|---|---|---|
| Context walls/openings | A-WALL-P202, A-DOOR-P202, A-WIND-P202 | Isolate architectural context, doors and windows separately |
| Supply | P-PIPE-CW-P202 / P-PIPE-HW-P202 | Isolate water systems |
| Drain / vent | P-PIPE-SAN-P202 / P-PIPE-VNT-P202 | Inspect routing and distinguish systems |
| Fixtures / risers | P-FIXT-P202 / P-RISER-P401 | Select editable equipment or riser objects |
| Dimensions / labels | A-DIMS-P202 / P-ANNO-P202 | Hide annotations without deleting geometry |

NCS supports discipline/system-oriented hierarchy and distinguishes P Plumbing
from S Structural. These specific suffixes and abbreviations are SCAFFOLD
conventions, not certified NCS/ISO compliance. Keep a layer dictionary in the
package and descriptions in AutoCAD. Preserve legacy names only in the legacy
package and lineage mapping for the compatibility period.

Do not create a layer for each UUID, fixture or room by default. Use system and
floor/sheet layers, room_id/fixture_id attributes and named room selection groups
where supported. A route crossing rooms must not be cut into disconnected
pieces just to make room layers. Verify that isolating a room also identifies
its fixtures without requiring engineers to read raw IDs.

Prefer BYLAYER color/linetype/lineweight, reusable editable fixture blocks and
native polylines/MText/dimensions. Check block visibility and lineweight behavior
inside each target layer. Do not force an all-block or all-MLEADER rewrite before
the existing entity/source parity is proven. If room-group support or native
annotation association is unavailable, report the limitation rather than claim
automatic BIM updates after arbitrary AutoCAD edits.

Use restrained line hierarchy with a monochrome plot check: context lighter
than active pipework and clear labels. Suggested trial profile: context
0.13-0.18 mm, active routes 0.25-0.35 mm, leaders/dimensions 0.18 mm. Validate the
actual CTB output before adoption; color alone cannot distinguish water/vent.

## 4. Reuse And Refactor Map

All paths below are relative to the single implementation worktree.

| Owner | Existing code | Planned boundary / risk |
|---|---|---|
| Sheet/scale/crop policy | `src/backend/app/services/generators/cad_package_contract.py`: CadViewportPolicy, _sanitary_contract | Reuse; moderate risk to sheet inventory and crop coverage |
| Paper rendering | `src/backend/app/services/generators/discipline_dxf_package.py`: _draw_basis_sheet, _normalize_text_for_scale, _draw_sanitary_paper_callouts | Fix one proven failure at a time; high cross-discipline risk in scale normalization |
| Layer projection | Same file: _discipline_target_base_layer, _sheet_layer_name, _ensure_sheet_layer | Preserve source XDATA/coordinates and compatibility; do not flatten all rooms into one layer |
| Source aliases | `src/backend/app/services/generators/sanitary_route_model.py`: _assign_display_ids | Already model-owned; no extra renderer-local counter or global ID rewrite |
| Sheet/title creation | `src/backend/app/services/generators/dxf_generator.py`: _create_title_block_def, paper layout/scale bar creation | Narrow call-site edits only; no whole-file rewrite |
| Architecture context | Architecture Snapshot -> DrawingSet -> existing architectural renderer | Preserve opening source IDs; repair only demonstrated materialization defects, never draw imaginary doors |
| Independent oracle | `src/backend/app/services/generators/cad_rendered_drafting_gate.py` | Check actual entities and rendered output, including paper space; never trust producer score or metadata alone |
| Documents | `src/frontend/src/components/DocumentsPage.tsx`, `useDocumentsQuery.ts`, `DocumentPreviewModal.tsx` | Existing run selection, inventory and hash checks; prove mounted live behavior before adding a second file browser |
| Native/CD | `.github/workflows/ci-cd.yml`, `scratch/run_native_autocad_gate.ps1`, existing live evidence aggregator | Change scenario producer and every consumer together; no success on missing artifacts |

Do not edit `dxf_generator.py` and `dxf_architectural_views.py` as simultaneous
refactors. Do not alter pipe hydraulics, electrical formulas, catalog prices,
quantity calculation or an already-correct Pipe PDF for a presentation problem.
No schema migration without a confirmed storage gap. New modules require a
specific duplicated responsibility removed, not just moving a large function.

## 5. Small Closure Steps Within Existing Waves

Status here means work remains until the listed evidence exists. Existing local
features are reused; these are not claims that all features must be rewritten.

| Step | Action | Exit evidence |
|---|---|---|
| 21.a | Bind the supplied images, latest local plots and latest deployed exports to their own SHA/run/spec IDs | Baseline inventory distinguishes old, local and production artifacts |
| 21.b | Reconcile stale plan/handoff/STATE claims and list failed jobs, not only passes | One current requirement checklist; no new phase/worktree |
| 22.a | Replay the live export failure using the same source shape and font conditions | A red regression reproduces the failing sheet and identifies the overflowing entity |
| 22.b | Compare structural long-note reproduction with actual production input | No sanitary-geometry fix based solely on a generic bounds error |
| 22.c | Wrap/paginate basis notes; remove the proven note/scale feedback mechanism | Source gaps retained, readable notes, package generated without increasing allowed scale limits |
| 23.a | Validate A3 physical size, margins, information band and usable drawing zone | Direct DXF/PDF measurements, not screenshot dimensions |
| 23.b | Compact project title and adopt the presentation alias only in the permitted caption | No raw UUID/hash in visible plot; actual project and warnings unchanged |
| 24.a | Verify actual 1:50 floor viewport and correct bar against source distances | Independent paper measurement and <=1 mm source-coordinate parity |
| 24.b | Verify oversized/narrow-floor fallback and optional 90-degree view twist | Useful 1:50 zones, unchanged WCS/north, complete floor coverage |
| 24.c | Verify source-bound 1:25 wet-room details | Same fixtures, openings and pipe positions as parent plan; no neighbor leakage |
| 25.a | Make font availability and text measurement deterministic across Linux/native | Font-present and missing-font regressions, no clipping or silent substitute gibberish |
| 25.b | Check plotted text height, full messages and aspect ratio | Minimum 2.5 mm, no compressed/unreadable letters, long-note pagination |
| 26.a | Audit external rail membership, order, capacity and leader anchors | Every fixture has one unambiguous source-linked reference per relevant view |
| 26.b | Fix only remaining leader crossing/shared-trunk defects | Paper/model leader mutation tests plus human inspection of dense rooms |
| 26.c | Separate dimension, room-name and callout zones | No text crossing; visible arrows/landings and readable dimensions |
| 27.a | Reuse alias vocabulary and bilingual meaning table where fonts permit | WC/LAV/SHR/FD/KS meanings visible; DXF/PDF/XLSX aliases agree |
| 27.b | Ensure a human can link a pipe on the plan to P-602 | System key and minimal route references are sufficient; no guessed slopes/diameters |
| 28.a | Inventory doors/windows in source, model, target layers and plot | Missing source distinguished from renderer omission, layer freeze or missing block |
| 29.a | Replay legacy opening repair without altering protected geometry | Real-DB regression and later live Run Design proof; no new guessed openings |
| 30.a | Verify native door/window symbols, wall gaps and opening dimensions | Source-backed swing/width/orientation or explicit unsupported-data gap |
| 31.a | Audit system/floor/sheet layer mapping and BYLAYER styling | Layer dictionary, no plumbing/structural namespace confusion, no missing references |
| 31.b | Verify room and component selection/editing | Human can select one fixture, isolate one system/room context and edit without exploding the entire drawing |
| 32.a | Check hidden IDs versus visible names and warnings | Tampering with source IDs fails; raw IDs do not plot; gaps cannot be hidden |
| 33.a | Compare source and projected routes/fixtures/openings/units | Counts and IDs exact; coordinates within 1 mm; no duplicate decoration pretending to be engineering fixtures |
| 34.a | Reuse one design-run registry for CAD, Pipe PDF, XLSX, BOQ and Canvas | Shared field values/units exact before display rounding; money within 0.01 THB |
| 34.b | Review BOQ discipline, quantity, price and totals alongside CAD | Missing prices and wrong discipline remain hard FAIL; readability work cannot waive earlier BOQ issues |
| 35.a | Generate through the deployed Brief -> Design -> Documents flow | All intended current-run files appear on Documents, not only in scratch/CD artifacts |
| 35.b | Inspect inventory, Preview, Download and package errors in the mounted UI | Same export ID/hash for the same artifact; no stale-run card or incomplete ZIP shown as ready |
| 36.a | Reconcile fill/scale/readability metrics with independent measurements | The current fill discrepancy is explained or fixed; thresholds are not quietly weakened |
| 36.b | Review whole sheets plus readable details, including actual plotted fonts/CTB | Every mandatory sheet/category >=80 and no hard visual/truth failure |
| 37.a | Consolidate tests using requirement and defect coverage | Cost/coverage table approved; missing or tampered evidence still fails |
| 37.b | Run selected local/DB/native matrix before one release-candidate deployment | Scoped green results; no duplicate package generation per oracle |
| 37.c | Run live baseline + mutation, native exact-byte roundtrip and isolation/cleanup | All required jobs actually execute; cleanup only run-owned projects |
| 38.a | Run full required variation matrix once for closure | 1/2 floors, dense wet cores, orientation, 1P/3P, solar states, EV, legacy and missing-input coverage |
| 38.b | Human AutoCAD GUI layer/edit/plot/save/reopen review | Signed checklist bound to exact package hashes, not a Core Console substitute |
| 38.c | Scoped review, parity-preserving cleanup, main integration and final evidence index | Main/deployed SHA relationship proven; final verdict reflects every remaining limit |

Order: 21 -> 22 (export blocker) -> 23-27 -> 28-32 -> 33-36 -> 37 -> 38.
Work requiring formula authority review remains open in original 28I-5; a
presentation-only correction cannot close that engineering gate.

## 6. Test Budget Without False Green

### Required Coverage, Not More Independent Suites

Reuse the current pure CAD tests, model mapper tests, Documents component tests,
live file-open/e2e evidence and native runner. Add assertions/parameter cases
there before adding new harnesses. Use a single generated package per source
run for parser, semantic, visual and native consumers.

| Tier | Cases | Execution policy |
|---|---|---|
| Fast local/CI | Scale/bar truth, font fallback/long notes, aliases, room crop, paper leaders, hidden IDs, layer mapping, parser tampering | Run affected tests after each narrow change; retain cheap historical regression sentinels |
| DB integration | Legacy opening repair, source roundtrip and price/quantity mutation | Run when those owners change and before release; never test by inserting fake rows into a real project |
| Normal CD | Fresh baseline house and one revised Brief on that test project, then all required artifacts | Two design runs, one export per document per run; share registry across oracles |
| Native normal CD | Every DXF in the required baseline/mutation packages | Open/AUDIT/save DWG/reopen/AUDIT; render required changed and shared-style sheets from the same bytes |
| Closure/renderer-style change | Full existing required variation matrix and every mandatory sheet | One release-candidate cycle, not after each small local annotation change |
| Human GUI | Representative layer/edit/plot workflow plus every changed sheet family | Mandatory for phase closure and renderer/style/package changes |

Before reducing normal CD, map all old required scenarios to the new normal or
extended profiles. The existing workflow explicitly expects canonical/A/B/C;
update the producer, native consumer, drafting consumer and final anti-forgery
validator together. An absent expected scenario must fail, not become SKIP/PASS.
The broader closure gate is not replaced by two normal-CD design runs.

Do not delete a test merely because it has been green repeatedly. Removal needs
an exact replacement coverage reference and retained failure detection. Prefer
removing duplicate setup/export/native renders to deleting assertions. Record
before/after wall time, runner minutes, API/export count and requirement coverage;
do not invent a cost-saving percentage before measurement. Unchanged evidence
may be reused across oracles within one run, not relabelled as new-SHA proof.

Minimum adversarial controls:

1. Change printed scale without changing viewport, or scale geometry by 2.
2. Add a long note/UUID that would enlarge computed extents.
3. Move a paper leader to the wrong fixture or make two leaders indistinguishable.
4. Remove a source door/window or freeze its target layer.
5. Change a pipe diameter/slope, alias/source ID, or engineering status.
6. Put a BOQ row in the wrong discipline, alter its price/formula/cached total.
7. Substitute a stale ZIP or mismatch Preview and Download hashes.
8. Drop a required scenario/native report or fail test-project cleanup.

Each control must demonstrate rejection, not just check that an oracle returns
a verdict object. Keep source/truth and presentation assertions distinct so a
pretty screenshot cannot hide a numerical failure.

## 7. Live Documents Acceptance

1. Create a run-owned test project through the deployed UI and its real auth
   flow. Submit a Brief; record actual spec and design-run IDs. No direct DB
   insertion, fixture API response, or user-project modification.
2. Use Generate on Documents. Capture UI state and actual network responses.
   Assert the file catalog reflects this design run, including current PDF,
   XLSX and the canonical discipline CAD ZIP; conditional omissions are visible.
3. Create each export once. Record file name, document code, export ID, SHA-256,
   byte count and lineage in one artifact registry.
4. Verify Preview and Download fetch the same bytes for the same artifact.
   A rendered CAD PNG/PDF preview has a different hash from the DXF by nature;
   bind it to the DXF hash and render recipe instead of demanding equal hashes
   across different formats. Do not claim a ZIP inventory is a geometric viewer.
5. Open the downloaded ZIP and inspect A/E/P plus conditional S, support files,
   sheet inventories and real DXF content. Verify PDF/XLSX values against the
   same calculation/source ledgers, not the renderer's own declared truth.
6. Submit a dimensional/bathroom/orientation mutation through Brief and rerun
   Design. Verify changed and unchanged outputs appropriately; no old-run file
   may silently appear as the current result.
7. Run native checks on the downloaded DXFs. Preserve original-byte hashes;
   derived DWGs and plotted PDFs have their own hashes and parent references.
8. Prove user-B isolation and clean up only the project IDs created by this run
   after evidence capture. Any cleanup failure is a real gate failure.

## 8. Human Sign-Off And Final Decision

At actual-size A3 plot/PDF and in AutoCAD GUI, verify:

- The floor and wet-room detail are readable without extreme zoom; a measured
  scale bar and source distance agree with the printed ratio.
- Doors/windows actually show their available source geometry. Missing source
  remains a visible limitation, not a fake architectural completion.
- A person can follow each fixture label to exactly one symbol and each pipe
  reference to its schedule. No reliance on raw UUIDs or secret conventions.
- Isolate cold water, drainage, vent, openings and annotation; select a fixture
  and room context. Change a label/attribute and a pipe vertex, save and reopen.
- Edit a dimension or block using native properties/grips where supplied. Do
  not claim CAD edits automatically recalculate the server design; that reverse
  synchronization is outside this presentation task.
- Lineweights, dashes, Thai/English glyphs and warnings survive plot/save/reopen.

Record reviewer, date, file hash, sheet IDs and PASS/FAIL/comments. No generated
AI name, dummy signature or native log stands in for this human decision.

Final acceptance requires original 28I truth/shared fields 100%, every mandatory
sheet and category >=80, native/live proof, human sign-off and no REGRESSED old
defect. Structural remains NEEDS_ENGINEER_INPUT as required by the original
contract. Unknown authority clauses remain NEEDS_REVIEW. Keep both statuses
visible even when the CAD opens and looks good.

Do not merge a planning-only note to trigger an expensive deployment. Runtime
integration uses a reviewed release candidate in the existing branch, with the
required tests and a traceable deployed SHA. Final closure is not synonymous
with a merge, backend-green result, or an agent's visual opinion.

## 9. References

- Existing canonical execution checklist: `.planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md`.
- Existing handoff/review: `28I-HANDOFF.md` and `28I-REVIEW-PACKET.md` in that directory.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.
- Local Obsidian `Prototype/Detail.md` and `Prototype/DRAFT   Guideline DXF for Autocad.md`; images are composition references, not numerical product inputs.
- [Autodesk: Scaling Views in Layout Viewports](https://help.autodesk.com/cloudhelp/2021/ENU/AutoCAD-Core/files/GUID-A576A246-5D21-45C8-8C12-F1FA2F9E373D.htm): use actual viewport scaling, not border resizing.
- [Autodesk: Layouts](https://help.autodesk.com/view/ACD/2017/PLK/?guid=GUID-DF5C5E9A-113E-456E-AFC4-4CEDAEE60A78): full-size model, paper annotation and locked viewport workflow.
- [NCS V6: AIA CAD Layer Guidelines](https://www.nationalcadstandard.org/ncs6/pdfs/ncs6_clg_lnf.pdf): discipline/system hierarchy and project-specific naming disclosure; not evidence of SCAFFOLD ISO certification.
- [Verified CD run 33975818580](https://github.com/Pruek-Sang/scaffold/actions/runs/33975818580): deployed build succeeded but required live gates failed.
