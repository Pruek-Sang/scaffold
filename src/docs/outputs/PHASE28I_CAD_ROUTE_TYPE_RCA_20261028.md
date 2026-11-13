# CAD Route Type Contract RCA

Status: LOCAL_ROUTE_TYPE_AND_DIRECT_CI_COVERAGE_VERIFIED; full regression/CI/API/Cloud/live OPEN.

## Local Verification

- Scoped type RED64 -> exit0/no issues after exact private optional TypedDicts,
  role-specific local names and precise route/plan containers. No Any/cast/ignore,
  changed call signatures, source coordinates, route order or search limits.
- Full backend mypy rerun exits1:352errors/43files of245checked, not PASS;
  scratch/phase28i-full-type-after-route-20261028.log. The route module's64 errors
  are removed, not hidden by global configuration changes.
- Routing/actual-ink/fixed-paper regression341PASS57.95s, zeroerrors/skips;
  scratch/phase28i-route-type-isolated-db-regression-20261028.xml. Earlier invocation
  omitted explicit local test DATABASE_URL and produced setup errors; stopped
  that invalid-environment run, not classified as engineering RED or PASS.
  Correct invocation explicitly uses isolated127.0.0.1:55439 database; no
  Neon/Supabase or production DB configuration change. No test disabled.
- Direct CI import guard clean1FAIL before inventory fix; after adding all six
  missing actual modules, expanded modules+protocol129PASS29.89s, zeroerror/skip,
  scratch/phase28i-direct-route-ci-expanded-20261028.xml. These counts overlap341,
  so do not sum them as unique or whole-suite tests.
- New CAD lane1773cases collected, NOT executed in full. Collection-only receipt
  scratch/phase28i-route-expanded-collection-20261028/cad-1.json is explicitly
  collect_only=true and cannot pass the execution auditor. Last complete full
  baseline remains old lane1669PASS/9FAIL of1678 before the nine contract repairs.
- Ruff and scoped diff checks exit0. No push/deploy/current-SHA hosted/live proof.

Next: remaining full-backend type roots (including cad_truth_gate.py), fresh
complete1773CAD/API/native checks, exact-SHA CI/Cloud/live and original Ref80/
B1-B10 closure. Do not convert scoped local checks into whole-Goal completion.

## Direct CI Coverage RCA Before Inventory Fix

After sync, CodeGraph affected reports no tests for this route module. This is
not runtime coverage evidence. Direct Python AST import analysis finds eight
service/unit test modules. Six are absent from the explicit hosted CAD lane:
power_static_feedback, annotation_ink_work, parallel_leader_constraints,
sanitary_actual_joint_selection, sanitary_leader_landing, source_outline_routing
(full filenames in the clean RED assertion). New protocol guard fails1test
with CAD_CI_MISSING_DIRECT_ROUTE_TEST_MODULES, exit1:
scratch/phase28i-route-ci-coverage-clean-red-20261028.xml. Earlier missing
fixture error was test authoring/setup, not this RED. Add all six actual modules
without filtering their cases, retain exact once-only shard audit, then run the
modules and protocol locally. Future directly imported route tests must trigger
this guard if not explicitly included. Prior1678full-CAD count describes the
old named lane only, not all route tests or the new expanded lane.

## Evidence Before Implementation

- Current full backend mypy:416errors/44files, exit1.
- Actual scoped mypy on orthogonal_annotation_route.py:64errors, exit1;
  scratch/phase28i-route-type-red-20261028.log.
- Previous complete frozen CAD baseline:1669PASS/9FAIL of1678, with nine
  superseded font/legend test contracts subsequently repaired9targetedPASS.
  A fresh full regression is still required, not inferred from those nine.

## Root Causes And Owners

1. measure_annotation_rail_travel and plan_fixed_landing forward conditional
   untyped heterogeneous keyword dictionaries. Mypy loses key-to-value identity
   and tests each dictionary value against unrelated parameters. The same
   pattern appears in both joint candidate selection calls.
2. feedback_source_ids and _candidate_route_conflicts reuse local names for
   incompatible domain objects: blocker tuples versus ranked names and source
   paths versus prepared segment/envelope geometry.
3. route_orthogonal_annotations reuses blockers/alternatives for blocker indices,
   selected cut reservations, path alternatives and queued retry plans; protected
   starts as a proven path but can legitimately become None after failed replanning.
4. plan_options and the final single-route compact path require exact container
   element annotations. These are static contracts, not evidence of a currently
   incorrect engineering value or a reason to change routing policy.

## Implementation Contract

- Introduce narrow private TypedDicts for optional keyword forwarding, retaining
  the exact keys/values and presence conditions. No Any/cast/ignore, broad union
  escape or new default policy. Preserve source_id omission when budget absent.
- Rename local variables by domain and annotate exact route/plan types. Preserve
  iteration order, sort keys, defaults, cache keys, exceptions and selected paths.
- No routing threshold, physical scale, ink clearance, source point, search limit,
  64second/3.8million shared budget, or retry count change.

## Acceptance

Scoped mypy must exit0 without suppressions; full mypy must run again and its
remaining failures remain explicit. Existing source/landing/ink/overlap/budget
and deterministic joint routing tests must execute actual core code. Complete
CAD/API/native/hosted/live gates remain required; scoped static or unit success
does not close the Goal. Read canonical-font RCA and active Phase28I plan.
