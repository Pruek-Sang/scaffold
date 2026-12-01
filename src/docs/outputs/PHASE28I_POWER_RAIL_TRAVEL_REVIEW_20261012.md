# Phase 28I Power Rail Travel And Accuracy Review

## Task Identity

2026-10-12; Artesia self-review. Canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`,
HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763`. Inherited dirty changes preserved.
Original goal ACTIVE. LOCAL_PARTIAL, not complete export or Phase acceptance.

## Authority References

AGENTS.md; .planning/ROADMAP.md and STATE.md; phase28 SPEC/CONTEXT/28I-PLAN;
SECOND_BRAIN_AGENT_OS.md; REVIEW_PACKET_CONTRACT.md;
LIVE_ACCEPTANCE_TEST_PROTOCOL.md; SCAFFOLD_CAD_QUALITY_GATE.md;
BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md;
required attachment at C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt;
PHASE28I_ROOM_ACCESS_LAYOUT_REVIEW_20261012.md and
PHASE28I_WET_DETAIL_WALL_CONTEXT_REVIEW_20261011.md.

## Acceptance Contract

| ID | Level | Requirement | Current result |
|---|---|---|---|
| R1 | MUST | Measure fixed actual text/symbol ink before selecting power rails; preserve four sides and rotation | Scoped helper/caller PASS at 0/90 |
| R2 | MUST | Reject omitted obstacles, invalid costs and exhausted searches; retain final joint gate | Scoped controls PASS; final actual gate FAIL |
| R3 | MUST | Preserve physical source geometry, symbol shapes and actual printed room numbers | Scoped 658/12 parity PASS; five corruptions rejected |
| R4 | MUST | Complete actual-house routing and export | FAIL: E-201, 37 requests, 24 attempts |
| R5 | MUST | Preserve mandatory regression and cloud fail-closed collection | FAIL: shared584 PASS; annotation82 PASS/1 FAIL; mapper185 PASS/6 FAIL |
| R6 | MUST | Current all35 Ref80/native/physical scale/same-run all documents/live/isolation/human gates | NEEDS_EVIDENCE |
| R7 | NON_GOAL | Claim LOD350 from 2D appearance | Not claimed |

## Changed Files

- `sanitary_annotation_layout.py`: optional validated four-side travel costs;
  legacy callers without costs retain the existing policy. Admission and
  rebalance consider measured cost without changing text sizes or band capacity.
- `orthogonal_annotation_route.py`: pure static four-rail measurement over
  existing bounded routing. Missing path is infinity; budget exhaustion remains
  an exception. This is not a joint connectivity proof.
- `discipline_dxf_package.py`: extract existing fixed-ink collection once, then
  measure power-only costs before emitting new labels. Actual new text/landing
  ink and every leader still go through the unchanged final joint gate.
- Existing `test_sanitary_annotation_layout.py`: cost validation, actual boxes
  and circles, rotation, actual generator caller and obstacle-omission controls.
- Owned scratch diagnostic/comparison scripts and this review packet.

No source geometry, calculator, API, auth, schema, plot scale, retry budget,
font minimum or clearance relaxation. No unrelated code was reverted.

## Evidence Matrix

All paths below are under `scratch/`.

| Evidence | Receipt | Result and limit |
|---|---|---|
| Focused current controls | power-rail-travel-controls-final-20261012.xml | 17 PASS/68 deselected, including two omission controls |
| Broad annotation regression | power-rail-travel-annotation-regression-20261012.xml | 83 collected:82 PASS/1 retained frozen36 FAIL; no skips |
| Shared convention/architecture/truth | power-rail-travel-shared-regression-final-20261012.xml | 584 PASS; no skips |
| Full mapper regression | power-rail-travel-mapper-regression-20261012.xml | Terminal exit1:191 collected,185 PASS/6 FAIL, no skips |
| Actual source replay | power-rail-travel-actual-source-20261012/routing-failure.json | Terminal exit1; E-201 still FAIL, no ZIP |
| Independent geometry/numeric parity | power-rail-travel-source-parity-20261012.json | Physical658->658, source block shapes and printed room12->12 equal; five mutations rejected |
| Static travel comparison | power-rail-travel-static-comparison-20261012.json | 37 owners/148 routes; same-source costs3677.340251->3642.583295mm; seven side changes; NOT joint acceptance |

The focused17 overlap15 of the broad83; the additional two controls were
appended after broad collection. Do not sum these runs as100 unique tests or
claim a single85-case full-module execution. Earlier red/invalid attempts remain
historical: missing API, corrected90-degree test expectation and a wrong shared
module path are not current acceptance evidence.

Source SHA256: `f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61`.
Producer SHA256:

| File | SHA256 |
|---|---|
| discipline_dxf_package.py | eedfafad2e8ab74bc25cbe224a644f4e8ed1f733637978255d65d9ae10a96785 |
| orthogonal_annotation_route.py | c8736290e4896467e3557d0cda441ccbdb9759c52134d78f563ddfbcbd2e0b45 |
| sanitary_annotation_layout.py | 7d11dc3937bd66de40ff4c0c9f74af05670f3771f5e072f57aa669ba69300178 |

### CAD Quality Matrix: All 25 Requirements

Current diagnostic replay is incomplete. Existing parser implementation or an
older native receipt is not a fresh complete-house PASS. Fix owner is the
CAD export/quality owner for rows1-24; live UI owner for row25.

| Row | Requirement | Current local evidence | Live/post-deploy proof | Status |
|---|---|---|---|---|
| 1 | AC1024/mm | INSUNITS4 unchanged in failed replay; version not freshly certified | Absent | PARTIAL |
| 2 | Canonical layers | Not freshly audited as a complete package | Absent | NEEDS_EVIDENCE |
| 3 | Audit XDATA per floor | Source references retained; full inventory not certified | Absent | PARTIAL |
| 4 | Manifest lineage | Source hash bound; no current complete manifest/ZIP | Absent | NEEDS_EVIDENCE |
| 5 | Building differs from run | Not revalidated | Absent | NEEDS_EVIDENCE |
| 6 | Contiguous floor inventory | No current complete package | Absent | NEEDS_EVIDENCE |
| 7 | Viewport equals title scale | Focused caller scale unchanged; not all35 | Absent | PARTIAL |
| 8 | Scale bar matches | No new native physical measurements | Absent | NEEDS_EVIDENCE |
| 9 | Minimum dimension inventory | Not revalidated all sheets | Absent | NEEDS_EVIDENCE |
| 10 | Dimension source tolerance | Physical endpoints retained; full source-map reconciliation absent | Absent | PARTIAL |
| 11 | Locked DIMSTYLE | Not revalidated | Absent | NEEDS_EVIDENCE |
| 12 | Dimension arrows | Not revalidated | Absent | NEEDS_EVIDENCE |
| 13 | Layer lineweights | Not revalidated | Absent | NEEDS_EVIDENCE |
| 14 | Ten title fields | Not revalidated | Absent | NEEDS_EVIDENCE |
| 15 | source_status enum | Source gaps remain; complete inventory not revalidated | Absent | NEEDS_EVIDENCE |
| 16 | PDF/DXF scale parity | No current same-run complete PDF/DXF pair | Absent | NEEDS_EVIDENCE |
| 17 | PDF/DXF dimension parity | No current same-run complete pair | Absent | NEEDS_EVIDENCE |
| 18 | PDF mojibake | No current PDF generated | Absent | NEEDS_EVIDENCE |
| 19 | Combined-floor no stacking | Not revalidated complete output | Absent | NEEDS_EVIDENCE |
| 20 | Verdict fail-closed | Actual routing FAIL retained; static CI wiring checked | Absent | PARTIAL |
| 21 | Emitted section markers | Not revalidated current full package | Absent | NEEDS_EVIDENCE |
| 22 | Emitted roof geometry | Not revalidated current full package | Absent | NEEDS_EVIDENCE |
| 23 | Emitted setback compliance | Not revalidated current full package | Absent | NEEDS_EVIDENCE |
| 24 | Layout DIMSCALE | Not revalidated current full package | Absent | NEEDS_EVIDENCE |
| 25 | Live visual gate | No deployed UI run in this work interval | Absent | NEEDS_EVIDENCE |

## Verification Log

Python3.11.9 in the existing phase28i-checks runtime, explicit canonical cwd,
PYTHONPATH src/backend;src and DB seed disabled. Shared584 terminal exit0,
296.31s. Annotation83 terminal exit1,180.20s. Actual replay exit1. Focused17,
parity and static comparison terminal exit0. Timing is not a controlled
performance benchmark. Mapper191 terminal exit1,1053.30s:185 PASS/6 FAIL.
Failures are one missing-layout truth-reader KeyError, four SLD topology cases
blocked during E-201 package generation, and one oversized sanitary-plan case
blocked at power static-rail measurement. They are not six numerical mismatch
findings, but they are real suite failures. The new static measurement can reject
all four fixed rail targets even when other packed landings might work; this is
an unresolved regression risk, not proof that a detail is required. No complete
before-state run establishes which of these six failures predated this change.

Scoped Ruff and git diff --check PASS. Existing assert_ci_cad_critical_scope.py
PASS is WORKFLOW_WIRING_ONLY_NOT_CLOUD_EXECUTION: no extra CI job, timeout,
upload or permissive fallback was added. No paid reviewer, dispatch or deploy.

## Visual And Runtime Evidence

Actual failed source R-C-05-7 has model anchor(187.5,5580)mm, paper anchor
(159.736474,177.618881)mm and left landing(49.5,182)mm. R-C-04-7 and pumpC-21
share that source Y, but have different X positions and individual landings.
Their joint routes still interfere. Changing failed source or reducing static
travel by about0.95% is not evidence of complete readability improvement.

Existing Obsidian35 sheets remain the actual9Oct output posted10Oct, not a
current-code export. Diagnostic-only-incomplete.dxf is not delivered there.
No new complete-house before/after or native screenshot is claimed.
Re-read the current Obsidian snapshot index and A-401/E-602 comments; visually
inspected the retained latest A-401, E-601 and P-211 PNGs this review. A-401
still visibly declares missing roof covering and incomplete slab/storey source;
E-601 branch text remains dense; P-211 includes neighboring context and long
leaders. This is a scoped reinspection, not a new all35 visual verdict.

Retained9Oct arithmetic evidence has123 independent formula checks; authority
NEEDS_REVIEW. Retained E-602 totals26430.33VA connected/24990.33VA demand match
E-601 at one-decimal rounding. These are historical snapshot proofs, not full
current PDF/XLSX/BOQ/Canvas reconciliation.

## Known Risks

- Static costs target the rail boundary, not the final packed landing. Capacity,
  new text ink and other leaders can still make the chosen assignment fail.
- An exhausted bounded search is inconclusive, not mathematical infeasibility.
- Full mapper failures prevent acceptance. The static target restriction must
  be repaired or the candidate integration removed before promotion; never
  weaken the oracle, skip scenarios or claim all6 are inherited without proof.
- Remaining retained Ref/detail work: A-301 material profile; A-401 facade/
  storey/roof source completeness; A-501/502 slab/joinery/opening assemblies;
  E-201/202 routing; E-601 text density and protection authority; E-602 physical
  way/main-pole/bus/type authority; P-211/212 composition/readability.
- The 658/12 parity excludes presentation text relocation and grid treatment;
  it does not certify all entity bytes, all source engineering choices or bills.
- LOD350 needs accurate model elements and measurable interfaces for
  construction coordination, not merely richer2D hatch/shading. Current work
  does not establish those element-by-element requirements.

## Unverified Items

All35 current native, full Ref80/human review, physical plotted scale,
same-run Chat/Spec/calculation/PDF/XLSX/DXF/Canvas, deployed UI/download/hash,
account isolation/owned cleanup and engineer approval remain OPEN.
External provider reviews NOT_RUN under user restriction; self-review only.
No commit, merge, Actions/GCS upload, dispatch, deploy or billing change.
Monthly cloud cost NOT_QUERIED. Original goal ACTIVE/NEEDS_EVIDENCE.
