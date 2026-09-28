# Phase 28I - Engineer-Takeover CAD Truth Audit And Accuracy Closure

Status: IN EXECUTION

2026-09-12 live-failure checkpoint: CD `34486228786` deployed PR #106 but
failed live E2E/file-open before native validation. The current local patch
corrects two false-negative gate assumptions and two product-data defects
without weakening expected values: site lot/plot aliases are synchronized on
explicit spec revision, and wet-core variants are actually placed on the
requested side. The exact two-floor live-B room-program shape now exports with
standard sanitary scales. Repeated sanitary zones/details use indexed
controlled view roles (`ZONE01`, `ZONE02`, `DTL01`, ...) so each viewport sees
only its own projected context; these are not room/component layers. Four local
ZIPs pass semantic validation, AutoCAD Core Console 69/69, and rendered
drafting 97/97 (minimum sheet 97.75, minimum category 88.74). The scoped
regression suite passes 179 tests. Local PostgreSQL is unavailable, and the
patch is neither committed nor deployed; Waves 28I-17, 28I-19 and 28I-20 stay
open.

2026-09-10 readability/export checkpoint: the current uncommitted patch keeps
the existing pipeline and fixes the current package contract rather than
relaxing the drawing gate.  A first controlled render (v2) failed 6 of 98
sheets when RCP content leaked into power-plan viewports and a roof annotation
leaked into the site viewport.  The failure was reproduced before the fix.
The v3 package assigns only controlled semantic view roles (`RCP`, `PWR`,
`ZONE`, `DTL`, `SITE`, `ROOF`) to otherwise canonical discipline/floor layers;
it does not create per-room, per-component, or per-sheet layers.  Current
local evidence is AutoCAD Core Console `PASS` across canonical/A/B/C with
zero open/reopen AUDIT errors and rendered drafting `PASS` for 98/98 sheets
(minimum sheet 97.75/100, minimum category 88.74/100).  Evidence remains
`LOCAL_ONLY`: exact-SHA CI/CD, deployed Preview/Download bytes, live cleanup,
and AutoCAD GUI human editability remain mandatory and open.  The next CD must
also prove the current discipline-aware ZIP manifest, DrawingSet export
lineage, and Documents generation polling fixes.

2026-09-09 execution checkpoint: approved reconciled closure detail is
`src/docs/outputs/PHASE28I_HUMAN_READABILITY_CLOSURE.md`; current evidence and
25-row baseline are `src/docs/outputs/PHASE28I_CLOSURE_EXECUTION_20260909.md`.
Continue 21 → 22 export blocker → 23–27 → 28–32 → 33–36 → 37 → 38 in the
existing worktree. Historical local COMPLETE statuses below do not close
live acceptance: CD `33975818580` on `dbbcf8b` failed CAD export/native skipped.
Canonical implementation worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
Baseline source SHA: `869c45e86f1a6c0d347876074a9df30bc2ee8b34`

## Objective

Deliver an engineer-takeover baseline, not a construction or permit set, through
one source-owned pipeline:

```text
Prompt -> Brief -> Spec -> Design Run -> Calculators -> Ledgers
       -> Drawing Models -> Canvas/PDF/XLSX/DXF -> Oracles -> Native -> Human
```

The target ZIP is discipline based: `A-ARCH.dxf`, `E-ELECTRICAL.dxf`,
`P-SANITARY.dxf`, and conditional `S-STRUCTURAL-PRELIM.dxf`. The existing
`floor-*.dxf` package remains for one compatibility cycle and cannot be called
the Phase 28I package.

## Hard Contract

- Truth and cross-artifact shared values: exactly 100% after canonical unit and
  display-rounding normalization. Coordinate export tolerance is at most 1 mm;
  money tolerance is 0.01 THB.
- Drafting: every mandatory sheet and every drafting category is at least
  80/100. Scores are never averaged across a failing sheet or category.
- Native: production bytes open, AUDIT, save DWG, reopen and AUDIT in AutoCAD.
- Human: AutoCAD GUI layer isolation, entity edits, plotting and save/reopen are
  externally signed off.
- Structural output remains `NEEDS_ENGINEER_INPUT`; no source geometry is
  invented to fill a sheet quota.
- `semantic_presence_score` is informational. It cannot produce final PASS.
- Every sheet states lineage, standards/profile versions, source status,
  assumptions/gaps and `NOT FOR CONSTRUCTION`.
- No runtime LLM or reference image may create engineering values, geometry,
  routes, prices or quantities.

## Execution Checklist

| Wave | Exit condition | Status |
|---|---|---|
| 28I-0 | Freeze source SHA, deployed artifacts and existing native evidence | COMPLETE |
| 28I-1 | Old-defect matrix classifies FIXED/PARTIAL/UNPROVEN/REGRESSED | COMPLETE |
| 28I-2 | Versioned authority registry; nonofficial sources are reference only | COMPLETE |
| 28I-3 | Semantic score split from truth/drafting/native/human final gate | COMPLETE |
| 28I-4 | Prompt/Brief/Spec provenance proves no field first appears in renderer | PARTIAL_LOCAL |
| 28I-5 | Formula authority and independent recompute report | TRUTH_PASS_AUTHORITY_NEEDS_REVIEW |
| 28I-6 | Unit/rounding/conversion audit | LOCAL_COMPLETE |
| 28I-7 | Package/file/sheet/truth/gap contracts embedded in delivered ZIP | LOCAL_COMPLETE |
| 28I-8 | WCS, origin, orientation, scale, styles, layers and title blocks | LOCAL_AUTOMATED_PASS_NEEDS_HUMAN_LIVE |
| 28I-9 | A-ARCH discipline package from source architecture model | PARTIAL_CI_DB_PASS_LIVE_PENDING |
| 28I-10 | E-ELECTRICAL package with plan/SLD/schedule parity | LOCAL_COMPLETE_NEEDS_LIVE_HUMAN |
| 28I-11 | P-SANITARY floor plans/riser/schedules with route parity | LOCAL_TRUTH_DRAFTING_NATIVE_PASS_NEEDS_LIVE |
| 28I-12 | Conditional structural preliminary package with visible gaps | LOCAL_CONTRACT_COMPLETE_NOT_GENERATED_NO_SOURCE |
| 28I-13 | Canvas/PDF/XLSX/DXF exact parity | NEEDS_LIVE_ARTIFACT_REGISTRY |
| 28I-14 | Discipline split delivered; legacy retained one deployment | LOCAL_COMPLETE_V2_NAMESPACE |
| 28I-15 | DWS/style/parser/reference/editability/native automation | LOCAL_COMPLETE_NEEDS_DEPLOYED_BYTES |
| 28I-16 | Rendered layout clipping/readability/lineweight rubric | LOCAL_AUTOMATED_PASS_HUMAN_UNPROVEN |
| 28I-17 | Human AutoCAD GUI sign-off | PENDING |
| 28I-18 | Variation and tamper matrix | LOCAL_ABC_PASS_EXTENDED_MATRIX_OPEN |
| 28I-19 | Exact-SHA deploy and live UI/Preview/Download/native evidence | PENDING |
| 28I-20 | Post-parity refactor, review packet, handoff and main merge | PENDING |

## Readability Correction Track

This track is deliberately narrower than a renderer rewrite. It corrects the
paper-space defects observed in the native AutoCAD plot while preserving the
source-owned model-space geometry. Its evidence is local until Wave 28I-19
proves the same bytes through the deployed UI.

| Sub-wave | Scope | Status | Evidence / remaining boundary |
|---|---|---|---|
| 28I-8a | Pin A3 plot settings, margins and printable rectangle before viewport calculation | COMPLETE_LOCAL | A3 `420 x 297 mm`, direct DXF margin reads and a negative viewport-margin test prevent printer-default clipping. |
| 28I-8b | Use per-sheet viewport policy rather than shrinking source geometry around title metadata | COMPLETE_LOCAL_NEEDS_DEPLOYED_BYTES | P-201/P-202 request `1:50`; oversized floors retain a 1:75 overview and emit source-backed sanitary coordination zones at `1:50`. Current wet rooms emit `1:25` details. Crop geometry, true north and fixture coverage are checked within 1 mm. |
| 28I-8c | Move sanitary labels from model-space congestion to Paper Space callout rails | COMPLETE_LOCAL | Fixture leaders and short aliases keep source ID/status in XDATA. Route geometry remains editable in Model Space while printed route IDs/diameters/slopes are referenced to P-602, avoiding duplicate leader bundles. Legends define `CW`, `DR`, `VT`, `WC`, `LAV`, `SHR`, `FD`, `KS`. |
| 28I-8d | Remove plot-visible raw design-run/export UUIDs and hashes | COMPLETE_LOCAL | IDs remain invisible title-block attributes plus manifest/XDATA; a tamper test fails visible raw UUID/hash text. |
| 28I-8e | Preserve valid preliminary provenance in plotted title blocks | COMPLETE_LOCAL | `calculated`, `derived_preliminary`, `explicit_design_input` and `profile_default` display as `preliminary`; unknown/missing remains `needs_data`. |
| 28I-14a | Use discipline-owned v2 target layers in new packages without breaking the legacy floor package | COMPLETE_LOCAL | New P package targets `P-PIPE-*`, `P-FIXT`, `P-RISER`, `P-ANNO`; new structural package targets `S-*`. Source `S-*`/`C-*` lineage remains XDATA and the legacy floor DXFs retain their old layers for one compatibility release. |
| 28I-9a | Fail closed when architecture source lacks site, roof, sections, door or window geometry | COMPLETE_LOCAL | Omit unsupported sheets or emit blocking `EngineeringGap`; never synthesize door/window geometry to improve a score. |
| 28I-9b | Confirm actual project materialization supplies door/window lineage and level/opening dimensions | CI_DB_PASS_LIVE_PENDING | Run Design rematerializes a legacy source model that has complete walls but no door while preserving protected user/engineer rooms. Both real-PostgreSQL recovery tests passed in CI run `33913866714`; production project proof remains open. |
| 28I-10a | Verify electrical legend, plan, SLD and schedule expose the same circuit/device IDs and field values | PENDING_LIVE | Local parity exists; deployed Preview/Download must use the same export hash. |
| 28I-11a | Verify sanitary plan, riser and schedules share fixture/route IDs, diameter, slope and flow direction | LOCAL_PASS_PENDING_LIVE | SanitaryRouteModel owns aliases; plans keep route entities/XDATA and reference P-602 for route fields. CAD/PDF/XLSX local parity and complete PDF slope labels pass; routes, formulas and source quantities are unchanged. |
| 28I-13a | Build one deployed artifact registry for Canvas/PDF/XLSX/DXF Preview and Download | PENDING | This is the next correctness gate after a scoped commit/deploy. |
| 28I-17a | Perform GUI human editability walkthrough | PENDING | Isolate layers; edit MText/DIMENSION/BLOCK/polyline; move a fixture; plot, save, reopen and record results. |

The local readability track does **not** prove construction readiness,
production bytes, human GUI editability, BOQ correctness or cross-artifact
parity. Those remain separate gates above.

## Approved 28I-21 Through 38 Tracking

The 2026-09-05 table below is a historical checkpoint, not the current
acceptance verdict. The 2026-09-27 delta after the table supersedes its
CI/PR and native-evidence status. Neither checkpoint closes Phase 28I.

Checkpoint: 2026-09-05. Implementation remains in the existing canvas-detail
worktree on `codex/phase28-engineer-ready-cad`. Product implementation commit
`917f34f` and origin/main integration commit `ddcb866e` are pushed to PR #102;
the current patch aligns stale CI oracles without changing runtime code.
`LOCAL_PASS` never means deployed or engineer-approved.

| Wave | Verified work | Remaining exit condition | Status |
|---|---|---|---|
| 28I-21 | Existing branch/worktree and old evidence retained; observed scale/alias/hidden-gap defects recorded; product implementation committed as `917f34f` | Final exact-SHA CI/CD identity | COMPLETE_IMPLEMENTATION |
| 28I-22 | Red assertions reproduced cross-sheet alias drift, empty zones, clipping, route-leader congestion and missing opening-gap captions; seeded mutations fail | Rerun exact-SHA CI after oracle alignment | CI_REPAIR_IN_PROGRESS |
| 28I-23 | Compact A3 information band and drawing/rail zones | AutoCAD GUI engineer plot review | LOCAL_AGENT_VISUAL_REVIEW |
| 28I-24 | Standard scale and 0/90-degree solver preserves WCS; oversized sanitary floors emit useful source-backed 1:50 zones, not empty floor tiles | Deployed-byte and GUI proof | COMPLETE_LOCAL |
| 28I-25 | All 98 current rendered sheets report no text below 2.5 mm | Prove broader real-project/style coverage | LOCAL_MATRIX_PASS |
| 28I-26 | External fixture rails use actual WCS-to-paper anchors; route fields reference P-602 instead of crossing the plan | Human leader/room/symbol GUI sign-off | LOCAL_AGENT_VISUAL_REVIEW |
| 28I-27 | Source-owned fixture/route references; printed CAD/PDF and fixture XLSX agree locally | Live artifact registry | PARTIAL_LOCAL |
| 28I-28 | Missing opening classes are detected in source model | Production project lineage | CI_DB_PASS_LIVE_PENDING |
| 28I-29 | Missing doors/windows produce explicit gaps; no invented geometry | Live proof that deterministic materialization repairs AI preliminary rows without changing protected geometry | CI_DB_PASS_LIVE_PENDING |
| 28I-30 | Source door/window layers are retained when present; A/E/P context sheets inherit missing-source warnings. DXF now plots no invented door leaf/arc when the persisted swing is absent or unsupported; missing width/swing blocks final status. | Source-complete real project, deployed-byte plot and GUI symbols review | PARTIAL_LOCAL |
| 28I-31 | P plumbing/S structural namespace with legacy source XDATA | Validate all layer/style edge cases; this is a SCAFFOLD profile, not ISO certification | LOCAL_ONLY |
| 28I-32 | Plot-visible UUID/hash removed; full identity retained in manifest/XDATA/invisible attributes | Live same-byte preview/download proof | LOCAL_ONLY |
| 28I-33 | Local exact fixture/route fields, IDs, coordinates, useful-zone coverage and alias oracles; duplicate decorative sanitary fixtures removed | DB/live source round-trip | PARTIAL_LOCAL |
| 28I-34 | PDF/XLSX/CAD fixture alias parity; PDF no longer truncates slope ratios | BOQ/Canvas/complete artifact registry proof from one deployed run | PARTIAL |
| 28I-35 | Documents verifies required proofs, schemas, file/sheet/gap/omission inventories and bytes/hash; CI-compatible browser-crypto harness passes all 57 Documents tests and the full frontend suite passes 163/163 with coverage | Mounted UI/live/independent API lineage and actual CAD-content proof remain open | PARTIAL_LOCAL_CI_RERUN_PENDING |
| 28I-36 | Semantic score remains informational; independent v26 drafting gate evaluated 98/98 sheets at 100 with no clipping/collision/raw-ID failure; human review rejected and removed duplicate wet-room labels that the automated score missed | Human and deployed-live gates | LOCAL_AUTOMATED_PASS |
| 28I-37 | v26 variation tests pass; AutoCAD 2026 Core Console produced 69/69 native assertions and rendered 98 sheets from the same four ZIP hashes | Exact-SHA CI/live and human GUI evidence; no tests removed yet | LOCAL_NATIVE_PASS |
| 28I-38 | Existing worktree/branch preserved; implementation pushed and PR #102 open; CI run `33913866714` exposed stale test contracts, not accepted as green | Commit oracle alignment, obtain exact-SHA green CI/CD, then merge PR #102 | CI_REPAIR_IN_PROGRESS |

### 2026-09-27 Delta On The Same 28I Track

Work remains in `D:\Linux_Work\SCAFFOLD_canvas_detail` on
`codex/phase28-engineer-ready-cad`; PR #115 carries the scoped renderer,
Canvas and evidence-transport changes. CI success on an earlier commit does
not certify later patches. The exact final HEAD still requires CI and CD.

| Work items | Evidence now | Remaining gate | Status |
|---|---|---|---|
| 21-23 | Old plots and local exports are tied to their own run/export/hash; A3 bands and full-name callouts are implemented. Architectural room DIMENSION entities remain in A-ARCH but are not duplicated on the sanitary overlay, where they crossed room names. Obsidian guidance was compared against rendered sheets. | Deployed-byte and human GUI comparison at the same sheet scale | PARTIAL_LOCAL |
| 24-25 | Model WCS remains 1:1 mm; sanitary 1:50 plans, 1:25 details and oversized-plan fallback are locally tested. | Native plot and font/long-name proof for final HEAD | PARTIAL_LOCAL |
| 26-27 | Four-sided source-owned English labels with secondary schedule references are implemented. A native P-201 inspection found a room label crossing fixture/pipe geometry despite a prior semantic PASS; the room placer and an independent rendered gate now treat both as obstacles. | Final-HEAD native plot and live source/alias parity | PARTIAL_LOCAL |
| 28-30 | Missing opening facts remain explicit `ARCH_DOOR_SOURCE_GAP`; no door or swing is fabricated. | Real source-complete project and live plot | SOURCE_GAP_DECLARED |
| 31-33 | Discipline/floor/view layers and XDATA identity remain; fixture geometry is separate from schematic decoration. | Human isolate/edit and live quantity-neutrality proof | PARTIAL_LOCAL |
| 34-35 | White Canvas and selected-run query key are implemented; Documents inventory retains ZIP/PDF/XLSX and manifest-only preview wording. | Live Generate -> Files -> Preview -> Download on one run/export and account isolation | PARTIAL_LOCAL |
| 36 | Existing drafting oracle now hard-fails a room label crossed by source fixture, sanitary route or dimension-line geometry; mutation controls and generator integration tests pass locally. | Final-HEAD native rendered score and anti-forgery on deployed bytes | PARTIAL_LOCAL |
| 37-38 | Dedicated private GCS bucket and WIF fallback are provisioned. GitHub Actions remains primary; fallback occurs only after a real artifact upload failure. Local GCS upload/download verifies hash/generation. PR #115 is open. | Final-HEAD CI, guarded merge to main, then exact-main-SHA CD/OIDC, live/native/human gates before Phase closure | NEEDS_EVIDENCE |

No source-gap, skipped live step, old native verdict or semantic-presence score
may be promoted to an engineer-ready PASS. The GCS cost envelope and
retention settings are evidence-specific, not a billing hard cap.
The focused local CAD suites passed 84/84 on 2026-09-27; this is not a substitute
for the exact-HEAD CI suite or live UI and native deployed-byte gates.

### 2026-09-27 Adjacent-Room Drafting Follow-Up

- The prior full native-rendered report failed 12 sheets despite native
  open/AUDIT success. Architectural room labels crossed schematic fixtures and
  room dimensions; electrical context also exposed decorative A-FIXT overlays.
- The scoped CAD patch freezes A-FIXT only in E/P viewports, keeps source
  entities in Model Space, repositions room labels within their source bounds,
  gaps architectural grids around labels, and places room dimensions on the
  side with fewer neighboring-room intersections. Dimension measurement points
  and source IDs are unchanged. No calculator, Brief, PDF, XLSX, or Canvas
  business logic changed in this follow-up.
- Current local canonical/A/B/C ZIP hashes: canonical
  `8a471542262b73f8e1e47540a2d9b9d0ef136eac5f56fa827374cfc717efa81f`,
  A `6eba966c1716a52002a2ce1d3a165c3a5d119d10f8eecad6d1977db81c2830bf`,
  B `a31ecf45c173aee9c4bd10eee9066ce0e7361ad709b871a762c3b14ae53b82eb`,
  C `e9435eb43e23466a479a8bb47c791d54fe4e316560e43189e865f5518e61efb5`.
- AutoCAD 2026 Core Console local round-trip passed 69/69 assertions on those
  ZIPs. The native-rendered drafting report passed 100/100 sheets, minimum
  total score 97.56 and minimum category score 87.82. These scores test
  drafting/readability metrics, not construction readiness or reference-image
  similarity. The B A-202 native plot was inspected after the bathroom
  dimension moved out of Bedroom 2.
- Exact-commit CI/CD, deployed UI Files/Preview/Download bytes, live cleanup,
  GCS failover, and human AutoCAD GUI editability remain mandatory evidence.
  Phase 28I remains `NEEDS_EVIDENCE`; do not merge from local results alone.

The current canonical/A/B/C CAD packages emit 2/2/3/4 source-room-bound details,
all at actual viewport scale 1:25. Missing boundaries cause explicit omission
gaps rather than a silent scale reduction. An oversized wet room with fixture
coordinates is subdivided into source-backed 1:25 details; without coordinates
it fails closed with a visible engineering gap. Detail geometry and crop
register to the same WCS as the parent plan; fixture copies and aggregate room
coverage are checked.
Oversized floor plans now retain an overview and emit 0/1/1/2 useful sanitary
coordination zones at 1:50 for canonical/A/B/C. Zone bounds derive from fixture
rooms and route vertices, so an empty architectural tile cannot satisfy the gate.
Wet-room detail titles own the room name; duplicate model-space room labels are
suppressed only on detail sheets so Paper Space fixture leaders cannot cross
them. Floor-plan labels and all source boundary/XDATA remain intact.

The whole-room decorative-fixture suppression was overbroad: it removed kitchen
counters/stoves. The corrected predicate matches room plus fixture type, with
preservation and deletion-tamper tests. Details also had a shadowed room selector;
a same-floor multi-room regression test caught and now guards that correction.
The four-direction matrix additionally caught a neighboring-room fixture
leaking into a detail crop. Detail fixture selection now follows the contracted
room; wall/opening context is retained. The north arrow stays inside the crop.

Test-cost audit: normal CD still invokes the complete file-open suite and the
native runner still requires canonical/A/B/C. Consolidation must update the
producer scenario profile, native consumer, rendered evidence and anti-forgery
aggregator together, with requirement/negative-control coverage retained.
No test removal or workflow reduction was made in this checkpoint. Local v26
evidence is bound to four ZIP SHA-256 values in `28I-HANDOFF.md`. The product
implementation is committed, but these local ZIPs are still not deployed-byte
evidence and cannot satisfy the live or human gates.

The existing derived route builder numbers route IDs in fixture input order.
The new alias reordering test covers a frozen source model and renderer crops;
it does not claim upstream reordered input produces identical route IDs.

Layer convention references: [NCS layer hierarchy](https://www.nationalcadstandard.org/ncs6/pdfs/ncs6_clg_lnf.pdf)
and [Autodesk viewport scaling](https://help.autodesk.com/cloudhelp/2021/ENU/AutoCAD-Core/files/GUID-A576A246-5D21-45C8-8C12-F1FA2F9E373D.htm).
NCS describes P as Plumbing and S as Structural. SCAFFOLD abbreviations and
`ANNO` groups are project conventions; they must not be labelled ISO 13567
conformance without a separate compliance audit.

## Latest Checkpoint

### 2026-09-27 Room-label false-green follow-up

- A stricter rendered oracle found 15 sheets with a room label crossed by a wall
  or a Paper Space sanitary leader even though the earlier native and drafting
  gates were green. This was a real readability defect, not an engineering
  formula change.
- Sanitary plan and zone room names now use source-linked Paper Space rails;
  the room boundary remains editable in Model Space. Architectural room-label
  placement includes source wall segments as obstacles. The independent gate
  checks visible wall/leader intersections and exact paper-name equality to
  the source room name. For source-plan zones, the validated source crop, not
  the larger A3 viewport, determines which room owns a required label.
- Wrong or deleted room names fail the mutation test. The local current-code
  packages are in
  `C:\Users\Welcome\AppData\Local\Temp\scaffold-p28i-room-rail-final-20260927`;
  canonical/A/B/C ZIP SHA-256 values are respectively
  `b6bf1fb24dac9cede537c05263de70b01c662ba230ed966c77ffb11e9efb2a1a`,
  `04ed68a727d66570d6b2d0524333c64bf38e35443bb77f28da22ad6c3e55ef44`,
  `29b1fa729c07cc2ae3465329e273a922d7bc4b1884471cfd82058b280f78a8ae`,
  and `21b84162378a72ed4c2c5768c5675264dc96f9d0c26e07b0595d4a57f04c1df4`.
- On those exact local ZIP bytes, AutoCAD Core Console passed 69/69 assertions
  and the independent rendered gate passed 100/100 sheets (minimum sheet
  97.56; minimum category 87.82). Drafting unit tests passed 56/56, MEP DXF
  mapper tests passed 22/22, and scoped mypy/Ruff passed. These are synthetic
  local sources; the package's cross-artifact verdict remains `NEEDS_EVIDENCE`
  because no paired floor-plan PDF was supplied.
- The new source changes still need exact-commit CI, same-run production
  Files/Preview/Download proof, deployed-byte native rerun, GCS failover proof
  after a real Actions upload failure, and human AutoCAD GUI edit/plot sign-off.
  Do not merge or mark 28I complete from the local score.

## Boundaries

### 2026-09-28 Paper callout clearance checkpoint

- PR #115 CI run `36323026517` passed on `8f9aac3`; its `trigger-cd` job
  correctly skipped for a pull request. It is not production live evidence.
- Native inspection of P-201 still found adjacent two-line sanitary labels only
  about 1 mm apart. A stricter independent Paper Space oracle requiring 2 mm
  measured separation failed 17 sheets from the prior four local ZIPs before
  the renderer change. The pure placement helper now reserves 9.5 mm pitch
  instead of 7.5 mm; it does not change the DrawingSet or engineering values.
- Current synthetic canonical/A/B/C ZIP hashes are respectively
  `1139c839189ec3b0dcbac9c246dab0cc9ffa8cdc262645a5075ba864cade45ab`,
  `abe015811397f3f7edcda4530c15d3320319431ac12c570cb434f81aac5e5258`,
  `42ab42e0bd173b693498b5a0594394fe45e761597945b92de3cbc227f34d92e8`,
  and `58e4b7cd652d6915743afe0ee31ffd3b7411c7a2ba9ced908d4b65fd7b36ba82`.
  AutoCAD Core Console passed 69/69 assertions on those bytes; native-rendered
  drafting passed 100/100 sheets, minimum sheet 97.56 and category 87.82,
  with zero P-201 paper callout collisions. Local MEP mapper tests passed
  22/22; drafting contracts passed 57 tests, while four additional DB-fixture
  tests could not start because local PostgreSQL refused connections.
- This does not close Phase 28I. Exact-new-SHA CI, deployed same-byte UI
  Files/Preview/Download, live/native proof, paired Floor Plan PDF/DXF and
  human AutoCAD GUI edit/plot sign-off remain required. Keep
  `FINAL_NEEDS_EVIDENCE`.
- A subsequent paired local probe found a separate overall-width drift:
  the DXF dimension used source room and wall-segment bounds (10,000 mm),
  while the PDF used only room bounds (6,200 mm). A red-before regression now
  requires `verify_dxf_zip_quality` to compare the same input's PDF and DXF.
  The PDF bounds use the same room+wall extent source; canonical/A/B/C paired
  local probes pass. This proves numeric dimension parity for those synthetic
  inputs only. The PDF still needs independent wall/opening visual coverage
  and deployed export-byte proof; do not elevate the final verdict.

- Do not rewrite `dxf_generator.py` wholesale or refactor it together with
  `dxf_architectural_views.py`.
- Do not modify a calculator formula solely because an old standard name is
  present. First bind an authority clause and add an independent regression
  fixture.
- Do not add a database migration without a tracked `DB_GAP_CONFIRMED` record.
- Do not alter Pipe Layout PDF unless exact ledger parity proves a regression.
- HVAC, fire protection and geotechnical CAD are unsupported in this phase and
  must be reported rather than synthesized.

## 2026-09-28 Persisted Floor PDF Wall/Opening Follow-Up

- The paired-dimension fix did not make the Floor Plan PDF visually equivalent
  to CAD: persisted rooms were still drawn as filled/stroked rectangles, with
  no source wall thickness or opening gaps. A red-before PDF vector test
  reproduced the missing 1,200 mm window gap on a 1:50 source-backed sheet.
- Wall intervals/faces now come from one pure geometry helper shared by the
  existing DXF wall contributor and Floor Plan PDF. PDF fills persisted room
  polygons, then plots wall faces, source windows and door thresholds. It draws
  a door leaf/arc only when persisted swing fields are valid. One-room overall
  dimensions are not duplicated as room dimensions.
- Local architectural, CAD-contract and MEP-mapper regression: 103 passed.
  Existing Floor Plan PDF generator selection: 3 passed. Scoped mypy passed.
  Structured comparison of old/new DXF A-WALL/A-DOOR/A-WIND entities found
  equal geometry and counts on both canonical floors. Rendered PDF visual
  inspection confirms the gap, wall faces and single overall labels for this
  synthetic one-room fixture only.
- 28I-13 and 28I-34 remain PARTIAL_LOCAL: no multi-room human readability
  verdict, one-run deployed PDF/DXF/Canvas registry, production-byte native
  round-trip, or AutoCAD GUI sign-off was obtained from this local repair.
  Final Phase 28I verdict remains `NEEDS_EVIDENCE`.
- The local synthetic native rerun on code SHA `0d8cef2` produced four ZIPs
  (canonical/A/B/C) and AutoCAD Core Console passed 69/69 assertions, including
  AUDIT, DWG round-trip and plots. Canonical ZIP SHA-256:
  `980a9ebd5c7fd9c5b80915c4ad1d9c9a6b7decedbcc58706c7b6aef7337ff374`.
  The plot still declares an architecture door source gap; the native result
  does not replace a source-complete real-house or GUI review.
- CI Required `36396760629` passed on `9fede13` (the PDF wall/opening and
  native-evidence commits). A subsequent five-room Scenario A PDF visual
  inspection found its source room subdivisions too faint when only persisted
  walls were stroked. The PDF now draws only interior source-polygon boundary
  edges as thin dashed lines and labels them `not walls`; exterior room edges
  are omitted so they cannot bridge a source window/door gap. Focused tests
  prove the partition is plotted while exterior edges are not. This follow-up
  still requires CI on its new SHA and does not close readability/live gates.

### 2026-09-28 Paired PDF dimension-oracle checkpoint

- A red-before mutation showed `verify_dxf_zip_quality` returned `PASS` for a
  two-page PDF containing only expected dimension numbers, with no plan or
  plotted dimensions. The old extractor searched the whole PDF for each floor.
- The cross-artifact gate now accepts only Floor Plan PDF candidates. It checks
  each page's level title, outermost horizontal/vertical overall dimension
  label, adjacent drawn stroke, and stroke length under the printed scale
  against the source map. Room-label extraction is limited to the matching
  floor page. The logic lives in the existing PDF trace module.
- Numeric-only and swapped-page mutations now fail. Paired generator output
  still passes. Focused paired tests passed 24/24 after page scoping; broader
  CAD/MEP tests passed 50/50 before that final change. No calculator, PDF/DXF
  renderer, API or production data changed.
- This does not prove every room dimension's geometric anchor, PDF wall parity,
  a source-complete real project, or Production Preview/Download bytes. Native
  deployed-byte and AutoCAD GUI evidence remain open. Final verdict remains
  `NEEDS_EVIDENCE`.

### 2026-09-28 Room-dimension trace follow-up

- A second red-before mutation removed a 5,000 mm room-width label while the
  same number remained elsewhere on the PDF page; the paired gate still said
  `PASS`. The PDF trace verifier now projects each source room bound from the
  DrawingSet through the independently measured overall strokes and checks
  horizontal/vertical dimension labels at that room's edges. Malformed drawing
  model evidence returns `FAIL` rather than crashing the oracle.
- Focused dimension tests passed 14/14; related cross-artifact tests passed
  19/19. Local canonical and Scenario A paired PDF/ZIP bytes passed the updated
  verifier; these are synthetic artifacts, not deployed export bytes. No
  renderer, calculator or export endpoint was changed in this follow-up.
- CI Required run `36402676666` for prior SHA `800e418` did not execute any
  steps: GitHub annotated the jobs with an Actions budget block. GCS evidence
  storage fallback does not replace Actions runner budget. Do not count this
  CI run, local pairs or native screenshots as live Phase 28I acceptance.
