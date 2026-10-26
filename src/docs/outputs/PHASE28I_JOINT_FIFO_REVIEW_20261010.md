# Phase 28I Fair Joint-Routing Retry Review

Date: 2026-10-10. Workspace: D:/Linux_Work/SCAFFOLD_canvas_detail.
Original closure ACTIVE/NEEDS_EVIDENCE. Self-review only; external providers
NOT_RUN per user restriction. No deploy, native run or evidence upload.

## Acceptance And Change

Complete source-linked readable annotation paths, no overlaps, same physical
scale/clearance, and no omitted labels remain mandatory. Pending retries now
use FIFO: a new reorder branch cannot jump ahead of already queued protected
geometry plans. Joint attempt limit remains24; all existing geometric checks,
source coordinates, anchors, landings, text sizes and engineering values remain.
This is a scheduler correction, not a proven dense-house layout solution.

Existing routing suite adds an observed queue test with genuine incompatible
boundary-to-boundary paths. It asserts no front insertion, that reservation
plans are exercised, bounded attempts and continued failure for unavoidable
crossings. It does not mock generated routes. Restoring front insertion only
in a separate process's memory makes this regression fail as expected.

## Local Evidence

| Evidence under scratch/ | Verdict | SHA-256 |
|---|---|---|
| joint-fifo-truth-regression-20261010.xml | 295 PASS,0 errors/skips,19.39s | c81e0cf621642cefa54a5450880c17cc59e65b0b8c8bc2d394029b949e936209 |
| joint-fifo-starvation-mutation-20261010.xml | 1 expected mutation FAIL,0 errors,32 deselected | 8cc56731a394c3fb106ae91c7b4fcf25899236fd7814672edbd54f90431bc516 |
| frozen-fifo-joint-replay-20261010.json | actual36 frozen requests FAIL24,364.047s | c616c6dfd3722cb982d5d61dc4df2cc7a68c05494ec955a21b02c33bf4c64c85 |

The combined295 count is33 annotation tests plus262 truth tests, not new
independent native/live coverage. Scoped Ruff passes. Mutation rejection is
not a normal acceptance pass. Replay session8021 is terminal exit1.

Request source SHA-256:
7ddcf63f1e279db88ff44c89c474b1f07382d321da0957db60b701754b934182.
Producer SHA-256:
83fdec4b91489d995c205d33d3dbe1b1b0a137df5d21d7c46a9afea278310257.
The replay checks producer hash before recording; no producer changed during
the run. Bounds49.5/78/370.5/286mm, all36 requests retained.

Terminal source is Water pump32b10edd-0cf3-5edb-b5e4-0a1e5d7fc991.
Nine retry plans remain queued when the limit is exhausted. Final reservations
include outlets ba158be1-7148-5ad5-a599-d161a312d4ac and
b48878ff-4faf-533e-adba-bde4c0f49a8b (6/9 vertices). Recent conflicts include
source ac8d5f1e-bfbd-54e4-bf61-c9de6e30a18a. Empty prior-blocker lists do not
prove a clear path: unresolved future reservations can still obstruct it.

## Next Work And Limits

Do not repeat expensive full-house generation merely to collect the same
failure. Investigate joint placement/reservation geometry for these actual
source targets and landings, including future constraints. Preserve overview
inventory and readable source-backed1:50 detail linkage; no shrinking text,
relaxed clearance, ignored source or increased retry budget to obtain green.

`scratch/verify_frozen_joint_routes.py` is an independent reader prepared to
check source inventory/anchors/landing/bounds, rectilinear segments, actual
obstacle and circular clearance and pairwise leader clearance without importing
the router. It is NOT_RUN because this replay has no accepted route result.
Its existence is not coverage or current-output proof.

No complete current-house ZIP, physical native plotted scale or per-sheet
Ref80 acceptance was produced. P-211/212, RCP preferred-scale detail, section
assemblies/source gaps, same-run PDF/XLSX/BOQ/Canvas, live UI/isolation/cleanup
and human edit gates remain open. No LOD350 claim. No Actions/GCS consumption
was incurred by these local checks.
