# Phase28I Source Outline Routing RCA - 2026-10-25

Goal ACTIVE, full original scope. Artesia self-review only. This is the next
dependency after PHASE28I_HALLWAY_SOURCE_DESIGN_RCA_20261024.md, not a reduction
of all-sheet Ref80, exact scale/value, regression, native or Cloud/live gates.

## Root Cause Before Implementation

Actual fresh protected-expanded-hallway API fails Generate400 at E202-Z02,
source 8f94cbe3-4baa-5706-9995-b78ad872ae15, leader crosses its source outline.
Raw evidence: scratch/hallway-contact-final-api-20261025.log/.xml.
Independent retained paper snapshot reproduces the same defect under another
source ID: scratch/hallway-power-scale100-replay-20261025/failure-context.json.
That older building has a separately repaired door defect; its paper snapshot
is component regression evidence ONLY, never complete building acceptance.

Owner: app/services/generators/orthogonal_annotation_route.py,
AnnotationRouteRequest, horizontal_landing_route_hints,
route_orthogonal_annotations preferred_options/completed_fixed_path/complete_result,
and route_orthogonal_annotation. Request currently supplies other device circles,
but no owned source ring. A shorter inward hint is therefore admissible, and
the visibility search does not know it must avoid its own ring interior.

Caller: discipline_dxf_package._draw_rcp_room_paper_callout_attempt records the
actual device_outline_circles after a center is blocked, but does not pass
this geometry into rail measurement/hints/joint search. Its independent final
source-outline guard CORRECTLY rejects the resulting invalid path. Keep it.
This is an annotation contract/search omission, not missing electrical load,
CALC-TRUTH values, device coordinates or STANDARDS-REPORT rules.

## Goal Subtasks And Acceptance

O1 RED: retain raw actual API failure and extract actual request/bad path with
context/source SHA256. New tests must fail before production edits. Missing
new contract failures are distinct from the independently observed symptom.
O2 Source contract: separate finite positive source circle from buffered OTHER
obstacles; anchors must be actual center or boundary. Boundary-start paths
must never enter the disc, including after departure and in landing tails.
Preserve explicitly declared center-origin legacy behavior.
O3 Propagate source ownership through static measurement, hint selection,
alternative landings, cached/direct search, reservations and final validation.
Search must avoid invalid edges, not merely reject the final route.
O4 No regression: unchanged source position/radius/text/physical scale,
other-circle clearance (.5 overview / existing detail), existing sheet/path
budgets and finite retries. Test actual outward feasible alternative,
inward/chord/reentry rejection, tangent, rotations/reflections and invalid data.
O5 Real fresh API Generate/Download and source checks; then native AUDIT/scale/
text verification on its actual complete ZIP. Keep full-suite known failures
visible. No push/deploy until local prerequisites. Exact-SHA CI/Cloud/live
still required for Goal closure; human editing/business correctness DEFERRED.

## Status

Implemented owned source ring in rail measurement/hints/joint search/A* and
final validation; independent caller guard retained. Actual prior E202 blocker
traversed. New30focused tests PASS4.11s;related694PASS107.78s. Initial new
contract RED20FAIL1PASS3.60s is missing-interface evidence, paired with retained
real API inward-path failure and exact actual boundary path coordinates.
Old cache adapter extended to assert actual source-outline key separation;
old budget adapter callers without an outline retain compatibility. No new
core mock. Inherited unit adapters are not claimed as real API scenarios.
Latest actual six API5PASS1FAIL486.57s, expanded case now sanitary WC/shower.
Full package/native/Cloud acceptance still FAIL/OPEN. Continue P1-P6 in
PHASE28I_SANITARY_LANDING_RCA_20261025.md; exact historical router reproduces
this sanitary defect, not regression from owned-source-ring constraint.
