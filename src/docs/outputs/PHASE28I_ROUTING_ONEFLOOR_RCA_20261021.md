# Phase28I One-Floor Routing Root-Cause Follow-up

## Context And Scope

Previous goal turn PROGRESS: actual A-201/P-202 repair/native drafting proof,
stronger anti-vacuous native controls,43new actual native images, graph/RAG
refresh. Goal ACTIVE; full scope unchanged. Read AGENTS,28I-PLAN/STATE/ROADMAP,
PHASE28I_NATIVE_OWNER_REVIEW_20261021.md and original16Oct Obsidian report.
Report bytes still SHA25614a97f5c6d6ecf00226d651f11959a4a9a65751881b5e9fbdcd184553423b1ac;
prior comments unchanged. No reviewers, extra routing budget or deployment.

CodeGraph context: AnnotationSearchBudget, route_orthogonal_annotations,
route_orthogonal_annotation; Doc Graph/agent BM25 route to owner review and
PHASE28I_POWER_EXPORT_RED_20261019.md. The latter records an older64s failure
too, but does not establish causality for this exact later input.

## Actual Reproduction Before Production Changes

Source: scratch/report-native-owners-power-serial-20261021/api/
test_phase28i_report_actual_co0/source-input.json, immutable actual Brief/API/DB
capture with actual calculations, materials, geometry and lineage. Original
export_id is null because capture preceded export allocation. Existing replay
declares its deterministic local transport stamp; it is NOT live export evidence.

scratch/probe_current_cad_export.py --capture-failure-context executes the real
DXFGenerator without replacing any core function. Result:
scratch/report-routing-onefloor-cause-20261021/receipt.json and full traceback.
FAIL AnnotationSheetBudgetExceeded, phase=horizontal_hint_generation,
899338/3800000states,64.204/64seconds;148.047seconds whole export attempt.
No partial package, Cloud dispatch or upload. Captured E-201 has50external
sources/placements and12candidate room anchors on the current request.

Producer bytes match previous frozen1048cohort:
- orthogonal_annotation_route.py ee7c0b9857051c1b5c9c2470108f4adb7596ac355b0b075b94fd11839b298e83
- discipline_dxf_package.py 544f216cb5f2e45316457e714d4e7469c058e3cde3ff4d4a322712b971272d9c
- sanitary_annotation_layout.py 1c1164af7c734a1a065a99642f3512548255b92bd197864accbf98cfc48e9e84

## Owner And Performance Hypotheses

discipline_dxf_package._draw_rcp_room_paper_callout_attempt measures four rail
costs per source, then generates candidate hints for each fixed/room anchor and
measured label edge before joint planning. Those phases share one existing
3.8Mstate/64second sheet budget, including retry allocations2+6+8+8.

orthogonal_annotation_route.horizontal_landing_route_hints currently checks
every candidate segment against all rectangles/circles through _route_is_clear;
many candidates share the same axis line. Its A* counterpart already caches
exact closed-axis interval unions and filters circles on their intersection
axis. Repeated full scans are a code-confirmed complexity issue, not yet proven
the exclusive timeout root. A* grid size/candidate-domain exhaustion and true
fixed-ink blockage remain distinct hypotheses. No claim a legal route exists
until the real unchanged geometry can be solved and independently checked.

Next diagnostic captures low-level arguments, exact circle-specific clearance,
grid cardinalities and prepared joint requests from exception frames ONLY after
failure, without runtime replacement/profiling overhead or producer changes.
Do not use old replay helpers that omit circle clearance/alternative landings.

## Acceptance Contract And Ordered Tasks

1. R1: Bind actual source/response/readback hashes into a portable normal-collected
   test fixture. Preserve unpatched full-generator failures AND the later passing
   baseline honestly; prove deterministic redundant-work RED before production
   edits. Do not force timeout to manufacture full-generator RED. See refinement.
2. R2: Inspect captured low-level geometry. If indexing is the cause, implement an
   exact reusable closed-axis ink index with the existing obstacle/circle rules,
   not rounding, coalescing gaps, changed scale/anchors/font or relaxed guards.
   Preserve independent naive predicates as differential oracles.
3. R3: Assert full output source inventory, actual viewport/scale, correct targets,
   readable glyph bounds, no shared/parallel trunks, unchanged source/model and
   entire CAD truth. Reject invalid/tangent/corrupt geometry; no weaker PASS.
4. R4: Run focused and retained regression, then all3actual API cases SERIAL on
   frozen sources. Native proof/Ref80/full regression/exact-SHA CI/cloud/live
   and remaining source/document-display gaps stay required. No API status-only
   or local fixture proof can close the Goal.

## Baseline Refinement Before Any Production Change

The normal-collected actual full-generator fixture test PASSES unchanged
production:1PASS197.98s. This is a valid positive control, NOT product RED and
not evidence a repair occurred. Keep the historical failures and do not lower
timeouts to force failure. Same immutable input has bounded-time instability.

Detailed unpatched capture reaches joint preparation with50requests and7815
preferred routes, including room domains up to1195paths; stops at64seconds,
899338states,preferred_validation. Actual rectangle counts158-183 per owner,
42-43circles. Repeated circle/rectangle checks on unrelated axes consume real
work before complete candidate selection. Whole-input pass alone is not a
sufficient regression detector for this resource issue.

Deterministic acceptance guard R2A: on captured orthogonal hint requests, do
not invoke the expensive circle-distance predicate when the segment's fixed
axis lies strictly outside that circle's radius + owner-specific clearance +
existing1e-9 boundary tolerance. A read-only sys.setprofile call observer can
count these redundant evaluations without replacing any core function or clock.
Require unchanged source anchors/landings and actual clear hint geometry, plus
comparison to the independent retained naive predicate. This is a performance
work-invariant, not a new engineering clearance rule or latency assertion.
Prove that guard RED before exact-axis indexing, then rerun the actual full
generator and API/native gates. Never report the positive baseline as red.

### Executed Work RED And Root Repair Decision

scratch/report-annotation-ink-work-red-corrected-20261021.log/XML:
1FAIL1PASS3.72s before production changes. The actual first-device hint request
performs1848circle-distance tests,1815off-axis and unnecessary, while preserving
its4real clear hints. The actual largest-room first anchor correctly has0hints;
an initial assumption it must have at least1 was test setup, not product RED.
The corrected explicit4/0inventory is captured before repair and stays locked.

Read-only cProfile of all7815captured preferred paths:
scratch/report-annotation-ink-naive-profile-20261021.json.4128clear paths;
8.313profiled seconds,790078circle predicate calls,4.3055cumulative seconds in
that predicate. Absolute profiled timing is NOT an uninstrumented sheet benchmark.
No runtime core replacements. Actual inputs/circle-specific clearances retained.

Root repair owner: horizontal_landing_route_hints and nested preferred_options
in route_orthogonal_annotations. Introduce an exact closed-axis fixed-ink index
using existing interval-union routines and intersecting-axis circle filtering.
Reuse per immutable obstacle/circle key within one joint invocation, bounded by
the existing256entry cache ceiling. This trades bounded cache memory for fewer
repeated predicate calls; no global/persisted stale geometry cache. Keep A* path
ordering, grids, budgets, candidate domains and naive final validation unchanged.
Keep short-leg rectangle/circle semantics and diagonal fallback exactly equal
to the independent naive predicate. Differential actual7815paths, transformed
coordinates, tangency and custom0.5mm circle-clearance controls are required.

This fixes a measured redundant-work root, not yet every timeout root. Actual
full-source/API regression must establish remaining feasibility and stability.

### Implemented Narrow Repair And First Verification

_FixedInkIndex now serves hint generation and preferred-option validation only.
A* grids/order and the independent naive final output validation are unchanged.
It queries exact closed intervals and only circles intersecting each segment's
fixed axis, honoring each circle's own clearance. Rectangles are checked for the
whole path before circles, matching the original predicate evaluation order.
Real gaps are not merged; diagonal queries fall back to the unchanged naive
predicate. <=0.01mm rectangle-leg semantics remain unchanged, not generalized
from A* point checks. Cache keys contain complete immutable ink, not source IDs.

First guard + retained run291PASS48.12s. Expanded exploratory313PASS62.35s includes
all7815actual paths at four exact quarter turns/two translations (62520queries),
closed tangency/custom0.5mm circle clearance/tiny-gap/short-leg/diagonal controls.
One new diagonal expected value was initially wrong against the naive predicate;
corrected to its existing conservative bbox behavior, not a production waiver.
Initial JUnit property metadata produced schema warnings; removed that fixture
and retained ordinary captured diagnostic stdout, not warning suppression.

Final two-pass index profile uses the identical capture:7815paths,4128clear;
circle-distance calls790078 ->19202, profiled8.313 ->0.860seconds. This is NOT
whole-export timing or exclusive timeout causality. See raw profile JSONs.
Final frozen source cohort: scratch/report-routing-ink-frozen-cohort-20261021,
1052files, manifest SHA256 de55c8a47d473d2941a965fbc7eab67ec023d8646d8928756ec2d13febea75ba.
Router SHA2560bfcf71a4eeb4deeae25b34fbdc32386612db46ef841ff8b544835867a285515.
Unit/service targets include the actual unchanged-source full generator,
new work/differential guards and289retained controls; then3real API cases run
SERIAL. Final unit/service314PASS186.52s, actual API3PASS412.64s; both exit0,
zero errors/skips. Source1052files reverified unchanged after independent audit.
The normal full-generator baseline was positive, not retrospectively called RED.

### Independent Final-Cohort Readback

scratch/report-routing-ink-frozen-cohort-20261021/independent-receipt.json:
3actual downloaded ZIPs,20power sheets; complete CAD truth/source/geometry/
scale/labels/critical metrics checked independently. Four corruptions rejected:
missing symbol, duplicate symbol, wrong scale title and wrong viewport scale.
All3owned test-project IDs absent from the real local DB after cleanup. No
other project was deleted. Only production change versus prior frozen sources
is orthogonal_annotation_route.py. Independent audit exit0; raw log retained as
independent-audit-json-canonical.log. First audit stopped on Python tuple versus
JSON list representation in checks; exact JSON roundtrip equality was diagnosed
before correcting serialization comparison. No engineering field was omitted,
no tolerance lowered, and that instrumentation failure is not product RED.

Fresh case0actual API ZIP SHA256:
2b69327fe93d16e634438258283794d8bbcee1b5f882884eca329ca3cf1b0561.
AutoCAD Core Console open/AUDIT/save/reopen/plot completed4files39pages,
zero AUDIT found/fixed errors. Native metrology/drafting results must be read
separately; successful opening/plotting is not full native or Ref80 acceptance.

Fresh native inspector FAIL/exit1: E-101-R03/R05 readability0 from counted
domain text0, while plotted room/light/switch labels are visible. All39native
scale checks and checked schedule/panel cells PASS. Next dependency is actual
RCP XDATA/source-backed text accounting in cad_rendered_drafting_gate.py,
_paper_domain_text_count; do not lower no-text readability guard. Existing older
two-floor overhead81errors stay separate. New39images and titles are in the
separate vault One-Floor Routing Ink snapshot, not a replacement for old comments.

## Open Gates

Native overhead/HIDDEN/visibility metrology, curved RCP conventions, original
source/program/WCS/hash/Ref80/C1-C4 and documentDP2-DP6 remain OPEN. Human CAD
editing DEFERRED. Independent business-document correctness/template discussion
remains deferred; display completeness and shared CAD engineering are not waived.
