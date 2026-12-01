# Phase 28I Native Crop And Source Room Context Review

## Task Identity

2026-10-11; Artesia implementation and self-review; existing 28I-24/26/34/36/38.
Canonical worktree D:/Linux_Work/SCAFFOLD_canvas_detail, branch
codex/phase28-engineer-ready-cad, HEAD 299a94b6693ba2fc1a2620d8b5be5b0708818763
plus inherited dirty work. No reversion, commit, push, dispatch or deployment.
The preceding turn made progress: power-zone contamination was reproduced,
repaired and native-verified locally. This continuation repairs the remaining
crop/context defects without weakening scale, source or routing requirements.
Delivery is PROGRESS_ONLY. Original full goal remains ACTIVE.

## Authority References

- AGENTS.md; .planning/ROADMAP.md and STATE.md; active 28-SPEC.md,
  28-CONTEXT.md and 28I-PLAN.md.
- Mandatory attachment C:/Users/Welcome/.codex/attachments/
  2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt and
  PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md.
- SECOND_BRAIN_AGENT_OS.md; REVIEW_PACKET_CONTRACT.md;
  LIVE_ACCEPTANCE_TEST_PROTOCOL.md; CAD quality skill and 25-row CAD gate.
- SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md and
  SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md.
- PHASE28I_POWER_ZONE_VISIBILITY_REVIEW_20261011.md;
  PHASE28I_NEAREST_BOUNDARY_PRIORITY_REVIEW_20261011.md conservative gate matrix.
- Existing renderer, truth/native readers, source tests, variation matrix and
  live-file-open consumers. Source code/bytes are authority, not a stale graph.
  Graphify/CAD workflow instructions were read; no external/subagent reviewer.

## Acceptance Contract

- R1 MUST: clipping measures plotted ink, not frozen/nonplot decoration. A
  plotted entity outside the viewport must still fail; do not filter it out
  through the visible-inside reader before measuring clipping.
- R2 MUST: a sanitary zone selects complete conceptual room boundaries and
  labels together. Keep actual physical wall context and engineering fixtures;
  partial rooms remain in the complete overview, not silently erased from it.
- R3 MUST: independent source-room inventory and geometry/name/area checks
  reject deleting both boundary and label, wrong values, hidden ink, misplaced
  outlines, extra partial rooms and invalid source crops.
- R4 MUST: original calculation/model/trace values and actual viewport scales
  unchanged. Native plot and final consumer use exact ZIP/DXF/DWG/PDF hashes.
- R5 MUST: critical, native scale, per-category Ref80, same-run documents,
  deployed UI/isolation/cleanup and human/engineer gates before closure/deploy.
- NON_GOAL: invented walls/source, changed route budgets, invisible proof bait,
  smaller fonts/clearance, relaxed metrology, new Cloud jobs/uploads or LOD350.

## Changed Files

- generators/cad_rendered_drafting_gate.py: factor native layer/entity plot
  state into _plotted_model_entities. Visibility and clipping share plot state,
  but clipping retains outside geometry. Owned/source inventory is unchanged.
- generators/discipline_dxf_package.py: _sanitary_plan_zone_source excludes
  partial A-ROOM outlines along with their labels; physical walls, source
  documents and complete fixtures are retained, not destroyed or recomputed.
- generators/cad_truth_gate.py: source-driven _verify_sanitary_room_context
  runs in existing package truth for EVERY sanitary overview/zone. Crop is
  checked in unrotated source mm; delivered outline is compared in WCS. Room
  names/areas and actual plotting are inspected, not trusted from declared IDs.
- tests/services/test_phase28i_cad_truth_contracts.py: extend existing clipping
  controls across six plot states; source-context mutations at 0/90 bearings.
- tests/services/test_phase28_mep_dxf_mapper.py: preserve source bytes and wall/
  fixture inventory during selection; require one source-room check for every
  sanitary overview/zone in the four-scenario matrix. Actual generated package
  room-pair deletion and hidden-fixture mutations must fail their specific rules.
- scratch/probe_power_visible_ink.py: bind cad_truth_gate.py as well as the
  three existing producer files; no generation substitution or extra scenario.
- This packet and four existing authority headers: measured status/open work.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | native old/new plot bytes and expanded clipping test | 15 hidden-ink red cases repaired; 3 plotted outside controls still FAIL | PASS | local reader proof, not deployed execution |
| R2 | MUST | source-selection red test and new P-211 native plot | partial outline removed; complete names/areas, fixtures and physical wall context retained | PASS | full current user-house export remains blocked elsewhere |
| R3 | MUST | package truth hook, source mutations and real ZIP mutations | missing pair, wrong name/area, hidden name/outline, drift, partial room, invalid crop rejected; hidden actual fixture also rejected | PASS | local execution only |
| R4 | MUST | native consumer receipt with six immutable proof members | six proof files byte-identical; true ZIP/native hash bindings and old/forged receipt rejection | PASS | latest actual-run PDF/XLSX/Canvas/Files remains OPEN |
| R5 | MUST | full critical/native reports | 352 PASS / 1 FAIL; native scale P-701/P-702 FAIL | FAIL | original mandatory closure not satisfied |

## Verification Log

Canonical cwd; scratch/tooling/phase28i-checks/Scripts/python.exe;
PYTHONPATH=src/backend;src; SCAFFOLD_SKIP_DB_SEED=1; UTF-8 output.

- native-crop-visibility-red-20261011.xml: 3 PASS / 16 FAIL. Fifteen hidden
  clipping cases reproduce the reader bug; the first source selection test
  initially errored on an untagged wall (test harness defect, not product proof).
- native-room-crop-red-20261011.xml: after guarding untagged test entities,
  1 FAIL explicitly proves unexpected partial source room remains selected.
- native-crop-visibility-green-20261011.xml: 30 PASS, 445 deselected.
- native-crop-source-controls-20261011.xml: 47 PASS / 1 FAIL from a hand-built
  counterclockwise test fixture; product convention is clockwise north bearing.
  Corrected the fixture coordinates, not the renderer/source convention.
- native-crop-source-controls-final-20261011.xml: 48 PASS, 445 deselected,
  6.56s. These are focused controls, not a full-suite claim.
- Initial captured variation root native-crop-source-variation-20261011:
  generator completed scenario 1; test mutation harness failed on untagged
  paper entities, 35.45s. Retained original failure evidence. Guard correction
  then executes both mutations against that SAME captured real package: rejected.
- Initial corrected four-scenario capture native-crop-source-variation-final-
  20261011/test.xml: PASS, 240.43s, four captured packages, producer_unchanged
  true. Cases cover 1/2 floors, 1P/3P, four bearings, different room programs,
  wet-core layouts and solar intent. Existing arithmetic/SLD/LOAD/PIPE parity
  retained. Legacy roof source-gap scorecards intentionally remain FAIL.
- Full critical native-crop-source-critical-20261011.xml: 353 executed tests,
  352 PASS / 1 FAIL, 212.20s, zero skip/xfail. Sole failure is unchanged actual
  36-request joint routing (source 9eaa4e89..., 24 attempts, pending 24,
  12 candidate replans, 6 extra routes, search_exhausted false).
- Self-review red native-crop-mixed-label-layer-red-20261011.xml: 1 FAIL.
  A partial room label on A-ANNO exposed an accidentally narrowed legacy
  TEXT/MTEXT selection predicate. Restored that predicate for every text layer;
  only the additional conceptual LWPOLYLINE filter is specific to A-ROOM.
- Frozen current native-crop-source-frozen-controls-20261011.xml: 48 PASS,
  zero errors/failures/skips, 5.669s after the final producer edit.
- Frozen current native-crop-source-frozen-variation-20261011/test.xml:
  four-scenario test PASS, 253.376s; capture_count 4, pytest_exit_code 0 and
  producer_unchanged true. Earlier captures remain historical, not current.
- Frozen current native-crop-source-frozen-critical-20261011.xml: 353 tests,
  352 PASS / 1 FAIL, zero errors/skips, 225.317s. The retained actual36 routing
  failure is not waived. Frozen native capture/readback/consumer use scenario-1
  from this exact current capture, with all results below unchanged in scope.
- Existing native harness: DXF AUDIT -> DWG -> reopen AUDIT -> PDF/PNG,
  A 8 / E 9 / P 7 sheets, exit 0. This proves native operations, not closure.
- Old native readback under current reader: E-201-Z02 clipping false failure
  clears WITHOUT changing old native plot bytes; old P-211 remains FAIL.
- New native readback: all 24 drafting categories PASS; native wall-axis scale
  evidence remains FAIL for P-701/P-702. Overall exit 1 preserved. All native
  sanitary schedule cells have no readback errors.
- Existing final-consumer probe: old contaminated ZIP and forged clean receipt
  rejected; exact new ZIP accepted for isolation/source truth (100%); six
  source/calculation/topology/panel/trace members byte-identical. Exit 0 scoped.
- Scoped Ruff and git diff --check PASS. Existing CI scope wiring PASS:
  document-semantic-gate still runs both critical modules, timeout 15 min,
  no suppression or extra uploads. Wiring is NOT a Cloud execution result.

## Visual And Runtime Evidence

This is a LOCAL_EXISTING_VARIATION, not the user's full 2-floor DB/live run.
No Obsidian actual-house image was replaced with this different scenario.

- Current capture: scratch/native-crop-source-frozen-variation-20261011/.
- Current native: scratch/acceptance-runs/native-crop-source-frozen-20261011/.
- Current readback: scratch/native-crop-source-frozen-native-readback-20261011.json.
- Current consumer: scratch/native-crop-source-frozen-native-consumer-20261011.json.
- Current scenario-1 ZIP SHA256:
  dcce717970d8f248a37da4e5e4d5f55f052f3a8f044773d4dd235910f4ec805e.
- Visually inspected current frozen P-211 layout-3.png at 1:50; the earlier
  initial native P-701 layout-6.png was also inspected at 1:25.
  P-211 shows complete Kitchen/Bathroom labels and distinct fixtures;
  P-701 is the source-selected Kitchen detail, not an invented bathroom.
  Native drafting score is NOT per-feature Ref80 completeness approval.

Producer hashes are bound in the final capture receipt:
- discipline_dxf_package.py: e3ca0bf025861a7dca9d09d14cbd13cc6cb9cc3de940730996a878ea5397116d
- cad_rendered_drafting_gate.py: 2bf31e30193b3d41baa5b569ec9e237a7c42c5c2601e0c19c659d5a9433ee544
- cad_truth_gate.py: 8f6d25310116ce03487099b68d090c16d622f9d954dbbb0bccb2b361e473a180
- dxf_generator.py unchanged: 45be031a68a521c42cc7e3b89e916b1107043ef30b1abbd9197ad5fe3e5c7e8c
- router unchanged: be053560a23c5ab022997a35a298c6b9b0b81492053ccaaaef2f678e870b11ee

Measured owned capture/native roots: initial failed capture 497,928 bytes;
first corrected capture 2,724,031 bytes; first native 8,332,842 bytes.
Current frozen capture 2,724,042 bytes; current native 8,332,737 bytes.
Total all five preserved roots 22,611,580 local bytes;
root-level reports/XML separate. Actions/GCS upload, dispatch, deployment and
external download: zero. This is not a monthly cost-ledger/budget-cap proof.

## Known Risks

- All current user-house joint-routing/Ref80/source/engineering authority gates
  remain open. A local variation PASS does not certify the actual failed source.
- P-701/P-702 have zero owned/active physical WALL entities in this captured
  package. P-201 has actual perimeter wall geometry; _wet_room_detail_source
  currently requires non-focus-room context to fit the crop fully, so crossing
  wall context may be discarded. Trace raw source -> wall ownership -> selection
  -> layer -> viewport -> native next; separate missing partitions from a
  selection bug. Do not draw guessed walls or waive independent axis metrology.
- Source-room proof checks inventory, values, plotted outlines and paper labels;
  native/readability readers still separately enforce text/leader geometry.
- Full mapper/all-product suite not rerun in this continuation. Existing four
  scenarios and critical modules do not justify a global no-regression claim.

## Unverified Items

### User Numeric And LOD Review Boundary

Re-read the actual Obsidian index and A-401/A-501/A-502/E-601/E-602/P-211/P-212
notes. Visually inspected the latest AVAILABLE actual-house A-401, E-601 and
E-602 PNGs, plus the embedded 3P reference. These actual-house images are dated
2026-10-09, published 2026-10-10; they are not the current four-variation run.
No comment/reference/image changed; empty comments are not approval.

- Actual A-401 still has incomplete projected wall/storey assemblies and no
  roof-covering profile. A-501/A-502 share incomplete slab/joinery/host sources.
  Readable warnings do not satisfy reference geometry/material completeness.
- Actual E-601 now contains electrical glyphs, but branch text remains tight
  and main-device authority is unresolved; it is not the old symbol-free SLD.
- Actual E-602 has readable centered values/header/totals, but lacks a source
  physical way map, main type/poles and bus rating. Circuits are on E-602-D01
  and continuations; do not fabricate slot positions to fill the Ref grid.
- Actual P-211/P-212 retain composition/leader review work. The current local
  variation improves context and glyphs but cannot replace those actual sheets.
- Current local P-701/P-702 independent native wall-axis proof FAIL is missing
  proof/selected wall context, not a measured numeric scale mismatch verdict.

Revalidated retained sanitary-section-checkpoint-20261009.json SHA256
54e3f71f1d60f880365392f050aac22dcddb604062bb6dc0f678662a64542d02.
Independent recomputation: electrical22, sanitary1, structural1 and BOQ99
records PASS/no formula errors; final engineering authority NEEDS_REVIEW.
Actual E-602 phase connected sums 8811.76+8812.69+8805.88=26430.33 VA;
demand sums 8271.76+8524.69+8193.88=24990.33 VA. The actual E-601 prints the
same totals rounded to one decimal. This specific parity is not all-file proof.
Current scenario six proof members are byte-identical, but latest same-run
PDF/XLSX/BOQ/Canvas/Files and deployed UI remain OPEN.

BIMForum 2025 Part I page17 defines LOD350 as accurate measurable 3D elements
and their interfaces, supporting construction-level coordination. More 2D
hatching alone cannot establish it. Project gaps include complete assemblies,
shared cross-view geometry, source-authoritative equipment/protection,
penetrations/supports/clearance/interfaces and independently verified
multidiscipline coordination; no whole-project percentage or LOD350 claim.
Source: https://bimforum.org/wp-content/uploads/2026/01/LOD-Spec-2025-Part-I-Official.pdf

Original full goal ACTIVE: coupled actual E-201/E-202 routing; current complete
actual-house ZIP; native scale/source wall findings; all required per-sheet Ref
detail categories >=80; architecture material/opening/slab and panel authority;
same-run PDF/XLSX/BOQ/Canvas/Files; exact-SHA deployed UI, isolation, cleanup;
human edits/engineer sign-off; GCS registry/retention/cost-ledger acceptance.
No final CAD quality, construction safety, LOD350 or full Phase28I PASS.

The conservative 25-row matrix in PHASE28I_NEAREST_BOUNDARY_PRIORITY_REVIEW_
20261011.md remains authoritative with this local delta: rows 12.4/12.15/12.20
gain stronger source-room/anti-omission evidence; rows 12.7/12.8 remain LOCAL_ONLY
and wet-room native-axis proof FAIL. All 25 current live/post-deploy cells remain
No; no row promoted to PASS_WITH_EVIDENCE. Every owned process is terminal.
