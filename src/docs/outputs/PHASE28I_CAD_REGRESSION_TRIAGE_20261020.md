# Phase28I CAD-First Regression Triage

## Scope And Evidence Boundary

Latest follow-up user scope supersedes blanket document deferral below:
PHASE28I_CAD_AND_DOCUMENT_DISPLAY_SCOPE_20261020.md. Complete program document
display is now in scope, independent business correctness remains deferred.
CAD correctness/Ref80/native/exact-SHA gates are not reduced. C1-C5 remain OPEN.

Latest user instruction: CAD and its underlying calculations first. Business
PDF/Excel/BOQ redesign and selecting document references are
DEFERRED_USER_DISCUSSION. Existing read-only compatibility failures stay visible;
they are not silently passed or deleted. No reviewers/subagents, native or cloud
success claimed. Goal is not complete.

Exploratory actual run: scratch/report-wire-broad-first-20261020.log/xml,
535PASS12FAIL6ERROR956.30s. This is not a frozen release run and contains legacy
injected controls. It must not be described as blanket zero-mock acceptance.
The frozen wire/source cohort is separate; retain its terminal verdict verbatim.

## Observed Failure Groups And Owners

| ID | Observed evidence | Source owner / next action | Acceptance |
|---|---|---|---|
| C1 | Four invalid-viewport negative controls raise ZeroDivisionError after normal drawing generation | cad_rendered_drafting_gate._model_metrics divides viewport height by zero view_height when calling _parallel_leader_ink_errors; use generic invalid-transform validation, not case-specific exceptions | Real malformed viewport must produce the existing actionable invalid-scale verdict; never crash, silently clamp scale or hide any valid-view checks; all four cases and valid scales pass |
| C2 | Six RCP predicates observe one/two leader intersections | Inspect actual entity segments, owners and paper clearances before changing producer or oracle; test_phase28_mep_dxf_mapper.py and drafting gate own the observations | Proper perpendicular crossings allowed by current user contract; coincident/shared parallel legs, unreadable text, wrong targets and dimension obstruction still fail. Prove exact geometry, not merely count tolerance |
| C3 | Rotated RCP variant fails sanitary WC02/shower04 joint planning before CAD package completes | Sanitary route/layout owner; full source/traceback and bounded search must be inspected | Complete true-source package with all fixtures/ports retained, unchanged coordinates/scale and budget; cannot hide fixture or claim a partial package succeeds |
| C4 | Objective document oracle expects a different exact set of failed check names for intentionally incomplete panel source | test_phase27g_mep_contract:test_generated_mep_drawings_pass_objective_raster_oracles[False]; scratch/post_test_oracles/__init__.py checks actual main circuit IDs and phase headers independently | Keep real ID/header predicates and raw failure. Determine contract causality before editing test expectations. Document-layout redesign remains deferred; this is not evidence of a CAD conductor failure |
| C5 | Original one-floor E-201-Z03 name overlaps fixed N text while fitting the rail | discipline_dxf_package callout admission/shared sanitary_annotation_layout; see PHASE28I_POWER_NORTH_LABEL_RCA_20261020.md | Reflow around occupied paper text with names/fonts/scale/geometry/N retained. Eight focused real-stack RED cases already fail; promote unchanged into normal collection before repair |

## Exact C4 Disagreement

Actual extra failure: load_schedule_phase_columns_match_service.
Expected-only failure: load_schedule_main_panel_rows_equal_metadata_ids.
The frozen wire_unit run reproduces this single failing test,361PASS1FAIL137.53s.
Do not replace an exact failed-name set until independently proving what the
generated incomplete-source artifact contains. Passing other wire tests does
not resolve this compatibility failure.

## Infrastructure And Causality

Six exploratory PDF setup errors are database connection refusal from a command
without the owned PostgreSQL test DSN. They are not engineering RED and do not
prove Neon/Supabase outage. Do not suppress them or expand PDF layout scope.

Do not call any of C1-C4 pre-existing without controlled before/after evidence.
Exact pre-wire bytes for all four changed calculation modules are available in
scratch/measurement-before-helper-20261020 and match the previous source manifest.
A valid comparison uses a separate ignored source copy with only those four
modules replaced, all other current bytes/import roots/inputs identical. Never
swap production files during a frozen cohort or monkeypatch the core engine.

## Release Boundary

Keep original finite-profile site/program failures, protected-room WCS packing,
historical sanitary hash, every report row and per-sheet Ref80/native/exact-SHA
CI/cloud/live as OPEN until separately verified. Human CAD editing is DEFERRED.
Business-document deferral changes sequencing, not CAD engineering correctness.
