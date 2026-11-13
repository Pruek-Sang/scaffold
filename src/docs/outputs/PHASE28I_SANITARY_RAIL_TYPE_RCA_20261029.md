# Sanitary Rail Placement Type RCA

Status: SCOPED_REPAIR_VERIFIED; no full regression/CI/live/deploy claim.

## Completed Verification

Scoped mypy20RED ->0, exit0, recorded at
scratch/phase28i-sanitary-rail-type-fixed-20261029.log. Ruff passes.
Actual rail admission/fixed-paper ink/placement regression319PASS60.93s,
exit0: scratch/phase28i-sanitary-rail-regression-20261029.xml. These modules
include retained source-bound25callout allocation, fixed ink clearance,
staircase/continuation and geometric controls, not Cloud mocks.
Direct-import CI guard extended to this core: all three actual modules already
belong to the CAD lane; protocol38PASS8.76s, exit0 at
scratch/phase28i-sanitary-ci-guard-20261029.xml. No false missing-module RED
claimed. Full mypy still exit1:229errors/40files/245checked, log
scratch/phase28i-full-type-after-sanitary-20261029.log. Original full CAD/API/
native/exact-SHA CI/Cloud/live/Ref80/B1-B10 remain OPEN; no deploy.

## Evidence And Ownership

Scoped mypy exits1 with20errors in sanitary_annotation_layout.py; actual log:
scratch/phase28i-sanitary-rail-type-red-20261029.log. Whole backend last249
errors/41files. This is static RED, not proof of an engineering output defect.

Root owners in layout_sanitary_paper_callouts: nested helpers lose validated
optional width/envelope preconditions; bank_breaks indexes an optional list
despite a zero-length guard; reflow reuses nonoptional position variables for
optional solver results; literal side identity widens in tuple/dict inference;
the validation sides set conflicts with the later ordered side tuple; emitted
leader tuple is inferred as exactly two points before adding a third point.
_ordered_axis_positions and admission_key need explicit numeric list types.

## Repair Contract

Use precise containers, AnnotationSide and variable-length Route types. Preserve
all arithmetic, ordering/tie breaks, costs, capacities, fixed-ink domains, source
IDs, widths, baseline envelopes, offsets and search/retry budgets. Use explicit
required-data assertions only where existing input validation guarantees them;
do not invent widths or drop callouts. Separate optional solver results before
using valid positions, keeping the original None return behavior. No casts,
Any escapes, suppression, default source values or relaxed acceptance.

Read graph/RAG navigation and authoritative bathroom reference, budget RCA and
regression triage. CodeGraph's lexical result is not coverage/runtime evidence.
Acceptance: scoped mypy clean, affected real routing/ink/rail/source tests and
direct-import CI coverage checked; full backend residual count reported honestly.
Original full2360CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 stay OPEN.
