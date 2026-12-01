# Phase 28I Review Packet

## 2026-09-21 Sanitary Semantic Determinism Repair

Status: `LOCAL_PASS / LIVE_NEEDS_EVIDENCE`. CD run `35487384223` deployed
`dc525403cf91cdad466d8b384e161788c27be2b7`, but the required variation gate
failed repeat-scenario semantic determinism. This remains a CD failure.

Production full-sequence RCA recreated scenarios A/B/C/D/F/E/G through the
deployed API. Scenario C and repeated scenario G had equal engineering facts,
fixture/route geometry, dimensions, counts and calculation semantic result,
while 53 newly materialized fixture/route source-row UUIDs differed. The
PIPE-LAYOUT semantic hashes differed solely because linked persistence IDs were
still present in the route-model hash material. Evidence is stored at
`scratch/acceptance-runs/phase28i-cd-35487384223-full-sequence-rca/variation-rca-full-sequence.json`.
All six run-owned diagnostic projects were deleted and verified absent.

The scoped repair changes only `sanitary_route_model.py` and its service tests:

- `model_hash` now uses a versioned, canonically sorted projection of engineering
  room, fixture, node, route, annotation and semantic source facts.
- Raw room/fixture/route IDs and full source references remain in the exported
  payload for audit, XDATA and cross-artifact traceability.
- Fixture and route display IDs sort by floor, engineering placement, system
  and stable human references; persistence UUID is only a final tie-breaker for
  otherwise indistinguishable duplicates.
- No Brief, calculator formula, pipe diameter/slope, renderer, BOQ, PDF, XLSX
  or DXF geometry rule changed.

Verification in `D:\Linux_Work\SCAFFOLD_canvas_detail`:

| Requirement | Evidence | Status | Remaining gap |
|---|---|---|---|
| Persistence IDs do not alter semantic hash | New regression failed before repair and passes after repair | `LOCAL_PASS` | Deployed C/G proof |
| Human fixture/route IDs are stable | New reversed-ID regression failed before repair and passes after repair | `LOCAL_PASS` | Deployed artifact inspection |
| Sanitary route model regression | `13 passed` | `LOCAL_PASS` | CI environment |
| DrawingSet and MEP DXF integration | `35 passed` | `LOCAL_PASS` | Full DB/live matrix |
| Scoped Python lint | Ruff passes changed source/test files | `LOCAL_PASS` | Full backend gate belongs to CI |
| Live acceptance | CD `35487384223` failed; replacement SHA not deployed yet | `NEEDS_EVIDENCE` | Exact-SHA deploy, variation, native and final gates |

GitHub Actions artifact uploads in run `35487384223` also failed while account
storage quota was recalculating after disposable cache cleanup. A replacement
CD run must upload fresh evidence successfully; local files cannot substitute
for the required live packet.

2026-09-09 current status: IN EXECUTION / LIVE CAD EXPORT FAIL. PR #102/#103
are merged; CD `33975818580` on `dbbcf8b` failed required live gates and skipped
native. The current scoped execution packet and 25-row matrix are in
`src/docs/outputs/PHASE28I_CLOSURE_EXECUTION_20260909.md`. September 5 local
evidence below is historical and does not establish current acceptance.

Status: `LOCAL_NATIVE_DRAFTING_PASS / FINAL_NEEDS_EVIDENCE`. Updated 2026-09-05.
Earlier v6/v7 counts, hashes and broad LOCAL_PASS claims are superseded.

## Task Identity

Artesia, existing canvas-detail worktree and phase28 branch. Product commit
`917f34f` and origin/main integration commit `ddcb866e` are pushed to PR #102;
the current patch is test/evidence alignment only. Scope remains ALL Phase 28I
and approved 28I-21--38. No new worktree, DB cleanup or main worktree edit.

## Authority References

- `AGENTS.md`, ROADMAP, STATE and canonical `28I-PLAN.md`.
- Approved user attachments `33da3d1b-ce87-4b99-a882-767845e90c51/pasted-text-1.txt`
  and `pasted-text-2.txt`; their full objective remains open.
- Personal Obsidian `Prototype/Detail.md` and DXF Guideline.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`,
  `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`,
  `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.
- Source DrawingSet, SanitaryRouteModel and generator contracts.

## Acceptance Contract

All R rows are MUST. Local proof does not satisfy live/native/human requirements.
Construction/permit readiness and invented engineering geometry are NON_GOALS.

| Requirement | Current implementation | Remaining acceptance |
|---|---|---|
| R1 Preserve Brief -> calculators -> models -> exports | No calculator changes; aliases owned by sanitary model | Real project and full artifact round-trip |
| R2 Cross-artifact truth | CAD/PDF/fixture XLSX aliases; complete PDF slope labels | BOQ/Canvas/live parity and authority clauses |
| R3 No duplicate fixtures or context loss | Type+room filter; kitchen preservation and deletion mutation | Native visual/live review |
| R4 One or more 1:25 details per source wet room | Current details 2/2/3/4; oversized rooms subdivide from fixture coordinates and fail closed without them | Prove deployed real-project behavior |
| R5 Human-readable drafting | 1:50 floor target; source-backed 1:50 zones for oversized plans; fixture rails; P-602 route reference; compact titles; hidden raw IDs | Real-project breadth and human GUI gate |
| R6 Honest opening lineage/gaps | Missing-source warnings propagate to A/E/P and UI; legacy no-door models trigger deterministic rematerialization without overwriting protected geometry; both DB recovery tests pass in CI | Live persisted opening proof |
| R7 Genuine Documents delivery | Actual ZIP sizes/hashes; scale/twist/gaps; proof/inventory bypass tests pass locally | Responsive/live evidence |
| R8 Native/rendered evidence | v26: 69/69 native assertions and 98/98 rendered sheets; minimum score/category 100; duplicate detail room label removed after human image review | Deployed bytes and human GUI sign-off |
| R9 Exact SHA/live/cleanup/human | NEEDS_EVIDENCE | Implementation is committed, but CI repair, deploy, live cleanup and GUI sign-off remain open |
| R10 Safe refactor/consolidation/merge | Existing files reused, no tests removed | Requirement dedup proof, final review, PR merge |

## Changed Files

| Scope | Files | Reason |
|---|---|---|
| Source references | sanitary_route_model.py, mep_dxf_mapper.py | Single model-owned aliases, full source IDs retained |
| Projection | dxf_generator.py, discipline_dxf_package.py, drawing_conventions.py | Typed decorative glyphs, precise filter, per-room crop and fixed-scale policy |
| Contract/truth | cad_package_contract.py, cad_truth_gate.py | Room-bound sheets, omissions, source gaps and actual printed parity |
| PDF/XLSX | pipe_layout_generator.py, schedule_generator.py | Alias parity and proven truncated-slope repair; no quantities changed |
| Frontend | DocumentPreviewModal.tsx, DocumentsPage.test.tsx, documentsCatalog.ts, styles.css | ZIP/lineage/status verification and package naming |
| Tests/evidence | Existing Phase 27/28 service tests and local package script | Seeded failures and same-input artifact generation |

Other dirty workflow/native/architecture files predate this checkpoint.
Inspect the full diff before staging; do not stage unrelated caches/evidence.

## Evidence Matrix

| Requirement | Verification | Status | Gap |
|---|---|---|---|
| R1-R3 | backend-fast-regression.junit.xml: 82 passed | LOCAL_ONLY | DB integration excluded |
| R3-R5 | backend-cad-regression.junit.xml plus corrected wet-room focused rerun | LOCAL_ONLY | Not full Phase acceptance |
| R4-R5 | Current ZIP readback: details 1:25; oversized floor zones 1:50; no empty zones | LOCAL_ONLY | Fixture inputs, not production |
| R7 | Full frontend coverage run 163/163; DocumentsPage 57/57; tsc, scoped ESLint and Prettier pass | LOCAL_ONLY | Mocks not real CAD-content proof |
| R8 | phase28i-native-readability-v26 | LOCAL_PASS | Core Console/agent image review is not engineer GUI approval |
| R9-R10 | PR #102 open; CI `33913866714` failed stale test contracts now aligned locally | NEEDS_EVIDENCE | Next exact-SHA CI/CD and live gates required |

## Verification Log

- Backend fast regression: 82 passed. Backend CAD regression executed 75 tests:
  74 passed initially, one obsolete paper-limit expectation failed, then the
  corrected fail-closed expectation and subdivision test both passed.
- Sanitary zone/rail tests: red defect proof plus corrected green; focused
  matrix 2 passed including canonical/A/B/C generation.
- Scoped backend Ruff passes. Mypy reports five `no-any-return` findings on
  unchanged HEAD lines; no new Phase 28I type error was introduced.
- Frontend CI-equivalent Vitest with coverage: 163/163 passed across 17 files;
  DocumentsPage 57/57. TypeScript, scoped ESLint and Prettier pass.
- CI `33913866714` ran the real PostgreSQL semantic job: both legacy room and
  opening recovery tests passed. The job later failed 17 stale test contracts;
  current alignment updates the fixture display ID, checks hidden/XDATA audit
  lineage, and consumes the canonical layer registry instead of a copied list.
- Local PostgreSQL is unavailable because Docker Desktop is not running. The
  title-block test passes locally, and all nine Batch-B positive generator
  assertions pass when invoked directly without the session DB fixture.
- Native v26 uses local DXF -> AUDIT -> DWG -> reopen -> AUDIT and plots every
  contracted layout. It passed 69 assertions. Independent drafting evaluation
  consumed the same four ZIP hashes and 98 PNGs; all 98 sheets passed at 100.
  Runner HEAD metadata cannot establish committed-source identity for dirty bytes.

## Visual And Runtime Evidence

Current artifact index, hashes and counts are in `28I-HANDOFF.md` and
`scratch/acceptance-runs/phase28i-local-current/package-probe.json`.
Canonical ZIP SHA-256:
`ca3b6170e20af73187f7e3e4d58fd93937e2230d9f636900f10fdac310d79e5d`.

Do not reuse v15/v6 native/render results after changing current DXFs.
No current GUI or deployed-byte proof exists for this implementation.

## Known Risks

- Whole-room decorative suppression deleted counters/stoves. Red preservation
  test proved it; current filter matches source room AND fixture type.
- Initial detail selector shadowed its argument and selected the last room.
  Same-floor selection test reproduced the error and guards the correction.
- P-702 initially reduced to 1:50. Current emitted details are constrained to
  1:25; oversized rooms subdivide from fixture coordinates and fail closed when
  those coordinates are absent.
- Automated v25 drafting scored wet-room details at 100 while a room label was
  visibly crossed by a Paper Space leader. Human inspection rejected that false
  confidence; v26 removes only the duplicate detail label and retains source
  room geometry and XDATA.
- Wet-room details remain DRAWING_VIEW; WCS plan gate excludes them. They need
  coordinate-frame proof rather than a broad all-sheet WCS claim.
- The v26 matrix has no text below 2.5 mm, but four local source-linked scenarios
  do not prove universal real-project style or engineer readability.
- Source aliases are frozen-model stable; upstream derived route ID ordering
  still depends on fixture input order.
- Independent frontend review found missing-proof-key, empty-modern-list and
  omitted-file/omission bypasses. Corrections are ongoing, not accepted yet.
- Standards authority, structural/rebar coverage and all BOQ workbooks remain
  separate correctness obligations. These are not proven by CAD scores.

## Unverified Items

All original scope remains in `28I-PLAN.md`. Opening repair has CI DB proof but
still needs live production-project proof. Cross-artifact parity, test
consolidation, human GUI, exact-SHA green CI/CD and merge remain open.

CI `33913866714` is an authoritative `FAILURE`, not a partial PASS. Its failed
frontend and document-semantic contracts are aligned in the current patch;
acceptance remains blocked until the new exact-SHA run is green and deployed
bytes pass the live/native gates.

## 2026-09-27 Review Delta (PR #115)

The historical CI failure above was superseded by CI run `36305975686`,
which passed on SHA `1ab21ee50099d41e6335aa0ce5edbd14bac4c31d`.
The subsequent room-label patch is not covered by that run. Do not infer a
new-code CI or CD PASS from it.

Acceptance contract for this patch: an A/P room label must be readable without
crossing a visible wall, fixture leader or source fixture; a sanitary paper
room name must equal its source boundary name, including on source-plan zones.
The negative controls change or remove a printed room name and inject a wall
or Paper Space leader through a room label. Each must fail the drafting gate.

Local proof on final working-tree source: drafting contracts 56/56, MEP DXF
mapper 22/22, scoped mypy/Ruff, AutoCAD Core Console 69/69, and independent
rendered drafting 100/100 sheets. The rendered report has zero source-name
mismatches, minimum total 97.56 and minimum category 87.82. The local ZIPs
and verdict paths are recorded in `28I-HANDOFF.md`; those ZIPs are synthetic,
not production bytes. The bundled cross-artifact verdict is `NEEDS_EVIDENCE`
because it lacks a paired Floor Plan PDF. Native GUI human review, exact-SHA
CI/CD, deployed Files/Preview/Download byte identity and real GCS failover
remain unverified. Final reviewer verdict: `NEEDS_EVIDENCE`.

## 2026-09-28 Review Delta

The 2026-09-27 room-label patch passed PR #115 CI run `36323026517` on
`8f9aac3`, but a native P-201 visual check still found only about 1 mm between
adjacent Paper Space label blocks. A new measured 2 mm clearance oracle failed
17 prior local sheets before the renderer change. Increasing sanitary label
pitch from 7.5 to 9.5 mm preserved the DrawingSet model hashes and made the
same four source-linked scenarios pass 100/100 rendered sheets, minimum score
97.56/category 87.82, on ZIP SHA-256 values recorded in `28I-HANDOFF.md`.
AutoCAD Core Console passed 69/69 assertions. This is a readability-only
repair: no calculator, load, route, BOQ or PDF business logic was changed.

The exact new source SHA still needs CI. Local synthetic packages are not
deployed export bytes; local PostgreSQL refused four DB-fixture tests; native
GUI editing, production file-open/hash parity, paired Floor Plan PDF/DXF,
real GCS failover and human sign-off remain outstanding. Verdict stays
`NEEDS_EVIDENCE`; the prior 100/100 score does not certify those gates.

The next paired local probe exposed a numeric PDF/DXF mismatch that the CAD
score could not detect: 6,200 mm room-only PDF width versus 10,000 mm DXF
room+wall overall width on both canonical floors. A red-before paired-export
test now protects the exact dimension map. The PDF persisted-layout extent
includes source wall endpoints, and local canonical/A/B/C pairs pass the
existing verifier. This is not a declaration of PDF visual completeness or
deployed same-run parity; final verdict remains `NEEDS_EVIDENCE`.

The Paper Space callout oracle now treats any positive overlap of two
1 mm-expanded text bounds as a readability failure rather than allowing 2%
overlap. Its 1.95 mm-gap mutation fails while a 2.05 mm gap passes; the current
four local native plots still pass all 100 sheets under the stricter gate.
This does not change native or cross-artifact acceptance status.

PR CI run `36341978847` passed on `ff24f91`. A later evidence-transport
change sets pre-upload caps across four CD producers to 20/50/70/60 MiB,
totalling 200 MiB per run. Live Playwright keeps successful screenshots and
records a compact UI API method/path/status receipt, while trace/video are
retained for failed attempts. Local `tsc`, Playwright test discovery, YAML cap
verification and `git diff --check` passed. A red-before compressible-source
mutation now checks the raw-byte cap in both preflight and fallback; all 11
GCS transport tests pass, including structured workflow-cap validation. The old
sample E2E artifact measured 179.6 MB compressed, primarily because it kept
trace/video on successful cases. New-run payload size, real fallback transport,
deployed artifact identity and production live acceptance remain unverified.
Final reviewer verdict remains `NEEDS_EVIDENCE`.

The opening renderer also had a source-truth defect: a missing/unsupported
door swing was rendered as left/inward. A red-before mutation now rejects
that behavior. Missing swing produces a source-backed threshold without an
invented leaf/arc, and the contract propagates blocking swing/width gaps to
coordination sheets. A 0.005 mm width mutation failed before aligning the
contract and renderer at the same minimum span; local CAD tests passed 78/78 and
paired PDF/DXF MEP tests passed 23/23. Floor Plan PDF still does not render
persisted wall/opening topology, so this is not a paired visual PASS. CI on
the new source SHA, deployed artifacts and engineer GUI review remain pending;
the final verdict is still `NEEDS_EVIDENCE`.

Follow-up local repair: the persisted Floor Plan PDF previously plotted a
stroked room rectangle across a source window opening. Red-before PDF vector
tests now require a scale-correct wall gap, one overall dimension label pair,
and no door arc without persisted swing. A pure wall-face helper is shared by
DXF and PDF without changing Brief, calculators or ledgers. The 103-test CAD
regression passed, scoped mypy passed, and canonical old/new DXF wall/opening
entity geometry compared equal on both floors. A rendered one-room PDF was
visually inspected; it does not prove a multi-room sheet is readable. No
deployed export IDs or hashes, native GUI editing, or final Phase 28I live gate
are proven by this local result. Reviewer verdict remains `NEEDS_EVIDENCE`.
Local native regression on code SHA `0d8cef2` then passed 69/69 Core Console
assertions across canonical/A/B/C synthetic ZIPs; canonical ZIP SHA-256 is
`980a9ebd5c7fd9c5b80915c4ad1d9c9a6b7decedbcc58706c7b6aef7337ff374`.
The rendered A-201 sheet visibly declares a door-source gap. Deployed-byte
native open and GUI human sign-off remain unproven.
CI Required `36396760629` passed on `9fede13`. A separate multi-room PDF
inspection then led to thin dashed source-room subdivisions with a visible
`not walls` note; external edges remain omitted so source opening gaps are
not closed by a room outline. Six focused local tests pass. This later PDF
presentation change still needs new-SHA CI and is not live/native GUI proof.

The next oracle audit found a false-green in paired PDF/DXF verification:
numeric labels anywhere in a PDF counted as dimension proof for every floor.
A red-before mutation produced `PASS` from a numbers-only PDF. The PDF trace
module now verifies per-page level title, outermost overall dimension labels
attached to actual strokes, and stroke length at printed scale. Room number
extraction is page-scoped; unrelated PDFs cannot stand in for Floor Plan PDF.
Numeric-only and swapped-page mutations now fail. Focused paired tests passed
24/24 after page scoping; related CAD/MEP tests passed 50/50 before that final
change. Scoped mypy and new-module Ruff pass. This narrows a false-green but
does not prove all room anchors, production same-run bytes, deployed native
AutoCAD or human GUI editing. Verdict: `NEEDS_EVIDENCE`.

Room-dimension false-green follow-up: removing a plotted 5,000 mm room-width
label while leaving the number elsewhere on the page previously yielded
`PASS`. Source-room geometry from `drawing_set_model.json` is now projected
through the PDF's measured overall strokes; width/length labels must sit at
their owning room edges. A corrupt drawing model is `FAIL`, not an exception.
Local tests: dimension suite 14/14, related cross-artifact suite 19/19, one
persisted Floor Plan PDF/DXF regression, scoped
mypy and new PDF-trace module Ruff PASS. Two synthetic paired PDF/ZIP probes
(canonical and Scenario A) passed; they do not prove production export bytes.
CI `36402676666` on the earlier `800e418` SHA was budget-blocked before any
step, so it is neither a code regression nor an acceptance pass. Production
UI/files, deployed native AutoCAD, engineer GUI and final Phase 28I sign-off
remain `NEEDS_EVIDENCE`.
