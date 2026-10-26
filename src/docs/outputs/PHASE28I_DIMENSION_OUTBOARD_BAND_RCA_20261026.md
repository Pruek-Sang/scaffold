# Dimension Outboard Band RCA

Status:LOCAL_OUTBOARD_REPAIR;full Goal remains active,not accepted/deployed.
Source requirement:numeric dimension text readable and clear of fixed ink,
actual measurement/endpoints/source tags unchanged. Ref80 is not scale waiver.

## Reproduction

Existing real-DXF serialized control at mapper test
test_power_dimension_uses_measured_bands_when_fixed_lanes_leave_a_wall_collision:
scale100FAIL,150PASS (dimension-wall-band-isolated-red-20261026.xml).
No mocks or production/test-return substitution. Read-only trace receipt
dimension-band-candidate-diagnostic-20261026.json captures actual evaluated scores.
At scale100 six unique old lanes all obstructed;best coordinate-1138.81309686221
has score(device=0,wall+ink=1,other-room=0),yet was accepted. Serialized numeric
glyph still intersects one X label. Original3000mm measurement/source survives.

## Root And Repair Contract

discipline_dxf_package._move_room_dimensions_outside_adjacent_rooms derives
three offsets from measured glyph span,tests both sides,then always min(scores)
even when no clear lane exists. It never considers a band beyond the occupied
source/annotation extents. Known initial lanes are not a completeness proof.
Add at most two analytic outboard candidates from actual glyph offset/envelope
and full wall/text/device/room bounds plus existing source clearances. Try old
lanes first unchanged;only use derived candidates if no old candidate passes.
No iterative budget increase,font shrink,source geometry/value/tag modification
or accepting a colliding score as new evidence. Actual paper/crop capacity still
must pass downstream;do not relabel physical scale to accommodate new ink.
Existing serialized test independently compares glyph to wall/all labels and
asserts measurement/endpoints/source tags/wall unchanged. Broaden scale controls
and run dimension/label regression,actual source/native/CI/live subsequently.

## Local Verification

Before production repair,expanded serialized scale controls50/75/100/150:
3FAIL1PASS7.26s,exit1 (dimension-outboard-four-scale-red-20261026.xml).
All original measurement,endpoint,source-tag,wall and independent glyph-clearance
assertions retained. After repair:4PASS3.78s,exit0
(dimension-outboard-four-scale-green-20261026.xml).
Related mapper dimension controls:23PASS256deselected165.45s,exit0
(dimension-outboard-related-controls-20261026.xml). Deselected tests were not
executed;this targeted result does not replace the broad1305-case regression.
Ruff on production mapper and mapper tests:exit0,All checks passed.

At most two derived exterior bands are appended AFTER existing candidates.
Existing successful placements keep their previous first-clear choice. No
routing-state increase,source movement,font reduction or value waiver. The
remaining least-score fallback is not a universal clear-placement guarantee;
paper/crop/actual full-source/native checks remain required independently.
Full frozen-source replay now exits0;no new API/download/native/Cloud
acceptance claimed. Previous broad1292PASS13FAIL predates this repair and the
authorized dimension/media test correction;do not invent a new aggregate count.

## Frozen Full Export

Actual failed API source f8a655db621331933341cd7e2849ba41bfae0de9616f3e068c59c3e3bcce4935
regenerated unchanged into a new LOCAL export1885fc01-2638-4365-a138-bf1e7249bf38.
ZIP:scratch/dimension-outboard-full-replay-20261026/package.zip
SHA256:b33c582118f86a0b01f9a69788a8e9218e7b19fc09928236ad8beb3f6153dc6f.
Package truth PASS/errors[];1163runtime/dependency inputs verified unchanged.
Freeze:scratch/dimension-outboard-full-replay-freeze-20261026.json
SHA256:d37930e1c6ae8c32df03edd1b88a847d72d58c000619a6263a9c527d74ec76f8.
Independent serialized-ZIP readers:42door/fixture pairs0conflicts and exactly
8owned room dimensions across P701-P704,unchanged values/1:25style,exit0 each.
Receipts:dimension-outboard-door-fixture-sweep-20261026.json and
dimension-outboard-wet-dimensions-20261026.json under scratch/.
This is source footprint interference and numeric inventory/style proof,NOT
installation approval,printed crop/scale,actual API download or native proof.

## Review Packet

### Task Identity
Phase28I;Artesia self-review;2026-10-26;canonical dirty worktree
D:/Linux_Work/SCAFFOLD_canvas_detail,HEAD299a94b. No unrelated changes reverted.

### Authority References
AGENTS;Goal attachment;28-SPEC/CONTEXT/28I-PLAN;STATE/ROADMAP;
SECOND_BRAIN_AGENT_OS;CAD_DOCUMENT_SKILL_ROUTING;AGENT_GRAPH_TOOLING;
CAD quality skill;LIVE_ACCEPTANCE_TEST_PROTOCOL;REVIEW_PACKET_CONTRACT.

### Acceptance Contract
R1 MUST preserve original measurement,endpoints,source tags,wall and text size.
R2 MUST remove reported numeric-ink/wall/fixed-label collisions at supported scales.
R3 MUST retain previous clear-lane preference and existing routing budgets.
R4 MUST verify actual full export and native/CI/Cloud/live before final acceptance.

### Changed Files
discipline_dxf_package.py:_move_room_dimensions_outside_adjacent_rooms adds
two measured exterior candidates after original candidates;mapper test expands
scale parametrization50/75/100/150 without removing assertions. This RCA and
authority/vault checkpoints record actual results,not new feature acceptance.

### Evidence Matrix
|Requirement|Evidence|Status|Gap|
|---|---|---|---|
|R1|Serialized4scale tests,unchanged actual source,delivered8dimensions|LOCAL_ONLY|Native/full regressions still required|
|R2|3RED1PASS ->4PASS;related23PASS|LOCAL_ONLY|No universal all-sheet/crop proof|
|R3|Old candidate ordering retained;no routing cap changes|LOCAL_ONLY|Full variation suite not rerun|
|R4|Full real frozen source ZIP/truth and independent readers|NEEDS_EVIDENCE|Actual API/native/exact-SHA CI/Cloud/live|

### Verification Log
Commands:pytest mapper named dimension regression/four scales,then mapper -k
dimension;Ruff check mapper+tests;replay_phase28i_frozen_cad_source.py;source
freeze --verify;independent door/fixture and wet-dimension readers. Cwd canonical
worktree. Exit codes and exact results are recorded above. No skip/xfail or mock.

### Visual And Runtime Evidence
Only actual serialized output in the new ZIP;no newly plotted native image.
Older galleries predate this repair and must not be relabeled as current.

### Known Risks
Outboard ink may exceed a downstream paper/crop capacity;full native checks
must reject that rather than change source/scale/font. Existing least-score
fallback can still select a colliding candidate in other arrangements. Broad
regression contains remaining named failures;no zero-regression claim.

### Unverified Items
Actual API/download repeat,old-run hash compatibility,remaining regression,
native physical scale/detail visibility,full Ref80,bathroom B1-B10 and exact-SHA
CI/Cloud/live remain OPEN. No push/deploy/Actions upload. Goal ACTIVE;human CAD
edit and business correctness remain DEFERRED,not PASS.
