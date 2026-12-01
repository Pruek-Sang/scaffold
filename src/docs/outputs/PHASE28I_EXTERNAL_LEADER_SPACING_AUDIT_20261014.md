# Phase28I External Leader Spacing Diagnostic

Status: NEEDS_EVIDENCE. New human requirement, not renderer closure.

## Local Bank Test Amendment - 2026-10-15

Task identity: Phase28I, Artesia self-review, canonical dirty canvas_detail
worktree. Authority: AGENTS, current28I-PLAN/Goal attachment, live protocol and
review packet contract. User reference S__18317318.jpg supersedes distant rail
placement as visual acceptance. This is a test-only checkpoint, not a CAD fix.

Changed: existing test_sanitary_annotation_layout.py adds four real producer
regressions. It writes/reopens DXF and measures actual TEXT glyph bounds;
source positions/tags, names/inventory and1:50 viewport scale stay asserted.
No routing mock, skip, xfail, runtime producer change or engineering mutation.
Goal attachment,28I-PLAN,STATE,AGENTS and live protocol record the new criterion.

| Requirement | Level | Verification | Status | Remaining gap |
|---|---|---|---|---|
| Visibly stepped names | MUST | Both sides emit0.5mm steps vs3mm fixture baseline | FAIL | Local bank placement |
| Local placement independent of blank margin | MUST | Both banks move50mm when only viewport width grows | FAIL | Stop perimeter-driven placement |
| Source/scale/name invariants in fixture | MUST | Assertions before failed placement checks succeeded | PASS | Not full source-package proof |
| Native/live same-export checks | MUST | Workflow evaluator entry inspected only | NEEDS_EVIDENCE | Implement independent bank consumer/mutations and run |
| All-sheet Ref/native visual review | MUST | No new native output this turn | NEEDS_EVIDENCE | Correct renderer then review |

Verification: pytest test_sanitary_annotation_layout.py -k local_power_bank
-q --tb=short --junitxml=scratch/local-bank-regression-20261015.xml.
Exit1:4failed,223deselected,6.47s. Failure codes CAD_BANK_TEXT_STAIRCASE and
CAD_BANK_NOT_LOCAL include sheet, side, source IDs and paper-space measurements.
Full same-module run: exit1,4failed,223passed,44.66s, zero skips; receipt
scratch/local-bank-full-regression-20261015.xml. Only the four newly added
cases fail. Ruff on the changed test module and scoped git diff --check pass.
The3mm fixture baseline is one nominal text height, not a statutory standard.
Known risks: these cases cover left/right banks only; top/bottom, crowded real
plans, A/P/S and rendered live/native coverage remain open. Prior checkpoints
below are historical and cannot establish acceptance of this newer criterion.

## Label Staircase RCA

### Implementation Checkpoint

Latest V4 supersedes the export-failure checkpoint below: measured horizontal
staircase groups now fit inside the band using actual upper text envelopes;
group breaks receive an extra label-height horizontal gap. A one-level group
cannot disguise aligned names as a staircase. Original source positions stay
fixed and reversed input produces identical placements.
Focused staircase controls12PASS; full existing module213PASS in42.02s,
receipt `scratch/staircase-grouped-regression-20261014.xml`. Ruff PASS.
V4 actual frozen export COMPLETE/truth PASS in116.031s, ZIP SHA256
4f63ff47b707afdf52fa273e55922fa2facbfe5de7a428984607e40ec79057a8.
The four drawing/calculation/topology/panel JSON payloads are structured-equal
to the retained baseline. All prior failed receipts remain immutable.

BUT independent physical-spacing diagnostic STILL FAILS: E2019pairs,
E201Z01 one, E201Z02 one, E202 one, P201three, P202two. E201 includes
0.03mm centerline spans (negative clear-ink gap). Other sheets are not declared
PASS. Receipt: `scratch/staircase-grouped-spacing-diagnostic-20261014.json`.
Existing router/model-native near-trunk tolerance does NOT enforce the new
paper-space ink clearance. Next: lineweight-aware paper spacing in producer
and independent consumers/mutations, then actual native/human staircase review.
No native snapshot replacement, cloud upload, deploy or acceptance claim yet.

Newest actual replay is FAIL, not an accepted export. All three receipts under
`scratch/staircase-power-source-probe[-v2|-v3]-20261014/` are retained.
The first two exposed two distinct gutter-only routing bounds: hint generation
and joint planning. Both now use the same existing reserved paper annotation
band; a focused actual-caller assertion checks exact joint bounds. Focused
caller/staircase checks passed (21 before final bound unification; 15 after).
Ruff passed. This does not replace full regression/native evidence.

V3 progressed beyond invalid landing exits, then failed at staircase admission:
source `43ccc422-0c1d-5db2-8b1c-03fa3c8aedb5` has no collision-free rail.
Frozen source SHA remains e0124f79bc703393feed9c786aa7c777e63196dfa464fcc43de96865626176c9;
V3 completed terminal FAIL in65.406s, uploaded bytes0, dispatches0.
No new package/native image was produced. Do NOT deploy this current unfinished
activation or replace the last good native snapshot with a claimed new result.
Next required fix is measured bank capacity/group splitting or larger reserved
bands, preserving the staircase, original label sizes, source values and scale.
Do not disable the new rule or hide overflow to recover a green result.

Later checkpoint: power four-sided callers now request 0.5mm staircase steps.
Admission and travel-cost side evaluation include staircase rail/band capacity,
so an overloaded near side can fall back to another legal side before emission.
A source-inventory/permutation test proves this admission behavior.
Activation initially produced 3 real side-selection regressions (209 passed):
bottom text height was double-reserved with the already reserved legend.
The reservation was corrected, without weakening original assertions; rerun
212 passed in 42.30s, no skipped tests. Receipts preserve initial failure and
corrected result in `scratch/staircase-power-activation-regression*-20261014.xml`.
Ruff passed. Frozen actual export and native/live verdict are still pending;
sanitary and architectural activation remain separate unfinished work.
The earlier NOT YET ACTIVATED checkpoint below describes the preceding step,
not the current power caller. No new CAD acceptance is claimed.

The pure layout helper now supports explicit `staircase_step_mm` (zero keeps
legacy output; positive values require finite >=0.5 paper mm and complete
measured text widths). It reserves stagger plus measured widths before emitting
positions, offsets paired primary/secondary labels and actual landings, and
fails closed for insufficient bands. Bottom labels step away from the legend.
Four-side/permutation/invalid-pitch/insufficient-rail focused controls: 11 passed.
Ruff passed for producer and existing test module.
Full existing annotation module: 211 passed in 40.81s, no skipped tests;
receipt `scratch/staircase-layout-regression-20261014.xml`.

NOT YET ACTIVATED in discipline export callers. Route clearance, measured
admission/reflow, group splitting, lineweight-aware spacing, independent
actual-output staircase checks and native/live proof are still required before
activation. This checkpoint does not fix the frozen CAD images or authorize
declaring the new presentation contract PASS.

Code inspection confirms the old placement recipe itself creates aligned banks:
`sanitary_annotation_layout.py`, `append_vertical`, assigns one `label_x` and
one `terminal_x` to the entire left/right bank. Top/bottom loops similarly assign
one primary `y` and one `terminal_y` to the entire bank. Thus ordered anchors or
separated leader spans alone cannot establish the requested staggered names.
This helper is reused beyond sanitary; caller scope must be traced before edits.
The new spacing diagnostic does NOT check text staircase and must not be used
as proof that label positions satisfy the new instruction.

Implementation contract: reserve actual measured text envelopes plus stagger
offsets before admitting a bank, produce matching per-label text/ID/landing
coordinates, and use the same envelopes in routing obstacles and final seals.
Do not add offsets after collision checking: that would invalidate the previous
collision proof and could push text outside the sheet. Four sides, mirrored
banks, long names, dense banks and 0/90-degree viewports require independent
actual-coordinate controls. Include aligned-name/elbow-only-stagger mutations
in existing local/native/live suites. Native/human staircase proof stays open.

Frozen ZIP SHA256:
`b131437f808f191d5ca3d4778bad5c6021262ac8eb899782c2e83c49110e06b0`.
Independent scratch reader: `scratch/audit_parallel_leader_spacing_20261014.py`.
Full measured pairs: `scratch/parallel-leader-spacing-audit-20261014.json`.
Reader visits all discipline layouts, including auxiliary layouts; the mandatory
native inventory remains A9/E17/P12/S2 (40 sheets).

| Sheet | Candidate parallel spacing violations |
| --- | ---: |
| E-201 | 5 |
| E-201-Z01 | 1 |
| E-202 | 2 |
| P-201 | 3 |
| P-202 | 2 |

These are actual DXF primitive spacing diagnostics at the newly proposed
0.5mm centerline / 0.3mm clear-ink baseline. They are not yet independent
native plotted/human confirmation of every external bank. The reader checks
tagged leaders, both horizontal and vertical spans; it deliberately does not
infer staircase quality or external-bank ownership from declarations alone.
Plot-style overrides, multiple-viewport projection, untagged leaders and
native visual ordering remain audit limitations. Other sheets are NOT declared
PASS: no detected spacing pair does not prove the requested orderly staircase.

Required next work: confirm each candidate against native sheet/crop, classify
external banks versus internal leaders, reserve paper-space tracks, implement
monotone L-up/L-down fan-out, and extend existing mutation/native/live checks.
Perpendicular crossings can remain warnings; merged parallel spans cannot.
No new source geometry, calculation, circuit, scale or quantity change is allowed.
Prior 40-sheet local PASS remains an immutable historical result under the older
criterion, not acceptance of the newly requested ink separation.
